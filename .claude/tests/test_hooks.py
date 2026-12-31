"""The hooks that guard pushes and secrets, fed the payload Claude Code sends. The SonarQube server is a local stub."""
import fnmatch
import json
import os
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

CLAUDE = Path(__file__).resolve().parents[1]


def hook(name, command, **env):
    base = {k: v for k, v in os.environ.items() if not k.startswith("SONAR_")}
    with tempfile.TemporaryDirectory() as cwd:  # no sonar-project.properties to fall back on
        r = subprocess.run(["bash", str(CLAUDE / "hooks" / name)], input=json.dumps({"tool_input": {"command": command}}),
                           capture_output=True, text=True, env={**base, **env}, cwd=cwd)
    return r.returncode, r.stderr


class SonarPrePush(unittest.TestCase):
    def push(self, command="git push origin x", **env):
        return hook("sonar-pre-push.sh", command, **env)

    def test_off_by_default_and_says_so(self):
        for value in (None, "", "0", "false", "No", "OFF"):
            with self.subTest(value):
                rc, err = self.push(**({} if value is None else {"SONAR_GATE": value}))
                self.assertEqual(0, rc)
                self.assertIn("NOT analysed", err)

    def test_on_without_a_server_fails_closed(self):
        for value in ("1", "true", "yess"):
            with self.subTest(value):
                rc, err = self.push(SONAR_GATE=value)
                self.assertEqual(2, rc)
                self.assertIn("SONAR_HOST_URL is not set", err)

    def test_on_with_an_unreachable_server_fails_closed(self):
        self.assertEqual(2, self.push(SONAR_GATE="1", SONAR_HOST_URL="http://127.0.0.1:9", SONAR_TOKEN="t", SONAR_PROJECT_KEY="k")[0])

    def test_skip_is_loud(self):
        rc, err = self.push(SONAR_GATE="1", SONAR_GATE_SKIP="1")
        self.assertEqual(0, rc)
        self.assertIn("BYPASSED", err)

    def test_other_commands_are_ignored(self):
        self.assertEqual((0, ""), self.push("git status", SONAR_GATE="1"))

    def against(self, status, issues):
        class Stub(BaseHTTPRequestHandler):
            def do_GET(self):
                body = {"projectStatus": {"status": status}} if "qualitygates" in self.path else issues
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Stub)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            return self.push(SONAR_GATE="1", SONAR_HOST_URL=f"http://127.0.0.1:{server.server_port}", SONAR_TOKEN="t", SONAR_PROJECT_KEY="k")
        finally:
            server.shutdown()
            server.server_close()

    def test_on_follows_the_server(self):
        self.assertEqual(0, self.against("OK", {"total": 0, "issues": []})[0])
        self.assertEqual(2, self.against("ERROR", {"total": 0, "issues": []})[0])
        self.assertEqual(2, self.against("OK", {"total": 3, "issues": []})[0])

    def test_an_answer_without_a_count_is_not_zero(self):
        rc, err = self.against("OK", {"unexpected": True})
        self.assertEqual(2, rc)
        self.assertIn("no issue count", err)


REFUSED = [
    "gcloud secrets versions access latest --secret=x",
    "gcloud --project=p secrets versions access latest --secret=x",
    "gcloud secrets --project p versions destroy 1 --secret=x",
    "V=$(gcloud secrets versions access latest --secret=x)",
    "cd infra && gcloud secrets delete x",
    "gcloud secrets add-iam-policy-binding x --member=m --role=r",
    "az keyvault secret show --name x --vault-name v",
    "az --subscription s keyvault secret download --name x",
    "az keyvault set-policy --name v",
]
ALLOWED = [
    "gcloud secrets list",
    "gcloud secrets describe x",
    "gcloud secrets versions list x",
    "gcloud run services list",
    "az keyvault secret list --vault-name v",
    "git log --oneline",
]


class BlockDangerous(unittest.TestCase):
    def test_secret_values_are_refused_wherever_the_flags_are(self):
        for command in REFUSED:
            with self.subTest(command):
                rc, err = hook("block-dangerous.sh", command)
                self.assertEqual(2, rc)
                self.assertIn("secret", err)

    def test_looking_at_names_is_allowed(self):
        for command in ALLOWED:
            with self.subTest(command):
                self.assertEqual((0, ""), hook("block-dangerous.sh", command))

    def test_the_older_rules_still_hold(self):
        for command in ("rm -rf x", "git push --force", "git reset --hard", "terraform apply"):
            with self.subTest(command):
                self.assertEqual(2, hook("block-dangerous.sh", command)[0])


class Settings(unittest.TestCase):
    rules = json.loads((CLAUDE / "settings.json").read_text())["permissions"]

    def matches(self, tier, command):
        return any(fnmatch.fnmatchcase(command, r[5:-1]) for r in self.rules[tier] if r.startswith("Bash("))

    def test_the_verify_script_is_asked_about_like_a_push(self):
        for command in ("git push origin x", "eng/verify.sh abc", "./eng/verify.sh abc", "bash eng/verify.sh abc"):
            with self.subTest(command):
                self.assertTrue(self.matches("ask", command))
                self.assertFalse(self.matches("allow", command))

    def test_plain_secret_reads_are_denied(self):
        for command in ("gcloud secrets versions access latest --secret=x", "az keyvault secret show --name x"):
            self.assertTrue(self.matches("deny", command), command)
        self.assertFalse(self.matches("deny", "gcloud secrets list"))

    def test_every_hook_named_in_settings_exists_and_runs(self):
        hooks = json.loads((CLAUDE / "settings.json").read_text())["hooks"]
        for command in (h["command"] for group in hooks.values() for entry in group for h in entry["hooks"]):
            path = Path(command.replace("${CLAUDE_PROJECT_DIR}", str(CLAUDE.parent)))
            self.assertTrue(os.access(path, os.X_OK), command)


if __name__ == "__main__":
    unittest.main()
