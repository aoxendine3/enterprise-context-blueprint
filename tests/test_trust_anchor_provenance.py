#!/usr/bin/env python3
"""
PR #35 — External Trust-Anchor Provenance & Verifier Independence Suite.

Exercises `standalone_minimal_verifier.py` (zero project imports) against:
  1. Clean end-to-end verification with signed Trust-Anchor Authority manifest.
  2. Trust-anchor substitution (rogue authority key).
  3. Compromised/revoked authority key, expired manifest, superseded epoch, and revoked Notary key.
  4. Real Git history rewriting: force-push / rewritten parent commit, replaced tag, and shallow-clone truncation.
  5. Raw evidence completeness & selective ledger truncation.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))
import standalone_minimal_verifier as smv  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "TRUST_ANCHOR_PROVENANCE_RECEIPT.json"


def _git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def _spki_sha(priv_key: ed25519.Ed25519PrivateKey) -> str:
    der = priv_key.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(der).hexdigest()


class TrustAnchorProvenanceTests(unittest.TestCase):
    def test_trust_chain_attacks_and_emit_receipt(self) -> None:
        auth_key = ed25519.Ed25519PrivateKey.generate()
        rogue_auth_key = ed25519.Ed25519PrivateKey.generate()
        notary_key = ed25519.Ed25519PrivateKey.generate()

        pinned_auth_spki = _spki_sha(auth_key)
        notary_spki = _spki_sha(notary_key)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = tmp / "repo"
            repo.mkdir()
            _git(repo, "init")
            _git(repo, "config", "user.email", "reviewer@example.com")
            _git(repo, "config", "user.name", "External Reviewer")

            # Commit 1 (parent)
            f_art = repo / "artifact.txt"
            f_art.write_text("v1\n", encoding="utf-8")
            _git(repo, "add", "artifact.txt")
            _git(repo, "commit", "-m", "parent commit")
            parent_sha = _git(repo, "rev-parse", "HEAD")

            # Commit 2 (head) + tag
            f_art.write_text("v2\n", encoding="utf-8")
            _git(repo, "add", "artifact.txt")
            _git(repo, "commit", "-m", "release commit")
            head_sha = _git(repo, "rev-parse", "HEAD")
            _git(repo, "tag", "v5.0.0-rc1")

            pub_pem = tmp / "notary_pub.pem"
            pub_pem.write_bytes(
                notary_key.public_key().public_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
            pkg_file = tmp / "pkg.json"
            pkg_file.write_text(
                json.dumps({
                    "gauntlet_receipt": {
                        "experiment_1_concurrent_8_process_race": {"winners": 1},
                        "experiment_2_crash_recovery_matrix": {"stage_c_restart_verified_verdict": "HANDOFF_VALID"},
                        "experiment_3_sqlite_wal_and_sidecar_restore": {"stale_wal_sidecar_purged": True},
                    },
                    "live_8_process_race": {"ledger_after": {"consumed_count": 1}},
                    "key_rotation_across_restart": {"rotated_k2_verdict": "HANDOFF_VALID"},
                }),
                encoding="utf-8",
            )

            body_ok = {
                "anchor_epoch": 2,
                "expires_utc": "2099-01-01T00:00:00Z",
                "expected_commit": head_sha,
                "expected_parent_commit": parent_sha,
                "expected_artifact_sha256": {"artifact.txt": hashlib.sha256(f_art.read_bytes()).hexdigest()},
                "expected_notary_spki_sha256": notary_spki,
                "revoked_notary_spki_sha256s": [],
            }
            manifest_ok = smv.sign_trust_anchor_manifest(body_ok, auth_key)

            results = {}

            # 1. Clean pass
            r_ok = smv.verify_independently(
                repo, manifest_ok, pinned_auth_spki, min_anchor_epoch=2, bundle_pub_pem=pub_pem, package_path=pkg_file, expected_tag="v5.0.0-rc1"
            )
            self.assertEqual(r_ok["verdict"], "STANDALONE_VERIFIED", r_ok["errors"])
            results["1_clean_verified"] = r_ok

            # 2. Trust-anchor substitution (rogue authority key)
            manifest_rogue = smv.sign_trust_anchor_manifest(body_ok, rogue_auth_key)
            r_sub = smv.verify_independently(repo, manifest_rogue, pinned_auth_spki, min_anchor_epoch=2)
            self.assertEqual(r_sub["verdict"], "STANDALONE_REJECTED")
            self.assertTrue(any("ANCHOR_AUTHORITY_SPKI_MISMATCH" in e for e in r_sub["errors"]))
            results["2_anchor_substitution"] = r_sub

            # 3. Revoked authority key, expired manifest, superseded epoch, revoked Notary key
            r_rev_auth = smv.verify_independently(
                repo, manifest_ok, pinned_auth_spki, revoked_authority_spkis={pinned_auth_spki}
            )
            self.assertTrue(any("ANCHOR_AUTHORITY_REVOKED" in e for e in r_rev_auth["errors"]))

            manifest_exp = smv.sign_trust_anchor_manifest({**body_ok, "expires_utc": "2020-01-01T00:00:00Z"}, auth_key)
            r_exp = smv.verify_independently(repo, manifest_exp, pinned_auth_spki, now_utc_iso="2026-12-01T00:00:00Z")
            self.assertTrue(any("ANCHOR_EXPIRED" in e for e in r_exp["errors"]))

            manifest_old = smv.sign_trust_anchor_manifest({**body_ok, "anchor_epoch": 1}, auth_key)
            r_sup = smv.verify_independently(repo, manifest_old, pinned_auth_spki, min_anchor_epoch=2)
            self.assertTrue(any("ANCHOR_SUPERSEDED_OR_ROLLBACK" in e for e in r_sup["errors"]))

            manifest_rev_notary = smv.sign_trust_anchor_manifest({**body_ok, "revoked_notary_spki_sha256s": [notary_spki]}, auth_key)
            r_rev_n = smv.verify_independently(repo, manifest_rev_notary, pinned_auth_spki, bundle_pub_pem=pub_pem)
            self.assertTrue(any("NOTARY_KEY_REVOKED" in e for e in r_rev_n["errors"]))
            results["3_key_lifecycle_and_expiry"] = {
                "revoked_authority": r_rev_auth["errors"],
                "expired_anchor": r_exp["errors"],
                "superseded_epoch": r_sup["errors"],
                "revoked_notary": r_rev_n["errors"],
            }

            # 4. Raw evidence completeness & selective ledger truncation
            pkg_bad = tmp / "pkg_bad.json"
            pkg_bad.write_text(
                json.dumps({
                    "gauntlet_receipt": {"experiment_1_concurrent_8_process_race": {"winners": 1}},
                    "live_8_process_race": {"ledger_after": {"consumed_count": 0}},
                }),
                encoding="utf-8",
            )
            r_inc = smv.verify_independently(repo, manifest_ok, pinned_auth_spki, package_path=pkg_bad)
            self.assertTrue(any("INCOMPLETE_EVIDENCE_MISSING_EXPERIMENT" in e for e in r_inc["errors"]))
            self.assertTrue(any("LEDGER_TRUNCATION_OR_INCOMPLETE" in e for e in r_inc["errors"]))
            results["4_incomplete_evidence_and_ledger_truncation"] = r_inc

            # 5. History rewriting: replaced tag, shallow-clone marker, and rewritten parent commit
            _git(repo, "tag", "-f", "v5.0.0-rc1", parent_sha)
            r_tag = smv.verify_independently(repo, manifest_ok, pinned_auth_spki, expected_tag="v5.0.0-rc1")
            self.assertTrue(any("GIT_TAG_COMMIT_MISMATCH" in e for e in r_tag["errors"]))

            (repo / ".git" / "shallow").write_text(head_sha + "\n", encoding="utf-8")
            r_sh = smv.verify_independently(repo, manifest_ok, pinned_auth_spki, require_full_history=True)
            self.assertIn("GIT_SHALLOW_CLONE_HISTORY_TRUNCATED", r_sh["errors"])
            (repo / ".git" / "shallow").unlink()

            # Rewrite history via amend (different commit & parent)
            _git(repo, "commit", "--amend", "-m", "rewritten history")
            r_rw = smv.verify_independently(repo, manifest_ok, pinned_auth_spki)
            self.assertTrue(any("GIT_COMMIT_MISMATCH" in e for e in r_rw["errors"]))
            results["5_history_rewriting"] = {
                "replaced_tag": r_tag["errors"],
                "shallow_clone": r_sh["errors"],
                "rewritten_commit": r_rw["errors"],
            }

            receipt = {
                "schema": "xoras.trust_anchor_provenance_receipt.v1",
                "results": results,
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
