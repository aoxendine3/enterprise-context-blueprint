#!/usr/bin/env python3
import json
import sys
import threading
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from curriculum import get_module, list_modules
from learner_memory import LearnerMemory
from server import create_server
from session_scribe import SessionScribe
from sophia_sdk import FacultyRegistry, LocalModelClient, SophiaAgent
from verifier_pipeline import SophiaVerificationPipeline


class StubModelClient(LocalModelClient):
    def chat(self, messages, temperature=0.0, max_tokens=512):
        return {"ok": True, "text": "Socratic check: what invariant must hold before return?"}


def test_curriculum_has_6_cs2023_delta_modules():
    mods = list_modules()
    assert len(mods) == 6
    m = get_module("ver-01-hoare-clamp")
    assert m.chair_id == "01_formal_verification"


def test_learner_memory_persists_mastery(tmp_path):
    mem = LearnerMemory(path=tmp_path / "profile.json")
    mem.record_attempt("ver-01-hoare-clamp", "01_formal_verification", "FAILED")
    prof = mem.record_attempt("ver-01-hoare-clamp", "01_formal_verification", "FORMALLY_VERIFIED")
    assert "ver-01-hoare-clamp" in prof["mastered"]
    assert prof["friction_topics"]["ver-01-hoare-clamp"] == 1


def test_server_http_endpoints(tmp_path):
    agent = SophiaAgent(
        registry=FacultyRegistry(),
        verifier=SophiaVerificationPipeline(receipts_path=tmp_path / "verify.jsonl"),
        scribe=SessionScribe(out_dir=tmp_path / "scribe", enable_dart=True),
        model_client=StubModelClient(),
    )
    mem = LearnerMemory(path=tmp_path / "profile.json")
    srv = create_server(host="127.0.0.1", port=0, agent=agent, memory=mem)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/", timeout=5) as r:
            assert r.status == 200
            assert b"SOPHIA LABS" in r.read()

        with opener.open(f"http://127.0.0.1:{port}/api/state", timeout=5) as r:
            st = json.loads(r.read().decode("utf-8"))
            assert len(st["chairs"]) == 6
            assert len(st["modules"]) == 6

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/verify",
            data=json.dumps({
                "module_id": "ver-01-hoare-clamp",
                "chair_id": "01_formal_verification",
                "code": "def clamp_nonneg(x):\n    return x if x >= 0 else 0\n",
                "tests": "assert clamp_nonneg(-3) == 0\n",
                "z3_spec": {"vars": ["x", "y"], "pre": ["x >= 0", "y == x"], "post": ["y >= 0"]},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=5) as r:
            vres = json.loads(r.read().decode("utf-8"))
            assert vres["receipt"]["badge"] == "FORMALLY_VERIFIED"

        req2 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/coach",
            data=json.dumps({
                "chair_id": "01_formal_verification",
                "prompt": "Check this",
                "code": "def f(x):\n    return x\n",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req2, timeout=5) as r:
            cres = json.loads(r.read().decode("utf-8"))
            assert "Socratic check" in cres["model_response"]["text"]
    finally:
        srv.shutdown()
        srv.server_close()
