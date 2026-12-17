"""Follows objects between images with ByteTrack."""

from collections.abc import Sequence
from types import SimpleNamespace

import numpy as np

from basira.domain.detection import Detection, TrackedDetection
from basira.infrastructure.vision import yolo  # noqa: F401  # sets the options of Ultralytics first

# isort: split
from ultralytics.engine.results import Boxes
from ultralytics.trackers.byte_tracker import BYTETracker

# ByteTrack expects pixels. Any size works, because it only compares boxes with each other.
_VIRTUAL_SIZE_PX = 1000


class ByteTracker:
    """Keeps the memory of one session. Never share it between two phones."""

    def __init__(
        self, *, new_object_confidence: float, keep_lost_images: int, max_match_cost: float
    ) -> None:
        self._tracker = BYTETracker(  # type: ignore[no-untyped-call]
            SimpleNamespace(
                track_high_thresh=new_object_confidence,
                new_track_thresh=new_object_confidence,
                # The detector already removed the scores that are too low.
                track_low_thresh=0.0,
                track_buffer=keep_lost_images,
                match_thresh=max_match_cost,
                fuse_score=True,
            )
        )

    def update(self, detections: Sequence[Detection]) -> list[TrackedDetection]:
        rows = [
            [
                *(
                    _VIRTUAL_SIZE_PX * value
                    for value in (box.x_min, box.y_min, box.x_max, box.y_max)
                ),
                detection.confidence,
                # The name is not used to match: the model can call the same bus a car.
                0.0,
            ]
            for detection in detections
            for box in (detection.box,)
        ]
        boxes = np.array(rows, dtype=np.float32).reshape(-1, 6)
        self._tracker.update(Boxes(boxes, (_VIRTUAL_SIZE_PX, _VIRTUAL_SIZE_PX)))

        # `update` returns a new object only at its second sighting. Reading the tracks gives it at
        # the first one, and the risk engine decides how many sightings it needs.
        return [
            TrackedDetection(track_id=int(track.track_id), detection=detections[int(track.idx)])
            for track in self._tracker.tracked_stracks
            if track.frame_id == self._tracker.frame_id
        ]
