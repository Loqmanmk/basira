"""The only place that connects objects together."""

from basira.application.announcer import Announcer
from basira.application.ports import Clock
from basira.domain.detection import VEHICLES, ObjectClass
from basira.domain.geometry import Zone, ZoneLimits
from basira.domain.risk.engine import RiskEngine
from basira.domain.risk.rules import (
    ApproachingVehicleRule,
    LandmarkRule,
    ObstacleRule,
    RiskRule,
    Threshold,
)
from basira.infrastructure.settings import RiskSettings, ThresholdSettings


def build_announcer(settings: RiskSettings, clock: Clock) -> Announcer:
    """Build a new announcer. It remembers what it saw, so never share it between sessions."""
    engine = RiskEngine(
        rules=_build_rules(settings),
        zone_limits=ZoneLimits(left=settings.zones.left, right=settings.zones.right),
        min_sightings=settings.confirmation.min_sightings,
        min_sightings_urgent=settings.confirmation.min_sightings_urgent,
        sighting_gap_max_ms=settings.confirmation.sighting_gap_max_ms,
        cooldown_ms=settings.announcement.cooldown_ms,
    )
    return Announcer(engine=engine, clock=clock, max_age_ms=settings.announcement.max_age_ms)


def _build_rules(settings: RiskSettings) -> list[RiskRule]:
    landmark_distance_m = _threshold(settings.landmark.distance_m)
    return [
        ApproachingVehicleRule(
            min_closing_speed_mps=settings.approaching_vehicle.min_closing_speed_mps,
            time_to_contact_s=_threshold(settings.approaching_vehicle.time_to_contact_s),
        ),
        ObstacleRule(
            object_classes=VEHICLES | {ObjectClass.STAIRS, ObjectClass.POLE},
            urgent_distance_m=_threshold(settings.obstacle.urgent_distance_m),
            warning_distance_m=_threshold(settings.obstacle.warning_distance_m),
            warn_when_distance_unknown=True,
        ),
        ObstacleRule(
            object_classes=frozenset({ObjectClass.PERSON}),
            urgent_distance_m=_threshold(settings.person.urgent_distance_m),
            warning_distance_m=_threshold(settings.person.warning_distance_m),
            warn_when_distance_unknown=False,
        ),
        LandmarkRule(
            object_classes=frozenset({ObjectClass.CROSSWALK}),
            zones=frozenset({Zone.CENTER}),
            distance_m=landmark_distance_m,
        ),
        # A stop sign stands beside the road, so it is useful in every zone.
        LandmarkRule(
            object_classes=frozenset({ObjectClass.STOP_SIGN}),
            zones=frozenset(Zone),
            distance_m=landmark_distance_m,
        ),
    ]


def _threshold(settings: ThresholdSettings) -> Threshold:
    return Threshold(enter=settings.enter, exit=settings.exit)
