"""What is around the person now, for when they ask. Alerts are decided elsewhere."""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from basira.domain.detection import ObjectClass, TrackedObject
from basira.domain.geometry import Zone, ZoneLimits


@dataclass(frozen=True, slots=True)
class Nearby:
    object_class: ObjectClass
    zone: Zone
    distance_m: float | None


@dataclass(frozen=True, slots=True)
class _Seen:
    obj: TrackedObject
    at_ms: int
    sightings: int


class Surroundings:
    """Remembers the last second, so one missed image does not make somebody disappear."""

    def __init__(
        self,
        *,
        zone_limits: ZoneLimits,
        min_sightings: int,
        memory_ms: int,
        max_distance_m: float,
        max_objects: int,
    ) -> None:
        self._zone_limits = zone_limits
        self._min_sightings = min_sightings
        self._memory_ms = memory_ms
        self._max_distance_m = max_distance_m
        self._max_objects = max_objects
        self._seen: dict[int, _Seen] = {}

    def update(self, objects: Iterable[TrackedObject], *, now_ms: int) -> list[Nearby]:
        """Return the nearest objects first. Those at the same place are named once."""
        self._seen = {
            track_id: seen
            for track_id, seen in self._seen.items()
            if now_ms - seen.at_ms <= self._memory_ms
        }
        for obj in objects:
            before = self._seen.get(obj.track_id)
            sightings = 1 if before is None else before.sightings + 1
            self._seen[obj.track_id] = _Seen(obj, now_ms, sightings)

        nearest: dict[tuple[ObjectClass, Zone], Nearby] = {}
        for seen in sorted(self._seen.values(), key=lambda seen: _sort_distance(seen.obj)):
            if seen.sightings < self._min_sightings or not self._is_in_range(seen.obj):
                continue
            zone = self._zone_limits.zone_of(seen.obj.box)
            nearby = Nearby(seen.obj.object_class, zone, seen.obj.distance_m)
            nearest.setdefault((nearby.object_class, zone), nearby)
        return list(nearest.values())[: self._max_objects]

    def _is_in_range(self, obj: TrackedObject) -> bool:
        return obj.distance_m is None or obj.distance_m <= self._max_distance_m


def _sort_distance(obj: TrackedObject) -> float:
    return math.inf if obj.distance_m is None else obj.distance_m
