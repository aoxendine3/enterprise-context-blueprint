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
import hashlib
import json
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
