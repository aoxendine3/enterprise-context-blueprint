#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from archive_manager import ArchiveManager
from session_scribe import SessionScribe


def test_archive_index_card_lifecycle_and_usb_verify(tmp_path):
    mac_dir = tmp_path / "mac"
    usb_dir = tmp_path / "usb"
    mac_dir.mkdir()
    usb_dir.mkdir()

    src = mac_dir / "sample_artifact.bin"
    src.write_bytes(b"XORAS-ARCHIVE-PAYLOAD-" * 100)

    scribe = SessionScribe(out_dir=tmp_path / "scribe", enable_dart=True)
    mgr = ArchiveManager(
        index_jsonl=tmp_path / "ARCHIVE_INDEX.jsonl",
        index_md=tmp_path / "ARCHIVE_INDEX.md",
        usb_root=usb_dir,
        scribe=scribe,
    )
    card = mgr.archive_file(src, category="03_XORAS_Showcases_and_Launch", remove_source=True)
    assert not src.exists()
    assert Path(card["archive_usb_path"]).exists()

    hits = mgr.lookup("sample_artifact")
    assert len(hits) == 1
    assert hits[0]["sha256"] == card["sha256"]

    ver = mgr.verify_index(check_usb_files=True)
    assert ver["valid"] is True
    assert ver["cards"] == 1
    assert scribe.verify_chain()["valid"] is True
