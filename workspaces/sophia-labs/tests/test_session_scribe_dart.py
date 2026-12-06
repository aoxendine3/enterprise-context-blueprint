#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from session_scribe import SessionScribe


def test_session_scribe_syncs_with_dart(tmp_path):
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)
    e1 = scribe.record("sophia", "COURSE_STEP", "Verified Z3 invariant", refs=["verifier_pipeline.py"])
    e2 = scribe.record("student", "CODE_SUBMIT", "Fixed TOCTOU cache race", refs=["cache.py"])

    assert e1["seq"] == 1
    assert e2["seq"] == 2
    assert e2["prev_sha256"] == e1["sha256"]
    assert "dart_seq" in e1 and "dart_seq" in e2
    assert e2["dart_seq"] > e1["dart_seq"]

    chain = scribe.verify_chain()
    assert chain["valid"] is True
    assert chain["entries"] == 2
    assert chain["dart_writes"] >= 2

    recalled = scribe.recall_dart(limit=5, clearance="INTERNAL")
    assert len(recalled) >= 2
