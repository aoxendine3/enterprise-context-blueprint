"""
XORAS Systems — Sophia Labs CitizenCapsule Sandbox & Sovereignty Tests.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

WORKSPACE_DIR = Path(__file__).resolve().parents[1]
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

from sophia_sdk import CitizenCapsule, FacultyRegistry  # noqa: E402

EXPECTED_CHAIR_IDS = [
    "01_formal_verification",
    "02_systems_and_security",
    "03_distributed_consensus",
    "04_ai_epistemology",
    "05_software_engineering_governance",
    "06_pedagogy_and_mentorship",
]


def test_all_six_chairs_have_isolated_capsule_sandboxes() -> None:
    faculty_dir = WORKSPACE_DIR / "faculty"
    registry = FacultyRegistry(faculty_dir=faculty_dir)
    states = registry.hydrate_all()

    assert [s["chair_id"] for s in states] == EXPECTED_CHAIR_IDS

    db_paths = set()
    manifest_paths = set()
    for chair_id in EXPECTED_CHAIR_IDS:
        chair_dir = faculty_dir / chair_id
        capsule_dir = chair_dir / "capsule"
        db_path = capsule_dir / "capsule_memory.db"
        manifest_path = capsule_dir / "capsule_manifest.json"

        assert capsule_dir.is_dir(), f"Missing capsule/ for {chair_id}"
        assert db_path.is_file(), f"Missing capsule_memory.db for {chair_id}"
        assert manifest_path.is_file(), f"Missing capsule_manifest.json for {chair_id}"

        db_paths.add(db_path.resolve())
        manifest_paths.add(manifest_path.resolve())

        capsule = registry.get_capsule(chair_id)
        capsule.write_state("isolated_marker", {"owner": chair_id, "step": 1})
        assert capsule.read_state("isolated_marker") == {"owner": chair_id, "step": 1}

    assert len(db_paths) == 6
    assert len(manifest_paths) == 6

    # Confirm chair 01's marker does not leak into chair 02..06
    c1 = registry.get_capsule("01_formal_verification")
    c2 = registry.get_capsule("02_systems_and_security")
    assert c1.read_state("isolated_marker")["owner"] == "01_formal_verification"
    assert c2.read_state("isolated_marker")["owner"] == "02_systems_and_security"


def test_cross_chair_and_path_traversal_raises_permission_error(tmp_path: Path) -> None:
    faculty_dir = WORKSPACE_DIR / "faculty"
    registry = FacultyRegistry(faculty_dir=faculty_dir)
    capsule = registry.get_capsule("01_formal_verification")

    other_chair_db = (
        faculty_dir / "02_systems_and_security" / "capsule" / "capsule_memory.db"
    ).resolve()

    traversal_targets = [
        "../SOUL.md",
        "../../02_systems_and_security/capsule/capsule_memory.db",
        "subdir/../../HEARTBEAT.json",
        "/etc/passwd",
        str(other_chair_db),
    ]
    for target in traversal_targets:
        with pytest.raises(PermissionError):
            capsule.resolve_path(target)

    # Symlink escape check in isolated tmp_path chair
    chair_dir = tmp_path / "01_test_chair"
    chair_dir.mkdir(parents=True)
    outside_file = tmp_path / "outside_secret.txt"
    outside_file.write_text("secret", encoding="utf-8")

    tmp_capsule = CitizenCapsule(chair_dir=chair_dir, chair_id="01_test_chair")
    escape_link = tmp_capsule.capsule_dir / "escape_link"
    escape_link.symlink_to(outside_file)
    with pytest.raises(PermissionError):
        tmp_capsule.resolve_path("escape_link")


def test_sovereign_delete_wipes_only_target_chair_capsule() -> None:
    faculty_dir = WORKSPACE_DIR / "faculty"
    registry = FacultyRegistry(faculty_dir=faculty_dir)
    registry.hydrate_all()

    target_chair = "03_distributed_consensus"
    for chair_id in EXPECTED_CHAIR_IDS:
        cap = registry.get_capsule(chair_id)
        cap.write_state("sovereign_test_key", f"payload_for_{chair_id}")

    target_capsule = registry.get_capsule(target_chair)
    result = target_capsule.sovereign_delete()
    assert result["chair_id"] == target_chair
    assert result["status"] == "WIPED_AND_REINITIALIZED"

    # Target chair's state is wiped, but its sandbox files are re-initialized
    assert target_capsule.read_state("sovereign_test_key") is None
    assert target_capsule.db_path.is_file()
    assert target_capsule.manifest_path.is_file()

    # All other 5 chairs remain completely intact
    for chair_id in EXPECTED_CHAIR_IDS:
        if chair_id == target_chair:
            continue
        other_cap = registry.get_capsule(chair_id)
        assert other_cap.read_state("sovereign_test_key") == f"payload_for_{chair_id}"
        assert other_cap.verify_soul_heartbeat_sync() is True

    # Re-hydrate target chair so workspace stays in clean synced state
    registry.hydrate_and_wake(target_chair)
    assert target_capsule.verify_soul_heartbeat_sync() is True


def test_verify_soul_heartbeat_sync_all_six_chairs_and_tamper_detection(tmp_path: Path) -> None:
    faculty_dir = WORKSPACE_DIR / "faculty"
    registry = FacultyRegistry(faculty_dir=faculty_dir)
    registry.hydrate_all()

    for chair_id in EXPECTED_CHAIR_IDS:
        capsule = registry.get_capsule(chair_id)
        assert capsule.verify_soul_heartbeat_sync() is True

    # Tamper detection on an isolated copy of chair 01
    src_chair = faculty_dir / "01_formal_verification"
    copy_faculty = tmp_path / "faculty"
    copy_chair = copy_faculty / "01_formal_verification"
    shutil.copytree(src_chair, copy_chair)

    tmp_registry = FacultyRegistry(faculty_dir=copy_faculty)
    tmp_registry.hydrate_and_wake("01_formal_verification")
    tmp_capsule = tmp_registry.get_capsule("01_formal_verification")
    assert tmp_capsule.verify_soul_heartbeat_sync() is True

    # Tamper with SOUL.md -> sync must fail closed
    soul_path = copy_chair / "SOUL.md"
    soul_path.write_text(soul_path.read_text(encoding="utf-8") + "\n<!-- tampered -->\n", encoding="utf-8")
    assert tmp_capsule.verify_soul_heartbeat_sync() is False

    # Re-hydrating re-syncs digest -> True again
    tmp_registry.hydrate_and_wake("01_formal_verification")
    assert tmp_capsule.verify_soul_heartbeat_sync() is True

    # Tamper with capsule_manifest.json -> sync must fail closed
    manifest = json.loads(tmp_capsule.manifest_path.read_text(encoding="utf-8"))
    manifest["root_digest"] = "0" * 64
    tmp_capsule.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    assert tmp_capsule.verify_soul_heartbeat_sync() is False
