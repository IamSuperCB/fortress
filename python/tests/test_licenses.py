"""Each project carries the repository's licence and names it."""

import json
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# The react and chromium copies are under public/ so that their builds include them.
COPIES = (
    "python/LICENSE",
    "react/public/LICENSE.txt",
    "chromium/public/LICENSE.txt",
    "workbench/LICENSE",
)


@pytest.mark.parametrize("copy", COPIES)
def test_license_copy_matches(copy: str) -> None:
    """The copy is the root LICENSE, byte for byte."""
    assert (ROOT / copy).read_bytes() == (ROOT / "LICENSE").read_bytes()


def test_manifests_name_the_license() -> None:
    """Every project manifest declares GPL-3.0-only."""
    pyproject = tomllib.loads((ROOT / "python/pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["license"] == "GPL-3.0-only"
    for project in ("react", "chromium", "workbench"):
        package = json.loads((ROOT / project / "package.json").read_text(encoding="utf-8"))
        assert package["license"] == "GPL-3.0-only", project


def test_the_web_build_carries_its_fonts_licence() -> None:
    """The PDF library ships Roboto, whose licence asks to go with each copy."""
    notice = (ROOT / "react" / "public" / "THIRD-PARTY-FONTS.txt").read_text()
    assert "The Roboto Project Authors" in notice
    assert "SIL OPEN FONT LICENSE Version 1.1" in notice
