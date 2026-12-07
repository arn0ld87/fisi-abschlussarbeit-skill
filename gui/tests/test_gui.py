#!/usr/bin/env python3
"""Tests for the FISI GUI. Run: python3 gui/tests/test_gui.py"""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

GUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GUI))

from fisi_gui import modes, runner, server  # noqa: E402

SKILL = GUI.parent / "abschlussarbeit"
EXAMPLES = SKILL / "examples"

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
sid = args[args.index("--resume") + 1] if "--resume" in args else "sess-1"
print(json.dumps({"type": "system", "subtype": "init", "session_id": sid, "model": "fake"}))
print(json.dumps({"type": "assistant", "message": {"content": [
    {"type": "tool_use", "name": "Read", "input": {"file_path": "x.md"}},
    {"type": "text", "text": "PROMPT:" + args[args.index("-p") + 1]}]}}))
print(json.dumps({"type": "result", "is_error": False, "result": "fertig", "session_id": sid,
                  "total_cost_usd": 0.01, "duration_ms": 1200, "permission_denials": []}))
'''


@unittest.skipUnless((SKILL / "SKILL.md").is_file(), "Submodul abschlussarbeit fehlt (git submodule update --init)")
class Modes(unittest.TestCase):
    def test_every_mode_has_command_wrapper(self):
        for m in modes.MODES:
            self.assertIn(f"/fisi-{m.key}", modes.command_template(SKILL, m.key))

    def test_modes_match_skill_table(self):
        skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for m in modes.MODES:
            self.assertIn(f"`/fisi-{m.key}`", skill_md)

    def test_build_prompt_fills_arguments(self):
        p = modes.build_prompt(SKILL, "review", "doku.md", "Kapitel 3 prüfen")
        self.assertIn("Modus `/fisi-review`", p)
        self.assertIn("Datei: doku.md\nKapitel 3 prüfen", p)
        self.assertNotIn("$ARGUMENTS", p)
        self.assertFalse(p.startswith("---"))

    def test_unknown_mode(self):
        with self.assertRaises(KeyError):
            modes.build_prompt(SKILL, "hack", None, "")


class Paths(unittest.TestCase):
    def test_resolve_refuses_escape(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            with self.assertRaises(runner.UserError):
                runner.resolve_in(base, "../etc/passwd")
            with self.assertRaises(runner.UserError):
                runner.resolve_in(base, "/etc/passwd")
            self.assertEqual(runner.resolve_in(base, "a/b.md"), base / "a" / "b.md")

    def test_list_files_skips_hidden(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / ".git").mkdir()
            (base / ".git" / "x.md").write_text("x")
            (base / "doku.md").write_text("x")
            (base / "bild.png").write_text("x")
            self.assertEqual(runner.list_files(base), ["doku.md"])


class ClaudeCmd(unittest.TestCase):
    def test_read_permission(self):
        cmd = runner.build_claude_cmd("claude", "hi", SKILL, "read", None, None)
        self.assertNotIn("acceptEdits", cmd)
        self.assertNotIn("Write", cmd)
        self.assertIn("--add-dir", cmd)
        self.assertEqual(cmd[cmd.index("-p") + 1], "hi")

    def test_edit_permission_and_resume(self):
        cmd = runner.build_claude_cmd("claude", "hi", SKILL, "edit", "abc", "opus")
        self.assertIn("acceptEdits", cmd)
        self.assertIn("Write", cmd)
        self.assertEqual(cmd[cmd.index("--resume") + 1], "abc")
        self.assertEqual(cmd[cmd.index("--model") + 1], "opus")

    def test_bad_permission(self):
        with self.assertRaises(runner.UserError):
            runner.build_claude_cmd("claude", "hi", SKILL, "bypassPermissions", None, None)

    def test_parse_stream(self):
        self.assertEqual(runner.parse_stream_line(""), [])
        self.assertEqual(runner.parse_stream_line("kein json")[0]["kind"], "log")
        ev = runner.parse_stream_line(json.dumps({"type": "system", "subtype": "init", "session_id": "s"}))
        self.assertEqual(ev[0], {"kind": "session", "session_id": "s", "model": None})


@unittest.skipUnless((SKILL / "SKILL.md").is_file(), "Submodul abschlussarbeit fehlt")
class Scripts(unittest.TestCase):
    def test_check_doc_on_example(self):
        r = runner.run_script(SKILL, EXAMPLES, "check_doc", {"file": "beispiel-1-backup-pbs.md"})
        self.assertEqual(r.exit_code, 0, r.stderr)
        self.assertIn("Lauf erfolgreich", r.as_dict()["meaning"])

    def test_check_antrag_on_example(self):
        r = runner.run_script(SKILL, EXAMPLES, "check_antrag", {"file": "beispiel-4-projektantrag-logging.md"})
        self.assertIn(r.exit_code, (0, 1), r.stderr)

    def test_nwa(self):
        r = runner.run_script(SKILL, EXAMPLES, "wirtschaftlichkeit", {"sub": "nwa", "file": "beispiel1-nwa.csv"})
        self.assertEqual(r.exit_code, 0, r.stderr)
        self.assertIn("Proxmox Backup Server", r.stdout)

    def test_amort(self):
        r = runner.run_script(SKILL, EXAMPLES, "wirtschaftlichkeit",
                              {"sub": "amort", "investition": "3710", "einsparung": "385", "laufend": "14,02"})
        self.assertEqual(r.exit_code, 0, r.stderr)

    def test_german_numbers(self):
        cmd = runner.build_script_cmd(SKILL, EXAMPLES, "wirtschaftlichkeit",
                                      {"sub": "amort", "investition": "3.710", "einsparung": "385", "laufend": "14,02"})
        self.assertEqual(cmd[cmd.index("--investition") + 1], "3710")
        self.assertEqual(cmd[cmd.index("--laufend") + 1], "14.02")

    def test_number_validation(self):
        with self.assertRaises(runner.UserError):
            runner.build_script_cmd(SKILL, EXAMPLES, "wirtschaftlichkeit",
                                    {"sub": "amort", "investition": "--help", "einsparung": "1"})

    def test_export_needs_markdown(self):
        with self.assertRaises(runner.UserError):
            runner.build_script_cmd(SKILL, EXAMPLES, "export", {"file": "beispiel1-nwa.csv", "format": "docx"})


@unittest.skipUnless((SKILL / "SKILL.md").is_file(), "Submodul abschlussarbeit fehlt")
class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        fake = Path(cls.tmp.name) / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        os.environ["FISI_CLAUDE_BIN"] = str(fake)
        cls.project = Path(cls.tmp.name) / "projekt"
        cls.project.mkdir()
        (cls.project / "doku.md").write_text("# 1 Einleitung\n\nText [[OFFEN: Datum]]\n", encoding="utf-8")
        cls.state = server.AppState(SKILL, cls.project.resolve(), "tok")
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(cls.state))
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        os.environ.pop("FISI_CLAUDE_BIN", None)
        cls.tmp.cleanup()

    def req(self, path, body=None, token="tok", host=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data)
        r.add_header("X-Fisi-Token", token)
        if data:
            r.add_header("Content-Type", "application/json")
        if host:
            r.add_header("Host", host)
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_index_served(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as resp:
            self.assertIn(b"FISI", resp.read())

    def test_token_required(self):
        self.assertEqual(self.req("/api/state", token="falsch")[0], 403)

    def test_foreign_host_rejected(self):
        self.assertEqual(self.req("/api/state", host="evil.example")[0], 403)

    def test_state_and_files(self):
        code, info = self.req("/api/state")
        self.assertEqual(code, 200)
        self.assertEqual(len(info["modes"]), 9)
        self.assertEqual(self.req("/api/files")[1]["files"], ["doku.md"])

    def test_script_endpoint(self):
        code, r = self.req("/api/script", {"action": "check_doc", "params": {"file": "doku.md", "strict": True}})
        self.assertEqual(code, 200)
        self.assertEqual(r["exit_code"], 1)

    def test_path_escape_rejected(self):
        code, r = self.req("/api/script", {"action": "check_doc", "params": {"file": "../../etc/passwd"}})
        self.assertEqual(code, 400)

    def test_project_inside_skill_rejected(self):
        code, _ = self.req("/api/project", {"path": str(SKILL / "examples")})
        self.assertEqual(code, 400)

    def _wait(self, job):
        for _ in range(50):
            code, snap = self.req(f"/api/job/{job}")
            if snap["done"]:
                return snap
            time.sleep(0.1)
        self.fail("Job wurde nicht fertig")

    def test_claude_run_and_followup(self):
        code, r = self.req("/api/claude", {"mode": "fachgespraech", "file": "doku.md", "request": "Los"})
        self.assertEqual(code, 200, r)
        snap = self._wait(r["job"])
        self.assertEqual(snap["exit_code"], 0)
        self.assertEqual(snap["session_id"], "sess-1")
        kinds = [e["kind"] for e in snap["events"]]
        self.assertEqual(kinds, ["session", "tool", "text", "result"])
        self.assertIn("/fisi-fachgespraech", snap["events"][2]["text"])

        code, r = self.req("/api/claude", {"mode": "fachgespraech", "request": "Meine Antwort",
                                           "session_id": "sess-1", "followup": True})
        snap = self._wait(r["job"])
        self.assertEqual(snap["events"][2]["text"], "PROMPT:Meine Antwort")


if __name__ == "__main__":
    unittest.main(verbosity=2)
