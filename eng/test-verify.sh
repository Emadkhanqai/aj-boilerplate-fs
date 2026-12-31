#!/usr/bin/env bash
# Tests eng/verify.sh against a throwaway repository, a local bare remote and a stubbed `gh`. No network.
# Run: bash eng/test-verify.sh   (exit 0 = every case behaved). Needs jq, which the stub uses for gh's --jq.
# Each case checks the exit code, the text, and whether the remote was left with a verify branch.
set -uo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
command -v jq >/dev/null || { echo "FAIL jq is needed"; exit 1; }
fails=0
w="$(mktemp -d)"; trap 'rm -rf "$w"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid

# The stub answers a runs listing from $w/runs.json, filtered by nothing: verify.sh must do its own filtering.
mkdir "$w/bin"
cat > "$w/bin/gh" <<STUB
#!/usr/bin/env bash
echo "\$*" >> "$w/gh.log"
expr=""; prev=""
for a in "\$@"; do [ "\$prev" = --jq ] && expr="\$a"; prev="\$a"; done
# gh.failn = how many calls still fail; only calls whose arguments contain the text of gh.match (empty: any call).
left=\$(cat "$w/gh.failn" 2>/dev/null || echo 0); match=\$(cat "$w/gh.match" 2>/dev/null)
if [ "\$left" -gt 0 ] && [[ "\$*" == *"\$match"* ]]; then
  echo \$((left-1)) > "$w/gh.failn"; cat "$w/gh.err" >&2; exit 1
fi
case "\$*" in
  *"/jobs?"*) jq -r "\$expr" "$w/jobs.json" ;;
  *"/actions/runs?"*) jq -r "\$expr" "$w/runs.json" ;;
  *) exit 0 ;;
esac
STUB
chmod +x "$w/bin/gh"

git init -q --bare "$w/remote.git"
git init -q -b main "$w/work"; cd "$w/work" || exit 1
git remote add origin "$w/remote.git"
mkdir eng; cp "$src/verify.sh" "$src/release-version-guard.sh" eng/
echo 1.0.0 > VERSION; git add -A; git commit -q -m base; git push -q origin main
git checkout -q -b feature; echo x > f; git add f; git commit -q -m work
head="$(git rev-parse HEAD)"

NEW=2999-01-01T00:00:00Z   # created after the push
OLD=2001-01-01T00:00:00Z   # an earlier attempt
r() { # id name status conclusion created [attempt]
  jq -nc --arg i "$1" --arg n "$2" --arg s "$3" --arg c "$4" --arg t "$5" --argjson a "${6:-1}" \
    '{id:($i|tonumber),name:$n,status:$s,conclusion:(if $c=="" then null else $c end),created_at:$t,html_url:("u/"+$i),run_attempt:$a}'
}
runs() { printf '%s\n' "$@" | jq -s '{workflow_runs: .}' > "$w/runs.json"; }
echo '{"jobs":[{"name":"Unit tests","conclusion":"failure","html_url":"j/1"},{"name":"Fine","conclusion":"success","html_url":"j/2"}]}' > "$w/jobs.json"

# $1 name  $2 want rc  $3 want text  $4.. arguments. Sets $out.
check() {
  local name="$1" want="$2" text="$3" rc left; shift 3
  : > "$w/gh.log"
  out="$(env PATH="$w/bin:$PATH" VERIFY_REPO=o/r VERIFY_POLL=0 VERIFY_APPEAR_TIMEOUT="${APPEAR:-0}" \
         VERIFY_TIMEOUT="${LIMIT:-30}" VERIFY_API_WAIT="${WAIT:-0}" bash eng/verify.sh "$@" 2>&1)"; rc=$?
  left="$(git ls-remote --heads origin 'verify/*' | grep -c .)"
  if [ "$rc" = "$want" ] && grep -qF -- "$text" <<<"$out" && [ "$left" = 0 ]; then echo "PASS $name  rc=$rc"; else
    echo "FAIL $name  rc=$rc (want $want), want text '$text', verify branches left: $left, got:"; sed 's/^/     | /' <<<"$out"
    fails=$((fails+1)); fi
}
has() { if grep -qF -- "$2" <<<"$out"; then echo "PASS $1"; else echo "FAIL $1: '$2' missing"; fails=$((fails+1)); fi; }
hasnt() { if grep -qF -- "$2" <<<"$out"; then echo "FAIL $1: '$2' present"; fails=$((fails+1)); else echo "PASS $1"; fi; }

runs "$(r 1 Verify completed success $NEW)" "$(r 2 Other completed success $NEW)"
check green 0 "verify: PASS"
has   green-pushes-the-exact-commit "pushed:  $head -> origin/verify/${head:0:12}"
hasnt green-has-no-warning "WARNING"

runs "$(r 1 Verify completed failure $NEW)"
check red-run 1 "job failure: Unit tests"
hasnt red-lists-only-failing-jobs "Fine"
runs "$(r 1 Verify completed success $NEW)" "$(r 2 Other completed cancelled $NEW)"
check another-workflow-cancelled 1 "at least one run"
echo '{"jobs":[]}' > "$w/jobs.json"
runs "$(r 1 Verify completed startup_failure $NEW)"
check rejected-at-start-up 1 "GitHub rejected the workflow before it started"

runs
check zero-runs-is-a-failure 1 "Zero runs is a failure, not a pass"
runs "$(r 2 Other completed success $NEW)"
check other-runs-but-no-verify 1 "no 'Verify' run appeared"
runs "$(r 1 Verify completed success $OLD)"
check an-old-green-run-does-not-count 1 "Zero runs is a failure, not a pass"

runs "$(r 1 Verify completed failure $OLD)" "$(r 2 Verify completed success $NEW)"
check an-old-red-run-does-not-fail-this-one 0 "verify: PASS"
has   but-it-is-reported "WARNING: this commit has earlier attempts that did not pass"
has   with-its-link "failure Verify $OLD  u/1"
runs "$(r 1 Verify completed success $NEW 2)"
check a-re-run-attempt-is-reported 0 "run 1 is on attempt 2"

runs "$(r 1 Verify in_progress "" $NEW)"
LIMIT=1 check timeout 1 "timed out after 1s with 1 run(s) not completed"
if grep -q 'X POST repos/o/r/actions/runs/1/cancel' "$w/gh.log"; then echo "PASS timeout-cancels-the-run"; else
  echo "FAIL timeout-cancels-the-run"; fails=$((fails+1)); fi
# A failed API call is retried; only several in a row end the run, and never as a pass.
breaks() { echo "$1" > "$w/gh.failn"; printf '%s' "${2:-}" > "$w/gh.match"; echo "${3:-HTTP 502}" > "$w/gh.err"; }
cancels() { grep -c 'X POST repos/o/r/actions/runs/1/cancel' "$w/gh.log"; }
is() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1: got '$2', want '$3'"; fails=$((fails+1)); fi; }

runs "$(r 1 Verify completed success $NEW)"
breaks 1;   check one-failed-poll-then-success 0 "verify: PASS"
has         and-says-it-retried "call failed (1 of 5), trying again"
breaks 4;   check four-in-a-row-then-success 0 "verify: PASS"
breaks 999; check persistent-api-error 1 "the GitHub API call failed 5 time(s) in a row: HTTP 502"
hasnt       persistent-api-error-is-no-pass "verify: PASS"
breaks 999 "" "Bad credentials (HTTP 401)"; check bad-login-ends-sooner 1 "failed 2 time(s) in a row: Bad credentials"
breaks 999 "" "Not Found (HTTP 404)";       check not-found-ends-sooner 1 "failed 2 time(s) in a row: Not Found"
breaks 1   # one failure: a retry would succeed, so the message shows that none was started
WAIT=60 LIMIT=1 check no-retry-past-the-timeout 1 "failed 1 time(s) in a row"

runs "$(r 1 Verify in_progress "" $NEW)"
breaks 5;   check gives-up-then-cancels 1 "failed 5 time(s) in a row"
is          the-run-is-cancelled-once "$(cancels)" 1
breaks 1 "/cancel"
LIMIT=1 check a-failed-cancel-is-retried 1 "timed out after 1s"
is          and-then-succeeds "$(cancels)" 2
has         and-is-reported "cancelled run 1"

echo '{"jobs":[{"name":"Unit tests","conclusion":"failure","html_url":"j/1"}]}' > "$w/jobs.json"
runs "$(r 1 Verify completed failure $NEW)"
breaks 1;          check failing-run-after-a-failed-poll 1 "job failure: Unit tests"
breaks 1 "/jobs?"; check job-listing-fails-once 1 "job failure: Unit tests"
breaks 999 "/jobs?"; check job-listing-always-fails 1 "could not list the jobs of run 1"
hasnt       unlisted-jobs-are-not-called-rejected "GitHub rejected"
has         and-the-run-still-fails "did not succeed"

runs "$(r 1 Verify completed success $NEW)"
breaks 1 "created_at <";   check earlier-list-fails-once 0 "verify: PASS"
hasnt       no-note-after-a-retry "could not be listed"
breaks 999 "created_at <"; check earlier-list-always-fails 0 "earlier attempts of this commit could not be listed"
breaks 0

runs "$(r 1 Verify completed success $NEW)"
git push -q origin "main:refs/heads/verify/${head:0:12}"
check leftover-branch-is-replaced 0 "a leftover verify/${head:0:12} exists"

# Refusals: nothing may be pushed.
echo changed > f
check dirty-tree 2 "modified or staged tracked files"; hasnt dirty-tree-pushes-nothing "pushed:"
git checkout -q f
check no-such-commit 2 "does not name a commit" nonsense
check too-many-arguments 2 "usage:" a b
git tag v1.0.0 main; git push -q origin v1.0.0
check version-already-released 2 "is already released as tag v1.0.0"; hasnt released-pushes-nothing "pushed:"
echo 1.0.1 > VERSION; git commit -q -am bump
check bumped-version-is-allowed 0 "verify: PASS"
git rm -q VERSION; git commit -q -m noversion
check no-version-file 2 "has no VERSION file"
git reset -q --hard HEAD~1
git checkout -q main; echo later > later; git add later; git commit -q -m later; git push -q origin main; git checkout -q feature
check base-moved-on 2 "does not contain origin/main"; hasnt base-moved-on-pushes-nothing "pushed:"

if [ "$fails" = 0 ]; then echo "ALL PASS"; else echo "$fails FAILED"; exit 1; fi
