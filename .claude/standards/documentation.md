# Standard: Documentation

**Applies to:** every Markdown file, decision record, code comment and report.

People and agents find documentation by searching, land on one line, and act on it. Write for that
reader.

## Facts that age

- **A sentence about current behaviour names no version. A sentence about when something changed
  may.** "Exit codes (v2): ..." goes stale at the next bump; "until v2 a mistyped flag also exited 2"
  stays true.
- **Bound a fact that will age.** "As of <date>, X" is a claim about then. "Currently X" is a claim
  about whenever it is read.
- **Do not record a pass/fail state in a file people navigate from.** The check prints its own state.
  Keep *why* the rule exists, and what the failure looked like.
- **Point at another repository's file by name; never state what it currently says.** Neither side
  can notice when that goes stale. A citation is `repository + branch + path`; without the branch the
  reader may open a different file or none.
- **A service name is not an address either.** Name project, region and service.

## Superseded entries

Annotate the old entry **where it stands**: keep its text, say what changed, when, and where the
current rule is. "There is a newer entry above" does not help the reader who arrived by search. Fix
first the stale line that would lead someone to **remove a protection**; one that only makes them
over-careful can wait.

Accepted ADRs are not edited to say something new. Write a new one and mark the old one superseded.

## Numbers and absences

- **A number carries its unit and its scope**: "9 literals across 9 files on `main`", not "9".
- **"There is no X" carries its search**: what you searched for, where, and a control the same search
  did find. *Why:* a wrong positive is contradicted by the file; after a wrong negative somebody
  builds a second X.
- **A dated measurement is a baseline. Annotate it, do not delete it.** It is the only thing a new
  measurement can disagree with.
- **Report a check that found nothing**, with its scope.
- **Never print a cut-off list without saying it was cut**: "showing 20 of 59".
- **An absence on purpose is written down**, with the reason, where the thing would have been.

## Wording that survives search

- Keep a negation on the **same line** as the thing it negates. Search prints one line.
- Moving a paragraph is an edit of every "above", "below" and "those three" in the file.
- Do not amend a commit after something refers to its id.

## Related

[`business-rules.md`](business-rules.md) · [`done-and-evidence.md`](done-and-evidence.md) · [`../../docs/adr/README.md`](../../docs/adr/README.md)
