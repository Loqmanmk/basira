import os
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from transformers.models.dpt.image_processing_dpt import DPTImageProcessor

from basira.application.errors import UserError
from basira.infrastructure.vision.depth import DepthAnythingEstimator


class SpyModel(torch.nn.Module):
    """Keeps what it receives and says that everything is at 5 m."""

    def __init__(self, depth_type: str = "metric") -> None:
        super().__init__()
        self.config = SimpleNamespace(depth_estimation_type=depth_type)
        self.received = torch.empty(0)

    def forward(self, pixel_values: torch.Tensor) -> SimpleNamespace:
        self.received = pixel_values
        return SimpleNamespace(predicted_depth=torch.full(pixel_values.shape[-2:], 5.0)[None])


def build(model: SpyModel, device: str = "cpu") -> DepthAnythingEstimator:
    processor = DPTImageProcessor(ensure_multiple_of=14, keep_aspect_ratio=True)
    return DepthAnythingEstimator(
        model, processor, device=device, half_precision=False, image_size_px=112
    )


def test_the_model_receives_red_green_blue() -> None:
    """OpenCV gives blue first. A wrong order gives worse distances without any error."""
    model = SpyModel()
    red = np.zeros((112, 112, 3), dtype=np.uint8)
    red[:, :, 2] = 255

    build(model).estimate(red)

    channel_means = model.received[0].mean(dim=(1, 2))
    assert int(channel_means.argmax()) == 0


def test_the_configured_image_size_is_used() -> None:
    model = SpyModel()

    build(model).estimate(np.zeros((720, 1280, 3), dtype=np.uint8))

    assert min(model.received.shape[-2:]) == 112


def test_a_model_without_metres_is_refused() -> None:
    """The relative version of the model has the same shape, but its numbers are not metres."""
    with pytest.raises(UserError, match="metres"):
        build(SpyModel(depth_type="relative"))


def test_a_missing_gpu_is_said_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("torch.cuda.is_available", lambda: False)

    with pytest.raises(UserError, match="cpu"):
        build(SpyModel(), device="cuda")


def test_hugging_face_is_offline_and_sends_nothing() -> None:
    code = """
import basira.infrastructure.vision.depth
from huggingface_hub import constants
print(constants.HF_HUB_OFFLINE, constants.HF_HUB_DISABLE_TELEMETRY)
"""
    hostile = {"HF_HUB_OFFLINE": "0", "HF_HUB_DISABLE_TELEMETRY": "0"}

    result = subprocess.run(  # noqa: S603  # fixed command, no outside input
        [sys.executable, "-c", code],
        env=dict(os.environ) | hostile,
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.split() == ["True", "True"]
