#!/usr/bin/env bash
# List why the generated docs are older than the code. Used by squash-funday-to-evolution.
#
#   docs-stale.sh <base> <tip>     (for example: evolution funday)
#
# Each doc names the commit it was generated from. After that commit only docs/** and the project's
# own version may have changed: a version file that changed in any other way counts. Once a release
# has squashed that commit away, the last release on <base> stands in for it. Prints one
# `STALE ...` line per finding and exits 1 when there is any, 0 when there is none, 2 on bad usage.
# It reads commits, not the working tree, and writes nothing.
set -euo pipefail

[ "$#" -eq 2 ] || { echo "usage: docs-stale.sh <base> <tip>" >&2; exit 2; }
base=$1 tip=$2
cd "$(git rev-parse --show-toplevel)"
git rev-parse -q --verify "$base^{commit}" >/dev/null || { echo "no commit $base" >&2; exit 2; }
git rev-parse -q --verify "$tip^{commit}" >/dev/null || { echo "no commit $tip" >&2; exit 2; }

version_files=$(.claude/scripts/bump-version.sh --files)

version_at() {
  git show "$1:python/pyproject.toml" 2>/dev/null | sed -n 's/^version = "\(.*\)"$/\1/p' | head -1
}

# Whether every changed line of a file is a version line with the old project version replaced.
only_the_version_changed() {
  local ref=$1 file=$2 old new
  old=$(version_at "$ref")
  new=$(version_at "$tip")
  [ -n "$old" ] && [ -n "$new" ] || return 1
  git cat-file -e "$ref:$file" 2>/dev/null && git cat-file -e "$tip:$file" 2>/dev/null || return 1
  awk -v old="$old" -v new="$new" '
    FNR == NR { before[FNR] = $0; lines = FNR; next }
    { seen = FNR }
    $0 != before[FNR] {
      rest = before[FNR]; line = ""
      while ((at = index(rest, old)) > 0) {
        line = line substr(rest, 1, at - 1) new
        rest = substr(rest, at + length(old))
      }
      if (line rest != $0 || $0 !~ /^version = "|^__version__ = "|"version": "|Workbench \(/) other = 1
    }
    END { exit (other || seen != lines) }
  ' <(git show "$ref:$file") <(git show "$tip:$file")
}

# The last release on <base>. No release has checked what reached it since, such as a commit made
# on GitHub.
released=$(git describe --tags --abbrev=0 --match 'v*' "$base" 2>/dev/null) || released=$base

stale=0
for doc in docs/ARCHITECTURE.md docs/IMPLEMENTATION_PROMPTS.md; do
  # Asked first: `git show` would end the script with its own exit code.
  if ! git cat-file -e "$tip:$doc" 2>/dev/null; then
    echo "STALE $doc: no such file at $tip"
    stale=1
    continue
  fi
  stamp=$(git show "$tip:$doc" 2>/dev/null |
    sed -n 's/^Generated from commit \([0-9a-f]\{7,40\}\) on .*$/\1/p' | head -1)
  if [ -n "$stamp" ] && git merge-base --is-ancestor "$stamp" "$tip" 2>/dev/null; then
    ref=$stamp
  # Unchanged since the last release: the stamped commit was squashed, and the doc was fresh then.
  elif git cat-file -e "$base:$doc" 2>/dev/null && git diff --quiet "$base" "$tip" -- "$doc"; then
    ref=$released
  else
    echo "STALE $doc: no usable 'Generated from commit' line"
    stale=1
    continue
  fi
  while IFS= read -r file; do
    case "$file" in docs/*) continue ;; esac
    if grep -qxF -- "$file" <<<"$version_files" && only_the_version_changed "$ref" "$file"; then
      continue
    fi
    echo "STALE $doc: changed since $ref: $file"
    stale=1
  done < <(git diff --name-only --no-renames "$ref" "$tip")
done
exit "$stale"
