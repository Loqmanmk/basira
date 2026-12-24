"""`basira setup-distance`: from the questions on the laptop to the words of the phone."""

import errno
import json
import logging
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn
import yaml
from fakes import FakeDepthEstimator, FakeDetector
from fastapi.testclient import TestClient

from basira import cli
from basira.application.live_setup import LiveMeasurer


@pytest.fixture(autouse=True)
def laptop(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[uvicorn.Config]:
    configs: list[uvicorn.Config] = []
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<!doctype html><title>Basira</title>", encoding="utf-8")
    monkeypatch.setattr(cli, "_PAGE_DIR", page)
    monkeypatch.setattr(cli, "_CERTIFICATE_DIR", tmp_path / "certificates")
    monkeypatch.setattr(cli, "_PHONES_DIR", tmp_path / "phones")
    monkeypatch.setattr(cli, "build_detector", lambda *_: FakeDetector())
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: FakeDepthEstimator())
    monkeypatch.setattr(cli, "_local_network_address", lambda: "127.0.0.1")
    monkeypatch.setattr(uvicorn.Server, "run", lambda server, *_: configs.append(server.config))
    monkeypatch.setattr("builtins.input", lambda _="": "")
    cli.main(["certificate"])
    return configs


def camera_says(monkeypatch: pytest.MonkeyPatch, *distances_m: float) -> None:
    answers: Iterator[float] = iter(distances_m)
    monkeypatch.setattr(LiveMeasurer, "collect", lambda _: next(answers))


def ready_message(config: uvicorn.Config, text: str) -> dict[str, object]:
    address = text.split("open: ")[1].split()[0]
    origin, token = address.split("/#token=")
    with (
        TestClient(config.app) as client,  # type: ignore[arg-type]  # uvicorn types any app loosely
        client.websocket_connect("/ws", headers={"origin": origin}) as phone,
    ):
        phone.send_text(json.dumps({"type": "hello", "version": 1, "token": token}))
        message: dict[str, object] = json.loads(phone.receive_text())
        return message


# Asked in this order: 1, 2, 3 and 5 m for the correction, then 1.5, 2.5 and 4 m for the check.
TWICE_TOO_FAR = (2.0, 4.0, 6.0, 10.0, 3.0, 5.0, 8.0)
WRONG_AT_THE_CHECK = (2.0, 4.0, 6.0, 10.0, 6.0, 10.0, 16.0)


@pytest.mark.parametrize(
    ("camera", "words"), [(TWICE_TOO_FAR, "meters"), (WRONG_AT_THE_CHECK, "near")]
)
def test_the_check_decides_if_the_phone_may_say_meters(
    laptop: list[uvicorn.Config],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    camera: tuple[float, ...],
    words: str,
) -> None:
    camera_says(monkeypatch, *camera)

    assert cli.main(["setup-distance", "--phone", "my-phone"]) == 0

    saved = yaml.safe_load((tmp_path / "phones" / "my-phone.yaml").read_text(encoding="utf-8"))
    assert saved["scale"] == pytest.approx(0.5)
    assert saved["distances_m"] == [1.0, 2.0, 3.0, 5.0]
    capsys.readouterr()
    # The double-click start gives no phone name: the only phone is used.
    cli.main(["serve", "--wifi", "--pair"])
    assert ready_message(laptop[-1], capsys.readouterr().out)["distances"] == words


def test_with_two_phones_no_correction_is_guessed(
    laptop: list[uvicorn.Config],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    for name in ("one", "two"):
        camera_says(monkeypatch, *TWICE_TOO_FAR)
        cli.main(["setup-distance", "--phone", name])
    capsys.readouterr()

    cli.main(["serve", "--wifi", "--pair"])

    assert ready_message(laptop[-1], capsys.readouterr().out)["distances"] == "none"
    assert "--phone" in caplog.text


def test_measures_that_make_no_sense_save_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    camera_says(monkeypatch, 5.0, 3.0, 2.0, 1.0)

    assert cli.main(["setup-distance", "--phone", "my-phone"]) == 1

    assert "no correction was saved" in caplog.text
    assert not (tmp_path / "phones").exists()


def test_an_existing_correction_is_not_replaced(
    laptop: list[uvicorn.Config], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    camera_says(monkeypatch, *TWICE_TOO_FAR)
    cli.main(["setup-distance", "--phone", "my-phone"])
    started = len(laptop)

    assert cli.main(["setup-distance", "--phone", "my-phone"]) == 1

    assert len(laptop) == started, "refused before the ten minutes of work"
    assert "already exists" in caplog.text


@pytest.mark.parametrize("command", [["serve"], ["setup-distance", "--phone", "my-phone"]])
def test_a_second_basira_is_explained(
    laptop: list[uvicorn.Config],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    command: list[str],
) -> None:
    def in_use(*_: object) -> None:
        raise OSError(errno.EADDRINUSE, "in use")

    monkeypatch.setattr(socket.socket, "bind", in_use)
    with caplog.at_level(logging.ERROR):
        assert cli.main(command) == 1

    assert laptop == []
    assert "already running" in caplog.text
