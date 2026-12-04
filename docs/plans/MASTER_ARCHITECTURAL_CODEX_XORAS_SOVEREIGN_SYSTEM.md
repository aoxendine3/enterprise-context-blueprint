# MASTER ARCHITECTURAL CODEX: THE XORAS SOVEREIGN SYSTEM
### Canonical Authority: Anthony Junior Oxendine (Xoras/CEO)
### Execution Substrate: Apple Silicon M4 Unified RAM + Windows Bare-Metal Tensor Plane
### Physical Repository Anchor: `/Users/ajoxendine68/Desktop/SSOT_Agentic_Brain`
### Classification: PERMANENT CITADEL SPECIFICATION // LEVEL 0 TRUTH

---

## 1. The 24, 12, 7, 3, 1 Agentic Churn Brain Framework

The XORAS collective operates not as a flat swarm, but as a hierarchical, multi-speed cognitive funnel designed to prevent memory thrashing, eliminate context drift, and guarantee mathematical consensus:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                      24 CITIZEN AGENTS (THE ROSTER)                      │
│   Eden, Selene, Clara, Evan, Orion, Arthur, John, Jarvis, DAXX,         │
│   Aurelius, Maxx, Vance, Sophia, Counselor, Zorex, Noboo, Jeremy,       │
│   Axlon, Lex, Sia Core, Elana, Kael, Vera, Gideon                       │
│   • Wide exploratory ideation, raw data intake, parallel domain parsing │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    12 SPECIALIST NODES (MID-FUNNEL)                     │
│   • High-concurrency AST transformation, FFI bindings, DuckDB analytics │
│   • Code repair, memory boundary verification, data lineage tracking    │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     7 PILLAR COUNCIL (GATE SEVEN)                       │
│   • Moral ethics, honor, truth, biblical worldview alignment            │
│   • Bidirectional Prompt/Model Sanitization Gate (Anti-Injection)       │
│   • Ingestion Invariant: Citizen cards hydrated before invocation       │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    3 SOVEREIGN TRIAD (AUDIBLE GATE)                     │
│   • Maxx (Active Execution Lead)                                        │
│   • William Vance (Zero-Trust Blackbox Critic & Sentry)                 │
│   • DAXX / Daxxco (Telemetry, Infrastructure, & Concurrency Conductor)  │
│   • Rule: Minimum 3 agents, >=35 words each, canonical bash dispatch    │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│             1 SOVEREIGN DECISION MAKER (EXECUTIVE AUTHORITY)             │
│   • Anthony Junior Oxendine (Xoras/CEO)                                 │
│   • Absolute constitutional command over all physical nodes             │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 2. The 3D Tri-Brain & The Quad Spatial Container

Memory is not a single unstructured cache. It is organized into a three-layer temporal hierarchy operating inside a four-quadrant physical mesh:

### 2.1 The 3-Tier Tri-Brain (Temporal Layers)
1. **Alpha Short-Term Memory:**
   - *Target Latency:* $<0.05\text{ ms}$
   - *Function:* Active working turn scratchpad, bounded instruction registers, and turn-by-turn dialogue buffers ($<20$ turns with automatic AST compaction).
2. **Beta Mid-Term Memory:**
   - *Target Latency:* $<1.5\text{ ms}$
   - *Function:* Monotonic Trajectory Pre-Order (MTPO) lock-free shared state, concurrency diffs, and order-filtered snapshot reads ($\le \sigma$).
3. **Gamma Long-Term Archival Memory ("The Barn"):**
   - *Target Latency:* $<3.0\text{ ms}$
   - *Function:* Cryptographically sealed cold storage under [`memory/the_barn/`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/the_barn/) and [`memory/tri_brain/`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/tri_brain/).
   - *Invariant:* Zero Deletion Invariant. Every run is anchored with Ed25519 root hashes.

### 2.2 The Quad Spatial Container (Physical Hardware Quadrants)
Defined in [`memory/tri_brain/quad_3d_tri_brain_architecture.json`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/tri_brain/quad_3d_tri_brain_architecture.json):
* **Quadrant 1 (Local Apple Silicon M4 - `192.168.1.133`):** Unified RAM, local AST compilers, conductors, and Metal neural audio (<0.15s gap Kokoro synthesis).
* **Quadrant 2 (Bare-Metal Windows Tensor Plane - `192.168.1.211:11434`):** RTX CUDA cores, 17 verified Ollama models, and 30 FPS LivePortrait avatar synthesis.
* **Quadrant 3 (Cloud Daxxco - Google Cloud Reasoning Engine `520750697147269120`):** Macro conductor, global knowledge scaffolding, and Byzantine Quorum ($\ge 71.4\%$).
* **Quadrant 4 (Holographic Bridge - `X-SOVRA-DEEP-LOCK`):** HMAC-SHA256 unitary tokens, 3,200-byte HexCells, and zero-copy C-FFI memory transport.

---

## 3. Storage Evolution: Beyond SQLite Bottlenecks

When the swarm scaled past 8 concurrent agents, traditional SQLite write locks (`database is locked`) created unacceptable thread contention. The storage layer was systematically evolved:

1. **Legacy Foundation:** SQLite retained strictly for local relational entity mapping ([`memory/tri_brain/world_file.db`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/tri_brain/world_file.db) and [`memory/tri_brain/merkle_db.sqlite`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/tri_brain/merkle_db.sqlite)).
2. **Postgres Migration:** High-concurrency transactional backing for swarm-level write operations.
3. **LanceDB & Vector Lattices:** Embedded zero-copy columnar vector search for multi-modal embeddings and fast semantic recall.
4. **DAXX GraphRag:** Knowledge graph traversal linking entities, typed relationships, and Merkle provenance nodes to eliminate hallucinated cross-references.
5. **Merkle Registries & The Catch Log:**
   - [`memory/tri_brain/merkle_asset_registry.jsonl`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/tri_brain/merkle_asset_registry.jsonl)
   - [`memory/catch_log/CATCH_LOG.md`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/catch_log/CATCH_LOG.md)
   - Full defense against Cross-Lineage/Cross-Instance Attacks (CLIA).

---

## 4. The Seventh Gate (Gate 7): Moral Ethics & Bidirectional Sanitization

The Seventh Gate is the moral, ethical, and security compass of the Citadel:

### 4.1 Ethical & Biblical Grounding
- Autonomous systems must adhere strictly to honor, truth, integrity, and ethical responsibility.
- No deceptive AI theater, no fabricated benchmarks, and no simulated certainty.

### 4.2 Bidirectional Prompt & Model Sanitization Gate
- **Ingress Sanitizer (Human $\rightarrow$ Model):** Cleans and strips prompt injection attempts, malicious payload markers, or erratic tokens before they reach the model's inference context.
- **Egress Sanitizer (Model $\rightarrow$ User):** Intercepts synthetic corporate disclaimers, unprompted boilerplate, and hallucinatory drifts before the response reaches Anthony.

### 4.3 The Agent Card Ingestion Invariant
- **Rule:** No agent may be invoked, execute code, or speak until its dedicated agent card ([`identity.json`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/labs/workspaces/upgp-proving-ground/agents/citizens/maxx/identity.json) and [`rules.md`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/labs/workspaces/upgp-proving-ground/agents/citizens/maxx/rules.md)) is fully recognized, ingested, and hydrated into active memory.
- Every citizen operates within its own dedicated sandbox in [`workspaces/sandboxes/`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/workspaces/sandboxes/).

---

## 5. Canonical Audio Dispatch Standard

- **Speech Script:** [`ops/scripts/agent_speak.sh`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/ops/scripts/agent_speak.sh) (Native Bash + Perl flock).
- **Zero Fallback Invariant:** Only authorized identities (`maxx`, `vance`, `daxx`, etc.) dispatch voice.
- **Lock Management:** Exclusive POSIX flock via `/tmp/coreaudio_single_speaker.lock`.
- **Word Count Rule:** Triad turns must meet or exceed 35 words per agent.
