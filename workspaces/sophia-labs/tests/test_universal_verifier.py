#!/usr/bin/env python3
"""Before-and-after verification suite for UniversalVerificationGate."""

import tempfile
from pathlib import Path
import pytest

from universal_verifier import UniversalVerificationGate, VerificationSpec


def test_rejects_self_grading_witness():
    with tempfile.TemporaryDirectory() as tmp:
        gate = UniversalVerificationGate(Path(tmp))
        spec = VerificationSpec(
            task_id="self_grade_attempt",
            category="task",
            executor_id="maxx",
            witness_id="maxx",
            check_fn=lambda: True,
        )
        with pytest.raises(ValueError, match="no self-grading"):
            gate.execute_and_verify(spec)


def test_persistent_escalation_until_verified_before_and_after():
    with tempfile.TemporaryDirectory() as tmp:
        seen_alerts = []
        gate = UniversalVerificationGate(Path(tmp), notify_hook=seen_alerts.append)
        state = {"healthy": False, "repair_calls": 0}

        def check() -> bool:
            return state["healthy"]

        def remediate() -> None:
            state["repair_calls"] += 1
            if state["repair_calls"] >= 3:
                state["healthy"] = True

        for category in ("task", "order", "maintenance"):
            state["healthy"] = False
            state["repair_calls"] = 0
            seen_alerts.clear()

            report = gate.execute_and_verify(
                VerificationSpec(
                    task_id=f"verify_{category}",
                    category=category,
                    executor_id="daxx",
                    witness_id="clara",
                    check_fn=check,
                    remediate_fn=remediate,
                    max_attempts=5,
                    notify_interval_s=0.0,
                )
            )
            assert report.before_state["check_passed"] is False
            assert report.after_state["check_passed"] is True
            assert report.verified is True
            assert report.attempts == 3
            assert len(report.notifications_sent) == 3
            assert len(seen_alerts) == 3
            assert report.scribe_seq is not None

        chain = gate.scribe.verify_chain()
        assert chain["valid"] is True
        assert chain["entries"] == 3
