"""Every copy of the project version agrees, and the bump script knows all of them."""

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ("iamsupercb", "solitude", "multitude")
NODE_PROJECTS = ("react", "chromium", "workbench")


def _json(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _toml(path: str) -> dict:
    return tomllib.loads((ROOT / path).read_text(encoding="utf-8"))


def _init_version(path: str) -> str:
    text = (ROOT / path).read_text(encoding="utf-8")
    found = re.search(r'^__version__ = "([^"]*)"$', text, re.MULTILINE)
    return found.group(1) if found else "missing"


def _locked_version() -> str:
    packages = _toml("python/uv.lock")["package"]
    return next(package["version"] for package in packages if package["name"] == "iamsupercb")


def _sidebar_version() -> str:
    containers = _json("workbench/package.json")["contributes"]["viewsContainers"]["activitybar"]
    found = re.fullmatch(r"Workbench \(([0-9.]+)\)", containers[0]["title"])
    return found.group(1) if found else "missing"


def version_places() -> dict[tuple[str, str], str]:
    """Each place the version is written, as (file, what in it) to version."""
    places = {
        ("python/pyproject.toml", "project"): _toml("python/pyproject.toml")["project"]["version"],
        ("python/uv.lock", "iamsupercb"): _locked_version(),
        ("chromium/public/manifest.json", "manifest"): _json("chromium/public/manifest.json")[
            "version"
        ],
        ("workbench/package.json", "sidebar title"): _sidebar_version(),
    }
    for package in PACKAGES:
        path = f"python/src/{package}/__init__.py"
        places[path, "__version__"] = _init_version(path)
    for project in NODE_PROJECTS:
        places[f"{project}/package.json", "package"] = _json(f"{project}/package.json")["version"]
        path = f"{project}/package-lock.json"
        lock = _json(path)
        places[path, "lock"] = lock["version"]
        places[path, "root package"] = lock["packages"][""]["version"]
    return places


def test_versions_agree() -> None:
    """All sixteen places hold the same version."""
    places = version_places()
    listing = "\n".join(f"  {v}  {file} ({what})" for (file, what), v in places.items())
    assert len(places) == 16
    assert len(set(places.values())) == 1, f"Versions do not match:\n{listing}"


def test_bump_script_lists_the_same_files() -> None:
    """`bump-version.sh --files` is exactly the set of files read here."""
    listed = subprocess.run(
        ["bash", str(ROOT / ".claude/scripts/bump-version.sh"), "--files"],
        env={**os.environ, "BUMP_ROOT": str(ROOT)},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert sorted(listed) == sorted({file for file, _ in version_places()})
