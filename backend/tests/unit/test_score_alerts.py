"""Comparing what Basira said with what a person marked by eye."""

import pytest
from builders import alert_for

from basira.application.score_alerts import (
    ExpectedEvent,
    FunctionScore,
    score_alerts,
    score_by_function,
)
from basira.domain.alert import Alert
from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel

CAR, PERSON = ObjectClass.CAR, ObjectClass.PERSON


def event(
    *objects: ObjectClass,
    zone: Zone = Zone.CENTER,
    required: bool = True,
    urgent: bool = True,
) -> ExpectedEvent:
    return ExpectedEvent(
        start_ms=2000,
        end_ms=4000,
        objects=frozenset(objects),
        zones=frozenset({zone}),
        required=required,
        urgent=urgent,
        note="",
    )


def said(
    object_class: ObjectClass,
    at_ms: int = 3000,
    zone: Zone = Zone.CENTER,
    level: RiskLevel = RiskLevel.URGENT,
) -> Alert:
    alert = alert_for(object_class, level, zone)
    return Alert(alert.object_class, alert.level, alert.zone, alert.distance_m, at_ms)


def test_a_danger_said_in_time_is_caught() -> None:
    danger = event(CAR)

    score = score_alerts([said(CAR)], [danger], tolerance_ms=500)

    assert score.caught == [danger]
    assert score.missed == []
    assert score.false_urgent == []
    assert score.unexpected == []


@pytest.mark.parametrize(
    "alert",
    [
        said(PERSON),
        said(CAR, zone=Zone.LEFT),
        said(CAR, at_ms=1499),
        said(CAR, at_ms=4501),
    ],
    ids=["another object", "another side", "too early", "too late"],
)
def test_a_wrong_alert_does_not_hide_a_missed_danger(alert: Alert) -> None:
    danger = event(CAR)

    score = score_alerts([alert], [danger], tolerance_ms=500)

    assert score.missed == [danger]
    assert score.unexpected == [alert]
    assert score.false_urgent == [alert]


@pytest.mark.parametrize("at_ms", [1500, 4500])
def test_the_marks_are_not_exact_to_the_second(at_ms: int) -> None:
    assert score_alerts([said(CAR, at_ms)], [event(CAR)], tolerance_ms=500).missed == []


def test_stop_for_a_calm_event_is_a_false_urgent_alert() -> None:
    """The object is really there, but shouting "Stop" would teach the person to ignore it."""
    calm = event(PERSON, urgent=False)
    alert = said(PERSON)

    score = score_alerts([alert], [calm], tolerance_ms=500)

    assert score.caught == [calm]
    assert score.unexpected == []
    assert score.false_urgent == [alert]


def test_an_optional_event_is_never_missed_nor_counted() -> None:
    optional = event(PERSON, required=False)

    silent = score_alerts([], [optional], tolerance_ms=500)
    spoken = score_alerts([said(PERSON)], [optional], tolerance_ms=500)

    assert silent.missed == []
    assert spoken.caught == []
    assert spoken.unexpected == []


def test_one_phrase_can_answer_two_dangers_at_the_same_place() -> None:
    """Basira joins them on purpose: "Personne devant" twice in a row would be noise."""
    first, second = event(PERSON), event(PERSON, CAR)

    assert score_alerts([said(PERSON)], [first, second], tolerance_ms=500).caught == [first, second]


def test_the_first_correct_alert_gives_the_delay() -> None:
    danger = event(CAR)

    score = score_alerts([said(CAR, 2700), said(CAR, 3500)], [danger], tolerance_ms=500)

    assert score.delays_ms == [700]


def test_an_alert_before_the_mark_has_no_negative_delay() -> None:
    assert score_alerts([said(CAR, 1600)], [event(CAR)], tolerance_ms=500).delays_ms == [0]


def test_each_function_has_its_own_score() -> None:
    """A good result on people must not hide that stairs are never seen."""
    clip = score_alerts(
        [said(PERSON), said(CAR), said(CAR, zone=Zone.LEFT)],
        [event(PERSON), event(CAR, ObjectClass.TRUCK), event(ObjectClass.STAIRS)],
        tolerance_ms=500,
    )

    assert score_by_function([clip, clip]) == {
        "people": FunctionScore(dangers=2, caught=2, alerts=2, true_alerts=2),
        "vehicles": FunctionScore(dangers=2, caught=2, alerts=4, true_alerts=2),
        "stairs": FunctionScore(dangers=2, caught=0, alerts=0, true_alerts=0),
    }


def test_an_alert_that_is_too_strong_is_not_a_true_one() -> None:
    clip = score_alerts([said(PERSON)], [event(PERSON, urgent=False)], tolerance_ms=500)

    assert score_by_function([clip])["people"].true_alerts == 0


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (FunctionScore(dangers=20, caught=18, alerts=20, true_alerts=18), "reached"),
        (FunctionScore(dangers=20, caught=17, alerts=20, true_alerts=20), "not reached"),
        (FunctionScore(dangers=20, caught=20, alerts=20, true_alerts=17), "not reached"),
        (FunctionScore(dangers=20, caught=0, alerts=0, true_alerts=0), "not reached"),
        (FunctionScore(dangers=3, caught=3, alerts=3, true_alerts=3), "not enough dangers"),
        (FunctionScore(dangers=3, caught=0, alerts=0, true_alerts=0), "not reached"),
    ],
)
def test_a_goal_needs_both_rates_and_enough_dangers(score: FunctionScore, expected: str) -> None:
    """Three out of three is luck, not 100%. But a function that fails already fails."""
    assert score.verdict(min_rate=0.9, min_dangers=20) == expected
