---
name: ac-verification-gate
description: Keeps every acceptance criterion of a change traceable from the ticket or spec to its proof. One evidence row per criterion, an independent verifier before landing, and one annotated screenshot per criterion from the deployed environment. Use when implementing a ticket or an approved spec, when a mockup, screenshot or changed description arrives, before landing, and when checking a deployment.
---

# Acceptance-criteria verification gate

The rules behind this are in
[`done-and-evidence.md`](../../standards/done-and-evidence.md). This is the procedure.

**Never shrink the scope.** Do not drop, merge or quietly narrow a criterion to fit a fix. **Treat every
criterion as unproven** until something concrete shows it.

## 1. Read the criteria again on every new input

When somebody shares a picture, an error screenshot or a changed description, read **all** the criteria
again before you edit. Say so when the new input conflicts with a criterion or does not cover one.

## 2. Report one row per criterion

| Criterion | Text | Scenario used (role, data, steps) | Evidence (code, test, output) | Result |
|---|---|---|---|---|
| AC-1 | word for word | | | PASS / FAIL / PARTIAL |

One row each, never several in one. No `PASS` without the code change and the check that shows it.

## 3. Have it checked by someone who did not build it

Before landing, dispatch [`verifier`](../../agents/verifier.md) in a fresh context. Give it only the
criteria, the tester and business comments, the diff and the test results. Not your reasoning. A line
that is `FAIL` or `PARTLY PROVED` blocks landing, and so does a criterion with no test.

## 4. Prove it on the deployed environment

After the deploy, first read back that the running version is yours. Then, for each criterion, follow the
**ticket's own scenario** and take **one screenshot**, named for it (`AC-1-RESOLVED.png`).

- Outline in red each element the criterion is about, add a short label saying what it shows, and a banner
  with the ticket, the criterion, the environment, the version and build, and the date. A reader must see
  from the picture alone that the criterion is met.
- Where a value changed, take the same area **before** and **after**.
- Annotate in the page, take the picture, then reload so the marks do not stay on a shared screen. Open
  the picture and check that the outline sits on the right element.
- Keep tokens and personal data out of the picture.
- Where the change depends on waiting or browser state, also show reload, back and a second tab.
- A criterion that has no screen is proved with a quoted response or a stored row.

A criterion that cannot be shown stays open, and the ticket is "partly done".

## 5. Questions

A question that comes up on the way follows
[`asking-questions.md`](../../standards/asking-questions.md): checked by an advisor first, never with a
recommended option that contradicts a criterion, and the change stays off the shared environment while it
is open.
