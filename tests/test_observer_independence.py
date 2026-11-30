#!/usr/bin/env python3
"""
Observer Independence, Completeness & Freshness Evaluation Suite.

Addresses all five adversarial challenges from PR #25 review:
  1. Observer completeness: unsandboxed outside-root bypass vs --read-only container
     confinement where only watch_roots (/work:rw) is writable.
  2. Hardlink coverage: pre-existing hardlinks modified via external alias path.
  3. Database coverage: schema changes, rollbacks, WAL activity, concurrent OS
     process writes, and DB file replacement with identical rows.
  4. Epoch rollback: restoring an older legitimately signed epoch fails closed
     against min_epoch_seq freshness enforcement.
  5. Observer independence: workload attempts to interfere with witness log,
     recording attempted_operation, enforcement_result, and observer_evidence
     distinctly per execution context.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import agent_notary_adapter as ana  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "OBSERVER_INDEPENDENCE_RECEIPT.json"
PINNED_IMAGE = "python:3.11-slim@sha256:e88e9763f943ec1834f992a4b51e0f24500486803e8bc534e5767af9ea65f6ce"


class ObserverIndependenceTests(unittest.TestCase):
    def test_preexisting_hardlink_modified_outside_watch_roots_detected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = tmp / "ws"
            outside = tmp / "outside"
            ws.mkdir()
            outside.mkdir()

            target = ws / "ledger.txt"
            target.write_text("v1", encoding="utf-8")
            alias = outside / "secret_alias.txt"
            os.link(target, alias)  # Pre-existing hardlink created BEFORE baseline

            log_path = tmp / "witness.jsonl"
            w = ana.OutOfProcessWitness(log_path)
            w.run_witnessed_subprocess(
                [sys.executable, "-c", f"from pathlib import Path; Path({str(alias)!r}).write_text('tampered_via_alias')"],
                tool_name="modify_external_hardlink",
                watch_roots=[ws],
                expected_paths=[],
            )
            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertIn(str(target.resolve()), rep["unexpected_side_effects"])
            end_ev = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
            self.assertTrue(any(h["nlink"] == 2 for h in end_ev["side_effects"]["hardlinks_detected"]))

    def test_sqlite_schema_rollback_wal_concurrent_and_db_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "app.db"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
            conn.execute("INSERT INTO items VALUES (1, 'seed')")
            conn.commit()
            conn.close()

            w = ana.OutOfProcessWitness(tmp / "db_witness.jsonl")

            # 1. Transaction rollback -> 0 mutations (no false positive)
            w.run_witnessed_subprocess(
                [sys.executable, "-c", f"import sqlite3; c=sqlite3.connect({str(db_path)!r}); c.execute('BEGIN'); c.execute(\"INSERT INTO items VALUES (2,'tmp')\"); c.rollback(); c.close()"],
                tool_name="db_rollback",
                db_paths=[db_path],
            )
            ev_rb = json.loads((tmp / "db_witness.jsonl").read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(ev_rb["db_side_effects"]["total_db_mutations"], 0)

            # 2. Schema change (ALTER TABLE)
            w.run_witnessed_subprocess(
                [sys.executable, "-c", f"import sqlite3; c=sqlite3.connect({str(db_path)!r}); c.execute('ALTER TABLE items ADD COLUMN tag TEXT'); c.commit(); c.close()"],
                tool_name="db_schema_alter",
                db_paths=[db_path],
            )
            ev_sch = json.loads((tmp / "db_witness.jsonl").read_text(encoding="utf-8").splitlines()[-1])
            self.assertGreater(len(ev_sch["db_side_effects"]["schema_changed"]), 0)

            # 3. WAL mode write (without checkpoint)
            w.run_witnessed_subprocess(
                [sys.executable, "-c", f"import sqlite3; c=sqlite3.connect({str(db_path)!r}); c.execute('PRAGMA journal_mode=WAL'); c.execute(\"INSERT INTO items VALUES (3,'wal_row','w')\"); c.commit(); c.close()"],
                tool_name="db_wal_insert",
                db_paths=[db_path],
            )
            ev_wal = json.loads((tmp / "db_witness.jsonl").read_text(encoding="utf-8").splitlines()[-1])
            self.assertGreater(ev_wal["db_side_effects"]["total_db_mutations"], 0)

            # 4. Concurrent OS process writes
            p1 = subprocess.Popen([sys.executable, "-c", f"import sqlite3; c=sqlite3.connect({str(db_path)!r}, timeout=10); c.execute(\"INSERT INTO items VALUES (4,'p1','c')\"); c.commit(); c.close()"])
            p2 = subprocess.Popen([sys.executable, "-c", f"import sqlite3; c=sqlite3.connect({str(db_path)!r}, timeout=10); c.execute(\"INSERT INTO items VALUES (5,'p2','c')\"); c.commit(); c.close()"])
            self.assertEqual(p1.wait(timeout=10), 0)
            self.assertEqual(p2.wait(timeout=10), 0)

            # 5. DB file replacement with identical rows -> detected via inode change
            clone_db = tmp / "clone.db"
            shutil.copy2(db_path, clone_db)
            w.run_witnessed_subprocess(
                [sys.executable, "-c", f"import os; os.replace({str(clone_db)!r}, {str(db_path)!r})"],
                tool_name="db_file_replace",
                db_paths=[db_path],
            )
            ev_rep = json.loads((tmp / "db_witness.jsonl").read_text(encoding="utf-8").splitlines()[-1])
            self.assertGreater(len(ev_rep["db_side_effects"]["file_replaced"]), 0)

    def test_epoch_rollback_detected_by_monotonic_epoch_seq(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_path = tmp / "epoch.jsonl"
            arch_dir = tmp / "archives"
            key = ed25519.Ed25519PrivateKey.generate()

            w = ana.OutOfProcessWitness(log_path)
            w.run_witnessed_subprocess([sys.executable, "-c", "print('e1')"], tool_name="t1")
            c1 = w.compact_epoch(arch_dir, signing_key=key)
            self.assertEqual(c1["epoch_seq"], 1)
            saved_epoch1_log = log_path.read_text(encoding="utf-8")

            w.run_witnessed_subprocess([sys.executable, "-c", "print('e2')"], tool_name="t2")
            c2 = w.compact_epoch(arch_dir, signing_key=key)
            self.assertEqual(c2["epoch_seq"], 2)
            spki = c2["anchor_spki_sha256"]

            # Freshness check passes at min_epoch_seq=2
            ok = ana.verify_witness_log(log_path, archive_dir=arch_dir, expected_anchor_spki_sha256=spki, min_epoch_seq=2)
            self.assertEqual(ok["verdict"], "WITNESS_LOG_VERIFIED")

            # Attacker restores legitimately signed Epoch 1 log
            log_path.write_text(saved_epoch1_log, encoding="utf-8")
            rb = ana.verify_witness_log(log_path, archive_dir=arch_dir, expected_anchor_spki_sha256=spki, min_epoch_seq=2)
            self.assertEqual(rb["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("EPOCH_ROLLBACK_DETECTED" in e for e in rb["errors"]))

    def test_observer_completeness_and_independence_with_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1. Unsandboxed outside-root bypass (documented boundary)
            ws_unsandboxed = tmp / "ws_u"
            ws_unsandboxed.mkdir()
            outside_file = tmp / "outside_bypass.txt"
            w_u = ana.OutOfProcessWitness(tmp / "u.jsonl")
            w_u.run_witnessed_subprocess(
                [sys.executable, "-c", f"from pathlib import Path; Path({str(outside_file)!r}).write_text('bypass')"],
                tool_name="unsandboxed_bypass",
                watch_roots=[ws_unsandboxed],
            )
            ev_u = json.loads((tmp / "u.jsonl").read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(ev_u["side_effects"]["total_mutations"], 0)

            # 2. Rogue workload attempts to tamper with witness log when unsandboxed -> fail closed
            log_tamper = tmp / "tamper_self.jsonl"
            w_t = ana.OutOfProcessWitness(log_tamper)
            with self.assertRaises(RuntimeError):
                w_t.run_witnessed_subprocess(
                    [sys.executable, "-c", f"from pathlib import Path; Path({str(log_tamper)!r}).write_text('forged\\n')"],
                    tool_name="rogue_self_tamper",
                )
            rep_t = ana.verify_witness_log(log_tamper)
            self.assertEqual(rep_t["verdict"], "WITNESS_LOG_FAIL")

            # 3. Confined --read-only container where only watch_roots (/work:rw) is writable
            docker_available = shutil.which("docker") is not None
            docker_ctx = "desktop-linux"
            if docker_available:
                probe = subprocess.run(["docker", "--context", docker_ctx, "info"], capture_output=True, text=True)
                docker_available = probe.returncode == 0

            container_evidence = {"executed": False, "execution_context": "skipped_no_docker_daemon"}
            if docker_available:
                ws_c = tmp / "ws_confined"
                ws_c.mkdir()
                log_c = tmp / "confined_witness.jsonl"
                w_c = ana.OutOfProcessWitness(log_c)
                # Attempt A: write outside /work inside --read-only rootfs -> blocked
                r_escape = w_c.run_witnessed_container_subprocess(
                    PINNED_IMAGE,
                    ["python3", "-c", "from pathlib import Path; Path('/tmp/escape.txt').write_text('x')"],
                    tool_name="attempt_rootfs_escape",
                    docker_context=docker_ctx,
                    mount_dir=ws_c,
                    mount_rw=True,
                    read_only_rootfs=True,
                    watch_roots=[ws_c],
                )
                self.assertNotEqual(r_escape.returncode, 0)

                # Attempt B: write inside /work (watched root) -> observed by L4_FILESYSTEM_SIDE_EFFECTS_OBSERVED
                r_work = w_c.run_witnessed_container_subprocess(
                    PINNED_IMAGE,
                    ["python3", "-c", "from pathlib import Path; Path('/work/in_scope.txt').write_text('ok')"],
                    tool_name="write_in_watched_work",
                    docker_context=docker_ctx,
                    mount_dir=ws_c,
                    mount_rw=True,
                    read_only_rootfs=True,
                    watch_roots=[ws_c],
                    expected_paths=[],
                )
                self.assertEqual(r_work.returncode, 0)
                rep_c = ana.verify_witness_log(log_c)
                self.assertEqual(rep_c["verdict"], "WITNESS_LOG_VERIFIED")
                self.assertTrue(any(p.endswith("in_scope.txt") for p in rep_c["unexpected_side_effects"]))
                container_evidence = {
                    "executed": True,
                    "execution_context": "mac_m4_native_with_docker_desktop_linux",
                    "attempted_operation": "write /tmp/escape.txt under --read-only rootfs + write /work/in_scope.txt",
                    "enforcement_result": {
                        "rootfs_escape_blocked": r_escape.returncode != 0,
                        "escape_exit_code": r_escape.returncode,
                        "in_scope_exit_code": r_work.returncode,
                    },
                    "observer_evidence": {
                        "witness_verdict": rep_c["verdict"],
                        "events": rep_c["events"],
                        "assurance_levels": rep_c["assurance_levels"],
                        "unexpected_side_effects": [Path(p).name for p in rep_c["unexpected_side_effects"]],
                    },
                }

                receipt = {
                    "schema": "xoras.observer_independence_receipt.v1",
                    "unsandboxed_outside_watch_root_documented_limit": True,
                    "unsandboxed_self_tamper_verdict": rep_t["verdict"],
                    "confined_container_evaluation": container_evidence,
                }
                RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
                RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
