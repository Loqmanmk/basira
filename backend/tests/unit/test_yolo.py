import os
import subprocess
import sys

import pytest
from ultralytics.models import YOLO

from basira.application.errors import UserError
from basira.domain.detection import ObjectClass
from basira.infrastructure.vision.yolo import YoloDetector


def build(**change: object) -> YoloDetector:
    arguments: dict[str, object] = {
        "classes": {"person": ObjectClass.PERSON},
        "device": "cpu",
        "half_precision": False,
        "image_size_px": 320,
        "min_confidence": 0.4,
    }
    return YoloDetector(YOLO("yolo26n.yaml"), **(arguments | change))  # type: ignore[arg-type]


def test_a_class_unknown_to_the_model_is_refused() -> None:
    """Otherwise a typing mistake in the config would hide a danger for ever."""
    with pytest.raises(UserError, match="persn"):
        build(classes={"persn": ObjectClass.PERSON})


def test_a_missing_gpu_is_said_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("torch.cuda.is_available", lambda: False)

    with pytest.raises(UserError, match="cpu"):
        build(device="cuda")


def test_ultralytics_is_offline_and_loads_safely() -> None:
    """Runs in a new process, because Ultralytics also disables its analytics under pytest."""
    code = """
import basira.infrastructure.vision.yolo
from ultralytics import utils
from ultralytics.utils.events import events
print(utils.ONLINE, utils.AUTOINSTALL, utils.SAFE_LOAD, events.enabled)
"""
    hostile = {"YOLO_OFFLINE": "false", "YOLO_AUTOINSTALL": "true", "ULTRALYTICS_SAFE_LOAD": "0"}
    environment = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST")} | hostile

    result = subprocess.run(  # noqa: S603  # fixed command, no outside input
        [sys.executable, "-c", code], env=environment, capture_output=True, text=True, check=True
    )

    assert result.stdout.split() == ["False", "False", "True", "False"]
