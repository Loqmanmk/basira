"""Train our model of crosswalks, stairs and poles. Run prepare.py first.

uv run --project backend python training/train.py --name street-v1
"""

import logging
import shutil
import sys
from datetime import UTC, datetime

from basira.application.errors import UserError
from basira.infrastructure.model_files import check_model_file
from basira.infrastructure.settings import load_model_catalog

# Sets the privacy and safety options of Ultralytics before it is imported.
from basira.infrastructure.vision.yolo import load_yolo

from common import BACKEND_DIR, arguments, setup, sha256_of

logger = logging.getLogger("train")


def main() -> int:
    parser = arguments(__doc__ or "")
    parser.add_argument("--name", required=True, help="a short name for this model, like street-v1")
    options = parser.parse_args()
    settings = setup(options.config)
    data_file = options.runs / "data" / "data.yaml"
    if not data_file.exists():
        logger.error("run prepare.py first")
        return 1
    output = BACKEND_DIR / "models" / f"{options.name}.pt"
    if output.exists():
        logger.error("%s already exists. Choose another name", output)
        return 1

    catalog = load_model_catalog(BACKEND_DIR / "config" / "models.yaml")
    try:
        base = check_model_file(catalog.models[settings.base_model], BACKEND_DIR / "models")
    except UserError as error:
        logger.error("%s", error)
        return 1

    model = load_yolo(base)
    model.train(
        data=str(data_file),
        epochs=settings.epochs,
        patience=settings.patience,
        imgsz=settings.image_size_px,
        batch=settings.batch,
        seed=settings.seed,
        deterministic=True,
        device=0 if settings.device == "cuda" else "cpu",
        project=str(options.runs.resolve()),
        name=options.name,
        exist_ok=False,
        # Plots can download a font, and they copy photos of people into the run folder.
        plots=False,
    )
    if model.trainer is None:
        logger.error("training did not start")
        return 1
    best = model.trainer.best
    shutil.copyfile(best, output)
    logger.info("trained %s on %s", output, datetime.now(UTC).date())
    logger.info("check it on the val split: python training/evaluate.py --model %s", output)
    logger.info("to use it, add to backend/config/models.yaml under models:")
    logger.info(
        "\n  %s:\n    file: %s\n    sha256: %s\n    classes: {%s}",
        options.name,
        output.name,
        sha256_of(output),
        ", ".join(f"{name}: {name}" for name in settings.classes),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
