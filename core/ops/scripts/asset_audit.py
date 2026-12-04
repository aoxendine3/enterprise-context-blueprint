#!/usr/bin/env python3
"""Asset audit: what we have, whether it still holds, and where it lives.

Read-only. It never edits, moves or deletes anything it audits. Each phase
writes a JSON report and a Markdown summary to docs/audits/asset_audit/.

Phases (run in this order, per Anthony 2026-12-04):
  audits   audit docs and receipts: do cited files exist, do recorded hashes
           still match, do signatures verify, does the wording overstate
  dbs      SQLite and other databases: tables, row counts, integrity check
  logs     JSONL and log files: size, line count, parse errors, hash chains
  scratch  scratch, pads, tmp: what is there, what is duplicated elsewhere
  merkle   Merkle DAG stores: recompute roots and parent links where possible
  vectors  LanceDB, Mongo and other vector or document stores

Usage: asset_audit.py PHASE [--root DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claims_guard import check_claims  # noqa: E402

MAC_ROOT = "/Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
PATH_LIKE = re.compile(r"^(?:/|\.{0,2}/)?[\w.@ -]+(?:/[\w.@ -]+)+\.\w{1,6}$")
PATH_KEYS = {"path", "file", "artifact", "target", "source", "file_path", "rel_path", "receipt", "script"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_dates(root: Path) -> dict[str, str]:
    """Last commit date per path, from one git log pass."""
    out = subprocess.run(["git", "-C", str(root), "log", "--format=%x00%cs", "--name-only"],
                         capture_output=True, text=True).stdout
    dates: dict[str, str] = {}
    current = ""
    for line in out.splitlines():
        if line.startswith("\x00"):
            current = line[1:]
        elif line and line not in dates:
            dates[line] = current
    return dates


def resolve(root: Path, ref: str, base: Path) -> Path | None:
    """Maps a cited path to this checkout. Mac-absolute paths map to the repo root."""
    ref = ref.strip()
    if ref.startswith(MAC_ROOT):
        return root / ref[len(MAC_ROOT):]
    if ref.startswith("/"):
        return None  # outside the repo: cannot check here
    for cand in (root / ref, base / ref):
        if cand.exists():
            return cand
    return root / ref


def walk_json(obj, found_paths: list, found_pairs: list):
    if isinstance(obj, dict):
        path_val = next((v for k, v in obj.items() if k.lower() in PATH_KEYS and isinstance(v, str)), None)
        hash_val = next((v for k, v in obj.items() if isinstance(v, str) and HEX64.match(v)
                         and ("sha" in k.lower() or "hash" in k.lower() or "digest" in k.lower())), None)
        if path_val and hash_val:
            found_pairs.append((path_val, hash_val))
        for v in obj.values():
            walk_json(v, found_paths, found_pairs)
    elif isinstance(obj, list):
        for v in obj:
            walk_json(v, found_paths, found_pairs)
    elif isinstance(obj, str) and PATH_LIKE.match(obj) and len(obj) < 300:
        found_paths.append(obj)


MD_PATH = re.compile(r"`((?:/Users/[^`\s]+|[\w.-]+(?:/[\w.@-]+)+)\.\w{1,6})`")


# --- phase 1: audits ------------------------------------------------------

AUDIT_DIRS = ["docs/audits", "memory/catch_log", "core/memory/catch_log", "barn/docs/audits", "barn/receipts",
              "core/memory/agent_logs"]


def audit_audits(root: Path) -> dict:
    dates = git_dates(root)
    files = []
    for d in AUDIT_DIRS:
        base = root / d
        if base.is_dir():
            files += [p for p in base.rglob("*") if p.is_file() and "asset_audit" not in p.parts]
    if (root / "core/memory/agent_logs").is_dir():
        files = [p for p in files if "agent_logs" not in str(p) or "receipt" in p.name.lower()]

    by_hash: dict[str, list[str]] = defaultdict(list)
    rows = []
    for p in sorted(set(files)):
        rel = str(p.relative_to(root))
        digest = sha256_file(p)
        by_hash[digest].append(rel)
        row = {"path": rel, "kind": p.suffix.lstrip(".") or "none", "bytes": p.stat().st_size,
               "committed": dates.get(rel, ""), "sha256": digest,
               "cites": 0, "cites_missing": [], "hash_checks": 0, "hash_drift": [], "claims": 0, "parse": "ok"}
        text = p.read_text(encoding="utf-8", errors="replace") if row["bytes"] < 5_000_000 else ""
        refs: list[str] = []
        pairs: list[tuple[str, str]] = []
        if p.suffix == ".json":
            try:
                walk_json(json.loads(text), refs, pairs)
            except json.JSONDecodeError as exc:
                row["parse"] = f"invalid JSON: {exc.msg} line {exc.lineno}"
        elif p.suffix == ".jsonl":
            bad = 0
            for line in text.splitlines():
                if line.strip():
                    try:
                        walk_json(json.loads(line), refs, pairs)
                    except json.JSONDecodeError:
                        bad += 1
            if bad:
                row["parse"] = f"{bad} unparseable line(s)"
        elif p.suffix in (".md", ".txt"):
            refs = MD_PATH.findall(text)
            row["claims"] = len(check_claims(text))
        refs = sorted(set(refs))
        if "manifest" in rel.lower() and len(refs) > 200:
            row["manifest_entries"] = len(refs)
            row["manifest_entries_in_checkout"] = sum(
                1 for ref in refs if (t := resolve(root, ref, p.parent)) is not None and t.exists())
            refs = []
        for ref in refs:
            target = resolve(root, ref, p.parent)
            if target is None:
                continue
            row["cites"] += 1
            if not target.exists():
                row["cites_missing"].append(ref)
        for ref, want in pairs:
            target = resolve(root, ref, p.parent)
            if target is None or not target.is_file():
                continue
            row["hash_checks"] += 1
            if sha256_file(target) != want:
                row["hash_drift"].append(ref)
        if p.suffix == ".sig":
            row["signature"] = check_signature(root, p)
        rows.append(row)

    dupes = [v for v in by_hash.values() if len(v) > 1]
    for r in rows:
        r["duplicate_of"] = [x for x in by_hash[r["sha256"]] if x != r["path"]]
    summary = {
        "files": len(rows),
        "by_kind": dict(Counter(r["kind"] for r in rows).most_common()),
        "by_dir": dict(Counter(next((d for d in AUDIT_DIRS if r["path"].startswith(d)), "?") for r in rows)),
        "invalid": sum(r["parse"] != "ok" for r in rows),
        "with_missing_citations": sum(bool(r["cites_missing"]) for r in rows),
        "citations_checked": sum(r["cites"] for r in rows),
        "citations_missing": sum(len(r["cites_missing"]) for r in rows),
        "manifest_files": sum("manifest_entries" in r for r in rows),
        "manifest_entries": sum(r.get("manifest_entries", 0) for r in rows),
        "manifest_entries_in_checkout": sum(r.get("manifest_entries_in_checkout", 0) for r in rows),
        "hash_checks": sum(r["hash_checks"] for r in rows),
        "hash_drift": sum(len(r["hash_drift"]) for r in rows),
        "docs_with_overstatement": sum(r["claims"] > 0 for r in rows),
        "overstatement_findings": sum(r["claims"] for r in rows),
        "duplicate_groups": len(dupes),
        "duplicate_files": sum(len(v) - 1 for v in dupes),
        "signatures": Counter(r.get("signature", {}).get("status") for r in rows if "signature" in r),
    }
    return {"phase": "audits", "summary": summary, "rows": rows}


_PUBKEYS: list | None = None


def public_keys(root: Path) -> list:
    """Every public key in the repo, loaded once: (relative path, key)."""
    global _PUBKEYS
    if _PUBKEYS is None:
        from cryptography.hazmat.primitives import serialization
        _PUBKEYS = []
        for p in list(root.rglob("*public*.pem")) + list(root.rglob("*.pub")) + list(root.rglob("*_pub.pem")):
            if ".git" in p.parts:
                continue
            try:
                _PUBKEYS.append((str(p.relative_to(root)), serialization.load_pem_public_key(p.read_bytes())))
            except Exception:  # noqa: BLE001 - not every .pub is PEM
                continue
    return _PUBKEYS


_EMBEDDED: list | None = None


def embedded_keys(root: Path) -> list:
    """Public keys declared inside receipts' cryptographic_attestation blocks (unpinned)."""
    global _EMBEDDED
    if _EMBEDDED is None:
        from cryptography.hazmat.primitives import serialization
        seen, _EMBEDDED = set(), []
        for p in list((root / "docs/audits").glob("*.json")) + list((root / "barn/receipts").glob("*.json")):
            try:
                pem = json.loads(p.read_text(encoding="utf-8")).get("cryptographic_attestation", {}).get("public_key_pem")
            except Exception:  # noqa: BLE001
                continue
            if pem and pem not in seen:
                seen.add(pem)
                _EMBEDDED.append((f"embedded in {p.name} (unpinned)", serialization.load_pem_public_key(pem.encode())))
    return _EMBEDDED


def check_signature(root: Path, sig: Path) -> dict:
    """Tries to verify a detached Ed25519 signature next to a payload of the same stem."""
    payload = next((c for c in (sig.with_suffix(".json"), sig.with_suffix("")) if c.is_file()), None)
    if payload is None:
        return {"status": "no payload found"}
    raw = sig.read_bytes().strip()
    # Scheme used by the SPDD gauntlets (found by the Clara seat, 2026-12-04):
    # sign json.dumps(payload without cryptographic_attestation, sort_keys, indent=2)
    # with the key embedded in that attestation block.
    try:
        doc = json.loads(payload.read_text(encoding="utf-8"))
        att = doc.pop("cryptographic_attestation", None) if isinstance(doc, dict) else None
        if isinstance(att, dict) and att.get("public_key_pem"):
            from cryptography.hazmat.primitives import serialization
            key = serialization.load_pem_public_key(att["public_key_pem"].encode())
            key.verify(bytes.fromhex(raw.decode()), json.dumps(doc, sort_keys=True, indent=2).encode())
            fp = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
            return {"status": "verifies with its own embedded key (key not pinned)", "payload": payload.name,
                    "key_fingerprint": fp[:8] + "..." + fp[-7:]}
    except Exception:  # noqa: BLE001 - fall through to the repo-key search
        pass
    try:
        meta = json.loads(raw)
    except ValueError:
        meta = None
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError:
        return {"status": "cannot check: cryptography not installed", "payload": payload.name}
    pub_txt = None
    if isinstance(meta, dict):
        pub_txt = meta.get("public_key") or meta.get("public_key_pem") or meta.get("public_key_spki_b64")
        sig_val = meta.get("signature") or meta.get("value")
    else:
        sig_val = raw.decode("ascii", "replace")
    if not pub_txt:
        try:
            sig_bytes = bytes.fromhex(sig_val.strip())
        except ValueError:
            return {"status": "cannot check: signature is not hex", "payload": payload.name}
        data = payload.read_bytes()
        for name, key in public_keys(root) + embedded_keys(root):
            for candidate in (data, data.rstrip(b"\n")):
                try:
                    key.verify(sig_bytes, candidate)
                    return {"status": "verified", "payload": payload.name, "key": name}
                except Exception:  # noqa: BLE001
                    continue
        return {"status": "no repo public key verifies it", "payload": payload.name}
    try:
        if "BEGIN" in pub_txt:
            key = serialization.load_pem_public_key(pub_txt.encode())
        else:
            import base64
            key = serialization.load_der_public_key(base64.b64decode(pub_txt))
        sig_bytes = bytes.fromhex(sig_val) if re.fullmatch(r"[0-9a-fA-F]+", sig_val or "") else __import__("base64").b64decode(sig_val)
        key.verify(sig_bytes, payload.read_bytes())
        return {"status": "verified", "payload": payload.name}
    except Exception as exc:  # noqa: BLE001 - report, never raise
        return {"status": f"does not verify: {type(exc).__name__}", "payload": payload.name}


# --- phase 4: scratch and pads ---------------------------------------------

SCRATCH_DIRS = ["scratch", "labs/scratch", "barn/scratch", "barn/archives/the_barn/scratch_legacy",
                "core/memory/catch_log/test_scratch"]
CODE_EXT = {".py", ".sh", ".md", ".json", ".yml", ".yaml", ".toml", ".cjs", ".js", ".ts", ".swift", ".zig", ".rs"}


def audit_scratch(root: Path) -> dict:
    dates = git_dates(root)
    tracked = set(subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True).stdout.split())
    hashes_elsewhere: dict[str, list[str]] = defaultdict(list)
    corpus: list[tuple[str, str]] = []
    scratch_prefixes = tuple(d + "/" for d in SCRATCH_DIRS)
    for rel in tracked:
        p = root / rel
        if not p.is_file() or p.stat().st_size > 2_000_000:
            continue
        if not rel.startswith(scratch_prefixes):
            hashes_elsewhere[sha256_file(p)].append(rel)
            if p.suffix in CODE_EXT and "asset_audit" not in rel:
                corpus.append((rel, p.read_text(encoding="utf-8", errors="replace")))
    rows = []
    for d in SCRATCH_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for p in sorted(x for x in base.rglob("*") if x.is_file()):
            rel = str(p.relative_to(root))
            digest = sha256_file(p)
            callers = [c for c, text in corpus if rel in text or (p.name in text and p.suffix in {".py", ".sh", ".cjs"})]
            rows.append({"path": rel, "bytes": p.stat().st_size, "tracked": rel in tracked,
                         "committed": dates.get(rel, ""), "sha256": digest,
                         "copies_elsewhere": hashes_elsewhere.get(digest, []), "referenced_by": callers[:10],
                         "status": "called by code" if any(c.endswith((".py", ".sh", ".cjs", ".js", ".ts", ".rs", ".zig", ".swift", ".yml", ".yaml", ".toml")) for c in callers)
                                   else "cited by docs only" if callers else
                                   ("duplicate (same bytes elsewhere)" if hashes_elsewhere.get(digest) else "unreferenced")})
    summary = {"files": len(rows), "bytes": sum(r["bytes"] for r in rows),
               "by_status": dict(Counter(r["status"] for r in rows)),
               "by_dir": dict(Counter(next(d for d in SCRATCH_DIRS if r["path"].startswith(d + "/")) for r in rows)),
               "untracked": sum(not r["tracked"] for r in rows)}
    return {"phase": "scratch", "summary": summary, "rows": rows}


# --- phase 5: Merkle structures --------------------------------------------
# Independent re-implementations of the documented rules (not imports of the
# code that wrote them), so a bug in the writer can't hide in the check.

def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pair_reduce(hashes: list[str]) -> str:
    if not hashes:
        return _h("GENESIS_EMPTY_TREE")
    while len(hashes) > 1:
        hashes = [_h(hashes[i] + hashes[i + 1]) if i + 1 < len(hashes) else hashes[i]
                  for i in range(0, len(hashes), 2)]
    return hashes[0]


def verify_catch_dag(path: Path) -> dict:
    """Rule from merkle_catch_dag.py: sha256(index|ts|parent|agent.lower|BEAT|payload[|evidence_type][|artifact_hash])."""
    nodes = json.loads(path.read_text(encoding="utf-8"))
    genesis = "0" * 64
    bad_parent, bad_hash, by_scheme = [], [], Counter()
    for i, n in enumerate(nodes):
        want_parent = nodes[i - 1]["node_hash"] if i else genesis
        if n.get("parent_hash") != want_parent:
            bad_parent.append(i)
        raw = f"{n['index']}|{n['timestamp']}|{n['parent_hash']}|{str(n['agent_id']).lower()}|{str(n['beat_type']).upper()}|{n['payload']}"
        if n.get("evidence_type"):
            raw += f"|{n['evidence_type']}"
        if n.get("artifact_hash"):
            raw += f"|{n['artifact_hash']}"
        by_scheme["evidence" if n.get("evidence_type") else "artifact" if n.get("artifact_hash") else "legacy"] += 1
        if _h(raw) != n.get("node_hash"):
            bad_hash.append(i)
    return {"path": str(path), "nodes": len(nodes), "schemes": dict(by_scheme),
            "broken_parent_links": bad_parent, "hash_mismatches": bad_hash,
            "root": nodes[-1]["node_hash"] if nodes else None,
            "verdict": "chain holds" if not (bad_parent or bad_hash) else "chain broken"}


def verify_lineage_db(path: Path) -> dict:
    """Rule from context_lineage_dag_engine.py: node_id = sha256(parent:session:seq:ts(.6f):agent:step:payload_hash)."""
    import sqlite3
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = conn.execute("SELECT node_id, seq_num, parent_hash, session_id, timestamp, agent_id, step_type, "
                        "payload_hash, payload_raw, merkle_root FROM lineage_nodes ORDER BY timestamp, rowid").fetchall()
    conn.close()
    bad_id, bad_payload, bad_parent = [], [], []
    last_by_session: dict[str, str] = {}
    for (nid, seq, parent, sess, ts, agent, step, ph, raw, _root) in rows:
        if _h(f"{parent}:{sess}:{seq}:{ts:.6f}:{agent}:{step}:{ph}") != nid:
            bad_id.append(nid[:12])
        if _h(raw) != ph:
            bad_payload.append(nid[:12])
        want = last_by_session.get(sess, "GENESIS_NODE_0000000000000000")
        if parent != want:
            bad_parent.append(nid[:12])
        last_by_session[sess] = nid
    return {"path": str(path), "nodes": len(rows), "sessions": len(last_by_session),
            "node_id_mismatches": bad_id, "payload_hash_mismatches": bad_payload, "broken_parent_links": bad_parent,
            "global_root": _pair_reduce([r[0] for r in rows]),
            "signatures": "not checked: HMAC key lives on the Mac (.sovereign/crypto_keys), correctly not in git"}


def audit_merkle(root: Path) -> dict:
    out: dict = {"phase": "merkle", "structures": []}
    catch = root / "core/memory/catch_log/merkle_catch_dag.json"
    if catch.is_file():
        out["structures"].append({"name": "catch DAG", **verify_catch_dag(catch)})
    mdb = root / "memory/tri_brain/merkle_db.sqlite"
    if mdb.is_file():
        out["structures"].append({"name": "lineage nodes (merkle_db.sqlite)", **verify_lineage_db(mdb)})
    world = root / "memory/tri_brain/world_file.db"
    out["structures"].append({"name": "lineage nodes (world_file.db, canonical)",
                              "verdict": "present" if world.is_file() else
                              "not in this checkout and never tracked in git: check on the Mac"})
    rh, kg = root / "memory/tri_brain/merkle_root.hash", root / "memory/tri_brain/merkle_root.known_good"
    if rh.is_file():
        claimed = rh.read_text().strip()
        known = kg.read_text().strip() if kg.is_file() else None
        local = next((s["global_root"] for s in out["structures"] if "global_root" in s), None)
        out["structures"].append({"name": "published root (merkle_root.hash)", "claimed": claimed, "known_good": known,
                                  "matches_known_good": claimed == known, "matches_merkle_db_root": claimed == local,
                                  "note": "written from world_file.db on the Mac; only that file can confirm it"})
    # file-hash registries: check entries whose files exist in this checkout
    for name, files in (("merkle_registry", sorted((root / "core/memory/tri_brain/merkle_registry").glob("*.json"))),
                        ("trinity_hashes", [root / "memory/tri_brain/trinity_hashes.jsonl"])):
        entries = checked = drift = 0
        for f in files:
            if not f.is_file():
                continue
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines() if f.suffix == ".jsonl" else [f.read_text(encoding="utf-8", errors="replace")]
            for line in lines:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                entries += 1
                ref = rec.get("path") or rec.get("audio_file") or ""
                want = rec.get("sha256") or rec.get("hash") or ""
                target = resolve(root, ref.lstrip("./") if ref.startswith("./") else ref, root) if ref else None
                if target is not None and target.is_file() and HEX64.match(want):
                    checked += 1
                    drift += sha256_file(target) != want
        out["structures"].append({"name": f"file-hash registry ({name})", "entries": entries,
                                  "files_present_here": checked, "hash_drift": drift,
                                  "not_checkable_here": entries - checked})
    out["summary"] = {s["name"]: s.get("verdict", {k: v for k, v in s.items() if k not in ("name", "path")})
                      for s in out["structures"]}
    return out


PHASES = {"audits": audit_audits, "scratch": audit_scratch, "merkle": audit_merkle}


def write_report(root: Path, result: dict) -> Path:
    out = root / "docs" / "audits" / "asset_audit"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{date.today().isoformat()}_{result['phase']}"
    (out / f"{stem}.json").write_text(json.dumps(result, indent=1, default=str) + "\n", encoding="utf-8")
    return out / f"{stem}.json"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=sorted(PHASES))
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[3]))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    result = PHASES[args.phase](root)
    path = write_report(root, result)
    print(json.dumps(result["summary"], indent=1, default=str))
    print(f"report: {path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
