"""Compares the alerts of a video with the dangers that a person marked by eye."""

from collections import Counter
from collections.abc import Sequence, Set
from dataclasses import dataclass

from basira.domain.alert import Alert
from basira.domain.detection import VEHICLES, ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel


@dataclass(frozen=True, slots=True)
class ExpectedEvent:
    start_ms: int
    end_ms: int
    objects: frozenset[ObjectClass]
    """Any of these names is correct: a pickup is a car for some people, a truck for others."""
    zones: frozenset[Zone]
    required: bool
    """False: an alert is correct, but silence is too."""
    urgent: bool
    """An urgent alert is justified."""
    note: str

    def is_described_by(self, alert: Alert, *, tolerance_ms: int) -> bool:
        return (
            alert.object_class in self.objects
            and alert.zone in self.zones
            and self.start_ms - tolerance_ms <= alert.captured_at_ms <= self.end_ms + tolerance_ms
        )


@dataclass(frozen=True, slots=True)
class ClipScore:
    caught: Sequence[ExpectedEvent]
    missed: Sequence[ExpectedEvent]
    """Required events without any correct alert."""
    alerts: Sequence[Alert]
    unexpected: Sequence[Alert]
    """Alerts that describe no event at all."""
    false_urgent: Sequence[Alert]
    """Urgent alerts that describe no urgent event."""
    delays_ms: Sequence[int]
    """From the start of each caught event to its first correct alert."""


def score_alerts(
    alerts: Sequence[Alert], events: Sequence[ExpectedEvent], *, tolerance_ms: int
) -> ClipScore:
    """`tolerance_ms` accepts that the marks of a person are not exact."""

    def matching(event: ExpectedEvent) -> list[Alert]:
        return [a for a in alerts if event.is_described_by(a, tolerance_ms=tolerance_ms)]

    found = [(event, matching(event)) for event in events]
    described = [alert for _, correct in found for alert in correct]
    justified = [alert for event, correct in found if event.urgent for alert in correct]
    caught = [(event, correct) for event, correct in found if event.required and correct]
    return ClipScore(
        caught=[event for event, _ in caught],
        missed=[event for event, correct in found if event.required and not correct],
        alerts=alerts,
        unexpected=[alert for alert in alerts if alert not in described],
        false_urgent=[
            alert for alert in alerts if alert.level is RiskLevel.URGENT and alert not in justified
        ],
        delays_ms=[
            max(0, min(alert.captured_at_ms for alert in correct) - event.start_ms)
            for event, correct in caught
        ],
    )


@dataclass(frozen=True, slots=True)
class FunctionScore:
    dangers: int
    caught: int
    alerts: int
    true_alerts: int
    """Something was really there, and the alert was not too strong."""

    def verdict(self, *, min_rate: float, min_dangers: int) -> str:
        """Both rates count: an app that shouts at everything misses nothing."""
        if self.caught < min_rate * self.dangers or self.true_alerts < min_rate * self.alerts:
            return "not reached"
        return "reached" if self.dangers >= min_dangers else "not enough dangers"


def score_by_function(scores: Sequence[ClipScore]) -> dict[str, FunctionScore]:
    """One score for people, one for vehicles, and one for each other object."""
    dangers = Counter(_function_of(e.objects) for s in scores for e in (*s.caught, *s.missed))
    caught = Counter(_function_of(event.objects) for s in scores for event in s.caught)
    alerts = Counter(_function_of({alert.object_class}) for s in scores for alert in s.alerts)
    true_alerts = Counter(
        _function_of({alert.object_class})
        for score in scores
        for alert in score.alerts
        if alert not in score.unexpected and alert not in score.false_urgent
    )
    return {
        name: FunctionScore(dangers[name], caught[name], alerts[name], true_alerts[name])
        for name in dangers | alerts
    }


def _function_of(objects: Set[ObjectClass]) -> str:
    # A rider is a person and a motorbike: what matters is the person.
    if ObjectClass.PERSON in objects:
        return "people"
    return "vehicles" if objects & VEHICLES else min(objects).value
