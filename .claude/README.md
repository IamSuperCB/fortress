# .claude

## Executive summary

Claude Code setup for this repo. It holds the project instructions Claude follows (`CLAUDE.md`:
keep notebooks clean, never auto-commit, commit only on request) and the repo's skills: reusable,
user-invoked workflows for planning, committing, releasing, documenting and reviewing the work. Skills run
only when asked (`/<skill-name>`); none of them runs on its own, and none of them pushes.

## Files

| Path | What it is |
| --- | --- |
| `CLAUDE.md` | Instructions Claude reads in every session: keep notebook cells clean (no debug prints, no dead cells; the full checklist runs in the commit skill), never auto-commit, commit only when explicitly asked. |
| `skills/<name>/SKILL.md` | One folder per skill; the file is the skill's front matter (name, when to use it) and its step-by-step instructions. |
| `scripts/bump-version.sh` | The one list of places the project version lives. `bump-version.sh <patch\|minor\|major\|x.y.z> [--dry-run]` writes (or only prints) the next version in every copy; `--files` prints the copies. The release skills call it, and `python/tests/test_versions.py` checks its list against what the test reads. |
| `scripts/docs-stale.sh` | `<base> <tip>`: lists why `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md` are older than the code, and exits 1 when they are. `squash-funday-to-evolution` runs it. |
| `scripts/release.sh` | `squash`, `backup` and `reset`: the branch-changing steps of the two squash skills, which stop at the first failure. A reset is refused unless the release is tagged and the branch is backed up; a backup keeps an older one that would lose commits. `check-remote` refuses a release whose force-push would delete a commit, and prints the push pinned to what it checked. `from-origin` makes a branch a fresh clone lacks. |
| `scripts/reset-check.sh` | What deleting `.git` would destroy beyond commits (stashes, other worktrees, tags, hooks, local settings), and the files only `.git/info/exclude` keeps out, which the new commit would take in. `hard-reset-git-repo` runs it. |
| `scripts/scan-secrets.sh` | `--cached` or `<from> <to>`: lists key files, private-key headers, cloud and GitHub tokens, API keys and password assignments in a diff, binary files included, and exits 2 when it can't run. The commit and squash skills run it and flag every hit. |

## Skills

| Skill | Synopsis |
| --- | --- |
| commit-funday-session | Commits the staged changes as "<repo> Session" (plus optional text). Only on `funday`; refuses when the project versions disagree; runs the tests for the staged `python/`, `react/`, `chromium/` and `workbench/` paths first; bumps the patch version of every copy and includes it in the commit (the only files it stages itself); never pushes. |
| squash-funday-to-evolution | Squash-merges `funday` into `evolution` (created at `main` on the first run) as one commit, bumps the minor version (or releases `X.0.0` when `funday` started a new major), tags it `v<new version>` with the release notes as the tag message, and resets `funday` to `evolution`. Never touches `main`. Needs a clean tree and docs that are not older than the code (see below). Copies `funday` to a local `funday-backup` first, keeping an older backup that would lose commits; never pushes (it prints the commands). |
| squash-evolution-to-main | Closes a generation: squashes `evolution` into `main` as one commit (evolution's major, next minor, tagged), resets `evolution` and `funday` to `main`, starts the next major on `funday` (`1.0.0`, in its own commit), then asks whether to reset `python/`, `react/`, `chromium/` and `workbench/` to the virgin bootstrap skeletons (the commit tagged `skeleton`; with no such tag, or an empty one, it does not offer the reset) with recommended stable dependency versions. Runs all four projects' checks first. `.claude/`, `docs/`, `.dotfiles/` and `docker/` are never touched. Copies both branches to local backups first, keeping an older backup that would lose commits; never pushes. |
| plan-generation | Plans a new generation from the documents in `docs/`: checks them against the repository, breaks the build into steps with the potential issues and proposed changes for each, and waits for your review. Changes nothing before you approve. |
| reverse-engineer-repo | Regenerates `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PROMPTS.md` from the current source, overwriting the live files in place (git history keeps the old versions), and stamps each with `Generated from commit <hash> on <date>.` Does not commit. |
| review-repo | Full-repo quality, security and architecture review that updates `docs/REPO_REVIEW.md`, re-checking earlier findings first. Reports only; never fixes or commits. |
| save-session-memories | Saves what is worth remembering from the conversation (decisions, feedback, risky states) to Claude's memory. |
| hard-reset-git-repo | Destructive: collapses local git history to one bootstrap commit by re-initialising `.git`. Only on `main`, only when explicitly asked, after a confirmation step; stops on stashes, other worktrees and files only `.git/info/exclude` keeps out, and names the tags, hooks and local settings that would be lost. |

## Branches

| Branch | Role | Receives |
| --- | --- | --- |
| `funday` | The working branch. | One commit per piece of work (`/commit-funday-session`), each bumping the patch. |
| `evolution` | Brownfield development of the current generation. | One commit per minor release (`/squash-funday-to-evolution`), tagged `v<x.y.0>`. |
| `main` | The closed generations. | One commit per generation (`/squash-evolution-to-main`), so never a minor release. |

## Typical flow

1. Work on `funday`; stage what you want to keep.
2. `/reverse-engineer-repo` when the docs are stale, then review and stage them.
3. `/commit-funday-session [text]` for each piece of work; each commit bumps the patch version (0.1.0 -> 0.1.1).
4. `/squash-funday-to-evolution` to release: one commit on `evolution`, a minor version bump (the patch resets to 0)
   and a tag. `funday` is reset to `evolution`; `main` is not touched.
5. `/squash-evolution-to-main` when the generation ends: one commit on `main` (evolution's major, next minor), then
   `funday` starts the next major (`1.0.0`) and you choose whether the projects are reset to virgin skeletons
   (`python/tests/test_release_scripts.py` is kept). `/plan-generation` then plans the rebuild. The first release
   of that generation, made with `/squash-funday-to-evolution`, is `v1.0.0` on `evolution`.
6. Push by hand with the commands the skill prints.

A pull request or web edit merged on GitHub lands on `evolution`, its default branch. Both squash skills stop on it
and give the commands that bring it to `funday`, from where it is released like other work.

## Versions and tests

`python/tests/test_release_scripts.py` runs the scripts, and the installer's `--check`, on made-up repositories. It
also holds parts of the skills' text to the scripts, and runs their blocks of commands for a commit made on GitHub
and for a reset to the skeletons. The rest of a skill is instructions a model reads, and has no tests.

The version guard in `commit-funday-session`, `squash-funday-to-evolution` and `squash-evolution-to-main` (and
`python/tests/test_versions.py`, which they all run) covers every copy of the project version: `python/pyproject.toml`,
`__version__` in each Python package, `python/uv.lock`, `react/package.json` and its lockfile, `chromium/package.json`,
its lockfile and `chromium/public/manifest.json`, and `workbench/package.json` (its sidebar title too) and its lockfile.
All of them are written by `scripts/bump-version.sh`: the commit skill bumps the patch on every commit, the first squash
skill bumps the minor (or releases `X.0.0` after a major start), and the second bumps the minor for the closing commit
on `main` and sets the next major. The commit and `squash-funday-to-evolution` run the tests, `ruff check`,
`ruff format --check` and `uv lock --check` for whichever of `python/`, `react/`, `chromium/` and `workbench/` changed;
`squash-evolution-to-main` runs them for all four.

`squash-funday-to-evolution` also checks that the generated docs are not older than the code: each doc carries the
commit it was generated from, and after that commit only `docs/**` and the project's version in the version files may
have changed. Anything else (including `.claude/` and the READMEs, which the docs are written from) means running
`/reverse-engineer-repo` and committing the docs again before the squash. Once a release has squashed that commit
away, what changed since the last release tag counts.
