"""Run the skill's local scripts and headless Claude Code sessions."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT_TIMEOUT = 300  # seconds; pandoc/lualatex can be slow
DOC_SUFFIXES = {".md", ".txt", ".docx", ".odt", ".rtf", ".html", ".pdf", ".csv"}


class UserError(ValueError):
    """Input problem that is shown to the user as is."""


# --------------------------------------------------------------------------- paths

def resolve_in(base: Path, rel: str) -> Path:
    """Resolve rel inside base; refuse anything that leaves base."""
    if not rel:
        raise UserError("Keine Datei gewählt.")
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise UserError(f"Pfad liegt außerhalb des Projektordners: {rel}")
    return p


def list_files(base: Path, limit: int = 500) -> list[str]:
    """Documents below base, relative, hidden folders skipped."""
    out: list[str] = []
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in {"node_modules", "__pycache__"})
        for name in sorted(files):
            if Path(name).suffix.lower() in DOC_SUFFIXES and not name.startswith("."):
                out.append(str((Path(root) / name).relative_to(base)))
                if len(out) >= limit:
                    return out
    return out


# --------------------------------------------------------------------------- local scripts

EXIT_MEANING = {
    "check_doc": {0: "Lauf erfolgreich – Befunde im Bericht. Exit 0 heißt nicht „abgabefertig“.",
                  1: "Befund: offene Platzhalter oder mögliche Geheimnisse (--strict).",
                  2: "Nichts geprüft: Datei, Format oder Konverter fehlt."},
    "check_antrag": {0: "Keine Rechen- oder Rahmenbefunde. Exit 0 heißt nicht „bestanden“.",
                     1: "Befund: Rechen- oder Rahmenfehler (mit --strict auch Inhalt/Text).",
                     2: "Nichts geprüft: Datei, Format, Konverter oder Gesamtzeile fehlt."},
    "wirtschaftlichkeit": {0: "Gerechnet. Ergebnisse nur so gut wie die Annahmen.",
                           2: "Eingabefehler – nichts berechnet."},
    "export": {0: "Export erstellt.", 2: "Nichts exportiert (siehe Meldung)."},
}


@dataclass
class ScriptResult:
    action: str
    cmd: list[str]
    exit_code: int
    stdout: str
    stderr: str

    def as_dict(self) -> dict:
        meaning = EXIT_MEANING.get(self.action, {}).get(self.exit_code, "Unerwarteter Exit-Code.")
        return {"action": self.action, "cmd": self.cmd, "exit_code": self.exit_code,
                "meaning": meaning, "stdout": self.stdout, "stderr": self.stderr}


def _num(value, name: str) -> str:
    s = str(value).strip()
    if not s:
        raise UserError(f"{name} fehlt.")
    if len(s) > 32 or s.startswith("-"):
        raise UserError(f"{name} ist keine Zahl: {s}")
    return s


def _float_arg(value, name: str) -> str:
    """German number for argparse type=float options (amort, strom).

    Same convention as num() in wirtschaftlichkeit.py: a comma is the decimal
    separator, 1.890 is a thousands group. argparse float() would reject 14,02
    and misread 3.710 as 3.71.
    """
    s = _num(value, name).replace("€", "").replace("\u00a0", "").replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        float(s)
    except ValueError:
        raise UserError(f"{name} ist keine Zahl: {value}") from None
    return s


def build_script_cmd(skill_dir: Path, project_dir: Path, action: str, params: dict) -> list[str]:
    """Translate GUI parameters into an argument list (never a shell string)."""
    py = sys.executable
    scripts = skill_dir / "scripts"
    if action == "check_doc":
        cmd = [py, str(scripts / "check_doc.py"), str(resolve_in(project_dir, params.get("file", "")))]
        for key, flag in (("min_pages", "--min-pages"), ("max_pages", "--max-pages")):
            if str(params.get(key, "")).strip():
                cmd += [flag, _num(params[key], flag)]
        if params.get("strict"):
            cmd.append("--strict")
        return cmd
    if action == "check_antrag":
        cmd = [py, str(scripts / "check_antrag.py"), str(resolve_in(project_dir, params.get("file", "")))]
        if str(params.get("max_stunden", "")).strip():
            cmd += ["--max-stunden", _num(params["max_stunden"], "--max-stunden")]
        if params.get("strict"):
            cmd.append("--strict")
        return cmd
    if action == "wirtschaftlichkeit":
        sub = params.get("sub")
        cmd = [py, str(scripts / "wirtschaftlichkeit.py")]
        if sub == "amort":
            cmd += ["amort", "--investition", _float_arg(params.get("investition", ""), "Investition"),
                    "--einsparung", _float_arg(params.get("einsparung", ""), "Einsparung")]
            if str(params.get("laufend", "")).strip():
                cmd += ["--laufend", _float_arg(params["laufend"], "Laufende Kosten")]
            if str(params.get("periode", "")).strip():
                cmd += ["--periode", str(params["periode"]).strip()[:20]]
        elif sub == "nwa":
            cmd += ["nwa", str(resolve_in(project_dir, params.get("file", "")))]
            if str(params.get("skala", "")).strip():
                cmd += ["--skala", str(params["skala"]).strip()[:10]]
        elif sub == "kosten":
            posten = [p.strip() for p in str(params.get("posten", "")).splitlines() if p.strip()]
            if not posten:
                raise UserError("Mindestens ein Posten nötig, z. B. Prüfling:40h*15")
            cmd += ["kosten", "--posten", *posten]
        elif sub == "strom":
            cmd += ["strom", "--watt", _float_arg(params.get("watt", ""), "Leistung"),
                    "--preis", _float_arg(params.get("preis", ""), "Preis")]
            if str(params.get("stunden", "")).strip():
                cmd += ["--stunden", _float_arg(params["stunden"], "Stunden")]
        elif sub == "tco":
            alts = [a.strip() for a in str(params.get("alternativen", "")).splitlines() if a.strip()]
            if not alts:
                raise UserError("Mindestens eine Alternative nötig, z. B. A:einmalig=5000,jaehrlich=1200")
            cmd += ["tco", "--jahre", _num(params.get("jahre", ""), "Jahre")]
            for a in alts:
                cmd += ["--alt", a]
        else:
            raise UserError(f"Unbekannte Rechnung: {sub}")
        return cmd
    if action == "export":
        src = resolve_in(project_dir, params.get("file", ""))
        if src.suffix.lower() != ".md":
            raise UserError("Export braucht eine Markdown-Datei (.md).")
        fmt = params.get("format")
        if fmt not in {"docx", "pdf", "html"}:
            raise UserError("Format muss docx, pdf oder html sein.")
        return ["bash", str(scripts / "export.sh"), str(src), fmt]
    raise UserError(f"Unbekannte Aktion: {action}")


def run_script(skill_dir: Path, project_dir: Path, action: str, params: dict) -> ScriptResult:
    cmd = build_script_cmd(skill_dir, project_dir, action, params)
    env = os.environ.copy()
    if action == "export" and params.get("force"):
        env["FORCE"] = "1"
    try:
        proc = subprocess.run(cmd, cwd=project_dir, capture_output=True, text=True,
                              timeout=SCRIPT_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return ScriptResult(action, cmd, 124, "", f"Abbruch nach {SCRIPT_TIMEOUT} s.")
    return ScriptResult(action, cmd, proc.returncode, proc.stdout, proc.stderr)


# --------------------------------------------------------------------------- Claude Code

PERMISSIONS = ("read", "edit")


def claude_bin() -> str | None:
    return os.environ.get("FISI_CLAUDE_BIN") or shutil.which("claude")


def build_claude_cmd(binary: str, prompt: str, skill_dir: Path, permission: str,
                     session_id: str | None, model: str | None) -> list[str]:
    if permission not in PERMISSIONS:
        raise UserError(f"Unbekannte Berechtigung: {permission}")
    scripts = skill_dir / "scripts"
    allowed = ["Read", "Glob", "Grep", "Skill",
               f"Bash(python3 {scripts}/*)", f"Bash(bash {scripts}/export.sh *)"]
    cmd = [binary, "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--add-dir", str(skill_dir)]
    if permission == "edit":
        allowed += ["Edit", "Write"]
        cmd += ["--permission-mode", "acceptEdits"]
    cmd += ["--allowedTools", *allowed]
    if session_id:
        cmd += ["--resume", session_id]
    if model:
        cmd += ["--model", model]
    return cmd


def parse_stream_line(line: str) -> list[dict]:
    """Map one stream-json line to zero or more GUI events."""
    line = line.strip()
    if not line:
        return []
    try:
        msg = json.loads(line)
    except json.JSONDecodeError:
        return [{"kind": "log", "text": line}]
    t = msg.get("type")
    if t == "system" and msg.get("subtype") == "init":
        return [{"kind": "session", "session_id": msg.get("session_id"), "model": msg.get("model")}]
    if t == "assistant":
        events = []
        for block in msg.get("message", {}).get("content", []):
            if block.get("type") == "text" and block.get("text", "").strip():
                events.append({"kind": "text", "text": block["text"]})
            elif block.get("type") == "tool_use":
                events.append({"kind": "tool", "text": _tool_summary(block)})
        return events
    if t == "result":
        return [{"kind": "result", "is_error": bool(msg.get("is_error")),
                 "text": msg.get("result") or "", "session_id": msg.get("session_id"),
                 "cost_usd": msg.get("total_cost_usd"), "duration_ms": msg.get("duration_ms"),
                 "denials": [d.get("tool_name") for d in msg.get("permission_denials") or []]}]
    return []


def _tool_summary(block: dict) -> str:
    name = block.get("name", "?")
    inp = block.get("input") or {}
    detail = inp.get("file_path") or inp.get("command") or inp.get("pattern") or inp.get("skill") or ""
    detail = str(detail)
    return f"{name}: {detail[:160]}" if detail else name


@dataclass
class Job:
    id: str
    cmd: list[str]
    cwd: Path
    events: list[dict] = field(default_factory=list)
    done: bool = False
    exit_code: int | None = None
    session_id: str | None = None
    started: float = field(default_factory=time.time)
    _proc: subprocess.Popen | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, ev: dict) -> None:
        with self._lock:
            if ev.get("session_id"):
                self.session_id = ev["session_id"]
            self.events.append(ev)

    def snapshot(self, since: int) -> dict:
        with self._lock:
            return {"id": self.id, "events": self.events[since:], "next": len(self.events),
                    "done": self.done, "exit_code": self.exit_code, "session_id": self.session_id}

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            self._proc = subprocess.Popen(self.cmd, cwd=self.cwd, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                          text=True, bufsize=1)
        except OSError as exc:
            self.add({"kind": "error", "text": f"Claude Code ließ sich nicht starten: {exc}"})
            self._finish(127)
            return
        stderr_lines: list[str] = []
        t = threading.Thread(target=lambda: stderr_lines.extend(self._proc.stderr), daemon=True)
        t.start()
        for line in self._proc.stdout:
            for ev in parse_stream_line(line):
                self.add(ev)
        code = self._proc.wait()
        t.join(timeout=2)
        if code != 0 and stderr_lines:
            self.add({"kind": "error", "text": "".join(stderr_lines)[-4000:]})
        self._finish(code)

    def _finish(self, code: int) -> None:
        with self._lock:
            self.exit_code = code
            self.done = True

    def cancel(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            self.add({"kind": "log", "text": "Abgebrochen."})


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, cmd: list[str], cwd: Path) -> Job:
        job = Job(id=uuid.uuid4().hex, cmd=cmd, cwd=cwd)
        with self._lock:
            self._jobs[job.id] = job
        job.start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)
