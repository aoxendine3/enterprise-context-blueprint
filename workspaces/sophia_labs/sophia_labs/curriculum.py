"""CS2030: a learning path for building AI systems you can verify.

Taken from the "CS2030 AI Architecture" brief: AI makes syntax cheap, so the
path moves from writing code to defining what code means (the semantic triad:
operational, denotational, axiomatic), then to agents whose tools prove their
results instead of describing them.

Every module except the capstone has an exercise with an automatic checker:
- ``python`` exercises run the learner's code against hidden tests in the
  resource-limited runner;
- ``logic`` exercises ask for a formula, and Z3 proves whether it is
  logically equivalent to the reference answer.
"""

from __future__ import annotations

from .tools import prove_smt2, run_python_sandboxed

MODULES: dict[str, dict] = {
    "python_foundations": {
        "title": "Python foundations",
        "requires": [],
        "goal": "Write small, tested functions.",
        "exercise": {
            "kind": "python",
            "prompt": "Write `def clamp(x, lo, hi)` returning x limited to the range lo..hi.",
            "tests": "assert clamp(5, 0, 10) == 5\nassert clamp(-3, 0, 10) == 0\nassert clamp(42, 0, 10) == 10\nassert clamp(0, 0, 0) == 0",
        },
    },
    "discrete_logic": {
        "title": "Discrete math and propositional logic",
        "requires": [],
        "goal": "Rewrite and prove boolean statements.",
        "exercise": {
            "kind": "logic",
            "prompt": "Booleans a and b are declared. Give a formula equivalent to (not (and a b)) that uses no `and` (De Morgan).",
            "declarations": "(declare-const a Bool) (declare-const b Bool)",
            "reference": "(not (and a b))",
        },
    },
    "operational_semantics": {
        "title": "Operational semantics",
        "requires": ["python_foundations", "discrete_logic"],
        "goal": "Define meaning as step-by-step state transitions on an abstract machine.",
        "exercise": {
            "kind": "python",
            "prompt": ("Expressions are ints or tuples ('+', e1, e2) / ('*', e1, e2). Write `def step(e)` that performs "
                       "ONE reduction, leftmost first (reduce e1 before e2; when both are ints, compute), and "
                       "`def run(e)` that steps until an int and returns it."),
            "tests": ("assert step(('+', 1, 2)) == 3\n"
                      "assert step(('+', ('*', 2, 3), 4)) == ('+', 6, 4)\n"
                      "assert step(('*', 2, ('+', 1, 1))) == ('*', 2, 2)\n"
                      "assert run(('+', ('*', 2, 3), ('*', 4, 5))) == 26"),
        },
    },
    "denotational_semantics": {
        "title": "Denotational semantics",
        "requires": ["operational_semantics"],
        "goal": "Define meaning compositionally: the meaning of a tree is built from the meanings of its parts.",
        "exercise": {
            "kind": "python",
            "prompt": ("Same expressions, plus variables as strings. Write `def meaning(e)` returning a function "
                       "env -> int, built only from the meanings of the sub-expressions (no stepping)."),
            "tests": ("assert meaning(3)({}) == 3\n"
                      "assert meaning('x')({'x': 7}) == 7\n"
                      "assert meaning(('+', 'x', ('*', 2, 'y')))({'x': 1, 'y': 4}) == 9\n"
                      "f = meaning(('*', 'x', 'x'))\nassert f({'x': 3}) == 9 and f({'x': -2}) == 4"),
        },
    },
    "axiomatic_semantics": {
        "title": "Axiomatic semantics and automated proof",
        "requires": ["discrete_logic", "denotational_semantics"],
        "goal": "State what must be true before and after code runs, and let a solver prove it.",
        "exercise": {
            "kind": "logic",
            "prompt": ("Integer x is declared. For the program `y := x + 1` and postcondition y > 0, give the "
                       "weakest precondition as a formula over x."),
            "declarations": "(declare-const x Int)",
            "reference": "(> (+ x 1) 0)",
        },
    },
    "llm_agents": {
        "title": "LLM agents and tools",
        "requires": ["python_foundations"],
        "goal": "Give a model tools: plain functions with clear docstrings and structured results.",
        "exercise": {
            "kind": "python",
            "prompt": ("Write an agent tool `def word_stats(text: str) -> dict` returning "
                       "{'words': <count>, 'longest': <longest word, first if tied, '' if none>}. Words split on whitespace."),
            "tests": ("assert word_stats('verify every claim') == {'words': 3, 'longest': 'verify'}\n"
                      "assert word_stats('') == {'words': 0, 'longest': ''}\n"
                      "assert word_stats.__doc__, 'a tool needs a docstring the model can read'"),
        },
    },
    "verified_agent_tools": {
        "title": "Tools that prove, not describe",
        "requires": ["axiomatic_semantics", "llm_agents"],
        "goal": "An agent reports only results a tool produced, tied to a receipt.",
        "exercise": {
            "kind": "python",
            "prompt": ("Write `def report(result: dict) -> str`. If result has a 64-character hex 'source_sha256' and a "
                       "'verdict', return f\"{verdict} ({first 12 hex chars})\". Otherwise return 'UNVERIFIED: not reported'."),
            "tests": ("h = 'a' * 64\n"
                      "assert report({'verdict': 'pass', 'source_sha256': h}) == 'pass (aaaaaaaaaaaa)'\n"
                      "assert report({'verdict': 'pass'}) == 'UNVERIFIED: not reported'\n"
                      "assert report({'verdict': 'pass', 'source_sha256': 'xyz'}) == 'UNVERIFIED: not reported'\n"
                      "assert report({'source_sha256': h}) == 'UNVERIFIED: not reported'"),
        },
    },
    "sandboxing_security": {
        "title": "Sandboxing and security boundaries",
        "requires": ["llm_agents"],
        "goal": "Keep tools inside their boundary: paths, processes, and inputs from untrusted text.",
        "exercise": {
            "kind": "python",
            "prompt": ("Write `def is_inside(base: str, path: str) -> bool`: True only if `path`, resolved relative to "
                       "`base`, stays inside `base` (block '..' escapes and absolute paths elsewhere). Use os.path."),
            "tests": ("assert is_inside('/srv/data', 'notes/a.txt')\n"
                      "assert not is_inside('/srv/data', '../etc/passwd')\n"
                      "assert not is_inside('/srv/data', '/etc/passwd')\n"
                      "assert not is_inside('/srv/data', 'x/../../data2/f')\n"
                      "assert is_inside('/srv/data', 'x/../y')"),
        },
    },
    "capstone": {
        "title": "Capstone: a verified agent of your own",
        "requires": ["verified_agent_tools", "sandboxing_security"],
        "goal": "Build an agent whose every reported result traces to a tool receipt. Reviewed by a person, not auto-graded.",
        "exercise": None,
    },
}


def roadmap(target: str = "capstone", completed: list[str] | None = None) -> dict:
    """Returns the ordered modules a learner still needs to reach a target module.

    Args:
        target: The module id to reach (default: the capstone).
        completed: Module ids the learner has already passed.

    Returns:
        A dict with ``order`` (module ids, prerequisites first), ``next``
        (modules whose prerequisites are all done) and ``titles``.
    """
    if target not in MODULES:
        return {"error": f"Unknown module '{target}'. Known: {sorted(MODULES)}"}
    done = set(completed or [])
    order: list[str] = []

    def visit(mid: str, path: tuple[str, ...]) -> None:
        if mid in path:
            raise ValueError(f"Prerequisite cycle: {' -> '.join(path + (mid,))}")
        if mid in order or mid in done:
            return
        for req in MODULES[mid]["requires"]:
            visit(req, path + (mid,))
        order.append(mid)

    visit(target, ())
    ready = [m for m in order if all(r in done for r in MODULES[m]["requires"])]
    return {"order": order, "next": ready, "titles": {m: MODULES[m]["title"] for m in order}}


def get_exercise(module_id: str) -> dict:
    """Returns a module's goal and exercise prompt (never the hidden tests or reference answer).

    Args:
        module_id: The module id, for example ``operational_semantics``.
    """
    module = MODULES.get(module_id)
    if module is None:
        return {"error": f"Unknown module '{module_id}'."}
    ex = module["exercise"]
    return {"module": module_id, "title": module["title"], "goal": module["goal"],
            "kind": ex["kind"] if ex else "review",
            "prompt": ex["prompt"] if ex else "Capstone: reviewed by a person.",
            "declarations": ex.get("declarations") if ex else None}


def check_exercise(module_id: str, submission: str) -> dict:
    """Checks a learner's answer with a real tool and returns the tool's verdict.

    Python exercises run against hidden tests in the sandboxed runner. Logic
    exercises are proven equivalent (or not) to the reference by Z3.

    Args:
        module_id: The module id.
        submission: Python source, or for logic exercises an SMT-LIB formula.

    Returns:
        A dict with ``passed`` (bool or None for review), ``evidence`` (the raw
        tool result) and ``source_sha256``.
    """
    module = MODULES.get(module_id)
    if module is None:
        return {"error": f"Unknown module '{module_id}'."}
    ex = module["exercise"]
    if ex is None:
        return {"module": module_id, "passed": None, "evidence": "Capstone is reviewed by a person, not auto-graded."}
    if ex["kind"] == "python":
        result = run_python_sandboxed(submission, ex["tests"])
        return {"module": module_id, "passed": result["verdict"] == "pass", "evidence": result,
                "source_sha256": result["source_sha256"]}
    # logic: the submission is equivalent to the reference iff their disagreement is unsat
    problem = f"{ex['declarations']}\n(assert (not (= {submission} {ex['reference']})))"
    result = prove_smt2(problem)
    return {"module": module_id, "passed": result["result"] == "unsat", "evidence": result,
            "source_sha256": result["source_sha256"]}
