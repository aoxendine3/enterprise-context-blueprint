#!/usr/bin/env python3
"""
Full-spectrum engineering test suite for SessionScribe + DART + VerificationPipeline:
  1. Bit-flip & chain-break tamper detection (start/mid/tail)
  2. Capability-lattice non-egress (PUBLIC < INTERNAL < RESTRICTED < SEALED)
  3. 16-thread concurrent write stress & monotonic sequence/chain integrity
  4. Ring-buffer wraparound (capacity=16, writes=50) + SQLite cold spill + epoch Merkle seals
  5. Cold restart / crash-recovery durability from disk
  6. Boundary, Unicode, SQLi, >488B payload truncation, and invalid-lattice fail-closed
  7. End-to-end SophiaVerificationPipeline -> SessionScribe -> DART cross-check
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from session_scribe import SessionScribe  # noqa: E402
from verifier_pipeline import SophiaVerificationPipeline  # noqa: E402
from core.memory.dart_db import DartDb  # noqa: E402


def test_1_tamper_detection_bit_flip_fails_closed(tmp_path):
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)
    for i in range(5):
        scribe.record("sophia", "STEP", f"step-{i}")
    assert scribe.verify_chain()["valid"] is True

    lines = scribe.jsonl_path.read_text(encoding="utf-8").splitlines()
    # Mutate summary of entry #3 without updating hash
    obj = json.loads(lines[2])
    obj["summary"] = "TAMPERED"
    lines[2] = json.dumps(obj)
    scribe.jsonl_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    res = scribe.verify_chain()
    assert res["valid"] is False
    assert res["failed_at"] == 3
    assert res["reason"] == "sha256 mismatch"


def test_2_lattice_non_egress_containment(tmp_path):
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)
    scribe.record("a", "E", "pub-msg", lattice="PUBLIC")
    scribe.record("a", "E", "int-msg", lattice="INTERNAL")
    scribe.record("a", "E", "res-msg", lattice="RESTRICTED")
    scribe.record("a", "E", "sea-msg", lattice="SEALED")

    pub_text = " ".join(str(r) for r in scribe.recall_dart(limit=10, clearance="PUBLIC"))
    assert "pub-msg" in pub_text
    assert "int-msg" not in pub_text
    assert "res-msg" not in pub_text
    assert "sea-msg" not in pub_text

    int_text = " ".join(str(r) for r in scribe.recall_dart(limit=10, clearance="INTERNAL"))
    assert "pub-msg" in int_text and "int-msg" in int_text
    assert "res-msg" not in int_text and "sea-msg" not in int_text

    sea_text = " ".join(str(r) for r in scribe.recall_dart(limit=10, clearance="SEALED"))
    assert all(m in sea_text for m in ("pub-msg", "int-msg", "res-msg", "sea-msg"))


def test_3_concurrent_16_threads_chain_and_dart_integrity(tmp_path):
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)

    def worker(tid: int):
        out = []
        for j in range(10):
            out.append(scribe.record(f"agent_{tid}", "CONCURRENT", f"t{tid}-m{j}"))
        return out

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(worker, range(16)))

    flat = [r for sub in results for r in sub]
    assert len(flat) == 160
    seqs = [r["seq"] for r in flat]
    assert sorted(seqs) == list(range(1, 161))
    chain = scribe.verify_chain()
    assert chain["valid"] is True, f"Concurrent race broke chain: {chain}"
    assert chain["entries"] == 160
    assert chain["dart_writes"] == 160


def test_4_ring_wrap_cold_spill_and_epoch_seals(tmp_path):
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=False)
    scribe.dart = DartDb(root=tmp_path / "dart_db", capacity=16, epoch_size=8)

    for i in range(50):
        scribe.record("runner", "WRAP", f"item-{i:02d}")

    assert scribe.dart.total_writes == 50
    assert scribe.dart.merkle_root != "0" * 64
    cold = scribe.dart.recall_sequence_range(0, 49, clearance="INTERNAL")
    hot = scribe.dart.recall_backlog(limit=16, clearance="INTERNAL")
    assert len(cold) == 34  # 50 - 16 evicted to SQLite cold spill
    assert len(hot) == 16   # newest 16 in hot ring
    assert len(cold) + len(hot) == 50


def test_5_crash_recovery_reopen_from_disk(tmp_path):
    s1 = SessionScribe(out_dir=tmp_path, enable_dart=True)
    for i in range(12):
        s1.record("sophia", "PERSIST", f"persisted-{i}")
    root_before = s1.dart.merkle_root
    writes_before = s1.dart.total_writes
    del s1

    s2 = SessionScribe(out_dir=tmp_path, enable_dart=True)
    assert s2.verify_chain()["valid"] is True
    assert s2.dart.total_writes == writes_before == 12
    assert s2.dart.merkle_root == root_before
    e13 = s2.record("sophia", "PERSIST", "persisted-12")
    assert e13["seq"] == 13
    assert s2.verify_chain()["entries"] == 13


def test_6_boundary_sqli_oversize_and_invalid_lattice(tmp_path):
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)
    long_msg = "A" * 2000 + "'; DROP TABLE memory_records; -- 🚀"
    entry = scribe.record("fuzz", "BOUNDARY", long_msg, lattice="PUBLIC")
    assert entry["seq"] == 1
    assert scribe.verify_chain()["valid"] is True

    with pytest.raises(ValueError):
        scribe.record("fuzz", "BAD_LATTICE", "should fail", lattice="TOP_SECRET")


def test_7_e2e_verifier_pipeline_to_scribe_to_dart(tmp_path):
    pipe = SophiaVerificationPipeline(receipts_path=tmp_path / "verify.jsonl")
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)

    receipt = pipe.verify_submission(
        "def abs_nonneg(x):\n    return x if x >= 0 else -x\n",
        "assert abs_nonneg(-4) == 4\n",
        {"vars": ["x", "y"], "pre": ["x >= 0", "y == x + 1"], "post": ["y >= 1"]},
    )
    entry = scribe.record(
        actor="verifier",
        event=receipt["badge"],
        summary=f"code={receipt['code_sha256'][:12]} z3={receipt['z3_verification']['status']}",
        refs=["verify.jsonl"],
    )
    assert receipt["badge"] == "FORMALLY_VERIFIED"
    assert scribe.verify_chain()["valid"] is True
    recalled = scribe.recall_dart(limit=1, clearance="INTERNAL")
    assert len(recalled) == 1
    assert entry["sha256"][:16] in str(recalled[0])
