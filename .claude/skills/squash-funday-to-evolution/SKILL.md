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

0. **Guards, all read-only.**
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
   - `main` exists and `git merge-base --is-ancestor main funday` succeeds, and so does
     `git merge-base --is-ancestor $BASE funday`. Otherwise `$BASE` has commits `funday`
     lacks: stop and say so; never resolve that here.
   - `N=$(git rev-list --count $BASE..funday)` is at least 1; otherwise "nothing to
     squash".
   - **Docs freshness rule.** Both docs must describe the tree that is squashed.
     `/reverse-engineer-repo` writes `Generated from commit <hash> on <date>.` under
     each title. Take that commit as the reference (`REF`); when the docs have not changed
     since the last release the stamped commit is gone from `funday` (it was squashed), and
     then `$BASE` is the reference, because the docs were proven fresh when they entered it.
     List what changed since `REF` outside `docs/` and the version files:

     ```bash
     for doc in docs/ARCHITECTURE.md docs/IMPLEMENTATION_PROMPTS.md; do
       STAMP=$(sed -n 's/^Generated from commit \([0-9a-f]\{7,40\}\) on .*$/\1/p' "$doc" | head -1)
       if [ -n "$STAMP" ] && git merge-base --is-ancestor "$STAMP" funday 2>/dev/null; then REF=$STAMP
       elif git diff --quiet "$BASE" funday -- "$doc"; then REF=$BASE
       else echo "STALE $doc: no usable 'Generated from commit' line"; continue; fi
       git diff --name-only "$REF" funday | grep -vxF -f <(.claude/scripts/bump-version.sh --files) |
         grep -v '^docs/' | sed "s|^|STALE $doc: changed since $REF: |"
     done
     ```

     Any `STALE` line means stop: name the doc and the files (or the missing stamp) and say
     "The docs are older than the code. Run `/reverse-engineer-repo` on a clean tree, review
     it, then `/commit-funday-session`, and run this skill again." A change to `.claude/` or
     to a README counts, because they are inputs of the docs. No output means fresh: since
     the reference only `docs/**` and the version files changed.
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
   - If a remote named `origin` exists: `git fetch origin --tags`, then `evolution` (when
     it exists) must not be behind `origin/evolution` (`git rev-list --count
     evolution..origin/evolution` is 0). Otherwise stop: "origin/evolution has commits
     you don't have; update evolution first."
1. **Back up first, and create `evolution` if needed.** Right after the guards pass, this
   is the first change:
   `git branch -f funday-backup funday` — a local copy of `funday` at its current
   tip. If `funday-backup` already existed it is **replaced** (its commits were
   squashed into `evolution` by the previous run): say so and show the old tip's hash.
   Never push it. If `evolution` does not exist, `git branch evolution main` and say so
   ("created `evolution` at `main`; it carries the minor releases from now on"). If any
   later step fails, `funday` is untouched and the backup is just a spare copy.
2. **Verify the tree about to be published** — the whole `$BASE..funday` diff, not
   only the last commit. Use the commit skill's step-3 checks with commands that
   cannot install or change dependencies (never `uv sync`, `npm install`, `npm ci`),
   chosen from `git diff --name-only $BASE funday`:
   - `python/` changed → `cd python && uv run --no-sync pytest -q && uv run --no-sync
     ruff check . && uv run --no-sync ruff format --check . && uv lock --check`
   - `react/` changed → `cd react && npm test && npm run build`
   - `chromium/` changed → `cd chromium && npm test && npm run typecheck && npm run build`
   - `workbench/` changed → `cd workbench && npm test && npm run typecheck && npm run build`
   - docs or config only → say no test applies.
   Also scan the diff for secrets or credentials with
   `.claude/scripts/scan-secrets.sh $BASE funday` (exit 1 = hits; read each one, a hit is a
   flag, not proof), and for debug scaffolding and commented-out code. Any failure: stop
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
4. **Squash into `evolution`, bump, commit, tag.**

   ```bash
   git switch evolution
   git merge --squash funday
   git diff --cached --quiet funday            # staged tree must equal funday's tree
   [ "$(.claude/scripts/bump-version.sh "$LEVEL")" = "$NEW" ]   # writes every copy; same number as step 0
   .claude/scripts/bump-version.sh --files | xargs git add
   (cd python && uv run --no-sync pytest -q --no-cov tests/test_versions.py)
   git commit -F <msgfile>                     # never --no-verify
   git tag -a "v$NEW" -F <tagmsgfile>          # annotated, on the new evolution commit
   ```

   If anything fails before the commit (tree check, a version command, the version
   test, a hook): run `git reset --hard HEAD` (this also undoes the bump, because the
   tree was clean), `git switch funday`, report, and stop; `funday` and
   `funday-backup` are untouched. If the commit succeeded but tagging failed, say so,
   leave the commit, and give the exact `git tag` command; do not undo the commit.
5. **Continue on `funday`.** `git switch funday`, then `git reset --hard evolution`.
   Verify `git rev-parse evolution funday` prints the same hash twice and
   `git status --porcelain` is empty. `funday` now carries the new version too.
6. **Report**, concisely: the new `evolution` commit hash, `OLD -> NEW`, how many commits
   were squashed, the tag `v$NEW` and the commit it points at, whether `evolution` was
   created, that the old history is in the local `funday-backup` branch and how to restore it
   (`git switch funday-backup`, or `git branch -f funday funday-backup` while on
   `evolution`), that `main` was not touched, and that **nothing was pushed**. Print the
   commands to run:

   ```bash
   git push origin evolution                   # fast-forward (first run: git push -u origin evolution)
   git push origin v<NEW>                      # the tag
   git push --force-with-lease origin funday   # funday was rewritten; until then
                                               # origin/funday still has the old commits
   ```

   When the generation is finished, `/squash-evolution-to-main` puts it on `main`.

## Rules

- Never push (not `evolution`, not `main`, not `funday`, not `funday-backup`, not the tag).
- Never touch `main`: no commit, no tag, no reset.
- Never `--no-verify`, never amend, never delete a branch or a tag.
- Create no tag other than the one release tag `v$NEW`, and no branch other than
  `funday-backup` and, on the first run, `evolution`.
- The only forced operations are replacing `funday-backup` in step 1 and the single
  `git reset --hard evolution` of `funday` in step 5 (plus `git reset --hard HEAD` to
  back out a failed step 4). `evolution` is never reset or rewritten here.
- Never resolve merge conflicts here; stop and report.
- Always finish on `funday`.
- Needs `uv` and `npm` installed; stop with a clear message if either is missing.
