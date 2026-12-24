"""The live server refuses everything that is not the paired phone, and answers it quickly."""

import io
import json
import logging
import struct
import threading
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest
from builders import alert_for, frame_result
from fastapi.testclient import TestClient
from PIL import Image as PillowImage
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from basira.application.frame_result import FrameResult
from basira.application.ports import Image
from basira.domain.alert import DistanceWords
from basira.domain.detection import ObjectClass
from basira.domain.hazard import RiskLevel
from basira.infrastructure.clock import SystemClock
from basira.infrastructure.settings import ServerSettings, load_server_settings
from basira.infrastructure.web.app import create_app

TOKEN = "pairing-code-for-tests"  # noqa: S105  # a test value, not a secret
ORIGIN = "https://192.168.1.20:8443"
CONFIG = load_server_settings(Path(__file__).parents[2] / "config" / "server.yaml")
FAST = CONFIG.model_copy(
    update={"hello_timeout_ms": 300, "idle_timeout_ms": 600, "heartbeat_ms": 100}
)


class FakeProcessor:
    """Says "car" for every image. Can be held, to see what arrives while it works."""

    def __init__(self) -> None:
        self.seen: list[int] = []
        self.hold = threading.Event()
        self.hold.set()
        self.started = threading.Event()

    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult:
        self.started.set()
        self.hold.wait(timeout=5)
        self.seen.append(int(image[0, 0, 2]))
        return frame_result(
            alert=alert_for(ObjectClass.CAR, RiskLevel.URGENT), at_ms=captured_at_ms
        )


class Server:
    def __init__(self, settings: ServerSettings = FAST) -> None:
        self.processors: list[FakeProcessor] = []
        self.app = create_app(
            settings,
            token=TOKEN,
            allowed_origins={ORIGIN},
            new_processor=self._new_processor,
            distance_words=DistanceWords.METERS,
            clock=SystemClock(),
        )
        self.client = TestClient(self.app)

    def _new_processor(self) -> FakeProcessor:
        self.processors.append(FakeProcessor())
        return self.processors[-1]

    def connect(self, origin: str | None = ORIGIN) -> WebSocketTestSession:
        headers = {} if origin is None else {"origin": origin}
        return self.client.websocket_connect("/ws", headers=headers)


@pytest.fixture
def server() -> Iterator[Server]:
    server = Server()
    with server.client:
        yield server


def hello(token: str = TOKEN) -> str:
    return json.dumps({"type": "hello", "version": 1, "token": token})


def jpeg(red: int = 200, size: tuple[int, int] = (64, 48)) -> bytes:
    buffer = io.BytesIO()
    PillowImage.new("RGB", size, (red, 0, 0)).save(buffer, "JPEG", quality=95)
    return buffer.getvalue()


def frame(frame_id: int, payload: bytes | None = None) -> bytes:
    return struct.pack(">I", frame_id) + (jpeg() if payload is None else payload)


def receive_until(socket: WebSocketTestSession, wanted: str) -> dict[str, object]:
    """Skip heartbeats until a message of the wanted type."""
    for _ in range(50):
        message: dict[str, object] = json.loads(socket.receive_text())
        if message["type"] == wanted:
            return message
    raise AssertionError(f"no {wanted} message")


def closing_code(action: Callable[[], object]) -> int:
    """Repeat `action` until the server closes the socket, and return the close code."""
    with pytest.raises(WebSocketDisconnect) as closed:
        _repeat(action)
    return closed.value.code


def _repeat(action: Callable[[], object]) -> None:
    for _ in range(50):
        action()


class TestPairing:
    def test_the_paired_phone_gets_an_alert_for_its_image(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_text(hello())
            ready = receive_until(socket, "ready")
            socket.send_bytes(frame(7))
            result = receive_until(socket, "result")

        assert ready["distances"] == "meters"
        assert result["frame"] == 7
        assert result["alert"] == {
            "object": "car",
            "level": "urgent",
            "zone": "center",
            "distance_m": 3.0,
        }

    def test_a_wrong_code_is_refused(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_text(hello("guess"))

            assert closing_code(socket.receive_text) == 4401
        assert server.processors == []

    def test_a_missing_code_is_refused_after_a_delay(self, server: Server) -> None:
        with server.connect() as socket:
            assert closing_code(socket.receive_text) == 4408

    @pytest.mark.parametrize(
        "first",
        ['{"type": "hello", "version": 2, "token": "x"}', "{}", "not json"],
    )
    def test_a_wrong_first_message_is_refused(self, server: Server, first: str) -> None:
        with server.connect() as socket:
            socket.send_text(first)

            assert closing_code(socket.receive_text) == 4401

    def test_an_image_before_the_code_is_refused(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_bytes(frame(1))

            assert closing_code(socket.receive_text) == 4401

    @pytest.mark.parametrize("origin", ["https://evil.example", "http://192.168.1.20:8443", None])
    def test_another_website_cannot_open_the_socket(
        self, server: Server, origin: str | None
    ) -> None:
        """A page on another site, open in the phone's browser, must not reach the laptop."""
        with pytest.raises(WebSocketDisconnect), server.connect(origin):
            pass
        assert server.processors == []

    def test_the_code_never_appears_in_the_logs(
        self, server: Server, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.DEBUG), server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            socket.send_bytes(frame(1))
            receive_until(socket, "result")
        with caplog.at_level(logging.DEBUG), server.connect() as socket:
            socket.send_text(hello("wrong-code-attempt"))
            closing_code(socket.receive_text)

        assert TOKEN not in caplog.text
        assert "wrong-code-attempt" not in caplog.text
        assert "session" in caplog.text


class TestLimits:
    @pytest.mark.parametrize(
        ("payload", "code"),
        [
            (b"\xff" * (CONFIG.frames.max_bytes + 1), 1009),
            (jpeg(size=(1921, 10)), 1009),
            (b"GIF89a" + b"\x00" * 100, 1003),
            (b"\xff\xd8\xff" + b"\x00" * 100, 1003),
        ],
        ids=["too many bytes", "too many pixels", "not a jpeg", "broken jpeg"],
    )
    def test_a_bad_image_closes_the_session(
        self, server: Server, payload: bytes, code: int
    ) -> None:
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            socket.send_bytes(frame(1, payload))

            assert closing_code(socket.receive_text) == code
        assert server.processors[0].seen == []

    def test_text_after_the_code_is_refused(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            socket.send_text(hello())

            assert closing_code(socket.receive_text) == 1003

    def test_a_flood_of_messages_closes_the_session(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            server.processors[0].hold.clear()
            for index in range(CONFIG.max_messages_per_second + 1):
                socket.send_bytes(frame(index))

            assert closing_code(socket.receive_text) == 1008
            server.processors[0].hold.set()

    def test_a_second_phone_is_refused_while_the_first_works(self, server: Server) -> None:
        with server.connect() as first:
            first.send_text(hello())
            receive_until(first, "ready")
            with server.connect() as second:
                second.send_text(hello())
                assert closing_code(second.receive_text) == 4409
            first.send_bytes(frame(2))
            assert receive_until(first, "result")["frame"] == 2

    def test_the_place_is_free_again_after_a_session(self, server: Server) -> None:
        for frame_id in (1, 2):
            with server.connect() as socket:
                socket.send_text(hello())
                receive_until(socket, "ready")
                socket.send_bytes(frame(frame_id))
                receive_until(socket, "result")

        assert len(server.processors) == 2, "each session has its own memory of objects"

    def test_a_silent_phone_is_disconnected(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")

            assert closing_code(socket.receive_text) == 4408


class TestLiveBehaviour:
    def test_a_heartbeat_comes_when_there_is_nothing_else_to_say(self, server: Server) -> None:
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")

            assert json.loads(socket.receive_text())["type"] == "heartbeat"

    def test_only_the_newest_image_waits_while_the_ai_works(self, server: Server) -> None:
        """Old images describe the past: they are dropped, never queued."""
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            processor = server.processors[0]
            processor.hold.clear()
            socket.send_bytes(frame(1, jpeg(red=10)))
            assert processor.started.wait(timeout=5)
            for red, frame_id in ((60, 2), (120, 3), (250, 4)):
                socket.send_bytes(frame(frame_id, jpeg(red=red)))
            processor.hold.set()
            answered = [receive_until(socket, "result")["frame"] for _ in range(2)]

        assert answered == [1, 4]

    def test_a_failing_model_closes_the_session_so_the_phone_can_say_it(
        self, server: Server
    ) -> None:
        """Never fail silently: the phone must learn at once that the AI stopped."""
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            server.processors[0].process = _crash  # type: ignore[method-assign]
            socket.send_bytes(frame(1))

            assert closing_code(socket.receive_text) == 1011

    def test_stopping_the_server_closes_the_sessions(self) -> None:
        server = Server()
        with server.client, server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            server.app.state.stopping.set()

            assert closing_code(socket.receive_text) == 1001

    def test_no_image_is_ever_written_to_disk(
        self, server: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Camera images are private: they stay in memory only."""
        frames = [frame(frame_id) for frame_id in range(3)]
        monkeypatch.chdir(tmp_path)
        written: list[str] = []
        monkeypatch.setattr("cv2.imwrite", lambda path, *_: written.append(path))
        monkeypatch.setattr(
            "PIL.Image.Image.save", lambda _, path, *__, **___: written.append(str(path))
        )
        with server.connect() as socket:
            socket.send_text(hello())
            receive_until(socket, "ready")
            for data in frames:
                socket.send_bytes(data)
                receive_until(socket, "result")

        assert written == []
        assert list(tmp_path.iterdir()) == []


def _crash(image: Image, *, captured_at_ms: int) -> FrameResult:
    raise RuntimeError("GPU lost")


def test_too_many_connections_without_a_code_are_refused() -> None:
    """Strangers cannot keep the server busy by connecting and saying nothing."""
    server = Server(CONFIG)
    with server.client, ExitStack() as waiting:
        for _ in range(CONFIG.max_waiting_connections):
            waiting.enter_context(server.connect())

        with pytest.raises(WebSocketDisconnect), server.connect():
            pass
