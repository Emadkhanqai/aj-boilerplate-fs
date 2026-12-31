---
description: Optional. Run SonarQube on request and require zero Blocker/Critical/Major. Off by default.
---

# /quality-gate

The SonarQube gate, **run on request** or in a project that switched it on (`SONAR_GATE=1`). It is not
part of the normal push flow — see
[`../standards/git-approval-policy.md`](../standards/git-approval-policy.md). Assumes build and tests are already green — if they are not, run
[`/qa`](qa.md) first.

Targets **SonarQube Community Build** (free, self-hosted). Community analyses one branch — the
default branch — so no step below names a branch or a pull request.

## Steps

1. Ensure the solution builds so the scanner has fresh analysis input.
2. Run the scanner:
   ```bash
   dotnet sonarscanner begin \
     /k:"$SONAR_PROJECT_KEY" \
     /d:sonar.host.url="$SONAR_HOST_URL" \
     /d:sonar.token="$SONAR_TOKEN" \
     /d:sonar.cs.opencover.reportsPaths="**/coverage.opencover.xml"

   dotnet build --no-incremental
   dotnet test --collect:"XPlat Code Coverage"

   dotnet sonarscanner end /d:sonar.token="$SONAR_TOKEN"
   ```
   Never add `sonar.branch.name` or `sonar.pullrequest.*` — those need Developer Edition or
   above. For the TypeScript half, use the plain `sonar-scanner` CLI with its own project key;
   see [`../standards/sonarqube.md`](../standards/sonarqube.md).
3. Read the results over the SonarQube MCP:
   - `get_project_quality_gate_status`
   - `search_sonar_issues_in_projects` filtered to `BLOCKER,CRITICAL,MAJOR`
   - `search_security_hotspots` for the security review
   - Resolve the project key first, then call each tool with **no `branch` and no
     `pullRequest` argument**. Omitting both queries the default-branch analysis, which is the
     only analysis Community Build has.

## Rules

- **Blocker / Critical / Major must be zero for this gate to pass.** Fix → rebuild → rescan →
  repeat. Minor / Info are triaged.
- Coverage on new code ≥80%.
- **Do not suppress an issue to pass the gate** without explicit user approval and a recorded
  reason. `// NOSONAR`, "won't fix", and narrowing the scanned scope all count as suppression.
- If the server is unreachable, the gate has **not** passed. Say so — do not proceed as if it
  had.

See [`../standards/sonarqube.md`](../standards/sonarqube.md).
