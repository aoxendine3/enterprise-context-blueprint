#!/usr/bin/env python3
"""
Centralized Documentation Truth Audit (Fail-Closed).

Scans tracked active documentation (excluding historical changelogs, archives,
and research/audit snapshots) for:
  1. Lingering UPGP v4 references in active non-historical docs.
  2. Broken local markdown links in public root/docs entrypoints.

Writes `memory/catch_log/DOC_TRUTH_AUDIT_RECEIPT.json` and exits non-zero on failure.
"""

import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RECEIPT_PATH = ROOT / "memory" / "catch_log" / "DOC_TRUTH_AUDIT_RECEIPT.json"

HISTORICAL_PREFIXES = (
    "barn/",
    "memory/timeline/",
    "memory/catch_log/",
    "memory/agent_logs/",
    "docs/audits/",
    "docs/research/",
    "docs/briefings/",
    "docs/releases/",
    "docs/papers/",
    "archive/",
    ".agents/",
)
HISTORICAL_NAMES = {"CHANGELOG.md"}
PUBLIC_ENTRYPOINTS = (
    "README.md",
    "docs/VERIFICATION_MANIFEST.md",
    "docs/products/upgp/README.md",
    ".github/ISSUE_TEMPLATE/bug_report.md",
)


def run_audit() -> dict:
    tracked = subprocess.check_output(["git", "ls-files", "*.md"], cwd=ROOT, text=True).splitlines()
    active_docs = [
        f for f in tracked
        if not f.startswith(HISTORICAL_PREFIXES) and Path(f).name not in HISTORICAL_NAMES
    ]

    v4_violations = []
    for rel in active_docs:
        p = ROOT / rel
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if re.search(r"upgp\s*v?4(\.0)?", txt, re.I):
            v4_violations.append(rel)

    broken_links = []
    for rel in PUBLIC_ENTRYPOINTS:
        p = ROOT / rel
        if not p.is_file():
            broken_links.append({"file": rel, "target": "MISSING_FILE"})
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"\[[^\]]+\]\(([^)#\s]+)", txt):
            tgt = m.group(1).strip()
            if tgt.startswith(("http://", "https://", "mailto:", "file://")):
                continue
            if not (p.parent / tgt).exists() and not (ROOT / tgt).exists():
                broken_links.append({"file": rel, "target": tgt})

    verdict = "DOC_TRUTH_PASS" if (not v4_violations and not broken_links) else "DOC_TRUTH_FAIL"
    receipt = {
        "schema": "xoras.doc_truth_audit.v1",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "verdict": verdict,
        "active_docs_scanned": len(active_docs),
        "v4_violations": v4_violations,
        "broken_public_links": broken_links,
    }
    RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    res = run_audit()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["verdict"] == "DOC_TRUTH_PASS" else 1)
