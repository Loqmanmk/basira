"""Short ways to build domain objects, so each test shows only what matters to it."""

from pathlib import Path

import cv2
import numpy as np

from basira.domain.detection import Detection, ObjectClass, TrackedObject
from basira.domain.geometry import BoundingBox, Zone

_CENTER_X = {Zone.LEFT: 0.15, Zone.CENTER: 0.5, Zone.RIGHT: 0.85}
_HALF_SIZE = 0.1


def box_in(zone: Zone) -> BoundingBox:
    center_x = _CENTER_X[zone]
    return BoundingBox(
        x_min=center_x - _HALF_SIZE, y_min=0.4, x_max=center_x + _HALF_SIZE, y_max=0.8
    )


def tracked(
    object_class: ObjectClass,
    distance_m: float | None,
    *,
    closing_speed_mps: float | None = None,
    zone: Zone = Zone.CENTER,
    track_id: int = 1,
) -> TrackedObject:
    return TrackedObject(
        track_id=track_id,
        object_class=object_class,
        box=box_in(zone),
        distance_m=distance_m,
        closing_speed_mps=closing_speed_mps,
    )


def detected(object_class: ObjectClass, zone: Zone = Zone.CENTER) -> Detection:
    return Detection(object_class=object_class, box=box_in(zone), confidence=0.87)


def write_video(path: Path, *, frames: int = 5, width: int = 320, height: int = 240) -> Path:
    """Create a small video whose frames get brighter."""
    fourcc = cv2.VideoWriter.fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 10.0, (width, height))
    assert writer.isOpened()
    for index in range(frames):
        writer.write(np.full((height, width, 3), 20 + 10 * index, dtype=np.uint8))
    writer.release()
    return path
