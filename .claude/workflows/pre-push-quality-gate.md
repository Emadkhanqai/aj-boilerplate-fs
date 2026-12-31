# Workflow: Pre-Push Quality Gate

> **Model routing (do first):** see [`../model-routing.md`](../model-routing.md). Final review
> judgement → frontier tier; the *fixes* it produces → workhorse tier.

**Run before every push is proposed.** The slash-command form is
[`/pre-push`](../commands/pre-push.md); the local sweep is [`/qa`](../commands/qa.md).

The work is split: **locally** the fast checks and the affected tests, **in CI** the full suite on the
exact commit. The policy and its reasons are in
[`../standards/git-approval-policy.md`](../standards/git-approval-policy.md).

## 1. Locally (stop and fix on the first hard failure)

```bash
# Understand the change
git status
git diff --stat

# Backend
cd src/backend
dotnet restore
dotnet build --no-incremental          # zero errors; warnings are errors
dotnet format --verify-no-changes      # style gate
dotnet test tests/AjBoilerplate.UnitTests
dotnet test tests/AjBoilerplate.ArchitectureTests
dotnet test tests/AjBoilerplate.IntegrationTests --filter "FullyQualifiedName~<AffectedClass>"
dotnet list package --vulnerable --include-transitive

# Frontend
cd ../frontend
npx nx run-many -t lint test build     # the build also checks the templates
npm run typecheck
npx nx e2e web-e2e -- <affected>.spec.ts
npm audit --audit-level=high

# Secrets
gitleaks detect --no-banner --redact
```

For each gate you will quote, first plant a mistake it should catch, show the failure, restore and
rerun ([`../standards/testing.md`](../standards/testing.md#trusting-a-result)).

**SonarQube is optional and off by default.** Run [`/quality-gate`](../commands/quality-gate.md) only
when the project switched it on (`SONAR_GATE=1`) or the user asked. Where it is on, the
[`sonar-pre-push`](../hooks/sonar-pre-push.sh) hook blocks the push until it passes.

## 2. Ask

Report the results, say what was not run, and ask for approval. `eng/verify.sh` publishes the commit
to a temporary branch, so it is a push and needs the same approval.

## 3. In CI

```bash
eng/verify.sh <sha>      # the full suite on that exact commit (.github/workflows/verify.yml)
```

It exits 0 only when every run for the commit succeeded; no run at all is a failure. If any attempt was
red, find out why before going on, even when a later one is green. Then open the pull request.

## Gate rule

- **Any red check blocks landing**, locally or in CI.
- **Never suppress an issue to pass a gate** without explicit approval and a recorded reason.
- A new commit on the branch is a new commit to verify.

## Documentation check

Before declaring the gate green, confirm the docs caught up: the OpenAPI snapshot in
`docs/api/`, a new ADR in `docs/adr/` if a decision was made, and `CLAUDE.md` if a convention
changed. The [`session-handoff`](../hooks/session-handoff.sh) hook flags this drift — read its
report rather than ignoring it.

## After the gate is green

1. The gate report: git status, build, format, tests and their filters, frontend results, dependency
   audit, secret scan, SonarQube if it ran, the CI run for the commit, what was not checked, and the
   remaining risks.
2. [`/review`](../commands/review.md), then a human review. Both are mandatory and a green gate
   replaces neither.
3. **Every push needs its own explicit approval.** It does not carry over — see
   [`../standards/git-approval-policy.md`](../standards/git-approval-policy.md).
