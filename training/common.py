"""Paths and helpers shared by the training scripts."""

import argparse
import hashlib
import logging
from pathlib import Path

from basira.dataset.settings import TrainingSettings, load_training_settings

TRAINING_DIR = Path(__file__).parent
BACKEND_DIR = TRAINING_DIR.parent / "backend"
# Photos of people and streets: never committed (see .gitignore).
DEFAULT_DATASET = TRAINING_DIR / "datasets" / "basira"
DEFAULT_RUNS = TRAINING_DIR / "runs"


def arguments(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--config", type=Path, default=TRAINING_DIR / "config.yaml")
    return parser


def setup(config: Path) -> TrainingSettings:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    return load_training_settings(config)


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
