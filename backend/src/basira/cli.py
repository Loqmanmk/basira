"""Commands for the laptop."""

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from basira.application.analyze_video import AnalysisReport, analyze_video
from basira.application.errors import UserError
from basira.bootstrap import build_detector
from basira.infrastructure.settings import load_model_catalog, load_profile
from basira.infrastructure.video.reader import VideoReader
from basira.infrastructure.video.writer import AnnotatedVideoWriter

_BACKEND_DIR = Path(__file__).parents[2]
_CONFIG_DIR = _BACKEND_DIR / "config"
_MODELS_DIR = _BACKEND_DIR / "models"

_logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    arguments = _parser().parse_args(argv)
    try:
        _analyze(arguments)
    except UserError as error:
        _logger.error("%s", error)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="basira", description="Walking assistant prototype")
    commands = parser.add_subparsers(required=True)
    analyze = commands.add_parser("analyze", help="draw the detected objects on a recorded video")
    analyze.add_argument("input", type=Path, help="an .mp4 or .mov file")
    analyze.add_argument("--output", type=Path, required=True, help="a new .mp4 file")
    analyze.add_argument("--profile", choices=["gpu", "cpu"], default="gpu")
    analyze.add_argument("--model", help="use this model instead of the one in the profile")
    return parser


def _analyze(arguments: argparse.Namespace) -> None:
    profile = load_profile(_CONFIG_DIR / f"{arguments.profile}.yaml")
    catalog = load_model_catalog(_CONFIG_DIR / "models.yaml")
    detector_settings = profile.detector
    if arguments.model is not None:
        detector_settings = detector_settings.model_copy(update={"model": arguments.model})

    # The files are checked first: loading the model takes seconds.
    with (
        VideoReader(arguments.input, max_frame_pixels=profile.video.max_frame_pixels) as reader,
        AnnotatedVideoWriter(
            arguments.output, frames_per_second=reader.frames_per_second
        ) as writer,
    ):
        detector = build_detector(detector_settings, catalog, _MODELS_DIR)
        report = analyze_video(reader, detector, writer)
    _log_report(report, detector_settings.model, arguments.output)


def _log_report(report: AnalysisReport, model: str, output: Path) -> None:
    found = " ".join(f"{name}={count}" for name, count in report.detections_by_class.most_common())
    _logger.info(
        "analysis finished model=%s frames=%d output=%s", model, report.frame_count, output
    )
    _logger.info("detections over all frames: %s", found or "none")
    for step, duration in (
        ("read", report.read_ms),
        ("detect", report.detect_ms),
        ("write", report.write_ms),
    ):
        _logger.info("step=%s mean_ms=%.1f p95_ms=%.1f", step, duration.mean, duration.p95)
