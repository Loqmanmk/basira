"""Download the trusted models: uv run --project backend python scripts/download_models.py"""

import logging
import sys
from pathlib import Path

from basira.application.errors import UserError
from basira.infrastructure.model_files import download_model
from basira.infrastructure.settings import load_model_catalog

BACKEND_DIR = Path(__file__).parents[1] / "backend"

logger = logging.getLogger("download_models")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    catalog = load_model_catalog(BACKEND_DIR / "config" / "models.yaml")
    try:
        for name, model in catalog.models.items():
            path = download_model(model, BACKEND_DIR / "models")
            logger.info("model ready name=%s path=%s sha256=ok", name, path)
    except (UserError, OSError) as error:
        logger.error("download failed: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
