"""What the use cases need from the outside world."""

from collections.abc import Sequence
from typing import Protocol, TypeAlias

import numpy as np
from numpy.typing import NDArray

from basira.domain.detection import Detection

Image: TypeAlias = NDArray[np.uint8]
"""Pixels in rows, columns and blue-green-red channels, the order used by OpenCV."""


class Clock(Protocol):
    def now_ms(self) -> int:
        """Return a time that never goes backwards. Its zero has no meaning."""
        ...


class ObjectDetector(Protocol):
    def detect(self, image: Image) -> list[Detection]:
        """Return what is seen in one image, without changing the image."""
        ...


class AnnotatedImageSink(Protocol):
    def write(self, image: Image, detections: Sequence[Detection]) -> None:
        """Show or save one image with what was found in it, without changing the image."""
        ...
