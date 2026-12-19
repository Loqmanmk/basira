"""Simple replacements for the real adapters."""

from collections.abc import Sequence

import numpy as np

from basira.application.frame_result import FrameResult
from basira.application.ports import DepthMap, Image
from basira.domain.detection import Detection, TrackedDetection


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
        self.written: list[tuple[Image, FrameResult]] = []

    def write(self, image: Image, result: FrameResult) -> None:
        self.written.append((image, result))


class FakeDepthEstimator:
    """Says that everything is at the same distance."""

    def __init__(self, distance_m: float = 5.0) -> None:
        self.distance_m = distance_m

    def estimate(self, image: Image) -> DepthMap:
        return np.full(image.shape[:2], self.distance_m, dtype=np.float32)


class FakeTracker:
    """Gives the same number to the nearest object of the image before."""

    _MAX_MOVE = 0.1

    def __init__(self) -> None:
        self._last: dict[int, float] = {}
        self._next_id = 1

    def update(self, image: Image, detections: Sequence[Detection]) -> list[TrackedDetection]:
        free = dict(self._last)
        result = []
        for detection in detections:
            center_x = detection.box.center_x
            track_id = min(free, key=lambda known: abs(free[known] - center_x), default=None)
            if track_id is None or abs(free[track_id] - center_x) > self._MAX_MOVE:
                track_id = self._next_id
                self._next_id += 1
            else:
                del free[track_id]
            self._last[track_id] = center_x
            result.append(TrackedDetection(track_id, detection))
        return result
