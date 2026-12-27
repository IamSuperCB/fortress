#!/usr/bin/env bash
# Say what deleting `.git` would destroy, for hard-reset-git-repo. It changes nothing.
#
#   reset-check.sh
#
# Prints a `STOP:` line for each thing that must be dealt with first and a `TAG:` line for each
# tag that would be lost. Exits 1 when there is a STOP line, 0 when there is none, 2 when it
# can't tell. Branches and remotes are checked by the skill itself.
set -uo pipefail

failed() {
  echo "reset-check.sh: the check did not run: git $1 failed" >&2
  exit 2
}

stashes=$(git stash list) || failed "stash list"
worktrees=$(git worktree list) || failed "worktree list"
tags=$(git tag --list) || failed "tag --list"
status=0

if [ -n "$stashes" ]; then
  echo "STOP: $(printf '%s\n' "$stashes" | wc -l) stash(es), which would be destroyed; see git stash list"
  status=1
fi
others=$(($(printf '%s\n' "$worktrees" | wc -l) - 1))
if [ "$others" -gt 0 ]; then
  echo "STOP: $others other worktree(s), which would stop working; see git worktree list"
  status=1
fi
[ -z "$tags" ] || printf '%s\n' "$tags" | sed 's/^/TAG: /'
exit "$status"
