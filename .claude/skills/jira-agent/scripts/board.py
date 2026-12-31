#!/usr/bin/env python3
"""Board reader and pick planner. READ-ONLY.

    python3 -I board.py <config.json>     prints JSON: open tickets per board, planned picks, and why

Exit 0 with a plan, or 1 with "BOARD NOT READ: ..." and no plan. A failed read is never an empty board.

Pick rules:
  - candidates are To Do tickets with the `ready` or `urgent` label and without `stop`;
  - an agent ticket (`ready`/`urgent`) uses a slot only while it is being built: the labels `waiting` (a
    question is open), `external` (waits on another team) and `proof` (on dev, screenshots left) free it;
  - somebody else's ticket In Progress, without one of those labels, blocks normal picks on that board;
  - `urgent` is picked even then, if a slot is free; otherwise it goes first in the queue;
  - with `borrow_idle_slots`, a board may use the free slots of a board that has nothing to do.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I drops it
import tracker  # noqa: E402

PRIORITY = {"Highest": 0, "High": 1, "Medium": 2, "Low": 3, "Lowest": 4}
FIELDS = ["summary", "status", "labels", "priority", "fixVersions", "assignee"]


def name_of(value, *keys):
    if isinstance(value, dict):
        return next((value[k] for k in keys if value.get(k)), None)
    return value


def slim(issue):
    """One shape for the raw tracker answer (`fields`) and for a CLI that flattens it."""
    f = issue.get("fields") or issue
    status = f.get("status") or {}
    category = status.get("category") or name_of(status.get("statusCategory"), "name")
    if not status.get("name") or not category:
        raise tracker.TrackerError(f"{issue.get('key')}: the answer has no status, so no pick can be planned")
    return {
        "key": issue["key"],
        "summary": (f.get("summary") or "")[:90],
        "status": status["name"],
        "category": category,
        "labels": f.get("labels") or [],
        "priority": name_of(f.get("priority"), "name"),
        "fix_versions": [v.get("name") for v in f.get("fixVersions") or f.get("fix_versions") or []],
        "assignee": name_of(f.get("assignee"), "displayName", "display_name"),
    }


def plan(boards, cfg):
    """{board: [slim tickets]} -> picks, queue and the reason per board. Pure function."""
    lab, in_progress = cfg["labels"], cfg["statuses"]["in_progress"]
    slots = {k: cfg["boards"][k]["slots"] for k in boards}
    idle = {lab["waiting"], lab["external"], lab["proof"]}
    is_agent = lambda t: lab["ready"] in t["labels"] or lab["urgent"] in t["labels"]
    rank = lambda t: (PRIORITY.get(t["priority"] or "Medium", 2), int(t["key"].rsplit("-", 1)[-1]))
    clear, urgent, ready, free, busy = {}, {}, {}, {}, {}
    for k, tickets in boards.items():
        active = [t for t in tickets if t["status"] == in_progress and not idle & set(t["labels"])]
        busy[k] = sum(map(is_agent, active))
        clear[k] = busy[k] == len(active)
        free[k] = max(0, slots[k] - busy[k])
        todo = sorted((t for t in tickets if t["category"] == "To Do" and lab["stop"] not in t["labels"]), key=rank)
        urgent[k] = [t for t in todo if lab["urgent"] in t["labels"]]
        ready[k] = [t for t in todo if lab["ready"] in t["labels"] and lab["urgent"] not in t["labels"]]
    picks, queue = {k: [] for k in boards}, []

    def take(k):
        lenders = [k] + ([o for o in boards if o != k and not urgent[o] and not (ready[o] and clear[o])]
                         if cfg.get("borrow_idle_slots") else [])
        for o in lenders:
            if free[o] > 0:
                free[o] -= 1
                return True
        return False

    for k in boards:
        for t in urgent[k]:
            (picks[k] if take(k) else queue).append(t)
    for k in boards:
        for t in ready[k]:
            (picks[k] if clear[k] and take(k) else queue).append(t)

    def why(k):
        if picks[k]:
            return "picking"
        if not urgent[k] and not ready[k]:
            return f"no To Do ticket labelled {lab['ready']} or {lab['urgent']}"
        if not clear[k] and not urgent[k]:
            return f"a ticket that is not the agent's is {in_progress} without {', '.join(sorted(idle))}"
        return "no free slot"

    return {"slots": slots, "busy": busy, "clear": clear, "why": {k: why(k) for k in boards},
            "candidates": {k: len(ready[k]) + len(urgent[k]) for k in boards}, "picks": picks, "queue": queue}


def main(path):
    cfg = tracker.load_config(path)
    try:
        boards = {k: [slim(i) for i in tracker.search(
            cfg, f"project = {k} AND statusCategory != Done ORDER BY priority DESC", FIELDS)] for k in cfg["boards"]}
    except tracker.TrackerError as e:
        print(f"BOARD NOT READ: {e}")
        return 1
    out = {"phase": cfg["phase"], "boards": boards, "plan": plan(boards, cfg)}
    if cfg["phase"] < 2 and any(out["plan"]["picks"].values()):
        out["warning"] = f"phase {cfg['phase']}: the picks are planned only, NOT acted on (phase 2 acts)"
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 -I board.py <config.json>")
    sys.exit(main(sys.argv[1]))
