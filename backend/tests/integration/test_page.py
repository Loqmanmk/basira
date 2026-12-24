"""The laptop serves the phone app itself, from one folder, with strict browser protections."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from basira.domain.alert import DistanceWords
from basira.infrastructure.clock import SystemClock
from basira.infrastructure.settings import load_server_settings
from basira.infrastructure.web.app import create_app

CONFIG = load_server_settings(Path(__file__).parents[2] / "config" / "server.yaml")
PAGE = "<!doctype html><title>Basira</title>"


def _no_processor() -> object:
    raise AssertionError("no session is opened in these tests")


def client(page_dir: Path | None) -> TestClient:
    app = create_app(
        CONFIG,
        token="pairing-code-for-tests",  # noqa: S106  # a test value, not a secret
        allowed_origins={"https://192.168.1.20:8443"},
        new_processor=_no_processor,  # type: ignore[arg-type]
        distance_words=DistanceWords.NONE,
        clock=SystemClock(),
        page_dir=page_dir,
    )
    return TestClient(app)


@pytest.fixture
def page(tmp_path: Path) -> Path:
    built = tmp_path / "dist"
    (built / "assets").mkdir(parents=True)
    (built / "index.html").write_text(PAGE, encoding="utf-8")
    (built / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("private", encoding="utf-8")
    return built


def test_the_page_and_its_files_are_served(page: Path) -> None:
    web = client(page)

    assert web.get("/").text == PAGE
    assert web.get("/assets/app.js").status_code == 200


def test_files_outside_the_page_folder_are_never_served(page: Path) -> None:
    web = client(page)

    for path in ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"]:
        response = web.get(path)
        assert "private" not in response.text


def test_every_answer_carries_the_browser_protections(page: Path) -> None:
    web = client(page)

    for response in [web.get("/"), web.get("/missing.js")]:
        headers = response.headers
        policy = headers["content-security-policy"]
        assert "default-src 'self'" in policy
        assert "script-src 'self'" in policy
        assert "frame-ancestors 'none'" in policy
        assert "unsafe-inline" not in policy
        assert headers["permissions-policy"].startswith("camera=(self)")
        assert "microphone=()" in headers["permissions-policy"]
        assert headers["referrer-policy"] == "no-referrer"
        assert headers["x-content-type-options"] == "nosniff"


def test_the_page_is_never_kept_in_a_cache(page: Path) -> None:
    # An old page could talk to a newer laptop with an older protocol.
    assert client(page).get("/").headers["cache-control"] == "no-store"


def test_without_a_page_folder_nothing_is_served() -> None:
    assert client(None).get("/").status_code == 404


def test_a_missing_page_folder_is_refused_at_start(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="npm"):
        client(tmp_path / "not-built")
