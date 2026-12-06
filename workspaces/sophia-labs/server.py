#!/usr/bin/env python3
"""
Sophia Labs (XORAS Systems) — Local Web UI & API Server.
Serves the Sophia Labs workbench on 127.0.0.1 without external web dependencies.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from curriculum import list_modules
from learner_memory import LearnerMemory
from sophia_sdk import SophiaAgent

UI_PATH = Path(__file__).resolve().parent / "ui" / "index.html"


def build_handler(agent: SophiaAgent, memory: LearnerMemory):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/" or self.path == "/index.html":
                html = UI_PATH.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if self.path == "/api/state":
                chairs = [
                    {"id": c.id, "seat": c.seat, "degree": c.degree}
                    for c in agent.registry.list_chairs()
                ]
                chain = agent.scribe.verify_chain()
                tail = ""
                if agent.scribe.md_path.exists():
                    lines = agent.scribe.md_path.read_text(encoding="utf-8").splitlines()
                    tail = "\n".join(lines[-20:])
                self._send_json(200, {
                    "chairs": chairs,
                    "modules": list_modules(),
                    "learner": memory.load(),
                    "scribe_chain": chain,
                    "transcript_tail": tail,
                })
                return
            self._send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json(400, {"error": f"invalid_json: {exc}"})
                return

            if self.path == "/api/verify":
                res = agent.verify_and_log(
                    code=body.get("code", ""),
                    tests=body.get("tests", ""),
                    z3_spec=body.get("z3_spec"),
                    actor=body.get("chair_id", "user"),
                )
                memory.record_attempt(
                    module_id=body.get("module_id", "custom"),
                    chair_id=body.get("chair_id", "01_formal_verification"),
                    badge=res["receipt"]["badge"],
                )
                self._send_json(200, res)
                return

            if self.path == "/api/coach":
                res = agent.coach(
                    prompt=body.get("prompt", ""),
                    code=body.get("code"),
                    tests=body.get("tests", ""),
                    z3_spec=body.get("z3_spec"),
                    chair_id=body.get("chair_id"),
                )
                self._send_json(200, res)
                return

            self._send_json(404, {"error": "not_found"})

    return Handler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    agent: Optional[SophiaAgent] = None,
    memory: Optional[LearnerMemory] = None,
) -> ThreadingHTTPServer:
    ag = agent or SophiaAgent()
    mem = memory or LearnerMemory()
    return ThreadingHTTPServer((host, port), build_handler(ag, mem))


if __name__ == "__main__":
    srv = create_server()
    print(f"Sophia Labs (XORAS Systems) listening on http://{srv.server_address[0]}:{srv.server_address[1]}")
    srv.serve_forever()
