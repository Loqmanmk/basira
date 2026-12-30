"""The whole chain with fake models: from what the camera sees to the alert."""

import threading
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeClock, FakeDepthEstimator, FakeDetector, FakeTracker

from basira.application.frame_result import FrameResult
from basira.application.ports import DepthMap, Image
from basira.application.process_frame import FrameProcessor
from basira.application.surroundings import Nearby
from basira.bootstrap import build_frame_processor
from basira.domain.calibration import DistanceCorrection
from basira.domain.detection import Detection, ObjectClass, TrackedDetection
from basira.domain.geometry import BoundingBox, Zone
from basira.domain.hazard import RiskLevel
from basira.infrastructure.settings import load_distance_settings, load_risk_settings

CONFIG_DIR = Path(__file__).parents[2] / "config"
IMAGE = np.zeros((72, 128, 3), dtype=np.uint8)
FRAME_MS = 100


def seen(object_class: ObjectClass, center_x: float = 0.5, size: float = 0.2) -> Detection:
    box = BoundingBox(
        x_min=center_x - size / 2, y_min=0.6 - size, x_max=center_x + size / 2, y_max=0.6 + size
    )
    return Detection(object_class=object_class, box=box, confidence=0.9)


class Street:
    """Lets a test decide what is seen and how far it is, image after image."""

    def __init__(
        self, correction: DistanceCorrection | None = None, frame_ms: int = FRAME_MS
    ) -> None:
        self.frame_ms = frame_ms
        self.detector = FakeDetector()
        self.depth = FakeDepthEstimator()
        self.clock = FakeClock()
        self.processor: FrameProcessor = build_frame_processor(
            detector=self.detector,
            tracker=FakeTracker(),
            estimator=self.depth,
            risk=load_risk_settings(CONFIG_DIR / "risk.yaml"),
            distance=load_distance_settings(CONFIG_DIR / "distance.yaml"),
            correction=correction,
            clock=self.clock,
        )

    def next_image(self, distance_m: float, *detections: Detection) -> FrameResult:
        self.detector.detections = list(detections)
        self.depth.distance_m = distance_m
        result = self.processor.process(IMAGE, captured_at_ms=self.clock.time_ms)
        self.clock.time_ms += self.frame_ms
        return result


def test_a_fast_car_becomes_one_urgent_alert() -> None:
    street = Street()

    results = [
        street.next_image(30 - 0.8 * i, seen(ObjectClass.CAR, 0.2, size=1.8 / (30 - 0.8 * i)))
        for i in range(30)
    ]

    alerts = [result.alert for result in results if result.alert is not None]
    assert [(alert.level, alert.zone) for alert in alerts] == [(RiskLevel.URGENT, Zone.LEFT)]
    distance_m = alerts[0].distance_m
    assert distance_m is not None
    assert 24 < distance_m < 28, "about 3.5 seconds before contact at 8 m/s"


def test_a_car_that_does_not_grow_is_not_approaching() -> None:
    """The depth model sees it 8 m/s closer, but its size in the image does not change."""
    street = Street()

    results = [street.next_image(30 - 0.8 * i, seen(ObjectClass.CAR, 0.2)) for i in range(28)]

    assert [r.alert for r in results if r.alert and r.alert.level is RiskLevel.URGENT] == []


def test_a_car_that_crosses_close_in_front_is_urgent() -> None:
    street = Street()

    results = [street.next_image(4.0, seen(ObjectClass.CAR, 0.85 - 0.05 * i)) for i in range(10)]

    first = next(result.alert for result in results if result.alert is not None)
    assert first.level is RiskLevel.URGENT


def test_a_fast_crossing_is_said_before_the_car_has_passed() -> None:
    """Seen in Beni Mellal: a car crossed the whole image in 0.7 s."""
    street = Street()

    alerts = [
        street.next_image(4.0, seen(ObjectClass.CAR, 0.89 - 0.09 * i)).alert for i in range(4)
    ]

    assert [alert.level for alert in alerts if alert is not None] == [RiskLevel.URGENT]


def test_a_person_who_fills_the_image_is_close_whatever_the_depth_says() -> None:
    street = Street()

    for _ in range(3):
        result = street.next_image(6.0, seen(ObjectClass.PERSON, size=0.4))

    assert result.alert is not None
    assert result.alert.level is RiskLevel.WARNING
    assert result.alert.distance_m == pytest.approx(2.87, abs=0.01)


def test_walking_past_a_parked_car_is_said_once_without_alarm() -> None:
    street = Street()

    results = [street.next_image(6 - 0.14 * i, seen(ObjectClass.CAR, 0.85)) for i in range(35)]

    [alert] = [result.alert for result in results if result.alert is not None]
    assert (alert.level, alert.zone) == (RiskLevel.INFORMATION, Zone.RIGHT)


def test_each_result_tells_what_is_around() -> None:
    street = Street()

    for _ in range(3):
        result = street.next_image(5.0, seen(ObjectClass.PERSON, 0.1))

    assert result.alert is None, "too far to speak without being asked"
    assert result.around == [Nearby(ObjectClass.PERSON, Zone.LEFT, 5.0)]


def test_each_object_comes_with_its_confirmed_level() -> None:
    street = Street()

    for _ in range(3):
        result = street.next_image(1.0, seen(ObjectClass.POLE), seen(ObjectClass.POLE, 0.1))

    left, center = sorted(result.objects, key=lambda item: item.tracked.box.center_x)
    assert left.tracked.box.center_x == pytest.approx(0.1)
    assert left.level is RiskLevel.IGNORE
    assert center.level is RiskLevel.URGENT


def test_the_correction_of_the_phone_changes_the_decision() -> None:
    """At a raw distance of 6 m, a pole that is really at 3 m must be announced."""
    without, corrected = Street(), Street(DistanceCorrection(scale=0.5, offset_m=0.0))

    silent = [without.next_image(6.0, seen(ObjectClass.POLE)).alert for _ in range(5)]
    spoken = [corrected.next_image(6.0, seen(ObjectClass.POLE)).alert for _ in range(5)]

    assert silent == [None] * 5
    assert any(alert is not None for alert in spoken)


def test_every_step_is_timed() -> None:
    result = Street().next_image(5.0, seen(ObjectClass.CAR))

    assert list(result.step_s) == ["detect", "track_and_distance", "risk"]
    assert all(seconds >= 0 for seconds in result.step_s.values())


def _processor_with(
    tracker: FakeTracker,
    depth: FakeDepthEstimator,
    detections: Sequence[Detection] = (seen(ObjectClass.CAR),),
) -> FrameProcessor:
    return build_frame_processor(
        detector=FakeDetector(detections),
        tracker=tracker,
        estimator=depth,
        risk=load_risk_settings(CONFIG_DIR / "risk.yaml"),
        distance=load_distance_settings(CONFIG_DIR / "distance.yaml"),
        correction=None,
        clock=FakeClock(),
    )


def test_tracking_and_depth_work_at_the_same_time() -> None:
    """They do not need each other, and waiting for both in turn makes every alert later."""
    # Each side waits for the other one: in turn, the first would wait for nothing and fail.
    meeting = threading.Barrier(2, timeout=5)

    class MeetingTracker(FakeTracker):
        def update(self, image: Image, detections: Sequence[Detection]) -> list[TrackedDetection]:
            meeting.wait()
            return super().update(image, detections)

    class MeetingDepth(FakeDepthEstimator):
        def estimate(self, image: Image) -> DepthMap:
            meeting.wait()
            return super().estimate(image)

    result = _processor_with(MeetingTracker(), MeetingDepth(5.0)).process(IMAGE, captured_at_ms=0)

    assert [item.tracked.distance_m for item in result.objects] == [5.0]


def test_a_failing_tracker_is_never_hidden() -> None:
    class BrokenTracker(FakeTracker):
        def update(self, image: Image, detections: Sequence[Detection]) -> list[TrackedDetection]:
            raise RuntimeError("tracker stopped")

    with pytest.raises(RuntimeError, match="tracker stopped"):
        _processor_with(BrokenTracker(), FakeDepthEstimator()).process(IMAGE, captured_at_ms=0)


def test_an_empty_street_needs_no_depth() -> None:
    class NoDepth(FakeDepthEstimator):
        def estimate(self, image: Image) -> DepthMap:
            raise AssertionError("nothing to measure")

    processor = _processor_with(FakeTracker(), NoDepth(), detections=[])

    assert processor.process(IMAGE, captured_at_ms=0).objects == []


def test_an_empty_street_is_silent() -> None:
    result = Street().next_image(5.0)

    assert result.objects == []
    assert result.alert is None


class LeftNearRightFar:
    """The left half of the image is at 2 m, the right half at 8 m."""

    def estimate(self, image: Image) -> DepthMap:
        depth = np.full(image.shape[:2], 8.0, dtype=np.float32)
        depth[:, : image.shape[1] // 2] = 2.0
        return depth


def test_each_object_keeps_its_own_distance() -> None:
    street = Street()
    street.processor = build_frame_processor(
        detector=street.detector,
        tracker=FakeTracker(),
        estimator=LeftNearRightFar(),
        risk=load_risk_settings(CONFIG_DIR / "risk.yaml"),
        distance=load_distance_settings(CONFIG_DIR / "distance.yaml"),
        correction=None,
        clock=street.clock,
    )

    for _ in range(6):
        result = street.next_image(0.0, seen(ObjectClass.CAR, 0.2), seen(ObjectClass.CAR, 0.8))

    distances = sorted(
        (item.tracked.box.center_x, item.tracked.distance_m) for item in result.objects
    )
    assert [distance for _, distance in distances] == [pytest.approx(2.0), pytest.approx(8.0)]


def test_a_speed_is_trusted_only_after_half_a_second() -> None:
    """Early speeds come from too few measures: on stock videos they made most false alerts."""
    street = Street()

    results = [
        street.next_image(12 - 0.8 * i, seen(ObjectClass.CAR, 0.3, size=1.2 / (12 - 0.8 * i)))
        for i in range(12)
    ]

    first_alert = next(result for result in results if result.alert is not None)
    assert 500 <= first_alert.captured_at_ms <= 700


def test_a_fast_phone_still_waits_half_a_second_for_a_speed() -> None:
    """At 20 images per second, 6 measures take only 250 ms: the time limit must hold too."""
    street = Street(frame_ms=50)

    results = [
        street.next_image(12 - 0.4 * i, seen(ObjectClass.CAR, 0.3, size=0.9 / (12 - 0.4 * i)))
        for i in range(24)
    ]

    first_alert = next(result for result in results if result.alert is not None)
    assert first_alert.captured_at_ms >= 500
