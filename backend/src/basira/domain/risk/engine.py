"""Turns the rules into steady decisions, by remembering what happened in earlier frames."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from basira.domain.detection import TrackedObject
from basira.domain.geometry import ZoneLimits
from basira.domain.hazard import Hazard, RiskLevel
from basira.domain.risk.rules import RiskRule

_REAL_LEVELS = (RiskLevel.INFORMATION, RiskLevel.WARNING, RiskLevel.URGENT)


@dataclass(slots=True)
class _Memory:
    """What the engine remembers about one object."""

    last_seen_ms: int
    confirmed: RiskLevel = RiskLevel.IGNORE
    sightings: dict[RiskLevel, int] = field(default_factory=lambda: dict.fromkeys(_REAL_LEVELS, 0))
    """Sightings in a row at this level or higher."""
    announced: RiskLevel = RiskLevel.IGNORE
    announced_at_ms: int | None = None
    announced_distance_m: float | None = None


def is_clearly_closer(now_m: float | None, before_m: float | None, *, ratio: float) -> bool:
    """`ratio` 0.6 means: at 60% of the earlier distance, or less. An unknown distance is not."""
    return now_m is not None and before_m is not None and now_m <= ratio * before_m


class RiskEngine:
    """Keeps state, so each phone session needs its own engine."""

    def __init__(
        self,
        *,
        rules: Sequence[RiskRule],
        zone_limits: ZoneLimits,
        min_sightings: int,
        min_sightings_urgent: int,
        sighting_gap_max_ms: int,
        cooldown_ms: int,
        closer_ratio: float,
    ) -> None:
        self._rules = tuple(rules)
        self._zone_limits = zone_limits
        self._needed_sightings = {
            RiskLevel.INFORMATION: min_sightings,
            RiskLevel.WARNING: min_sightings,
            RiskLevel.URGENT: min_sightings_urgent,
        }
        self._sighting_gap_max_ms = sighting_gap_max_ms
        self._cooldown_ms = cooldown_ms
        self._closer_ratio = closer_ratio
        self._memories: dict[int, _Memory] = {}
        self._last_frame_ms: int | None = None

    @property
    def remembered_objects(self) -> int:
        return len(self._memories)

    def assess(self, objects: Iterable[TrackedObject], *, now_ms: int) -> list[Hazard]:
        """Return the confirmed hazards of this frame, announced before or not."""
        if self._last_frame_ms is not None and now_ms < self._last_frame_ms:
            raise ValueError(f"time went backwards: {self._last_frame_ms} then {now_ms}")
        self._last_frame_ms = now_ms

        hazards: list[Hazard] = []
        seen: set[int] = set()
        for obj in objects:
            if obj.track_id in seen:
                raise ValueError(f"track {obj.track_id} appears twice in one frame")
            seen.add(obj.track_id)
            hazard = self._assess_one(obj, now_ms)
            if hazard.level > RiskLevel.IGNORE:
                hazards.append(hazard)
        self._forget_old_objects(now_ms)
        return hazards

    def may_announce(self, hazard: Hazard, *, now_ms: int) -> bool:
        """Tell if the person must hear it: new, more serious, still urgent, or clearly closer.

        A calm warning is said once. Repeating it would hide the sound of the street.
        """
        memory = self._memories[hazard.obj.track_id]
        if memory.announced_at_ms is None or hazard.level > memory.announced:
            return True
        if now_ms - memory.announced_at_ms < self._cooldown_ms:
            return False
        return hazard.level is RiskLevel.URGENT or is_clearly_closer(
            hazard.obj.distance_m, memory.announced_distance_m, ratio=self._closer_ratio
        )

    def mark_announced(self, hazard: Hazard, *, now_ms: int) -> None:
        memory = self._memories[hazard.obj.track_id]
        memory.announced = hazard.level
        memory.announced_at_ms = now_ms
        memory.announced_distance_m = hazard.obj.distance_m

    def _assess_one(self, obj: TrackedObject, now_ms: int) -> Hazard:
        memory = self._memories.setdefault(obj.track_id, _Memory(last_seen_ms=now_ms))
        if now_ms - memory.last_seen_ms > self._sighting_gap_max_ms:
            memory.confirmed = RiskLevel.IGNORE
            memory.sightings = dict.fromkeys(_REAL_LEVELS, 0)
        memory.last_seen_ms = now_ms

        zone = self._zone_limits.zone_of(obj.box)
        level = max(
            (rule.assess(obj, zone, memory.confirmed) for rule in self._rules),
            default=RiskLevel.IGNORE,
        )
        self._confirm(memory, level)
        return Hazard(obj=obj, zone=zone, level=memory.confirmed)

    def _confirm(self, memory: _Memory, level: RiskLevel) -> None:
        confirmed = RiskLevel.IGNORE
        for candidate in _REAL_LEVELS:
            count = memory.sightings[candidate] + 1 if level >= candidate else 0
            memory.sightings[candidate] = count
            if count >= self._needed_sightings[candidate]:
                confirmed = candidate
        memory.confirmed = confirmed

        # A danger that stops being urgent and becomes urgent again must be spoken again.
        # Lower levels keep waiting for the cooldown: repeating them would only be noise.
        if confirmed < RiskLevel.URGENT:
            memory.announced = min(memory.announced, RiskLevel.WARNING)

    def _forget_old_objects(self, now_ms: int) -> None:
        # After both delays, the memory of an object can no longer change a decision.
        keep_ms = max(self._cooldown_ms, self._sighting_gap_max_ms)
        self._memories = {
            track_id: memory
            for track_id, memory in self._memories.items()
            if now_ms - memory.last_seen_ms <= keep_ms
        }
