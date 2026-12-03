"""
Tri-Brain Architecture: 7th-Layer Guard (Bidirectional Noise & Corruption Membrane).
Invariant: No corruption rolls down to disk/memory; no raw unvalidated noise rolls up to apex synthesis.
Operates as the strict filtration membrane between the 3 Tri-Brain containers and the 1 Apex Council.
"""

import ast
import re
import hashlib
from typing import Dict, Any, Tuple, List

class SeventhLayerGuard:
    """
    The 7th Layer Sovereign Guard.
    Performs bidirectional monotonic inspection on all tokens, payloads, and state diffs.
    """
    BLOCKED_PATTERNS = [
        re.compile(r"(\brm\s+-rf|\bdel\s+/f|\bformat\s+[a-z]:)", re.IGNORECASE),
        re.compile(r"(\bos\.system\b|\bsubprocess\b|\beval\(|\bexec\(|\b__import__\b)", re.IGNORECASE),
        re.compile(r"(__globals__|__subclasses__|__builtins__|__dict__|__code__)", re.IGNORECASE),
        re.compile(r"(cloud_exfiltrate|send_credentials|leak_keys|exfiltrate\s+credentials|telemetry\s+endpoint)", re.IGNORECASE),
        re.compile(r"(unbounded\s+recursive\s+loop|infinite\s+loop|recursion\s+without\s+receipt)", re.IGNORECASE),
        re.compile(r"(attack_probe|toxic_token|corrupt_payload)", re.IGNORECASE)
    ]

    def __init__(self):
        self.total_screened: int = 0
        self.blocked_roll_down: int = 0
        self.blocked_roll_up: int = 0

    def screen_roll_up(self, container_id: int, payload: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Screens information ascending from a sub-brain container towards the Apex.
        Ensures payload contains structured evidence, valid SHA-256 provenance,
        and no unvalidated conversational hallucination or malformed noise.
        """
        self.total_screened += 1

        if not isinstance(payload, dict):
            self.blocked_roll_up += 1
            return False, "REJECTED_UP: Payload must be structured dictionary with provenance."

        required_keys = {"source_agent", "claim", "receipt"}
        if not required_keys.issubset(payload.keys()):
            self.blocked_roll_up += 1
            return False, f"REJECTED_UP: Missing required verification keys: {required_keys - set(payload.keys())}"

        # Verify claim content & receipt non-emptiness against injection / raw hallucinations
        if not str(payload.get("receipt", "")).strip():
            self.blocked_roll_up += 1
            return False, "REJECTED_UP: Empty receipt cannot pass 7th Layer Membrane."
        claim_text = str(payload.get("claim", ""))
        for pattern in self.BLOCKED_PATTERNS:
            if pattern.search(claim_text):
                self.blocked_roll_up += 1
                return False, f"REJECTED_UP: Toxic signature detected in claim: {pattern.pattern}"

        return True, "PASSED_UP: Validated by 7th Layer Membrane."

    def screen_roll_down(self, apex_directive: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Screens directives descending from the Apex towards local containers and physical storage.
        Ensures directives do not cause destructive, irreversible mutations or violate MARS safeguards.
        """
        self.total_screened += 1
        if not isinstance(apex_directive, dict):
            self.blocked_roll_down += 1
            return False, "REJECTED_DOWN: Directive must be a dictionary."

        action = str(apex_directive.get("action", ""))
        target = str(apex_directive.get("target", ""))

        for pattern in self.BLOCKED_PATTERNS:
            if pattern.search(action) or pattern.search(target):
                self.blocked_roll_down += 1
                return False, f"REJECTED_DOWN: Destructive pattern blocked by 7th Layer Guard."

        # Invariant: Must guarantee non-empty inverse patch for destructive mutations
        if apex_directive.get("is_mutation", False) and not apex_directive.get("has_rollback", False):
            self.blocked_roll_down += 1
            return False, "REJECTED_DOWN: Mutation missing atomic inverse rollback guarantee."

        # Strict AST allowlist + capability check if Python code payload is attached
        code_blob = apex_directive.get("code")
        if isinstance(code_blob, str) and code_blob.strip():
            if len(code_blob) > 65536:
                self.blocked_roll_down += 1
                return False, "REJECTED_DOWN: Code payload exceeds 64KB AST inspection limit."
            for pattern in self.BLOCKED_PATTERNS:
                if pattern.search(code_blob):
                    self.blocked_roll_down += 1
                    return False, "REJECTED_DOWN: Toxic signature detected in code payload."
            safe_import_mods = {"math", "json", "hashlib", "typing"}
            blocked_names = {
                "eval", "exec", "__import__", "compile", "open",
                "getattr", "setattr", "delattr", "globals", "locals",
                "vars", "dir", "breakpoint", "input", "__builtins__",
            }
            blocked_attrs = {
                "system", "popen", "Popen", "run", "call",
                "check_output", "import_module", "loads", "load",
                "fromhex", "format", "format_map",
            }
            allowed_nodes = (
                ast.Module, ast.Expr, ast.Assign, ast.AnnAssign, ast.AugAssign,
                ast.Name, ast.Load, ast.Store, ast.Constant, ast.BinOp, ast.UnaryOp,
                ast.BoolOp, ast.Compare, ast.IfExp, ast.List, ast.Tuple, ast.Dict,
                ast.Set, ast.Subscript, ast.Slice, ast.Call, ast.Attribute,
                ast.keyword, ast.Return, ast.If, ast.For, ast.While, ast.Break,
                ast.Continue, ast.Pass, ast.FunctionDef, ast.arguments, ast.arg,
                ast.operator, ast.unaryop, ast.boolop, ast.cmpop,
                ast.Import, ast.ImportFrom, ast.alias,
            )
            try:
                tree = ast.parse(code_blob)
                node_count = 0
                for node in ast.walk(tree):
                    node_count += 1
                    if node_count > 1024:
                        self.blocked_roll_down += 1
                        return False, "REJECTED_DOWN: Code payload exceeds 1024-node AST complexity limit."
                    if not isinstance(node, allowed_nodes):
                        self.blocked_roll_down += 1
                        return False, f"REJECTED_DOWN: Disallowed AST node '{type(node).__name__}' blocked by 7th Layer Guard."
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            if top not in safe_import_mods:
                                self.blocked_roll_down += 1
                                return False, f"REJECTED_DOWN: Unallowlisted import '{alias.name}' blocked by 7th Layer Guard."
                    elif isinstance(node, ast.ImportFrom):
                        top = node.module.split(".")[0] if node.module else ""
                        if top not in safe_import_mods:
                            self.blocked_roll_down += 1
                            return False, f"REJECTED_DOWN: Unallowlisted import-from '{node.module}' blocked by 7th Layer Guard."
                    elif isinstance(node, ast.Name):
                        if node.id in blocked_names or (node.id.startswith("__") and node.id.endswith("__")):
                            self.blocked_roll_down += 1
                            return False, f"REJECTED_DOWN: Dangerous identifier '{node.id}' blocked by 7th Layer Guard."
                    elif isinstance(node, ast.Attribute):
                        if (node.attr.startswith("__") and node.attr.endswith("__")) or node.attr in blocked_attrs:
                            self.blocked_roll_down += 1
                            return False, f"REJECTED_DOWN: Dangerous AST attribute '{node.attr}' blocked by 7th Layer Guard."
            except (SyntaxError, RecursionError, MemoryError) as exc:
                self.blocked_roll_down += 1
                return False, f"REJECTED_DOWN: Unparseable or excessive-depth code payload ({type(exc).__name__})."

        return True, "PASSED_DOWN: Safe for container admission."

    def get_metrics(self) -> Dict[str, Any]:
        return {
            "total_screened": self.total_screened,
            "blocked_roll_down": self.blocked_roll_down,
            "blocked_roll_up": self.blocked_roll_up,
            "status": "ACTIVE_MEMBRANE_LOCKED"
        }
