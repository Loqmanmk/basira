"""What is known after processing one image."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from basira.application.surroundings import Nearby
from basira.domain.alert import Alert
from basira.domain.detection import TrackedObject
from basira.domain.hazard import RiskLevel


@dataclass(frozen=True, slots=True)
class AssessedObject:
    tracked: TrackedObject
    level: RiskLevel


@dataclass(frozen=True, slots=True)
class FrameResult:
    captured_at_ms: int
    objects: Sequence[AssessedObject]
    alert: Alert | None
    around: Sequence[Nearby]
    """What to say if the person asks what is around, the nearest first."""
    step_s: Mapping[str, float]
    """How long each step took, in the order of the steps."""
