"""What was seen, and what is known about it."""

import math
from dataclasses import dataclass
from enum import StrEnum

from basira.domain.geometry import BoundingBox


class ObjectClass(StrEnum):
    PERSON = "person"
    BICYCLE = "bicycle"
    CAR = "car"
    MOTORCYCLE = "motorcycle"
    BUS = "bus"
    TRUCK = "truck"
    STOP_SIGN = "stop_sign"
    CROSSWALK = "crosswalk"
    STAIRS = "stairs"
    POLE = "pole"


VEHICLES = frozenset(
    {
        ObjectClass.BICYCLE,
        ObjectClass.CAR,
        ObjectClass.MOTORCYCLE,
        ObjectClass.BUS,
        ObjectClass.TRUCK,
    }
)


@dataclass(frozen=True, slots=True)
class Detection:
    """One object seen in one image, with no memory of earlier images."""

    object_class: ObjectClass
    box: BoundingBox
    confidence: float
    """How sure the model is, from 0 to 1. It is not a measured probability."""

    def __post_init__(self) -> None:
        if not 0 <= self.confidence <= 1:
            raise ValueError(f"impossible confidence: {self.confidence}")


@dataclass(frozen=True, slots=True)
class TrackedDetection:
    track_id: int
    """The same number as long as the object is followed."""
    detection: Detection
    scene_x: float = 0.0
    """How far the whole scene has moved to the right since the start, as a share of the image
    width. It moves when the camera turns, and not when only the object moves."""


@dataclass(frozen=True, slots=True)
class MeasuredDetection:
    detection: Detection
    distance_m: float | None


@dataclass(frozen=True, slots=True)
class TrackedObject:
    """One object that keeps its `track_id` between frames.

    `None` means "not measured". It is never replaced by a guess.
    """

    track_id: int
    object_class: ObjectClass
    box: BoundingBox
    distance_m: float | None
    closing_speed_mps: float | None
    """How fast the object gets closer. Negative when it moves away."""
    growth_per_s: float | None = None
    """How fast the box grows: 0.3 is about 30% larger each second."""
    sideways_per_s: float | None = None
    """In image widths per second, positive to the right, without the movement of the camera."""

    def __post_init__(self) -> None:
        if self.distance_m is not None and not 0 <= self.distance_m < math.inf:
            raise ValueError(f"impossible distance: {self.distance_m}")
        if self.closing_speed_mps is not None and not math.isfinite(self.closing_speed_mps):
            raise ValueError(f"impossible closing speed: {self.closing_speed_mps}")

    @property
    def time_to_contact_s(self) -> float | None:
        if self.distance_m is None or self.closing_speed_mps is None or self.closing_speed_mps <= 0:
            return None
        return self.distance_m / self.closing_speed_mps
