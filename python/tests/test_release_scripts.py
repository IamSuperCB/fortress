"""The scripts of the skills and the installer, run on made-up repositories."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".claude" / "scripts"
DOCS = ("docs/ARCHITECTURE.md", "docs/IMPLEMENTATION_PROMPTS.md")

#: Stands in for the real one, which needs `uv` and `npm`: one version file, always 0.2.0.
FAKE_BUMP = """#!/usr/bin/env bash
if [ "$1" = --files ]; then echo python/pyproject.toml; exit 0; fi
printf 'version = "0.2.0"\\n' >python/pyproject.toml
echo 0.2.0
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


@pytest.fixture
def installer(tmp_path: Path) -> Repository:
    """The installer on a made-up repository, with stand-ins for `uv`, `node` and `npm`."""
    if not DEBIAN.search(Path("/etc/os-release").read_text()):
        pytest.skip("the installer is for Ubuntu and Debian")
    tools = tmp_path / "tools"
    tools.mkdir()
    node = "#!/bin/sh\necho v99.0.0\n"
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
        (repo.root / project).mkdir()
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
