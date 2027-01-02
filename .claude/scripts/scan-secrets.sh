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

# `--no-renames` lists a renamed file under its new name, `-z` gives names as they are, not
# quoted, and `--text` reads a file that git would only call different. The other options keep
# this machine's git settings (colour, external and text-conversion drivers) from changing what
# is read. NUL bytes are dropped, which a variable can't hold; UTF-16 then reads as plain text.
changed=$(git diff -z --name-only --no-renames --diff-filter=AM "$@" | tr '\0' '\n') || failed
patch=$(git diff -U0 --text --no-color --no-ext-diff --no-textconv "$@" | tr -d '\0') || failed

names=$(printf '%s\n' "$changed" | LC_ALL=C grep -aiE \
  -e '\.(pem|key|p12|pfx|jks|keystore)$' \
  -e '(^|/)\.env($|\.)' \
  -e '(^|/)id_(rsa|dsa|ecdsa|ed25519)$')

# `-a`: a line in another encoding would otherwise hide the lines that match.
# An API key is known by its `sk-` start, or, unquoted, by a line that sets a key, token or
# password to a long value with a digit in it: without the digit, names in code would match.
added=$(printf '%s\n' "$patch" | LC_ALL=C grep -anEi \
  -e '^\+.*-----BEGIN ([A-Z]+ )*PRIVATE KEY( BLOCK)?-----' \
  -e '^\+.*AKIA[0-9A-Z]{16}' \
  -e '^\+(.*[^A-Z0-9])?ASIA[0-9A-Z]{16}([^A-Z0-9]|$)' \
  -e '^\+.*(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}' \
  -e '^\+(.*[^A-Z0-9_-])?sk-[A-Z0-9_-]{20,}' \
  -e '^\+ *(export +)?[A-Z0-9_.-]*(secret|token|passw(or)?d|api[_-]?key)[A-Z0-9_]*(=|: +)([A-Z0-9_+=-]{8,}[0-9][A-Z0-9_+=-]*|[A-Z0-9_+=-]*[0-9][A-Z0-9_+=-]{7,}) *$' \
  -e '^\+.*github_pat_[A-Za-z0-9_]{30,}' \
  -e '^\+.*xox[baprs]-[A-Za-z0-9-]{10,}' \
  -e '^\+.*(secret|token|passw(or)?d|api[_-]?key)[a-z_]*["'"'"']? *[:=] *["'"'"'][^"'"'"' ]{12,}["'"'"']')

[ -n "$names" ] && printf '%s\n' "$names" | sed 's/^/file-name: /'
# A line of a binary file may hold codes that would drive the terminal.
[ -n "$added" ] && printf '%s\n' "$added" | cut -c1-160 |
  LC_ALL=C tr '\001-\010\013-\037\177' '?' | sed 's/^/diff line: /'
[ -z "$names$added" ]
