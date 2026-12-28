"""`basira serve`: the right address, HTTPS before opening to the Wi-Fi, and no code in the logs."""

import json
import logging
from pathlib import Path

import pytest
import uvicorn
from fakes import FakeDepthEstimator, FakeDetector
from fastapi.testclient import TestClient

from basira import cli
from basira.application.ports import DepthMap, Image
from basira.domain.detection import Detection


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[uvicorn.Config]:
    """Capture the server settings instead of starting a real server."""
    configs: list[uvicorn.Config] = []
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Basira</title>", encoding="utf-8")
    monkeypatch.setattr(cli, "_PAGE_DIR", page)
    monkeypatch.setattr(cli, "_CERTIFICATE_DIR", tmp_path / "certificates")
    monkeypatch.setattr(cli, "_PHONES_DIR", tmp_path / "phones")
    # The real server of the author may be running while the tests run.
    monkeypatch.setattr(cli, "_check_port_is_free", lambda *_: None)
    monkeypatch.setattr(cli, "build_detector", lambda *_: FakeDetector())
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: FakeDepthEstimator())
    monkeypatch.setattr(cli, "_local_network_address", lambda: "192.168.1.20")
    monkeypatch.setattr(uvicorn.Server, "run", lambda server, *_: configs.append(server.config))
    return configs


def test_without_https_only_this_laptop_can_connect(
    started: list[uvicorn.Config], capsys: pytest.CaptureFixture[str]
) -> None:
    """Without encryption, the video must never travel on the Wi-Fi."""
    assert cli.main(["serve"]) == 0

    [config] = started
    assert config.host == "127.0.0.1"
    assert config.ssl_certfile is None
    assert "http://127.0.0.1:8443/#token=" in capsys.readouterr().out


def test_the_first_image_of_the_phone_does_not_wait_for_a_cold_model(
    started: list[uvicorn.Config], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first image of a cold model took 3.7 s: the phone would think that the AI stopped."""
    used: list[str] = []

    class Detector(FakeDetector):
        def detect(self, image: Image) -> list[Detection]:
            used.append("detector")
            return []

    class Estimator(FakeDepthEstimator):
        def estimate(self, image: Image) -> DepthMap:
            used.append("depth")
            return super().estimate(image)

    monkeypatch.setattr(cli, "build_detector", lambda *_: Detector())
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: Estimator())

    cli.main(["serve"])

    assert used == ["detector", "depth"]


def test_with_https_the_phone_on_the_wifi_can_connect(
    started: list[uvicorn.Config], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["certificate"]) == 0
    assert cli.main(["serve", "--wifi"]) == 0

    [config] = started
    assert config.host == "192.168.1.20", "the Wi-Fi card only, never every network"
    assert config.ssl_certfile == str(tmp_path / "certificates" / "laptop.pem")
    assert "https://192.168.1.20:8443/#token=" in capsys.readouterr().out


def _code(text: str) -> str | None:
    return text.split("#token=")[1].split()[0] if "#token=" in text else None


def test_the_phone_scans_once_then_connects_without_a_code(
    started: list[uvicorn.Config],
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    cli.main(["certificate"])
    with caplog.at_level(logging.DEBUG):
        cli.main(["serve", "--wifi"])
        code = _code(capsys.readouterr().out)
        assert code is not None

        cli.main(["serve", "--wifi"])
        assert _code(capsys.readouterr().out) is None, "not shown again to people nearby"
        cli.main(["serve", "--wifi", "--pair"])
        assert _code(capsys.readouterr().out) == code, "shown again only when asked"

    assert code not in caplog.text
    app = started[1].app
    with (
        TestClient(app) as client,  # type: ignore[arg-type]  # uvicorn types any ASGI app loosely
        client.websocket_connect("/ws", headers={"origin": "https://192.168.1.20:8443"}) as socket,
    ):
        socket.send_text(json.dumps({"type": "hello", "version": 1, "token": code}))
        assert json.loads(socket.receive_text())["type"] == "ready"


def test_a_forgotten_phone_must_scan_again(
    started: list[uvicorn.Config], capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["certificate"])
    cli.main(["serve", "--wifi"])
    before = _code(capsys.readouterr().out)

    assert cli.main(["forget-phone"]) == 0
    cli.main(["serve", "--wifi"])

    after = _code(capsys.readouterr().out)
    assert after is not None
    assert after != before


def test_the_wifi_stays_closed_without_a_certificate(
    started: list[uvicorn.Config], caplog: pytest.LogCaptureFixture
) -> None:
    assert cli.main(["serve", "--wifi"]) == 1

    assert started == []
    assert "basira certificate" in caplog.text


def test_a_valid_certificate_is_kept(
    started: list[uvicorn.Config], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A new one would make the phone refuse the laptop until it is installed again."""
    file = tmp_path / "certificates" / "basira-phone.crt"
    with caplog.at_level(logging.INFO):
        cli.main(["certificate"])
        first = file.read_bytes()
        cli.main(["certificate"])

    assert file.read_bytes() == first
    assert str(file) in caplog.text


def test_the_demo_screen_opens_only_when_asked(
    started: list[uvicorn.Config], monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[object] = []
    monkeypatch.setattr(cli, "open_demo_window", opened.append)

    cli.main(["serve"])
    assert opened == []
    cli.main(["serve", "--demo"])
    assert len(opened) == 1


def test_the_server_reveals_little_and_refuses_huge_messages(
    started: list[uvicorn.Config],
) -> None:
    cli.main(["serve"])

    [config] = started
    assert config.server_header is False
    assert config.proxy_headers is False
    assert config.access_log is False
    assert config.ws_max_size < 2 * 1024 * 1024


def test_on_the_laptop_the_code_is_new_each_time_and_never_logged(
    started: list[uvicorn.Config],
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        cli.main(["serve"])
        cli.main(["serve"])

    codes = [
        line.split("#token=")[1].split()[0]
        for line in capsys.readouterr().out.splitlines()
        if "#token=" in line
    ]
    assert len(codes) == 2
    assert codes[0] != codes[1]
    assert len(codes[0]) >= 40, "about 256 random bits"
    assert all(code not in caplog.text for code in codes)


def test_a_phone_never_measured_says_no_distance(
    started: list[uvicorn.Config], capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["serve"])
    address = capsys.readouterr().out.split("open: ")[1].split()[0]
    origin, token = address.split("/#token=")

    with (
        TestClient(started[0].app) as client,  # type: ignore[arg-type]
        client.websocket_connect("/ws", headers={"origin": origin}) as phone,
    ):
        phone.send_text(json.dumps({"type": "hello", "version": 1, "token": token}))
        assert json.loads(phone.receive_text())["distances"] == "none"


def test_the_phone_app_is_served_by_the_laptop(started: list[uvicorn.Config]) -> None:
    assert cli.main(["serve"]) == 0

    [config] = started
    page = TestClient(config.app).get("/")  # type: ignore[arg-type]
    assert "<title>Basira</title>" in page.text
    assert "camera=(self)" in page.headers["permissions-policy"]


def test_an_unbuilt_phone_app_is_explained(
    started: list[uvicorn.Config],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(cli, "_PAGE_DIR", tmp_path / "not-built")

    assert cli.main(["serve"]) != 0
    assert "npm --prefix frontend run build" in caplog.text
    assert started == []
