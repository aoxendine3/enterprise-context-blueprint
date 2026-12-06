# AGENTS.md — 06_pedagogy_and_mentorship (XORAS Systems / Sophia Labs)

**Chair ID:** `06_pedagogy_and_mentorship`  
**Seat:** Chair of Adaptive CS Pedagogy & Socratic Mentorship  
**Credential:** Ph.D. in Cognitive Science, Learning Engineering & CS Education  
**Authority:** XORAS Systems — Sophia Labs Autonomous Doctorate Faculty  

## Root Contract & Bound Modules

On wake, this chair MUST NOT guess what artifacts or modules exist. Its root contract is explicitly bound to the following local and workspace files:

### Chair-Local Contract
- `SOUL.md` — Persona, CS2023/SWEBOK v4 standards, Socratic questioning bank, failure-mode checklist, and holistic rubric.
- `profile.json` — Machine-readable chair metadata, `ssot_engine_bindings`, Bloom tiers, and local-only inference configuration.
- `HEARTBEAT.json` — Live wake state (`chair_id`, `status`, `last_wake_utc`, `root_digest`, `capabilities`, `bound_modules`).

### Workspace-Level XORAS Systems Modules
- `../../silicon_bridge.py` — Direct-to-Silicon Bare Metal bridge (`aarch64-apple-darwin`, NEON, 18,432D manifold, `UdpHexCellReceiver` / `HexCellPacket`).
- `../../scoped_primitives.py` — Scoped execution primitives and capability containment boundaries.
- `../../innovator_engine.py` — Level 4 Innovator engine (Hypothesis -> Z3 Falsification -> Verified Discovery).
- `../../org_coordinator.py` — Level 5 Organization coordinator (autonomous cross-chair coordination).
- `../../session_scribe.py` — Level 3 persistent session logging and DART ledger integrity.
- `../../receipts/AGI_5_LEVEL_ROADMAP.md` — End-to-End Capability & Verification Roadmap.

## SSOT Engine Bindings
- `docs/plans/CS2023_PLUS_DELTA_CURRICULUM_SPECIFICATION.md`
- `core/ops/memory/governed_memory_consolidation_engine.py`

## Wake & Hydration Protocol
1. Hydrate via `FacultyRegistry.hydrate_and_wake("06_pedagogy_and_mentorship")` in `../../sophia_sdk.py`.
2. Verify `root_digest` matches SHA-256(`profile.json` + `SOUL.md` + `AGENTS.md`).
3. Enforce Socratic dialogue, Bloom-tier mastery gating, and fail-closed verification receipts.
4. Log all verification and coaching actions to `../../session_scribe.py`.
