---
name: squash-funday-to-evolution
description: 'Squash-merge the `funday` branch into the `evolution` branch as one commit, bump the minor version (or release the first version of a new generation as X.0.0), tag the commit, then reset `funday` to `evolution` so work continues on `funday`. `main` is never touched: it only receives a generation, through squash-evolution-to-main. Run from `funday` with a clean tree and fresh generated docs. Creates `evolution` at `main` on the first run, first copies funday to a local funday-backup branch; never pushes. Use only when the user explicitly asks to release funday work, squash funday into evolution, or invokes this skill directly (e.g. `/squash-funday-to-evolution release notes`).'
---

# Squash `funday` into `evolution`

Three branches, three roles (`docs/GENERATIONAL_SOFTWARE_ENGINEERING.md`):

| Branch | Role | Gets commits from |
| --- | --- | --- |
| `funday` | the working branch: one commit per piece of work, each bumps the patch | `/commit-funday-session` |
| `evolution` | brownfield development of the current generation: one commit per minor release, tagged `v<x.y.0>` | this skill |
| `main` | one commit per closed generation, tagged | `/squash-evolution-to-main` |

This skill squashes everything on `funday` into one commit on `evolution`, bumps the minor
version (`0.1.0` -> `0.2.0`, patch reset to 0: each commit on `funday` already bumped the patch,
so `0.1.7` -> `0.2.0`) in that same commit, tags it `v<new version>`, and resets `funday` to the new
`evolution` so the next piece of work starts from it. **`main` is not touched, so it never gets
a minor-release commit.**
**Release number rule:** when `funday`'s major is higher than `evolution`'s (a new generation was
started by `/squash-evolution-to-main`), this squash is that generation's first release and the
number is `<major>.0.0` instead (`1.0.7` -> `1.0.0`).
**Run it from the `funday` branch.** It switches to `evolution` itself and always finishes back on
`funday`. It never pushes: it prints the commands for you.

```bash
REPO=$(basename "$(git rev-parse --show-toplevel)")
```

Why `funday` is reset at the end: after a squash, `evolution` has a commit that is not an
ancestor of `funday`. If `funday` kept its old commits, the next squash would replay
them and conflict. Resetting it to `evolution` (the trees are identical, so no files
change) lets you keep using the same branch name. That rewrites `funday`, so the
skill copies it to `funday-backup` first, and `origin/funday` will need a
force-push, which you run. `evolution` itself only ever moves forward.

## Steps

Every guard stops with a one-line reason and changes nothing (until step 1). Run everything
from the repository root.

0. **Guards, all read-only, except that a missing local `main` is made.**
   - `git branch --show-current` must be exactly `funday` (empty = detached HEAD).
     Otherwise say "This skill only runs from the `funday` branch; you are on
     `<branch, or detached HEAD>`." and stop. Don't switch branches for the user.
   - `git status --porcelain` must be empty (no staged, unstaged or untracked
     files). Otherwise list them (names only) and say to commit with
     `/commit-funday-session` first.
   - **The base.** `BASE=evolution` when that branch exists. When it does not (the first
     run), `BASE=main`, and step 1 creates `evolution` at `main`. If `origin/evolution`
     exists but the local branch does not, stop: "Create it first:
     `git branch evolution origin/evolution`."
   - **`main`.** A fresh clone has none, as GitHub's default branch is `evolution`:
     `.claude/scripts/release.sh from-origin main` makes it at `origin/main`, and does nothing
     when it is there. It exits 1 when there is neither: stop and show what it said.
   - `main` exists and `git merge-base --is-ancestor main funday` succeeds, and so does
     `git merge-base --is-ancestor $BASE funday`. Otherwise `$BASE` has commits `funday`
     lacks: stop and say so; never resolve that here.
   - `N=$(git rev-list --count $BASE..funday)` is at least 1; otherwise "nothing to
     squash".
   - **Docs freshness rule.** Both docs must describe the tree that is squashed:

     ```bash
     .claude/scripts/docs-stale.sh "$BASE" funday
     ```

     `/reverse-engineer-repo` writes `Generated from commit <hash> on <date>.` under each
     title, and the script lists what changed since that commit outside `docs/`. In a version
     file only the project's own version may differ: a new dependency or permission counts.
     When the docs have not changed since the last release the stamped commit is gone from
     `funday` (it was squashed), and the last release on `$BASE` (its newest `v*` tag) is the
     reference, because the docs were proven fresh for it. What reached `$BASE` since, from
     GitHub, counts.

     Exit 1 means stop: name the doc and the files (or the missing stamp) and say "The docs
     are older than the code. Run `/reverse-engineer-repo` on a clean tree, review it, then
     `/commit-funday-session`, and run this skill again." A change to `.claude/` or to a
     README counts, because they are inputs of the docs.
   - **Versions agree.** `(cd python && uv run --no-sync pytest -q --no-cov
     tests/test_versions.py)` must pass (it checks `pyproject.toml`, each `__version__`,
     `uv.lock`, the `react/`, `chromium/` and `workbench/` package and lock files,
     `chromium/public/manifest.json` and the workbench's sidebar title, writes nothing
     tracked). If it fails, show which copies differ and stop.
   - **The tag must be free.** Compute the next version without changing anything
     (`--dry-run` only prints; it writes nothing):

     ```bash
     OLD=$(cd python && uv version --short)
     BASE_MAJOR=$(git show "$BASE:python/pyproject.toml" 2>/dev/null | sed -n 's/^version = "\([0-9]*\)\..*"$/\1/p')
     BASE_MAJOR=${BASE_MAJOR:-0}   # a base with no project yet (the very first release) counts as major 0
     if [ "${OLD%%.*}" -gt "$BASE_MAJOR" ]; then LEVEL="${OLD%%.*}.0.0"; else LEVEL=minor; fi
     NEW=$(.claude/scripts/bump-version.sh "$LEVEL" --dry-run)
     ```

     `git rev-parse -q --verify "refs/tags/v$NEW"` must fail, locally and (after the
     fetch below) for tags from `origin`. Otherwise stop and say the tag already exists.
   - If a remote named `origin` exists: `git fetch origin --tags`, then
     `.claude/scripts/release.sh check-remote evolution funday` (it needs the fetch just made;
     on the first run, with no `evolution` yet, name `funday` alone). It exits 1 when
     `origin/evolution` or `origin/funday` holds a commit that neither the branch nor a backup
     of it has: for `evolution` that is work to bring in first (see "A commit made on GitHub"
     below). Stop then, and show what it listed. What a closed generation left on
     `origin/evolution` is in `evolution-backup`, so it does not stop the release: don't bring it
     back into `evolution`. Keep the `git push` lines it prints for step 6; it prints none for a
     branch that `origin` does not have.
1. **Back up first, and create `evolution` if needed.** Right after the guards pass, this
   is the first change:
   `.claude/scripts/release.sh backup funday` — a local copy of `funday` at its current
   tip, named `funday-backup`. If that branch already existed it is **replaced**: pass on the
   old tip the script prints. An older backup holding commits that would otherwise be lost
   (after a release it is their only commit-by-commit copy) is first kept as
   `funday-backup-<commit>`. Never push either. If `evolution` does not exist,
   `git branch evolution main` and say so ("created `evolution` at `main`; it carries the
   minor releases from now on"). If any later step fails, `funday` is untouched and the
   backups are just spare copies.
2. **Verify the tree about to be published** — the whole `$BASE..funday` diff, not
   only the last commit. Use the commit skill's step-3 checks with commands that
   cannot install or change dependencies (never `uv sync`, `npm install`, `npm ci`),
   chosen from `git diff --name-only $BASE funday`:
   - `python/` changed → `cd python && uv run --no-sync pytest -q && uv run --no-sync
     ruff check . && uv run --no-sync ruff format --check . && uv lock --check`
   - `react/` changed → `cd react && npm test && npm run build`
   - `chromium/` changed → `cd chromium && npm test && npm run typecheck && npm run build`
   - `workbench/` changed → `cd workbench && npm test && npm run typecheck && npm run build`
   - tests of `python/` also guard files outside it. When `python/` itself did not change,
     run each test whose files did, with `cd python && uv run --no-sync pytest -q --no-cov
     <tests>`:
     - `react/src/contract.json` → `tests/api/test_contract.py`
     - `react/index.html` → `tests/api/test_spa.py`
     - `.claude/` or `.dotfiles/` → `tests/test_release_scripts.py`
     - `LICENSE`, a copy of it or a `package.json` → `tests/test_licenses.py`
   - none of the above, such as docs only → say no test applies.
   Also scan the diff for secrets or credentials with
   `.claude/scripts/scan-secrets.sh $BASE funday` (exit 1 = hits; read each one, a hit is a
   flag, not proof; exit 2 = the scan did not run, so stop), and for debug scaffolding and commented-out code. Any failure: stop
   and report; `evolution` and `funday` are unchanged (only the spare `funday-backup`, and
   `evolution` if this run created it, exist). A suspected secret is never squashed on a
   re-run alone: wait for an explicit "yes, commit it".
3. **Compose the message** and write it to a temp file (the session scratchpad
   directory if there is one). `NEW` and `OLD` are known from step 0.
   - Title: `$REPO Session - v$NEW (squash of funday, N commits)`. For the first release of a
     new generation (`LEVEL` is `<major>.0.0`) use `$REPO Session - v$NEW (first release of
     generation <major>, squash of funday, N commits)`. If the user passed
     arguments, use `$REPO Session - v$NEW - <args>` instead (trimmed, collapsed to
     one line, never silently truncated; mention it if it is long).
   - Body: a bulleted summary **grouped by concern** (not N copies of the same
     subject), built from `git log --reverse $BASE..funday` bodies and the combined
     diff; carry forward any `Known:` paragraphs; then `Version: $OLD -> $NEW` and
     `Squashed: <first short hash>..<last short hash> (N commits)`; then any commit
     attribution line the session or CLAUDE.md requires.
   - Also write the **tag message** to a second temp file: the first line
     `$REPO v$NEW`, a blank line, then the same bulleted summary and the `Version:` line (not
     the `Squashed:` or attribution lines), so `git show v$NEW` reads as release notes.
4. **Squash into `evolution`, bump, commit, tag.** One command, which stops at its first
   failure (never run the git commands by hand instead):

   ```bash
   .claude/scripts/release.sh squash funday evolution "$LEVEL" "$NEW" <msgfile> <tagmsgfile>
   ```

   It squashes `funday` onto `evolution`, checks the staged tree equals `funday`'s, bumps every
   copy to `$NEW`, runs the version test, commits (never `--no-verify`), tags `v$NEW` with the
   tag message, returns to `funday` and prints the new commit. If it fails before the commit,
   every branch is as it was: report its message and stop. If it says the commit was made but
   not tagged, report the `git tag` command it prints; do not undo the commit.
5. **Continue on `funday`.** Only after step 4 succeeded:

   ```bash
   .claude/scripts/release.sh reset "$NEW" evolution funday
   ```

   It refuses unless `evolution` is the commit tagged `v$NEW` and `funday-backup` holds all of
   `funday`. Verify `git rev-parse evolution funday` prints the same hash twice and
   `git status --porcelain` is empty. `funday` now carries the new version too.
6. **Report**, concisely: the new `evolution` commit hash, `OLD -> NEW`, how many commits
   were squashed, the tag `v$NEW` and the commit it points at, whether `evolution` was
   created, that the old history is in the local `funday-backup` branch and how to restore it
   (`git switch funday-backup`, or `git branch -f funday funday-backup` while on
   `evolution`), any older backup kept in step 1, that `main` was not touched, and that
   **nothing was pushed**. Print the
   commands to run:

   ```bash
   git push origin evolution                   # fast-forward (first run: git push -u origin evolution)
   git push origin v<NEW>                      # the tag
   <check-remote's funday line from step 0>    # funday was rewritten; until then
                                               # origin/funday still has the old commits
   ```

   When step 0 printed a line for `evolution` and `git merge-base --is-ancestor origin/evolution
   evolution` fails, a generation was closed and `evolution` not force-pushed since: print that
   line in place of `git push origin evolution`.

   Print check-remote's lines as they are, `--force-with-lease=<branch>:<commit>` included: the
   push then goes through only while `origin` holds what was checked, even if something fetched
   since. With no `funday` line from step 0, print `git push -u origin funday`.

   When the generation is finished, `/squash-evolution-to-main` puts it on `main`.

## A commit made on GitHub

`evolution` is GitHub's default branch, so a merged pull request or a web edit lands there, and
step 0 then stops. Give the user these commands, to run on `funday` with a clean tree. Do not run
them yourself: the merge can make a commit.

```bash
git fetch origin
git fetch . origin/evolution:evolution   # moves evolution forward only, without leaving funday
git merge evolution                      # into funday
```

No release has checked that commit, so next come `/reverse-engineer-repo`,
`/commit-funday-session` and this skill again. If the second command is refused, `evolution` and
`origin/evolution` have both moved on (for example, a generation was closed and `evolution` not
force-pushed since): stop there and leave it to the user.

## Rules

- Never push (not `evolution`, not `main`, not `funday`, not `funday-backup`, not the tag).
- Never touch `main`: no commit, no tag, no reset.
- Never `--no-verify`, never amend, never delete a branch or a tag.
- Create no tag other than the one release tag `v$NEW`, and no branch other than
  `funday-backup`, an older one kept as `funday-backup-<commit>`, a `main` that was missing
  (at `origin/main`), and, on the first run, `evolution`.
- The only forced operations are replacing `funday-backup` in step 1 and the reset of `funday`
  to `evolution` in step 5 (`release.sh` also backs out a failed step 4 with
  `git reset --hard HEAD`). `evolution` is never reset or rewritten here.
- Never resolve merge conflicts here; stop and report.
- Always finish on `funday`.
- Needs `uv` and `npm` installed; stop with a clear message if either is missing.
