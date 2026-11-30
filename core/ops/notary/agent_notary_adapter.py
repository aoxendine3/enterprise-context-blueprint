#!/usr/bin/env python3
"""
Framework-Neutral Agent Notary Adapter.

Converts an execution trace from ANY agent framework (e.g. LangGraph, CrewAI,
AutoGen, raw MCP client, or XORAS) into a canonical, Ed25519-signed
`xoras.evidence-bundle.v1` package and verifies it independently with
`verify_bundle_independent.py`.

Proves that Agent Notary verifies external agent work without requiring
the external agent to run inside XORAS.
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


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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

    def notarize_and_verify(self, trace: Dict[str, Any], out_dir: Path, build_seq: int = 1) -> Dict[str, Any]:
        out_dir.mkdir(parents=True, exist_ok=True)
        bundle = self.build_and_sign_bundle(trace, build_seq=build_seq)
        bundle_path = out_dir / "external_evidence_bundle.json"
        pub_path = out_dir / "external_pub.pem"
        bundle_path.write_bytes(_canonical(bundle) + b"\n")
        pub_path.write_bytes(self.pub_pem_bytes)
        return vbi.verify_bundle(bundle_path, pub_path, expected_spki_sha256=self.spki_sha256)
