#!/usr/bin/env python3
"""Adversarial & unit tests for the browser-independent Agent Notary bundle verifier."""

import base64
import hashlib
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
        self.assertEqual(res["spki_sha256"], vbi.DEFAULT_SPKI_SHA256)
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
            self.assertTrue(any(e.startswith("SPKI_FINGERPRINT_MISMATCH:") for e in res["errors"]))
            self.assertTrue(any(e.startswith("BAD_SIGNATURE:") for e in res["errors"]))

    def test_key_and_bundle_substitution_caught_by_trust_anchor(self):
        rogue_priv = ed25519.Ed25519PrivateKey.generate()
        rogue_pub_pem = rogue_priv.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        bundle = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
        unsigned = {k: v for k, v in bundle.items() if k not in vbi.EXCLUDED_KEYS}
        raw = vbi._canonical(unsigned)
        digest = hashlib.sha256(raw).hexdigest()
        bundle["bundle_id"] = digest
        bundle["manifest"]["digest"] = digest
        bundle["signature"] = {
            "algorithm": "Ed25519",
            "encoding": "raw64-hex",
            "value": rogue_priv.sign(raw).hex(),
        }
        with tempfile.TemporaryDirectory() as td:
            bp = Path(td) / "rogue_bundle.json"
            kp = Path(td) / "rogue_pub.pem"
            bp.write_text(json.dumps(bundle), encoding="utf-8")
            kp.write_bytes(rogue_pub_pem)
            res = vbi.verify_bundle(bp, kp)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any(e.startswith("SPKI_FINGERPRINT_MISMATCH:") for e in res["errors"]))

    def test_removed_artifact_and_corrupt_artifact_fail_closed(self):
        bundle = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
        bundle["artifacts"] = []
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "no_art.json"
            p.write_text(json.dumps(bundle), encoding="utf-8")
            res = vbi.verify_bundle(p, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertIn("NO_ARTIFACTS_SHIPPED", res["errors"])

        bundle2 = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
        bundle2["artifacts"][0]["bytes_b64"] = base64.b64encode(b"tampered_bytes").decode("ascii")
        with tempfile.TemporaryDirectory() as td:
            p2 = Path(td) / "bad_art.json"
            p2.write_text(json.dumps(bundle2), encoding="utf-8")
            res2 = vbi.verify_bundle(p2, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res2["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any(e.startswith("ARTIFACT_DIGEST_MISMATCH:") for e in res2["errors"]))

    def test_malformed_duplicate_key_and_nan_json_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            for name, payload in [
                ("bad.json", "{not valid json"),
                ("dup.json", '{"a": 1, "a": 2}'),
                ("nan.json", '{"x": NaN}'),
            ]:
                p = Path(td) / name
                p.write_text(payload, encoding="utf-8")
                res = vbi.verify_bundle(p, vbi.DEFAULT_PUB_PEM)
                self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL", name)
                self.assertTrue(any(e.startswith("JSON_PARSE_ERROR:") for e in res["errors"]), name)

    def test_cli_exit_codes(self):
        self.assertEqual(vbi.main([]), 0)
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.json"
            bad.write_text('{"records": []}', encoding="utf-8")
            self.assertEqual(vbi.main(["--bundle", str(bad)]), 1)

    def test_duplicate_evidence_id_and_bit_flipped_signature_fail_closed(self):
        bundle = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
        bundle["records"][1]["evidence_id"] = bundle["records"][0]["evidence_id"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "dup_eid.json"
            p.write_text(json.dumps(bundle), encoding="utf-8")
            res = vbi.verify_bundle(p, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any(e.startswith("DUPLICATE_OR_MISSING_EVIDENCE_IDS:") for e in res["errors"]))

        bundle2 = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
        sig_val = bundle2["signature"]["value"]
        flipped = ("0" if sig_val[0] != "0" else "1") + sig_val[1:]
        bundle2["signature"]["value"] = flipped
        with tempfile.TemporaryDirectory() as td:
            p2 = Path(td) / "flipped_sig.json"
            p2.write_text(json.dumps(bundle2), encoding="utf-8")
            res2 = vbi.verify_bundle(p2, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res2["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any(e.startswith("BAD_SIGNATURE:") for e in res2["errors"]))

    def test_missing_bundle_and_truncated_signature_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "does_not_exist.json"
            res = vbi.verify_bundle(missing, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any("MISSING_BUNDLE" in e for e in res["errors"]))

            bundle = json.loads(vbi.DEFAULT_BUNDLE.read_text(encoding="utf-8"))
            bundle["signature"]["value"] = bundle["signature"]["value"][:16]
            p = Path(td) / "trunc_sig.json"
            p.write_text(json.dumps(bundle), encoding="utf-8")
            res2 = vbi.verify_bundle(p, vbi.DEFAULT_PUB_PEM)
            self.assertEqual(res2["verdict"], "INDEPENDENT_BUNDLE_FAIL")
            self.assertTrue(any(e.startswith("BAD_SIGNATURE:") for e in res2["errors"]))


if __name__ == "__main__":
    unittest.main()
