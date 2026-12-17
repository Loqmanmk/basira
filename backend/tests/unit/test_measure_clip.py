import numpy as np
import pytest
from builders import detected
from fakes import FakeDetector

from basira.application.distance import BoxRegion, DistanceMeter
from basira.application.errors import UserError
from basira.application.measure_clip import ClipMeasurer
from basira.application.ports import DepthMap, Image
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import BoundingBox, Zone, ZoneLimits

REGION = BoxRegion(left=0.25, right=0.75, top=0.5, bottom=0.9)


class BrightnessEstimator:
    """Uses the brightness of the image as the distance, so each image can differ."""

    def estimate(self, image: Image) -> DepthMap:
        return image[:, :, 0].astype(np.float32)


def clip(*distances_m: int) -> list[Image]:
    return [np.full((100, 100, 3), distance, dtype=np.uint8) for distance in distances_m]


def measurer(detections: list[Detection], every_nth_image: int = 1) -> ClipMeasurer:
    return ClipMeasurer(
        detector=FakeDetector(detections),
        meter=DistanceMeter(BrightnessEstimator(), region=REGION, correction=None),
        zone_limits=ZoneLimits(left=0.33, right=0.67),
        every_nth_image=every_nth_image,
        min_measures=3,
        min_confidence=0.4,
    )


def test_gives_the_median_distance_of_the_person() -> None:
    person = detected(ObjectClass.PERSON)

    assert measurer([person]).measure(clip(4, 4, 5, 40, 4)) == pytest.approx(4.0)


def test_skips_images_to_save_time() -> None:
    person = detected(ObjectClass.PERSON)

    distance_m = measurer([person], every_nth_image=2).measure(clip(4, 90, 4, 90, 4, 90))

    assert distance_m == pytest.approx(4.0)


def test_ignores_people_on_the_sides_and_other_objects() -> None:
    others = [detected(ObjectClass.PERSON, Zone.LEFT), detected(ObjectClass.CAR)]

    with pytest.raises(UserError, match="person in the center"):
        measurer(others).measure(clip(4, 4, 4, 4))


def test_measures_the_largest_person_in_the_center() -> None:
    """Someone can walk far behind the helper."""
    image = np.full((100, 100, 3), 3, dtype=np.uint8)
    image[:40] = 20
    helper = detected(ObjectClass.PERSON)
    far_person = Detection(
        object_class=ObjectClass.PERSON,
        box=BoundingBox(x_min=0.48, y_min=0.2, x_max=0.52, y_max=0.35),
        confidence=0.99,
    )

    distance_m = measurer([far_person, helper]).measure([image] * 3)

    assert distance_m == pytest.approx(3.0)


def test_refuses_a_clip_with_too_few_measures() -> None:
    with pytest.raises(UserError, match="2 images"):
        measurer([detected(ObjectClass.PERSON)]).measure(clip(4, 4))


def test_a_weak_detection_is_not_the_helper() -> None:
    shadow = Detection(
        object_class=ObjectClass.PERSON,
        box=BoundingBox(x_min=0.1, y_min=0.1, x_max=0.9, y_max=0.9),
        confidence=0.2,
    )

    with pytest.raises(UserError, match="person in the center"):
        measurer([shadow]).measure(clip(4, 4, 4, 4))
