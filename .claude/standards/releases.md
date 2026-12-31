# Standard: Releases and Versions

**Applies to:** every change that reaches staging or production. The step-by-step procedure is
[`../workflows/release.md`](../workflows/release.md).

Once a product has users there are no ad-hoc deployments. Every change reaches staging and production
as a **numbered release**, so there is a history of what went where.

> **Scope of the tooling.** [`docs/ci-gate-and-releases.md`](../../docs/ci-gate-and-releases.md) describes it.
> `eng/verify.sh` applies the version guard everywhere. The guard before a deployment, the promotion of one
> image between environments and the production release gate exist for **Google Cloud (Cloud Run) only**,
> and only in a repository whose Deploy workflow calls them. The Azure deployment path works as it did
> before and has none of them. Where the tooling is absent these rules still apply, by hand.

## The version number

`MAJOR.MINOR.PATCH` plus a build number, for example `v1.4.2 (build 418)`. The number lives in the
`VERSION` file at the repository root and is shown in the application's footer.

| Part | Changes when |
|---|---|
| MAJOR | a large or breaking change |
| MINOR | a planned release that carries features |
| PATCH | fixes and hotfixes |
| Build | every build, set by CI. It only goes up |

- **The first commit of a new release round bumps `VERSION`**, on the main line and on a hotfix
  branch. A release step that has not happened yet is not a reason to leave it behind.
- **Once the tag `v<VERSION>` exists, no other commit may be built under that number.** The version
  guard refuses it. *Why:* otherwise two different builds show one version and nobody can tell them
  apart.

## Environments

| Environment | Purpose | Receives |
|---|---|---|
| dev | the team's own testing | any change that passed the gate, at any time |
| staging | acceptance testing | a build of the next numbered release, with notes listing its tickets |
| production | the live system | **only the exact image approved on staging**, never rebuilt |

The Deploy workflow sends every merge to `main` to dev and on to staging, so **what holds staging back is
the approval on its GitHub environment**. Several builds can carry one version until it is tagged; the
build number tells them apart. The tag is made when a staging build is accepted for production.

Nothing reaches production without passing staging, hotfixes included. *Why:* a rebuild is a different
artefact from the one that was tested, even from the same commit.

## Two release lines

A fix to what is on staging must never wait for, or carry, new work.

- **New work** goes to the main line and becomes the next MINOR.
- **A fix to the release on staging** is the next PATCH. Cut its branch from the release **tag**, or, while
  that release has no tag yet, from the exact commit staging runs. Never cut it from the main line. Apply
  the same fix to the main line so the next MINOR keeps it.

## Urgency

The named business owner sets the urgency of a bug. A blocker goes out as a PATCH the same day,
through dev and a quick staging check. Everything else waits for the next planned release.

## Every promotion starts and ends with the gap check

```bash
python3 -I scripts/promotion-gap.py --config promotion-gap.config.json
```

The config file is yours to write: copy `scripts/promotion-gap.config.example.json` and name your
repositories, branches and services.

1. **Before:** its output is the checklist. Every commit and file it lists is promoted, or given a
   written reason.
2. **After:** run it again and quote the result. A promotion is not done while it exits non-zero
   without an explanation.
3. It always reads every configured repository and environment. *Why:* the repository nobody named is
   the one that gets missed.

It does not see settings that live only in the secret store, access policies, the load balancer or the
identity provider. Read those back separately.

## Before and after a deploy

- **Name the rollback target and check that it is real.** For a first deployment say "there is no
  previous revision"; a blank reads as "not filled in yet".
- **Deploy a shared dependency (the gateway) after the services behind it.** A fault in it looks like
  everything failing at once.
- **Read the configuration back from the running service and quote it**: image digest, version,
  ingress, egress, scaling limits. Prove first that the query returns a value somewhere, because a
  wrong field path and an unset field look the same.
- **A report about staging or production names the version and the build.**

## Related

[`done-and-evidence.md`](done-and-evidence.md) · [`business-rules.md`](business-rules.md) · [`git-approval-policy.md`](git-approval-policy.md) · [`../workflows/release.md`](../workflows/release.md)
