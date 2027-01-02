---
name: squash-evolution-to-main
description: 'Close the current generation. Squashes `evolution` into `main` as one commit (the closing release: evolution major with the next minor, tagged), resets `evolution` and `funday` to `main`, starts the next major on `funday` (major + 1, minor and patch 0, in its own commit), then asks whether to reset python/, react/, chromium/ and workbench/ to the virgin bootstrap skeletons with recommended stable dependency versions. .claude/, docs/, .dotfiles/ and docker/ are never touched. Run from `funday` once everything is released to evolution with squash-funday-to-evolution; never pushes. Use only when the user explicitly asks to close the generation, end brownfield development, promote evolution to main or start a new major iteration, or invokes this skill directly (e.g. `/squash-evolution-to-main`).'
---

# Close a generation: squash `evolution` into `main`, start the next major

Brownfield development of a generation ends here. `main` receives **one commit per generation**
and no minor releases: everything on `evolution` (the minor releases made by
`/squash-funday-to-evolution`) is squashed into one commit on `main` and tagged **without
changing the major version** (`0.7.0` on `evolution` -> `v0.8.0` on `main`; the tag cannot reuse
`evolution`'s `v0.7.0`, which names another commit). Then the new iteration starts on `funday`:
every version copy goes to the next major with minor and patch 0 (`1.0.0`), and the skill asks
whether to reset all projects to virgin projects. The background is
`docs/GENERATIONAL_SOFTWARE_ENGINEERING.md`: knowledge (the docs) is inherited, source code is
not, and the closed generation stays reachable by its immutable tags.

The first release of the new generation is then made with `/squash-funday-to-evolution`, which
releases `1.0.0` on `evolution` (its release number rule: `funday`'s major is higher than
`evolution`'s). Run everything from the repository root, from the `funday` branch.

```bash
REPO=$(basename "$(git rev-parse --show-toplevel)")
```

Why `evolution` and `funday` are reset at the end: after a squash, `main` has a commit that is
not an ancestor of either. If they kept their old commits, the next squash would replay them and
conflict. Resetting them to `main` (the trees are identical, so no files change) lets you keep
using the same branch names. That rewrites both, so the skill copies them to `evolution-backup`
and `funday-backup` first; the minor releases also stay reachable by their tags, and
`origin/evolution` and `origin/funday` will need a force-push, which you run.

## Steps

Every guard stops with a one-line reason and changes nothing (until step 1).

0. **Guards, all read-only, except that a missing local `main` is made.**
   - `git branch --show-current` must be exactly `funday` (empty = detached HEAD).
     Otherwise say "This skill only runs from the `funday` branch; you are on
     `<branch, or detached HEAD>`." and stop. Don't switch branches for the user.
   - `git status --porcelain` must be empty (no staged, unstaged or untracked files).
     Otherwise list them (names only) and say to commit with `/commit-funday-session`
     first.
   - **`main`.** A fresh clone has none, as GitHub's default branch is `evolution`:
     `.claude/scripts/release.sh from-origin main` makes it at `origin/main`, and does nothing
     when it is there. It exits 1 when there is neither: stop and show what it said.
   - `evolution` and `main` exist and `git merge-base --is-ancestor main evolution`
     succeeds. Otherwise stop and say so (no `evolution` yet: "Nothing to promote: run
     `/squash-funday-to-evolution` first"; `main` has commits `evolution` lacks: never
     resolve that here).
   - **Everything is released.** `git rev-parse funday evolution` must print the same hash
     twice. If `funday` is ahead, say "`funday` has N commits that are not on `evolution`:
     run `/squash-funday-to-evolution` first." and stop.
   - **`evolution` is a release.** `git tag --points-at evolution --list 'v*'` prints its tag.
     When it prints nothing, a commit reached `evolution` outside `/squash-funday-to-evolution`
     (see "A commit made on GitHub" below) and no one has checked the docs against it: stop, and
     say to run `/reverse-engineer-repo`, `/commit-funday-session` and
     `/squash-funday-to-evolution`, then this skill again.
   - `N=$(git rev-list --count main..evolution)` is at least 1; otherwise "nothing to
     promote". `RELEASES=$(git tag --merged evolution --no-merged main --sort=version:refname)`
     lists the minor releases being closed.
   - **Docs.** Both `git show evolution:docs/ARCHITECTURE.md` and
     `git show evolution:docs/IMPLEMENTATION_PROMPTS.md` must carry a `Generated from commit`
     line. `evolution` is a release (above), and `/squash-funday-to-evolution` proved the docs
     fresh for it (its docs freshness rule), so they describe this tree. Otherwise name the doc
     and say to run `/reverse-engineer-repo`, commit, release with `/squash-funday-to-evolution`,
     and run this skill again.
   - **Versions agree.** `(cd python && uv run --no-sync pytest -q --no-cov
     tests/test_versions.py)` must pass. If it fails, show which copies differ and stop.
   - **The tags must be free.** Compute the closing release and the next major without
     changing anything (`--dry-run` only prints):

     ```bash
     OLD=$(cd python && uv version --short)                        # evolution's version
     NEW=$(.claude/scripts/bump-version.sh minor --dry-run)         # the closing release on main
     NEXT="$(( ${NEW%%.*} + 1 )).0.0"                               # the new generation
     ```

     `git rev-parse -q --verify "refs/tags/v$NEW"` and the same for `v$NEXT` must both fail,
     locally and (after the fetch below) for tags from `origin`. Otherwise stop and say
     which tag already exists.
   - If a remote named `origin` exists: `git fetch origin --tags`, then `main` may not be
     behind `origin/main` (`git rev-list --count main..origin/main` is 0). Otherwise stop:
     "origin/main has commits you don't have; update main first." Then
     `.claude/scripts/release.sh check-remote evolution funday` (it needs the fetch just made):
     closing ends in a force-push of both, and it exits 1 when one of their `origin/` branches
     holds a commit that neither the branch nor a backup of it has. Stop then, and show what it
     listed; for `evolution`, see "A commit made on GitHub" below. Otherwise keep the `git push`
     lines it prints for step 9.
1. **Back up first.** Right after the guards pass, this is the first change:
   `.claude/scripts/release.sh backup evolution funday` — local copies `evolution-backup` and
   `funday-backup` at their current tips (the same commit). If either already existed it is
   **replaced**: pass on the old tip the script prints. An older backup holding commits that
   would otherwise be lost (after a release, `funday-backup` is its only commit-by-commit copy)
   is first kept as `<branch>-backup-<commit>`. Never push any of them. If any later step
   fails, `evolution` and `funday` are untouched and the backups are just spare copies.
2. **Verify the generation about to be closed** — all four projects, whatever the diff
   touches, because this commit is the baseline of the generation. Commands that cannot
   install or change dependencies (never `uv sync`, `npm install`, `npm ci`):
   - `cd python && uv run --no-sync pytest -q && uv run --no-sync ruff check . && uv run
     --no-sync ruff format --check . && uv lock --check`
   - `cd react && npm test && npm run build`
   - `cd chromium && npm test && npm run typecheck && npm run build`
   - `cd workbench && npm test && npm run typecheck && npm run build`
   Also scan `.claude/scripts/scan-secrets.sh main evolution` (exit 1 = hits; read each one,
   a hit is a flag, not proof; exit 2 = the scan did not run, so stop) and the diff for debug scaffolding and commented-out code.
   Any failure: stop and report; `main`, `evolution` and `funday` are unchanged (only the spare
   backups exist). A suspected secret is never squashed on a re-run alone: wait for an explicit
   "yes, commit it".
3. **Compose the message** and write it to a temp file (the session scratchpad directory if
   there is one).
   - Title: `$REPO Session - v$NEW (closes generation <major of OLD>, squash of evolution, N
     commits)`. If the user passed arguments, use `$REPO Session - v$NEW - <args>` instead
     (trimmed, collapsed to one line, never silently truncated; mention it if it is long).
   - Body: a bulleted summary **grouped by concern**, built from `git log --reverse
     main..evolution` bodies (each is a release) and the combined diff; carry forward any
     `Known:` paragraphs; `Releases: <$RELEASES, first to last>`; then `Version: $OLD -> $NEW`
     and `Squashed: <first short hash>..<last short hash> (N commits)`; then any commit
     attribution line the session or CLAUDE.md requires.
   - Also write the **tag message** to a second temp file: the first line `$REPO v$NEW`, a
     blank line, then the summary, the `Releases:` and the `Version:` lines (not `Squashed:`
     or attribution), so `git show v$NEW` reads as release notes.
4. **Squash into `main`, bump, commit, tag.** One command, which stops at its first failure
   (never run the git commands by hand instead):

   ```bash
   .claude/scripts/release.sh squash evolution main minor "$NEW" <msgfile> <tagmsgfile>
   ```

   It squashes `evolution` onto `main`, checks the staged tree equals `evolution`'s, bumps every
   copy to `$NEW`, runs the version test, commits (never `--no-verify`), tags `v$NEW` with the
   tag message, returns to `funday` and prints the new commit. If it fails before the commit,
   every branch is as it was: report its message and stop. If it says the commit was made but
   not tagged, report the `git tag` command it prints; do not undo the commit.
5. **Reset `evolution` and `funday` to `main`.** Only after step 4 succeeded:

   ```bash
   .claude/scripts/release.sh reset "$NEW" main evolution funday
   ```

   It refuses unless `main` is the commit tagged `v$NEW` and both backups hold their branches,
   and it ends on `funday`. Verify `git rev-parse main evolution funday` prints the same hash
   three times and `git status --porcelain` is empty.
6. **Start the new iteration on `funday`** (it now equals `main`; `evolution` stays at `main`
   and is not touched again).

   ```bash
   # Chained, so that a failure stops it. `bump-version.sh` writes every copy.
   [ "$(git branch --show-current)" = funday ] &&
     [ "$(.claude/scripts/bump-version.sh "$NEXT")" = "$NEXT" ] &&
     (cd python && uv run --no-sync pytest -q --no-cov tests/test_versions.py) &&
     .claude/scripts/bump-version.sh --files | xargs git add &&
     git commit -F <msgfile>                                      # never --no-verify
   ```

   Message (temp file in the scratchpad): first line
   `$REPO Session - start of generation <NEXT major> (v$NEXT)`; body: generation `<major>` was
   closed at `v$NEW` (tag, `main` commit `<short hash>`), this commit only sets the version in
   every copy to `$NEXT`, the new generation's first release will be `v$NEXT` on `evolution`
   (`/squash-funday-to-evolution`), `evolution-backup` and `funday-backup` hold the old history;
   then `Version: $NEW -> $NEXT` and any attribution line the session or CLAUDE.md requires.
   If anything fails before the commit: `.claude/scripts/bump-version.sh --files | xargs git
   restore --staged --worktree --` and stop; `funday` stays equal to `main` and nothing is
   lost. The next `/commit-funday-session` bumps the patch (`1.0.1`) as usual.
7. **Prepare the virgin-projects question (read-only).** A virgin project is the bootstrap
   skeleton of the repository: the project as it is in the commit tagged `skeleton`.

   ```bash
   SKELETON=$(git rev-parse -q --verify 'refs/tags/skeleton^{commit}') || echo "no skeleton tag"
   if [ -n "$SKELETON" ]; then
     for p in python react chromium workbench; do
       echo "$p: skeleton $(git ls-tree -r --name-only "$SKELETON" -- "$p" | wc -l) files, now $(git ls-files "$p" | wc -l)"
     done
   fi
   ```

   There is no usable skeleton, so say why and offer only answer 3 below, when any of these holds:
   there is no `skeleton` tag (for example after `hard-reset-git-repo`); any project has **0 files**
   in it (restoring would fail after the project had been removed); or no project has fewer files in
   it than now.

   Then look up recommended **stable** versions (never pre-releases) for the direct dependencies
   of the skeleton manifests, which you read from the tagged commit with
   `git show "$SKELETON:<project>/package.json"` and `git show "$SKELETON:python/pyproject.toml"`:
   - npm projects: `npm view <package> dist-tags.latest` for each name in `dependencies` and
     `devDependencies` (skip a result containing `-`). `@types/node` is the exception: it must
     match the Node.js you run (`node --version`), so recommend the newest release within the
     skeleton's own major (`npm view @types/node@<major> version`) and show the latest major
     only as information.
   - Python: extract `python/` from the tagged commit into a scratch directory with `git archive`
     and run `uv tree --outdated --depth 1` there, which reads the lock and asks the index for the
     latest release of each direct dependency (`(latest: ...)` appears only when the locked one is
     older; otherwise the locked version is the latest); nothing is installed and no `.venv` is
     made. Raise each `>=` range to that version.
   Only package names go to a registry: nothing about the user, the repository or its path. If a
   registry cannot be reached, say so, show the skeleton's own versions and offer only answers 2
   and 3.

   Show one table per project: package, skeleton range, latest stable, and a `major jump` flag
   when the major differs (the first build may then need code changes), plus the skeleton's file
   counts against today's, and what stays: `.claude/`, `docs/`, `.dotfiles/`, `docker/`, `media/`
   and the root files.
8. **Ask.** One question, three answers; wait for the answer (a re-run of the skill is not one).
   Use AskUserQuestion when available, otherwise end your message with the question in a paragraph
   of its own that names each action and its target in plain words.
   1. **Reset python, react, chromium and workbench to virgin skeletons with the recommended
      versions.**
   2. **Reset them to virgin skeletons, keeping the skeleton's own dependency versions.**
   3. **Do not reset.** The new iteration continues from the current code at `$NEXT`.

   For answer 3, go to step 9.

   For answers 1 and 2 (this happens on `funday` only; `evolution` keeps the old code at `main`
   until the first release of the new generation replaces it):

   ```bash
   # Tracked files only: ignored folders such as .venv and node_modules stay.
   [ "$(git branch --show-current)" = funday ] &&
     git rm -r -q -- python react chromium workbench &&
     git restore --source="$SKELETON" --staged --worktree -- python react chromium workbench &&
     # The only test of .claude/scripts and .dotfiles, which stay. The skeleton has none.
     git restore --source="v$NEW" --staged --worktree -- python/tests/test_release_scripts.py
   ```

   - **Answer 1 only:** in each skeleton manifest replace the dependency ranges with the
     recommended versions, keeping each file's own style (`^x.y.z` for npm, `>=x.y.z` for
     `pyproject.toml`), then regenerate **only the lock files**: `(cd python && uv lock)` and
     `(cd <project> && npm install --package-lock-only --ignore-scripts)` for `react`,
     `chromium` and `workbench`. Nothing is installed into `node_modules` or `.venv`.
   - `.claude/scripts/bump-version.sh "$NEXT"` again (the skeleton says `0.0.0`; files a skeleton
     does not have are skipped), then the skeleton's own version test and the scripts' test
     `(cd python && uv run --no-sync pytest -q --no-cov tests/test_versions.py
     tests/test_release_scripts.py)`. If they cannot run here, say so; do not install anything to
     make them run.
   - `git add -A -- python react chromium workbench` (only these four folders; ignored files are
     not added).
   - **Untouched check, before committing:** `git diff --name-only "v$NEW" -- .claude docs
     .dotfiles docker` and `git diff --cached --name-only "v$NEW" -- .claude docs .dotfiles
     docker` must both print nothing. If they print anything, run `git restore --staged
     --worktree -- python react chromium workbench`, report and stop.
   - Commit with `$REPO Session - virgin projects (v$NEXT)`. Body: the four projects restored
     from the `skeleton` tag (`<short hash>`) with the file counts (skeleton against before), that
     `python/tests/test_release_scripts.py` is kept from `v$NEW`, the version
     table (old range, new range, `major jump` flags; or "the skeleton's own versions"), that
     `.claude/`, `docs/`, `.dotfiles/` and `docker/` are exactly as committed at `v$NEW`, that the
     previous generation stays reachable by tag `v$NEW`, `main`, the minor-release tags and the
     backups, and a `Known:` paragraph: nothing was installed, so the skeletons' tests and
     builds were not run. Then any attribution line required.
   - After the commit: `git status --porcelain` is empty, the version test passed at `$NEXT`, and
     `git diff --name-only "v$NEW" HEAD -- .claude docs .dotfiles docker` prints nothing.
9. **Report**, concisely: the closing `main` commit and tag `v$NEW` (`OLD -> NEW`, N commits and
   the releases squashed), the start-of-generation commit and `$NEXT`, whether the virgin reset
   happened (which answer, which versions changed, the major jumps), where the old history is
   (`evolution-backup`, `funday-backup`, any older backup kept in step 1, the minor-release
   tags, `main`), and that **nothing was
   pushed**. Print the commands to run:

   ```bash
   git push origin main                                  # fast-forward
   git push origin v<NEW>                                # the tag
   <the evolution line check-remote printed in step 0>   # evolution was reset to main
   <the funday line check-remote printed in step 0>      # funday was rewritten and starts generation <next>
   ```

   Print those two lines as they are, `--force-with-lease=<branch>:<commit>` included: each push
   then goes through only while origin holds what was checked, even if something fetched since.
   For a branch with no line from step 0, print `git push -u origin <branch>`.

   Say what the skill did not run, because it never installs: `uv sync` and `npm ci`, then each
   project's checks. If the projects were reset, the next step is `/plan-generation`, which plans
   the rebuild from `docs/` (`docs/IMPLEMENTATION_PROMPTS.md` is the closed generation's build
   guide). At the end of the build: `/reverse-engineer-repo` and `/commit-funday-session`, so the
   docs describe the new tree, then `/squash-funday-to-evolution` for `v$NEXT`.

## A commit made on GitHub

`evolution` is GitHub's default branch, so a merged pull request or a web edit lands there, and
step 0 then stops. Give the user these commands, to run on `funday` with a clean tree. Do not run
them yourself: the merge can make a commit.

```bash
git fetch origin
git fetch . origin/evolution:evolution   # moves evolution forward only, without leaving funday
git merge evolution                      # into funday
```

It is then released like other work: `/reverse-engineer-repo`, `/commit-funday-session`,
`/squash-funday-to-evolution`, and this skill again. If the second command is refused,
`evolution` and `origin/evolution` have both moved on: stop there and leave it to the user.

## Rules

- Never push (not `main`, not `evolution`, not `funday`, not the backups, not a tag).
- Never `--no-verify`, never amend, never delete a branch or a tag; create no tag except `v$NEW`
  (the new generation's first tag is made later by `/squash-funday-to-evolution`).
- The only forced operations are replacing the two backups in step 1 and the resets of
  `evolution` and `funday` to `main` in step 5 (`release.sh` also backs out a failed step 4 with
  `git reset --hard HEAD`).
- The only deletion is the tracked files of `python/`, `react/`, `chromium/` and `workbench/` in
  step 8, after an explicit answer 1 or 2. The skill never names `.claude/`, `docs/`,
  `.dotfiles/`, `docker/`, `media/` or the root files in a command that changes them.
- Never install or sync dependencies; regenerate lock files only with `uv lock` and
  `npm install --package-lock-only --ignore-scripts`, and only for answer 1.
- Send registries package names only. Never put the user's name, email, project or paths in a query.
- Never resolve merge conflicts here; stop and report.
- Always finish on `funday`.
- Needs `uv` and `npm` installed; stop with a clear message if either is missing.
