"""Check the labelled photos and write the split lists.

uv run --project backend python training/prepare.py
"""

import logging
import sys

from basira.dataset.check import check_dataset
from basira.dataset.prepare import write_lists
from basira.dataset.split import load_split, propose_split, save_split

from common import arguments, setup

logger = logging.getLogger("prepare")


def main() -> int:
    options = arguments(__doc__ or "").parse_args()
    settings = setup(options.config)
    if not options.dataset.is_dir():
        logger.error("no dataset in %s. See training/README.md", options.dataset)
        return 1

    split_file = options.dataset / "split.yaml"
    if not split_file.exists():
        sizes = {
            place.name: sum(1 for _ in (place / "images").glob("*"))
            for place in options.dataset.iterdir()
            if place.is_dir()
        }
        try:
            save_split(split_file, propose_split(sizes))
        except ValueError as error:
            logger.error("%s", error)
            return 1
        logger.info("a split was proposed in %s. Read it, edit it if needed, run again", split_file)
        return 0

    report = check_dataset(
        options.dataset,
        settings.classes,
        load_split(split_file),
        max_duplicate_bits=settings.max_duplicate_bits,
    )
    for split_name, count in report.images.items():
        boxes = " ".join(f"{name}={number}" for name, number in report.boxes[split_name].items())
        logger.info("split=%s photos=%d boxes: %s", split_name, count, boxes)
    for name, number in report.boxes.get("train", {}).items():
        if number < settings.min_train_boxes_per_class:
            logger.warning("only %d %s boxes in train: the model will learn it badly", number, name)
    for problem in report.problems:
        logger.error("%s", problem)
    if report.problems:
        logger.error("%d problems. Fix them, then run again", len(report.problems))
        return 1

    data_file = write_lists(options.runs / "data", report.photos, settings.classes)
    logger.info("ready to train with %s", data_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
