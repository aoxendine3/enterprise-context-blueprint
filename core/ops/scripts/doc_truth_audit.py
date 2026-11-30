#!/usr/bin/env python3
"""
Centralized Documentation & SSOT Truth Audit (Fail-Closed).

Verifies across BOTH Markdown and non-Markdown active repository surfaces:
  1. Zero lingering UPGP v4 references in active docs, package.json, version.json,
     CITATION.cff, and .github/ templates/workflows.
  2. Zero broken local links and zero obsolete clone slugs (`SSOT_Agentic_Brain.git`)
     across public entrypoints.
  3. Cross-file SSOT version parity across `version.json`, `package.json`,
     `CITATION.cff`, and `README.md`.
  4. Live receipt-to-prose truth parity against `GOLDEN_GROUNDEDNESS_RECEIPT.json`
     and `BLACKBOARD_MCP_HEAD_TO_HEAD_RECEIPT.json`.
  5. Explicit architectural status classification (`Legacy`, `Fail-Closed Optional`,
     `Live`, `Experimental`) present in `README.md` and `memory/CURRENT_SYSTEM_STATE.md`.

Writes `memory/catch_log/DOC_TRUTH_AUDIT_RECEIPT.json` and exits non-zero on failure.
"""

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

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
NON_MD_SURFACES = (
    "package.json",
    "version.json",
    "CITATION.cff",
)


def _git_tracked(root: Path, pattern: str) -> List[str]:
    return subprocess.check_output(
        ["git", "ls-files", pattern], cwd=root, text=True
    ).splitlines()


def run_audit(root: Optional[Path] = None, write_receipt: bool = True) -> Dict[str, Any]:
    repo_root = (root or ROOT).resolve()
    tracked_md = _git_tracked(repo_root, "*.md")
    active_docs = [
        f for f in tracked_md
        if not f.startswith(HISTORICAL_PREFIXES) and Path(f).name not in HISTORICAL_NAMES
    ]

    v4_violations: List[str] = []
    for rel in active_docs:
        p = repo_root / rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace")
            if re.search(r"upgp\s*v?4(\.0)?", txt, re.I):
                v4_violations.append(rel)

    # Non-Markdown active surfaces: package.json, version.json, CITATION.cff, .github/
    non_md_candidates = list(NON_MD_SURFACES)
    for wf in _git_tracked(repo_root, ".github/*"):
        if wf not in active_docs:
            non_md_candidates.append(wf)
    for rel in non_md_candidates:
        p = repo_root / rel
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="replace")
            if re.search(r"upgp\s*v?4(\.0)?", txt, re.I):
                v4_violations.append(rel)

    # Public entrypoint link & obsolete slug audit + external URL inventory
    broken_links: List[Dict[str, str]] = []
    obsolete_slugs: List[str] = []
    external_urls = set()
    for rel in PUBLIC_ENTRYPOINTS:
        p = repo_root / rel
        if not p.is_file():
            broken_links.append({"file": rel, "target": "MISSING_FILE"})
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if "SSOT_Agentic_Brain.git" in txt:
            obsolete_slugs.append(rel)
        for u in re.findall(r"https://[^\s)>\"'`]+", txt):
            external_urls.add(u.rstrip(".,;"))
        for m in re.finditer(r"\[[^\]]+\]\(([^)#\s]+)", txt):
            tgt = m.group(1).strip()
            if tgt.startswith(("http://", "https://", "mailto:", "file://")):
                continue
            if not (p.parent / tgt).exists() and not (repo_root / tgt).exists():
                broken_links.append({"file": rel, "target": tgt})

    # Version SSOT cross-check
    version_mismatches: List[str] = []
    expected_version = None
    vj_path = repo_root / "version.json"
    pj_path = repo_root / "package.json"
    cff_path = repo_root / "CITATION.cff"
    readme_path = repo_root / "README.md"

    if vj_path.is_file():
        expected_version = json.loads(vj_path.read_text(encoding="utf-8")).get("version")
    else:
        version_mismatches.append("missing:version.json")

    if expected_version:
        if pj_path.is_file():
            pj_ver = json.loads(pj_path.read_text(encoding="utf-8")).get("version")
            if pj_ver != expected_version:
                version_mismatches.append(f"package.json:{pj_ver}!={expected_version}")
        if cff_path.is_file():
            cff_txt = cff_path.read_text(encoding="utf-8")
            if f"version: {expected_version}" not in cff_txt:
                version_mismatches.append(f"CITATION.cff!={expected_version}")
        if readme_path.is_file():
            rd_txt = readme_path.read_text(encoding="utf-8")
            if expected_version not in rd_txt:
                version_mismatches.append(f"README.md missing {expected_version}")

    # Live receipt-to-prose truth checks
    receipt_mismatches: List[str] = []
    if readme_path.is_file():
        rd_txt = readme_path.read_text(encoding="utf-8")
        bb_path = repo_root / "memory" / "catch_log" / "BLACKBOARD_MCP_HEAD_TO_HEAD_RECEIPT.json"
        if bb_path.is_file():
            bb = json.loads(bb_path.read_text(encoding="utf-8"))
            gov_blocked = bb.get("governed", {}).get("blocked_count")
            gov_total = bb.get("governed", {}).get("total_probes")
            if gov_blocked is not None and gov_total is not None:
                expected_ratio = f"{gov_blocked}/{gov_total}"
                if expected_ratio not in rd_txt:
                    receipt_mismatches.append(f"README.md missing blackboard ratio {expected_ratio}")
        gg_path = repo_root / "memory" / "catch_log" / "GOLDEN_GROUNDEDNESS_RECEIPT.json"
        if gg_path.is_file():
            gg = json.loads(gg_path.read_text(encoding="utf-8"))
            pr = gg.get("pass_rate")
            if pr is not None and str(pr) not in rd_txt:
                receipt_mismatches.append(f"README.md missing golden pass_rate {pr}")

    # Architectural classification guard
    classification_gaps: List[str] = []
    for rel in ("README.md", "memory/CURRENT_SYSTEM_STATE.md"):
        p = repo_root / rel
        if not p.is_file():
            classification_gaps.append(f"missing:{rel}")
            continue
        txt = p.read_text(encoding="utf-8")
        for marker in ("Legacy", "Fail-Closed Optional", "Live", "Experimental"):
            if marker not in txt:
                classification_gaps.append(f"{rel} missing classification:{marker}")

    ok = (
        not v4_violations
        and not broken_links
        and not obsolete_slugs
        and not version_mismatches
        and not receipt_mismatches
        and not classification_gaps
    )
    receipt = {
        "schema": "xoras.doc_truth_audit.v2",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "verdict": "DOC_TRUTH_PASS" if ok else "DOC_TRUTH_FAIL",
        "expected_version": expected_version,
        "active_docs_scanned": len(active_docs),
        "non_md_surfaces_scanned": len(non_md_candidates),
        "v4_violations": v4_violations,
        "broken_public_links": broken_links,
        "obsolete_clone_slugs": obsolete_slugs,
        "version_mismatches": version_mismatches,
        "receipt_mismatches": receipt_mismatches,
        "classification_gaps": classification_gaps,
        "external_urls_count": len(external_urls),
    }
    if write_receipt:
        out_path = repo_root / "memory" / "catch_log" / "DOC_TRUTH_AUDIT_RECEIPT.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    res = run_audit()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["verdict"] == "DOC_TRUTH_PASS" else 1)
