# ADR-0013: The full suite runs in CI before a commit is proposed, and one image goes to every environment

**Status:** Accepted
**Date:** 2026-12-31
**Deciders:** Boilerplate maintainers
**Supersedes:** —

---

## Context

Two questions had no reliable answer.

**Does this commit pass everything?** The full suite needs a database container, a browser and a production
build. On a developer's machine it is slow, it competes with everything else running there, and it differs from CI
in the ways that matter: fonts, processor count, installed tools. So people ran part of it and learned the
rest from a red pull request.

**What is running in production?** Nothing recorded a version. No screen, endpoint or image label said which
build was live. And each environment **rebuilt** the Auth and web images from the same commit. The same source
built twice is not the same image: base images and packages move between builds. What reached production was,
strictly, an image nobody had tested.

## Decision

1. **`eng/verify.sh` runs the build, test and audit workflows on one exact commit before it is
   proposed**, by pushing it to a temporary `verify/` branch. The container image scan (`supply-chain.yml`) is not
   part of it and runs on the pull request. It passes only if every run that push created succeeded, and no run at all is a
   failure. The `Verify` workflow *calls* the CI workflows, so there is no second copy to drift.
2. **A pull request with exactly the verified content does not run the build and tests again.** Any doubt runs
   them. Audits and scans always run, and `main` always runs everything.
3. **`VERSION` is the only place a version is written**, the CI run number is the build number, and a version
   whose tag exists cannot be built from another commit.
4. **On Google Cloud, dev builds and nothing else does.** Staging and production receive the same digests.
5. **On Google Cloud, production needs a release tag** on the commit, and staging must have run what dev built.

The pull request and its human review stay the way into `main`. How to use all of it is in
[docs/ci-gate-and-releases.md](../ci-gate-and-releases.md).

## Consequences

### Positive

- A pull request is opened on a commit already known to be green.
- "Which build is this?" is answered by the footer, the API and the image itself.
- Production runs the bytes that were tested. If they cannot be copied, the deployment fails.
- Production is harder to reach than before: a merge alone no longer gets there.

### Negative

- `verify.sh` pushes a branch, so it needs push access, and it takes as long as CI does.
- A verified commit is tested twice in all: by `Verify` and again on `main`. That is deliberate. The run on
  `main` produces the migration bundle, and it is the only one that tests what was actually merged.
- Every commit after a release must raise `VERSION` before it can be verified or deployed.
- Production waits for a person to push a tag and re-run one job.
- The staging and production identities must be able to read the registry below them.

### Neutral

- Azure keeps the behaviour it had. Its deployment has only the API image, built elsewhere.
- Decisions 4 and 5 are wired into the Deploy workflow of `aj-boilerplate-fs` only. `aj-boilerplate-be` carries
  the scripts but its Deploy workflow does not call them, and `aj-boilerplate-fe` has no Deploy workflow.
- The API image is still built outside the Deploy workflow. It is promoted by digest, but its version is only
  as good as the build arguments it was given.

## Alternatives considered

### Run the full suite locally before every push

What we had. It is slow, it fails for reasons that belong to the machine, and a pass does not predict CI.

### A merge queue

GitHub can test the merged result before merging. It needs an organisation-owned repository and, for private ones,
a paid plan, and it answers after review, not before. It can be added later without undoing this.

### Rebuild in each environment with everything pinned

Reproducible builds would make the images equal. That means pinning every base image and system package, and
proving the result. Copying one image is simpler, and the digest is its own proof.

### Fall back to a build when the copy fails

Convenient, and it removes the guarantee exactly when something is already wrong. Rejected.

### Release automatically when staging is healthy

Healthy is not the same as accepted. A tag is a small, deliberate and recorded act.

### Doing nothing

Rejected: see Context.

## Verification

- `bash eng/test-all.sh` covers every script, including each refusal. The `Release tooling` workflow runs it.
- The deployment half has **not** been exercised against a cloud project. The first real deployment is its test.
- Signals that should trigger a superseding ADR: an environment needs an image built differently, or the team
  adopts a merge queue.

## References

- [The CI gate, versions and releases](../ci-gate-and-releases.md)
- [ADR-0002](0002-dual-cloud-provider-behind-one-switch.md), the two clouds
- [ADR-0006](0006-three-repository-split.md) and [ADR-0011](0011-scripted-one-way-derivation-for-the-three-repositories.md): the
  scripts are written to work unchanged in all three repositories
