"""Finds objects with an Ultralytics YOLO model."""

import os
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import torch

from basira.application.errors import UserError
from basira.application.ports import Image
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import BoundingBox

# Ultralytics reads these only once, when it is imported. By default it sends usage data, installs
# packages by itself, and loads model files in a way that can run code hidden in them.
os.environ["YOLO_OFFLINE"] = "true"
os.environ["YOLO_AUTOINSTALL"] = "false"
os.environ["ULTRALYTICS_SAFE_LOAD"] = "true"

from ultralytics import utils as ultralytics_utils
from ultralytics.engine.results import Results
from ultralytics.models import YOLO

if ultralytics_utils.ONLINE or not ultralytics_utils.SAFE_LOAD:
    raise RuntimeError("ultralytics was imported before its privacy and safety options were set")

_HALF_PRECISION_BITS = 16
_FULL_PRECISION_BITS = 32


def load_yolo(path: Path) -> YOLO:
    """Load a model file. Check its SHA-256 before calling this."""
    return YOLO(path, task="detect")


class YoloDetector:
    def __init__(
        self,
        model: YOLO,
        *,
        classes: Mapping[str, ObjectClass],
        device: str,
        half_precision: bool,
        image_size_px: int,
        min_confidence: float,
    ) -> None:
        if device == "cuda" and not torch.cuda.is_available():
            raise UserError("no usable NVIDIA GPU was found. Use the cpu profile.")
        unknown = set(classes) - set(model.names.values())
        if unknown:
            raise UserError(f"the model does not know these classes: {sorted(unknown)}")

        self._model = model
        self._classes = {
            index: classes[name] for index, name in model.names.items() if name in classes
        }
        self._device = device
        self._precision_bits = _HALF_PRECISION_BITS if half_precision else _FULL_PRECISION_BITS
        self._image_size_px = image_size_px
        self._min_confidence = min_confidence

        # The first prediction takes seconds. It must not happen while the person is walking.
        self.detect(np.zeros((image_size_px, image_size_px, 3), dtype=np.uint8))

    def detect(self, image: Image) -> list[Detection]:
        results = self._model.predict(
            source=image,
            classes=list(self._classes),
            conf=self._min_confidence,
            imgsz=self._image_size_px,
            device=self._device,
            quantize=self._precision_bits,
            save=False,
            verbose=False,
        )
        result = next(iter(results))
        if not isinstance(result, Results) or result.boxes is None:
            raise RuntimeError("the model did not return boxes")
        boxes = result.boxes
        detections = []
        for corners, class_index, confidence in zip(
            boxes.xyxyn.tolist(), boxes.cls.tolist(), boxes.conf.tolist(), strict=True
        ):
            # Rounding can put a corner slightly outside the image.
            x_min, y_min, x_max, y_max = (min(max(value, 0.0), 1.0) for value in corners)
            if x_min >= x_max or y_min >= y_max:
                continue
            detections.append(
                Detection(
                    object_class=self._classes[int(class_index)],
                    box=BoundingBox(x_min=x_min, y_min=y_min, x_max=x_max, y_max=y_max),
                    confidence=confidence,
                )
            )
        return detections
