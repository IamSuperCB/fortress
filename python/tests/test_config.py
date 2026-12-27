"""Config documents."""

import logging
import multiprocessing
import os
import stat
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import BaseModel, SecretBytes, SecretStr

from iamsupercb import config, paths, permissions
from iamsupercb.errors import (
    ConfigInvalidError,
    ConfigNotFoundError,
    ProfileError,
    StorageError,
)

LOGGER = logging.getLogger("test")


def without_hard_links(monkeypatch: pytest.MonkeyPatch) -> None:
    """Behave like a filesystem that has no hard links."""

    def refuse(source: Path, target: Path) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "link", refuse)


def test_save_and_load(app_root: Path) -> None:
    """A document comes back as it went in, from an owner-only file and no leftovers."""
    value = {"host": "localhost", "names": ["é"], "port": 8000}
    config.save_config("Server", value, paths.CORE)
    file = app_root / "core" / "config" / "server.json"
    assert config.load_config("SERVER", paths.CORE) == value
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert list(file.parent.iterdir()) == [file]


def test_saving_replaces_the_document(app_root: Path) -> None:
    """The last write is the document."""
    config.save_config("thing", {"a": 1})
    config.save_config("thing", {"b": 2})
    assert config.load_config("thing") == {"b": 2}


@pytest.mark.parametrize("name", ["", "../up", "a.b", "a b", "\u212a"])
def test_bad_document_names(app_root: Path, name: str) -> None:
    """A name can't leave the folder or be spelled two ways."""
    with pytest.raises(ConfigInvalidError, match="not a valid config name"):
        config.config_path(name)


def test_listing_names(app_root: Path) -> None:
    """Only documents that can be loaded by name are listed."""
    folder = paths.config_dir()
    for file in ("b.json", "a.json", "Upper.json", "two.dots.json", ".temp.tmp", "note.txt"):
        (folder / file).write_text("{}")
    (folder / "folder.json").mkdir()
    assert config.config_names() == ["a", "b"]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b'{"password": "hunter2",\n}', r"is not JSON \(line 2\)"),
        (b'\xff{"password": "hunter2"}', "is not JSON"),
        (b'["hunter2"]', "is not a JSON object"),
        (b"[" * 100_000, "is not JSON"),
        (b'{"password": "hunter2", "n": ' + b"9" * 5000 + b"}", "is not JSON"),
        (b'{"password": "hunter2", "half": "\\ud800"}', "is not JSON"),
    ],
)
def test_broken_documents(app_root: Path, content: bytes, message: str) -> None:
    """Each kind of breakage is named, without the document's text or place."""
    (paths.config_dir() / "broken.json").write_bytes(content)
    with pytest.raises(ConfigInvalidError, match=message) as raised:
        config.load_config("broken")
    assert "hunter2" not in str(raised.value)
    assert str(app_root) not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__context__ is None or raised.value.__suppress_context__


def test_missing_and_unreadable_documents(app_root: Path) -> None:
    """A missing document differs from one that can't be read."""
    with pytest.raises(ConfigNotFoundError, match="there is no config document absent"):
        config.load_config("absent")
    (paths.config_dir() / "folder.json").mkdir()
    with pytest.raises(ConfigInvalidError, match="can't be read"):
        config.load_config("folder")


@pytest.mark.parametrize(
    "value", [["a"], {"a": {1}}, {"a": float("nan")}, {"a": "\ud800"}], ids=repr
)
def test_values_json_cannot_store(app_root: Path, value: object) -> None:
    """Nothing is written for a value that would not come back."""
    with pytest.raises(ConfigInvalidError):
        config.save_config("thing", value)
    assert config.config_names() == []


def test_no_profile_is_created_by_writing(app_root: Path) -> None:
    """A document for a profile that does not exist is refused."""
    with pytest.raises(ProfileError, match="no profile named typo"):
        config.save_config("thing", {}, "typo")
    with pytest.raises(ProfileError):
        config.load_or_seed_config("thing", dict, LOGGER, "typo")
    assert not (app_root / "profiles" / "typo").exists()


def test_a_secret_is_not_written_if_it_cannot_be_private(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The old document stays, and the new content reaches no file."""
    config.save_config("thing", {"secret": "old"})
    monkeypatch.setattr(permissions, "restrict_to_owner", lambda path, is_dir=False: False)
    with pytest.raises(StorageError, match="was not written"):
        config.save_config("thing", {"secret": "new"})
    with pytest.raises(StorageError):
        config.load_or_seed_config("other", lambda: {"secret": "new"}, LOGGER)
    assert config.load_config("thing") == {"secret": "old"}
    assert [file.name for file in paths.config_dir().iterdir()] == ["thing.json"]


def test_writing_over_a_folder_is_a_storage_error(app_root: Path) -> None:
    """A write that can't finish is reported and cleaned up."""
    (paths.config_dir() / "thing.json").mkdir()
    with pytest.raises(StorageError, match="thing.json could not be written"):
        config.save_config("thing", {})
    assert [file.name for file in paths.config_dir().iterdir()] == ["thing.json"]


def test_a_folder_that_cannot_be_made_is_a_storage_error(app_root: Path) -> None:
    """A file where the config folder should be is reported, without the path."""
    (app_root / "profiles" / "broken").mkdir()
    (app_root / "profiles" / "broken" / "config").touch()
    with pytest.raises(StorageError, match="folder of thing.json") as raised:
        config.save_config("thing", {}, "broken")
    assert str(app_root) not in str(raised.value)


def test_a_failed_creation_is_a_storage_error(
    app_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A first write that can't finish leaves nothing behind."""

    def full(temp: Path, path: Path) -> bool:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(config, "_create", full)
    with pytest.raises(StorageError, match="No space left"):
        config.load_or_seed_config("thing", dict, LOGGER)
    assert list(paths.config_dir().iterdir()) == []


def test_seeding_happens_once(app_root: Path, caplog: pytest.LogCaptureFixture) -> None:
    """The factory runs only while the document is missing."""
    with caplog.at_level(logging.INFO, logger="test"):
        first = config.load_or_seed_config("thing", lambda: {"n": 1}, LOGGER)
    second = config.load_or_seed_config("thing", lambda: pytest.fail("seeded twice"), LOGGER)
    assert first == second == {"n": 1}
    assert "created config document thing" in caplog.text


def test_a_failing_factory_leaves_nothing(app_root: Path) -> None:
    """Nothing is written before the factory has succeeded."""

    def broken() -> dict[str, object]:
        raise ConfigInvalidError("bad setting: port")

    with pytest.raises(ConfigInvalidError, match="port"):
        config.load_or_seed_config("thing", broken, LOGGER, paths.CORE)
    assert list(paths.config_dir(paths.CORE).iterdir()) == []


@pytest.mark.parametrize("hard_links", [True, False])
def test_the_first_write_wins(
    app_root: Path, monkeypatch: pytest.MonkeyPatch, hard_links: bool
) -> None:
    """A document created while the factory ran is kept and returned."""
    if not hard_links:
        without_hard_links(monkeypatch)

    def beaten_to_it() -> dict[str, str]:
        config.save_config("thing", {"writer": "other"})
        return {"writer": "us"}

    assert config.load_or_seed_config("thing", beaten_to_it, LOGGER) == {"writer": "other"}
    assert config.config_names() == ["thing"]


def test_creating_without_hard_links(app_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The fallback creates a private document and leaves no temporary file."""
    without_hard_links(monkeypatch)
    assert config.load_or_seed_config("thing", lambda: {"n": 1}, LOGGER) == {"n": 1}
    file = paths.config_dir() / "thing.json"
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert list(paths.config_dir().iterdir()) == [file]


def _seed(number: int, ready: Callable[[], object], results: multiprocessing.Queue) -> None:
    """One of several processes that all find the document missing."""

    def factory() -> dict[str, int]:
        ready()  # wait until every process has found nothing there
        return {"writer": number}

    results.put(config.load_or_seed_config("shared", factory, LOGGER, paths.CORE))


@pytest.mark.parametrize("hard_links", [True, False])
def test_processes_creating_at_once_all_get_the_first_write(
    app_root: Path, monkeypatch: pytest.MonkeyPatch, hard_links: bool
) -> None:
    """Every process returns the same document."""
    if not hard_links:
        without_hard_links(monkeypatch)  # forked processes inherit this
    context = multiprocessing.get_context("fork")
    barrier = context.Barrier(8, timeout=20)
    results = context.Queue()
    workers = [context.Process(target=_seed, args=(n, barrier.wait, results)) for n in range(8)]
    for worker in workers:
        worker.start()
    answers = [results.get(timeout=30) for _ in workers]
    for worker in workers:
        worker.join(timeout=30)
    assert [worker.exitcode for worker in workers] == [0] * 8
    assert answers == [config.load_config("shared", paths.CORE)] * 8


def test_reserved_names() -> None:
    """The sign-in documents are reserved, however they are spelled."""
    assert config.is_reserved("FastAPI_Auth") and config.is_reserved("fastapi_keys")
    assert not config.is_reserved("fastapi")


@pytest.mark.parametrize(
    "key",
    [
        "api_key",
        "API-Key",
        "Authorization",
        "credentials",
        "passfile",
        "tls_passphrase",
        "passwd",
        "Password",
        "private_key",
        "client_secret",
        "refresh_token",
        "pwd",
        "db_pwd",
        "dbPwd",
        "smtp_pass",
        "DB_PASS",
        "userPass",
    ],
)
def test_secrets_are_hidden_by_name(key: str) -> None:
    """A key that says it holds a secret is redacted, at any depth."""
    shown = config.redact_sensitive_values({"outer": [{key: "hunter2"}]})
    assert shown == {"outer": [{key: "<redacted>"}]}


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("postgres://user:hunter2@db:5432/x", "postgres://user:<redacted>@db:5432/x"),
        ("redis://:p@ss?word@host", "redis://:<redacted>@host"),
        ("https://h/p?access_token=abc&page=2", "https://h/p?access_token=<redacted>&page=2"),
        (
            "https://h/p?page=2&sig=abc#code=def",
            "https://h/p?page=2&sig=<redacted>#code=<redacted>",
        ),
        ("https://h/p?token=ab;cd&page=2", "https://h/p?token=<redacted>&page=2"),
        ("https://h/p?a=1;token=abc", "https://h/p?a=1;token=<redacted>"),
        ("https://h/p?token=ab;key=cd&page=2", "https://h/p?token=<redacted>&page=2"),
        ("https://host:8000/path", "https://host:8000/path"),
        # A user name alone in a web address is how a token is written.
        ("https://user@host/path?page=2", "https://<redacted>@host/path?page=2"),
        ("git+https://ghp_abc123@host/r.git", "git+https://<redacted>@host/r.git"),
        ("ssh://git@host/repo", "ssh://git@host/repo"),
        ("postgres://reader:ab/cd+e=@db/x", "postgres://reader:<redacted>@db/x"),
        ("https://host:8000/users/me@example.com", "https://host:8000/users/me@example.com"),
        ("https://[::1]:8000/a@b", "https://[::1]:8000/a@b"),
        ("postgres://reader:#Sup3r@db/x", "postgres://reader:<redacted>@db/x"),
        ("postgres://reader:?Sup3r@db", "postgres://reader:<redacted>@db"),
        ("postgres://reader:2024#Sup3r@db", "postgres://reader:<redacted>@db"),
        ("smtp://joe@example.com:hunter2@host", "smtp://joe@example.com:<redacted>@host"),
        ("https://ghp_abc123:@host/r.git", "https://<redacted>:@host/r.git"),
        ("https://reader@host:8000/path", "https://<redacted>@host:8000/path"),
        ("Bearer eyJhbGciOi.abc-def_ghi", "Bearer <redacted>"),
        ("send: bearer abcdefgh1234 now", "send: bearer <redacted> now"),
        ("the Bearer token", "the Bearer token"),
    ],
)
def test_secrets_in_urls_are_hidden(text: str, shown: str) -> None:
    """A password or sensitive parameter inside a URL is scrubbed."""
    assert config.redact_sensitive_values({"url": text}) == {"url": shown}


@pytest.mark.parametrize("key", ["bypass", "passive_mode", "compass", "passed"])
def test_a_name_that_only_holds_a_short_word_is_shown(key: str) -> None:
    """`pass` and `pwd` count as whole words."""
    assert config.redact_sensitive_values({key: "x"}) == {key: "x"}


def test_a_long_run_of_almost_urls_is_scrubbed_quickly() -> None:
    """Looking for a password in one does not read all the others."""
    text = "://a:" * 20000
    started = time.monotonic()
    assert config.redact_sensitive_values(text) == text
    assert time.monotonic() - started < 2


def test_any_number_of_parameters_is_scrubbed_without_recursing() -> None:
    """A very long run of parameters is handled, and a secret after it is still hidden."""
    shown = config.redact_sensitive_values("?a=" * 5000 + "&token=hunter2")
    assert shown == "?a=" * 5000 + "&token=<redacted>"


def test_secrets_are_hidden_by_type() -> None:
    """A field declared secret is redacted whatever it is called."""

    class Inner(BaseModel):
        pin: SecretStr

    class Model(BaseModel):
        name: str
        blob: SecretBytes
        inner: list[Inner]

    model = Model(name="n", blob=b"hunter2", inner=[Inner(pin="hunter2")])
    assert config.redact_sensitive_values(model) == {
        "name": "n",
        "blob": "<redacted>",
        "inner": [{"pin": "<redacted>"}],
    }
    assert config.redact_sensitive_values({"harmless": SecretStr("x")}) == {
        "harmless": "<redacted>"
    }


def test_redaction_leaves_the_original_and_plain_values() -> None:
    """A copy is made, and ordinary values pass through."""
    original = {"password": "hunter2", "port": 1, "on": True, "none": None, "pair": (1, 2)}
    shown = config.redact_sensitive_values(original)
    assert shown == {"password": "<redacted>", "port": 1, "on": True, "none": None, "pair": [1, 2]}
    assert original["password"] == "hunter2"


def nested(depth: int) -> object:
    """A value inside `depth` lists."""
    value: object = "x"
    for _ in range(depth):
        value = [value]
    return value


def test_a_document_nested_too_deeply_is_refused(app_root: Path) -> None:
    """Deeper than anything that shows or checks a document could follow."""
    config.config_path("deep", paths.CORE).write_text('{"a": ' + "[" * 2000 + "]" * 2000 + "}")
    with pytest.raises(ConfigInvalidError, match="nested too deeply"):
        config.load_config("deep", paths.CORE)
    with pytest.raises(ConfigInvalidError, match="nested too deeply"):
        config.save_config("deep", {"a": nested(config.MAX_DEPTH)}, paths.CORE)
    config.save_config("deep", {"a": nested(config.MAX_DEPTH - 1)}, paths.CORE)
    assert config.load_config("deep", paths.CORE)
