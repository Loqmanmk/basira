"""Where things are in the image. Coordinates go from 0 (left, top) to 1 (right, bottom)."""

from dataclasses import dataclass
from enum import StrEnum


class Zone(StrEnum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class BoundingBox:
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    def __post_init__(self) -> None:
        # Chained comparisons are false for NaN, so NaN is refused too.
        if not (0 <= self.x_min < self.x_max <= 1 and 0 <= self.y_min < self.y_max <= 1):
            raise ValueError(f"impossible box: {self}")

    @property
    def center_x(self) -> float:
        return (self.x_min + self.x_max) / 2

    @property
    def area(self) -> float:
        return (self.x_max - self.x_min) * (self.y_max - self.y_min)


@dataclass(frozen=True, slots=True)
class ZoneLimits:
    left: float
    right: float

    def __post_init__(self) -> None:
        if not 0 < self.left < self.right < 1:
            raise ValueError(f"impossible zone limits: {self}")

    def zone_of(self, box: BoundingBox) -> Zone:
        if box.center_x < self.left:
            return Zone.LEFT
        if box.center_x > self.right:
            return Zone.RIGHT
        return Zone.CENTER
