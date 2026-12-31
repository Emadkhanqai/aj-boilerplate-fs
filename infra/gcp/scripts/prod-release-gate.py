#!/usr/bin/env python3
"""May this deployment run go on to prod?  See docs/ci-gate-and-releases.md.

    prod-release-gate.py --version 1.1.0 --commit <sha> --dev <digests.json> --staging <digests.json> [--remote origin]
                         [--images api,auth,auth-migrate,web]

Each digests file is a JSON object of image name -> image reference or digest: what that environment reported it ran.

It writes `approved=true` or `approved=false` to $GITHUB_OUTPUT.

  exit 0, approved=true    the tag `v<version>` exists on the remote and points at exactly this commit, and staging ran
                           exactly the images dev built
  exit 0, approved=false   the tag does not exist yet. The normal state after a merge: staging has the build and nobody
                           has released it. Prod is skipped, not failed
  exit 1                   something is wrong: the tag is on another commit; a newer version is already tagged (an old
                           run is being re-run, and would take prod backwards); an image is missing or differs between
                           dev and staging; or the tags could not be read. Refused, never guessed

The tag is the human decision. This script only checks it, and never creates one. It makes no cloud call.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SHA40 = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"(?:.*@)?(sha256:[0-9a-f]{64})")
IMAGES = "api,auth,auth-migrate,web"  # what one environment runs; a repository that deploys fewer passes --images


class Refused(Exception):
    pass


def key(version: str) -> tuple:
    return tuple(int(n) for n in version.split("."))


def released(remote: str) -> dict:
    """Every release tag on the remote: version -> the commit it points at (peeled, for an annotated tag)."""
    p = subprocess.run(["git", "ls-remote", "--tags", remote], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise Refused(f"the tags of '{remote}' could not be read: {p.stderr.strip()[:300]}")
    plain, peeled = {}, {}
    for line in p.stdout.splitlines():
        sha, _, ref = line.partition("\t")
        name = ref.removeprefix("refs/tags/v")
        into = peeled if name.endswith("^{}") else plain
        name = name.removesuffix("^{}")
        if name != ref and SEMVER.fullmatch(name):
            into[name] = sha
    return {**plain, **peeled}


def digests(file: str, lane: str, images: list) -> dict:
    try:
        data = json.loads(Path(file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"what {lane} ran could not be read ({e})") from e
    if not isinstance(data, dict):
        raise Refused(f"what {lane} ran is not a list of images")
    found = {}
    for image in images:
        m = DIGEST.fullmatch(str(data.get(image) or ""))
        if not m:
            raise Refused(f"{lane} reported no digest for the {image} image ({data.get(image)!r})")
        found[image] = m.group(1)
    return found


def decide(version: str, commit: str, dev: str, staging: str, remote: str, names: str) -> tuple:
    if not SEMVER.fullmatch(version):
        raise Refused(f"'{version}' is not MAJOR.MINOR.PATCH")
    if not SHA40.fullmatch(commit):
        raise Refused(f"'{commit}' is not a full commit sha")
    images = names.split(",")
    if not all(images):
        raise Refused(f"the list of images to compare is not usable ({names!r})")
    tags = released(remote)
    if version not in tags:
        return False, (f"v{version} is not released: no tag v{version}. Staging has this build. To release it, tag "
                       f"commit {commit} as v{version}, push the tag, then re-run this job (not the whole run).")
    if tags[version] != commit:
        raise Refused(f"v{version} is tagged on commit {tags[version][:7]}, and this run is {commit[:7]}. "
                      "Bump VERSION; never move a release tag")
    newer = sorted((v for v in tags if key(v) > key(version)), key=key)
    if newer:
        raise Refused(f"v{newer[-1]} is already released, so this run would take prod backwards to v{version}. To go "
                      "back on purpose, follow 'Rolling back' in docs/ci-gate-and-releases.md")
    built, tested = digests(dev, "dev", images), digests(staging, "staging", images)
    for image in images:
        if built[image] != tested[image]:
            raise Refused(f"the {image} image staging ran ({tested[image]}) is not the one dev built ({built[image]})")
    return True, f"v{version} is tagged at this commit, and staging ran the {len(images)} images dev built."


def write(variable: str, text: str) -> None:
    if os.environ.get(variable):
        with open(os.environ[variable], "a", encoding="utf-8") as f:
            f.write(text + "\n")


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for name in ("--version", "--commit", "--dev", "--staging"):
        ap.add_argument(name, required=True)
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--images", default=IMAGES)
    a = ap.parse_args(argv)
    try:
        approved, reason = decide(a.version, a.commit, a.dev, a.staging, a.remote, a.images)
    except (Refused, OSError, subprocess.SubprocessError) as e:
        print(f"::error::prod release gate: REFUSED: {e}.")
        write("GITHUB_OUTPUT", "approved=false")
        write("GITHUB_STEP_SUMMARY", f"### Prod: REFUSED\n\n{e}.")
        return 1
    print(f"prod release gate: {'APPROVED' if approved else 'NOT RELEASED'}: {reason}")
    write("GITHUB_OUTPUT", f"approved={'true' if approved else 'false'}")
    write("GITHUB_STEP_SUMMARY", f"### Prod: {'released' if approved else 'not released, skipped'}\n\n{reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
