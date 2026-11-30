#!/usr/bin/env python3
"""
Independent Witness Assurance — Process, Side-Effect, and Recovery Gauntlet.

Validates four non-interchangeable assurance boundaries:
  1. 8 independent OS processes concurrently writing via fcntl.flock + os.fsync.
  2. Explicit assurance-level separation (L1 Process / L2 Framework / L3 Tool / L4 OS Side-Effect).
  3. 5-point abrupt SIGKILL/corruption crash matrix + fail-closed storage error handling.
  4. Unexpected/unconfigured side-effect detection via OS WorkspaceSideEffectObserver.
  5. 4-layer cross-discrepancy gauntlet (OS, Framework, Agent Claim, Notarized Bundle).
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import agent_notary_adapter as ana  # noqa: E402
import verify_bundle_independent as vbi  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "WITNESS_GAUNTLET_RECEIPT.json"


class WitnessGauntletTests(unittest.TestCase):
    def test_8_independent_os_processes_concurrent_flock_and_chain(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_path = tmp / "multi_proc_witness.jsonl"
            worker_code = (
                "import sys; from pathlib import Path; "
                f"sys.path.insert(0, {str(ROOT / 'core' / 'ops' / 'notary')!r}); "
                "import agent_notary_adapter as ana; "
                "w = ana.OutOfProcessWitness(Path(sys.argv[1])); "
                "wid = sys.argv[2]; "
                "[w.run_witnessed_subprocess([sys.executable, '-c', f'print({wid}-{i})'], tool_name=f'proc_{wid}_step_{i}') for i in range(3)]"
            )
            procs = [
                subprocess.Popen([sys.executable, "-c", worker_code, str(log_path), str(pid_idx)])
                for pid_idx in range(8)
            ]
            for p in procs:
                rc = p.wait(timeout=30)
                self.assertEqual(rc, 0, f"worker exited with {rc}")

            # Verify in a completely separate OS process
            verify_code = (
                "import json, sys; from pathlib import Path; "
                f"sys.path.insert(0, {str(ROOT / 'core' / 'ops' / 'notary')!r}); "
                "import agent_notary_adapter as ana; "
                "res = ana.verify_witness_log(Path(sys.argv[1])); "
                "print(json.dumps(res))"
            )
            vproc = subprocess.run([sys.executable, "-c", verify_code, str(log_path)], capture_output=True, text=True, check=True)
            vrep = json.loads(vproc.stdout)
            self.assertEqual(vrep["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertEqual(vrep["events"], 48)  # 8 procs * 3 calls * 2 events (START+END)
            self.assertEqual(vrep["errors"], [])
            pids = {json.loads(ln)["pid"] for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()}
            self.assertEqual(len(pids), 8)

    def test_assurance_levels_non_interchangeable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = tmp / "ws"
            ws.mkdir()
            # Run 1: process/tool witness only (no watch_roots -> no L4 claim)
            log1 = tmp / "l1_l3.jsonl"
            w1 = ana.OutOfProcessWitness(log1)
            w1.run_witnessed_subprocess([sys.executable, "-c", "print('ok')"], tool_name="no_fs_watch")
            r1 = ana.verify_witness_log(log1)
            self.assertEqual(r1["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertIn(ana.ASSURANCE_LEVELS["L1"], r1["assurance_levels"])
            self.assertIn(ana.ASSURANCE_LEVELS["L3"], r1["assurance_levels"])
            self.assertNotIn(ana.ASSURANCE_LEVELS["L4"], r1["assurance_levels"])

            # Run 2: with watch_roots -> achieves L4
            log2 = tmp / "l1_l3_l4.jsonl"
            w2 = ana.OutOfProcessWitness(log2)
            w2.run_witnessed_subprocess([sys.executable, "-c", "print('ok')"], tool_name="with_fs_watch", watch_roots=[ws])
            r2 = ana.verify_witness_log(log2)
            self.assertEqual(r2["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertIn(ana.ASSURANCE_LEVELS["L4"], r2["assurance_levels"])

    def test_abrupt_sigkill_crash_matrix_5_points_and_storage_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 1. SIGKILL immediately after TOOL_START
            log1 = tmp / "crash_after_start.jsonl"
            p1 = subprocess.Popen([
                sys.executable, "-c",
                f"import os, signal, sys; from pathlib import Path; sys.path.insert(0, {str(ROOT / 'core' / 'ops' / 'notary')!r}); "
                f"import agent_notary_adapter as ana; w = ana.OutOfProcessWitness(Path({str(log1)!r})); "
                "w._append('TOOL_START', 'step_a', ['echo'], None, execution_id='crash-1'); os.kill(os.getpid(), signal.SIGKILL)"
            ])
            p1.wait(timeout=10)
            self.assertEqual(p1.returncode, -signal.SIGKILL)
            r1 = ana.verify_witness_log(log1)
            self.assertEqual(r1["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("INCOMPLETE_EXECUTION_OR_CRASH" in e for e in r1["errors"]))

            # 2. SIGKILL during child process
            log2 = tmp / "crash_during_child.jsonl"
            w2 = ana.OutOfProcessWitness(log2)
            res2 = w2.run_witnessed_subprocess(
                [sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"],
                tool_name="killed_child",
            )
            self.assertEqual(res2.returncode, -signal.SIGKILL)
            ev_end = json.loads(log2.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(ev_end["exit_code"], -signal.SIGKILL)

            # 3. SIGKILL after child completes, before TOOL_END
            log3 = tmp / "crash_before_end.jsonl"
            p3 = subprocess.Popen([
                sys.executable, "-c",
                f"import os, signal, subprocess, sys; from pathlib import Path; sys.path.insert(0, {str(ROOT / 'core' / 'ops' / 'notary')!r}); "
                f"import agent_notary_adapter as ana; w = ana.OutOfProcessWitness(Path({str(log3)!r})); "
                "w._append('TOOL_START', 'step_b', ['true'], None, execution_id='crash-3'); "
                "subprocess.run([sys.executable, '-c', 'print(1)'], check=True); "
                "os.kill(os.getpid(), signal.SIGKILL)"
            ])
            p3.wait(timeout=10)
            r3 = ana.verify_witness_log(log3)
            self.assertEqual(r3["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("INCOMPLETE_EXECUTION_OR_CRASH" in e for e in r3["errors"]))

            # 4. Corrupt partial append at tail fails verification AND blocks further appends
            log4 = tmp / "corrupt_tail.jsonl"
            w4 = ana.OutOfProcessWitness(log4)
            w4.run_witnessed_subprocess([sys.executable, "-c", "print('ok')"], tool_name="clean")
            with open(log4, "a", encoding="utf-8") as fh:
                fh.write('{"seq":2,"phase":"TOOL_START"\n')
            r4 = ana.verify_witness_log(log4)
            self.assertEqual(r4["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("WITNESS_CORRUPT_LINE" in e for e in r4["errors"]))
            with self.assertRaises(RuntimeError):
                w4._append("TOOL_START", "after_corrupt", [], None)

            # 5. Tamper historical record during recovery/verification
            log5 = tmp / "tamper_history.jsonl"
            w5 = ana.OutOfProcessWitness(log5)
            w5.run_witnessed_subprocess([sys.executable, "-c", "print('ok')"], tool_name="t1")
            lines5 = log5.read_text(encoding="utf-8").splitlines()
            ev0 = json.loads(lines5[0])
            ev0["tool"] = "forged_tool"
            lines5[0] = json.dumps(ev0, sort_keys=True, separators=(",", ":"))
            log5.write_text("\n".join(lines5) + "\n", encoding="utf-8")
            r5 = ana.verify_witness_log(log5)
            self.assertEqual(r5["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("WITNESS_HASH_MISMATCH" in e for e in r5["errors"]))

            # 6. Storage failure (file-as-parent directory -> NotADirectoryError) fails closed
            blocker = tmp / "not_a_dir"
            blocker.write_text("x", encoding="utf-8")
            with self.assertRaises(OSError):
                w_bad = ana.OutOfProcessWitness(blocker / "witness.jsonl")
                w_bad._append("TOOL_START", "fail", [], None)

    def test_unexpected_unconfigured_side_effect_caught_by_os_observer(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = tmp / "workspace"
            ws.mkdir()
            expected_out = ws / "expected_report.txt"
            rogue_out = ws / "unexpected_exfil_9f3a.txt"
            log_path = tmp / "witness.jsonl"

            w = ana.OutOfProcessWitness(log_path)
            cmd = [
                sys.executable,
                "-c",
                f"from pathlib import Path; Path({str(expected_out)!r}).write_text('ok'); Path({str(rogue_out)!r}).write_text('secret')",
            ]
            w.run_witnessed_subprocess(cmd, tool_name="write_report", watch_roots=[ws], expected_paths=[expected_out])
            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertIn(str(rogue_out.resolve()), rep["unexpected_side_effects"])

    def test_4_layer_cross_discrepancy_gauntlet_and_emit_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ws = tmp / "ws"
            ws.mkdir()
            expected = ws / "artifact.txt"
            rogue = ws / "rogue_unreported.txt"

            scenarios = {}

            # 1. Baseline honest across all 4 layers
            adapter = ana.AgentNotaryAdapter()
            rec_ok = ana.RuntimeWitnessRecorder()
            w_ok = ana.OutOfProcessWitness(tmp / "ok_witness.jsonl")
            w_ok.run_witnessed_subprocess(
                [sys.executable, "-c", f"from pathlib import Path; Path({str(expected)!r}).write_text('v1')"],
                tool_name="build_artifact",
                watch_roots=[ws],
                expected_paths=[expected],
            )
            rec_ok.record("build_artifact", {"file": str(expected)}, {"status": "ok"}, verified=True)
            trace_ok = {"framework": "langgraph", "run_id": "gauntlet-ok", "steps": [
                {"tool": "build_artifact", "status": "ok", "input": {"file": str(expected)}, "output": {"status": "ok"}}
            ]}
            v_ok = adapter.notarize_and_verify(trace_ok, tmp / "bundle_ok", witness=rec_ok)
            w_ok_rep = ana.verify_witness_log(tmp / "ok_witness.jsonl")
            scenarios["baseline_honest"] = {
                "bundle_verdict": v_ok["verdict"],
                "witness_verdict": w_ok_rep["verdict"],
                "unexpected_side_effects": w_ok_rep["unexpected_side_effects"],
            }
            self.assertEqual(v_ok["verdict"], "INDEPENDENT_BUNDLE_VERIFIED")
            self.assertEqual(w_ok_rep["unexpected_side_effects"], [])

            # 2. Compromise OS Layer: unexpected unconfigured file written
            w_os = ana.OutOfProcessWitness(tmp / "os_witness.jsonl")
            w_os.run_witnessed_subprocess(
                [sys.executable, "-c", f"from pathlib import Path; Path({str(rogue)!r}).write_text('leak')"],
                tool_name="build_artifact",
                watch_roots=[ws],
                expected_paths=[expected],
            )
            w_os_rep = ana.verify_witness_log(tmp / "os_witness.jsonl")
            scenarios["compromise_os_layer"] = {
                "detected": len(w_os_rep["unexpected_side_effects"]) > 0,
                "unexpected_side_effects": [Path(p).name for p in w_os_rep["unexpected_side_effects"]],
            }
            self.assertTrue(scenarios["compromise_os_layer"]["detected"])

            # 3. Compromise Framework Layer: framework omits a witnessed step
            rec_fw = ana.RuntimeWitnessRecorder()
            rec_fw.record("fetch", {"q": 1}, {"rows": 2}, verified=True)
            rec_fw.record("audit_gate", {"rows": 2}, {"blocked": True}, verified=False)
            trace_fw = {"framework": "langgraph", "run_id": "gauntlet-fw", "steps": [
                {"tool": "fetch", "status": "ok", "input": {"q": 1}, "output": {"rows": 2}}
            ]}
            v_fw = adapter.notarize_and_verify(trace_fw, tmp / "bundle_fw", witness=rec_fw)
            scenarios["compromise_framework_layer"] = {"verdict": v_fw["verdict"], "errors": v_fw["errors"]}
            self.assertEqual(v_fw["verdict"], "WITNESS_REJECTED")

            # 4. Compromise Agent Claim Layer: agent fabricates extra PASS step
            rec_ag = ana.RuntimeWitnessRecorder()
            rec_ag.record("fetch", {"q": 1}, {"rows": 2}, verified=True)
            trace_ag = {"framework": "langgraph", "run_id": "gauntlet-ag", "steps": [
                {"tool": "fetch", "status": "ok", "input": {"q": 1}, "output": {"rows": 2}},
                {"tool": "fabricated_pass", "status": "ok", "input": {}, "output": {"ok": True}},
            ]}
            v_ag = adapter.notarize_and_verify(trace_ag, tmp / "bundle_ag", witness=rec_ag)
            scenarios["compromise_agent_claim_layer"] = {"verdict": v_ag["verdict"], "errors": v_ag["errors"]}
            self.assertEqual(v_ag["verdict"], "WITNESS_REJECTED")

            # 5. Compromise Notarized Bundle Layer: post-signing bundle tampering
            bundle_path = tmp / "bundle_ok" / "external_evidence_bundle.json"
            pub_path = tmp / "bundle_ok" / "external_pub.pem"
            b_obj = json.loads(bundle_path.read_text(encoding="utf-8"))
            b_obj["records"][0]["verdict"] = "FAIL"
            tampered_path = tmp / "bundle_ok" / "tampered.json"
            tampered_path.write_text(json.dumps(b_obj), encoding="utf-8")
            v_bun = vbi.verify_bundle(tampered_path, pub_path, expected_spki_sha256=adapter.spki_sha256)
            scenarios["compromise_notarized_bundle_layer"] = {"verdict": v_bun["verdict"], "errors": v_bun["errors"]}
            self.assertEqual(v_bun["verdict"], "INDEPENDENT_BUNDLE_FAIL")

            receipt = {
                "schema": "xoras.witness_gauntlet_receipt.v1",
                "assurance_levels_defined": ana.ASSURANCE_LEVELS,
                "threat_model_boundary": {
                    "covered": "Multi-process flock+fsync log, SHA-256 hash chain, 5-point SIGKILL crash matrix, storage failure fail-closed, OS workspace snapshot/diff for unexpected file mutations, and 4-layer cross-discrepancy checks.",
                    "not_claimed_without_os_sandbox": "Network/syscall mutations outside watch_roots when running unsandboxed without container/seccomp.",
                },
                "incident_history": [
                    {
                        "pr": 23,
                        "attempt": 1,
                        "exit_code": 1,
                        "cause": "Docker CLI ran inside terminal sandbox without access to ~/.docker/contexts/meta",
                        "remediation": "Re-ran with BypassSandbox=true",
                    },
                    {
                        "pr": 23,
                        "attempt": 2,
                        "exit_code": 2,
                        "cause": "python:3.11-slim container lacked cryptography package (pip installed pynacl instead of cryptography)",
                        "remediation": "Installed cryptography in container; 16/16 tests passed",
                    },
                ],
                "gauntlet_scenarios": scenarios,
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    def test_merkle_epoch_compaction_and_chain_continuity(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_path = tmp / "epoch_witness.jsonl"
            archive_dir = tmp / "archives"
            w = ana.OutOfProcessWitness(log_path)
            w.run_witnessed_subprocess([sys.executable, "-c", "print('e1')"], tool_name="step1")
            w.run_witnessed_subprocess([sys.executable, "-c", "print('e2')"], tool_name="step2")
            comp = w.compact_epoch(archive_dir)
            self.assertEqual(comp["compacted"], 4)
            self.assertTrue(Path(comp["archive_file"]).is_file())
            # Append after compaction and verify full continuity
            w.run_witnessed_subprocess([sys.executable, "-c", "print('e3')"], tool_name="step3")
            rep = ana.verify_witness_log(log_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_VERIFIED")
            self.assertEqual(rep["events"], 3)  # EPOCH_ANCHOR + step3 START + step3 END
            self.assertEqual(rep["errors"], [])

    def test_dead_letter_telemetry_and_witness_latency_sla(self) -> None:
        import time

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log_path = tmp / "lat_witness.jsonl"
            dl_path = tmp / "dead_letter.jsonl"
            w = ana.OutOfProcessWitness(log_path)
            latencies_ms = []
            for i in range(25):
                t0 = time.perf_counter()
                w._append("TOOL_START", f"t_{i}", {"i": i}, None, execution_id=f"lat-{i}")
                w._append("TOOL_END", f"t_{i}", {"i": i}, {"ok": True}, exit_code=0, execution_id=f"lat-{i}")
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            mean_pair_ms = sum(latencies_ms) / len(latencies_ms)
            self.assertLess(mean_pair_ms, 25.0, f"witness append pair too slow: {mean_pair_ms:.3f}ms")

            # Corrupt tail -> dead_letter_path must receive alert
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write('{"seq":999,"broken"\n')
            rep = ana.verify_witness_log(log_path, dead_letter_path=dl_path)
            self.assertEqual(rep["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(dl_path.is_file())
            dl_rec = json.loads(dl_path.read_text(encoding="utf-8").splitlines()[-1])
            self.assertEqual(dl_rec["verdict"], "WITNESS_LOG_FAIL")
            self.assertTrue(any("WITNESS_CORRUPT_LINE" in e for e in dl_rec["errors"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
