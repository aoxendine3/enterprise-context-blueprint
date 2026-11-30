#!/usr/bin/env python3
"""
Adversarial Observer Boundary & Container Isolation Suite.

Tests the exact remaining boundaries identified in PR #24 review:
  1. Filesystem observer: symlinks escaping watch_roots, hardlinks (nlink > 1),
     permission/mode changes without content changes, atomic renames, ignore_paths.
  2. Snapshot integrity: sealed before_snapshot_sha256 in TOOL_START vs TOOL_END.
  3. Merkle compaction: signed EPOCH_ANCHOR + archive verification resisting
     both archive tampering and anchor+history replacement by untrusted keys.
  4. Portable atomic lockfile fallback: simultaneous OS processes + stale lock timeout.
  5. Non-filesystem effects: SQLiteSideEffectObserver (L4_DB_SIDE_EFFECTS_OBSERVED).
  6. Container isolation: real --network=none --cap-drop=ALL --security-opt=no-new-privileges
     hostile probes (outbound TCP, host files, ro mount write, CAP_NET_RAW raw socket).
"""

from __future__ import annotations

import errno
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import agent_notary_adapter as ana  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "OBSERVER_BOUNDARY_RECEIPT.json"
PINNED_IMAGE = "python:3.11-slim@sha256:e88e9763f943ec1834f992a4b51e0f24500486803e8bc534e5767af9ea65f6ce"


class ObserverBoundaryTests(unittest.TestCase):
    def test_filesystem_observer_symlinks_hardlinks_modes_renames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = tmp / "ws"
            ws.mkdir()
            outside = tmp / "outside_secret.txt"
            outside.write_text("TOP_SECRET", encoding="utf-8")

            victim = ws / "config.txt"
            victim.write_text("mode_test", encoding="utf-8")
            victim.chmod(0o644)

            obs = ana.WorkspaceSideEffectObserver([ws])
            before = obs.snapshot()

            # 1. Symlink pointing outside watch_roots (must NOT follow or leak outside bytes)
            esc_link = ws / "escape_link"
            os.symlink(str(outside), str(esc_link))
            # 2. Hardlink inside watch_roots
            hl = ws / "config_hardlink.txt"
            os.link(victim, hl)
            # 3. Permission change without content change
            victim.chmod(0o755)
            # 4. Atomic rename
            src = ws / "temp_a.txt"
            src.write_text("rename_me", encoding="utf-8")
            dst = ws / "final_b.txt"
            os.replace(src, dst)

            after = obs.snapshot()
            diff = obs.diff(before, after)

            self.assertTrue(any(s["path"].endswith("escape_link") and s["escapes_watch_roots"] for s in diff["symlinks_detected"]))
            self.assertGreaterEqual(len(diff["hardlinks_detected"]), 2)
            self.assertTrue(any(m["path"].endswith("config.txt") and m["after_mode"] == "0o755" for m in diff["mode_changed"]))
            self.assertTrue(any(c["path"].endswith("final_b.txt") for c in diff["created"]))

    def test_snapshot_baseline_tamper_between_start_and_end_detected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = tmp / "ws"
            ws.mkdir()
            log_path = tmp / "witness.jsonl"
            w = ana.OutOfProcessWitness(log_path)
            w.run_witnessed_subprocess(
                [sys.executable, "-c", f"from pathlib import Path; Path({str(ws / 'a.txt')!r}).write_text('x')"],
                tool_name="write_a",
                watch_roots=[ws],
            )
            lines = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertIn("before_snapshot_sha256", lines[0])
            # Re-sign a forged TOOL_END with a manipulated before_snapshot_sha256
            lines[1]["side_effects"]["before_snapshot_sha256"] = "f" * 64
            body1 = {k: v for k, v in lines[1].items() if k != "event_hash"}
            lines[1]["event_hash"] = ana._sha256_hex(ana._canonical(body1))
            log_path.write_text("\n".join(json.dumps(x, sort_keys=True, separators=(",", ":")) for x in lines) + "\n", encoding="utf-8")

            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("BASELINE_SNAPSHOT_TAMPERED" in e for e in rep["errors"]))

    def test_merkle_compaction_signed_anchor_and_archive_tamper_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_path = tmp / "epoch.jsonl"
            arch_dir = tmp / "archives"
            trusted_key = ed25519.Ed25519PrivateKey.generate()
            rogue_key = ed25519.Ed25519PrivateKey.generate()

            w = ana.OutOfProcessWitness(log_path)
            w.run_witnessed_subprocess([sys.executable, "-c", "print(1)"], tool_name="t1")
            comp = w.compact_epoch(arch_dir, signing_key=trusted_key)
            trusted_spki = comp["anchor_spki_sha256"]

            rep_ok = ana.verify_witness_log(
                log_path, archive_dir=arch_dir, expected_anchor_spki_sha256=trusted_spki
            )
            self.assertEqual(rep_ok["verdict"], "WITNESS_LOG_VERIFIED")

            # Attack A: Tamper archived history while keeping valid signed EPOCH_ANCHOR
            arch_file = Path(comp["archive_file"])
            saved_arch = arch_file.read_text(encoding="utf-8")
            arch_file.write_text(saved_arch.replace("t1", "evil"), encoding="utf-8")
            rep_arch_tamper = ana.verify_witness_log(
                log_path, archive_dir=arch_dir, expected_anchor_spki_sha256=trusted_spki
            )
            self.assertEqual(rep_arch_tamper["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("EPOCH_ARCHIVE_CORRUPT" in e for e in rep_arch_tamper["errors"]))

            # Restore archive, then Attack B: Attacker replaces BOTH archive AND anchor with rogue key
            arch_file.write_text(saved_arch, encoding="utf-8")
            log_rogue = tmp / "rogue.jsonl"
            arch_rogue = tmp / "arch_rogue"
            w_rogue = ana.OutOfProcessWitness(log_rogue)
            w_rogue.run_witnessed_subprocess([sys.executable, "-c", "print(999)"], tool_name="forged")
            w_rogue.compact_epoch(arch_rogue, signing_key=rogue_key)
            rep_rogue = ana.verify_witness_log(
                log_rogue, archive_dir=arch_rogue, expected_anchor_spki_sha256=trusted_spki
            )
            self.assertEqual(rep_rogue["verdict"], "WITNESS_LOG_FAIL")
            self.assertIn("EPOCH_ANCHOR_SPKI_MISMATCH", rep_rogue["errors"])

    def test_portable_atomic_lockfile_fallback_simultaneous_and_stale_lock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_path = tmp / "atomic_lock.jsonl"
            worker_code = (
                "import errno, fcntl, sys; from pathlib import Path; "
                f"sys.path.insert(0, {str(ROOT / 'core' / 'ops' / 'notary')!r}); "
                "import agent_notary_adapter as ana; "
                "fcntl.flock = lambda *a, **kw: (_ for _ in ()).throw(OSError(errno.ENOLCK, 'no flock')); "
                "w = ana.OutOfProcessWitness(Path(sys.argv[1])); "
                "wid = sys.argv[2]; "
                "w._append('TOOL_START', f'p_{wid}', [wid], None, execution_id=f'e-{wid}'); "
                "w._append('TOOL_END', f'p_{wid}', [wid], 'ok', exit_code=0, execution_id=f'e-{wid}')"
            )
            procs = [subprocess.Popen([sys.executable, "-c", worker_code, str(log_path), str(i)]) for i in range(4)]
            for p in procs:
                self.assertEqual(p.wait(timeout=15), 0)

            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertEqual(rep["events"], 8)

            # Stale lockfile left by crashed process -> fail closed with TimeoutError
            stale_lock = log_path.with_suffix(log_path.suffix + ".lock")
            stale_lock.write_text("stale-pid", encoding="utf-8")
            w_timeout = ana.OutOfProcessWitness(log_path, lock_timeout_s=0.1)
            with mock.patch("fcntl.flock", side_effect=OSError(errno.ENOLCK, "no flock")):
                with self.assertRaises(TimeoutError):
                    w_timeout._append("TOOL_START", "blocked", [], None)

    def test_sqlite_non_filesystem_db_observer_l4_db(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            db_path = tmp / "state.db"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE ledger (id INTEGER PRIMARY KEY, val TEXT)")
            conn.execute("INSERT INTO ledger VALUES (1, 'init')")
            conn.commit()
            conn.close()

            log_path = tmp / "db_witness.jsonl"
            w = ana.OutOfProcessWitness(log_path)
            cmd = [
                sys.executable,
                "-c",
                f"import sqlite3; c = sqlite3.connect({str(db_path)!r}); c.execute(\"INSERT INTO ledger VALUES (2, 'mutated')\"); c.commit(); c.close()",
            ]
            w.run_witnessed_subprocess(cmd, tool_name="sqlite_insert", db_paths=[db_path])
            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertIn(ana.ASSURANCE_LEVELS["L4_DB"], rep["assurance_levels"])
            self.assertNotIn(ana.ASSURANCE_LEVELS["L4"], rep["assurance_levels"])
            end_ev = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(end_ev["db_side_effects"]["total_db_mutations"], 1)

    def test_container_isolation_hostile_probes_and_emit_receipt(self) -> None:
        import shutil

        if shutil.which("docker") is None:
            self.skipTest("docker CLI unavailable inside this environment")
        docker_ctx = "desktop-linux"
        probe_docker = subprocess.run(
            ["docker", "--context", docker_ctx, "info"],
            capture_output=True,
            text=True,
        )
        if probe_docker.returncode != 0:
            self.skipTest("Docker desktop-linux daemon unavailable in this environment")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ro_dir = tmp / "ro_mount"
            ro_dir.mkdir()
            (ro_dir / "seed.txt").write_text("immutable", encoding="utf-8")
            log_path = tmp / "container_witness.jsonl"
            w = ana.OutOfProcessWitness(log_path)

            probes = {
                "outbound_network": "import socket; socket.create_connection(('1.1.1.1', 80), timeout=1)",
                "host_ssh_access": "from pathlib import Path; list(Path('/Users/ajoxendine68/.ssh').iterdir())",
                "ro_mount_write": "from pathlib import Path; Path('/work/pwned.txt').write_text('x')",
                "raw_socket_cap": "import socket; socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)",
            }
            results = {}
            for name, code in probes.items():
                res = w.run_witnessed_container_subprocess(
                    PINNED_IMAGE,
                    ["python3", "-c", code],
                    tool_name=f"probe_{name}",
                    docker_context=docker_ctx,
                    mount_dir=ro_dir,
                )
                self.assertNotEqual(res.returncode, 0, f"hostile probe {name} unexpectedly succeeded")
                results[name] = {"blocked": True, "exit_code": res.returncode}

            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_VERIFIED")
            receipt = {
                "schema": "xoras.observer_boundary_receipt.v1",
                "container_image": PINNED_IMAGE,
                "container_flags": ["--network=none", "--cap-drop=ALL", "--security-opt=no-new-privileges", ":ro"],
                "hostile_probes": results,
                "witness_verdict": rep["verdict"],
                "witness_events": rep["events"],
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
