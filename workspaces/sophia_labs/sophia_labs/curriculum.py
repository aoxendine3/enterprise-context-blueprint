"""CS2030: a learning path for building AI systems you can verify.

From the "CS2030 AI Architecture" brief: AI makes syntax cheap, so the path
moves from writing code to defining what code means (the semantic triad:
operational, denotational, axiomatic), then to agents whose tools prove their
results instead of describing them.

Each module is a series of exercises. Every exercise has an automatic checker:
- ``python`` exercises run the learner's code against hidden tests in the
  resource-limited runner;
- ``logic`` exercises ask for a formula, and Z3 proves whether it is
  logically equivalent to the reference answer.
A module is passed when all of its exercises are passed.
"""

from __future__ import annotations

from .tools import prove_smt2, run_python_sandboxed

# --- Operational semantics: 12 steps on one small abstract machine ----------
# Expressions: ints, bools, variable names (str), and tuples
#   ('+'|'-'|'*'|'<', e1, e2) and ('if', cond, then, else).
# Statements: ('skip',), ('assign', name, e), ('seq', s1, s2),
#   ('if', cond, s1, s2) and ('while', cond, body).

_CARRY = " Paste your earlier functions too: each exercise builds on the last."

OPERATIONAL = [
    {
        "title": "Values",
        "prompt": ("In this machine, a value is a finished result: an int or a bool. Write `is_value(e)` returning "
                   "True for ints and bools and False for anything else (tuples, strings)."),
        "hint": "isinstance(e, (int, bool)) covers both, because bool is a subclass of int in Python.",
        "tests": ("assert is_value(3) and is_value(-1) and is_value(True) and is_value(False)\n"
                  "assert not is_value(('+', 1, 2)) and not is_value('x') and not is_value(None)"),
    },
    {
        "title": "One addition step",
        "prompt": "Write `step_add(e)` for e = ('+', a, b) where a and b are already ints: return a + b. That is one transition.",
        "hint": "Unpack the tuple: op, a, b = e.",
        "tests": "assert step_add(('+', 2, 3)) == 5\nassert step_add(('+', -4, 4)) == 0",
    },
    {
        "title": "Leftmost reduction",
        "prompt": ("Write `step(e)` for '+', '-' and '*': perform exactly ONE transition. If the left operand is not a "
                   "value, step it; else if the right is not a value, step it; else compute. If e is already a value, "
                   "raise ValueError." + _CARRY),
        "hint": "Recursion on the first non-value operand gives you the leftmost-innermost order.",
        "tests": ("assert step(('+', 1, 2)) == 3\n"
                  "assert step(('-', ('*', 2, 3), 4)) == ('-', 6, 4)\n"
                  "assert step(('*', 2, ('+', 1, 1))) == ('*', 2, 2)\n"
                  "assert step(('+', ('+', 1, 1), ('+', 2, 2))) == ('+', 2, ('+', 2, 2))\n"
                  "try:\n    step(5)\n    raise AssertionError('step of a value must raise')\nexcept ValueError:\n    pass"),
    },
    {
        "title": "Run to a value",
        "prompt": "Write `run(e)`: apply `step` until the expression is a value, and return that value." + _CARRY,
        "hint": "A while loop on `not is_value(e)`.",
        "tests": ("assert run(7) == 7\nassert run(('+', ('*', 2, 3), ('*', 4, 5))) == 26\n"
                  "assert run(('-', 1, ('-', 2, 3))) == 2"),
    },
    {
        "title": "The execution trace",
        "prompt": ("Write `trace(e)` returning the list of every state the machine passes through, from e itself to "
                   "the final value, inclusive." + _CARRY),
        "hint": "Start the list with e, append after each step.",
        "tests": ("assert trace(4) == [4]\n"
                  "assert trace(('+', ('*', 2, 3), 1)) == [('+', ('*', 2, 3), 1), ('+', 6, 1), 7]"),
    },
    {
        "title": "Counting steps",
        "prompt": "Write `cost(e)`: the number of transitions needed to reach a value." + _CARRY,
        "hint": "It is len(trace(e)) - 1.",
        "tests": ("assert cost(3) == 0\nassert cost(('+', 1, 2)) == 1\n"
                  "assert cost(('+', ('*', 2, 3), ('*', 4, 5))) == 3"),
    },
    {
        "title": "Booleans and branching",
        "prompt": ("Extend `step` with ('<', a, b), which steps to a bool, and ('if', c, t, f): step c until it is a "
                   "value, then step to t if c is True, f if False. Only the chosen branch is ever evaluated." + _CARRY),
        "hint": "Handle 'if' before the arithmetic operators: it must not evaluate both branches.",
        "tests": ("assert step(('<', 1, 2)) is True\n"
                  "assert step(('if', ('<', 3, 2), 10, 20)) == ('if', False, 10, 20)\n"
                  "assert step(('if', True, ('+', 1, 1), ('*', 0, 0))) == ('+', 1, 1)\n"
                  "assert run(('if', ('<', ('+', 1, 1), 3), 100, 200)) == 100\n"
                  "assert run(('if', False, ('-', 0, ('*', 1, 1)), 5)) == 5"),
    },
    {
        "title": "Variables and state",
        "prompt": ("Change `step(e)` to `step(e, env)` and `run(e)` to `run(e, env)`: a variable name (a str) steps to "
                   "its value in the dict env. Everything else works as before, passing env along." + _CARRY),
        "hint": "A variable is a one-step transition: look it up.",
        "tests": ("assert step('x', {'x': 4}) == 4\n"
                  "assert step(('+', 'x', 'y'), {'x': 1, 'y': 2}) == ('+', 1, 'y')\n"
                  "assert run(('*', 'x', ('+', 'x', 1)), {'x': 3}) == 12\n"
                  "assert run(('if', ('<', 'a', 'b'), 'a', 'b'), {'a': 9, 'b': 4}) == 4"),
    },
    {
        "title": "Stuck states",
        "prompt": ("A state that is not a value but cannot step is STUCK: an unbound variable, or an 'if' whose "
                   "condition is a value but not a bool. Make `run(e, env)` return ('stuck', state) for these, "
                   "where state is the expression it got stuck on, instead of crashing." + _CARRY),
        "hint": "Have step raise a specific exception when stuck, and catch it in run with the current state.",
        "tests": ("assert run(('+', 'z', 1), {}) == ('stuck', ('+', 'z', 1))\n"
                  "assert run(('if', 5, 1, 2), {}) == ('stuck', ('if', 5, 1, 2))\n"
                  "assert run(('if', ('<', 1, 'q'), 1, 2), {}) == ('stuck', ('if', ('<', 1, 'q'), 1, 2))\n"
                  "assert run(('+', 'x', 1), {'x': 1}) == 2"),
    },
    {
        "title": "Statements change the state",
        "prompt": ("Now statements: ('skip',), ('assign', x, e), ('seq', s1, s2). Write `exec_step(s, st)` returning a "
                   "new pair (s2, st2) after ONE transition: an assign whose e is not a value steps e (using st as env); "
                   "an assign of a value returns (('skip',), a NEW dict with x set); a seq whose first part is skip "
                   "becomes its second part; otherwise step the first part. Never mutate st." + _CARRY),
        "hint": "Copy the dict: {**st, x: v}.",
        "tests": ("st = {'x': 1}\n"
                  "assert exec_step(('assign', 'y', 5), st) == (('skip',), {'x': 1, 'y': 5})\n"
                  "assert st == {'x': 1}, 'the old state must not change'\n"
                  "assert exec_step(('assign', 'x', ('+', 'x', 1)), st) == (('assign', 'x', ('+', 1, 1)), st)\n"
                  "assert exec_step(('seq', ('skip',), ('assign', 'x', 0)), st) == (('assign', 'x', 0), st)\n"
                  "assert exec_step(('seq', ('assign', 'x', 9), ('skip',)), st) == (('seq', ('skip',), ('skip',)), {'x': 9})"),
    },
    {
        "title": "Running a program",
        "prompt": "Write `exec_run(s, st)`: apply exec_step until the statement is ('skip',), and return the final state." + _CARRY,
        "hint": "Same shape as run, one level up.",
        "tests": ("prog = ('seq', ('assign', 'x', 2), ('seq', ('assign', 'y', ('*', 'x', 'x')), ('assign', 'x', ('+', 'y', 1))))\n"
                  "assert exec_run(prog, {}) == {'x': 5, 'y': 4}\n"
                  "assert exec_run(('skip',), {'a': 1}) == {'a': 1}"),
    },
    {
        "title": "Loops, and why they need fuel",
        "prompt": ("Add ('if', c, s1, s2) for statements, and ('while', c, body), which steps to "
                   "('if', c, ('seq', body, ('while', c, body)), ('skip',)). Give exec_run a third argument "
                   "`fuel=100000`: if it takes more transitions than that, raise RuntimeError('out of fuel'). "
                   "A loop that never ends is a real program; your machine must stop anyway." + _CARRY),
        "hint": "Unfolding the while is one transition. Decrement fuel on every exec_step.",
        "tests": ("fact = ('seq', ('assign', 'acc', 1), ('while', ('<', 0, 'n'), "
                  "('seq', ('assign', 'acc', ('*', 'acc', 'n')), ('assign', 'n', ('-', 'n', 1)))))\n"
                  "assert exec_run(fact, {'n': 5}) == {'n': 0, 'acc': 120}\n"
                  "assert exec_run(('if', ('<', 'a', 0), ('assign', 's', -1), ('assign', 's', 1)), {'a': 3}) == {'a': 3, 's': 1}\n"
                  "try:\n    exec_run(('while', True, ('skip',)), {}, fuel=500)\n    raise AssertionError('must run out of fuel')\n"
                  "except RuntimeError as err:\n    assert 'fuel' in str(err)"),
    },
]

MODULES: dict[str, dict] = {
    "python_foundations": {
        "title": "Python foundations", "requires": [],
        "goal": "Write small, tested functions.",
        "teacher": "stem_cs_pedagogy",
        "exercises": [{
            "title": "Clamp", "kind": "python",
            "prompt": "Write `def clamp(x, lo, hi)` returning x limited to the range lo..hi.",
            "hint": "max and min, one inside the other.",
            "tests": "assert clamp(5, 0, 10) == 5\nassert clamp(-3, 0, 10) == 0\nassert clamp(42, 0, 10) == 10\nassert clamp(0, 0, 0) == 0",
        }],
    },
    "discrete_logic": {
        "title": "Discrete math and propositional logic", "requires": [],
        "goal": "Rewrite and prove boolean statements.",
        "teacher": "humanities_hermeneutics",
        "exercises": [{
            "title": "De Morgan", "kind": "logic",
            "prompt": ("Booleans a and b are declared. Give an SMT-LIB formula equivalent to (not (and a b)) "
                       "that uses no `and`."),
            "hint": "Not both means at least one is false.",
            "declarations": "(declare-const a Bool) (declare-const b Bool)",
            "reference": "(not (and a b))",
        }],
    },
    "operational_semantics": {
        "title": "Operational semantics", "requires": ["python_foundations", "discrete_logic"],
        "goal": "Define what a program means by building the machine that runs it, one transition at a time.",
        "teacher": "stem_cs_pedagogy",
        "exercises": [{**ex, "kind": "python"} for ex in OPERATIONAL],
    },
    "denotational_semantics": {
        "title": "Denotational semantics", "requires": ["operational_semantics"],
        "goal": "Define meaning compositionally: the meaning of a tree is built from the meanings of its parts.",
        "teacher": "stem_cs_pedagogy",
        "exercises": [{
            "title": "Meaning as a function", "kind": "python",
            "prompt": ("Expressions are ints, variables (str) and ('+'|'*', e1, e2). Write `def meaning(e)` returning "
                       "a function env -> int, built only from the meanings of the sub-expressions (no stepping)."),
            "hint": "Return lambdas that call the sub-meanings.",
            "tests": ("assert meaning(3)({}) == 3\nassert meaning('x')({'x': 7}) == 7\n"
                      "assert meaning(('+', 'x', ('*', 2, 'y')))({'x': 1, 'y': 4}) == 9\n"
                      "f = meaning(('*', 'x', 'x'))\nassert f({'x': 3}) == 9 and f({'x': -2}) == 4"),
        }],
    },
    "axiomatic_semantics": {
        "title": "Axiomatic semantics and automated proof", "requires": ["discrete_logic", "denotational_semantics"],
        "goal": "State what must be true before and after code runs, and let a solver prove it.",
        "teacher": "stem_cs_pedagogy",
        "exercises": [{
            "title": "Weakest precondition", "kind": "logic",
            "prompt": ("Integer x is declared. For the program `y := x + 1` and postcondition y > 0, give the weakest "
                       "precondition as an SMT-LIB formula over x."),
            "hint": "Substitute x + 1 for y in the postcondition.",
            "declarations": "(declare-const x Int)",
            "reference": "(> (+ x 1) 0)",
        }],
    },
    "llm_agents": {
        "title": "LLM agents and tools", "requires": ["python_foundations"],
        "goal": "Give a model tools: plain functions with clear docstrings and structured results.",
        "teacher": "stem_cs_pedagogy",
        "exercises": [{
            "title": "A tool a model can read", "kind": "python",
            "prompt": ("Write an agent tool `def word_stats(text: str) -> dict` returning {'words': <count>, "
                       "'longest': <longest word, first if tied, '' if none>}, with a docstring. Words split on whitespace."),
            "hint": "The docstring is what the model reads to decide when to call the tool.",
            "tests": ("assert word_stats('verify every claim') == {'words': 3, 'longest': 'verify'}\n"
                      "assert word_stats('') == {'words': 0, 'longest': ''}\n"
                      "assert word_stats.__doc__, 'a tool needs a docstring the model can read'"),
        }],
    },
    "verified_agent_tools": {
        "title": "Tools that prove, not describe", "requires": ["axiomatic_semantics", "llm_agents"],
        "goal": "An agent reports only results a tool produced, tied to a receipt.",
        "teacher": "sep_idea",
        "exercises": [{
            "title": "Report only receipts", "kind": "python",
            "prompt": ("Write `def report(result: dict) -> str`. If result has a 64-character lowercase hex "
                       "'source_sha256' and a 'verdict', return f\"{verdict} ({first 12 hex chars})\". Otherwise return "
                       "'UNVERIFIED: not reported'."),
            "hint": "re.fullmatch('[0-9a-f]{64}', h).",
            "tests": ("h = 'a' * 64\n"
                      "assert report({'verdict': 'pass', 'source_sha256': h}) == 'pass (aaaaaaaaaaaa)'\n"
                      "assert report({'verdict': 'pass'}) == 'UNVERIFIED: not reported'\n"
                      "assert report({'verdict': 'pass', 'source_sha256': 'xyz'}) == 'UNVERIFIED: not reported'\n"
                      "assert report({'source_sha256': h}) == 'UNVERIFIED: not reported'"),
        }],
    },
    "sandboxing_security": {
        "title": "Sandboxing and security boundaries", "requires": ["llm_agents"],
        "goal": "Keep tools inside their boundary: paths, processes, and inputs from untrusted text.",
        "teacher": "sep_idea",
        "exercises": [{
            "title": "Stay inside the folder", "kind": "python",
            "prompt": ("Write `def is_inside(base: str, path: str) -> bool`: True only if `path`, resolved relative to "
                       "`base`, stays inside `base` (block '..' escapes and absolute paths elsewhere). Use os.path."),
            "hint": "os.path.realpath both, then os.path.commonpath.",
            "tests": ("assert is_inside('/srv/data', 'notes/a.txt')\n"
                      "assert not is_inside('/srv/data', '../etc/passwd')\n"
                      "assert not is_inside('/srv/data', '/etc/passwd')\n"
                      "assert not is_inside('/srv/data', 'x/../../data2/f')\n"
                      "assert is_inside('/srv/data', 'x/../y')"),
        }],
    },
    "capstone": {
        "title": "Capstone: a verified agent of your own", "requires": ["verified_agent_tools", "sandboxing_security"],
        "goal": "Build an agent whose every reported result traces to a tool receipt. Reviewed by a person, not auto-graded.",
        "teacher": "assessment_competency_tracking",
        "exercises": [],
    },
}


def _module(module_id: str) -> dict | None:
    return MODULES.get(module_id)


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


def get_exercise(module_id: str, index: int = 0) -> dict:
    """Returns one exercise's prompt and hint (never its hidden tests or reference answer).

    Args:
        module_id: The module id, for example ``operational_semantics``.
        index: Which exercise in the module, counting from 0.
    """
    module = _module(module_id)
    if module is None:
        return {"error": f"Unknown module '{module_id}'."}
    exercises = module["exercises"]
    if not exercises:
        return {"module": module_id, "title": module["title"], "goal": module["goal"], "index": 0, "count": 0,
                "kind": "review", "prompt": "Capstone: reviewed by a person.", "hint": None, "declarations": None}
    if not 0 <= index < len(exercises):
        return {"error": f"Module '{module_id}' has exercises 0..{len(exercises) - 1}."}
    ex = exercises[index]
    return {"module": module_id, "title": module["title"], "goal": module["goal"], "index": index,
            "count": len(exercises), "exercise_title": ex["title"], "kind": ex["kind"], "prompt": ex["prompt"],
            "hint": ex.get("hint"), "declarations": ex.get("declarations")}


def check_exercise(module_id: str, submission: str, index: int = 0) -> dict:
    """Checks a learner's answer with a real tool and returns the tool's verdict.

    Python exercises run against hidden tests in the sandboxed runner. Logic
    exercises are proven equivalent (or not) to the reference by Z3.

    Args:
        module_id: The module id.
        submission: Python source, or for logic exercises an SMT-LIB formula.
        index: Which exercise in the module, counting from 0.

    Returns:
        A dict with ``passed`` (bool, or None for human review), ``evidence``
        (the raw tool result) and ``source_sha256``.
    """
    module = _module(module_id)
    if module is None:
        return {"error": f"Unknown module '{module_id}'."}
    if not module["exercises"]:
        return {"module": module_id, "index": 0, "passed": None,
                "evidence": "Capstone is reviewed by a person, not auto-graded."}
    if not 0 <= index < len(module["exercises"]):
        return {"error": f"Module '{module_id}' has exercises 0..{len(module['exercises']) - 1}."}
    ex = module["exercises"][index]
    if ex["kind"] == "python":
        result = run_python_sandboxed(submission, ex["tests"])
        return {"module": module_id, "index": index, "passed": result["verdict"] == "pass",
                "evidence": result, "source_sha256": result["source_sha256"]}
    # logic: the submission is equivalent to the reference iff their disagreement is unsat
    problem = f"{ex['declarations']}\n(assert (not (= {submission} {ex['reference']})))"
    result = prove_smt2(problem)
    return {"module": module_id, "index": index, "passed": result["result"] == "unsat",
            "evidence": result, "source_sha256": result["source_sha256"]}
