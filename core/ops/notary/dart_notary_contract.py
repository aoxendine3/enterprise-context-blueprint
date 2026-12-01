#!/usr/bin/env python3
"""
Typed DART <-> Agent Notary Handoff Contract (xoras.dart_notary_handoff.v1).

Architectural Contract:
  - DART (Data Accounts Reverse/Recall Tracking) preserves & retrieves
    historical state (State Provenance, Event History, Retrospective Recall,
    Checkpoint Recovery within a defined scope).
  - Agent Notary independently verifies execution evidence & observed side
    effects.
  - Neither subsystem can silently certify the other's responsibilities.

Three Non-Cumulative State Assurance Levels:
  Level 1: L1_RECORDED_HISTORICAL_STATE  (DART-owned)
  Level 2: L2_VERIFIED_HISTORICAL_STATE  (Agent Notary-owned)
  Level 3: L3_SUCCESSFULLY_RESTORED_STATE (DART bounded restore + Notary verified)
Reaching one level never automatically establishes the next.
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import agent_notary_adapter as ana  # noqa: E402
import verify_bundle_independent as vbi  # noqa: E402

STATE_ASSURANCE_LEVELS = {
    "L1": "L1_RECORDED_HISTORICAL_STATE",
    "L2": "L2_VERIFIED_HISTORICAL_STATE",
    "L3": "L3_SUCCESSFULLY_RESTORED_STATE",
}

VALID_RECORDED_STATUS = {"RECORDED", "FAILED", "UNKNOWN"}
VALID_RESTORATION_OUTCOMES = {
    "NOT_ATTEMPTED",
    "RESTORED_IN_SCOPE",
    "FAILED",
    "OUT_OF_SCOPE",
    "UNKNOWN",
}
VALID_WITNESS_VERDICTS = {"WITNESS_LOG_VERIFIED", "WITNESS_LOG_FAIL", "UNKNOWN"}
VALID_NOTARY_VERDICTS = {"VERIFIED", "FAILED", "UNKNOWN"}

FIELD_OWNERSHIP: Dict[str, str] = {
    # DART-owned fields
    "transition_id": "DART",
    "checkpoint_id": "DART",
    "sequence_number": "DART",
    "epoch_index": "DART",
    "dart_merkle_root": "DART",
    "wal_sha256": "DART",
    "state_sha256": "DART",
    "recorded_status": "DART",
    "recovery_scope": "DART",
    "restoration_outcome": "DART",
    # Agent Notary-owned fields
    "witness_log_sha256": "AGENT_NOTARY",
    "witness_verdict": "AGENT_NOTARY",
    "bundle_id": "AGENT_NOTARY",
    "bundle_sha256": "AGENT_NOTARY",
    "signature_spki_sha256": "AGENT_NOTARY",
    "notary_verdict": "AGENT_NOTARY",
    "observed_assurance_levels": "AGENT_NOTARY",
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


@dataclass(frozen=True)
class DartRecordClaim:
    """DART-owned portion of the handoff envelope (Level 1 + bounded recovery scope)."""

    transition_id: str
    checkpoint_id: Optional[str]
    sequence_number: int
    epoch_index: int
    dart_merkle_root: str
    wal_sha256: str
    state_sha256: str
    recorded_status: str = "RECORDED"
    recovery_scope: str = "none"
    restoration_outcome: str = "NOT_ATTEMPTED"

    def validate_schema(self) -> List[str]:
        errs: List[str] = []
        if not self.transition_id:
            errs.append("DART_MISSING_TRANSITION_ID")
        if self.sequence_number < 0:
            errs.append("DART_NEGATIVE_SEQUENCE_NUMBER")
        if self.epoch_index < 0:
            errs.append("DART_NEGATIVE_EPOCH_INDEX")
        if self.recorded_status not in VALID_RECORDED_STATUS:
            errs.append(f"DART_INVALID_RECORDED_STATUS:{self.recorded_status}")
        if self.restoration_outcome not in VALID_RESTORATION_OUTCOMES:
            errs.append(f"DART_INVALID_RESTORATION_OUTCOME:{self.restoration_outcome}")
        if self.restoration_outcome == "RESTORED_IN_SCOPE" and (not self.recovery_scope or self.recovery_scope == "none"):
            errs.append("DART_RESTORE_WITHOUT_DEFINED_SCOPE")
        return errs

    @classmethod
    def from_dart_db(
        cls,
        db: Any,
        transition_id: str,
        checkpoint_meta: Optional[Any] = None,
        recovery_scope: str = "dart_db_durable_files_only",
        restoration_outcome: str = "NOT_ATTEMPTED",
    ) -> "DartRecordClaim":
        st = db.status()
        root = Path(st["root"])
        wal_path = root / "wal.jsonl"
        state_path = root / "state.json"
        wal_sha = checkpoint_meta.wal_sha256 if checkpoint_meta else (_sha256_file(wal_path) if wal_path.is_file() else "0" * 64)
        state_sha = checkpoint_meta.state_sha256 if checkpoint_meta else (_sha256_file(state_path) if state_path.is_file() else "0" * 64)
        return cls(
            transition_id=transition_id,
            checkpoint_id=checkpoint_meta.checkpoint_id if checkpoint_meta else None,
            sequence_number=int(checkpoint_meta.write_ptr if checkpoint_meta else st["write_ptr"]),
            epoch_index=int(st["epoch_index"]),
            dart_merkle_root=str(checkpoint_meta.merkle_root if checkpoint_meta else st["merkle_root"]),
            wal_sha256=wal_sha,
            state_sha256=state_sha,
            recorded_status="RECORDED",
            recovery_scope=recovery_scope,
            restoration_outcome=restoration_outcome,
        )


@dataclass(frozen=True)
class NotaryVerificationAttestation:
    """Agent Notary-owned portion of the handoff envelope (Level 2 independent verification)."""

    witness_log_sha256: Optional[str] = None
    witness_verdict: str = "UNKNOWN"
    bundle_id: Optional[str] = None
    bundle_sha256: Optional[str] = None
    signature_spki_sha256: Optional[str] = None
    notary_verdict: str = "UNKNOWN"
    observed_assurance_levels: List[str] = field(default_factory=list)

    def validate_schema(self) -> List[str]:
        errs: List[str] = []
        if self.witness_verdict not in VALID_WITNESS_VERDICTS:
            errs.append(f"NOTARY_INVALID_WITNESS_VERDICT:{self.witness_verdict}")
        if self.notary_verdict not in VALID_NOTARY_VERDICTS:
            errs.append(f"NOTARY_INVALID_NOTARY_VERDICT:{self.notary_verdict}")
        return errs

    @classmethod
    def verify_and_attest(
        cls,
        witness_log_path: Optional[Path] = None,
        bundle_path: Optional[Path] = None,
        pub_pem_path: Optional[Path] = None,
        expected_spki_sha256: Optional[str] = None,
        archive_dir: Optional[Path] = None,
        min_epoch_seq: Optional[int] = None,
    ) -> "NotaryVerificationAttestation":
        witness_sha: Optional[str] = None
        witness_verdict = "UNKNOWN"
        levels: List[str] = []
        witness_ok = False

        if witness_log_path is not None:
            if witness_log_path.is_file():
                witness_sha = _sha256_file(witness_log_path)
                w_rep = ana.verify_witness_log(
                    witness_log_path,
                    archive_dir=archive_dir,
                    expected_anchor_spki_sha256=expected_spki_sha256,
                    min_epoch_seq=min_epoch_seq,
                )
                witness_verdict = w_rep["verdict"]
                levels = list(w_rep.get("assurance_levels", []))
                witness_ok = witness_verdict == "WITNESS_LOG_VERIFIED"
            else:
                witness_verdict = "WITNESS_LOG_FAIL"

        bundle_id: Optional[str] = None
        bundle_sha: Optional[str] = None
        spki_sha: Optional[str] = None
        bundle_ok = False

        if bundle_path is not None and pub_pem_path is not None:
            if bundle_path.is_file() and pub_pem_path.is_file():
                bundle_sha = _sha256_file(bundle_path)
                b_rep = vbi.verify_bundle(bundle_path, pub_pem_path, expected_spki_sha256=expected_spki_sha256)
                bundle_id = b_rep.get("bundle_id")
                spki_sha = b_rep.get("spki_sha256")
                bundle_ok = b_rep.get("verdict") == "INDEPENDENT_BUNDLE_VERIFIED"
            else:
                bundle_ok = False

        # Fail-closed notary verdict
        if witness_log_path is None and bundle_path is None:
            notary_verdict = "UNKNOWN"
        elif (witness_log_path is not None and not witness_ok) or (bundle_path is not None and not bundle_ok):
            notary_verdict = "FAILED"
        elif witness_ok or bundle_ok:
            notary_verdict = "VERIFIED"
        else:
            notary_verdict = "UNKNOWN"

        return cls(
            witness_log_sha256=witness_sha,
            witness_verdict=witness_verdict,
            bundle_id=bundle_id,
            bundle_sha256=bundle_sha,
            signature_spki_sha256=spki_sha,
            notary_verdict=notary_verdict,
            observed_assurance_levels=levels,
        )


@dataclass(frozen=True)
class DartNotaryHandoffEnvelope:
    schema: str
    dart_claim: DartRecordClaim
    notary_attestation: NotaryVerificationAttestation
    field_ownership: Dict[str, str] = field(default_factory=lambda: dict(FIELD_OWNERSHIP))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "dart_claim": asdict(self.dart_claim),
            "notary_attestation": asdict(self.notary_attestation),
            "field_ownership": self.field_ownership,
        }


def evaluate_handoff(
    envelope: DartNotaryHandoffEnvelope,
    dart_db: Optional[Any] = None,
    witness_log_path: Optional[Path] = None,
    bundle_path: Optional[Path] = None,
    pub_pem_path: Optional[Path] = None,
    expected_spki_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Independently evaluate a DART <-> Agent Notary handoff envelope.
    Enforces strict field ownership and non-cumulative 3-level assurance separation.
    """
    errors: List[str] = []
    if envelope.schema != "xoras.dart_notary_handoff.v1":
        errors.append(f"INVALID_SCHEMA:{envelope.schema}")

    errors.extend(envelope.dart_claim.validate_schema())
    errors.extend(envelope.notary_attestation.validate_schema())

    # 1. Verify DART-owned fields against live DartDb if provided
    dart_verified = envelope.dart_claim.recorded_status == "RECORDED" and not envelope.dart_claim.validate_schema()
    if dart_db is not None and dart_verified:
        st = dart_db.status()
        if int(st["write_ptr"]) < envelope.dart_claim.sequence_number:
            errors.append("DART_OWNERSHIP_CLAIM_MISMATCH:sequence_exceeds_db")
            dart_verified = False

    # 2. Independently verify Notary-owned fields (reject self-certification!)
    notary_verified = False
    if envelope.notary_attestation.notary_verdict == "VERIFIED":
        if witness_log_path is None and bundle_path is None:
            errors.append("NOTARY_SELF_CERTIFICATION_REJECTED:no_verifiable_artifacts_supplied")
        else:
            re_attested = NotaryVerificationAttestation.verify_and_attest(
                witness_log_path=witness_log_path,
                bundle_path=bundle_path,
                pub_pem_path=pub_pem_path,
                expected_spki_sha256=expected_spki_sha256,
            )
            if re_attested.notary_verdict != "VERIFIED":
                errors.append(f"NOTARY_VERIFICATION_FAILED:{re_attested.notary_verdict}")
            elif (
                envelope.notary_attestation.witness_log_sha256 != re_attested.witness_log_sha256
                or envelope.notary_attestation.bundle_sha256 != re_attested.bundle_sha256
            ):
                errors.append("NOTARY_ARTIFACT_DIGEST_MISMATCH")
            else:
                notary_verified = True
    elif envelope.notary_attestation.notary_verdict == "FAILED":
        errors.append("NOTARY_ATTESTATION_FAILED")

    # 3. Compute strict non-cumulative assurance levels
    achieved_levels: List[str] = []
    if dart_verified and not any(e.startswith("DART_") for e in errors):
        achieved_levels.append(STATE_ASSURANCE_LEVELS["L1"])
    if STATE_ASSURANCE_LEVELS["L1"] in achieved_levels and notary_verified:
        achieved_levels.append(STATE_ASSURANCE_LEVELS["L2"])
    if (
        STATE_ASSURANCE_LEVELS["L2"] in achieved_levels
        and envelope.dart_claim.restoration_outcome == "RESTORED_IN_SCOPE"
        and bool(envelope.dart_claim.recovery_scope)
        and envelope.dart_claim.recovery_scope != "none"
    ):
        achieved_levels.append(STATE_ASSURANCE_LEVELS["L3"])

    return {
        "schema": "xoras.dart_notary_handoff_verdict.v1",
        "verdict": "HANDOFF_VALID" if not errors else "HANDOFF_REJECTED",
        "achieved_levels": achieved_levels,
        "recorded_status": envelope.dart_claim.recorded_status,
        "notary_verdict": envelope.notary_attestation.notary_verdict,
        "restoration_outcome": envelope.dart_claim.restoration_outcome,
        "recovery_scope": envelope.dart_claim.recovery_scope,
        "errors": errors,
    }
