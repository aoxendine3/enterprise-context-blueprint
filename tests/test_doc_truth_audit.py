#!/usr/bin/env python3
"""Unit and adversarial regression tests for core/ops/scripts/doc_truth_audit.py."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "core" / "ops" / "scripts"))
import doc_truth_audit as dta  # noqa: E402


class DocTruthAuditTests(unittest.TestCase):
    def test_live_repo_passes_doc_truth_audit(self):
        res = dta.run_audit(REPO_ROOT, write_receipt=False)
        self.assertEqual(res["verdict"], "DOC_TRUTH_PASS", res)
        self.assertEqual(res["v4_violations"], [])
        self.assertEqual(res["broken_public_links"], [])
        self.assertEqual(res["version_mismatches"], [])
        self.assertEqual(res["receipt_mismatches"], [])
        self.assertEqual(res["classification_gaps"], [])

    def test_detects_v4_in_package_json_and_version_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            subprocess.run(["git", "init", "-q"], cwd=r, check=True)
            (r / "docs" / "products" / "upgp").mkdir(parents=True)
            (r / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
            (r / "memory" / "catch_log").mkdir(parents=True)

            (r / "version.json").write_text(json.dumps({"version": "5.0.0-rc.1"}))
            (r / "package.json").write_text(
                json.dumps({"version": "4.0.0", "description": "UPGP v4.0 Ultra"})
            )
            (r / "CITATION.cff").write_text("version: 5.0.0-rc.1\n")
            (r / "README.md").write_text(
                "5.0.0-rc.1 Legacy Fail-Closed Optional Live Experimental [missing](nope.md)\n"
            )
            (r / "memory" / "CURRENT_SYSTEM_STATE.md").write_text(
                "Legacy Fail-Closed Optional Live Experimental\n"
            )
            (r / "docs" / "VERIFICATION_MANIFEST.md").write_text("ok\n")
            (r / "docs" / "products" / "upgp" / "README.md").write_text(
                "git clone https://github.com/aoxendine3/SSOT_Agentic_Brain.git\n"
            )
            (r / ".github" / "ISSUE_TEMPLATE" / "bug_report.md").write_text("ok\n")

            subprocess.run(["git", "add", "."], cwd=r, check=True)
            res = dta.run_audit(r, write_receipt=False)
            self.assertEqual(res["verdict"], "DOC_TRUTH_FAIL")
            self.assertIn("package.json", res["v4_violations"])
            self.assertIn("package.json:4.0.0!=5.0.0-rc.1", res["version_mismatches"])
            self.assertTrue(any(b["target"] == "nope.md" for b in res["broken_public_links"]))
            self.assertIn("docs/products/upgp/README.md", res["obsolete_clone_slugs"])

    def test_detects_receipt_mismatch_and_classification_gaps(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            subprocess.run(["git", "init", "-q"], cwd=r, check=True)
            (r / "docs" / "products" / "upgp").mkdir(parents=True)
            (r / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
            (r / "memory" / "catch_log").mkdir(parents=True)

            (r / "version.json").write_text(json.dumps({"version": "5.0.0-rc.1"}))
            (r / "package.json").write_text(json.dumps({"version": "5.0.0-rc.1"}))
            (r / "CITATION.cff").write_text("version: 5.0.0-rc.1\n")
            (r / "README.md").write_text("5.0.0-rc.1\n")
            (r / "memory" / "CURRENT_SYSTEM_STATE.md").write_text("Live only\n")
            (r / "docs" / "VERIFICATION_MANIFEST.md").write_text("ok\n")
            (r / "docs" / "products" / "upgp" / "README.md").write_text("ok\n")
            (r / ".github" / "ISSUE_TEMPLATE" / "bug_report.md").write_text("ok\n")
            (r / "memory" / "catch_log" / "BLACKBOARD_MCP_HEAD_TO_HEAD_RECEIPT.json").write_text(
                json.dumps({"governed": {"blocked_count": 5, "total_probes": 5}})
            )
            (r / "memory" / "catch_log" / "GOLDEN_GROUNDEDNESS_RECEIPT.json").write_text(
                json.dumps({"pass_rate": 96.0})
            )

            subprocess.run(["git", "add", "."], cwd=r, check=True)
            res = dta.run_audit(r, write_receipt=False)
            self.assertEqual(res["verdict"], "DOC_TRUTH_FAIL")
            self.assertTrue(any("5/5" in m for m in res["receipt_mismatches"]))
            self.assertTrue(any("96.0" in m for m in res["receipt_mismatches"]))
            self.assertTrue(len(res["classification_gaps"]) >= 3)

    def test_missing_version_json_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            r = Path(td)
            subprocess.run(["git", "init", "-q"], cwd=r, check=True)
            (r / "README.md").write_text("ok\n")
            subprocess.run(["git", "add", "."], cwd=r, check=True)
            res = dta.run_audit(r, write_receipt=False)
            self.assertEqual(res["verdict"], "DOC_TRUTH_FAIL")
            self.assertIn("missing:version.json", res["version_mismatches"])


if __name__ == "__main__":
    unittest.main()
