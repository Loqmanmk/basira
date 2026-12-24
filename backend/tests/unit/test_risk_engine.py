"""The memory of the engine: repeated sightings, held levels and cooldown."""

import pytest
from builders import tracked

from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone, ZoneLimits
from basira.domain.hazard import Hazard, RiskLevel
from basira.domain.risk.engine import RiskEngine
from basira.domain.risk.rules import ObstacleRule, Threshold

FRAME_MS = 100
COOLDOWN_MS = 5000


@pytest.fixture
def engine() -> RiskEngine:
    return RiskEngine(
        rules=[
            ObstacleRule(
                object_classes=frozenset({ObjectClass.POLE}),
                urgent_distance_m=Threshold(enter=1.5, exit=1.8),
                warning_distance_m=Threshold(enter=5.0, exit=5.5),
                warn_when_distance_unknown=True,
            ),
        ],
        zone_limits=ZoneLimits(left=0.33, right=0.67),
        min_sightings=3,
        min_sightings_urgent=2,
        sighting_gap_max_ms=500,
        cooldown_ms=COOLDOWN_MS,
        closer_ratio=0.6,
    )


def see(
    engine: RiskEngine, distance_m: float, *, at_ms: int, zone: Zone = Zone.CENTER
) -> Hazard | None:
    hazards = engine.assess([tracked(ObjectClass.POLE, distance_m, zone=zone)], now_ms=at_ms)
    return hazards[0] if hazards else None


def see_many(
    engine: RiskEngine, distance_m: float, *, start_ms: int, frames: int, zone: Zone = Zone.CENTER
) -> Hazard | None:
    hazard = None
    for frame in range(frames):
        hazard = see(engine, distance_m, at_ms=start_ms + frame * FRAME_MS, zone=zone)
    return hazard


def test_warning_needs_three_sightings(engine: RiskEngine) -> None:
    assert see(engine, 3.0, at_ms=0) is None
    assert see(engine, 3.0, at_ms=100) is None

    hazard = see(engine, 3.0, at_ms=200)

    assert hazard is not None
    assert hazard.level is RiskLevel.WARNING
    assert hazard.zone is Zone.CENTER


def test_urgent_needs_two_sightings(engine: RiskEngine) -> None:
    assert see(engine, 1.0, at_ms=0) is None

    hazard = see(engine, 1.0, at_ms=100)

    assert hazard is not None
    assert hazard.level is RiskLevel.URGENT


def test_one_wrong_distance_does_not_make_a_warning_urgent(engine: RiskEngine) -> None:
    see_many(engine, 3.0, start_ms=0, frames=3)

    glitch = see(engine, 1.0, at_ms=300)
    after = see(engine, 1.7, at_ms=400)

    assert glitch is not None
    assert glitch.level is RiskLevel.WARNING
    assert after is not None
    assert after.level is RiskLevel.WARNING


def test_confirmed_urgent_is_held_between_the_two_limits(engine: RiskEngine) -> None:
    see_many(engine, 1.4, start_ms=0, frames=2)

    held = see(engine, 1.7, at_ms=200)
    released = see(engine, 1.9, at_ms=300)

    assert held is not None
    assert held.level is RiskLevel.URGENT
    assert released is not None
    assert released.level is RiskLevel.WARNING


def test_sightings_separated_by_a_long_gap_do_not_add_up(engine: RiskEngine) -> None:
    see_many(engine, 3.0, start_ms=0, frames=2)

    assert see(engine, 3.0, at_ms=700) is None


def test_one_missed_frame_is_tolerated(engine: RiskEngine) -> None:
    see_many(engine, 3.0, start_ms=0, frames=2)
    engine.assess([], now_ms=200)

    assert see(engine, 3.0, at_ms=300) is not None


def test_objects_have_separate_memories(engine: RiskEngine) -> None:
    for at_ms in (0, 100):
        engine.assess([tracked(ObjectClass.POLE, 1.0, track_id=1)], now_ms=at_ms)

    hazards = engine.assess([tracked(ObjectClass.POLE, 1.0, track_id=2)], now_ms=200)

    assert hazards == []


def test_same_object_waits_for_the_cooldown(engine: RiskEngine) -> None:
    hazard = see_many(engine, 3.0, start_ms=0, frames=3)
    assert hazard is not None
    assert engine.may_announce(hazard, now_ms=200)
    engine.mark_announced(hazard, now_ms=200)

    soon = see_many(engine, 3.0, start_ms=300, frames=49)
    assert soon is not None
    assert not engine.may_announce(soon, now_ms=200 + COOLDOWN_MS - 1)

    later = see(engine, 3.0, at_ms=200 + COOLDOWN_MS)
    assert later is not None
    assert not engine.may_announce(later, now_ms=200 + COOLDOWN_MS), "nothing changed"


@pytest.mark.parametrize(("distance_m", "again"), [(2.5, False), (1.9, False), (1.7, True)])
def test_a_warning_is_repeated_only_when_clearly_closer(
    engine: RiskEngine, distance_m: float, again: bool
) -> None:
    first = see_many(engine, 3.0, start_ms=0, frames=3)
    assert first is not None
    engine.mark_announced(first, now_ms=200)

    hazard = see_many(engine, distance_m, start_ms=300, frames=60)

    assert hazard is not None
    assert hazard.level is RiskLevel.WARNING
    assert engine.may_announce(hazard, now_ms=6200) is again


def test_an_urgent_danger_that_stays_is_repeated(engine: RiskEngine) -> None:
    first = see_many(engine, 1.0, start_ms=0, frames=2)
    assert first is not None
    engine.mark_announced(first, now_ms=100)

    still_there = see_many(engine, 1.0, start_ms=200, frames=60)

    assert still_there is not None
    assert not engine.may_announce(still_there, now_ms=100 + COOLDOWN_MS - 1)
    assert engine.may_announce(still_there, now_ms=100 + COOLDOWN_MS)


def test_higher_level_does_not_wait_for_the_cooldown(engine: RiskEngine) -> None:
    warning = see_many(engine, 3.0, start_ms=0, frames=3)
    assert warning is not None
    engine.mark_announced(warning, now_ms=200)

    urgent = see_many(engine, 1.0, start_ms=300, frames=2)

    assert urgent is not None
    assert urgent.level is RiskLevel.URGENT
    assert engine.may_announce(urgent, now_ms=400)


def test_lower_level_waits_for_the_cooldown(engine: RiskEngine) -> None:
    urgent = see_many(engine, 1.0, start_ms=0, frames=2)
    assert urgent is not None
    engine.mark_announced(urgent, now_ms=100)

    warning = see(engine, 3.0, at_ms=200)

    assert warning is not None
    assert not engine.may_announce(warning, now_ms=200)


def test_danger_that_becomes_urgent_again_is_not_silenced(engine: RiskEngine) -> None:
    first = see_many(engine, 1.0, start_ms=0, frames=2)
    assert first is not None
    engine.mark_announced(first, now_ms=100)
    see_many(engine, 3.0, start_ms=200, frames=3)

    again = see_many(engine, 1.0, start_ms=500, frames=2)

    assert again is not None
    assert engine.may_announce(again, now_ms=600)


def test_warning_on_the_edge_of_a_zone_is_not_repeated(engine: RiskEngine) -> None:
    """The body sways while walking, so a pole can leave the center and come back."""
    first = see_many(engine, 3.0, start_ms=0, frames=3)
    assert first is not None
    engine.mark_announced(first, now_ms=200)
    assert see_many(engine, 3.0, start_ms=300, frames=4, zone=Zone.LEFT) is None

    back = see_many(engine, 3.0, start_ms=700, frames=3)

    assert back is not None
    assert not engine.may_announce(back, now_ms=900)


def test_cooldown_survives_a_short_disappearance(engine: RiskEngine) -> None:
    first = see_many(engine, 3.0, start_ms=0, frames=3)
    assert first is not None
    engine.mark_announced(first, now_ms=200)
    engine.assess([], now_ms=2000)

    back = see_many(engine, 3.0, start_ms=2500, frames=3)

    assert back is not None
    assert not engine.may_announce(back, now_ms=2700)


def test_objects_gone_for_long_are_forgotten(engine: RiskEngine) -> None:
    """A session can last hours: the memory must not grow with every object seen."""
    for track_id in range(50):
        engine.assess(
            [tracked(ObjectClass.POLE, 3.0, track_id=track_id)], now_ms=track_id * FRAME_MS
        )
    assert engine.remembered_objects == 50

    engine.assess([], now_ms=60_000)

    assert engine.remembered_objects == 0


def test_time_cannot_go_backwards(engine: RiskEngine) -> None:
    see(engine, 3.0, at_ms=1000)

    with pytest.raises(ValueError, match="time"):
        see(engine, 3.0, at_ms=900)


def test_one_frame_cannot_hold_the_same_object_twice(engine: RiskEngine) -> None:
    pole = tracked(ObjectClass.POLE, 3.0)

    with pytest.raises(ValueError, match="track"):
        engine.assess([pole, pole], now_ms=0)
