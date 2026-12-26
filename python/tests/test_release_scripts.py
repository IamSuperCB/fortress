"""The release skills' scripts, run on a made-up repository."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude" / "scripts"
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
            **os.environ,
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
