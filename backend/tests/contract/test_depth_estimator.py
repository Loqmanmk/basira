"""What every DepthEstimator must respect. The real code runs here with a tiny random model."""

from collections.abc import Callable

import numpy as np
import pytest
import torch
from fakes import FakeDepthEstimator
from transformers import DepthAnythingConfig, DepthAnythingForDepthEstimation, Dinov2Config
from transformers.models.dpt.image_processing_dpt import DPTImageProcessor

from basira.application.ports import DepthEstimator, Image
from basira.infrastructure.vision.depth import DepthAnythingEstimator


def depth_anything_with_random_weights() -> DepthEstimator:
    torch.manual_seed(0)
    config = DepthAnythingConfig(
        backbone_config=Dinov2Config.from_dict(
            {
                "hidden_size": 32,
                "num_hidden_layers": 4,
                "num_attention_heads": 2,
                "image_size": 112,
                "patch_size": 14,
                "out_indices": [1, 2, 3, 4],
                "reshape_hidden_states": False,
            }
        ),
        reassemble_hidden_size=32,
        neck_hidden_sizes=[8, 8, 16, 16],
        fusion_hidden_size=8,
        head_hidden_size=8,
        depth_estimation_type="metric",
        max_depth=80,
    )
    processor = DPTImageProcessor(
        size={"height": 112, "width": 112}, ensure_multiple_of=14, keep_aspect_ratio=True
    )
    return DepthAnythingEstimator(
        DepthAnythingForDepthEstimation(config),
        processor,
        device="cpu",
        half_precision=False,
        image_size_px=112,
    )


@pytest.fixture(
    params=[FakeDepthEstimator, depth_anything_with_random_weights],
    ids=["fake", "depth_anything"],
    scope="module",
)
def estimator(request: pytest.FixtureRequest) -> DepthEstimator:
    build: Callable[[], DepthEstimator] = request.param
    return build()


def noise(height: int, width: int) -> Image:
    return np.random.default_rng(0).integers(0, 256, (height, width, 3), dtype=np.uint8)


@pytest.mark.parametrize(("height", "width"), [(720, 1280), (1280, 720), (240, 240)])
def test_returns_possible_distances_with_the_shape_of_the_image(
    estimator: DepthEstimator, height: int, width: int
) -> None:
    depth = estimator.estimate(noise(height, width))

    assert depth.ndim == 2
    assert depth.dtype == np.float32
    assert np.isfinite(depth).all()
    assert (depth >= 0).all()
    assert depth.shape[1] / depth.shape[0] == pytest.approx(width / height, rel=0.1)


def test_does_not_change_the_image(estimator: DepthEstimator) -> None:
    image = noise(240, 320)
    before = image.copy()

    estimator.estimate(image)

    assert np.array_equal(image, before)


def test_gives_the_same_answer_twice(estimator: DepthEstimator) -> None:
    image = noise(240, 320)

    assert np.array_equal(estimator.estimate(image), estimator.estimate(image))
