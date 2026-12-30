"""Reads the config files and refuses wrong values at startup, not in the street."""

from ipaddress import IPv4Address
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from basira.application.score_alerts import ExpectedEvent
from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone

# A Hugging Face address must contain a commit, because the files of a branch can change.
_TRUSTED_URL = r"^https://(github\.com/|huggingface\.co/[^/]+/[^/]+/resolve/[0-9a-f]{40}/)[^?#]+$"


class _Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class ThresholdSettings(_Settings):
    enter: float = Field(gt=0)
    exit: float

    @model_validator(mode="after")
    def _exit_is_not_before_enter(self) -> Self:
        if self.exit < self.enter:
            raise ValueError("exit must not be smaller than enter")
        return self


class ZoneSettings(_Settings):
    left: float = Field(gt=0, lt=1)
    right: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def _left_is_before_right(self) -> Self:
        if self.left >= self.right:
            raise ValueError("left must be smaller than right")
        return self


class ApproachingVehicleSettings(_Settings):
    min_closing_speed_mps: float = Field(gt=0)
    max_closing_speed_mps: float = Field(gt=0)
    side_edge_margin: float = Field(ge=0, lt=0.5)
    side_edge_max_width: float = Field(gt=0, le=1)
    min_growth_per_s: float = Field(ge=0)
    time_to_contact_s: ThresholdSettings

    @model_validator(mode="after")
    def _speeds_in_order(self) -> Self:
        if self.max_closing_speed_mps <= self.min_closing_speed_mps:
            raise ValueError("max_closing_speed_mps must be above min_closing_speed_mps")
        return self


class CrossingVehicleSettings(_Settings):
    min_sideways_per_s: float = Field(gt=0)
    distance_m: ThresholdSettings


class ComingCloserSettings(_Settings):
    min_growth_per_s: float = Field(gt=0)
    distance_m: ThresholdSettings


class ObstacleSettings(_Settings):
    urgent_distance_m: ThresholdSettings
    warning_distance_m: ThresholdSettings


class LandmarkSettings(_Settings):
    distance_m: ThresholdSettings


class ConfirmationSettings(_Settings):
    min_sightings: int = Field(ge=1)
    min_sightings_urgent: int = Field(ge=1)
    sighting_gap_max_ms: int = Field(gt=0)


class AnnouncementSettings(_Settings):
    cooldown_ms: int = Field(gt=0)
    closer_ratio: float = Field(gt=0, lt=1)
    calm_gap_ms: int = Field(ge=0)
    max_age_ms: int = Field(gt=0)


class SurroundingsSettings(_Settings):
    max_distance_m: float = Field(gt=0)
    max_objects: int = Field(ge=1)
    memory_ms: int = Field(gt=0)


class RiskSettings(_Settings):
    zones: ZoneSettings
    approaching_vehicle: ApproachingVehicleSettings
    crossing_vehicle: CrossingVehicleSettings
    coming_closer: ComingCloserSettings
    obstacle: ObstacleSettings
    person: ObstacleSettings
    landmark: LandmarkSettings
    beside: LandmarkSettings
    confirmation: ConfirmationSettings
    announcement: AnnouncementSettings
    surroundings: SurroundingsSettings


class ModelFile(_Settings):
    """One file that Basira trusts."""

    # A plain file name: a path could write outside the models folder.
    file: str = Field(pattern=r"^[A-Za-z0-9_-]+\.(pt|safetensors|json)$")
    url: str | None = Field(default=None, pattern=_TRUSTED_URL)
    """None for a model trained here: it is never downloaded, but its hash is still checked."""
    size_bytes: int | None = Field(default=None, gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _download_has_a_size(self) -> Self:
        if (self.url is None) != (self.size_bytes is None):
            raise ValueError("a file to download needs both url and size_bytes")
        return self


class ModelSettings(ModelFile):
    classes: dict[str, ObjectClass] = Field(min_length=1)


class DepthModelSettings(_Settings):
    folder: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    files: list[ModelFile] = Field(min_length=1)


class ModelCatalog(_Settings):
    models: dict[str, ModelSettings]
    depth_models: dict[str, DepthModelSettings]


class DetectorSettings(_Settings):
    model: str
    device: Literal["cuda", "cpu"]
    half_precision: bool
    image_size_px: Annotated[int, Field(ge=32, multiple_of=32)]
    """The model works on blocks of 32 pixels."""
    min_confidence: float = Field(gt=0, lt=1)
    extra_models: list[str] = Field(default_factory=list)
    """Models joined to the main one, like our model of poles, stairs and crosswalks."""


class DepthSettings(_Settings):
    model: str
    device: Literal["cuda", "cpu"]
    half_precision: bool
    image_size_px: Annotated[int, Field(ge=14, multiple_of=14)]
    """The shorter side. The model works on blocks of 14 pixels."""


class VideoSettings(_Settings):
    max_frame_pixels: int = Field(gt=0)


class ProfileSettings(_Settings):
    detector: DetectorSettings
    depth: DepthSettings
    video: VideoSettings


class RegionSettings(_Settings):
    left: float = Field(ge=0, le=1)
    right: float = Field(ge=0, le=1)
    top: float = Field(ge=0, le=1)
    bottom: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _is_not_empty(self) -> Self:
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("the region is empty")
        return self


class SmoothingSettings(_Settings):
    window_ms: int = Field(gt=0)
    min_measures_for_speed: int = Field(ge=2)
    min_span_for_speed_ms: int = Field(gt=0)


class BoxMotionSettings(_Settings):
    window_ms: int = Field(gt=0)
    min_measures: int = Field(ge=2)
    min_span_ms: int = Field(gt=0)
    edge_margin: float = Field(ge=0, lt=0.5)


class PersonSizeSettings(_Settings):
    max_height_m: float = Field(gt=0)
    vertical_view_deg: float = Field(gt=0, lt=180)


class CalibrationSettings(_Settings):
    every_nth_image: int = Field(ge=1)
    min_measures_per_clip: int = Field(ge=1)
    min_confidence: float = Field(gt=0, lt=1)


class LiveSetupSettings(_Settings):
    fit_distances_m: list[float] = Field(min_length=3)
    check_distances_m: list[float] = Field(min_length=1)
    images_per_distance: int = Field(ge=1)
    timeout_ms: int = Field(gt=0)


class DistanceGoalSettings(_Settings):
    min_distance_m: float = Field(gt=0)
    max_distance_m: float = Field(gt=0)
    max_mean_error: float = Field(gt=0, lt=1)


class DistanceSettings(_Settings):
    region: RegionSettings
    smoothing: SmoothingSettings
    box_motion: BoxMotionSettings
    person_size: PersonSizeSettings
    calibration: CalibrationSettings
    live_setup: LiveSetupSettings
    goal: DistanceGoalSettings


class PhoneSettings(_Settings):
    """The distance correction of one phone, valid only for the model that made it."""

    scale: float = Field(gt=0)
    offset_m: float
    distances_m: list[float]
    depth_model: str
    depth_image_size_px: int
    mean_error: float | None = Field(default=None, ge=0)
    """Measured at other distances than the correction. None: never checked."""


class TrackerSettings(_Settings):
    new_object_confidence: float = Field(gt=0, lt=1)
    keep_lost_images: int = Field(ge=1)
    max_match_cost: float = Field(gt=0, lt=1)
    motion_compensation_width_px: int = Field(ge=32)


class SubtitleSettings(_Settings):
    duration_ms: int = Field(gt=0)


class EventSettings(_Settings):
    """One danger marked by a person in a video."""

    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    objects: list[ObjectClass] = Field(min_length=1)
    zones: list[Zone] = Field(min_length=1)
    required: bool
    urgent: bool
    note: str

    @model_validator(mode="after")
    def _ends_after_its_start(self) -> Self:
        if self.end_s <= self.start_s:
            raise ValueError("an event must end after its start")
        return self

    def to_event(self) -> ExpectedEvent:
        return ExpectedEvent(
            start_ms=round(self.start_s * 1000),
            end_ms=round(self.end_s * 1000),
            objects=frozenset(self.objects),
            zones=frozenset(self.zones),
            required=self.required,
            urgent=self.urgent,
            note=self.note,
        )


class MarkedClipSettings(_Settings):
    source: str
    events: list[EventSettings]


class MarksSettings(_Settings):
    """The dangers of several videos. The name of a clip is its file name, without `.mp4`."""

    clips: dict[Annotated[str, Field(pattern=r"^[a-z0-9-]+$")], MarkedClipSettings] = Field(
        min_length=1
    )


class DetectionGoalSettings(_Settings):
    min_rate: float = Field(gt=0, le=1)
    min_dangers: int = Field(ge=1)


class PipelineSettings(_Settings):
    images_per_second: float = Field(gt=0)
    mark_tolerance_ms: int = Field(ge=0)
    detection_goal: DetectionGoalSettings
    tracker: TrackerSettings
    subtitles: SubtitleSettings


class FrameLimitSettings(_Settings):
    max_bytes: int = Field(gt=0)
    max_pixels: int = Field(gt=0)
    max_side_px: int = Field(gt=0)


class ServerSettings(_Settings):
    port: int = Field(ge=1, le=65535)
    hotspot_address: IPv4Address
    max_sessions: int = Field(ge=1)
    max_waiting_connections: int = Field(ge=1)
    hello_timeout_ms: int = Field(gt=0)
    idle_timeout_ms: int = Field(gt=0)
    max_messages_per_second: int = Field(ge=1)
    heartbeat_ms: int = Field(gt=0)
    demo_stale_ms: int = Field(gt=0)
    frames: FrameLimitSettings


def load_server_settings(path: Path) -> ServerSettings:
    return ServerSettings.model_validate(_read_yaml(path))


def load_marks(path: Path) -> MarksSettings:
    return MarksSettings.model_validate(_read_yaml(path))


def load_pipeline_settings(path: Path) -> PipelineSettings:
    return PipelineSettings.model_validate(_read_yaml(path))


def load_distance_settings(path: Path) -> DistanceSettings:
    return DistanceSettings.model_validate(_read_yaml(path))


def load_phone(path: Path) -> PhoneSettings:
    return PhoneSettings.model_validate(_read_yaml(path))


def save_phone(path: Path, phone: PhoneSettings, *, replace: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # "x" refuses to replace a correction that may have taken an hour of work.
    with path.open("w" if replace else "x", encoding="utf-8", newline="\n") as file:
        file.write("# Written by basira. Measure again instead of editing it.\n")
        yaml.safe_dump(phone.model_dump(), file, sort_keys=False)


def load_risk_settings(path: Path) -> RiskSettings:
    return RiskSettings.model_validate(_read_yaml(path))


def load_model_catalog(path: Path) -> ModelCatalog:
    return ModelCatalog.model_validate(_read_yaml(path))


def load_profile(path: Path) -> ProfileSettings:
    return ProfileSettings.model_validate(_read_yaml(path))


def _read_yaml(path: Path) -> object:
    content: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    return content
