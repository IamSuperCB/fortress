#!/usr/bin/env bash
# Prepare an Ubuntu or Debian machine for this repo: git, curl, uv, Python and Node, then each
# project's dependencies. It checks first and installs only what is missing.
#
#   .dotfiles/install-ubuntu.sh               install what is missing
#   .dotfiles/install-ubuntu.sh --check       change nothing; exit 1 if anything is missing
#   .dotfiles/install-ubuntu.sh --no-project  tools only, no project dependencies
set -euo pipefail

readonly PYTHON_MIN="3.12"
readonly NODE_MIN="22.18"
readonly NODE_SETUP="https://deb.nodesource.com/setup_24.x"
readonly UV_SETUP="https://astral.sh/uv/install.sh"
readonly NODE_PROJECTS=(react chromium workbench)

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
check_only=0
with_projects=1
missing=0

usage() { sed -n '2,7s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; }

for arg in "$@"; do
  case "$arg" in
    --check) check_only=1 ;;
    --no-project) with_projects=0 ;;
    -h | --help) usage; exit 0 ;;
    *) echo "unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

if ! grep -qE '^(ID|ID_LIKE)=.*(ubuntu|debian)' /etc/os-release 2>/dev/null; then
  echo "This script is for Ubuntu and Debian." >&2
  exit 1
fi

sudo_cmd=()
[ "$(id -u)" -eq 0 ] || sudo_cmd=(sudo)

# A uv installed by this run lands here.
export PATH="$HOME/.local/bin:$PATH"

# uv fetches a Python on its own when none fits, which a check must not do.
[ "$check_only" -eq 0 ] || export UV_PYTHON_DOWNLOADS=never

run() { printf '+ %s\n' "$*"; "$@"; }

apt_install() {
  run "${sudo_cmd[@]}" apt-get update
  run "${sudo_cmd[@]}" apt-get install -y "$@"
}

# need <label> <check function> <install function>
need() {
  local label="$1" check="$2" install="$3"
  if "$check"; then
    echo "already present: $label"
  elif [ "$check_only" -eq 1 ]; then
    echo "MISSING:         $label"
    missing=1
  else
    echo "== installing $label"
    "$install"
    "$check" || { echo "$label is still missing after installing" >&2; exit 1; }
  fi
}

has_git() { command -v git >/dev/null; }
get_git() { apt_install git; }

has_curl() { command -v curl >/dev/null && [ -e /etc/ssl/certs/ca-certificates.crt ]; }
get_curl() { apt_install curl ca-certificates; }

has_uv() { command -v uv >/dev/null; }
get_uv() {
  echo "+ curl -LsSf $UV_SETUP | sh"
  curl -LsSf "$UV_SETUP" | sh
}

has_python() { has_uv && uv python find ">=$PYTHON_MIN" >/dev/null 2>&1; }
get_python() { run uv python install "$PYTHON_MIN"; }

has_node() {
  command -v node >/dev/null && command -v npm >/dev/null &&
    [ "$(printf '%s\n' "$NODE_MIN" "$(node --version | tr -d v)" | sort -V | head -n1)" = "$NODE_MIN" ]
}
get_node() {
  echo "+ curl -fsSL $NODE_SETUP | ${sudo_cmd[*]} bash -"
  curl -fsSL "$NODE_SETUP" | "${sudo_cmd[@]}" bash -
  run "${sudo_cmd[@]}" apt-get install -y nodejs
}

# The dependencies, then the project's commands. The project's own version is left out: after a
# version bump uv would report it as out of date, though nothing has to be installed.
python_ready() {
  (
    cd "$root/python" &&
      uv sync --locked --check --no-install-project --inexact >/dev/null 2>&1 &&
      for name in $(sed -n '/^\[project\.scripts\]/,/^\[[a-z]/s/^\([A-Za-z0-9_-]\{1,\}\) *=.*/\1/p' pyproject.toml); do
        [ -x ".venv/bin/$name" ] || exit 1
      done
  )
}
get_python_deps() { (cd "$root/python" && run uv sync --locked); }

# Whether what npm records as installed is what the lockfile asks for. An optional package for
# another system is not installed, and the project's own version is not compared: a version bump
# rewrites it without changing what has to be installed.
readonly LOCK_INSTALLED='
  const { readFileSync } = require("node:fs")
  const packages = (file) => JSON.parse(readFileSync(file)).packages
  const wanted = packages("package-lock.json")
  const there = packages("node_modules/.package-lock.json")
  delete wanted[""]
  const same =
    Object.entries(there).every(([name, each]) => wanted[name]?.version === each.version) &&
    Object.entries(wanted).every(([name, each]) => each.optional || name in there)
  process.exit(same ? 0 : 1)
'
# Both: `npm ls` takes any version `package.json` allows, so it misses an upgrade that only the
# lockfile records; the comparison doesn't see a package that was deleted from `node_modules`.
npm_ready() {
  (
    cd "$root/$project" && npm ls --depth=0 >/dev/null 2>&1 &&
      node -e "$LOCK_INSTALLED" >/dev/null 2>&1
  )
}
get_npm_deps() { (cd "$root/$project" && run npm ci); }

need git has_git get_git
need curl has_curl get_curl
need uv has_uv get_uv
need "python >= $PYTHON_MIN" has_python get_python
need "node >= $NODE_MIN" has_node get_node

if [ "$with_projects" -eq 1 ]; then
  need "python/ dependencies" python_ready get_python_deps
  for project in "${NODE_PROJECTS[@]}"; do
    need "$project/ dependencies" npm_ready get_npm_deps
  done
fi

exit "$missing"
