---
description: Run the local quality gate — build, format, lint, typecheck, unit and architecture tests, affected integration and E2E tests, dependency audit, secret scan. Never pushes.
---

# /qa

The local gate. Run it before [`/review`](review.md) and before proposing any push.
**This command never pushes.** It runs every fast check and only the **affected** slow tests; the full
integration and end-to-end suites run in CI (`eng/verify.sh <sha>`).

## Backend

```bash
cd src/backend
dotnet restore
dotnet build --no-incremental                      # warnings are errors
dotnet format --verify-no-changes                  # style gate
dotnet test tests/AjBoilerplate.UnitTests
dotnet test tests/AjBoilerplate.ArchitectureTests
dotnet test tests/AjBoilerplate.Auth.Tests          # when the Auth service changed
dotnet test tests/AjBoilerplate.IntegrationTests --filter "FullyQualifiedName~<AffectedClass>"   # affected only
dotnet list package --vulnerable --include-transitive
```

## Frontend

```bash
cd src/frontend
npx nx run-many -t lint test build                 # build also checks the templates
npm run typecheck
npx nx e2e web-e2e -- <affected>.spec.ts           # affected journeys only
npm audit --audit-level=high
```

## Secrets

```bash
gitleaks detect --no-banner --redact               # or: .claude/hooks/secret-scan.sh
```

## Static analysis (optional)

SonarQube is off by default. Run [`/quality-gate`](quality-gate.md) only when the project has switched
it on (`SONAR_GATE=1`) or the user asked for it.

## Enforce

- **Any red check → fix the cause and rerun.**
- **Prove each gate can fail** before you quote its green: plant a mistake in a file you changed, show
  the failure, restore, rerun ([`../standards/testing.md`](../standards/testing.md#trusting-a-result)).
- Coverage on new code: aim for ≥80%.
- Any high-severity dependency advisory → resolve or document an accepted risk.
- Any secret finding → **stop**. Rotate the secret first, then remove it from history.

## Report

Print each step's real result — not a summary of what you expected. Say which slow tests you ran and
by which filter, what was left to CI, whether SonarQube ran, and the remaining risks.

**Then stop and ask for explicit push approval.** Do not push.
