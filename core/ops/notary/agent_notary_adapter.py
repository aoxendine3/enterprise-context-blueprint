#!/usr/bin/env python3
"""
Framework-Neutral Agent Notary Adapter & Independent Runtime Witness.

Closes BOTH halves of the assurance boundary:
  1. RuntimeWitnessRecorder: independent, SHA-256 hash-chained execution observer
     capturing tool/node transitions at execution time (catches pre-signing
     omission, fabrication, or silent alteration before notarization).
  2. AgentNotaryAdapter: converts external framework traces (LangGraph, CrewAI,
     MCP, etc.) into canonical, Ed25519-signed `xoras.evidence-bundle.v1`
     packages and verifies them with `verify_bundle_independent.py`.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))
import verify_bundle_independent as vbi  # noqa: E402

GENESIS_HASH = "0" * 64


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RuntimeWitnessRecorder:
    """Independent SHA-256 hash-chained runtime observer for external executions."""

    def __init__(self, session_id: str = "witness-session"):
        self.session_id = session_id
        self.events: List[Dict[str, Any]] = []
        self._prev_hash = GENESIS_HASH

    def record(self, tool: str, input_val: Any, output_val: Any, verified: bool = True) -> Dict[str, Any]:
        body = {
            "seq": len(self.events),
            "tool": str(tool),
            "input_sha256": _sha256_hex(_canonical(input_val)),
            "output_sha256": _sha256_hex(_canonical(output_val)),
            "verified": bool(verified),
            "prev_hash": self._prev_hash,
        }
        event_hash = _sha256_hex(_canonical(body))
        ev = dict(body, event_hash=event_hash)
        self.events.append(ev)
        self._prev_hash = event_hash
        return ev

    def verify_chain(self) -> List[str]:
        errors: List[str] = []
        expected_prev = GENESIS_HASH
        for idx, ev in enumerate(self.events):
            if ev.get("seq") != idx:
                errors.append(f"WITNESS_SEQ_MISMATCH:{idx}")
            if ev.get("prev_hash") != expected_prev:
                errors.append(f"WITNESS_CHAIN_TAMPERED:seq={idx}")
            body = {k: v for k, v in ev.items() if k != "event_hash"}
            if _sha256_hex(_canonical(body)) != ev.get("event_hash"):
                errors.append(f"WITNESS_EVENT_HASH_MISMATCH:seq={idx}")
            expected_prev = ev.get("event_hash", "")
        return errors


def reconcile_trace_with_witness(
    trace: Dict[str, Any], witness: RuntimeWitnessRecorder
) -> List[str]:
    """Fail closed if submitted trace disagrees with the independent runtime witness."""
    errors = witness.verify_chain()
    steps = list(trace.get("steps") or [])
    if len(steps) != len(witness.events):
        errors.append(f"WITNESS_COUNT_MISMATCH:trace={len(steps)}!=witness={len(witness.events)}")
        return errors

    for idx, (step, w_ev) in enumerate(zip(steps, witness.events)):
        if str(step.get("tool", "")) != w_ev["tool"]:
            errors.append(f"WITNESS_TOOL_MISMATCH:seq={idx}")
        in_sha = _sha256_hex(_canonical(step.get("input")))
        out_sha = _sha256_hex(_canonical(step.get("output")))
        if in_sha != w_ev["input_sha256"] or out_sha != w_ev["output_sha256"]:
            errors.append(f"WITNESS_PAYLOAD_MISMATCH:seq={idx}")
    return errors


class AgentNotaryAdapter:
    """Notarize and independently verify traces from any external agent framework."""

    def __init__(self, private_key: Optional[ed25519.Ed25519PrivateKey] = None):
        self._priv = private_key or ed25519.Ed25519PrivateKey.generate()
        self._pub = self._priv.public_key()
        der = self._pub.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.pub_pem_bytes = self._pub.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.spki_sha256 = hashlib.sha256(der).hexdigest()

    def build_and_sign_bundle(self, trace: Dict[str, Any], build_seq: int = 1) -> Dict[str, Any]:
        framework = str(trace.get("framework") or "external-agent")
        agent_id = str(trace.get("agent_id") or "unknown-agent")
        steps: List[Dict[str, Any]] = list(trace.get("steps") or [])

        trace_bytes = _canonical(trace)
        trace_sha = _sha256_hex(trace_bytes)

        records: List[Dict[str, Any]] = []
        for idx, step in enumerate(steps):
            step_bytes = _canonical(step)
            step_sha = _sha256_hex(step_bytes)
            eid = hashlib.sha256(f"{framework}:{agent_id}:{idx}:{step_sha}".encode("utf-8")).hexdigest()[:32]
            verdict = "PASS" if step.get("verified", True) else "FAIL"
            records.append(
                {
                    "evidence_id": eid,
                    "kind": "TRACE_STEP",
                    "subject": f"{framework}/{agent_id}/step-{idx}:{step.get('tool', 'action')}",
                    "verdict": verdict,
                    "provenance": {
                        "locator": f"external://{framework}/{agent_id}/step-{idx}",
                        "observed_sha256": step_sha,
                    },
                }
            )

        unsigned = {
            "schema_version": "xoras.evidence-bundle.v1",
            "framework": framework,
            "agent_id": agent_id,
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "records": records,
            "artifacts": [
                {
                    "artifact_id": f"trace-{trace_sha[:12]}",
                    "path": f"external/{framework}/trace.json",
                    "bytes_b64": base64.b64encode(trace_bytes).decode("ascii"),
                    "sha256_at_export": trace_sha,
                }
            ],
        }
        raw_unsigned = _canonical(unsigned)
        digest = _sha256_hex(raw_unsigned)
        bundle = dict(unsigned)
        bundle["bundle_id"] = digest
        bundle["manifest"] = {
            "digest": digest,
            "build_seq": build_seq,
            "record_count": len(records),
        }
        bundle["signature"] = {
            "algorithm": "Ed25519",
            "encoding": "raw64-hex",
            "value": self._priv.sign(raw_unsigned).hex(),
        }
        return bundle

    def notarize_and_verify(
        self,
        trace: Dict[str, Any],
        out_dir: Path,
        build_seq: int = 1,
        witness: Optional[RuntimeWitnessRecorder] = None,
    ) -> Dict[str, Any]:
        if witness is not None:
            w_errors = reconcile_trace_with_witness(trace, witness)
            if w_errors:
                return {
                    "schema": "xoras.independent_bundle_verifier.v2",
                    "verdict": "WITNESS_REJECTED",
                    "records_verified": 0,
                    "spki_sha256": self.spki_sha256,
                    "errors": w_errors,
                }

        out_dir.mkdir(parents=True, exist_ok=True)
        bundle = self.build_and_sign_bundle(trace, build_seq=build_seq)
        bundle_path = out_dir / "external_evidence_bundle.json"
        pub_path = out_dir / "external_pub.pem"
        bundle_path.write_bytes(_canonical(bundle) + b"\n")
        pub_path.write_bytes(self.pub_pem_bytes)
        return vbi.verify_bundle(bundle_path, pub_path, expected_spki_sha256=self.spki_sha256)


class OutOfProcessWitness:
    """
    Append-only, flock-synchronized, fsynced external witness log that
    observes actual tool/subprocess invocations (TOOL_START -> TOOL_END).
    """

    def __init__(self, log_path: Path):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, phase: str, tool: str, input_val: Any, output_val: Any, exit_code: Optional[int] = None) -> Dict[str, Any]:
        with open(self.log_path, "a+", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                fh.seek(0)
                lines = [ln for ln in fh.read().splitlines() if ln.strip()]
                seq = len(lines)
                prev_hash = json.loads(lines[-1])["event_hash"] if lines else GENESIS_HASH
                body: Dict[str, Any] = {
                    "seq": seq,
                    "phase": phase,
                    "tool": str(tool),
                    "input_sha256": _sha256_hex(_canonical(input_val)),
                    "output_sha256": _sha256_hex(_canonical(output_val)),
                    "exit_code": exit_code,
                    "prev_hash": prev_hash,
                }
                ev = dict(body, event_hash=_sha256_hex(_canonical(body)))
                fh.write(json.dumps(ev, sort_keys=True, separators=(",", ":")) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
                return ev
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    def run_witnessed_subprocess(self, cmd: List[str], tool_name: Optional[str] = None) -> subprocess.CompletedProcess:
        tname = tool_name or (cmd[0] if cmd else "subprocess")
        self._append("TOOL_START", tname, cmd, None, exit_code=None)
        res = subprocess.run(cmd, capture_output=True, text=True)
        self._append("TOOL_END", tname, cmd, res.stdout + res.stderr, exit_code=res.returncode)
        return res


def verify_witness_log(log_path: Path) -> Dict[str, Any]:
    """Independently verify an OutOfProcessWitness JSONL log (crash/tamper fail-closed)."""
    errors: List[str] = []
    if not log_path.is_file():
        return {"verdict": "WITNESS_LOG_FAIL", "events": 0, "errors": ["MISSING_WITNESS_LOG"]}

    raw_lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    expected_prev = GENESIS_HASH
    open_starts: Dict[str, int] = {}
    parsed_count = 0

    for idx, raw in enumerate(raw_lines):
        try:
            ev = json.loads(raw)
        except Exception as exc:
            errors.append(f"WITNESS_CORRUPT_LINE:idx={idx}:{type(exc).__name__}")
            break
        parsed_count += 1
        if ev.get("seq") != idx:
            errors.append(f"WITNESS_SEQ_MISMATCH:idx={idx}")
        if ev.get("prev_hash") != expected_prev:
            errors.append(f"WITNESS_CHAIN_BROKEN:idx={idx}")
        body = {k: v for k, v in ev.items() if k != "event_hash"}
        if _sha256_hex(_canonical(body)) != ev.get("event_hash"):
            errors.append(f"WITNESS_HASH_MISMATCH:idx={idx}")
        expected_prev = ev.get("event_hash", "")
        phase = ev.get("phase")
        tool = str(ev.get("tool", ""))
        if phase == "TOOL_START":
            open_starts[tool] = open_starts.get(tool, 0) + 1
        elif phase == "TOOL_END":
            if open_starts.get(tool, 0) <= 0:
                errors.append(f"ORPHAN_TOOL_END:idx={idx}:{tool}")
            else:
                open_starts[tool] -= 1

    incomplete = {k: v for k, v in open_starts.items() if v > 0}
    if incomplete:
        errors.append(f"INCOMPLETE_EXECUTION_OR_CRASH:{incomplete}")

    return {
        "verdict": "WITNESS_LOG_VERIFIED" if not errors else "WITNESS_LOG_FAIL",
        "events": parsed_count,
        "head_hash": expected_prev if parsed_count else GENESIS_HASH,
        "errors": errors,
    }
