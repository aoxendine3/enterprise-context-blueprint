#!/usr/bin/env python3
"""
Framework-Neutral Agent Notary Adapter & Independent Runtime Witness.

Closes BOTH halves of the assurance boundary:
  1. RuntimeWitnessRecorder: independent, SHA-256 hash-chained execution observer
     capturing tool/node transitions at execution time (catches pre-signing
     omission, fabrication, or silent alteration before notarization).
  2. AgentNotaryAdapter: converts external framework traces (LangGraph, CrewAI,
     MCP, etc.) into canonical, Ed25519-signed `xoras.evidence-bundle.v1`
     packages and verifies them with `verify_bundle_independent.py`.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))
import verify_bundle_independent as vbi  # noqa: E402

GENESIS_HASH = "0" * 64


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RuntimeWitnessRecorder:
    """Independent SHA-256 hash-chained runtime observer for external executions."""

    def __init__(self, session_id: str = "witness-session"):
        self.session_id = session_id
        self.events: List[Dict[str, Any]] = []
        self._prev_hash = GENESIS_HASH

    def record(self, tool: str, input_val: Any, output_val: Any, verified: bool = True) -> Dict[str, Any]:
        body = {
            "seq": len(self.events),
            "tool": str(tool),
            "input_sha256": _sha256_hex(_canonical(input_val)),
            "output_sha256": _sha256_hex(_canonical(output_val)),
            "verified": bool(verified),
            "prev_hash": self._prev_hash,
        }
        event_hash = _sha256_hex(_canonical(body))
        ev = dict(body, event_hash=event_hash)
        self.events.append(ev)
        self._prev_hash = event_hash
        return ev

    def verify_chain(self) -> List[str]:
        errors: List[str] = []
        expected_prev = GENESIS_HASH
        for idx, ev in enumerate(self.events):
            if ev.get("seq") != idx:
                errors.append(f"WITNESS_SEQ_MISMATCH:{idx}")
            if ev.get("prev_hash") != expected_prev:
                errors.append(f"WITNESS_CHAIN_TAMPERED:seq={idx}")
            body = {k: v for k, v in ev.items() if k != "event_hash"}
            if _sha256_hex(_canonical(body)) != ev.get("event_hash"):
                errors.append(f"WITNESS_EVENT_HASH_MISMATCH:seq={idx}")
            expected_prev = ev.get("event_hash", "")
        return errors


def reconcile_trace_with_witness(
    trace: Dict[str, Any], witness: RuntimeWitnessRecorder
) -> List[str]:
    """Fail closed if submitted trace disagrees with the independent runtime witness."""
    errors = witness.verify_chain()
    steps = list(trace.get("steps") or [])
    if len(steps) != len(witness.events):
        errors.append(f"WITNESS_COUNT_MISMATCH:trace={len(steps)}!=witness={len(witness.events)}")
        return errors

    for idx, (step, w_ev) in enumerate(zip(steps, witness.events)):
        if str(step.get("tool", "")) != w_ev["tool"]:
            errors.append(f"WITNESS_TOOL_MISMATCH:seq={idx}")
        in_sha = _sha256_hex(_canonical(step.get("input")))
        out_sha = _sha256_hex(_canonical(step.get("output")))
        if in_sha != w_ev["input_sha256"] or out_sha != w_ev["output_sha256"]:
            errors.append(f"WITNESS_PAYLOAD_MISMATCH:seq={idx}")
    return errors


class AgentNotaryAdapter:
    """Notarize and independently verify traces from any external agent framework."""

    def __init__(self, private_key: Optional[ed25519.Ed25519PrivateKey] = None):
        self._priv = private_key or ed25519.Ed25519PrivateKey.generate()
        self._pub = self._priv.public_key()
        der = self._pub.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.pub_pem_bytes = self._pub.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.spki_sha256 = hashlib.sha256(der).hexdigest()

    def build_and_sign_bundle(self, trace: Dict[str, Any], build_seq: int = 1) -> Dict[str, Any]:
        framework = str(trace.get("framework") or "external-agent")
        agent_id = str(trace.get("agent_id") or "unknown-agent")
        steps: List[Dict[str, Any]] = list(trace.get("steps") or [])

        trace_bytes = _canonical(trace)
        trace_sha = _sha256_hex(trace_bytes)

        records: List[Dict[str, Any]] = []
        for idx, step in enumerate(steps):
            step_bytes = _canonical(step)
            step_sha = _sha256_hex(step_bytes)
            eid = hashlib.sha256(f"{framework}:{agent_id}:{idx}:{step_sha}".encode("utf-8")).hexdigest()[:32]
            verdict = "PASS" if step.get("verified", True) else "FAIL"
            records.append(
                {
                    "evidence_id": eid,
                    "kind": "TRACE_STEP",
                    "subject": f"{framework}/{agent_id}/step-{idx}:{step.get('tool', 'action')}",
                    "verdict": verdict,
                    "provenance": {
                        "locator": f"external://{framework}/{agent_id}/step-{idx}",
                        "observed_sha256": step_sha,
                    },
                }
            )

        unsigned = {
            "schema_version": "xoras.evidence-bundle.v1",
            "framework": framework,
            "agent_id": agent_id,
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "records": records,
            "artifacts": [
                {
                    "artifact_id": f"trace-{trace_sha[:12]}",
                    "path": f"external/{framework}/trace.json",
                    "bytes_b64": base64.b64encode(trace_bytes).decode("ascii"),
                    "sha256_at_export": trace_sha,
                }
            ],
        }
        raw_unsigned = _canonical(unsigned)
        digest = _sha256_hex(raw_unsigned)
        bundle = dict(unsigned)
        bundle["bundle_id"] = digest
        bundle["manifest"] = {
            "digest": digest,
            "build_seq": build_seq,
            "record_count": len(records),
        }
        bundle["signature"] = {
            "algorithm": "Ed25519",
            "encoding": "raw64-hex",
            "value": self._priv.sign(raw_unsigned).hex(),
        }
        return bundle

    def notarize_and_verify(
        self,
        trace: Dict[str, Any],
        out_dir: Path,
        build_seq: int = 1,
        witness: Optional[RuntimeWitnessRecorder] = None,
    ) -> Dict[str, Any]:
        if witness is not None:
            w_errors = reconcile_trace_with_witness(trace, witness)
            if w_errors:
                return {
                    "schema": "xoras.independent_bundle_verifier.v2",
                    "verdict": "WITNESS_REJECTED",
                    "records_verified": 0,
                    "spki_sha256": self.spki_sha256,
                    "errors": w_errors,
                }

        out_dir.mkdir(parents=True, exist_ok=True)
        bundle = self.build_and_sign_bundle(trace, build_seq=build_seq)
        bundle_path = out_dir / "external_evidence_bundle.json"
        pub_path = out_dir / "external_pub.pem"
        bundle_path.write_bytes(_canonical(bundle) + b"\n")
        pub_path.write_bytes(self.pub_pem_bytes)
        return vbi.verify_bundle(bundle_path, pub_path, expected_spki_sha256=self.spki_sha256)


ASSURANCE_LEVELS = {
    "L1": "L1_PROCESS_EXECUTION_WITNESSED",
    "L2": "L2_FRAMEWORK_EVENTS_WITNESSED",
    "L3": "L3_TOOL_INVOCATIONS_WITNESSED",
    "L4": "L4_FILESYSTEM_SIDE_EFFECTS_OBSERVED",
    "L4_DB": "L4_DB_SIDE_EFFECTS_OBSERVED",
}


class WorkspaceSideEffectObserver:
    """
    OS-level filesystem snapshot & diff observer (no symlink following).
    Independently detects created, modified, deleted, permission-changed,
    symlink-planted/escaping, and hard-linked files across watched roots.
    """

    def __init__(self, watch_roots: List[Path], ignore_paths: Optional[List[Path]] = None):
        self.watch_roots = [Path(r).resolve() for r in watch_roots]
        self.ignore_paths = {Path(os.path.abspath(p)) for p in (ignore_paths or [])}

    def _is_within_watch_roots(self, target: Path) -> bool:
        try:
            rt = target.resolve()
            return any(rt == r or r in rt.parents for r in self.watch_roots)
        except OSError:
            return False

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        import stat

        state: Dict[str, Dict[str, Any]] = {}
        for root in self.watch_roots:
            if not root.exists() and not root.is_symlink():
                continue
            candidates: List[Path] = []
            if root.is_symlink() or root.is_file():
                candidates.append(root)
            else:
                for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                    dp = Path(dirpath)
                    for dname in sorted(dirnames):
                        dp_sub = dp / dname
                        if dp_sub.is_symlink():
                            candidates.append(dp_sub)
                    for fname in sorted(filenames):
                        candidates.append(dp / fname)
            for p in sorted(candidates):
                abs_p = Path(os.path.abspath(p))
                if abs_p in self.ignore_paths:
                    continue
                st = os.lstat(abs_p)
                mode = stat.S_IMODE(st.st_mode)
                if stat.S_ISLNK(st.st_mode):
                    target = os.readlink(abs_p)
                    resolved_target = Path(os.path.abspath(abs_p.parent / target))
                    state[str(abs_p)] = {
                        "kind": "symlink",
                        "link_target": target,
                        "escapes_watch_roots": not self._is_within_watch_roots(resolved_target),
                        "mode": mode,
                        "ino": st.st_ino,
                        "nlink": st.st_nlink,
                    }
                elif stat.S_ISREG(st.st_mode):
                    data = abs_p.read_bytes()
                    state[str(abs_p)] = {
                        "kind": "file",
                        "size": len(data),
                        "sha256": _sha256_hex(data),
                        "mode": mode,
                        "ino": st.st_ino,
                        "nlink": st.st_nlink,
                    }
        return state

    @staticmethod
    def snapshot_digest(state: Dict[str, Dict[str, Any]]) -> str:
        return _sha256_hex(_canonical(state))

    @staticmethod
    def diff(before: Dict[str, Dict[str, Any]], after: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        before_keys = set(before.keys())
        after_keys = set(after.keys())
        created = [
            {"path": k, **{f: after[k][f] for f in after[k] if f in ("kind", "sha256", "size", "link_target", "escapes_watch_roots", "mode", "ino", "nlink")}}
            for k in sorted(after_keys - before_keys)
        ]
        deleted = [
            {"path": k, **{f: before[k][f] for f in before[k] if f in ("kind", "sha256", "size", "link_target", "mode", "ino", "nlink")}}
            for k in sorted(before_keys - after_keys)
        ]
        modified = [
            {
                "path": k,
                "before_sha256": before[k].get("sha256"),
                "after_sha256": after[k].get("sha256"),
                "before_kind": before[k].get("kind"),
                "after_kind": after[k].get("kind"),
            }
            for k in sorted(before_keys & after_keys)
            if (
                before[k].get("kind") != after[k].get("kind")
                or before[k].get("sha256") != after[k].get("sha256")
                or before[k].get("link_target") != after[k].get("link_target")
            )
        ]
        mode_changed = [
            {"path": k, "before_mode": oct(before[k]["mode"]), "after_mode": oct(after[k]["mode"])}
            for k in sorted(before_keys & after_keys)
            if before[k].get("mode") != after[k].get("mode")
        ]
        symlinks_detected = [
            {"path": k, "link_target": after[k]["link_target"], "escapes_watch_roots": after[k]["escapes_watch_roots"]}
            for k in sorted(after_keys)
            if after[k].get("kind") == "symlink"
        ]
        hardlinks_detected = [
            {"path": k, "ino": after[k]["ino"], "nlink": after[k]["nlink"]}
            for k in sorted(after_keys)
            if after[k].get("kind") == "file" and int(after[k].get("nlink", 1)) > 1
        ]
        return {
            "before_snapshot_sha256": WorkspaceSideEffectObserver.snapshot_digest(before),
            "after_snapshot_sha256": WorkspaceSideEffectObserver.snapshot_digest(after),
            "created": created,
            "modified": modified,
            "deleted": deleted,
            "mode_changed": mode_changed,
            "symlinks_detected": symlinks_detected,
            "hardlinks_detected": hardlinks_detected,
            "total_mutations": len(created) + len(modified) + len(deleted) + len(mode_changed),
        }


class SQLiteSideEffectObserver:
    """
    Non-filesystem database side-effect observer for SQLite databases.
    Snapshots table schemas, deterministic row-order digests, PRAGMA metadata,
    WAL activity (-wal), and DB inode/file digest before & after execution,
    producing L4_DB_SIDE_EFFECTS_OBSERVED evidence distinct from filesystem snapshots.
    """

    def __init__(self, db_paths: List[Path]):
        self.db_paths = [Path(p).resolve() for p in db_paths]

    @staticmethod
    def _canonicalize_sqlite_sql(sql: Optional[str]) -> str:
        """
        Quote-aware SQL DDL canonicalizer: strips -- and /* */ comments and collapses
        extraneous whitespace outside quoted identifiers/literals without altering semantics.
        """
        if not sql:
            return ""
        out: List[str] = []
        i, n = 0, len(sql)
        in_sq, in_dq = False, False
        while i < n:
            ch = sql[i]
            if in_sq:
                out.append(ch)
                if ch == "'" and i + 1 < n and sql[i + 1] == "'":
                    out.append(sql[i + 1])
                    i += 2
                    continue
                if ch == "'":
                    in_sq = False
                i += 1
            elif in_dq:
                out.append(ch)
                if ch == '"' and i + 1 < n and sql[i + 1] == '"':
                    out.append(sql[i + 1])
                    i += 2
                    continue
                if ch == '"':
                    in_dq = False
                i += 1
            else:
                if ch == "'":
                    in_sq = True
                    out.append(ch)
                    i += 1
                elif ch == '"':
                    in_dq = True
                    out.append(ch)
                    i += 1
                elif ch == "-" and i + 1 < n and sql[i + 1] == "-":
                    i += 2
                    while i < n and sql[i] != "\n":
                        i += 1
                elif ch == "/" and i + 1 < n and sql[i + 1] == "*":
                    i += 2
                    while i + 1 < n and not (sql[i] == "*" and sql[i + 1] == "/"):
                        i += 1
                    i += 2
                elif ch.isspace():
                    if out and out[-1] != " ":
                        out.append(" ")
                    i += 1
                else:
                    out.append(ch)
                    i += 1
        return "".join(out).strip()

    @staticmethod
    def _encode_sqlite_value(val: Any) -> Any:
        """Deterministically tag SQLite cell values (including bytes/bytearray/NULL/floats) for canonical JSON."""
        if val is None:
            return {"t": "null"}
        if isinstance(val, bool):
            return {"t": "bool", "v": val}
        if isinstance(val, int):
            return {"t": "int", "v": val}
        if isinstance(val, float):
            return {"t": "float", "v": repr(val)}
        if isinstance(val, str):
            return {"t": "str", "v": val}
        if isinstance(val, (bytes, bytearray, memoryview)):
            return {"t": "bytes", "hex": bytes(val).hex()}
        if isinstance(val, (list, tuple)):
            return {"t": "seq", "v": [SQLiteSideEffectObserver._encode_sqlite_value(x) for x in val]}
        if isinstance(val, dict):
            return {
                "t": "map",
                "v": [[str(k), SQLiteSideEffectObserver._encode_sqlite_value(v)] for k, v in sorted(val.items(), key=lambda kv: str(kv[0]))],
            }
        return {"t": "repr", "type": type(val).__name__, "v": repr(val)}

    def snapshot(self) -> Dict[str, Any]:
        import sqlite3

        state: Dict[str, Any] = {}
        for dbp in self.db_paths:
            if not dbp.is_file():
                state[str(dbp)] = {"exists": False, "tables": {}}
                continue
            try:
                st = os.lstat(dbp)
                wal_path = Path(str(dbp) + "-wal")
                wal_info: Dict[str, Any] = {"exists": wal_path.is_file()}
                if wal_path.is_file():
                    wbytes = wal_path.read_bytes()
                    wal_info["size"] = len(wbytes)
                    wal_info["sha256"] = _sha256_hex(wbytes)
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
                try:
                    schema_ver = conn.execute("PRAGMA schema_version").fetchone()[0]
                    user_ver = conn.execute("PRAGMA user_version").fetchone()[0]
                    journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
                    foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
                    try:
                        trusted_schema_row = conn.execute("PRAGMA trusted_schema").fetchone()
                        trusted_schema = trusted_schema_row[0] if trusted_schema_row else None
                    except Exception:
                        trusted_schema = None
                    tables: Dict[str, Any] = {}
                    cur = conn.execute(
                        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                    )
                    for tname, tsql in cur.fetchall():
                        rows = conn.execute(f'SELECT * FROM "{tname}"').fetchall()
                        row_hashes = sorted(
                            _sha256_hex(_canonical([self._encode_sqlite_value(col) for col in r])) for r in rows
                        )
                        tables[tname] = {
                            "sql_sha256": _sha256_hex(self._canonicalize_sqlite_sql(tsql).encode("utf-8")),
                            "row_count": len(rows),
                            "rows_sha256": _sha256_hex(_canonical(row_hashes)),
                        }
                    meta_objs: Dict[str, Dict[str, str]] = {"trigger": {}, "view": {}, "index": {}}
                    mcur = conn.execute(
                        "SELECT type, name, sql FROM sqlite_master "
                        "WHERE type IN ('trigger', 'view', 'index') AND name NOT LIKE 'sqlite_%' "
                        "ORDER BY type, name"
                    )
                    for mtype, mname, msql in mcur.fetchall():
                        meta_objs[mtype][mname] = _sha256_hex(self._canonicalize_sqlite_sql(msql).encode("utf-8"))
                    metadata_sha256 = _sha256_hex(_canonical(meta_objs))
                    security_pragmas = {
                        "foreign_keys": foreign_keys,
                        "trusted_schema": trusted_schema,
                    }
                    operational_pragmas = {
                        "journal_mode": journal_mode,
                    }
                    state[str(dbp)] = {
                        "exists": True,
                        "db_ino": st.st_ino,
                        "db_file_sha256": _sha256_hex(dbp.read_bytes()),
                        "schema_version": schema_ver,
                        "user_version": user_ver,
                        "journal_mode": journal_mode,
                        "security_pragmas": security_pragmas,
                        "operational_pragmas": operational_pragmas,
                        "metadata_objects": meta_objs,
                        "metadata_sha256": metadata_sha256,
                        "wal": wal_info,
                        "tables": tables,
                    }
                finally:
                    conn.close()
            except Exception as exc:
                state[str(dbp)] = {
                    "exists": True,
                    "error": f"SQLITE_SNAPSHOT_ERROR:{type(exc).__name__}:{exc}",
                    "tables": None,
                }
        return state

    @staticmethod
    def diff(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
        mutations: List[Dict[str, Any]] = []
        file_replaced: List[Dict[str, Any]] = []
        wal_changed: List[Dict[str, Any]] = []
        schema_changed: List[Dict[str, Any]] = []
        for dbp in sorted(set(before.keys()) | set(after.keys())):
            b_db = before.get(dbp) or {}
            a_db = after.get(dbp) or {}
            if b_db.get("db_ino") != a_db.get("db_ino") or (
                b_db.get("db_file_sha256") != a_db.get("db_file_sha256")
                and b_db.get("tables") == a_db.get("tables")
            ):
                file_replaced.append({
                    "db": dbp,
                    "before_ino": b_db.get("db_ino"),
                    "after_ino": a_db.get("db_ino"),
                })
            if b_db.get("wal") != a_db.get("wal"):
                wal_changed.append({"db": dbp, "before": b_db.get("wal"), "after": a_db.get("wal")})
            if (
                b_db.get("schema_version") != a_db.get("schema_version")
                or b_db.get("metadata_sha256") != a_db.get("metadata_sha256")
                or b_db.get("security_pragmas") != a_db.get("security_pragmas")
            ):
                schema_changed.append({
                    "db": dbp,
                    "before_schema_version": b_db.get("schema_version"),
                    "after_schema_version": a_db.get("schema_version"),
                    "before_metadata_sha256": b_db.get("metadata_sha256"),
                    "after_metadata_sha256": a_db.get("metadata_sha256"),
                    "before_security_pragmas": b_db.get("security_pragmas"),
                    "after_security_pragmas": a_db.get("security_pragmas"),
                })
            b_tables = b_db.get("tables", {})
            a_tables = a_db.get("tables", {})
            for tbl in sorted(set(b_tables.keys()) | set(a_tables.keys())):
                if b_tables.get(tbl) != a_tables.get(tbl):
                    mutations.append({
                        "db": dbp,
                        "table": tbl,
                        "before": b_tables.get(tbl),
                        "after": a_tables.get(tbl),
                    })
        return {
            "before_db_sha256": _sha256_hex(_canonical(before)),
            "after_db_sha256": _sha256_hex(_canonical(after)),
            "mutations": mutations,
            "file_replaced": file_replaced,
            "wal_changed": wal_changed,
            "schema_changed": schema_changed,
            "total_db_mutations": len(mutations) + len(file_replaced) + len(wal_changed) + len(schema_changed),
        }


class OutOfProcessWitness:
    """
    Append-only, flock/atomic-lock-synchronized, fsynced external witness log
    that observes actual tool/subprocess invocations (TOOL_START -> TOOL_END),
    optional OS-level filesystem side effects, and Merkle epoch compaction.
    """

    def __init__(self, log_path: Path, lock_timeout_s: float = 10.0):
        self.log_path = Path(log_path)
        self.lock_timeout_s = float(lock_timeout_s)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _merkle_root(hashes: List[str]) -> str:
        if not hashes:
            return GENESIS_HASH
        layer = list(hashes)
        while len(layer) > 1:
            if len(layer) % 2 == 1:
                layer.append(layer[-1])
            layer = [
                _sha256_hex((layer[i] + layer[i + 1]).encode("utf-8"))
                for i in range(0, len(layer), 2)
            ]
        return layer[0]

    def _with_lock(self, fh: Any) -> Any:
        timeout_s = self.lock_timeout_s

        class _LockCtx:
            def __init__(self, fobj: Any, lockfile: Path):
                self.fobj = fobj
                self.lockfile = lockfile
                self.used_flock = False
                self.fd: Optional[int] = None

            def __enter__(self) -> None:
                try:
                    fcntl.flock(self.fobj.fileno(), fcntl.LOCK_EX)
                    self.used_flock = True
                except OSError:
                    deadline = time.monotonic() + timeout_s
                    while True:
                        try:
                            self.fd = os.open(str(self.lockfile), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                            break
                        except FileExistsError:
                            if time.monotonic() > deadline:
                                raise TimeoutError(f"LOCK_TIMEOUT:{self.lockfile}")
                            time.sleep(0.005)

            def __exit__(self, *args: Any) -> None:
                if self.used_flock:
                    fcntl.flock(self.fobj.fileno(), fcntl.LOCK_UN)
                elif self.fd is not None:
                    os.close(self.fd)
                    self.lockfile.unlink(missing_ok=True)

        return _LockCtx(fh, self.log_path.with_suffix(self.log_path.suffix + ".lock"))

    def _append(
        self,
        phase: str,
        tool: str,
        input_val: Any,
        output_val: Any,
        exit_code: Optional[int] = None,
        execution_id: Optional[str] = None,
        side_effects: Optional[Dict[str, Any]] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with open(self.log_path, "a+", encoding="utf-8") as fh:
            with self._with_lock(fh):
                fh.seek(0)
                lines = [ln for ln in fh.read().splitlines() if ln.strip()]
                if lines:
                    try:
                        last_ev = json.loads(lines[-1])
                        prev_hash = last_ev["event_hash"]
                        seq = int(last_ev["seq"]) + 1
                    except Exception as exc:
                        raise RuntimeError(f"WITNESS_LOG_CORRUPT_TAIL: {exc}") from exc
                else:
                    prev_hash = GENESIS_HASH
                    seq = 0
                body: Dict[str, Any] = {
                    "seq": seq,
                    "pid": os.getpid(),
                    "execution_id": execution_id or f"{os.getpid()}-{seq}",
                    "phase": phase,
                    "tool": str(tool),
                    "input_sha256": _sha256_hex(_canonical(input_val)),
                    "output_sha256": _sha256_hex(_canonical(output_val)),
                    "exit_code": exit_code,
                    "prev_hash": prev_hash,
                }
                if side_effects is not None:
                    body["side_effects"] = side_effects
                if extra:
                    body.update(extra)
                ev = dict(body, event_hash=_sha256_hex(_canonical(body)))
                fh.write(json.dumps(ev, sort_keys=True, separators=(",", ":")) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
                return ev

    def compact_epoch(
        self,
        archive_dir: Path,
        signing_key: Optional[ed25519.Ed25519PrivateKey] = None,
        epoch_seq: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Verify current log (fail-closed), archive raw events, and rotate log
        anchored to the archived epoch's Merkle root, head hash, monotonic
        epoch_seq, and optional Ed25519 trust-anchor signature.
        """
        rep = verify_witness_log(self.log_path)
        if rep["verdict"] != "WITNESS_LOG_VERIFIED":
            raise RuntimeError(f"COMPACT_REFUSED_UNVERIFIED_LOG:{rep['errors']}")
        raw_lines = [ln for ln in self.log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        events = [json.loads(ln) for ln in raw_lines]
        if not events:
            return {"compacted": 0, "merkle_root": GENESIS_HASH, "epoch_seq": 0}
        if epoch_seq is None:
            prev_epoch_seq = int(events[0].get("epoch_seq", 0)) if events[0].get("phase") == "EPOCH_ANCHOR" else 0
            epoch_seq = prev_epoch_seq + 1
        merkle_root = self._merkle_root([ev["event_hash"] for ev in events])
        head_hash = events[-1]["event_hash"]
        next_seq = int(events[-1]["seq"]) + 1
        archive_dir = Path(archive_dir)
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_name = f"epoch_{events[0]['seq']}_{events[-1]['seq']}.jsonl"
        archive_file = archive_dir / archive_name
        archive_file.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")

        anchor_body: Dict[str, Any] = {
            "seq": next_seq,
            "pid": os.getpid(),
            "execution_id": f"epoch-{events[0]['seq']}-{events[-1]['seq']}",
            "phase": "EPOCH_ANCHOR",
            "tool": "witness_compactor",
            "input_sha256": merkle_root,
            "output_sha256": head_hash,
            "exit_code": 0,
            "prev_hash": head_hash,
            "epoch_seq": int(epoch_seq),
            "epoch_merkle_root": merkle_root,
            "archived_count": len(events),
            "archive_file": archive_name,
        }
        if signing_key is not None:
            pub_der = signing_key.public_key().public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            anchor_spki_sha256 = _sha256_hex(pub_der)
            anchor_sig = signing_key.sign(
                _canonical({
                    "epoch_seq": int(epoch_seq),
                    "epoch_merkle_root": merkle_root,
                    "head_hash": head_hash,
                    "archived_count": len(events),
                    "archive_file": archive_name,
                })
            ).hex()
            anchor_body["anchor_spki_b64"] = base64.b64encode(pub_der).decode("ascii")
            anchor_body["anchor_spki_sha256"] = anchor_spki_sha256
            anchor_body["anchor_sig_hex"] = anchor_sig

        anchor_ev = dict(anchor_body, event_hash=_sha256_hex(_canonical(anchor_body)))
        self.log_path.write_text(json.dumps(anchor_ev, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
        return {
            "compacted": len(events),
            "epoch_seq": int(epoch_seq),
            "merkle_root": merkle_root,
            "head_hash": head_hash,
            "archive_file": str(archive_file),
            "anchor_seq": next_seq,
            "anchor_spki_sha256": anchor_body.get("anchor_spki_sha256"),
        }

    def run_witnessed_subprocess(
        self,
        cmd: List[str],
        tool_name: Optional[str] = None,
        watch_roots: Optional[List[Path]] = None,
        expected_paths: Optional[List[Path]] = None,
        db_paths: Optional[List[Path]] = None,
    ) -> subprocess.CompletedProcess:
        tname = tool_name or (cmd[0] if cmd else "subprocess")
        exec_id = f"{os.getpid()}-{time.time_ns()}"
        observer = (
            WorkspaceSideEffectObserver(watch_roots, ignore_paths=[self.log_path])
            if watch_roots
            else None
        )
        db_observer = SQLiteSideEffectObserver(db_paths) if db_paths else None
        before = observer.snapshot() if observer else None
        before_db = db_observer.snapshot() if db_observer else None
        start_extra: Dict[str, Any] = {}
        if before is not None:
            start_extra["before_snapshot_sha256"] = WorkspaceSideEffectObserver.snapshot_digest(before)
        if before_db is not None:
            start_extra["before_db_sha256"] = _sha256_hex(_canonical(before_db))
        self._append(
            "TOOL_START",
            tname,
            cmd,
            None,
            exit_code=None,
            execution_id=exec_id,
            extra=start_extra or None,
        )
        res = subprocess.run(cmd, capture_output=True, text=True)
        side_effects: Optional[Dict[str, Any]] = None
        if observer is not None and before is not None:
            after = observer.snapshot()
            diff = observer.diff(before, after)
            if expected_paths is not None:
                exp_set = {str(Path(p).resolve()) for p in expected_paths}
                mutated = (
                    [m["path"] for m in diff["created"]]
                    + [m["path"] for m in diff["modified"]]
                    + [m["path"] for m in diff["deleted"]]
                    + [m["path"] for m in diff["mode_changed"]]
                )
                diff["unexpected_mutations"] = [p for p in mutated if p not in exp_set]
            side_effects = diff
        end_extra: Dict[str, Any] = {}
        if db_observer is not None and before_db is not None:
            after_db = db_observer.snapshot()
            end_extra["db_side_effects"] = db_observer.diff(before_db, after_db)
        self._append(
            "TOOL_END",
            tname,
            cmd,
            res.stdout + res.stderr,
            exit_code=res.returncode,
            execution_id=exec_id,
            side_effects=side_effects,
            extra=end_extra or None,
        )
        return res

    def run_witnessed_container_subprocess(
        self,
        image: str,
        cmd: List[str],
        tool_name: Optional[str] = None,
        docker_context: Optional[str] = None,
        mount_dir: Optional[Path] = None,
        mount_rw: bool = False,
        read_only_rootfs: bool = False,
        watch_roots: Optional[List[Path]] = None,
        expected_paths: Optional[List[Path]] = None,
    ) -> subprocess.CompletedProcess:
        """Run untrusted code inside a hardened, network-disabled, cap-dropped container."""
        docker_cmd = ["docker"]
        if docker_context:
            docker_cmd += ["--context", docker_context]
        docker_cmd += [
            "run",
            "--rm",
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
        ]
        if read_only_rootfs:
            docker_cmd.append("--read-only")
        if mount_dir is not None:
            mode = "rw" if mount_rw else "ro"
            docker_cmd += ["-v", f"{Path(mount_dir).resolve()}:/work:{mode}", "-w", "/work"]
        docker_cmd.append(image)
        docker_cmd.extend(cmd)
        return self.run_witnessed_subprocess(
            docker_cmd,
            tool_name=tool_name or f"container:{image}",
            watch_roots=watch_roots,
            expected_paths=expected_paths,
        )


def verify_witness_log(
    log_path: Path,
    dead_letter_path: Optional[Path] = None,
    archive_dir: Optional[Path] = None,
    expected_anchor_spki_sha256: Optional[str] = None,
    min_epoch_seq: Optional[int] = None,
) -> Dict[str, Any]:
    """Independently verify an OutOfProcessWitness JSONL log (crash/tamper fail-closed)."""
    errors: List[str] = []
    if not log_path.is_file():
        return {
            "verdict": "WITNESS_LOG_FAIL",
            "events": 0,
            "assurance_levels": [],
            "unexpected_side_effects": [],
            "errors": ["MISSING_WITNESS_LOG"],
        }

    raw_lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    expected_prev = GENESIS_HASH
    expected_seq = 0
    open_execs: Dict[str, Dict[str, Any]] = {}
    open_starts: Dict[str, int] = {}
    parsed_count = 0
    saw_l1 = False
    saw_l3 = False
    saw_l4_fs = False
    saw_l4_db = False
    unexpected_side_effects: List[str] = []

    for idx, raw in enumerate(raw_lines):
        try:
            ev = json.loads(raw)
        except Exception as exc:
            errors.append(f"WITNESS_CORRUPT_LINE:idx={idx}:{type(exc).__name__}")
            break
        parsed_count += 1
        phase = ev.get("phase")
        if idx == 0 and phase == "EPOCH_ANCHOR":
            expected_seq = int(ev.get("seq", 0))
            expected_prev = str(ev.get("prev_hash", ""))
            if min_epoch_seq is not None:
                got_epoch_seq = int(ev.get("epoch_seq", 0))
                if got_epoch_seq < int(min_epoch_seq):
                    errors.append(f"EPOCH_ROLLBACK_DETECTED:got={got_epoch_seq}<min={min_epoch_seq}")
            if expected_anchor_spki_sha256 is not None:
                try:
                    pub_der = base64.b64decode(ev.get("anchor_spki_b64", ""))
                    if _sha256_hex(pub_der) != expected_anchor_spki_sha256:
                        errors.append("EPOCH_ANCHOR_SPKI_MISMATCH")
                    else:
                        pub_key = serialization.load_der_public_key(pub_der)
                        sig = bytes.fromhex(ev.get("anchor_sig_hex", ""))
                        pub_key.verify(
                            sig,
                            _canonical({
                                "epoch_seq": ev.get("epoch_seq"),
                                "epoch_merkle_root": ev.get("epoch_merkle_root"),
                                "head_hash": ev.get("output_sha256"),
                                "archived_count": ev.get("archived_count"),
                                "archive_file": ev.get("archive_file"),
                            }),
                        )
                except Exception as exc:
                    errors.append(f"EPOCH_ANCHOR_SIGNATURE_INVALID:{type(exc).__name__}")
            if archive_dir is not None:
                arch_name = ev.get("archive_file")
                arch_path = Path(archive_dir) / str(arch_name or "")
                if not arch_name or not arch_path.is_file():
                    errors.append(f"EPOCH_ARCHIVE_MISSING:{arch_name}")
                else:
                    arch_rep = verify_witness_log(arch_path)
                    if arch_rep["verdict"] != "WITNESS_LOG_VERIFIED":
                        errors.append(f"EPOCH_ARCHIVE_CORRUPT:{arch_rep['errors']}")
                    else:
                        arch_events = [json.loads(ln) for ln in arch_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                        calc_root = OutOfProcessWitness._merkle_root([a["event_hash"] for a in arch_events])
                        if calc_root != ev.get("epoch_merkle_root") or arch_rep["head_hash"] != ev.get("output_sha256"):
                            errors.append("EPOCH_ARCHIVE_MERKLE_MISMATCH")

        if ev.get("seq") != expected_seq:
            errors.append(f"WITNESS_SEQ_MISMATCH:idx={idx}:got={ev.get('seq')}!=expected={expected_seq}")
        expected_seq += 1
        if ev.get("prev_hash") != expected_prev:
            errors.append(f"WITNESS_CHAIN_BROKEN:idx={idx}")
        body = {k: v for k, v in ev.items() if k != "event_hash"}
        if _sha256_hex(_canonical(body)) != ev.get("event_hash"):
            errors.append(f"WITNESS_HASH_MISMATCH:idx={idx}")
        expected_prev = ev.get("event_hash", "")
        tool = str(ev.get("tool", ""))
        exec_id = ev.get("execution_id")
        if ev.get("pid") is not None:
            saw_l1 = True
        if phase == "TOOL_START":
            saw_l3 = True
            if exec_id:
                if exec_id in open_execs:
                    errors.append(f"DUPLICATE_EXECUTION_ID:idx={idx}:{exec_id}")
                open_execs[exec_id] = {
                    "tool": tool,
                    "before_snapshot_sha256": ev.get("before_snapshot_sha256"),
                    "before_db_sha256": ev.get("before_db_sha256"),
                }
            else:
                open_starts[tool] = open_starts.get(tool, 0) + 1
        elif phase == "TOOL_END":
            saw_l3 = True
            se = ev.get("side_effects")
            if isinstance(se, dict):
                saw_l4_fs = True
                for u in se.get("unexpected_mutations", []):
                    unexpected_side_effects.append(u)
            db_se = ev.get("db_side_effects")
            if isinstance(db_se, dict):
                saw_l4_db = True
            if exec_id:
                if exec_id not in open_execs:
                    errors.append(f"ORPHAN_TOOL_END:idx={idx}:{exec_id}")
                else:
                    start_info = open_execs.pop(exec_id)
                    if (
                        isinstance(se, dict)
                        and start_info.get("before_snapshot_sha256") is not None
                        and se.get("before_snapshot_sha256") != start_info["before_snapshot_sha256"]
                    ):
                        errors.append(f"BASELINE_SNAPSHOT_TAMPERED:idx={idx}:{exec_id}")
                    if (
                        isinstance(db_se, dict)
                        and start_info.get("before_db_sha256") is not None
                        and db_se.get("before_db_sha256") != start_info["before_db_sha256"]
                    ):
                        errors.append(f"BASELINE_DB_SNAPSHOT_TAMPERED:idx={idx}:{exec_id}")
            else:
                if open_starts.get(tool, 0) <= 0:
                    errors.append(f"ORPHAN_TOOL_END:idx={idx}:{tool}")
                else:
                    open_starts[tool] -= 1

    if open_execs:
        errors.append(f"INCOMPLETE_EXECUTION_OR_CRASH:{open_execs}")
    incomplete = {k: v for k, v in open_starts.items() if v > 0}
    if incomplete:
        errors.append(f"INCOMPLETE_EXECUTION_OR_CRASH:{incomplete}")

    levels: List[str] = []
    if saw_l1:
        levels.append(ASSURANCE_LEVELS["L1"])
    if saw_l3:
        levels.append(ASSURANCE_LEVELS["L3"])
    if saw_l4_fs:
        levels.append(ASSURANCE_LEVELS["L4"])
    if saw_l4_db:
        levels.append(ASSURANCE_LEVELS["L4_DB"])

    verdict = "WITNESS_LOG_VERIFIED" if not errors else "WITNESS_LOG_FAIL"
    if dead_letter_path is not None and (errors or unexpected_side_effects):
        dl = Path(dead_letter_path)
        dl.parent.mkdir(parents=True, exist_ok=True)
        alert = {
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "log_path": str(log_path),
            "verdict": verdict,
            "errors": errors,
            "unexpected_side_effects": unexpected_side_effects,
        }
        with open(dl, "a", encoding="utf-8") as dfh:
            dfh.write(json.dumps(alert, sort_keys=True) + "\n")
            dfh.flush()
            os.fsync(dfh.fileno())

    return {
        "verdict": verdict,
        "events": parsed_count,
        "head_hash": expected_prev if parsed_count else GENESIS_HASH,
        "assurance_levels": levels,
        "unexpected_side_effects": unexpected_side_effects,
        "errors": errors,
    }
