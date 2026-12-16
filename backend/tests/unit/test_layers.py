import importlib

import pytest


@pytest.mark.parametrize("layer", ["domain", "application", "infrastructure"])
def test_layer_can_be_imported(layer: str) -> None:
    module = importlib.import_module(f"basira.{layer}")

    assert module.__doc__, "each layer states its responsibility"
