#!/usr/bin/env python3
"""Cases for prod-release-gate.py, against a throwaway git remote. No network, no cloud."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("prod-release-gate.py")
IMAGES = {name: "sha256:" + c * 64 for name, c in (("api", "1"), ("auth", "2"), ("auth-migrate", "3"), ("web", "4"))}


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.repo = self.dir / "remote"
        self.git("init", "-q", str(self.repo), at=None)
        self.old, self.head = self.commit(), self.commit()

    def git(self, *args, at="repo"):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        for who in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{who}_NAME"], env[f"GIT_{who}_EMAIL"] = "t", "t@example.invalid"
        where = ["-C", str(self.repo)] if at else []
        return subprocess.run(["git", *where, *args], check=True, capture_output=True, text=True, env=env).stdout.strip()

    def commit(self):
        self.git("commit", "-q", "--allow-empty", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def gate(self, version="1.1.0", commit=None, dev=IMAGES, staging=IMAGES, remote=None, images=None):
        files = []
        for name, data in (("dev", dev), ("staging", staging)):
            f = self.dir / f"{name}.json"
            f.write_text(data if isinstance(data, str) else json.dumps(data))
            files += [f"--{name}", str(f)]
        out = self.dir / "out"
        out.write_text("")
        p = subprocess.run([sys.executable, str(SCRIPT), "--version", version, "--commit", commit or self.head, *files,
                            "--remote", str(remote or self.repo),
                            *(["--images", images] if images is not None else [])], capture_output=True, text=True,
                           env={**os.environ, "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(self.dir / "s")})
        return p.returncode, p.stdout, out.read_text().strip()

    def refused(self, text, **kw):
        rc, out, written = self.gate(**kw)
        self.assertEqual((rc, written), (1, "approved=false"), out)
        self.assertIn("::error::prod release gate: REFUSED", out)
        self.assertIn(text, out)

    def test_tagged_commit_with_the_same_images_is_approved(self):
        self.git("tag", "v1.0.0", self.old)
        self.git("tag", "v1.1.0", self.head)
        self.assertEqual(self.gate()[::2], (0, "approved=true"))

    def test_an_annotated_tag_counts(self):
        self.git("tag", "-a", "-m", "r", "v1.1.0", self.head)
        self.assertEqual(self.gate()[::2], (0, "approved=true"))

    def test_a_full_image_reference_is_compared_by_its_digest(self):
        self.git("tag", "v1.1.0", self.head)
        ref = {**IMAGES, "api": "registry.example/x/api@" + IMAGES["api"]}
        self.assertEqual(self.gate(dev=ref)[::2], (0, "approved=true"))

    def test_no_tag_is_not_released_and_not_an_error(self):
        self.git("tag", "v1.0.0", self.old)
        self.git("tag", "v11.1.0", self.old)  # contains "1.1.0" and is another version
        rc, out, written = self.gate()
        self.assertEqual((rc, written), (0, "approved=false"))
        self.assertIn("NOT RELEASED", out)
        self.assertIn(self.head, out)

    def test_a_branch_named_like_the_tag_is_not_a_release(self):
        self.git("branch", "v1.1.0", self.head)
        self.assertEqual(self.gate()[::2], (0, "approved=false"))

    def test_tag_on_another_commit(self):
        self.git("tag", "v1.1.0", self.old)
        self.refused("is tagged on commit " + self.old[:7])

    def test_annotated_tag_on_another_commit(self):
        self.git("tag", "-a", "-m", "r", "v1.1.0", self.old)
        self.refused("is tagged on commit " + self.old[:7])

    def test_a_newer_release_exists(self):
        self.git("tag", "v1.1.0", self.head)
        self.git("tag", "v1.10.0", self.head)  # newer by number, older by spelling than v1.2.0
        self.refused("v1.10.0 is already released")

    def test_staging_ran_another_image(self):
        self.git("tag", "v1.1.0", self.head)
        for image in IMAGES:
            with self.subTest(image=image):
                self.refused(f"the {image} image staging ran", staging={**IMAGES, image: "sha256:" + "f" * 64})

    def test_a_repository_that_deploys_fewer_images_says_which(self):
        self.git("tag", "v1.1.0", self.head)
        fewer = {"api": IMAGES["api"], "auth": IMAGES["auth"]}
        self.assertEqual(self.gate(dev=fewer, staging=fewer, images="api,auth")[::2], (0, "approved=true"))
        self.refused("no digest for the auth-migrate image", dev=fewer, staging=fewer)
        self.refused("list of images to compare is not usable", images="")

    def test_missing_or_malformed_digests(self):
        self.git("tag", "v1.1.0", self.head)
        for bad in ("", None, "latest", "sha256:abc", "registry.example/web:tag"):
            with self.subTest(bad=bad):
                self.refused("staging reported no digest for the web image", staging={**IMAGES, "web": bad})
        self.refused("dev reported no digest for the api image", dev={})
        self.refused("could not be read", dev="not json")

    def test_unreadable_remote_or_bad_input(self):
        self.refused("could not be read", remote=self.dir / "nowhere")
        self.refused("is not MAJOR.MINOR.PATCH", version="1.1")
        self.refused("is not a full commit sha", commit="abc")


if __name__ == "__main__":
    unittest.main()
