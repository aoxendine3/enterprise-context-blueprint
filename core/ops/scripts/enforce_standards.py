#!/usr/bin/env python3
"""WO-3: Self-enforcing standards gate. Exits non-zero on any violation."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def check_standards(min_free_mib: int = 256) -> list[str]:
    failures: list[str] = []

    # 1. No hardcoded gates_total in reality_gate.sh
    rg_text = (ROOT / "core/ops/scripts/reality_gate.sh").read_text(encoding="utf-8")
    if re.search(r'"gates_total":\s*\d+', rg_text):
        failures.append("HARDCODED_GATES_TOTAL: reality_gate.sh must use ${GATES_TOTAL}")

    # 2. Receipt integrity
    receipt_path = ROOT / "memory/catch_log/REALITY_GATE_RECEIPT.json"
    if not receipt_path.exists():
        failures.append("MISSING_RECEIPT: memory/catch_log/REALITY_GATE_RECEIPT.json")
    else:
        r = json.loads(receipt_path.read_text(encoding="utf-8"))
        if r.get("gates_passed", 0) + r.get("gates_failed", 0) != r.get("gates_total", -1):
            failures.append("RECEIPT_COUNT_MISMATCH: gates_passed + gates_failed != gates_total")

    # 3. No tracked AppleDouble (._*) or .DS_Store files
    tracked = subprocess.check_output(["git", "-C", str(ROOT), "ls-files"], text=True).splitlines()
    bad_files = [f for f in tracked if os.path.basename(f).startswith("._") or os.path.basename(f) == ".DS_Store"]
    if bad_files:
        failures.append(f"TRACKED_MACOS_JUNK: {len(bad_files)} files (e.g. {bad_files[0]})")

    # 4. Disk space guard
    free_mib = shutil.disk_usage(ROOT).free // (1024 * 1024)
    if free_mib < min_free_mib:
        failures.append(f"LOW_DISK_SPACE: {free_mib} MiB free < {min_free_mib} MiB floor")

    return failures


if __name__ == "__main__":
    errs = check_standards()
    if errs:
        for e in errs:
            print(f"[FAIL] {e}")
        sys.exit(1)
    print("[PASS] WO-3 self-enforcing standards: 4/4 checks passed")
    sys.exit(0)
