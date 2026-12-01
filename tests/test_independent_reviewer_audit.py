#!/usr/bin/env python3
"""
Tests for Independent Reviewer Falsification Audit & .git/HEAD Portability.

Covers:
  1. Independent audit passes on committed PR #30 verification package.
  2. Deliberate falsification: concealed race/WAL/key failures rejected.
  3. Manipulated digests, stale evidence, and out-of-band anchor mismatches rejected.
  4. _resolve_git_head() without git binary: detached HEAD, symbolic ref, and packed-refs.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import collect_pr30_package as cpp  # noqa: E402
import independent_reviewer_audit as ira  # noqa: E402

PKG_PATH = ROOT / "memory" / "catch_log" / "POST_MERGE_VERIFICATION_PACKAGE_PR30.json"


class IndependentReviewerAuditTests(unittest.TestCase):
    def test_independent_audit_passes_on_committed_pr30_package(self) -> None:
        rep = ira.audit_verification_package(
            ROOT,
            PKG_PATH,
            expected_commit="3c66e12ded03bed0dc885036da523ed8ab7792a6",
            expected_min_ledger_seq=1,
        )
        self.assertEqual(rep["verdict"], "AUDIT_PASS", rep["errors"])

    def test_deliberate_falsification_collector_concealed_failures(self) -> None:
        base_pkg = json.loads(PKG_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 1. Conceal 2 winners in 8-process race
            p1 = json.loads(json.dumps(base_pkg))
            p1["live_8_process_race"]["process_outcomes"][1]["verdict"] = "HANDOFF_VALID"
            f1 = tmp / "p1.json"
            f1.write_text(json.dumps(p1), encoding="utf-8")
            r1 = ira.audit_verification_package(ROOT, f1)
            self.assertEqual(r1["verdict"], "AUDIT_FAIL")
            self.assertTrue(any("COLLECTOR_CONCEALED_FAILURE:race_counts" in e for e in r1["errors"]))

            # 2. Conceal unpurged WAL sidecar
            p2 = json.loads(json.dumps(base_pkg))
            p2["gauntlet_receipt"]["experiment_3_sqlite_wal_and_sidecar_restore"]["stale_wal_sidecar_purged"] = False
            f2 = tmp / "p2.json"
            f2.write_text(json.dumps(p2), encoding="utf-8")
            r2 = ira.audit_verification_package(ROOT, f2)
            self.assertEqual(r2["verdict"], "AUDIT_FAIL")
            self.assertIn("COLLECTOR_CONCEALED_FAILURE:sqlite_wal_restore_inconsistent", r2["errors"])

            # 3. Conceal accepted revoked key
            p3 = json.loads(json.dumps(base_pkg))
            p3["key_rotation_across_restart"]["revoked_k1_verdict"] = "HANDOFF_VALID"
            f3 = tmp / "p3.json"
            f3.write_text(json.dumps(p3), encoding="utf-8")
            r3 = ira.audit_verification_package(ROOT, f3)
            self.assertEqual(r3["verdict"], "AUDIT_FAIL")
            self.assertIn("COLLECTOR_CONCEALED_FAILURE:key_rotation_or_revocation_failed", r3["errors"])

    def test_manipulated_digest_stale_evidence_and_out_of_band_anchor(self) -> None:
        base_pkg = json.loads(PKG_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 1. Manipulated artifact SHA-256
            p_dig = json.loads(json.dumps(base_pkg))
            p_dig["pr30_artifact_sha256"]["core/memory/dart_db.py"] = "0" * 64
            f_dig = tmp / "p_dig.json"
            f_dig.write_text(json.dumps(p_dig), encoding="utf-8")
            r_dig = ira.audit_verification_package(ROOT, f_dig)
            self.assertEqual(r_dig["verdict"], "AUDIT_FAIL")
            self.assertTrue(any("RECEIPT_DIGEST_MISMATCH:core/memory/dart_db.py" in e for e in r_dig["errors"]))

            # 2. Stale ledger sequence
            r_stale = ira.audit_verification_package(ROOT, PKG_PATH, expected_min_ledger_seq=2)
            self.assertEqual(r_stale["verdict"], "AUDIT_FAIL")
            self.assertTrue(any("STALE_EVIDENCE_OR_COMMIT_MISMATCH" in e for e in r_stale["errors"]))

            # 3. Out-of-band commit & artifact trust anchor mismatch
            r_oob = ira.audit_verification_package(
                ROOT,
                PKG_PATH,
                expected_commit="f" * 40,
                expected_artifact_sha256={"core/memory/dart_db.py": "a" * 64},
            )
            self.assertEqual(r_oob["verdict"], "AUDIT_FAIL")
            self.assertTrue(any("OUT_OF_BAND_COMMIT_MISMATCH" in e for e in r_oob["errors"]))
            self.assertTrue(any("OUT_OF_BAND_TRUST_ANCHOR_MISMATCH" in e for e in r_oob["errors"]))

    def test_git_head_fallback_portability_detached_symbolic_and_packed_refs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            git_dir = tmp / ".git"
            (git_dir / "refs" / "heads").mkdir(parents=True)

            with mock.patch("shutil.which", return_value=None):
                # 1. Detached HEAD
                sha_det = "1111111111111111111111111111111111111111"
                (git_dir / "HEAD").write_text(sha_det + "\n", encoding="utf-8")
                self.assertEqual(cpp._resolve_git_head(tmp), sha_det)

                # 2. Symbolic ref (loose file)
                sha_sym = "2222222222222222222222222222222222222222"
                (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
                (git_dir / "refs" / "heads" / "main").write_text(sha_sym + "\n", encoding="utf-8")
                self.assertEqual(cpp._resolve_git_head(tmp), sha_sym)

                # 3. Packed ref (loose file removed)
                sha_packed = "3333333333333333333333333333333333333333"
                (git_dir / "refs" / "heads" / "main").unlink()
                (git_dir / "packed-refs").write_text(f"# pack-refs\n{sha_packed} refs/heads/main\n", encoding="utf-8")
                self.assertEqual(cpp._resolve_git_head(tmp), sha_packed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
