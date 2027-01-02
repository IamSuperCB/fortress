---
name: hard-reset-git-repo
description: 'Destructively squash the repo''s local git history down to a single clean bootstrap commit by deleting and reinitializing .git. Only works on the `main` branch; it refuses on any other. Use only when the user explicitly asks to hard-reset/wipe git history or invokes this skill directly — never infer this from a normal cleanup or commit request.'
---

# Hard Reset Git Repo

This skill permanently discards local commit history. It is destructive and
not reversible from within the repo (only a remote or backup can recover the
old history). **It only works on the `main` branch.** Every time this skill
runs — including future invocations — follow all steps below in order; do not
skip the confirmation gate just because the skill has been run before.

## 1. Read the current state (read-only)

- `git branch --show-current` — the active branch. **It must be exactly `main`**
  (an empty value means a detached HEAD). If it is anything else, say "This skill
  only runs on the `main` branch; you are on `<branch, or detached HEAD>`." and
  stop right here: no confirmation prompt, no deletion, and don't switch branches.
  This check comes first because the commit in step 4 happens only after `.git`
  has been deleted.
- `git branch -a` — every local and remote-tracking branch.
- `git remote -v` — every remote name and URL.
- `git status` — anything uncommitted.
- `.claude/scripts/reset-check.sh` — what else deleting `.git` would destroy. It prints a `STOP:`
  line for stashes, other worktrees and each file that only `.git/info/exclude` keeps out (the
  bootstrap commit would take it in, and a later push would publish it), and a `TAG:`, `HOOK:` or
  `SETTING:` line for each tag, hook or local git setting; it exits 1 when there is a `STOP:` line
  and 2 when it can't tell.

If `git branch -a` shows more than one branch (local or remote-tracking), or
there's more than one remote, or there are uncommitted changes that aren't
expected to be swept into the new bootstrap commit, or the reset check exits
non-zero: **stop and report this to the user** rather than proceeding. This skill is for the simple case of one
branch, one remote, clean-or-expected working tree. A more tangled repo needs
the user to decide what to do with the extra branches/remotes first. (In a repo
that also has a `funday` or `evolution` branch this rule stops the skill, which is intended:
re-initialising `.git` would discard their local history, leaving only
whatever the remote still has.)

## 2. Explicit confirmation gate

State plainly to the user, in this run:
- The exact branch name and remote(s) captured in step 1.
- That deleting `.git` permanently discards all local commit history, and
  this cannot be undone locally.
- Every tag, hook and local setting the reset check named: they are lost with `.git`, apart from
  any copy a remote has of a tag.
- Whether the remote will be restored afterward (yes, by default — see step
  4) and that this skill never pushes/force-pushes on its own.

Get explicit go-ahead before continuing. Do not treat "run hard-reset-git-repo"
alone as sufficient confirmation if this is a fresh invocation the user hasn't
already approved in this conversation — the point of this gate is to make
sure destructive intent is fresh, not assumed from an earlier turn.

## 3. Execute the reset

- Delete the `.git` folder.
- `git init -b <branch captured in step 1>` — use `-b` explicitly. A bare
  `git init` is not guaranteed to name the branch the same as before (this
  machine's git defaults to `master` without `-b`).
- For each remote captured in step 1: `git remote add <name> <url>` to
  restore the link.
- Do not push or force-push. That is a separate, explicitly-confirmed action
  outside this skill's scope, since it would overwrite the remote's history
  for anyone else using the repo.

## 4. Create the bootstrap commit

Follow the `commit-funday-session` skill's process (diff review, soundness
checks, structured commit message, hooks) with two deviations: the index is
empty right after `git init`, so stage the working tree yourself
(respecting `.gitignore`) instead of stopping on "nothing staged"; and that
skill's `funday`-only branch guard (its step 0 and the re-check in step 6) does
not apply to this one commit, because this skill runs on `main` by design.
The patch-version bump (that skill's step 4) does not apply either: the bootstrap commit
is not a change to the project. Every other rule in that skill still applies — no
`--no-verify`, no skipping the soundness review, never push.

## 5. Report back

Concisely report: the new commit hash, the branch name, which remote(s) were
restored, and an explicit reminder that any remote still holds the old
history untouched until the user decides to push.
