"""Fail-closed Python AST Node Allowlist & Capability Guard (zero external deps)."""

from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import dataclass
from typing import Iterable, Tuple

DEFAULT_ALLOW_IMPORTS: Tuple[str, ...] = ("math", "json", "hashlib", "typing")
DEFAULT_MAX_BYTES: int = 65536
DEFAULT_MAX_AST_NODES: int = 1024

_BLOCKED_PATTERNS = (
    re.compile(r"(\brm\s+-rf|\bdel\s+/f|\bformat\s+[a-z]:)", re.IGNORECASE),
    re.compile(r"(\bos\.system\b|\bsubprocess\b|\beval\(|\bexec\(|\b__import__\b)", re.IGNORECASE),
    re.compile(r"(__globals__|__subclasses__|__builtins__|__dict__|__code__)", re.IGNORECASE),
)

_BLOCKED_NAMES = frozenset({
    "eval", "exec", "__import__", "compile", "open",
    "getattr", "setattr", "delattr", "globals", "locals",
    "vars", "dir", "breakpoint", "input", "__builtins__",
})

_BLOCKED_ATTRS = frozenset({
    "system", "popen", "Popen", "run", "call",
    "check_output", "import_module", "loads", "load",
    "fromhex", "format", "format_map",
})

_ALLOWED_AST_NODES = (
    ast.Module, ast.Expr, ast.Assign, ast.AnnAssign, ast.AugAssign,
    ast.Name, ast.Load, ast.Store, ast.Constant, ast.BinOp, ast.UnaryOp,
    ast.BoolOp, ast.Compare, ast.IfExp, ast.List, ast.Tuple, ast.Dict,
    ast.Set, ast.Subscript, ast.Slice, ast.Call, ast.Attribute,
    ast.keyword, ast.Return, ast.If, ast.For, ast.While, ast.Break,
    ast.Continue, ast.Pass, ast.FunctionDef, ast.arguments, ast.arg,
    ast.operator, ast.unaryop, ast.boolop, ast.cmpop,
    ast.Import, ast.ImportFrom, ast.alias,
)


class GateException(Exception):
    """Base exception for xoras-gate."""


class SecurityViolation(GateException):
    """Raised fail-closed when a code payload violates AST or capability policy."""


@dataclass(frozen=True)
class GateResult:
    ok: bool
    sha256: str
    ast_nodes: int
    reason: str = "PASSED"


def screen_payload(
    code: str,
    allow_imports: Iterable[str] = DEFAULT_ALLOW_IMPORTS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_ast_nodes: int = DEFAULT_MAX_AST_NODES,
) -> GateResult:
    """Validate Python source code against a strict AST allowlist.

    Raises SecurityViolation fail-closed on any policy violation, syntax error,
    oversized payload, or AST complexity breach.
    """
    if not isinstance(code, str):
        raise SecurityViolation("Payload must be a string.")
    encoded = code.encode("utf-8")
    if len(encoded) > max_bytes:
        raise SecurityViolation(f"Payload exceeds {max_bytes}-byte inspection limit.")

    for pat in _BLOCKED_PATTERNS:
        if pat.search(code):
            raise SecurityViolation("Blocked toxic signature detected in payload.")

    allowed_mods = frozenset(allow_imports)
    try:
        tree = ast.parse(code)
    except (SyntaxError, RecursionError, MemoryError) as exc:
        raise SecurityViolation(f"Unparseable or excessive-depth payload ({type(exc).__name__}).") from exc

    node_count = 0
    for node in ast.walk(tree):
        node_count += 1
        if node_count > max_ast_nodes:
            raise SecurityViolation(f"Payload exceeds {max_ast_nodes}-node AST complexity limit.")
        if not isinstance(node, _ALLOWED_AST_NODES):
            raise SecurityViolation(f"Disallowed AST node '{type(node).__name__}'.")
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in allowed_mods:
                    raise SecurityViolation(f"Unallowlisted import '{alias.name}'.")
        elif isinstance(node, ast.ImportFrom):
            top = node.module.split(".")[0] if node.module else ""
            if top not in allowed_mods:
                raise SecurityViolation(f"Unallowlisted import-from '{node.module}'.")
        elif isinstance(node, ast.Name):
            if node.id in _BLOCKED_NAMES or (node.id.startswith("__") and node.id.endswith("__")):
                raise SecurityViolation(f"Dangerous identifier '{node.id}'.")
        elif isinstance(node, ast.Attribute):
            if (node.attr.startswith("__") and node.attr.endswith("__")) or node.attr in _BLOCKED_ATTRS:
                raise SecurityViolation(f"Dangerous attribute '{node.attr}'.")

    return GateResult(ok=True, sha256=hashlib.sha256(encoded).hexdigest(), ast_nodes=node_count)
