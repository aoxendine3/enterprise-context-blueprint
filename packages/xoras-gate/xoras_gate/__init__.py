"""Public API for xoras-gate (fail-closed AST allowlist & isolated runner)."""

from xoras_gate.ast_guard import (
    DEFAULT_ALLOW_IMPORTS,
    DEFAULT_MAX_AST_NODES,
    DEFAULT_MAX_BYTES,
    GateException,
    GateResult,
    SecurityViolation,
    screen_payload,
)
from xoras_gate.seccomp_runner import run_in_isolated_container

GateSecurityError = SecurityViolation

__all__ = [
    "DEFAULT_ALLOW_IMPORTS",
    "DEFAULT_MAX_AST_NODES",
    "DEFAULT_MAX_BYTES",
    "GateException",
    "GateResult",
    "GateSecurityError",
    "SecurityViolation",
    "screen_payload",
    "run_in_isolated_container",
]
__version__ = "1.0.0"
