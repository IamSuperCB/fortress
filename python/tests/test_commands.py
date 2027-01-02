"""The command line the two apps share."""

import json
import logging
import runpy
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import typer
from pydantic import BaseModel, ConfigDict, SecretStr, model_validator
from typer.testing import CliRunner

from iamsupercb import config, documents, osinfo, paths
from multitude.cli import app as multitude
from solitude.cli import app as solitude


@pytest.fixture(autouse=True)
def restore_level() -> Iterator[None]:
    """Put the library's log level back after a command sets it."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


class Result:
    """What a command did."""

    def __init__(self, app: typer.Typer, *args: str, input: str | None = None, env=None) -> None:
        result = CliRunner().invoke(app, list(args), input=input, env=env)
        if result.exception and not isinstance(result.exception, SystemExit):
            raise result.exception
        self.code, self.out, self.err = result.exit_code, result.stdout, result.stderr


def run(*args: str, **options: object) -> str:
    """Run a solitude command that must succeed, and return what it printed."""
    result = Result(solitude, *args, **options)
    assert result.code == 0, result.err
    return result.out


def refused(*args: str, **options: object) -> str:
    """Run a solitude command that must fail with one line, and return the line."""
    result = Result(solitude, *args, **options)
    assert (result.code, result.out) == (1, ""), result
    assert result.err.count("\n") == 1, result.err
    return result.err


def command_tree(app: typer.Typer) -> dict[str, object]:
    """Every command of an app, with its arguments and options."""

    def walk(command: object) -> object:
        below = getattr(command, "commands", None)
        if below is None:
            return sorted(parameter.name for parameter in command.params)
        return {name: walk(sub) for name, sub in below.items()}

    return walk(typer.main.get_command(app))


def every_command(app: typer.Typer) -> list[list[str]]:
    """The way to every group and command of an app."""

    def walk(command: object, path: list[str]) -> Iterator[list[str]]:
        yield path
        for name, below in getattr(command, "commands", {}).items():
            yield from walk(below, [*path, name])

    return list(walk(typer.main.get_command(app), []))


def test_asking_for_help_makes_no_folder(data_home: Path) -> None:
    """Nothing is made until something is done."""
    for path in every_command(solitude):
        assert Result(solitude, *path, "--help").code == 0, path
    for group in (["profile"], ["notes"], ["core", "config"], ["dicom", "scu"]):
        Result(solitude, *group)  # a group alone shows its help
    assert list(data_home.iterdir()) == []


def test_a_data_folder_that_cannot_be_made_is_one_line(data_home: Path) -> None:
    """Said when it is first needed."""
    data_home.chmod(0o500)
    try:
        said = refused("profile", "list")
    finally:
        data_home.chmod(0o700)
    assert "the data folder of solitude could not be created: Permission denied" in said


@pytest.mark.parametrize(
    ("document", "value"),
    [
        ("notes", {"external": {"private": {"path": "/a"}, "token": {"path": "/b"}}}),
        ("dicom_scp", {"ae_titles": {"SECRET": {"profile": "default"}}}),
    ],
)
def test_the_names_you_chose_are_shown(document: str, value: dict[str, object]) -> None:
    """A location or AE title may be called anything, and only what it holds can be secret."""
    paths.use_app("solitude")
    config.save_config(document, value, paths.CORE)
    assert json.loads(run("core", "config", "show", document)) == value


def test_a_document_of_your_own_still_hides_by_any_name() -> None:
    """There is no telling which of its names you chose."""
    run("core", "config", "set", "mine", "--json", '{"credentials": {"user": "u"}}')
    assert json.loads(run("core", "config", "show", "mine")) == {"credentials": "<redacted>"}


def test_a_document_nested_too_deeply_is_one_line() -> None:
    """Not a traceback."""
    paths.use_app("solitude")
    text = '{"a": ' + "[" * 2000 + "]" * 2000 + "}"
    config.config_path("deep", paths.CORE).write_text(text)
    assert "nested too deeply" in refused("core", "config", "show", "deep")


def test_both_apps_have_the_same_commands() -> None:
    """The trees are identical and hold what has been built."""
    tree = command_tree(solitude)
    assert tree == command_tree(multitude)
    assert set(tree) == {
        "status",
        "paths",
        "overview",
        "serve",
        "fastapi",
        "core",
        "config",
        "profile",
        "notes",
        "dicom",
        "informatics",
        "home",
        "vendors",
    }
    assert set(tree["vendors"]) == {"lutron", "philips", "sectra"}
    assert set(tree["vendors"]["lutron"]) == {"caseta"}
    assert set(tree["vendors"]["lutron"]["caseta"]) == {"settings", "status", "pair", "devices"}
    assert set(tree["vendors"]["philips"]) == {"hue"}
    assert set(tree["vendors"]["philips"]["hue"]) == {"settings", "status", "pair"}
    assert set(tree["vendors"]["sectra"]) == {"settings", "status", "launch", "unseal"}
    assert set(tree["informatics"]) == {"settings", "status", "find", "retrieve"}
    assert set(tree["home"]) == {"show", "set", "scene", "fan", "shade"}
    assert set(tree["notes"]) == {
        "list",
        "show",
        "write",
        "edit",
        "checkout",
        "checkin",
        "delete",
        "visibility",
        "image",
        "export",
        "locations",
    }
    assert set(tree["notes"]["locations"]) == {"list", "add", "remove"}
    assert set(tree["dicom"]) == {"syntaxes", "render", "archive", "scp", "scu"}
    scp = tree["dicom"]["scp"]
    assert set(scp) == {"serve", "enable", "disable", "settings", "ae"}
    assert set(scp["settings"]) == {"set"}
    assert set(scp["ae"]) == {"list", "add", "remove", "callers", "destinations"}
    assert set(scp["ae"]["callers"]) == {"list", "add", "remove"}
    assert set(scp["ae"]["destinations"]) == {"list", "add", "remove"}
    assert set(tree["dicom"]["scu"]) == {"echo", "store", "find", "get", "move"}
    assert set(tree["dicom"]["archive"]) == {"copy", "move"}
    assert set(tree["fastapi"]) == {"settings", "auth"}
    assert set(tree["fastapi"]["auth"]) == {"settings", "keys"}
    assert set(tree["fastapi"]["auth"]["keys"]) == {"generate", "add", "list", "remove"}
    assert set(tree["config"]) == set(tree["core"]["config"]) == {"list", "show", "set"}
    assert set(tree["profile"]) == {"list", "current", "create", "clone", "delete", "reset"}


def test_the_apps_keep_separate_data(data_home: Path) -> None:
    """A document saved by one app is not seen by the other."""
    run("config", "set", "mine", "--json", "{}")
    assert run("config", "list") == "mine\n"
    assert Result(multitude, "config", "list").out == ""
    assert sorted(entry.name for entry in (data_home / "iamsupercb").iterdir()) == [
        "multitude",
        "solitude",
    ]


def test_status() -> None:
    """The system and account are shown."""
    out = run("status")
    system = osinfo.current()
    assert f"system  {system.family}" in out
    assert f"user    {system.username}" in out


def test_status_without_a_distribution(monkeypatch: pytest.MonkeyPatch) -> None:
    """A system that names no distribution shows none."""
    unknown = osinfo.OSInfo(osinfo.OSFamily.OTHER, "1", None, False, "someone")
    monkeypatch.setattr(osinfo, "current", lambda: unknown)
    assert run("status") == "system  other 1\nwsl2    no\nuser    someone\n"


def test_paths_follow_the_profile(data_home: Path) -> None:
    """The core folders and those of the chosen profile."""
    run("profile", "create", "Work")
    out = run("-p", "work", "paths")
    root = data_home / "iamsupercb" / "solitude"
    assert f"config     {root / 'core' / 'config'}" in out
    assert "profile Work" in out
    assert f"ephemeral  {root / 'profiles' / 'Work' / 'ephemeral'}" in out


@pytest.mark.parametrize("command", [("config", "list"), ("paths",)])
def test_a_missing_profile_is_one_line(command: tuple[str, ...]) -> None:
    """The line names the command that lists profiles."""
    assert "see `solitude profile list`" in refused("--profile", "absent", *command)
    assert "not a valid name" in refused("-p", "../up", *command)


def test_a_missing_profile_does_not_stop_every_command() -> None:
    """Core commands don't need it, and `profile` carries on as default to create it."""
    env = {"IAMSUPERCB_PROFILE": "work"}
    run("status", env=env)
    run("core", "config", "list", env=env)
    run("overview", env=env)
    assert run("profile", "current", env=env) == "default\n"
    assert run("profile", "create", "work", env=env) == "created profile work\n"
    assert run("profile", "current", env=env) == "work\n"


def test_set_show_and_list() -> None:
    """A document is stored as given and shown with its secrets hidden."""
    text = json.dumps({"host": "h", "password": "hunter2"})
    assert run("config", "set", "Thing", "--json", text) == ""
    assert run("config", "list") == "thing\n"
    assert json.loads(run("config", "show", "thing")) == {"host": "h", "password": "<redacted>"}
    assert config.load_config("thing")["password"] == "hunter2"


def test_core_documents_are_apart_from_the_profile() -> None:
    """`core config` and `config` see different documents."""
    run("core", "config", "set", "shared", "--json", "{}")
    assert run("core", "config", "list") == "shared\n"
    assert run("config", "list") == ""
    assert json.loads(run("core", "config", "show", "shared")) == {}
    assert "there is no config document shared" in refused("config", "show", "shared")


@pytest.mark.parametrize("name", sorted(config.RESERVED_NAMES))
def test_reserved_core_documents_cannot_be_set(name: str) -> None:
    """The core refuses them however they are spelled; a profile has no such names."""
    assert "can't be set" in refused("core", "config", "set", name.upper(), "--json", "{}")
    assert run("core", "config", "list") == ""
    run("config", "set", name, "--json", "{}")


def test_set_from_a_file(tmp_path: Path) -> None:
    """A file is read, with or without a byte-order mark."""
    file = tmp_path / "document.json"
    file.write_text('{"a": 1}', encoding="utf-8-sig")
    run("config", "set", "thing", "--json-file", str(file))
    assert config.load_config("thing") == {"a": 1}


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ((), "exactly one of"),
        (("--json", "{}", "--json-file", "x"), "exactly one of"),
        (("--json", '{"password": "hunter2",}'), r"not JSON (line 1, column 24)"),
        (("--json", "[" * 100_000), "not JSON"),
        (("--json", '{"n": ' + "9" * 5000 + "}"), "not JSON"),
        (("--json", '["hunter2"]'), "must be a JSON object"),
        (("--json-file", "/no/such/file"), "can't be read: No such file"),
    ],
)
def test_set_refuses_what_it_cannot_use(args: tuple[str, ...], message: str) -> None:
    """One line that never repeats the text given, and nothing is saved."""
    line = refused("config", "set", "thing", *args)
    assert message in line
    assert "hunter2" not in line
    assert run("config", "list") == ""


def test_set_refuses_a_file_that_is_not_text(tmp_path: Path) -> None:
    """Bytes that are not UTF-8 are reported."""
    file = tmp_path / "binary"
    file.write_bytes(b"\xff\xfe\x00")
    assert "not UTF-8" in refused("config", "set", "thing", "--json-file", str(file))


class Sample(BaseModel):
    """A stand-in for a document's model."""

    model_config = ConfigDict(extra="forbid")

    port: int = 1
    pin: SecretStr = SecretStr("")
    first: str = ""
    second: str = ""

    @model_validator(mode="after")
    def both_or_neither(self) -> "Sample":
        """A rule about two fields together."""
        if bool(self.first) != bool(self.second):
            raise ValueError("first and second go together")
        return self


@pytest.fixture
def sample_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Know a core document called `sample`."""
    monkeypatch.setitem(documents.MODELS, (True, "sample"), lambda: Sample)


@pytest.mark.usefixtures("sample_model")
def test_a_known_document_is_checked_before_it_is_saved() -> None:
    """Bad fields are named, their values are not, and nothing is written."""
    text = json.dumps({"port": "hunter2", "hunter": "hunter2"})
    line = refused("core", "config", "set", "Sample", "--json", text)
    assert "config document sample is invalid: hunter, port" in line
    assert "hunter2" not in line
    assert run("core", "config", "list") == ""
    line = refused("core", "config", "set", "sample", "--json", '{"first": "x"}')
    assert "first and second go together" in line


@pytest.mark.usefixtures("sample_model")
def test_a_known_document_is_saved_as_given_and_hidden_by_type() -> None:
    """Only what was given is stored and shown, and a secret field is hidden by its type."""
    run("core", "config", "set", "sample", "--json", '{"pin": "1234"}')
    assert config.load_config("sample", paths.CORE) == {"pin": "1234"}
    assert json.loads(run("core", "config", "show", "sample")) == {"pin": "<redacted>"}


@pytest.mark.usefixtures("sample_model")
def test_a_known_document_that_no_longer_fits_is_not_shown() -> None:
    """Without its model there is no telling what is secret."""
    paths.use_app("solitude")
    config.save_config("sample", {"pin": "1234", "port": "x"}, paths.CORE)
    line = refused("core", "config", "show", "sample")
    assert "is invalid: port" in line
    assert "1234" not in line


@pytest.mark.usefixtures("sample_model")
def test_a_model_belongs_to_one_scope() -> None:
    """A profile document of the same name is free-form."""
    run("config", "set", "sample", "--json", '{"port": "x"}')


def test_profile_commands() -> None:
    """Create, clone and list."""
    run("profile", "create", "work")
    run("-p", "work", "config", "set", "thing", "--json", '{"a": 1}')
    assert run("profile", "clone", "work", "copy") == "created profile copy\n"
    assert run("profile", "list") == "copy\ndefault\nwork\n"
    assert run("-p", "copy", "config", "list") == "thing\n"
    assert "exists already" in refused("profile", "create", "WORK")


@pytest.mark.parametrize(("command", "done"), [("delete", "deleted"), ("reset", "reset")])
def test_delete_and_reset_ask_first(command: str, done: str) -> None:
    """Anything but yes leaves the profile alone, and the question says what goes."""
    run("profile", "create", "work")
    run("-p", "work", "config", "set", "thing", "--json", "{}")
    for answer in ("n\n", "\n", ""):
        result = Result(solitude, "profile", command, "work", input=answer)
        assert result.code == 1
        assert "notes and DICOM archive" in result.out
        assert run("-p", "work", "config", "list") == "thing\n"
    out = run("profile", command, "WORK", input="y\n")
    assert f"{done} profile work" in out


@pytest.mark.parametrize("command", ["delete", "reset"])
def test_delete_and_reset_without_a_question(command: str) -> None:
    """`--yes` does it at once."""
    run("profile", "create", "work")
    assert "?" not in run("profile", command, "work", "--yes")


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("delete", "default"), "default profile can't be deleted"),
        (("reset", "default"), "in use"),
        (("delete", "absent"), "no profile named absent"),
    ],
)
def test_a_refusal_comes_before_the_question(args: tuple[str, ...], message: str) -> None:
    """Nothing is asked about what will not be done."""
    assert message in refused("profile", *args)


@pytest.mark.parametrize("app", ["solitude", "multitude"])
def test_module_form(
    app: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`python -m <app>` runs the same command line."""
    monkeypatch.setattr(sys, "argv", [app, "profile", "list"])
    with pytest.raises(SystemExit) as ended:
        runpy.run_module(app, run_name="__main__")
    assert ended.value.code == 0
    assert capsys.readouterr().out == "default\n"


def test_overview_is_json() -> None:
    """The overview command prints what the function returns."""
    printed = json.loads(run("overview"))
    assert printed["app"] == "solitude"
    assert [profile["name"] for profile in printed["profiles"]] == ["default"]


def test_overview_creates_nothing(data_home: Path) -> None:
    """The Workbench asks it before anything was ever kept."""
    run("overview")
    assert list(data_home.iterdir()) == []


def test_building_the_command_lines_does_nothing(data_home: Path) -> None:
    """Importing the apps creates nothing and loads no model or server library."""
    code = (
        "import sys\n"
        "import solitude.cli, multitude.cli\n"
        "from iamsupercb import overview\n"
        "heavy = {'cryptography', 'fastapi', 'jwt', 'msal', 'pam', 'pydantic', 'uvicorn',\n"
        "         'numpy', 'PIL', 'pydicom', 'pynetdicom', 'pylutron_caseta'}\n"
        "assert not heavy & set(sys.modules), heavy & set(sys.modules)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
    assert list(data_home.iterdir()) == []
    assert list(Path.home().iterdir()) == []
