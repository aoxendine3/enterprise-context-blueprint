#!/usr/bin/env python3
"""Claims guard: flags overstated language before it is spoken or shipped.

Standard: docs/standards/COMMUNICATION_STANDARD.md. Two kinds of finding:

- ``hype``: words no evidence can back ("bulletproof", "world-class",
  "guaranteed"). Replace them with what the thing does.
- ``unbacked``: absolutes and strong claims ("zero leaks", "100%",
  "production-ready", "6x faster", "proven") with no source in the same
  sentence. A source is a receipt or file path, a hash, or the word
  "measured" next to what was measured. Back the claim or soften it.

Negated uses ("not production-ready", "nothing is proven") are allowed, and
code (fenced blocks and `inline spans`) is ignored, because quoting a word
is not claiming it.

The same file is vendored as workspaces/sophia_labs/sophia_labs/claims.py;
a test keeps the two copies identical.

Usage:
  claims_guard.py --text "..."        exit 0 clean, 6 findings
  claims_guard.py FILE [FILE ...]     scan files, exit 6 on findings
  claims_guard.py --self-test
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_I = re.IGNORECASE

HYPE = [
    r"bullet[- ]?proof", r"unhackable", r"military[- ]grade", r"flawless(?:ly)?",
    r"world[- ]class", r"revolutionary", r"cutting[- ]edge", r"next[- ]gen(?:eration)?",
    r"game[- ]chang(?:er|ing)", r"best[- ]in[- ]class", r"god[- ]tier", r"hyper[- ]helical",
    r"flame[- ]tested", r"impenetrable", r"guarantee[ds]?", r"(?:100%|fully|completely|totally) (?:secure|safe)",
    r"state[- ]of[- ]the[- ]art", r"enterprise[- ]grade", r"seamless(?:ly)?",
]

UNBACKED = [
    r"zero[- ](?:gap|leaks?|latency|risk|bugs?|errors?|downtime|race|toctou|data loss|escapes?|failures?)",
    r"100(?:\.0+)?\s?%", r"\d+(?:\.\d+)?\s?[x×](?:\s?[-–]\s?\d+(?:\.\d+)?\s?[x×])?\s+(?:faster|better|improvement|speedup|more|vs\b)",
    r"certified", r"production[- ](?:ready|grade)", r"fully (?:verified|tested|proven|autonomous)",
    r"proven", r"lossless", r"real[- ]time", r"never (?:fails?|crashes|leaks)",
    r"eliminat(?:es|ed|ing) (?:all|every)", r"every (?:attack|exploit|threat|vulnerability)",
    r"(?:under|sub)[- ]\d+\s?(?:ms|milliseconds|ns)",
]

EVIDENCE = re.compile(
    r"receipt|measured|source:|\b[0-9a-f]{12,}\b|[\w-]+/[\w./-]+|\b[\w-]+\.(?:json|jsonl|txt|md|log|csv|py)\b", _I)
NEGATION = re.compile(r"\b(?:not|no|nor|never|nothing|without|isn't|aren't|wasn't|don't|doesn't|cannot|can't|avoid)\b[^.!?\n]{0,30}$", _I)

_HYPE_RE = [re.compile(rf"\b{p}\b" if p[0].isalpha() else p, _I) for p in HYPE]
_UNBACKED_RE = [re.compile(rf"(?<![\w-]){p}(?![\w-])", _I) for p in UNBACKED]


def _strip_code(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    return re.sub(r"`[^`\n]*`", " ", text)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def check_claims(text: str) -> list[dict]:
    """Returns one finding per overstated phrase: {kind, phrase, sentence}."""
    findings = []
    for sentence in _sentences(_strip_code(text or "")):
        backed = bool(EVIDENCE.search(sentence))
        for kind, patterns in (("hype", _HYPE_RE), ("unbacked", _UNBACKED_RE)):
            if kind == "unbacked" and backed:
                continue
            for rx in patterns:
                for m in rx.finditer(sentence):
                    if NEGATION.search(sentence[:m.start()]):
                        continue
                    findings.append({"kind": kind, "phrase": m.group(0), "sentence": sentence[:200]})
    return findings


def format_findings(findings: list[dict]) -> str:
    return "\n".join(f"  - {f['kind']}: '{f['phrase']}' in: {f['sentence']}" for f in findings)


_CASES = [
    ("Our sandbox is bulletproof.", True),
    ("Zero leaks under load.", True),
    ("Zero leaks under load (receipt: memory/catch_log/ASAN.json).", False),
    ("It is 6.13x faster than Python.", True),
    ("Measured 6.13x faster than Python on the M4.", False),
    ("This build is not production-ready yet.", False),
    ("Nothing is proven until Z3 returns unsat.", False),
    ("Use `100%` coverage as an example string.", False),
    ("Z3 returned unsat, so the claim holds.", False),
    ("We keep chat latency under 500ms.", True),
]


def self_test() -> int:
    failed = 0
    for text, should_flag in _CASES:
        flagged = bool(check_claims(text))
        ok = flagged == should_flag
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {'flags' if should_flag else 'allows'}: {text}")
    print("SELF TEST " + ("PASSED" if not failed else f"FAILED ({failed})"))
    return 0 if not failed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Flag overstated claims (COMMUNICATION_STANDARD.md)")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--text")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    if args.text is None and not args.files:
        ap.print_help()
        return 2
    total = 0
    sources = [("--text", args.text)] if args.text is not None else []
    sources += [(f, Path(f).read_text(encoding="utf-8", errors="replace")) for f in args.files]
    for name, body in sources:
        found = check_claims(body)
        total += len(found)
        if found:
            print(f"{name}: {len(found)} finding(s)\n{format_findings(found)}")
    print("CLAIMS: CLEAN" if not total else f"CLAIMS: {total} finding(s)")
    return 0 if not total else 6


if __name__ == "__main__":
    sys.exit(main())
