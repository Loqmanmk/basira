"""Reads the config files and refuses wrong values at startup, not in the street."""

from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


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


def load_risk_settings(path: Path) -> RiskSettings:
    return RiskSettings.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
