"""The whole chain for one image: detect, track, measure, judge, announce."""

import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor

from basira.application.announcer import Announcer
from basira.application.box_motion import BoxFollower
from basira.application.distance import DistanceMeter, DistanceSmoother
from basira.application.frame_result import AssessedObject, FrameResult
from basira.application.ports import Image, ObjectDetector, ObjectTracker
from basira.application.surroundings import Surroundings
from basira.domain.detection import (
    Detection,
    MeasuredDetection,
    TrackedDetection,
    TrackedObject,
)
from basira.domain.hazard import RiskLevel


class FrameProcessor:
    """Remembers the objects, so each phone session needs its own processor.

    The models inside `detector` and `meter` have no memory, and can be shared.
    """

    def __init__(
        self,
        *,
        detector: ObjectDetector,
        tracker: ObjectTracker,
        meter: DistanceMeter,
        smoother: DistanceSmoother,
        box_follower: BoxFollower,
        announcer: Announcer,
        surroundings: Surroundings,
        timer: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._detector = detector
        self._tracker = tracker
        self._meter = meter
        self._smoother = smoother
        self._box_follower = box_follower
        self._announcer = announcer
        self._surroundings = surroundings
        self._timer = timer
        self._tracking = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tracker")

    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult:
        moments = [self._timer()]
        detections = self._detector.detect(image)
        moments.append(self._timer())
        followed, measured = self._follow_and_measure(image, detections)
        moments.append(self._timer())

        objects = []
        for item, measure in zip(followed, measured, strict=True):
            motion = self._smoother.update(item.track_id, measure.distance_m, now_ms=captured_at_ms)
            box_motion = self._box_follower.update(
                item.track_id, item.detection.box, scene_x=item.scene_x, now_ms=captured_at_ms
            )
            objects.append(
                TrackedObject(
                    track_id=item.track_id,
                    object_class=item.detection.object_class,
                    box=item.detection.box,
                    distance_m=motion.distance_m,
                    closing_speed_mps=motion.closing_speed_mps,
                    growth_per_s=box_motion.growth_per_s,
                    sideways_per_s=box_motion.sideways_per_s,
                )
            )
        decision = self._announcer.decide(objects, captured_at_ms=captured_at_ms)
        around = self._surroundings.update(objects, now_ms=captured_at_ms)
        moments.append(self._timer())

        levels = {hazard.obj.track_id: hazard.level for hazard in decision.hazards}
        return FrameResult(
            captured_at_ms=captured_at_ms,
            objects=[
                AssessedObject(obj, levels.get(obj.track_id, RiskLevel.IGNORE)) for obj in objects
            ],
            alert=decision.alert,
            around=around,
            step_s={
                step: end - start
                for step, start, end in zip(
                    ("detect", "track_and_distance", "risk"), moments, moments[1:], strict=False
                )
            },
        )

    def _follow_and_measure(
        self, image: Image, detections: Sequence[Detection]
    ) -> tuple[Sequence[TrackedDetection], Sequence[MeasuredDetection]]:
        """Track on the CPU while the GPU estimates the depth: neither needs the other."""
        if not detections:
            # The tracker must still see this image, to count how long an object is missing.
            return self._tracker.update(image, detections), []
        tracking = self._tracking.submit(self._tracker.update, image, detections)
        depth = self._meter.depth_of(image)
        followed = tracking.result()
        return followed, self._meter.measure_on(depth, [item.detection for item in followed])
