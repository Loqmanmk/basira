"""Chooses the one thing worth saying, or silence."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from basira.application.ports import Clock
from basira.domain.alert import Alert
from basira.domain.detection import TrackedObject
from basira.domain.hazard import Hazard
from basira.domain.risk.engine import RiskEngine


@dataclass(frozen=True, slots=True)
class Decision:
    hazards: Sequence[Hazard]
    """Every confirmed hazard, even if it was announced before."""
    alert: Alert | None


class Announcer:
    """Keeps state through its engine, so each phone session needs its own announcer."""

    def __init__(self, *, engine: RiskEngine, clock: Clock, max_age_ms: int) -> None:
        self._engine = engine
        self._clock = clock
        self._max_age_ms = max_age_ms

    def decide(self, objects: Iterable[TrackedObject], *, captured_at_ms: int) -> Decision:
        # The engine sees every frame, even a late one, so its memory stays complete.
        hazards = self._engine.assess(objects, now_ms=captured_at_ms)
        if self._clock.now_ms() - captured_at_ms > self._max_age_ms:
            return Decision(hazards, alert=None)
        return Decision(hazards, self._choose(hazards, captured_at_ms))

    def _choose(self, hazards: Sequence[Hazard], captured_at_ms: int) -> Alert | None:
        waiting = [
            hazard for hazard in hazards if self._engine.may_announce(hazard, now_ms=captured_at_ms)
        ]
        if not waiting:
            return None

        hazard = min(waiting, key=_priority)
        self._engine.mark_announced(hazard, now_ms=captured_at_ms)
        return Alert(
            object_class=hazard.obj.object_class,
            level=hazard.level,
            zone=hazard.zone,
            distance_m=hazard.obj.distance_m,
            captured_at_ms=captured_at_ms,
        )


def _priority(hazard: Hazard) -> tuple[int, float, float]:
    """Sort key: the smallest is the most important. Unknown measures come last."""
    time_s = hazard.obj.time_to_contact_s
    distance_m = hazard.obj.distance_m
    return (
        -hazard.level,
        math.inf if time_s is None else time_s,
        math.inf if distance_m is None else distance_m,
    )
