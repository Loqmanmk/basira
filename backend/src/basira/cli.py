"""Commands for the laptop."""

import argparse
import logging
import re
import socket
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean

import segno
import uvicorn

from basira.application.analyze_video import AnalysisReport, VideoClock, analyze_video
from basira.application.errors import UserError
from basira.application.sampling import sample
from basira.bootstrap import (
    build_clip_measurer,
    build_depth_estimator,
    build_detector,
    build_frame_processor,
    build_tracker,
)
from basira.domain.calibration import DistanceCorrection, Measure, fit_correction
from basira.infrastructure.clock import SystemClock
from basira.infrastructure.settings import (
    DepthSettings,
    DistanceGoalSettings,
    PhoneSettings,
    load_distance_settings,
    load_model_catalog,
    load_phone,
    load_pipeline_settings,
    load_profile,
    load_risk_settings,
    load_server_settings,
    save_phone,
)
from basira.infrastructure.video.demo import DemoFeed, ShownProcessor, open_demo_window
from basira.infrastructure.video.phrases import phrase_of
from basira.infrastructure.video.reader import VideoReader
from basira.infrastructure.video.subtitles import Subtitles
from basira.infrastructure.video.writer import AnnotatedVideoWriter
from basira.infrastructure.web.app import create_app
from basira.infrastructure.web.certificate import (
    VALID_FOR,
    create_certificate,
    find_certificate,
)
from basira.infrastructure.web.pairing import (
    Pairing,
    forget_pairing_code,
    load_pairing_code,
    new_code,
)
from basira.infrastructure.web.session import SessionProcessor

_BACKEND_DIR = Path(__file__).parents[2]
_CONFIG_DIR = _BACKEND_DIR / "config"
_PHONES_DIR = _CONFIG_DIR / "phones"
_MODELS_DIR = _BACKEND_DIR / "models"
# The phone app, built by `npm --prefix frontend run build`.
_PAGE_DIR = _BACKEND_DIR.parent / "frontend" / "dist"
_CERTIFICATE_DIR = _BACKEND_DIR.parent / "certificates"

_PHONE_NAME = re.compile(r"[a-z0-9-]+")
# 1.5m.mp4, or 1,5m.mp4 as written in French.
_CLIP_NAME = re.compile(r"(\d+(?:[.,]\d+)?)m\.(?:mp4|mov)", re.IGNORECASE)

_logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    arguments = _parser().parse_args(argv)
    try:
        arguments.run(arguments)
    except UserError as error:
        _logger.error("%s", error)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="basira", description="Walking assistant prototype")
    commands = parser.add_subparsers(required=True)

    analyze = commands.add_parser("analyze", help="play a recorded video through the whole chain")
    analyze.add_argument("input", type=Path, help="an .mp4 or .mov file")
    analyze.add_argument("--output", type=Path, required=True, help="a new .mp4 file")
    analyze.add_argument("--phone", help="correct the distances for this phone")
    analyze.add_argument("--model", help="use this detector instead of the one in the profile")
    analyze.set_defaults(run=_analyze)

    calibrate = commands.add_parser("calibrate", help="compute the distance correction of a phone")
    calibrate.set_defaults(run=_calibrate)
    check = commands.add_parser("check-distance", help="measure the distance error on other clips")
    check.set_defaults(run=_check_distance)
    for command in (calibrate, check):
        command.add_argument("folder", type=Path, help="clips named by distance, like 1.5m.mp4")
        command.add_argument("--phone", required=True, help="a short name, like pixel-8")
    serve = commands.add_parser("serve", help="start the live server for the phone")
    serve.add_argument("--phone", help="correct the distances for this phone")
    serve.add_argument("--wifi", action="store_true", help="open to the phone, with HTTPS")
    serve.add_argument("--demo", action="store_true", help="show what the AI sees on this laptop")
    serve.add_argument("--pair", action="store_true", help="show the code of the phone again")
    serve.set_defaults(run=_serve)
    forget = commands.add_parser("forget-phone", help="cancel the pairing of the phone")
    forget.set_defaults(run=_forget_phone)
    certificate = commands.add_parser("certificate", help="make the HTTPS certificate of the phone")
    certificate.set_defaults(run=_certificate)
    for command in (analyze, calibrate, check, serve):
        command.add_argument("--profile", choices=["gpu", "cpu"], default="gpu")
    return parser


def _analyze(arguments: argparse.Namespace) -> None:
    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    detector_settings = profile.detector
    if arguments.model is not None:
        detector_settings = detector_settings.model_copy(update={"model": arguments.model})
    correction = None
    if arguments.phone is not None:
        correction = _load_correction(arguments.phone, profile.depth)

    pipeline = load_pipeline_settings(_CONFIG_DIR / "pipeline.yaml")

    clock = VideoClock()
    # The files are checked first: loading the models takes seconds.
    with (
        VideoReader(arguments.input, max_frame_pixels=profile.video.max_frame_pixels) as reader,
        AnnotatedVideoWriter(
            arguments.output,
            frames_per_second=min(reader.frames_per_second, pipeline.images_per_second),
            # A number that cannot be trusted must not look like one that can.
            subtitles=Subtitles(
                duration_ms=pipeline.subtitles.duration_ms, with_distance=correction is not None
            ),
            note=None if correction else "UNCALIBRATED DISTANCES",
        ) as writer,
    ):
        processor = build_frame_processor(
            detector=build_detector(detector_settings, catalog, _MODELS_DIR),
            tracker=build_tracker(pipeline.tracker),
            estimator=build_depth_estimator(profile.depth, catalog, _MODELS_DIR),
            risk=load_risk_settings(_CONFIG_DIR / "risk.yaml"),
            distance=load_distance_settings(_CONFIG_DIR / "distance.yaml"),
            correction=correction,
            clock=clock,
        )
        images = sample(reader, images_per_second=pipeline.images_per_second)
        report = analyze_video(images, processor, writer, clock)
    _log_report(report, arguments.output, with_distance=correction is not None)


def _log_report(report: AnalysisReport, output: Path, *, with_distance: bool) -> None:
    for alert in report.alerts:
        minutes, seconds = divmod(alert.captured_at_ms / 1000, 60)
        _logger.info(
            "alert time=%02d:%04.1f level=%s phrase=%r",
            minutes,
            seconds,
            alert.level.name.lower(),
            phrase_of(alert, with_distance=with_distance),
        )
    found = " ".join(f"{name}={count}" for name, count in report.objects_by_class.most_common())
    _logger.info("different objects: %s", found or "none")
    for step, duration in report.steps_ms.items():
        _logger.info("step=%s mean_ms=%.1f p95_ms=%.1f", step, duration.mean, duration.p95)
    _logger.info(
        "analysis finished images=%d alerts=%d output=%s",
        report.frame_count,
        len(report.alerts),
        output,
    )


def _serve(arguments: argparse.Namespace) -> None:
    # Without HTTPS the video would travel unencrypted, so the server stays on this laptop.
    address = "127.0.0.1"
    certificate = None
    if arguments.wifi:
        address = _local_network_address()
        certificate = find_certificate(_CERTIFICATE_DIR, address, now=datetime.now(UTC))
    # Checked before loading the models, so the answer is quick.
    if not (_PAGE_DIR / "index.html").is_file():
        raise UserError("the phone app is not built: run `npm --prefix frontend run build` first")

    settings = load_server_settings(_CONFIG_DIR / "server.yaml")
    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    correction = (
        None if arguments.phone is None else _load_correction(arguments.phone, profile.depth)
    )
    risk = load_risk_settings(_CONFIG_DIR / "risk.yaml")
    distance = load_distance_settings(_CONFIG_DIR / "distance.yaml")
    pipeline = load_pipeline_settings(_CONFIG_DIR / "pipeline.yaml")

    # The models are loaded once and shared. Each session gets its own memory of objects.
    detector = build_detector(profile.detector, catalog, _MODELS_DIR)
    estimator = build_depth_estimator(profile.depth, catalog, _MODELS_DIR)

    feed = None
    if arguments.demo:
        feed = DemoFeed(
            subtitles=Subtitles(
                duration_ms=pipeline.subtitles.duration_ms, with_distance=correction is not None
            ),
            note="DEMO" if correction else "DEMO - UNCALIBRATED DISTANCES",
            clock=SystemClock(),
            stale_ms=settings.demo_stale_ms,
        )
        open_demo_window(feed)

    def new_processor() -> SessionProcessor:
        processor = build_frame_processor(
            detector=detector,
            tracker=build_tracker(pipeline.tracker),
            estimator=estimator,
            risk=risk,
            distance=distance,
            correction=correction,
            clock=SystemClock(),
        )
        return processor if feed is None else ShownProcessor(processor, feed)

    scheme = "http" if certificate is None else "https"
    origin = f"{scheme}://{address}:{settings.port}"
    # The phone keeps its code. On this laptop only, a new one each time costs nothing.
    pairing = (
        load_pairing_code(_CERTIFICATE_DIR)
        if arguments.wifi
        else Pairing(code=new_code(), is_new=True)
    )
    app = create_app(
        settings,
        token=pairing.code,
        allowed_origins={origin},
        new_processor=new_processor,
        distances_calibrated=correction is not None,
        clock=SystemClock(),
        page_dir=_PAGE_DIR,
    )
    if certificate is None:
        _logger.warning("without --wifi, only this laptop can connect. See docs/phone-setup.md")
    if correction is None:
        _logger.warning("no --phone: the phone will not say distances")
    if pairing.is_new or arguments.pair:
        _show_pairing(f"{origin}/#token={pairing.code}")
    else:
        # Not shown at each start: the fewer times it is visible, the safer it is.
        _logger.info("ready: open Basira on the phone. To pair again, use --pair")
    uvicorn.Server(
        uvicorn.Config(
            app,
            # Only the Wi-Fi card, not the virtual networks of WSL or VMware.
            host=address,
            port=settings.port,
            ssl_certfile=str(certificate.certificate) if certificate else None,
            ssl_keyfile=str(certificate.key) if certificate else None,
            ws_max_size=settings.frames.max_bytes + 1024,
            server_header=False,
            proxy_headers=False,
            access_log=False,
            log_level="warning",
            timeout_graceful_shutdown=3,
        )
    ).run()


def _certificate(_: argparse.Namespace) -> None:
    address = _local_network_address()
    now = datetime.now(UTC)
    try:
        files = find_certificate(_CERTIFICATE_DIR, address, now=now)
    except UserError:
        files = create_certificate(_CERTIFICATE_DIR, address, now=now)
        _logger.info("new certificate for %s, valid for %d days", address, VALID_FOR.days)
    else:
        # A new one would make the phone refuse the laptop until it is installed again.
        _logger.info("the certificate for %s is still valid: nothing changed", address)
    _logger.info("copy this file to the phone, and only this one: %s", files.for_phone)


def _forget_phone(_: argparse.Namespace) -> None:
    if forget_pairing_code(_CERTIFICATE_DIR):
        _logger.info("phone forgotten. If the server is running, stop it and start it again")
    else:
        _logger.info("no phone is paired: nothing changed")


def _show_pairing(address: str) -> None:
    """Show the address on screen only, never in the logs: it contains the pairing code."""
    qr_code = segno.make(address, error="m")
    qr_code.terminal(out=sys.stdout, compact=True)
    sys.stdout.write(f"\nScan the code with the phone, or open: {address}\n\n")
    sys.stdout.flush()


def _local_network_address() -> str:
    """The address of this laptop on the Wi-Fi.

    Connecting a UDP socket sends nothing: it only asks Windows which network it would use.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # an address reserved for documentation
            address: str = probe.getsockname()[0]
        except OSError as error:
            raise UserError("no network found. Connect the laptop to the Wi-Fi first") from error
    return address


def _calibrate(arguments: argparse.Namespace) -> None:
    path = _phone_path(arguments.phone)
    if path.exists():
        raise UserError(f"{path} already exists. Delete it to calibrate again.")
    depth = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml").depth
    measures = _measure_clips(arguments.folder, arguments.profile)
    try:
        correction = fit_correction(measures)
    except ValueError as error:
        raise UserError(f"no correction was saved: {error}") from error
    save_phone(
        path,
        PhoneSettings(
            scale=correction.scale,
            offset_m=correction.offset_m,
            distances_m=[measure.real_m for measure in measures],
            depth_model=depth.model,
            depth_image_size_px=depth.image_size_px,
        ),
    )
    _logger.info(
        "correction saved real = %.3f x measured + %.3f m path=%s",
        correction.scale,
        correction.offset_m,
        path,
    )
    _logger.info("now measure the real error with other clips: basira check-distance")


def _check_distance(arguments: argparse.Namespace) -> None:
    depth = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml").depth
    correction = _load_correction(arguments.phone, depth)
    goal = load_distance_settings(_CONFIG_DIR / "distance.yaml").goal
    before = _measure_clips(arguments.folder, arguments.profile)
    after = [Measure(m.real_m, correction.apply(m.measured_m)) for m in before]

    _logger.info("| Real (m) | Before (m) | Error before | After (m) | Error after |")
    _logger.info("|---|---|---|---|---|")
    for raw, corrected in zip(before, after, strict=True):
        _logger.info(
            "| %.1f | %.2f | %+.0f%% | %.2f | %+.0f%% |",
            raw.real_m,
            raw.measured_m,
            100 * raw.relative_error,
            corrected.measured_m,
            100 * corrected.relative_error,
        )
    _log_goal(before, after, goal)


def _log_goal(
    before: Sequence[Measure], after: Sequence[Measure], goal: DistanceGoalSettings
) -> None:
    def errors(measures: Sequence[Measure]) -> list[float]:
        return [
            abs(measure.relative_error)
            for measure in measures
            if goal.min_distance_m <= measure.real_m <= goal.max_distance_m
        ]

    if not errors(after):
        raise UserError(f"no clip between {goal.min_distance_m} and {goal.max_distance_m} m")
    mean_after = fmean(errors(after))
    _logger.info(
        "%s: mean error between %.0f and %.0f m before=%.0f%% after=%.0f%% worst_after=%.0f%% "
        "goal=%.0f%%",
        "goal reached" if mean_after < goal.max_mean_error else "goal missed",
        goal.min_distance_m,
        goal.max_distance_m,
        100 * fmean(errors(before)),
        100 * mean_after,
        100 * max(errors(after)),
        100 * goal.max_mean_error,
    )


def _phone_path(name: str) -> Path:
    # The name becomes a file name, so it must not be able to leave the folder.
    if not _PHONE_NAME.fullmatch(name):
        raise UserError("a phone name uses only small letters, digits and dashes, like pixel-8")
    return _PHONES_DIR / f"{name}.yaml"


def _load_correction(name: str, depth: DepthSettings) -> DistanceCorrection:
    path = _phone_path(name)
    if not path.is_file():
        raise UserError(f"the phone {name!r} has no correction. Run basira calibrate first.")
    phone = load_phone(path)
    if (phone.depth_model, phone.depth_image_size_px) != (depth.model, depth.image_size_px):
        raise UserError(
            f"the correction of {name!r} was made with other depth settings. "
            "Delete it and calibrate again."
        )
    return DistanceCorrection(scale=phone.scale, offset_m=phone.offset_m)


def _measure_clips(folder: Path, profile_name: str) -> list[Measure]:
    clips = _find_clips(folder)
    profile = load_profile(_CONFIG_DIR / f"{profile_name}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    measurer = build_clip_measurer(
        load_distance_settings(_CONFIG_DIR / "distance.yaml"),
        load_risk_settings(_CONFIG_DIR / "risk.yaml").zones,
        build_detector(profile.detector, catalog, _MODELS_DIR),
        build_depth_estimator(profile.depth, catalog, _MODELS_DIR),
    )
    measures = []
    for real_m, path in clips:
        with VideoReader(path, max_frame_pixels=profile.video.max_frame_pixels) as reader:
            try:
                measured_m = measurer.measure(timed.image for timed in reader)
            except UserError as error:
                raise UserError(f"{path.name}: {error}") from error
        _logger.info("clip=%s real_m=%.2f measured_m=%.2f", path.name, real_m, measured_m)
        measures.append(Measure(real_m=real_m, measured_m=measured_m))
    return measures


def _find_clips(folder: Path) -> list[tuple[float, Path]]:
    if not folder.is_dir():
        raise UserError(f"this folder does not exist: {folder}")
    clips = []
    for path in folder.iterdir():
        match = _CLIP_NAME.fullmatch(path.name)
        real_m = float(match[1].replace(",", ".")) if match else 0.0
        if real_m <= 0:
            raise UserError(f"{path.name}: name each clip by its distance, like 1.5m.mp4")
        clips.append((real_m, path))
    if not clips:
        raise UserError(f"no clip in {folder}")
    return sorted(clips)
