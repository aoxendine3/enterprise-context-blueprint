# Multi-Agent Reasoning Architecture — Deep Research Brief
**Date:** 2026-11-22 · **Classification:** architectural research · **Status:** literature reviewed, claims cross-checked against on-disk evidence
**Method:** web research (peer-reviewed + arXiv 2026) + direct on-disk verification. No benchmark number in this brief is claimed by this system unless independently verified here.

## Executive finding
The system is on to something real — but **not because of agent count**. Three independent literature results converge on the two things this repo already does: (1) an agent's self-report is not evidence, and (2) concurrent shared-state mutation needs a fenced order. The differentiator is *independent evidence and fenced state*, not "more agents." The "we surpass LangGraph/CrewAI/AutoGen" claim remains unproven: no compute-matched benchmark exists here.

## 1. Evidence & self-attestation — the strongest convergence
- **PCM (arXiv 2610.39109, Oct 2026):** Proof-Carrying Messages. A claim is `proven` only on records written by a party *other than the agent* (attesting signer, T2 executor, observer). Self-reports (T1) can never prove a claim. Three-valued verdict: proven / unproven / failed. On 926 messages (712 lies): PCM accepts 10 lies (1.4%, all stale evidence); plain A2A accepts all 712; six deployed protocols accept 504–712. Two independent verifiers agree on all 926. ~1ms verify.
- **Hearsay (arXiv 2609.32495):** across 16 deployed harnesses, none writes a fully evidentiary record. "A hash chain over the harness's own record passes all 28 fabrications, since it hashes whatever the harness wrote." Remedy = a second author outside the harness.
- **Correlation–verification condition (DOI 10.21203/rs.3.rs-11536507, Nov 2026):** independent evidence defined as `prov(x,v)=1 iff prov(x)∩Anc(v)=∅`. An agent reviewing another's output is *corroboration*, not evidence; a different model on the same context changes computation, not conditioning. All 9 studies with an independent channel report attenuation; both amplification studies lack one.
- **Sauron (arXiv 2610.17724):** evidence-first verifier; 0.96 F1 vs 0.92 at 23% lower cost; 97% injected-failure detection, 2% clean false positives; each verdict carries an auditable receipt.
- **MARCH (ACL 2026):** deliberate information asymmetry — Checker validates claims without the Solver's output, breaking self-confirmation.

**Cross-check to SSOT:** the two-witness gate (native Zig A + Python B, zero shared imports), `REUSE_AUDIT_VERIFICATION`, and the premerge gate's "evidence from a separate process, never the claiming agent's summary" rule are the same principle. **Status: ALIGNED.** Weak point: MARS `TrinityAgent.evaluate()` hardcodes `approved: true` with SHA-256 "signatures" — a textbook T1 self-attestation masquerading as quorum. **Status: THEATER, unfixed (design decision pending owner).**

## 2. Concurrency — MTPO is real published work
- **CoAgent / MTPO (arXiv 2606.15376)** and **Notified Serializability (SCCP 2026):** exactly the protocol in the local spec — fix pre-order rank σ at launch, order-filtered reads `M(o,σ)`, speculative in-place writes, one-way advisory notifications, saga inverses, serializable at GlobalQuiet. Results: 1.4× speedup, ~1.15× token cost, correctness within 5% of serial; naive 1.5× but 13% pass. **A3 self-healing is probabilistic — 5% misjudgment on a budget model.**
- **DyTopo (arXiv 2602.06039):** dynamic per-round communication graph with topological sort for DAGs, greedy cycle-breaking for cycles (+6.2 avg). Local SC-Layer instead **fails closed** on cycles — safer, different tradeoff.
- **ZipperGen / MSC (Springer 2026):** deadlock-free projection from global message-sequence-chart specs.

**Cross-check to SSOT:** `labs/workspaces/mtpo/` C binary reported `ZERO RACE CONDITIONS`; proof tests 3/3 + 4/4. **Status: VERIFIED_WORKING** (as an algorithm). The critique's "uncompensated dirty write" objection to in-place writes is legitimate for irreversible I/O — local `sovereign_runtime.py` uses CoW two-phase commit instead. **Both positions are defensible; they solve different surfaces.**

## 3. "More agents" — the claim to reject
- **Meta-analysis (arXiv 2611.17610, Nov 2026):** 516 configurations, 9 studies, resource vector R (6 dims), PACE protocol. Against sample/budget-matched baselines: mean −0.042 accuracy; **multi-agent equals or falls below baseline in 74%** of 474 comparable contrasts; study means nonpositive in 8/9. Communication adds no information when evidence is shared ("no information gain under redundancy", Prop 3.1). Positive returns require **partitioned evidence, external verification, or error diversity**.
- **Kim et al. (Nature MI):** gains diminish with baseline competence, turning negative past ~45%.
- **AgendaFlow (ACL 2026):** structured meeting organization beats debate/diversity — gains come from *meeting design*, not agent count.

**Implication for this repo:** the 48-seat roster, 22-citizen daemon, and council round-tables have value as *structured roles + serialized narration*, not as an accuracy multiplier. Benchmark claims must be compute-matched (PACE) before being asserted. **Status: CLAIM UNSUPPORTED until a PACE-matched benchmark exists.**

## 4. Memory — the spec's design is well-aligned with 2026 literature
- **DPCM (ACL 2026):** System 1 daytime writer records doubly-linked `supersedes` chains; System 2 nighttime engine induces schemas. +5.20 on implicit cross-session inference; +10.5–17.9 points when history exceeds budget.
- **BMAM (arXiv 2601.20465):** episodic/semantic/salience/prefrontal specialization, hippocampus-inspired; 78.45% on LoCoMo. "Soul erosion" = the exact persona-drift failure this repo guards with read-only cards.
- **MemDuet (arXiv 2610.19928):** small model selects evidence (S1), large model verifies/updates (S2); 9.74× speedup, 73.91% output-token reduction.
- **Hyperbolic:** nested Poincare spaces (TechRxiv 2026) — note "empirical validation remains future work," so the 50× RAM claim is not established in literature either.
- **Local:** `poincare_metric_engine.py` is a 16-line stub; Ebbinghaus/SUPERSEDES appear in 6 files. **Status: DESIGN ALIGNED, IMPLEMENTATION PARTIAL.**

## 5. Dual-process / arbitration
- **JAIR survey (DOI 10.1613/jair.1.23727, Nov 2026):** arbitration is the decisive component — when to switch/escalate/abstain. Evaluation must include a matched hybrid *lacking calibrated arbitration*, or added complexity may not improve reliability.
- **Local:** SwiftSage/SRM described in spec; `independent_validator.py` and witness gates are the mechanical S2. **Status: PARTIAL.**

## What to build next (ranked by evidence strength)
1. **T1/T2 provenance tiers on receipts** (PCM/Hearsay) — tag every receipt by who wrote it; only T2 (separate process) counts as evidence. Highest-value, directly closes the MARS hole.
2. **Compute-matched benchmark (PACE)** before any comparative claim.
3. **CoW intent staging** for irreversible tools (critique's dirty-write fix; already in `sovereign_runtime.py`).
4. **Epitope/contrastive antibody with independent predicates** (`mbc_layer.py`) — already built, PoC-level.

## Honest limits
- No local benchmark data for 1.40× / 95.2–98.5% / 50× RAM / 18,432-D throughput claims — literature reports some of these figures for *other* systems; they are not this system's measurements.
- MTPO's A3 assumption is probabilistic; 5% misjudgment is reported even by its authors.
- This brief does not certify the whole architecture — it maps claims to evidence and marks the gaps.
