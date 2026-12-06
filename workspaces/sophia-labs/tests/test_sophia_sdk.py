"""
XORAS Systems — Sophia Labs SDK Unit & Integration Tests.
"""

from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

import pytest

WORKSPACE_DIR = Path(__file__).resolve().parents[1]
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

from session_scribe import SessionScribe  # noqa: E402
from sophia_sdk import (  # noqa: E402
    DEFAULT_OLLAMA_ENDPOINT,
    DEFAULT_OPENAI_ENDPOINT,
    FacultyRegistry,
    LocalModelClient,
    SophiaAgent,
)
from verifier_pipeline import SophiaVerificationPipeline  # noqa: E402


class _MockHTTPResponse:
    def __init__(self, payload: Dict[str, Any]):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_MockHTTPResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


def _make_agent(tmp_path: Path, model_client: LocalModelClient | None = None) -> SophiaAgent:
    receipts_dir = tmp_path / "receipts"
    verifier = SophiaVerificationPipeline(receipts_path=receipts_dir / "verification_receipts.jsonl")
    scribe = SessionScribe(out_dir=receipts_dir, enable_dart=True)
    return SophiaAgent(
        registry=FacultyRegistry(),
        verifier=verifier,
        scribe=scribe,
        model_client=model_client or LocalModelClient(),
    )


def test_faculty_registry_loads_six_chairs() -> None:
    registry = FacultyRegistry()
    chairs = registry.list_chairs()
    assert len(chairs) == 6

    expected_ids = [
        "01_formal_verification",
        "02_systems_and_security",
        "03_distributed_consensus",
        "04_ai_epistemology",
        "05_software_engineering_governance",
        "06_pedagogy_and_mentorship",
    ]
    assert registry.chair_ids() == expected_ids

    for chair in chairs:
        assert chair.seat
        assert chair.degree
        assert chair.level == "University Doctorate Faculty Chair"
        assert len(chair.soul_markdown) > 100
        assert chair.seat in chair.system_prompt()

    routed_z3 = registry.route("Prove this Z3 Hoare invariant is UNSAT")
    assert routed_z3.id == "01_formal_verification"

    routed_sec = registry.route("How does kernel sandbox containment block syscalls?")
    assert routed_sec.id == "02_systems_and_security"

    with pytest.raises(KeyError):
        registry.get("99_nonexistent")


def test_sophia_agent_verify_and_log_z3_pass_and_dart_persistence(tmp_path: Path) -> None:
    agent = _make_agent(tmp_path)
    code = "def inc(x):\n    return x + 1\n"
    tests = "assert inc(0) == 1\nassert inc(4) == 5\n"
    z3_spec = {"vars": ["x"], "pre": ["x >= 0"], "post": ["x + 1 > 0"]}

    res = agent.verify_and_log(code=code, tests=tests, z3_spec=z3_spec, actor="tester")
    receipt = res["receipt"]
    scribe_entry = res["scribe_entry"]

    assert receipt["badge"] == "FORMALLY_VERIFIED"
    assert receipt["ast_safety"]["passed"] is True
    assert receipt["sandbox_tests"]["passed"] is True
    assert receipt["z3_verification"]["status"] == "FORMALLY_VERIFIED"
    assert "sha256" in receipt

    assert scribe_entry["event"] == "VERIFY_FORMALLY_VERIFIED"
    assert isinstance(scribe_entry["dart_seq"], int)
    assert scribe_entry["dart_seq"] >= 0

    chain = agent.scribe.verify_chain()
    assert chain["valid"] is True
    assert chain["entries"] == 1
    assert chain["dart_writes"] >= 1

    recalled = agent.scribe.recall_dart(limit=5)
    assert len(recalled) >= 1


def test_sophia_agent_verify_and_log_z3_counterexample_fail(tmp_path: Path) -> None:
    agent = _make_agent(tmp_path)
    code = "def identity(x):\n    return x\n"
    tests = "assert identity(2) == 2\n"
    z3_spec = {"vars": ["x"], "pre": ["x >= 0"], "post": ["x > 5"]}

    res = agent.verify_and_log(code=code, tests=tests, z3_spec=z3_spec, actor="tester")
    receipt = res["receipt"]

    assert receipt["badge"] == "FAILED"
    assert receipt["z3_verification"]["status"] == "COUNTEREXAMPLE_FOUND"
    assert receipt["z3_verification"]["passed"] is False
    ce = receipt["z3_verification"]["counterexample"]
    assert ce is not None
    assert 0 <= ce["x"] <= 5

    chain = agent.scribe.verify_chain()
    assert chain["valid"] is True
    assert chain["entries"] == 1


def test_sophia_agent_verify_and_log_ast_block(tmp_path: Path) -> None:
    agent = _make_agent(tmp_path)
    code = "import os\nos.system('echo blocked')\n"

    res = agent.verify_and_log(code=code, tests="assert True", z3_spec=None, actor="tester")
    receipt = res["receipt"]

    assert receipt["badge"] == "BLOCKED"
    assert receipt["ast_safety"]["passed"] is False
    assert any("BLOCKED_IMPORT: os" in f for f in receipt["ast_safety"]["findings"])
    assert receipt["sandbox_tests"]["status"] == "BLOCKED_BY_AST"

    chain = agent.scribe.verify_chain()
    assert chain["valid"] is True
    assert chain["entries"] == 1


def test_local_model_client_openai_formatting_and_mock_transport() -> None:
    client = LocalModelClient(backend="openai", model="qwen4-test")
    assert client.endpoint == DEFAULT_OPENAI_ENDPOINT

    messages = [
        {"role": "system", "content": "Be formal."},
        {"role": "user", "content": "Check invariant."},
    ]
    req = client.build_request(messages, temperature=0.1, max_tokens=128)
    assert req.full_url == DEFAULT_OPENAI_ENDPOINT
    assert req.get_header("Content-type") == "application/json"

    sent_body = json.loads(req.data.decode("utf-8"))
    assert sent_body == {
        "model": "qwen4-test",
        "messages": messages,
        "temperature": 0.1,
        "stream": False,
        "max_tokens": 128,
    }

    mock_reply = {"choices": [{"message": {"role": "assistant", "content": "Trace the invariant."}}]}
    with patch("urllib.request.urlopen", return_value=_MockHTTPResponse(mock_reply)) as mock_open:
        result = client.chat(messages, temperature=0.1, max_tokens=128)

    assert mock_open.called
    assert result["ok"] is True
    assert result["content"] == "Trace the invariant."
    assert result["error"] is None


def test_local_model_client_ollama_formatting_and_offline_graceful_error() -> None:
    client = LocalModelClient(backend="ollama", model="qwen4:latest")
    assert client.endpoint == DEFAULT_OLLAMA_ENDPOINT

    messages = [{"role": "user", "content": "Explain Hoare logic."}]
    req = client.build_request(messages, temperature=0.3, max_tokens=256)
    assert req.full_url == DEFAULT_OLLAMA_ENDPOINT

    sent_body = json.loads(req.data.decode("utf-8"))
    assert sent_body == {
        "model": "qwen4:latest",
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": 256},
    }

    mock_reply = {"message": {"role": "assistant", "content": "Start with {P} C {Q}."}}
    with patch("urllib.request.urlopen", return_value=_MockHTTPResponse(mock_reply)):
        ok_res = client.chat(messages, temperature=0.3, max_tokens=256)
    assert ok_res["ok"] is True
    assert ok_res["content"] == "Start with {P} C {Q}."

    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("Connection refused")):
        err_res = client.chat(messages)
    assert err_res["ok"] is False
    assert err_res["content"] == ""
    assert "unreachable" in err_res["error"].lower()


def test_sophia_agent_coach_verifies_before_coaching_and_logs(tmp_path: Path) -> None:
    captured_requests: List[Dict[str, Any]] = []

    def _fake_urlopen(req: Any, timeout: float = 30.0) -> _MockHTTPResponse:
        captured_requests.append(json.loads(req.data.decode("utf-8")))
        return _MockHTTPResponse({"choices": [{"message": {"role": "assistant", "content": "What counterexample did Z3 find?"}}]})

    agent = _make_agent(tmp_path)
    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        out = agent.coach(
            prompt="Why did my invariant fail?",
            code="def f(x):\n    return x\n",
            tests="assert f(1) == 1\n",
            z3_spec={"vars": ["x"], "pre": ["x >= 0"], "post": ["x > 10"]},
            chair_id="01_formal_verification",
        )

    assert out["chair_id"] == "01_formal_verification"
    assert out["verification"]["receipt"]["badge"] == "FAILED"
    assert out["model_response"]["ok"] is True
    assert "What counterexample did Z3 find?" in out["model_response"]["content"]

    assert len(captured_requests) == 1
    user_msg = captured_requests[0]["messages"][1]["content"]
    assert "VERIFICATION_RECEIPT" in user_msg
    assert "COUNTEREXAMPLE_FOUND" in user_msg

    chain = agent.scribe.verify_chain()
    assert chain["valid"] is True
    assert chain["entries"] == 2
