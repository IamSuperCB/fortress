#!/usr/bin/env bash
# List what looks like a secret or credential in a diff, so a commit or a squash can flag it.
#
#   scan-secrets.sh --cached          the staged changes
#   scan-secrets.sh <from> <to>       the changes between two revisions (for example main funday)
#
# It looks at added lines only and at the names of the files that are added, changed or renamed.
# Prints one `file-name:` or `diff line:` entry per hit and exits 1 when there is any, 0 when
# there is none, 2 on bad usage or when the diff can't be made: that is not a clean result. A hit is something for a person to read, never proof: the skills
# flag it and wait for an explicit "yes, commit it"; they never rewrite or drop it themselves.
# Every pattern has its own -e so that none can be empty.
set -uo pipefail

case "$#" in
  1) [ "$1" = "--cached" ] || { echo "usage: scan-secrets.sh --cached | <from> <to>" >&2; exit 2; } ;;
  2) ;;
  *) echo "usage: scan-secrets.sh --cached | <from> <to>" >&2; exit 2 ;;
esac

failed() {
  echo "scan-secrets.sh: the scan did not run: git diff failed" >&2
  exit 2
}

# `--no-renames` lists a renamed file under its new name. The other options keep this machine's
# git settings (colour, external and text-conversion drivers) from changing what is read.
changed=$(git diff --name-only --no-renames --diff-filter=AM "$@") || failed
patch=$(git diff -U0 --no-color --no-ext-diff --no-textconv "$@") || failed

names=$(printf '%s\n' "$changed" | grep -E \
  -e '\.(pem|key|p12|pfx|jks|keystore)$' \
  -e '(^|/)\.env($|\.)' \
  -e '(^|/)id_(rsa|dsa|ecdsa|ed25519)$')

# `-a`: a line in another encoding would otherwise hide the lines that match.
added=$(printf '%s\n' "$patch" | LC_ALL=C grep -anEi \
  -e '^\+.*-----BEGIN ([A-Z]+ )*PRIVATE KEY-----' \
  -e '^\+.*AKIA[0-9A-Z]{16}' \
  -e '^\+.*(ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}' \
  -e '^\+.*github_pat_[A-Za-z0-9_]{30,}' \
  -e '^\+.*xox[baprs]-[A-Za-z0-9-]{10,}' \
  -e '^\+.*(secret|token|passw(or)?d|api[_-]?key)[a-z_]*["'"'"']? *[:=] *["'"'"'][^"'"'"' ]{12,}["'"'"']')

[ -n "$names" ] && printf '%s\n' "$names" | sed 's/^/file-name: /'
[ -n "$added" ] && printf '%s\n' "$added" | cut -c1-160 | sed 's/^/diff line: /'
[ -z "$names$added" ]
