#!/usr/bin/env python3
"""Tests for the browser-independent Agent Notary bundle verifier."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "core" / "ops" / "scripts"))
import verify_bundle_independent as vbi  # noqa: E402


class IndependentBundleVerifierTests(unittest.TestCase):
    def test_shipped_bundle_verifies_independently(self):
        res = vbi.verify_bundle(vbi.DEFAULT_BUNDLE, vbi.DEFAULT_PUB_PEM)
        self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_VERIFIED", res)
        self.assertGreater(res["records_verified"], 800)
        self.assertEqual(res["errors"], [])

    def test_tampered_record_fails_closed(self):
        bundle = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
        bundle["records"][0]["verdict"] = "FAKE_TAMPER"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tampered.json"
            p.write_text(json.dumps(bundle), encoding="utf-8")
            res = vbi.verify_bundle(p, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertIn("MANIFEST_DIGEST_MISMATCH", res["errors"])

    def test_foreign_public_key_fails_closed(self):
        other_pub = ed25519.Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        with tempfile.TemporaryDirectory() as td:
            k = Path(td) / "foreign.pem"
            k.write_bytes(other_pub)
            res = vbi.verify_bundle(vbi.DEFAULT_BUNDLE, k)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any(e.startswith("BAD_SIGNATURE:") for e in res["errors"]))


if __name__ == "__main__":
    unittest.main()
