#!/usr/bin/env python3
"""
Typed DART <-> Agent Notary Handoff Contract (xoras.dart_notary_handoff.v3).

Hardened guarantees:
  1. Unified Artifact Binding + Strict Canonical Parsing: rejects duplicate JSON
     keys, NaN/Infinity, bool-as-int type confusion, and null required fields.
  2. Atomic Anti-Replay & Persistent High-Water Marks (HandoffLedger): SQLite
     WAL + BEGIN IMMEDIATE serializable cross-process transactions ensure
     concurrent handoffs racing on the same nonce/seq allow at most ONE winner.
  3. Real Post-Restore Verification: L3 independently verifies DartDb durable
     files, SQLite table/schema/WAL sidecar equivalence, and filesystem scope.
  4. Hardened RecoveryScope: path normalization, '..' traversal rejection,
     symlink rejection, and dependency validation.
  5. KeyTrustRegistry: supports key rotation and immediate revocation of
     compromised Ed25519 signing keys.
"""

from __future__ import annotations

import base64
import contextlib
import errno
import hashlib
import json
import os
import sqlite3
import stat
import sys

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import agent_notary_adapter as ana  # noqa: E402
from native_ct import ct_equal_str as _ct_equal_str  # noqa: E402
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

SCOPE_DEPENDENCY_MAP: Dict[str, List[str]] = {
    "cold.sqlite": ["state.json"],
    "state.json": ["wal.jsonl"],
}


def _sha256_file(path: Path) -> str:
    no_follow = getattr(os, "O_NOFOLLOW", 0)
    nonblock = getattr(os, "O_NONBLOCK", 0)
    lst: Optional[os.stat_result] = None
    if no_follow == 0:
        lst = os.lstat(path)
        if stat.S_ISLNK(lst.st_mode):
            raise OSError(errno.ELOOP, "Symlink rejected", str(path))

    fd = os.open(str(path), os.O_RDONLY | no_follow | nonblock)
    fd_wrapped = False
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise OSError(errno.EINVAL, "Not a regular file", str(path))
        if lst is not None and (st.st_dev, st.st_ino) != (lst.st_dev, lst.st_ino):
            raise OSError(errno.ELOOP, "Path changed during open", str(path))
        if nonblock and fcntl is not None:
            fl = fcntl.fcntl(fd, fcntl.F_GETFL)
            fcntl.fcntl(fd, fcntl.F_SETFL, fl & ~nonblock)
        with os.fdopen(fd, "rb") as fh:
            fd_wrapped = True
            h = hashlib.sha256()
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
            return h.hexdigest()
    finally:
        if not fd_wrapped:
            try:
                os.close(fd)
            except OSError:
                pass


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")


def parse_handoff_json_strict(raw_json: str) -> Dict[str, Any]:
    """
    Parse a handoff JSON string fail-closed:
      - Rejects duplicate keys
      - Rejects NaN / Infinity
      - Rejects bool-as-int type confusion on integer fields
      - Rejects null on required DART fields
    """
    def _no_dup_pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"DUPLICATE_JSON_KEY:{k}")
            out[k] = v
        return out

    def _no_nan(val: str) -> Any:
        raise ValueError(f"INVALID_JSON_CONSTANT:{val}")

    obj = json.loads(raw_json, object_pairs_hook=_no_dup_pairs, parse_constant=_no_nan)
    if not isinstance(obj, dict):
        raise ValueError("HANDOFF_ROOT_MUST_BE_OBJECT")
    dc = obj.get("dart_claim")
    if not isinstance(dc, dict):
        raise ValueError("MISSING_OR_INVALID_DART_CLAIM")
    for req in ("transition_id", "sequence_number", "epoch_index", "dart_merkle_root", "wal_sha256", "state_sha256"):
        if dc.get(req) is None:
            raise ValueError(f"NULL_REQUIRED_FIELD:{req}")
    for int_field in ("sequence_number", "epoch_index"):
        if type(dc.get(int_field)) is not int:
            raise ValueError(f"TYPE_CONFUSION_EXPECTED_INT:{int_field}:{type(dc.get(int_field)).__name__}")
    return obj


class HandoffLedger:
    """
    Durable, cross-process atomic anti-replay & high-water-mark ledger
    backed by SQLite WAL + BEGIN IMMEDIATE exclusive write transactions.
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS consumed_nonces (
                    nonce TEXT PRIMARY KEY,
                    transition_id TEXT NOT NULL,
                    sequence_number INTEGER NOT NULL,
                    epoch_index INTEGER NOT NULL,
                    consumed_utc TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS high_water (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    min_sequence_number INTEGER NOT NULL,
                    min_epoch_index INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO high_water (id, min_sequence_number, min_epoch_index) VALUES (1, 0, 0)"
            )
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        return conn

    def state(self) -> Dict[str, int]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT min_sequence_number, min_epoch_index FROM high_water WHERE id = 1").fetchone()
            cnt = conn.execute("SELECT COUNT(*) FROM consumed_nonces").fetchone()[0]
            return {
                "min_sequence_number": int(row[0]),
                "min_epoch_index": int(row[1]),
                "consumed_count": int(cnt),
            }
        finally:
            conn.close()

    def consume_and_advance(
        self,
        nonce: str,
        transition_id: str,
        sequence_number: int,
        epoch_index: int,
    ) -> List[str]:
        """Atomically check freshness/non-replay and consume nonce in one BEGIN IMMEDIATE txn."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            hw = conn.execute("SELECT min_sequence_number, min_epoch_index FROM high_water WHERE id = 1").fetchone()
            hw_seq, hw_ep = int(hw[0]), int(hw[1])
            existing = conn.execute("SELECT 1 FROM consumed_nonces WHERE nonce = ?", (nonce,)).fetchone()
            errs: List[str] = []
            if existing is not None:
                errs.append(f"HANDOFF_REPLAY_DETECTED:{nonce}")
            if sequence_number < hw_seq:
                errs.append(f"HANDOFF_SEQUENCE_ROLLBACK:got={sequence_number}<min={hw_seq}")
            if epoch_index < hw_ep:
                errs.append(f"HANDOFF_EPOCH_ROLLBACK:got={epoch_index}<min={hw_ep}")
            if errs:
                conn.execute("ROLLBACK")
                return errs
            conn.execute(
                "INSERT INTO consumed_nonces (nonce, transition_id, sequence_number, epoch_index, consumed_utc) VALUES (?, ?, ?, ?, ?)",
                (nonce, transition_id, sequence_number, epoch_index, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            )
            conn.execute(
                "UPDATE high_water SET min_sequence_number = ?, min_epoch_index = ? WHERE id = 1",
                (max(hw_seq, sequence_number), max(hw_ep, epoch_index)),
            )
            conn.execute("COMMIT")
            return []
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            conn.close()


@dataclass
class KeyTrustRegistry:
    """Tracks active vs rotated/revoked Ed25519 attestation signing keys."""

    active_spki_sha256s: Set[str] = field(default_factory=set)
    revoked_spki_sha256s: Set[str] = field(default_factory=set)

    def activate(self, spki_sha256: str) -> None:
        if spki_sha256 in self.revoked_spki_sha256s:
            raise ValueError(f"CANNOT_ACTIVATE_REVOKED_KEY:{spki_sha256}")
        self.active_spki_sha256s.add(spki_sha256)

    def rotate(self, old_spki_sha256: str, new_spki_sha256: str, revoke_old: bool = False) -> None:
        self.active_spki_sha256s.discard(old_spki_sha256)
        if revoke_old:
            self.revoked_spki_sha256s.add(old_spki_sha256)
        self.activate(new_spki_sha256)

    def revoke(self, spki_sha256: str) -> None:
        self.active_spki_sha256s.discard(spki_sha256)
        self.revoked_spki_sha256s.add(spki_sha256)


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
        for r in list(self.included_resources) + list(self.excluded_resources) + list(self.dependencies):
            p = Path(r)
            if p.is_absolute() or ".." in p.parts:
                errs.append(f"PATH_TRAVERSAL_REJECTED:{r}")
        overlap = set(self.included_resources) & set(self.excluded_resources)
        if overlap:
            errs.append(f"DART_RECOVERY_SCOPE_CONFLICT:{sorted(overlap)}")
        # Enforce transitive dependency inclusion
        inc_set = set(self.included_resources)
        for r in self.included_resources:
            for dep in SCOPE_DEPENDENCY_MAP.get(r, []):
                if dep not in inc_set:
                    errs.append(f"MISSING_RECOVERY_DEPENDENCY:{r}->requires:{dep}")
        return errs

    def validate_paths_under(self, root: Path, resources: List[str]) -> List[str]:
        errs: List[str] = []
        root_resolved = root.resolve()
        for r in resources:
            p = Path(r)
            if p.is_absolute() or ".." in p.parts:
                errs.append(f"PATH_TRAVERSAL_REJECTED:{r}")
                continue
            cand = root / p
            if cand.is_symlink():
                errs.append(f"SYMLINK_IN_RECOVERY_SCOPE_REJECTED:{r}")
                continue
            try:
                cand_resolved = cand.resolve()
                if root_resolved not in cand_resolved.parents and cand_resolved != root_resolved:
                    errs.append(f"PATH_ESCAPE_REJECTED:{r}")
            except OSError:
                errs.append(f"PATH_RESOLUTION_ERROR:{r}")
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
        if type(self.sequence_number) is not int or self.sequence_number < 0:
            errs.append("DART_INVALID_SEQUENCE_NUMBER")
        if type(self.epoch_index) is not int or self.epoch_index < 0:
            errs.append("DART_INVALID_EPOCH_INDEX")
        if self.recorded_status not in VALID_RECORDED_STATUS:
            errs.append(f"DART_INVALID_RECORDED_STATUS:{self.recorded_status}")
        if self.restoration_outcome not in VALID_RESTORATION_OUTCOMES:
            errs.append(f"DART_INVALID_RESTORATION_OUTCOME:{self.restoration_outcome}")
        if self.restoration_outcome == "RESTORED_IN_SCOPE":
            if not self.checkpoint_id:
                errs.append("DART_RESTORE_MISSING_CHECKPOINT_ID")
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


def _verify_restored_state_once(
    root: Path, cp_dir: Path, check_files: List[str]
) -> Tuple[List[str], Dict[str, Optional[str]], Dict[str, Any], Dict[str, int]]:
    """Single-pass check of restored live files, SQLite tables, and stale -wal sidecars."""
    errs: List[str] = []
    digests: Dict[str, Optional[str]] = {}
    sqlite_tbls: Dict[str, Any] = {}
    wal_sizes: Dict[str, int] = {}

    for fname in check_files:
        live_f = root / fname
        cp_f = cp_dir / fname
        if live_f.is_symlink():
            errs.append(f"RESTORATION_SYMLINK_REJECTED:{fname}")
            continue
        try:
            live_digest = _sha256_file(live_f) if (live_f.exists() or live_f.is_symlink()) else None
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                errs.append(f"RESTORATION_SYMLINK_REJECTED:{fname}")
                continue
            if exc.errno == errno.EINVAL:
                errs.append(f"RESTORATION_NON_REGULAR_FILE_REJECTED:{fname}")
                continue
            live_digest = None
        digests[fname] = live_digest
        if cp_f.is_file() and (live_digest is None or not _ct_equal_str(live_digest, _sha256_file(cp_f))):
            errs.append(f"RESTORATION_STATE_DIVERGENCE:{fname}")
        if fname.endswith((".sqlite", ".db")):
            db_obs_live = ana.SQLiteSideEffectObserver([live_f]).snapshot()
            db_obs_cp = ana.SQLiteSideEffectObserver([cp_f]).snapshot()
            live_entry = db_obs_live.get(str(live_f.resolve())) or {}
            cp_entry = db_obs_cp.get(str(cp_f.resolve())) or {}
            if live_entry.get("error") or cp_entry.get("error"):
                errs.append(f"RESTORATION_SQLITE_SNAPSHOT_ERROR:{fname}")
            live_tbls = live_entry.get("tables")
            cp_tbls = cp_entry.get("tables")
            sqlite_tbls[fname] = live_tbls
            if live_tbls != cp_tbls:
                errs.append(f"RESTORATION_SQLITE_TABLE_DIVERGENCE:{fname}")
            if live_entry.get("metadata_sha256") != cp_entry.get("metadata_sha256"):
                errs.append(f"RESTORATION_SQLITE_METADATA_DIVERGENCE:{fname}")
            if live_entry.get("security_pragmas") != cp_entry.get("security_pragmas"):
                errs.append(f"RESTORATION_SQLITE_PRAGMA_DIVERGENCE:{fname}")
            live_wal_sc = Path(str(live_f) + "-wal")
            cp_wal_sc = Path(str(cp_f) + "-wal")
            wal_sz = live_wal_sc.stat().st_size if live_wal_sc.is_file() else 0
            wal_sizes[fname] = wal_sz
            if live_wal_sc.is_file() and not cp_wal_sc.is_file() and wal_sz > 0:
                errs.append(f"RESTORATION_STALE_WAL_SIDECAR:{fname}-wal")
    return errs, digests, sqlite_tbls, wal_sizes


def _detect_toctou_drift(
    check_files: List[str],
    d1: Dict[str, Optional[str]],
    t1: Dict[str, Any],
    w1: Dict[str, int],
    d2: Dict[str, Optional[str]],
    t2: Dict[str, Any],
    w2: Dict[str, int],
) -> List[str]:
    drift: List[str] = []
    for fname in check_files:
        if d1.get(fname) != d2.get(fname) or t1.get(fname) != t2.get(fname) or w1.get(fname) != w2.get(fname):
            drift.append(f"RESTORATION_TOCTOU_RACE_DETECTED:{fname}")
    return drift


def evaluate_handoff(
    envelope: DartNotaryHandoffEnvelope,
    dart_db: Optional[Any] = None,
    witness_log_path: Optional[Path] = None,
    bundle_path: Optional[Path] = None,
    pub_pem_path: Optional[Path] = None,
    expected_spki_sha256: Optional[str] = None,
    expected_notary_spki_sha256: Optional[str] = None,
    key_registry: Optional[KeyTrustRegistry] = None,
    min_sequence_number: Optional[int] = None,
    min_epoch_index: Optional[int] = None,
    seen_handoff_nonces: Optional[Set[str]] = None,
    ledger: Optional[HandoffLedger] = None,
) -> Dict[str, Any]:
    """
    Independently evaluate a DART <-> Agent Notary handoff envelope.
    """
    errors: List[str] = []
    if envelope.schema not in ("xoras.dart_notary_handoff.v1", "xoras.dart_notary_handoff.v2", "xoras.dart_notary_handoff.v3"):
        errors.append(f"INVALID_SCHEMA:{envelope.schema}")

    errors.extend(envelope.dart_claim.validate_schema())
    errors.extend(envelope.notary_attestation.validate_schema())

    # 0. In-memory anti-replay & monotonic freshness checks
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

    # 2. Independently verify Notary-owned fields, provenance, key trust & binding
    notary_verified = False
    derived_levels: List[str] = []
    att = envelope.notary_attestation

    if expected_notary_spki_sha256 is not None or key_registry is not None:
        try:
            pub_der = base64.b64decode(att.attestation_spki_b64 or "")
            spki_sha = hashlib.sha256(pub_der).hexdigest()
            if key_registry is not None:
                if spki_sha in key_registry.revoked_spki_sha256s:
                    errors.append(f"NOTARY_KEY_REVOKED_OR_COMPROMISED:{spki_sha}")
                elif spki_sha not in key_registry.active_spki_sha256s:
                    errors.append(f"NOTARY_KEY_NOT_ACTIVE:{spki_sha}")
            if expected_notary_spki_sha256 is not None and not _ct_equal_str(spki_sha, expected_notary_spki_sha256):
                errors.append("NOTARY_ATTESTATION_PROVENANCE_INVALID:spki_mismatch")
            if not any(e.startswith("NOTARY_KEY_") or e.startswith("NOTARY_ATTESTATION_PROVENANCE_INVALID") for e in errors):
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
            elif att.bound_checkpoint_id is not None and envelope.dart_claim.checkpoint_id is not None and att.bound_checkpoint_id != envelope.dart_claim.checkpoint_id:
                errors.append(f"ARTIFACT_BINDING_MISMATCH:att_cp={att.bound_checkpoint_id}!=claim_cp={envelope.dart_claim.checkpoint_id}")
            elif re_attested.bundle_transition_id is not None and re_attested.bundle_transition_id != envelope.dart_claim.transition_id:
                errors.append(f"ARTIFACT_BINDING_MISMATCH:bundle_tx={re_attested.bundle_transition_id}!=claim_tx={envelope.dart_claim.transition_id}")
            elif att.observed_assurance_levels and set(att.observed_assurance_levels) != set(derived_levels):
                errors.append("NOTARY_ASSURANCE_LEVEL_MISMATCH:claimed_levels_differ_from_derived")
            elif not any(e.startswith(("NOTARY_ATTESTATION_PROVENANCE_INVALID", "NOTARY_KEY_")) for e in errors):
                notary_verified = True
    elif att.notary_verdict == "FAILED":
        errors.append("NOTARY_ATTESTATION_FAILED")

    # 3-5. Cooperative exclusive fencing across live-state verification, ledger commit, and L3 grant
    has_fence = dart_db is not None and hasattr(dart_db, "state_fence")
    fencing_mode = "flock_exclusive_fenced" if has_fence else "unfenced"
    fence_ctx = dart_db.state_fence() if has_fence else contextlib.nullcontext()
    verified_live_digests: Dict[str, Optional[str]] = {}
    restoration_verified = False

    with fence_ctx:
        if envelope.dart_claim.restoration_outcome == "RESTORED_IN_SCOPE":
            scope = envelope.dart_claim.recovery_scope
            if scope is not None:
                excluded = set(scope.excluded_resources)
                included = set(scope.included_resources)
                for r in envelope.dart_claim.restored_resources:
                    if r in excluded or (included and r not in included):
                        errors.append(f"RESTORE_OUTSIDE_DEFINED_SCOPE:{r}")

            if dart_db is not None and envelope.dart_claim.checkpoint_id:
                root = Path(dart_db.status()["root"])
                if scope is not None:
                    errors.extend(scope.validate_paths_under(root, list(scope.included_resources) + list(envelope.dart_claim.restored_resources)))
                cp_dir = root / "checkpoints" / envelope.dart_claim.checkpoint_id
                if not cp_dir.is_dir():
                    errors.append(f"RESTORATION_CHECKPOINT_DIR_MISSING:{envelope.dart_claim.checkpoint_id}")
                else:
                    check_files = scope.included_resources if (scope and scope.included_resources) else ["state.json", "wal.jsonl"]
                    errs1, d1, t1, w1 = _verify_restored_state_once(root, cp_dir, check_files)
                    errors.extend(errs1)
                    # Double-read TOCTOU barrier before ledger consumption
                    errs2, d2, t2, w2 = _verify_restored_state_once(root, cp_dir, check_files)
                    errors.extend(errs2)
                    errors.extend(_detect_toctou_drift(check_files, d1, t1, w1, d2, t2, w2))
                    if not errs1 and not errs2:
                        restoration_verified = True
            else:
                errors.append("RESTORATION_UNVERIFIED_MISSING_DB_OR_CHECKPOINT")

        # 4. Atomic durable nonce consumption & high-water mark advance (only if valid so far!)
        if ledger is not None and not errors:
            ledger_errs = ledger.consume_and_advance(
                nonce=envelope.dart_claim.handoff_nonce,
                transition_id=envelope.dart_claim.transition_id,
                sequence_number=envelope.dart_claim.sequence_number,
                epoch_index=envelope.dart_claim.epoch_index,
            )
            errors.extend(ledger_errs)

        # 5. Post-ledger TOCTOU barrier immediately before L3 grant
        if (
            envelope.dart_claim.restoration_outcome == "RESTORED_IN_SCOPE"
            and dart_db is not None
            and envelope.dart_claim.checkpoint_id
        ):
            root = Path(dart_db.status()["root"])
            cp_dir = root / "checkpoints" / envelope.dart_claim.checkpoint_id
            if cp_dir.is_dir():
                scope = envelope.dart_claim.recovery_scope
                check_files = scope.included_resources if (scope and scope.included_resources) else ["state.json", "wal.jsonl"]
                errs3, d3, t3, w3 = _verify_restored_state_once(root, cp_dir, check_files)
                errors.extend(errs3)
                verified_live_digests = d3
                if "d1" in locals():
                    errors.extend(_detect_toctou_drift(check_files, d1, t1, w1, d3, t3, w3))

        achieved_levels: List[str] = []
        if dart_verified and not any(e.startswith(("DART_", "HANDOFF_")) for e in errors):
            achieved_levels.append(STATE_ASSURANCE_LEVELS["L1"])
        if STATE_ASSURANCE_LEVELS["L1"] in achieved_levels and notary_verified and not errors:
            achieved_levels.append(STATE_ASSURANCE_LEVELS["L2"])
        if (
            STATE_ASSURANCE_LEVELS["L2"] in achieved_levels
            and envelope.dart_claim.restoration_outcome == "RESTORED_IN_SCOPE"
            and restoration_verified
            and not any(e.startswith(("RESTORE_", "RESTORATION_", "DART_", "PATH_", "SYMLINK_", "MISSING_RECOVERY_")) for e in errors)
        ):
            achieved_levels.append(STATE_ASSURANCE_LEVELS["L3"])

    return {
        "schema": "xoras.dart_notary_handoff_verdict.v3",
        "verdict": "HANDOFF_VALID" if not errors else "HANDOFF_REJECTED",
        "achieved_levels": achieved_levels,
        "derived_notary_levels": derived_levels,
        "binding_digest": envelope.binding_digest(),
        "fencing_mode": fencing_mode,
        "verified_live_digests": verified_live_digests,
        "recorded_status": envelope.dart_claim.recorded_status,
        "notary_verdict": att.notary_verdict,
        "restoration_outcome": envelope.dart_claim.restoration_outcome,
        "errors": errors,
    }
