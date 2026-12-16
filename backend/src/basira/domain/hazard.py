"""The result of the risk assessment."""

from dataclasses import dataclass
from enum import IntEnum

from basira.domain.detection import TrackedObject
from basira.domain.geometry import Zone


class RiskLevel(IntEnum):
    """Ordered, so that a higher value is more serious."""

    IGNORE = 0
    INFORMATION = 1
    WARNING = 2
    URGENT = 3


@dataclass(frozen=True, slots=True)
class Hazard:
    obj: TrackedObject
    zone: Zone
    level: RiskLevel
