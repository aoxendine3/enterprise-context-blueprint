#!/usr/bin/env python3
"""
Sophia Labs SDK — XORAS Systems.

Standalone, offline-first Python SDK integrating:
  1. FacultyRegistry: loads all doctorate faculty chairs from faculty/*/profile.json and SOUL.md.
  2. LocalModelClient: zero-dependency urllib.request client for local OpenAI-compatible (Qwen4)
     and Ollama chat endpoints with graceful offline error handling.
  3. SophiaAgent: fail-closed coaching and verification agent tying together FacultyRegistry,
     SophiaVerificationPipeline, and SessionScribe (with DART persistence).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
import sqlite3
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from session_scribe import SessionScribe
from verifier_pipeline import SophiaVerificationPipeline

DEFAULT_OPENAI_ENDPOINT = "http://127.0.0.1:8088/v1/chat/completions"
DEFAULT_OLLAMA_ENDPOINT = "http://127.0.0.1:11434/api/chat"

_CHAIR_TOPIC_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "01_formal_verification": (
        "z3",
        "smt",
        "hoare",
        "invariant",
        "proof",
        "formal",
        "precondition",
        "postcondition",
        "counterexample",
        "unsat",
        "sat",
        "separation logic",
        "verify",
    ),
    "02_systems_and_security": (
        "kernel",
        "memory",
        "containment",
        "sandbox",
        "security",
        "ast",
        "syscall",
        "capability",
        "operating system",
        "buffer",
        "isolation",
        "exploit",
    ),
    "03_distributed_consensus": (
        "distributed",
        "consensus",
        "raft",
        "paxos",
        "saga",
        "concurrency",
        "deadlock",
        "race",
        "replication",
        "quorum",
        "byzantine",
        "transaction",
    ),
    "04_ai_epistemology": (
        "epistemic",
        "grounding",
        "hallucination",
        "llm",
        "rag",
        "citation",
        "inference",
        "calibration",
        "ai",
    ),
    "05_software_engineering_governance": (
        "architecture",
        "governance",
        "refactor",
        "modularity",
        "coupling",
        "swebok",
        "review",
        "technical debt",
        "design pattern",
    ),
    "06_pedagogy_and_mentorship": (
        "pedagogy",
        "socratic",
        "mentorship",
        "bloom",
        "mastery",
        "learning",
        "teach",
        "coach",
        "rubric",
        "hint",
    ),
}


def _compute_root_digest(profile_text: str, soul_text: str, agents_text: str) -> str:
    """Compute the deterministic SHA-256 root_digest over (profile.json, SOUL.md, AGENTS.md)."""
    hasher = hashlib.sha256()
    for part_name, content in (
        ("profile.json", profile_text),
        ("SOUL.md", soul_text),
        ("AGENTS.md", agents_text),
    ):
        hasher.update(part_name.encode("utf-8"))
        hasher.update(b"\n")
        hasher.update(content.encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()


class CitizenCapsule:
    """
    Isolated per-chair sandbox (<chair_dir>/capsule/) with strict path confinement,
    local SQLite state (capsule_memory.db), and root-contract manifest (capsule_manifest.json).
    """

    SCHEMA_VERSION = "xoras.sophia.citizen_capsule.v1"

    def __init__(self, chair_dir: Path, chair_id: Optional[str] = None):
        self._lock = threading.RLock()
        self.chair_dir = Path(chair_dir).resolve()
        self.chair_id = chair_id or self.chair_dir.name
        self.capsule_dir = (self.chair_dir / "capsule").resolve()
        if not self.capsule_dir.is_relative_to(self.chair_dir):
            raise PermissionError(
                f"Capsule directory escapes chair root: {self.capsule_dir}"
            )
        self.db_path = self.resolve_path("capsule_memory.db")
        self.manifest_path = self.resolve_path("capsule_manifest.json")
        self._initialize_storage()

    def resolve_path(self, target: str | Path) -> Path:
        """
        Resolve a path strictly inside this chair's capsule directory.

        Raises PermissionError on any path traversal, symlink escape, or cross-chair access.
        """
        target_str = str(target)
        if "\x00" in target_str:
            raise PermissionError(
                f"Path confinement violation for {self.chair_id}: null byte in path"
            )
        raw = Path(target)
        if raw.is_absolute():
            candidate = raw.resolve()
        else:
            candidate = (self.capsule_dir / raw).resolve()

        if not candidate.is_relative_to(self.capsule_dir):
            raise PermissionError(
                f"Path confinement violation for {self.chair_id}: "
                f"'{target}' resolves outside {self.capsule_dir}"
            )
        return candidate

    def _connect_db(self, db_file: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(db_file, timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _initialize_storage(self) -> None:
        """Create capsule directory, SQLite schema, and initial manifest if absent."""
        with self._lock:
            self.capsule_dir.mkdir(parents=True, exist_ok=True)
            with contextlib.closing(self._connect_db(self.db_path)) as conn:
                with conn:
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS capsule_state (
                            key TEXT PRIMARY KEY,
                            value_json TEXT NOT NULL,
                            updated_utc TEXT NOT NULL
                        )
                        """
                    )

            if not self.manifest_path.exists():
                self._write_manifest(
                    {
                        "chair_id": self.chair_id,
                        "schema": self.SCHEMA_VERSION,
                        "status": "INITIALIZED",
                        "root_digest": None,
                        "soul_sha256": None,
                        "agents_sha256": None,
                        "db_file": "capsule_memory.db",
                        "updated_utc": datetime.now(timezone.utc).isoformat(),
                    }
                )

    def _write_manifest(self, manifest: Dict[str, Any]) -> None:
        path = self.resolve_path("capsule_manifest.json")
        path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    def read_manifest(self) -> Dict[str, Any]:
        """Read and parse capsule_manifest.json."""
        path = self.resolve_path("capsule_manifest.json")
        return json.loads(path.read_text(encoding="utf-8"))

    def sync_with_root(
        self,
        root_digest: str,
        soul_text: str,
        agents_text: str,
    ) -> Dict[str, Any]:
        """Synchronize capsule_manifest.json with the chair's hydrated root_digest."""
        self._initialize_storage()
        manifest = {
            "chair_id": self.chair_id,
            "schema": self.SCHEMA_VERSION,
            "status": "SYNCED",
            "root_digest": root_digest,
            "soul_sha256": hashlib.sha256(soul_text.encode("utf-8")).hexdigest(),
            "agents_sha256": hashlib.sha256(agents_text.encode("utf-8")).hexdigest(),
            "db_file": "capsule_memory.db",
            "updated_utc": datetime.now(timezone.utc).isoformat(),
        }
        self._write_manifest(manifest)
        return manifest

    def write_state(self, key: str, value: Any) -> Dict[str, Any]:
        """Persist a JSON-serializable value in this chair's isolated capsule_memory.db."""
        if not isinstance(key, str) or not key.strip() or "\x00" in key:
            raise ValueError("State key must be a non-empty string without null bytes.")
        now_utc = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(value)
        with self._lock:
            db_file = self.resolve_path("capsule_memory.db")
            with contextlib.closing(self._connect_db(db_file)) as conn:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO capsule_state (key, value_json, updated_utc)
                        VALUES (?, ?, ?)
                        ON CONFLICT(key) DO UPDATE SET
                            value_json = excluded.value_json,
                            updated_utc = excluded.updated_utc
                        """,
                        (key, payload, now_utc),
                    )
        return {"chair_id": self.chair_id, "key": key, "updated_utc": now_utc}

    def read_state(self, key: str, default: Any = None) -> Any:
        """Read a JSON-deserialized value from this chair's isolated capsule_memory.db."""
        if not isinstance(key, str) or not key.strip() or "\x00" in key:
            raise ValueError("State key must be a non-empty string without null bytes.")
        with self._lock:
            db_file = self.resolve_path("capsule_memory.db")
            with contextlib.closing(self._connect_db(db_file)) as conn:
                row = conn.execute(
                    "SELECT value_json FROM capsule_state WHERE key = ?",
                    (key,),
                ).fetchone()
        if row is None:
            return default
        return json.loads(row[0])

    def list_keys(self) -> List[str]:
        """Return all keys stored in this chair's capsule_memory.db."""
        with self._lock:
            db_file = self.resolve_path("capsule_memory.db")
            with contextlib.closing(self._connect_db(db_file)) as conn:
                rows = conn.execute(
                    "SELECT key FROM capsule_state ORDER BY key ASC"
                ).fetchall()
        return [r[0] for r in rows]

    def sovereign_delete(self) -> Dict[str, Any]:
        """Wipe and re-initialize ONLY this chair's capsule sandbox."""
        with self._lock:
            if not self.capsule_dir.is_relative_to(self.chair_dir) or self.capsule_dir == self.chair_dir:
                raise PermissionError(
                    f"Refusing sovereign_delete outside confined capsule: {self.capsule_dir}"
                )
            if self.capsule_dir.exists():
                shutil.rmtree(self.capsule_dir)
            self._initialize_storage()
        return {
            "chair_id": self.chair_id,
            "status": "WIPED_AND_REINITIALIZED",
            "capsule_dir": str(self.capsule_dir),
        }

    def verify_soul_heartbeat_sync(self) -> bool:
        """
        Verify that SOUL.md, AGENTS.md, HEARTBEAT.json, and capsule_manifest.json
        are all present and synchronized with the deterministic root_digest.
        """
        profile_path = self.chair_dir / "profile.json"
        soul_path = self.chair_dir / "SOUL.md"
        agents_path = self.chair_dir / "AGENTS.md"
        heartbeat_path = self.chair_dir / "HEARTBEAT.json"

        try:
            manifest_path = self.resolve_path("capsule_manifest.json")
            db_path = self.resolve_path("capsule_memory.db")
        except PermissionError:
            return False

        for required in (profile_path, soul_path, agents_path, heartbeat_path, manifest_path, db_path):
            if not required.is_file():
                return False

        try:
            profile_text = profile_path.read_text(encoding="utf-8")
            soul_text = soul_path.read_text(encoding="utf-8")
            agents_text = agents_path.read_text(encoding="utf-8")
            heartbeat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False

        expected_digest = _compute_root_digest(profile_text, soul_text, agents_text)
        expected_soul_sha = hashlib.sha256(soul_text.encode("utf-8")).hexdigest()
        expected_agents_sha = hashlib.sha256(agents_text.encode("utf-8")).hexdigest()

        return (
            heartbeat.get("chair_id") == self.chair_id
            and heartbeat.get("status") == "HYDRATED"
            and heartbeat.get("root_digest") == expected_digest
            and manifest.get("chair_id") == self.chair_id
            and manifest.get("status") == "SYNCED"
            and manifest.get("root_digest") == expected_digest
            and manifest.get("soul_sha256") == expected_soul_sha
            and manifest.get("agents_sha256") == expected_agents_sha
        )


@dataclass(frozen=True)
class FacultyChair:
    """Represents a loaded Sophia Labs doctorate faculty chair."""

    id: str
    seat: str
    degree: str
    level: str
    standards: Dict[str, Any]
    ssot_engine_bindings: List[str]
    pedagogy: Dict[str, Any]
    inference: Dict[str, Any]
    soul_markdown: str
    profile_path: Path
    soul_path: Path

    def system_prompt(self) -> str:
        """Return the chair's SOUL.md persona and epistemic rules as a system prompt."""
        header = f"{self.seat} ({self.degree})\nLevel: {self.level}\n"
        return f"{header}\n{self.soul_markdown}".strip()


class FacultyRegistry:
    """Discovers and loads all doctorate faculty chairs from faculty/*/profile.json and SOUL.md."""

    def __init__(self, faculty_dir: Optional[Path] = None):
        base_dir = Path(__file__).resolve().parent
        self.faculty_dir = Path(faculty_dir) if faculty_dir else (base_dir / "faculty")
        self._chairs: Dict[str, FacultyChair] = {}
        self.reload()

    def reload(self) -> None:
        """Load or reload all faculty chair definitions from disk."""
        self._chairs.clear()
        if not self.faculty_dir.exists():
            raise FileNotFoundError(f"Faculty directory not found: {self.faculty_dir}")

        for profile_path in sorted(self.faculty_dir.glob("*/profile.json")):
            chair_dir = profile_path.parent
            soul_path = chair_dir / "SOUL.md"
            if not soul_path.exists():
                raise FileNotFoundError(f"Missing SOUL.md for faculty chair at {chair_dir}")

            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            soul_md = soul_path.read_text(encoding="utf-8")
            chair_id = profile["id"]
            self._chairs[chair_id] = FacultyChair(
                id=chair_id,
                seat=profile["seat"],
                degree=profile["degree"],
                level=profile["level"],
                standards=profile.get("standards", {}),
                ssot_engine_bindings=profile.get("ssot_engine_bindings", []),
                pedagogy=profile.get("pedagogy", {}),
                inference=profile.get("inference", {}),
                soul_markdown=soul_md,
                profile_path=profile_path,
                soul_path=soul_path,
            )

    def list_chairs(self) -> List[FacultyChair]:
        """Return all loaded faculty chairs ordered by ID."""
        return [self._chairs[cid] for cid in sorted(self._chairs)]

    def chair_ids(self) -> List[str]:
        """Return sorted list of faculty chair IDs."""
        return sorted(self._chairs)

    def get(self, chair_id: str) -> FacultyChair:
        """Return a specific faculty chair by ID or raise KeyError."""
        if chair_id not in self._chairs:
            raise KeyError(f"Unknown faculty chair: {chair_id}")
        return self._chairs[chair_id]

    def route(self, topic: str, default_chair_id: str = "06_pedagogy_and_mentorship") -> FacultyChair:
        """Select the best-matching faculty chair for a topic string."""
        if not self._chairs:
            raise RuntimeError("No faculty chairs loaded in registry.")
        normalized = (topic or "").lower()
        best_id: Optional[str] = None
        best_score = 0
        for chair_id, keywords in _CHAIR_TOPIC_KEYWORDS.items():
            if chair_id not in self._chairs:
                continue
            score = sum(1 for kw in keywords if kw in normalized)
            if score > best_score:
                best_score = score
                best_id = chair_id

        if best_id is not None:
            return self._chairs[best_id]
        if default_chair_id in self._chairs:
            return self._chairs[default_chair_id]
        return self.list_chairs()[0]

    def get_capsule(self, chair_id: str) -> CitizenCapsule:
        """Return the isolated CitizenCapsule for a specific faculty chair."""
        chair = self.get(chair_id)
        return CitizenCapsule(chair_dir=chair.profile_path.parent, chair_id=chair.id)

    def hydrate_and_wake(self, chair_id: str) -> Dict[str, Any]:
        """
        Hydrate a faculty chair's root contract, update its HEARTBEAT.json,
        and initialize/sync its isolated CitizenCapsule.

        Reads profile.json, SOUL.md, AGENTS.md, and HEARTBEAT.json, computes a
        deterministic SHA-256 root_digest over (profile.json, SOUL.md, AGENTS.md),
        persists status="HYDRATED", last_wake_utc, and root_digest to HEARTBEAT.json,
        syncs capsule_manifest.json, and returns the hydrated wake state.
        """
        chair = self.get(chair_id)
        chair_dir = chair.profile_path.parent
        profile_path = chair_dir / "profile.json"
        soul_path = chair_dir / "SOUL.md"
        agents_path = chair_dir / "AGENTS.md"
        heartbeat_path = chair_dir / "HEARTBEAT.json"

        for required_path in (profile_path, soul_path, agents_path, heartbeat_path):
            if not required_path.exists():
                raise FileNotFoundError(
                    f"Missing root contract file for {chair_id}: {required_path}"
                )

        profile_text = profile_path.read_text(encoding="utf-8")
        soul_text = soul_path.read_text(encoding="utf-8")
        agents_text = agents_path.read_text(encoding="utf-8")
        heartbeat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
        profile = json.loads(profile_text)

        root_digest = _compute_root_digest(profile_text, soul_text, agents_text)

        last_wake_utc = datetime.now(timezone.utc).isoformat()
        heartbeat["chair_id"] = chair_id
        heartbeat["status"] = "HYDRATED"
        heartbeat["last_wake_utc"] = last_wake_utc
        heartbeat["root_digest"] = root_digest
        heartbeat.setdefault("capabilities", [])
        heartbeat.setdefault("bound_modules", [])

        heartbeat_path.write_text(
            json.dumps(heartbeat, indent=2) + "\n",
            encoding="utf-8",
        )

        capsule = CitizenCapsule(chair_dir=chair_dir, chair_id=chair_id)
        capsule_manifest = capsule.sync_with_root(
            root_digest=root_digest,
            soul_text=soul_text,
            agents_text=agents_text,
        )

        return {
            "chair_id": chair_id,
            "seat": profile.get("seat", chair.seat),
            "degree": profile.get("degree", chair.degree),
            "level": profile.get("level", chair.level),
            "status": "HYDRATED",
            "last_wake_utc": last_wake_utc,
            "root_digest": root_digest,
            "capabilities": heartbeat["capabilities"],
            "bound_modules": heartbeat["bound_modules"],
            "profile": profile,
            "soul_markdown": soul_text,
            "agents_markdown": agents_text,
            "heartbeat": heartbeat,
            "capsule_dir": str(capsule.capsule_dir),
            "capsule_manifest": capsule_manifest,
        }

    def hydrate_all(self) -> List[Dict[str, Any]]:
        """Hydrate and wake all faculty chairs ordered by chair ID."""
        return [self.hydrate_and_wake(chair_id) for chair_id in self.chair_ids()]


class LocalModelClient:
    """
    Zero-dependency offline-first HTTP client using urllib.request.

    Supports:
      - OpenAI-compatible chat completions (default: http://127.0.0.1:8088/v1/chat/completions)
      - Ollama chat API (http://127.0.0.1:11434/api/chat)
    """

    def __init__(
        self,
        backend: str = "openai",
        endpoint: Optional[str] = None,
        model: str = "qwen4",
        timeout_s: float = 30.0,
    ):
        backend_norm = backend.lower().strip()
        if backend_norm not in ("openai", "ollama"):
            raise ValueError(f"Unsupported backend '{backend}'. Expected 'openai' or 'ollama'.")
        self.backend = backend_norm
        self.endpoint = endpoint or (
            DEFAULT_OPENAI_ENDPOINT if self.backend == "openai" else DEFAULT_OLLAMA_ENDPOINT
        )
        self.model = model
        self.timeout_s = timeout_s

    def build_payload(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Build the JSON request payload for the configured local backend."""
        msg_list = [{"role": m["role"], "content": m["content"]} for m in messages]
        if self.backend == "openai":
            payload: Dict[str, Any] = {
                "model": self.model,
                "messages": msg_list,
                "temperature": temperature,
                "stream": False,
            }
            if max_tokens is not None:
                payload["max_tokens"] = max_tokens
            return payload

        options: Dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            options["num_predict"] = max_tokens
        return {
            "model": self.model,
            "messages": msg_list,
            "stream": False,
            "options": options,
        }

    def build_request(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: Optional[int] = None,
    ) -> urllib.request.Request:
        """Build a urllib.request.Request ready for transmission."""
        payload = self.build_payload(messages, temperature=temperature, max_tokens=max_tokens)
        body = json.dumps(payload).encode("utf-8")
        return urllib.request.Request(
            url=self.endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

    def _extract_content(self, data: Dict[str, Any]) -> str:
        if self.backend == "openai":
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg = choices[0].get("message") or {}
                return str(msg.get("content", ""))
            return ""
        msg = data.get("message") or {}
        return str(msg.get("content", ""))

    def chat(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Send a chat completion request; return structured error metadata if server is down."""
        req = self.build_request(messages, temperature=temperature, max_tokens=max_tokens)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
            parsed = json.loads(raw)
            return {
                "ok": True,
                "backend": self.backend,
                "endpoint": self.endpoint,
                "model": self.model,
                "content": self._extract_content(parsed),
                "raw": parsed,
                "error": None,
            }
        except urllib.error.HTTPError as exc:
            return {
                "ok": False,
                "backend": self.backend,
                "endpoint": self.endpoint,
                "model": self.model,
                "content": "",
                "raw": None,
                "error": f"HTTP {exc.code}: {exc.reason}",
            }
        except urllib.error.URLError as exc:
            return {
                "ok": False,
                "backend": self.backend,
                "endpoint": self.endpoint,
                "model": self.model,
                "content": "",
                "raw": None,
                "error": f"Local model server unreachable at {self.endpoint}: {exc.reason}",
            }
        except (TimeoutError, OSError, json.JSONDecodeError) as exc:
            return {
                "ok": False,
                "backend": self.backend,
                "endpoint": self.endpoint,
                "model": self.model,
                "content": "",
                "raw": None,
                "error": f"Local model request failed: {exc}",
            }


@dataclass
class SophiaAgent:
    """
    XORAS Systems Sophia Labs Agent.

    Coordinates a FacultyRegistry chair, fail-closed SophiaVerificationPipeline,
    SessionScribe (with DART persistence), and LocalModelClient.
    """

    registry: FacultyRegistry = field(default_factory=FacultyRegistry)
    verifier: SophiaVerificationPipeline = field(default_factory=SophiaVerificationPipeline)
    scribe: SessionScribe = field(default_factory=SessionScribe)
    model_client: LocalModelClient = field(default_factory=LocalModelClient)
    default_chair_id: Optional[str] = None

    def select_chair(self, prompt: str = "", chair_id: Optional[str] = None) -> FacultyChair:
        """Resolve explicit chair_id, agent default_chair_id, or topic-routed chair."""
        target = chair_id or self.default_chair_id
        if target:
            return self.registry.get(target)
        return self.registry.route(prompt)

    def verify_and_log(
        self,
        code: str,
        tests: str = "",
        z3_spec: Optional[Dict[str, Any]] = None,
        actor: str = "sophia_agent",
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        """Run AST, sandbox test, and Z3 verification, then record the receipt to SessionScribe + DART."""
        receipt = self.verifier.verify_submission(code=code, tests=tests, z3_spec=z3_spec)
        badge = receipt["badge"]
        summary = (
            f"Verification badge={badge}; "
            f"ast_passed={receipt['ast_safety']['passed']}; "
            f"sandbox={receipt['sandbox_tests']['status']}; "
            f"z3={receipt['z3_verification']['status']}"
        )
        scribe_entry = self.scribe.record(
            actor=actor,
            event=f"VERIFY_{badge}",
            summary=summary,
            refs=[f"receipt:{receipt['sha256'][:12]}", f"code:{receipt['code_sha256'][:12]}"],
            lattice=lattice,
        )
        return {
            "receipt": receipt,
            "scribe_entry": scribe_entry,
        }

    def coach(
        self,
        prompt: str,
        code: Optional[str] = None,
        tests: str = "",
        z3_spec: Optional[Dict[str, Any]] = None,
        chair_id: Optional[str] = None,
        lattice: str = "INTERNAL",
    ) -> Dict[str, Any]:
        """
        Verify submitted code *before* coaching, invoke the local model with the
        selected faculty chair's SOUL.md, and log the session to SessionScribe + DART.
        """
        chair = self.select_chair(prompt=prompt, chair_id=chair_id)

        verification_result: Optional[Dict[str, Any]] = None
        if code is not None:
            verification_result = self.verify_and_log(
                code=code,
                tests=tests,
                z3_spec=z3_spec,
                actor=chair.id,
                lattice=lattice,
            )
            receipt = verification_result["receipt"]
            verification_context = (
                f"VERIFICATION_RECEIPT (fail-closed):\n"
                f"- badge: {receipt['badge']}\n"
                f"- ast_safety: {json.dumps(receipt['ast_safety'])}\n"
                f"- sandbox_tests: {json.dumps(receipt['sandbox_tests'])}\n"
                f"- z3_verification: {json.dumps(receipt['z3_verification'])}\n"
                f"- receipt_sha256: {receipt['sha256']}"
            )
        else:
            verification_context = (
                "VERIFICATION_RECEIPT: NOT_CHECKABLE (no code submitted for verification)."
            )

        user_content = f"{verification_context}\n\nLEARNER_PROMPT:\n{prompt}"
        if code is not None:
            user_content += f"\n\nSUBMITTED_CODE:\n```python\n{code}\n```"

        messages = [
            {"role": "system", "content": chair.system_prompt()},
            {"role": "user", "content": user_content},
        ]
        model_response = self.model_client.chat(messages)

        badge_tag = (
            verification_result["receipt"]["badge"] if verification_result else "NO_CODE"
        )
        model_status = "OK" if model_response["ok"] else "OFFLINE"
        coach_entry = self.scribe.record(
            actor=chair.id,
            event="COACH_SESSION",
            summary=f"Chair={chair.id} badge={badge_tag} model_status={model_status}",
            refs=(
                [f"receipt:{verification_result['receipt']['sha256'][:12]}"]
                if verification_result
                else []
            ),
            lattice=lattice,
        )

        return {
            "chair_id": chair.id,
            "chair_seat": chair.seat,
            "verification": verification_result,
            "model_response": model_response,
            "scribe_entry": coach_entry,
        }


def _is_local_or_lan_host(host: str) -> bool:
    """Return True only for loopback or private LAN hosts (never external cloud APIs)."""
    import ipaddress

    h = (host or "").strip().lower()
    if h in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        ip = ipaddress.ip_address(h)
        return ip.is_loopback or ip.is_private
    except ValueError:
        return h.endswith(".local")


def assert_distinct_local_models(
    validator_endpoint: str,
    validator_model: str,
    witness_endpoint: str,
    witness_model: str,
) -> Dict[str, Any]:
    """Fail-closed guard: Validator and Witness must be distinct local/LAN models."""
    from urllib.parse import urlparse

    v_parsed = urlparse(validator_endpoint)
    w_parsed = urlparse(witness_endpoint)
    if not _is_local_or_lan_host(v_parsed.hostname or ""):
        raise ValueError(f"Validator endpoint must be local/LAN only, got: {validator_endpoint}")
    if not _is_local_or_lan_host(w_parsed.hostname or ""):
        raise ValueError(f"Witness endpoint must be local/LAN only, got: {witness_endpoint}")

    v_norm_model = validator_model.strip().lower()
    w_norm_model = witness_model.strip().lower()
    v_host_port = f"{(v_parsed.hostname or '').lower()}:{v_parsed.port or 80}"
    w_host_port = f"{(w_parsed.hostname or '').lower()}:{w_parsed.port or 80}"

    if v_norm_model == w_norm_model and v_host_port == w_host_port:
        raise ValueError(
            "Validator and Witness cannot share the same local model and endpoint."
        )
    if v_norm_model == w_norm_model:
        raise ValueError(
            f"Validator and Witness must use distinct models, both got '{validator_model}'."
        )
    return {
        "separated": True,
        "local_only": True,
        "validator": {"endpoint": validator_endpoint, "model": validator_model},
        "witness": {"endpoint": witness_endpoint, "model": witness_model},
    }


__all__ = [
    "CitizenCapsule",
    "DEFAULT_OLLAMA_ENDPOINT",
    "DEFAULT_OPENAI_ENDPOINT",
    "FacultyChair",
    "FacultyRegistry",
    "LocalModelClient",
    "SophiaAgent",
    "assert_distinct_local_models",
]
