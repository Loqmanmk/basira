"""Downloads model files and checks that they are exactly the ones we trust."""

import hashlib
import logging
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from basira.application.errors import UserError
from basira.infrastructure.settings import ModelFile

_CHUNK_BYTES = 1024 * 1024
_TIMEOUT_S = 30

_logger = logging.getLogger(__name__)


def check_model_file(model: ModelFile, models_dir: Path) -> Path:
    """Return the path of the model, only if the file is the expected one."""
    path = models_dir / model.file
    if not path.is_file():
        raise UserError(f"{path} is missing. Run scripts/download_models.py first.")
    with path.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != model.sha256:
        raise UserError(f"{path} has a wrong SHA-256. Delete it, then download or train it again.")
    return path


def _open_url(url: str) -> BinaryIO:
    # ModelFile accepts only two trusted https sites, and the SHA-256 is checked after.
    response: BinaryIO = urllib.request.urlopen(url, timeout=_TIMEOUT_S)  # noqa: S310
    return response


def download_model(
    model: ModelFile, models_dir: Path, *, open_url: Callable[[str], BinaryIO] = _open_url
) -> Path:
    path = models_dir / model.file
    if path.exists():
        return check_model_file(model, models_dir)

    if model.url is None or model.size_bytes is None:
        raise UserError(f"{model.file} is trained here and cannot be downloaded")
    models_dir.mkdir(parents=True, exist_ok=True)
    # The final name appears only after the check, so a wrong file can never be loaded.
    with tempfile.TemporaryDirectory(dir=models_dir) as temporary_dir:
        temporary_path = Path(temporary_dir) / model.file
        _logger.info("downloading model file=%s size_bytes=%d", model.file, model.size_bytes)
        with open_url(model.url) as response, temporary_path.open("wb") as output:
            received_bytes = 0
            while chunk := response.read(_CHUNK_BYTES):
                received_bytes += len(chunk)
                if received_bytes > model.size_bytes:
                    raise UserError(f"{model.file} is larger than expected. Nothing was saved.")
                output.write(chunk)
        check_model_file(model, Path(temporary_dir))
        temporary_path.replace(path)
    return path
