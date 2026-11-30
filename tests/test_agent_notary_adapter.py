#!/usr/bin/env python3
"""Tests proving framework-neutral Agent Notary verification across external agent traces."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "core" / "ops" / "notary"))
sys.path.insert(0, str(REPO_ROOT / "core" / "ops" / "scripts"))
import agent_notary_adapter as ana  # noqa: E402
import verify_bundle_independent as vbi  # noqa: E402


class AgentNotaryAdapterTests(unittest.TestCase):
    def test_langgraph_and_mcp_traces_notarize_and_verify_independently(self):
        adapter = ana.AgentNotaryAdapter()
        for fw, tool in [("langgraph", "sql_read_query"), ("mcp-client", "git_diff_stat")]:
            trace = {
                "framework": fw,
                "agent_id": f"{fw}-worker-1",
                "steps": [
                    {"tool": tool, "input": "SELECT count(*) FROM items", "output": "42", "verified": True},
                    {"tool": "claim_emit", "input": "42 items", "output": "ok", "verified": True},
                ],
            }
            with tempfile.TemporaryDirectory() as td:
                res = adapter.notarize_and_verify(trace, Path(td))
                self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_VERIFIED", res)
                self.assertEqual(res["records_verified"], 2)
                self.assertEqual(res["artifacts_recomputed"], 1)
                self.assertEqual(res["spki_sha256"], adapter.spki_sha256)

    def test_tampered_external_bundle_fails_independent_verification(self):
        adapter = ana.AgentNotaryAdapter()
        trace = {
            "framework": "crewai",
            "agent_id": "researcher-1",
            "steps": [{"tool": "web_fetch", "input": "doc", "output": "ok", "verified": True}],
        }
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            res = adapter.notarize_and_verify(trace, d)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_VERIFIED")
            bp = d / "external_evidence_bundle.json"
            data = json.loads(bp.read_text(encoding="utf-8"))
            data["records"][0]["subject"] = "tampered-step"
            bp.write_text(json.dumps(data), encoding="utf-8")
            bad_res = vbi.verify_bundle(bp, d / "external_pub.pem", expected_spki_sha256=adapter.spki_sha256)
            self.assertEqual(bad_res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertIn("MANIFEST_DIGEST_MISMATCH", bad_res["errors"])


if __name__ == "__main__":
    unittest.main()
