# Standard: Business Rules and Business Verification

**Applies to:** every ruling about how the product behaves, and every change to business behaviour or
live data.

## Part 1. Where a rule lives

**A business rule that exists only in a conversation, a chat thread, a ticket comment or an agent's
memory is lost.** Its only durable home is this repository:

| Kind | Home |
|---|---|
| A rule about one feature | a dated amendment in that feature's spec, `docs/specs/` |
| A decision that crosses features or is expensive to reverse | an ADR, `docs/adr/` |
| A question nobody has answered | the spec's "Risks and open questions" section, marked open |

1. **Record every ruling in the same piece of work that implements it**: the date, the role of who
   ruled, the rule in neutral words, and what changed. "Keep as is" and "dropped" are rulings too, and
   they are the ones most often argued again.
2. **Record the role, not the person**, and summarise instead of quoting chat. A repository is read
   by more people than the conversation was.
3. **Annotate a superseded rule where it stands** ([`documentation.md`](documentation.md)). The latest
   dated entry wins.
4. **Grep the record before building in an area.** If it is silent, ask
   ([`asking-questions.md`](asking-questions.md)) and record the answer. Do not infer a rule.
5. **Agent memory may point at a rule, never hold it.** If the two disagree, the repository wins.
6. **A dispatch that carries a ruling tells the worker to record it**, and the report cites the file
   and line.

## Part 2. Business verification before and after a change

Scope: a data fix, an operations command, a backfill, a workflow, role or visibility change, and any
promotion to staging or production that carries one.

1. **List every rule the change touches first**, with file and date. Include the rules that decide a
   value you do **not** mean to change but that depends on one you do.
2. **An independent verifier checks the plan** before any apply. It gets the code, the rules and the
   dry-run output, never your conclusion. It checks **every row**, unchanged rows included: "unchanged"
   is a claim and needs its reason like any other. It reads the live inputs itself, read-only.
3. **The named business owner confirms the full before/after in writing**, every step and field, never
   a chosen subset. Point out the rows that did *not* change.
4. **No apply on staging or production without that confirmation.** If the product owner decides to go
   ahead without it, say plainly in the same message what is still unconfirmed.
5. **Verify again after the apply**, on the deployed environment, in the screen the business uses,
   with the verifier and the business owner.
6. **Test a tool that changes data in the host it runs in.** An operations command, job or worker
   starts with its own configuration; a test through the API host proves nothing about it.

*Why:* a dry run read only for what changed hides the row that should have changed and did not, and
the business finds it after the apply.

## Related

[`asking-questions.md`](asking-questions.md) · [`documentation.md`](documentation.md) · [`releases.md`](releases.md) · [`../agents/verifier.md`](../agents/verifier.md)
