"""Joins several detectors: the COCO model sees cars and people, our model sees poles."""

from collections.abc import Sequence

from basira.application.ports import Image, ObjectDetector
from basira.domain.detection import Detection


class CompositeDetector:
    def __init__(self, detectors: Sequence[ObjectDetector]) -> None:
        self._detectors = tuple(detectors)

    def detect(self, image: Image) -> list[Detection]:
        # The models learned different classes, so their boxes never describe the same object.
        return [found for detector in self._detectors for found in detector.detect(image)]
