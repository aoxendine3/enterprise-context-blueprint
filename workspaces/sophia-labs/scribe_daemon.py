#!/usr/bin/env python3
"""Independent continuous background scribe & verification daemon for Sophia Labs.

Runs in its own OS process (no dependency on external chat/cloud runtimes),
periodically verifying:
  1. SessionScribe + DartDb hash-chain integrity
  2. All 6 Faculty Chair CitizenCapsules (SOUL.md + AGENTS.md + HEARTBEAT.json sync)
  3. Native direct-to-silicon libxoras_silicon.dylib availability
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from session_scribe import SessionScribe
from silicon_bridge import AlignedBuffer
from sophia_sdk import FacultyRegistry
from universal_verifier import UniversalVerificationGate, VerificationSpec

_RUNNING = True


def _handle_sig(_signum: int, _frame: object) -> None:
    global _RUNNING
    _RUNNING = False


def run_once(scribe: SessionScribe, registry: FacultyRegistry) -> dict:
    """Execute one full mechanical verification cycle and log to SessionScribe."""
    chain = scribe.verify_chain()
    capsules_ok = True
    failed_chairs: list[str] = []
    for chair in registry.list_chairs():
        cap = registry.get_capsule(chair.id)
        if not cap.verify_soul_heartbeat_sync():
            capsules_ok = False
            failed_chairs.append(chair.id)

    with AlignedBuffer(128) as buf:
        silicon_ok = buf.is_cache_aligned()

    all_ok = bool(chain.get("valid")) and capsules_ok and silicon_ok
    summary = (
        f"Daemon sweep: chain_valid={chain.get('valid')} (entries={chain.get('entries')}), "
        f"capsules_6_6={capsules_ok}, silicon_aligned={silicon_ok}"
    )
    if failed_chairs:
        summary += f", failed_chairs={failed_chairs}"

    entry = scribe.record(
        actor="CONTINUOUS_SCRIBE_DAEMON",
        event="DAEMON_HEARTBEAT" if all_ok else "DAEMON_ALERT",
        summary=summary,
        refs=["SESSION_LOG.jsonl", "faculty"],
    )
    gate = UniversalVerificationGate(scribe.lock_path.parent)
    witness_report = gate.execute_and_verify(
        VerificationSpec(
            task_id=f"daemon_sweep_{entry['seq']}",
            category="maintenance",
            executor_id="CONTINUOUS_SCRIBE_DAEMON",
            witness_id="WITNESS_VERIFIER_DAEMON",
            check_fn=lambda: all_ok,
            max_attempts=3,
            notify_interval_s=0.0,
        )
    )
    return {
        "ok": all_ok,
        "chain": chain,
        "capsules_ok": capsules_ok,
        "silicon_ok": silicon_ok,
        "seq": entry["seq"],
        "witness_verified": witness_report.verified,
        "witness_seq": witness_report.scribe_seq,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sophia Labs independent continuous verification daemon.")
    parser.add_argument("--interval", type=float, default=30.0, help="Seconds between verification sweeps.")
    parser.add_argument("--once", action="store_true", help="Run a single sweep and exit.")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    scribe = SessionScribe(ROOT / "receipts")
    registry = FacultyRegistry(ROOT / "faculty")
    registry.hydrate_all()

    if args.once:
        res = run_once(scribe, registry)
        print(json.dumps(res), flush=True)
        return 0 if res["ok"] else 1

    while _RUNNING:
        res = run_once(scribe, registry)
        print(json.dumps(res), flush=True)
        for _ in range(max(1, int(args.interval))):
            if not _RUNNING:
                break
            time.sleep(1.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
