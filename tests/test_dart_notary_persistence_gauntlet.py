#!/usr/bin/env python3
"""
DART <-> Agent Notary Concurrency, Crash-Recovery and Persistence Gauntlet.

Three central experiments + deeper edge cases:
  1. Simultaneous OS-process handoffs racing on the same nonce & sequence number
     -> Prove atomically via SQLite WAL BEGIN IMMEDIATE that exactly ONE succeeds
        and persists across process restarts.
  2. Multi-stage crash-recovery & failure injection at every stage of checkpoint
     restoration -> Restart and verify recorded, verified, and restored states.
  3. Checkpoint restoration with active SQLite WAL activity (-wal/-shm sidecars)
     and concurrent filesystem changes -> Independently verify resulting state.
  4. Strict canonical JSON parsing (duplicate keys, NaN, bool-as-int, nulls),
     RecoveryScope symlink/traversal/dependency enforcement, and KeyTrustRegistry
     rotation + immediate revocation of compromised keys.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))

from core.memory.dart_db import DartDb  # noqa: E402
import agent_notary_adapter as ana  # noqa: E402
import dart_notary_contract as dnc  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "DART_NOTARY_PERSISTENCE_GAUNTLET_RECEIPT.json"


class DartNotaryPersistenceGauntletTests(unittest.TestCase):
    def test_strict_json_scope_traversal_and_key_rotation_revocation(self) -> None:
        # 1. Duplicate keys, NaN, bool-as-int, null required fields rejected
        with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
            dnc.parse_handoff_json_strict('{"dart_claim":{"transition_id":"a","transition_id":"b"}}')
        with self.assertRaisesRegex(ValueError, "INVALID_JSON_CONSTANT"):
            dnc.parse_handoff_json_strict('{"dart_claim":{"transition_id":"a","sequence_number":NaN}}')
        with self.assertRaisesRegex(ValueError, "TYPE_CONFUSION_EXPECTED_INT"):
            dnc.parse_handoff_json_strict(
                '{"dart_claim":{"transition_id":"a","sequence_number":true,"epoch_index":0,"dart_merkle_root":"0","wal_sha256":"0","state_sha256":"0"}}'
            )
        with self.assertRaisesRegex(ValueError, "NULL_REQUIRED_FIELD"):
            dnc.parse_handoff_json_strict(
                '{"dart_claim":{"transition_id":null,"sequence_number":1,"epoch_index":0,"dart_merkle_root":"0","wal_sha256":"0","state_sha256":"0"}}'
            )

        # 2. RecoveryScope path traversal, missing dependency, and symlink rejection
        bad_trav = dnc.RecoveryScope(scope_id="s", included_resources=["../etc/passwd"])
        self.assertTrue(any("PATH_TRAVERSAL_REJECTED" in e for e in bad_trav.validate()))
        bad_dep = dnc.RecoveryScope(scope_id="s", included_resources=["cold.sqlite"])
        self.assertTrue(any("MISSING_RECOVERY_DEPENDENCY" in e for e in bad_dep.validate()))

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            outside = tmp / "outside.txt"
            outside.write_text("x", encoding="utf-8")
            root = tmp / "root"
            root.mkdir()
            os.symlink(outside, root / "state.json")
            sc = dnc.RecoveryScope(scope_id="s", included_resources=["state.json", "wal.jsonl"])
            self.assertTrue(any("SYMLINK_IN_RECOVERY_SCOPE_REJECTED" in e for e in sc.validate_paths_under(root, ["state.json"])))

        # 3. Key rotation & compromised key revocation
        k1 = ed25519.Ed25519PrivateKey.generate()
        k2 = ed25519.Ed25519PrivateKey.generate()
        spki1 = hashlib.sha256(k1.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
        spki2 = hashlib.sha256(k2.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
        reg = dnc.KeyTrustRegistry()
        reg.activate(spki1)
        reg.rotate(spki1, spki2, revoke_old=True)
        self.assertIn(spki1, reg.revoked_spki_sha256s)
        self.assertIn(spki2, reg.active_spki_sha256s)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db = DartDb(root=tmp / "dart_db")
            db.record(agent_id=1, action_hash=0x1, state_flags=0, payload_data=b"k", lattice="PUBLIC")
            cp = db.checkpoint("cp-k", promote_sovereign=False)
            claim = dnc.DartRecordClaim.from_dart_db(db, transition_id="tx-k", checkpoint_meta=cp)
            w_log = tmp / "w.jsonl"
            ana.OutOfProcessWitness(w_log).run_witnessed_subprocess([sys.executable, "-c", "print(1)"], tool_name="k")

            att_k1 = dnc.NotaryVerificationAttestation.verify_and_attest(dart_claim=claim, witness_log_path=w_log, attestation_key=k1)
            r_rev = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att_k1),
                dart_db=db,
                witness_log_path=w_log,
                key_registry=reg,
            )
            self.assertEqual(r_rev["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("NOTARY_KEY_REVOKED_OR_COMPROMISED" in e for e in r_rev["errors"]))

            att_k2 = dnc.NotaryVerificationAttestation.verify_and_attest(dart_claim=claim, witness_log_path=w_log, attestation_key=k2)
            r_rot = dnc.evaluate_handoff(
                dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att_k2),
                dart_db=db,
                witness_log_path=w_log,
                key_registry=reg,
            )
            self.assertEqual(r_rot["verdict"], "HANDOFF_VALID")

    def test_3_central_experiments_and_emit_gauntlet_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # =====================================================================
            # EXPERIMENT 1: 8 simultaneous OS processes racing on the SAME nonce
            # =====================================================================
            db1 = DartDb(root=tmp / "exp1_db")
            db1.record(agent_id=1, action_hash=0x101, state_flags=0, payload_data=b"race", lattice="PUBLIC")
            cp1 = db1.checkpoint("cp-race", promote_sovereign=False)
            w1_log = tmp / "exp1_witness.jsonl"
            ana.OutOfProcessWitness(w1_log).run_witnessed_subprocess([sys.executable, "-c", "print('ok')"], tool_name="race_op")
            ledger_path = tmp / "exp1_ledger.sqlite"
            dnc.HandoffLedger(ledger_path)  # initialize schema before racing

            fixed_nonce = "shared-race-nonce-001"
            worker_code = (
                "import json, sys; from pathlib import Path; "
                f"sys.path.insert(0, {str(ROOT)!r}); sys.path.insert(0, {str(ROOT / 'core' / 'ops' / 'notary')!r}); "
                "from core.memory.dart_db import DartDb; import dart_notary_contract as dnc; "
                "db = DartDb(root=Path(sys.argv[1])); "
                "cps = db.list_checkpoints(); "
                "from core.memory.dart_db import DartCheckpointMeta; "
                "cp = DartCheckpointMeta(**{k: cps[-1][k] for k in ('checkpoint_id','label','created_utc','write_ptr','merkle_root','wal_sha256','state_sha256','cold_sha256')}); "
                "claim = dnc.DartRecordClaim(transition_id='tx-race', checkpoint_id=cp.checkpoint_id, sequence_number=cp.write_ptr, epoch_index=0, dart_merkle_root=cp.merkle_root, wal_sha256=cp.wal_sha256, state_sha256=cp.state_sha256, handoff_nonce=sys.argv[4]); "
                "att = dnc.NotaryVerificationAttestation.verify_and_attest(dart_claim=claim, witness_log_path=Path(sys.argv[2])); "
                "res = dnc.evaluate_handoff(dnc.DartNotaryHandoffEnvelope('xoras.dart_notary_handoff.v3', claim, att), dart_db=db, witness_log_path=Path(sys.argv[2]), ledger=dnc.HandoffLedger(Path(sys.argv[3]))); "
                "print(json.dumps(res))"
            )
            procs = [
                subprocess.Popen(
                    [sys.executable, "-c", worker_code, str(tmp / "exp1_db"), str(w1_log), str(ledger_path), fixed_nonce],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                for _ in range(8)
            ]
            race_results = []
            for p in procs:
                out, err = p.communicate(timeout=20)
                self.assertEqual(p.returncode, 0, f"worker failed: {err}")
                race_results.append(json.loads(out))

            winners = [r for r in race_results if r["verdict"] == "HANDOFF_VALID"]
            losers = [r for r in race_results if r["verdict"] == "HANDOFF_REJECTED"]
            self.assertEqual(len(winners), 1)
            self.assertEqual(len(losers), 7)

            # Restart check in a fresh OS process: nonce & high-water mark persist
            restart_probe = subprocess.run(
                [sys.executable, "-c", worker_code, str(tmp / "exp1_db"), str(w1_log), str(ledger_path), fixed_nonce],
                capture_output=True,
                text=True,
                check=True,
            )
            restart_res = json.loads(restart_probe.stdout)
            self.assertEqual(restart_res["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("HANDOFF_REPLAY_DETECTED" in e for e in restart_res["errors"]))

            # =====================================================================
            # EXPERIMENT 2: Multi-stage crash-recovery & failure injection
            # =====================================================================
            db2 = DartDb(root=tmp / "exp2_db")
            db2.record(agent_id=1, action_hash=0x201, state_flags=0, payload_data=b"stage0", lattice="PUBLIC")
            cp2 = db2.checkpoint("cp-crash", promote_sovereign=False)
            scope2 = dnc.RecoveryScope(scope_id="dart_db_durable", included_resources=["state.json", "wal.jsonl"])
            w2_log = tmp / "exp2_witness.jsonl"
            ana.OutOfProcessWitness(w2_log).run_witnessed_subprocess([sys.executable, "-c", "print('cp2')"], tool_name="cp2")
            att2 = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=dnc.DartRecordClaim.from_dart_db(db2, transition_id="tx-crash", checkpoint_meta=cp2),
                witness_log_path=w2_log,
            )

            # Advance DB beyond cp2
            db2.record(agent_id=1, action_hash=0x202, state_flags=0, payload_data=b"future", lattice="PUBLIC")
            live_root2 = Path(db2.status()["root"])
            before_crash_wal = hashlib.sha256((live_root2 / "wal.jsonl").read_bytes()).hexdigest()

            # Stage A: Failure before rollback (DB diverged) -> L3 rejected
            claim_2 = dnc.DartRecordClaim.from_dart_db(
                db2, transition_id="tx-crash", checkpoint_meta=cp2, recovery_scope=scope2, restoration_outcome="RESTORED_IN_SCOPE", restored_resources=["state.json", "wal.jsonl"]
            )
            r2_a = dnc.evaluate_handoff(dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim_2, att2), dart_db=db2, witness_log_path=w2_log)
            self.assertEqual(r2_a["verdict"], "HANDOFF_REJECTED")
            self.assertTrue(any("RESTORATION_STATE_DIVERGENCE" in e for e in r2_a["errors"]))

            # Stage B: Mid-rollback crash injection (state.json restored, wal.jsonl still from future)
            cp2_dir = live_root2 / "checkpoints" / cp2.checkpoint_id
            (live_root2 / "state.json").write_bytes((cp2_dir / "state.json").read_bytes())
            r2_b = dnc.evaluate_handoff(dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim_2, att2), dart_db=db2, witness_log_path=w2_log)
            self.assertEqual(r2_b["verdict"], "HANDOFF_REJECTED")
            self.assertIn("RESTORATION_STATE_DIVERGENCE:wal.jsonl", r2_b["errors"])

            # Stage C: Restart & clean rollback_to -> L1/L2/L3 verified
            db2_restarted = DartDb(root=live_root2)
            db2_restarted.rollback_to(cp2.checkpoint_id)
            after_restore_wal = hashlib.sha256((live_root2 / "wal.jsonl").read_bytes()).hexdigest()
            r2_c = dnc.evaluate_handoff(dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim_2, att2), dart_db=db2_restarted, witness_log_path=w2_log)
            self.assertEqual(r2_c["verdict"], "HANDOFF_VALID")
            self.assertEqual(len(r2_c["achieved_levels"]), 3)

            # =====================================================================
            # EXPERIMENT 3: Restore checkpoint with active SQLite WAL & concurrent FS
            # =====================================================================
            db3_root = tmp / "exp3_db"
            db3 = DartDb(root=db3_root)
            db3.record(agent_id=1, action_hash=0x301, state_flags=0, payload_data=b"db3-seed", lattice="PUBLIC")
            cp3 = db3.checkpoint("cp-wal", promote_sovereign=False)
            scope3 = dnc.RecoveryScope(
                scope_id="dart_db_with_sqlite",
                included_resources=["cold.sqlite", "state.json", "wal.jsonl"],
                dependencies=["cold.sqlite", "state.json", "wal.jsonl"],
            )
            cold_path = db3_root / "cold.sqlite"
            before_db_snap = ana.SQLiteSideEffectObserver([cold_path]).snapshot()

            # Mutate cold.sqlite in WAL mode in a subprocess that crashes via SIGKILL, leaving active -wal/-shm on disk
            wal_crash_proc = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    f"import os, signal, sqlite3; c=sqlite3.connect({str(cold_path)!r}); c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA wal_autocheckpoint=0'); c.execute('CREATE TABLE IF NOT EXISTS rogue_wal_tbl (x TEXT)'); c.execute(\"INSERT INTO rogue_wal_tbl VALUES ('uncheckpointed_wal')\"); c.commit(); os.kill(os.getpid(), signal.SIGKILL)",
                ],
                capture_output=True,
            )
            self.assertNotEqual(wal_crash_proc.returncode, 0)
            self.assertTrue((db3_root / "cold.sqlite-wal").exists())
            db3.rollback_to(cp3.checkpoint_id)
            self.assertFalse((db3_root / "cold.sqlite-wal").exists())
            after_db_snap = ana.SQLiteSideEffectObserver([cold_path]).snapshot()
            self.assertEqual(
                before_db_snap[str(cold_path.resolve())]["tables"],
                after_db_snap[str(cold_path.resolve())]["tables"],
            )

            w3_log = tmp / "exp3_witness.jsonl"
            ana.OutOfProcessWitness(w3_log).run_witnessed_subprocess([sys.executable, "-c", "print('cp3')"], tool_name="cp3")
            claim_3 = dnc.DartRecordClaim.from_dart_db(
                db3, transition_id="tx-wal", checkpoint_meta=cp3, recovery_scope=scope3, restoration_outcome="RESTORED_IN_SCOPE", restored_resources=["cold.sqlite", "state.json", "wal.jsonl"]
            )
            att3 = dnc.NotaryVerificationAttestation.verify_and_attest(dart_claim=claim_3, witness_log_path=w3_log)
            r3 = dnc.evaluate_handoff(dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim_3, att3), dart_db=db3, witness_log_path=w3_log)
            self.assertEqual(r3["verdict"], "HANDOFF_VALID", f"r3 errors: {r3['errors']}")
            self.assertEqual(len(r3["achieved_levels"]), 3)

            receipt = {
                "schema": "xoras.dart_notary_persistence_gauntlet_receipt.v1",
                "experiment_1_concurrent_8_process_race": {
                    "processes": 8,
                    "winners": len(winners),
                    "losers": len(losers),
                    "ledger_state_after_race": dnc.HandoffLedger(ledger_path).state(),
                    "restart_replay_verdict": restart_res["verdict"],
                    "restart_replay_errors": restart_res["errors"],
                },
                "experiment_2_crash_recovery_matrix": {
                    "before_crash_wal_sha256": before_crash_wal,
                    "after_restore_wal_sha256": after_restore_wal,
                    "expected_cp2_wal_sha256": cp2.wal_sha256,
                    "stage_a_pre_rollback_verdict": r2_a["verdict"],
                    "stage_b_mid_rollback_crash_verdict": r2_b["verdict"],
                    "stage_c_restart_verified_verdict": r2_c["verdict"],
                    "stage_c_achieved_levels": r2_c["achieved_levels"],
                },
                "experiment_3_sqlite_wal_and_sidecar_restore": {
                    "before_tables_sha256": hashlib.sha256(json.dumps(before_db_snap[str(cold_path.resolve())]["tables"], sort_keys=True).encode()).hexdigest(),
                    "after_tables_sha256": hashlib.sha256(json.dumps(after_db_snap[str(cold_path.resolve())]["tables"], sort_keys=True).encode()).hexdigest(),
                    "stale_wal_sidecar_purged": not (db3_root / "cold.sqlite-wal").exists(),
                    "handoff_verdict": r3["verdict"],
                    "achieved_levels": r3["achieved_levels"],
                },
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
