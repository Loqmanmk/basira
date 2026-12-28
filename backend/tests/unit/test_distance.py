import random

import numpy as np
import pytest
from builders import detected
from fakes import FakeDepthEstimator

from basira.application.distance import (
    BoxRegion,
    DistanceMeter,
    DistanceSmoother,
    MotionEstimate,
    PersonSizeLimit,
)
from basira.application.ports import DepthMap, Image
from basira.domain.calibration import DistanceCorrection
from basira.domain.detection import Detection, ObjectClass
from basira.domain.geometry import BoundingBox

REGION = BoxRegion(left=0.25, right=0.75, top=0.5, bottom=0.9)
IMAGE = np.zeros((100, 100, 3), dtype=np.uint8)
FRAME_MS = 100


class MapEstimator:
    def __init__(self, depth: DepthMap) -> None:
        self.depth = depth
        self.calls = 0

    def estimate(self, image: Image) -> DepthMap:
        self.calls += 1
        return self.depth


def depth_map(background_m: float = 30.0) -> DepthMap:
    return np.full((100, 100), background_m, dtype=np.float32)


class TestDistanceMeter:
    # The box of `detected` covers columns 40 to 60 and rows 40 to 80.
    def test_uses_the_lower_center_of_the_box(self) -> None:
        depth = depth_map()
        depth[60:76, 45:55] = 4.0
        meter = DistanceMeter(MapEstimator(depth), region=REGION, correction=None)

        [measured] = meter.measure(IMAGE, [detected(ObjectClass.CAR)])

        assert measured.distance_m == pytest.approx(4.0)
        assert measured.detection == detected(ObjectClass.CAR)

    def test_a_few_wrong_points_do_not_matter(self) -> None:
        depth = depth_map(background_m=4.0)
        depth[60:63, 45:55] = 80.0
        meter = DistanceMeter(MapEstimator(depth), region=REGION, correction=None)

        [measured] = meter.measure(IMAGE, [detected(ObjectClass.CAR)])

        assert measured.distance_m == pytest.approx(4.0)

    def test_the_depth_map_can_be_smaller_than_the_image(self) -> None:
        depth = np.full((10, 10), 30.0, dtype=np.float32)
        depth[6:8, 4:6] = 4.0
        meter = DistanceMeter(MapEstimator(depth), region=REGION, correction=None)

        [measured] = meter.measure(IMAGE, [detected(ObjectClass.CAR)])

        assert measured.distance_m == pytest.approx(4.0)

    def test_a_tiny_box_still_gets_a_distance(self) -> None:
        depth = np.full((2, 2), 7.0, dtype=np.float32)
        meter = DistanceMeter(MapEstimator(depth), region=REGION, correction=None)

        [measured] = meter.measure(IMAGE, [detected(ObjectClass.CAR)])

        assert measured.distance_m == pytest.approx(7.0)

    def test_applies_the_correction_of_the_phone(self) -> None:
        meter = DistanceMeter(
            FakeDepthEstimator(4.0),
            region=REGION,
            correction=DistanceCorrection(scale=0.5, offset_m=1.0),
        )

        [measured] = meter.measure(IMAGE, [detected(ObjectClass.CAR)])

        assert measured.distance_m == pytest.approx(3.0)

    def test_points_that_are_not_numbers_mean_no_distance(self) -> None:
        meter = DistanceMeter(FakeDepthEstimator(np.nan), region=REGION, correction=None)

        [measured] = meter.measure(IMAGE, [detected(ObjectClass.CAR)])

        assert measured.distance_m is None

    def test_an_empty_street_does_not_need_the_depth_model(self) -> None:
        estimator = MapEstimator(depth_map())

        assert DistanceMeter(estimator, region=REGION, correction=None).measure(IMAGE, []) == []
        assert estimator.calls == 0

    @pytest.mark.parametrize(
        ("left", "right", "top", "bottom"), [(0.8, 0.2, 0, 1), (0, 1, 0.5, 0.5), (-0.1, 1, 0, 1)]
    )
    def test_an_impossible_region_is_refused(
        self, left: float, right: float, top: float, bottom: float
    ) -> None:
        with pytest.raises(ValueError, match="region"):
            BoxRegion(left=left, right=right, top=top, bottom=bottom)


def smoother() -> DistanceSmoother:
    return DistanceSmoother(window_ms=1000, min_measures_for_speed=4, min_span_for_speed_ms=300)


def follow(
    target: DistanceSmoother, distances_m: list[float | None], track_id: int = 1
) -> MotionEstimate:
    estimate = MotionEstimate(distance_m=None, closing_speed_mps=None)
    for index, distance_m in enumerate(distances_m):
        estimate = target.update(track_id, distance_m, now_ms=index * FRAME_MS)
    return estimate


class TestDistanceSmoother:
    def test_first_measure_has_no_speed(self) -> None:
        assert follow(smoother(), [5.0]) == MotionEstimate(distance_m=5.0, closing_speed_mps=None)

    def test_finds_the_speed_of_an_approaching_object_without_delay(self) -> None:
        estimate = follow(smoother(), [20 - 0.8 * i for i in range(8)])

        assert estimate.closing_speed_mps == pytest.approx(8.0)
        assert estimate.distance_m == pytest.approx(20 - 0.8 * 7)

    def test_speed_is_negative_when_the_object_leaves(self) -> None:
        assert follow(smoother(), [5 + 0.2 * i for i in range(8)]).closing_speed_mps == (
            pytest.approx(-2.0)
        )

    def test_one_wrong_measure_changes_almost_nothing(self) -> None:
        distances: list[float | None] = [6.0] * 8
        distances[6] = 1.0

        estimate = follow(smoother(), distances)

        assert estimate.distance_m == pytest.approx(6.0)
        assert estimate.closing_speed_mps == pytest.approx(0.0)

    def test_trembling_distance_becomes_steadier(self) -> None:
        random_source = random.Random(0)  # noqa: S311  # noise for a test, not a secret
        raw = [10 + random_source.gauss(0, 0.5) for _ in range(200)]
        target = smoother()
        smooth = [target.update(1, value, now_ms=i * FRAME_MS) for i, value in enumerate(raw)]

        def spread(values: list[float]) -> float:
            return float(np.std(values))

        late = [estimate.distance_m or 0.0 for estimate in smooth[20:]]
        assert spread(late) < spread(raw[20:])

    def test_old_measures_are_forgotten(self) -> None:
        target = smoother()
        target.update(1, 20.0, now_ms=0)

        assert target.update(1, 3.0, now_ms=5000).distance_m == pytest.approx(3.0)

    def test_a_missing_measure_uses_the_recent_ones(self) -> None:
        estimate = follow(smoother(), [5.0, 5.0, 5.0, 5.0, None])

        assert estimate.distance_m == pytest.approx(5.0)

    def test_the_distance_is_unknown_when_measures_are_missing_for_long(self) -> None:
        estimate = follow(smoother(), [5.0, 5.0, *[None] * 15])

        assert estimate == MotionEstimate(distance_m=None, closing_speed_mps=None)

    def test_objects_do_not_mix(self) -> None:
        target = smoother()
        target.update(1, 20.0, now_ms=0)

        assert target.update(2, 3.0, now_ms=0).distance_m == 3.0

    def test_the_distance_is_never_negative(self) -> None:
        estimate = follow(smoother(), [2.0, 1.0, 0.2, 0.0, None, None, None])

        assert estimate.distance_m == 0.0

    def test_objects_gone_for_long_are_forgotten(self) -> None:
        target = smoother()
        for track_id in range(50):
            target.update(track_id, 5.0, now_ms=0)

        target.update(99, 5.0, now_ms=10_000)

        assert target.remembered_objects == 1


class TestPersonSizeLimit:
    """45 degrees of view: a person of 1.9 m who fills the height of the image is at 2.3 m."""

    LIMIT = PersonSizeLimit(max_height_m=1.9, vertical_view_deg=45)

    @staticmethod
    def seen(object_class: ObjectClass, height: float) -> Detection:
        return Detection(object_class, BoundingBox(0.4, 0.0, 0.6, height), confidence=0.9)

    def test_a_person_cannot_be_further_than_their_size_allows(self) -> None:
        limited_m = self.LIMIT.apply(self.seen(ObjectClass.PERSON, 1.0), 6.0)

        assert limited_m == pytest.approx(2.29, abs=0.01)

    def test_half_the_size_is_twice_as_far(self) -> None:
        limited_m = self.LIMIT.apply(self.seen(ObjectClass.PERSON, 0.5), 6.0)

        assert limited_m == pytest.approx(4.59, abs=0.01)

    def test_a_shorter_distance_is_kept(self) -> None:
        """A child, or somebody half hidden, is closer than the limit."""
        assert self.LIMIT.apply(self.seen(ObjectClass.PERSON, 0.5), 1.2) == 1.2

    def test_other_objects_have_no_known_size(self) -> None:
        assert self.LIMIT.apply(self.seen(ObjectClass.BUS, 1.0), 6.0) == 6.0

    def test_the_meter_applies_it_after_the_correction(self) -> None:
        meter = DistanceMeter(
            FakeDepthEstimator(6.0),
            region=REGION,
            correction=DistanceCorrection(scale=2.0, offset_m=0.0),
            person_limit=self.LIMIT,
        )

        [measured] = meter.measure(IMAGE, [self.seen(ObjectClass.PERSON, 1.0)])

        assert measured.distance_m == pytest.approx(2.29, abs=0.01)
