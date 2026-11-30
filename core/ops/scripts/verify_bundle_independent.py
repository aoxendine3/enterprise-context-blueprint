#!/usr/bin/env python3
"""
Independent Offline CLI Verifier for Agent Notary Evidence Bundles.

Verifies `evidence-bundle.json` completely outside the browser cockpit's
JavaScript runtime:
  1. Rejects malformed, non-finite (NaN/Infinity), or duplicate-key JSON.
  2. Recomputes canonical unsigned JSON bytes + SHA-256 manifest digest.
  3. Verifies the detached Ed25519 signature against `identity/cockpit_bundle_pub.pem`
     (or `--pub-pem`) and pins its SPKI SHA-256 trust-anchor fingerprint.
  4. Checks record and artifact completeness (no deleted/omitted/duplicate IDs).
  5. Recomputes SHA-256 for every shipped artifact payload in `bundle["artifacts"]`.

Exits 0 ONLY when every cryptographic and completeness invariant holds.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BUNDLE = ROOT / "workspaces" / "telemetry_cockpit" / "dist" / "evidence-bundle.json"
DEFAULT_PUB_PEM = ROOT / "identity" / "cockpit_bundle_pub.pem"
DEFAULT_SPKI_SHA256 = "2aee557b124bca5558ea4d2da6570de9efdb43ef74bdc4079b8a26990f022db3"
EXCLUDED_KEYS = ("manifest", "bundle_id", "signature")
MAX_BUNDLE_BYTES = 50 * 1024 * 1024  # 50 MiB DoS cap


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _no_dup_pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"DUPLICATE_JSON_KEY:{k}")
        out[k] = v
    return out


def _reject_const(val: str) -> Any:
    raise ValueError(f"NON_STANDARD_JSON_CONSTANT:{val}")


def _strict_json_loads(raw: str) -> Dict[str, Any]:
    parsed = json.loads(raw, object_pairs_hook=_no_dup_pairs, parse_constant=_reject_const)
    if not isinstance(parsed, dict):
        raise ValueError("TOP_LEVEL_JSON_NOT_OBJECT")
    return parsed


def verify_bundle(
    bundle_path: Path,
    pub_pem_path: Path,
    expected_spki_sha256: Optional[str] = DEFAULT_SPKI_SHA256,
) -> Dict[str, Any]:
    errors: List[str] = []
    try:
        if not bundle_path.is_file():
            raise FileNotFoundError(f"MISSING_BUNDLE:{bundle_path}")
        if bundle_path.stat().st_size > MAX_BUNDLE_BYTES:
            raise ValueError(f"BUNDLE_EXCEEDS_MAX_BYTES:{bundle_path.stat().st_size}")
        bundle = _strict_json_loads(bundle_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "schema": "xoras.independent_bundle_verifier.v2",
            "verdict": "INDEPENDENT_BUNDLE_FAIL",
            "bundle_id": None,
            "build_seq": None,
            "records_verified": 0,
            "artifacts_recomputed": 0,
            "public_key_spki_b64": "",
            "spki_sha256": "",
            "errors": [f"JSON_PARSE_ERROR:{exc}"],
        }

    manifest = bundle.get("manifest") or {}
    sig = bundle.get("signature") or {}

    unsigned = {k: v for k, v in bundle.items() if k not in EXCLUDED_KEYS}
    raw_unsigned = _canonical(unsigned)
    computed_digest = hashlib.sha256(raw_unsigned).hexdigest()

    if computed_digest != manifest.get("digest"):
        errors.append("MANIFEST_DIGEST_MISMATCH")
    if computed_digest != bundle.get("bundle_id"):
        errors.append("BUNDLE_ID_MISMATCH")

    # Independent Ed25519 + trust-anchor SPKI SHA-256 verification
    spki_b64 = ""
    spki_sha256 = ""
    try:
        pub = serialization.load_pem_public_key(pub_pem_path.read_bytes())
        if not isinstance(pub, ed25519.Ed25519PublicKey):
            errors.append("PUBLIC_KEY_NOT_ED25519")
        else:
            der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            spki_b64 = base64.b64encode(der).decode("ascii")
            spki_sha256 = hashlib.sha256(der).hexdigest()
            if expected_spki_sha256 and spki_sha256 != expected_spki_sha256:
                errors.append(f"SPKI_FINGERPRINT_MISMATCH:{spki_sha256}")
            sig_hex = sig.get("value") or ""
            if sig.get("algorithm") != "Ed25519" or not sig_hex:
                errors.append("MISSING_ED25519_SIGNATURE")
            else:
                pub.verify(bytes.fromhex(sig_hex), raw_unsigned)
    except Exception as exc:
        errors.append(f"BAD_SIGNATURE:{type(exc).__name__}")

    # Record completeness & uniqueness
    records = bundle.get("records") or []
    if not records:
        errors.append("NO_RECORDS_IN_BUNDLE")
    declared_count = manifest.get("record_count")
    if declared_count is not None and len(records) != declared_count:
        errors.append(f"RECORD_COUNT_MISMATCH:{len(records)}!={declared_count}")

    seen_ids = set()
    dup_ids = 0
    for rec in records:
        eid = rec.get("evidence_id")
        if not eid or eid in seen_ids:
            dup_ids += 1
        seen_ids.add(eid)
    if dup_ids:
        errors.append(f"DUPLICATE_OR_MISSING_EVIDENCE_IDS:{dup_ids}")

    # Shipped artifact bytes SHA-256 recomputation
    artifacts = bundle.get("artifacts") or []
    art_list = list(artifacts.values()) if isinstance(artifacts, dict) else list(artifacts)
    artifacts_checked = 0
    for art in art_list:
        b64 = art.get("bytes_b64")
        expected_sha = art.get("sha256_at_export") or art.get("sha256")
        if b64 is not None and expected_sha:
            artifacts_checked += 1
            got_sha = hashlib.sha256(base64.b64decode(b64)).hexdigest()
            if got_sha != expected_sha:
                errors.append(f"ARTIFACT_DIGEST_MISMATCH:{art.get('path') or art.get('artifact_id')}")
    if artifacts_checked == 0:
        errors.append("NO_ARTIFACTS_SHIPPED")

    verdict = "INDEPENDENT_BUNDLE_VERIFIED" if not errors else "INDEPENDENT_BUNDLE_FAIL"
    return {
        "schema": "xoras.independent_bundle_verifier.v2",
        "verdict": verdict,
        "bundle_id": computed_digest,
        "build_seq": manifest.get("build_seq"),
        "records_verified": len(records),
        "artifacts_recomputed": artifacts_checked,
        "public_key_spki_b64": spki_b64,
        "spki_sha256": spki_sha256,
        "errors": errors,
    }


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    parser.add_argument("--pub-pem", default=str(DEFAULT_PUB_PEM))
    parser.add_argument("--expected-spki-sha256", default=DEFAULT_SPKI_SHA256)
    args = parser.parse_args(argv)
    res = verify_bundle(Path(args.bundle), Path(args.pub_pem), args.expected_spki_sha256 or None)
    print(json.dumps(res, indent=2))
    return 0 if res["verdict"] == "INDEPENDENT_BUNDLE_VERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
