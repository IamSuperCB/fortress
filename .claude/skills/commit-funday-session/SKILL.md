---
name: commit-funday-session
description: 'Review the currently staged git changes and commit them with the title "<repo-name> Session", optionally followed by extra text the user supplies as arguments. Only works on the `funday` branch and refuses on any other. Refuses when the project versions disagree. Every commit also bumps the patch version (0.1.0 -> 0.1.1). Use when the user explicitly asks to commit staged changes as a session commit, or invokes this skill directly (e.g. `/commit-funday-session fix auth bug`).'
---

# Commit "<repo-name> Session"

Review the currently staged changes and commit them. **This skill only works on
the `funday` branch, and only while the project versions agree. Every commit also
bumps the patch version (0.1.0 -> 0.1.1) in every copy and includes the bump** (step 4). `<repo-name>` is the repository's directory name, computed
at run time:

```bash
REPO=$(basename "$(git rev-parse --show-toplevel)")
```

The commit's first line is `$REPO Session`. If the user passed arguments to
this skill, append them after ` - `: `$REPO Session - <args>`. Trim the
arguments and collapse them to a single line; with no arguments, add no
suffix. Keep the first line reasonably short (~72 chars), but never silently
truncate the user's text — if it's long, mention it to the user instead.
Example: in a repo named `myrepo`, `/commit-funday-session fix auth bug`
gives `myrepo Session - fix auth bug`.

## Steps

0. **Guards — before anything else.**
   1. **Branch guard.**

      ```bash
      BRANCH=$(git branch --show-current)
      ```

      If `$BRANCH` is not exactly `funday` (an empty value means a detached HEAD),
      say "This skill only commits on the `funday` branch; you are on `<branch, or
      detached HEAD>`." and stop. Do not stage, stash, commit, or switch or create
      branches, and don't suggest a workaround that changes the branch unless the
      user asks for one.
   2. **Version guard.** The version must be the same in every copy. The copies are
      the files `.claude/scripts/bump-version.sh --files` prints (the Python project,
      its lock file and the three `__version__` values, the `package.json` and lock
      file of `react/`, `chromium/` and `workbench/`, `chromium/public/manifest.json`);
      `python/tests/test_versions.py` reads all of them, and the Workbench's sidebar title
      too. Run everything in this skill from the repository root.

      ```bash
      (cd python && uv run --no-sync pytest -q --no-cov tests/test_versions.py)
      ```

      This is install-free and writes nothing tracked. If it fails, warn "Versions do
      not match" with the per-file versions from the failure message, and stop. Tell
      the user to fix them with `.claude/scripts/bump-version.sh <x.y.z>` (it writes
      every copy), stage the result and run the skill again.
      Do not edit versions to fix a mismatch, and do not stage or commit anything
      yourself (the patch bump in step 4 is the only change this skill makes on its
      own). If `python/tests/test_versions.py` does not exist, say the check is unavailable
      and continue.

      The test reads the working tree, but only the staged changes are committed. So
      a version file must not be partially staged: this must print nothing, otherwise
      warn, name the files and stop.

      ```bash
      VERSION_FILES=$(.claude/scripts/bump-version.sh --files)
      comm -12 <(echo "$VERSION_FILES" | xargs git diff --cached --name-only -- | sort) \
               <(echo "$VERSION_FILES" | xargs git diff --name-only -- | sort)
      ```
1. Run `git status` and `git diff --cached --stat` to see what's staged. If nothing is
   staged, say so, list the modified and untracked paths (names only) so the user can
   stage what they want, and stop — don't stage anything yourself unless explicitly
   told to. (A repo with no commits yet is fine; this is just the initial commit.)
2. Read through the actual staged diff (not just the stat summary) closely enough to
   describe it accurately — don't summarize from filenames alone.
3. Before writing the commit message, verify the staged state is actually sound:
   - Detect the repo's own test, lint, and format-check commands (manifests, Makefile/
     task runner, CI config, pre-commit config, `.claude/CLAUDE.md`, READMEs) and run
     the read-only ones against the changed files, including any configured pre-commit
     hooks. If none exist, say so and continue. **Only run commands that cannot
     install or change dependencies** — never `uv sync`, `npm install` or `npm ci`.
     In this repo, depending on which paths are staged:
     - `python/` → `cd python && uv run --no-sync pytest -q && uv run --no-sync ruff
       check . && uv run --no-sync ruff format --check . && uv lock --check` (pytest also
       fails a test when a server or listener thread dies with an exception)
     - `react/` → `cd react && npm test && npm run build` (the build only writes the
       gitignored `react/dist`)
     - `chromium/` → `cd chromium && npm test && npm run typecheck && npm run build`
       (the build only writes the gitignored `chromium/dist`)
     - `workbench/` → `cd workbench && npm test && npm run typecheck && npm run build`
       (the build only writes the gitignored `workbench/dist`)
     - Tests of `python/` also guard files outside it. When `python/` itself is not staged,
       run each test whose files are, with `cd python && uv run --no-sync pytest -q --no-cov
       <tests>`:
       - `react/src/contract.json` → `tests/api/test_contract.py`
       - `react/index.html` → `tests/api/test_spa.py`
       - `.claude/` or `.dotfiles/` → `tests/test_release_scripts.py`
       - `LICENSE`, a copy of it or a `package.json` → `tests/test_licenses.py`
     - none of the above, such as docs or a README only → no test applies; say so.
   - Look for anything that shouldn't ship silently: disabled auth/security checks,
     commented-out code, debug scaffolding (stray prints, hardcoded test values),
     TODOs that contradict a stated requirement, secrets, broken tests, lint failures.
     For secrets run `.claude/scripts/scan-secrets.sh --cached`: it lists key files
     (`*.pem`, `*.key`, `.env*`) and added lines that look like private keys, cloud or
     GitHub tokens, API keys or a password assignment, and exits 1 when it finds any.
     Exit 2 means the scan did not run: sort that out first, it is not a clean result.
     Read every hit; a hit is a flag, not proof (a test constant such as the fake
     patient name in the DICOM tests is a known one), and you never rewrite or drop it
     yourself.
   - If any `.ipynb` files are staged, check that they are output-free and
     execution-count-free (as `nbstripout` would leave them). Flag any that aren't
     rather than rewriting them silently.
   - If you find something like that, don't just fix it and move on quietly — call it
     out clearly and let the user decide how to proceed before committing, the same way
     you would for any other code review finding. **How the user decides:** running
     this skill again with the same staged tree means *commit as-is*; list what was
     flagged in the commit message under a `Known:` paragraph. The exception is
     anything that looks like a secret or credential (keys, tokens, passwords,
     `.env` files, private-key PEMs): never commit it on a re-run alone — wait for an
     explicit "yes, commit it". If the staged tree changed since you flagged
     something, review it again from scratch.
4. **Bump the patch version.** The copies are the files that
   `.claude/scripts/bump-version.sh --files` prints (twelve in this repo, among them
   `python/uv.lock`, the three `__version__` values, `chromium/public/manifest.json`
   and the Workbench's `package.json`, which also carries the sidebar title).
   - **Was the version set by hand?** Compare the version *number* with `HEAD`'s. Other
     changes in these files, such as a new dependency, do not count.

     ```bash
     OLD=$(cd python && uv version --short)
     git show HEAD:python/pyproject.toml | sed -n 's/^version = "\(.*\)"$/\1/p'   # HEAD's version
     ```

     If the two differ, the user set it (for example a minor or major bump): do not
     bump, say so, and leave the message without a `Version:` line.
   - **Is everything in these files staged?** This must succeed, because the bump
     stages them whole:

     ```bash
     .claude/scripts/bump-version.sh --files | xargs git diff --quiet --
     ```

     If it fails, stop and ask the user to stage or restore those changes. Staged
     changes in these files are fine and are kept.
   - Otherwise, step 0 already proved every copy agrees, so bump them together:

     ```bash
     NEW=$(.claude/scripts/bump-version.sh patch)     # writes every copy, prints the new version
     (cd python && uv run --no-sync pytest -q --no-cov tests/test_versions.py)   # still agree
     .claude/scripts/bump-version.sh --files | xargs git add
     ```

   - This is the one case where the skill stages files itself: only those files,
     and only once the version test has passed. If any command before `git add`
     fails, run `.claude/scripts/bump-version.sh --files | xargs git restore
     --worktree --` and stop without committing. That puts back what is staged, so
     staged work is never lost.
5. Write a commit message:
   - First line: `$REPO Session`, plus ` - <args>` if the user supplied extra text.
   - Blank line, then a bulleted body summarizing what actually changed and why —
     grouped by concern, not by file. Call out anything non-obvious (design decisions,
     tradeoffs, known-temporary exceptions) rather than just restating the diff.
   - If the version was bumped, end the body with `Version: $OLD -> $NEW`.
   - Append any commit attribution line required by the session's instructions or
     CLAUDE.md.
   - Write the message to a temp file (the session scratchpad directory if one is
     provided) and commit with `git commit -F <file>` rather than a long inline `-m`
     string — avoids shell quoting issues with apostrophes/quotes in the message.
     Delete the temp file afterwards.
6. Run the guards again (step 0) immediately before committing, in case the branch or a version
   changed during verification (the bump from step 4 is expected: compare against `$NEW`
   when the version test runs). Commit, then confirm success with
   `git log -1 --format='%H %s'`. **Do not push.**
7. Report back concisely: the commit hash, the new version (`OLD -> NEW`, or that the
   bump was skipped and why) and a short summary of what shipped — not the
   full commit message again verbatim — plus any unstaged or untracked changes left
   behind and any flagged problem that was committed as-is.

Follow this repository's git safety rules throughout (from the system prompt / CLAUDE.md):
only commit what's already staged (plus the version files of the step 4 bump), never use `--no-verify` or otherwise bypass hooks,
never push, never force-push or amend unless explicitly asked, and never switch,
create or delete branches.
