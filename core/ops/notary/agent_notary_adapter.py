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
    "L4": "L4_EXTERNAL_SIDE_EFFECTS_OBSERVED",
}


class WorkspaceSideEffectObserver:
    """
    OS-level filesystem snapshot & diff observer.
    Independently detects created, modified, and deleted files across watched roots,
    including unexpected side effects that an audit was never pre-configured to look for.
    """

    def __init__(self, watch_roots: List[Path], ignore_paths: Optional[List[Path]] = None):
        self.watch_roots = [Path(r).resolve() for r in watch_roots]
        self.ignore_paths = {Path(p).resolve() for p in (ignore_paths or [])}

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        state: Dict[str, Dict[str, Any]] = {}
        for root in self.watch_roots:
            if not root.exists():
                continue
            if root.is_file():
                if root not in self.ignore_paths:
                    data = root.read_bytes()
                    state[str(root)] = {"size": len(data), "sha256": _sha256_hex(data)}
                continue
            for p in sorted(root.rglob("*")):
                rp = p.resolve()
                if rp in self.ignore_paths or not rp.is_file():
                    continue
                data = rp.read_bytes()
                state[str(rp)] = {"size": len(data), "sha256": _sha256_hex(data)}
        return state

    @staticmethod
    def diff(before: Dict[str, Dict[str, Any]], after: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        before_keys = set(before.keys())
        after_keys = set(after.keys())
        created = [
            {"path": k, "after_sha256": after[k]["sha256"], "size": after[k]["size"]}
            for k in sorted(after_keys - before_keys)
        ]
        deleted = [
            {"path": k, "before_sha256": before[k]["sha256"], "size": before[k]["size"]}
            for k in sorted(before_keys - after_keys)
        ]
        modified = [
            {
                "path": k,
                "before_sha256": before[k]["sha256"],
                "after_sha256": after[k]["sha256"],
            }
            for k in sorted(before_keys & after_keys)
            if before[k]["sha256"] != after[k]["sha256"]
        ]
        return {
            "created": created,
            "modified": modified,
            "deleted": deleted,
            "total_mutations": len(created) + len(modified) + len(deleted),
        }


class OutOfProcessWitness:
    """
    Append-only, flock/atomic-lock-synchronized, fsynced external witness log
    that observes actual tool/subprocess invocations (TOOL_START -> TOOL_END),
    optional OS-level filesystem side effects, and Merkle epoch compaction.
    """

    def __init__(self, log_path: Path):
        self.log_path = Path(log_path)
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
                    deadline = time.monotonic() + 10.0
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

    def compact_epoch(self, archive_dir: Path) -> Dict[str, Any]:
        """
        Verify current log (fail-closed), archive raw events, and rotate log
        anchored to the archived epoch's Merkle root and head hash.
        """
        rep = verify_witness_log(self.log_path)
        if rep["verdict"] != "WITNESS_LOG_VERIFIED":
            raise RuntimeError(f"COMPACT_REFUSED_UNVERIFIED_LOG:{rep['errors']}")
        raw_lines = [ln for ln in self.log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        events = [json.loads(ln) for ln in raw_lines]
        if not events:
            return {"compacted": 0, "merkle_root": GENESIS_HASH}
        merkle_root = self._merkle_root([ev["event_hash"] for ev in events])
        head_hash = events[-1]["event_hash"]
        next_seq = int(events[-1]["seq"]) + 1
        archive_dir = Path(archive_dir)
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_file = archive_dir / f"epoch_{events[0]['seq']}_{events[-1]['seq']}.jsonl"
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
            "epoch_merkle_root": merkle_root,
            "archived_count": len(events),
        }
        anchor_ev = dict(anchor_body, event_hash=_sha256_hex(_canonical(anchor_body)))
        self.log_path.write_text(json.dumps(anchor_ev, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
        return {
            "compacted": len(events),
            "merkle_root": merkle_root,
            "head_hash": head_hash,
            "archive_file": str(archive_file),
            "anchor_seq": next_seq,
        }

    def run_witnessed_subprocess(
        self,
        cmd: List[str],
        tool_name: Optional[str] = None,
        watch_roots: Optional[List[Path]] = None,
        expected_paths: Optional[List[Path]] = None,
    ) -> subprocess.CompletedProcess:
        tname = tool_name or (cmd[0] if cmd else "subprocess")
        exec_id = f"{os.getpid()}-{time.time_ns()}"
        observer = (
            WorkspaceSideEffectObserver(watch_roots, ignore_paths=[self.log_path])
            if watch_roots
            else None
        )
        before = observer.snapshot() if observer else None
        self._append("TOOL_START", tname, cmd, None, exit_code=None, execution_id=exec_id)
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
                )
                diff["unexpected_mutations"] = [p for p in mutated if p not in exp_set]
            side_effects = diff
        self._append(
            "TOOL_END",
            tname,
            cmd,
            res.stdout + res.stderr,
            exit_code=res.returncode,
            execution_id=exec_id,
            side_effects=side_effects,
        )
        return res

    def run_witnessed_container_subprocess(
        self,
        image: str,
        cmd: List[str],
        tool_name: Optional[str] = None,
        docker_context: Optional[str] = None,
        mount_dir: Optional[Path] = None,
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
        if mount_dir is not None:
            docker_cmd += ["-v", f"{Path(mount_dir).resolve()}:/work:ro", "-w", "/work"]
        docker_cmd.append(image)
        docker_cmd.extend(cmd)
        return self.run_witnessed_subprocess(docker_cmd, tool_name=tool_name or f"container:{image}")


def verify_witness_log(log_path: Path, dead_letter_path: Optional[Path] = None) -> Dict[str, Any]:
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
    open_execs: Dict[str, str] = {}
    open_starts: Dict[str, int] = {}
    parsed_count = 0
    saw_l1 = False
    saw_l3 = False
    saw_l4 = False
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
                open_execs[exec_id] = tool
            else:
                open_starts[tool] = open_starts.get(tool, 0) + 1
        elif phase == "TOOL_END":
            saw_l3 = True
            se = ev.get("side_effects")
            if isinstance(se, dict):
                saw_l4 = True
                for u in se.get("unexpected_mutations", []):
                    unexpected_side_effects.append(u)
            if exec_id:
                if exec_id not in open_execs:
                    errors.append(f"ORPHAN_TOOL_END:idx={idx}:{exec_id}")
                else:
                    open_execs.pop(exec_id)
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
    if saw_l4:
        levels.append(ASSURANCE_LEVELS["L4"])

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
