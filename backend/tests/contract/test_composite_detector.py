"""The combined detector joins several models, and adds nothing of its own."""

from pathlib import Path

import numpy as np
import pytest
from builders import detected
from fakes import FakeDetector

from basira import bootstrap
from basira.application.ports import Image
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import Zone
from basira.infrastructure.settings import DetectorSettings, ModelCatalog, load_profile
from basira.infrastructure.vision.composite import CompositeDetector

CONFIG_DIR = Path(__file__).parents[2] / "config"
IMAGE: Image = np.zeros((48, 64, 3), dtype=np.uint8)


class SpyDetector:
    def __init__(self) -> None:
        self.images: list[Image] = []

    def detect(self, image: Image) -> list[Detection]:
        self.images.append(image)
        return []


def test_returns_what_each_model_found() -> None:
    coco = FakeDetector([detected(ObjectClass.CAR), detected(ObjectClass.PERSON, Zone.LEFT)])
    street = FakeDetector([detected(ObjectClass.POLE)])

    found = CompositeDetector([coco, street]).detect(IMAGE)

    assert [item.object_class for item in found] == [
        ObjectClass.CAR,
        ObjectClass.PERSON,
        ObjectClass.POLE,
    ]


def test_every_model_sees_the_same_image() -> None:
    first, second = SpyDetector(), SpyDetector()

    CompositeDetector([first, second]).detect(IMAGE)

    assert first.images == [IMAGE]
    assert second.images == [IMAGE]


def test_nothing_found_gives_nothing() -> None:
    assert CompositeDetector([FakeDetector(), FakeDetector()]).detect(IMAGE) == []


def test_the_extra_models_of_the_profile_are_joined(monkeypatch: pytest.MonkeyPatch) -> None:
    """Our own model adds poles to what the COCO model finds."""
    built: list[str] = []

    def build_one(name: str, settings: DetectorSettings, *_: object) -> FakeDetector:
        built.append(name)
        return FakeDetector([detected(ObjectClass.POLE if name == "street" else ObjectClass.CAR)])

    monkeypatch.setattr(bootstrap, "_build_one_detector", build_one)
    settings = load_profile(CONFIG_DIR / "gpu.yaml").detector
    settings = settings.model_copy(update={"extra_models": ["street"]})

    catalog = ModelCatalog(models={}, depth_models={})

    detector = bootstrap.build_detector(settings, catalog, Path("unused"))

    assert built == ["yolo26s", "street"]
    assert [item.object_class for item in detector.detect(IMAGE)] == [
        ObjectClass.CAR,
        ObjectClass.POLE,
    ]


def test_one_model_is_not_wrapped() -> None:
    settings = load_profile(CONFIG_DIR / "gpu.yaml").detector

    assert settings.extra_models == [], "our own model stays off until it is trained"
