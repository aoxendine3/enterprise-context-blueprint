# Competitor Scorecard — XORAS (`baseline-pr35-016aabc41`) vs. Aevum, Traceseal & Pruvz

> **Classification Standard (Strictly Enforced):**
> - **`DEMONSTRATED`**: Observed in code, passing tests, and machine-readable receipts in this repository (`baseline-pr35-016aabc41`).
> - **`DOCUMENTED`**: Publicly described in competitor documentation/repositories; not independently executed or source-audited here.
> - **`UNVERIFIED`**: Claimed or implied without public reproducible proof observed.
> - **`ABSENT`**: Not present or explicitly out of scope in reviewed material.

---

## 1. Side-by-Side Capability Scorecard

| Capability | XORAS: Agent Notary + DART (`baseline-pr35-016aabc41`) | Aevum | Traceseal | Pruvz |
| :--- | :--- | :--- | :--- | :--- |
| **Cryptographic Evidence** | **`DEMONSTRATED`** — SHA-256, Ed25519 signed `xoras.evidence-bundle.v1`, signed `EPOCH_ANCHOR` & `TrustAnchorManifest` | **`DOCUMENTED`** — Ed25519, SHA3-256, signed receipts | **`DOCUMENTED`** — Ed25519, SHA-256, signed receipts | **`DOCUMENTED`** — Cryptographic commitments & evidence packets |
| **Independent Zero-Share Verification** | **`DEMONSTRATED`** — `standalone_minimal_verifier.py` (0 project imports) + `verify_bundle_independent.py` | **`DOCUMENTED`** — Separate verifier, no shared runtime code | **`DOCUMENTED`** — Separate receipt verifier | **`DOCUMENTED`** — Independent system-of-record read-back |
| **Framework Integration** | **`DEMONSTRATED`** (LangGraph, MCP in pinned container); **`DOCUMENTED`** (CrewAI adapter) | **`DOCUMENTED`** — Eight listed framework adapters | **`DOCUMENTED`** — Instrumentation & capture tooling | **`DOCUMENTED`** — API-based integration |
| **Pre-Signing / Capture Integrity** | **`DEMONSTRATED`** — `OutOfProcessWitness` (`TOOL_START`/`TOOL_END`, `flock`+`fsync`), `WorkspaceSideEffectObserver`, `SQLiteSideEffectObserver`, `SIGKILL` matrix | **`DOCUMENTED`** — Capture-gap events & signed capture chain (explicitly notes capture-faithfulness limit) | **`DOCUMENTED`** — Sandboxed execution & witness cosigning | **`DOCUMENTED`** — Captures action context & outcome evidence |
| **Anti-Replay & Multi-Process Concurrency** | **`DEMONSTRATED`** — SQLite WAL `BEGIN IMMEDIATE` `HandoffLedger`, 8-process race (`1` win / `7` reject), restart replay rejection | **`DOCUMENTED`** — Signed chained records; policy & ledger controls | **`DOCUMENTED`** — Sequence-linked receipts & transparency log | **`DOCUMENTED`** — Ordered append-only evidence packets |
| **Runtime Containment / Enforcement** | **`DEMONSTRATED`** (container probes `--network=none --cap-drop=ALL --read-only`); **`ABSENT`** as a universal inline policy firewall | **`DOCUMENTED`** — Governed kernel with consent & policy barriers | **`DOCUMENTED`** — Sandbox-enforced forbidden-action controls | **`ABSENT`** — Explicitly non-blocking |
| **Bounded Historical State Recovery (3-Level L1/L2/L3)** | **`DEMONSTRATED`** — `DartDb` (`4096×512` LIFO ring + WAL + Merkle epochs + SQLite cold spill) + `xoras.dart_notary_handoff.v3` separating `L1 Recorded`, `L2 Verified`, `L3 Bounded-Restored` | **`ABSENT`** as equivalent 3-level DART contract; **`DOCUMENTED`** replay & decision reconstruction | **`ABSENT`** as equivalent 3-level DART contract; **`DOCUMENTED`** receipt & execution replay | **`ABSENT`** (not a system-state restoration product) |
| **Post-Restore SQLite/WAL & Scope Equivalence** | **`DEMONSTRATED`** — Live `state.json`/`wal.jsonl`/`cold.sqlite` table/schema checks, stale `-wal` purge, `RecoveryScope` symlink/traversal/dependency checks | **`UNVERIFIED`** / **`ABSENT`** in reviewed material | **`UNVERIFIED`** / **`ABSENT`** in reviewed material | **`ABSENT`** |
| **External Trust-Anchor & Key Revocation** | **`DEMONSTRATED`** — `KeyTrustRegistry` (rotation + immediate revocation across restart), signed `TrustAnchorManifest`, Git history-rewrite/tag/shallow checks | **`DOCUMENTED`** — Public verifier & key handling | **`DOCUMENTED`** — Transparency checkpoints & trusted timestamps | **`UNVERIFIED`** |
| **Business-System Outcome Read-Back (CRM/ERP/Billing)** | **`ABSENT`** (scopes execution, filesystem & local SQLite state, not external SaaS CRM/ERP) | **`ABSENT`** / **`UNVERIFIED`** | **`ABSENT`** / **`UNVERIFIED`** | **`DOCUMENTED`** — Core differentiator (checks business systems of record) |

---

## 2. Strategic Takeaways & Honest Gaps

1. **Shared Market Table Stakes:** Signed Ed25519 receipts and hash-chained logs are shared capabilities across XORAS, Aevum, and Traceseal—never claim uniqueness on signed logs alone.
2. **XORAS's Demonstrable Edge:** The **three-level non-cumulative DART ↔ Agent Notary recovery contract (`L1 Recorded` → `L2 Notary-Verified` → `L3 Bounded-Restored`)**, backed by cross-process atomic `HandoffLedger`, SQLite WAL/sidecar purge + post-restore equivalence, and `standalone_minimal_verifier.py`.
3. **Adjacent Complement (Pruvz):** Pruvz targets external business-system read-back (CRM/ERP/billing), which XORAS does not cover.
4. **Commercial Gaps Remaining (`ABSENT` / `UNVERIFIED`):** External third-party organization audit, customer deployments/pilots, and a common third-party benchmark suite running identical attacks across XORAS, Aevum, and Traceseal.
