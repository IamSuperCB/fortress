#!/usr/bin/env bash
# Write one project version into every place it lives. Used by the release skills
# (commit-funday-session, squash-funday-to-evolution, squash-evolution-to-main), so the list
# of places exists once.
#
#   bump-version.sh <patch|minor|major|x.y.z>             write the new version, print it
#   bump-version.sh <patch|minor|major|x.y.z> --dry-run   print it, write nothing
#   bump-version.sh --files                               print the version files that exist
#
# It writes the files only: it never runs the tests, never stages and never commits.
# A file that does not exist is skipped (a virgin skeleton has no solitude/multitude
# package yet). BUMP_ROOT overrides the repository root (used to test on a copy).
# python/tests/test_versions.py pins this list to the places the test reads.
set -euo pipefail

FILES=(
  python/pyproject.toml
  python/uv.lock
  python/src/iamsupercb/__init__.py
  python/src/solitude/__init__.py
  python/src/multitude/__init__.py
  react/package.json
  react/package-lock.json
  chromium/package.json
  chromium/package-lock.json
  chromium/public/manifest.json
  workbench/package.json
  workbench/package-lock.json
)

usage() {
  echo "usage: bump-version.sh <patch|minor|major|x.y.z> [--dry-run] | --files" >&2
  exit 2
}

target=""
dry_run=false
list_files=false
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry_run=true ;;
    --files) list_files=true ;;
    patch | minor | major) target="$arg" ;;
    *)
      [[ "$arg" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || usage
      target="$arg"
      ;;
  esac
done

cd "${BUMP_ROOT:-$(git rev-parse --show-toplevel)}"

if $list_files; then
  for file in "${FILES[@]}"; do
    [ -f "$file" ] && echo "$file"
  done
  exit 0
fi

[ -n "$target" ] || usage

if [[ "$target" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  level=""
else
  level="$target"
fi

if $dry_run && [ -z "$level" ]; then
  echo "$target"
  exit 0
fi

command -v uv > /dev/null || { echo "bump-version.sh needs uv" >&2; exit 1; }

if $dry_run; then
  (cd python && uv version --bump "$level" --dry-run --short --no-sync)
  exit 0
fi

command -v npm > /dev/null || { echo "bump-version.sh needs npm" >&2; exit 1; }

# python/pyproject.toml and python/uv.lock. uv prints its own summary: keep stdout for NEW.
if [ -n "$level" ]; then
  (cd python && uv version --bump "$level" --no-sync --offline) >&2
else
  (cd python && uv version "$target" --no-sync --offline) >&2
fi
NEW=$(cd python && uv version --short)

for init in python/src/iamsupercb/__init__.py python/src/solitude/__init__.py \
  python/src/multitude/__init__.py; do
  [ -f "$init" ] && sed -i "s/^__version__ = \".*\"$/__version__ = \"$NEW\"/" "$init"
done

# package.json and package-lock.json (this really writes; --allow-same-version for a re-run).
for project in react chromium workbench; do
  [ -f "$project/package.json" ] || continue
  (cd "$project" && npm version "$NEW" --no-git-tag-version --ignore-scripts \
    --allow-same-version) > /dev/null
done

if [ -f chromium/public/manifest.json ]; then
  sed -i "s/^  \"version\": \".*\",$/  \"version\": \"$NEW\",/" chromium/public/manifest.json
fi
if [ -f workbench/package.json ]; then
  sed -i "s/\"title\": \"Workbench ([0-9.]*)\"/\"title\": \"Workbench ($NEW)\"/" \
    workbench/package.json
fi

echo "$NEW"
