#!/usr/bin/env python3
"""Cases for eng/release-version.py: every malformed VERSION must exit 1 with its message."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("release-version.py")
SHA = "a" * 40


def run(content, *args):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "VERSION"
        if content is not None:
            f.write_text(content, encoding="utf-8")
        p = subprocess.run([sys.executable, str(SCRIPT), "--file", str(f), *args], capture_output=True, text=True)
    return p.returncode, p.stdout


class ReleaseVersion(unittest.TestCase):
    def test_valid_version_prints_the_baked_values(self):
        rc, out = run("1.0.0\n", "--build", "42", "--commit", SHA)
        self.assertEqual(rc, 0)
        self.assertEqual(out.split(), ["version=1.0.0", "build=42", "commit=aaaaaaa"])

    def test_check_accepts_a_valid_file(self):
        self.assertEqual(run("12.0.103", "--check")[0], 0)

    def test_malformed_or_missing_version_fails_with_a_message(self):
        for bad in [None, "", "\n", "1.0", "v1.0.0", "1.0.0-rc1", "01.0.0", "1.0.0\n2.0.0\n", "1.0.0 # x"]:
            with self.subTest(bad=bad):
                rc, out = run(bad, "--check")
                self.assertEqual(rc, 1)
                self.assertIn("::error::release version:", out)

    def test_build_and_commit_are_validated(self):
        for args in [("--build", "0", "--commit", SHA), ("--build", "x", "--commit", SHA),
                     ("--build", "7", "--commit", "abc"), ("--commit", SHA)]:
            with self.subTest(args=args):
                self.assertEqual(run("1.0.0", *args)[0], 1)

    def test_the_committed_version_file_is_valid(self):
        p = subprocess.run([sys.executable, str(SCRIPT), "--check", "--file", str(SCRIPT.parent.parent / "VERSION")],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout)


if __name__ == "__main__":
    unittest.main()
