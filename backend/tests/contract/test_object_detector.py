"""What every ObjectDetector must respect, whether it is a fake or a real model.

YOLO runs here with random weights, so CI tests the real code without downloading a model.
The detections then make no sense, but their form must still be right.
"""

from collections.abc import Callable

import numpy as np
import pytest
import torch
from builders import box_in
from fakes import FakeDetector
from ultralytics.models import YOLO

from basira.application.ports import Image, ObjectDetector
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import Zone
from basira.infrastructure.vision.yolo import YoloDetector

# A model without training has numbers instead of class names.
CLASSES = {"0": ObjectClass.PERSON, "2": ObjectClass.CAR}


def fake_detector() -> ObjectDetector:
    return FakeDetector(
        [Detection(object_class=ObjectClass.CAR, box=box_in(Zone.LEFT), confidence=0.9)]
    )


def yolo_with_random_weights() -> ObjectDetector:
    torch.manual_seed(0)
    return YoloDetector(
        YOLO("yolo26n.yaml"),
        classes=CLASSES,
        device="cpu",
        half_precision=False,
        image_size_px=320,
        # Random weights are never sure of anything, so almost everything is accepted.
        min_confidence=0.00001,
    )


@pytest.fixture(params=[fake_detector, yolo_with_random_weights], scope="module")
def detector(request: pytest.FixtureRequest) -> ObjectDetector:
    build: Callable[[], ObjectDetector] = request.param
    return build()


def noise(height: int, width: int) -> Image:
    return np.random.default_rng(0).integers(0, 256, (height, width, 3), dtype=np.uint8)


@pytest.mark.parametrize(("height", "width"), [(720, 1280), (1280, 720), (97, 33)])
def test_returns_valid_detections_for_any_image_shape(
    detector: ObjectDetector, height: int, width: int
) -> None:
    detections = detector.detect(noise(height, width))

    assert detections, "the checks below need at least one detection"
    assert all(isinstance(detection, Detection) for detection in detections)
    assert {detection.object_class for detection in detections} <= set(CLASSES.values())


def test_does_not_change_the_image(detector: ObjectDetector) -> None:
    image = noise(240, 320)
    before = image.copy()

    detector.detect(image)

    assert np.array_equal(image, before)


def test_gives_the_same_answer_twice(detector: ObjectDetector) -> None:
    image = noise(240, 320)

    assert detector.detect(image) == detector.detect(image)
