#!/usr/bin/env python3
"""
XORAS MAXIMUM VERIFICATION GAUNTLET
===================================
Exhaustive, zero-mock local clean-room verification of every layer we built
and claim:
  1. Identity Scope & Kernel Immutability (8/8 probes, 0444 + uchg)
  2. Fail-Closed Reality Gate (9/9 gates)
  3. Identical-Workload Blackboard + MCP Head-to-Head (5/5 vs 0/5)
  4. Lossless Alpha->Beta->Gamma Memory & Fuzz + Concurrency Gauntlet
  5. Upstream Claim Gate (retrieval-span + schema + forced abstention)
  6. MTPO Scale Confluence & SQLite 8x256 Governed CAS
  7. Adversarial Boundary, Cache-Poisoning, Evasion & Tier-5 Gauntlets
  8. Voice & Windows Client Portability Suites
  9. Live Windows Plane 2 (192.168.1.211:11434, num_ctx=4096) Probe

Writes unified receipt to memory/catch_log/MAXIMUM_VERIFICATION_RECEIPT.json.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RECEIPT = ROOT / "memory" / "catch_log" / "MAXIMUM_VERIFICATION_RECEIPT.json"


def run_step(name: str, cmd: list, timeout_s: int = 240) -> dict:
    t0 = time.perf_counter()
    res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout_s)
    dt = round(time.perf_counter() - t0, 3)
    tail = "\n".join((res.stdout + "\n" + res.stderr).strip().splitlines()[-8:])
    return {
        "name": name,
        "cmd": " ".join(cmd),
        "ok": res.returncode == 0,
        "exit_code": res.returncode,
        "duration_s": dt,
        "output_tail": tail,
    }


def main() -> int:
    steps = [
        ("1_identity_scope_and_uchg", [sys.executable, "ops/security/identity_scope_guard.py", "--self-test"]),
        ("2_gamma_chain_verify", [sys.executable, "ops/scripts/retain_recall.py", "verify"]),
        ("3_reality_gate_9of9", ["bash", "ops/scripts/reality_gate.sh"]),
        ("4_blackboard_mcp_head_to_head", [sys.executable, "core/ops/benchmarks/blackboard_mcp_head_to_head.py"]),
        (
            "5_targeted_adversarial_and_unit_suites",
            [
                sys.executable, "-m", "pytest", "-q",
                "tests/test_blackboard_mcp_head_to_head.py",
                "tests/test_retain_recall.py",
                "tests/test_retain_recall_fuzz.py",
                "tests/test_upstream_claim_gate.py",
                "tests/test_windows_sovereign_client.py",
                "tests/test_collective_report_voice.py",
                "tests/test_collective_voice_guard.py",
                "tests/test_mtpo_scale_confluence.py",
                "tests/test_sqlite_governed_cas_8x256.py",
                "tests/test_m1_challenger2_boundary_and_fuzz_gauntlet.py",
                "tests/test_sovra_cache_poisoning_falsification.py",
                "tests/test_adversarial_evasion_corpus.py",
                "tests/test_tier5_adversarial_hardening.py",
            ],
        ),
        (
            "6_windows_plane2_num_ctx_4096_probe",
            [
                sys.executable, "-c",
                "import sys; sys.path.insert(0,'core/ops/scripts'); "
                "from windows_sovereign_client import WindowsSovereignNodeClient; "
                "r = WindowsSovereignNodeClient(model='qwen2.5:0.5b').query('Respond OK if alive.', max_tokens=8, timeout_s=20.0); "
                "print(r); raise SystemExit(0 if r.get('ok') else 1)",
            ],
        ),
    ]

    results = []
    for name, cmd in steps:
        r = run_step(name, cmd)
        results.append(r)
        print(f"[{'PASS' if r['ok'] else 'FAIL'}] {name} ({r['duration_s']}s)", flush=True)

    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    report = {
        "schema": "xoras.maximum_verification_gauntlet.v1",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "verdict": "MAXIMUM_GAUNTLET_PASS" if failed == 0 else "MAXIMUM_GAUNTLET_FAIL",
        "passed": passed,
        "failed": failed,
        "total": len(results),
        "steps": results,
    }
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nVERDICT: {report['verdict']} ({passed}/{len(results)}) -> {RECEIPT}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
