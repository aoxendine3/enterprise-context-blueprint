#!/usr/bin/env python3
"""
Sophia Labs — Live Session Stenographer synced with DART (HexCell WAL + SQLite).
Records every action, decision, file change, and test result to:
  1. Hash-chained SESSION_LOG.jsonl + SESSION_TRANSCRIPT.md
  2. Standalone DART DB (workspaces/sophia-labs/receipts/dart_db/)
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.memory.dart_db import DartDb  # noqa: E402


class SessionScribe:
    def __init__(self, out_dir: Optional[Path] = None, enable_dart: bool = True):
        base = out_dir or (Path(__file__).resolve().parent / "receipts")
        base.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = base / "SESSION_LOG.jsonl"
        self.md_path = base / "SESSION_TRANSCRIPT.md"
        self.lock_path = base / ".scribe.lock"
        self._lock = threading.RLock()
        self.dart = DartDb(root=base / "dart_db") if enable_dart else None

    def record(
        self,
        actor: str,
        event: str,
        summary: str,
        refs: Optional[List[str]] = None,
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        with self._lock, self.lock_path.open("a+") as lk:
            fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
            try:
                return self._record_locked(actor, event, summary, refs, lattice)
            finally:
                fcntl.flock(lk.fileno(), fcntl.LOCK_UN)

    def _record_locked(
        self,
        actor: str,
        event: str,
        summary: str,
        refs: Optional[List[str]] = None,
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        prev_sha = "GENESIS"
        seq = 1
        if self.jsonl_path.exists():
            lines = [ln for ln in self.jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if lines:
                last = json.loads(lines[-1])
                prev_sha = last.get("sha256", "GENESIS")
                seq = int(last.get("seq", len(lines))) + 1

        entry: Dict[str, Any] = {
            "seq": seq,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "actor": actor,
            "event": event,
            "summary": summary,
            "refs": refs or [],
            "prev_sha256": prev_sha,
        }
        entry["sha256"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()

        if self.dart is not None:
            # Mask to 63 bits so values fit SQLite signed 64-bit INTEGER on cold spill.
            agent_id = int.from_bytes(hashlib.sha256(actor.encode("utf-8")).digest()[:8], "little") & 0x7FFFFFFFFFFFFFFF
            action_hash = int.from_bytes(bytes.fromhex(entry["sha256"][:16]), "little") & 0x7FFFFFFFFFFFFFFF
            compact = json.dumps({"seq": seq, "actor": actor, "event": event, "sha256": entry["sha256"][:16], "summary": summary[:260]}, separators=(",", ":")).encode("utf-8")[:488]
            dart_seq = self.dart.record(
                agent_id=agent_id,
                action_hash=action_hash,
                state_flags=1,
                payload_data=compact,
                lattice=lattice,
            )
            entry["dart_seq"] = dart_seq

        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

        if not self.md_path.exists():
            self.md_path.write_text("# Live Session Stenographer Transcript\n\n", encoding="utf-8")
        ref_str = ", ".join(f"`{r}`" for r in (refs or [])) or "none"
        dart_tag = f"; dart_seq: `{entry['dart_seq']}`" if "dart_seq" in entry else ""
        md_line = f"- **#{seq}** `{entry['timestamp_utc']}` | **{actor}** | `{event}` — {summary} (refs: {ref_str}; sha256: `{entry['sha256'][:12]}`{dart_tag})\n"
        with self.md_path.open("a", encoding="utf-8") as fh:
            fh.write(md_line)
        return entry

    def recall_dart(self, limit: int = 10, clearance: str = "INTERNAL") -> List[Dict[str, Any]]:
        if self.dart is None:
            return []
        return self.dart.recall_backlog(limit=limit, clearance=clearance)

    def verify_chain(self) -> Dict[str, Any]:
        if not self.jsonl_path.exists():
            return {"valid": True, "entries": 0, "dart_writes": self.dart.total_writes if self.dart else 0}
        try:
            raw_text = self.jsonl_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            return {"valid": False, "failed_at": 1, "reason": f"corrupt utf-8 encoding: {exc}"}
        lines = [ln for ln in raw_text.splitlines() if ln.strip()]
        expected_prev = "GENESIS"
        for idx, ln in enumerate(lines, start=1):
            try:
                obj = json.loads(ln)
            except json.JSONDecodeError as exc:
                return {"valid": False, "failed_at": idx, "reason": f"corrupt json: {exc}"}
            if not isinstance(obj, dict):
                return {"valid": False, "failed_at": idx, "reason": "entry is not a JSON object"}
            if obj.get("prev_sha256") != expected_prev:
                return {"valid": False, "failed_at": idx, "reason": "prev_sha256 mismatch"}
            claimed = obj.get("sha256")
            body = {k: v for k, v in obj.items() if k not in ("sha256", "dart_seq")}
            actual = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
            if claimed != actual:
                return {"valid": False, "failed_at": idx, "reason": "sha256 mismatch"}
            expected_prev = claimed
        return {
            "valid": True,
            "entries": len(lines),
            "head_sha256": expected_prev,
            "dart_writes": self.dart.total_writes if self.dart else 0,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Live Session Stenographer (DART-synced)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    log_p = sub.add_parser("log")
    log_p.add_argument("--actor", required=True)
    log_p.add_argument("--event", required=True)
    log_p.add_argument("--summary", required=True)
    log_p.add_argument("--ref", action="append", default=[])
    log_p.add_argument("--lattice", default="INTERNAL")
    sub.add_parser("verify")
    rec_p = sub.add_parser("recall")
    rec_p.add_argument("--limit", type=int, default=10)
    args = ap.parse_args()

    scribe = SessionScribe()
    if args.cmd == "log":
        print(json.dumps(scribe.record(args.actor, args.event, args.summary, args.ref, args.lattice)))
        return 0
    if args.cmd == "recall":
        print(json.dumps(scribe.recall_dart(limit=args.limit), indent=2, default=str))
        return 0
    res = scribe.verify_chain()
    print(json.dumps(res))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
