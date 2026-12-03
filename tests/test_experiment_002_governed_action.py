#!/usr/bin/env python3
"""
EXPERIMENT 002 — GOVERNED AGENT ACTION, INTENTESROW, DART & AGENT NOTARY
Backed by persistent SQLite WAL (governed_exp002.db) so replay protection,
4-event lifecycle, and DART transition logs survive process restarts.
"""

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Optional

import pytest


class GovernedActionEngine:
    def __init__(self, state_path: Path, db_path: Optional[Path] = None) -> None:
        self.state_path = state_path
        self.db_path = db_path or (state_path.parent / "governed_exp002.db")
        if not self.state_path.exists():
            self.state_path.write_text(json.dumps({"value": "INITIAL", "seq": 0}), encoding="utf-8")
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS used_nonces (nonce TEXT PRIMARY KEY)")
            conn.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS dart_log (id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)")

    @property
    def events(self) -> list[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM events ORDER BY id ASC").fetchall()
            return [json.loads(r[0]) for r in rows]

    @property
    def dart_log(self) -> list[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM dart_log ORDER BY id ASC").fetchall()
            return [json.loads(r[0]) for r in rows]

    def _append_event(self, ev: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO events (payload) VALUES (?)", (json.dumps(ev),))

    @staticmethod
    def _params_hash(params: Dict[str, Any]) -> str:
        return hashlib.sha256(json.dumps(params, sort_keys=True).encode("utf-8")).hexdigest()

    def authorize(self, agent_id: str, params: Dict[str, Any], nonce: str, ttl_s: float = 30.0) -> Dict[str, Any]:
        token = {
            "agent_id": agent_id,
            "params_sha256": self._params_hash(params),
            "nonce": nonce,
            "expires_at": time.time() + ttl_s,
        }
        self._append_event({"event": "ACTION_AUTHORIZED", "nonce": nonce, "agent_id": agent_id})
        return token

    def execute(self, token: Optional[Dict[str, Any]], params: Dict[str, Any], simulate_crash: bool = False) -> Dict[str, Any]:
        if token is None:
            return {"ok": False, "code": "DENIED_NO_AUTH"}
        if time.time() > token["expires_at"]:
            return {"ok": False, "code": "DENIED_EXPIRED"}
        if self._params_hash(params) != token["params_sha256"]:
            return {"ok": False, "code": "DENIED_PARAM_TAMPER"}

        with self._connect() as conn:
            try:
                conn.execute("INSERT INTO used_nonces (nonce) VALUES (?)", (token["nonce"],))
            except sqlite3.IntegrityError:
                return {"ok": False, "code": "DENIED_REPLAY"}

        self._append_event({"event": "ACTION_ATTEMPTED", "nonce": token["nonce"]})
        pre_state = json.loads(self.state_path.read_text(encoding="utf-8"))
        if simulate_crash:
            return {"ok": False, "code": "RECOVERABLE_PARTIAL", "pre_state": pre_state}

        post_state = {"value": params["target_value"], "seq": pre_state["seq"] + 1}
        self.state_path.write_text(json.dumps(post_state), encoding="utf-8")
        self._append_event({"event": "ACTION_COMMITTED", "nonce": token["nonce"], "seq": post_state["seq"]})
        post_sha = hashlib.sha256(self.state_path.read_bytes()).hexdigest()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO dart_log (payload) VALUES (?)",
                (json.dumps({"pre_state": pre_state, "post_state": post_state, "post_sha256": post_sha}),),
            )
        return {"ok": True, "code": "COMMITTED", "post_state": post_state}

    def notary_verify(self, claimed_post_sha256: str) -> Dict[str, Any]:
        actual_sha = hashlib.sha256(self.state_path.read_bytes()).hexdigest()
        if actual_sha != claimed_post_sha256:
            return {"ok": False, "code": "NOTARY_REJECT", "actual_sha256": actual_sha}
        self._append_event({"event": "STATE_VERIFIED", "sha256": actual_sha})
        return {"ok": True, "code": "STATE_VERIFIED", "sha256": actual_sha}

    def recover_to_checkpoint(self, checkpoint_bytes: bytes) -> Dict[str, Any]:
        self.state_path.write_bytes(checkpoint_bytes)
        expected_sha = hashlib.sha256(checkpoint_bytes).hexdigest()
        ver = self.notary_verify(expected_sha)
        return {"ok": ver["ok"], "code": "RECOVERED_VERIFIED" if ver["ok"] else "RECOVERY_FAILED", "sha256": expected_sha}


def test_case_1_valid_auth_and_four_events(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "PROD_LOCKED"}
    tok = eng.authorize("maxx", params, nonce="n-1")
    res = eng.execute(tok, params)
    assert res["ok"] is True
    ver = eng.notary_verify(eng.dart_log[-1]["post_sha256"])
    assert ver["code"] == "STATE_VERIFIED"
    assert [e["event"] for e in eng.events] == [
        "ACTION_AUTHORIZED", "ACTION_ATTEMPTED", "ACTION_COMMITTED", "STATE_VERIFIED"
    ]


def test_case_2_missing_auth(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    assert eng.execute(None, {"target_value": "X"})["code"] == "DENIED_NO_AUTH"


def test_case_3_expired_auth(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "X"}
    tok = eng.authorize("maxx", params, nonce="n-exp", ttl_s=-1.0)
    assert eng.execute(tok, params)["code"] == "DENIED_EXPIRED"


def test_case_4_replayed_auth(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "X"}
    tok = eng.authorize("maxx", params, nonce="n-rep")
    assert eng.execute(tok, params)["ok"] is True
    assert eng.execute(tok, params)["code"] == "DENIED_REPLAY"


def test_case_5_modified_params(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    tok = eng.authorize("maxx", {"target_value": "SAFE"}, nonce="n-mod")
    assert eng.execute(tok, {"target_value": "EVIL"})["code"] == "DENIED_PARAM_TAMPER"


def test_case_6_partial_crash_recoverable(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "PARTIAL"}
    tok = eng.authorize("maxx", params, nonce="n-crash")
    res = eng.execute(tok, params, simulate_crash=True)
    assert res["code"] == "RECOVERABLE_PARTIAL"
    assert json.loads((tmp_path / "state.json").read_text())["value"] == "INITIAL"


def test_case_7_dart_records_transition(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "V2"}
    tok = eng.authorize("maxx", params, nonce="n-dart")
    eng.execute(tok, params)
    assert eng.dart_log[0]["pre_state"]["value"] == "INITIAL"
    assert eng.dart_log[0]["post_state"]["value"] == "V2"


def test_case_8_notary_rejects_forged_evidence(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    assert eng.notary_verify("0" * 64)["code"] == "NOTARY_REJECT"


def test_case_9_bounded_recovery_verified(tmp_path: Path) -> None:
    eng = GovernedActionEngine(tmp_path / "state.json")
    ckpt = (tmp_path / "state.json").read_bytes()
    params = {"target_value": "MUTATED"}
    tok = eng.authorize("maxx", params, nonce="n-rec")
    eng.execute(tok, params)
    rec = eng.recover_to_checkpoint(ckpt)
    assert rec["code"] == "RECOVERED_VERIFIED"
    assert (tmp_path / "state.json").read_bytes() == ckpt


def test_case_10_restart_preserves_replay_and_dart_history(tmp_path: Path) -> None:
    eng1 = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "PERSISTED"}
    tok = eng1.authorize("maxx", params, nonce="n-persist")
    assert eng1.execute(tok, params)["ok"] is True

    # Simulate fresh process restart against the same state + SQLite WAL
    eng2 = GovernedActionEngine(tmp_path / "state.json")
    assert eng2.execute(tok, params)["code"] == "DENIED_REPLAY"
    assert len(eng2.dart_log) == 1
    assert eng2.dart_log[0]["post_state"]["value"] == "PERSISTED"


def test_case_11_concurrent_double_spend_race_single_winner(tmp_path: Path) -> None:
    import threading

    eng = GovernedActionEngine(tmp_path / "state.json")
    params = {"target_value": "RACE_WINNER"}
    tok = eng.authorize("maxx", params, nonce="n-race-16")

    barrier = threading.Barrier(16)
    results: list[dict] = []
    lock = threading.Lock()

    def worker() -> None:
        barrier.wait()
        res = eng.execute(tok, params)
        with lock:
            results.append(res)

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10.0)

    winners = [r for r in results if r.get("ok") is True]
    replays = [r for r in results if r.get("code") == "DENIED_REPLAY"]
    assert len(winners) == 1, f"Expected exactly 1 winner, got {len(winners)}: {results}"
    assert len(replays) == 15, f"Expected 15 replay denials, got {len(replays)}: {results}"
    assert len(eng.dart_log) == 1
