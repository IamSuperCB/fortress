#!/usr/bin/env bash
# Say what deleting `.git` would destroy, for hard-reset-git-repo. It changes nothing.
#
#   reset-check.sh
#
# Prints a `STOP:` line for each thing that must be dealt with first, then what would be lost
# without harm to the files: a `TAG:` line for each tag, a `HOOK:` line for each hook and a
# `SETTING:` line for each local git setting (the name only; a value may be a secret). Exits 1
# when there is a STOP line, 0 when there is none, 2 when it can't tell. Branches and remotes are
# checked by the skill itself.
set -uo pipefail

failed() {
  echo "reset-check.sh: the check did not run: git $1 failed" >&2
  exit 2
}

stashes=$(git stash list) || failed "stash list"
worktrees=$(git worktree list) || failed "worktree list"
tags=$(git tag --list) || failed "tag --list"
top=$(git rev-parse --show-toplevel) || failed "rev-parse --show-toplevel"
cd "$top" || failed "rev-parse --show-toplevel"
gitdir=$(git rev-parse --git-dir) || failed "rev-parse --git-dir"
settings=$(git config --local --list --name-only) || failed "config --list"
# Untracked files that no `.gitignore` keeps out, and of those the ones `.git/info/exclude` does.
# The new `.git` has no such file, so the first commit would take them in. check-ignore gives
# source, line, pattern and path for each match, and exits 1 when there is none.
excluded=$(
  git ls-files -z --others --exclude-per-directory=.gitignore |
    { git check-ignore -z -v --stdin || [ "$?" -eq 1 ]; } |
    tr '\0' '\n' |
    awk 'NR % 4 == 1 { source = $0 }
         NR % 4 == 3 { pattern = $0 }
         NR % 4 == 0 && source ~ /(^|\/)info\/exclude$/ && pattern !~ /^!/'
) || failed "ls-files or check-ignore"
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
if [ -n "$excluded" ]; then
  printf '%s\n' "$excluded" |
    sed 's/^/STOP: only .git\/info\/exclude keeps this out of the new commit: /'
  status=1
fi
[ -z "$tags" ] || printf '%s\n' "$tags" | sed 's/^/TAG: /'
for hook in "$gitdir"/hooks/*; do
  case "$hook" in *.sample) continue ;; esac
  [ ! -f "$hook" ] || echo "HOOK: ${hook##*/}"
done
# Left out: what `git init` writes, the remotes the skill restores, and branch tracking.
printf '%s\n' "$settings" | grep -vE \
  -e '^core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks)$' \
  -e '^remote\..*\.(url|fetch)$' \
  -e '^branch\.' | sort -u | sed 's/^/SETTING: /'
exit "$status"
