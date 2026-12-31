"""promotion-gap.py against real local git repositories and a fake `gcloud`. No network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "promotion-gap.py"
EXAMPLE = SCRIPT.with_name("promotion-gap.config.example.json")
FAKE = """#!{python}
import json, os, sys
d = json.load(open(os.environ["FAKE_GCLOUD"]))
if sys.argv[1:5] == ["artifacts", "docker", "tags", "list"]:
    if sys.argv[5] not in d: sys.exit("ERROR: (gcloud.artifacts) PERMISSION_DENIED " + sys.argv[5])
    print(json.dumps(d[sys.argv[5]])); sys.exit()
kind, name = sys.argv[2], sys.argv[4]
project = [a for a in sys.argv if a.startswith("--project=")][0][10:]
key = f"{{project}}/{{name}}"
if key not in d: sys.exit("ERROR: (gcloud.run) PERMISSION_DENIED " + key)
v = d[key]
if kind == "services":
    print(json.dumps({{"status": {{"traffic": v["traffic"]}}}}) if v else "")
else:
    print(json.dumps(v))
"""


class PromotionGap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.repo = self.dir / "work"
        self.env = {"PATH": f"{self.dir}/bin:{os.environ['PATH']}", "HOME": str(self.dir), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull,  # a personal fetch.prune=true would hide a missing --prune
                    "FAKE_GCLOUD": str(self.dir / "gcloud.json"),
                    **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@example.com"))}}
        (self.dir / "bin").mkdir()
        fake = self.dir / "bin" / "gcloud"
        fake.write_text(FAKE.format(python=sys.executable))
        fake.chmod(0o755)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.dir / "origin.git")], check=True, env=self.env)
        subprocess.run(["git", "clone", "-q", str(self.dir / "origin.git"), str(self.repo)], check=True, env=self.env,
                       capture_output=True)
        self.git("switch", "-q", "-c", "main")
        self.first = self.commit("src/a.txt", "one")
        self.git("push", "-q", "origin", "main")
        self.cloud = {}
        self.cfg = {"region": "r1", "environments": [{"name": n, "project": f"p-{n}"} for n in ("dev", "staging", "prod")],
                    "exclude_paths": ["docs"],
                    "repositories": [{"name": "app", "path": "work", "services": [{"name": "app-{env}-api"}],
                                      "refs": {"dev": "main", "staging": "deployed", "prod": "deployed"}}]}
        for e in ("dev", "staging", "prod"):
            self.runs(e, self.first)

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.repo), *a], check=True, env=self.env, capture_output=True, text=True).stdout.strip()

    def commit(self, path, text):
        f = self.repo / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"change {path} to {text}")
        return self.git("rev-parse", "HEAD")

    def runs(self, env, tag, **revision):
        name = f"app-{env}-api"
        self.cloud[f"p-{env}/{name}"] = {"traffic": [{"revisionName": name + "-1", "percent": 100}, {"revisionName": name + "-2"}]}
        self.cloud[f"p-{env}/{name}-1"] = {"spec": {"containers": [{"image": f"reg:5000/x/api:{tag}"}]}, **revision}

    def check(self):
        (self.dir / "gcloud.json").write_text(json.dumps(self.cloud))
        (self.dir / "c.json").write_text(json.dumps(self.cfg))
        return self.run_on(self.dir / "c.json")

    def run_on(self, config):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--config", str(config)], env=self.env, capture_output=True, text=True)
        self.assertEqual("", r.stderr)
        return r.returncode, r.stdout

    def expect(self, code, *texts):
        rc, out = self.check()
        self.assertEqual(code, rc, out)
        for t in texts:
            self.assertIn(t, out)
        if code:
            self.assertNotIn("NO GAPS", out)
        return out

    def test_no_gaps(self):
        self.expect(0, "RESULT: NO GAPS (1 repositories, 3 running services, 3 comparisons)")

    def test_commit_on_dev_only(self):
        new = self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        self.runs("dev", new)
        out = self.expect(1, "GAP       dev -> staging: app-{env}-api: 1 commit(s), 1 file(s)", "change src/a.txt to two")
        self.assertIn("ok        staging -> prod", out)

    def test_dev_service_behind_its_branch(self):
        self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        self.expect(1, "GAP       dev: app-dev-api against its branch: 0 commit(s), 1 file(s)")

    def test_excluded_path_is_no_gap(self):
        self.runs("dev", self.commit("docs/x.md", "two"))
        self.git("push", "-q", "origin", "main")
        self.expect(0)

    def test_service_built_from_an_excluded_path_is_compared(self):
        self.cfg["repositories"][0]["services"][0]["paths"] = ["docs/gateway"]
        self.runs("dev", self.commit("docs/gateway/x.conf", "two"))
        self.git("push", "-q", "origin", "main")
        self.expect(1, "file   docs/gateway/x.conf")

    def test_file_list_says_when_it_is_cut(self):
        for i in range(25):
            (self.repo / f"src/f{i}.txt").write_text("x")
        self.runs("dev", self.commit("src/a.txt", "two"))
        self.git("push", "-q", "origin", "main")
        self.expect(1, "... showing 20 of 26")

    def test_new_commits_are_fetched(self):
        other = self.dir / "other"
        subprocess.run(["git", "clone", "-q", str(self.dir / "origin.git"), str(other)], check=True, env=self.env)
        (other / "b.txt").write_text("b")
        for a in (["add", "-A"], ["commit", "-qm", "from elsewhere"], ["push", "-q"]):
            subprocess.run(["git", "-C", str(other), *a], check=True, env=self.env)
        self.expect(1, "from elsewhere")

    def test_branches_per_environment(self):
        self.cfg["repositories"][0].update(refs={"dev": "main", "staging": "stg", "prod": "prd"}, services=[])
        self.git("push", "-q", "origin", "main:stg", "main:prd")
        self.expect(0)
        self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        self.expect(1, "GAP       dev -> staging: 1 commit(s), 1 file(s)")

    def test_a_cherry_pick_is_not_a_missing_commit(self):
        self.cfg["repositories"][0].update(refs={"dev": "main", "staging": "stg", "prod": "stg"}, services=[])
        self.git("branch", "stg")
        picked = self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "stg")
        self.env["GIT_COMMITTER_DATE"] = "2001-01-01T00:00:00Z"  # so the picked commit gets another sha
        self.git("cherry-pick", picked)
        self.assertNotEqual(picked, self.git("rev-parse", "HEAD"))
        self.git("push", "-q", "origin", "stg")
        self.expect(0)

    # --- everything below must be INCOMPLETE, never "no gap" -------------------------------------------------

    def test_unreadable_service(self):
        del self.cloud["p-prod/app-prod-api"]
        self.expect(2, "NOT READ  app prod app-prod-api", "PERMISSION_DENIED", "No gap in the part that was read")

    def test_incomplete_wins_over_gaps_and_still_shows_them(self):
        self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        del self.cloud["p-prod/app-prod-api"]
        self.expect(2, "INCOMPLETE", "gap item(s)")

    def test_empty_answer(self):
        self.cloud["p-prod/app-prod-api"] = None
        self.expect(2, "not JSON")

    def test_missing_gcloud(self):
        (self.dir / "bin" / "gcloud").unlink()
        git_only = self.dir / "gitbin"
        git_only.mkdir()
        (git_only / "git").symlink_to(subprocess.run(["which", "git"], capture_output=True, text=True).stdout.strip())
        self.env["PATH"] = str(git_only)
        self.expect(2, "NOT READ")

    def test_split_traffic(self):
        self.cloud["p-prod/app-prod-api"]["traffic"] = [{"revisionName": "a", "percent": 50}, {"revisionName": "b", "percent": 50}]
        self.expect(2, "traffic goes to 2 revisions")

    def test_the_serving_revision_is_read_not_the_newest(self):
        new = self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        for e in ("dev", "staging"):
            self.runs(e, new)
        self.cloud["p-prod/app-prod-api-2"] = {"spec": {"containers": [{"image": f"x/api:{new}"}]}}
        self.expect(1, "GAP       staging -> prod")

    def test_two_containers_need_a_name(self):
        rev = self.cloud["p-prod/app-prod-api-1"]["spec"]["containers"]
        rev[0]["name"] = "api"
        rev.append({"name": "side", "image": "x/side:1"})
        self.expect(2, "2 matching containers")

    def by_digest(self, env, tags):
        """An image deployed as this repository's deploy.yml does it: repository@digest, no tag."""
        digest = "sha256:" + "a" * 64
        path = f"reg/{env}/api"
        self.runs(env, "unused")
        self.cloud[f"p-{env}/app-{env}-api-1"]["spec"]["containers"][0]["image"] = f"{path}@{digest}"
        self.cloud[path] = [{"tag": f"projects/p/tags/{t}", "image": path, "version": f"projects/p/versions/{digest}"} for t in tags]
        self.cloud[path].append({"tag": "projects/p/tags/" + "b" * 40, "image": path, "version": "projects/p/versions/sha256:" + "c" * 64})

    def test_image_by_digest_is_looked_up_in_the_registry(self):
        new = self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        self.runs("dev", new)
        self.by_digest("staging", ["latest", self.first])
        self.expect(1, f"staging: app-staging-api at {self.first[:12]}", "GAP       dev -> staging: app-{env}-api: 1 commit(s)")

    def test_image_by_digest_that_names_no_single_commit(self):
        for tags, text in (([], "has 0 tag(s), which name 0 commits"), (["latest"], "has 1 tag(s), which name 0 commits"),
                           ([self.first, self.commit("src/a.txt", "two")], "has 2 tag(s), which name 2 commits")):
            with self.subTest(tags=tags):
                self.by_digest("prod", tags)
                self.expect(2, "NOT READ  app prod app-prod-api", text)

    def test_image_by_digest_with_an_unreadable_registry(self):
        self.by_digest("prod", [self.first])
        del self.cloud["reg/prod/api"]
        self.expect(2, "NOT READ  app prod app-prod-api", "PERMISSION_DENIED")

    def test_a_branch_name_as_tag_is_not_a_commit(self):
        self.runs("prod", "main")
        self.expect(2, "'main' is not a commit or release tag")

    def test_release_tag_label_and_env_sources(self):
        self.git("tag", "v1.0.0")
        self.runs("prod", "v1.0.0")
        self.expect(0)
        for source, extra in (("label:commit", {"metadata": {"labels": {"commit": self.first}}}),
                              ("env:COMMIT", {"spec": {"containers": [{"image": "x", "env": [{"name": "COMMIT", "value": self.first}]}]}})):
            self.cfg["commit_from"] = source
            for e in ("dev", "staging", "prod"):
                self.runs(e, "ignored", **extra)
            self.expect(0)

    def test_a_path_that_matches_nothing(self):
        self.cfg["repositories"][0]["services"][0]["paths"] = ["scr"]
        self.expect(2, "path 'scr' exists in no environment")

    def test_fetch_failure(self):
        (self.dir / "origin.git").rename(self.dir / "gone.git")
        self.expect(2, "NOT READ  app: git fetch")

    def test_missing_branch(self):
        self.cfg["repositories"][0]["refs"]["dev"] = "nope"
        self.expect(2, "no branch 'nope'")

    def test_a_branch_deleted_on_the_remote_is_not_read_from_the_local_copy(self):
        self.cfg["repositories"][0].update(refs={"dev": "main", "staging": "stg", "prod": "main"}, services=[])
        self.git("push", "-q", "origin", "main:stg")
        self.expect(0)
        subprocess.run(["git", "-C", str(self.dir / "origin.git"), "branch", "-D", "stg"], check=True, env=self.env, capture_output=True)
        self.expect(2, "no branch 'stg'")

    def test_shallow_clone(self):
        self.commit("src/a.txt", "two")
        self.git("push", "-q", "origin", "main")
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{self.dir}/origin.git", str(self.dir / "shallow")],
                       check=True, env=self.env)
        self.cfg["repositories"][0]["path"] = "shallow"
        self.expect(2, "shallow clone")

    def test_one_unreadable_repository_among_two(self):
        self.cfg["repositories"].append({**self.cfg["repositories"][0], "name": "second", "path": "missing"})
        self.expect(2, "NOT READ  second")

    def test_bad_configs(self):
        good = json.dumps(self.cfg)
        for name, change in {
            "placeholder": lambda c: c.update(region="<region>"),
            "empty value": lambda c: c.update(region=" "),
            "no repositories": lambda c: c.update(repositories=[]),
            "typo": lambda c: c["repositories"][0].update(service=[]),
            "missing ref": lambda c: c["repositories"][0]["refs"].pop("prod"),
            "deployed without services": lambda c: c["repositories"][0].update(services=[]),
            "empty paths": lambda c: c["repositories"][0]["services"][0].update(paths=[]),
            "one environment": lambda c: c.update(environments=c["environments"][:1]),
        }.items():
            with self.subTest(name):
                self.cfg = json.loads(good)
                change(self.cfg)
                self.expect(2, "nothing was checked. Config:")

    def test_the_example_is_refused_until_filled_in_and_valid_after(self):
        rc, out = self.run_on(EXAMPLE)
        self.assertEqual(2, rc)
        self.assertIn("is not filled in", out)
        import re
        self.cfg = json.loads(re.sub(r"<([^<>]*)>", "app", EXAMPLE.read_text()))
        self.cfg["repositories"][0]["path"] = "work"
        out = self.expect(2, "NOT READ  other")  # accepted: it got as far as reading repositories
        self.assertNotIn("Config:", out)


if __name__ == "__main__":
    unittest.main()
