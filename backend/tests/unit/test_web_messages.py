"""Messages between the phone and the laptop, and the checks on each received image."""

import io
import json
import struct
import time

import numpy as np
import pytest
from builders import alert_for, frame_result
from PIL import Image as PillowImage
from pydantic import ValidationError

from basira.application.surroundings import Nearby
from basira.domain.alert import DistanceWords
from basira.domain.detection import ObjectClass
from basira.domain.geometry import Zone
from basira.domain.hazard import RiskLevel
from basira.infrastructure.clock import SystemClock
from basira.infrastructure.web.frames import FrameError, FrameLimits, decode_frame
from basira.infrastructure.web.protocol import (
    heartbeat_message,
    parse_hello,
    ready_message,
    result_message,
)

LIMITS = FrameLimits(max_bytes=200_000, max_pixels=640 * 480, max_side_px=640)


def jpeg(width: int = 64, height: int = 48, image_format: str = "JPEG") -> bytes:
    buffer = io.BytesIO()
    PillowImage.new("RGB", (width, height), (200, 30, 30)).save(buffer, image_format)
    return buffer.getvalue()


def frame(frame_id: int, payload: bytes) -> bytes:
    return struct.pack(">I", frame_id) + payload


class TestHello:
    def test_a_correct_hello_is_read(self) -> None:
        hello = parse_hello('{"type": "hello", "version": 1, "token": "abc"}')

        assert hello.token == "abc"  # noqa: S105  # a test value, not a secret

    @pytest.mark.parametrize(
        "text",
        [
            '{"type": "hello", "version": 2, "token": "abc"}',
            '{"type": "hello", "token": "abc"}',
            '{"type": "hello", "version": 1, "token": "abc", "admin": true}',
            '{"type": "hello", "version": "1", "token": "abc"}',
            '{"type": "hello", "version": 1, "token": "' + "x" * 200 + '"}',
            "not json",
            "[]",
        ],
    )
    def test_anything_else_is_refused(self, text: str) -> None:
        with pytest.raises(ValidationError):
            parse_hello(text)


class TestServerMessages:
    def test_ready_says_if_the_distances_can_be_spoken(self) -> None:
        assert json.loads(ready_message(DistanceWords.NEAR)) == {
            "type": "ready",
            "version": 1,
            "distances": "near",
        }

    def test_a_result_carries_codes_and_values_not_sentences(self) -> None:
        """The phone builds the sentence, in the language of the person."""
        alert = alert_for(ObjectClass.CAR, RiskLevel.URGENT, Zone.LEFT, 4.25)

        message = json.loads(result_message(7, frame_result(alert=alert), processing_ms=81.4))

        assert message == {
            "type": "result",
            "version": 1,
            "frame": 7,
            "alert": {"object": "car", "level": "urgent", "zone": "left", "distance_m": 4.25},
            "around": [],
            "processing_ms": 81,
        }

    def test_a_silent_result_has_no_alert(self) -> None:
        assert json.loads(result_message(8, frame_result(), processing_ms=50.0))["alert"] is None

    def test_a_result_tells_what_is_around_even_without_an_alert(self) -> None:
        result = frame_result(around=[Nearby(ObjectClass.PERSON, Zone.LEFT, 2.5)])

        message = json.loads(result_message(9, result, processing_ms=50.0))

        assert message["alert"] is None
        assert message["around"] == [{"object": "person", "zone": "left", "distance_m": 2.5}]

    def test_a_heartbeat_is_tiny(self) -> None:
        assert json.loads(heartbeat_message()) == {"type": "heartbeat", "version": 1}


class TestFrames:
    def test_a_good_jpeg_becomes_an_image_in_blue_green_red(self) -> None:
        frame_id, image = decode_frame(frame(3, jpeg()), LIMITS)

        assert frame_id == 3
        assert image.shape == (48, 64, 3)
        assert image.dtype == np.uint8
        blue, _, red = image[10, 10]
        assert red > 150 > blue

    def test_too_many_bytes_are_refused_before_reading_them(self) -> None:
        with pytest.raises(FrameError, match="too_large"):
            decode_frame(frame(1, b"\xff" * 200_001), LIMITS)

    @pytest.mark.parametrize(("width", "height"), [(641, 10), (10, 641), (600, 600)])
    def test_too_many_pixels_are_refused_before_decoding(self, width: int, height: int) -> None:
        with pytest.raises(FrameError, match="too_large"):
            decode_frame(frame(1, jpeg(width, height)), LIMITS)

    def test_another_format_is_refused(self) -> None:
        with pytest.raises(FrameError, match="not_jpeg"):
            decode_frame(frame(1, jpeg(image_format="PNG")), LIMITS)

    @pytest.mark.parametrize(
        "payload", [b"", b"abc", b"\xff\xd8\xff" + b"\x00" * 50], ids=["empty", "text", "fake"]
    )
    def test_broken_data_is_refused(self, payload: bytes) -> None:
        with pytest.raises(FrameError, match=r"broken|not_jpeg"):
            decode_frame(frame(1, payload), LIMITS)

    def test_a_cut_jpeg_is_refused(self) -> None:
        with pytest.raises(FrameError, match="broken"):
            decode_frame(frame(1, jpeg(320, 240)[:300]), LIMITS)

    def test_a_message_too_short_for_a_number_is_refused(self) -> None:
        with pytest.raises(FrameError, match="broken"):
            decode_frame(b"\x00\x01", LIMITS)


def test_the_system_clock_never_goes_backwards() -> None:
    clock = SystemClock()

    first = clock.now_ms()
    time.sleep(0.002)

    assert clock.now_ms() >= first + 1


def test_damaged_jpegs_only_give_an_image_or_a_clean_refusal() -> None:
    """Hostile data must never crash the server with an unexpected error."""
    rng = np.random.default_rng(0)
    original = bytearray(jpeg(160, 120))
    outcomes = {"image": 0, "refused": 0}
    for _ in range(500):
        damaged = bytearray(original)
        for position in rng.integers(3, len(damaged), size=int(rng.integers(1, 20))):
            damaged[position] = int(rng.integers(0, 256))
        try:
            decode_frame(frame(1, bytes(damaged)), LIMITS)
            outcomes["image"] += 1
        except FrameError:
            outcomes["refused"] += 1

    assert outcomes["refused"] > 0
