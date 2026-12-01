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
import sqlite3
import sys
import tempfile
import threading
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

    def test_restore_then_tamper_rejected_despite_valid_signature(self) -> None:
        """
        Restore-then-tamper falsification test:
        1. Checkpoint, diverge, and restore via rollback_to().
        2. Mint a valid, fresh post-restore Ed25519 attestation (HANDOFF_VALID, L1-L3).
        3. Without altering the valid signature/attestation, tamper live disk state
           across 4 vectors (state.json, wal.jsonl, cold.sqlite row, cold.sqlite-wal)
           and verify evaluate_handoff rejects every vector as HANDOFF_REJECTED
           with L3 withheld despite notary_verdict == VERIFIED.
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_root = tmp / "db"
            db = DartDb(root=db_root)
            db.record(agent_id=1, action_hash=0x10, state_flags=0, payload_data=b"seed-0", lattice="PUBLIC")
            db.record(agent_id=1, action_hash=0x20, state_flags=0, payload_data=b"seed-1", lattice="PUBLIC")
            cp = db.checkpoint("cp-restore-tamper", promote_sovereign=False)
            cp_id = cp.checkpoint_id

            # Diverge then restore
            db.record(agent_id=1, action_hash=0x99, state_flags=0, payload_data=b"divergent", lattice="PUBLIC")
            (db_root / "cold.sqlite-wal").write_bytes(b"stale-wal-bytes")
            db.rollback_to(cp_id)

            scope = dnc.RecoveryScope(
                scope_id="restore-tamper-scope",
                included_resources=["state.json", "wal.jsonl", "cold.sqlite"],
            )
            w_log = tmp / "w.jsonl"
            ana.OutOfProcessWitness(w_log).run_witnessed_subprocess([sys.executable, "-c", "print(1)"], tool_name="t")
            notary_key = ed25519.Ed25519PrivateKey.generate()
            notary_spki = hashlib.sha256(
                notary_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            ).hexdigest()
            reg = dnc.KeyTrustRegistry()
            reg.activate(notary_spki)

            claim = dnc.DartRecordClaim.from_dart_db(
                db,
                transition_id="tx-restore-tamper",
                checkpoint_meta=cp,
                recovery_scope=scope,
                restoration_outcome="RESTORED_IN_SCOPE",
                restored_resources=["state.json", "wal.jsonl", "cold.sqlite"],
            )
            att = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim, witness_log_path=w_log, attestation_key=notary_key
            )
            env = dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att)

            # Baseline post-restore check passes L1-L3
            clean_res = dnc.evaluate_handoff(
                env,
                dart_db=db,
                witness_log_path=w_log,
                expected_notary_spki_sha256=notary_spki,
                key_registry=reg,
            )
            self.assertEqual(clean_res["verdict"], "HANDOFF_VALID")
            self.assertIn("L3_SUCCESSFULLY_RESTORED_STATE", clean_res["achieved_levels"])

            # Snapshot clean restored files
            clean_state = (db_root / "state.json").read_bytes()
            clean_wal = (db_root / "wal.jsonl").read_bytes()
            clean_sqlite = (db_root / "cold.sqlite").read_bytes()

            # Vector A: tamper state.json post-restore
            (db_root / "state.json").write_bytes(clean_state + b" ")
            res_a = dnc.evaluate_handoff(
                env, dart_db=db, witness_log_path=w_log, expected_notary_spki_sha256=notary_spki, key_registry=reg
            )
            self.assertEqual(res_a["verdict"], "HANDOFF_REJECTED")
            self.assertEqual(res_a["notary_verdict"], "VERIFIED")
            self.assertNotIn("L3_SUCCESSFULLY_RESTORED_STATE", res_a["achieved_levels"])
            self.assertTrue(any("RESTORATION_STATE_DIVERGENCE:state.json" in e for e in res_a["errors"]))
            (db_root / "state.json").write_bytes(clean_state)

            # Vector B: tamper wal.jsonl post-restore
            (db_root / "wal.jsonl").write_bytes(clean_wal + b'{"tamper":true}\n')
            res_b = dnc.evaluate_handoff(
                env, dart_db=db, witness_log_path=w_log, expected_notary_spki_sha256=notary_spki, key_registry=reg
            )
            self.assertEqual(res_b["verdict"], "HANDOFF_REJECTED")
            self.assertEqual(res_b["notary_verdict"], "VERIFIED")
            self.assertNotIn("L3_SUCCESSFULLY_RESTORED_STATE", res_b["achieved_levels"])
            self.assertTrue(any("RESTORATION_STATE_DIVERGENCE:wal.jsonl" in e for e in res_b["errors"]))
            (db_root / "wal.jsonl").write_bytes(clean_wal)

            # Vector C: out-of-band SQLite row mutation post-restore
            conn = sqlite3.connect(str(db_root / "cold.sqlite"))
            conn.execute(
                "INSERT INTO cells (sequence, timestamp_ns, agent_id, action_hash, state_flags, payload, cell_hash) "
                "VALUES (999, 1, 1, 1, 0, 'tamper', 'deadbeef')"
            )
            conn.commit()
            conn.close()
            self.assertNotEqual((db_root / "cold.sqlite").read_bytes(), clean_sqlite)
            res_c = dnc.evaluate_handoff(
                env, dart_db=db, witness_log_path=w_log, expected_notary_spki_sha256=notary_spki, key_registry=reg
            )
            self.assertEqual(res_c["verdict"], "HANDOFF_REJECTED")
            self.assertEqual(res_c["notary_verdict"], "VERIFIED")
            self.assertNotIn("L3_SUCCESSFULLY_RESTORED_STATE", res_c["achieved_levels"])
            self.assertTrue(any("RESTORATION_SQLITE_TABLE_DIVERGENCE:cold.sqlite" in e for e in res_c["errors"]))
            (db_root / "cold.sqlite").write_bytes(clean_sqlite)

            # Vector D: stale cold.sqlite-wal sidecar dropped post-restore
            (db_root / "cold.sqlite-wal").write_bytes(b"stale-sidecar")
            res_d = dnc.evaluate_handoff(
                env, dart_db=db, witness_log_path=w_log, expected_notary_spki_sha256=notary_spki, key_registry=reg
            )
            self.assertEqual(res_d["verdict"], "HANDOFF_REJECTED")
            self.assertEqual(res_d["notary_verdict"], "VERIFIED")
            self.assertNotIn("L3_SUCCESSFULLY_RESTORED_STATE", res_d["achieved_levels"])
            self.assertTrue(any("RESTORATION_STALE_WAL_SIDECAR:cold.sqlite-wal" in e for e in res_d["errors"]))
            (db_root / "cold.sqlite-wal").unlink()

    def test_sqlite_observer_bytes_null_and_toctou_barrier(self) -> None:
        """
        Post-baseline remediation tests:
        1. SQLiteSideEffectObserver handles BLOB (bytes), NULL, float, and disambiguates b'abc' vs 'abc'.
        2. Mid-verification TOCTOU mutation is rejected with RESTORATION_TOCTOU_RACE_DETECTED and L3 withheld.
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1. SQLite BLOB / NULL / float / str-vs-bytes disambiguation
            db_a = tmp / "a.sqlite"
            db_b = tmp / "b.sqlite"
            for p, val in ((db_a, b"abc"), (db_b, "abc")):
                c = sqlite3.connect(str(p))
                c.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, val BLOB, opt TEXT, num REAL)")
                c.execute("INSERT INTO items (id, val, opt, num) VALUES (1, ?, NULL, 1.5)", (val,))
                c.commit()
                c.close()
            snap_a = ana.SQLiteSideEffectObserver([db_a]).snapshot()[str(db_a.resolve())]
            snap_b = ana.SQLiteSideEffectObserver([db_b]).snapshot()[str(db_b.resolve())]
            self.assertNotIn("error", snap_a)
            self.assertNotIn("error", snap_b)
            self.assertNotEqual(snap_a["tables"]["items"]["rows_sha256"], snap_b["tables"]["items"]["rows_sha256"])

            # 2. Mid-verification TOCTOU barrier
            db_root = tmp / "db"
            db = DartDb(root=db_root)
            db.record(agent_id=1, action_hash=0x10, state_flags=0, payload_data=b"seed-0", lattice="PUBLIC")
            cp = db.checkpoint("cp-toctou-unit", promote_sovereign=False)
            db.record(agent_id=1, action_hash=0x99, state_flags=0, payload_data=b"div", lattice="PUBLIC")
            db.rollback_to(cp.checkpoint_id)

            scope = dnc.RecoveryScope(scope_id="s", included_resources=["state.json", "wal.jsonl", "cold.sqlite"])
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
                transition_id="tx-toctou-unit",
                checkpoint_meta=cp,
                recovery_scope=scope,
                restoration_outcome="RESTORED_IN_SCOPE",
                restored_resources=["state.json", "wal.jsonl", "cold.sqlite"],
            )
            att = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim, witness_log_path=w_log, attestation_key=notary_key
            )
            env = dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att)

            orig_snapshot = ana.SQLiteSideEffectObserver.snapshot
            injected = {"done": False}

            def hooked_snapshot(self_obs):
                res = orig_snapshot(self_obs)
                if not injected["done"] and any(str(p).endswith("db/cold.sqlite") for p in self_obs.db_paths):
                    injected["done"] = True
                    (db_root / "state.json").write_bytes((db_root / "state.json").read_bytes() + b" ")
                return res

            ana.SQLiteSideEffectObserver.snapshot = hooked_snapshot
            try:
                verdict = dnc.evaluate_handoff(
                    env,
                    dart_db=db,
                    witness_log_path=w_log,
                    expected_notary_spki_sha256=notary_spki,
                    key_registry=reg,
                    ledger=ledger,
                )
            finally:
                ana.SQLiteSideEffectObserver.snapshot = orig_snapshot

            self.assertEqual(verdict["verdict"], "HANDOFF_REJECTED")
            self.assertNotIn("L3_SUCCESSFULLY_RESTORED_STATE", verdict["achieved_levels"])
            self.assertTrue(any("RESTORATION_TOCTOU_RACE_DETECTED:state.json" in e for e in verdict["errors"]))
            self.assertEqual(ledger.state()["consumed_count"], 0)

    def test_cooperative_flock_fencing_blocks_concurrent_dartdb_writes(self) -> None:
        """
        Verifies that DartDb.state_fence() (POSIX flock LOCK_EX + RLock) blocks
        concurrent DartDb.record() mutations across the entire verification-to-L3
        authorization window, and binds verified_live_digests to the L3 verdict.
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_root = tmp / "db"
            db = DartDb(root=db_root)
            db.record(agent_id=1, action_hash=0x10, state_flags=0, payload_data=b"seed-0", lattice="PUBLIC")
            cp = db.checkpoint("cp-fence", promote_sovereign=False)
            db.record(agent_id=1, action_hash=0x99, state_flags=0, payload_data=b"div", lattice="PUBLIC")
            db.rollback_to(cp.checkpoint_id)

            scope = dnc.RecoveryScope(scope_id="s", included_resources=["state.json", "wal.jsonl", "cold.sqlite"])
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
                transition_id="tx-fence",
                checkpoint_meta=cp,
                recovery_scope=scope,
                restoration_outcome="RESTORED_IN_SCOPE",
                restored_resources=["state.json", "wal.jsonl", "cold.sqlite"],
            )
            att = dnc.NotaryVerificationAttestation.verify_and_attest(
                dart_claim=claim, witness_log_path=w_log, attestation_key=notary_key
            )
            env = dnc.DartNotaryHandoffEnvelope("xoras.dart_notary_handoff.v3", claim, att)

            timeline: list[str] = []
            writer_started = threading.Event()
            orig_snapshot = ana.SQLiteSideEffectObserver.snapshot
            triggered = {"done": False}

            def concurrent_writer() -> None:
                writer_started.set()
                db.record(agent_id=2, action_hash=0x77, state_flags=0, payload_data=b"concurrent-write", lattice="PUBLIC")
                timeline.append("writer_completed")

            writer_thread = threading.Thread(target=concurrent_writer, daemon=True)

            def hooked_snapshot(self_obs):
                res = orig_snapshot(self_obs)
                if not triggered["done"] and any(str(p).endswith("db/cold.sqlite") for p in self_obs.db_paths):
                    triggered["done"] = True
                    writer_thread.start()
                    writer_started.wait(timeout=2)
                return res

            ana.SQLiteSideEffectObserver.snapshot = hooked_snapshot
            try:
                verdict = dnc.evaluate_handoff(
                    env,
                    dart_db=db,
                    witness_log_path=w_log,
                    expected_notary_spki_sha256=notary_spki,
                    key_registry=reg,
                    ledger=ledger,
                )
                timeline.append("verifier_completed")
            finally:
                ana.SQLiteSideEffectObserver.snapshot = orig_snapshot

            writer_thread.join(timeout=2)
            self.assertEqual(verdict["verdict"], "HANDOFF_VALID")
            self.assertEqual(verdict["fencing_mode"], "flock_exclusive_fenced")
            self.assertIn("L3_SUCCESSFULLY_RESTORED_STATE", verdict["achieved_levels"])
            self.assertTrue(verdict["verified_live_digests"].get("state.json"))
            self.assertEqual(timeline, ["verifier_completed", "writer_completed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
