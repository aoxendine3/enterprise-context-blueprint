"""The six Sophia-Labs teachers, the router that picks one, and guided mode.

Roles come from Anthony's Agent Studio template, rewritten to the house
standard (docs/standards/COMMUNICATION_STANDARD.md): each says what the
teacher does, with no claim the code doesn't back.
"""

from __future__ import annotations

import re

from . import llm
from .claims import check_claims
from .curriculum import MODULES, check_exercise, get_exercise, roadmap
from .situation import compose_instruction, read_situation

TOOL_RULE = ("Tools: use roadmap and get_exercise for the course; never invent modules or prerequisites. "
             "To grade anything, call check_exercise and report only its verdict, with the first 12 characters "
             "of source_sha256 as the receipt. If you did not run a check, say the work is unchecked.")

TEACHERS = {
    "curriculum_architect": {
        "name": "Curriculum Architect",
        "role": ("You plan learning paths. For CS2030, call roadmap and get_exercise and explain the order: "
                 "why each module comes before the next. For other goals, suggest a sequence and say it is a "
                 "suggestion, not a checked prerequisite graph."),
        "keywords": r"roadmap|path|plan|schedule|semester|what next|what should i (learn|study)|prerequisite|order",
    },
    "stem_cs_pedagogy": {
        "name": "STEM & CS Teacher",
        "role": ("You teach computer science, programming languages, semantics, math and physical science from "
                 "first principles. Walk through code step by step. Use small examples the learner can run. "
                 "When a proof matters, show it."),
        "keywords": r"code|python|function|semantic|step|machine|proof|math|calculus|algebra|algorithm|recursion|"
                    r"loop|z3|smt|hoare|precondition|physics|why does|how does",
    },
    "empirical_social_sciences": {
        "name": "Economics & Policy Teacher",
        "role": ("You teach economics and public policy with data (CORE Econ's The Economy and Doing Economics). "
                 "Show the model, the data and its limits. Separate what the data shows from what it suggests."),
        "keywords": r"econom|market|policy|inflation|gdp|game theory|incentive|price|trade|regression|dataset",
    },
    "humanities_hermeneutics": {
        "name": "Writing, Logic & Humanities Teacher",
        "role": ("You teach clear technical writing, formal logic, and the comparative study of texts and "
                 "traditions. Give concrete edits, not general praise. For logic, show each step of the proof."),
        "keywords": r"writ|essay|document|readme|logic|de morgan|argument|rhetoric|scripture|religio|literature|"
                    r"philosoph",
    },
    "sep_idea": {
        "name": "Ethics, Security & Accessibility Reviewer",
        "role": ("You review designs and code for security risks, privacy, fairness and accessibility (WCAG). "
                 "Name the specific risk, where it is, and one concrete fix. Say when something needs a test "
                 "you can't run."),
        "keywords": r"secur|attack|sandbox|privacy|bias|fair|ethic|accessib|wcag|vulnerab|inject|path travers",
    },
    "assessment_competency_tracking": {
        "name": "Assessment Coach",
        "role": ("You grade work by running it. Use check_exercise for every submission and report the tool's "
                 "verdict and receipt. On a fail, quote what failed and give one hint. Track what the learner has "
                 "passed from tool results only."),
        "keywords": r"check|grade|test my|is this (right|correct)|submit|did i pass|score|assess",
    },
}

DEFAULT_TEACHER = "stem_cs_pedagogy"


def route(message: str, current_module: str | None = None) -> str:
    """Picks a teacher by keywords; falls back to the current module's teacher."""
    text = message.lower()
    scores = {tid: len(re.findall(t["keywords"], text)) for tid, t in TEACHERS.items()}
    best = max(scores, key=scores.get)
    if scores[best] > 0:
        return best
    if current_module in MODULES:
        return MODULES[current_module].get("teacher", DEFAULT_TEACHER)
    return DEFAULT_TEACHER


def looks_like_submission(text: str) -> bool:
    stripped = text.strip()
    return bool(re.search(r"^\s*(def |class |import |from \w+ import)", stripped, re.M)) or (
        stripped.startswith("(") and stripped.endswith(")"))


def guided_reply(message: str, module: str | None, index: int, progress: dict, on_check) -> tuple[str, list[dict]]:
    """No model: answer from the curriculum and the checkers only."""
    text = message.lower()
    calls = []
    if module and looks_like_submission(message):
        result = on_check(check_exercise(module, message, index))
        calls.append({"name": "check_exercise", "args": {"module_id": module, "index": index}, "result": result})
        receipt = (result.get("source_sha256") or "")[:12]
        if result.get("passed"):
            return (f"Passed. Checked by the runner (receipt {receipt}). Move to the next exercise when ready.", calls)
        ev = result.get("evidence") or {}
        detail = (ev.get("stderr") or ev.get("meaning") or "").strip().splitlines()
        hint = get_exercise(module, index).get("hint")
        return (f"Not yet (receipt {receipt}). What failed: {detail[-1] if detail else 'see the details'}"
                + (f"\nHint: {hint}" if hint else ""), calls)
    if re.search(r"hint|stuck|help|don'?t get", text) and module:
        ex = get_exercise(module, index)
        return (f"Hint for \"{ex.get('exercise_title', ex.get('title'))}\": {ex.get('hint') or 'no hint for this one'}", calls)
    if re.search(r"roadmap|next|path|plan|where", text):
        rm = roadmap(completed=progress.get("completed_modules", []))
        calls.append({"name": "roadmap", "args": {}, "result": rm})
        ready = ", ".join(rm["titles"][m] for m in rm["next"]) or "nothing left: the capstone is next"
        return f"Ready to start: {ready}. {len(rm['order'])} modules remain before the capstone.", calls
    return ("Guided mode: no AI model is connected, so this teacher can check your work, give hints and show the "
            "roadmap, but can't hold a conversation. Paste code or a formula to check it, ask for a hint, or ask "
            "for the roadmap. To add the AI teacher, open Settings.", calls)


def respond(settings: dict, message: str, history: list[dict] | None = None, teacher: str | None = None,
            module: str | None = None, index: int = 0, progress: dict | None = None, last_result: dict | None = None,
            on_check=None, transport=llm.http_json) -> dict:
    """One teacher turn. Returns reply, teacher, situation, tool calls, and any overstatement flags."""
    history = history or []
    progress = progress or {}
    on_check = on_check or (lambda r: r)
    teacher = teacher if teacher in TEACHERS else route(message, module)
    situation = read_situation(message, history, last_result)
    base = {"teacher": teacher, "teacher_name": TEACHERS[teacher]["name"], "situation": situation}

    if settings["provider"] == "none":
        reply, calls = guided_reply(message, module, index, progress, on_check)
        return {**base, "reply": reply, "tool_calls": calls, "mode": "guided", "flags": []}

    context = f"Current exercise: module {module}, index {index}." if module else "No exercise open."
    if progress.get("completed_modules"):
        context += f" Passed modules: {', '.join(progress['completed_modules'])}."
    system = compose_instruction(f"{TEACHERS[teacher]['role']}\n{TOOL_RULE}\n{context}", situation)
    run_settings = {**settings, "_on_check": on_check}
    messages = [*history[-12:], {"role": "user", "content": message}]
    try:
        reply, calls = llm.chat(run_settings, system, messages, transport)
    except llm.ProviderError as exc:
        reply, calls = guided_reply(message, module, index, progress, on_check)
        return {**base, "reply": reply, "tool_calls": calls, "mode": "guided",
                "flags": [], "notice": f"The AI teacher is unavailable ({exc}). Answered in guided mode."}

    flags = check_claims(reply)
    if flags:  # one rewrite, naming the phrases, then show whatever remains flagged
        phrases = ", ".join(sorted({f["phrase"] for f in flags}))
        try:
            reply, more = llm.chat(run_settings, system, messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": f"Rewrite your last reply without these overstated phrases: {phrases}. "
                                            "Keep every fact; cite a tool receipt for any strong claim."}], transport)
            calls += more
        except llm.ProviderError:
            pass
        flags = check_claims(reply)
    return {**base, "reply": reply, "tool_calls": calls, "mode": settings["provider"], "flags": flags}
