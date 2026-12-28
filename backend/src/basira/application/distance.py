"""From a depth map to a steady distance and a closing speed for each object."""

import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

import numpy as np

from basira.application.ports import DepthEstimator, DepthMap, Image
from basira.application.trend import median_slope
from basira.domain.calibration import DistanceCorrection
from basira.domain.detection import Detection, MeasuredDetection, ObjectClass
from basira.domain.geometry import BoundingBox

_MS_PER_S = 1000


@dataclass(frozen=True, slots=True)
class BoxRegion:
    """The part of a box used to measure its distance, as shares of the box."""

    left: float
    right: float
    top: float
    bottom: float

    def __post_init__(self) -> None:
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError(f"impossible region: {self}")

    def cut(self, depth: DepthMap, box: BoundingBox) -> DepthMap:
        rows, columns = depth.shape
        width = box.x_max - box.x_min
        height = box.y_max - box.y_min
        first_column, last_column = _span(
            box.x_min + self.left * width, box.x_min + self.right * width, columns
        )
        first_row, last_row = _span(
            box.y_min + self.top * height, box.y_min + self.bottom * height, rows
        )
        return depth[first_row:last_row, first_column:last_column]


def _span(start: float, end: float, size: int) -> tuple[int, int]:
    """Convert shares of the image to indexes, with at least one point for tiny boxes."""
    first = min(round(start * size), size - 1)
    return first, max(round(end * size), first + 1)


@dataclass(frozen=True, slots=True)
class PersonSizeLimit:
    """The furthest a person can be, from their size in the image.

    Somebody who fills the image cannot be 6 m away, whatever the depth model says. A child, or
    somebody half hidden, is closer than this limit, so it never pushes anybody further.
    """

    max_height_m: float
    vertical_view_deg: float

    def apply(self, detection: Detection, distance_m: float) -> float:
        if detection.object_class is not ObjectClass.PERSON:
            return distance_m
        height = detection.box.y_max - detection.box.y_min
        view_height_at_1_m = 2 * math.tan(math.radians(self.vertical_view_deg) / 2)
        return min(distance_m, self.max_height_m / (height * view_height_at_1_m))


class DistanceMeter:
    def __init__(
        self,
        estimator: DepthEstimator,
        *,
        region: BoxRegion,
        correction: DistanceCorrection | None,
        person_limit: PersonSizeLimit | None = None,
    ) -> None:
        self._estimator = estimator
        self._region = region
        self._correction = correction
        self._person_limit = person_limit

    def measure(self, image: Image, detections: Sequence[Detection]) -> list[MeasuredDetection]:
        if not detections:
            return []
        return self.measure_on(self.depth_of(image), detections)

    def depth_of(self, image: Image) -> DepthMap:
        """The slow part. It needs only the image, so it can run while the objects are tracked."""
        return self._estimator.estimate(image)

    def measure_on(
        self, depth: DepthMap, detections: Sequence[Detection]
    ) -> list[MeasuredDetection]:
        return [
            MeasuredDetection(detection, self._distance_m(depth, detection))
            for detection in detections
        ]

    def _distance_m(self, depth: DepthMap, detection: Detection) -> float | None:
        # The median ignores the few points that fall on the background.
        distance_m = float(np.median(self._region.cut(depth, detection.box)))
        if not np.isfinite(distance_m):
            return None
        if self._correction:
            distance_m = self._correction.apply(distance_m)
        return self._person_limit.apply(detection, distance_m) if self._person_limit else distance_m


@dataclass(frozen=True, slots=True)
class MotionEstimate:
    distance_m: float | None
    closing_speed_mps: float | None


class DistanceSmoother:
    """Follows each object with a straight line through its recent measures.

    The line uses medians (Theil-Sen), so a few wrong measures barely move it. An average would be
    simpler, but it would always be late for an object that approaches.
    """

    def __init__(
        self, *, window_ms: int, min_measures_for_speed: int, min_span_for_speed_ms: int
    ) -> None:
        self._window_ms = window_ms
        self._min_measures_for_speed = min_measures_for_speed
        self._min_span_for_speed_ms = min_span_for_speed_ms
        self._measures: dict[int, deque[tuple[int, float]]] = {}

    @property
    def remembered_objects(self) -> int:
        return len(self._measures)

    def update(self, track_id: int, distance_m: float | None, *, now_ms: int) -> MotionEstimate:
        """Add the measure of this image. `None` means that it has none for this object."""
        if distance_m is not None:
            self._measures.setdefault(track_id, deque()).append((now_ms, distance_m))
        self._forget_old_measures(now_ms)

        measures = self._measures.get(track_id)
        if not measures:
            return MotionEstimate(distance_m=None, closing_speed_mps=None)
        span_ms = measures[-1][0] - measures[0][0]
        if len(measures) < self._min_measures_for_speed or span_ms < self._min_span_for_speed_ms:
            return MotionEstimate(
                distance_m=median(distance for _, distance in measures), closing_speed_mps=None
            )

        slope_m_per_ms = median_slope(measures)
        now_m = median(
            distance + slope_m_per_ms * (now_ms - time_ms) for time_ms, distance in measures
        )
        return MotionEstimate(
            distance_m=max(now_m, 0.0), closing_speed_mps=-slope_m_per_ms * _MS_PER_S
        )

    def _forget_old_measures(self, now_ms: int) -> None:
        for measures in self._measures.values():
            while measures and now_ms - measures[0][0] > self._window_ms:
                measures.popleft()
        self._measures = {track_id: kept for track_id, kept in self._measures.items() if kept}
