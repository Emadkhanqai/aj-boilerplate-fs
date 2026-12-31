# Standard: Done, Proof and Verified Answers

**Status:** Enforced in review · **Applies to:** every agent, every report, every answer.

A reader cannot tell "the part I tested works" from "the feature works" unless the report says so.
This standard makes that difference visible. The merge bar is
[`docs/definition-of-done.md`](../../docs/definition-of-done.md); this file governs what you may
**say** about a piece of work.

## "Done" means done end to end

Call a change **done / fixed / resolved** only when all of these hold:

1. Every acceptance criterion has its own evidence: a test or check that fails if that criterion is
   broken.
2. Tests assert the **outcome the user sees after the action** (the screen, the status, the stored
   row), not only that a request was sent or a button exists.
3. The full suite is green in CI for that exact commit (`eng/verify.sh <sha>`), with **every**
   attempt on that commit looked at. A red first attempt followed by a green re-run is a flaky test
   to explain, not a pass.
4. It is deployed, and the version, image and configuration were **read back from the running
   service**, on every environment the report names. A deploy log says what was sent, not what is
   running.
5. The ticket's own scenario was run on the deployed environment, with a screenshot or a quoted
   response.
6. No question about it is open ([`asking-questions.md`](asking-questions.md)).

**Anything less is reported in those words:** "code committed, not deployed", "deployed to dev, not
checked in the browser", "partly done: X works, Y not verified". Name what was **not** checked in the
same sentence as what was. Never round a partial result up. When an earlier report turns out wrong,
say so first, with the correction.

## The proof follows the ticket's scenario

- Use the ticket's own **role, data and steps**, including any case a tester or business comment
  names. A proof that shows only the path that was convenient to build is "partly proved", and names
  the scenario not shown.
- Where the change depends on waiting, a timer, client memory or session state, also prove
  **reload, back, and a second tab**.
- Prove the most common case first; an unusual example hides the usual one.
- For a visible change, take one screenshot **per acceptance criterion**, with the affected area
  outlined and a short label saying what it shows. Take a before and an after where a value changed.
  Keep personal data and tokens out of the picture.

*Why:* work proved on one convenient case is regularly sent back by the people who use the common
one.

## Every answer is verified before it is given

This covers a cause, a fact about a live system, a rule, a suggested fix, a count, a status, a "yes it
works" and a "no it can't".

1. **Read the source now**: the code on the branch that actually runs, the written record
   ([`business-rules.md`](business-rules.md)), and the live system for anything about live data.
   Memory, a summary or an earlier answer is a lead to check, never the answer.
2. **Check every component the answer touches.** An answer built from one file of one service is not
   verified.
3. **A suggested fix, or a reply someone else will send, goes to a fresh read-only agent first**
   ([`../agents/verifier.md`](../agents/verifier.md)), which tries to disprove each claim in it.
4. **Say what was not checked, in the same sentence.** Never fill a gap with what is probably true.

## Related

[`testing.md`](testing.md) · [`asking-questions.md`](asking-questions.md) · [`releases.md`](releases.md) · [`../skills/ac-verification-gate/SKILL.md`](../skills/ac-verification-gate/SKILL.md)
