"""Download the trusted models: uv run --project backend python scripts/download_models.py"""

import logging
import sys
from pathlib import Path

from basira.application.errors import UserError
from basira.infrastructure.model_files import download_model
from basira.infrastructure.settings import ModelFile, load_model_catalog

BACKEND_DIR = Path(__file__).parents[1] / "backend"

logger = logging.getLogger("download_models")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    catalog = load_model_catalog(BACKEND_DIR / "config" / "models.yaml")
    models_dir = BACKEND_DIR / "models"
    # Models trained here have no address: they are only checked when they are loaded.
    wanted: list[tuple[ModelFile, Path]] = [
        (file, models_dir) for file in catalog.models.values() if file.url is not None
    ]
    for depth_model in catalog.depth_models.values():
        wanted += [(file, models_dir / depth_model.folder) for file in depth_model.files]
    try:
        for file, folder in wanted:
            path = download_model(file, folder)
            logger.info("file ready path=%s sha256=ok", path)
    except (UserError, OSError) as error:
        logger.error("download failed: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
