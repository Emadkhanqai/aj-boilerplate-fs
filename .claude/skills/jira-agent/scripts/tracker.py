"""Config and read-only tracker access shared by board.py and answers.py.

Nothing here names a person, a board, a host or a field: all of it comes from the config file.
"""
import json
import re
import subprocess
import time

LABELS = ("ready", "urgent", "waiting", "answered", "stop", "blocked", "external", "proof")
RETRY_WAIT = 5  # seconds, times the attempt number
ATTEMPTS = 3


class TrackerError(Exception):
    """A read failed. The caller reports it; it never becomes an empty list."""


def _placeholders(node, where):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("_comment", "commands"):  # commands are read by the agent, and may contain <sha>
                continue
            yield from _placeholders(k, f"{where} key")
            yield from _placeholders(v, f"{where}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _placeholders(v, f"{where}[{i}]")
    elif isinstance(node, str) and (not node.strip() or re.fullmatch(r"<[^<>]*>", node.strip())):
        yield f"{where} = {node!r}"


def load_config(path):
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit(f"CONFIG ERROR: cannot read {path}: {e}")
    problems = list(_placeholders(cfg, "config"))
    for key in ("phase", "boards", "statuses", "labels", "answerers", "comment_prefix", "tracker_cli"):
        if not cfg.get(key) and cfg.get(key) != 0:
            problems.append(f"{key} is missing or empty")
    if cfg.get("phase") not in (0, 1, 2):
        problems.append("phase must be 0, 1 or 2")
    labels = cfg.get("labels") or {}
    problems += [f"labels.{n} is missing" for n in LABELS if not labels.get(n)]
    if len(set(labels.values())) != len(labels):
        problems.append("two labels have the same name")
    if not (cfg.get("statuses") or {}).get("in_progress"):
        problems.append("statuses.in_progress is missing")
    for key, board in (cfg.get("boards") or {}).items():
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", key):
            problems.append(f"boards: {key!r} is not a project key")
        slots = board.get("slots") if isinstance(board, dict) else None
        if type(slots) is not int or slots < 0:
            problems.append(f"boards.{key}.slots must be a whole number")
    cli = cfg.get("tracker_cli") or {}
    if not isinstance(cli.get("command"), list) or not all(isinstance(p, str) for p in cli["command"]):
        problems.append("tracker_cli.command must be a list of strings")
    problems += [f"tracker_cli.{k} is missing" for k in ("search_tool", "issue_tool") if not cli.get(k)]
    if problems:
        raise SystemExit("CONFIG ERROR: " + "; ".join(problems))
    return cfg


def call(cfg, tool, args):
    """One read, with retries for a dropped connection. Returns the `data` object of the answer."""
    cli = cfg["tracker_cli"]
    cmd = [p.replace("{tool}", cli[tool]).replace("{args}", json.dumps(args)) for p in cli["command"]]
    detail = ""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            detail = "timed out"
        except OSError as e:
            raise TrackerError(f"cannot start {cmd[0]!r}: {e}")
        else:
            if out.returncode == 0:
                break
            detail = f"exit {out.returncode}: {(out.stderr.strip() or out.stdout.strip())[:300]}"
        if attempt < ATTEMPTS:
            time.sleep(RETRY_WAIT * attempt)
    else:
        raise TrackerError(f"{cli[tool]} failed {ATTEMPTS} times, last: {detail}")
    try:
        d = json.loads(out.stdout)
        if isinstance(d, dict) and d.get("storedInFile"):  # a large answer is written to a file
            with open(d["outputFilePath"], encoding="utf-8") as f:
                d = json.load(f)
    except (OSError, ValueError, KeyError) as e:
        raise TrackerError(f"{cli[tool]}: unreadable answer: {e}")
    if not isinstance(d, dict) or not d.get("successful", True):
        raise TrackerError(f"{cli[tool]}: {str(d.get('error') if isinstance(d, dict) else d)[:300]}")
    return d.get("data", d)


def search(cfg, jql, fields):
    """Every issue of a search, all pages."""
    issues, token, seen = [], None, set()
    while True:
        args = {"jql": jql, "fields": fields, "max_results": 100}
        if token:
            args["next_page_token"] = token
        data = call(cfg, "search_tool", args)
        if not isinstance(data.get("issues"), list):
            raise TrackerError("the search answer has no list of issues")
        issues += data["issues"]
        token = data.get("nextPageToken")
        if data.get("isLast") is True or (not token and data.get("isLast") is not False):
            return issues
        if not token:
            raise TrackerError("the search has more pages but gives no way to read them")
        if token in seen:
            raise TrackerError("the search returned the same page twice")
        seen.add(token)
