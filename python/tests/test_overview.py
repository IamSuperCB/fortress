"""The overview the Workbench reads."""

import json
import os
from pathlib import Path

import pytest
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


def test_a_first_look_makes_no_folder(data_home: Path) -> None:
    """With no data yet it still names where things will be, and the profile that always is."""
    paths.use_app(APP)
    found = overview()
    assert list(data_home.iterdir()) == []
    root = data_home / "iamsupercb" / APP
    assert found["core"]["ephemeral_dir"] == str(root / "core" / "ephemeral")
    assert [profile["name"] for profile in found["profiles"]] == ["default"]
    assert found["profiles"][0]["config_dir"] == str(root / "profiles" / "default" / "config")
    paths.app_root()  # outside a look, asking makes them as before
    assert (root / "profiles" / "default" / "config").is_dir()


def test_the_server_is_shown_without_being_set_up(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where `serve` would listen, from the environment until there is a document."""
    monkeypatch.setenv("IAMSUPERCB_FASTAPI_PORT", "9000")
    server = overview()["server"]
    assert server == {"host": "127.0.0.1", "port": 9000, "tls_certfile": "", "error": None}
    assert config.config_names(paths.CORE) == []


def test_the_server_shows_where_its_certificate_is(app_root: Path, tmp_path: Path) -> None:
    """A relative path is resolved, so the Workbench can open it."""
    config.save_config("fastapi", {"tls_certfile": "c.pem", "tls_keyfile": "k.pem"}, paths.CORE)
    server = overview()["server"]
    assert server["tls_certfile"] == os.path.abspath("c.pem")
    assert "k.pem" not in json.dumps(server)


def test_a_broken_server_document_does_not_hide_the_rest(app_root: Path) -> None:
    """The overview says what is wrong and goes on."""
    config.save_config("fastapi", {"port": "secret-port"}, paths.CORE)
    found = overview()
    assert set(found["server"]) == {"error"}
    assert "port" in found["server"]["error"]
    assert "secret-port" not in found["server"]["error"]
    assert names(found["core"]) == ["fastapi"]


def test_the_dicom_listener_is_shown_without_being_set_up(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As it would be, creating nothing."""
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCP_PORT", "11199")
    assert overview()["dicom_scp"] == {
        "enabled": False,
        "host": "127.0.0.1",
        "port": 11199,
        "tls": False,
        "ae_titles": [{"ae_title": APP.upper(), "profile": "default"}],
        "error": None,
    }
    assert config.config_names(paths.CORE) == []


def test_the_dicom_listener_as_its_document_has_it(app_root: Path) -> None:
    """Whether TLS is on, never where its files are."""
    config.save_config(
        "dicom_scp", {"enabled": True, "tls_certfile": "/x/cert.pem", "ae_titles": {}}, paths.CORE
    )
    found = overview()["dicom_scp"]
    assert (found["enabled"], found["tls"], found["ae_titles"]) == (True, True, [])
    assert "/x/cert.pem" not in json.dumps(found)


def test_a_dicom_document_that_can_not_be_read(app_root: Path) -> None:
    """Said, without failing the rest."""
    config.save_config("dicom_scp", {"port": "SECRET"}, paths.CORE)
    found = overview()
    assert set(found["dicom_scp"]) == {"error"}
    assert "port" in found["dicom_scp"]["error"] and "SECRET" not in found["dicom_scp"]["error"]
    assert found["app"] == APP
