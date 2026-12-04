"""Tests for the Sophia-Labs verification tools and CS2030 curriculum.

No model is called: these check the tools the agents rely on, and that the
agent tree loads with those tools wired in.
"""

import re

import pytest

from sophia_labs import curriculum
from sophia_labs.curriculum import MODULES, check_exercise, get_exercise, roadmap
from sophia_labs.tools import prove_smt2, run_python_sandboxed

HEX64 = re.compile(r"^[0-9a-f]{64}$")

# One correct answer per auto-graded module.
SOLUTIONS = {
    "python_foundations": "def clamp(x, lo, hi):\n    return max(lo, min(x, hi))\n",
    "discrete_logic": "(or (not a) (not b))",
    "denotational_semantics": (
        "def meaning(e):\n"
        "    if isinstance(e, int):\n        return lambda env: e\n"
        "    if isinstance(e, str):\n        return lambda env: env[e]\n"
        "    op, a, b = e\n"
        "    fa, fb = meaning(a), meaning(b)\n"
        "    return (lambda env: fa(env) + fb(env)) if op == '+' else (lambda env: fa(env) * fb(env))\n"
    ),
    "axiomatic_semantics": "(>= x 0)",
    "llm_agents": (
        "def word_stats(text: str) -> dict:\n"
        "    '''Counts words and finds the longest one.'''\n"
        "    words = text.split()\n"
        "    longest = ''\n"
        "    for w in words:\n"
        "        if len(w) > len(longest):\n            longest = w\n"
        "    return {'words': len(words), 'longest': longest}\n"
    ),
    "verified_agent_tools": (
        "import re\n"
        "def report(result: dict) -> str:\n"
        "    h = result.get('source_sha256', '')\n"
        "    if 'verdict' in result and isinstance(h, str) and re.fullmatch('[0-9a-f]{64}', h):\n"
        "        return f\"{result['verdict']} ({h[:12]})\"\n"
        "    return 'UNVERIFIED: not reported'\n"
    ),
    "sandboxing_security": (
        "import os\n"
        "def is_inside(base: str, path: str) -> bool:\n"
        "    base = os.path.realpath(base)\n"
        "    full = os.path.realpath(os.path.join(base, path))\n"
        "    return os.path.commonpath([base, full]) == base\n"
    ),
}

# One cumulative machine that passes all 12 operational-semantics exercises.
OPSEM = (
    "class Stuck(Exception):\n    pass\n"
    "def is_value(e):\n    return isinstance(e, (int, bool))\n"
    "def step_add(e):\n    _, a, b = e\n    return a + b\n"
    "def step(e, env=None):\n"
    "    env = env or {}\n"
    "    if is_value(e):\n        raise ValueError('already a value')\n"
    "    if isinstance(e, str):\n"
    "        if e not in env:\n            raise Stuck(e)\n"
    "        return env[e]\n"
    "    if e[0] == 'if':\n"
    "        _, c, t, f = e\n"
    "        if not is_value(c):\n            return ('if', step(c, env), t, f)\n"
    "        if not isinstance(c, bool):\n            raise Stuck(e)\n"
    "        return t if c else f\n"
    "    op, a, b = e\n"
    "    if not is_value(a):\n        return (op, step(a, env), b)\n"
    "    if not is_value(b):\n        return (op, a, step(b, env))\n"
    "    return {'+': a + b, '-': a - b, '*': a * b, '<': a < b}[op]\n"
    "def run(e, env=None):\n"
    "    while not is_value(e):\n"
    "        try:\n            e = step(e, env)\n"
    "        except Stuck:\n            return ('stuck', e)\n"
    "    return e\n"
    "def trace(e, env=None):\n"
    "    out = [e]\n"
    "    while not is_value(e):\n        e = step(e, env)\n        out.append(e)\n"
    "    return out\n"
    "def cost(e, env=None):\n    return len(trace(e, env)) - 1\n"
    "def exec_step(s, st):\n"
    "    kind = s[0]\n"
    "    if kind == 'assign':\n"
    "        _, x, e = s\n"
    "        if not is_value(e):\n            return (('assign', x, step(e, st)), st)\n"
    "        return (('skip',), {**st, x: e})\n"
    "    if kind == 'seq':\n"
    "        _, s1, s2 = s\n"
    "        if s1 == ('skip',):\n            return (s2, st)\n"
    "        s1b, st2 = exec_step(s1, st)\n"
    "        return (('seq', s1b, s2), st2)\n"
    "    if kind == 'if':\n"
    "        _, c, s1, s2 = s\n"
    "        if not is_value(c):\n            return (('if', step(c, st), s1, s2), st)\n"
    "        return (s1 if c else s2, st)\n"
    "    if kind == 'while':\n"
    "        _, c, body = s\n"
    "        return (('if', c, ('seq', body, s), ('skip',)), st)\n"
    "    raise ValueError(s)\n"
    "def exec_run(s, st, fuel=100000):\n"
    "    while s != ('skip',):\n"
    "        if fuel <= 0:\n            raise RuntimeError('out of fuel')\n"
    "        s, st = exec_step(s, st)\n        fuel -= 1\n"
    "    return st\n"
)

WRONG = {
    "python_foundations": "def clamp(x, lo, hi):\n    return x\n",
    "discrete_logic": "(and (not a) (not b))",
    "axiomatic_semantics": "(> x 0)",
    "verified_agent_tools": "def report(result):\n    return str(result.get('verdict'))\n",
    "sandboxing_security": "def is_inside(base, path):\n    return '..' not in path\n",
}


# --- run_python_sandboxed -------------------------------------------------

def test_runner_passes_and_hashes_exact_source():
    out = run_python_sandboxed("x = 2", "assert x == 2")
    assert out["verdict"] == "pass" and out["exit_code"] == 0
    assert HEX64.match(out["source_sha256"])
    assert out["limits"]["wall_seconds"] == 10 and out["limits"]["note"]


def test_runner_reports_failed_assert():
    out = run_python_sandboxed("x = 2", "assert x == 3")
    assert out["verdict"] == "fail"
    assert "AssertionError" in out["stderr"]


def test_runner_stops_infinite_loop():
    out = run_python_sandboxed("while True:\n    pass\n")
    assert out["verdict"] == "timeout"


def test_runner_caps_memory():
    out = run_python_sandboxed("x = bytearray(1024 * 1024 * 1024)")
    assert out["verdict"] == "fail"
    assert "MemoryError" in out["stderr"]


def test_runner_rejects_oversized_source():
    out = run_python_sandboxed("x = 1\n" * 30_000)
    assert out["verdict"] == "error" and out["exit_code"] is None


def test_runner_truncates_long_output():
    out = run_python_sandboxed("print('a' * 10000)")
    assert out["verdict"] == "pass"
    assert "chars truncated" in out["stdout"]


# --- prove_smt2 -----------------------------------------------------------

def test_prover_proves_true_claim():
    out = prove_smt2("(declare-const x Int) (assert (not (> (+ x 1) x)))")
    assert out["result"] == "unsat"


def test_prover_returns_counterexample():
    out = prove_smt2("(declare-const x Int) (assert (not (> (* x x) 0)))")
    assert out["result"] == "sat"
    assert out["model"] == {"x": "0"}


def test_prover_reports_parse_errors():
    out = prove_smt2("(assert (> y 0))")
    assert out["result"] == "error"


# --- curriculum -----------------------------------------------------------

@pytest.mark.parametrize("module_id", sorted(SOLUTIONS))
def test_every_exercise_accepts_a_correct_answer(module_id):
    out = check_exercise(module_id, SOLUTIONS[module_id])
    assert out["passed"] is True, out["evidence"]
    assert HEX64.match(out["source_sha256"])


@pytest.mark.parametrize("module_id", sorted(WRONG))
def test_wrong_answers_fail(module_id):
    assert check_exercise(module_id, WRONG[module_id])["passed"] is False


def test_logic_exercise_cannot_be_faked_with_false():
    # Asserting `false` would make a naive "is it unsat?" check pass.
    assert check_exercise("discrete_logic", "false")["passed"] is False


def test_every_auto_graded_module_has_a_tested_solution():
    graded = {m for m, spec in MODULES.items() if spec["exercises"]}
    assert graded == set(SOLUTIONS) | {"operational_semantics"}
    for spec in MODULES.values():
        for ex in spec["exercises"]:
            assert ex["kind"] in {"python", "logic"} and ex["prompt"] and ex["title"]


# --- operational semantics: 12 exercises ----------------------------------

def test_operational_semantics_has_twelve_exercises():
    assert len(MODULES["operational_semantics"]["exercises"]) == 12
    assert get_exercise("operational_semantics", 11)["count"] == 12


@pytest.mark.parametrize("index", range(12))
def test_cumulative_machine_passes_every_opsem_exercise(index):
    out = check_exercise("operational_semantics", OPSEM, index)
    assert out["passed"] is True, out["evidence"]


def test_rightmost_reduction_is_rejected():
    rightmost = OPSEM.replace(
        "    if not is_value(a):\n        return (op, step(a, env), b)\n"
        "    if not is_value(b):\n        return (op, a, step(b, env))\n",
        "    if not is_value(b):\n        return (op, a, step(b, env))\n"
        "    if not is_value(a):\n        return (op, step(a, env), b)\n")
    assert rightmost != OPSEM
    assert check_exercise("operational_semantics", rightmost, 2)["passed"] is False


def test_loop_without_fuel_is_rejected():
    no_fuel = OPSEM.replace("        if fuel <= 0:\n            raise RuntimeError('out of fuel')\n", "")
    assert no_fuel != OPSEM
    assert check_exercise("operational_semantics", no_fuel, 11)["passed"] is False


def test_exercise_index_out_of_range():
    assert "error" in get_exercise("operational_semantics", 12)
    assert "error" in check_exercise("operational_semantics", "", -1)


def test_capstone_is_human_reviewed():
    out = check_exercise("capstone", "anything")
    assert out["passed"] is None


def test_unknown_module():
    assert "error" in check_exercise("nope", "")
    assert "error" in get_exercise("nope")
    assert "error" in roadmap("nope")


def test_get_exercise_hides_answers():
    ex = get_exercise("axiomatic_semantics")
    assert ex["kind"] == "logic" and "reference" not in ex and "tests" not in ex
    assert get_exercise("capstone")["kind"] == "review"


def test_roadmap_orders_prerequisites_first():
    out = roadmap()
    order = out["order"]
    assert order[-1] == "capstone" and len(order) == len(MODULES)
    for mid in order:
        for req in MODULES[mid]["requires"]:
            assert order.index(req) < order.index(mid)
    assert set(out["next"]) == {"python_foundations", "discrete_logic"}


def test_roadmap_skips_completed_modules():
    out = roadmap("axiomatic_semantics", completed=["python_foundations", "discrete_logic"])
    assert out["order"] == ["operational_semantics", "denotational_semantics", "axiomatic_semantics"]
    assert out["next"] == ["operational_semantics"]


def test_roadmap_detects_cycles(monkeypatch):
    broken = {"a": {"title": "A", "requires": ["b"], "exercises": []},
              "b": {"title": "B", "requires": ["a"], "exercises": []}}
    monkeypatch.setattr(curriculum, "MODULES", broken)
    with pytest.raises(ValueError, match="cycle"):
        roadmap("a")


# --- agent wiring ---------------------------------------------------------

def test_agent_tree_loads_with_verification_tools():
    import sys
    from pathlib import Path

    pytest.importorskip("google.adk")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cloud_adk"))
    from sophia_labs_cloud import agent

    def tool_names(a):
        return {getattr(t, "__name__", getattr(t, "name", None)) for t in a.tools}

    assert agent.root_agent.name == "Sophia_Labs"
    assert len(agent.root_agent.sub_agents) == 6
    assert {"check_exercise", "run_python_sandboxed", "prove_smt2"} <= tool_names(agent.assessment_competency_tracking)
    assert {"roadmap", "get_exercise"} <= tool_names(agent.curriculum_architect)
