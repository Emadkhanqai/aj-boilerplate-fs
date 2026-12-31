# Standard: Testing

Testing is required, not optional. **Verification precedes any claim of "done"** and any push.
"It should work" is not a result; a command's output is.

## Backend test projects

| Project | Scope |
|---|---|
| `AjBoilerplate.UnitTests` | Domain rules and Application handlers in isolation — no database, no I/O. Fast. |
| `AjBoilerplate.IntegrationTests` | Application + Infrastructure against a **real SQL Server** with migrations applied. |
| `AjBoilerplate.ArchitectureTests` | Enforces the Clean Architecture dependency rules. Fails the build if a layer imports the wrong direction. |

- Frameworks: xUnit + FluentAssertions; NSubstitute for test doubles.
- Integration tests run against real SQL Server — never an in-memory substitute for behaviour
  that is provider-specific (concurrency tokens, collation, decimal precision, transactions).
- Architecture tests encode [`clean-architecture.md`](clean-architecture.md): Domain depends on
  nothing; Application → Domain; Infrastructure → Application + Domain; Contracts carries no
  business logic; Api is the composition root.

## Frontend tests

- **Vitest** for services, signals, pipes, and component logic.
- **Playwright** (`apps/web-e2e`) for user journeys — at least one per route.
- **axe-core** accessibility assertions on every new or changed screen.
- Type-checking is part of the test surface.

## What must be covered

- **Every domain invariant** in the spec has a test that fails when the invariant is broken.
- **Every authorization rule** has a test proving a disallowed caller cannot reach the
  resource — and, where a field is restricted, that the field is **absent from the response
  payload**, not merely hidden.
- **Every error path** that has a distinct status code or `code` value.
- **Every state transition**, including the illegal ones that must be rejected.
- Concurrency: a test proving a stale `If-Match` / `rowversion` yields `409`.

## How to write them

- **Test behaviour and invariants, not implementation details.** A test that breaks when you
  rename a private method is a maintenance tax, not a safety net.
- Follow test-driven development where it fits: failing test → minimal code → green →
  refactor.
- One reason to fail per test. Arrange/Act/Assert, named for the behaviour under test.
- No test depends on another test's leftovers, on wall-clock time (use `IClock`), or on
  execution order.
- Coverage target: **≥80% on new code**, measured by SonarQube where the project uses it. CI
  uploads a coverage report but does not fail on it, so without SonarQube the reviewer reads the number. Coverage is a floor for
  spotting untested paths, never the goal itself.

## Trusting a result

A red result proves the gate can speak. A silent green proves nothing: it looks the same whether the
gate passed or never ran.

**The invariant. Before a green is quoted, the same run contains a demonstrated failure of the same
gate, with its message.**

1. Plant a mistake the gate should catch, in a **file you changed**, and show it with `git diff`.
2. Run the gate: a non-zero exit **and** the expected message. An exit code alone may be some other
   failure.
3. Restore, run again, and quote both results.

For an integration or end-to-end suite the planted run may be filtered to the affected class or spec.
Use the same command otherwise, and say which filter you used. If you cannot show a failure, report
the gate as **not run**, never as green.

**Know what the gate looks at.** State the actual scope beside the expected one, `lint: 5 of 8
projects`, never just "lint is green". Scope has three parts:

- **Files.** A config can exclude the file you changed; type-check configs often exclude the specs.
- **Rules.** A warning does not fail a run unless the command says so. Read the *resolved* config.
- **Language.** `tsc` does not read Angular templates. A template change is proved by
  `npx nx build web`, not by type-checking.

**More traps**

- `nx run-many` exits 0 when it matched no project or found no test files, and a cached run executes
  nothing. Read the "Running target ... for N projects" line, and add `--skip-nx-cache` when it matters.
- An empty answer from a query is checked, not quoted. Print a value you can predict beside it.
- When very different things all give the same answer, suspect the question.
- Two searches of the same source are one instrument used twice. Confirm with a different one.
- A control with the wrong scope is worse than none: it tells a correct measurement it is wrong.
- Do not enforce a file already known to be stale. Correct it first, then add the gate.
- Read an exit code directly (`cmd > out 2> err; rc=$?`), never after a pipe.
- After switching branches run `npm ci`; another branch's `node_modules` is not evidence.
- **A flaky test is a finding.** Name it and fix or document it. A retry that passes hides it.

**Before a run that waits on something, write down what each outcome will mean**, including the
timeout. A script that reports only success goes quiet on failure, and quiet looks like still waiting.

## Where each suite runs

| | Locally, before proposing a push | In CI |
|---|---|---|
| Build, format, lint, type-check, unit, architecture | all | all |
| Integration, end to end | the **affected** classes and specs | **the full suite**, on the exact commit |

CI is started for a commit with `eng/verify.sh <sha>`, which runs `.github/workflows/verify.yml`. It
counts only if every run for that commit succeeded. Zero runs is a failure, not a pass.

## Commands

```bash
dotnet test                                       # all backend test projects (CI runs this)
npx nx run-many -t test && npm run typecheck      # frontend unit tests + types
npx nx e2e web-e2e                                # Playwright journeys
```

## Gate

The fast checks and the affected tests pass **before** a push is proposed, and the full suite passes
in CI **before** the change lands. See [`git-approval-policy.md`](git-approval-policy.md) and
[`../commands/pre-push.md`](../commands/pre-push.md).
