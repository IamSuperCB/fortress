"""The scripts of the skills and the installer, run on made-up repositories."""

import json
import os
import re
import shutil
import subprocess
import textwrap
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".claude" / "scripts"
DOCS = ("docs/ARCHITECTURE.md", "docs/IMPLEMENTATION_PROMPTS.md")
PROJECTS = ("python", "react", "chromium", "workbench")
#: Not in a virgin skeleton, which closing a generation may reset `python/` to.
WEB_APP = ROOT / "python/src/iamsupercb/fastapi"

#: Stands in for the real one, which needs `uv` and `npm`: one version file, at 0.2.0 unless
#: `FAKE_NEW` says otherwise.
FAKE_BUMP = """#!/usr/bin/env bash
if [ "$1" = --files ]; then echo python/pyproject.toml; exit 0; fi
printf 'version = "%s"\\n' "${FAKE_NEW:-0.2.0}" >python/pyproject.toml
echo "${FAKE_NEW:-0.2.0}"
"""


class Repository:
    """A git repository of its own, untouched by the settings of this machine."""

    def __init__(self, root: Path, tools: Path) -> None:
        self.root = root
        self.environment = {
            # Not the caller's `GIT_DIR` and the like, which would aim these at its repository.
            **{name: value for name, value in os.environ.items() if not name.startswith("GIT_")},
            "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            **dict.fromkeys(("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"), "Tester"),
            **dict.fromkeys(("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"), "t@example.invalid"),
        }
        root.mkdir()
        self.git("init", "-q", "-b", "main")

    def run(self, *command: str, **environment: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            cwd=self.root,
            env=self.environment | environment,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )

    def git(self, *arguments: str) -> str:
        done = self.run("git", *arguments)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def commit(self, message: str, **files: str) -> str:
        for name, content in files.items():
            self.write(name, content)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def script(self, name: str, *arguments: str, **environment: str):
        return self.run("bash", f".claude/scripts/{name}", *arguments, **environment)

    def use(self, *names: str) -> None:
        folder = self.root / ".claude" / "scripts"
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copy(SCRIPTS / name, folder / name)


@pytest.fixture
def tools(tmp_path: Path) -> Path:
    """A `uv` that passes the version test, or fails it when `FAKE_UV_EXIT` says so."""
    folder = tmp_path / "tools"
    folder.mkdir()
    (folder / "uv").write_text('#!/bin/sh\nexit "${FAKE_UV_EXIT:-0}"\n')
    (folder / "uv").chmod(0o755)
    return folder


@pytest.fixture
def released(tmp_path: Path, tools: Path) -> Repository:
    """`funday` two commits ahead of `evolution`, backed up, ready to be squashed."""
    repo = Repository(tmp_path / "repo", tools)
    repo.use("release.sh")
    repo.write(".claude/scripts/bump-version.sh", FAKE_BUMP)
    (repo.root / ".claude/scripts/bump-version.sh").chmod(0o755)
    repo.commit("root", **{"python/pyproject.toml": 'version = "0.1.0"\n'})
    repo.git("branch", "evolution")
    repo.git("switch", "-q", "-c", "funday")
    repo.commit("one", **{"python/one.py": "1\n", "python/pyproject.toml": 'version = "0.1.1"\n'})
    repo.commit("two", **{"python/two.py": "2\n", "python/pyproject.toml": 'version = "0.1.2"\n'})
    repo.git("branch", "funday-backup")
    for name in ("message", "tag-message"):
        (tmp_path / name).write_text("release\n")
    return repo


def squash(repo: Repository, **environment: str) -> subprocess.CompletedProcess[str]:
    messages = [str(repo.root.parent / name) for name in ("message", "tag-message")]
    return repo.script(
        "release.sh", "squash", "funday", "evolution", "minor", "0.2.0", *messages, **environment
    )


def reset(repo: Repository) -> subprocess.CompletedProcess[str]:
    return repo.script("release.sh", "reset", "0.2.0", "evolution", "funday")


def state(repo: Repository) -> tuple[str, ...]:
    """Every branch and tag, the branch that is checked out, and what is not committed."""
    return (
        repo.git("for-each-ref", "--format=%(refname) %(objectname)"),
        repo.git("branch", "--show-current"),
        repo.git("status", "--porcelain"),
    )


def test_a_release(released: Repository) -> None:
    """One tagged commit on `evolution`, and `funday` starts again from it."""
    done = squash(released)
    assert done.returncode == 0, done.stderr
    head = released.git("rev-parse", "evolution")
    assert done.stdout.strip() == head
    assert released.git("rev-parse", "v0.2.0^{commit}") == head
    assert released.git("rev-list", "--count", "main..evolution") == "1"
    assert released.git("show", "evolution:python/pyproject.toml") == 'version = "0.2.0"'
    assert released.git("branch", "--show-current") == "funday"
    done = reset(released)
    assert done.returncode == 0, done.stderr
    assert released.git("rev-parse", "funday") == head
    assert released.git("branch", "--show-current") == "funday"
    assert released.git("status", "--porcelain") == ""


@pytest.mark.parametrize("failure", ["switch", "check", "hook"])
def test_a_release_that_fails_changes_nothing(released: Repository, failure: str) -> None:
    """Whether the branch can't be switched to, the versions disagree or a hook says no."""
    environment = {}
    if failure == "switch":
        released.git("worktree", "add", "-q", str(released.root.parent / "other"), "evolution")
    elif failure == "check":
        environment = {"FAKE_UV_EXIT": "1"}
    else:
        released.write(".git/hooks/pre-commit", "#!/bin/sh\nexit 1\n")
        (released.root / ".git/hooks/pre-commit").chmod(0o755)
    before = state(released)
    done = squash(released, **environment)
    assert done.returncode != 0
    assert state(released) == before
    # And the reset that would follow refuses, so no commit is dropped.
    assert reset(released).returncode != 0
    assert state(released) == before


def test_a_reset_needs_a_backup(released: Repository) -> None:
    """A commit that is nowhere else is not dropped."""
    assert squash(released).returncode == 0
    released.commit("after the backup", **{"python/three.py": "3\n"})
    before = state(released)
    done = reset(released)
    assert "funday-backup does not hold all of funday" in done.stderr
    assert state(released) == before


@pytest.fixture
def documented(tmp_path: Path, tools: Path) -> Repository:
    """A repository whose docs were generated from the commit before the one that added them."""
    repo = Repository(tmp_path / "repo", tools)
    repo.use("docs-stale.sh", "bump-version.sh")
    stamp = repo.commit(
        "code",
        **{
            "python/pyproject.toml": 'version = "0.1.0"\ndependencies = ["typer>=0.1.0"]\n',
            "react/package.json": package("0.1.0", tool="0.1.0"),
            "react/app.ts": "one\n",
        },
    )
    repo.git("branch", "evolution")
    text = f"# Doc\n\nGenerated from commit {stamp[:7]} on 2026-01-01.\n"
    repo.commit("docs", **dict.fromkeys(DOCS, text))
    return repo


def package(version: str, **dependencies: str) -> str:
    """A `package.json` as npm writes it."""
    lines = ",\n".join(f'    "{name}": "{wanted}"' for name, wanted in dependencies.items())
    head = f'{{\n  "name": "x",\n  "version": "{version}",\n  "dependencies": {{\n'
    return f"{head}{lines}\n  }}\n}}\n"


def stale(repo: Repository) -> list[str]:
    """The files the script holds against either doc."""
    done = repo.script("docs-stale.sh", "evolution", "HEAD")
    assert done.returncode == (1 if done.stdout else 0), done.stderr
    return sorted({line.split()[-1] for line in done.stdout.splitlines()})


def test_a_new_version_leaves_the_docs_fresh(documented: Repository) -> None:
    """So does a change to the docs, and a dependency that happens to have the old number."""
    assert stale(documented) == []
    documented.commit(
        "bump",
        **{
            "python/pyproject.toml": 'version = "0.1.1"\ndependencies = ["typer>=0.1.0"]\n',
            "react/package.json": package("0.1.1", tool="0.1.0"),
            "docs/notes.md": "more\n",
        },
    )
    assert stale(documented) == []


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("react/app.ts", "two\n"),
        ("react/package.json", package("0.1.1", tool="0.1.0", another="3.0.0")),
        ("react/package.json", package("0.1.1", tool="0.1.1")),
        ("python/pyproject.toml", 'version = "0.1.0"\ndependencies = ["typer>=0.2.0"]\n'),
    ],
    ids=["source", "new-dependency", "upgrade-to-the-new-number", "python-dependency"],
)
def test_other_changes_make_the_docs_stale(documented: Repository, name: str, content: str) -> None:
    """In a version file too."""
    documented.commit("change", **{name: content})
    assert stale(documented) == [name]


def test_a_doc_without_a_stamp_is_stale(documented: Repository) -> None:
    """Unless it has not changed since the last release."""
    documented.commit("unstamp", **{DOCS[0]: "# Doc\n"})
    done = documented.script("docs-stale.sh", "evolution", "HEAD")
    assert done.stdout == f"STALE {DOCS[0]}: no usable 'Generated from commit' line\n"


def test_a_backup_keeps_the_one_before_it(released: Repository) -> None:
    """After a release, the older backup is the only commit-by-commit copy of it."""
    before = released.git("rev-parse", "funday-backup")
    assert squash(released).returncode == 0
    assert reset(released).returncode == 0
    for _ in range(2):
        done = released.script("release.sh", "backup", "evolution", "funday")
        assert done.returncode == 0, done.stderr
    kept = f"funday-backup-{released.git('rev-parse', '--short', before)}"
    assert released.git("rev-parse", kept) == before
    assert released.git("rev-parse", "funday-backup") == released.git("rev-parse", "funday")
    assert released.git("rev-parse", "evolution-backup") == released.git("rev-parse", "evolution")
    # A backup that lost nothing is simply replaced.
    names = released.git("branch", "--format=%(refname:short)").split()
    assert [name for name in names if "-backup-" in name] == [kept]


@pytest.mark.parametrize("skill", ["squash-funday-to-evolution", "squash-evolution-to-main"])
def test_a_release_skill_backs_up_through_the_script(skill: str) -> None:
    """Moving a backup branch by hand would drop the older copy it held."""
    text = (ROOT / ".claude" / "skills" / skill / "SKILL.md").read_text()
    assert "release.sh backup " in text
    assert not re.search(r"git branch -f \S*backup", text)


@pytest.mark.parametrize("skill", ["commit-funday-session", "squash-funday-to-evolution"])
@pytest.mark.parametrize(
    ("changed", "test"),
    [
        ("react/src/contract.json", "tests/api/test_contract.py"),
        ("react/index.html", "tests/api/test_spa.py"),
        (".claude/", "tests/test_release_scripts.py"),
        (".dotfiles/", "tests/test_release_scripts.py"),
        ("LICENSE", "tests/test_licenses.py"),
    ],
)
def test_a_skill_runs_the_test_that_reads_what_changed(skill: str, changed: str, test: str) -> None:
    """Tests of `python/` guard files outside it, which picking checks by folder would miss."""
    # A skeleton has none of the web app's tests, though the skills go on naming them.
    if WEB_APP.is_dir() or not test.startswith("tests/api/"):
        assert (ROOT / "python" / test).is_file()
    text = (ROOT / ".claude" / "skills" / skill / "SKILL.md").read_text()
    items = re.split(r"\n\s*- ", text)
    assert any(f"`{changed}`" in item and f"`{test}`" in item for item in items)


def check_remote(repo: Repository) -> subprocess.CompletedProcess[str]:
    return repo.script("release.sh", "check-remote", "evolution", "funday")


def test_a_force_push_is_pinned_to_what_was_checked(released: Repository) -> None:
    """A lease on the tracking ref alone passes once anything has fetched again."""
    pushed = released.git("rev-parse", "funday~1")
    released.git("update-ref", "refs/remotes/origin/funday", pushed)
    done = check_remote(released)
    assert done.returncode == 0, done.stderr
    assert done.stdout == f"git push --force-with-lease=funday:{pushed} origin funday\n"


def test_a_force_push_that_would_delete_a_commit_is_refused(released: Repository) -> None:
    """One pushed from elsewhere, which no branch here holds."""
    released.git("switch", "-q", "-c", "elsewhere")
    foreign = released.commit("from another machine", **{"python/other.py": "1\n"})
    released.git("switch", "-q", "funday")
    released.git("update-ref", "refs/remotes/origin/funday", foreign)
    released.git("branch", "-q", "-D", "elsewhere")
    before = state(released)
    done = check_remote(released)
    assert done.returncode != 0
    assert "origin/funday has commits" in done.stderr
    assert "from another machine" in done.stderr
    assert "git push" not in done.stdout
    assert state(released) == before


def test_a_force_push_may_drop_what_a_backup_holds(released: Repository) -> None:
    """Not yet force-pushed after the last release: those commits are in an older backup."""
    released.git("update-ref", "refs/remotes/origin/funday", "funday")
    assert squash(released).returncode == 0
    assert reset(released).returncode == 0
    for _ in range(2):
        assert released.script("release.sh", "backup", "funday").returncode == 0
    done = check_remote(released)
    assert done.returncode == 0, done.stderr
    assert "origin funday" in done.stdout


@pytest.mark.parametrize("skill", ["squash-funday-to-evolution", "squash-evolution-to-main"])
def test_a_release_skill_checks_what_it_would_push_over(skill: str) -> None:
    text = (ROOT / ".claude" / "skills" / skill / "SKILL.md").read_text()
    assert "release.sh check-remote " in text
    assert not re.search(r"--force-with-lease origin", text)


def test_a_backup_of_a_missing_branch_changes_nothing(released: Repository) -> None:
    """Not even for the branches named before it."""
    released.commit("more", **{"python/three.py": "3\n"})
    before = state(released)
    done = released.script("release.sh", "backup", "funday", "nosuch")
    assert "there is no branch nosuch" in done.stderr
    assert state(released) == before


#: Put together here, so that the scan has nothing to say about this file.
TOKEN = "ghp_" + "a" * 36


@pytest.fixture
def scanned(tmp_path: Path, tools: Path) -> Repository:
    """A repository with one ordinary file, to stage changes on."""
    repo = Repository(tmp_path / "repo", tools)
    repo.use("scan-secrets.sh")
    repo.commit("root", **{"notes.txt": "hello\n"})
    return repo


def test_a_scan_of_an_ordinary_change_finds_nothing(scanned: Repository) -> None:
    """And says so with its exit code."""
    scanned.write("notes.txt", "hello again\n")
    scanned.git("add", "-A")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert (done.returncode, done.stdout) == (0, "")


@pytest.mark.parametrize("case", ["plain", "coloured", "not-utf-8"])
def test_a_scan_finds_a_token(scanned: Repository, case: str) -> None:
    """Also when git is set to colour its output, or the line is in another encoding."""
    before = b"caf\xe9 " if case == "not-utf-8" else b""
    (scanned.root / "notes.txt").write_bytes(before + TOKEN.encode() + b"\n")
    scanned.git("add", "-A")
    if case == "coloured":
        scanned.git("config", "color.ui", "always")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert done.returncode == 1
    assert "diff line:" in done.stdout


def test_a_scan_lists_a_file_renamed_to_a_key_name(scanned: Repository) -> None:
    """The content is the same, the name is what gives it away."""
    scanned.git("mv", "notes.txt", "server.pem")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert (done.returncode, done.stdout) == (1, "file-name: server.pem\n")


@pytest.mark.parametrize("name", ["cl\u00e9.pem", "SERVER.PEM", "ID_RSA", ".Env"])
def test_a_scan_lists_a_key_file_however_its_name_is_written(
    scanned: Repository, name: str
) -> None:
    """git quotes a name that isn't ASCII, and a suffix may be in capitals."""
    scanned.write(name, "x\n")
    scanned.git("add", "-A")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert (done.returncode, done.stdout) == (1, f"file-name: {name}\n")


def test_a_scan_reads_a_binary_file(scanned: Repository) -> None:
    """git's diff only says that it differs."""
    (scanned.root / "blob.bin").write_bytes(b"\x00\x01\n" + TOKEN.encode() + b"\x00\n")
    scanned.git("add", "-A")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert done.returncode == 1
    assert "diff line:" in done.stdout
    assert done.stderr == ""


def test_the_scripts_tests_ignore_the_callers_git_variables(
    tmp_path: Path, tools: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """git sets `GIT_DIR` for a hook, and they would then commit to the real repository."""
    theirs = Repository(tmp_path / "theirs", tools)
    head = theirs.commit("theirs", **{"a.txt": "1\n"})
    monkeypatch.setenv("GIT_DIR", str(theirs.root / ".git"))
    Repository(tmp_path / "made-up", tools).commit("made up", **{"b.txt": "2\n"})
    assert theirs.git("rev-parse", "HEAD") == head


def test_a_scan_that_cannot_run_does_not_pass(scanned: Repository) -> None:
    """A revision that isn't there is not a clean result."""
    done = scanned.script("scan-secrets.sh", "nosuch", "HEAD")
    assert done.returncode == 2
    assert "did not run" in done.stderr


@pytest.fixture
def resettable(tmp_path: Path, tools: Path) -> Repository:
    """A repository as `hard-reset-git-repo` likes it."""
    repo = Repository(tmp_path / "repo", tools)
    repo.use("reset-check.sh")
    repo.commit("root", **{"notes.txt": "hello\n"})
    return repo


def test_a_reset_check_names_the_tags(resettable: Repository) -> None:
    """They are lost with `.git`, which is for the user to know, not a reason to stop."""
    assert resettable.script("reset-check.sh").stdout == ""
    resettable.git("tag", "v1")
    done = resettable.script("reset-check.sh")
    assert (done.returncode, done.stdout) == (0, "TAG: v1\n")


@pytest.mark.parametrize("held", ["stash", "worktree"])
def test_a_reset_check_stops_on_what_would_be_destroyed(resettable: Repository, held: str) -> None:
    """Stashed work, or another folder checked out from this repository."""
    if held == "stash":
        resettable.write("notes.txt", "not committed\n")
        resettable.git("stash", "-q")
    else:
        other = str(resettable.root.parent / "other")
        resettable.git("worktree", "add", "-q", "--detach", other)
    done = resettable.script("reset-check.sh")
    assert done.returncode == 1
    assert done.stdout.startswith("STOP: ")
    assert held in done.stdout


def test_a_reset_check_outside_a_repository_does_not_pass(
    resettable: Repository, tmp_path: Path
) -> None:
    """When it can't tell, it says so."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    done = subprocess.run(
        ["bash", str(SCRIPTS / "reset-check.sh")],
        cwd=elsewhere,
        env=resettable.environment | {"GIT_CEILING_DIRECTORIES": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2


#: A `uv` that records how it is called, and answers as the real one does after a version bump:
#: the dependencies are there, and the project itself reads as out of date.
FAKE_INSTALLER_UV = """#!/bin/sh
echo "${UV_PYTHON_DOWNLOADS-unset} $*" >>"$UV_LOG"
case "$*" in
  "python find"*) exit 0 ;;
  "sync "*--no-install-project*) exit 0 ;;
  sync*) exit 1 ;;
esac
"""

DEBIAN = re.compile(r"^(ID|ID_LIKE)=.*(ubuntu|debian)", re.MULTILINE)


#: A lockfile's packages: the project itself, one dependency, and one for another system.
LOCKED = {
    "": {"name": "x", "version": "0.1.1"},
    "node_modules/left": {"version": "1.1.0"},
    "node_modules/other-system": {"version": "1.0.0", "optional": True},
}


def installed(repo: Repository, project: str, wanted: dict, there: dict) -> None:
    """The lockfile of a project, and what npm records as installed."""
    for name, packages in (
        ("package-lock.json", wanted),
        ("node_modules/.package-lock.json", there),
    ):
        repo.write(f"{project}/{name}", json.dumps({"lockfileVersion": 3, "packages": packages}))


@pytest.fixture
def installer(tmp_path: Path) -> Repository:
    """The installer on a made-up repository, with stand-ins for `uv`, `node` and `npm`."""
    if not DEBIAN.search(Path("/etc/os-release").read_text()):
        pytest.skip("the installer is for Ubuntu and Debian")
    real = shutil.which("node")
    if not real:
        pytest.skip("the installer reads the lockfiles with node")
    tools = tmp_path / "tools"
    tools.mkdir()
    node = f'#!/bin/sh\n[ "$1" = --version ] && echo v99.0.0 && exit\nexec "{real}" "$@"\n'
    for name, script in (("uv", FAKE_INSTALLER_UV), ("node", node), ("npm", "#!/bin/sh\n")):
        (tools / name).write_text(script)
        (tools / name).chmod(0o755)
    repo = Repository(tmp_path / "repo", tools)
    # A home of its own: the installer looks there for `uv` first.
    repo.environment |= {"HOME": str(tmp_path), "UV_LOG": str(tmp_path / "uv.log")}
    repo.environment.pop("UV_PYTHON_DOWNLOADS", None)
    repo.write(".dotfiles/install-ubuntu.sh", (ROOT / ".dotfiles/install-ubuntu.sh").read_text())
    repo.write("python/pyproject.toml", '[project.scripts]\nsolitude = "solitude.cli:app"\n')
    repo.write("python/.venv/bin/solitude", "#!/bin/sh\n")
    (repo.root / "python/.venv/bin/solitude").chmod(0o755)
    for project in ("react", "chromium", "workbench"):
        installed(repo, project, wanted=LOCKED, there={"node_modules/left": {"version": "1.1.0"}})
    return repo


def check(repo: Repository) -> subprocess.CompletedProcess[str]:
    return repo.run("bash", ".dotfiles/install-ubuntu.sh", "--check")


def test_the_installers_check_passes_after_a_version_bump(installer: Repository) -> None:
    """Nothing has to be installed, so nothing is reported missing."""
    done = check(installer)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "already present: python/ dependencies" in done.stdout


def test_the_installers_check_downloads_nothing(installer: Repository) -> None:
    """`uv` would otherwise fetch a Python on its own when none fits."""
    check(installer)
    calls = Path(installer.environment["UV_LOG"]).read_text().splitlines()
    assert calls
    assert [call for call in calls if not call.startswith("never ")] == []


def test_the_installers_check_wants_the_projects_commands(installer: Repository) -> None:
    """Dependencies alone don't make `solitude` there."""
    (installer.root / "python/.venv/bin/solitude").unlink()
    done = check(installer)
    assert done.returncode == 1
    assert "MISSING:         python/ dependencies" in done.stdout


@pytest.mark.parametrize(
    "there",
    [
        {"node_modules/left": {"version": "1.0.0"}},
        {},
        {"node_modules/left": {"version": "1.1.0"}, "node_modules/gone": {"version": "1.0.0"}},
        None,
    ],
    ids=["older", "absent", "no-longer-wanted", "never-installed"],
)
def test_the_installers_check_reads_the_lockfile(installer: Repository, there: dict | None) -> None:
    """`npm ls` takes any version `package.json` allows, so a lockfile's upgrade passed it."""
    installed(installer, "react", wanted=LOCKED, there=there or {})
    if there is None:
        (installer.root / "react/node_modules/.package-lock.json").unlink()
    done = check(installer)
    assert done.returncode == 1
    assert "MISSING:         react/ dependencies" in done.stdout
    assert "already present: chromium/ dependencies" in done.stdout


def skill_text(skill: str) -> str:
    return (ROOT / ".claude" / "skills" / skill / "SKILL.md").read_text()


def test_a_fresh_clone_gets_its_main(released: Repository) -> None:
    """GitHub's default branch is `evolution`, so a clone has `origin/main` and no `main`."""
    at = released.git("rev-parse", "main")
    released.git("update-ref", "refs/remotes/origin/main", at)
    released.git("branch", "-q", "-D", "main")
    done = released.script("release.sh", "from-origin", "main")
    assert done.returncode == 0, done.stderr
    assert released.git("rev-parse", "main") == at
    assert released.git("branch", "--show-current") == "funday"


def test_a_main_that_is_there_is_left_alone(released: Repository) -> None:
    """Wherever `origin` has it."""
    at = released.git("rev-parse", "main")
    released.git("update-ref", "refs/remotes/origin/main", "funday")
    done = released.script("release.sh", "from-origin", "main")
    assert (done.returncode, done.stdout) == (0, "")
    assert released.git("rev-parse", "main") == at


def test_a_branch_that_is_nowhere_is_not_made(released: Repository) -> None:
    """There is nothing to make it from."""
    before = state(released)
    done = released.script("release.sh", "from-origin", "nosuch")
    assert done.returncode == 1
    assert "there is no branch nosuch, here or on origin" in done.stderr
    assert state(released) == before


@pytest.mark.parametrize("skill", ["squash-funday-to-evolution", "squash-evolution-to-main"])
def test_a_release_skill_makes_a_missing_main(skill: str) -> None:
    """Before it compares anything with it."""
    text = skill_text(skill)
    assert "release.sh from-origin main" in text
    assert text.index("release.sh from-origin main") < text.index("--is-ancestor main ")


@pytest.mark.parametrize("skill", ["squash-funday-to-evolution", "squash-evolution-to-main"])
def test_a_release_skill_lets_the_backups_answer_for_evolution(skill: str) -> None:
    """After a generation is closed, `origin/evolution` holds what `evolution-backup` does.
    Counting it as new work said to bring the closed history back."""
    text = skill_text(skill)
    assert "evolution..origin/evolution" not in text
    assert "release.sh check-remote evolution funday" in text


def test_a_missing_doc_is_stale(documented: Repository) -> None:
    """Said as any other, and the next doc is still looked at."""
    documented.git("rm", "-q", DOCS[0])
    documented.commit("gone", **{"react/app.ts": "two\n"})
    done = documented.script("docs-stale.sh", "evolution", "HEAD")
    assert done.returncode == 1, done.stderr
    first, second = done.stdout.splitlines()
    assert first == f"STALE {DOCS[0]}: no such file at HEAD"
    assert second.startswith(f"STALE {DOCS[1]}: changed since ")


#: Put together here, as `TOKEN` is.
KEYS = {
    "pgp": "-----BEGIN PGP PRIVATE " + "KEY BLOCK-----",
    "aws-session": "key = " + "ASIA" + "Q7" * 8,
    "github-refresh": "ghr_" + "a" * 36,
    "env-file": "ANTHROPIC_API_KEY=" + "sk-ant-api03-" + "a1B2" * 8,
    "in-code": 'client("' + "sk-proj-" + "a1B2" * 8 + '")',
    "unquoted": "export SERVICE_API_KEY=" + "9f8e7d6c5b4a" * 2,
    "yaml": "  client_secret: " + "Zm9vYmFy" * 3,
}


@pytest.mark.parametrize("line", KEYS.values(), ids=KEYS)
def test_a_scan_finds_a_key(scanned: Repository, line: str) -> None:
    scanned.write("notes.txt", line + "\n")
    scanned.git("add", "-A")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert done.returncode == 1
    assert "diff line:" in done.stdout


def test_a_scan_passes_what_only_looks_like_a_key(scanned: Repository) -> None:
    """Names in code, words with a key's beginning inside them, and paths."""
    lines = [
        "token = secrets.token_urlsafe(32)",
        "    password=password,",
        "    token: AuthenticationTokenType",
        "SECRET_FILE=/etc/solitude/secret2",
        "the task-management-system-of-the-whole-department",
        "the asiapacificregionalcenter of it",
    ]
    scanned.write("notes.txt", "\n".join(lines) + "\n")
    scanned.git("add", "-A")
    done = scanned.script("scan-secrets.sh", "--cached")
    assert (done.returncode, done.stdout) == (0, "")


def exclude(repo: Repository, *patterns: str) -> None:
    repo.write(".git/info/exclude", "".join(f"{pattern}\n" for pattern in patterns))


def test_a_reset_check_stops_on_what_only_this_clone_keeps_out(resettable: Repository) -> None:
    """A new `.git` has no exclude file, so its first commit would take these in."""
    exclude(resettable, "*.local", "private/", "!kept.local")
    for name in ("my key.local", "private/notes.txt", "kept.local"):
        resettable.write(name, "x\n")
    done = resettable.script("reset-check.sh")
    assert done.returncode == 1, done.stderr
    lines = done.stdout.splitlines()
    assert [line.split(": ", 2)[2] for line in lines] == ["my key.local", "private/notes.txt"]
    assert all(line.startswith("STOP: ") and ".git/info/exclude" in line for line in lines)


def test_a_reset_check_passes_what_gitignore_keeps_out_too(resettable: Repository) -> None:
    """`.gitignore` is in the tree, and goes on keeping it out. So does a pattern with no file."""
    resettable.commit("ignore", **{".gitignore": "*.local\n"})
    exclude(resettable, "*.local", "nothing/")
    resettable.write("a.local", "x\n")
    done = resettable.script("reset-check.sh")
    assert (done.returncode, done.stdout) == (0, "")


def test_a_reset_check_looks_at_the_whole_tree_from_a_folder_of_it(resettable: Repository) -> None:
    exclude(resettable, "*.local")
    resettable.write("a.local", "x\n")
    resettable.write("sub/b.txt", "x\n")
    done = subprocess.run(
        ["bash", str(SCRIPTS / "reset-check.sh")],
        cwd=resettable.root / "sub",
        env=resettable.environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 1
    assert done.stdout.endswith(": a.local\n")


def test_a_reset_check_names_the_hooks_and_settings(resettable: Repository) -> None:
    """They go with `.git`. The settings `git init` and the remotes bring back are left out."""
    resettable.write(".git/hooks/pre-push", "#!/bin/sh\n")
    resettable.git("remote", "add", "origin", "https://example.invalid/x.git")
    resettable.git("config", "user.email", "me@example.invalid")
    resettable.git("config", "branch.main.remote", "origin")
    done = resettable.script("reset-check.sh")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "HOOK: pre-push\nSETTING: user.email\n"


def block(skill: str, marker: str) -> str:
    """The one block of commands of a skill that holds `marker`, as the skill gives it."""
    fenced = r"^( *)```bash\n(.*?)^\1```$"
    found = re.findall(fenced, skill_text(skill), re.MULTILINE | re.DOTALL)
    [wanted] = [textwrap.dedent(body) for _, body in found if marker in body]
    return wanted


def bring_in(repo: Repository, skill: str) -> None:
    done = repo.run("bash", "-e", "-c", block(skill, "origin/evolution:evolution"))
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.fixture
def merged(released: Repository) -> Repository:
    """Released and pushed, after which a commit made on GitHub lands on `evolution`."""
    assert squash(released).returncode == 0
    assert reset(released).returncode == 0
    origin, web = (str(released.root.parent / name) for name in ("origin.git", "web"))
    released.git("init", "-q", "--bare", origin)
    released.git("remote", "add", "origin", origin)
    released.git("push", "-q", "origin", "main", "evolution", "funday", "--tags")
    released.git("clone", "-q", "-b", "evolution", origin, web)
    Path(web, "web.txt").write_text("edited on GitHub\n")
    released.git("-C", web, "add", "-A")
    released.git("-C", web, "commit", "-q", "-m", "on GitHub")
    released.git("-C", web, "push", "-q", "origin", "evolution")
    return released


@pytest.mark.parametrize("ahead", [False, True], ids=["funday-released", "funday-ahead"])
@pytest.mark.parametrize("skill", ["squash-funday-to-evolution", "squash-evolution-to-main"])
def test_a_commit_made_on_github_is_brought_in_as_a_release_skill_says(
    merged: Repository, skill: str, ahead: bool
) -> None:
    """Until then the release is refused. After it, the next one holds the commit, and its push
    only moves `origin/evolution` forward."""
    if ahead:
        merged.commit("work", **{"python/three.py": "3\n"})
    merged.git("fetch", "-q", "origin")
    assert "on GitHub" in check_remote(merged).stderr
    bring_in(merged, skill)
    assert merged.git("rev-parse", "evolution") == merged.git("rev-parse", "origin/evolution")
    assert merged.git("branch", "--show-current") == "funday"
    assert merged.git("show", "funday:web.txt") == "edited on GitHub"
    assert check_remote(merged).returncode == 0

    merged.commit("docs", **{"docs/notes.md": "regenerated\n"})
    messages = [str(merged.root.parent / name) for name in ("message", "tag-message")]
    arguments = ("squash", "funday", "evolution", "minor", "0.3.0", *messages)
    done = merged.script("release.sh", *arguments, FAKE_NEW="0.3.0")
    assert done.returncode == 0, done.stderr
    assert merged.git("show", "evolution:web.txt") == "edited on GitHub"
    merged.git("merge-base", "--is-ancestor", "origin/evolution", "evolution")


def test_closing_wants_evolution_to_be_a_release(merged: Repository) -> None:
    """A commit from GitHub has no tag, and nothing has checked the docs against it."""
    command = "git tag --points-at evolution --list 'v*'"
    assert f"`{command}`" in skill_text("squash-evolution-to-main")
    assert merged.run("bash", "-c", command).stdout == "v0.2.0\n"
    merged.git("fetch", "-q", "origin")
    bring_in(merged, "squash-evolution-to-main")
    done = merged.run("bash", "-c", command)
    assert (done.returncode, done.stdout) == (0, "")


def test_what_no_release_checked_makes_the_docs_stale(documented: Repository) -> None:
    """A release squashes the stamped commit away. What reaches its branch afterwards counts."""
    text = "# Doc\n\nGenerated from commit 1234567 on 2026-01-01.\n"
    documented.git("switch", "-q", "evolution")
    documented.commit("release", **dict.fromkeys(DOCS, text))
    documented.git("tag", "v0.1.0")
    documented.git("switch", "-q", "-c", "work")
    documented.commit("notes", **{"docs/notes.md": "more\n"})
    assert stale(documented) == []

    documented.git("switch", "-q", "evolution")
    documented.commit("on GitHub", **{"react/app.ts": "two\n"})
    documented.git("switch", "-q", "work")
    documented.git("merge", "-q", "evolution")
    assert stale(documented) == ["react/app.ts"]


def closing(repo: Repository) -> subprocess.CompletedProcess[str]:
    messages = [str(repo.root.parent / name) for name in ("message", "tag-message")]
    arguments = ("squash", "evolution", "main", "minor", "0.3.0", *messages)
    return repo.script("release.sh", *arguments, FAKE_NEW="0.3.0")


def close_reset(repo: Repository) -> subprocess.CompletedProcess[str]:
    return repo.script("release.sh", "reset", "0.3.0", "main", "evolution", "funday")


def test_closing_a_generation(released: Repository) -> None:
    """One commit on `main` for all of it, and the other branches start again from there."""
    assert squash(released).returncode == 0
    assert reset(released).returncode == 0
    old = released.git("rev-parse", "evolution")
    assert released.script("release.sh", "backup", "evolution", "funday").returncode == 0
    done = closing(released)
    assert done.returncode == 0, done.stderr
    head = released.git("rev-parse", "main")
    assert done.stdout.strip() == head
    assert released.git("rev-parse", "v0.3.0^{commit}") == head
    assert released.git("rev-list", "--count", "main~1..main") == "1"
    assert released.git("rev-parse", "evolution") == old
    done = close_reset(released)
    assert done.returncode == 0, done.stderr
    assert released.git("rev-parse", "main", "evolution", "funday").split() == [head] * 3
    assert released.git("branch", "--show-current") == "funday"
    assert released.git("status", "--porcelain") == ""
    assert released.git("rev-parse", "evolution-backup", "funday-backup").split() == [old] * 2


@pytest.mark.parametrize("missing", ["evolution", "funday"])
def test_closing_resets_neither_branch_without_both_backups(
    released: Repository, missing: str
) -> None:
    assert squash(released).returncode == 0
    assert reset(released).returncode == 0
    held = "funday" if missing == "evolution" else "evolution"
    assert released.script("release.sh", "backup", held).returncode == 0
    assert closing(released).returncode == 0
    before = state(released)
    done = close_reset(released)
    assert f"{missing}-backup does not hold all of {missing}" in done.stderr
    assert state(released) == before


def test_a_reset_to_the_skeletons_keeps_the_scripts_tests(tmp_path: Path, tools: Path) -> None:
    """The skeleton has none, and `.claude` and `.dotfiles`, which they test, stay."""
    repo = Repository(tmp_path / "repo", tools)
    kept = "python/tests/test_release_scripts.py"
    repo.commit("skeleton", **{f"{project}/README.md": "virgin\n" for project in PROJECTS})
    repo.git("tag", "skeleton")
    repo.commit("generation", **{kept: "# the tests\n", "python/app.py": "1\n"})
    repo.git("tag", "v0.8.0")
    repo.git("switch", "-q", "-c", "funday")
    commands = block("squash-evolution-to-main", "git rm -r")
    done = repo.run("bash", "-e", "-c", commands, SKELETON="skeleton", NEW="0.8.0")
    assert done.returncode == 0, done.stderr
    assert repo.git("ls-files", "python").split() == ["python/README.md", kept]
    assert (repo.root / kept).read_text() == "# the tests\n"


def versioned(version: str) -> dict[str, str]:
    """Each version file but the Python lockfile, with a `0.1.0` that is not the project's."""

    def written(content: dict) -> str:
        return json.dumps(content, indent=2) + "\n"

    files = {
        "python/pyproject.toml": (
            f'[project]\nname = "iamsupercb"\nversion = "{version}"\n'
            'requires-python = ">=3.12"\ndependencies = []\n\n[tool.other]\nsince = "0.1.0"\n'
        ),
        "chromium/public/manifest.json": written(
            {"manifest_version": 3, "name": "x", "version": version, "minimum": "0.1.0"}
        ),
    }
    for package in ("iamsupercb", "solitude", "multitude"):
        files[f"python/src/{package}/__init__.py"] = f'__version__ = "{version}"\n'
    for project in PROJECTS[1:]:
        head = {"name": project, "version": version}
        wanted = {"dependencies": {"left": "0.1.0"}}
        package = head | wanted
        if project == "workbench":
            views = {"activitybar": [{"id": "x", "title": f"Workbench ({version})"}]}
            package["contributes"] = {"viewsContainers": views}
        files[f"{project}/package.json"] = written(package)
        locked = {"": head | wanted, "node_modules/left": {"version": "0.1.0"}}
        files[f"{project}/package-lock.json"] = written(
            head | {"lockfileVersion": 3, "requires": True, "packages": locked}
        )
    return files


class Versioned:
    """A tree with every version file at 0.1.0, for the real `bump-version.sh`, `uv` and `npm`."""

    def __init__(self, tmp_path: Path) -> None:
        if missing := [name for name in ("uv", "npm") if not shutil.which(name)]:
            pytest.skip(f"not installed: {', '.join(missing)}")
        self.root = tmp_path / "tree"
        # Nothing of this machine's settings, and nothing fetched.
        self.environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith(("GIT_", "UV_", "npm_", "VIRTUAL_ENV"))
        } | {
            "BUMP_ROOT": str(self.root),
            "UV_CACHE_DIR": str(tmp_path / "uv-cache"),
            "UV_NO_CONFIG": "1",
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "npm_config_cache": str(tmp_path / "npm-cache"),
            "npm_config_offline": "true",
            "npm_config_update_notifier": "false",
        }
        for name, content in versioned("0.1.0").items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.run(["uv", "lock"], cwd=self.root / "python")

    def run(self, command: list[str], cwd: Path | None = None) -> str:
        done = subprocess.run(
            command,
            cwd=cwd or self.root,
            env=self.environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout

    def bump(self, *arguments: str) -> str:
        return self.run(["bash", str(SCRIPTS / "bump-version.sh"), *arguments])

    def locked(self) -> list[str]:
        lock = tomllib.loads((self.root / "python/uv.lock").read_text())
        return [package["version"] for package in lock["package"]]

    def contents(self) -> dict[str, str]:
        return {name: (self.root / name).read_text() for name in versioned("0.1.0")}


@pytest.mark.parametrize(
    ("level", "new"), [("patch", "0.1.1"), ("minor", "0.2.0"), ("2.0.0", "2.0.0")]
)
def test_bump_version_writes_every_copy(tmp_path: Path, level: str, new: str) -> None:
    """The project's version and nothing else, in all twelve files."""
    tree = Versioned(tmp_path)
    assert tree.bump(level, "--dry-run") == f"{new}\n"
    assert (tree.contents(), tree.locked()) == (versioned("0.1.0"), ["0.1.0"])
    files = tree.bump("--files").split()
    assert len(files) == 12
    assert sorted(files) == sorted([*versioned(new), "python/uv.lock"])
    assert tree.bump(level) == f"{new}\n"
    assert tree.contents() == versioned(new)
    assert tree.locked() == [new]


def test_bump_version_skips_what_is_not_there(tmp_path: Path) -> None:
    """A tree need not have every package and project."""
    tree = Versioned(tmp_path)
    (tree.root / "python/src/multitude/__init__.py").unlink()
    shutil.rmtree(tree.root / "workbench")
    assert len(tree.bump("--files").split()) == 9
    assert tree.bump("patch") == "0.1.1\n"
    assert not (tree.root / "workbench").exists()
    assert (tree.root / "react/package.json").read_text() == versioned("0.1.1")[
        "react/package.json"
    ]
