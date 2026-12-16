"""Reads the config files and refuses wrong values at startup, not in the street."""

from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from basira.domain.detection import ObjectClass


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
    time_to_contact_s: ThresholdSettings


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
    max_age_ms: int = Field(gt=0)


class RiskSettings(_Settings):
    zones: ZoneSettings
    approaching_vehicle: ApproachingVehicleSettings
    obstacle: ObstacleSettings
    person: ObstacleSettings
    landmark: LandmarkSettings
    confirmation: ConfirmationSettings
    announcement: AnnouncementSettings


class ModelSettings(_Settings):
    """One model file that Basira trusts."""

    # A plain file name: a path could write outside the models folder.
    file: str = Field(pattern=r"^[A-Za-z0-9_-]+\.pt$")
    url: str = Field(pattern=r"^https://github\.com/")
    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    classes: dict[str, ObjectClass] = Field(min_length=1)


class ModelCatalog(_Settings):
    models: dict[str, ModelSettings]


class DetectorSettings(_Settings):
    model: str
    device: Literal["cuda", "cpu"]
    half_precision: bool
    image_size_px: Annotated[int, Field(ge=32, multiple_of=32)]
    """The model works on blocks of 32 pixels."""
    min_confidence: float = Field(gt=0, lt=1)


class VideoSettings(_Settings):
    max_frame_pixels: int = Field(gt=0)


class ProfileSettings(_Settings):
    detector: DetectorSettings
    video: VideoSettings


def load_risk_settings(path: Path) -> RiskSettings:
    return RiskSettings.model_validate(_read_yaml(path))


def load_model_catalog(path: Path) -> ModelCatalog:
    return ModelCatalog.model_validate(_read_yaml(path))


def load_profile(path: Path) -> ProfileSettings:
    return ProfileSettings.model_validate(_read_yaml(path))


def _read_yaml(path: Path) -> object:
    content: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    return content
