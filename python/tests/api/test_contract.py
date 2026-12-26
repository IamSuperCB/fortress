"""The web UI calls only what the server offers."""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI

from api.webapp import make_app

CONTRACT = Path(__file__).parents[3] / "react" / "src" / "contract.json"


def endpoints() -> list[tuple[str, str]]:
    """The method and path of everything the UI calls."""
    found = json.loads(CONTRACT.read_text(encoding="utf-8"))
    return sorted((each["method"], each["path"]) for each in found.values())


@pytest.fixture(scope="module")
def offered() -> dict:
    """The paths in the server's OpenAPI document."""
    app: FastAPI = make_app()
    return app.openapi()["paths"]


@pytest.mark.parametrize(("method", "path"), endpoints())
def test_an_endpoint_the_ui_calls_exists(offered: dict, method: str, path: str) -> None:
    """A missing one would show only in the running UI."""
    assert method.lower() in offered.get(path, {})
