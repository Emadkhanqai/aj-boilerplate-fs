#!/usr/bin/env bash
# Run the build, test and audit workflows on one exact commit BEFORE it is proposed for the main branch, and say
# plainly whether they passed. supply-chain.yml (the container image scan) is not one of them: it runs on the pull request.
# See docs/ci-gate-and-releases.md.
#
#   eng/verify.sh [<sha-or-ref>]        default: HEAD
#
# IT PUSHES. The only thing pushed is a temporary branch, verify/<12-character sha>, which is deleted afterwards, but
# whatever rule your team has about approving a push applies to it.
#
# In order; everything that can refuse, refuses BEFORE the push:
#   1. a working tree with modified or staged tracked files (untracked files cannot change the commit; they are noted);
#   2. a commit that does not contain the current tip of the base branch: what would be merged is not what was tested;
#   3. a commit whose VERSION is already tagged on another commit (eng/release-version-guard.sh);
#   4. pushes that exact commit to verify/<12-character sha>, deleting a leftover branch of that name first;
#   5. waits for every workflow run of that commit on that branch created at or after this push. An earlier attempt on
#      the same commit cannot fail this one, and cannot pass for it either. A GitHub API call that fails is tried
#      again: by default five failures in a row, 30 seconds apart (about two minutes), end the run as failed. An
#      authentication or not-found answer (HTTP 401, 404) ends it after the second;
#   6. prints each run, and the name of every job that did not succeed. Earlier red attempts on the same commit are
#      REPORTED, because a commit that is red once and green once has a flaky test;
#   7. deletes the branch, pass or fail, and cancels anything still running if interrupted.
#
#   0  the `Verify` workflow ran, and every run this push created succeeded
#   1  a run failed, was cancelled or timed out, or NO run appeared: silence is never a pass
#   2  refused before pushing
#
# Environment (all optional):
#   VERIFY_REMOTE           git remote to push to                         default: origin
#   VERIFY_BASE             branch the commit must contain                default: main
#   VERIFY_REPO             owner/name on GitHub                          default: read from the remote's URL
#   VERIFY_APPEAR_TIMEOUT   seconds to wait for `Verify` to appear        default: 180
#   VERIFY_TIMEOUT          seconds to wait for every run to finish       default: 5400
#   VERIFY_POLL             seconds between polls                         default: 20
#   VERIFY_API_TRIES        failed GitHub API calls in a row that end it  default: 5
#   VERIFY_API_WAIT         seconds before a failed call is tried again   default: 30
#
# Needs git, and gh signed in. It holds no secret and prints none.
set -uo pipefail

REMOTE="${VERIFY_REMOTE:-origin}"
BASE="${VERIFY_BASE:-main}"
APPEAR_TIMEOUT="${VERIFY_APPEAR_TIMEOUT:-180}"
TIMEOUT="${VERIFY_TIMEOUT:-5400}"
POLL="${VERIFY_POLL:-20}"
API_TRIES="${VERIFY_API_TRIES:-5}"
API_WAIT="${VERIFY_API_WAIT:-30}"
DEADLINE=""   # while waiting for the runs: no retry is started that would pass the timeout
REQUIRED="Verify"

say()    { printf '%s\n' "$*"; }
refuse() { printf 'verify: REFUSED: %s\n' "$*" >&2; exit 2; }
fail()   { printf 'verify: FAIL: %s\n' "$*" >&2; }

for tool in git gh; do
  command -v "$tool" >/dev/null 2>&1 || refuse "'$tool' is not on PATH."
done
[ "$#" -le 1 ] || refuse "usage: eng/verify.sh [<sha-or-ref>]  (got $# arguments)"
TARGET="${1:-HEAD}"
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || refuse "not inside a git repository."

# --- 1. dirty tree
dirty=$(git -C "$ROOT" status --porcelain --untracked-files=no) || refuse "git status failed."
if [ -n "$dirty" ]; then
  say "$dirty" | head -20 >&2
  refuse "the working tree has modified or staged tracked files (above). What is verified must be exactly what is committed."
fi
untracked=$(git -C "$ROOT" status --porcelain --untracked-files=normal | grep -c '^??' || true)
[ "$untracked" -gt 0 ] && say "note: $untracked untracked path(s) are not part of any commit and are ignored."

# --- 2. the commit, and that it contains the base
SHA=$(git -C "$ROOT" rev-parse --verify --quiet "${TARGET}^{commit}") || refuse "'$TARGET' does not name a commit."
git -C "$ROOT" fetch --quiet "$REMOTE" "$BASE" || refuse "could not fetch $REMOTE/$BASE. Not pushing."
BASE_SHA=$(git -C "$ROOT" rev-parse --verify --quiet 'FETCH_HEAD^{commit}') || refuse "$REMOTE/$BASE does not resolve."
if ! git -C "$ROOT" merge-base --is-ancestor "$BASE_SHA" "$SHA"; then
  refuse "$SHA does not contain $REMOTE/$BASE ($BASE_SHA). Rebase or merge $BASE first, then verify the result: that is what would be merged."
fi
say "commit:  $SHA"
say "base:    $REMOTE/$BASE = $BASE_SHA  ($(git -C "$ROOT" rev-list --count "${BASE_SHA}..${SHA}") commit(s) ahead)"

# --- 3. a released version is never rebuilt. VERSION is read from the commit, not from the working tree.
VERSION_AT_SHA=$(git -C "$ROOT" show "${SHA}:VERSION" 2>/dev/null) || refuse "$SHA has no VERSION file."
( cd "$ROOT" && bash eng/release-version-guard.sh "$VERSION_AT_SHA" "$SHA" "$REMOTE" ) \
  || refuse "the release guard (above) does not allow $SHA to build VERSION '$VERSION_AT_SHA'."

# --- the repository on GitHub
REPO="${VERIFY_REPO:-}"
if [ -z "$REPO" ]; then
  URL=$(git -C "$ROOT" remote get-url "$REMOTE") || refuse "no remote '$REMOTE'."
  REPO=$(printf '%s' "$URL" | sed -E 's#^(git@[^:]+:|ssh://git@[^/]+/|https://[^/]+/)##; s#\.git$##')
fi
printf '%s' "$REPO" | grep -Eq '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$' \
  || refuse "could not read owner/name from the '$REMOTE' URL. Set VERIFY_REPO."

BRANCH="verify/${SHA:0:12}"
PUSHED=0
FINISHED=0
ERR=$(mktemp) || refuse "mktemp failed."
api_runs() { gh api "repos/$REPO/actions/runs?head_sha=$SHA&branch=$BRANCH&event=push&per_page=100" --jq "$1"; }

# Runs a GitHub call and prints its answer. One failed call says nothing about the runs, and giving up on it would
# cancel them, so it is tried again. On giving up: returns 1, prints nothing, and $ERR says how often and why.
gh_retry() {
  local n=1 max out why
  while :; do
    if out=$("$@" 2> "$ERR"); then printf '%s\n' "$out"; return 0; fi
    why=$(head -c 300 "$ERR")
    max=$API_TRIES
    # waiting does not repair a bad login or a wrong repository name; one more try covers a momentary answer
    if [ "$max" -gt 2 ] && grep -Eq 'HTTP (401|404)' "$ERR"; then max=2; fi
    [ "$n" -ge "$max" ] && break
    [ -n "$DEADLINE" ] && [ $(( $(date +%s) + API_WAIT )) -ge "$DEADLINE" ] && break
    printf 'verify: GitHub API call failed (%s of %s), trying again in %ss: %s\n' "$n" "$max" "$API_WAIT" "$why" >&2
    sleep "$API_WAIT"
    n=$((n+1))
  done
  printf '%s time(s) in a row: %s' "$n" "$why" > "$ERR"
  return 1
}

cleanup() {
  rc=$?
  trap '' INT TERM
  if [ "$PUSHED" -eq 1 ]; then
    if [ "$FINISHED" -eq 0 ]; then
      # Interrupted, timed out or unable to read: leave no runner working for nobody.
      DEADLINE=""
      [ "$API_TRIES" -gt 3 ] && API_TRIES=3
      if ids=$(gh_retry api_runs '.workflow_runs[] | select(.status != "completed") | .id'); then
        for id in $ids; do
          if gh_retry gh api -X POST "repos/$REPO/actions/runs/$id/cancel" >/dev/null; then say "cancelled run $id"
          else fail "could not cancel run $id: $(cat "$ERR")"; fi
        done
      else
        fail "could not list the runs to cancel; look for runs of $BRANCH in Actions. $(cat "$ERR")"
      fi
    fi
    if git -C "$ROOT" push --quiet "$REMOTE" --delete "$BRANCH" 2>/dev/null; then
      say "deleted $REMOTE/$BRANCH"
    else
      fail "could NOT delete $REMOTE/$BRANCH. Delete it by hand: git push $REMOTE --delete $BRANCH"
    fi
  fi
  rm -f "$ERR"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# --- 4. push
# Deleting a branch does not delete its runs, and a second verify of the same commit reuses the branch name, so commit
# plus branch would still list the earlier attempt. Taken BEFORE the push; 15 seconds of slack for clock skew.
SINCE=$(date -u -v-15S '+%Y-%m-%dT%H:%M:%SZ' 2>/dev/null || date -u -d '15 seconds ago' '+%Y-%m-%dT%H:%M:%SZ') \
  || { fail "could not compute the time that separates earlier attempts from this one."; exit 1; }
if git -C "$ROOT" ls-remote --exit-code --heads "$REMOTE" "$BRANCH" >/dev/null 2>&1; then
  say "a leftover $BRANCH exists on $REMOTE; deleting it so that a fresh run starts."
  git -C "$ROOT" push --quiet "$REMOTE" --delete "$BRANCH" || { fail "could not delete the leftover $BRANCH."; exit 1; }
fi
git -C "$ROOT" push --quiet "$REMOTE" "$SHA:refs/heads/$BRANCH" || { fail "git push to $BRANCH failed."; exit 1; }
PUSHED=1
say "pushed:  $SHA -> $REMOTE/$BRANCH"

# --- 5. wait. One line per run: id, name, status, conclusion, url, attempt (tab separated)
FIELDS='[.id, .name, .status, (.conclusion // "-"), .html_url, .run_attempt] | @tsv'
start=$(date +%s)
DEADLINE=$(( start + TIMEOUT ))
settled=0
while :; do
  if ! list=$(gh_retry api_runs ".workflow_runs[] | select(.created_at >= \"$SINCE\") | $FIELDS"); then
    fail "the GitHub API call failed $(cat "$ERR"). Not observed to pass."; exit 1
  fi
  elapsed=$(( $(date +%s) - start ))   # after the call: its retries count towards both time limits
  total=$(printf '%s\n' "$list" | grep -c . || true)
  open=$(printf '%s\n' "$list" | awk -F'\t' 'NF && $3 != "completed" {n++} END {print n+0}')
  seen=$(printf '%s\n' "$list" | awk -F'\t' -v n="$REQUIRED" '$2 == n {f=1} END {print f+0}')

  if [ "$seen" -eq 0 ] && [ "$elapsed" -ge "$APPEAR_TIMEOUT" ]; then
    fail "no '$REQUIRED' run appeared for $SHA on $BRANCH within ${APPEAR_TIMEOUT}s ($total other run(s) found). Zero runs is a failure, not a pass. Does this commit carry .github/workflows/verify.yml?"
    exit 1
  fi
  if [ "$elapsed" -ge "$TIMEOUT" ]; then
    fail "timed out after ${TIMEOUT}s with $open run(s) not completed. Not observed to pass."; exit 1
  fi
  if [ "$seen" -eq 1 ] && [ "$open" -eq 0 ]; then
    # One more poll once everything looks complete, so that a run GitHub registers late is not missed.
    [ "$settled" -eq 1 ] && break
    settled=1
  else
    settled=0
  fi
  say "  [${elapsed}s] runs: $total  still running: $open  '$REQUIRED' seen: $([ "$seen" -eq 1 ] && echo yes || echo no)"
  sleep "$POLL"
done
FINISHED=1
DEADLINE=""

# --- 6. report
say ""
say "Runs for $SHA on $BRANCH:"
bad=0
flaky=""
while IFS=$'\t' read -r id name _ conclusion url attempt; do
  [ -n "$id" ] || continue
  printf '  %-12s %-24s %s\n' "$conclusion" "$name" "$url"
  [ "${attempt:-1}" = 1 ] || flaky="$flaky
  run $id is on attempt $attempt: an earlier attempt of it was re-run  $url"
  [ "$conclusion" = success ] && continue
  bad=1
  if ! jobs=$(gh_retry gh api "repos/$REPO/actions/runs/$id/jobs?per_page=100" --paginate --jq \
      '.jobs[] | select(.conclusion != "success" and .conclusion != "skipped") | "      job \(.conclusion // .status): \(.name)  \(.html_url)"' \
      < /dev/null); then
    fail "could not list the jobs of run $id: the call failed $(cat "$ERR")"
    say "      (jobs not listed; open the run)"
    continue
  fi
  # A run GitHub rejects at start-up (a called workflow asking for a permission its caller did not grant, for example)
  # has no jobs at all.
  say "${jobs:-      (no failing job listed; '$conclusion' with no jobs means GitHub rejected the workflow before it started: open the run)}"
done <<< "$list"

if earlier=$(gh_retry api_runs ".workflow_runs[] | select(.created_at < \"$SINCE\" and .conclusion != \"success\") | \"  \(.conclusion // .status) \(.name) \(.created_at)  \(.html_url)\""); then
  flaky="$flaky${earlier:+
$earlier}"
else
  say ""
  say "NOTE: earlier attempts of this commit could not be listed, so a flaky test may be unreported: the call failed $(cat "$ERR")"
fi
if [ -n "$flaky" ]; then
  say ""
  say "WARNING: this commit has earlier attempts that did not pass. The same code red once and green once is a flaky test: find it before merging.$flaky"
  say "(The pull request will run every test again: a commit with a red attempt is never treated as already verified.)"
fi

say ""
if [ "$bad" -ne 0 ]; then
  fail "at least one run for $SHA did not succeed (failing jobs above)."
  exit 1
fi
say "verify: PASS: '$REQUIRED' and every other run this push created for $SHA succeeded."
