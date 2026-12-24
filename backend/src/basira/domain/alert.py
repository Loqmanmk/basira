"""What the person must hear. The phone turns it into a sentence in their language."""

from dataclasses import dataclass
from enum import StrEnum

from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel


class DistanceWords(StrEnum):
    """How a distance may be spoken. A wrong number is worse than no number."""

    NONE = "none"
    """The camera of this phone was never compared with a tape."""
    NEAR = "near"
    """Compared, but the error is unknown or too large: only "close", never a number."""
    METERS = "meters"


@dataclass(frozen=True, slots=True)
class Alert:
    object_class: ObjectClass
    level: RiskLevel
    zone: Zone
    distance_m: float | None
    captured_at_ms: int
    """When the camera took the image, not when the alert was decided."""
