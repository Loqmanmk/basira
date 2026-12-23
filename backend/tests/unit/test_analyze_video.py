from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from builders import detected
from fakes import FakeDepthEstimator, FakeDetector, FakeSink, FakeTracker

from basira.application.analyze_video import VideoClock, analyze_video
from basira.application.errors import UserError
from basira.application.process_frame import FrameProcessor
from basira.application.sampling import TimedImage
from basira.bootstrap import build_frame_processor
from basira.domain.detection import ObjectClass
from basira.infrastructure.settings import load_distance_settings, load_risk_settings

CONFIG_DIR = Path(__file__).parents[2] / "config"


def processor(clock: VideoClock, distance_m: float = 1.0) -> FrameProcessor:
    return build_frame_processor(
        detector=FakeDetector([detected(ObjectClass.POLE), detected(ObjectClass.PERSON)]),
        tracker=FakeTracker(),
        estimator=FakeDepthEstimator(distance_m),
        risk=load_risk_settings(CONFIG_DIR / "risk.yaml"),
        distance=load_distance_settings(CONFIG_DIR / "distance.yaml"),
        correction=None,
        clock=clock,
    )


def images(count: int) -> Iterator[TimedImage]:
    for index in range(count):
        yield TimedImage(index * 100, np.full((4, 4, 3), index, dtype=np.uint8))


def test_every_image_is_written_with_its_result() -> None:
    clock = VideoClock()
    sink = FakeSink()

    report = analyze_video(images(3), processor(clock), sink, clock)

    assert [int(image[0, 0, 0]) for image, _ in sink.written] == [0, 1, 2]
    assert [result.captured_at_ms for _, result in sink.written] == [0, 100, 200]
    assert report.frame_count == 3
    assert report.objects_by_class == {ObjectClass.POLE: 1, ObjectClass.PERSON: 1}


def test_the_alerts_are_kept_in_order() -> None:
    clock = VideoClock()

    report = analyze_video(images(3), processor(clock), FakeSink(), clock)

    assert [(alert.object_class, alert.captured_at_ms) for alert in report.alerts] == [
        (ObjectClass.POLE, 100),
        (ObjectClass.PERSON, 200),
    ]


def test_the_clock_follows_the_video() -> None:
    """Otherwise every alert would look too old, and be dropped."""
    clock = VideoClock()

    analyze_video(images(3), processor(clock), FakeSink(), clock)

    assert clock.now_ms() == 200


def test_each_step_and_the_total_are_timed() -> None:
    clock = VideoClock()

    report = analyze_video(images(2), processor(clock), FakeSink(), clock)

    assert list(report.steps_ms) == ["detect", "track_and_distance", "risk", "total"]
    total = report.steps_ms["total"].mean
    assert total == pytest.approx(
        sum(duration.mean for step, duration in report.steps_ms.items() if step != "total")
    )


def test_a_video_without_images_is_an_error() -> None:
    clock = VideoClock()

    with pytest.raises(UserError, match="no image"):
        analyze_video(images(0), processor(clock), FakeSink(), clock)
