"""Commands for the laptop."""

import argparse
import errno
import logging
import re
import socket
import sys
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean

import numpy as np
import segno
import uvicorn

from basira.application.analyze_video import AnalysisReport, VideoClock, analyze_video
from basira.application.errors import UserError
from basira.application.frame_result import FrameResult
from basira.application.live_setup import LiveMeasurer, measure_at
from basira.application.measure_clip import ClipMeasurer
from basira.application.ports import DepthEstimator, Image, ObjectDetector
from basira.application.process_frame import FrameProcessor
from basira.application.sampling import sample
from basira.application.score_alerts import ClipScore, score_alerts, score_by_function
from basira.bootstrap import (
    build_clip_measurer,
    build_depth_estimator,
    build_detector,
    build_frame_processor,
    build_tracker,
)
from basira.domain.alert import Alert, DistanceWords
from basira.domain.calibration import DistanceCorrection, Measure, fit_correction
from basira.infrastructure.clock import SystemClock
from basira.infrastructure.settings import (
    DepthSettings,
    DetectionGoalSettings,
    DistanceGoalSettings,
    DistanceSettings,
    PhoneSettings,
    ProfileSettings,
    ServerSettings,
    load_distance_settings,
    load_marks,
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
    CertificateFiles,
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

# The size of the images sent by the phone.
_WARM_UP_WIDTH_PX = 960
_WARM_UP_HEIGHT_PX = 540

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Network:
    """Where the phone finds this laptop. Each one has its own certificate and pairing code."""

    address: str
    folder: Path
    certificate_command: str

    def find_certificate(self) -> CertificateFiles:
        return find_certificate(
            self.folder,
            self.address,
            now=datetime.now(UTC),
            command=self.certificate_command,
        )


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

    evaluate = commands.add_parser("evaluate", help="compare the alerts with dangers marked by eye")
    evaluate.add_argument("marks", type=Path, help="the .yaml file with the marked dangers")
    evaluate.add_argument("--videos", type=Path, required=True, help="the folder of the videos")
    evaluate.add_argument("--phone", help="correct the distances for this phone")
    evaluate.set_defaults(run=_evaluate)

    calibrate = commands.add_parser("calibrate", help="compute the distance correction of a phone")
    calibrate.set_defaults(run=_calibrate)
    check = commands.add_parser("check-distance", help="measure the distance error on other clips")
    check.set_defaults(run=_check_distance)
    for command in (calibrate, check):
        command.add_argument("folder", type=Path, help="clips named by distance, like 1.5m.mp4")
        command.add_argument("--phone", required=True, help="a short name, like pixel-8")
    setup = commands.add_parser(
        "setup-distance", help="compare the camera of the phone with a tape, live"
    )
    setup.add_argument("--phone", required=True, help="a short name, like pixel-8")
    setup.set_defaults(run=_setup_distance)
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
    for command in (setup, serve, certificate):
        command.add_argument(
            "--hotspot", action="store_true", help="use the laptop's own Wi-Fi, for example outside"
        )
    for command in (analyze, evaluate, calibrate, check, setup, serve):
        command.add_argument("--profile", choices=["gpu", "cpu"], default="gpu")
    return parser


def _analyze(arguments: argparse.Namespace) -> None:
    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    detector_settings = profile.detector
    if arguments.model is not None:
        detector_settings = detector_settings.model_copy(update={"model": arguments.model})
    distance = load_distance_settings(_CONFIG_DIR / "distance.yaml")
    phone = None if arguments.phone is None else _load_phone(arguments.phone, profile.depth)
    words = _words_for(phone, distance.goal)

    pipeline = load_pipeline_settings(_CONFIG_DIR / "pipeline.yaml")

    clock = VideoClock()
    # The files are checked first: loading the models takes seconds.
    with (
        VideoReader(arguments.input, max_frame_pixels=profile.video.max_frame_pixels) as reader,
        AnnotatedVideoWriter(
            arguments.output,
            frames_per_second=min(reader.frames_per_second, pipeline.images_per_second),
            # A number that cannot be trusted must not look like one that can.
            subtitles=Subtitles(duration_ms=pipeline.subtitles.duration_ms, words=words),
            note=None if phone else "UNCALIBRATED DISTANCES",
        ) as writer,
    ):
        processor = build_frame_processor(
            detector=build_detector(detector_settings, catalog, _MODELS_DIR),
            tracker=build_tracker(pipeline.tracker),
            estimator=build_depth_estimator(profile.depth, catalog, _MODELS_DIR),
            risk=load_risk_settings(_CONFIG_DIR / "risk.yaml"),
            distance=distance,
            correction=_correction_of(phone),
            clock=clock,
        )
        images = sample(reader, images_per_second=pipeline.images_per_second)
        report = analyze_video(images, processor, writer, clock)
    _log_report(report, arguments.output, words)


class _NoVideo:
    """`evaluate` needs the alerts only, not a copy of the video."""

    def write(self, image: Image, result: FrameResult) -> None:
        pass


def _evaluate(arguments: argparse.Namespace) -> None:
    marks = load_marks(arguments.marks)
    files = {name: arguments.videos / f"{name}.mp4" for name in marks.clips}
    missing = [str(file) for file in files.values() if not file.is_file()]
    if missing:
        raise UserError(f"these marked videos were not found: {', '.join(missing)}")

    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    pipeline = load_pipeline_settings(_CONFIG_DIR / "pipeline.yaml")
    risk = load_risk_settings(_CONFIG_DIR / "risk.yaml")
    distance = load_distance_settings(_CONFIG_DIR / "distance.yaml")
    phone = None if arguments.phone is None else _load_phone(arguments.phone, profile.depth)
    words = _words_for(phone, distance.goal)
    detector = build_detector(profile.detector, catalog, _MODELS_DIR)
    estimator = build_depth_estimator(profile.depth, catalog, _MODELS_DIR)

    def new_processor(clock: VideoClock) -> FrameProcessor:
        return build_frame_processor(
            detector=detector,
            tracker=build_tracker(pipeline.tracker),
            estimator=estimator,
            risk=risk,
            distance=distance,
            correction=_correction_of(phone),
            clock=clock,
        )

    scores: list[ClipScore] = []
    seconds = 0.0
    for name, clip in marks.clips.items():
        clock = VideoClock()
        with VideoReader(files[name], max_frame_pixels=profile.video.max_frame_pixels) as reader:
            images = sample(reader, images_per_second=pipeline.images_per_second)
            report = analyze_video(images, new_processor(clock), _NoVideo(), clock)
        score = score_alerts(
            report.alerts,
            [event.to_event() for event in clip.events],
            tolerance_ms=pipeline.mark_tolerance_ms,
        )
        _log_score(name, report.alerts, score, words)
        scores.append(score)
        seconds += clock.now_ms() / 1000
    _log_total(scores, seconds)
    _log_functions(scores, pipeline.detection_goal)


def _log_score(name: str, alerts: Sequence[Alert], score: ClipScore, words: DistanceWords) -> None:
    for alert in alerts:
        if alert in score.unexpected:
            verdict = "nothing marked"
        else:
            verdict = "too strong" if alert in score.false_urgent else "correct"
        _logger.info(
            "clip=%s said time=%.1f level=%s phrase=%r: %s",
            name,
            alert.captured_at_ms / 1000,
            alert.level.name.lower(),
            phrase_of(alert, words),
            verdict,
        )
    for event in score.missed:
        _logger.info(
            "clip=%s MISSED time=%.1f-%.1f %s",
            name,
            event.start_ms / 1000,
            event.end_ms / 1000,
            event.note,
        )


def _log_total(scores: Sequence[ClipScore], seconds: float) -> None:
    caught = [event for score in scores for event in score.caught]
    missed = [event for score in scores for event in score.missed]
    urgent = [event for event in caught if event.urgent]
    false_urgent = sum(len(score.false_urgent) for score in scores)
    delays_ms = [delay for score in scores for delay in score.delays_ms]
    _logger.info("dangers caught=%d of %d", len(caught), len(caught) + len(missed))
    _logger.info(
        "urgent dangers caught=%d of %d",
        len(urgent),
        len(urgent) + sum(event.urgent for event in missed),
    )
    _logger.info(
        "false urgent alerts=%d, %.1f per minute (videos=%.0f s)",
        false_urgent,
        false_urgent * 60 / seconds,
        seconds,
    )
    _logger.info("alerts with nothing marked=%d", sum(len(score.unexpected) for score in scores))
    if delays_ms:
        _logger.info("mean delay after the mark=%.1f s", fmean(delays_ms) / 1000)


def _log_functions(scores: Sequence[ClipScore], goal: DetectionGoalSettings) -> None:
    for name, score in score_by_function(scores).items():
        _logger.info(
            "function=%s caught=%d/%d true alerts=%d/%d goal: %s",
            name,
            score.caught,
            score.dangers,
            score.true_alerts,
            score.alerts,
            score.verdict(min_rate=goal.min_rate, min_dangers=goal.min_dangers),
        )


def _log_report(report: AnalysisReport, output: Path, words: DistanceWords) -> None:
    for alert in report.alerts:
        minutes, seconds = divmod(alert.captured_at_ms / 1000, 60)
        _logger.info(
            "alert time=%02d:%04.1f level=%s phrase=%r",
            minutes,
            seconds,
            alert.level.name.lower(),
            phrase_of(alert, words),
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


def _warm_up(detector: ObjectDetector, estimator: DepthEstimator) -> None:
    """The first image takes seconds on a cold model: spend them before the phone connects."""
    image = np.zeros((_WARM_UP_HEIGHT_PX, _WARM_UP_WIDTH_PX, 3), dtype=np.uint8)
    detector.detect(image)
    estimator.estimate(image)


def _serve(arguments: argparse.Namespace) -> None:
    # Without HTTPS the video would travel unencrypted, so the server stays on this laptop.
    settings = load_server_settings(_CONFIG_DIR / "server.yaml")
    network = _network(arguments, settings) if arguments.wifi or arguments.hotspot else None
    address = "127.0.0.1" if network is None else network.address
    certificate = None if network is None else network.find_certificate()
    _check_ready(address, settings.port)

    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    risk = load_risk_settings(_CONFIG_DIR / "risk.yaml")
    distance = load_distance_settings(_CONFIG_DIR / "distance.yaml")
    pipeline = load_pipeline_settings(_CONFIG_DIR / "pipeline.yaml")
    phone_name = arguments.phone or _only_phone()
    phone = None if phone_name is None else _load_phone(phone_name, profile.depth)
    words = _words_for(phone, distance.goal)

    # The models are loaded once and shared. Each session gets its own memory of objects.
    detector = build_detector(profile.detector, catalog, _MODELS_DIR)
    estimator = build_depth_estimator(profile.depth, catalog, _MODELS_DIR)

    _warm_up(detector, estimator)

    feed = None
    if arguments.demo:
        feed = DemoFeed(
            subtitles=Subtitles(duration_ms=pipeline.subtitles.duration_ms, words=words),
            note="DEMO" if phone else "DEMO - UNCALIBRATED DISTANCES",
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
            correction=_correction_of(phone),
            clock=SystemClock(),
        )
        return processor if feed is None else ShownProcessor(processor, feed)

    if certificate is None:
        _logger.warning(
            "without --wifi or --hotspot, only this laptop can connect. See docs/phone-setup.md"
        )
    if phone is None:
        _logger.warning(
            "no corrected phone: distances are not spoken. Run basira setup-distance, "
            "or choose one with --phone"
        )
    else:
        _logger.info("phone=%s distances are spoken as: %s", phone_name, words.value)
    _build_server(
        address,
        certificate,
        settings,
        pairing_folder=None if network is None else network.folder,
        new_processor=new_processor,
        words=words,
        show_code=arguments.pair,
    ).run()


def _setup_distance(arguments: argparse.Namespace) -> None:
    path = _new_phone_path(arguments.phone)
    settings = load_server_settings(_CONFIG_DIR / "server.yaml")
    network = _network(arguments, settings)
    certificate = network.find_certificate()
    _check_ready(network.address, settings.port)

    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    distance = load_distance_settings(_CONFIG_DIR / "distance.yaml")
    setup = distance.live_setup
    live = LiveMeasurer(
        _build_measurer(profile, distance).measure_image,
        needed=setup.images_per_distance,
        timeout_ms=setup.timeout_ms,
    )
    server = _build_server(
        network.address,
        certificate,
        settings,
        pairing_folder=network.folder,
        new_processor=lambda: live,
        words=DistanceWords.NONE,
        show_code=False,
    )
    # The questions need the main thread, for the keyboard and Ctrl+C.
    serving = threading.Thread(target=server.run, name="server", daemon=True)
    serving.start()
    try:
        _ask("Open Basira on the phone, and touch the screen to start. Then press Enter.")
        fitted = measure_at(setup.fit_distances_m, ask=_ask, collect=live.collect, tell=_tell)
        correction = _fit(fitted)
        checked = measure_at(setup.check_distances_m, ask=_ask, collect=live.collect, tell=_tell)
    finally:
        server.should_exit = True
        serving.join(timeout=5)

    mean_error = _log_errors(checked, correction, distance.goal)
    _save_correction(path, correction, fitted, profile.depth, mean_error)
    words = _words_for(load_phone(path), distance.goal)
    _logger.info("saved. Basira will speak the distances as: %s", words.value)


def _ask(question: str) -> None:
    try:
        input(f"\n{question} ")
    except EOFError as error:
        raise UserError("setup-distance asks questions: run it in a terminal") from error


def _tell(measure: Measure) -> None:
    _logger.info("real=%.1f m camera=%.2f m", measure.real_m, measure.measured_m)


def _network(arguments: argparse.Namespace, settings: ServerSettings) -> _Network:
    if arguments.hotspot:
        return _Network(
            address=str(settings.hotspot_address),
            folder=_hotspot_dir(),
            certificate_command="basira certificate --hotspot",
        )
    return _Network(
        address=_local_network_address(),
        folder=_CERTIFICATE_DIR,
        certificate_command="basira certificate",
    )


def _hotspot_dir() -> Path:
    return _CERTIFICATE_DIR / "hotspot"


def _check_ready(address: str, port: int) -> None:
    """Checked before loading the models, so the answer is quick."""
    if not (_PAGE_DIR / "index.html").is_file():
        raise UserError("the phone app is not built: run `npm --prefix frontend run build` first")
    _check_port_is_free(address, port)


def _check_port_is_free(address: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if sys.platform != "win32":
            # Like the server: a port that was just closed counts as free.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((address, port))
        except OSError as error:
            if error.errno == errno.EADDRINUSE:
                raise UserError(
                    "Basira is already running in another window. Close that window first"
                ) from error
            if error.errno == errno.EADDRNOTAVAIL:
                raise UserError(
                    f"this laptop does not have the address {address} now. Turn on its Wi-Fi: "
                    "Paramètres > Réseau et Internet > Point d'accès sans fil mobile"
                ) from error
            # Any other problem is explained better by the server itself.
            _logger.debug("port check skipped: %s", error)


def _build_server(
    address: str,
    certificate: CertificateFiles | None,
    settings: ServerSettings,
    *,
    pairing_folder: Path | None,
    new_processor: Callable[[], SessionProcessor],
    words: DistanceWords,
    show_code: bool,
) -> uvicorn.Server:
    """Prepare the server, and show the pairing code if the phone needs it."""
    scheme = "http" if certificate is None else "https"
    origin = f"{scheme}://{address}:{settings.port}"
    # The phone keeps its code. On this laptop only, a new one each time costs nothing.
    pairing = (
        Pairing(code=new_code(), is_new=True)
        if pairing_folder is None
        else load_pairing_code(pairing_folder)
    )
    app = create_app(
        settings,
        token=pairing.code,
        allowed_origins={origin},
        new_processor=new_processor,
        distance_words=words,
        clock=SystemClock(),
        page_dir=_PAGE_DIR,
    )
    if pairing.is_new or show_code:
        _show_pairing(f"{origin}/#token={pairing.code}")
    else:
        # Not shown at each start: the fewer times it is visible, the safer it is.
        _logger.info("ready: open Basira on the phone. To pair again, use serve --pair")
    return uvicorn.Server(
        uvicorn.Config(
            app,
            # Only the network of the phone, not the virtual networks of WSL or VMware.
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
    )


def _certificate(arguments: argparse.Namespace) -> None:
    network = _network(arguments, load_server_settings(_CONFIG_DIR / "server.yaml"))
    try:
        files = network.find_certificate()
    except UserError:
        files = create_certificate(network.folder, network.address, now=datetime.now(UTC))
        _logger.info("new certificate for %s, valid for %d days", network.address, VALID_FOR.days)
    else:
        # A new one would make the phone refuse the laptop until it is installed again.
        _logger.info("the certificate for %s is still valid: nothing changed", network.address)
    _logger.info("copy this file to the phone, and only this one: %s", files.for_phone)


def _forget_phone(_: argparse.Namespace) -> None:
    # A list, so both are deleted: a lost phone must not keep one way in.
    if any([forget_pairing_code(folder) for folder in (_CERTIFICATE_DIR, _hotspot_dir())]):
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
    path = _new_phone_path(arguments.phone)
    depth = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml").depth
    measures = _measure_clips(arguments.folder, arguments.profile)
    _save_correction(path, _fit(measures), measures, depth, mean_error=None)
    _logger.info("now measure the real error with other clips: basira check-distance")


def _check_distance(arguments: argparse.Namespace) -> None:
    depth = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml").depth
    phone = _load_phone(arguments.phone, depth)
    goal = load_distance_settings(_CONFIG_DIR / "distance.yaml").goal
    measures = _measure_clips(arguments.folder, arguments.profile)
    correction = DistanceCorrection(scale=phone.scale, offset_m=phone.offset_m)
    mean_error = _log_errors(measures, correction, goal)
    # Kept with the correction: it decides if the phone may say meters.
    save_phone(
        _phone_path(arguments.phone),
        phone.model_copy(update={"mean_error": mean_error}),
        replace=True,
    )


def _fit(measures: Sequence[Measure]) -> DistanceCorrection:
    try:
        return fit_correction(measures)
    except ValueError as error:
        raise UserError(f"no correction was saved: {error}") from error


def _save_correction(
    path: Path,
    correction: DistanceCorrection,
    measures: Sequence[Measure],
    depth: DepthSettings,
    mean_error: float | None,
) -> None:
    save_phone(
        path,
        PhoneSettings(
            scale=correction.scale,
            offset_m=correction.offset_m,
            distances_m=[measure.real_m for measure in measures],
            depth_model=depth.model,
            depth_image_size_px=depth.image_size_px,
            mean_error=mean_error,
        ),
    )
    _logger.info(
        "correction saved real = %.3f x measured + %.3f m path=%s",
        correction.scale,
        correction.offset_m,
        path,
    )


def _log_errors(
    before: Sequence[Measure], correction: DistanceCorrection, goal: DistanceGoalSettings
) -> float:
    """Show the error of each distance, and return the mean error after the correction."""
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

    def errors(measures: Sequence[Measure]) -> list[float]:
        return [
            abs(measure.relative_error)
            for measure in measures
            if goal.min_distance_m <= measure.real_m <= goal.max_distance_m
        ]

    if not errors(after):
        raise UserError(f"no measure between {goal.min_distance_m} and {goal.max_distance_m} m")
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
    return mean_after


def _phone_path(name: str) -> Path:
    # The name becomes a file name, so it must not be able to leave the folder.
    if not _PHONE_NAME.fullmatch(name):
        raise UserError("a phone name uses only small letters, digits and dashes, like pixel-8")
    return _PHONES_DIR / f"{name}.yaml"


def _new_phone_path(name: str) -> Path:
    path = _phone_path(name)
    if path.exists():
        raise UserError(f"{path} already exists. Delete it to calibrate again.")
    return path


def _only_phone() -> str | None:
    """The phone to use when none is named. With several, choosing one would be a guess."""
    names = [path.stem for path in _PHONES_DIR.glob("*.yaml")]
    return names[0] if len(names) == 1 else None


def _load_phone(name: str, depth: DepthSettings) -> PhoneSettings:
    path = _phone_path(name)
    if not path.is_file():
        raise UserError(f"the phone {name!r} has no correction. Run basira setup-distance first.")
    phone = load_phone(path)
    if (phone.depth_model, phone.depth_image_size_px) != (depth.model, depth.image_size_px):
        raise UserError(
            f"the correction of {name!r} was made with other depth settings. "
            "Delete it and calibrate again."
        )
    return phone


def _correction_of(phone: PhoneSettings | None) -> DistanceCorrection | None:
    if phone is None:
        return None
    return DistanceCorrection(scale=phone.scale, offset_m=phone.offset_m)


def _words_for(phone: PhoneSettings | None, goal: DistanceGoalSettings) -> DistanceWords:
    if phone is None:
        return DistanceWords.NONE
    if phone.mean_error is None or phone.mean_error >= goal.max_mean_error:
        return DistanceWords.NEAR
    return DistanceWords.METERS


def _build_measurer(profile: ProfileSettings, distance: DistanceSettings) -> ClipMeasurer:
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    return build_clip_measurer(
        distance,
        load_risk_settings(_CONFIG_DIR / "risk.yaml").zones,
        build_detector(profile.detector, catalog, _MODELS_DIR),
        build_depth_estimator(profile.depth, catalog, _MODELS_DIR),
    )


def _measure_clips(folder: Path, profile_name: str) -> list[Measure]:
    clips = _find_clips(folder)
    profile = load_profile(_CONFIG_DIR / f"{profile_name}.yaml")
    measurer = _build_measurer(profile, load_distance_settings(_CONFIG_DIR / "distance.yaml"))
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
