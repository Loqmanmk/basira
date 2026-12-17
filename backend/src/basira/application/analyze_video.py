"""Plays a recorded video through the whole chain, as if it were live."""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from basira.application.errors import UserError
from basira.application.ports import AnnotatedImageSink
from basira.application.process_frame import FrameProcessor
from basira.application.sampling import TimedImage
from basira.domain.alert import Alert
from basira.domain.detection import ObjectClass

_MS_PER_S = 1000


class VideoClock:
    """The time of the video. It ignores how long the processing takes."""

    def __init__(self) -> None:
        self._now_ms = 0

    def now_ms(self) -> int:
        return self._now_ms

    def move_to(self, time_ms: int) -> None:
        self._now_ms = time_ms


@dataclass(frozen=True, slots=True)
class Duration:
    mean: float
    p95: float
    """95% of the images took less than this."""


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    frame_count: int
    objects_by_class: Counter[ObjectClass]
    """Different objects, each counted once with its first name."""
    alerts: Sequence[Alert]
    steps_ms: dict[str, Duration]
    """Every step of the chain, then `total`. Reading and writing the files are not included."""


def analyze_video(
    images: Iterable[TimedImage],
    processor: FrameProcessor,
    sink: AnnotatedImageSink,
    clock: VideoClock,
) -> AnalysisReport:
    first_names: dict[int, ObjectClass] = {}
    alerts: list[Alert] = []
    steps_s: list[dict[str, float]] = []
    for timed in images:
        clock.move_to(timed.captured_at_ms)
        result = processor.process(timed.image, captured_at_ms=timed.captured_at_ms)
        sink.write(timed.image, result)

        steps_s.append({**result.step_s, "total": sum(result.step_s.values())})
        if result.alert is not None:
            alerts.append(result.alert)
        for item in result.objects:
            first_names.setdefault(item.tracked.track_id, item.tracked.object_class)

    if not steps_s:
        raise UserError("the video contains no image")
    return AnalysisReport(
        frame_count=len(steps_s),
        objects_by_class=Counter(first_names.values()),
        alerts=alerts,
        steps_ms={step: _duration_ms([times[step] for times in steps_s]) for step in steps_s[0]},
    )


def _duration_ms(seconds: list[float]) -> Duration:
    milliseconds = np.array(seconds) * _MS_PER_S
    return Duration(mean=float(milliseconds.mean()), p95=float(np.percentile(milliseconds, 95)))
