"""What the use cases need from the outside world."""

from collections.abc import Sequence
from typing import Protocol, TypeAlias

import numpy as np
from numpy.typing import NDArray

from basira.application.frame_result import FrameResult
from basira.domain.detection import Detection, TrackedDetection

Image: TypeAlias = NDArray[np.uint8]
"""Pixels in rows, columns and blue-green-red channels, the order used by OpenCV."""

DepthMap: TypeAlias = NDArray[np.float32]
"""Distance in metres at each point. It covers the whole image, but often with fewer points."""


class Clock(Protocol):
    def now_ms(self) -> int:
        """Return a time that never goes backwards. Its zero has no meaning."""
        ...


class ObjectDetector(Protocol):
    def detect(self, image: Image) -> list[Detection]:
        """Return what is seen in one image, without changing the image."""
        ...


class AnnotatedImageSink(Protocol):
    def write(self, image: Image, result: FrameResult) -> None:
        """Show or save one image with what is known about it, without changing the image."""
        ...


class ObjectTracker(Protocol):
    """Remembers the earlier images, so each phone session needs its own tracker."""

    def update(self, image: Image, detections: Sequence[Detection]) -> list[TrackedDetection]:
        """Return the objects seen in this image, including the new ones.

        The image lets the tracker measure how the camera moved since the last one.
        """
        ...


class DepthEstimator(Protocol):
    def estimate(self, image: Image) -> DepthMap:
        """Return the raw distances of the model, before the correction for the phone."""
        ...
