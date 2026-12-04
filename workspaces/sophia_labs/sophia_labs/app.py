"""Sophia-Labs local app: one small web server, standard library only.

  python -m sophia_labs            # this computer only, opens the browser
  python -m sophia_labs --lan      # also phones and tablets on the same Wi-Fi (pairing code required)
  python -m sophia_labs --no-browser --port 8765

Safety: by default the server answers only this computer, and only requests
addressed to localhost (this blocks DNS-rebinding pages). In --lan mode every
API call needs the 6-digit pairing code shown in this terminal, because the
checker runs code.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import secrets
import socket
import sys
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__, config, llm, speech, tutors
from .curriculum import MODULES, check_exercise, get_exercise, roadmap
from .store import Store
from .tools import active_limits

WEB = Path(__file__).resolve().parent / "web"
MAX_BODY = 1_000_000

_pull = {"state": "idle", "detail": ""}


def lan_address() -> str | None:
    """This machine's address on the local network (no packets are sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


class App:
    """State shared by all requests."""

    def __init__(self, store: Store | None = None, lan: bool = False, port: int = 8765, transport=llm.http_json):
        self.store = store or Store()
        self.lan = lan
        self.port = port
        self.pin = f"{secrets.randbelow(10**6):06d}" if lan else None
        self.session_token = secrets.token_urlsafe(24) if lan else None
        self.transport = transport
        self.pair_fails = 0
        self.pair_locked_until = 0.0

    # --- API handlers: each returns (status, payload) -----------------------

    def status(self, _q, _b):
        settings = config.load()
        model = {"provider": settings["provider"]}
        if settings["provider"] == "ollama":
            model.update(llm.ollama_status(settings, self.transport), url=settings["ollama_url"],
                         model=settings["ollama_model"])
        elif settings["provider"] == "gemini":
            model.update(has_key=bool(config.gemini_key()), model=settings["gemini_model"])
        lan_ip = lan_address() if self.lan else None
        return 200, {"version": __version__, "model": model, "pull": dict(_pull), "speech": speech.status(),
                     "settings": {k: settings[k] for k in config.EDITABLE}, "runner_limits": active_limits(),
                     "lan": {"enabled": self.lan, "url": f"http://{lan_ip}:{self.port}" if lan_ip else None},
                     "data_dir": str(config.data_dir()),
                     "teachers": {tid: t["name"] for tid, t in tutors.TEACHERS.items()}}

    def curriculum(self, _q, _b):
        progress = self.store.progress()
        mods = []
        for mid in roadmap()["order"]:
            spec = MODULES[mid]
            mods.append({"id": mid, "title": spec["title"], "goal": spec["goal"], "requires": spec["requires"],
                         "exercises": [ex["title"] for ex in spec["exercises"]],
                         "passed": [i for i, v in progress["exercises"].get(mid, {}).items() if v["passed"]]})
        rm = roadmap(completed=progress["completed_modules"])
        return 200, {"modules": mods, "next": rm.get("next", []), "completed": progress["completed_modules"]}

    def exercise(self, q, _b):
        out = get_exercise(q.get("module", [""])[0], int(q.get("index", ["0"])[0] or 0))
        return (400 if "error" in out else 200), out

    def check(self, _q, b):
        result = check_exercise(str(b.get("module", "")), str(b.get("submission", "")), int(b.get("index", 0)))
        if "error" in result:
            return 400, result
        return 200, self.store.record(result)

    def progress(self, _q, _b):
        return 200, {**self.store.progress(), "history": self.store.history(20)}

    def chat(self, _q, b):
        message = str(b.get("message", "")).strip()
        if not message:
            return 400, {"error": "empty message"}
        history = [h for h in b.get("history", []) if isinstance(h, dict) and h.get("role") in ("user", "assistant")]
        out = tutors.respond(config.load(), message, history=history, teacher=b.get("teacher") or None,
                             module=b.get("module") or None, index=int(b.get("index", 0)),
                             progress=self.store.progress(), last_result=b.get("last_result"),
                             on_check=self.store.record, transport=self.transport)
        return 200, out

    def settings(self, _q, b):
        try:
            return 200, {"settings": {k: v for k, v in config.save(b).items() if k in config.EDITABLE}}
        except ValueError as exc:
            return 400, {"error": str(exc)}

    def ollama_pull(self, _q, _b):
        settings = config.load()
        if _pull["state"] == "pulling":
            return 202, dict(_pull)

        def work():
            _pull.update(state="pulling", detail=f"downloading {settings['ollama_model']} (often 2 GB or more)")
            try:
                self.transport(settings["ollama_url"].rstrip("/") + "/api/pull",
                               {"model": settings["ollama_model"], "stream": False}, timeout=3600)
                _pull.update(state="done", detail=f"{settings['ollama_model']} is ready")
            except llm.ProviderError as exc:
                _pull.update(state="failed", detail=str(exc))

        threading.Thread(target=work, daemon=True).start()
        return 202, dict(_pull)

    def voice_setup(self, _q, _b):
        if not speech.kokoro_installed():
            return 409, {**speech.status(), "error": "The Kokoro package isn't installed. Re-run the launcher, or "
                                                     "run: pip install kokoro-onnx soundfile"}
        return 202, speech.start_download()

    PAIR_MAX_FAILS = 5
    PAIR_LOCK_SECONDS = 300

    def pair(self, _q, b):
        if not self.lan:
            return 200, {"token": None}
        now = time.monotonic()
        if now < self.pair_locked_until:
            return 429, {"error": "too many wrong codes; try again in a few minutes"}
        if secrets.compare_digest(str(b.get("pin", "")), self.pin):
            self.pair_fails = 0
            return 200, {"token": self.session_token}
        self.pair_fails += 1
        if self.pair_fails >= self.PAIR_MAX_FAILS:
            self.pair_fails = 0
            self.pair_locked_until = now + self.PAIR_LOCK_SECONDS
        return 403, {"error": "wrong pairing code"}

    ROUTES = {
        ("GET", "/api/status"): status, ("GET", "/api/curriculum"): curriculum,
        ("GET", "/api/exercise"): exercise, ("GET", "/api/progress"): progress,
        ("POST", "/api/check"): check, ("POST", "/api/chat"): chat, ("POST", "/api/settings"): settings,
        ("POST", "/api/ollama/pull"): ollama_pull, ("POST", "/api/voice/setup"): voice_setup,
        ("POST", "/api/pair"): pair,
    }


LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "[::1]"}


def host_is_local(host_header: str) -> bool:
    """True if the Host header names this computer, on any port (Docker may remap it)."""
    host = (host_header or "").strip().lower()
    name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
    return name in LOCAL_HOSTNAMES


def make_handler(app: App):

    class Handler(BaseHTTPRequestHandler):
        server_version = "SophiaLabs"

        def log_message(self, *args):  # quiet console; errors still reach stderr
            pass

        def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; media-src 'self' blob:; style-src 'self' 'unsafe-inline'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload) -> None:
            self._send(status, json.dumps(payload, default=str).encode("utf-8"), "application/json")

        def _host_ok(self) -> bool:
            return app.lan or host_is_local(self.headers.get("Host", ""))

        def _authorized(self, path: str) -> bool:
            if not app.lan or path == "/api/pair":
                return True
            return secrets.compare_digest(self.headers.get("X-Sophia-Token", ""), app.session_token)

        def _body(self) -> dict | None:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return None
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw or b"{}")
            except ValueError:
                return None
            return data if isinstance(data, dict) else None

        def _dispatch(self, method: str):
            if not self._host_ok():
                return self._json(403, {"error": "requests must be addressed to localhost"})
            url = urlparse(self.path)
            if url.path.startswith("/api/"):
                if not self._authorized(url.path):
                    return self._json(401, {"error": "pairing required"})
                if method == "POST" and url.path == "/api/tts":
                    return self._tts()
                handler = App.ROUTES.get((method, url.path))
                if handler is None:
                    return self._json(404, {"error": "no such endpoint"})
                body = self._body() if method == "POST" else {}
                if body is None:
                    return self._json(400, {"error": "body must be a JSON object under 1 MB"})
                try:
                    status, payload = handler(app, parse_qs(url.query), body)
                except (ValueError, TypeError) as exc:
                    status, payload = 400, {"error": str(exc)}
                return self._json(status, payload)
            if method != "GET":
                return self._json(405, {"error": "method not allowed"})
            return self._static(url.path)

        def _tts(self):
            body = self._body() or {}
            text = str(body.get("text", "")).strip()
            if not text:
                return self._json(400, {"error": "empty text"})
            try:
                wav = speech.synthesize(text, str(body.get("voice") or config.load()["voice"]))
            except RuntimeError as exc:
                return self._json(404, {"error": str(exc)})
            return self._send(200, wav, "audio/wav")

        def _static(self, path: str):
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (WEB / rel).resolve()
            if WEB not in target.parents or not target.is_file():
                return self._json(404, {"error": "not found"})
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix == ".webmanifest":
                ctype = "application/manifest+json"
            return self._send(200, target.read_bytes(), ctype, {"Cache-Control": "no-cache"})

        def do_GET(self):  # noqa: N802
            self._dispatch("GET")

        def do_POST(self):  # noqa: N802
            self._dispatch("POST")

    return Handler


def serve(host: str, port: int, app: App) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    settings = config.load()
    ap = argparse.ArgumentParser(prog="sophia_labs", description="Sophia-Labs local tutor")
    ap.add_argument("--port", type=int, default=settings["port"])
    ap.add_argument("--lan", action="store_true", help="allow phones and tablets on this network (pairing code)")
    ap.add_argument("--host", default=None, help="advanced: bind address (default 127.0.0.1, or 0.0.0.0 with --lan)")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    host = args.host or ("0.0.0.0" if args.lan else settings["host"])
    app = App(lan=args.lan, port=args.port)
    try:
        server = serve(host, args.port, app)
    except OSError as exc:
        print(f"Could not start on port {args.port}: {exc}\nIs Sophia-Labs already running? "
              f"Open http://localhost:{args.port} or start with --port 8766.", file=sys.stderr)
        return 1
    local_url = f"http://localhost:{args.port}"
    print(f"Sophia-Labs {__version__} is running at {local_url}")
    print(f"Progress is saved in {config.data_dir()}")
    if args.lan:
        ip = lan_address()
        print(f"Phones and tablets on this Wi-Fi: open http://{ip}:{args.port} and enter pairing code {app.pin}")
    print("Close this window (or press Ctrl+C) to stop.")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(local_url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0
