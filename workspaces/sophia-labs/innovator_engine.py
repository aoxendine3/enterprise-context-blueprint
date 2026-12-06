#!/usr/bin/env python3
"""
Sophia Labs Level 4 Innovator Engine — XORAS Systems.

Evaluates candidate hypotheses (Python function + Z3 formal spec `pre`, `post`)
through the fail-closed SophiaVerificationPipeline, records falsified vs verified
discoveries in SessionScribe (ACTOR="LEVEL4_INNOVATOR"), and returns structured
discovery receipts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Union

from session_scribe import SessionScribe
from verifier_pipeline import SophiaVerificationPipeline

ACTOR = "LEVEL4_INNOVATOR"


@dataclass(frozen=True)
class Hypothesis:
    """Candidate formal hypothesis pairing Python code with a Z3 Hoare specification."""

    name: str
    code: str
    z3_spec: Dict[str, Any]
    tests: str = ""
    description: str = ""


class InnovatorEngine:
    """Level 4 Innovator: falsifies or promotes candidate hypotheses via Z3 + AST/sandbox."""

    def __init__(
        self,
        verifier: Optional[SophiaVerificationPipeline] = None,
        scribe: Optional[SessionScribe] = None,
    ) -> None:
        self.verifier = verifier or SophiaVerificationPipeline()
        self.scribe = scribe or SessionScribe()

    def evaluate_hypothesis(
        self,
        hypothesis: Union[Hypothesis, str],
        code: Optional[str] = None,
        z3_spec: Optional[Dict[str, Any]] = None,
        tests: str = "",
        description: str = "",
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        """
        Run a candidate hypothesis through SophiaVerificationPipeline and persist
        a falsified or verified discovery record to SessionScribe.
        """
        if isinstance(hypothesis, Hypothesis):
            hyp = hypothesis
        else:
            if code is None or z3_spec is None:
                raise ValueError(
                    "code and z3_spec must be provided when hypothesis is passed by name"
                )
            hyp = Hypothesis(
                name=hypothesis,
                code=code,
                z3_spec=z3_spec,
                tests=tests,
                description=description,
            )

        receipt = self.verifier.verify_submission(
            code=hyp.code,
            tests=hyp.tests,
            z3_spec=hyp.z3_spec,
        )

        badge = receipt["badge"]
        z3_res = receipt["z3_verification"]
        counterexample = z3_res.get("counterexample")
        verified = badge == "FORMALLY_VERIFIED"
        status = "VERIFIED" if verified else "FALSIFIED"
        event = "DISCOVERY_VERIFIED" if verified else "HYPOTHESIS_FALSIFIED"

        summary_parts = [
            f"Hypothesis={hyp.name}",
            f"status={status}",
            f"badge={badge}",
            f"z3={z3_res.get('status')}",
        ]
        if counterexample is not None:
            summary_parts.append(f"counterexample={counterexample}")

        scribe_entry = self.scribe.record(
            actor=ACTOR,
            event=event,
            summary="; ".join(summary_parts),
            refs=[
                f"hypothesis:{hyp.name}",
                f"receipt:{receipt['sha256'][:12]}",
                f"code:{receipt['code_sha256'][:12]}",
            ],
            lattice=lattice,
        )

        return {
            "actor": ACTOR,
            "hypothesis": hyp.name,
            "description": hyp.description,
            "status": status,
            "promoted": verified,
            "badge": badge,
            "counterexample": counterexample,
            "verification_receipt": receipt,
            "scribe_entry": scribe_entry,
        }

    def discover_batch(
        self,
        hypotheses: Sequence[Union[Hypothesis, Dict[str, Any]]],
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        """Evaluate a sequence of candidate hypotheses and partition verified vs falsified."""
        receipts: List[Dict[str, Any]] = []
        verified: List[Dict[str, Any]] = []
        falsified: List[Dict[str, Any]] = []

        for item in hypotheses:
            if isinstance(item, Hypothesis):
                res = self.evaluate_hypothesis(item, lattice=lattice)
            else:
                res = self.evaluate_hypothesis(
                    hypothesis=item["name"],
                    code=item["code"],
                    z3_spec=item["z3_spec"],
                    tests=item.get("tests", ""),
                    description=item.get("description", ""),
                    lattice=lattice,
                )
            receipts.append(res)
            if res["promoted"]:
                verified.append(res)
            else:
                falsified.append(res)

        return {
            "actor": ACTOR,
            "total": len(receipts),
            "verified_count": len(verified),
            "falsified_count": len(falsified),
            "verified": verified,
            "falsified": falsified,
            "receipts": receipts,
        }


__all__ = ["ACTOR", "Hypothesis", "InnovatorEngine"]
