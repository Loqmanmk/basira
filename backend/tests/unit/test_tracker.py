"""What ByteTrack adds: it follows objects that are partly hidden or briefly lost."""

import math

import numpy as np
import pytest
from numpy.typing import NDArray

from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import BoundingBox
from basira.infrastructure.vision.tracker import BotSortTracker

STILL = np.full((480, 640, 3), 128, dtype=np.uint8)


@pytest.fixture
def tracker() -> BotSortTracker:
    return BotSortTracker(
        new_object_confidence=0.4,
        keep_lost_images=30,
        max_match_cost=0.8,
        motion_compensation_width_px=320,
    )


def car(
    x_min: float = 0.4, confidence: float = 0.9, object_class: ObjectClass = ObjectClass.CAR
) -> Detection:
    box = BoundingBox(x_min=x_min, y_min=0.4, x_max=x_min + 0.15, y_max=0.7)
    return Detection(object_class=object_class, box=box, confidence=confidence)


def test_a_weak_detection_does_not_start_an_object(tracker: BotSortTracker) -> None:
    assert tracker.update(STILL, [car(confidence=0.2)]) == []
    assert tracker.update(STILL, [car(confidence=0.2)]) == []


def test_a_weak_detection_continues_a_known_object(tracker: BotSortTracker) -> None:
    number = tracker.update(STILL, [car()])[0].track_id
    tracker.update(STILL, [car()])

    [weak] = tracker.update(STILL, [car(confidence=0.15)])

    assert weak.track_id == number


def test_an_object_hidden_for_one_second_keeps_its_number(tracker: BotSortTracker) -> None:
    for _ in range(5):
        number = tracker.update(STILL, [car()])[0].track_id
    for _ in range(10):
        assert tracker.update(STILL, []) == []

    assert tracker.update(STILL, [car()])[0].track_id == number


def test_an_object_gone_for_long_gets_a_new_number(tracker: BotSortTracker) -> None:
    number = tracker.update(STILL, [car()])[0].track_id
    for _ in range(40):
        tracker.update(STILL, [])

    assert tracker.update(STILL, [car()])[0].track_id != number


def test_a_changing_name_does_not_change_the_number(tracker: BotSortTracker) -> None:
    """The model sometimes calls a bus a car. It is still the same danger."""
    number = tracker.update(STILL, [car()])[0].track_id

    [tracked] = tracker.update(STILL, [car(object_class=ObjectClass.BUS)])

    assert tracked.track_id == number
    assert tracked.detection.object_class is ObjectClass.BUS


def test_the_sway_of_walking_does_not_change_the_number(tracker: BotSortTracker) -> None:
    """Two steps per second move the image by 3% of its width to each side."""
    numbers = {
        tracker.update(STILL, [car(0.4 + 0.03 * math.sin(2 * math.pi * i / 5))])[0].track_id
        for i in range(50)
    }

    assert len(numbers) == 1


def street(offset_px: int, width: int = 640, height: int = 480) -> NDArray[np.uint8]:
    """A textured street seen by a camera that has turned by `offset_px` to the right."""
    rng = np.random.default_rng(0)
    wide = rng.integers(0, 256, (height // 8, (width + 400) // 8, 3), dtype=np.uint8)
    wide = np.repeat(np.repeat(wide, 8, axis=0), 8, axis=1)
    return np.ascontiguousarray(wide[:, offset_px : offset_px + width])


def test_an_object_keeps_its_number_while_the_camera_turns(tracker: BotSortTracker) -> None:
    """The person walks and the phone sways. A thin pole moves by more than its own width in the
    image between two frames, so its boxes do not overlap. The camera movement explains it."""
    numbers = set()
    for step in range(8):
        offset = 40 * step
        pole_left = (300 - offset) / 640
        pole = Detection(
            object_class=ObjectClass.POLE,
            box=BoundingBox(x_min=pole_left, y_min=0.2, x_max=pole_left + 0.04, y_max=0.9),
            confidence=0.9,
        )
        [tracked] = tracker.update(street(offset), [pole])
        numbers.add(tracked.track_id)

    assert len(numbers) == 1


def test_the_scene_moves_left_when_the_camera_turns_right(tracker: BotSortTracker) -> None:
    """32 pixels of 640 in each image: 5% of the width."""
    seen = [tracker.update(street(32 * i), [car()])[0].scene_x for i in range(5)]

    assert seen == pytest.approx([0, -0.05, -0.10, -0.15, -0.20], abs=0.005)
