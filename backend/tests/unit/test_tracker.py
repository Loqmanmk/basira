"""What ByteTrack adds: it follows objects that are partly hidden or briefly lost."""

import math

import pytest

from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import BoundingBox
from basira.infrastructure.vision.tracker import ByteTracker


@pytest.fixture
def tracker() -> ByteTracker:
    return ByteTracker(new_object_confidence=0.4, keep_lost_images=30, max_match_cost=0.8)


def car(
    x_min: float = 0.4, confidence: float = 0.9, object_class: ObjectClass = ObjectClass.CAR
) -> Detection:
    box = BoundingBox(x_min=x_min, y_min=0.4, x_max=x_min + 0.15, y_max=0.7)
    return Detection(object_class=object_class, box=box, confidence=confidence)


def test_a_weak_detection_does_not_start_an_object(tracker: ByteTracker) -> None:
    assert tracker.update([car(confidence=0.2)]) == []
    assert tracker.update([car(confidence=0.2)]) == []


def test_a_weak_detection_continues_a_known_object(tracker: ByteTracker) -> None:
    number = tracker.update([car()])[0].track_id
    tracker.update([car()])

    [weak] = tracker.update([car(confidence=0.15)])

    assert weak.track_id == number


def test_an_object_hidden_for_one_second_keeps_its_number(tracker: ByteTracker) -> None:
    for _ in range(5):
        number = tracker.update([car()])[0].track_id
    for _ in range(10):
        assert tracker.update([]) == []

    assert tracker.update([car()])[0].track_id == number


def test_an_object_gone_for_long_gets_a_new_number(tracker: ByteTracker) -> None:
    number = tracker.update([car()])[0].track_id
    for _ in range(40):
        tracker.update([])

    assert tracker.update([car()])[0].track_id != number


def test_a_changing_name_does_not_change_the_number(tracker: ByteTracker) -> None:
    """The model sometimes calls a bus a car. It is still the same danger."""
    number = tracker.update([car()])[0].track_id

    [tracked] = tracker.update([car(object_class=ObjectClass.BUS)])

    assert tracked.track_id == number
    assert tracked.detection.object_class is ObjectClass.BUS


def test_the_sway_of_walking_does_not_change_the_number(tracker: ByteTracker) -> None:
    """Two steps per second move the image by 3% of its width to each side."""
    numbers = {
        tracker.update([car(0.4 + 0.03 * math.sin(2 * math.pi * i / 5))])[0].track_id
        for i in range(50)
    }

    assert len(numbers) == 1
