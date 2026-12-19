"""Measure a trained model on the val split, or once at the end on the test split.

uv run --project backend python training/evaluate.py --model backend/models/street-v1.pt
uv run --project backend python training/evaluate.py --model backend/models/street-v1.pt --final
"""

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

import cv2
from basira.dataset.matching import LabelBox, count_errors, read_label_file
from basira.dataset.prepare import SecondTestRunError, mark_test_set_used
from basira.dataset.settings import TrainingSettings

# Sets the privacy and safety options of Ultralytics before it is imported.
from basira.infrastructure.vision.yolo import load_yolo

from common import arguments, setup, sha256_of

# isort: split
from ultralytics.engine.results import Results
from ultralytics.models import YOLO

logger = logging.getLogger("evaluate")

_TRUTH_COLOR = (80, 200, 80)  # green, in blue-green-red order
_FOUND_COLOR = (60, 60, 255)  # red


def main() -> int:
    parser = arguments(__doc__ or "")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--final", action="store_true", help="use the test split, only once")
    options = parser.parse_args()
    settings = setup(options.config)
    split = "test" if options.final else "val"
    data_file = options.runs / "data" / "data.yaml"
    if not data_file.exists() or not options.model.is_file():
        logger.error("run prepare.py and train.py first")
        return 1

    model_id = f"{datetime.now(UTC).date()} {options.model.name} sha256 {sha256_of(options.model)}"
    if options.final:
        try:
            mark_test_set_used(options.runs / "test-set-used.txt", model_id)
        except SecondTestRunError as error:
            logger.error("%s", error)
            return 1

    model = load_yolo(options.model)
    _log_scores(model, data_file, split, settings, options.runs)
    _save_failures(model, options.runs / "data" / f"{split}.txt", split, settings, options.runs)
    logger.info("model: %s", model_id)
    return 0


def _log_scores(
    model: YOLO, data_file: Path, split: str, settings: TrainingSettings, runs: Path
) -> None:
    metrics = model.val(
        data=str(data_file),
        split=split,
        imgsz=settings.image_size_px,
        batch=settings.batch,
        device=0 if settings.device == "cuda" else "cpu",
        project=str(runs.resolve()),
        name=f"evaluate-{split}",
        plots=False,
    )
    logger.info("| Class | Precision | Recall | mAP50 | mAP50-95 |")
    logger.info("|---|---|---|---|---|")
    present = [int(index) for index in metrics.box.ap_class_index]
    for class_index, name in enumerate(settings.classes):
        if class_index not in present:
            logger.info("| %s | no box in %s | | | |", name, split)
            continue
        precision, recall, map50, map50_95 = metrics.box.class_result(present.index(class_index))
        logger.info("| %s | %.3f | %.3f | %.3f | %.3f |", name, precision, recall, map50, map50_95)


def _save_failures(
    model: YOLO, list_file: Path, split: str, settings: TrainingSettings, runs: Path
) -> None:
    """Save the photos with the most errors, with the labels in green and the answers in red."""
    scored = []
    for line in list_file.read_text(encoding="utf-8").splitlines():
        photo = Path(line)
        truth = read_label_file(photo.parent.parent / "labels" / f"{photo.stem}.txt")
        found = _predict(model, photo, settings)
        missed, invented = count_errors(truth, found, min_overlap=settings.evaluation.min_overlap)
        scored.append((missed + invented, missed, invented, photo, truth, found))
    scored.sort(key=lambda item: (-item[0], str(item[3])))

    # Private photos: inside the run folder, which Git ignores.
    folder = runs / f"failures-{split}"
    folder.mkdir(parents=True, exist_ok=True)
    for errors, missed, invented, photo, truth, found in scored[
        : settings.evaluation.failure_examples
    ]:
        if errors == 0:
            break
        image = cv2.imread(str(photo))
        if image is None:
            logger.error("cannot read %s", photo)
            continue
        _draw(image, truth, settings.classes, _TRUTH_COLOR)
        _draw(image, found, settings.classes, _FOUND_COLOR)
        cv2.imwrite(str(folder / f"{photo.parent.parent.name}-{photo.name}"), image)
        logger.info(
            "failure photo=%s/%s missed=%d invented=%d",
            photo.parent.parent.name,
            photo.name,
            missed,
            invented,
        )
    logger.info("failure examples saved in %s. Explain each one in docs/evaluation.md", folder)


def _predict(model: YOLO, photo: Path, settings: TrainingSettings) -> list[LabelBox]:
    result = next(
        iter(
            model.predict(
                source=str(photo),
                conf=settings.evaluation.min_confidence,
                imgsz=settings.image_size_px,
                device=0 if settings.device == "cuda" else "cpu",
                save=False,
                verbose=False,
            )
        )
    )
    if not isinstance(result, Results) or result.boxes is None:
        return []
    return [
        LabelBox(int(class_index), *corners)
        for corners, class_index in zip(
            result.boxes.xyxyn.tolist(), result.boxes.cls.tolist(), strict=True
        )
    ]


def _draw(
    image: cv2.typing.MatLike,
    boxes: list[LabelBox],
    classes: list[str],
    color: tuple[int, int, int],
) -> None:
    height, width = image.shape[:2]
    for box in boxes:
        top_left = (round(box.x_min * width), round(box.y_min * height))
        cv2.rectangle(
            image, top_left, (round(box.x_max * width), round(box.y_max * height)), color, 2
        )
        cv2.putText(
            image, classes[box.class_index], top_left, cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2
        )


if __name__ == "__main__":
    sys.exit(main())
