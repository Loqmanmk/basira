"""Corrects the distances of one phone, from measures made with a tape."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

_MIN_DIFFERENT_DISTANCES = 3


@dataclass(frozen=True, slots=True)
class Measure:
    real_m: float
    """Measured with a tape."""
    measured_m: float
    """Measured by the camera."""

    def __post_init__(self) -> None:
        if not (0 < self.real_m < math.inf and 0 <= self.measured_m < math.inf):
            raise ValueError(f"impossible measure: {self}")

    @property
    def relative_error(self) -> float:
        """0.25 means 25% too far, -0.25 means 25% too near."""
        return (self.measured_m - self.real_m) / self.real_m


@dataclass(frozen=True, slots=True)
class DistanceCorrection:
    scale: float
    offset_m: float

    def apply(self, measured_m: float) -> float:
        return max(self.scale * measured_m + self.offset_m, 0.0)


def fit_correction(measures: Sequence[Measure]) -> DistanceCorrection:
    """Find the straight line with the smallest squared errors, in percent of the real distance.

    Errors in meters would let the far distances decide, while the near ones matter most.
    """
    if len({measure.real_m for measure in measures}) < _MIN_DIFFERENT_DISTANCES:
        raise ValueError("a correction needs at least three different distances")

    # Minimise the sum of (scale * u + offset * v - 1)^2, with u = measured / real and v = 1 / real.
    u = [measure.measured_m / measure.real_m for measure in measures]
    v = [1 / measure.real_m for measure in measures]
    sum_uu = math.fsum(value * value for value in u)
    sum_vv = math.fsum(value * value for value in v)
    sum_uv = math.fsum(a * b for a, b in zip(u, v, strict=True))
    determinant = sum_uu * sum_vv - sum_uv * sum_uv
    if math.isclose(sum_uu * sum_vv, sum_uv * sum_uv):
        raise ValueError("the measured distances do not grow with the real ones")
    scale = (math.fsum(u) * sum_vv - math.fsum(v) * sum_uv) / determinant
    offset_m = (math.fsum(v) * sum_uu - math.fsum(u) * sum_uv) / determinant
    if scale <= 0:
        raise ValueError("the measured distances do not grow with the real ones")
    return DistanceCorrection(scale=scale, offset_m=offset_m)
