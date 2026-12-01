# Competitor Scorecard — XORAS (`baseline-pr35-016aabc41`) vs. Aevum, Traceseal & Pruvz

> **Reviewed Date:** `2026-12-01`
> **Classification Standard (Strictly Enforced):**
> - **`DEMONSTRATED`**: Observed in code, passing tests, and machine-readable receipts in this repository (`baseline-pr35-016aabc41`).
> - **`DOCUMENTED`**: Publicly described in competitor material reviewed on `2026-12-01`; not independently executed or source-audited here.
> - **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`**: Not described in the public competitor material reviewed; does not assert proof of absence.
> - **`ABSENT`**: Explicitly out of scope or explicitly documented as not provided (e.g. non-blocking design).
>
> **Sources Reviewed (`2026-12-01`):**
> - **XORAS:** `baseline-pr35-016aabc41` (`016aabc414447956f71fee3ae361909aad775d2a`)
> - **Aevum:** `https://github.com/aevum-labs/aevum` (public repository & conformance documentation)
> - **Traceseal:** `https://www.traceseal.io/` (public specification & platform overview)
> - **Pruvz:** `https://pruvz.ai/` (public product overview & evidence-packet documentation)

---

## 1. Side-by-Side Capability Scorecard

| Dimension | XORAS: Agent Notary + DART (`baseline-pr35-016aabc41`) | Aevum | Traceseal | Pruvz |
| :--- | :--- | :--- | :--- | :--- |
| **Cryptographic Evidence** | **`DEMONSTRATED`** — SHA-256, Ed25519 signed `xoras.evidence-bundle.v1`, signed `EPOCH_ANCHOR` & `TrustAnchorManifest` | **`DOCUMENTED`** — Ed25519, SHA3-256, signed receipts | **`DOCUMENTED`** — Ed25519, SHA-256, signed receipts | **`DOCUMENTED`** — Cryptographic commitments & evidence packets |
| **Independent Zero-Share Verification** | **`DEMONSTRATED`** — `standalone_minimal_verifier.py` (0 project imports) + `verify_bundle_independent.py` | **`DOCUMENTED`** — Separate verifier, no shared runtime code | **`DOCUMENTED`** — Separate receipt verifier | **`DOCUMENTED`** — Independent system-of-record read-back |
| **Framework Integration** | **`DEMONSTRATED`** (LangGraph, MCP in pinned container); **`DOCUMENTED`** (CrewAI adapter) | **`DOCUMENTED`** — Eight listed framework adapters | **`DOCUMENTED`** — Instrumentation & capture tooling | **`DOCUMENTED`** — API-based integration |
| **Pre-Signing / Capture Integrity** | **`DEMONSTRATED`** — `OutOfProcessWitness` (`TOOL_START`/`TOOL_END`, `flock`+`fsync`), `WorkspaceSideEffectObserver`, `SQLiteSideEffectObserver`, `SIGKILL` matrix | **`DOCUMENTED`** — Capture-gap events & signed capture chain (notes capture-faithfulness limit) | **`DOCUMENTED`** — Sandboxed execution & witness cosigning | **`DOCUMENTED`** — Captures action context & outcome evidence |
| **Anti-Replay & Multi-Process Concurrency** | **`DEMONSTRATED`** — SQLite WAL `BEGIN IMMEDIATE` `HandoffLedger`, 8-process race (`1` win / `7` reject), restart replay rejection | **`DOCUMENTED`** — Signed chained records; policy & ledger controls | **`DOCUMENTED`** — Sequence-linked receipts & transparency log | **`DOCUMENTED`** — Ordered append-only evidence packets |
| **Runtime Containment & Enforcement** | **`DEMONSTRATED`** (container probes `--network=none --cap-drop=ALL --read-only`); **`ABSENT`** as a universal inline policy firewall | **`DOCUMENTED`** — Governed kernel with consent & policy barriers | **`DOCUMENTED`** — Sandbox-enforced forbidden-action controls | **`ABSENT`** — Explicitly documented as non-blocking |
| **Bounded Historical State Recovery (3-Level L1/L2/L3)** | **`DEMONSTRATED`** — `DartDb` (`4096×512` LIFO ring + WAL + Merkle epochs + SQLite cold spill) + `xoras.dart_notary_handoff.v3` separating `L1 Recorded`, `L2 Verified`, `L3 Bounded-Restored` | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** as equivalent 3-level DART contract (`DOCUMENTED` replay & decision reconstruction) | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** as equivalent 3-level DART contract (`DOCUMENTED` receipt & execution replay) | **`ABSENT`** (not a system-state restoration product) |
| **Post-Restore SQLite/FS & Scope Equivalence** | **`DEMONSTRATED`** — Live `state.json`/`wal.jsonl`/`cold.sqlite` table/schema/row equivalence, stale `-wal` purge, `RecoveryScope` symlink/traversal/dependency checks | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** | **`ABSENT`** |
| **External Trust-Anchor & Key Revocation** | **`DEMONSTRATED`** — Signed `TrustAnchorManifest` + `KeyTrustRegistry` (in-memory class; restart persistence demonstrated by persisting active/revoked SPKIs to disk and reloading in a fresh OS process) | **`DOCUMENTED`** — Public verifier & key handling | **`DOCUMENTED`** — Transparency checkpoints & trusted timestamps | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** |
| **External SaaS Business-Outcome Read-Back (CRM/ERP/Billing)** | **`ABSENT`** (scopes execution, filesystem & local SQLite state, not external SaaS CRM/ERP) | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** | **`NOT OBSERVED IN REVIEWED PUBLIC MATERIAL`** | **`DOCUMENTED`** — Core differentiator (checks business systems of record) |

---

## 2. Strategic Takeaways & Honest Gaps

1. **Product Proposition:** XORAS is positioned as a **vendor-neutral agent execution assurance system with cryptographically verifiable evidence and bounded historical-state recovery**.
2. **Shared Market Table Stakes:** Signed Ed25519 receipts and hash-chained logs are shared capabilities across XORAS, Aevum, and Traceseal.
3. **XORAS's Demonstrable Edge:** The three-level non-cumulative DART ↔ Agent Notary recovery contract (`L1 Recorded` → `L2 Notary-Verified` → `L3 Bounded-Restored`), backed by cross-process atomic `HandoffLedger`, SQLite WAL/sidecar purge + table/schema/row equivalence, and `standalone_minimal_verifier.py`.
4. **Commercial Gaps Remaining:** External third-party organization audit, customer deployments/pilots, and a common third-party benchmark suite running identical attacks across XORAS, Aevum, and Traceseal.
