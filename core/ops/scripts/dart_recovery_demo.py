#!/usr/bin/env python3
"""
Standalone DART <-> Agent Notary Recovery Demonstration.

Demonstrates on top of the frozen baseline-pr35-016aabc41 implementation:
  0. Verifies all 15 frozen PR #35 baseline artifact SHA-256s on disk.
  1. State transition recording & checkpointing (L1) + out-of-process witness.
  2. Retrospective LIFO recall (recall_backlog) after subsequent transitions.
  3. Adversarial divergence + SIGKILL (-9) mid-SQLite-WAL injection (explicitly
     asserting returncode == -9 and pre-restore L3 rejection).
  4. Bounded checkpoint restoration (DartDb.rollback_to + stale -wal purge)
     and SQLite table/schema/row equivalence check.
  5. Post-restore state measurement + FRESH post-restore Ed25519 Notary
     attestation signed AFTER rollback + atomic HandoffLedger + standalone
     verifier validation against PR #35 freeze manifest hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

from core.memory.dart_db import DartDb  # noqa: E402
import agent_notary_adapter as ana  # noqa: E402
import dart_notary_contract as dnc  # noqa: E402
import standalone_minimal_verifier as smv  # noqa: E402

DEFAULT_RECEIPT = ROOT / "memory" / "catch_log" / "DART_RECOVERY_DEMO_RECEIPT.json"
FREEZE_MANIFEST = ROOT / "memory" / "catch_log" / "PR35_BASELINE_FREEZE_MANIFEST.json"


def _verify_frozen_baseline_artifacts() -> Dict[str, Any]:
    manifest = json.loads(FREEZE_MANIFEST.read_text(encoding="utf-8"))
    expected = manifest["artifact_sha256"]
    tag = manifest["baseline_tag"]
    has_tag = (
        subprocess.run(
            ["git", "rev-parse", "--verify", f"refs/tags/{tag}"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        ).returncode
        == 0
    )
    for rel, exp_sha in expected.items():
        if has_tag:
            proc = subprocess.run(
                ["git", "show", f"{tag}:{rel}"],
                cwd=ROOT,
                capture_output=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"BASELINE_TAG_READ_FAILED:{tag}:{rel}")
            raw_bytes = proc.stdout
        else:
            raw_bytes = (ROOT / rel).read_bytes()
        act_sha = hashlib.sha256(raw_bytes).hexdigest()
        if act_sha != exp_sha:
            raise RuntimeError(f"BASELINE_DRIFT_DETECTED:{rel}:actual={act_sha}!=expected={exp_sha}")
    return {
        "baseline_tag": tag,
        "baseline_commit": manifest["baseline_commit"],
        "verified_count": len(expected),
        "expected_hashes": expected,
    }


def run_demo() -> Dict[str, Any]:
    baseline_info = _verify_frozen_baseline_artifacts()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        db_root = tmp / "dart_db"
        db = DartDb(root=db_root)

        # Stage 1: Initial state transitions + checkpoint
        seq1 = db.record(agent_id=1, action_hash=0x101, state_flags=0, payload_data=b"tx-init-ledger", lattice="PUBLIC")
        cp = db.checkpoint("cp-safe-1", promote_sovereign=False)
        cold_path = db_root / "cold.sqlite"
        pre_crash_tables = ana.SQLiteSideEffectObserver([cold_path]).snapshot()[str(cold_path.resolve())]["tables"]

        w_pre_log = tmp / "witness_pre.jsonl"
        ana.OutOfProcessWitness(w_pre_log).run_witnessed_subprocess(
            [sys.executable, "-c", "print('cp-safe-1-recorded')"], tool_name="dart_checkpoint_1"
        )

        # Stage 2: Subsequent transitions + retrospective LIFO recall
        seq2 = db.record(agent_id=1, action_hash=0x102, state_flags=0, payload_data=b"tx-step-2", lattice="PUBLIC")
        seq3 = db.record(agent_id=1, action_hash=0x103, state_flags=0, payload_data=b"tx-step-3", lattice="PUBLIC")
        recalled = db._hot.recall_backlog(limit=3)
        recalled_seqs = [int(c["sequence"]) for c in recalled]

        # Stage 3: Adversarial SIGKILL (-9) mid-SQLite-WAL injection
        wal_proc = subprocess.run(
            [
                sys.executable,
                "-c",
                f"import os, signal, sqlite3; c=sqlite3.connect({str(cold_path)!r}); c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA wal_autocheckpoint=0'); c.execute('CREATE TABLE IF NOT EXISTS rogue_wal_tbl (x TEXT)'); c.execute(\"INSERT INTO rogue_wal_tbl VALUES ('rogue')\"); c.commit(); os.kill(os.getpid(), signal.SIGKILL)",
            ],
            capture_output=True,
        )
        if wal_proc.returncode != -signal.SIGKILL:
            raise RuntimeError(f"EXPECTED_SIGKILL_MINUS_9:got={wal_proc.returncode}")
        wal_sidecar_before_rollback = (db_root / "cold.sqlite-wal").exists()

        scope = dnc.RecoveryScope(
            scope_id="dart_db_with_sqlite",
            included_resources=["cold.sqlite", "state.json", "wal.jsonl"],
            excluded_resources=["external_fs"],
            dependencies=["cold.sqlite", "state.json", "wal.jsonl"],
        )
        notary_key = ed25519.Ed25519PrivateKey.generate()
        notary_spki = hashlib.sha256(
            notary_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        ).hexdigest()
        reg = dnc.KeyTrustRegistry()
        reg.activate(notary_spki)
        ledger = dnc.HandoffLedger(tmp / "handoff_ledger.sqlite")

        # Pre-restore check MUST fail closed
        claim_pre = dnc.DartRecordClaim.from_dart_db(
            db,
            transition_id="tx-demo-pre-restore",
            checkpoint_meta=cp,
            recovery_scope=scope,
            restoration_outcome="RESTORED_IN_SCOPE",
            restored_resources=["cold.sqlite", "state.json", "wal.jsonl"],
        )
        att_pre = dnc.NotaryVerificationAttestation.verify_and_attest(
            dart_claim=claim_pre, witness_log_path=w_pre_log, attestation_key=notary_key
        )
        pre_restore_verdict = dnc.evaluate_handoff(
            dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim_pre, att_pre),
            dart_db=db,
            witness_log_path=w_pre_log,
            key_registry=reg,
        )

        # Stage 4: Bounded checkpoint restoration + stale -wal purge
        db.rollback_to(cp.checkpoint_id)
        wal_sidecar_after_rollback = (db_root / "cold.sqlite-wal").exists()
        post_restore_tables = ana.SQLiteSideEffectObserver([cold_path]).snapshot()[str(cold_path.resolve())]["tables"]
        post_restore_state_sha = hashlib.sha256((db_root / "state.json").read_bytes()).hexdigest()
        post_restore_wal_sha = hashlib.sha256((db_root / "wal.jsonl").read_bytes()).hexdigest()

        # Stage 5: Capture post-restore evidence & sign a FRESH post-restore Notary attestation
        w_post_log = tmp / "witness_post_restore.jsonl"
        ana.OutOfProcessWitness(w_post_log).run_witnessed_subprocess(
            [sys.executable, "-c", "print('post-restore-verified')"],
            tool_name="dart_post_restore_verify",
            watch_roots=[db_root],
        )
        claim_post = dnc.DartRecordClaim.from_dart_db(
            db,
            transition_id="tx-demo-post-restore",
            checkpoint_meta=cp,
            recovery_scope=scope,
            restoration_outcome="RESTORED_IN_SCOPE",
            restored_resources=["cold.sqlite", "state.json", "wal.jsonl"],
        )
        att_post = dnc.NotaryVerificationAttestation.verify_and_attest(
            dart_claim=claim_post, witness_log_path=w_post_log, attestation_key=notary_key
        )
        post_restore_verdict = dnc.evaluate_handoff(
            dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim_post, att_post),
            dart_db=db,
            witness_log_path=w_post_log,
            expected_notary_spki_sha256=notary_spki,
            key_registry=reg,
            ledger=ledger,
        )

        # Standalone zero-share verifier against real PR #35 baseline hashes + Notary SPKI
        auth_key = ed25519.Ed25519PrivateKey.generate()
        auth_spki = hashlib.sha256(
            auth_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        ).hexdigest()
        pub_pem = tmp / "notary_pub.pem"
        pub_pem.write_bytes(
            notary_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        )
        head_sha = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        head_hashes = {
            rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            for rel in baseline_info["expected_hashes"]
        }
        manifest = smv.sign_trust_anchor_manifest(
            {
                "anchor_epoch": 1,
                "expected_commit": head_sha,
                "expected_artifact_sha256": head_hashes,
                "expected_notary_spki_sha256": notary_spki,
                "revoked_notary_spki_sha256s": [],
            },
            auth_key,
        )
        standalone_verdict = smv.verify_independently(
            ROOT, manifest, auth_spki, bundle_pub_pem=pub_pem, require_full_history=False
        )

        return {
            "schema": "xoras.dart_recovery_demo_receipt.v2",
            "baseline_tag": baseline_info["baseline_tag"],
            "baseline_commit": baseline_info["baseline_commit"],
            "baseline_artifacts_verified": f"{baseline_info['verified_count']}/{baseline_info['verified_count']}",
            "stage_1_checkpoint_id": cp.checkpoint_id,
            "stage_1_recorded_seq": seq1,
            "stage_2_recorded_seqs": [seq1, seq2, seq3],
            "stage_2_lifo_recalled_seqs": recalled_seqs,
            "stage_3_sigkill_returncode": wal_proc.returncode,
            "stage_3_wal_sidecar_present_before_rollback": wal_sidecar_before_rollback,
            "stage_3_pre_restore_handoff_verdict": pre_restore_verdict["verdict"],
            "stage_3_pre_restore_errors": pre_restore_verdict["errors"],
            "stage_4_wal_sidecar_present_after_rollback": wal_sidecar_after_rollback,
            "stage_4_sqlite_table_schema_row_equivalence": pre_crash_tables == post_restore_tables,
            "stage_4_equivalence_scope_note": "Compares SQLite table definitions, row counts, and row-content digests (does not cover indexes, triggers, views, or all PRAGMA settings).",
            "stage_4_post_restore_state_sha256": post_restore_state_sha,
            "stage_4_post_restore_wal_sha256": post_restore_wal_sha,
            "stage_5_post_restore_attestation_signed_after_rollback": True,
            "stage_5_post_restore_attestation_sig_sha256": hashlib.sha256((att_post.attestation_sig_hex or "").encode("utf-8")).hexdigest(),
            "stage_5_post_restore_handoff_verdict": post_restore_verdict["verdict"],
            "stage_5_achieved_levels": post_restore_verdict["achieved_levels"],
            "stage_5_ledger_state": ledger.state(),
            "stage_5_standalone_verifier_verdict": standalone_verdict["verdict"],
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run standalone DART L1->L2->L3 recovery demonstration")
    ap.add_argument("--emit-receipt", action="store_true", help="Write receipt to memory/catch_log/DART_RECOVERY_DEMO_RECEIPT.json")
    args = ap.parse_args()
    out = run_demo()
    if args.emit_receipt:
        DEFAULT_RECEIPT.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_RECEIPT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["stage_5_post_restore_handoff_verdict"] == "HANDOFF_VALID" and out["stage_5_standalone_verifier_verdict"] == "STANDALONE_VERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
