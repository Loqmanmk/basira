import math

import pytest

from basira.domain.geometry import BoundingBox, Zone, ZoneLimits

LIMITS = ZoneLimits(left=0.3, right=0.7)


def box_centered_on(center_x: float) -> BoundingBox:
    return BoundingBox(x_min=center_x - 0.1, y_min=0.0, x_max=center_x + 0.1, y_max=1.0)


@pytest.mark.parametrize(
    ("center_x", "zone"),
    [
        (0.1, Zone.LEFT),
        (0.29, Zone.LEFT),
        (0.31, Zone.CENTER),
        (0.69, Zone.CENTER),
        (0.71, Zone.RIGHT),
    ],
)
def test_zone_follows_the_center_of_the_box(center_x: float, zone: Zone) -> None:
    assert LIMITS.zone_of(box_centered_on(center_x)) is zone


@pytest.mark.parametrize(
    ("x_min", "x_max"), [(0.5, 0.5), (0.6, 0.4), (-0.1, 0.5), (0.5, 1.1), (math.nan, 0.5)]
)
def test_box_refuses_impossible_coordinates(x_min: float, x_max: float) -> None:
    with pytest.raises(ValueError, match="box"):
        BoundingBox(x_min=x_min, y_min=0.0, x_max=x_max, y_max=1.0)


@pytest.mark.parametrize(("left", "right"), [(0.7, 0.3), (0.5, 0.5), (0.0, 0.5), (0.5, 1.0)])
def test_zone_limits_must_leave_room_for_three_zones(left: float, right: float) -> None:
    with pytest.raises(ValueError, match="limits"):
        ZoneLimits(left=left, right=right)
