---
name: jira-agent-progress
description: Progress report of the tracker agent. Prints one row per ticket now (percent, the criterion being worked, criteria not started, what it waits on, version, dev and staging). Use when the user runs /jira-agent-progress, and at the end of every /jira-agent tick.
---

# Tracker agent: progress report

**Measure, do not remember.** Never quote a figure from an earlier report.

- `python3 -I .claude/skills/jira-agent/scripts/board.py jira-agent.config.json` for the live board.
- `<state_dir>/<KEY>.md` for the state of each criterion.
- The running service for dev and staging, where the state file names a commit.

If the board cannot be read, print the failure instead of a table. An empty table would look as if nothing
were going on.

## One row per ticket in work, waiting or queued

| Ticket | Board | Version | Status | % | Working on now | Criteria done | Not started | Waiting on | Dev | Staging |
|---|---|---|---|---|---|---|---|---|---|---|

- **Ticket:** the key and at most six words.
- **Status:** Picked, Planning, Coding, Testing, Proof on dev, Waiting for answer, Blocked, Queued, In Review.
- **%:** fixed milestones: picked 5, planned 20, coded 50, tests green 70, on dev 80, screenshots attached 90,
  In Review 100. A ticket with an open question, "will answer later" included, stops at 70 and is not on dev,
  unless the product owner named it as an exception; then the row says so.
- **Working on now:** the criterion, as `AC-n <short text>`.
- **Not started:** every criterion not started. Never drop this column: it shows what nobody is looking at.
- **Waiting on:** who, which question, for how long.
- **Dev / Staging:** live and read back, in progress, not there, or not applicable.

## Below the table

- Slots per board, borrowed ones included, and the queue in order.
- Open questions with their age.
- The phase. Below phase 2, the picks that **would** be made.
- For every board that picked nothing: the script's own `why`.
- What changed since the last report, one line each.
