"""`--hotspot`: the same protections as on the home Wi-Fi, on the laptop's own Wi-Fi."""

import errno
import logging
import socket
from pathlib import Path

import pytest
import uvicorn
from fakes import FakeDepthEstimator, FakeDetector

from basira import cli

HOME = "192.168.1.20"
HOTSPOT = "192.168.137.1"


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
    monkeypatch.setattr(cli, "_check_port_is_free", lambda *_: None)
    monkeypatch.setattr(cli, "build_detector", lambda *_: FakeDetector())
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: FakeDepthEstimator())
    monkeypatch.setattr(cli, "_local_network_address", lambda: HOME)
    monkeypatch.setattr(uvicorn.Server, "run", lambda server, *_: configs.append(server.config))
    return configs


def _code(text: str) -> str | None:
    return text.split("#token=")[1].split()[0] if "#token=" in text else None


def test_the_hotspot_is_encrypted_and_open_on_that_network_only(
    started: list[uvicorn.Config], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["certificate", "--hotspot"]) == 0
    assert cli.main(["serve", "--hotspot"]) == 0

    [config] = started
    assert config.host == HOTSPOT
    assert config.ssl_certfile == str(tmp_path / "certificates" / "hotspot" / "laptop.pem")
    assert f"https://{HOTSPOT}:8443/#token=" in capsys.readouterr().out


def test_the_start_file_can_add_hotspot_to_wifi(started: list[uvicorn.Config]) -> None:
    """demarrer-basira.cmd always passes --wifi."""
    cli.main(["certificate", "--hotspot"])
    assert cli.main(["serve", "--wifi", "--hotspot"]) == 0

    assert started[0].host == HOTSPOT


def test_the_hotspot_stays_closed_without_its_own_certificate(
    started: list[uvicorn.Config], caplog: pytest.LogCaptureFixture
) -> None:
    cli.main(["certificate"])
    assert cli.main(["serve", "--hotspot"]) == 1

    assert started == []
    assert "basira certificate --hotspot" in caplog.text


def test_preparing_the_hotspot_does_not_break_the_phone_at_home(
    started: list[uvicorn.Config], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["certificate"])
    cli.main(["serve", "--wifi"])
    home_code = _code(capsys.readouterr().out)
    before = (tmp_path / "certificates" / "laptop.pem").read_bytes()

    cli.main(["certificate", "--hotspot"])
    cli.main(["serve", "--hotspot"])
    hotspot_code = _code(capsys.readouterr().out)
    cli.main(["serve", "--wifi"])

    assert (tmp_path / "certificates" / "laptop.pem").read_bytes() == before
    assert hotspot_code is not None, "a new address must be scanned once"
    assert hotspot_code != home_code, "one leaked code opens one network only"
    assert _code(capsys.readouterr().out) is None, "home is still paired"


def test_a_lost_phone_is_forgotten_everywhere(
    started: list[uvicorn.Config], capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["certificate"])
    cli.main(["certificate", "--hotspot"])
    cli.main(["serve", "--wifi"])
    cli.main(["serve", "--hotspot"])
    capsys.readouterr()

    assert cli.main(["forget-phone"]) == 0

    cli.main(["serve", "--wifi"])
    assert _code(capsys.readouterr().out) is not None
    cli.main(["serve", "--hotspot"])
    assert _code(capsys.readouterr().out) is not None


@pytest.mark.parametrize("command", [["serve"], ["setup-distance", "--phone", "my-phone"]])
def test_a_hotspot_that_is_off_is_explained(
    started: list[uvicorn.Config],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    command: list[str],
) -> None:
    def no_such_address(*_: object) -> None:
        raise OSError(errno.EADDRNOTAVAIL, "not available")

    cli.main(["certificate", "--hotspot"])
    monkeypatch.setattr(cli, "_check_port_is_free", _REAL_PORT_CHECK)
    monkeypatch.setattr(socket.socket, "bind", no_such_address)
    with caplog.at_level(logging.ERROR):
        assert cli.main([*command, "--hotspot"]) == 1

    assert started == [], "refused before loading the models"
    assert "Point d'accès sans fil mobile" in caplog.text


_REAL_PORT_CHECK = cli._check_port_is_free
