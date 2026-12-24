"""What the phone can say when the person asks "what is around me?"."""

import pytest
from builders import tracked

from basira.application.surroundings import Nearby, Surroundings
from basira.domain.detection import ObjectClass, TrackedObject
from basira.domain.geometry import Zone, ZoneLimits


@pytest.fixture
def surroundings() -> Surroundings:
    return Surroundings(
        zone_limits=ZoneLimits(left=0.33, right=0.67),
        min_sightings=3,
        memory_ms=1000,
        max_distance_m=8.0,
        max_objects=3,
    )


def look(surroundings: Surroundings, *objects: TrackedObject, images: int = 3) -> list[Nearby]:
    around: list[Nearby] = []
    for image in range(images):
        around = surroundings.update(objects, now_ms=image * 100)
    return around


def test_the_nearest_comes_first_and_only_a_few_are_kept(surroundings: Surroundings) -> None:
    around = look(
        surroundings,
        tracked(ObjectClass.CAR, 6.0, zone=Zone.LEFT, track_id=1),
        tracked(ObjectClass.PERSON, 2.0, track_id=2),
        tracked(ObjectClass.BUS, 7.0, zone=Zone.RIGHT, track_id=3),
        tracked(ObjectClass.BICYCLE, 3.0, zone=Zone.RIGHT, track_id=4),
    )

    assert around == [
        Nearby(ObjectClass.PERSON, Zone.CENTER, 2.0),
        Nearby(ObjectClass.BICYCLE, Zone.RIGHT, 3.0),
        Nearby(ObjectClass.CAR, Zone.LEFT, 6.0),
    ]


def test_people_at_the_same_place_are_said_once(surroundings: Surroundings) -> None:
    around = look(
        surroundings,
        tracked(ObjectClass.PERSON, 4.0, track_id=1),
        tracked(ObjectClass.PERSON, 2.5, track_id=2),
        tracked(ObjectClass.PERSON, 3.0, zone=Zone.LEFT, track_id=3),
    )

    assert around == [
        Nearby(ObjectClass.PERSON, Zone.CENTER, 2.5),
        Nearby(ObjectClass.PERSON, Zone.LEFT, 3.0),
    ]


def test_what_is_far_is_left_out_but_an_unknown_distance_comes_last(
    surroundings: Surroundings,
) -> None:
    around = look(
        surroundings,
        tracked(ObjectClass.STAIRS, None, track_id=1),
        tracked(ObjectClass.CAR, 8.1, zone=Zone.LEFT, track_id=2),
        tracked(ObjectClass.PERSON, 7.9, track_id=3),
    )

    assert around == [
        Nearby(ObjectClass.PERSON, Zone.CENTER, 7.9),
        Nearby(ObjectClass.STAIRS, Zone.CENTER, None),
    ]


def test_something_seen_in_one_or_two_images_may_be_a_mistake(surroundings: Surroundings) -> None:
    person = tracked(ObjectClass.PERSON, 2.0)

    assert look(surroundings, person, images=2) == []
    assert look(surroundings, person, images=1) != [], "the third image confirms it"


def test_a_short_miss_does_not_make_somebody_disappear(surroundings: Surroundings) -> None:
    look(surroundings, tracked(ObjectClass.PERSON, 2.0))

    assert len(surroundings.update([], now_ms=1200)) == 1
    assert surroundings.update([], now_ms=1201) == []


def test_after_a_long_miss_it_must_be_confirmed_again(surroundings: Surroundings) -> None:
    person = tracked(ObjectClass.PERSON, 2.0)
    look(surroundings, person)

    assert surroundings.update([person], now_ms=5000) == []
