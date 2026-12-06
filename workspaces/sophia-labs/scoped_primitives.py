#!/usr/bin/env python3
"""
XORAS Systems — Sophia Labs Context Limit Architecture: Scoped Primitives.

Provides:
  - StateVersionGuard: monotonic state version tracking (V0, V1, ...) with
    fail-closed StaleViewError detection and SessionScribe STALE_VIEW_BLOCKED logging.
  - ToolPrimitive: parameterized, off-model reusable functional unit.
  - PrometheanToolRegistry: intent-scoped registry returning only the single
    hyper-relevant ToolPrimitive schema per step.
  - PlanStep, ExecutionReceipt, PlanThenExecutePipeline: trusted plan-locking
    and isolated sequential execution with quarantined immutable receipts.
"""

from __future__ import annotations

import copy
import re
import threading
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from session_scribe import SessionScribe

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class StaleViewError(RuntimeError):
    """Raised (fail-closed) when a tool primitive is invoked against a stale state version."""

    def __init__(
        self,
        expected_version: str,
        current_version: str,
        primitive_name: str = "<unknown>",
    ) -> None:
        self.expected_version = expected_version
        self.current_version = current_version
        self.primitive_name = primitive_name
        super().__init__(
            f"STALE_VIEW_BLOCKED: primitive '{primitive_name}' expected {expected_version}, "
            f"but current state is {current_version}"
        )


@dataclass(frozen=True)
class ToolPrimitive:
    """Parameterized, off-model reusable functional unit."""

    name: str
    domain: str
    schema: Dict[str, Any]
    handler: Callable[..., Any]
    keywords: Tuple[str, ...] = field(default_factory=tuple)

    def invoke(self, params: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Any:
        merged: Dict[str, Any] = {}
        if params:
            merged.update(params)
        merged.update(kwargs)
        return self.handler(**merged)

    def scoped_schema(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "domain": self.domain,
            "schema": copy.deepcopy(self.schema),
        }


class StateVersionGuard:
    """
    Tracks monotonic state versions (V0, V1, ...).
    Before executing any tool primitive, verifies expected_version == current_version.
    On mismatch, fails closed with StaleViewError and logs STALE_VIEW_BLOCKED to SessionScribe.
    """

    def __init__(
        self,
        initial_version: int = 0,
        scribe: Optional[SessionScribe] = None,
        actor: str = "state_version_guard",
    ) -> None:
        if not isinstance(initial_version, int) or isinstance(initial_version, bool):
            raise TypeError("initial_version must be an integer")
        if initial_version < 0:
            raise ValueError("initial_version must be >= 0")
        self._version: int = initial_version
        self._lock = threading.RLock()
        self.scribe: SessionScribe = scribe if scribe is not None else SessionScribe()
        self.actor = actor

    @property
    def version_number(self) -> int:
        with self._lock:
            return self._version

    @property
    def current_version(self) -> str:
        with self._lock:
            return f"V{self._version}"

    def check(self, expected_version: str, primitive_name: str = "<unknown>") -> None:
        with self._lock:
            current = self.current_version
            if expected_version != current:
                self.scribe.record(
                    actor=self.actor,
                    event="STALE_VIEW_BLOCKED",
                    summary=(
                        f"Blocked '{primitive_name}': expected {expected_version}, "
                        f"current {current}"
                    ),
                    refs=[primitive_name, f"expected:{expected_version}", f"current:{current}"],
                    lattice="INTERNAL",
                )
                raise StaleViewError(
                    expected_version=expected_version,
                    current_version=current,
                    primitive_name=primitive_name,
                )

    def advance(self) -> str:
        with self._lock:
            self._version += 1
            return self.current_version

    def execute_with_versions(
        self,
        primitive: ToolPrimitive,
        expected_version: str,
        params: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Tuple[Any, str, str]:
        with self._lock:
            self.check(expected_version=expected_version, primitive_name=primitive.name)
            version_before = self.current_version
            result = primitive.invoke(params=params, **kwargs)
            version_after = self.advance()
            return result, version_before, version_after

    def execute(
        self,
        primitive: ToolPrimitive,
        expected_version: str,
        params: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> Any:
        result, _before, _after = self.execute_with_versions(
            primitive=primitive,
            expected_version=expected_version,
            params=params,
            **kwargs,
        )
        return result


def _tokenize(text: str) -> List[str]:
    return _TOKEN_RE.findall(text.lower())


def _extract_schema_tokens(schema: Dict[str, Any]) -> List[str]:
    tokens: List[str] = []
    desc = schema.get("description")
    if isinstance(desc, str):
        tokens.extend(_tokenize(desc))
    props = schema.get("properties")
    if isinstance(props, dict):
        for prop_name, prop_meta in props.items():
            tokens.extend(_tokenize(str(prop_name)))
            if isinstance(prop_meta, dict) and isinstance(prop_meta.get("description"), str):
                tokens.extend(_tokenize(prop_meta["description"]))
    return tokens


class PrometheanToolRegistry:
    """
    Registry of ToolPrimitives that enforces Context Limit discipline:
    retrieve_single_schema(intent_query) returns ONLY the single hyper-relevant
    ToolPrimitive schema for the current step, never the full catalog.
    """

    def __init__(self, primitives: Optional[Iterable[ToolPrimitive]] = None) -> None:
        self._primitives: Dict[str, ToolPrimitive] = {}
        if primitives is not None:
            for prim in primitives:
                self.register(prim)

    def register(self, primitive: ToolPrimitive) -> None:
        if not primitive.name:
            raise ValueError("ToolPrimitive.name must be non-empty")
        self._primitives[primitive.name] = primitive

    def get(self, name: str) -> ToolPrimitive:
        if name not in self._primitives:
            raise KeyError(f"Unknown ToolPrimitive: {name}")
        return self._primitives[name]

    def list_names(self) -> List[str]:
        return list(self._primitives.keys())

    def retrieve_single_schema(self, intent_query: str) -> Dict[str, Any]:
        if not isinstance(intent_query, str):
            raise TypeError("intent_query must be a string")
        if not self._primitives:
            raise LookupError("PrometheanToolRegistry is empty")
        query_tokens = set(_tokenize(intent_query))
        if not query_tokens:
            raise ValueError("intent_query must contain at least one searchable token")

        best_prim: Optional[ToolPrimitive] = None
        best_score: int = 0

        for prim in self._primitives.values():
            score = 0
            name_tokens = set(_tokenize(prim.name))
            domain_tokens = set(_tokenize(prim.domain))
            keyword_tokens = set()
            for kw in prim.keywords:
                keyword_tokens.update(_tokenize(kw))
            schema_tokens = set(_extract_schema_tokens(prim.schema))

            if prim.name.lower() in intent_query.lower():
                score += 10
            score += 4 * len(query_tokens & name_tokens)
            score += 3 * len(query_tokens & keyword_tokens)
            score += 2 * len(query_tokens & domain_tokens)
            score += len(query_tokens & schema_tokens)

            if score > best_score:
                best_score = score
                best_prim = prim

        if best_prim is None or best_score == 0:
            raise LookupError(f"No ToolPrimitive matched intent_query: {intent_query!r}")

        return best_prim.scoped_schema()


@dataclass(frozen=True)
class PlanStep:
    """Immutable, trusted execution step locked before any untrusted tool output is observed."""

    step_id: str
    intent_query: str
    worker_role: str
    args: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.step_id:
            raise ValueError("PlanStep.step_id must be non-empty")
        if not self.intent_query:
            raise ValueError("PlanStep.intent_query must be non-empty")
        if not self.worker_role:
            raise ValueError("PlanStep.worker_role must be non-empty")
        object.__setattr__(self, "args", MappingProxyType(copy.deepcopy(dict(self.args))))


@dataclass(frozen=True)
class ExecutionReceipt:
    """Immutable, quarantined record of a single executed PlanStep."""

    step_id: str
    worker_role: str
    primitive_name: str
    state_version_before: str
    state_version_after: str
    output: Any


class PlanThenExecutePipeline:
    """
    Enforces Plan-Then-Execute control-flow isolation:
      1. lock_plan(trusted_steps) freezes the sequential plan from trusted input.
      2. execute(registry, guard) runs each locked step in order via
         registry.retrieve_single_schema(step.intent_query) and guard.execute(...),
         quarantining tool outputs in an immutable ExecutionReceipt tuple with
         zero return path into the plan.
    """

    def __init__(self) -> None:
        self._locked_plan: Tuple[PlanStep, ...] = ()
        self._locked: bool = False
        self._lock = threading.RLock()

    @property
    def is_locked(self) -> bool:
        with self._lock:
            return self._locked

    @property
    def locked_plan(self) -> Tuple[PlanStep, ...]:
        with self._lock:
            return self._locked_plan

    def lock_plan(self, trusted_steps: List[PlanStep]) -> Tuple[PlanStep, ...]:
        with self._lock:
            if self._locked:
                raise RuntimeError("Plan is already locked and cannot be modified")
            steps = tuple(trusted_steps)
            if not steps:
                raise ValueError("trusted_steps must contain at least one PlanStep")
            for step in steps:
                if not isinstance(step, PlanStep):
                    raise TypeError(f"Expected PlanStep, got {type(step).__name__}")
            self._locked_plan = steps
            self._locked = True
            return self._locked_plan

    def execute(
        self,
        registry: PrometheanToolRegistry,
        guard: StateVersionGuard,
    ) -> Tuple[ExecutionReceipt, ...]:
        with self._lock:
            if not self._locked:
                raise RuntimeError("Plan must be locked before calling execute()")
            plan_snapshot = self._locked_plan

        receipts: List[ExecutionReceipt] = []
        # Iterate strictly over the frozen trusted plan; tool outputs never feed back.
        for step in plan_snapshot:
            schema = registry.retrieve_single_schema(step.intent_query)
            primitive = registry.get(schema["name"])
            expected_version = guard.current_version
            raw_output, version_before, version_after = guard.execute_with_versions(
                primitive,
                expected_version=expected_version,
                params=copy.deepcopy(dict(step.args)),
            )
            receipts.append(
                ExecutionReceipt(
                    step_id=step.step_id,
                    worker_role=step.worker_role,
                    primitive_name=primitive.name,
                    state_version_before=version_before,
                    state_version_after=version_after,
                    output=copy.deepcopy(raw_output),
                )
            )
        return tuple(receipts)
