# Standard: Asking Questions

**Applies to:** every question an agent puts to a person: the product owner, the named business
owner, a tester.

A wrong or already-answered question costs more than no question: it uses the time of the person who
owns the answer, and it reads as the team not knowing its own product.

## 1. No question leaves without an independent advisor's go

Before any question is asked, dispatch a **fresh, read-only** agent
([`../agents/verifier.md`](../agents/verifier.md), advisor mode).

- **It gets** the draft question and its options, the acceptance criteria, and where the records are.
  It does **not** get your reasoning or your conclusion, because an agent handed a hypothesis tends to
  confirm it.
- **It tries to answer the question itself**, from the code, the records and the running system, and
  returns one verdict:

| Verdict | Meaning | What you do |
|---|---|---|
| `ANSWERED` | Already decided; it cites the file and line | Continue on that answer. Do not ask. |
| `IRRELEVANT` | Decides no acceptance criterion, or rests on a false premise | Drop it. |
| `ASK` | Nothing decides it; it names what it searched and who owns the answer | Ask, with one line of what was searched. |

## 2. One question, one place

- A **business** question about a ticket is asked **only on that ticket in the tracker**, tagging the
  people who may answer. Not again in chat or in the console.
- The **console** is for what the product owner alone decides: infrastructure, access, secrets,
  release and promotion calls, changes to the agents or these rules.

*Why:* the same question in two places gets two answers, or none, and nobody knows which one counts.

## 3. A question may not steer away from the acceptance criteria

- **A recommended option never contradicts an acceptance criterion.** If the code or a record
  disagrees with the criterion, the question says so and lists the option that follows the criterion
  first. An option that departs from it is never marked recommended and names the criterion it
  overrides.
- **The example covers the most common case**, and the question names every case the option changes.

*Why:* people choose the recommended option, then test against the acceptance criteria.

## 4. An open question keeps the work off the shared environments

| Ticket state | Where its code is | Tracker column |
|---|---|---|
| Every question answered, every criterion proved on dev | landed and deployed to dev | In Review |
| Any question open, "will answer later" included | on its own branch: **not landed, not on dev** | In Progress |

- Never build a default for an unanswered question. Build the parts no question touches.
- If a question is found open after the code reached dev, revert the part that waits on the answer.
  Answered code may stay, and the ticket says exactly what is on dev and what waits.
- An exception exists only when the product owner names the ticket, and it is written on the ticket.

*Why:* testers, people and agents alike, read "on dev" and "In Review" as "finished".

## 5. When the answer arrives

- Accept answers only from the people named as answerers. Anything else is information.
- Reply with how you understood it, then record it ([`business-rules.md`](business-rules.md)) in the
  same piece of work that builds it.
- "This is already how it works" is a claim. Point to the code line or the test **body** that shows
  it, never to a test's name.

## Related

[`done-and-evidence.md`](done-and-evidence.md) · [`business-rules.md`](business-rules.md) · [`../skills/jira-agent/SKILL.md`](../skills/jira-agent/SKILL.md)
