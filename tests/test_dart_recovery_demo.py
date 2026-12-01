#!/usr/bin/env python3
"""
Acceptance & Negative Falsification Tests for core/ops/scripts/dart_recovery_demo.py.

Verifies:
  1. End-to-end demo: 15/15 PR #35 baseline artifacts verified, SIGKILL (-9),
     pre-restore rejection, post-restore fresh signed attestation, and
     standalone verifier validation.
  2. Negative falsification probes: modified receipt/attestation, wrong checkpoint,
     altered state digest, stale nonce, and incorrect baseline commit.
"""

from __future__ import annotations

import hashlib
import json
import signal
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

from core.memory.dart_db import DartDb  # noqa: E402
import agent_notary_adapter as ana  # noqa: E402
import dart_notary_contract as dnc  # noqa: E402
import dart_recovery_demo as drd  # noqa: E402
import standalone_minimal_verifier as smv  # noqa: E402


class DartRecoveryDemoTests(unittest.TestCase):
    def test_end_to_end_dart_recovery_demo(self) -> None:
        res = drd.run_demo()
        self.assertEqual(res["baseline_artifacts_verified"], "15/15")
        self.assertEqual(res["stage_2_lifo_recalled_seqs"], sorted(res["stage_2_recorded_seqs"], reverse=True))
        self.assertEqual(res["stage_3_sigkill_returncode"], -signal.SIGKILL)
        self.assertTrue(res["stage_3_wal_sidecar_present_before_rollback"])
        self.assertEqual(res["stage_3_pre_restore_handoff_verdict"], "HANDOFF_REJECTED")
        self.assertFalse(res["stage_4_wal_sidecar_present_after_rollback"])
        self.assertTrue(res["stage_4_sqlite_table_schema_row_equivalence"])
        self.assertTrue(res["stage_5_post_restore_attestation_signed_after_rollback"])
        self.assertEqual(res["stage_5_post_restore_handoff_verdict"], "HANDOFF_VALID")
        self.assertEqual(len(res["stage_5_achieved_levels"]), 3)
        self.assertEqual(res["stage_5_ledger_state"]["consumed_count"], 1)
        self.assertEqual(res["stage_5_standalone_verifier_verdict"], "STANDALONE_VERIFIED")

    def test_negative_falsification_probes_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_root = tmp / "db"
            db = DartDb(root=db_root)
            db.record(agent_id=1, action_hash=0x1, state_flags=0, payload_data=b"seed", lattice="PUBLIC")
            cp = db.checkpoint("cp-1", promote_sovereign=False)
            scope = dnc.RecoveryScope(scope_id="s", included_resources=["state.json", "wal.jsonl"])

            w_log = tmp / "w.jsonl"
            ana.OutOfProcessWitness(w_log).run_witnessed_subprocess([sys.executable, "-c", "print(1)"], tool_name="t")
            notary_key = ed25519.Ed25519PrivateKey.generate()
            notary_spki = hashlib.sha256(
                notary_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            ).hexdigest()
            reg = dnc.KeyTrustRegistry()
            reg.activate(notary_spki)
            ledger = dnc.HandoffLedger(tmp / "ledger.sqlite")

            claim = dnc.DartRecordClaim.from_dart_db(
                db,
                transition_id="tx-neg",
                checkpoint_meta=cp,
                recovery_scope=scope,
                restoration_outcome="RESTORED_IN_SCOPE",
                restored_resources=["state.json", "wal.jsonl"],
            )
            att = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim, witness_log_path=w_log, attestation_key=notary_key
            )

            # 1. Modified receipt / attestation signature
            bad_att = replace(att, attestation_sig_hex="00" * 64)
            r_mod = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, bad_att),
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=notary_spki,
                key_registry=reg,
            )
            self.assertEqual(r_mod["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("NOTARY_ATTESTATION_PROVENANCE_INVALID" in e for e in r_mod["errors"]))

            # 2. Wrong checkpoint
            bad_cp_claim = replace(claim, checkpoint_id="nonexistent-cp")
            r_cp = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", bad_cp_claim, att),
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=notary_spki,
                key_registry=reg,
            )
            self.assertEqual(r_cp["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("DART_UNKNOWN_CHECKPOINT" in e for e in r_cp["errors"]))

            # 3. Altered state digest (live state.json diverges from checkpoint)
            saved_state = (db_root / "state.json").read_bytes()
            (db_root / "state.json").write_bytes(saved_state + b" ")
            r_div = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att),
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=notary_spki,
                key_registry=reg,
            )
            self.assertEqual(r_div["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("RESTORATION_STATE_DIVERGENCE" in e for e in r_div["errors"]))
            (db_root / "state.json").write_bytes(saved_state)

            # 4. Stale nonce (first pass consumes nonce, second pass with same nonce is rejected)
            r_ok = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att),
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=notary_spki,
                key_registry=reg,
                ledger=ledger,
            )
            self.assertEqual(r_ok["verdict"], "HANDOFF_VALID")
            r_stale = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att),
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=notary_spki,
                key_registry=reg,
                ledger=ledger,
            )
            self.assertEqual(r_stale["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("HANDOFF_REPLAY_DETECTED" in e for e in r_stale["errors"]))

            # 5. Incorrect baseline commit in standalone verifier
            auth_key = ed25519.Ed25519PrivateKey.generate()
            auth_spki = hashlib.sha256(
                auth_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            ).hexdigest()
            bad_manifest = smv.sign_trust_anchor_manifest({"anchor_epoch": 1, "expected_commit": "0" * 40}, auth_key)
            r_bad_commit = smv.verify_independently(ROOT, bad_manifest, auth_spki, require_full_history=False)
            self.assertEqual(r_bad_commit["verdict"], "STANDALONE_REJECTED")
            self.assertTrue(any("GIT_COMMIT_MISMATCH" in e for e in r_bad_commit["errors"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
