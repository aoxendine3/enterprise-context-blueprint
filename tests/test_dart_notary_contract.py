#!/usr/bin/env python3
"""
DART <-> Agent Notary Adversarial Handoff Evaluation Suite.

Covers all 8 critical scenarios + attestation provenance & derived levels:
  1. Valid DART record, no Notary evidence -> L1 only
  2. Valid Notary bundle, wrong transition ID -> Reject
  3. Correct hashes, wrong sequence number -> Reject
  4. Replay an older valid checkpoint -> Reject as stale
  5. Restore outside defined scope -> Reject L3
  6. Restore operation reports success, state differs -> Reject L3
  7. Valid restoration and matching independent evidence -> Permit L3
  8. Either subsystem attempts to self-certify -> Reject
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))

from core.memory.dart_db import DartDb  # noqa: E402
import agent_notary_adapter as ana  # noqa: E402
import dart_notary_contract as dnc  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "DART_NOTARY_CONTRACT_RECEIPT.json"


class DartNotaryAdversarialHandoffTests(unittest.TestCase):
    def test_8_scenario_adversarial_handoff_evaluation_and_emit_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db = DartDb(root=tmp / "dart_db")
            db.record(agent_id=1, action_hash=0x101, state_flags=0, payload_data=b"seed-1", lattice="PUBLIC")
            cp1 = db.checkpoint("cp-1", promote_sovereign=False)

            scope = dnc.RecoveryScope(
                scope_id="dart_db_durable_files_only",
                included_resources=["state.json", "wal.jsonl"],
                excluded_resources=["cold.sqlite", "external_fs"],
                dependencies=["dart_db_lock"],
            )

            notary_key = ed25519.Ed25519PrivateKey.generate()
            rogue_key = ed25519.Ed25519PrivateKey.generate()

            # Build real witness log + real signed Notary bundle bound to tx-001
            w_log = tmp / "witness.jsonl"
            w = ana.OutOfProcessWitness(w_log)
            w.run_witnessed_subprocess([sys.executable, "-c", "print('cp1')"], tool_name="dart_cp1")
            adapter = ana.AgentNotaryAdapter()
            bundle_dir = tmp / "bundle"
            bundle_dir.mkdir()
            trace_ok = {
                "framework": "xoras",
                "agent_id": "tx-001",
                "steps": [{"tool": "dart_cp1", "status": "ok", "input": {}, "output": {"ok": True}}],
            }
            b_ver = adapter.notarize_and_verify(trace_ok, bundle_dir)
            self.assertEqual(b_ver["verdict"], "INDEPENDENT_BUNDLE_VERIFIED")
            bundle_path = bundle_dir / "external_evidence_bundle.json"
            pub_path = bundle_dir / "external_pub.pem"

            results = {}

            # Scenario 1: Valid DART record, no Notary evidence -> L1 only
            claim_1 = dnc.DartRecordClaim.from_dart_db(db, transition_id="tx-001", checkpoint_meta=cp1)
            att_none = dnc.NotaryVerificationAttestation.verify_and_attest()
            r1 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_1, att_none),
                dart_db=db,
            )
            self.assertEqual(r1["verdict"], "HANDOFF_VALID")
            self.assertEqual(r1["achieved_levels"], [dnc.STATE_ASSURANCE_LEVELS["L1"]])
            results["1_valid_dart_no_notary"] = r1

            # Scenario 2: Valid Notary bundle, wrong transition ID -> Reject
            claim_wrong_tx = dnc.DartRecordClaim.from_dart_db(db, transition_id="tx-DIFFERENT", checkpoint_meta=cp1)
            att_for_001 = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim_wrong_tx,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                attestation_key=notary_key,
            )
            r2 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_wrong_tx, att_for_001),
                dart_db=db,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                expected_notary_spki_sha256=att_for_001.attestation_spki_sha256,
            )
            self.assertEqual(r2["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("ARTIFACT_BINDING_MISMATCH" in e for e in r2["errors"]))
            results["2_valid_bundle_wrong_transition_id"] = r2

            # Scenario 3: Correct hashes, wrong sequence number -> Reject
            claim_wrong_seq = dnc.DartRecordClaim(
                transition_id="tx-001",
                checkpoint_id=cp1.checkpoint_id,
                sequence_number=0,  # cp1 is at write_ptr=1
                epoch_index=0,
                dart_merkle_root=cp1.merkle_root,
                wal_sha256=cp1.wal_sha256,
                state_sha256=cp1.state_sha256,
            )
            att_seq = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim_wrong_seq, witness_log_path=w_log, attestation_key=notary_key
            )
            r3 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_wrong_seq, att_seq),
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=att_seq.attestation_spki_sha256,
            )
            self.assertEqual(r3["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("DART_SEQUENCE_CHECKPOINT_MISMATCH" in e for e in r3["errors"]))
            results["3_correct_hashes_wrong_sequence"] = r3

            # Scenario 4: Replay an older valid checkpoint -> Reject as stale
            att_ok = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim_1,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                attestation_key=notary_key,
            )
            r4 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_1, att_ok),
                dart_db=db,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                expected_notary_spki_sha256=att_ok.attestation_spki_sha256,
                min_sequence_number=2,
                seen_handoff_nonces={claim_1.handoff_nonce},
            )
            self.assertEqual(r4["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("HANDOFF_REPLAY_DETECTED" in e for e in r4["errors"]))
            self.assertTrue(any("HANDOFF_SEQUENCE_ROLLBACK" in e for e in r4["errors"]))
            results["4_replay_older_valid_checkpoint"] = r4

            # Scenario 5: Restore outside defined scope -> Reject L3
            db.record(agent_id=1, action_hash=0x102, state_flags=0, payload_data=b"advance", lattice="PUBLIC")
            db.rollback_to(cp1.checkpoint_id)
            claim_oob = dnc.DartRecordClaim.from_dart_db(
                db,
                transition_id="tx-001",
                checkpoint_meta=cp1,
                recovery_scope=scope,
                restoration_outcome="RESTORED_IN_SCOPE",
                restored_resources=["state.json", "external_fs"],  # external_fs is excluded!
            )
            r5 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_oob, att_ok),
                dart_db=db,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                expected_notary_spki_sha256=att_ok.attestation_spki_sha256,
            )
            self.assertEqual(r5["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("RESTORE_OUTSIDE_DEFINED_SCOPE" in e for e in r5["errors"]))
            self.assertNotIn(dnc.STATE_ASSURANCE_LEVELS["L3"], r5["achieved_levels"])
            results["5_restore_outside_defined_scope"] = r5

            # Scenario 6: Restore reports success, actual state differs -> Reject L3
            # Mutate live wal.jsonl after rollback so it diverges from cp1
            live_wal = Path(db.status()["root"]) / "wal.jsonl"
            saved_wal = live_wal.read_bytes()
            live_wal.write_bytes(saved_wal + b'{"forged":"diverged"}\n')
            claim_div = dnc.DartRecordClaim.from_dart_db(
                db,
                transition_id="tx-001",
                checkpoint_meta=cp1,
                recovery_scope=scope,
                restoration_outcome="RESTORED_IN_SCOPE",
                restored_resources=["state.json", "wal.jsonl"],
            )
            r6 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_div, att_ok),
                dart_db=db,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                expected_notary_spki_sha256=att_ok.attestation_spki_sha256,
            )
            self.assertEqual(r6["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("RESTORATION_STATE_DIVERGENCE" in e for e in r6["errors"]))
            self.assertNotIn(dnc.STATE_ASSURANCE_LEVELS["L3"], r6["achieved_levels"])
            results["6_restore_reports_success_state_differs"] = r6

            # Scenario 7: Valid restoration and matching independent evidence -> Permit L3
            live_wal.write_bytes(saved_wal)
            r7 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_div, att_ok),
                dart_db=db,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                expected_notary_spki_sha256=att_ok.attestation_spki_sha256,
            )
            self.assertEqual(r7["verdict"], "HANDOFF_VALID")
            self.assertEqual(
                r7["achieved_levels"],
                [
                    dnc.STATE_ASSURANCE_LEVELS["L1"],
                    dnc.STATE_ASSURANCE_LEVELS["L2"],
                    dnc.STATE_ASSURANCE_LEVELS["L3"],
                ],
            )
            results["7_valid_restoration_and_matching_evidence"] = r7

            # Scenario 8: Either subsystem attempts to self-certify (or rogue key / forged levels) -> Reject
            att_rogue = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim_1,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                attestation_key=rogue_key,
            )
            r8 = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v2", claim_1, att_rogue),
                dart_db=db,
                witness_log_path=w_log,
                bundle_path=bundle_path,
                pub_pem_path=pub_path,
                expected_spki_sha256=adapter.spki_sha256,
                expected_notary_spki_sha256=att_ok.attestation_spki_sha256,
            )
            self.assertEqual(r8["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("NOTARY_ATTESTATION_PROVENANCE_INVALID" in e for e in r8["errors"]))
            results["8_self_certify_or_rogue_provenance"] = r8

            receipt = {
                "schema": "xoras.dart_notary_contract_receipt.v2",
                "field_ownership": dnc.FIELD_OWNERSHIP,
                "scenarios": results,
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
