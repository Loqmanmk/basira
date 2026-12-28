"""How the box of an object changes: does it grow, and does it move sideways?

This needs no distance, so it stays true when the depth model is wrong. A vehicle that really comes
closer must grow in the image.
"""

import math
from collections import deque
from dataclasses import dataclass

from basira.application.trend import median_slope
from basira.domain.geometry import BoundingBox

_MS_PER_S = 1000


@dataclass(frozen=True, slots=True)
class BoxMotion:
    growth_per_s: float | None
    """0.3: about 30% larger each second. The smaller of the growths in width and height."""
    sideways_per_s: float | None
    """In image widths per second, without the movement of the camera. Positive to the right."""


@dataclass(frozen=True, slots=True)
class _Sighting:
    at_ms: int
    log_width: float
    log_height: float
    left: float | None
    """None when the image cuts this side: it shows the edge of the image, not of the object."""
    right: float | None


class BoxFollower:
    def __init__(
        self, *, window_ms: int, min_measures: int, min_span_ms: int, edge_margin: float
    ) -> None:
        self._window_ms = window_ms
        self._min_measures = min_measures
        self._min_span_ms = min_span_ms
        self._edge_margin = edge_margin
        self._sightings: dict[int, deque[_Sighting]] = {}

    @property
    def remembered_objects(self) -> int:
        return len(self._sightings)

    def update(self, track_id: int, box: BoundingBox, *, scene_x: float, now_ms: int) -> BoxMotion:
        """`scene_x` is how far the whole scene has moved to the right since the start."""
        self._sightings.setdefault(track_id, deque()).append(
            _Sighting(
                at_ms=now_ms,
                log_width=math.log(box.x_max - box.x_min),
                log_height=math.log(box.y_max - box.y_min),
                left=None if box.x_min < self._edge_margin else box.x_min - scene_x,
                right=None if box.x_max > 1 - self._edge_margin else box.x_max - scene_x,
            )
        )
        self._forget_old_sightings(now_ms)

        sightings = self._sightings[track_id]
        width = self._speed([(s.at_ms, s.log_width) for s in sightings])
        height = self._speed([(s.at_ms, s.log_height) for s in sightings])
        return BoxMotion(
            growth_per_s=None if width is None or height is None else min(width, height),
            sideways_per_s=self._sideways(sightings),
        )

    def _sideways(self, sightings: deque[_Sighting]) -> float | None:
        now = sightings[-1]
        sides = []
        if now.left is not None:
            sides.append([(s.at_ms, s.left) for s in sightings if s.left is not None])
        if now.right is not None:
            sides.append([(s.at_ms, s.right) for s in sightings if s.right is not None])
        speeds = [speed for side in sides if (speed := self._speed(side)) is not None]
        if not speeds:
            return None
        if min(speeds) < 0 < max(speeds):
            # The two sides move apart or together: the object changes size, it does not cross.
            return 0.0
        return min(speeds, key=abs)

    def _speed(self, points: list[tuple[int, float]]) -> float | None:
        if len(points) < self._min_measures or points[-1][0] - points[0][0] < self._min_span_ms:
            return None
        return median_slope(points) * _MS_PER_S

    def _forget_old_sightings(self, now_ms: int) -> None:
        for sightings in self._sightings.values():
            while sightings and now_ms - sightings[0].at_ms > self._window_ms:
                sightings.popleft()
        self._sightings = {track_id: kept for track_id, kept in self._sightings.items() if kept}
