# The CI gate, versions and releases

How a commit is proved before it is proposed, how it gets a version, and how the image that was tested is
the image that reaches production. The reasons are in
[ADR-0013](adr/0013-full-suite-before-landing-and-promotion-by-digest.md); the rules a team follows are in
[the releases standard](../.claude/standards/releases.md).

| Part | Applies to |
|---|---|
| The gate: `eng/verify.sh`, the `Verify` workflow | every repository |
| `VERSION`, the version guard in `eng/verify.sh`, version and build in the footer (frontend) and the API (backend) | every repository |
| The guard before a deployment, promotion by digest and the production release gate | **`aj-boilerplate-fs`, on Google Cloud (Cloud Run) only** |

This page is the same in all three boilerplate repositories, so check which one you have:

- **`aj-boilerplate-fs`**: everything here applies.
- **`aj-boilerplate-be`**: section 1 and the version apply. **Promotion by digest, the production release gate
  and the guard before a deployment are not wired into its Deploy workflow**; section 3 describes the
  full-stack repository. The scripts are included, so they can be wired in.
- **`aj-boilerplate-fe`**: section 1 and the version apply. It has no Deploy workflow and no `infra/`. **Whatever
  builds its image must call the version guard** and pass the release build arguments, as shown in
  [section 2](#2-the-version).

**Azure is unchanged.** An Azure deployment has no version guard of its own, no promotion and no release gate: every
environment deploys the image `API_IMAGE` names, and the approval rules on the GitHub environments are the
only thing between staging and production.

> **Not yet run for real.** The scripts are tested with stubs and throwaway repositories, the workflow steps
> were executed locally with a stubbed cloud, and `promote-image.sh` copied an image between two local
> registries. No deployment to a cloud project has used any of this. Treat the first one as a test.

---

## 1. The gate: the full suite before a commit is proposed

```bash
eng/verify.sh            # or: eng/verify.sh <sha-or-ref>
```

It pushes the exact commit to a temporary branch, `verify/<12-character sha>`, waits for CI on it, prints
every run and every failing job, and deletes the branch. Nothing is deployed.

| Exit | Meaning |
|---|---|
| 0 | the `Verify` workflow ran, and every run this push created succeeded |
| 1 | a run failed, was cancelled or timed out, or **no run appeared**. Silence is never a pass |
| 2 | refused before pushing: uncommitted changes, the commit does not contain the current `main`, or its `VERSION` is already released |

- **A failed GitHub API call is tried again.** Five failures in a row, 30 seconds apart, end the run as failed
  (two for HTTP 401 or 404). It never passes without having read the runs.
- **It pushes a branch.** Any rule your team has about approving pushes applies to it.
- **It does not replace the pull request.** Review by a person stays the way into `main`.
- **It does not scan the container images.** `supply-chain.yml` does, on the pull request, so a commit can pass here
  and still be stopped there.
- **On your machine, run only the tests your change affects.** The full suite is CI's job.
- **An earlier red attempt on the same commit is reported**, even when this one is green. The same code
  red once and green once is a flaky test. Find it.
- It needs `git` and a signed-in `gh`. The settings are listed at the top of the script.

### Not testing the same code twice

When a pull request's content is exactly what `Verify` already passed, its build and test jobs are skipped.
`eng/already_verified.py` decides, and **any doubt means everything runs**. It says yes only when:

- the branch already contains the current base, so the merge has the same content as the verified commit;
- the pull request does not change the CI workflows or the script itself;
- every run on the verify branch, and every attempt of each, succeeded.

Never skipped: the dependency audit, the secret scan and code scanning, because their answers can change
without a commit; and **everything on a push to `main`**, because that run produces the migration bundle a
deployment needs.

A skipped job counts as passed for a required status check. If you make checks required, include
`Already verified?` itself.

---

## 2. The version

`VERSION` at the repository root holds `MAJOR.MINOR.PATCH`, and it is the only place the version is written.
The build number is the run number of the workflow that builds the image: it only goes up.

| Part | Changes when |
|---|---|
| MAJOR | a large or breaking change |
| MINOR | a planned release that carries features |
| PATCH | a fix |

(For the boilerplate itself, [CHANGELOG.md](../CHANGELOG.md) defines the three more precisely.)

**Starting a project from this boilerplate? Set `VERSION` to your own first version** and do not copy the
boilerplate's tags.

**The first commit of a new release changes `VERSION`.** Once the tag `v<VERSION>` exists,
`eng/release-version-guard.sh` refuses any other commit under that number, in `verify.sh` and again before
a Google Cloud deployment builds anything. Two different builds can therefore never read as one release.

### Where it shows

- **The app's footer**: `v1.1.0 (build 42)`, or `Local build` when the image was not built as a release.
- **The API**: `GET /api/v1/version` returns version, build and commit to a signed-in caller, and the
  start-up log has the same line. An API that was not built as a release says `dev`, build 0.
- **The images**: the standard `org.opencontainers.image.version` and `.revision` labels.

In the full-stack repository the web image gets its values from the deploy workflow. In a frontend-only
repository you pass them yourself, with the same commands as below. **You build the API image yourself** (the workflow
only deploys what `API_IMAGE` names), so pass them, or the API will say `dev`:

```bash
bash eng/release-version-guard.sh "$(cat VERSION)" "$(git rev-parse HEAD)"   # in your image pipeline too
docker build \
  --build-arg RELEASE_VERSION="$(cat VERSION)" \
  --build-arg RELEASE_BUILD=<your pipeline's run number> \
  --build-arg RELEASE_COMMIT="$(git rev-parse --short=7 HEAD)" \
  --tag <registry>/api:<commit> <the directory that holds the API's Dockerfile>
```

---

## 3. One build, all the way to production (Google Cloud)

```
merge to main -> version guard -> dev: build -> staging: copy -> release gate -> prod: copy
                                                                     ^
                                              a person tags the commit v<VERSION>
```

1. **Dev** builds the `auth`, `auth-migrate` and `web` images, deploys them, and reports the digest of
   everything it is running, the API included. Deploying the same commit again reuses its images.
2. **Staging** copies those digests into its own registry (`infra/gcp/scripts/promote-image.sh`) and deploys
   them by digest. It never builds. If a digest is missing, the copy fails, or the copied digest differs,
   the deployment fails; there is no fallback build. The API is deployed from the registry dev used, by
   digest: above dev, the `API_IMAGE` variable is ignored.
3. **The release gate** (`infra/gcp/scripts/prod-release-gate.py`) decides whether the run may go on:

   | What it finds | Result |
   |---|---|
   | no tag `v<VERSION>` yet | production is **skipped**. This is the normal state after a merge |
   | the tag is on this commit, and staging ran exactly what dev built | production goes ahead |
   | the tag is on another commit, a newer version is already tagged, a digest is missing or differs, or the tags cannot be read | the run **fails** |

4. **Production** copies staging's digests, the same way.

A plan-only run (`apply` unchecked) builds, copies and gates nothing.

### Releasing to production

1. Test the build on staging. The footer says which one it is.
2. Tag that commit and push the tag, with the same approval as any other push:
   `git tag -a v1.1.0 -m "v1.1.0" <commit> && git push origin v1.1.0`
3. In the Deploy run of that commit, re-run the job **Release gate**. Production follows it. Do not choose
   "Re-run all jobs": that deploys dev and staging again first.

The first commit after the tag raises `VERSION`; the guard refuses it otherwise.

The tag is the act of releasing, so decide who may create one: a tag ruleset for `v*` is a good idea, and
is a repository setting this boilerplate does not make for you. Required reviewers on the `prod`
environment are a second lock, and still recommended.

### Two release lines

The release on staging must not wait for, or carry, work that came later.

- **New work** goes to `main` under the next MINOR.
- **A fix to a release** is the next PATCH of that line. Cut a branch from the release's tag (or, if it was
  never tagged, from the commit staging runs: the footer and the API show it as a build), change
  `VERSION`, fix, and verify with `VERIFY_BASE=<that branch>`. Then run Backend CI and, when it has
  finished, Deploy by hand on that branch. Apply the same fix to `main`.
- A PATCH of an older line cannot go to production once a newer version is tagged. Fix forward instead.

### Rolling back

- **Fast:** send traffic to the previous Cloud Run revision:
  `gcloud run services update-traffic <service> --to-revisions=<revision>=100 --region=<region>`.
  The database is not rolled back, which is why migrations must be additive.
  **Undo it before the next deployment** with `--to-latest`: until then traffic stays on the revision you named,
  and Terraform does not manage traffic, so a new release would deploy and serve nobody.
- **Lasting:** revert the change and release it as the next PATCH.
- Re-running an old Deploy run is refused by the release gate, because it would silently take production
  backwards.

### What it needs

- The staging and production deploy identities need `roles/artifactregistry.reader` on the registry of the
  environment **below**, when that is in another project; and each environment's Cloud Run service agent
  needs it on the registry that holds the API image.
- `skopeo` on the runner. GitHub's Ubuntu runners have it.
- The Deploy workflow has to be able to run at all; see the next section.

### What still stops a deployment

These are properties of the Deploy workflow as it was, and are not changed here:

- **`CLOUD_PROVIDER` must be set** as a repository variable. Until it is, every Deploy run fails.
- **A push starts Deploy and Backend CI together**, and Deploy's `migrate` job needs a *finished* Backend CI
  run for the same commit. Re-run Deploy after Backend CI has finished.
- **In `aj-boilerplate-fs`, a commit that does not touch the backend has no Backend CI run at all**, because that
  workflow filters by path there. Run Backend CI by hand on `main`, then re-run Deploy.

---

## The scripts

| Script | Decides |
|---|---|
| `eng/verify.sh` | did the build, test and audit workflows pass on this exact commit |
| `eng/already_verified.py` | may a pull request skip its build and tests |
| `eng/release-version.py` | is `VERSION` valid; what is baked into an image |
| `eng/release-version-guard.sh` | may this commit be built under this version |
| `scripts/promotion-gap.py` | what one environment has that the next does not ([standard](../.claude/standards/releases.md)) |
| `infra/gcp/scripts/promote-image.sh` | copies one image, by digest, or fails |
| `infra/gcp/scripts/prod-release-gate.py` | may this run go on to production |

`bash eng/test-all.sh` runs the tests of everything under `eng/` and `infra/gcp/scripts/` in a few seconds, with no network. CI runs the same command in
the `Release tooling` workflow.
