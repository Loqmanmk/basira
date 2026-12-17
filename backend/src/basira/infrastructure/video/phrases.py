"""French phrases for the subtitles. On the phone, the app builds its own phrases (phase 7)."""

from basira.domain.alert import Alert
from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel

_NAMES = {
    ObjectClass.PERSON: "Personne",
    ObjectClass.BICYCLE: "Vélo",
    ObjectClass.CAR: "Voiture",
    ObjectClass.MOTORCYCLE: "Moto",
    ObjectClass.BUS: "Bus",
    ObjectClass.TRUCK: "Camion",
    ObjectClass.STOP_SIGN: "Panneau stop",
    ObjectClass.CROSSWALK: "Passage piéton",
    ObjectClass.STAIRS: "Escalier",
    ObjectClass.POLE: "Poteau",
}
_PLACES = {Zone.LEFT: "à gauche", Zone.CENTER: "devant", Zone.RIGHT: "à droite"}


def phrase_of(alert: Alert, *, with_distance: bool) -> str:
    """Say what, then where, then how far."""
    phrase = f"{_NAMES[alert.object_class]} {_PLACES[alert.zone]}"
    if alert.level is RiskLevel.URGENT and alert.zone is Zone.CENTER:
        # The order to stop comes first, and a number would only delay it.
        return f"Stop. {phrase}"
    if alert.level is RiskLevel.INFORMATION or alert.distance_m is None or not with_distance:
        return phrase
    meters = max(round(alert.distance_m), 1)
    return f"{phrase}, {meters} mètre{'s' if meters > 1 else ''}"
