#!/usr/bin/env python3
"""
Sophia Labs (XORAS Systems) — CS2023+ Delta Curriculum Modules.
Covers the 20 shifted core hours:
  - Block A (+10h): AI Verification & Invariant Auditing
  - Block B (+10h): Systems & Memory-Safety Hygiene
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class CurriculumModule:
    id: str
    block: str
    chair_id: str
    title: str
    objective: str
    starter_code: str
    tests: str
    z3_spec: Optional[Dict[str, Any]]
    socratic_hint: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


MODULES: List[CurriculumModule] = [
    CurriculumModule(
        id="ver-01-hoare-clamp",
        block="AI Verification & Invariant Auditing (+10h)",
        chair_id="01_formal_verification",
        title="1. Preconditions, Postconditions & Non-Negative Bounds",
        objective="Ensure clamp_nonneg(x) always returns a value >= 0, and prove the postcondition in Z3.",
        starter_code="def clamp_nonneg(x):\n    # Bug: returns negative values unchanged\n    return x\n",
        tests="assert clamp_nonneg(5) == 5\nassert clamp_nonneg(0) == 0\nassert clamp_nonneg(-3) == 0\n",
        z3_spec={"vars": ["x", "y"], "pre": ["x >= 0", "y == x"], "post": ["y >= 0"]},
        socratic_hint="What happens to your postcondition y >= 0 when x is negative? How do you split the input domain?",
    ),
    CurriculumModule(
        id="ver-02-vacuous-guard",
        block="AI Verification & Invariant Auditing (+10h)",
        chair_id="01_formal_verification",
        title="2. Catching Vacuous Preconditions (False Proves Anything)",
        objective="Fix a contradictory precondition so the solver proves a real invariant instead of a vacuous truth.",
        starter_code="def bounded_step(x):\n    return x + 1\n",
        tests="assert bounded_step(0) == 1\nassert bounded_step(9) == 10\n",
        z3_spec={"vars": ["x", "y"], "pre": ["x >= 0", "x < 10", "y == x + 1"], "post": ["y >= 1", "y <= 10"]},
        socratic_hint="In axiomatic semantics, if P is impossible (e.g. x > 10 and x < 5), any postcondition Q passes. Check whether P is satisfiable first.",
    ),
    CurriculumModule(
        id="ver-03-toctou-cache",
        block="AI Verification & Invariant Auditing (+10h)",
        chair_id="03_distributed_consensus",
        title="3. Single-Flight & Bounded Cache Invariant",
        objective="Eliminate the check-then-act race and unbounded growth in a naive memoization cache.",
        starter_code=(
            "cache = {}\n"
            "def get_or_load(k, loader):\n"
            "    if k not in cache:\n"
            "        cache[k] = loader(k)\n"
            "    return cache[k]\n"
        ),
        tests=(
            "calls = 0\n"
            "def ld(k):\n"
            "    global calls\n"
            "    calls += 1\n"
            "    return k * 2\n"
            "assert get_or_load(3, ld) == 6\n"
            "assert get_or_load(3, ld) == 6\n"
            "assert calls == 1\n"
        ),
        z3_spec={"vars": ["calls", "cap", "size"], "pre": ["calls >= 0", "calls <= 1", "cap == 128", "size >= 0", "size <= cap"], "post": ["calls <= 1", "size <= cap"]},
        socratic_hint="Between checking `k not in cache` and assigning `cache[k]`, another thread can enter. What primitive makes check+load atomic per key, and what bounds `len(cache)`?",
    ),
    CurriculumModule(
        id="sys-01-bounds-slice",
        block="Systems & Memory-Safety Hygiene (+10h)",
        chair_id="02_systems_and_security",
        title="4. Spatial Bounds & Off-by-One Prevention",
        objective="Write a safe indexed reader that never raises IndexError or wraps negatively.",
        starter_code="def safe_get(buf, idx):\n    # Bug: negative idx wraps in Python; idx >= len(buf) crashes\n    return buf[idx]\n",
        tests=(
            "assert safe_get([10, 20, 30], 1) == 20\n"
            "assert safe_get([10, 20, 30], -1) is None\n"
            "assert safe_get([10, 20, 30], 3) is None\n"
        ),
        z3_spec={"vars": ["idx", "n"], "pre": ["n == 3", "idx >= 0", "idx < n"], "post": ["idx >= 0", "idx <= 2"]},
        socratic_hint="Python allows negative indexing silently. What explicit guard enforces 0 <= idx < len(buf)?",
    ),
    CurriculumModule(
        id="sys-02-input-validation",
        block="Systems & Memory-Safety Hygiene (+10h)",
        chair_id="05_software_engineering_governance",
        title="5. Unbypassable Input & Path Validation",
        objective="Reject path traversal (`..` or absolute paths) before touching any file path.",
        starter_code="def safe_relpath(p):\n    # Bug: accepts '../secret' or '/etc/passwd'\n    return p\n",
        tests=(
            "assert safe_relpath('notes/a.txt') == 'notes/a.txt'\n"
            "try:\n"
            "    safe_relpath('../secret')\n"
            "    assert False, 'must reject ..'\n"
            "except ValueError:\n"
            "    pass\n"
            "try:\n"
            "    safe_relpath('/etc/passwd')\n"
            "    assert False, 'must reject absolute'\n"
            "except ValueError:\n"
            "    pass\n"
        ),
        z3_spec=None,
        socratic_hint="Why must you reject both leading `/` and `..` path segments before joining paths?",
    ),
    CurriculumModule(
        id="sys-03-grounded-claims",
        block="Systems & Memory-Safety Hygiene (+10h)",
        chair_id="04_ai_epistemology",
        title="6. Fail-Closed Epistemic Reporting",
        objective="Return `NOT_CHECKABLE` when no proof or test exists—never report a false pass.",
        starter_code="def report_status(tests_passed, z3_status):\n    # Bug: always returns VERIFIED\n    return 'VERIFIED'\n",
        tests=(
            "assert report_status(True, 'FORMALLY_VERIFIED') == 'FORMALLY_VERIFIED'\n"
            "assert report_status(True, 'NOT_CHECKABLE') == 'TESTS_PASSED_UNPROVEN'\n"
            "assert report_status(False, 'FORMALLY_VERIFIED') == 'FAILED'\n"
        ),
        z3_spec=None,
        socratic_hint="If tests passed but Z3 returned NOT_CHECKABLE, why is claiming FORMALLY_VERIFIED an epistemic violation?",
    ),
]


def list_modules() -> List[Dict[str, Any]]:
    return [m.to_dict() for m in MODULES]


def get_module(module_id: str) -> CurriculumModule:
    for m in MODULES:
        if m.id == module_id:
            return m
    raise KeyError(f"Unknown curriculum module: {module_id}")
