---
description: Run the local pre-push gate (fast checks and affected tests) and report readiness. Never pushes.
---

# /pre-push

Run the local gate and report whether the commit is ready to be verified in CI. **This command never
pushes.** The full suite runs in CI on the exact commit, not here
([`../standards/git-approval-policy.md`](../standards/git-approval-policy.md)).

## Do this, in order (stop and fix on the first hard failure)

1. `git status` and `git diff --stat` — the tree is committed and the change is understood.
2. Run [`/qa`](qa.md) — build, format, lint, typecheck, unit and architecture tests, the **affected**
   integration and end-to-end tests, dependency audit, secret scan.
3. **Only when SonarQube is on for this project (`SONAR_GATE=1`) or the user asked for it:** run
   [`/quality-gate`](quality-gate.md). Otherwise say "SonarQube: not run (off)".
4. Confirm the documentation caught up with the code: the OpenAPI snapshot in `docs/api/`, any
   new ADR in `docs/adr/`, and `CLAUDE.md` if a convention changed. The `session-handoff` hook
   flags this drift — do not ignore its report.

## Enforce

- Any red check → find the cause, fix it, rerun. A re-run that passes is not a cause.
- Each gate you quote has shown in this run that it can fail
  ([`../standards/testing.md`](../standards/testing.md#trusting-a-result)).
- **Never suppress an issue to pass a gate** without explicit user approval and a documented reason.

## Report

Print the real output for: git status, build, format, tests (which affected suites, by which filter),
frontend lint/typecheck/test/build, dependency audit, secret scan, and SonarQube if it ran. Then say
what was **not** run, list the remaining risks and suggest a commit message.

**Then ask for explicit approval** to run `eng/verify.sh <sha>` (it pushes a temporary branch) and to
push the branch for its pull request. Do neither before the answer.

The full procedure, including the exact commands, is
[`../workflows/pre-push-quality-gate.md`](../workflows/pre-push-quality-gate.md). Use
[`../templates/pull-request.md`](../templates/pull-request.md) for the PR description.
