# Definition of Done

A change is **done** when all six conditions below are true. Not five. There is no partial
credit, and there is no "done except for".

"Done" here means: merged, deployed to staging, verified there, and safe to leave alone.

---

## 1. Every acceptance criterion is met, each with its own evidence

Every acceptance criterion in the spec maps to at least one test, and that test's passing output is in
the pull request. Not a claim that it passes — the output. The test asserts the outcome a user sees (the
screen, the status, the stored row), not that a request was sent.

A criterion with no test is not met. A test that has never been observed failing has not been shown to
test anything.

No business question about the change is still open. An open question means "partly done".

## 2. The full suite is green in CI on the exact commit

Every workflow that `eng/verify.sh` runs is green: build with warnings as errors, format verification, lint, unit tests,
integration tests, architecture tests, E2E, dependency vulnerability scanning, secret scanning, and code
scanning. The run is for **this** commit (`eng/verify.sh <sha>`), and every attempt on it counts: a red
one is explained, not re-run until it goes away. Locally you run the fast checks and the affected tests
([policy](../.claude/standards/git-approval-policy.md)). The container image scan (`supply-chain.yml`) runs on the
pull request, and must be green there too.

Aim for **≥80% coverage on new code**. SonarQube is optional; where the project switched it on, there are
**zero new Blocker, Critical, or Major findings**.

A red gate is not "nearly done" and is never merged with a follow-up ticket attached.

## 3. AI review and human review are both approved

`/review` has run and its findings are resolved. Then a human has read every line and approved.

Both. In that order. **Human review is mandatory and is never waived because an agent wrote the
code** — agent-written code is fluent and confident, which makes a wrong approach look like a
right one, so it warrants more scrutiny rather than less. The developer who prompted it owns it
and must be able to explain any line of it.

## 4. `CLAUDE.md`, the ADRs, and the OpenAPI document are updated if conventions or contracts changed

- A convention changed → `CLAUDE.md` changes in the same pull request.
- A decision was made that is expensive to reverse → an ADR lands with the change.
- An API contract changed → the OpenAPI document is updated **and** the frontend types are
  regenerated and committed.
- A new error `code` was introduced → it is documented and in the OpenAPI document.

If nothing changed, nothing to do. Stale documentation is worse than none, because people
believe it.

## 5. Proven on staging, by the criterion's own scenario

Merged is not deployed, and deployed is not working. Read back from the running service that it is this
version. Then follow the spec's own steps there, with its role and its data, and also leave and retry the
screen the way a user would (reload, back, a second tab) where that could matter. Keep a screenshot or a
response per criterion.

Say what was checked, what the result was, and what was **not** checked.

## 6. No open critical or major findings

Nothing critical or major is outstanding from any source: the quality gate, the AI review, the
human review, security scanning, or the check on staging.

An open critical finding with a follow-up ticket is an open critical finding.

---

## Checklist

Copy this into the pull request description.

```markdown
## Definition of Done

- [ ] 1. Every acceptance criterion met, each with its own evidence below; no business question open
- [ ] 2. Full suite green in CI on this exact commit (every attempt); SonarQube clean if this project uses it
- [ ] 3. `/review` findings resolved AND a human has approved
- [ ] 4. CLAUDE.md / ADR / OpenAPI + generated types updated, or confirmed unchanged
- [ ] 5. Proven on staging by the criterion's own scenario — tested: ________ not checked: ________
- [ ] 6. No open critical or major findings

Spec: docs/specs/____
Evidence:
```

---

## What this is not

It is not a suggestion, a stretch goal, or a target to hit on average. It is the bar for merging
a single change. How to report anything short of it is in
[`done-and-evidence.md`](../.claude/standards/done-and-evidence.md).

It is also not a substitute for judgement. Meeting all six conditions does not make a bad design
good. Review still has to ask whether this was the right thing to build.
