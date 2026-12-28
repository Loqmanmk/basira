"""How a box grows and moves sideways, once the movement of the camera is removed."""

from collections.abc import Callable

import pytest

from basira.application.box_motion import BoxFollower, BoxMotion
from basira.domain.geometry import BoundingBox


def box(x_min: float, x_max: float, height: float = 0.3) -> BoundingBox:
    return BoundingBox(x_min=max(x_min, 0.0), y_min=0.5, x_max=min(x_max, 1.0), y_max=0.5 + height)


def follow(
    box_at: Callable[[float], BoundingBox],
    scene_at: Callable[[float], float] = lambda _: 0.0,
    images: int = 8,
) -> BoxMotion:
    follower = BoxFollower(window_ms=1000, min_measures=4, min_span_ms=300, edge_margin=0.02)
    motion = BoxMotion(growth_per_s=None, sideways_per_s=None)
    for index in range(images):
        seconds = index / 10
        motion = follower.update(
            1, box_at(seconds), scene_x=scene_at(seconds), now_ms=round(seconds * 1000)
        )
    return motion


def test_nothing_is_measured_from_too_few_images() -> None:
    assert follow(lambda _: box(0.4, 0.6), images=3) == BoxMotion(None, None)


def test_a_still_box_does_not_move() -> None:
    motion = follow(lambda _: box(0.4, 0.6))

    assert motion.growth_per_s == pytest.approx(0)
    assert motion.sideways_per_s == pytest.approx(0)


def test_a_box_that_grows_does_not_move_sideways() -> None:
    motion = follow(lambda s: box(0.4 - 0.05 * s, 0.6 + 0.05 * s, 0.3 + 0.15 * s))

    assert motion.growth_per_s == pytest.approx(0.4, abs=0.1)
    assert motion.sideways_per_s == 0


def test_a_box_must_grow_in_both_directions() -> None:
    """A car half hidden by a passer-by changes in height only."""
    assert follow(lambda s: box(0.4, 0.6, 0.2 + 0.2 * s)).growth_per_s == pytest.approx(0)


@pytest.mark.parametrize("speed", [0.4, -0.4])
def test_the_sign_tells_the_side_it_moves_to(speed: float) -> None:
    motion = follow(lambda s: box(0.4 + speed * s, 0.6 + speed * s))

    assert motion.sideways_per_s == pytest.approx(speed)


def test_the_movement_of_the_camera_is_removed() -> None:
    """The person turns: a parked car slides across the image with everything else."""
    motion = follow(lambda s: box(0.6 - 0.5 * s, 0.8 - 0.5 * s), scene_at=lambda s: -0.5 * s)

    assert motion.sideways_per_s == pytest.approx(0)


def test_the_camera_is_removed_for_a_car_cut_by_the_image_too() -> None:
    """Only the left side of this parked car is visible while the person turns."""
    motion = follow(lambda s: box(0.9 - 0.5 * s, 1.6 - 0.5 * s), scene_at=lambda s: -0.5 * s)

    assert motion.sideways_per_s == pytest.approx(0)


def test_a_side_cut_by_the_image_is_not_used() -> None:
    """The car enters from the right: its right side stays at the edge, but it does move."""
    motion = follow(lambda s: box(0.9 - 0.6 * s, 1.5 - 0.6 * s))

    assert motion.sideways_per_s == pytest.approx(-0.6)


def test_a_box_cut_on_both_sides_has_no_sideways_speed() -> None:
    assert follow(lambda _: box(0.0, 1.0)).sideways_per_s is None


def test_one_wrong_box_barely_changes_the_speed() -> None:
    motion = follow(lambda s: box(0.4, 0.95) if s == 0.4 else box(0.4 + 0.3 * s, 0.6 + 0.3 * s))

    assert motion.sideways_per_s == pytest.approx(0.3, abs=0.05)


def test_an_object_that_left_is_forgotten() -> None:
    follower = BoxFollower(window_ms=1000, min_measures=4, min_span_ms=300, edge_margin=0.02)
    follower.update(1, box(0.4, 0.6), scene_x=0, now_ms=0)
    follower.update(2, box(0.4, 0.6), scene_x=0, now_ms=1001)

    assert follower.remembered_objects == 1
