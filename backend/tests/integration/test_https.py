"""A real server on a real port, with real encryption. The certificate is made for the test."""

import io
import json
import socket
import ssl
import struct
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import trustme
import uvicorn
from builders import alert_for, frame_result
from PIL import Image as PillowImage
from websockets.exceptions import InvalidMessage, InvalidStatus
from websockets.sync.client import ClientConnection, connect
from websockets.typing import Origin

from basira.application.frame_result import FrameResult
from basira.application.ports import Image
from basira.domain.detection import ObjectClass
from basira.domain.hazard import RiskLevel
from basira.infrastructure.clock import SystemClock
from basira.infrastructure.settings import load_server_settings
from basira.infrastructure.web.app import create_app

TOKEN = "pairing-code-for-https-tests"  # noqa: S105  # a test value, not a secret
# Generous: once in about 30 full runs, a busy CPU made the encrypted handshake take over 5 s.
OPEN_TIMEOUT_S = 20
SETTINGS = load_server_settings(Path(__file__).parents[2] / "config" / "server.yaml")


class CarEverywhere:
    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult:
        return frame_result(
            alert=alert_for(ObjectClass.CAR, RiskLevel.WARNING), at_ms=captured_at_ms
        )


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    return port


class RunningServer:
    def __init__(self, tmp_path: Path) -> None:
        self.ca = trustme.CA()
        certificate = self.ca.issue_cert("127.0.0.1")
        cert_file, key_file = tmp_path / "cert.pem", tmp_path / "key.pem"
        certificate.cert_chain_pems[0].write_to_path(str(cert_file))
        certificate.private_key_pem.write_to_path(str(key_file))
        self.port = free_port()
        self.origin = f"https://127.0.0.1:{self.port}"
        app = create_app(
            SETTINGS.model_copy(update={"port": self.port}),
            token=TOKEN,
            allowed_origins={self.origin},
            new_processor=CarEverywhere,
            distances_calibrated=False,
            clock=SystemClock(),
        )
        self.server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=self.port,
                ssl_certfile=str(cert_file),
                ssl_keyfile=str(key_file),
                log_level="warning",
            )
        )
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self) -> "RunningServer":
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.server.started:
            assert time.monotonic() < deadline, "the server did not start"
            time.sleep(0.05)
        return self

    def __exit__(self, *_: object) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)

    def trusted(self) -> ssl.SSLContext:
        context = ssl.create_default_context()
        self.ca.configure_trust(context)
        return context

    def connect(
        self, origin: str | None = None, context: ssl.SSLContext | None = None
    ) -> ClientConnection:
        return connect(
            f"wss://127.0.0.1:{self.port}/ws",
            ssl=context or self.trusted(),
            origin=Origin(origin or self.origin),
            open_timeout=OPEN_TIMEOUT_S,
        )


@pytest.fixture
def server(tmp_path: Path) -> Iterator[RunningServer]:
    with RunningServer(tmp_path) as running:
        yield running


def jpeg() -> bytes:
    buffer = io.BytesIO()
    PillowImage.new("RGB", (64, 48), (90, 90, 90)).save(buffer, "JPEG")
    return buffer.getvalue()


def next_of_type(socket_: ClientConnection, wanted: str) -> dict[str, object]:
    for _ in range(50):
        message: dict[str, object] = json.loads(socket_.recv(timeout=5))
        if message["type"] == wanted:
            return message
    raise AssertionError(f"no {wanted} message")


def test_the_phone_protocol_works_over_real_encryption(server: RunningServer) -> None:
    with server.connect() as phone:
        phone.send(json.dumps({"type": "hello", "version": 1, "token": TOKEN}))
        ready = next_of_type(phone, "ready")
        phone.send(struct.pack(">I", 42) + jpeg())
        result = next_of_type(phone, "result")

    assert ready["distances_calibrated"] is False
    assert result["frame"] == 42
    assert result["alert"] == {
        "object": "car",
        "level": "warning",
        "zone": "center",
        "distance_m": 3.0,
    }


def test_a_client_that_does_not_trust_the_certificate_is_stopped(server: RunningServer) -> None:
    """Someone in the middle with another certificate cannot read the video."""
    with pytest.raises(ssl.SSLCertVerificationError):
        server.connect(context=ssl.create_default_context())


def test_an_unencrypted_connection_gets_nothing(server: RunningServer) -> None:
    # The server answers in encrypted form, which a plain client cannot read.
    with pytest.raises(InvalidMessage):
        connect(
            f"ws://127.0.0.1:{server.port}/ws",
            origin=Origin(server.origin),
            open_timeout=OPEN_TIMEOUT_S,
        )


def test_another_website_is_refused_even_over_https(server: RunningServer) -> None:
    with pytest.raises(InvalidStatus) as refused:
        server.connect(origin="https://evil.example")

    assert refused.value.response.status_code == 403
