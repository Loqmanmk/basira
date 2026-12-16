import hashlib
import io
from pathlib import Path
from typing import BinaryIO

import pytest

from basira.application.errors import UserError
from basira.domain.detection import ObjectClass
from basira.infrastructure.model_files import check_model_file, download_model
from basira.infrastructure.settings import ModelSettings

CONTENT = b"weights" * 1000


def model(content: bytes = CONTENT, url: str = "https://github.com/a/b.pt") -> ModelSettings:
    return ModelSettings(
        file="b.pt",
        url=url,
        size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        classes={"person": ObjectClass.PERSON},
    )


class FakeSite:
    def __init__(self, content: bytes) -> None:
        self.content = content
        self.requests = 0

    def open(self, url: str) -> BinaryIO:
        self.requests += 1
        return io.BytesIO(self.content)


def test_a_correct_file_is_saved(tmp_path: Path) -> None:
    path = download_model(model(), tmp_path / "models", open_url=FakeSite(CONTENT).open)

    assert path.read_bytes() == CONTENT
    assert [item.name for item in path.parent.iterdir()] == ["b.pt"]


def test_an_existing_correct_file_is_not_downloaded_again(tmp_path: Path) -> None:
    site = FakeSite(CONTENT)
    download_model(model(), tmp_path, open_url=site.open)

    download_model(model(), tmp_path, open_url=site.open)

    assert site.requests == 1


@pytest.mark.parametrize(
    "received",
    [b"x" * len(CONTENT), CONTENT[:-1], CONTENT + b"x", b""],
    ids=["changed", "too short", "too long", "empty"],
)
def test_a_wrong_file_is_never_kept(tmp_path: Path, received: bytes) -> None:
    with pytest.raises(UserError):
        download_model(model(), tmp_path, open_url=FakeSite(received).open)

    assert list(tmp_path.iterdir()) == []


def test_check_refuses_a_changed_file(tmp_path: Path) -> None:
    (tmp_path / "b.pt").write_bytes(b"x" * len(CONTENT))

    with pytest.raises(UserError, match="SHA-256"):
        check_model_file(model(), tmp_path)


def test_check_says_how_to_get_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(UserError, match="download_models"):
        check_model_file(model(), tmp_path)


def test_a_download_that_never_ends_is_stopped(tmp_path: Path) -> None:
    class EndlessResponse(io.BytesIO):
        sent_bytes = 0

        def read(self, size: int | None = -1, /) -> bytes:
            assert self.sent_bytes < 10 * 1024 * 1024, "the download was not stopped"
            self.sent_bytes += 1024
            return b"x" * 1024

    with pytest.raises(UserError, match="larger"):
        download_model(model(), tmp_path, open_url=lambda _: EndlessResponse())

    assert list(tmp_path.iterdir()) == []
