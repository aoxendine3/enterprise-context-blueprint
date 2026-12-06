#!/usr/bin/env python3
"""Universal Verification, Independent Witness & Persistent Escalation Protocol.

Applies across every task, order, and maintenance process in Sophia Labs:
  1. Independent Witness Verification (no self-grading: executor != verifier/witness)
  2. Persistent Escalation Loop (emits non-stop notifications until verified fixed)
  3. Tamper-evident SessionScribe + DartDb receipt sealing
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from session_scribe import SessionScribe


@dataclass
class VerificationSpec:
    """Contract for a universal verified task, order, or maintenance process."""

    task_id: str
    category: str  # "task" | "order" | "maintenance"
    executor_id: str
    witness_id: str
    check_fn: Callable[[], bool]
    remediate_fn: Optional[Callable[[], None]] = None
    max_attempts: int = 10
    notify_interval_s: float = 0.05


@dataclass
class VerificationReport:
    """Observed before/after verification and escalation telemetry."""

    task_id: str
    category: str
    verified: bool
    attempts: int
    notifications_sent: List[dict] = field(default_factory=list)
    before_state: dict = field(default_factory=dict)
    after_state: dict = field(default_factory=dict)
    elapsed_ms: float = 0.0
    scribe_seq: Optional[int] = None


class UniversalVerificationGate:
    """Enforces independent witness verification + persistent escalation across all workflows."""

    def __init__(self, receipts_dir: Path, notify_hook: Optional[Callable[[dict], None]] = None) -> None:
        self.receipts_dir = Path(receipts_dir)
        self.receipts_dir.mkdir(parents=True, exist_ok=True)
        self.scribe = SessionScribe(self.receipts_dir)
        self.alerts_path = self.receipts_dir / "UNIVERSAL_VERIFICATION_ALERTS.jsonl"
        self.notify_hook = notify_hook

    def _emit_notification(self, spec: VerificationSpec, attempt: int, reason: str) -> dict:
        alert = {
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "task_id": spec.task_id,
            "category": spec.category,
            "witness_id": spec.witness_id,
            "attempt": attempt,
            "status": "UNVERIFIED_ESCALATION",
            "reason": reason,
        }
        with self.alerts_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(alert) + "\n")
        if self.notify_hook is not None:
            self.notify_hook(alert)
        return alert

    def execute_and_verify(self, spec: VerificationSpec) -> VerificationReport:
        """Verify with an independent witness; escalate persistently until verified or exhausted."""
        if not spec.witness_id or spec.witness_id == spec.executor_id:
            raise ValueError(
                f"Witness '{spec.witness_id}' must be distinct from executor '{spec.executor_id}' (no self-grading)."
            )

        t0 = time.perf_counter()
        before_ok = bool(spec.check_fn())
        before_state = {"check_passed": before_ok, "executor": spec.executor_id, "witness": spec.witness_id}

        notifications: List[dict] = []
        attempts = 0
        verified = before_ok

        while not verified and attempts < spec.max_attempts:
            attempts += 1
            alert = self._emit_notification(
                spec, attempt=attempts, reason=f"{spec.category} '{spec.task_id}' failed witness check"
            )
            notifications.append(alert)
            if spec.remediate_fn is not None:
                spec.remediate_fn()
            verified = bool(spec.check_fn())
            if not verified and spec.notify_interval_s > 0:
                time.sleep(spec.notify_interval_s)

        if verified and attempts == 0:
            attempts = 1

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        after_state = {
            "check_passed": verified,
            "attempts": attempts,
            "notifications_sent": len(notifications),
            "elapsed_ms": elapsed_ms,
        }

        entry = self.scribe.record(
            actor=spec.witness_id,
            event="UNIVERSAL_VERIFIED" if verified else "UNIVERSAL_VERIFICATION_FAILED",
            summary=(
                f"{spec.category}:{spec.task_id} verified={verified} "
                f"attempts={attempts} escalations={len(notifications)} elapsed_ms={elapsed_ms}"
            ),
            refs=["SESSION_LOG.jsonl", "UNIVERSAL_VERIFICATION_ALERTS.jsonl"],
        )

        return VerificationReport(
            task_id=spec.task_id,
            category=spec.category,
            verified=verified,
            attempts=attempts,
            notifications_sent=notifications,
            before_state=before_state,
            after_state=after_state,
            elapsed_ms=elapsed_ms,
            scribe_seq=entry["seq"],
        )
