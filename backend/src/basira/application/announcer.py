"""Chooses the one thing worth saying, or silence."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from basira.application.ports import Clock
from basira.domain.alert import Alert
from basira.domain.detection import ObjectClass, TrackedObject
from basira.domain.geometry import Zone
from basira.domain.hazard import Hazard, RiskLevel
from basira.domain.risk.engine import RiskEngine, is_clearly_closer


@dataclass(frozen=True, slots=True)
class Decision:
    hazards: Sequence[Hazard]
    """Every confirmed hazard, even if it was announced before."""
    alert: Alert | None


@dataclass(frozen=True, slots=True)
class _Said:
    at_ms: int
    distance_m: float | None


class Announcer:
    """Keeps state through its engine, so each phone session needs its own announcer."""

    def __init__(
        self,
        *,
        engine: RiskEngine,
        clock: Clock,
        max_age_ms: int,
        cooldown_ms: int,
        calm_gap_ms: int,
        closer_ratio: float,
    ) -> None:
        self._engine = engine
        self._clock = clock
        self._max_age_ms = max_age_ms
        self._cooldown_ms = cooldown_ms
        self._calm_gap_ms = calm_gap_ms
        self._closer_ratio = closer_ratio
        self._last_alert_ms: int | None = None
        self._said: dict[tuple[ObjectClass, Zone], _Said] = {}

    def decide(self, objects: Iterable[TrackedObject], *, captured_at_ms: int) -> Decision:
        # The engine sees every frame, even a late one, so its memory stays complete.
        hazards = self._engine.assess(objects, now_ms=captured_at_ms)
        if self._clock.now_ms() - captured_at_ms > self._max_age_ms:
            return Decision(hazards, alert=None)
        return Decision(hazards, self._choose(hazards, captured_at_ms))

    def _choose(self, hazards: Sequence[Hazard], captured_at_ms: int) -> Alert | None:
        waiting = [
            hazard
            for hazard in hazards
            if self._engine.may_announce(hazard, now_ms=captured_at_ms)
            and (hazard.level is RiskLevel.URGENT or self._may_say_calmly(hazard, captured_at_ms))
        ]
        if not waiting:
            return None

        hazard = min(waiting, key=_priority)
        self._last_alert_ms = captured_at_ms
        self._said[_phrase_of(hazard)] = _Said(captured_at_ms, hazard.obj.distance_m)
        for other in waiting:
            # "Personne devant" also describes the other people in front, if they are not nearer.
            if _phrase_of(other) == _phrase_of(hazard) and not self._is_closer(other, hazard):
                self._engine.mark_announced(other, now_ms=captured_at_ms)
        return Alert(
            object_class=hazard.obj.object_class,
            level=hazard.level,
            zone=hazard.zone,
            distance_m=hazard.obj.distance_m,
            captured_at_ms=captured_at_ms,
        )

    def _may_say_calmly(self, hazard: Hazard, now_ms: int) -> bool:
        """Leave silence between phrases, so the person hears the street, and each phrase ends."""
        if self._last_alert_ms is not None and now_ms - self._last_alert_ms < self._calm_gap_ms:
            return False
        said = self._said.get(_phrase_of(hazard))
        # Somebody else at the same place, or the same person with a new number.
        return (
            said is None
            or now_ms - said.at_ms >= self._cooldown_ms
            or is_clearly_closer(hazard.obj.distance_m, said.distance_m, ratio=self._closer_ratio)
        )

    def _is_closer(self, hazard: Hazard, than: Hazard) -> bool:
        return is_clearly_closer(
            hazard.obj.distance_m, than.obj.distance_m, ratio=self._closer_ratio
        )


def _phrase_of(hazard: Hazard) -> tuple[ObjectClass, Zone]:
    return hazard.obj.object_class, hazard.zone


def _priority(hazard: Hazard) -> tuple[int, float, float]:
    """Sort key: the smallest is the most important. Unknown measures come last."""
    time_s = hazard.obj.time_to_contact_s
    distance_m = hazard.obj.distance_m
    return (
        -hazard.level,
        math.inf if time_s is None else time_s,
        math.inf if distance_m is None else distance_m,
    )
