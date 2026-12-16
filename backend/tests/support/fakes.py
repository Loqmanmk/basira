"""Simple replacements for the real adapters."""

from collections.abc import Sequence

import numpy as np

from basira.application.ports import DepthMap, Image
from basira.domain.detection import Detection, MeasuredDetection


class FakeClock:
    """A clock that moves only when the test says so."""

    def __init__(self, now_ms: int = 0) -> None:
        self.time_ms = now_ms

    def now_ms(self) -> int:
        return self.time_ms


class FakeDetector:
    """Returns the same detections for every image."""

    def __init__(self, detections: Sequence[Detection] = ()) -> None:
        self.detections = list(detections)

    def detect(self, image: Image) -> list[Detection]:
        return list(self.detections)


class FakeSink:
    """Remembers what it was asked to write."""

    def __init__(self) -> None:
        self.written: list[tuple[Image, list[MeasuredDetection]]] = []

    def write(self, image: Image, objects: Sequence[MeasuredDetection]) -> None:
        self.written.append((image, list(objects)))


class FakeDepthEstimator:
    """Says that everything is at the same distance."""

    def __init__(self, distance_m: float = 5.0) -> None:
        self.distance_m = distance_m

    def estimate(self, image: Image) -> DepthMap:
        return np.full(image.shape[:2], self.distance_m, dtype=np.float32)
