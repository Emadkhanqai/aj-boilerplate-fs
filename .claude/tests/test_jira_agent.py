"""The tracker agent's scripts, run as the agent runs them, against a fake tracker CLI. No network."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills" / "jira-agent"
FAKE = """
import json, sys
d = json.load(open(sys.argv[1])); tool, args = sys.argv[2], json.loads(sys.argv[3])
open(sys.argv[1] + ".log", "a").write(json.dumps(args) + "\\n")
if tool == "SEARCH":
    page = d["pages"][int(args.get("next_page_token", 0))]
    if page == "fail": print(json.dumps({"successful": False, "error": "no permission", "data": {"issues": [], "isLast": True}}))
    else: print(json.dumps({"successful": True, "data": page}))
else:
    print(json.dumps({"successful": True, "data": d["issues"][args["issue_id_or_key"]]}))
"""


def ticket(key, status="To Do", *labels, priority="Medium"):
    category = status if status in ("To Do", "Done") else "In Progress"
    return {"key": key, "fields": {"summary": "s", "status": {"name": status, "statusCategory": {"name": category}},
                                   "labels": list(labels), "priority": {"name": priority}}}


def comment(cid, who, body, account="acc"):
    return {"id": str(cid), "author": {"displayName": who, "accountId": account}, "body": body, "created": f"2030-01-01T00:00:{cid:02}"}


def issue(*comments, labels=("waiting",), total=None, **more):
    return {"fields": {"comment": {"comments": list(comments), "total": len(comments) if total is None else total}, "labels": list(labels), **more}}


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "fake.py").write_text(FAKE)
        self.data = {"pages": [{"issues": [], "isLast": True}], "issues": {}}
        self.cfg = {
            "phase": 2, "boards": {"AA": {"slots": 2}, "BB": {"slots": 2}}, "borrow_idle_slots": False,
            "statuses": {"in_progress": "Doing"}, "answerers": ["Sample Owner"], "comment_prefix": "[Agent]",
            "labels": {n: n for n in ("ready", "urgent", "waiting", "answered", "stop", "blocked", "external", "proof")},
            "tracker_cli": {"command": [sys.executable, str(self.dir / "fake.py"), str(self.dir / "d.json"), "{tool}", "{args}"],
                            "search_tool": "SEARCH", "issue_tool": "ISSUE"}}

    def script(self, name):
        (self.dir / "d.json").write_text(json.dumps(self.data))
        (self.dir / "c.json").write_text(json.dumps(self.cfg))
        r = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / name), str(self.dir / "c.json")], capture_output=True, text=True, timeout=60)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout, r.stderr


class Board(Case):
    def plan(self, *tickets):
        self.cfg["boards"] = {k: v for k, v in self.cfg["boards"].items() if any(t["key"].startswith(k) for t in tickets)} \
            if len(self.cfg["boards"]) == 2 and not self.cfg["borrow_idle_slots"] else self.cfg["boards"]
        self.data["pages"] = [{"issues": list(tickets), "isLast": True}]
        rc, out, _ = self.script("board.py")
        self.assertEqual(0, rc, out)
        return json.loads(out)

    def picked(self, *tickets, board="AA"):
        return [t["key"] for t in self.plan(*tickets)["plan"]["picks"][board]]

    def test_ready_tickets_fill_the_slots_by_priority_then_number(self):
        self.assertEqual(["AA-9", "AA-2"], self.picked(ticket("AA-10", "To Do", "ready"), ticket("AA-2", "To Do", "ready"),
                                                       ticket("AA-9", "To Do", "ready", priority="High")))

    def test_unlabelled_and_stopped_tickets_are_never_picked(self):
        out = self.plan(ticket("AA-1"), ticket("AA-2", "To Do", "ready", "stop"))["plan"]
        self.assertEqual([], out["picks"]["AA"])
        self.assertIn("no To Do ticket labelled ready", out["why"]["AA"])

    def test_somebody_elses_work_blocks_normal_picks_but_not_urgent(self):
        out = self.plan(ticket("AA-1", "Doing"), ticket("AA-2", "To Do", "ready"), ticket("AA-3", "To Do", "urgent"))["plan"]
        self.assertEqual(["AA-3"], [t["key"] for t in out["picks"]["AA"]])
        self.assertEqual(["AA-2"], [t["key"] for t in out["queue"]])

    def test_a_ticket_waiting_on_another_team_does_not_block(self):
        self.assertEqual(["AA-2"], self.picked(ticket("AA-1", "Doing", "external"), ticket("AA-2", "To Do", "ready")))

    def test_waiting_and_proof_free_a_slot_and_building_does_not(self):
        rest = [ticket("AA-4", "Doing", "ready"), ticket("AA-5", "To Do", "ready")]
        for label in ("waiting", "proof"):
            self.assertEqual(["AA-5"], self.picked(ticket("AA-1", "Doing", "ready", label), *rest))
        self.assertEqual([], self.picked(ticket("AA-1", "Doing", "ready"), *rest))

    def test_a_full_board_queues_urgent(self):
        out = self.plan(ticket("AA-1", "Doing", "ready"), ticket("AA-2", "Doing", "ready"), ticket("AA-3", "To Do", "urgent"))["plan"]
        self.assertEqual((["AA-3"], "no free slot"), ([t["key"] for t in out["queue"]], out["why"]["AA"]))

    def test_below_phase_2_picks_come_with_a_warning(self):
        self.cfg["phase"] = 0
        self.assertIn("NOT acted on", self.plan(ticket("AA-1", "To Do", "ready"))["warning"])

    def test_borrowing_uses_only_an_idle_board(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import board
        self.cfg["borrow_idle_slots"] = True
        mine = [board.slim(ticket(f"AA-{n}", "To Do", "ready")) for n in range(1, 6)]
        picks = lambda other: len(board.plan({"AA": mine, "BB": other}, self.cfg)["picks"]["AA"])
        self.assertEqual((4, 2), (picks([]), picks([board.slim(ticket("BB-1", "To Do", "ready"))])))

    def test_every_page_is_read(self):
        self.cfg["boards"].pop("BB")
        self.data["pages"] = [{"issues": [ticket("AA-1", "To Do", "ready")], "isLast": False, "nextPageToken": "1"},
                              {"issues": [ticket("AA-2", "To Do", "ready")], "isLast": True}]
        self.assertEqual(2, len(json.loads(self.script("board.py")[1])["plan"]["picks"]["AA"]))

    def test_a_page_token_without_islast_means_more_pages(self):
        self.cfg["boards"].pop("BB")
        self.data["pages"] = [{"issues": [ticket("AA-1", "To Do", "ready")], "nextPageToken": "1"},
                              {"issues": [ticket("AA-2", "To Do", "ready")]}]
        self.assertEqual(["AA-1", "AA-2"], [t["key"] for t in json.loads(self.script("board.py")[1])["plan"]["picks"]["AA"]])

    def test_islast_true_stops_even_with_a_token(self):
        self.cfg["boards"].pop("BB")
        self.data["pages"] = [{"issues": [ticket("AA-1", "To Do", "ready")], "isLast": True, "nextPageToken": "1"}, "fail"]
        self.assertEqual(["AA-1"], [t["key"] for t in json.loads(self.script("board.py")[1])["plan"]["picks"]["AA"]])

    def test_a_repeated_page_token_is_an_error_not_an_endless_loop(self):
        self.data["pages"] = [{"issues": [], "nextPageToken": "1"}, {"issues": [], "nextPageToken": "2"},
                              {"issues": [], "nextPageToken": "1"}]
        rc, out, _ = self.script("board.py")
        self.assertEqual(1, rc)
        self.assertIn("the same page twice", out)

    def test_a_failed_or_partial_read_is_never_an_empty_board(self):
        for page in ("fail", {}, {"issues": [], "isLast": False}, {"issues": [{"key": "AA-1", "fields": {}}]}):
            with self.subTest(page):
                self.data["pages"] = [page]
                rc, out, _ = self.script("board.py")
                self.assertEqual(1, rc)
                self.assertTrue(out.startswith("BOARD NOT READ:"), out)

    def test_a_missing_cli_is_reported(self):
        self.cfg["tracker_cli"]["command"] = ["no-such-cli-here"]
        rc, out, _ = self.script("board.py")
        self.assertEqual((1, True), (rc, out.startswith("BOARD NOT READ: cannot start")))


class Answers(Case):
    def verdict(self, *issues, code=0):
        self.data["issues"] = {f"AA-{n}": i for n, i in enumerate(issues, 1)}
        self.data["pages"] = [{"issues": [{"key": k} for k in self.data["issues"]], "isLast": True}]
        rc, self.out, _ = self.script("answers.py")
        self.assertEqual(code, rc, self.out)
        return self.out.splitlines()[-1]

    ASKED = comment(1, "Bot", "[Agent] Question 1")

    def test_an_answer_is_reported_on_every_run_until_the_agent_replies(self):
        answer = comment(2, "Sample Owner", "A")
        for _ in range(2):
            self.assertEqual("UNHANDLED ANSWERS (1): AA-1#2", self.verdict(issue(self.ASKED, answer)))
        self.assertEqual("NO NEW ANSWERS", self.verdict(issue(self.ASKED, answer, comment(3, "Bot", "\\[Agent\\] Understood"))))

    def test_the_last_line_names_every_answer(self):
        a = comment(2, "Sample Owner", "A")
        self.assertEqual("UNHANDLED ANSWERS (2): AA-1#2 AA-2#2", self.verdict(issue(self.ASKED, a), issue(self.ASKED, a)))

    def test_only_the_full_name_or_account_id_counts_and_others_are_shown(self):
        self.assertEqual("NO NEW ANSWERS", self.verdict(issue(self.ASKED, comment(2, "Sample Stranger", "B"))))
        self.assertIn("other comment AA-1#2", self.out)
        self.cfg["answerers"] = ["acc-7"]
        self.assertEqual("UNHANDLED ANSWERS (1): AA-1#2", self.verdict(issue(self.ASKED, comment(2, "Anyone", "B", "acc-7"))))

    def test_a_document_body_and_attachments_are_read(self):
        body = {"type": "doc", "content": [{"type": "paragraph", "content": [{"text": "op"}, {"text": "tion B"}]}]}
        self.verdict(issue(self.ASKED, comment(2, "Sample Owner", body), attachment=[
            {"filename": "old.png", "created": "2029-01-01T00:00:00"}, {"filename": "new.png", "created": "2030-01-01T00:00:02"}]))
        self.assertIn("option B", self.out)
        self.assertIn("ATTACHMENTS AA-1: new.png", self.out)
        self.assertNotIn("old.png", self.out)

    def test_missing_comments_are_not_a_clean_run(self):
        self.assertTrue(self.verdict(issue(self.ASKED, total=60), code=2).startswith("NOT A CLEAN RUN: 1 ticket(s) not read: AA-1"))
        self.cfg["embedded_comments_are_newest"] = True
        self.assertEqual("NO NEW ANSWERS", self.verdict(issue(self.ASKED, total=60)))
        self.verdict(issue(comment(9, "X", "y"), total=60), code=2)

    def test_an_answer_and_an_unread_ticket_are_both_in_the_last_line(self):
        last = self.verdict(issue(self.ASKED, comment(2, "Sample Owner", "A")), {"fields": {}}, code=2)
        self.assertIn("UNHANDLED ANSWERS (1): AA-1#2", last)
        self.assertIn("NOT A CLEAN RUN: 1 ticket(s) not read: AA-2", last)

    def test_a_failed_search_is_not_no_answers(self):
        self.data["pages"] = ["fail"]
        rc, out, _ = self.script("answers.py")
        self.assertEqual(2, rc)
        self.assertNotIn("NO NEW ANSWERS", out)

    def test_label_and_flag_disagreement_is_shown(self):
        self.cfg["flag_field"] = "customfield_1"
        self.verdict(issue(self.ASKED))
        self.assertIn("MISMATCH AA-1", self.out)
        self.verdict(issue(self.ASKED, customfield_1=[{"value": "x"}]))
        self.assertNotIn("MISMATCH", self.out)

    def test_the_search_uses_the_configured_names(self):
        self.verdict(issue(self.ASKED))
        jql = json.loads((self.dir / "d.json.log").read_text().splitlines()[0])["jql"]
        self.assertEqual('project in (AA, BB) AND statusCategory = "In Progress" AND (labels in ("waiting", "answered") OR '
                         '(status != "Doing" AND labels in ("ready", "urgent")))', jql)


class Config(Case):
    def refused(self):
        for name in ("board.py", "answers.py"):
            rc, out, err = self.script(name)
            self.assertEqual((1, ""), (rc, out))
            self.assertIn("CONFIG ERROR", err)
        return err

    def test_the_template_is_refused_until_filled_in_and_accepted_after(self):
        text = (SKILL / "config.template.json").read_text()
        cli = self.cfg["tracker_cli"]
        self.cfg = json.loads(text)
        self.assertIn("answerers[0]", self.refused())
        self.cfg = json.loads(re.sub(r"<([^<>]*)>", "AA", text))
        self.cfg["tracker_cli"] = cli
        self.assertEqual(0, self.script("board.py")[0])
        self.assertEqual(0, self.script("answers.py")[0])

    def test_missing_parts_are_refused(self):
        good = json.dumps(self.cfg)
        for path in (["labels", "answered"], ["answerers"], ["boards"], ["statuses"], ["phase"], ["tracker_cli", "issue_tool"], ["boards", "AA", "slots"]):
            with self.subTest(path):
                self.cfg = json.loads(good)
                node = self.cfg
                for p in path[:-1]:
                    node = node[p]
                del node[path[-1]]
                self.refused()

    def test_the_scripts_name_no_person_board_host_or_field(self):
        source = "".join(p.read_text() for p in (SKILL / "scripts").glob("*.py"))
        for pattern in (r"customfield_\d", r"https?://", r"\b[A-Z]{2,}-\d+", r"@\w+\.\w+"):
            self.assertIsNone(re.search(pattern, source), pattern)


if __name__ == "__main__":
    unittest.main()
