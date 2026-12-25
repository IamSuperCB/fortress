"""The three packages import."""

import importlib

import pytest


@pytest.mark.parametrize("name", ["iamsupercb", "solitude", "multitude"])
def test_package_imports(name: str) -> None:
    """Each package imports and says which version it is."""
    assert importlib.import_module(name).__version__
