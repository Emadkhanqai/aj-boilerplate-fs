# Standard: Working With Several Agents

**Applies to:** any session that dispatches subagents, and every subagent it dispatches.

## Ownership

- **One orchestrator, one owned area per worker.** The dispatch names the area by **absolute path**.
  A worker writes only there. It may read elsewhere.
- **A worker never widens its own area.** If it needs a change outside it, it stops and reports the
  file and the change. The orchestrator then dispatches the owner.
- **The boundary is an instruction, not a sandbox.** Subagents share the session's file access. Do
  not describe them as isolated. Where two workers write at the same time, give each its own git
  worktree.
- **Do not `cd` in a shared session.** A relative path then resolves in a place a worker does not
  expect. Use absolute paths and `git -C <path>`.

## Briefing a worker

- **State that your own figures are not evidence.** Line numbers, counts and "there are N of these"
  are working notes. Ask the worker to re-derive them and to report where you were wrong; that is
  the most useful thing it can return.
- **Name the rulings it must record** ([`business-rules.md`](business-rules.md)).
- Give each worker the model tier **its** task needs ([`../model-routing.md`](../model-routing.md)).
- **Use a fresh agent to check work.** Give it the criteria and the diff, never the author's
  reasoning.

## Running in parallel

Run two workers at once only when they are independent in **both** senses: no shared contract or file,
and no fight over the machine (memory, Docker, ports, databases, browsers). Run cheap reading in
parallel; run heavy test suites one after another.

- **A starved machine is not a defect.** Timeouts, connection resets and killed containers under load
  are re-run on a quiet machine before anyone calls them a bug.
- A worker never stops or restarts something another worker is using. It reports the contention.
- One browser session has one user at a time.

## Reporting back

- **What was done, and what was not checked**, in the same breath
  ([`done-and-evidence.md`](done-and-evidence.md)).
- **What had to be worked out that the brief did not say**, even when it is already fixed. A silent
  fix and never having met the problem produce the same report.
- **What would have happened without the fix.** The change is in the diff; the consequence is not.
- **"I did not author these commits"**, not "not mine", about work already in the tree. The worker
  cannot see who did.

## A change nobody asked for

Allowed only when all three hold: following the instruction exactly would **create** a defect these
standards forbid; the change is reversible; and the report names it as unrequested. "It would be
better" is a finding to report, not a reason to act.

## Distributing one file to several repositories

- Prove the copy is faithful (a hash), and separately re-read what is being copied. A hash cannot
  notice that the source is wrong.
- To claim "only comments changed", compare the parsed code **and** the comment text. A syntax-tree
  comparison does not see comments.

## Related

[`../agents/master-agent.md`](../agents/master-agent.md) · [`../agents/verifier.md`](../agents/verifier.md) · [`done-and-evidence.md`](done-and-evidence.md)
