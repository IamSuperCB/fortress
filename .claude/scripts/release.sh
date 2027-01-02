#!/usr/bin/env bash
# The steps of a release that must stop at the first failure. Used by squash-funday-to-evolution
# and squash-evolution-to-main; run from `funday` with a clean tree. It never pushes.
#
#   release.sh squash <source> <target> <level> <new> <message-file> <tag-message-file>
#       Squash <source> onto <target> as one commit at version <new> (<level> is what
#       bump-version.sh takes), tag it v<new>, return to funday and print the commit.
#       A failure before the commit leaves every branch as it was.
#   release.sh backup <branch>...
#       Copy each branch to <branch>-backup. An older backup holding commits that would be lost
#       is kept as <branch>-backup-<commit>.
#   release.sh reset <new> <to> <branch>...
#       Reset each branch to <to>. Refused unless <to> is the commit tagged v<new> and every
#       branch is kept in its <branch>-backup. Ends on funday.
#   release.sh check-remote <branch>...
#       Run after a fetch, before a release. Refused when origin/<branch> holds a commit that
#       neither <branch> nor a backup of it has: a force-push would delete it. Prints the push
#       for each, which goes through only while origin still holds what was checked.
#   release.sh from-origin <branch>
#       Make <branch> at origin/<branch> when there is none here, as in a fresh clone, which has
#       only the default branch. A branch that is there is left alone.
set -euo pipefail

die() {
  echo "release.sh: $*" >&2
  exit 1
}

switch_to() {
  git switch -q "$1" || die "could not switch to $1"
  [ "$(git branch --show-current)" = "$1" ] || die "not on $1 after switching to it"
}

guard_start() {
  [ "$(git branch --show-current)" = funday ] || die "run this from funday"
  [ -z "$(git status --porcelain)" ] || die "the working tree is not clean"
}

back_out() {
  git reset -q --hard HEAD
  git switch -q funday
}

squash() {
  [ "$#" -eq 6 ] || die "squash takes <source> <target> <level> <new> <message> <tag-message>"
  local source=$1 target=$2 level=$3 new=$4 message=$5 tag_message=$6
  guard_start
  [ -s "$message" ] && [ -s "$tag_message" ] || die "a message file is missing or empty"
  git rev-parse -q --verify "refs/heads/$source" >/dev/null || die "there is no branch $source"
  git rev-parse -q --verify "refs/heads/$target" >/dev/null || die "there is no branch $target"
  if git rev-parse -q --verify "refs/tags/v$new" >/dev/null; then
    die "the tag v$new exists already"
  fi

  switch_to "$target"
  trap back_out EXIT
  git merge -q --squash "$source" >&2
  git diff --cached --quiet "$source" || die "the staged tree is not $source's"
  [ "$(.claude/scripts/bump-version.sh "$level")" = "$new" ] || die "the version did not become $new"
  .claude/scripts/bump-version.sh --files | xargs git add
  (cd python && uv run --no-sync pytest -q --no-cov tests/test_versions.py) >&2 ||
    die "the versions disagree"
  git commit -q -F "$message"
  trap - EXIT

  if ! git tag -a "v$new" -F "$tag_message"; then
    local made
    made=$(git rev-parse HEAD)
    switch_to funday
    die "committed on $target but not tagged: run git tag -a v$new $made -F $tag_message"
  fi
  switch_to funday
  git rev-parse "$target"
}

backup() {
  [ "$#" -ge 1 ] || die "backup takes <branch>..."
  local branch old kept
  for branch in "$@"; do
    git rev-parse -q --verify "refs/heads/$branch" >/dev/null || die "there is no branch $branch"
  done
  for branch in "$@"; do
    if old=$(git rev-parse -q --verify "refs/heads/$branch-backup"); then
      # After a release the backup is the only commit-by-commit copy of it: keep it.
      if ! git merge-base --is-ancestor "$old" "$branch"; then
        kept="$branch-backup-$(git rev-parse --short "$old")"
        git rev-parse -q --verify "refs/heads/$kept" >/dev/null || git branch "$kept" "$old"
        echo "kept the older $branch-backup as $kept"
      fi
      echo "replacing $branch-backup, which was at $(git rev-parse --short "$old")"
    fi
    git branch -f "$branch-backup" "$branch"
  done
}

reset_to() {
  [ "$#" -ge 3 ] || die "reset takes <new> <to> <branch>..."
  local new=$1 to=$2 branch tagged
  shift 2
  guard_start
  tagged=$(git rev-parse -q --verify "refs/tags/v$new^{commit}") || die "there is no tag v$new"
  [ "$tagged" = "$(git rev-parse -q --verify "$to^{commit}")" ] ||
    die "$to is not the commit tagged v$new, so nothing was reset"
  for branch in "$@"; do
    git merge-base --is-ancestor "$branch" "$branch-backup" 2>/dev/null ||
      die "$branch-backup does not hold all of $branch, so nothing was reset"
  done
  trap 'git switch -q funday' EXIT
  # Each branch is tried first, so that one that can't be switched to stops all of it.
  for branch in "$@"; do switch_to "$branch"; done
  for branch in "$@"; do
    switch_to "$branch"
    git reset -q --hard "$tagged"
  done
}

check_remote() {
  [ "$#" -ge 1 ] || die "check-remote takes <branch>..."
  local branch seen held lost pushes=()
  for branch in "$@"; do
    git rev-parse -q --verify "refs/heads/$branch" >/dev/null || die "there is no branch $branch"
    seen=$(git rev-parse -q --verify "refs/remotes/origin/$branch") || continue
    held=$(git for-each-ref --format='%(refname)' \
      "refs/heads/$branch" "refs/heads/$branch-backup" "refs/heads/$branch-backup-*")
    # shellcheck disable=SC2086  # one word for each name, and a name holds no space
    lost=$(git log --format='  %h %s' "$seen" --not $held)
    [ -z "$lost" ] || die "origin/$branch has commits that neither $branch nor a backup of it holds:
$lost"
    pushes+=("git push --force-with-lease=$branch:$seen origin $branch")
  done
  [ "${#pushes[@]}" -eq 0 ] || printf '%s\n' "${pushes[@]}"
}

from_origin() {
  [ "$#" -eq 1 ] || die "from-origin takes <branch>"
  local branch=$1
  ! git rev-parse -q --verify "refs/heads/$branch" >/dev/null || return 0
  git rev-parse -q --verify "refs/remotes/origin/$branch" >/dev/null ||
    die "there is no branch $branch, here or on origin"
  git branch -q "$branch" "refs/remotes/origin/$branch" || die "could not create $branch"
  echo "created $branch at origin/$branch"
}

cd "$(git rev-parse --show-toplevel)"
case "${1:-}" in
  squash) shift; squash "$@" ;;
  backup) shift; backup "$@" ;;
  reset) shift; reset_to "$@" ;;
  check-remote) shift; check_remote "$@" ;;
  from-origin) shift; from_origin "$@" ;;
  *) die "usage: release.sh squash ... | backup ... | reset ... | check-remote ... | from-origin ..." ;;
esac
