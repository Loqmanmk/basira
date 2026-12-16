"""Simple replacements for the real adapters."""

from collections.abc import Sequence

from basira.application.ports import Image
from basira.domain.detection import Detection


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
        self.written: list[tuple[Image, list[Detection]]] = []

    def write(self, image: Image, detections: Sequence[Detection]) -> None:
        self.written.append((image, list(detections)))
