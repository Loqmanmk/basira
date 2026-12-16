"""Checks the downloaded models on the sample photo of Ultralytics. Skipped in CI."""

from pathlib import Path

import cv2
import numpy as np
import pytest
import torch
import ultralytics

from basira.bootstrap import build_detector
from basira.domain.detection import ObjectClass
from basira.infrastructure.settings import load_model_catalog, load_profile

BACKEND_DIR = Path(__file__).parents[2]
CATALOG = load_model_catalog(BACKEND_DIR / "config" / "models.yaml")


@pytest.mark.parametrize("profile_name", ["gpu", "cpu"])
@pytest.mark.parametrize("model_name", sorted(CATALOG.models))
def test_finds_the_bus_and_the_people(profile_name: str, model_name: str) -> None:
    if not (BACKEND_DIR / "models" / CATALOG.models[model_name].file).exists():
        pytest.skip("model not downloaded")
    if profile_name == "gpu" and not torch.cuda.is_available():
        pytest.skip("no GPU")
    profile = load_profile(BACKEND_DIR / "config" / f"{profile_name}.yaml")
    settings = profile.detector.model_copy(update={"model": model_name})
    detector = build_detector(settings, CATALOG, BACKEND_DIR / "models")
    photo = cv2.imread(str(Path(ultralytics.__file__).parent / "assets" / "bus.jpg"))
    assert photo is not None

    detections = detector.detect(np.asarray(photo, dtype=np.uint8))

    found = [detection.object_class for detection in detections]
    assert found.count(ObjectClass.BUS) == 1
    assert found.count(ObjectClass.PERSON) >= 3
    bus = next(d for d in detections if d.object_class is ObjectClass.BUS)
    # The bus fills the width of the photo, in its upper half.
    assert bus.box.x_min < 0.1
    assert bus.box.x_max > 0.9
    assert 0.15 < bus.box.y_min < 0.3
