#!/usr/bin/env bash
# Tests release-version-guard.sh against throwaway git repositories (a bare "remote" and a clone). No network.
# Run: bash eng/test-release-version-guard.sh   (exit 0 = every case behaved)
# Every refusal must exit with the stated code AND print its text.
set -uo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$src/.." && pwd)"
guard="$src/release-version-guard.sh"
fails=0
w="$(mktemp -d)"; trap 'rm -rf "$w"' EXIT
g() { git -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false -c tag.gpgsign=false "$@"; }

git init -q --bare "$w/remote.git"
git init -q "$w/work"; cd "$w/work" || exit 1
g remote add origin "$w/remote.git"
echo a > f; g add f; g commit -q -m old;  old="$(git rev-parse HEAD)"
echo b > f; g commit -q -am head;         head="$(git rev-parse HEAD)"
git push -q origin HEAD:refs/heads/main

# $1 name  $2 version  $3 sha  $4 remote  $5 want rc  $6 want text
check() {
  local out rc
  out="$(bash "$guard" "$2" "$3" "$4" 2>&1)"; rc=$?
  if [ "$rc" = "$5" ] && grep -qF -- "$6" <<<"$out"; then echo "PASS $1  rc=$rc"; else
    echo "FAIL $1  rc=$rc (want $5), want text '$6', got: $out"; fails=$((fails+1)); fi
}
R="$w/remote.git"
push_tag() { git push -q origin "refs/tags/$1"; }

check tag-absent                1.2.0 "$head" "$R" 0 "is not tagged"
g tag v1.2.0 "$head"; push_tag v1.2.0
check tag-at-head               1.2.0 "$head" "$R" 0 "(a re-run). OK."
g tag v1.1.0 "$old"; push_tag v1.1.0
check tag-on-older-commit       1.1.0 "$head" "$R" 1 "::error::release guard: VERSION 1.1.0 is already released as tag v1.1.0"
check message-says-how-to-fix   1.1.0 "$head" "$R" 1 "Bump VERSION: MINOR for features (1.2.0), PATCH for fixes (1.1.1)"
# Compared unpeeled, an annotated tag's own object id would never equal a commit.
g tag -a -m rel v1.3.0 "$head"; push_tag v1.3.0
check annotated-tag-at-head     1.3.0 "$head" "$R" 0 "(a re-run). OK."
g tag -a -m rel v1.0.0 "$old";  push_tag v1.0.0
check annotated-tag-older       1.0.0 "$head" "$R" 1 "is already released as tag v1.0.0 (commit ${old:0:7})"
g tag v4.10.0 "$old"; push_tag v4.10.0
check lookalike-tag-ignored     4.1.0 "$head" "$R" 0 "is not tagged"
check malformed-version         1.1 "$head" "$R" 2 "is not MAJOR.MINOR.PATCH"
check remote-unreadable-closed  1.2.0 "$head" "$w/no-such-remote.git" 2 "could not read tags from"
check bad-sha                   1.2.0 "HEAD"  "$R" 2 "is not a 40-character"

# Wiring: a guard nobody calls guards nothing. The deploy workflow does not exist in a frontend-only repository.
# A repository whose workflow deliberately does not call it says so in eng/release-version-guard.not-wired, one
# `<file>: <reason>` per line. The reason is printed. An entry with no reason, or one that is no longer true, fails.
exceptions="$root/eng/release-version-guard.not-wired"
called_by() {
  [ -e "$root/$1" ] || { echo "SKIP $1 is not in this repository"; return; }
  local called=0 listed=0 reason=''
  grep -Eq '^[^#]*bash eng/release-version-guard\.sh ' "$root/$1" && called=1
  if [ -e "$exceptions" ] && grep -qF -- "$1:" "$exceptions"; then
    listed=1; reason="$(sed -n "s#^$1:[[:space:]]*##p" "$exceptions" | head -n 1)"
  fi
  if [ "$called" = 1 ] && [ "$listed" = 1 ]; then
    echo "FAIL $1 calls the guard, but $(basename "$exceptions") says it does not"; fails=$((fails+1))
  elif [ "$called" = 1 ]; then echo "PASS called-by $1"
  elif [ "$listed" = 1 ] && [ -n "$reason" ]; then
    echo "SKIP $1 does not call the guard: $reason"
    [ -z "${GITHUB_ACTIONS:-}" ] || echo "::warning::$1 does not call the version guard: $reason"
  elif [ "$listed" = 1 ]; then echo "FAIL $1 is listed as not wired without a reason"; fails=$((fails+1))
  else echo "FAIL $1 does not call the guard"; fails=$((fails+1)); fi
}
called_by eng/verify.sh
called_by .github/workflows/deploy.yml

if [ "$fails" = 0 ]; then echo "ALL PASS"; else echo "$fails FAILED"; exit 1; fi
