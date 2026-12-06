"""
XORAS Systems — Sophia Labs Faculty Hydration & Heartbeat Tests.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

WORKSPACE_DIR = Path(__file__).resolve().parents[1]
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

from sophia_sdk import FacultyRegistry  # noqa: E402

EXPECTED_CHAIR_IDS = [
    "01_formal_verification",
    "02_systems_and_security",
    "03_distributed_consensus",
    "04_ai_epistemology",
    "05_software_engineering_governance",
    "06_pedagogy_and_mentorship",
]

REQUIRED_CONTRACT_REFS = [
    "SOUL.md",
    "profile.json",
    "HEARTBEAT.json",
    "../../silicon_bridge.py",
    "../../scoped_primitives.py",
    "../../innovator_engine.py",
    "../../org_coordinator.py",
    "../../session_scribe.py",
    "../../receipts/AGI_5_LEVEL_ROADMAP.md",
]

FORBIDDEN_EXTERNAL_BRANDS = (
    "openclaw",
    "anthropic",
    "claude",
    "chatgpt",
    "openai",
    "langchain",
    "langgraph",
    "crewai",
    "autogen",
    "cursor",
    "windsurf",
    "devin",
)


def test_all_six_chairs_have_complete_root_contract_and_zero_external_branding() -> None:
    faculty_dir = WORKSPACE_DIR / "faculty"
    registry = FacultyRegistry(faculty_dir=faculty_dir)
    assert registry.chair_ids() == EXPECTED_CHAIR_IDS

    for chair_id in EXPECTED_CHAIR_IDS:
        chair_dir = faculty_dir / chair_id
        assert chair_dir.is_dir(), f"Missing chair directory: {chair_dir}"

        for fname in ("SOUL.md", "AGENTS.md", "HEARTBEAT.json", "profile.json"):
            fpath = chair_dir / fname
            assert fpath.is_file(), f"Missing {fname} for {chair_id}"
            text = fpath.read_text(encoding="utf-8")
            lowered = text.lower()
            for brand in FORBIDDEN_EXTERNAL_BRANDS:
                assert not re.search(rf"\b{re.escape(brand)}\b", lowered), (
                    f"External branding '{brand}' found in {fpath}"
                )

        agents_text = (chair_dir / "AGENTS.md").read_text(encoding="utf-8")
        assert "XORAS Systems" in agents_text
        for ref in REQUIRED_CONTRACT_REFS:
            assert ref in agents_text, f"{chair_id}/AGENTS.md missing ref {ref}"
            resolved = (chair_dir / ref).resolve()
            assert resolved.exists(), f"Bound contract target missing on disk: {resolved}"

        hb = json.loads((chair_dir / "HEARTBEAT.json").read_text(encoding="utf-8"))
        assert hb["chair_id"] == chair_id
        for key in (
            "chair_id",
            "status",
            "last_wake_utc",
            "root_digest",
            "capabilities",
            "bound_modules",
        ):
            assert key in hb, f"{chair_id}/HEARTBEAT.json missing key {key}"
        assert isinstance(hb["capabilities"], list) and len(hb["capabilities"]) > 0
        assert isinstance(hb["bound_modules"], list) and len(hb["bound_modules"]) >= len(
            REQUIRED_CONTRACT_REFS
        )


def test_hydrate_and_wake_deterministic_digest_and_unknown_chair() -> None:
    registry = FacultyRegistry(faculty_dir=WORKSPACE_DIR / "faculty")

    with pytest.raises(KeyError):
        registry.hydrate_and_wake("99_nonexistent")

    state1 = registry.hydrate_and_wake("01_formal_verification")
    state2 = registry.hydrate_and_wake("01_formal_verification")

    assert state1["chair_id"] == "01_formal_verification"
    assert state1["status"] == "HYDRATED"
    assert state1["last_wake_utc"] is not None
    assert len(state1["root_digest"]) == 64
    assert state1["root_digest"] == state2["root_digest"]
    assert "profile" in state1 and "soul_markdown" in state1 and "agents_markdown" in state1


def test_hydrate_all_updates_all_six_heartbeats() -> None:
    faculty_dir = WORKSPACE_DIR / "faculty"
    registry = FacultyRegistry(faculty_dir=faculty_dir)

    states = registry.hydrate_all()
    assert len(states) == 6
    assert [s["chair_id"] for s in states] == EXPECTED_CHAIR_IDS

    for state in states:
        cid = state["chair_id"]
        assert state["status"] == "HYDRATED"
        assert state["last_wake_utc"]
        assert len(state["root_digest"]) == 64

        hb_on_disk = json.loads((faculty_dir / cid / "HEARTBEAT.json").read_text(encoding="utf-8"))
        assert hb_on_disk["chair_id"] == cid
        assert hb_on_disk["status"] == "HYDRATED"
        assert hb_on_disk["last_wake_utc"] == state["last_wake_utc"]
        assert hb_on_disk["root_digest"] == state["root_digest"]


def test_validator_and_witness_must_be_distinct_local_models() -> None:
    import pytest
    from sophia_sdk import assert_distinct_local_models

    # Distinct local Mac vs Windows LAN local model succeeds
    res = assert_distinct_local_models(
        validator_endpoint="http://127.0.0.1:8088/v1/chat/completions",
        validator_model="qwen4-mac-local",
        witness_endpoint="http://192.168.1.50:8088/v1/chat/completions",
        witness_model="qwen4-windows-local",
    )
    assert res["separated"] is True
    assert res["local_only"] is True

    # Same model fails closed
    with pytest.raises(ValueError, match="distinct models"):
        assert_distinct_local_models(
            validator_endpoint="http://127.0.0.1:8088/v1/chat/completions",
            validator_model="qwen4-local",
            witness_endpoint="http://192.168.1.50:8088/v1/chat/completions",
            witness_model="qwen4-local",
        )

    # External cloud/non-local endpoint fails closed
    with pytest.raises(ValueError, match="local/LAN only"):
        assert_distinct_local_models(
            validator_endpoint="http://127.0.0.1:8088/v1/chat/completions",
            validator_model="qwen4-mac-local",
            witness_endpoint="https://api.example-cloud.com/v1/chat",
            witness_model="cloud-witness",
        )
