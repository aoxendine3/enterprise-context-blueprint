"""Verification tools for the Sophia-Labs agents.

These give the agents a way to check work instead of describing checks they
never ran. Every result carries the SHA-256 of exactly what was checked, so a
reported verdict can be traced to its input.

Scope, stated plainly:
- ``run_python_sandboxed`` is a resource-limited subprocess (CPU time, memory,
  file size, process count, wall clock, isolated interpreter, empty temp dir).
  It is NOT a security sandbox: it does not block network or filesystem reads.
  Run untrusted learner code only inside a container or VM that does.
- ``prove_smt2`` asks the Z3 solver to decide an SMT-LIB 2 problem. For
  axiomatic semantics, assert the NEGATION of the claim: ``unsat`` means the
  claim holds for every input, ``sat`` returns a counterexample.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

POSIX = os.name == "posix"

CPU_SECONDS = 5
WALL_SECONDS = 10
MEMORY_BYTES = 256 * 1024 * 1024
MAX_FILE_BYTES = 1024 * 1024
MAX_OUTPUT_CHARS = 4000
MAX_SOURCE_CHARS = 100_000


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n... [{len(text) - MAX_OUTPUT_CHARS} chars truncated]"


def _limit_resources() -> None:  # pragma: no cover - runs in the child process
    import resource

    # Each limit is applied where the OS supports it. macOS ignores RLIMIT_AS,
    # so memory is also capped with RLIMIT_DATA where available.
    for name, value in (("RLIMIT_CPU", CPU_SECONDS), ("RLIMIT_AS", MEMORY_BYTES),
                        ("RLIMIT_DATA", MEMORY_BYTES), ("RLIMIT_FSIZE", MAX_FILE_BYTES),
                        ("RLIMIT_NPROC", 64)):
        limit = getattr(resource, name, None)
        if limit is None:
            continue
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError):
            pass


def active_limits() -> dict:
    """Which limits this platform actually applies, stated plainly."""
    if POSIX:
        return {"cpu_seconds": CPU_SECONDS, "wall_seconds": WALL_SECONDS,
                "memory_mb": MEMORY_BYTES // (1024 * 1024),
                "note": "CPU, memory, file-size and process limits plus a wall clock"
                        + (" (macOS may not enforce the memory cap)" if sys.platform == "darwin" else "")}
    return {"cpu_seconds": None, "wall_seconds": WALL_SECONDS, "memory_mb": None,
            "note": "Windows: wall-clock limit only. Use the Docker container for full limits."}


def _child_env() -> dict:
    env = {"PATH": "/usr/bin:/bin" if POSIX else os.environ.get("PATH", "")}
    if not POSIX:  # Python on Windows needs these to start
        for key in ("SYSTEMROOT", "SystemRoot", "TEMP", "TMP"):
            if key in os.environ:
                env[key] = os.environ[key]
    return env


def run_python_sandboxed(code: str, tests: str = "") -> dict:
    """Runs a learner's Python code, then optional assert-based tests, under strict limits.

    Use this to evaluate a code submission. Report only what it returns; never
    describe test results that this tool did not produce.

    Args:
        code: The learner's Python source.
        tests: Optional Python run after ``code`` in the same namespace, for
            example ``assert add(2, 3) == 5``. A failed assert fails the run.

    Returns:
        A dict with ``verdict`` (pass, fail, timeout, error), ``exit_code``,
        ``stdout``, ``stderr``, ``limits`` and ``source_sha256``.
    """
    source = code if not tests else f"{code}\n\n# --- tests ---\n{tests}\n"
    receipt = {"source_sha256": _sha256(source), "limits": active_limits()}
    if len(source) > MAX_SOURCE_CHARS:
        return {**receipt, "verdict": "error", "exit_code": None, "stdout": "",
                "stderr": f"Source is {len(source)} chars; the limit is {MAX_SOURCE_CHARS}."}

    with tempfile.TemporaryDirectory(prefix="sophia_run_") as work:
        script = Path(work) / "submission.py"
        script.write_text(source, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", str(script)],
                cwd=work, capture_output=True, text=True, timeout=WALL_SECONDS,
                preexec_fn=_limit_resources if POSIX else None, env=_child_env(),
            )
        except subprocess.TimeoutExpired as exc:
            partial = exc.stdout if isinstance(exc.stdout, str) else ""
            return {**receipt, "verdict": "timeout", "exit_code": None,
                    "stdout": _clip(partial),
                    "stderr": f"Stopped after {WALL_SECONDS}s wall clock."}

    if proc.returncode == 0:
        verdict = "pass"
    elif proc.returncode < 0:
        verdict = "timeout"  # killed by a signal: SIGXCPU or SIGKILL at the CPU limit
    else:
        verdict = "fail"
    return {**receipt, "verdict": verdict, "exit_code": proc.returncode,
            "stdout": _clip(proc.stdout), "stderr": _clip(proc.stderr)}


def prove_smt2(smtlib: str, timeout_ms: int = 5000) -> dict:
    """Decides an SMT-LIB 2 problem with the Z3 solver.

    Use this for axiomatic semantics: to prove a claim (for example a Hoare
    triple's verification condition), assert its negation. ``unsat`` means the
    claim is proven for all inputs; ``sat`` comes with a counterexample model.

    Args:
        smtlib: SMT-LIB 2 declarations and assertions, without ``(check-sat)``.
        timeout_ms: Solver time limit in milliseconds (capped at 30000).

    Returns:
        A dict with ``result`` (unsat, sat, unknown, error), ``meaning``,
        ``model`` (for sat) and ``source_sha256``.
    """
    import z3

    receipt = {"source_sha256": _sha256(smtlib)}
    try:
        assertions = z3.parse_smt2_string(smtlib)
    except z3.Z3Exception as exc:
        return {**receipt, "result": "error", "meaning": f"Could not parse SMT-LIB: {exc}", "model": None}

    solver = z3.Solver()
    solver.set("timeout", max(1, min(int(timeout_ms), 30000)))
    solver.add(assertions)
    outcome = solver.check()
    if outcome == z3.unsat:
        return {**receipt, "result": "unsat", "model": None,
                "meaning": "No assignment satisfies the assertions: if they negate a claim, the claim is proven."}
    if outcome == z3.sat:
        model = solver.model()
        return {**receipt, "result": "sat", "meaning": "Counterexample found.",
                "model": {str(d.name()): str(model[d]) for d in model.decls()}}
    return {**receipt, "result": "unknown", "model": None,
            "meaning": f"Z3 could not decide: {solver.reason_unknown()}. Nothing is proven."}
