#!/usr/bin/env python3
"""
Sophia Labs — Verification, Z3 Invariant & Hash-Chained Receipt Pipeline.
Standalone, fail-closed verifier for user-submitted Python code and invariants.
"""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import z3

BLOCKED_CALLS = frozenset({
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "breakpoint",
    "input",
})
BLOCKED_MODULES = frozenset({
    "os",
    "subprocess",
    "socket",
    "ctypes",
    "shutil",
    "pathlib",
    "importlib",
    "sys",
    "builtins",
    "pty",
    "fcntl",
    "mmap",
    "signal",
    "pickle",
    "marshal",
    "runpy",
    "code",
    "types",
    "inspect",
    "urllib",
    "http",
    "multiprocessing",
    "threading",
})
BLOCKED_ATTRS = frozenset({
    "__import__",
    "__builtins__",
    "__subclasses__",
    "__globals__",
    "__code__",
    "__closure__",
    "__dict__",
    "__mro__",
    "__bases__",
    "__class__",
    "import_module",
})


class SophiaVerificationPipeline:
    """Executes static AST checks, isolated test runs, Z3 invariant proofs, and hash-chained receipts."""

    def __init__(self, receipts_path: Optional[Path] = None, timeout_s: float = 5.0, z3_timeout_ms: int = 2000):
        base_dir = Path(__file__).resolve().parent
        self.receipts_path = receipts_path or (base_dir / "receipts" / "verification_receipts.jsonl")
        self.receipts_path.parent.mkdir(parents=True, exist_ok=True)
        self.timeout_s = timeout_s
        self.z3_timeout_ms = z3_timeout_ms
        self._receipt_lock = threading.RLock()

    def check_ast_safety(self, code: str) -> Dict[str, Any]:
        """Parse Python AST and fail-closed on blocked imports/calls/dunder escapes."""
        if not isinstance(code, str):
            return {"passed": False, "findings": ["INVALID_INPUT: code must be a string"]}
        if "\x00" in code:
            return {"passed": False, "findings": ["INVALID_INPUT: null byte in code"]}
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError) as exc:
            msg = getattr(exc, "msg", str(exc))
            lineno = getattr(exc, "lineno", 0)
            return {"passed": False, "findings": [f"SYNTAX_ERROR: {msg} (line {lineno})"]}

        findings: List[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in BLOCKED_MODULES:
                        findings.append(f"BLOCKED_IMPORT: {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root_mod = node.module.split(".")[0]
                if root_mod in BLOCKED_MODULES:
                    findings.append(f"BLOCKED_IMPORT: {node.module}")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_CALLS:
                    findings.append(f"BLOCKED_CALL: {node.func.id}()")
                elif isinstance(node.func, ast.Attribute) and (
                    node.func.attr in BLOCKED_CALLS or node.func.attr in BLOCKED_ATTRS
                ):
                    findings.append(f"BLOCKED_CALL: .{node.func.attr}()")
            elif isinstance(node, ast.Attribute) and node.attr in BLOCKED_ATTRS:
                findings.append(f"BLOCKED_ATTR: .{node.attr}")
            elif isinstance(node, ast.Name) and node.id in ("__builtins__",):
                findings.append(f"BLOCKED_NAME: {node.id}")

        return {"passed": len(findings) == 0, "findings": findings}

    def run_isolated_tests(self, code: str, tests: str) -> Dict[str, Any]:
        """Run code + test assertions in an isolated temp directory with minimal environment."""
        if not tests.strip():
            return {"status": "SKIPPED", "passed": True, "returncode": 0, "stdout": "", "stderr": "", "elapsed_ms": 0.0}

        combined = f"{code}\n\n{tests}\n"
        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="sophia_sandbox_") as tmpdir:
            script = Path(tmpdir) / "submission.py"
            script.write_text(combined, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", str(script)],
                    cwd=tmpdir,
                    env={"PATH": ""},
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_s,
                )
                elapsed = round((time.perf_counter() - t0) * 1000, 2)
                return {
                    "status": "PASS" if proc.returncode == 0 else "FAIL",
                    "passed": proc.returncode == 0,
                    "returncode": proc.returncode,
                    "stdout": proc.stdout[:2000],
                    "stderr": proc.stderr[:2000],
                    "elapsed_ms": elapsed,
                }
            except subprocess.TimeoutExpired:
                elapsed = round((time.perf_counter() - t0) * 1000, 2)
                return {
                    "status": "TIMEOUT",
                    "passed": False,
                    "returncode": -1,
                    "stdout": "",
                    "stderr": f"Execution exceeded {self.timeout_s}s limit",
                    "elapsed_ms": elapsed,
                }

    def verify_z3_spec(self, spec: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Verify a linear integer Hoare obligation {pre} => {post} using Z3.
        Spec format: {"vars": ["x", ...], "pre": ["x >= 0"], "post": ["x + 1 > 0"]}
        Returns FORMALLY_VERIFIED (UNSAT), COUNTEREXAMPLE_FOUND (SAT), or NOT_CHECKABLE.
        """
        if not spec or not isinstance(spec, dict) or not spec.get("post"):
            return {"status": "NOT_CHECKABLE", "passed": None, "counterexample": None, "reason": "No formal postcondition supplied."}

        raw_vars = spec.get("vars", [])
        raw_pre = spec.get("pre", [])
        raw_post = spec.get("post", [])
        if (
            not isinstance(raw_vars, (list, tuple))
            or not isinstance(raw_pre, (list, tuple))
            or not isinstance(raw_post, (list, tuple))
        ):
            return {"status": "NOT_CHECKABLE", "passed": None, "counterexample": None, "reason": "Malformed Z3 spec: vars, pre, and post must be lists."}

        if not raw_vars or not all(isinstance(v, str) and v.isidentifier() for v in raw_vars):
            return {"status": "NOT_CHECKABLE", "passed": None, "counterexample": None, "reason": "No valid symbolic variables declared."}

        env: Dict[str, z3.ArithRef] = {name: z3.Int(name) for name in raw_vars}

        solver = z3.Solver()
        solver.set("timeout", self.z3_timeout_ms)

        try:
            pre_exprs = [self._parse_expr(expr, env) for expr in raw_pre]
            post_exprs = [self._parse_expr(expr, env) for expr in raw_post]
            for expr in pre_exprs + post_exprs:
                if not z3.is_bool(expr):
                    raise ValueError("Z3 pre/post expressions must evaluate to booleans.")
        except (ValueError, SyntaxError, TypeError, z3.Z3Exception) as exc:
            return {"status": "NOT_CHECKABLE", "passed": None, "counterexample": None, "reason": str(exc)}

        # Guard against vacuous preconditions: confirm pre is satisfiable first.
        if pre_exprs:
            pre_check = z3.Solver()
            pre_check.set("timeout", self.z3_timeout_ms)
            pre_check.add(*pre_exprs)
            if pre_check.check() != z3.sat:
                return {"status": "VACUOUS_PRECONDITION", "passed": False, "counterexample": None, "reason": "Precondition is unsatisfiable (false proves anything)."}
            solver.add(*pre_exprs)

        solver.add(z3.Not(z3.And(*post_exprs)))
        t0 = time.perf_counter()
        res = solver.check()
        elapsed = round((time.perf_counter() - t0) * 1000, 2)

        if res == z3.unsat:
            return {"status": "FORMALLY_VERIFIED", "passed": True, "counterexample": None, "elapsed_ms": elapsed}
        if res == z3.sat:
            model = solver.model()
            ce = {name: model[sym].as_long() for name, sym in env.items() if model[sym] is not None}
            return {"status": "COUNTEREXAMPLE_FOUND", "passed": False, "counterexample": ce, "elapsed_ms": elapsed}
        return {"status": "NOT_CHECKABLE", "passed": None, "counterexample": None, "reason": "Solver returned unknown/timeout.", "elapsed_ms": elapsed}

    def _parse_expr(self, expr_str: str, env: Dict[str, z3.ArithRef]) -> Any:
        if not isinstance(expr_str, str) or "\x00" in expr_str:
            raise ValueError("Expression must be a valid string without null bytes")
        tree = ast.parse(expr_str, mode="eval")
        return self._eval_ast(tree.body, env)

    def _eval_ast(self, node: ast.AST, env: Dict[str, z3.ArithRef]) -> Any:
        if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise ValueError(f"Undeclared variable: {node.id}")
            return env[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -self._eval_ast(node.operand, env)
        if isinstance(node, ast.BinOp):
            left = self._eval_ast(node.left, env)
            right = self._eval_ast(node.right, env)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
            left = self._eval_ast(node.left, env)
            right = self._eval_ast(node.comparators[0], env)
            op = node.ops[0]
            if isinstance(op, ast.Eq):
                return left == right
            if isinstance(op, ast.NotEq):
                return left != right
            if isinstance(op, ast.Lt):
                return left < right
            if isinstance(op, ast.LtE):
                return left <= right
            if isinstance(op, ast.Gt):
                return left > right
            if isinstance(op, ast.GtE):
                return left >= right
        if isinstance(node, ast.BoolOp):
            vals = [self._eval_ast(v, env) for v in node.values]
            if isinstance(node.op, ast.And):
                return z3.And(*vals)
            if isinstance(node.op, ast.Or):
                return z3.Or(*vals)
        raise ValueError(f"Unsupported expression construct: {ast.dump(node)}")

    def verify_submission(self, code: str, tests: str = "", z3_spec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run all stages fail-closed and append a hash-chained receipt."""
        ast_res = self.check_ast_safety(code)
        if not ast_res["passed"]:
            sandbox_res = {"status": "BLOCKED_BY_AST", "passed": False, "returncode": -1, "stdout": "", "stderr": "", "elapsed_ms": 0.0}
        else:
            sandbox_res = self.run_isolated_tests(code, tests)

        z3_res = self.verify_z3_spec(z3_spec)

        if not ast_res["passed"]:
            badge = "BLOCKED"
        elif not sandbox_res["passed"] or z3_res["passed"] is False:
            badge = "FAILED"
        elif z3_res["status"] == "FORMALLY_VERIFIED" and sandbox_res["passed"]:
            badge = "FORMALLY_VERIFIED"
        elif sandbox_res["status"] == "PASS":
            badge = "TESTS_PASSED_UNPROVEN"
        else:
            badge = "NOT_CHECKABLE"

        record = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "code_sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
            "badge": badge,
            "ast_safety": ast_res,
            "sandbox_tests": sandbox_res,
            "z3_verification": z3_res,
        }
        receipt = self._append_receipt(record)
        return receipt

    def _append_receipt(self, record: Dict[str, Any]) -> Dict[str, Any]:
        with self._receipt_lock:
            prev_hash = "GENESIS"
            if self.receipts_path.exists():
                lines = [ln for ln in self.receipts_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                if lines:
                    prev_hash = json.loads(lines[-1]).get("sha256", "GENESIS")
            entry = dict(record, prev_sha256=prev_hash)
            entry["sha256"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()
            with self.receipts_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            return entry
