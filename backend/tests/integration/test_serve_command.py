"""`basira serve`: the right address, HTTPS before opening to the Wi-Fi, and no code in the logs."""

import json
import logging
from pathlib import Path

import pytest
import uvicorn
from fakes import FakeDepthEstimator, FakeDetector
from fastapi.testclient import TestClient

from basira import cli
from basira.domain.calibration import DistanceCorrection


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[uvicorn.Config]:
    """Capture the server settings instead of starting a real server."""
    configs: list[uvicorn.Config] = []
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Basira</title>", encoding="utf-8")
    monkeypatch.setattr(cli, "_PAGE_DIR", page)
    monkeypatch.setattr(cli, "build_detector", lambda *_: FakeDetector())
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: FakeDepthEstimator())
    monkeypatch.setattr(cli, "_local_network_address", lambda: "192.168.1.20")
    monkeypatch.setattr(uvicorn.Server, "run", lambda server, *_: configs.append(server.config))
    return configs


def certificate(tmp_path: Path) -> list[str]:
    (tmp_path / "cert.pem").write_text("certificate", encoding="utf-8")
    (tmp_path / "key.pem").write_text("key", encoding="utf-8")
    return ["--cert", str(tmp_path / "cert.pem"), "--key", str(tmp_path / "key.pem")]


def test_without_https_only_this_laptop_can_connect(
    started: list[uvicorn.Config], capsys: pytest.CaptureFixture[str]
) -> None:
    """Without encryption, the video must never travel on the Wi-Fi."""
    assert cli.main(["serve"]) == 0

    [config] = started
    assert config.host == "127.0.0.1"
    assert config.ssl_certfile is None
    assert "http://127.0.0.1:8443/#token=" in capsys.readouterr().out


def test_with_https_the_phone_on_the_wifi_can_connect(
    started: list[uvicorn.Config], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["serve", *certificate(tmp_path)]) == 0

    [config] = started
    assert config.host == "0.0.0.0"  # noqa: S104  # allowed only with HTTPS
    assert config.ssl_certfile == str(tmp_path / "cert.pem")
    assert "https://192.168.1.20:8443/#token=" in capsys.readouterr().out


def test_the_server_reveals_little_and_refuses_huge_messages(
    started: list[uvicorn.Config],
) -> None:
    cli.main(["serve"])

    [config] = started
    assert config.server_header is False
    assert config.proxy_headers is False
    assert config.access_log is False
    assert config.ws_max_size < 2 * 1024 * 1024


def test_the_pairing_code_is_new_each_time_and_never_logged(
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


@pytest.mark.parametrize("missing", ["--cert", "--key"])
def test_half_a_certificate_is_refused(
    started: list[uvicorn.Config], tmp_path: Path, missing: str
) -> None:
    options = certificate(tmp_path)
    index = options.index(missing)
    del options[index : index + 2]

    assert cli.main(["serve", *options]) == 1
    assert started == []


def test_a_missing_certificate_file_is_refused(
    started: list[uvicorn.Config], tmp_path: Path
) -> None:
    options = certificate(tmp_path)
    (tmp_path / "key.pem").unlink()

    assert cli.main(["serve", *options]) == 1
    assert started == []


@pytest.mark.parametrize("phone", [None, "my-phone"])
def test_the_phone_is_told_if_it_may_say_distances(
    started: list[uvicorn.Config],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    phone: str | None,
) -> None:
    """Without the correction of the phone, a distance in meters cannot be trusted."""
    monkeypatch.setattr(cli, "_load_correction", lambda *_: DistanceCorrection(1.0, 0.0))
    cli.main(["serve"] if phone is None else ["serve", "--phone", phone])
    address = capsys.readouterr().out.split("open: ")[1].split()[0]
    origin, token = address.split("/#token=")

    app = started[0].app
    with (
        TestClient(app) as client,  # type: ignore[arg-type]  # uvicorn types any ASGI app loosely
        client.websocket_connect("/ws", headers={"origin": origin}) as socket,
    ):
        socket.send_text(json.dumps({"type": "hello", "version": 1, "token": token}))
        ready = json.loads(socket.receive_text())

    assert ready["distances_calibrated"] is (phone is not None)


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
