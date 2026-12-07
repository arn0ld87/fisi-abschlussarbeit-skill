"""Local web server: serves the UI and a small JSON API on 127.0.0.1 only."""
from __future__ import annotations

import argparse
import json
import secrets
import shutil
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import modes, runner

STATIC = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
MAX_BODY = 1_000_000


class AppState:
    def __init__(self, skill_dir: Path, project_dir: Path, token: str) -> None:
        self.skill_dir = skill_dir
        self.project_dir = project_dir
        self.token = token
        self.jobs = runner.JobStore()
        self.lock = threading.Lock()

    def info(self) -> dict:
        return {
            "skill_dir": str(self.skill_dir),
            "project_dir": str(self.project_dir),
            "claude": runner.claude_bin(),
            "tools": {name: bool(shutil.which(name)) for name in ("pandoc", "pdftotext", "lualatex", "xelatex")},
            "modes": [{"key": m.key, "label": m.label, "purpose": m.purpose, "file_hint": m.file_hint,
                       "local_actions": list(m.local_actions), "chat": m.chat} for m in modes.MODES],
        }


def make_handler(state: AppState):
    class Handler(BaseHTTPRequestHandler):
        server_version = "fisi-gui"

        def log_message(self, fmt, *args):  # quiet by default
            pass

        # ---- helpers
        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _host_ok(self) -> bool:
            # Blocks DNS-rebinding: only loopback host names are accepted.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return host in {"127.0.0.1", "localhost"}

        def _api_ok(self) -> bool:
            return secrets.compare_digest(self.headers.get("X-Fisi-Token", ""), state.token)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise runner.UserError("Anfrage zu groß.")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw or b"{}")
            if not isinstance(data, dict):
                raise runner.UserError("JSON-Objekt erwartet.")
            return data

        # ---- routing
        def do_GET(self):
            if not self._host_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "Host nicht erlaubt"})
            url = urlparse(self.path)
            if not url.path.startswith("/api/"):
                return self._static(url.path)
            if not self._api_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "Token fehlt oder falsch"})
            try:
                if url.path == "/api/state":
                    return self._json(200, state.info())
                if url.path == "/api/files":
                    return self._json(200, {"files": runner.list_files(state.project_dir)})
                if url.path.startswith("/api/job/"):
                    job = state.jobs.get(url.path.rsplit("/", 1)[-1])
                    if not job:
                        return self._json(404, {"error": "Lauf nicht gefunden"})
                    since = int(parse_qs(url.query).get("since", ["0"])[0])
                    return self._json(200, job.snapshot(since))
            except runner.UserError as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(404, {"error": "Unbekannter Endpunkt"})

        def do_POST(self):
            if not self._host_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "Host nicht erlaubt"})
            if not self._api_ok():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "Token fehlt oder falsch"})
            path = urlparse(self.path).path
            try:
                body = self._body()
                if path == "/api/project":
                    return self._set_project(body)
                if path == "/api/prompt":
                    return self._json(200, {"prompt": self._prompt(body)})
                if path == "/api/script":
                    res = runner.run_script(state.skill_dir, state.project_dir,
                                            str(body.get("action")), body.get("params") or {})
                    return self._json(200, res.as_dict())
                if path == "/api/claude":
                    return self._claude(body)
                if path.startswith("/api/job/") and path.endswith("/cancel"):
                    job = state.jobs.get(path.split("/")[3])
                    if not job:
                        return self._json(404, {"error": "Lauf nicht gefunden"})
                    job.cancel()
                    return self._json(200, {"ok": True})
            except runner.UserError as exc:
                return self._json(400, {"error": str(exc)})
            except (json.JSONDecodeError, KeyError, FileNotFoundError) as exc:
                return self._json(400, {"error": f"Ungültige Anfrage: {exc}"})
            return self._json(404, {"error": "Unbekannter Endpunkt"})

        # ---- handlers
        def _static(self, path: str):
            name = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (STATIC / name).resolve()
            if STATIC not in target.parents or not target.is_file():
                return self._json(404, {"error": "Nicht gefunden"})
            self._send(200, target.read_bytes(), CONTENT_TYPES.get(target.suffix, "application/octet-stream"))

        def _set_project(self, body: dict):
            p = Path(str(body.get("path", ""))).expanduser()
            if not p.is_dir():
                raise runner.UserError(f"Ordner nicht gefunden: {p}")
            p = p.resolve()
            if p == state.skill_dir or state.skill_dir in p.parents:
                # AGENTS.md: projects never live inside the skill folder.
                raise runner.UserError("Der Projektordner darf nicht im Skill-Ordner liegen.")
            with state.lock:
                state.project_dir = p
            return self._json(200, state.info())

        def _file_arg(self, body: dict) -> str | None:
            rel = str(body.get("file") or "").strip()
            if not rel:
                return None
            runner.resolve_in(state.project_dir, rel)  # validate only
            return rel

        def _prompt(self, body: dict) -> str:
            key = str(body.get("mode"))
            if key not in modes.MODE_BY_KEY:
                raise runner.UserError(f"Unbekannter Modus: {key}")
            return modes.build_prompt(state.skill_dir, key, self._file_arg(body), str(body.get("request", "")))

        def _claude(self, body: dict):
            binary = runner.claude_bin()
            if not binary:
                raise runner.UserError("Claude Code (claude) nicht gefunden. Prompt kopieren und selbst ausführen.")
            session_id = str(body.get("session_id") or "") or None
            if session_id and body.get("followup"):
                prompt = str(body.get("request", "")).strip()
                if not prompt:
                    raise runner.UserError("Antwort ist leer.")
            else:
                prompt = self._prompt(body)
                session_id = None
            cmd = runner.build_claude_cmd(binary, prompt, state.skill_dir,
                                          str(body.get("permission", "read")), session_id,
                                          str(body.get("model") or "") or None)
            job = state.jobs.create(cmd, state.project_dir)
            return self._json(200, {"job": job.id})

    return Handler


def default_skill_dir() -> Path:
    here = Path(__file__).resolve().parents[2] / "abschlussarbeit"
    for cand in (here, Path.home() / ".claude" / "skills" / "abschlussarbeit"):
        if (cand / "SKILL.md").is_file():
            return cand.resolve()
    return here


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fisi_gui", description="Grafische Oberfläche für den Skill abschlussarbeit")
    ap.add_argument("--project", default=".", help="Projektordner mit den Unterlagen (Standard: aktueller Ordner)")
    ap.add_argument("--skill", default=None, help="Pfad zum Skill-Ordner (Standard: ../abschlussarbeit oder ~/.claude/skills/abschlussarbeit)")
    ap.add_argument("--port", type=int, default=0, help="Port (Standard: frei wählen)")
    ap.add_argument("--no-browser", action="store_true", help="Browser nicht automatisch öffnen")
    args = ap.parse_args(argv)

    skill = Path(args.skill).expanduser().resolve() if args.skill else default_skill_dir()
    if not (skill / "SKILL.md").is_file():
        print(f"Skill nicht gefunden: {skill} (SKILL.md fehlt). Mit --skill angeben.", file=sys.stderr)
        return 2
    project = Path(args.project).expanduser().resolve()
    if not project.is_dir():
        print(f"Projektordner nicht gefunden: {project}", file=sys.stderr)
        return 2

    state = AppState(skill, project, secrets.token_urlsafe(24))
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    url = f"http://127.0.0.1:{httpd.server_address[1]}/#t={state.token}"
    print(f"FISI-Oberfläche läuft: {url}\nSkill: {skill}\nProjekt: {project}\nBeenden mit Strg+C.")
    if not args.no_browser:
        threading.Timer(0.3, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
