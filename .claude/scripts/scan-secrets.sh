#!/usr/bin/env bash
# List what looks like a secret or credential in a diff, so a commit or a squash can flag it.
#
#   scan-secrets.sh --cached          the staged changes
#   scan-secrets.sh <from> <to>       the changes between two revisions (for example main funday)
#
# It looks at added lines only and at the names of the files that are added or changed.
# Prints one `file-name:` or `diff line:` entry per hit and exits 1 when there is any, 0 when
# there is none, 2 on bad usage. A hit is something for a person to read, never proof: the skills
# flag it and wait for an explicit "yes, commit it"; they never rewrite or drop it themselves.
# Every pattern has its own -e so that none can be empty.
set -uo pipefail

case "$#" in
  1) [ "$1" = "--cached" ] || { echo "usage: scan-secrets.sh --cached | <from> <to>" >&2; exit 2; } ;;
  2) ;;
  *) echo "usage: scan-secrets.sh --cached | <from> <to>" >&2; exit 2 ;;
esac

names=$(git diff --name-only --diff-filter=AM "$@" | grep -E \
  -e '\.(pem|key|p12|pfx|jks|keystore)$' \
  -e '(^|/)\.env($|\.)' \
  -e '(^|/)id_(rsa|dsa|ecdsa|ed25519)$')

added=$(git diff -U0 "$@" | grep -nEi \
  -e '^\+.*-----BEGIN ([A-Z]+ )*PRIVATE KEY-----' \
  -e '^\+.*AKIA[0-9A-Z]{16}' \
  -e '^\+.*(ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}' \
  -e '^\+.*github_pat_[A-Za-z0-9_]{30,}' \
  -e '^\+.*xox[baprs]-[A-Za-z0-9-]{10,}' \
  -e '^\+.*(secret|token|passw(or)?d|api[_-]?key)[a-z_]*["'"'"']? *[:=] *["'"'"'][^"'"'"' ]{12,}["'"'"']')

[ -n "$names" ] && printf '%s\n' "$names" | sed 's/^/file-name: /'
[ -n "$added" ] && printf '%s\n' "$added" | cut -c1-160 | sed 's/^/diff line: /'
[ -z "$names$added" ]
