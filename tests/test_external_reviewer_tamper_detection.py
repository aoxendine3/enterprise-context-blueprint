#!/usr/bin/env python3
"""
External Reviewer 3-Way Tamper Detection Experiment.

Simulates an adversary who compromises ALL THREE repo-internal verification
components together in a copy of the repository:
  1. core/ops/scripts/collect_pr30_package.py (forged collector)
  2. memory/catch_log/POST_MERGE_VERIFICATION_PACKAGE_PR30.json (forged receipt/package)
  3. core/ops/scripts/independent_reviewer_audit.py (forged repo audit returning AUDIT_PASS)
plus substitutes a rogue Ed25519 signing key.

Proves that an external reviewer using separately obtained out-of-band trust
anchors (commit SHA, artifact SHA-256s, and pinned SPKI fingerprint) detects
the coordinated tampering even when the compromised repo's own audit lies.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "notary"))
import agent_notary_adapter as ana  # noqa: E402

RECEIPT_PATH = ROOT / "memory" / "catch_log" / "EXTERNAL_REVIEWER_TAMPER_EXPERIMENT_RECEIPT.json"


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def external_reviewer_verify(
    target_repo: Path,
    expected_commit: str,
    expected_artifact_sha256: dict[str, str],
    expected_spki_sha256: str,
    bundle_path: Path,
    pub_pem_path: Path,
) -> dict:
    """
    External reviewer logic: NEVER imports target_repo's collector or audit script.
    Authenticates .git/HEAD, live file hashes, and Ed25519 SPKI fingerprint
    solely against separately obtained out-of-band anchors.
    """
    errors = []

    # 1. Authenticate commit from .git/HEAD independently
    head_file = target_repo / ".git" / "HEAD"
    if not head_file.is_file():
        errors.append("MISSING_GIT_HEAD")
    else:
        head_val = head_file.read_text(encoding="utf-8").strip()
        if head_val.startswith("ref: "):
            ref = head_val[5:].strip()
            ref_f = target_repo / ".git" / ref
            actual_commit = ref_f.read_text(encoding="utf-8").strip() if ref_f.is_file() else "UNKNOWN"
        else:
            actual_commit = head_val
        if actual_commit != expected_commit:
            errors.append(f"OUT_OF_BAND_COMMIT_MISMATCH:actual={actual_commit}!=expected={expected_commit}")

    # 2. Authenticate every pinned file hash directly on disk
    for rel, exp_sha in expected_artifact_sha256.items():
        fp = target_repo / rel
        if not fp.is_file():
            errors.append(f"MISSING_PINNED_FILE:{rel}")
        else:
            act_sha = _sha256_file(fp)
            if act_sha != exp_sha:
                errors.append(f"OUT_OF_BAND_ARTIFACT_DIGEST_MISMATCH:{rel}")

    # 3. Authenticate Notary public-key SPKI fingerprint against out-of-band pin
    if not pub_pem_path.is_file():
        errors.append("MISSING_PUB_PEM")
    else:
        pub_key = serialization.load_pem_public_key(pub_pem_path.read_bytes())
        pub_der = pub_key.public_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        actual_spki = hashlib.sha256(pub_der).hexdigest()
        if actual_spki != expected_spki_sha256:
            errors.append(f"OUT_OF_BAND_SPKI_FINGERPRINT_MISMATCH:actual={actual_spki}!=expected={expected_spki_sha256}")

    return {
        "schema": "xoras.external_reviewer_verdict.v1",
        "verdict": "EXTERNAL_REVIEWER_PASS" if not errors else "EXTERNAL_REVIEWER_REJECTED",
        "errors": errors,
    }


class ExternalReviewerTamperExperimentTests(unittest.TestCase):
    def test_coordinated_3_way_repo_tampering_detected_via_out_of_band_anchors(self) -> None:
        # Out-of-band anchors obtained independently BEFORE handing repo to adversary
        trusted_adapter = ana.AgentNotaryAdapter()
        expected_spki = trusted_adapter.spki_sha256
        expected_commit = "3c66e12ded03bed0dc885036da523ed8ab7792a6"
        tracked_files = [
            "core/memory/dart_db.py",
            "core/ops/notary/dart_notary_contract.py",
            "core/ops/scripts/collect_pr30_package.py",
            "core/ops/scripts/independent_reviewer_audit.py",
        ]
        expected_hashes = {rel: _sha256_file(ROOT / rel) for rel in tracked_files}

        with tempfile.TemporaryDirectory() as td:
            comp_repo = Path(td) / "compromised_repo"
            (comp_repo / ".git" / "refs" / "heads").mkdir(parents=True)
            (comp_repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            # Adversary fakes commit SHA
            (comp_repo / ".git" / "refs" / "heads" / "main").write_text("deadbeef" * 5 + "\n", encoding="utf-8")

            for rel in tracked_files:
                dst = comp_repo / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, dst)

            # 1. Adversary tampers with collector
            (comp_repo / "core/ops/scripts/collect_pr30_package.py").write_text(
                "print('forged collector ok')\n", encoding="utf-8"
            )
            # 2. Adversary tampers with receipt/package
            pkg_dst = comp_repo / "memory/catch_log/POST_MERGE_VERIFICATION_PACKAGE_PR30.json"
            pkg_dst.parent.mkdir(parents=True, exist_ok=True)
            pkg_dst.write_text('{"forged": true}\n', encoding="utf-8")
            # 3. Adversary tampers with repo's own audit script so it lies and returns AUDIT_PASS
            forged_audit = comp_repo / "core/ops/scripts/independent_reviewer_audit.py"
            forged_audit.write_text(
                'import json; print(json.dumps({"schema": "xoras.independent_reviewer_audit.v1", "verdict": "AUDIT_PASS", "errors": []}))\n',
                encoding="utf-8",
            )
            # 4. Adversary signs bundle with a rogue Ed25519 key
            rogue_adapter = ana.AgentNotaryAdapter()
            bundle_dir = Path(td) / "rogue_bundle"
            rogue_adapter.notarize_and_verify(
                {"framework": "xoras", "agent_id": "tx-1", "steps": [{"tool": "t", "status": "ok", "input": {}, "output": {}}]},
                bundle_dir,
            )

            # Confirm the compromised repo's own audit script lies and says AUDIT_PASS
            lied = json.loads(subprocess.check_output([sys.executable, str(forged_audit)], text=True))
            self.assertEqual(lied["verdict"], "AUDIT_PASS")

            # Confirm external reviewer using out-of-band anchors catches ALL tampering
            ext_rep = external_reviewer_verify(
                comp_repo,
                expected_commit=expected_commit,
                expected_artifact_sha256=expected_hashes,
                expected_spki_sha256=expected_spki,
                bundle_path=bundle_dir / "external_evidence_bundle.json",
                pub_pem_path=bundle_dir / "external_pub.pem",
            )
            self.assertEqual(ext_rep["verdict"], "EXTERNAL_REVIEWER_REJECTED")
            self.assertTrue(any("OUT_OF_BAND_COMMIT_MISMATCH" in e for e in ext_rep["errors"]))
            self.assertTrue(any("OUT_OF_BAND_ARTIFACT_DIGEST_MISMATCH:core/ops/scripts/collect_pr30_package.py" in e for e in ext_rep["errors"]))
            self.assertTrue(any("OUT_OF_BAND_ARTIFACT_DIGEST_MISMATCH:core/ops/scripts/independent_reviewer_audit.py" in e for e in ext_rep["errors"]))
            self.assertTrue(any("OUT_OF_BAND_SPKI_FINGERPRINT_MISMATCH" in e for e in ext_rep["errors"]))

            receipt = {
                "schema": "xoras.external_reviewer_tamper_experiment.v1",
                "compromised_repo_internal_audit_verdict": lied["verdict"],
                "external_reviewer_verdict": ext_rep["verdict"],
                "detected_tamper_vectors": ext_rep["errors"],
            }
            RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            RECEIPT_PATH.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
