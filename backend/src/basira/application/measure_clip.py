"""Measures how far the helper is in a short clip."""

from collections.abc import Iterable
from itertools import islice
from statistics import median

from basira.application.distance import DistanceMeter
from basira.application.errors import UserError
from basira.application.ports import Image, ObjectDetector
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import Zone, ZoneLimits


class ClipMeasurer:
    def __init__(
        self,
        *,
        detector: ObjectDetector,
        meter: DistanceMeter,
        zone_limits: ZoneLimits,
        every_nth_image: int,
        min_measures: int,
        min_confidence: float,
    ) -> None:
        self._detector = detector
        self._meter = meter
        self._zone_limits = zone_limits
        self._every_nth_image = every_nth_image
        self._min_measures = min_measures
        self._min_confidence = min_confidence

    def measure(self, images: Iterable[Image]) -> float:
        """Return the median distance of the person in the center, in meters."""
        distances_m = []
        for image in islice(images, 0, None, self._every_nth_image):
            distance_m = self.measure_image(image)
            if distance_m is not None:
                distances_m.append(distance_m)
        if len(distances_m) < self._min_measures:
            raise UserError(
                f"a person in the center was measured in only {len(distances_m)} images, "
                f"and {self._min_measures} are needed"
            )
        return median(distances_m)

    def measure_image(self, image: Image) -> float | None:
        """Return the distance of the person in the center, or `None` if there is nobody."""
        helper = self._find_helper(self._detector.detect(image))
        if helper is None:
            return None
        [measured] = self._meter.measure(image, [helper])
        return measured.distance_m

    def _find_helper(self, detections: Iterable[Detection]) -> Detection | None:
        people = [
            detection
            for detection in detections
            if detection.object_class is ObjectClass.PERSON
            and detection.confidence >= self._min_confidence
            and self._zone_limits.zone_of(detection.box) is Zone.CENTER
        ]
        # Someone else may walk by, far behind the helper.
        return max(people, key=lambda person: person.box.area, default=None)
