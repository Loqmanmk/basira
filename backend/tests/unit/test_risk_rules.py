from dataclasses import replace

import pytest
from builders import tracked

from basira.domain.detection import VEHICLES, ObjectClass
from basira.domain.geometry import BoundingBox, Zone
from basira.domain.hazard import RiskLevel
from basira.domain.risk.rules import (
    ApproachingVehicleRule,
    ComingCloserRule,
    CrossingVehicleRule,
    InformationRule,
    ObstacleRule,
    Threshold,
)

APPROACHING = ApproachingVehicleRule(
    min_closing_speed_mps=2.0,
    max_closing_speed_mps=30.0,
    side_edge_margin=0.02,
    side_edge_max_width=0.5,
    min_growth_per_s=0.1,
    time_to_contact_s=Threshold(enter=3.0, exit=4.0),
)
CROSSING = CrossingVehicleRule(min_sideways_per_s=0.3, distance_m=Threshold(enter=5.0, exit=6.0))
COMING = ComingCloserRule(
    object_classes=frozenset({ObjectClass.PERSON, ObjectClass.MOTORCYCLE}),
    min_growth_per_s=0.2,
    distance_m=Threshold(enter=4.5, exit=5.0),
)
OBSTACLE = ObstacleRule(
    object_classes=frozenset({ObjectClass.POLE}),
    urgent_distance_m=Threshold(enter=1.5, exit=1.8),
    warning_distance_m=Threshold(enter=5.0, exit=5.5),
    warn_when_distance_unknown=True,
)
INFORMATION = InformationRule(
    object_classes=frozenset({ObjectClass.CROSSWALK}),
    zones=frozenset({Zone.CENTER}),
    distance_m=Threshold(enter=5.0, exit=5.5),
)


def test_threshold_is_easier_to_keep_than_to_cross() -> None:
    threshold = Threshold(enter=1.5, exit=1.8)

    assert threshold.is_met(1.49, already_met=False)
    assert not threshold.is_met(1.6, already_met=False)
    assert threshold.is_met(1.6, already_met=True)
    assert not threshold.is_met(1.81, already_met=True)


@pytest.mark.parametrize(("enter", "exit_"), [(2.0, 1.0), (0.0, 1.0), (-1.0, 1.0)])
def test_threshold_refuses_limits_in_the_wrong_order(enter: float, exit_: float) -> None:
    with pytest.raises(ValueError, match="threshold"):
        Threshold(enter=enter, exit=exit_)


class TestApproachingVehicle:
    @pytest.mark.parametrize("vehicle", sorted(VEHICLES))
    @pytest.mark.parametrize("zone", list(Zone))
    def test_urgent_under_three_seconds_in_any_zone(self, vehicle: ObjectClass, zone: Zone) -> None:
        obj = tracked(vehicle, 10.0, closing_speed_mps=4.0)

        assert APPROACHING.assess(obj, zone, RiskLevel.IGNORE) is RiskLevel.URGENT

    def test_ignored_when_contact_is_far_in_time(self) -> None:
        obj = tracked(ObjectClass.CAR, 20.0, closing_speed_mps=4.0)

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_walking_towards_a_parked_car_is_not_an_approaching_car(self) -> None:
        obj = tracked(ObjectClass.CAR, 3.0, closing_speed_mps=1.4)

        assert APPROACHING.assess(obj, Zone.LEFT, RiskLevel.IGNORE) is RiskLevel.IGNORE

    @pytest.mark.parametrize(("distance_m", "speed"), [(None, 4.0), (4.0, None)])
    def test_ignored_when_a_measure_is_missing(
        self, distance_m: float | None, speed: float | None
    ) -> None:
        obj = tracked(ObjectClass.CAR, distance_m, closing_speed_mps=speed)

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_stays_urgent_until_the_exit_limit(self) -> None:
        obj = tracked(ObjectClass.CAR, 14.0, closing_speed_mps=4.0)

        assert APPROACHING.assess(obj, Zone.LEFT, RiskLevel.WARNING) is RiskLevel.IGNORE
        assert APPROACHING.assess(obj, Zone.LEFT, RiskLevel.URGENT) is RiskLevel.URGENT

    @pytest.mark.parametrize(
        ("x_min", "x_max"), [(0.0, 0.3), (0.015, 0.3), (0.7, 1.0), (0.7, 0.99)], ids=str
    )
    def test_a_vehicle_cut_by_a_side_of_the_image_is_ignored(
        self, x_min: float, x_max: float
    ) -> None:
        """A car that enters the image grows as more of it appears, which looks like an approach."""
        obj = replace(
            tracked(ObjectClass.CAR, 10.0, closing_speed_mps=8.0),
            box=BoundingBox(x_min=x_min, y_min=0.4, x_max=x_max, y_max=0.7),
        )

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    @pytest.mark.parametrize(("x_min", "x_max"), [(0.0, 0.6), (0.45, 1.0)], ids=str)
    def test_a_wide_vehicle_touching_a_side_still_counts(self, x_min: float, x_max: float) -> None:
        """A car that fills more than half of the image is not entering it: it is right in front."""
        obj = replace(
            tracked(ObjectClass.CAR, 3.5, closing_speed_mps=3.4),
            box=BoundingBox(x_min=x_min, y_min=0.3, x_max=x_max, y_max=1.0),
        )

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.URGENT

    def test_a_vehicle_cut_only_by_the_bottom_still_counts(self) -> None:
        """A car very close in front often fills the bottom of the image."""
        obj = replace(
            tracked(ObjectClass.CAR, 4.0, closing_speed_mps=4.0),
            box=BoundingBox(x_min=0.2, y_min=0.3, x_max=0.8, y_max=1.0),
        )

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.URGENT

    @pytest.mark.parametrize("speed", [30.1, 52.7])
    def test_an_impossible_speed_is_ignored(self, speed: float) -> None:
        """Faster than 108 km/h, on a city pavement, is a measurement error."""
        obj = tracked(ObjectClass.CAR, 20.0, closing_speed_mps=speed)

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_a_person_is_not_a_vehicle(self) -> None:
        obj = tracked(ObjectClass.PERSON, 4.0, closing_speed_mps=4.0)

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE


class TestObstacle:
    @pytest.mark.parametrize(
        ("distance_m", "held", "expected"),
        [
            (1.4, RiskLevel.IGNORE, RiskLevel.URGENT),
            (1.6, RiskLevel.WARNING, RiskLevel.WARNING),
            (1.6, RiskLevel.URGENT, RiskLevel.URGENT),
            (3.0, RiskLevel.IGNORE, RiskLevel.WARNING),
            (5.2, RiskLevel.IGNORE, RiskLevel.IGNORE),
            (5.2, RiskLevel.WARNING, RiskLevel.WARNING),
            (6.0, RiskLevel.WARNING, RiskLevel.IGNORE),
            (None, RiskLevel.URGENT, RiskLevel.WARNING),
        ],
    )
    def test_level_in_the_center(
        self, distance_m: float | None, held: RiskLevel, expected: RiskLevel
    ) -> None:
        obj = tracked(ObjectClass.POLE, distance_m)

        assert OBSTACLE.assess(obj, Zone.CENTER, held) is expected

    @pytest.mark.parametrize("zone", [Zone.LEFT, Zone.RIGHT])
    @pytest.mark.parametrize("distance_m", [1.0, None])
    def test_ignored_on_the_sides(self, zone: Zone, distance_m: float | None) -> None:
        obj = tracked(ObjectClass.POLE, distance_m)

        assert OBSTACLE.assess(obj, zone, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_unknown_distance_can_be_configured_as_silent(self) -> None:
        rule = ObstacleRule(
            object_classes=frozenset({ObjectClass.PERSON}),
            urgent_distance_m=Threshold(enter=1.5, exit=1.8),
            warning_distance_m=Threshold(enter=2.0, exit=2.3),
            warn_when_distance_unknown=False,
        )

        level = rule.assess(tracked(ObjectClass.PERSON, None), Zone.CENTER, RiskLevel.IGNORE)

        assert level is RiskLevel.IGNORE

    def test_other_classes_are_ignored(self) -> None:
        obj = tracked(ObjectClass.CROSSWALK, 1.0)

        assert OBSTACLE.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE


class TestInformation:
    @pytest.mark.parametrize(
        ("object_class", "distance_m", "zone", "expected"),
        [
            (ObjectClass.CROSSWALK, 4.0, Zone.CENTER, RiskLevel.INFORMATION),
            (ObjectClass.CROSSWALK, 6.0, Zone.CENTER, RiskLevel.IGNORE),
            (ObjectClass.CROSSWALK, None, Zone.CENTER, RiskLevel.IGNORE),
            (ObjectClass.CROSSWALK, 4.0, Zone.LEFT, RiskLevel.IGNORE),
            (ObjectClass.CAR, 4.0, Zone.CENTER, RiskLevel.IGNORE),
        ],
    )
    def test_level(
        self,
        object_class: ObjectClass,
        distance_m: float | None,
        zone: Zone,
        expected: RiskLevel,
    ) -> None:
        obj = tracked(object_class, distance_m)

        assert INFORMATION.assess(obj, zone, RiskLevel.IGNORE) is expected

    def test_kept_until_the_exit_limit(self) -> None:
        obj = tracked(ObjectClass.CROSSWALK, 5.2)

        level = INFORMATION.assess(obj, Zone.CENTER, RiskLevel.INFORMATION)

        assert level is RiskLevel.INFORMATION


class TestVehicleThatDoesNotGrow:
    """Its measured distance falls, but its size does not change: the measure is wrong."""

    @pytest.mark.parametrize("growth", [0.0, 0.09, -0.3, None])
    def test_it_is_not_approaching(self, growth: float | None) -> None:
        obj = tracked(ObjectClass.CAR, 10.0, closing_speed_mps=8.0, growth_per_s=growth)

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_enough_growth_confirms_the_approach(self) -> None:
        obj = tracked(ObjectClass.CAR, 10.0, closing_speed_mps=8.0, growth_per_s=0.1)

        assert APPROACHING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.URGENT


class TestCrossingVehicle:
    @pytest.mark.parametrize(
        ("zone", "speed"),
        [
            (Zone.RIGHT, -0.3),
            (Zone.LEFT, 0.3),
            (Zone.CENTER, 0.3),
            (Zone.CENTER, -0.3),
        ],
    )
    def test_a_close_vehicle_that_cuts_the_path_is_urgent(self, zone: Zone, speed: float) -> None:
        obj = tracked(ObjectClass.CAR, 4.0, sideways_per_s=speed)

        assert CROSSING.assess(obj, zone, RiskLevel.IGNORE) is RiskLevel.URGENT

    @pytest.mark.parametrize(("zone", "speed"), [(Zone.RIGHT, 0.6), (Zone.LEFT, -0.6)])
    def test_a_vehicle_that_leaves_the_path_is_ignored(self, zone: Zone, speed: float) -> None:
        """Also what a parked car does when the person walks past it."""
        obj = tracked(ObjectClass.CAR, 4.0, sideways_per_s=speed)

        assert CROSSING.assess(obj, zone, RiskLevel.IGNORE) is RiskLevel.IGNORE

    @pytest.mark.parametrize("speed", [0.29, 0.0, None])
    def test_a_slow_vehicle_is_ignored(self, speed: float | None) -> None:
        obj = tracked(ObjectClass.CAR, 4.0, sideways_per_s=speed)

        assert CROSSING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    @pytest.mark.parametrize("distance_m", [5.0, None])
    def test_a_far_or_unmeasured_vehicle_is_ignored(self, distance_m: float | None) -> None:
        obj = tracked(ObjectClass.CAR, distance_m, sideways_per_s=0.6)

        assert CROSSING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_it_stays_urgent_until_it_is_clearly_further(self) -> None:
        obj = tracked(ObjectClass.CAR, 5.5, sideways_per_s=0.6)

        assert CROSSING.assess(obj, Zone.CENTER, RiskLevel.URGENT) is RiskLevel.URGENT

    def test_a_person_who_crosses_is_not_a_vehicle(self) -> None:
        obj = tracked(ObjectClass.PERSON, 3.0, sideways_per_s=0.6)

        assert CROSSING.assess(obj, Zone.CENTER, RiskLevel.IGNORE) is RiskLevel.IGNORE


class TestComingCloser:
    """Somebody who will pass very close. On a side, they are a warning before they are near."""

    @pytest.mark.parametrize("zone", list(Zone))
    @pytest.mark.parametrize("who", [ObjectClass.PERSON, ObjectClass.MOTORCYCLE])
    def test_somebody_who_comes_is_a_warning_in_any_zone(
        self, who: ObjectClass, zone: Zone
    ) -> None:
        obj = tracked(who, 4.0, growth_per_s=0.3)

        assert COMING.assess(obj, zone, RiskLevel.IGNORE) is RiskLevel.WARNING

    @pytest.mark.parametrize("growth", [None, -0.3, 0.0, 0.19])
    def test_somebody_who_stays_or_leaves_is_ignored(self, growth: float | None) -> None:
        obj = tracked(ObjectClass.PERSON, 3.0, growth_per_s=growth)

        assert COMING.assess(obj, Zone.LEFT, RiskLevel.IGNORE) is RiskLevel.IGNORE

    @pytest.mark.parametrize("distance_m", [None, 4.6])
    def test_somebody_far_or_not_measured_is_ignored(self, distance_m: float | None) -> None:
        obj = tracked(ObjectClass.PERSON, distance_m, growth_per_s=0.5)

        assert COMING.assess(obj, Zone.LEFT, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_other_objects_are_ignored(self) -> None:
        obj = tracked(ObjectClass.CAR, 3.0, growth_per_s=0.5)

        assert COMING.assess(obj, Zone.LEFT, RiskLevel.IGNORE) is RiskLevel.IGNORE

    def test_stays_a_warning_until_the_exit_limit(self) -> None:
        obj = tracked(ObjectClass.PERSON, 4.8, growth_per_s=0.3)

        assert COMING.assess(obj, Zone.LEFT, RiskLevel.INFORMATION) is RiskLevel.IGNORE
        assert COMING.assess(obj, Zone.LEFT, RiskLevel.WARNING) is RiskLevel.WARNING
