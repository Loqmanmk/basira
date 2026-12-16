"""Runs the detector on a recorded video and measures how long each step takes."""

import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np

from basira.application.distance import DistanceMeter
from basira.application.errors import UserError
from basira.application.ports import AnnotatedImageSink, Image, ObjectDetector
from basira.domain.detection import ObjectClass

_MS_PER_S = 1000


@dataclass(frozen=True, slots=True)
class Duration:
    mean: float
    p95: float
    """95% of the images took less than this."""


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    frame_count: int
    detections_by_class: Counter[ObjectClass]
    read_ms: Duration
    detect_ms: Duration
    measure_ms: Duration
    write_ms: Duration


def analyze_video(
    images: Iterable[Image],
    detector: ObjectDetector,
    meter: DistanceMeter,
    sink: AnnotatedImageSink,
    *,
    timer: Callable[[], float] = time.perf_counter,
) -> AnalysisReport:
    """Process every image. `timer` returns seconds."""
    read_s: list[float] = []
    detect_s: list[float] = []
    measure_s: list[float] = []
    write_s: list[float] = []
    detections_by_class: Counter[ObjectClass] = Counter()
    iterator = iter(images)

    while True:
        start = timer()
        image = next(iterator, None)
        end = timer()
        if image is None:
            break
        read_s.append(end - start)

        start = timer()
        detections = detector.detect(image)
        detect_s.append(timer() - start)

        start = timer()
        objects = meter.measure(image, detections)
        measure_s.append(timer() - start)

        start = timer()
        sink.write(image, objects)
        write_s.append(timer() - start)

        detections_by_class.update(detection.object_class for detection in detections)

    if not detect_s:
        raise UserError("the video contains no image")
    return AnalysisReport(
        frame_count=len(detect_s),
        detections_by_class=detections_by_class,
        read_ms=_duration_ms(read_s),
        detect_ms=_duration_ms(detect_s),
        measure_ms=_duration_ms(measure_s),
        write_ms=_duration_ms(write_s),
    )


def _duration_ms(seconds: list[float]) -> Duration:
    milliseconds = np.array(seconds) * _MS_PER_S
    return Duration(mean=float(milliseconds.mean()), p95=float(np.percentile(milliseconds, 95)))
