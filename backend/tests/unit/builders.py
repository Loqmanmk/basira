"""Short ways to build domain objects, so each test shows only what matters to it."""

from basira.domain.detection import ObjectClass, TrackedObject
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
