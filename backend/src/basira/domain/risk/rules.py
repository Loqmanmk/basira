"""One rule per type of danger. A new danger is a new rule: the engine does not change."""

from dataclasses import dataclass
from typing import Protocol

from basira.domain.detection import VEHICLES, ObjectClass, TrackedObject
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel


@dataclass(frozen=True, slots=True)
class Threshold:
    """An upper limit that is harder to leave than to enter.

    Without the gap, a distance that trembles around the limit would switch the alert on and off.
    """

    enter: float
    exit: float

    def __post_init__(self) -> None:
        if not 0 < self.enter <= self.exit:
            raise ValueError(f"impossible threshold: {self}")

    def is_met(self, value: float, *, already_met: bool) -> bool:
        return value < (self.exit if already_met else self.enter)


class RiskRule(Protocol):
    def assess(self, obj: TrackedObject, zone: Zone, held: RiskLevel) -> RiskLevel:
        """Return the level of this object, knowing the level it already holds."""
        ...


@dataclass(frozen=True, slots=True)
class ApproachingVehicleRule:
    """A vehicle that will reach the person soon, from any side."""

    min_closing_speed_mps: float
    """Above walking speed: walking towards a parked car also reduces the distance."""
    max_closing_speed_mps: float
    """Above this, on a city pavement, the speed is a measurement error."""
    side_edge_margin: float
    """A box this close to the left or right side is cut by the image, as a share of its width."""
    side_edge_max_width: float
    """A cut box wider than this share of the image is right in front, not entering from a side."""
    min_growth_per_s: float
    """What comes closer must grow in the image. If it does not, the distance is wrong."""
    time_to_contact_s: Threshold

    def assess(self, obj: TrackedObject, zone: Zone, held: RiskLevel) -> RiskLevel:
        if obj.object_class not in VEHICLES:
            return RiskLevel.IGNORE
        speed = obj.closing_speed_mps
        if speed is None or not self.min_closing_speed_mps <= speed <= self.max_closing_speed_mps:
            return RiskLevel.IGNORE
        if obj.growth_per_s is None or obj.growth_per_s < self.min_growth_per_s:
            return RiskLevel.IGNORE
        # A vehicle that enters the image from a side grows as more of it appears: its distance
        # seems to fall fast. A wide box is not entering: it is close in front, and must count.
        # The bottom edge is not checked: a car close in front fills it.
        box = obj.box
        is_cut = box.x_min < self.side_edge_margin or box.x_max > 1 - self.side_edge_margin
        if is_cut and box.x_max - box.x_min <= self.side_edge_max_width:
            return RiskLevel.IGNORE
        time_s = obj.time_to_contact_s
        if time_s is None:
            return RiskLevel.IGNORE
        is_urgent = self.time_to_contact_s.is_met(time_s, already_met=held >= RiskLevel.URGENT)
        return RiskLevel.URGENT if is_urgent else RiskLevel.IGNORE


@dataclass(frozen=True, slots=True)
class CrossingVehicleRule:
    """A vehicle that cuts the path close in front. It passes, so its distance barely changes."""

    min_sideways_per_s: float
    """In image widths per second."""
    distance_m: Threshold

    def assess(self, obj: TrackedObject, zone: Zone, held: RiskLevel) -> RiskLevel:
        speed = obj.sideways_per_s
        if obj.object_class not in VEHICLES or speed is None or obj.distance_m is None:
            return RiskLevel.IGNORE
        # On a side, only the movement towards the center counts. A vehicle that has passed moves
        # outwards, and so does a parked car when the person walks past it.
        towards_path = {Zone.LEFT: speed, Zone.CENTER: abs(speed), Zone.RIGHT: -speed}[zone]
        if towards_path < self.min_sideways_per_s:
            return RiskLevel.IGNORE
        is_close = self.distance_m.is_met(obj.distance_m, already_met=held >= RiskLevel.URGENT)
        return RiskLevel.URGENT if is_close else RiskLevel.IGNORE


@dataclass(frozen=True, slots=True)
class ComingCloserRule:
    """Somebody who comes and will pass very close, from any side.

    Their size tells it, not their speed: a measured distance trembles more than a person moves.
    """

    object_classes: frozenset[ObjectClass]
    min_growth_per_s: float
    distance_m: Threshold

    def assess(self, obj: TrackedObject, zone: Zone, held: RiskLevel) -> RiskLevel:
        if obj.object_class not in self.object_classes or obj.distance_m is None:
            return RiskLevel.IGNORE
        if obj.growth_per_s is None or obj.growth_per_s < self.min_growth_per_s:
            return RiskLevel.IGNORE
        is_close = self.distance_m.is_met(obj.distance_m, already_met=held >= RiskLevel.WARNING)
        return RiskLevel.WARNING if is_close else RiskLevel.IGNORE


@dataclass(frozen=True, slots=True)
class ObstacleRule:
    """Something the person is about to walk into."""

    object_classes: frozenset[ObjectClass]
    urgent_distance_m: Threshold
    warning_distance_m: Threshold
    warn_when_distance_unknown: bool

    def assess(self, obj: TrackedObject, zone: Zone, held: RiskLevel) -> RiskLevel:
        if obj.object_class not in self.object_classes or zone is not Zone.CENTER:
            return RiskLevel.IGNORE
        if obj.distance_m is None:
            return RiskLevel.WARNING if self.warn_when_distance_unknown else RiskLevel.IGNORE
        if self.urgent_distance_m.is_met(obj.distance_m, already_met=held >= RiskLevel.URGENT):
            return RiskLevel.URGENT
        if self.warning_distance_m.is_met(obj.distance_m, already_met=held >= RiskLevel.WARNING):
            return RiskLevel.WARNING
        return RiskLevel.IGNORE


@dataclass(frozen=True, slots=True)
class InformationRule:
    """Something useful to know that is not in the way: a landmark, or somebody beside."""

    object_classes: frozenset[ObjectClass]
    zones: frozenset[Zone]
    distance_m: Threshold

    def assess(self, obj: TrackedObject, zone: Zone, held: RiskLevel) -> RiskLevel:
        if obj.object_class not in self.object_classes or zone not in self.zones:
            return RiskLevel.IGNORE
        if obj.distance_m is None:
            return RiskLevel.IGNORE
        is_close = self.distance_m.is_met(obj.distance_m, already_met=held >= RiskLevel.INFORMATION)
        return RiskLevel.INFORMATION if is_close else RiskLevel.IGNORE
