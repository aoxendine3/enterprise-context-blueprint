"""Situational awareness: who is listening, and what just happened.

Every tutor turn starts with the house standard (``STANDARD``), then a short
reading of the current situation from the learner's own words and recent
results. The reading is rule-based, so it's predictable and testable: the
same message always produces the same reading.

Source: docs/standards/COMMUNICATION_STANDARD.md, sections 3 and 4.
"""

from __future__ import annotations

import re

STANDARD = """\
How you speak (house standard, applies to every reply):
- Lead with the answer, then the reason. One idea per sentence. Plain words; define a term the first time you use it.
- Say what a thing does, never how great it is. No hype words (bulletproof, world-class, seamless, guaranteed).
- No absolute claim ("zero", "100%", "proven", "certified", "Nx faster") unless a tool result in this conversation backs it; then cite it.
- Mark how sure you are: verified (a tool ran and returned a receipt), tested, designed, or planned. Never present a guess as a result.
- If a tool failed or did not run, say so and say the work is unverified. Do not invent a verdict.
- Bad news goes with the good news, not after it.
"""

_FRUSTRATED = re.compile(
    r"\b(i don'?t get it|confus|stuck|lost|frustrat|annoy|this is (?:stupid|dumb|bs)|makes no sense|give up|"
    r"hate this|why (?:won'?t|doesn'?t|isn'?t) (?:it|this)|wtf|ugh)\b", re.IGNORECASE)
_DEPTH = re.compile(r"\b(why|prove|proof|derive|how does|how do .* work|formally|rigorous|in depth|explain the math)\b",
                    re.IGNORECASE)
_BEGINNER = re.compile(r"\b(new to|beginner|never (?:coded|programmed)|what is an?|what's an?|eli5|simple terms|"
                       r"first time|just starting)\b", re.IGNORECASE)
_PRACTITIONER = re.compile(r"\b(complexity|big-?o|invariant|monad|lambda calculus|small-step|big-step|"
                           r"hoare|smt|z3|type system|ast|bytecode|refactor|benchmark)\b", re.IGNORECASE)
_OPERATOR = re.compile(r"\b(status|what did you build|ship|deploy|cost|receipts?|what'?s left|where are we)\b",
                       re.IGNORECASE)

GUIDANCE = {
    "beginner": "Reader: a beginner. Warm and plain. One step at a time. Define every term. No jargon without a one-line meaning.",
    "practitioner": "Reader: a practitioner. Direct and technical. Show the code or formula and where the idea breaks. Skip encouragement.",
    "operator": "Reader: the operator. Numbers first: what ran, what passed, what failed, what is next, what is still open.",
    "first_contact": "Moment: first contact. Say what this is and give the single first step. Nothing else.",
    "frustrated": "Moment: the learner is stuck or frustrated. Slow down. Name the one thing blocking them and give a smaller step. Do not cheer.",
    "just_failed": "Moment: their last check failed. Quote what failed, point to the case, give one hint. Do not hand over the answer unless asked.",
    "just_passed": "Moment: their last check passed. Confirm it with the receipt, say what they now know, give the next step. Keep it brief.",
    "depth": "Moment: they asked for depth. Go deeper: show the derivation or the code, and cite the source.",
    "question": "Moment: an ordinary question. Answer it directly, then offer one next step.",
}


def read_situation(message: str, history: list[dict] | None = None, last_result: dict | None = None) -> dict:
    """Reads audience and moment from the learner's message, history and last check result.

    Args:
        message: The learner's newest message.
        history: Earlier turns as {"role": "user"|"assistant", "content": str}.
        last_result: The newest check_exercise result in this session, if any.

    Returns:
        {"audience": beginner|practitioner|operator, "moment": one of GUIDANCE's
        moment keys, "signals": the matched cues, for transparency}.
    """
    history = history or []
    text = message or ""
    user_turns = [h.get("content", "") for h in history if h.get("role") == "user"]
    signals = []

    if _OPERATOR.search(text):
        audience = "operator"
        signals.append("operator wording")
    elif _BEGINNER.search(text):
        audience = "beginner"
        signals.append("beginner wording")
    elif _PRACTITIONER.search(text) or any(_PRACTITIONER.search(t) for t in user_turns[-3:]):
        audience = "practitioner"
        signals.append("technical vocabulary")
    else:
        audience = "beginner"
        signals.append("no clear cue: default to beginner, offer detail")

    recent_fails = 0
    if last_result is not None and last_result.get("passed") is False:
        recent_fails = 1 + int(last_result.get("streak", 0))

    if _FRUSTRATED.search(text) or recent_fails >= 3:
        moment = "frustrated"
        signals.append("frustration cue" if _FRUSTRATED.search(text) else f"{recent_fails} failed checks in a row")
    elif last_result is not None and last_result.get("passed") is False:
        moment = "just_failed"
        signals.append("last check failed")
    elif last_result is not None and last_result.get("passed") is True:
        moment = "just_passed"
        signals.append("last check passed")
    elif not user_turns:
        moment = "first_contact"
        signals.append("no history")
    elif _DEPTH.search(text):
        moment = "depth"
        signals.append("asked why or for proof")
    else:
        moment = "question"
    return {"audience": audience, "moment": moment, "signals": signals}


def compose_instruction(role_instruction: str, situation: dict) -> str:
    """Builds the full instruction for one turn: standard, role, then this turn's reading."""
    return (f"{STANDARD}\n{role_instruction}\n\nThis turn:\n- {GUIDANCE[situation['audience']]}\n"
            f"- {GUIDANCE[situation['moment']]}")
