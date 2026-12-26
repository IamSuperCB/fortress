"""The overview the Workbench reads."""

import json
from pathlib import Path

from conftest import APP

from iamsupercb import config, paths
from iamsupercb.overview import overview


def names(scope: dict[str, object]) -> list[str]:
    """The document names a scope lists."""
    return [document["name"] for document in scope["documents"]]


def test_folders_and_document_names(app_root: Path) -> None:
    """Every scope is listed with its folders and documents, and no document's contents."""
    config.save_config("server", {"host": "hunter2"}, paths.CORE)
    (app_root / "profiles" / "Work").mkdir()
    config.save_config("scu", {"ae": "hunter2"}, "Work")
    found = overview()
    assert found["app"] == APP
    assert found["core"] == {
        "config_dir": str(app_root / "core" / "config"),
        "ephemeral_dir": str(app_root / "core" / "ephemeral"),
        "documents": [
            {"name": "server", "file": str(app_root / "core" / "config" / "server.json")}
        ],
    }
    assert [profile["name"] for profile in found["profiles"]] == ["default", "Work"]
    assert names(found["profiles"][1]) == ["scu"]
    assert "hunter2" not in json.dumps(found)


def test_reserved_core_documents_are_left_out(app_root: Path) -> None:
    """The sign-in documents are hidden in core and nowhere else."""
    for name in config.RESERVED_NAMES:
        config.save_config(name, {}, paths.CORE)
        config.save_config(name, {})
    found = overview()
    assert names(found["core"]) == []
    assert names(found["profiles"][0]) == sorted(config.RESERVED_NAMES)


def test_nothing_is_created(app_root: Path) -> None:
    """Looking leaves the data folder as it was, and skips folders no command could use."""
    (app_root / "profiles" / "empty").mkdir()
    (app_root / "profiles" / "has space").mkdir()
    before = sorted(app_root.rglob("*"))
    found = overview()
    assert [profile["name"] for profile in found["profiles"]] == ["default", "empty"]
    assert names(found["profiles"][1]) == []
    assert sorted(app_root.rglob("*")) == before
