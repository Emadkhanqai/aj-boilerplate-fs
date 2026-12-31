#!/usr/bin/env python3
"""Did `eng/verify.sh` already pass on exactly the code this pull request would merge?

Used by the "Already verified?" job of backend-ci.yml and frontend-ci.yml. When it answers yes, the pull request's
build and test jobs are skipped: the Verify workflow ran the same jobs, in full, on the same content.

YES (`skip=true`) only when ALL of these hold:
  * the event is `pull_request`. A push to main, a manual run and Verify itself always run everything: the run on main
    produces the migration bundle and the default-branch analyses other things read;
  * the tested merge commit has exactly the content (the git tree) of the pull request's head commit, i.e. the branch
    already contains its base. Otherwise the merge is code nobody has tested;
  * the pull request does not change what a Verify run means (TRUST_FILES). A commit could turn verify.yml into a no-op,
    get a green Verify, and be believed on that run's word;
  * a run of .github/workflows/verify.yml (matched by path, not by name) exists for the head commit, from a `push` to
    `verify/<12-character sha>`, the branch eng/verify.sh pushes;
  * EVERY run on that branch for that commit, and every earlier attempt of each, concluded `success`. A red first
    attempt followed by a green re-run is a reason to test again, not to skip.

Anything else, including any API, git or parsing error, is NO. This script always exits 0, so a fault in it can only
cost test time, never skip a test. Dependency audits, secret scanning and code scanning are not skipped by either
workflow: their answers change without a commit.

Env: EVENT_NAME, HEAD_SHA (the pull request's head commit), GITHUB_REPOSITORY, GH_TOKEN (needs `actions: read`),
GITHUB_API_URL, GITHUB_OUTPUT. The checkout must be the pull request's merge commit with at least its parents.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

VERIFY_PATH = ".github/workflows/verify.yml"
# verify.yml CALLS the two CI workflows, so a change to one of them, conditioned on the verify/ branch, could empty the
# Verify run while leaving the pull request's own run intact. A path a repository does not have simply never matches.
TRUST_FILES = (VERIFY_PATH, ".github/workflows/backend-ci.yml", ".github/workflows/frontend-ci.yml",
               ".github/workflows/release-tooling.yml", "eng/already_verified.py")
SHA40 = re.compile(r"[0-9a-f]{40}")


def git(*args):
    """stdout of `git <args>`, stripped. Raises when git fails, which main() turns into NO."""
    return subprocess.run(["git", *args], capture_output=True, text=True, timeout=60, check=True).stdout.strip()


def refusal(event, head_sha, git=git):
    """Why a Verify run may NOT stand in for this run, judged from the checkout alone, or None when it may."""
    if event != "pull_request":
        return f"event {event!r}: only a pull request may skip"
    if not SHA40.fullmatch(head_sha or ""):
        return f"not a full commit SHA: {head_sha!r}"
    parents = git("rev-list", "--parents", "-n", "1", "HEAD").split()[1:]
    if len(parents) != 2 or parents[1] != head_sha:
        return f"the checkout is not the merge of {head_sha[:12]} into its base"
    if git("rev-parse", "HEAD^{tree}") != git("rev-parse", f"{head_sha}^{{tree}}"):
        return "the base branch has moved on, so the merge is not the content that was verified"
    changed = git("diff", "--name-only", parents[0], "HEAD").splitlines()
    touched = sorted(set(changed) & set(TRUST_FILES))
    if touched:
        return f"this pull request changes {', '.join(touched)}, which decide(s) what a Verify run means"
    return None


def decide(sha, get):
    """(skip, reason, verify_run_ids). `get(path)` returns parsed JSON or raises."""
    branch = f"verify/{sha[:12]}"
    data = get(f"actions/runs?head_sha={sha}&event=push&per_page=100")
    listed = data.get("workflow_runs")
    if not isinstance(listed, list):
        return False, "the runs listing had no workflow_runs array", []
    if data.get("total_count", 0) > len(listed):
        return False, f"{data.get('total_count')} runs for this SHA, more than one page; not paging", []
    runs = [r for r in listed
            if r.get("head_sha") == sha and r.get("head_branch") == branch and r.get("event") == "push"]
    verify = [r for r in runs if str(r.get("path") or "").split("@")[0] == VERIFY_PATH]
    if not verify:
        return False, f"no Verify run for {sha} on {branch} ({len(runs)} other run(s))", []
    for r in runs:
        rid, name = r.get("id"), r.get("name")
        if r.get("status") != "completed" or r.get("conclusion") != "success":
            return False, f"run {rid} ({name}) is {r.get('status')}/{r.get('conclusion')}", []
        attempt = r.get("run_attempt")
        if not isinstance(attempt, int) or attempt < 1:
            return False, f"run {rid} ({name}) has no usable run_attempt ({attempt!r})", []
        for n in range(1, attempt):
            earlier = get(f"actions/runs/{rid}/attempts/{n}")
            if earlier.get("conclusion") != "success":
                return False, f"run {rid} ({name}) attempt {n} of {attempt} concluded {earlier.get('conclusion')}", []
    ids = [r["id"] for r in verify]
    return True, f"Verify run(s) {', '.join(map(str, ids))}; every run and every attempt on {branch} succeeded", ids


def main():
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GH_TOKEN", "")

    def get(path):
        req = urllib.request.Request(f"{api}/repos/{repo}/{path}", headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)

    head_sha = os.environ.get("HEAD_SHA", "")
    try:
        why_not = refusal(os.environ.get("EVENT_NAME", ""), head_sha)
        skip, reason, ids = (False, why_not, []) if why_not else decide(head_sha, get)
    except Exception as e:  # any fault means the suites run
        skip, reason, ids = False, f"could not decide ({type(e).__name__}: {str(e)[:300]})", []

    print(f"{'ALREADY VERIFIED, build and tests skipped' if skip else 'NOT verified, everything runs'}: {reason}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"skip={'true' if skip else 'false'}\nruns={' '.join(map(str, ids))}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
