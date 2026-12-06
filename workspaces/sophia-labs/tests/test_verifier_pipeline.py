#!/usr/bin/env python3
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from verifier_pipeline import SophiaVerificationPipeline


def test_verified_code_and_z3_unsat(tmp_path):
    pipe = SophiaVerificationPipeline(receipts_path=tmp_path / "receipts.jsonl")
    code = "def clamp_nonneg(x):\n    return x if x >= 0 else 0\n"
    tests = "assert clamp_nonneg(5) == 5\nassert clamp_nonneg(-3) == 0\n"
    spec = {"vars": ["x", "y"], "pre": ["x >= 0", "y == x + 1"], "post": ["y >= 1"]}
    res = pipe.verify_submission(code, tests, spec)
    assert res["badge"] == "FORMALLY_VERIFIED"
    assert res["sandbox_tests"]["passed"] is True
    assert res["z3_verification"]["status"] == "FORMALLY_VERIFIED"


def test_counterexample_caught_sat(tmp_path):
    pipe = SophiaVerificationPipeline(receipts_path=tmp_path / "receipts.jsonl")
    code = "def inc(x):\n    return x + 1\n"
    tests = "assert inc(1) == 2\n"
    spec = {"vars": ["x", "y"], "pre": ["x >= -5", "y == x + 1"], "post": ["y >= 0"]}
    res = pipe.verify_submission(code, tests, spec)
    assert res["badge"] == "FAILED"
    assert res["z3_verification"]["status"] == "COUNTEREXAMPLE_FOUND"
    assert res["z3_verification"]["counterexample"]["x"] < -1


def test_vacuous_precondition_rejected(tmp_path):
    pipe = SophiaVerificationPipeline(receipts_path=tmp_path / "receipts.jsonl")
    spec = {"vars": ["x"], "pre": ["x > 10", "x < 5"], "post": ["x == 999"]}
    res = pipe.verify_submission("x = 1", "", spec)
    assert res["badge"] == "FAILED"
    assert res["z3_verification"]["status"] == "VACUOUS_PRECONDITION"


def test_blocked_ast_fail_closed(tmp_path):
    pipe = SophiaVerificationPipeline(receipts_path=tmp_path / "receipts.jsonl")
    code = "import subprocess\nsubprocess.run(['echo', 'hi'])\n"
    res = pipe.verify_submission(code, "assert True", None)
    assert res["badge"] == "BLOCKED"
    assert res["sandbox_tests"]["status"] == "BLOCKED_BY_AST"


def test_uncheckable_never_fakes_verified(tmp_path):
    pipe = SophiaVerificationPipeline(receipts_path=tmp_path / "receipts.jsonl")
    res = pipe.verify_submission("def f(x):\n    return x\n", "assert f(2) == 2", None)
    assert res["badge"] == "TESTS_PASSED_UNPROVEN"
    assert res["z3_verification"]["status"] == "NOT_CHECKABLE"


def test_receipt_hash_chain(tmp_path):
    rpath = tmp_path / "receipts.jsonl"
    pipe = SophiaVerificationPipeline(receipts_path=rpath)
    r1 = pipe.verify_submission("a = 1", "assert a == 1")
    r2 = pipe.verify_submission("b = 2", "assert b == 2")
    assert r1["prev_sha256"] == "GENESIS"
    assert r2["prev_sha256"] == r1["sha256"]
    lines = [json.loads(ln) for ln in rpath.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2
    for entry in lines:
        expected = hashlib.sha256(json.dumps({k: v for k, v in entry.items() if k != "sha256"}, sort_keys=True).encode("utf-8")).hexdigest()
        assert entry["sha256"] == expected
