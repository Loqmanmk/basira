"""Checks the downloaded models on the sample photo of Ultralytics. Skipped in CI."""

from pathlib import Path

import cv2
import numpy as np
import pytest
import torch
import ultralytics

from basira.application.ports import Image
from basira.bootstrap import build_depth_estimator, build_detector
from basira.domain.detection import ObjectClass
from basira.infrastructure.settings import load_model_catalog, load_profile

BACKEND_DIR = Path(__file__).parents[2]
CATALOG = load_model_catalog(BACKEND_DIR / "config" / "models.yaml")


def sample_photo() -> Image:
    photo = cv2.imread(str(Path(ultralytics.__file__).parent / "assets" / "bus.jpg"))
    assert photo is not None
    return np.asarray(photo, dtype=np.uint8)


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

    detections = detector.detect(sample_photo())

    found = [detection.object_class for detection in detections]
    assert found.count(ObjectClass.BUS) == 1
    assert found.count(ObjectClass.PERSON) >= 3
    bus = next(d for d in detections if d.object_class is ObjectClass.BUS)
    # The bus fills the width of the photo, in its upper half.
    assert bus.box.x_min < 0.1
    assert bus.box.x_max > 0.9
    assert 0.15 < bus.box.y_min < 0.3


@pytest.mark.parametrize("profile_name", ["gpu", "cpu"])
def test_people_are_nearer_than_the_bus_behind_them(profile_name: str) -> None:
    profile = load_profile(BACKEND_DIR / "config" / f"{profile_name}.yaml")
    folder = BACKEND_DIR / "models" / CATALOG.depth_models[profile.depth.model].folder
    if not (folder / "model.safetensors").exists():
        pytest.skip("model not downloaded")
    if profile_name == "gpu" and not torch.cuda.is_available():
        pytest.skip("no GPU")
    estimator = build_depth_estimator(profile.depth, CATALOG, BACKEND_DIR / "models")

    depth = estimator.estimate(sample_photo())

    height, width = depth.shape
    # The jeans of the person on the left, and the side of the bus above the second wheel.
    person_m = float(np.median(depth[int(0.72 * height) : int(0.78 * height), int(0.2 * width)]))
    bus_m = float(np.median(depth[int(0.45 * height) : int(0.5 * height), int(0.6 * width)]))
    assert 0.5 < person_m < bus_m < 40
