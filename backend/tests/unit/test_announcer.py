"""Scenarios from the street, played with the real config and a fake clock."""

from collections.abc import Callable
from itertools import pairwise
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
    assert 25 < alert.distance_m < 28, "about 3.5 seconds before contact"


def test_walking_past_a_parked_car_is_said_once_when_beside(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.CAR, 6 - 1.4 * t, closing_speed_mps=1.4, zone=Zone.RIGHT)]

    [alert] = play(announcer, clock, scene, seconds=4)

    assert (alert.level, alert.zone) == (RiskLevel.INFORMATION, Zone.RIGHT)
    assert alert.distance_m is not None
    assert alert.distance_m < 2


def test_a_crowd_that_stays_is_said_once(announcer: Announcer, clock: FakeClock) -> None:
    """Four people are close enough to be said. One phrase describes them all."""

    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.PERSON, 2.0 + 0.5 * i, track_id=i) for i in range(8)]

    assert len(play(announcer, clock, scene, seconds=20)) == 1


def test_a_stream_of_new_people_does_not_repeat_the_same_phrase(
    announcer: Announcer, clock: FakeClock
) -> None:
    """Every second somebody else walks by, or the tracker gives a new number."""

    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.PERSON, 3.0, track_id=int(t))]

    alerts = play(announcer, clock, scene, seconds=16)

    gaps = [b.captured_at_ms - a.captured_at_ms for a, b in pairwise(alerts)]
    assert 2 <= len(alerts) <= 4
    assert min(gaps) >= 5000


def test_somebody_much_closer_is_said_even_after_the_same_phrase(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        far = tracked(ObjectClass.PERSON, 3.8, track_id=1)
        near = tracked(ObjectClass.PERSON, 2.0, track_id=2)
        return [far] if t < 1 else [far, near]

    alerts = play(announcer, clock, scene, seconds=4)

    assert [alert.distance_m for alert in alerts] == [3.8, 2.0]


def test_calm_phrases_leave_time_to_hear_the_street(announcer: Announcer, clock: FakeClock) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [
            tracked(ObjectClass.STAIRS, 3.0, track_id=1),
            tracked(ObjectClass.PERSON, 1.5, growth_per_s=0.0, zone=Zone.LEFT, track_id=2),
            tracked(ObjectClass.CAR, 1.5, zone=Zone.RIGHT, track_id=3),
        ]

    alerts = play(announcer, clock, scene, seconds=8)

    assert len(alerts) == 3, "each one is said, one after the other"
    assert alerts[0].object_class is ObjectClass.STAIRS
    assert all(b.captured_at_ms - a.captured_at_ms >= 2500 for a, b in pairwise(alerts))


def test_an_urgent_danger_never_waits_for_a_calm_phrase(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        person = tracked(ObjectClass.PERSON, 1.5, zone=Zone.LEFT, track_id=1)
        pole = tracked(ObjectClass.POLE, 1.0, track_id=2)
        return [person] if t < 0.3 else [person, pole]

    alerts = play(announcer, clock, scene, seconds=1)

    assert [alert.captured_at_ms for alert in alerts] == [200, 400]


def test_most_serious_of_two_dangers_is_announced_first(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [
            tracked(ObjectClass.STAIRS, 3.0, track_id=1),
            tracked(ObjectClass.CAR, 10.0, closing_speed_mps=5.0, zone=Zone.LEFT, track_id=2),
        ]

    alerts = play(announcer, clock, scene, seconds=4)

    assert [alert.object_class for alert in alerts] == [ObjectClass.CAR, ObjectClass.STAIRS]


def test_level_matters_more_than_time_to_contact(announcer: Announcer, clock: FakeClock) -> None:
    """Both are confirmed in the same frame, and only the warning has a time to contact."""
    parked_car = tracked(ObjectClass.CAR, 3.0, closing_speed_mps=1.4, track_id=1)
    pole = tracked(ObjectClass.POLE, 1.0, track_id=2)

    def scene(t: float) -> list[TrackedObject]:
        return [parked_car, pole] if t >= 0.1 else [parked_car]

    alerts = play(announcer, clock, scene, seconds=4)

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

    alerts = play(announcer, clock, scene, seconds=6)

    assert [alert.object_class for alert in alerts] == [
        ObjectClass.STAIRS,
        ObjectClass.POLE,
        ObjectClass.BICYCLE,
    ]


def test_only_an_urgent_object_that_stays_is_repeated(
    announcer: Announcer, clock: FakeClock
) -> None:
    calm = play(announcer, clock, lambda t: [tracked(ObjectClass.POLE, 3.0)], seconds=12)
    urgent = play(
        announcer, clock, lambda t: [tracked(ObjectClass.CAR, 1.0, track_id=2)], seconds=12
    )

    assert len(calm) == 1
    assert [alert.captured_at_ms - 12_000 for alert in urgent] == [100, 5100, 10100]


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
        (ObjectClass.PERSON, Zone.CENTER, 3.9, RiskLevel.WARNING),
        (ObjectClass.PERSON, Zone.LEFT, 1.9, RiskLevel.INFORMATION),
        (ObjectClass.MOTORCYCLE, Zone.RIGHT, 1.0, RiskLevel.INFORMATION),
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
        announcer,
        clock,
        lambda t: [tracked(object_class, distance_m, growth_per_s=0.0, zone=zone)],
        seconds=1,
    )

    assert [alert.level for alert in alerts] == [level]


@pytest.mark.parametrize(
    ("object_class", "zone", "distance_m"),
    [
        (ObjectClass.PERSON, Zone.CENTER, 5.2),
        (ObjectClass.PERSON, Zone.LEFT, 2.1),
        (ObjectClass.CAR, Zone.RIGHT, 2.1),
        (ObjectClass.POLE, Zone.RIGHT, 1.0),
    ],
)
def test_what_is_far_or_beside_the_path_stays_silent(
    announcer: Announcer,
    clock: FakeClock,
    object_class: ObjectClass,
    zone: Zone,
    distance_m: float,
) -> None:
    scene = [tracked(object_class, distance_m, growth_per_s=0.0, zone=zone)]

    assert play(announcer, clock, lambda t: scene, seconds=1) == []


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


def test_somebody_coming_on_a_side_is_a_warning_before_they_are_near(
    announcer: Announcer, clock: FakeClock
) -> None:
    def scene(t: float) -> list[TrackedObject]:
        return [tracked(ObjectClass.PERSON, 5 - t, growth_per_s=0.3, zone=Zone.LEFT)]

    [alert] = play(announcer, clock, scene, seconds=2)

    assert (alert.level, alert.zone) == (RiskLevel.WARNING, Zone.LEFT)
