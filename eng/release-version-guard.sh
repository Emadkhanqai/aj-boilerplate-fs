#!/usr/bin/env bash
# A released version is never rebuilt from other code. See docs/ci-gate-and-releases.md.
#
#   release-version-guard.sh <VERSION> <commit-sha> [remote]       remote default: origin
#
# Once the tag `v<VERSION>` exists on the remote, that release is cut: a build of VERSION is allowed only if
# <commit-sha> IS the tagged commit, which is also what lets a re-run of the release's own build pass. Anything else is
# new code under an old number: two different builds that read as one release.
#
# Called by eng/verify.sh and by the job that builds the images, so the two cannot drift apart.
#
#   0  the tag is absent, or it points at <commit-sha>
#   1  the tag exists on another commit: bump VERSION (MINOR for features, PATCH for fixes)
#   2  it could not be decided (bad argument, remote unreadable). Fails CLOSED: silence is never a pass.
#
# The tag is read with `git ls-remote`, not from the local clone: an Actions checkout is shallow and carries no tags.
# An annotated tag lists twice, the tag object and `^{}` (the commit it points at); the peeled line wins when present.
set -uo pipefail

if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  echo "::error::release guard: usage: release-version-guard.sh <VERSION> <commit-sha> [remote]"; exit 2
fi
version="$1"; sha="$2"; remote="${3:-origin}"

if ! [[ "$version" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
  echo "::error::release guard: '$version' is not MAJOR.MINOR.PATCH. Refusing to guess."; exit 2
fi
if ! [[ "$sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo "::error::release guard: '$sha' is not a 40-character lowercase commit sha. Refusing to guess."; exit 2
fi

err="$(mktemp)"; trap 'rm -f "$err"' EXIT
refs="$(git ls-remote --tags "$remote" "refs/tags/v${version}" "refs/tags/v${version}^{}" 2> "$err")"; rc=$?
if [ "$rc" -ne 0 ]; then
  echo "::error::release guard: could not read tags from '$remote' (exit $rc): $(head -c 300 "$err" | tr '\n' ' '). Refusing to guess whether v${version} is already cut."
  exit 2
fi

tagged="$(awk -v t="refs/tags/v${version}" '$2 == t "^{}" {p=$1} $2 == t {l=$1} END {print (p != "" ? p : l)}' <<< "$refs")"
if [ -z "$tagged" ]; then
  echo "release guard: v${version} is not tagged on '$remote'; ${sha:0:7} may build it."
  exit 0
fi
if [ "$tagged" = "$sha" ]; then
  echo "release guard: v${version} is tagged at ${sha:0:7}, the commit being built (a re-run). OK."
  exit 0
fi

IFS=. read -r major minor patch <<< "$version"
echo "::error::release guard: VERSION $version is already released as tag v${version} (commit ${tagged:0:7}), and this is commit ${sha:0:7}. A released version is never rebuilt from other code. Bump VERSION: MINOR for features ($major.$((minor + 1)).0), PATCH for fixes ($major.$minor.$((patch + 1))), then commit again."
exit 1
