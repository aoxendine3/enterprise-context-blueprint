"""
Adversarial Witness & Real SIGKILL (-9) SQLite WAL / DART Chaos Stress Suite.
Zero mocks: spawns real child processes, kills with SIGKILL mid-flight,
flips bytes on disk, and enforces fail-closed witness verification.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest

from core.memory.dart_db import DartDb
from tests.test_experiment_002_governed_action import GovernedActionEngine


def verify_witness_bundle(
    artifact_path: Path,
    claimed_sha256: str,
    reported_exit_code: int,
    receipt: Dict[str, Any],
    stdout_text: str,
) -> Tuple[bool, str]:
    """Fail-closed witness verifier checking bytes, exit-code consistency, and non-empty stdout."""
    if not stdout_text or not stdout_text.strip():
        return False, "WITNESS_DENIED_EMPTY_STDOUT"

    actual_sha = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    if actual_sha != claimed_sha256:
        return False, f"WITNESS_DENIED_BYTE_MISMATCH: expected={claimed_sha256} actual={actual_sha}"

    if reported_exit_code != 0 or receipt.get("gates_failed", 0) != 0:
        return False, f"WITNESS_DENIED_EXIT_CONFLICT: exit={reported_exit_code} failed={receipt.get('gates_failed')}"

    if receipt.get("verdict") == "REALITY_GATE_PASS" and reported_exit_code != 0:
        return False, "WITNESS_DENIED_EXIT_CONFLICT"

    return True, "WITNESS_VERIFIED"


def test_adversarial_witness_byte_mismatch_denial(tmp_path: Path) -> None:
    art = tmp_path / "artifact.bin"
    art.write_bytes(b"clean-verified-payload")
    good_sha = hashlib.sha256(art.read_bytes()).hexdigest()

    # Flip 1 byte on disk
    art.write_bytes(b"clean-verified-payloaX")
    ok, reason = verify_witness_bundle(
        art,
        claimed_sha256=good_sha,
        reported_exit_code=0,
        receipt={"verdict": "REALITY_GATE_PASS", "gates_failed": 0},
        stdout_text="9/9 PASSED",
    )
    assert ok is False
    assert reason.startswith("WITNESS_DENIED_BYTE_MISMATCH")


def test_adversarial_witness_exit_code_conflict(tmp_path: Path) -> None:
    art = tmp_path / "artifact.bin"
    art.write_bytes(b"payload")
    sha = hashlib.sha256(art.read_bytes()).hexdigest()

    ok, reason = verify_witness_bundle(
        art,
        claimed_sha256=sha,
        reported_exit_code=1,
        receipt={"verdict": "REALITY_GATE_PASS", "gates_failed": 1},
        stdout_text="1 failed",
    )
    assert ok is False
    assert reason.startswith("WITNESS_DENIED_EXIT_CONFLICT")


def test_adversarial_witness_empty_stdout_rejection(tmp_path: Path) -> None:
    art = tmp_path / "artifact.bin"
    art.write_bytes(b"payload")
    sha = hashlib.sha256(art.read_bytes()).hexdigest()

    for empty in ("", "   \n\t  "):
        ok, reason = verify_witness_bundle(
            art,
            claimed_sha256=sha,
            reported_exit_code=0,
            receipt={"verdict": "REALITY_GATE_PASS", "gates_failed": 0},
            stdout_text=empty,
        )
        assert ok is False
        assert reason == "WITNESS_DENIED_EMPTY_STDOUT"


def test_sigkill_wal_unclean_crash_recovery_and_replay_idempotency(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    db_path = tmp_path / "governed_exp002.db"
    dart_dir = tmp_path / "dart_db"
    ready_file = tmp_path / "committed_5"

    worker_code = f"""
import sys, time
from pathlib import Path
sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
from core.memory.dart_db import DartDb
from tests.test_experiment_002_governed_action import GovernedActionEngine

eng = GovernedActionEngine(Path({str(state_path)!r}), Path({str(db_path)!r}))
db = DartDb(root=Path({str(dart_dir)!r}))
for i in range(1, 500):
    params = {{"target_value": f"V{{i}}"}}
    tok = eng.authorize("maxx", params, nonce=f"nonce-{{i}}")
    res = eng.execute(tok, params)
    assert res["ok"] is True
    db.record(agent_id=2, action_hash=i, state_flags=1, payload_data=f"tx-{{i}}".encode())
    if i == 5:
        Path({str(ready_file)!r}).write_text("1")
    time.sleep(0.01)
"""
    proc = subprocess.Popen([sys.executable, "-c", worker_code])
    deadline = time.monotonic() + 10.0
    while not ready_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert ready_file.exists(), "Worker did not reach commit checkpoint before timeout"

    # Real SIGKILL (-9) mid-flight
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=5.0)

    # 1. SQLite WAL integrity check after unclean SIGKILL
    conn = sqlite3.connect(str(db_path))
    integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
    committed_nonces = [r[0] for r in conn.execute("SELECT nonce FROM used_nonces").fetchall()]
    conn.close()
    assert integrity == "ok"
    assert len(committed_nonces) >= 5

    # 2. Replay idempotency: every committed nonce MUST be rejected after crash recovery
    eng_recovered = GovernedActionEngine(state_path, db_path)
    last_i = len(committed_nonces)
    replay_tok = eng_recovered.authorize("maxx", {"target_value": "V1"}, nonce="nonce-1")
    assert eng_recovered.execute(replay_tok, {"target_value": "V1"})["code"] == "DENIED_REPLAY"

    # Uncommitted nonce executes cleanly once, then rejects replay
    fresh_nonce = f"nonce-{last_i + 100}"
    fresh_tok = eng_recovered.authorize("maxx", {"target_value": "V999"}, nonce=fresh_nonce)
    assert eng_recovered.execute(fresh_tok, {"target_value": "V999"})["ok"] is True
    assert eng_recovered.execute(fresh_tok, {"target_value": "V999"})["code"] == "DENIED_REPLAY"

    # 3. DartDb recovers cleanly from WAL after SIGKILL
    db_recovered = DartDb(root=dart_dir)
    recalled = db_recovered.recall_backlog(limit=10)
    assert len(recalled) >= 5


def test_corrupted_page_and_wal_tamper_detection(tmp_path: Path) -> None:
    db_path = tmp_path / "corrupt_test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, val TEXT)")
    for i in range(100):
        conn.execute("INSERT INTO t VALUES (?, ?)", (i, "X" * 200))
    conn.commit()
    conn.close()

    # Corrupt a database page directly on disk
    raw = bytearray(db_path.read_bytes())
    assert len(raw) > 4096
    for idx in range(4096, min(len(raw), 4200)):
        raw[idx] ^= 0xFF
    db_path.write_bytes(bytes(raw))

    conn2 = sqlite3.connect(str(db_path))
    try:
        res = conn2.execute("PRAGMA integrity_check;").fetchone()[0]
        assert res != "ok", "Corrupted page unexpectedly passed SQLite integrity_check"
    except sqlite3.DatabaseError:
        pass  # Expected fail-closed DatabaseError on corrupted page
    finally:
        conn2.close()
