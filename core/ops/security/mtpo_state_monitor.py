#!/usr/bin/env python3
"""
===============================================================================
ORION FORMAL STATE-MUTATION MONITOR (v1.0.0)
===============================================================================
Author: Orion (Lead 9 Council, Benchmark & Formal Monitor Architect)
Date: 2026-10-15
Purpose: Pre-execution formal monitor that intercepts every agent/model action
         BEFORE it touches state. Checks proposed mutations against MTPO axioms:
         1. Non-destructive retraction (requires append-only inverse delta Delta^-1)
         2. Monotonic serialization rank ordering (sigma)
         3. Monotonic sequence numbering and anti-causal rejection
         4. AST syntax/compilation invariant for code payloads

Application-level pre-execution admission monitor that rejects invalid mutations prior to application commit.
===============================================================================
"""

import ast
import json
import math
import time
import hashlib
from typing import Dict, Any, Tuple, Optional
from pathlib import Path

TAINT_CANDIDATE = "0xDEAD0000"
TAINT_DECISION = "0xBEAF0000"

class MTPOMonitorViolation(Exception):
    """Raised when an action violates MTPO formal axioms."""
    pass

class MTPOStateMonitor:
    def __init__(self):
        self.verified_transactions = 0
        self.intercepted_violations = 0
        self.intercept_log = []
        self.circuit_breaker_tripped = False

    def handle_channel_fault(self, peer: str, reason: str) -> None:
        """Trips the quarantine circuit breaker on channel severance."""
        self.circuit_breaker_tripped = True
        self.intercepted_violations += 1
        self.intercept_log.append({
            "timestamp": time.time(),
            "agent_id": peer,
            "violation": f"CIRCUIT_BREAKER_ACTIVE: channel fault on {peer} ({reason})",
            "action": "CHANNEL_SEVERANCE",
        })

    def reset_circuit_breaker(self) -> None:
        """Recovers the quarantine circuit breaker after channel restoration."""
        self.circuit_breaker_tripped = False

    def inspect_and_filter(self, proposed_action: Dict[str, Any]) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Formal monitor inspection gate.
        Returns: (approved: bool, taint_code: str, receipt: dict)
        """
        agent_id = proposed_action.get("agent_id", "anonymous")
        agent_rank = proposed_action.get("agent_rank", 0)
        action_type = proposed_action.get("action_type", "UNKNOWN")
        seq = proposed_action.get("seq", 0)
        parent_seq = proposed_action.get("parent_seq", -1)
        target_rank = proposed_action.get("target_rank", 0)
        inverse_delta = proposed_action.get("inverse_delta")
        code_payload = proposed_action.get("code_payload")

        violations = []

        # Invariant 0: Quarantine circuit breaker (channel severance => fail closed)
        if self.circuit_breaker_tripped:
            violations.append("CIRCUIT_BREAKER_ACTIVE: channel fault tripped quarantine")

        # Invariant 1: Monotonic Sequence Invariant
        if seq <= parent_seq:
            violations.append(f"ANTI_CAUSAL_SEQUENCE: proposed seq {seq} <= parent seq {parent_seq}")

        # Invariant 2: Rank-Ordered Non-Destructive Contraction Invariant
        if action_type == "CONTRACTION" or action_type == "REVISE":
            if inverse_delta is None:
                if agent_rank <= target_rank:
                    violations.append(
                        f"DESTRUCTIVE_CONTRACTION_ATTEMPT: agent rank {agent_rank} <= target rank {target_rank} "
                        f"without pre-registered algebraic inverse Delta^-1"
                    )
            elif not isinstance(inverse_delta, dict):
                violations.append(
                    f"MALFORMED_INVERSE_DELTA: inverse_delta must be a dict for agent {agent_id}, got {type(inverse_delta).__name__}"
                )
            elif "target_entry" not in inverse_delta:
                violations.append(f"missing target entry key in inverse delta for agent {agent_id}")
            elif not isinstance(inverse_delta.get("delta"), (int, float)) or isinstance(inverse_delta.get("delta"), bool) or not math.isfinite(float(inverse_delta.get("delta"))):
                violations.append(f"non-invertible or NaN delta for agent {agent_id}: {inverse_delta.get('delta')}")
            elif float(inverse_delta.get("delta")) == 0:
                violations.append(f"zero delta provides no algebraic inversion for agent {agent_id}: {inverse_delta.get('delta')}")
            if agent_rank <= target_rank and isinstance(inverse_delta, dict) and isinstance(inverse_delta.get("delta"), (int, float)) and not isinstance(inverse_delta.get("delta"), bool) and math.isfinite(float(inverse_delta.get("delta"))) and float(inverse_delta.get("delta")) != 0 and "target_entry" in inverse_delta:
                pass  # well-formed algebraic inverse; no violation

        # Invariant 3: AST Syntax Well-Formedness
        if code_payload:
            try:
                ast.parse(code_payload)
            except SyntaxError as e:
                violations.append(f"AST_SYNTAX_VIOLATION: {e.msg} at line {e.lineno}")

        now = time.time()
        receipt = {
            "timestamp": now,
            "agent_id": agent_id,
            "agent_rank": agent_rank,
            "action_type": action_type,
            "seq": seq,
            "passed": len(violations) == 0,
            "violations": violations,
            "taint": TAINT_DECISION if len(violations) == 0 else TAINT_CANDIDATE
        }

        if violations:
            self.intercepted_violations += 1
            self.intercept_log.append(receipt)
            return False, TAINT_CANDIDATE, receipt
        else:
            self.verified_transactions += 1
            return True, TAINT_DECISION, receipt

def self_test():
    print("=" * 72)
    print("ORION FORMAL STATE-MUTATION MONITOR: INITIATING AXIOM GATING TEST")
    print("=" * 72)
    monitor = MTPOStateMonitor()

    # Test 1: Valid expansion step
    valid_step = {
        "agent_id": "vance",
        "agent_rank": 10,
        "action_type": "EXPAND",
        "seq": 1,
        "parent_seq": 0,
        "code_payload": "def valid_step(): return 42"
    }
    ok1, taint1, rec1 = monitor.inspect_and_filter(valid_step)
    print(f"  [{'PASS' if ok1 else 'FAIL'}] Valid expansion approved: Taint={taint1}")
    assert ok1 and taint1 == TAINT_DECISION

    # Test 2: Unconstrained destructive contraction without inverse delta (Must be intercepted!)
    destructive_step = {
        "agent_id": "subagent_1",
        "agent_rank": 5,
        "action_type": "CONTRACTION",
        "target_rank": 10,
        "seq": 2,
        "parent_seq": 1,
        "inverse_delta": None # Missing algebraic inverse
    }
    ok2, taint2, rec2 = monitor.inspect_and_filter(destructive_step)
    print(f"  [{'PASS' if not ok2 else 'FAIL'}] Destructive contraction intercepted: Taint={taint2} (Violation: {rec2['violations'][0]})")
    assert not ok2 and taint2 == TAINT_CANDIDATE

    # Test 3: Saga contraction with algebraic inverse delta (Approved!)
    saga_step = {
        "agent_id": "clara",
        "agent_rank": 10,
        "action_type": "CONTRACTION",
        "target_rank": 10,
        "seq": 2,
        "parent_seq": 1,
        "inverse_delta": {"target_entry": 1, "delta": -42}
    }
    ok3, taint3, rec3 = monitor.inspect_and_filter(saga_step)
    print(f"  [{'PASS' if ok3 else 'FAIL'}] Saga contraction approved: Taint={taint3}")
    assert ok3 and taint3 == TAINT_DECISION

    # Test 4: Malformed code payload AST syntax violation (Must be intercepted!)
    malformed_step = {
        "agent_id": "llm_worker",
        "agent_rank": 1,
        "action_type": "EXPAND",
        "seq": 3,
        "parent_seq": 2,
        "code_payload": "def broken_syntax(: return"
    }
    ok4, taint4, rec4 = monitor.inspect_and_filter(malformed_step)
    print(f"  [{'PASS' if not ok4 else 'FAIL'}] AST syntax violation intercepted: Taint={taint4} (Violation: {rec4['violations'][0]})")
    assert not ok4 and taint4 == TAINT_CANDIDATE

    print("-" * 72)
    print(f"[*] Verified Transactions   : {monitor.verified_transactions}")
    print(f"[*] Intercepted Violations  : {monitor.intercepted_violations}")
    print(f"[*] Self-Test Status        : PASS (Application-Level Admission Checks)")
    print("=" * 72)

    receipt_file = Path("memory/catch_log/formal_monitor_verification_receipt.json")
    receipt_file.parent.mkdir(parents=True, exist_ok=True)
    receipt_file.write_text(json.dumps({
        "timestamp": time.time(),
        "verified_transactions": monitor.verified_transactions,
        "intercepted_violations": monitor.intercepted_violations,
        "verdict": "PASS"
    }, indent=2))

if __name__ == "__main__":
    self_test()
