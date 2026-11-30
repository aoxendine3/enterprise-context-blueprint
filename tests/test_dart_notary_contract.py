#!/usr/bin/env python3
"""
Tests for the Typed DART <-> Agent Notary Handoff Contract.

Verifies:
  1. Non-cumulative 3-level state assurance separation:
     - L1 Recorded does NOT imply L2 Verified or L3 Restored.
     - L2 Verified does NOT imply L3 Restored.
     - L3 Restored requires L1 + L2 + bounded recovery_scope + RESTORED_IN_SCOPE.
  2. Strict field ownership & anti-self-certification:
     - Self-certified notary_verdict without verifiable artifacts is rejected.
     - Restore without defined recovery_scope is rejected.
     - Sequence mismatch against DartDb is rejected.
     - Tampered witness log fails closed and blocks L2/L3.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))

from core.memory.dart_db import DartDb  # noqa: E402
import agent_notary_adapter as ana  # noqa: E402
import dart_notary_contract as dnc  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "DART_NOTARY_CONTRACT_RECEIPT.json"


class DartNotaryContractTests(unittest.TestCase):
    def test_non_cumulative_3_levels_and_emit_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db = DartDb(root=tmp / "dart_db")
            db.record(agent_id=1, action_hash=0x101, state_flags=0, payload_data=b"seed", lattice="PUBLIC")
            cp = db.checkpoint("safe-point-1", promote_sovereign=False)

            # Level 1 only (Recorded, Unverified, Restore Not Attempted)
            claim_l1 = dnc.DartRecordClaim.from_dart_db(
                db, transition_id="tx-001", checkpoint_meta=cp, restoration_outcome="NOT_ATTEMPTED"
            )
            att_unknown = dnc.NotaryVerificationAttestation.verify_and_attest()
            env_l1 = dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", claim_l1, att_unknown)
            v_l1 = dnc.evaluate_handoff(env_l1, dart_db=db)
            self.assertEqual(v_l1["verdict"], "HANDOFF_VALID")
            self.assertEqual(v_l1["achieved_levels"], [dnc.STATE_ASSURANCE_LEVELS["L1"]])

            # Level 2 (Recorded + Notary Verified, Restore Still Not Attempted)
            w_log = tmp / "witness.jsonl"
            w = ana.OutOfProcessWitness(w_log)
            w.run_witnessed_subprocess([sys.executable, "-c", "print('verified')"], tool_name="dart_op")
            att_l2 = dnc.NotaryVerificationAttestation.verify_and_attest(witness_log_path=w_log)
            env_l2 = dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", claim_l1, att_l2)
            v_l2 = dnc.evaluate_handoff(env_l2, dart_db=db, witness_log_path=w_log)
            self.assertEqual(v_l2["verdict"], "HANDOFF_VALID")
            self.assertEqual(
                v_l2["achieved_levels"],
                [dnc.STATE_ASSURANCE_LEVELS["L1"], dnc.STATE_ASSURANCE_LEVELS["L2"]],
            )

            # Level 3 (Recorded + Notary Verified + Bounded Rollback Restored In Scope)
            db.record(agent_id=1, action_hash=0x102, state_flags=0, payload_data=b"after_cp", lattice="PUBLIC")
            db.rollback_to(cp.checkpoint_id)
            claim_l3 = dnc.DartRecordClaim.from_dart_db(
                db,
                transition_id="tx-001-restore",
                checkpoint_meta=cp,
                recovery_scope="dart_db_durable_files_only",
                restoration_outcome="RESTORED_IN_SCOPE",
            )
            env_l3 = dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", claim_l3, att_l2)
            v_l3 = dnc.evaluate_handoff(env_l3, dart_db=db, witness_log_path=w_log)
            self.assertEqual(v_l3["verdict"], "HANDOFF_VALID")
            self.assertEqual(
                v_l3["achieved_levels"],
                [
                    dnc.STATE_ASSURANCE_LEVELS["L1"],
                    dnc.STATE_ASSURANCE_LEVELS["L2"],
                    dnc.STATE_ASSURANCE_LEVELS["L3"],
                ],
            )

            receipt = {
                "schema": "xoras.dart_notary_contract_receipt.v1",
                "field_ownership": dnc.FIELD_OWNERSHIP,
                "level_1_only": v_l1,
                "level_2_only": v_l2,
                "level_3_bounded_restore": v_l3,
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    def test_self_certification_and_ownership_violations_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db = DartDb(root=tmp / "dart_db")
            db.record(agent_id=1, action_hash=0x101, state_flags=0, payload_data=b"seed", lattice="PUBLIC")
            cp = db.checkpoint("cp-1", promote_sovereign=False)
            claim = dnc.DartRecordClaim.from_dart_db(db, transition_id="tx-sec", checkpoint_meta=cp)

            # 1. Self-certification without verifiable artifacts
            forged_att = dnc.NotaryVerificationAttestation(notary_verdict="VERIFIED", witness_verdict="WITNESS_LOG_VERIFIED")
            v_forged = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", claim, forged_att),
                dart_db=db,
            )
            self.assertEqual(v_forged["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("NOTARY_SELF_CERTIFICATION_REJECTED" in e for e in v_forged["errors"]))
            self.assertNotIn(dnc.STATE_ASSURANCE_LEVELS["L2"], v_forged["achieved_levels"])

            # 2. Restore claimed without defined recovery_scope
            bad_restore = dnc.DartRecordClaim.from_dart_db(
                db, transition_id="tx-bad-scope", checkpoint_meta=cp, recovery_scope="none", restoration_outcome="RESTORED_IN_SCOPE"
            )
            v_bad_scope = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", bad_restore, dnc.NotaryVerificationAttestation()),
                dart_db=db,
            )
            self.assertEqual(v_bad_scope["verdict"], "HANDOFF_REJECTED")
            self.assertIn("DART_RESTORE_WITHOUT_DEFINED_SCOPE", v_bad_scope["errors"])

            # 3. DART sequence exceeds live DartDb
            bad_seq = dnc.DartRecordClaim(
                transition_id="tx-future",
                checkpoint_id=cp.checkpoint_id,
                sequence_number=999999,
                epoch_index=0,
                dart_merkle_root=cp.merkle_root,
                wal_sha256=cp.wal_sha256,
                state_sha256=cp.state_sha256,
            )
            v_bad_seq = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", bad_seq, dnc.NotaryVerificationAttestation()),
                dart_db=db,
            )
            self.assertEqual(v_bad_seq["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("DART_OWNERSHIP_CLAIM_MISMATCH" in e for e in v_bad_seq["errors"]))

            # 4. Tampered witness log blocks L2 & L3
            w_log = tmp / "tampered.jsonl"
            w = ana.OutOfProcessWitness(w_log)
            w.run_witnessed_subprocess([sys.executable, "-c", "print('ok')"], tool_name="t")
            w_log.write_text(w_log.read_text(encoding="utf-8").replace('"tool":"t"', '"tool":"forged_t"'), encoding="utf-8")
            att_fail = dnc.NotaryVerificationAttestation.verify_and_attest(witness_log_path=w_log)
            self.assertEqual(att_fail.notary_verdict, "FAILED")
            v_tamper = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v1", claim, att_fail),
                dart_db=db,
                witness_log_path=w_log,
            )
            self.assertEqual(v_tamper["verdict"], "HANDOFF_REJECTED")
            self.assertNotIn(dnc.STATE_ASSURANCE_LEVELS["L2"], v_tamper["achieved_levels"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
