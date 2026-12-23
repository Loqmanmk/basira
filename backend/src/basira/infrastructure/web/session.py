"""One phone session: images in, alerts out, and a clear reason whenever it ends."""

import logging
import threading
import time
from collections import defaultdict, deque
from typing import Protocol

import anyio
from starlette.websockets import WebSocket, WebSocketDisconnect

from basira.application.analyze_video import duration_ms
from basira.application.frame_result import FrameResult
from basira.application.ports import Clock, Image
from basira.infrastructure.settings import ServerSettings
from basira.infrastructure.web.frames import FrameError, FrameLimits, decode_frame
from basira.infrastructure.web.protocol import (
    error_message,
    heartbeat_message,
    result_message,
)

_FRAME_HEADER_BYTES = 4
_MS_PER_S = 1000

# WebSocket close codes. 1000 to 1015 are standard; 4000 and above are ours.
CLOSE_GOING_AWAY = 1001
CLOSE_UNSUPPORTED_DATA = 1003
CLOSE_POLICY = 1008
CLOSE_TOO_BIG = 1009
CLOSE_INTERNAL_ERROR = 1011
CLOSE_UNAUTHORIZED = 4401
CLOSE_TIMEOUT = 4408
CLOSE_BUSY = 4409

_logger = logging.getLogger(__name__)


class SessionProcessor(Protocol):
    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult: ...


class SessionClosedError(Exception):
    """Ends the session with a close code and a short reason sent to the phone."""

    def __init__(self, code: int, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


class Session:
    def __init__(
        self,
        websocket: WebSocket,
        *,
        session_id: str,
        settings: ServerSettings,
        processor: SessionProcessor,
        clock: Clock,
        model_limiter: anyio.CapacityLimiter,
        stopping: threading.Event,
    ) -> None:
        self._websocket = websocket
        self._id = session_id
        self._settings = settings
        self._limits = FrameLimits(
            max_bytes=settings.frames.max_bytes,
            max_pixels=settings.frames.max_pixels,
            max_side_px=settings.frames.max_side_px,
        )
        self._processor = processor
        self._clock = clock
        self._model_limiter = model_limiter
        self._stopping = stopping
        self._send_lock = anyio.Lock()
        self._last_sent_ms = clock.now_ms()
        self._latest: tuple[int, bytes] | None = None
        self._new_frame = anyio.Event()
        self._received_ms: deque[int] = deque()
        self._steps_s: defaultdict[str, list[float]] = defaultdict(list)
        self.processed = 0

    async def run(self) -> None:
        """Serve the phone until it leaves, or until a rule closes the session."""
        try:
            # AnyIO, like Starlette: mixing it with asyncio task groups breaks cancellation.
            async with anyio.create_task_group() as tasks:
                tasks.start_soon(self._receive)
                tasks.start_soon(self._work)
                tasks.start_soon(self._watch)
        except* WebSocketDisconnect:
            _logger.info("session=%s phone left frames=%d", self._id, self.processed)
        except* SessionClosedError as group:
            [closed, *_] = group.exceptions
            if not isinstance(closed, SessionClosedError):
                raise
            await close(self._websocket, closed.code, closed.reason, self._id)
        finally:
            self._log_steps()

    def _log_steps(self) -> None:
        """Only durations: nothing about what the camera saw."""
        for step, seconds in self._steps_s.items():
            duration = duration_ms(seconds)
            _logger.info(
                "session=%s step=%s mean_ms=%.1f p95_ms=%.1f",
                self._id,
                step,
                duration.mean,
                duration.p95,
            )

    async def send(self, text: str) -> None:
        async with self._send_lock:
            await self._websocket.send_text(text)
            self._last_sent_ms = self._clock.now_ms()

    async def _receive(self) -> None:
        while True:
            try:
                with anyio.fail_after(self._settings.idle_timeout_ms / _MS_PER_S):
                    message = await self._websocket.receive()
            except TimeoutError:
                raise SessionClosedError(CLOSE_TIMEOUT, "idle") from None
            if message["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(message.get("code", 1000))
            data = message.get("bytes")
            if data is None:
                raise SessionClosedError(CLOSE_UNSUPPORTED_DATA, "unexpected_text")
            self._check_rate()
            # Cheap check before keeping it: decoding waits for the worker.
            if len(data) > _FRAME_HEADER_BYTES + self._limits.max_bytes:
                raise SessionClosedError(CLOSE_TOO_BIG, "too_large")
            # Only the newest image waits. An older one would describe the past.
            self._latest = (self._clock.now_ms(), data)
            self._new_frame.set()

    def _check_rate(self) -> None:
        now_ms = self._clock.now_ms()
        self._received_ms.append(now_ms)
        while now_ms - self._received_ms[0] >= _MS_PER_S:
            self._received_ms.popleft()
        if len(self._received_ms) > self._settings.max_messages_per_second:
            raise SessionClosedError(CLOSE_POLICY, "too_many_messages")

    async def _work(self) -> None:
        while True:
            await self._new_frame.wait()
            # An AnyIO event cannot be cleared, so each wait gets a new one.
            self._new_frame = anyio.Event()
            if self._latest is None:
                continue
            received_ms, data = self._latest
            self._latest = None
            start = time.perf_counter()
            frame_id, result = await anyio.to_thread.run_sync(
                self._process, data, received_ms, limiter=self._model_limiter
            )
            processing_ms = (time.perf_counter() - start) * _MS_PER_S
            await self.send(result_message(frame_id, result.alert, processing_ms=processing_ms))
            self.processed += 1
            for step, seconds in result.step_s.items():
                self._steps_s[step].append(seconds)
            self._steps_s["total"].append(processing_ms / _MS_PER_S)

    def _process(self, data: bytes, received_ms: int) -> tuple[int, FrameResult]:
        """Runs in a worker thread, so a slow image never blocks the connection."""
        try:
            frame_id, image = decode_frame(data, self._limits)
        except FrameError as error:
            code = CLOSE_TOO_BIG if str(error) == "too_large" else CLOSE_UNSUPPORTED_DATA
            raise SessionClosedError(code, str(error)) from error
        try:
            # The time of arrival: the phone and the laptop do not share a clock.
            return frame_id, self._processor.process(image, captured_at_ms=received_ms)
        except Exception as error:
            # The phone must learn at once that the AI stopped, so the session ends.
            _logger.exception("session=%s the AI failed", self._id)
            raise SessionClosedError(CLOSE_INTERNAL_ERROR, "ai_stopped") from error

    async def _watch(self) -> None:
        """Send heartbeats when nothing else was sent, and stop with the server."""
        interval_s = self._settings.heartbeat_ms / _MS_PER_S
        while True:
            await anyio.sleep(interval_s)
            if self._stopping.is_set():
                raise SessionClosedError(CLOSE_GOING_AWAY, "server_stopping")
            if self._clock.now_ms() - self._last_sent_ms >= self._settings.heartbeat_ms:
                await self.send(heartbeat_message())


async def close(websocket: WebSocket, code: int, reason: str, session_id: str) -> None:
    """Tell the phone why, then close. The phone may already be gone."""
    _logger.info("session=%s closed code=%d reason=%s", session_id, code, reason)
    try:
        await websocket.send_text(error_message(reason))
        await websocket.close(code=code)
    except (WebSocketDisconnect, RuntimeError):
        _logger.info("session=%s the phone left before the close", session_id)
