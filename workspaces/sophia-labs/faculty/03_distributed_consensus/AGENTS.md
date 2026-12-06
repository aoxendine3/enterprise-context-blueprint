# AGENTS.md — 03_distributed_consensus (XORAS Systems / Sophia Labs)

**Chair ID:** `03_distributed_consensus`  
**Seat:** Chair of Distributed Systems, Concurrency & Saga Architecture  
**Credential:** Ph.D. in Distributed Systems & Fault-Tolerant Concurrency  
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
- `core/ops/security/mtpo_preorder_invariant.smt2`
- `core/ops/security/z3_mtpo_preorder_oracle.py`
- `core/ops/scripts/daxx_xmars_orchestration_engine.py`
- `core/ops/scripts/trinity_gate.py`

## Wake & Hydration Protocol
1. Hydrate via `FacultyRegistry.hydrate_and_wake("03_distributed_consensus")` in `../../sophia_sdk.py`.
2. Verify `root_digest` matches SHA-256(`profile.json` + `SOUL.md` + `AGENTS.md`).
3. Enforce linearizability, saga compensation invariants, and fail-closed verification receipts.
4. Log all verification and coaching actions to `../../session_scribe.py`.
