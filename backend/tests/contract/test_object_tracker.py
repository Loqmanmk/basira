"""What every ObjectTracker must respect, with objects that move like in the street."""

from collections.abc import Callable

import numpy as np
import pytest
from fakes import FakeTracker

from basira.application.ports import ObjectTracker
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import BoundingBox
from basira.infrastructure.vision.tracker import BotSortTracker

# An image without texture: the camera compensation finds no movement in it.
STILL = np.full((480, 640, 3), 128, dtype=np.uint8)


def bot_sort_tracker() -> ObjectTracker:
    return BotSortTracker(
        new_object_confidence=0.4,
        keep_lost_images=30,
        max_match_cost=0.8,
        motion_compensation_width_px=320,
    )


@pytest.fixture(params=[FakeTracker, bot_sort_tracker], ids=["fake", "bot_sort"])
def build_tracker(request: pytest.FixtureRequest) -> Callable[[], ObjectTracker]:
    build: Callable[[], ObjectTracker] = request.param
    return build


def car(x_min: float, confidence: float = 0.9) -> Detection:
    box = BoundingBox(x_min=x_min, y_min=0.4, x_max=x_min + 0.15, y_max=0.7)
    return Detection(object_class=ObjectClass.CAR, box=box, confidence=confidence)


def test_a_new_object_is_reported_at_once(build_tracker: Callable[[], ObjectTracker]) -> None:
    """The risk engine already waits for several sightings. Waiting twice would cost time."""
    tracker = build_tracker()
    tracker.update(STILL, [])

    [tracked] = tracker.update(STILL, [car(0.1)])

    assert tracked.detection == car(0.1)


def test_a_moving_object_keeps_its_number(build_tracker: Callable[[], ObjectTracker]) -> None:
    tracker = build_tracker()

    numbers = {tracker.update(STILL, [car(0.1 + 0.02 * i)])[0].track_id for i in range(20)}

    assert len(numbers) == 1


def test_two_objects_have_two_numbers(build_tracker: Callable[[], ObjectTracker]) -> None:
    tracker = build_tracker()

    seen = [
        {item.track_id for item in tracker.update(STILL, [car(0.1), car(0.1 + 0.05 * i + 0.2)])}
        for i in range(5)
    ]

    assert all(len(numbers) == 2 for numbers in seen)
    assert len(set.union(*seen)) == 2


def test_a_still_camera_has_a_still_scene(build_tracker: Callable[[], ObjectTracker]) -> None:
    tracker = build_tracker()

    seen = [tracker.update(STILL, [car(0.1)])[0].scene_x for _ in range(5)]

    assert seen == [0.0] * 5


def test_nothing_seen_gives_nothing(build_tracker: Callable[[], ObjectTracker]) -> None:
    tracker = build_tracker()
    tracker.update(STILL, [car(0.1)])

    assert tracker.update(STILL, []) == []


def test_sessions_do_not_share_their_memory(build_tracker: Callable[[], ObjectTracker]) -> None:
    first, second = build_tracker(), build_tracker()
    number = first.update(STILL, [car(0.1)])[0].track_id
    second.update(STILL, [car(0.6)])
    second.update(STILL, [car(0.6), car(0.1)])

    assert first.update(STILL, [car(0.1)])[0].track_id == number
    assert len(first.update(STILL, [car(0.1)])) == 1
