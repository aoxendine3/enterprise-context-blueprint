#!/usr/bin/env python3
"""
XORAS Ollama Fleet Cleaner & DART Anomaly Catcher.
Detects and remediates:
  1. CPU-resident oversized KV-cache loads (size_vram == 0 and context_length > max_ctx)
     by evicting them cleanly (keep_alive=0).
  2. Broken 0-byte stub model manifests in /api/tags (optional --prune-broken).
Every detected anomaly and remediation action is recorded into DartDb.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[3]
if not (ROOT / "core").exists():
    ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.memory.dart_db import DartDb  # noqa: E402

DEFAULT_ENDPOINTS = ["http://127.0.0.1:11434", "http://192.168.1.211:11434"]
RECEIPT_PATH = ROOT / "memory" / "catch_log" / "OLLAMA_CLEANER_RECEIPT.json"


def _http_json(url: str, method: str = "GET", payload: Optional[Dict[str, Any]] = None, timeout: float = 8.0) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8").strip()
        return json.loads(raw) if raw else {}


def _action_hash(label: str) -> int:
    return int.from_bytes(hashlib.sha256(label.encode("utf-8")).digest()[:8], "little")


def _record_dart(db: Optional[DartDb], event: str, detail: Dict[str, Any]) -> Optional[int]:
    if db is None:
        return None
    body = json.dumps({"event": event, **detail}, separators=(",", ":"))[:488].encode("utf-8")
    return db.record(agent_id=2, action_hash=_action_hash(event), state_flags=1, payload_data=body, lattice="PUBLIC")


def clean_endpoint(
    base_url: str,
    db: Optional[DartDb] = None,
    max_cpu_ctx: int = 4096,
    prune_broken: bool = False,
) -> Dict[str, Any]:
    base = base_url.rstrip("/")
    report: Dict[str, Any] = {
        "endpoint": base,
        "reachable": False,
        "evicted_bloated": [],
        "broken_zero_byte": [],
        "pruned_zero_byte": [],
        "dart_sequences": [],
        "errors": [],
    }
    try:
        ps = _http_json(f"{base}/api/ps", timeout=5.0)
        tags = _http_json(f"{base}/api/tags", timeout=5.0)
        report["reachable"] = True
    except Exception as exc:
        report["errors"].append(f"unreachable: {exc}")
        seq = _record_dart(db, "OLLAMA_NODE_UNREACHABLE", {"endpoint": base, "err": str(exc)[:120]})
        if seq is not None:
            report["dart_sequences"].append(seq)
        return report

    for m in ps.get("models", []):
        name = m.get("name") or m.get("model") or ""
        size_vram = int(m.get("size_vram", 0) or 0)
        ctx_len = int(m.get("context_length", 0) or 0)
        if name and size_vram == 0 and ctx_len > max_cpu_ctx:
            try:
                _http_json(f"{base}/api/generate", method="POST", payload={"model": name, "prompt": "", "keep_alive": 0}, timeout=15.0)
                report["evicted_bloated"].append({"model": name, "context_length": ctx_len})
                seq = _record_dart(db, "OLLAMA_KV_BLOAT_EVICTED", {"endpoint": base, "model": name, "ctx": ctx_len})
                if seq is not None:
                    report["dart_sequences"].append(seq)
            except Exception as exc:
                report["errors"].append(f"evict {name}: {exc}")

    for m in tags.get("models", []):
        name = m.get("name") or m.get("model") or ""
        size = int(m.get("size", 0) or 0)
        if name and size == 0:
            report["broken_zero_byte"].append(name)
            if prune_broken:
                try:
                    _http_json(f"{base}/api/delete", method="DELETE", payload={"name": name}, timeout=10.0)
                    report["pruned_zero_byte"].append(name)
                    seq = _record_dart(db, "OLLAMA_ZERO_BYTE_PRUNED", {"endpoint": base, "model": name})
                    if seq is not None:
                        report["dart_sequences"].append(seq)
                except Exception as exc:
                    report["errors"].append(f"delete {name}: {exc}")
            else:
                seq = _record_dart(db, "OLLAMA_ZERO_BYTE_DETECTED", {"endpoint": base, "model": name})
                if seq is not None:
                    report["dart_sequences"].append(seq)

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="XORAS Ollama Fleet Cleaner + DART Provenance Recorder")
    parser.add_argument("--endpoints", nargs="*", default=DEFAULT_ENDPOINTS)
    parser.add_argument("--max-cpu-ctx", type=int, default=4096)
    parser.add_argument("--prune-broken", action="store_true", help="Delete 0-byte broken manifests")
    args = parser.parse_args()

    db = DartDb()
    results = [clean_endpoint(ep, db=db, max_cpu_ctx=args.max_cpu_ctx, prune_broken=args.prune_broken) for ep in args.endpoints]
    summary = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "max_cpu_ctx": args.max_cpu_ctx,
        "prune_broken": args.prune_broken,
        "results": results,
    }
    RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
