"""The messages of protocol version 1. Every message from the phone is checked before use.

Phone to laptop:
- text, once, first: `{"type": "hello", "version": 1, "token": "..."}`
- binary, then: 4 bytes for the frame number (big-endian), then one JPEG image.

Laptop to phone, all text: `ready`, `result`, `heartbeat`, `error`.
"""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from basira.domain.alert import Alert

PROTOCOL_VERSION = 1
_MAX_TOKEN_LENGTH = 100


class Hello(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    type: Literal["hello"]
    version: Literal[1]
    token: str = Field(max_length=_MAX_TOKEN_LENGTH)


def parse_hello(text: str) -> Hello:
    """Raise `pydantic.ValidationError` for anything that is not a correct hello."""
    return Hello.model_validate_json(text)


def ready_message(*, distances_calibrated: bool) -> str:
    """`distances_calibrated` false means: never say a number of meters."""
    return _message("ready", distances_calibrated=distances_calibrated)


def result_message(frame_id: int, alert: Alert | None, *, processing_ms: float) -> str:
    return _message(
        "result",
        frame=frame_id,
        alert=None if alert is None else _alert_values(alert),
        processing_ms=round(processing_ms),
    )


def heartbeat_message() -> str:
    return _message("heartbeat")


def error_message(code: str) -> str:
    return _message("error", code=code)


def _alert_values(alert: Alert) -> dict[str, object]:
    return {
        "object": alert.object_class.value,
        "level": alert.level.name.lower(),
        "zone": alert.zone.value,
        "distance_m": alert.distance_m,
    }


def _message(message_type: str, **values: object) -> str:
    return json.dumps({"type": message_type, "version": PROTOCOL_VERSION, **values})
