"""Tests for DART-backed Ollama Fleet Cleaner and LocalModelProvider context guard."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from core.memory.dart_db import DartDb
from core.ops.src.local_model_provider import LocalModelProvider
from ops.scripts.ollama_fleet_cleaner import clean_endpoint


class _MockOllamaState:
    def __init__(self) -> None:
        self.ps_models = [
            {"name": "qwen2.5:1.5b", "size_vram": 0, "context_length": 32768},
            {"name": "llama3.2:1b", "size_vram": 1_000_000_000, "context_length": 8192},
        ]
        self.tag_models = [
            {"name": "qwen2.5:1.5b", "size": 990_000_000},
            {"name": "qwen2-14b:latest", "size": 0},
        ]
        self.last_generate_payload = None


def _start_mock_ollama(state: _MockOllamaState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path == "/api/ps":
                body = json.dumps({"models": state.ps_models}).encode()
            elif self.path == "/api/tags":
                body = json.dumps({"models": state.tag_models}).encode()
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode())
            state.last_generate_payload = payload
            if payload.get("keep_alive") == 0 and payload.get("prompt") == "":
                state.ps_models = [m for m in state.ps_models if m["name"] != payload.get("model")]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"response": "OK"}).encode())

        def do_DELETE(self):
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode())
            state.tag_models = [m for m in state.tag_models if m["name"] != payload.get("name")]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


def test_ollama_cleaner_evicts_cpu_bloat_prunes_zero_byte_and_records_dart(tmp_path: Path):
    state = _MockOllamaState()
    srv = _start_mock_ollama(state)
    db = DartDb(root=tmp_path / "dart_db")
    try:
        rep = clean_endpoint(f"http://127.0.0.1:{srv.server_port}", db=db, max_cpu_ctx=4096, prune_broken=True)
        assert len(rep["evicted_bloated"]) == 1
        assert rep["evicted_bloated"][0]["model"] == "qwen2.5:1.5b"
        assert rep["pruned_zero_byte"] == ["qwen2-14b:latest"]
        assert len(rep["dart_sequences"]) == 2
        assert [m["name"] for m in state.ps_models] == ["llama3.2:1b"]
        assert [m["name"] for m in state.tag_models] == ["qwen2.5:1.5b"]

        recalled = db.recall_backlog(limit=10)
        events = [json.loads(c["payload"].decode("utf-8"))["event"] for c in recalled]
        assert "OLLAMA_KV_BLOAT_EVICTED" in events
        assert "OLLAMA_ZERO_BYTE_PRUNED" in events
    finally:
        srv.shutdown()


def test_local_model_provider_pins_num_ctx_2048():
    state = _MockOllamaState()
    srv = _start_mock_ollama(state)
    try:
        prov = LocalModelProvider(backend="ollama", model="qwen2.5:1.5b", base_url=f"http://127.0.0.1:{srv.server_port}")
        out = prov.query("ping")
        assert out == "OK"
        assert state.last_generate_payload["options"]["num_ctx"] == 2048
        assert state.last_generate_payload["keep_alive"] == "2m"
    finally:
        srv.shutdown()
