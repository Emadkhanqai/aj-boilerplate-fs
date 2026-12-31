#!/usr/bin/env python3
"""Cases for eng/already_verified.py. Every doubt must answer NO; only a fully green Verify of this content is YES."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import already_verified as av  # noqa: E402

SHA = "a" * 40
OTHER = "b" * 40
CI = ".github/workflows/backend-ci.yml"


def run(rid, sha=SHA, path=av.VERIFY_PATH, conclusion="success", status="completed", attempt=1, branch=None,
        event="push", name="Verify"):
    return {"id": rid, "name": name, "head_sha": sha, "head_branch": branch or f"verify/{sha[:12]}",
            "event": event, "path": path, "status": status, "conclusion": conclusion, "run_attempt": attempt}


def api(runs, attempts=None, total=None):
    def get(path):
        if path.startswith("actions/runs?"):
            return {"total_count": len(runs) if total is None else total, "workflow_runs": runs}
        _, _, rid, _, n = path.split("/")
        return {"conclusion": (attempts or {})[(int(rid), int(n))]}
    return get


class Decide(unittest.TestCase):
    def yes(self, *a, **k):
        skip, reason, ids = av.decide(SHA, api(*a, **k))
        self.assertTrue(skip, reason)
        return ids

    def no(self, text, *a, **k):
        skip, reason, ids = av.decide(SHA, api(*a, **k))
        self.assertFalse(skip)
        self.assertIn(text, reason)
        self.assertEqual(ids, [])

    def test_a_green_verify_skips(self):
        self.assertEqual(self.yes([run(7), run(8, path=CI, name="Other")]), [7])

    def test_a_green_earlier_attempt_still_skips(self):
        self.assertEqual(self.yes([run(1, attempt=2)], {(1, 1): "success"}), [1])

    def test_no_run(self):
        self.no("no Verify run", [])

    def test_a_workflow_merely_named_verify_is_not_it(self):
        self.no("no Verify run", [run(1, path=".github/workflows/x.yml")])

    def test_red_run(self):
        self.no("completed/failure", [run(1, conclusion="failure")])

    def test_red_run_of_another_workflow_on_the_branch(self):
        self.no("completed/failure", [run(1), run(2, path=CI, conclusion="failure")])

    def test_an_older_red_verify_beside_a_green_one(self):
        self.no("completed/failure", [run(2), run(1, conclusion="failure")])

    def test_still_running(self):
        self.no("in_progress", [run(1, status="in_progress", conclusion=None)])

    def test_red_first_attempt_then_green(self):
        self.no("attempt 1 of 2 concluded failure", [run(1, attempt=2)], {(1, 1): "failure"})

    def test_unusable_attempt_number(self):
        self.no("no usable run_attempt", [run(1, attempt=None)])

    def test_other_sha_branch_or_event(self):
        for r in (run(1, sha=OTHER), run(1, branch="main"), run(1, event="workflow_dispatch")):
            self.no("no Verify run", [r])

    def test_more_runs_than_one_page(self):
        self.no("more than one page", [run(1)], total=101)

    def test_listing_without_runs(self):
        self.assertFalse(av.decide(SHA, lambda p: {"message": "Not Found"})[0])


class Refusal(unittest.TestCase):
    """Against a real repository: base main, a pull request branch, and the merge commit Actions would check out."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.git("init", "-q", "-b", "main")
        self.commit("base.txt", "1")
        self.git("checkout", "-q", "-b", "pr")

    def git(self, *args):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        for who in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{who}_NAME"], env[f"GIT_{who}_EMAIL"] = "t", "t@example.invalid"
        return subprocess.run(["git", "-C", self.tmp.name, *args], check=True, capture_output=True, text=True,
                              env=env).stdout.strip()

    def commit(self, name, text):
        f = Path(self.tmp.name) / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def merge(self, head):
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", head)

    def test_up_to_date_pull_request_may_skip(self):
        head = self.commit("src/a", "1")
        self.merge(head)
        self.assertIsNone(av.refusal("pull_request", head, self.git))

    def test_only_a_pull_request_may_skip(self):
        head = self.commit("src/a", "1")
        self.merge(head)
        for event in ("push", "workflow_dispatch", "schedule", ""):
            self.assertIn("only a pull request", av.refusal(event, head, self.git))

    def test_base_moved_on(self):
        head = self.commit("src/a", "1")
        self.git("checkout", "-q", "main")
        self.commit("later", "1")
        self.merge(head)
        self.assertIn("base branch has moved on", av.refusal("pull_request", head, self.git))

    def test_changing_a_trusted_file(self):
        for f in av.TRUST_FILES:
            with self.subTest(f=f):
                self.git("checkout", "-q", "-B", "pr2", "main")
                head = self.commit(f, "changed " + f)
                self.merge(head)
                self.assertIn(f, av.refusal("pull_request", head, self.git))

    def test_checkout_is_not_the_merge(self):
        head = self.commit("src/a", "1")
        self.assertIn("not the merge", av.refusal("pull_request", head, self.git))

    def test_short_or_missing_sha(self):
        for bad in ("abc", "", None):
            self.assertIn("not a full commit SHA", av.refusal("pull_request", bad, self.git))


class Main(unittest.TestCase):
    def main(self, **patches):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out"
            env = {"EVENT_NAME": "pull_request", "HEAD_SHA": SHA, "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "x",
                   "GITHUB_OUTPUT": str(out)}
            with mock.patch.dict(os.environ, env), mock.patch.multiple(av, **patches):
                self.assertEqual(av.main(), 0)
            return out.read_text()

    def test_any_exception_means_run_everything(self):
        boom = mock.Mock(side_effect=OSError("HTTP 502"))
        self.assertIn("skip=false", self.main(refusal=mock.Mock(return_value=None), decide=boom))
        self.assertIn("skip=false", self.main(refusal=boom))

    def test_a_refusal_never_asks_the_api(self):
        decide = mock.Mock(return_value=(True, "x", [1]))
        self.assertIn("skip=false", self.main(refusal=mock.Mock(return_value="no"), decide=decide))
        decide.assert_not_called()

    def test_yes_is_written_with_its_run(self):
        out = self.main(refusal=mock.Mock(return_value=None), decide=mock.Mock(return_value=(True, "ok", [9])))
        self.assertEqual(out, "skip=true\nruns=9\n")


if __name__ == "__main__":
    unittest.main()
