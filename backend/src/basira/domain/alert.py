"""What the person must hear. The phone turns it into a sentence in their language."""

from dataclasses import dataclass

from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel


@dataclass(frozen=True, slots=True)
class Alert:
    object_class: ObjectClass
    level: RiskLevel
    zone: Zone
    distance_m: float | None
    captured_at_ms: int
    """When the camera took the image, not when the alert was decided."""
