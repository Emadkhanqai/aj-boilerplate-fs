# Standard: Git Approval Policy

**Status:** Enforced · **Applies to:** every agent and contributor.

This is the most important operational rule in the harness. It exists because pushing code has
consequences that are hard to reverse: CI triggers, deployments, shared history, and external
visibility.

## The rule

> **Never push without explicit user approval — every time.**

- No `git push` to any branch or any remote until the user explicitly authorises *that
  specific push*.
- Approval is **not durable.** Approval to push once is not approval to push again. Ask again
  for the next push.
- Approval for one branch or remote does not transfer to another.
- **`eng/verify.sh <sha>` pushes too**: it publishes the commit to a temporary `verify/<sha>` branch
  so CI can run on it. It needs approval like any push. One question may ask for both ("run CI on
  `<sha>`, then open the pull request from `<branch>`") as long as it names both.
- **"Commit" is ordinary local work; "push" is the gated action.**

## What agents MAY do without asking

- `git status`, `git diff`, `git log`, `git add`, `git commit`
- Create and switch local branches
- Stage and organise work locally

## What agents MUST NOT do without explicit, current approval

- `eng/verify.sh`, and `git push` in any form — including `--force`, `--force-with-lease`, `--tags`,
  `--set-upstream`
- Open or update a pull request that triggers remote CI
- Any command that publishes local state to a remote

`git push --force`, `--force-with-lease`, `git reset --hard`, and `git clean -fdx` are
additionally blocked outright by the [`block-dangerous`](../hooks/block-dangerous.sh) hook —
approval does not unblock them, because rewriting shared history is a human decision made
deliberately outside an agent session.

## Preconditions for even *proposing* a push

A push may be proposed only after **all** of the following are true:

1. The working tree is committed and clean — no stray changes.
2. The **fast checks** pass locally: build with warnings as errors, format, lint, type-check, unit and
   architecture tests, dependency audit, secret scan.
3. The **affected** integration and end-to-end tests pass locally, and each gate you quote has shown it
   can fail — see [`testing.md`](testing.md#trusting-a-result).
4. **Only if SonarQube is switched on** for this project or was asked for: zero open Blocker, Critical
   or Major — see [`sonarqube.md`](sonarqube.md). It is off by default.
5. A short summary of what will be pushed, and what was not checked, has been presented to the user.

You do **not** run the full integration and end-to-end suites locally first. CI does that.

Only then may the agent ask: *"Ready to push `<branch>` to `<remote>`. Approve?"* — and wait
for an explicit yes.

## From commit to `main`

```
fast checks + affected tests   (local)
        │
        ▼
explicit approval ──► eng/verify.sh <sha>   full suite in CI, on that exact commit
        │
        ▼
pull request ──► CI green ──► /review + a human ──► merge
```

- **The full suite is green in CI for the exact commit before it lands.** A commit already verified is
  not run twice. If the branch gets a new commit, that commit is verified again.
- `eng/verify.sh` exits 0 only when every run for that commit succeeded. Look at every attempt.
- **A red test blocks landing** until its cause is known. A re-run that passes is not a cause.
- **Pull requests and human review stay mandatory.** A green CI run replaces neither.
- A ticket with an open business question does not land
  ([`asking-questions.md`](asking-questions.md#4-an-open-question-keeps-the-work-off-the-shared-environments)).

*Why:* running the full suite on every laptop is slow and fails for local reasons, and it proves
nothing about the commit that lands. One clean run in CI on that commit does.

## Branch discipline

- **Never commit feature work directly to `main`.** Branch first.
- Branch naming: `feature/<short-desc>`, `fix/<short-desc>`, `chore/<short-desc>`.
- Commit messages: imperative mood, scoped, explaining the *why*. One logical change per
  commit.
- **Never add AI or assistant attribution** — no "Co-Authored-By", no "Generated with …", no
  tool credit — in commits, pull requests, documentation, or code. Anywhere. Ever.

## Related

[`testing.md`](testing.md) · [`releases.md`](releases.md) · [`sonarqube.md`](sonarqube.md) · [`../commands/pre-push.md`](../commands/pre-push.md) · [`../workflows/pre-push-quality-gate.md`](../workflows/pre-push-quality-gate.md) · [`../workflows/release.md`](../workflows/release.md) · [`../hooks/block-dangerous.sh`](../hooks/block-dangerous.sh)
