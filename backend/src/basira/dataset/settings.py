"""Reads training/config.yaml and refuses wrong values before hours of training."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field


class _Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class EvaluationSettings(_Settings):
    min_confidence: float = Field(gt=0, lt=1)
    min_overlap: float = Field(gt=0, lt=1)
    failure_examples: int = Field(ge=0)


class TrainingSettings(_Settings):
    classes: list[str] = Field(min_length=1)
    base_model: str
    epochs: int = Field(ge=1)
    patience: int = Field(ge=1)
    image_size_px: int = Field(ge=32, multiple_of=32)
    batch: int = Field(ge=1)
    seed: int
    device: Literal["cuda", "cpu"]
    max_duplicate_bits: int = Field(ge=0, le=64)
    min_train_boxes_per_class: int = Field(ge=0)
    evaluation: EvaluationSettings


def load_training_settings(path: Path) -> TrainingSettings:
    return TrainingSettings.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
