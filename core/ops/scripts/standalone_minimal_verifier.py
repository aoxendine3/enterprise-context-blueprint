#!/usr/bin/env python3
"""
Standalone Minimal External Verifier (Zero Project Imports).

Independently verifies a Trust-Anchor Authority manifest, repository Git
commit/parent/tag/shallow state, live artifact SHA-256 digests, raw evidence
completeness, and Ed25519 Notary SPKI fingerprint using ONLY Python stdlib
and `cryptography`.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from cryptography.hazmat.primitives import serialization


def _ct_equal_str(a: str, b: str, *, require_native: Optional[bool] = None, native_lib_path: Optional[Path] = None) -> bool:
    """Native C constant-time comparison (libxoras_ct) with fail-closed enforcement."""
    req = (os.environ.get("XORAS_REQUIRE_NATIVE_CT") == "1") if require_native is None else bool(require_native)
    if native_lib_path is not None:
        lib_p = Path(native_lib_path)
    else:
        lib_dir = Path(__file__).resolve().parents[2] / "native" / "lib"
        if sys.platform == "darwin":
            lib_p = lib_dir / "libxoras_ct.dylib"
        elif sys.platform.startswith("win"):
            lib_p = lib_dir / "xoras_ct.dll"
        else:
            lib_p = lib_dir / "libxoras_ct.so"
    fn = None
    if lib_p.is_file():
        try:
            lib = ctypes.CDLL(str(lib_p))
            fn = lib.xoras_ct_equal
            fn.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t]
            fn.restype = ctypes.c_int
        except Exception:
            fn = None
    if fn is None:
        if req:
            raise RuntimeError(f"NATIVE_CT_UNAVAILABLE:{lib_p}")
        return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
    ab, bb = a.encode("utf-8"), b.encode("utf-8")
    if len(ab) != len(bb):
        return False
    return bool(fn((ctypes.c_uint8 * len(ab)).from_buffer_copy(ab), (ctypes.c_uint8 * len(bb)).from_buffer_copy(bb), len(ab)) == 1)


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sign_trust_anchor_manifest(manifest_body: Dict[str, Any], authority_key: Any) -> Dict[str, Any]:
    pub_der = authority_key.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    spki_sha = hashlib.sha256(pub_der).hexdigest()
    sig_hex = authority_key.sign(_canonical(manifest_body)).hex()
    return {
        "schema": "xoras.trust_anchor_manifest.v1",
        "body": manifest_body,
        "authority_spki_b64": base64.b64encode(pub_der).decode("ascii"),
        "authority_spki_sha256": spki_sha,
        "signature_hex": sig_hex,
    }


def verify_independently(
    repo_root: Path,
    anchor_manifest: Dict[str, Any],
    pinned_authority_spki_sha256: str,
    revoked_authority_spkis: Optional[Set[str]] = None,
    min_anchor_epoch: int = 1,
    now_utc_iso: Optional[str] = None,
    bundle_pub_pem: Optional[Path] = None,
    package_path: Optional[Path] = None,
    expected_tag: Optional[str] = None,
    require_full_history: bool = True,
    require_native_ct: Optional[bool] = None,
    native_lib_path: Optional[Path] = None,
) -> Dict[str, Any]:
    errors: List[str] = []
    now_iso = now_utc_iso or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    # 1. Authenticate Trust-Anchor Authority manifest (zero trust in repo!)
    try:
        pub_der = base64.b64decode(anchor_manifest.get("authority_spki_b64", ""))
        act_auth_spki = hashlib.sha256(pub_der).hexdigest()
        if revoked_authority_spkis and act_auth_spki in revoked_authority_spkis:
            errors.append(f"ANCHOR_AUTHORITY_REVOKED:{act_auth_spki}")
        elif not _ct_equal_str(act_auth_spki, pinned_authority_spki_sha256, require_native=require_native_ct, native_lib_path=native_lib_path):
            errors.append(f"ANCHOR_AUTHORITY_SPKI_MISMATCH:actual={act_auth_spki}!=pinned={pinned_authority_spki_sha256}")
        else:
            pub_key = serialization.load_der_public_key(pub_der)
            pub_key.verify(bytes.fromhex(anchor_manifest.get("signature_hex", "")), _canonical(anchor_manifest.get("body")))
    except RuntimeError as exc:
        if "NATIVE_CT_UNAVAILABLE" in str(exc):
            errors.append(str(exc))
        else:
            errors.append(f"ANCHOR_SIGNATURE_INVALID:{type(exc).__name__}")
    except Exception as exc:
        errors.append(f"ANCHOR_SIGNATURE_INVALID:{type(exc).__name__}")

    body = anchor_manifest.get("body") or {}
    if int(body.get("anchor_epoch", 0)) < min_anchor_epoch:
        errors.append(f"ANCHOR_SUPERSEDED_OR_ROLLBACK:epoch={body.get('anchor_epoch')}<min={min_anchor_epoch}")
    exp = body.get("expires_utc")
    if exp and str(exp) < now_iso:
        errors.append(f"ANCHOR_EXPIRED:expires={exp}<now={now_iso}")

    # 2. Authenticate Git commit, parent commit (history rewrite), tag, and shallow state
    expected_commit = body.get("expected_commit")
    expected_parent = body.get("expected_parent_commit")
    if require_full_history and (repo_root / ".git" / "shallow").is_file():
        errors.append("GIT_SHALLOW_CLONE_HISTORY_TRUNCATED")

    try:
        actual_commit = subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True).strip()
        if expected_commit and actual_commit != expected_commit:
            errors.append(f"GIT_COMMIT_MISMATCH:actual={actual_commit}!=expected={expected_commit}")
        if expected_parent:
            actual_parent = subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD^"], text=True).strip()
            if actual_parent != expected_parent:
                errors.append(f"GIT_HISTORY_REWRITTEN_OR_PARENT_MISMATCH:actual={actual_parent}!=expected={expected_parent}")
        if expected_tag and expected_commit:
            tag_commit = subprocess.check_output(["git", "-C", str(repo_root), "rev-list", "-n", "1", expected_tag], text=True).strip()
            if tag_commit != expected_commit:
                errors.append(f"GIT_TAG_COMMIT_MISMATCH:{expected_tag}={tag_commit}!=expected={expected_commit}")
    except Exception as exc:
        errors.append(f"GIT_VERIFICATION_ERROR:{type(exc).__name__}")

    # 3. Authenticate live repository artifact digests against anchor manifest
    for rel, exp_sha in (body.get("expected_artifact_sha256") or {}).items():
        fp = repo_root / rel
        if not fp.is_file():
            errors.append(f"MISSING_ARTIFACT:{rel}")
        elif _sha256_file(fp) != exp_sha:
            errors.append(f"ARTIFACT_DIGEST_MISMATCH:{rel}")

    # 4. Authenticate Notary SPKI fingerprint against anchor manifest (and check revocation)
    if bundle_pub_pem is not None:
        if not bundle_pub_pem.is_file():
            errors.append("MISSING_NOTARY_PUB_PEM")
        else:
            npub = serialization.load_pem_public_key(bundle_pub_pem.read_bytes())
            npub_der = npub.public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            act_nspki = hashlib.sha256(npub_der).hexdigest()
            revoked_notary = set(body.get("revoked_notary_spki_sha256s") or [])
            if act_nspki in revoked_notary:
                errors.append(f"NOTARY_KEY_REVOKED:{act_nspki}")
            elif body.get("expected_notary_spki_sha256") and act_nspki != body.get("expected_notary_spki_sha256"):
                errors.append(f"NOTARY_SPKI_MISMATCH:actual={act_nspki}")

    # 5. Raw evidence completeness & ledger non-truncation check
    if package_path is not None:
        if not package_path.is_file():
            errors.append("MISSING_VERIFICATION_PACKAGE")
        else:
            pkg = json.loads(package_path.read_text(encoding="utf-8"))
            gauntlet = pkg.get("gauntlet_receipt") or {}
            required_sections = (
                "experiment_1_concurrent_8_process_race",
                "experiment_2_crash_recovery_matrix",
                "experiment_3_sqlite_wal_and_sidecar_restore",
            )
            for sec in required_sections:
                if sec not in gauntlet or not isinstance(gauntlet[sec], dict):
                    errors.append(f"INCOMPLETE_EVIDENCE_MISSING_EXPERIMENT:{sec}")
            for top_sec in ("live_8_process_race", "key_rotation_across_restart"):
                if top_sec not in pkg or not isinstance(pkg[top_sec], dict):
                    errors.append(f"INCOMPLETE_EVIDENCE_MISSING_SECTION:{top_sec}")
            race = pkg.get("live_8_process_race") or {}
            if int((race.get("ledger_after") or {}).get("consumed_count", 0)) < 1:
                errors.append("LEDGER_TRUNCATION_OR_INCOMPLETE:consumed_count<1")

    return {
        "schema": "xoras.standalone_minimal_verifier.v1",
        "verdict": "STANDALONE_VERIFIED" if not errors else "STANDALONE_REJECTED",
        "errors": errors,
    }


def verify_standalone(
    *,
    envelope: Any,
    dart_root: Path,
    witness_log_path: Optional[Path] = None,
    expected_notary_spki_sha256: Optional[str] = None,
    require_native_ct: Optional[bool] = None,
    native_lib_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Zero-import standalone verification of a DART-Notary handoff envelope against live disk state."""
    errors: List[str] = []
    root = Path(dart_root)
    claim = envelope.dart_claim
    att = envelope.notary_attestation

    if expected_notary_spki_sha256 is not None:
        if not att.attestation_spki_sha256 or not _ct_equal_str(
            att.attestation_spki_sha256,
            expected_notary_spki_sha256,
            require_native=require_native_ct,
            native_lib_path=native_lib_path,
        ):
            errors.append("STANDALONE_NOTARY_SPKI_MISMATCH")

    pub_pem = getattr(att, "attestation_pubkey_pem", None)
    if att.attestation_spki_sha256 and att.attestation_sig_hex and pub_pem:
        try:
            pub_pem_bytes = pub_pem.encode("utf-8")
            pub = serialization.load_pem_public_key(pub_pem_bytes)
            spki = hashlib.sha256(
                pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            ).hexdigest()
            if not _ct_equal_str(spki, att.attestation_spki_sha256, require_native=require_native_ct, native_lib_path=native_lib_path):
                errors.append("STANDALONE_PUBKEY_SPKI_MISMATCH")
            pub.verify(bytes.fromhex(att.attestation_sig_hex), _canonical(att.signing_payload()))  # type: ignore[arg-type]
        except Exception as exc:
            errors.append(f"STANDALONE_ATTESTATION_SIG_INVALID:{type(exc).__name__}")

    if witness_log_path is not None and not Path(witness_log_path).is_file():
        errors.append("STANDALONE_WITNESS_LOG_MISSING")

    if claim.restoration_outcome == "RESTORED_IN_SCOPE":
        if not claim.checkpoint_id:
            errors.append("STANDALONE_MISSING_CHECKPOINT_ID")
        else:
            cp_dir = root / "checkpoints" / claim.checkpoint_id
            if not cp_dir.is_dir():
                errors.append(f"STANDALONE_CHECKPOINT_MISSING:{claim.checkpoint_id}")
            else:
                scope_files = (
                    claim.recovery_scope.included_resources
                    if (claim.recovery_scope and claim.recovery_scope.included_resources)
                    else ["state.json", "wal.jsonl"]
                )
                for fname in scope_files:
                    live_f = root / fname
                    cp_f = cp_dir / fname
                    if live_f.is_symlink() or cp_f.is_symlink():
                        errors.append(f"STANDALONE_SYMLINK_REJECTED:{fname}")
                        continue
                    if not live_f.is_file() or not cp_f.is_file():
                        errors.append(f"STANDALONE_FILE_MISSING:{fname}")
                        continue
                    if not _ct_equal_str(
                        _sha256_file(live_f),
                        _sha256_file(cp_f),
                        require_native=require_native_ct,
                        native_lib_path=native_lib_path,
                    ):
                        errors.append(f"STANDALONE_STATE_DIVERGENCE:{fname}")

    return {
        "schema": "xoras.standalone_minimal_verifier.v1",
        "verdict": "STANDALONE_VERIFIED" if not errors else "STANDALONE_REJECTED",
        "errors": errors,
    }
