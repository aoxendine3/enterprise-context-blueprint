#!/usr/bin/env python3
"""
Sophia Labs / XORAS Systems — Tiered Library-Index Archival & Handoff Manager.
Maintains a hash-chained index card catalog on the Mac while offloading cold
assets to /Volumes/Untitled with SHA-256 verification and DART/Scribe sync.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from session_scribe import SessionScribe

DEFAULT_USB_ROOT = Path("/Volumes/Untitled")
REPO_ROOT = Path(__file__).resolve().parents[2]
MAC_INDEX_JSONL = REPO_ROOT / "memory" / "catch_log" / "ARCHIVE_INDEX.jsonl"
MAC_INDEX_MD = REPO_ROOT / "memory" / "catch_log" / "ARCHIVE_INDEX.md"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class ArchiveManager:
    def __init__(
        self,
        index_jsonl: Path = MAC_INDEX_JSONL,
        index_md: Path = MAC_INDEX_MD,
        usb_root: Path = DEFAULT_USB_ROOT,
        scribe: Optional[SessionScribe] = None,
    ):
        self.index_jsonl = index_jsonl
        self.index_md = index_md
        self.usb_root = usb_root
        self.index_jsonl.parent.mkdir(parents=True, exist_ok=True)
        self.scribe = scribe or SessionScribe()

    def _append_card(self, card: Dict[str, Any]) -> Dict[str, Any]:
        prev = "GENESIS"
        card_num = 1
        if self.index_jsonl.exists():
            lines = [ln for ln in self.index_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if lines:
                last = json.loads(lines[-1])
                prev = last.get("entry_sha256", "GENESIS")
                card_num = int(last.get("card_num", len(lines))) + 1

        entry = dict(card, card_num=card_num, prev_sha256=prev)
        entry["entry_sha256"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()

        with self.index_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

        self._render_markdown()
        return entry

    def _render_markdown(self) -> None:
        lines = [
            "# Tiered Archive Library Index",
            "",
            "Tracks every asset offloaded from Mac hot storage to USB cold storage with SHA-256 chain-of-custody.",
            "",
            "| # | Category | Source (Mac) | Destination (USB) | Size (MB) | SHA-256 |",
            "|---:|---|---|---|---:|---|",
        ]
        if self.index_jsonl.exists():
            for ln in self.index_jsonl.read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                c = json.loads(ln)
                mb = c.get("bytes", 0) / (1024 * 1024)
                lines.append(
                    f"| {c['card_num']} | `{c['category']}` | `{c['source_mac_path']}` | `{c['archive_usb_path']}` | {mb:.2f} | `{c['sha256'][:12]}` |"
                )
        self.index_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def archive_file(self, src: Path, category: str, remove_source: bool = True) -> Dict[str, Any]:
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Source file not found: {src}")
        if not self.usb_root.exists():
            raise RuntimeError(f"USB volume not mounted: {self.usb_root}")

        src_hash = sha256_file(src)
        size_bytes = src.stat().st_size
        usb_resolved = self.usb_root.resolve()
        dest_dir = (usb_resolved / category).resolve()
        if not dest_dir.is_relative_to(usb_resolved) or dest_dir == usb_resolved:
            raise PermissionError(f"Archive category escapes usb_root: {category!r}")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        shutil.copyfile(str(src), str(dest))
        dest_hash = sha256_file(dest)
        if src_hash != dest_hash:
            dest.unlink(missing_ok=True)
            raise RuntimeError(f"SHA-256 verification failed for {src} -> {dest}")

        if remove_source:
            src.unlink()

        entry = self._append_card({
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "category": category,
            "source_mac_path": str(src),
            "archive_usb_path": str(dest),
            "bytes": size_bytes,
            "sha256": dest_hash,
            "source_removed": remove_source,
        })
        self.scribe.record(
            actor="archive_manager",
            event="ASSET_ARCHIVED",
            summary=f"Card #{entry['card_num']} [{category}] {src.name} -> {dest} ({size_bytes} B, sha256={dest_hash[:12]})",
            refs=[str(self.index_jsonl), str(dest)],
        )
        return entry

    def register_existing(self, source_mac_path: str, archive_usb_path: Path, category: str) -> Dict[str, Any]:
        """Register an already-offloaded USB file into the Mac library index card."""
        if not archive_usb_path.exists():
            raise FileNotFoundError(f"Archived USB file missing: {archive_usb_path}")
        h = sha256_file(archive_usb_path)
        sz = archive_usb_path.stat().st_size
        return self._append_card({
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "category": category,
            "source_mac_path": source_mac_path,
            "archive_usb_path": str(archive_usb_path),
            "bytes": sz,
            "sha256": h,
            "source_removed": True,
        })

    def lookup(self, query: str) -> List[Dict[str, Any]]:
        if not self.index_jsonl.exists():
            return []
        q = query.lower()
        hits = []
        for ln in self.index_jsonl.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            c = json.loads(ln)
            if q in c.get("source_mac_path", "").lower() or q in c.get("archive_usb_path", "").lower() or q in c.get("category", "").lower():
                hits.append(c)
        return hits

    def verify_index(self, check_usb_files: bool = False) -> Dict[str, Any]:
        if not self.index_jsonl.exists():
            return {"valid": True, "cards": 0}
        try:
            raw_text = self.index_jsonl.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            return {"valid": False, "failed_at": 1, "reason": f"corrupt utf-8 encoding: {exc}"}
        lines = [ln for ln in raw_text.splitlines() if ln.strip()]
        expected_prev = "GENESIS"
        for idx, ln in enumerate(lines, start=1):
            try:
                obj = json.loads(ln)
            except json.JSONDecodeError as exc:
                return {"valid": False, "failed_at": idx, "reason": f"corrupt json: {exc}"}
            if not isinstance(obj, dict):
                return {"valid": False, "failed_at": idx, "reason": "card is not a JSON object"}
            if obj.get("prev_sha256") != expected_prev:
                return {"valid": False, "failed_at": idx, "reason": "prev_sha256 mismatch"}
            claimed = obj.get("entry_sha256")
            body = {k: v for k, v in obj.items() if k != "entry_sha256"}
            actual = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
            if claimed != actual:
                return {"valid": False, "failed_at": idx, "reason": "entry_sha256 mismatch"}
            if check_usb_files:
                up = Path(obj["archive_usb_path"])
                if not up.exists() or sha256_file(up) != obj["sha256"]:
                    return {"valid": False, "failed_at": idx, "reason": f"usb file missing or hash mismatch: {up}"}
            expected_prev = claimed
        return {"valid": True, "cards": len(lines), "head_sha256": expected_prev}


def main() -> int:
    ap = argparse.ArgumentParser(description="Library Index Card Archive Manager")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ar = sub.add_parser("archive")
    ar.add_argument("--src", required=True)
    ar.add_argument("--category", required=True)
    ar.add_argument("--keep-source", action="store_true")
    lk = sub.add_parser("lookup")
    lk.add_argument("query")
    vf = sub.add_parser("verify")
    vf.add_argument("--check-usb", action="store_true")
    args = ap.parse_args()

    mgr = ArchiveManager()
    if args.cmd == "archive":
        print(json.dumps(mgr.archive_file(Path(args.src), args.category, remove_source=not args.keep_source), indent=2))
        return 0
    if args.cmd == "lookup":
        print(json.dumps(mgr.lookup(args.query), indent=2))
        return 0
    res = mgr.verify_index(check_usb_files=args.check_usb)
    print(json.dumps(res))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
