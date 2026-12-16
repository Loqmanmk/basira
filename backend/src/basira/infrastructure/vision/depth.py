"""Estimates distances in metres with Depth Anything V2."""

import os
from pathlib import Path
from typing import Any

import numpy as np
import torch

from basira.application.errors import UserError
from basira.application.ports import DepthMap, Image

# Read once, when the Hugging Face libraries are imported. Basira downloads and checks its models
# itself, so these libraries need no network and have nothing to report.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

from huggingface_hub import constants as hub_constants
from transformers import DepthAnythingForDepthEstimation
from transformers.models.dpt.image_processing_dpt import DPTImageProcessor
from transformers.utils.logging import disable_progress_bar

if not (hub_constants.HF_HUB_OFFLINE and hub_constants.HF_HUB_DISABLE_TELEMETRY):
    raise RuntimeError("huggingface_hub was imported before its privacy options were set")


def load_depth_anything(folder: Path) -> tuple[torch.nn.Module, DPTImageProcessor]:
    """Load a model folder. Check the SHA-256 of its files before calling this."""
    disable_progress_bar()  # type: ignore[no-untyped-call]
    model = DepthAnythingForDepthEstimation.from_pretrained(
        folder, local_files_only=True, use_safetensors=True
    )
    processor = DPTImageProcessor.from_pretrained(folder, local_files_only=True)
    return model, processor


class DepthAnythingEstimator:
    def __init__(
        self,
        model: torch.nn.Module,
        processor: DPTImageProcessor,
        *,
        device: str,
        half_precision: bool,
        image_size_px: int,
    ) -> None:
        if device == "cuda" and not torch.cuda.is_available():
            raise UserError("no usable NVIDIA GPU was found. Use the cpu profile.")
        # The relative models have the same shape, but their numbers are not distances.
        config: Any = model.config
        if config.depth_estimation_type != "metric":
            raise UserError("this depth model does not measure in metres")
        self._device = torch.device(device)
        self._dtype = torch.float16 if half_precision else torch.float32
        self._model = model.to(self._device, self._dtype).eval()
        self._processor = processor
        self._size = {"height": image_size_px, "width": image_size_px}

        # The first estimation is slow. It must not happen while the person is walking.
        self.estimate(np.zeros((image_size_px, image_size_px, 3), dtype=np.uint8))

    @torch.inference_mode()
    def estimate(self, image: Image) -> DepthMap:
        # The model learned with red first, and OpenCV gives blue first.
        red_green_blue = np.ascontiguousarray(image[:, :, ::-1])
        inputs = self._processor(
            images=red_green_blue, size=self._size, return_tensors="pt", device=self._device
        )
        output = self._model(pixel_values=inputs["pixel_values"].to(self._dtype))
        depth: DepthMap = output.predicted_depth[0].float().cpu().numpy()
        return depth
