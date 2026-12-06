#!/usr/bin/env python3
"""
Sophia Labs Level 5 Organization Coordinator — XORAS Systems.

Coordinates a multi-chair workflow across FacultyRegistry chairs, persists every
handoff in SessionScribe (ACTOR="LEVEL5_ORG"), and enforces formal verification
before permitting the final handoff.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from session_scribe import SessionScribe
from sophia_sdk import FacultyRegistry
from verifier_pipeline import SophiaVerificationPipeline

ACTOR = "LEVEL5_ORG"
DEFAULT_WORKFLOW_CHAIRS: tuple[str, ...] = (
    "01_formal_verification",
    "02_systems_and_security",
    "06_pedagogy_and_mentorship",
)


@dataclass(frozen=True)
class ChairHandoff:
    """Immutable record of a single chair-to-chair workflow handoff."""

    stage_index: int
    from_chair: str
    to_chair: str
    badge: str
    verified: bool
    receipt_sha256: str
    scribe_seq: int
    scribe_sha256: str


class OrgCoordinator:
    """Level 5 Organization: orchestrates multi-chair workflows with fail-closed verification."""

    def __init__(
        self,
        registry: Optional[FacultyRegistry] = None,
        verifier: Optional[SophiaVerificationPipeline] = None,
        scribe: Optional[SessionScribe] = None,
    ) -> None:
        self.registry = registry or FacultyRegistry()
        self.verifier = verifier or SophiaVerificationPipeline()
        self.scribe = scribe or SessionScribe()

    def run_workflow(
        self,
        task_name: str,
        code: str,
        z3_spec: Optional[Dict[str, Any]] = None,
        tests: str = "",
        chairs: Sequence[str] = DEFAULT_WORKFLOW_CHAIRS,
        require_formal_verification: bool = True,
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        """
        Execute a multi-chair workflow across FacultyRegistry chairs.

        Every handoff is recorded in SessionScribe under ACTOR="LEVEL5_ORG".
        Verification is enforced fail-closed before the final handoff completes.
        """
        chair_list = list(chairs)
        if not chair_list:
            raise ValueError("chairs sequence must not be empty")

        # Validate all chairs exist in FacultyRegistry before starting.
        resolved_chairs = [self.registry.get(cid) for cid in chair_list]
        scribe_entries: List[Dict[str, Any]] = []
        handoffs: List[ChairHandoff] = []

        start_entry = self.scribe.record(
            actor=ACTOR,
            event="ORG_WORKFLOW_START",
            summary=f"Task={task_name}; chairs={' -> '.join(chair_list)}",
            refs=[f"task:{task_name}"] + [f"chair:{cid}" for cid in chair_list],
            lattice=lattice,
        )
        scribe_entries.append(start_entry)

        receipt = self.verifier.verify_submission(
            code=code,
            tests=tests,
            z3_spec=z3_spec,
        )
        badge = receipt["badge"]
        is_verified = (
            badge == "FORMALLY_VERIFIED"
            if require_formal_verification
            else badge in ("FORMALLY_VERIFIED", "TESTS_PASSED_UNPROVEN")
        )
        receipt_ref = f"receipt:{receipt['sha256'][:12]}"

        # Execute chair-to-chair handoffs, enforcing verification before the final handoff.
        for idx in range(len(resolved_chairs) - 1):
            from_chair = resolved_chairs[idx]
            to_chair = resolved_chairs[idx + 1]
            is_final_handoff = idx == len(resolved_chairs) - 2

            if is_final_handoff and not is_verified:
                blocked_entry = self.scribe.record(
                    actor=ACTOR,
                    event="ORG_HANDOFF_BLOCKED",
                    summary=(
                        f"Task={task_name}; blocked final handoff "
                        f"{from_chair.id} -> {to_chair.id}; badge={badge}"
                    ),
                    refs=[
                        f"task:{task_name}",
                        f"from:{from_chair.id}",
                        f"to:{to_chair.id}",
                        receipt_ref,
                    ],
                    lattice=lattice,
                )
                scribe_entries.append(blocked_entry)
                return {
                    "actor": ACTOR,
                    "task_name": task_name,
                    "status": "BLOCKED",
                    "completed": False,
                    "chairs": chair_list,
                    "final_chair": None,
                    "blocked_at_chair": to_chair.id,
                    "badge": badge,
                    "handoffs": handoffs,
                    "verification_receipt": receipt,
                    "scribe_entries": scribe_entries,
                }

            handoff_entry = self.scribe.record(
                actor=ACTOR,
                event="ORG_HANDOFF",
                summary=(
                    f"Task={task_name}; handoff {from_chair.id} -> {to_chair.id}; "
                    f"badge={badge}"
                ),
                refs=[
                    f"task:{task_name}",
                    f"from:{from_chair.id}",
                    f"to:{to_chair.id}",
                    receipt_ref,
                ],
                lattice=lattice,
            )
            scribe_entries.append(handoff_entry)
            handoffs.append(
                ChairHandoff(
                    stage_index=idx + 1,
                    from_chair=from_chair.id,
                    to_chair=to_chair.id,
                    badge=badge,
                    verified=is_verified,
                    receipt_sha256=receipt["sha256"],
                    scribe_seq=handoff_entry["seq"],
                    scribe_sha256=handoff_entry["sha256"],
                )
            )

        # Also enforce verification if single-chair workflow was requested.
        if not is_verified:
            blocked_entry = self.scribe.record(
                actor=ACTOR,
                event="ORG_HANDOFF_BLOCKED",
                summary=(
                    f"Task={task_name}; blocked completion at {resolved_chairs[-1].id}; "
                    f"badge={badge}"
                ),
                refs=[
                    f"task:{task_name}",
                    f"chair:{resolved_chairs[-1].id}",
                    receipt_ref,
                ],
                lattice=lattice,
            )
            scribe_entries.append(blocked_entry)
            return {
                "actor": ACTOR,
                "task_name": task_name,
                "status": "BLOCKED",
                "completed": False,
                "chairs": chair_list,
                "final_chair": None,
                "blocked_at_chair": resolved_chairs[-1].id,
                "badge": badge,
                "handoffs": handoffs,
                "verification_receipt": receipt,
                "scribe_entries": scribe_entries,
            }

        final_chair = resolved_chairs[-1]
        complete_entry = self.scribe.record(
            actor=ACTOR,
            event="ORG_WORKFLOW_COMPLETE",
            summary=(
                f"Task={task_name}; completed at {final_chair.id}; "
                f"handoffs={len(handoffs)}; badge={badge}"
            ),
            refs=[
                f"task:{task_name}",
                f"final_chair:{final_chair.id}",
                receipt_ref,
            ],
            lattice=lattice,
        )
        scribe_entries.append(complete_entry)

        return {
            "actor": ACTOR,
            "task_name": task_name,
            "status": "COMPLETED",
            "completed": True,
            "chairs": chair_list,
            "final_chair": final_chair.id,
            "blocked_at_chair": None,
            "badge": badge,
            "handoffs": handoffs,
            "verification_receipt": receipt,
            "scribe_entries": scribe_entries,
        }


__all__ = ["ACTOR", "ChairHandoff", "DEFAULT_WORKFLOW_CHAIRS", "OrgCoordinator"]
