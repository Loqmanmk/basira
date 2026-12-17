import pytest
from builders import alert_for

from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel
from basira.infrastructure.video.phrases import phrase_of

URGENT, WARNING, INFORMATION = RiskLevel.URGENT, RiskLevel.WARNING, RiskLevel.INFORMATION


@pytest.mark.parametrize(
    ("object_class", "level", "zone", "distance_m", "phrase"),
    [
        # The phrases of docs/PLAN.md.
        (ObjectClass.CAR, URGENT, Zone.LEFT, 4.2, "Voiture à gauche, 4 mètres"),
        (ObjectClass.POLE, URGENT, Zone.CENTER, 1.2, "Stop. Poteau devant"),
        (ObjectClass.STAIRS, WARNING, Zone.CENTER, 3.0, "Escalier devant, 3 mètres"),
        (ObjectClass.CROSSWALK, INFORMATION, Zone.CENTER, 4.0, "Passage piéton devant"),
        # Others.
        (ObjectClass.PERSON, WARNING, Zone.CENTER, 1.4, "Personne devant, 1 mètre"),
        (ObjectClass.POLE, WARNING, Zone.CENTER, 0.3, "Poteau devant, 1 mètre"),
        (ObjectClass.POLE, WARNING, Zone.CENTER, None, "Poteau devant"),
        (ObjectClass.TRUCK, URGENT, Zone.RIGHT, 12.0, "Camion à droite, 12 mètres"),
        (ObjectClass.STOP_SIGN, INFORMATION, Zone.RIGHT, 4.0, "Panneau stop à droite"),
    ],
)
def test_phrase_says_what_then_where_then_how_far(
    object_class: ObjectClass,
    level: RiskLevel,
    zone: Zone,
    distance_m: float | None,
    phrase: str,
) -> None:
    alert = alert_for(object_class, level, zone, distance_m)

    assert phrase_of(alert, with_distance=True) == phrase


def test_no_distance_is_said_when_it_cannot_be_trusted() -> None:
    alert = alert_for(ObjectClass.CAR, URGENT, Zone.LEFT, 4.2)

    assert phrase_of(alert, with_distance=False) == "Voiture à gauche"


@pytest.mark.parametrize("object_class", list(ObjectClass))
@pytest.mark.parametrize("level", [INFORMATION, WARNING, URGENT])
def test_every_object_has_a_phrase_that_never_promises_safety(
    object_class: ObjectClass, level: RiskLevel
) -> None:
    phrase = phrase_of(alert_for(object_class, level), with_distance=True).lower()

    assert phrase
    assert not any(word in phrase for word in ("pouvez", "traverser", "sûr", "libre"))
