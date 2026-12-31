#!/usr/bin/env python3
"""Answer check. READ-ONLY and cheap; run it every `answer_check_minutes`.

    python3 -I answers.py <config.json>

Lists every comment by one of the `answerers` that has no agent comment after it, on
  - tickets in the In Progress column with the `waiting` or `answered` label, and
  - agent tickets a person moved to another open column.

It keeps no state. "Unhandled" is worked out from the tracker on every run, so an answer is repeated until
the agent replies after it: a missed run can delay an answer and never lose one.

The LAST line is the verdict. Read it whole; never pipe this script into head, tail or grep.
  UNHANDLED ANSWERS (n): KEY#comment ...     act on every one
  NO NEW ANSWERS                             everything was read, nothing is waiting
  NOT A CLEAN RUN: ...                       something was not read (also added after UNHANDLED ANSWERS)
Exit 0 after a complete read, 2 after an incomplete one.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I drops it
import tracker  # noqa: E402


def text(node):
    """Plain text of a comment body, which is a string or a nested document."""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(map(text, node))
    if isinstance(node, dict):
        gap = " " if node.get("type") in ("paragraph", "listItem", "tableRow", "hardBreak") else ""
        return node.get("text", "") + text(node.get("content", [])) + gap
    return ""


def is_agent(comment, prefix):
    return text(comment.get("body", "")).replace("\\", "").lstrip().startswith(prefix)  # markdown escapes [ ]


def after_last_agent_comment(comments, prefix):
    ordered = sorted(comments, key=lambda c: int(c["id"]))
    last = max((i for i, c in enumerate(ordered) if is_agent(c, prefix)), default=-1)
    return ordered[last + 1:]


def is_answerer(comment, answerers):
    """Full display name or account id. A first name alone would match a stranger."""
    author = comment.get("author") or {}
    return bool({str(author.get(k, "")).strip().casefold() for k in ("displayName", "accountId")} - {""}
                & {a.strip().casefold() for a in answerers})


def build_jql(boards, labels, in_progress):
    q = lambda *names: ", ".join(f'"{labels[n]}"' for n in names)
    return (f'project in ({", ".join(boards)}) AND statusCategory = "In Progress" AND ('
            f'labels in ({q("waiting", "answered")}) OR '
            f'(status != "{in_progress}" AND labels in ({q("ready", "urgent")})))')


def read_ticket(cfg, key):
    """(fields, comments), or TrackerError when not every comment that matters was returned."""
    flag = [cfg["flag_field"]] if cfg.get("flag_field") else []
    data = tracker.call(cfg, "issue_tool", {"issue_id_or_key": key, "fields": ["comment", "labels", "attachment", *flag]})
    fields = data.get("fields") or {}
    block = fields.get("comment") or {}
    comments, total = block.get("comments"), block.get("total")
    if not isinstance(comments, list) or not isinstance(total, int):
        raise tracker.TrackerError("the answer has no comment list or no comment count")
    if total > len(comments):
        newest = cfg.get("embedded_comments_are_newest") is True
        if not (newest and any(is_agent(c, cfg["comment_prefix"]) for c in comments)):
            raise tracker.TrackerError(f"only {len(comments)} of {total} comments were returned; read this ticket by hand")
    return fields, comments


def main(path):
    cfg = tracker.load_config(path)
    labels, prefix = cfg["labels"], cfg["comment_prefix"]
    pending, failed = [], []
    try:
        found = tracker.search(cfg, build_jql(cfg["boards"], labels, cfg["statuses"]["in_progress"]), ["key"])
    except tracker.TrackerError as e:
        print(f"NOT A CLEAN RUN: no ticket was read: {e}")
        return 2
    keys = [i["key"] for i in found]
    print(f"answer check: {len(keys)} ticket(s): {', '.join(keys) or '-'}")
    for key in keys:
        try:
            fields, comments = read_ticket(cfg, key)
        except tracker.TrackerError as e:
            failed.append(key)
            print(f"  NOT READ {key}: {e}")
            continue
        if cfg.get("flag_field"):
            flagged = bool(fields.get(cfg["flag_field"]))
            if (labels["waiting"] in (fields.get("labels") or [])) != flagged:
                print(f"  MISMATCH {key}: labels={fields.get('labels')} flagged={flagged}; a person may have changed one")
        new = after_last_agent_comment(comments, prefix)
        hits = [c for c in new if is_answerer(c, cfg["answerers"])]
        for c in new:
            who, short = (c.get("author") or {}).get("displayName", "?"), " ".join(text(c.get("body", "")).split())
            cut = f" ... (first 400 of {len(short)} characters)" if len(short) > 400 else ""
            # Somebody else's comment is information. It is shown so that a wrong name in `answerers` is noticed.
            print(f"  {'NEW ANSWER' if c in hits else 'other comment'} {key}#{c['id']} {str(c.get('created'))[:16]} {who}: {short[:400]}{cut}")
        pending += [f"{key}#{c['id']}" for c in hits]
        if hits:
            since = str(hits[0].get("created", ""))[:19]
            files = [a.get("filename", "?") for a in fields.get("attachment") or [] if str(a.get("created", "")) >= since]
            if files:
                print(f"  ATTACHMENTS {key}: {', '.join(files)}")
    unclean = f"NOT A CLEAN RUN: {len(failed)} ticket(s) not read: {', '.join(failed)}" if failed else ""
    if pending:
        print(f"UNHANDLED ANSWERS ({len(pending)}): {' '.join(pending)}" + (f" | {unclean}" if unclean else ""))
    else:
        print(unclean or "NO NEW ANSWERS")
    return 2 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 -I answers.py <config.json>")
    sys.exit(main(sys.argv[1]))
