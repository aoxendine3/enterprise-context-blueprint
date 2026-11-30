#!/usr/bin/env python3
"""Tests proving framework-neutral Agent Notary verification and runtime witness reconciliation."""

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
            witness = ana.RuntimeWitnessRecorder(session_id=fw)
            steps = [
                {"tool": tool, "input": "SELECT count(*) FROM items", "output": "42", "verified": True},
                {"tool": "claim_emit", "input": "42 items", "output": "ok", "verified": True},
            ]
            for s in steps:
                witness.record(s["tool"], s["input"], s["output"], s["verified"])
            trace = {"framework": fw, "agent_id": f"{fw}-worker-1", "steps": steps}
            with tempfile.TemporaryDirectory() as td:
                res = adapter.notarize_and_verify(trace, Path(td), witness=witness)
                self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_VERIFIED", res)
                self.assertEqual(res["records_verified"], 2)
                self.assertEqual(res["artifacts_recomputed"], 1)
                self.assertEqual(res["spki_sha256"], adapter.spki_sha256)

    def test_pre_signing_omission_and_fabrication_caught_by_witness(self):
        adapter = ana.AgentNotaryAdapter()
        witness = ana.RuntimeWitnessRecorder()
        s0 = {"tool": "db.query", "input": "SELECT 1", "output": "1", "verified": True}
        s1 = {"tool": "db.delete", "input": "DROP TABLE tmp", "output": "ok", "verified": True}
        witness.record(s0["tool"], s0["input"], s0["output"], True)
        witness.record(s1["tool"], s1["input"], s1["output"], True)

        # Agent omits s1 before signing
        omitted_trace = {"framework": "langgraph", "agent_id": "a1", "steps": [s0]}
        with tempfile.TemporaryDirectory() as td:
            res = adapter.notarize_and_verify(omitted_trace, Path(td), witness=witness)
            self.assertEqual(res["verdict"], "WITNESS_REJECTED")
            self.assertTrue(any(e.startswith("WITNESS_COUNT_MISMATCH:") for e in res["errors"]))

        # Agent fabricates output of s1 before signing
        forged_s1 = {"tool": "db.delete", "input": "DROP TABLE tmp", "output": "skipped", "verified": True}
        forged_trace = {"framework": "langgraph", "agent_id": "a1", "steps": [s0, forged_s1]}
        with tempfile.TemporaryDirectory() as td:
            res2 = adapter.notarize_and_verify(forged_trace, Path(td), witness=witness)
            self.assertEqual(res2["verdict"], "WITNESS_REJECTED")
            self.assertIn("WITNESS_PAYLOAD_MISMATCH:seq=1", res2["errors"])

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
