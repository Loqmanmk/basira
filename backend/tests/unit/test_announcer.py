"""Scenarios from the street, played with the real config and a fake clock."""

from collections.abc import Callable
from pathlib import Path

import pytest
from builders import tracked
from fakes import FakeClock

from basira.application.announcer import Announcer
from basira.bootstrap import build_announcer
from basira.domain.alert import Alert
from basira.domain.detection import ObjectClass, TrackedObject
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel
from basira.infrastructure.settings import load_risk_settings

FRAME_MS = 100
MAX_AGE_MS = 700
Scene = Callable[[float], list[TrackedObject]]
"""The objects in view after a number of seconds."""


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def announcer(clock: FakeClock) -> Announcer:
    settings = load_risk_settings(Path(__file__).parents[2] / "config" / "risk.yaml")
    return build_announcer(settings, clock)


def play(announcer: Announcer, clock: FakeClock, scene: Scene, *, seconds: float) -> list[Alert]:
    """Run the scene at 10 frames per second and return everything that was announced."""
    start_ms = clock.now_ms()
    alerts = []
    for elapsed_ms in range(0, round(seconds * 1000), FRAME_MS):
        clock.time_ms = start_ms + elapsed_ms
        alert = announcer.decide(scene(elapsed_ms / 1000), captured_at_ms=clock.time_ms).alert
        if alert is not None:
            alerts.append(alert)
    clock.time_ms = start_ms + round(seconds * 1000)
    return alerts


def test_approaching_car_is_urgent_and_announced_once(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.CAR, 30 - 8 * t, closing_speed_mps=8.0, zone=Zone.LEFT)]

    alerts = play(announcer, clock, scene, seconds=3.5)

    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.object_class is ObjectClass.CAR
    assert alert.level is RiskLevel.URGENT
    assert alert.zone is Zone.LEFT
    assert alert.distance_m is not None
    assert 21 < alert.distance_m < 24, "about 3 seconds before contact"


def test_walking_past_a_parked_car_is_silent(announcer: Announcer, clock: FakeClock) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.CAR, 6 - 1.4 * t, closing_speed_mps=1.4, zone=Zone.RIGHT)]

    assert play(announcer, clock, scene, seconds=4) == []


def test_crowd_at_a_normal_distance_is_silent(announcer: Announcer, clock: FakeClock) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.PERSON, 2.5 + i, track_id=i) for i in range(8)]

    assert play(announcer, clock, scene, seconds=20) == []


def test_most_serious_of_two_dangers_is_announced_first(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [
            tracked(ObjectClass.STAIRS, 3.0, track_id=1),
            tracked(ObjectClass.CAR, 10.0, closing_speed_mps=5.0, zone=Zone.LEFT, track_id=2),
        ]

    alerts = play(announcer, clock, scene, seconds=1)

    assert [alert.object_class for alert in alerts] == [ObjectClass.CAR, ObjectClass.STAIRS]


def test_level_matters_more_than_time_to_contact(announcer: Announcer, clock: FakeClock) -> None:
    """Both are confirmed in the same frame, and only the warning has a time to contact."""
    parked_car = tracked(ObjectClass.CAR, 3.0, closing_speed_mps=1.4, track_id=1)
    pole = tracked(ObjectClass.POLE, 1.0, track_id=2)

    def scene(t: float) -> list[TrackedObject]:
        return [parked_car, pole] if t >= 0.1 else [parked_car]

    alerts = play(announcer, clock, scene, seconds=1)

    assert [(alert.object_class, alert.level) for alert in alerts] == [
        (ObjectClass.POLE, RiskLevel.URGENT),
        (ObjectClass.CAR, RiskLevel.WARNING),
    ]


def test_shortest_time_to_contact_wins_at_the_same_level(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [
            tracked(ObjectClass.CAR, 5.0, closing_speed_mps=2.0, track_id=1),
            tracked(ObjectClass.BUS, 15.0, closing_speed_mps=15.0, track_id=2),
            tracked(ObjectClass.POLE, 1.0, track_id=3),
        ]

    alerts = play(announcer, clock, scene, seconds=1)

    assert [alert.object_class for alert in alerts] == [
        ObjectClass.BUS,
        ObjectClass.CAR,
        ObjectClass.POLE,
    ]


def test_nearest_wins_when_time_to_contact_is_unknown(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [
            tracked(ObjectClass.BICYCLE, None, track_id=1),
            tracked(ObjectClass.POLE, 4.0, track_id=2),
            tracked(ObjectClass.STAIRS, 3.0, track_id=3),
        ]

    alerts = play(announcer, clock, scene, seconds=1)

    assert [alert.object_class for alert in alerts] == [
        ObjectClass.STAIRS,
        ObjectClass.POLE,
        ObjectClass.BICYCLE,
    ]


def test_same_object_is_repeated_only_after_the_cooldown(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.POLE, 3.0)]

    alerts = play(announcer, clock, scene, seconds=12)

    assert [alert.captured_at_ms for alert in alerts] == [200, 5200, 10200]


def test_level_increase_is_announced_at_once(announcer: Announcer, clock: FakeClock) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.POLE, 3 - t)]

    alerts = play(announcer, clock, scene, seconds=2.5)

    assert [alert.level for alert in alerts] == [RiskLevel.WARNING, RiskLevel.URGENT]


@pytest.mark.parametrize("object_class", [ObjectClass.STAIRS, ObjectClass.POLE, ObjectClass.CAR])
def test_obstacle_with_unknown_distance_is_a_warning_without_a_number(
    announcer: Announcer, clock: FakeClock, object_class: ObjectClass
) -> None:
    alerts = play(announcer, clock, lambda t: [tracked(object_class, None)], seconds=1)

    assert [(alert.level, alert.distance_m) for alert in alerts] == [(RiskLevel.WARNING, None)]


@pytest.mark.parametrize(
    "object_class", [ObjectClass.PERSON, ObjectClass.CROSSWALK, ObjectClass.STOP_SIGN]
)
def test_other_objects_with_unknown_distance_are_silent(
    announcer: Announcer, clock: FakeClock, object_class: ObjectClass
) -> None:
    assert play(announcer, clock, lambda t: [tracked(object_class, None)], seconds=1) == []


@pytest.mark.parametrize(
    ("object_class", "zone", "distance_m", "level"),
    [
        (ObjectClass.PERSON, Zone.CENTER, 1.0, RiskLevel.URGENT),
        (ObjectClass.PERSON, Zone.CENTER, 1.9, RiskLevel.WARNING),
        (ObjectClass.STAIRS, Zone.CENTER, 3.0, RiskLevel.WARNING),
        (ObjectClass.CROSSWALK, Zone.CENTER, 4.0, RiskLevel.INFORMATION),
        (ObjectClass.STOP_SIGN, Zone.RIGHT, 4.0, RiskLevel.INFORMATION),
    ],
)
def test_level_by_object(
    announcer: Announcer,
    clock: FakeClock,
    object_class: ObjectClass,
    zone: Zone,
    distance_m: float,
    level: RiskLevel,
) -> None:
    alerts = play(
        announcer, clock, lambda t: [tracked(object_class, distance_m, zone=zone)], seconds=1
    )

    assert [alert.level for alert in alerts] == [level]


def test_alert_about_the_past_is_dropped_and_not_counted_as_spoken(
    announcer: Announcer, clock: FakeClock
) -> None:
    pole = [tracked(ObjectClass.POLE, 1.0)]
    announcer.decide(pole, captured_at_ms=0)
    clock.time_ms = 100 + MAX_AGE_MS + 1

    assert announcer.decide(pole, captured_at_ms=100).alert is None

    assert announcer.decide(pole, captured_at_ms=200).alert is not None


def test_alert_at_the_age_limit_is_kept(announcer: Announcer, clock: FakeClock) -> None:
    pole = [tracked(ObjectClass.POLE, 1.0)]
    announcer.decide(pole, captured_at_ms=0)
    clock.time_ms = 100 + MAX_AGE_MS

    assert announcer.decide(pole, captured_at_ms=100).alert is not None


def test_empty_street_is_silent(announcer: Announcer, clock: FakeClock) -> None:
    assert play(announcer, clock, lambda t: [], seconds=1) == []
