import math

import pytest
from builders import box_in, tracked

from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import Zone


def test_distance_and_speed_can_be_unknown() -> None:
    car = tracked(ObjectClass.CAR, None)

    assert car.time_to_contact_s is None


@pytest.mark.parametrize("distance_m", [-1.0, math.nan, math.inf])
def test_impossible_distance_is_refused(distance_m: float) -> None:
    with pytest.raises(ValueError, match="distance"):
        tracked(ObjectClass.CAR, distance_m)


@pytest.mark.parametrize("closing_speed_mps", [math.nan, math.inf])
def test_impossible_speed_is_refused(closing_speed_mps: float) -> None:
    with pytest.raises(ValueError, match="speed"):
        tracked(ObjectClass.CAR, 5.0, closing_speed_mps=closing_speed_mps)


def test_time_to_contact_is_distance_divided_by_closing_speed() -> None:
    assert tracked(ObjectClass.CAR, 10.0, closing_speed_mps=4.0).time_to_contact_s == 2.5


@pytest.mark.parametrize("closing_speed_mps", [0.0, -3.0, None])
def test_no_time_to_contact_when_not_approaching(closing_speed_mps: float | None) -> None:
    car = tracked(ObjectClass.CAR, 10.0, closing_speed_mps=closing_speed_mps)

    assert car.time_to_contact_s is None


@pytest.mark.parametrize("confidence", [-0.1, 1.1, math.nan])
def test_impossible_confidence_is_refused(confidence: float) -> None:
    with pytest.raises(ValueError, match="confidence"):
        Detection(object_class=ObjectClass.CAR, box=box_in(Zone.LEFT), confidence=confidence)
