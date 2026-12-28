"""Short ways to build domain objects, so each test shows only what matters to it."""

from collections.abc import Sequence
from pathlib import Path

import cv2
import numpy as np

from basira.application.frame_result import AssessedObject, FrameResult
from basira.application.surroundings import Nearby
from basira.domain.alert import Alert
from basira.domain.detection import Detection, ObjectClass, TrackedObject
from basira.domain.geometry import BoundingBox, Zone
from basira.domain.hazard import RiskLevel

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
    growth_per_s: float | None = 0.5,
    sideways_per_s: float | None = None,
    zone: Zone = Zone.CENTER,
    track_id: int = 1,
) -> TrackedObject:
    return TrackedObject(
        track_id=track_id,
        object_class=object_class,
        box=box_in(zone),
        distance_m=distance_m,
        closing_speed_mps=closing_speed_mps,
        growth_per_s=growth_per_s,
        sideways_per_s=sideways_per_s,
    )


def detected(object_class: ObjectClass, zone: Zone = Zone.CENTER) -> Detection:
    return Detection(object_class=object_class, box=box_in(zone), confidence=0.87)


def write_video(
    path: Path,
    *,
    frames: int = 5,
    width: int = 320,
    height: int = 240,
    brightness: int | None = None,
) -> Path:
    """Create a small video with a fixed brightness, or whose frames get brighter."""
    fourcc = cv2.VideoWriter.fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, 10.0, (width, height))
    assert writer.isOpened()
    for index in range(frames):
        value = 20 + 10 * index if brightness is None else brightness
        writer.write(np.full((height, width, 3), value, dtype=np.uint8))
    writer.release()
    return path


def frame_result(
    *objects: AssessedObject,
    alert: Alert | None = None,
    around: Sequence[Nearby] = (),
    at_ms: int = 0,
) -> FrameResult:
    return FrameResult(
        captured_at_ms=at_ms, objects=list(objects), alert=alert, around=around, step_s={}
    )


def assessed(
    object_class: ObjectClass = ObjectClass.CAR,
    distance_m: float | None = 4.0,
    level: RiskLevel = RiskLevel.IGNORE,
) -> AssessedObject:
    return AssessedObject(tracked(object_class, distance_m), level)


def alert_for(
    object_class: ObjectClass,
    level: RiskLevel = RiskLevel.WARNING,
    zone: Zone = Zone.CENTER,
    distance_m: float | None = 3.0,
) -> Alert:
    return Alert(
        object_class=object_class, level=level, zone=zone, distance_m=distance_m, captured_at_ms=0
    )
