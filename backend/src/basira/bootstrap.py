"""The only place that connects objects together."""

from pathlib import Path

from basira.application.announcer import Announcer
from basira.application.box_motion import BoxFollower
from basira.application.distance import (
    BoxRegion,
    DistanceMeter,
    DistanceSmoother,
    PersonSizeLimit,
)
from basira.application.errors import UserError
from basira.application.measure_clip import ClipMeasurer
from basira.application.ports import Clock, DepthEstimator, ObjectDetector, ObjectTracker
from basira.application.process_frame import FrameProcessor
from basira.application.surroundings import Surroundings
from basira.domain.calibration import DistanceCorrection
from basira.domain.detection import VEHICLES, ObjectClass
from basira.domain.geometry import Zone, ZoneLimits
from basira.domain.risk.engine import RiskEngine
from basira.domain.risk.rules import (
    ApproachingVehicleRule,
    ComingCloserRule,
    CrossingVehicleRule,
    InformationRule,
    ObstacleRule,
    RiskRule,
    Threshold,
)
from basira.infrastructure.model_files import check_model_file
from basira.infrastructure.settings import (
    DepthSettings,
    DetectorSettings,
    DistanceSettings,
    ModelCatalog,
    RiskSettings,
    ThresholdSettings,
    TrackerSettings,
    ZoneSettings,
)
from basira.infrastructure.vision.composite import CompositeDetector
from basira.infrastructure.vision.depth import DepthAnythingEstimator, load_depth_anything
from basira.infrastructure.vision.tracker import BotSortTracker
from basira.infrastructure.vision.yolo import YoloDetector, load_yolo


def build_announcer(settings: RiskSettings, clock: Clock) -> Announcer:
    """Build a new announcer. It remembers what it saw, so never share it between sessions."""
    engine = RiskEngine(
        rules=_build_rules(settings),
        zone_limits=_zone_limits(settings.zones),
        min_sightings=settings.confirmation.min_sightings,
        min_sightings_urgent=settings.confirmation.min_sightings_urgent,
        sighting_gap_max_ms=settings.confirmation.sighting_gap_max_ms,
        cooldown_ms=settings.announcement.cooldown_ms,
        closer_ratio=settings.announcement.closer_ratio,
    )
    return Announcer(
        engine=engine,
        clock=clock,
        max_age_ms=settings.announcement.max_age_ms,
        cooldown_ms=settings.announcement.cooldown_ms,
        calm_gap_ms=settings.announcement.calm_gap_ms,
        closer_ratio=settings.announcement.closer_ratio,
    )


def build_detector(
    settings: DetectorSettings, catalog: ModelCatalog, models_dir: Path
) -> ObjectDetector:
    names = [settings.model, *settings.extra_models]
    detectors = [_build_one_detector(name, settings, catalog, models_dir) for name in names]
    return detectors[0] if len(detectors) == 1 else CompositeDetector(detectors)


def _build_one_detector(
    name: str, settings: DetectorSettings, catalog: ModelCatalog, models_dir: Path
) -> ObjectDetector:
    model = catalog.models.get(name)
    if model is None:
        raise UserError(f"unknown model {name!r}. Known: {sorted(catalog.models)}")
    return YoloDetector(
        load_yolo(check_model_file(model, models_dir)),
        classes=model.classes,
        device=settings.device,
        half_precision=settings.half_precision,
        image_size_px=settings.image_size_px,
        min_confidence=settings.min_confidence,
    )


def build_depth_estimator(
    settings: DepthSettings, catalog: ModelCatalog, models_dir: Path
) -> DepthEstimator:
    model = catalog.depth_models.get(settings.model)
    if model is None:
        raise UserError(f"unknown model {settings.model!r}. Known: {sorted(catalog.depth_models)}")
    folder = models_dir / model.folder
    for file in model.files:
        check_model_file(file, folder)
    network, processor = load_depth_anything(folder)
    return DepthAnythingEstimator(
        network,
        processor,
        device=settings.device,
        half_precision=settings.half_precision,
        image_size_px=settings.image_size_px,
    )


def build_distance_meter(
    settings: DistanceSettings,
    estimator: DepthEstimator,
    correction: DistanceCorrection | None,
    person_limit: PersonSizeLimit | None = None,
) -> DistanceMeter:
    region = settings.region
    return DistanceMeter(
        estimator,
        region=BoxRegion(
            left=region.left, right=region.right, top=region.top, bottom=region.bottom
        ),
        correction=correction,
        person_limit=person_limit,
    )


def build_tracker(settings: TrackerSettings) -> ObjectTracker:
    """Build a new tracker. It remembers what it saw, so never share it between sessions."""
    return BotSortTracker(
        new_object_confidence=settings.new_object_confidence,
        keep_lost_images=settings.keep_lost_images,
        max_match_cost=settings.max_match_cost,
        motion_compensation_width_px=settings.motion_compensation_width_px,
    )


def build_frame_processor(
    *,
    detector: ObjectDetector,
    tracker: ObjectTracker,
    estimator: DepthEstimator,
    risk: RiskSettings,
    distance: DistanceSettings,
    correction: DistanceCorrection | None,
    clock: Clock,
) -> FrameProcessor:
    """Build the chain of one session. The two models can be shared between sessions."""
    smoothing, box_motion = distance.smoothing, distance.box_motion
    person_limit = PersonSizeLimit(
        max_height_m=distance.person_size.max_height_m,
        vertical_view_deg=distance.person_size.vertical_view_deg,
    )
    return FrameProcessor(
        detector=detector,
        tracker=tracker,
        meter=build_distance_meter(distance, estimator, correction, person_limit),
        smoother=DistanceSmoother(
            window_ms=smoothing.window_ms,
            min_measures_for_speed=smoothing.min_measures_for_speed,
            min_span_for_speed_ms=smoothing.min_span_for_speed_ms,
        ),
        box_follower=BoxFollower(
            window_ms=box_motion.window_ms,
            min_measures=box_motion.min_measures,
            min_span_ms=box_motion.min_span_ms,
            edge_margin=box_motion.edge_margin,
        ),
        announcer=build_announcer(risk, clock),
        surroundings=Surroundings(
            zone_limits=_zone_limits(risk.zones),
            min_sightings=risk.confirmation.min_sightings,
            memory_ms=risk.surroundings.memory_ms,
            max_distance_m=risk.surroundings.max_distance_m,
            max_objects=risk.surroundings.max_objects,
        ),
    )


def build_clip_measurer(
    settings: DistanceSettings,
    zones: ZoneSettings,
    detector: ObjectDetector,
    estimator: DepthEstimator,
) -> ClipMeasurer:
    return ClipMeasurer(
        detector=detector,
        # Raw distances: the correction is what we want to find, or to compare with.
        meter=build_distance_meter(settings, estimator, correction=None),
        zone_limits=_zone_limits(zones),
        every_nth_image=settings.calibration.every_nth_image,
        min_measures=settings.calibration.min_measures_per_clip,
        min_confidence=settings.calibration.min_confidence,
    )


def _zone_limits(settings: ZoneSettings) -> ZoneLimits:
    return ZoneLimits(left=settings.left, right=settings.right)


def _build_rules(settings: RiskSettings) -> list[RiskRule]:
    landmark_distance_m = _threshold(settings.landmark.distance_m)
    return [
        ApproachingVehicleRule(
            min_closing_speed_mps=settings.approaching_vehicle.min_closing_speed_mps,
            max_closing_speed_mps=settings.approaching_vehicle.max_closing_speed_mps,
            side_edge_margin=settings.approaching_vehicle.side_edge_margin,
            side_edge_max_width=settings.approaching_vehicle.side_edge_max_width,
            min_growth_per_s=settings.approaching_vehicle.min_growth_per_s,
            time_to_contact_s=_threshold(settings.approaching_vehicle.time_to_contact_s),
        ),
        CrossingVehicleRule(
            min_sideways_per_s=settings.crossing_vehicle.min_sideways_per_s,
            distance_m=_threshold(settings.crossing_vehicle.distance_m),
        ),
        ComingCloserRule(
            object_classes=frozenset(
                {ObjectClass.PERSON, ObjectClass.BICYCLE, ObjectClass.MOTORCYCLE}
            ),
            min_growth_per_s=settings.coming_closer.min_growth_per_s,
            distance_m=_threshold(settings.coming_closer.distance_m),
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
        InformationRule(
            object_classes=frozenset({ObjectClass.CROSSWALK}),
            zones=frozenset({Zone.CENTER}),
            distance_m=landmark_distance_m,
        ),
        # A stop sign stands beside the road, so it is useful in every zone.
        InformationRule(
            object_classes=frozenset({ObjectClass.STOP_SIGN}),
            zones=frozenset(Zone),
            distance_m=landmark_distance_m,
        ),
        InformationRule(
            object_classes=VEHICLES | {ObjectClass.PERSON},
            zones=frozenset({Zone.LEFT, Zone.RIGHT}),
            distance_m=_threshold(settings.beside.distance_m),
        ),
    ]


def _threshold(settings: ThresholdSettings) -> Threshold:
    return Threshold(enter=settings.enter, exit=settings.exit)
