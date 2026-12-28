"""Follows objects between images with BoT-SORT, which corrects for the movement of the camera."""

from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

import numpy as np
from numpy.typing import NDArray

from basira.application.ports import Image
from basira.domain.detection import Detection, TrackedDetection
from basira.infrastructure.vision import yolo  # noqa: F401  # sets the options of Ultralytics first

# isort: split
from ultralytics.engine.results import Boxes
from ultralytics.trackers.bot_sort import BOTSORT
from ultralytics.trackers.utils.gmc import GMC

_MOTION_METHOD = "sparseOptFlow"


class _CameraMotion(GMC):
    """Also adds up how far the scene has moved sideways, for the rules that look at movement."""

    def __init__(self, downscale: int) -> None:
        super().__init__(method=_MOTION_METHOD, downscale=downscale)
        self.scene_x = 0.0
        """As a share of the image width, at the center of the image."""

    def apply(
        self, raw_frame: Image, detections: NDArray[Any] | list[Any] | None = None
    ) -> NDArray[np.float64]:
        warp: NDArray[np.float64] = super().apply(raw_frame, detections)
        height, width = raw_frame.shape[:2]
        center_x, center_y = width / 2, height / 2
        moved_px = warp[0, 0] * center_x + warp[0, 1] * center_y + warp[0, 2] - center_x
        self.scene_x += float(moved_px) / width
        return warp


class BotSortTracker:
    """Keeps the memory of one session. Never share it between two phones.

    The phone moves on the chest of a walking person, so the whole image shifts between frames. A
    thin object then moves by more than its own width, and a tracker that only compares boxes gives
    it a new number each time. BoT-SORT first measures how the image moved (optical flow on a
    small copy), then compares the boxes. On stock street videos this halved the lost objects.
    """

    def __init__(
        self,
        *,
        new_object_confidence: float,
        keep_lost_images: int,
        max_match_cost: float,
        motion_compensation_width_px: int,
    ) -> None:
        self._tracker = BOTSORT(
            SimpleNamespace(
                track_high_thresh=new_object_confidence,
                new_track_thresh=new_object_confidence,
                # The detector already removed the scores that are too low.
                track_low_thresh=0.0,
                track_buffer=keep_lost_images,
                match_thresh=max_match_cost,
                fuse_score=True,
                gmc_method=_MOTION_METHOD,
                # Matching by appearance needs another model, and is not used.
                proximity_thresh=0.5,
                appearance_thresh=0.8,
                with_reid=False,
                model="auto",
            )
        )
        self._motion_width_px = motion_compensation_width_px
        self._image_width_px: int | None = None
        self._camera = _CameraMotion(downscale=1)

    def update(self, image: Image, detections: Sequence[Detection]) -> list[TrackedDetection]:
        height, width = image.shape[:2]
        if width != self._image_width_px:
            # The movement is measured on a copy about this wide: enough, and about 10 ms.
            downscale = max(1, round(width / self._motion_width_px))
            self._camera = _CameraMotion(downscale)
            self._tracker.gmc = self._camera
            self._image_width_px = width

        rows = [
            [
                detection.box.x_min * width,
                detection.box.y_min * height,
                detection.box.x_max * width,
                detection.box.y_max * height,
                detection.confidence,
                # The name is not used to match: the model can call the same bus a car.
                0.0,
            ]
            for detection in detections
        ]
        boxes = np.array(rows, dtype=np.float32).reshape(-1, 6)
        # Pixels, not shares: the measured camera movement is in pixels of this image.
        self._tracker.update(Boxes(boxes, (height, width)), image)

        # `update` returns a new object only at its second sighting. Reading the tracks gives it at
        # the first one, and the risk engine decides how many sightings it needs.
        return [
            TrackedDetection(
                track_id=int(track.track_id),
                detection=detections[int(track.idx)],
                scene_x=self._camera.scene_x,
            )
            for track in self._tracker.tracked_stracks
            if track.frame_id == self._tracker.frame_id
        ]
