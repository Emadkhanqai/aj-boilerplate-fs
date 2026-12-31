#!/usr/bin/env python3
"""Read and validate the release version, and compose the values baked into an image.

The version is `MAJOR.MINOR.PATCH` in the committed `VERSION` file, the only place it is written. The build number is
the run number of the CI workflow that builds the images. See docs/ci-gate-and-releases.md.

    release-version.py --build 42 --commit <40-hex sha>      prints KEY=VALUE lines for $GITHUB_OUTPUT
    release-version.py --check                               validates VERSION only

Exit 0 = valid. Exit 1 = VERSION missing, empty, or not exactly `MAJOR.MINOR.PATCH`, with an `::error::` line saying
which. It fails closed: an image with no valid version cannot be mapped to a release.

A pre-release suffix (`1.0.0-rc1`) is refused on purpose: the build number already tells two builds apart.
"""

import argparse
import re
import sys
from pathlib import Path

SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def read_version(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as e:
        raise ValueError(f"{path} cannot be read ({e}).") from e
    version = text.strip()
    # One line only: a stray second line would otherwise be baked into an environment variable and an image label.
    if not SEMVER.fullmatch(version):
        raise ValueError(f"{path} must hold exactly MAJOR.MINOR.PATCH (for example 1.0.0); it holds {text!r}.")
    return version


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--file", default="VERSION")
    ap.add_argument("--check", action="store_true", help="validate VERSION and print nothing else")
    ap.add_argument("--build", help="CI run number, a positive integer")
    ap.add_argument("--commit", help="the commit sha; the first 7 characters are baked in")
    a = ap.parse_args(argv)
    try:
        version = read_version(Path(a.file))
        if a.check:
            print(f"VERSION ok: {version}")
            return 0
        if not (a.build and re.fullmatch(r"[1-9][0-9]*", a.build)):
            raise ValueError(f"--build must be a positive integer (got {a.build!r}).")
        if not (a.commit and re.fullmatch(r"[0-9a-f]{40}", a.commit)):
            raise ValueError(f"--commit must be a 40-character lowercase sha (got {a.commit!r}).")
    except ValueError as e:
        print(f"::error::release version: {e}")
        return 1
    print(f"version={version}\nbuild={a.build}\ncommit={a.commit[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
