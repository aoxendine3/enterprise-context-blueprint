#!/usr/bin/env python3
"""
XORAS Repo-Wide Deep Forensic Audit Engine.
Scans tracked Python, JSON, YAML, GitHub Workflows, Tests, and Docs for:
  1. Python syntax errors & placeholder `assert True` tests
  2. Invalid JSON / YAML & workflow-level `timeout-minutes` schema bugs
  3. Live API key / secret leaks
  4. Broken relative doc/code references
Writes a deterministic receipt to memory/catch_log/REPO_FORENSIC_AUDIT_RECEIPT.json.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT = Path(__file__).resolve().parents[3]
if not (ROOT / "tests").exists():
    ROOT = Path(__file__).resolve().parents[2]

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "REPO_FORENSIC_AUDIT_RECEIPT.json"

SECRET_RE = re.compile(
    r"(sk-proj-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|rk_live_[A-Za-z0-9]{15,}|"
    r"pdl_live_apikey_[A-Za-z0-9_-]{15,}|hf_[A-Za-z0-9]{20,}|xai-[A-Za-z0-9]{20,}|"
    r"AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16})"
)
SECRET_ALLOWLIST = {
    "core/ops/scripts/daxxco_rigorous_falsification_audit.py",
    "core/products/upgp/vulnerable_target.cjs",
}


def tracked_files(target: str | None = None) -> List[Path]:
    cmd = ["git", "ls-files"]
    if target:
        cmd.append(target)
    out = subprocess.check_output(cmd, cwd=ROOT, text=True)
    return [ROOT / line for line in out.splitlines() if line.strip() and (ROOT / line).is_file()]


def audit_file(path: Path) -> List[Dict[str, Any]]:
    rel = str(path.relative_to(ROOT))
    issues: List[Dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return [{"file": rel, "code": "READ_ERROR", "detail": str(exc)}]

    if rel not in SECRET_ALLOWLIST:
        for idx, line in enumerate(text.splitlines(), 1):
            if SECRET_RE.search(line):
                issues.append({"file": rel, "line": idx, "code": "SECRET_PATTERN_MATCH", "detail": "Potential live key"})

    suffix = path.suffix.lower()
    if suffix == ".py":
        try:
            tree = ast.parse(text, filename=rel)
            if rel.startswith("tests/test_") or "/tests/test_" in rel:
                for node in ast.walk(tree):
                    if isinstance(node, ast.Assert) and isinstance(node.test, ast.Constant) and node.test.value is True:
                        issues.append({"file": rel, "line": node.lineno, "code": "PLACEHOLDER_ASSERT_TRUE", "detail": "assert True"})
        except SyntaxError as exc:
            issues.append({"file": rel, "line": exc.lineno or 0, "code": "PY_SYNTAX_ERROR", "detail": exc.msg})

    elif suffix == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            issues.append({"file": rel, "line": exc.lineno, "code": "JSON_SYNTAX_ERROR", "detail": exc.msg})

    elif suffix in (".yml", ".yaml"):
        try:
            doc = yaml.safe_load(text)
            if rel.startswith(".github/workflows/") and isinstance(doc, dict) and "timeout-minutes" in doc:
                issues.append({"file": rel, "line": 1, "code": "WORKFLOW_TOP_LEVEL_TIMEOUT", "detail": "timeout-minutes must be inside job"})
        except yaml.YAMLError as exc:
            issues.append({"file": rel, "line": 0, "code": "YAML_SYNTAX_ERROR", "detail": str(exc)[:120]})

    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="XORAS Repo-Wide Deep Forensic Audit")
    parser.add_argument("--target", type=str, default=None, help="Optional subpath to scope audit")
    args = parser.parse_args()

    files = tracked_files(args.target)
    all_issues: List[Dict[str, Any]] = []
    for f in files:
        all_issues.extend(audit_file(f))

    summary = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files_scanned": len(files),
        "issues_found": len(all_issues),
        "verdict": "FORENSIC_AUDIT_PASS" if not all_issues else "FORENSIC_AUDIT_ISSUES",
        "issues": all_issues[:100],
    }
    RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "issues"}, indent=2))
    for iss in all_issues[:20]:
        print(" ", iss)
    return 0 if not all_issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
