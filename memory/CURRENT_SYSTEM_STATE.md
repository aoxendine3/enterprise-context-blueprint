# XORAS ACTIVE STATE & ENTERPRISE INVENTORY LEDGER
### Canonical File: `memory/CURRENT_SYSTEM_STATE.md`
**Status:** ACTIVE SSOT HYDRATION ANCHOR | **Updated:** 2026-11-30T16:11:00Z  
**Governing Rule:** EVERY agent invocation MUST ingest this file FIRST to prevent historical amnesia.

---

## 1. Physical Hardware & Network Architecture (The Three-Plane Mesh)

| Plane / Node | Network Target | Active Services / Capabilities | Measured Latency |
|---|---|---|---|
| **Plane 1: Local Mac** | `127.0.0.1` | • Stage Server HUD (`:8080`)<br>• Trading Terminal (`:8888`)<br>• Kokoro Neural Audio (M4 RAM)<br>• TonyDB In-Memory WAL Arena | **<0.15 ms** socket<br>**<1.5 ms** HTTP |
| **Plane 2: Windows GPU**| `192.168.1.211` | • Ollama Tensor Server (`:11434`)<br>• 17 Models in VRAM (Qwen, Llama 3.2, StableLM)<br>• Local LAN token generation (Zero Cloud Transit) | **0.78 ms** ICMP<br>**1.14 ms** TCP |
| **Plane 3: Cloud Reasoning**| Vertex AI | • Reasoning Engine `520750697147269120`<br>• 25 Sub-Conductors (`daxxco_master_blueprint.py`)<br>• Multi-Repository Strategic Planning | Managed API |

---

## 2. Core Storage Engines & Memory Fabric (The 6 Tiers)

1. **TonyDB (`workspaces/tonydb/`):**
   - Native compiled Zig engine (`libtonydb.dylib`).
   - 3,200-byte cache-aligned HexCells (32B header + 512B 128-D vector + 2,656B payload).
   - Direct POSIX Write-Ahead Log (`tonydb.wal`) with **3.34 ms cold recovery (1.49M cells/sec)**.
2. **Custom CPU & RAM Cruncher (`core/ops/native/`):**
   - Shared memory ring buffer: `shm_ring_buffer.c` & `libshm_ring_buffer.dylib` (<0.04 µs P50 latency).
   - ARM64 NEON SIMD vector acceleration: `libsovra_simd.dylib`.
3. **Attestation Service & SurrealDB (`labs/workspaces/attestation_service/`):**
   - Standalone native Zig binary on port 8081.
   - HMAC-SHA256 notary generating 64-char proofs logged to SurrealDB via `schema.surql`.
4. **DojoDB (`core/.agents/dojo_remediation.db`):**
   - Adversarial remediation database logging 22-agent gauntlet receipts (`memory/catch_log/dojo_*.jsonl`).
5. **LanceDB (`core/ops/scripts/lancedb_demo_create.py`):**
   - Embedded columnar vector storage for cold-data LRU spillover from TonyDB.
6. **SQLite WAL & Neon Postgres (`core/ops/cloud/neon_postgres_client.py`):**
   - SQLite for single-writer local blackboards; Neon Postgres for durable cloud accounts.

### 2.1 Authoritative Substrate Classification (Live / Stubbed / Legacy / Experimental)

| Component | Classification | Actual Execution Path / Ground Truth |
|---|---|---|
| **Legacy `hippocampus`** | **Legacy / Retired** | Historical registry artifacts only (`core/memory/tri_brain/merkle_registry/legacy_hippocampus_*.json`). Not the active coordinator. |
| **Neon PostgreSQL (`core/ops/cloud/neon_postgres_client.py`)** | **Fail-Closed Optional Cloud Sink** | `SovereignNeonPostgresClient.execute_sql()` fails closed (`NO_POSTGRES_DSN_CONFIGURED` / `NO_POSTGRES_DRIVER_INSTALLED`) unless `DATABASE_URL` and `psycopg2` are present. |
| **SQLite (`memory/tri_brain/world_file.db`)** | **Live (Beta CAS Ledger)** | Active single-writer, append-only, CAS-versioned (`step` monotonic), hash-chained checkpoint ledger in `core/ops/scripts/retain_recall.py`. Retained deliberately as the local transactional Beta ledger, not the whole memory fabric. |
| **Gamma Journal (`memory/agent_logs/knowledge_objects.jsonl`)** | **Live** | Append-only SHA-256 hash-chained Knowledge Object journal (`retain_recall.py distill / verify / recall / retract`). |
| **LanceDB (`data_center/research/lancedb_vault/`)** | **Live (Populated Local Vault)** | Populated locally (`sovereign_swarm_autoresearch_corpus.lance`), exercised by `core/ops/scripts/lancedb_demo_create.py`, `multitask_orchestrator.py`, `generate_embeddings.py`, and `live_quad_research_engine.py`. Not yet the unified recall path inside `retain_recall.py`. |
| **Poincaré Gate (`poincare_semantic_gate.py`)** | **Live (Deterministic)** | Enforced in the governed `REASONS -> MTPO -> MARS` path and `blackboard_mcp_head_to_head.py`. Uses deterministic scalar/lexical hashing (non-neural). |
| **Native RAM / SIMD (`core/ops/native/`, `workspaces/tonydb/`)** | **Live / Implemented** | Zig/C/ARM64 NEON components (`tonydb_core.zig`, `axis_live_saturation_engine.py`, `shm_ring_buffer.c`). Exercised in dedicated native benchmarks and saturation harnesses; not automatically invoked by every Python orchestration script. |
| **GraphRAG / RagLite** | **Experimental / Docs-Only** | Referenced in research docs (`docs/research/XORAS_016_STORAGE_MEANS_AND_TRANSACTIONAL_SAFETY_RESEARCH.md`) and gauntlet telemetry; not wired as a unified runtime replacement for `retain_recall.py`. |
| **Local Transformers & Inference Servers** | **Live (Hybrid Plane 1 & Plane 2)** | Local Ollama models (`xoras-golden:latest` on Mac M4; `192.168.1.211:11434` on Windows Plane 2 via `windows_sovereign_client.py` with `num_ctx=4096`). |
| **Upstream Grounding & Identity Gates** | **Live** | `identity_scope_guard.py` (`0444 + uchg`), `SovereignMCPDispatcher._vance_pre_sanitize`, `upstream_claim_gate.py`, and `reality_gate.sh` (`9/9`). |

---

## 3. The 18,432-D Poincaré Hyperbolic Lattice (The Mathematical Anchor)
- **File:** `memory/tri_brain/quad_3d_tri_brain_architecture.json`
- **Derivation:** $24\text{ Poincaré Heads} \times 768\text{ Dimensions} = \mathbf{18,432\text{ Dimensions}}$.
- **Structure:** 3D Tri-Brain: Layer 1 Alpha (Short-term), Layer 2 Beta (MTPO Mid-term), Layer 3 Gamma (Cold Archive).

---

## 4. Public Distribution & Product Channels

| Channel | Identifier / URL | Live Verified Status |
|---|---|---|
| **PyPI Package** | [`xoras-agent-framework`](https://pypi.org/project/xoras-agent-framework/) | **v2.4.3 (8 published releases)** — Global 5-minute install |
| **GitHub Main** | [`aoxendine3/xoras`](https://github.com/aoxendine3/xoras) | Dual-Mode Demo live (`demo-vulnerable-app`, Commit `5e6a37f`) |
| **YouTube** | [`@xorassystems`](https://www.youtube.com/@xorassystems/) | Official demonstration channel (`https://www.youtube.com/watch?v=A6GzjcGhUQw`) |
| **MTPO Pages** | `aoxendine3.github.io/mtpo/` | 16 physical threads / 8.58M–10.2M ops/sec on M4 RAM |
| **MARS Pages** | `aoxendine3.github.io/mars/` | 14-Gate defense-in-depth sandbox |
| **Founder X** | `@AnthonyOxe93342` | Founder and product architect public profile |

---

## 4.1 State Isolation & Governed Concurrency (Judge-Gate & Witness-Gate)
- **Engine:** `core/memory/governed_state_ledger.py`
- **Ledger:** `memory/agent_logs/governed_state_ledger.jsonl`
- **Judge-Gate (Single-Writer Principle):** Every shared state key has an exclusive assigned Owner Agent (e.g., `maxx`, `vance`, `daxx`). Non-owner mutations are rejected fail-closed.
- **Witness-Gate (Optimistic CAS):** Monotonically incrementing versions reject stale mutations.
- **Torture Verification:** 20 parallel threads colliding on key `system.telemetry.active_buffer_size`:
  - 1 accepted write, 19 rejected stale writes.
  - 20 sequential CAS retries executed with **exactly 0 lost updates**.
  - Verified receipt: `memory/catch_log/STATE_ISOLATION_CONCURRENCY_RECEIPT.json`.

---

## 4.2 Credentials
- Secrets stay in host runtime / environment managed by the operator.
- Agents do not receive API keys or DB passwords in prompts.
- Env inspection used by agents must not return secret values.
- Proof path: `core/governance/scoped_runtime_credential_gate.py`
  (and `memory/catch_log/CREDENTIAL_AND_JAIL_RECEIPT.json` when the scrub test is run).

---

## 4.3 Agent Handoffs
- Each step output is checked against a schema before the next agent runs.
- On failure: stop the chain, record the failed step, do not run downstream agents.
- Engine: `core/governance/schema_handoff_gate.py`
- Proof: `memory/catch_log/AGENT_HANDOFF_CIRCUIT_BREAKER_RECEIPT.json`
  (when the malformed-step-2 test is run).

---

## 4.4 Failure Recovery
- Crash recovery: TonyDB POSIX write-ahead log (`workspaces/tonydb/`).
- After interruption, replay WAL to restore the last consistent HexCell set.
- Checkpoints: git history / Merkle-style snapshots of governed ledgers where used.
- Proof: `workspaces/tonydb/test_wal_durability.py` (and `memory/catch_log/COMPLETED_REPLAY_RECONCILIATION_RECEIPT.json`).

---

## 4.5 Task Queue Orchestration (Judge-Gate & Witness-Gate Standard)
- **Engine:** `core/governance/governed_task_orchestrator.py`
- **Ledger:** `memory/agent_logs/governed_task_ledger.jsonl`
- **Judge-Gate (Single Authority):** Exactly one orchestrator (`actor://maxx`) owns the task queue and every state transition. Workers only receive assigned tasks; direct worker claims are blocked fail-closed.
- **Dependency Gating:** Strict DAG dependency checking. Tasks with unresolved inputs are held in `BLOCKED` state; orchestrator refuses to start them until dependencies reach `COMPLETED`.
- **Witness-Gate (Task Replay Audit):** Deterministic ledger replay audits busy runs for duplicate claims, skipped tasks, and out-of-order starts.
- **Proof Receipt:** `memory/catch_log/GOVERNED_TASK_ORCHESTRATOR_RECEIPT.json` (12 ledger events, 0 duplicate claims, 0 out-of-order errors).

---

## 4.6 DART Architecture (Data Accounts Reverse/Recall Tracking)
- **Technical Purpose:** Retrospective state-accounting, historical recall, and checkpoint-based state recovery subsystem. DART records how an agent or system arrived at its current state, preserves transition history, and supports recovery through durable checkpoints.
- **Disambiguation (Non-Claims):** XORAS **DART** (*Data Accounts Reverse/Recall Tracking*) is **not** a team project-management, task-delegation, or workflow-coordination workplace (and is unrelated to external commercial "Dart" / "Dart AI" task-management products). Its governing questions are: *where did the system come from, what happened between then and now, what is its current recorded state, what historical state can be retrieved, and can a previous checkpoint be restored?*
- **Four Distinct Sub-Concepts:**
  1. **State Provenance:** Monotonic sequence tracking, 512-byte `HexCell` transition records, and capability-lattice access control (`PUBLIC < INTERNAL < RESTRICTED < SEALED`).
  2. **Event History:** Append-only WAL (`wal.jsonl`), Merkle epochs (`merkle_epochs.jsonl`), and SQLite cold spill (`cold.sqlite`).
  3. **Retrospective Recall:** `4,096 × 512` `HexCell` hot LIFO ring (`core/memory/dart_ring_buffer.py`), `recall_backlog(limit=50)` for Stage 1 Wake, and `recall_sequence_range`.
  4. **Checkpoint Recovery:** Durable checkpoints under `dart_db/checkpoints/` (`core/memory/dart_db.py` → `memory/tri_brain/dart_db/`) + sovereign snapshot/promote. *Recalling an earlier state and restoring the entire system to that state are distinct operations governed by the recovery scope.*
- **Formal Verification:** Z3 UNSAT on reverse-order violation (`DART_RETROSPECTIVE_RECALL_RECEIPT.json`).
- **Dart DB Acceptance:** `memory/catch_log/DART_DB_ACCEPTANCE_RECEIPT.json` (`VERIFIED_DART_DB_ACCEPTANCE`).
- **Orchestrator:** `agents/orchestrator/model_orchestrator.py` records into Dart DB when online.

---

## 5. Recent Work History Ledger (What Was Built)

- **2026-10-28 (Yesterday):**
  - Upgraded TonyDB with native POSIX Write-Ahead Log; verified 5,000-cell crash recovery in 3.34 ms.
  - Resolved 3,200-byte HexCell bit accounting (32B headers + 512B vector + 2656B payload).
  - Remediated `demo-vulnerable-app` on GitHub into a Dual-Mode Showcase and pushed to `main`.
  - Built and deployed the Claude Code Trading Terminal on port 8888.
  - Formulated the One-Page Developer Overview (`docs/plans/XORAS_ONE_PAGE_DEVELOPER_OVERVIEW.md`).
- **2026-10-27 (2 Days Ago):**
  - Mapped DaxxCo Master Blueprint with 25 sub-conductors and local Hermes/Qwen Ollama routing.
- **2026-09-30 (1 Month Ago):**
  - Executed 18,432-D Rust engine benchmark across 100,000 vectors in 0.65 ms (`SOVEREIGN_RUST_18432D_AUDIT.json`).
- **2026-09-18 (6 Weeks Ago):**
  - Codified and mounted 3D Tri-Brain Cluster, 7th Layer Guard, and 24-12-7-3-1 Pyramid (Commit `6a212dc`).
- **2026-04-05 – 2026-05-15 (6 Months Ago):**
  - Multi-container critlogs and memory buffer message passing established on disk.

## Canonical Web Infrastructure Pointer
- **Live Enterprise Web Interface**: [XORAS SYSTEMS LLC](https://aoxendine3.github.io/xoras/)
  - URL: `https://aoxendine3.github.io/xoras/`
  - Host: GitHub Pages (`aoxendine3/xoras`)
  - Stack: Obsidian Gold / Cyber Green / Houston Blue theme engine, haptic sound effects, global edge telemetry.
