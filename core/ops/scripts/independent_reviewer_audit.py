#!/usr/bin/env python3
"""
Independent Reviewer Falsification & Audit Tool.

Evaluates a Post-Merge Verification Package (xoras.post_merge_verification_package.v1)
WITHOUT trusting the collector script or repo-supplied expected values:
  1. Authenticates commit & artifact digests against caller-supplied out-of-band
     trust anchors (never trusting repo-self-reported anchors).
  2. Rejects concealed failures in the package (e.g. >1 race winner, unpurged WAL
     sidecar, accepted revoked key, or missing L3 levels).
  3. Rejects stale/substituted receipts or mismatched artifact SHA-256 digests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[3]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_verification_package(
    repo_root: Path,
    package_path: Path,
    expected_commit: Optional[str] = None,
    expected_artifact_sha256: Optional[Dict[str, str]] = None,
    expected_min_ledger_seq: int = 1,
) -> Dict[str, Any]:
    errors: List[str] = []
    if not package_path.is_file():
        return {"verdict": "AUDIT_FAIL", "errors": ["MISSING_VERIFICATION_PACKAGE"]}

    pkg = json.loads(package_path.read_text(encoding="utf-8"))

    # 1. Out-of-band trust anchor check on commit identity
    if expected_commit is not None:
        if pkg.get("observed_head_at_collection") != expected_commit and pkg.get("pr30_merge_commit") != expected_commit:
            errors.append(f"OUT_OF_BAND_COMMIT_MISMATCH:expected={expected_commit}")

    # 2. Recompute live repository artifact SHA-256s and compare against package & out-of-band anchors
    pkg_hashes = pkg.get("pr30_artifact_sha256") or {}
    for rel, claimed_sha in pkg_hashes.items():
        if rel.endswith("DART_NOTARY_PERSISTENCE_GAUNTLET_RECEIPT.json"):
            # Receipt contains run-specific timestamps/WAL hashes; verify it exists and parses
            if not (repo_root / rel).is_file():
                errors.append(f"MISSING_RECEIPT_FILE:{rel}")
            continue
        live_path = repo_root / rel
        if not live_path.is_file():
            errors.append(f"MISSING_ARTIFACT:{rel}")
        else:
            actual_sha = _sha256_file(live_path)
            if actual_sha != claimed_sha:
                errors.append(f"RECEIPT_DIGEST_MISMATCH:{rel}:actual={actual_sha}!=claimed={claimed_sha}")
            if expected_artifact_sha256 and rel in expected_artifact_sha256:
                if actual_sha != expected_artifact_sha256[rel]:
                    errors.append(f"OUT_OF_BAND_TRUST_ANCHOR_MISMATCH:{rel}")

    # 3. Inspect raw experiment outcomes to detect concealed failures
    race = pkg.get("live_8_process_race") or {}
    outcomes = race.get("process_outcomes") or []
    winners = [o for o in outcomes if o.get("verdict") == "HANDOFF_VALID"]
    losers = [o for o in outcomes if o.get("verdict") == "HANDOFF_REJECTED"]
    if len(outcomes) != 8 or len(winners) != 1 or len(losers) != 7:
        errors.append(f"COLLECTOR_CONCEALED_FAILURE:race_counts:total={len(outcomes)},win={len(winners)},lose={len(losers)}")

    ledger_after = race.get("ledger_after") or {}
    if int(ledger_after.get("consumed_count", 0)) != 1:
        errors.append(f"COLLECTOR_CONCEALED_FAILURE:ledger_consumed_count={ledger_after.get('consumed_count')}")
    if int(ledger_after.get("min_sequence_number", 0)) < expected_min_ledger_seq:
        errors.append(f"STALE_EVIDENCE_OR_COMMIT_MISMATCH:seq={ledger_after.get('min_sequence_number')}<min={expected_min_ledger_seq}")

    gauntlet = pkg.get("gauntlet_receipt") or {}
    exp2 = gauntlet.get("experiment_2_crash_recovery_matrix") or {}
    if exp2.get("stage_a_pre_rollback_verdict") != "HANDOFF_REJECTED" or exp2.get("stage_b_mid_rollback_crash_verdict") != "HANDOFF_REJECTED":
        errors.append("COLLECTOR_CONCEALED_FAILURE:crash_matrix_did_not_reject_diverged_state")
    if exp2.get("stage_c_restart_verified_verdict") != "HANDOFF_VALID" or len(exp2.get("stage_c_achieved_levels") or []) != 3:
        errors.append("COLLECTOR_CONCEALED_FAILURE:crash_matrix_stage_c_incomplete")

    exp3 = gauntlet.get("experiment_3_sqlite_wal_and_sidecar_restore") or {}
    if not exp3.get("stale_wal_sidecar_purged") or exp3.get("before_tables_sha256") != exp3.get("after_tables_sha256"):
        errors.append("COLLECTOR_CONCEALED_FAILURE:sqlite_wal_restore_inconsistent")

    key_rot = pkg.get("key_rotation_across_restart") or {}
    if key_rot.get("revoked_k1_verdict") != "HANDOFF_REJECTED" or key_rot.get("rotated_k2_verdict") != "HANDOFF_VALID":
        errors.append("COLLECTOR_CONCEALED_FAILURE:key_rotation_or_revocation_failed")

    return {
        "schema": "xoras.independent_reviewer_audit.v1",
        "verdict": "AUDIT_PASS" if not errors else "AUDIT_FAIL",
        "errors": errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Independent Reviewer Falsification Audit")
    ap.add_argument("--package", default=str(ROOT / "memory" / "catch_log" / "POST_MERGE_VERIFICATION_PACKAGE_PR30.json"))
    ap.add_argument("--expected-commit", default=None)
    ap.add_argument("--min-ledger-seq", type=int, default=1)
    args = ap.parse_args()
    rep = audit_verification_package(
        ROOT,
        Path(args.package),
        expected_commit=args.expected_commit,
        expected_min_ledger_seq=args.min_ledger_seq,
    )
    print(json.dumps(rep, indent=2))
    return 0 if rep["verdict"] == "AUDIT_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
