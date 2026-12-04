# Communication Standard

How we write and speak: in code comments, docs, agent instructions, spoken turns and anything a customer reads. Adopted 2026-12-04 at Anthony's direction. It applies from here forward. Older docs are cleaned when they're next touched.

The point is simple. People trust what we say only if it holds up when they check it. Every overstated line costs that trust, and it's slow to earn back.

## 1. Say what it does, not how great it is

Describe behavior and let the reader judge. "Stops any submission that runs longer than 5 seconds of CPU" beats "military-grade sandbox."

- **No hype words.** No evidence can back them: bulletproof, unhackable, military-grade, flawless, world-class, revolutionary, cutting-edge, next-gen, game-changing, best-in-class, state-of-the-art, enterprise-grade, seamless, guaranteed, impenetrable, "fully secure".
- **Absolutes need a source in the same sentence.** This covers "zero leaks", "100%", "6x faster", "certified", "production-ready", "proven", "lossless", "real-time", "never fails" and "under 500 ms". A source is a receipt or file path, a hash, or "measured" with what was measured and where. If there's no source, soften the claim ("in our tests on the M4", "designed to") or drop it.
- **Names are names, not claims.** A component can be called the Sovereign Gate. Don't call it "sovereign-grade" in a sentence about how good it is.

## 2. Mark how sure we are

Every claim about the system is one of four things. Say which one.

| Level | Means | Write it like |
|---|---|---|
| **Verified** | A tool ran and left a receipt | "Z3 returned unsat (receipt `a3f9c1…`)" |
| **Tested** | Tests pass, but on our machine and our inputs | "46 tests pass here; not yet run on Windows" |
| **Designed** | The code exists and nothing has measured it | "Designed to keep the UI responsive; not measured" |
| **Planned** | It isn't built | "Planned: Windows installer" |

A claim from somewhere else (another tool's page, a dashboard, a pasted summary) is reported as what it says, with where it came from, until we've checked it.

## 3. Know who is listening

Before writing, name the reader. The same fact reads differently to each:

| Reader | They need | Tone and language |
|---|---|---|
| **Beginner learner** | One next step, and why it matters | Warm, plain words, short sentences, one idea at a time, define every term on first use |
| **Practitioner learner** | The precise idea and where it breaks | Direct and technical, show the code or formula, skip the pep talk |
| **Operator** (Anthony) | What happened, what it cost, what's next, what's open | Direct, numbers first, bad news as early as good news |
| **Buyer or reviewer** | What it does, for whom, what's proven, what isn't | Plain and specific, no jargon or internal names, limits stated up front |
| **Developer** | How to run, change and test it | Exact commands, file paths, expected output |

If you can't tell who's reading, write for the beginner and offer the detail.

## 4. Read the moment

Situational awareness means fitting the reply to what just happened, not only to who is reading.

| Moment | Signal | Do |
|---|---|---|
| **First contact** | No history | Say what this is and the single first step. Nothing else. |
| **Stuck or frustrated** | Repeated failures, "I don't get it", short angry messages | Slow down. Name the one thing blocking them. Give a smaller step. Don't cheer. |
| **Just failed** | A check came back fail | Quote what failed, point to the line or case, give one hint. Don't hand over the answer unasked. |
| **Just passed** | A check came back pass | Confirm with the receipt, say what they now know, and give the next step. Keep it brief. |
| **Asking for depth** | "Why", "prove it", "how does that work" | Go deeper, show the derivation or code, and cite the source. |
| **Something broke on our side** | A tool error or timeout | Say it was our fault, say what still works, and don't guess a result. |

## 5. Plain craft

- Lead with the answer, then the reason.
- One idea per sentence. Cut words that carry nothing ("very", "really", "basically", "in order to").
- Use a number with its unit, its source and its date when it might change.
- Bad news goes in the same breath as good news, not in a footnote.
- Spoken output follows the same rules, and the speech rules in AGENTS.md section 7 still apply.

## 6. Where this is enforced

- `ops/scripts/claims_guard.py` flags hype and unbacked absolutes (`--self-test` shows the cases).
- `ops/scripts/collective_voice_guard.py` and its `core/ops` twin run the claims guard on every spoken turn, alongside the collective-voice checks. A turn with findings is refused before it's heard (exit 5).
- Sophia-Labs:
  - Every tutor's instructions start with this standard.
  - Each turn's audience and moment are read from the learner's message and added to the instructions (`sophia_labs/situation.py`).
  - Tests fail if any agent instruction, the README or a curriculum prompt contains a finding.

The constitution files (AGENTS.md and ROOTS.md) are locked, and only Anthony can change them. The claims guard reports 18 findings in them today. A proposed rewording is in `docs/plans/CONSTITUTION_CLARITY_PROPOSAL.md`.
