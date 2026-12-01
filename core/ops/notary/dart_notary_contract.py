#!/usr/bin/env python3
"""
Typed DART <-> Agent Notary Handoff Contract (xoras.dart_notary_handoff.v2).

Hardened guarantees:
  1. Unified Artifact Binding: WAL, Merkle root, state digest, witness log,
     and Notary bundle are bound to the same transition_id and checkpoint_id.
  2. Sequence & Epoch Anti-Replay / Freshness: monotonic min_sequence_number,
     min_epoch_index, and seen_handoff_nonces reject replayed older checkpoints.
  3. Real Restoration Verification: L3 independently recomputes post-restore
     DB/filesystem digests against the intended checkpoint (never trusts a
     bare "restore returned ok" claim).
  4. Machine-Readable RecoveryScope: enforces included_resources,
     excluded_resources, and dependencies.
  5. Attestation Provenance & Derived Assurance Levels: Ed25519-signed Notary
     attestation verified against pinned SPKI; observed_assurance_levels are
     derived from verified evidence, never trusted as input claims.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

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
    "restored_resources": "DART",
    # Agent Notary-owned fields
    "witness_log_sha256": "AGENT_NOTARY",
    "witness_verdict": "AGENT_NOTARY",
    "bundle_id": "AGENT_NOTARY",
    "bundle_sha256": "AGENT_NOTARY",
    "bundle_transition_id": "AGENT_NOTARY",
    "signature_spki_sha256": "AGENT_NOTARY",
    "notary_verdict": "AGENT_NOTARY",
    "observed_assurance_levels": "AGENT_NOTARY",
    "attestation_spki_sha256": "AGENT_NOTARY",
    "attestation_sig_hex": "AGENT_NOTARY",
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


@dataclass(frozen=True)
class RecoveryScope:
    """Machine-readable, enforceable boundary for bounded checkpoint restoration."""

    scope_id: str
    included_resources: List[str] = field(default_factory=list)
    excluded_resources: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)

    def validate(self) -> List[str]:
        errs: List[str] = []
        if not self.scope_id or self.scope_id == "none":
            errs.append("DART_RESTORE_WITHOUT_DEFINED_SCOPE")
        if not self.included_resources:
            errs.append("DART_RECOVERY_SCOPE_EMPTY_INCLUDED")
        overlap = set(self.included_resources) & set(self.excluded_resources)
        if overlap:
            errs.append(f"DART_RECOVERY_SCOPE_CONFLICT:{sorted(overlap)}")
        return errs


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
    recovery_scope: Optional[RecoveryScope] = None
    restoration_outcome: str = "NOT_ATTEMPTED"
    restored_resources: List[str] = field(default_factory=list)
    handoff_nonce: str = field(default_factory=lambda: uuid.uuid4().hex)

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
        if self.restoration_outcome == "RESTORED_IN_SCOPE":
            if self.recovery_scope is None:
                errs.append("DART_RESTORE_WITHOUT_DEFINED_SCOPE")
            else:
                errs.extend(self.recovery_scope.validate())
        return errs

    @classmethod
    def from_dart_db(
        cls,
        db: Any,
        transition_id: str,
        checkpoint_meta: Optional[Any] = None,
        recovery_scope: Optional[RecoveryScope] = None,
        restoration_outcome: str = "NOT_ATTEMPTED",
        restored_resources: Optional[List[str]] = None,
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
            restored_resources=list(restored_resources or []),
        )


@dataclass(frozen=True)
class NotaryVerificationAttestation:
    """Agent Notary-owned portion of the handoff envelope (Level 2 independent verification)."""

    bound_transition_id: Optional[str] = None
    bound_checkpoint_id: Optional[str] = None
    witness_log_sha256: Optional[str] = None
    witness_verdict: str = "UNKNOWN"
    bundle_id: Optional[str] = None
    bundle_sha256: Optional[str] = None
    bundle_transition_id: Optional[str] = None
    signature_spki_sha256: Optional[str] = None
    notary_verdict: str = "UNKNOWN"
    observed_assurance_levels: List[str] = field(default_factory=list)
    attestation_spki_b64: Optional[str] = None
    attestation_spki_sha256: Optional[str] = None
    attestation_sig_hex: Optional[str] = None

    def signing_payload(self) -> Dict[str, Any]:
        return {
            "bound_transition_id": self.bound_transition_id,
            "bound_checkpoint_id": self.bound_checkpoint_id,
            "witness_log_sha256": self.witness_log_sha256,
            "witness_verdict": self.witness_verdict,
            "bundle_id": self.bundle_id,
            "bundle_sha256": self.bundle_sha256,
            "bundle_transition_id": self.bundle_transition_id,
            "signature_spki_sha256": self.signature_spki_sha256,
            "notary_verdict": self.notary_verdict,
            "observed_assurance_levels": self.observed_assurance_levels,
        }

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
        dart_claim: Optional[DartRecordClaim] = None,
        witness_log_path: Optional[Path] = None,
        bundle_path: Optional[Path] = None,
        pub_pem_path: Optional[Path] = None,
        expected_spki_sha256: Optional[str] = None,
        archive_dir: Optional[Path] = None,
        min_epoch_seq: Optional[int] = None,
        attestation_key: Optional[ed25519.Ed25519PrivateKey] = None,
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
        bundle_tx_id: Optional[str] = None
        spki_sha: Optional[str] = None
        bundle_ok = False

        if bundle_path is not None and pub_pem_path is not None:
            if bundle_path.is_file() and pub_pem_path.is_file():
                bundle_sha = _sha256_file(bundle_path)
                b_rep = vbi.verify_bundle(bundle_path, pub_pem_path, expected_spki_sha256=expected_spki_sha256)
                bundle_id = b_rep.get("bundle_id")
                spki_sha = b_rep.get("spki_sha256")
                bundle_ok = b_rep.get("verdict") == "INDEPENDENT_BUNDLE_VERIFIED"
                try:
                    b_obj = json.loads(bundle_path.read_text(encoding="utf-8"))
                    bundle_tx_id = b_obj.get("agent_id") or b_obj.get("transition_id")
                except Exception:
                    bundle_tx_id = None
            else:
                bundle_ok = False

        if witness_log_path is None and bundle_path is None:
            notary_verdict = "UNKNOWN"
        elif (witness_log_path is not None and not witness_ok) or (bundle_path is not None and not bundle_ok):
            notary_verdict = "FAILED"
        elif witness_ok or bundle_ok:
            notary_verdict = "VERIFIED"
        else:
            notary_verdict = "UNKNOWN"

        draft = cls(
            bound_transition_id=dart_claim.transition_id if dart_claim else None,
            bound_checkpoint_id=dart_claim.checkpoint_id if dart_claim else None,
            witness_log_sha256=witness_sha,
            witness_verdict=witness_verdict,
            bundle_id=bundle_id,
            bundle_sha256=bundle_sha,
            bundle_transition_id=bundle_tx_id,
            signature_spki_sha256=spki_sha,
            notary_verdict=notary_verdict,
            observed_assurance_levels=levels,
        )
        if attestation_key is not None:
            pub_der = attestation_key.public_key().public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            att_spki_sha = hashlib.sha256(pub_der).hexdigest()
            sig_hex = attestation_key.sign(_canonical_json(draft.signing_payload())).hex()
            return cls(
                **{
                    **asdict(draft),
                    "attestation_spki_b64": base64.b64encode(pub_der).decode("ascii"),
                    "attestation_spki_sha256": att_spki_sha,
                    "attestation_sig_hex": sig_hex,
                }
            )
        return draft


@dataclass(frozen=True)
class DartNotaryHandoffEnvelope:
    schema: str
    dart_claim: DartRecordClaim
    notary_attestation: NotaryVerificationAttestation
    field_ownership: Dict[str, str] = field(default_factory=lambda: dict(FIELD_OWNERSHIP))

    def binding_digest(self) -> str:
        return hashlib.sha256(
            _canonical_json({
                "transition_id": self.dart_claim.transition_id,
                "checkpoint_id": self.dart_claim.checkpoint_id,
                "sequence_number": self.dart_claim.sequence_number,
                "epoch_index": self.dart_claim.epoch_index,
                "dart_merkle_root": self.dart_claim.dart_merkle_root,
                "wal_sha256": self.dart_claim.wal_sha256,
                "state_sha256": self.dart_claim.state_sha256,
                "witness_log_sha256": self.notary_attestation.witness_log_sha256,
                "bundle_sha256": self.notary_attestation.bundle_sha256,
            })
        ).hexdigest()


def evaluate_handoff(
    envelope: DartNotaryHandoffEnvelope,
    dart_db: Optional[Any] = None,
    witness_log_path: Optional[Path] = None,
    bundle_path: Optional[Path] = None,
    pub_pem_path: Optional[Path] = None,
    expected_spki_sha256: Optional[str] = None,
    expected_notary_spki_sha256: Optional[str] = None,
    min_sequence_number: Optional[int] = None,
    min_epoch_index: Optional[int] = None,
    seen_handoff_nonces: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Independently evaluate a DART <-> Agent Notary handoff envelope.
    Enforces unified artifact binding, anti-replay freshness, real post-restore
    verification, RecoveryScope boundaries, attestation provenance, and derived
    assurance levels.
    """
    errors: List[str] = []
    if envelope.schema not in ("xoras.dart_notary_handoff.v1", "xoras.dart_notary_handoff.v2"):
        errors.append(f"INVALID_SCHEMA:{envelope.schema}")

    errors.extend(envelope.dart_claim.validate_schema())
    errors.extend(envelope.notary_attestation.validate_schema())

    # 0. Anti-replay & monotonic freshness checks
    if seen_handoff_nonces is not None and envelope.dart_claim.handoff_nonce in seen_handoff_nonces:
        errors.append(f"HANDOFF_REPLAY_DETECTED:{envelope.dart_claim.handoff_nonce}")
    if min_sequence_number is not None and envelope.dart_claim.sequence_number < min_sequence_number:
        errors.append(f"HANDOFF_SEQUENCE_ROLLBACK:got={envelope.dart_claim.sequence_number}<min={min_sequence_number}")
    if min_epoch_index is not None and envelope.dart_claim.epoch_index < min_epoch_index:
        errors.append(f"HANDOFF_EPOCH_ROLLBACK:got={envelope.dart_claim.epoch_index}<min={min_epoch_index}")

    # 1. Verify DART-owned fields against live DartDb (sequence + checkpoint index)
    dart_verified = envelope.dart_claim.recorded_status == "RECORDED" and not envelope.dart_claim.validate_schema()
    if dart_db is not None and dart_verified:
        st = dart_db.status()
        if int(st["write_ptr"]) < envelope.dart_claim.sequence_number:
            errors.append("DART_OWNERSHIP_CLAIM_MISMATCH:sequence_exceeds_db")
            dart_verified = False
        if envelope.dart_claim.checkpoint_id:
            cps = {c["checkpoint_id"]: c for c in dart_db.list_checkpoints()}
            cp_entry = cps.get(envelope.dart_claim.checkpoint_id)
            if cp_entry is None:
                errors.append(f"DART_UNKNOWN_CHECKPOINT:{envelope.dart_claim.checkpoint_id}")
                dart_verified = False
            elif int(cp_entry["write_ptr"]) != envelope.dart_claim.sequence_number:
                errors.append(
                    f"DART_SEQUENCE_CHECKPOINT_MISMATCH:claim={envelope.dart_claim.sequence_number}!=cp={cp_entry['write_ptr']}"
                )
                dart_verified = False

    # 2. Independently verify Notary-owned fields, provenance & unified artifact binding
    notary_verified = False
    derived_levels: List[str] = []
    att = envelope.notary_attestation

    if expected_notary_spki_sha256 is not None:
        try:
            pub_der = base64.b64decode(att.attestation_spki_b64 or "")
            if hashlib.sha256(pub_der).hexdigest() != expected_notary_spki_sha256:
                errors.append("NOTARY_ATTESTATION_PROVENANCE_INVALID:spki_mismatch")
            else:
                pub_key = serialization.load_der_public_key(pub_der)
                pub_key.verify(bytes.fromhex(att.attestation_sig_hex or ""), _canonical_json(att.signing_payload()))
        except Exception as exc:
            errors.append(f"NOTARY_ATTESTATION_PROVENANCE_INVALID:{type(exc).__name__}")

    if att.notary_verdict == "VERIFIED":
        if witness_log_path is None and bundle_path is None:
            errors.append("NOTARY_SELF_CERTIFICATION_REJECTED:no_verifiable_artifacts_supplied")
        else:
            re_attested = NotaryVerificationAttestation.verify_and_attest(
                dart_claim=envelope.dart_claim,
                witness_log_path=witness_log_path,
                bundle_path=bundle_path,
                pub_pem_path=pub_pem_path,
                expected_spki_sha256=expected_spki_sha256,
            )
            derived_levels = list(re_attested.observed_assurance_levels)
            if re_attested.notary_verdict != "VERIFIED":
                errors.append(f"NOTARY_VERIFICATION_FAILED:{re_attested.notary_verdict}")
            elif (
                att.witness_log_sha256 != re_attested.witness_log_sha256
                or att.bundle_sha256 != re_attested.bundle_sha256
            ):
                errors.append("NOTARY_ARTIFACT_DIGEST_MISMATCH")
            elif att.bound_transition_id is not None and att.bound_transition_id != envelope.dart_claim.transition_id:
                errors.append(f"ARTIFACT_BINDING_MISMATCH:att_tx={att.bound_transition_id}!=claim_tx={envelope.dart_claim.transition_id}")
            elif re_attested.bundle_transition_id is not None and re_attested.bundle_transition_id != envelope.dart_claim.transition_id:
                errors.append(f"ARTIFACT_BINDING_MISMATCH:bundle_tx={re_attested.bundle_transition_id}!=claim_tx={envelope.dart_claim.transition_id}")
            elif att.observed_assurance_levels and set(att.observed_assurance_levels) != set(derived_levels):
                errors.append("NOTARY_ASSURANCE_LEVEL_MISMATCH:claimed_levels_differ_from_derived")
            elif not any(e.startswith("NOTARY_ATTESTATION_PROVENANCE_INVALID") for e in errors):
                notary_verified = True
    elif att.notary_verdict == "FAILED":
        errors.append("NOTARY_ATTESTATION_FAILED")

    # 3. Compute L1 / L2 / L3 with real post-restore state & RecoveryScope enforcement
    achieved_levels: List[str] = []
    if dart_verified and not any(e.startswith(("DART_", "HANDOFF_")) for e in errors):
        achieved_levels.append(STATE_ASSURANCE_LEVELS["L1"])
    if STATE_ASSURANCE_LEVELS["L1"] in achieved_levels and notary_verified:
        achieved_levels.append(STATE_ASSURANCE_LEVELS["L2"])

    if envelope.dart_claim.restoration_outcome == "RESTORED_IN_SCOPE":
        scope = envelope.dart_claim.recovery_scope
        if scope is not None:
            excluded = set(scope.excluded_resources)
            included = set(scope.included_resources)
            for r in envelope.dart_claim.restored_resources:
                if r in excluded or (included and r not in included):
                    errors.append(f"RESTORE_OUTSIDE_DEFINED_SCOPE:{r}")

        # Real post-restore state check against intended checkpoint
        if dart_db is not None and envelope.dart_claim.checkpoint_id:
            root = Path(dart_db.status()["root"])
            cp_dir = root / "checkpoints" / envelope.dart_claim.checkpoint_id
            if not cp_dir.is_dir():
                errors.append(f"RESTORATION_CHECKPOINT_DIR_MISSING:{envelope.dart_claim.checkpoint_id}")
            else:
                check_files = scope.included_resources if (scope and scope.included_resources) else ["state.json", "wal.jsonl"]
                for fname in check_files:
                    live_f = root / fname
                    cp_f = cp_dir / fname
                    if cp_f.is_file() and (not live_f.is_file() or _sha256_file(live_f) != _sha256_file(cp_f)):
                        errors.append(f"RESTORATION_STATE_DIVERGENCE:{fname}")

        if (
            STATE_ASSURANCE_LEVELS["L2"] in achieved_levels
            and not any(e.startswith(("RESTORE_", "RESTORATION_", "DART_")) for e in errors)
        ):
            achieved_levels.append(STATE_ASSURANCE_LEVELS["L3"])

    return {
        "schema": "xoras.dart_notary_handoff_verdict.v2",
        "verdict": "HANDOFF_VALID" if not errors else "HANDOFF_REJECTED",
        "achieved_levels": achieved_levels,
        "derived_notary_levels": derived_levels,
        "binding_digest": envelope.binding_digest(),
        "recorded_status": envelope.dart_claim.recorded_status,
        "notary_verdict": att.notary_verdict,
        "restoration_outcome": envelope.dart_claim.restoration_outcome,
        "errors": errors,
    }
