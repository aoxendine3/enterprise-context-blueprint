# Independently Verifiable Bounded Recovery for Stateful AI Agents

**Authors:** Anonymous Author(s)  
**Target Venue:** USENIX Conference on Secure Agentic-AI Systems (USENIX SAIS '27)  
**Track:** Systems Architecture, Formal Verification, and Verifiable Autonomous Agent Runtimes  
**Artifact Repository:** Anonymous Artifact Bundle (`https://anonymous.4open.science/r/dart-notary-placeholder`)  

---

## Abstract

Stateful AI agents increasingly mutate persistent files, SQLite databases, and structured memory across multi-step workflows. When a crash (`SIGKILL`), divergent write, or invalidation occurs, existing agent frameworks either delegate repair to probabilistic LLM retry loops or restore checkpoints without an independently verifiable contract proving that the restored disk state actually matches the attested historical state. Conversely, recent multi-agent concurrency and rollback systems—such as CoAgent, AC-Saga, and DeltaBox—focus on in-flight transaction scheduling or OS-level filesystem snapshots, rather than providing an external, zero-share cryptographic proof that a post-crash restoration satisfies its declared recovery scope.

We present a four-component stateful recovery architecture (**DART**: *Data Accounts Reverse/Recall Tracking*) coupled with an external cryptographic attestation and verification layer (**Agent Notary**). DART separates **historical state recall** from **bounded system restoration** through a three-level assurance contract: **L1** (*Recorded Historical State*), **L2** (*Verified Historical State* via signed Agent Notary witness/attestation bundles), and **L3** (*Successfully Restored State*, granted only after post-restore artifact digests, SQLite table schema/row-content equivalence, stale `-wal` sidecar removal, and monotonic anti-replay ledger advancement are independently confirmed). Cross-process replay and rollback attacks are blocked by an atomic `HandoffLedger`, while a zero-share `core/ops/scripts/standalone_minimal_verifier.py` and `TrustAnchorManifest` allow an offline auditor to verify the entire recovery chain without trusting the runtime's internal process state.

We pair this architecture with a capability lattice (`PUBLIC < INTERNAL < RESTRICTED < SEALED`) verified in Z3 (`unsat` on unauthorized egress paths), formal `QF_ALIA` Z3 and Lean 4 models for append-only log prefix preservation and keyed inverse recovery under compensability and non-interference preconditions (`unsat` on violation; `sat` counterexample for unlogged overwrites), and an application-level Python admission monitor (`core/ops/security/mtpo_state_monitor.py`). Across reproducible local evaluations, the recovery pipeline detects injected divergence and stale `-wal` sidecars prior to rollback (`HANDOFF_REJECTED`), recovers deterministically after `SIGKILL` (`-9`), mints a fresh post-restore Ed25519 attestation (`HANDOFF_VALID`, `L1–L3`), and passes zero-share verification (`STANDALONE_VERIFIED`).

---

## 1. Introduction

Autonomous agents operating on local or containerized workspaces no longer execute pure stateless tool calls; they maintain durable state across JSON state files, append-only Write-Ahead Logs (WALs), Merkle epochs, and relational SQLite stores. When such an agent crashes mid-execution or suffers state corruption, operators face three distinct failure modes:

1. **Conflating Recall with Restoration:** Retrieving an old memory entry from a log (recall) does not prove that the active workspace on disk—including SQLite tables and uncheckpointed `-wal` sidecar files—has been cleanly restored to that historical point.
2. **Stale Attestation Reuse:** A system that reuses a cryptographic attestation minted *before* a crash or rollback cannot prove that the *post-restore* workspace matches the checkpoint; an adversary or broken restore script could leave stale sidecars or divergent rows behind while presenting an old valid signature.
3. **Unbounded Side-Effect Claims & Replay:** Without an explicit recovery scope and an atomic anti-replay ledger, a buggy or compromised runtime can replay an older valid checkpoint (`sequence_number` rollback) or silently omit corrupted resources from verification.

### Contributions
This paper makes four concrete, empirically evaluated contributions:

1. **Three-Level Assurance & Bounded Recovery Contract (`L1 → L2 → L3`):** We formalize and implement a fail-closed handoff contract between a durable state substrate (DART) and a cryptographic witness/attestation layer (Agent Notary), with strict field ownership and explicit recovery scope enforcement (`DART_RECOVERY_OUTSIDE_SCOPE`, `RESTORATION_STATE_DIVERGENCE`, `RESTORATION_STALE_WAL_SIDECAR`).
2. **Cross-Process Anti-Replay & Zero-Share Offline Verification:** We implement an atomic `HandoffLedger` enforcing monotonic `sequence_number` and `epoch_index` progression across concurrent processes, paired with a standalone zero-share verifier (`core/ops/scripts/standalone_minimal_verifier.py`) and `TrustAnchorManifest` that validate Ed25519 signatures, SPKI key digests, and artifact hashes offline.
3. **Capability Lattice & Formal Abstract Log / Inverse-Recovery Models:** We verify non-egress containment for a four-tier capability lattice (`core/ops/security/cage_containment.smt2`, Z3 `unsat`) and provide `QF_ALIA` Z3 and Lean 4 (`v4.35.0`) proofs for append-only log prefix preservation (`agm_mtpo_monotonicity.smt2`, `Basic.lean`) and keyed state inverse recovery under explicit compensability and non-interference preconditions (`state_inverse_recovery.smt2`, `InverseRecovery.lean`).
4. **Reproducible End-to-End Crash & Persistence Evaluation:** We evaluate the contract under an 8-process concurrency race (`1` winner, `7` rejected), mid-rollback crash matrices, SQLite `-wal` sidecar purge checks, `SIGKILL` (`-9`) crash recovery, and SQLite WAL scaling (`wal_autocheckpoint=0`).

---

## 2. Background & Related Work

### 2.1 Concurrency, Compensation, and Checkpointing in Agent Systems
Several recent systems address deterministic concurrency control and rollback for AI agents:

* **CoAgent (Lyu et al., SJTU, 2026, [arXiv:2606.15376](https://arxiv.org/abs/2606.15376)):** CoAgent introduced **Monotonic Trajectory Pre-Order (MTPO)** concurrency control for multi-agent systems, assigning fixed serialization ranks $\sigma$, order-filtered snapshot reads, one-way advisory notifications $\nu$, and automatic framework-level rollback/reordering via pre-registered saga-style inverse actions (with the LLM invoked only to re-judge invalidated plan steps; note that the original authors' implementation is not public, and independent reproductions such as `gsoosk/CoAgent` reconstruct workloads from the paper).
  * *Similarities:* Our application-level admission monitor (`mtpo_state_monitor.py`) and trajectory framing adopt CoAgent's MTPO terminology, serialization-rank ordering ($\sigma$), and saga-style inverse compensation model.
  * *Differentiation:* Whereas CoAgent addresses **in-flight multi-agent concurrency scheduling**, our primary systems contribution addresses **post-crash independent verification (`L1 → L2 → L3`)**, **SQLite table/`-wal` sidecar restoration equivalence**, **cooperative `flock` + double-read TOCTOU fencing**, **cross-process `HandoffLedger` anti-replay**, and **zero-share offline attestation (`standalone_minimal_verifier.py`)**, alongside Z3 `QF_ALIA` proofs of abstract log prefix preservation and keyed inverse-recovery preconditions.
* **AC-Saga (Jadhav & More, NeurIPS 2026 AgenticOS):** Proposes recoverability-conditioned concurrency control for LLM agents sharing PostgreSQL state, using a deterministic, log-based compensation engine rather than LLM retry loops. AC-Saga targets transactional database concurrency; our DART + Agent Notary layer complements such transactional engines by producing detached, zero-share cryptographic proof that a workspace restore (across JSON, WAL, and SQLite files) matches a specific attested checkpoint.
* **DeltaBox (arXiv:2605.22781, 2026):** Provides millisecond-level OS/filesystem/process checkpoint and rollback (`DeltaFS` + `DeltaCR`/CRIU) for stateful agents. DeltaBox optimizes checkpoint/restore speed at the OS layer, whereas our system defines the cryptographic handoff contract, SQLite `-wal` sidecar hygiene, and offline `standalone_minimal_verifier.py` audit trail proving *what* was restored and *whether* it matches the attested state.
* **RAC (Perera et al., WSO2 / University of Stuttgart, ACM CAIS 2026):** Investigates log-based agent compensation (*Robust Agent Compensation*) in multi-step workflows, complementary to our zero-share post-restore verification contract.

### 2.2 Pre-Execution Verification, Trace Attestation, and Structured Workflows
* **RefineAct (Batole, Khomh & Rajan, ASE 2026):** Synthesizes Prolog knowledge bases for **pre-execution runtime precondition verification** of single-LLM-agent tool calls, reducing failure incidence from $77\%$ to $39\%$ across $144$ ToolEmu tasks. RefineAct constrains *which* tool actions are permitted before execution; our contract verifies *state integrity and bounded restoration* after execution or crashes.
* **VET Your Agent (Grigor, de Witt, Birnbach & Martinovic, ACM ASIA CCS 2026):** Addresses host-independent cryptographic attestation of agent execution traces against an untrusted infrastructure operator using Agent Identity Documents, TLS Web Proofs, TEE proxies, and zero-knowledge proofs. Our Agent Notary shares the goal of verifiable execution evidence, focusing specifically on **bounded historical state recovery (`L1–L3`)** and cross-process anti-replay for local/containerized state stores.
* **SPDD & REASONS Canvas (Zhang & Xia, Thoughtworks, April 2026):** Structured Prompt-Driven Development (SPDD) defines a version-controlled SDLC workflow and the REASONS Canvas (Requirements, Entities, Approach, Structure, Operations, Norms, Safeguards) for organizing engineering specifications. Our workspace tooling uses this canvas as an engineering specification format; it is not modeled inside our Lean 4 or Z3 proofs.

---

## 3. Architecture: DART, Agent Notary, and the `L1 → L2 → L3` Contract

### 3.1 DART Four-Component Substrate
DART (*Data Accounts Reverse/Recall Tracking*) organizes durable agent state into four distinct mechanisms:

1. **State Provenance:** Monotonic sequence numbers and `512`-byte structured records (`core/memory/dart_ring_buffer.py`) tagged with a four-level capability lattice (`PUBLIC < INTERNAL < RESTRICTED < SEALED`), where legacy untagged rows fail closed to `RESTRICTED`.
2. **Append-Only Event History:** An append-only Write-Ahead Log (`wal.jsonl`), Merkle epoch digests, and SQLite cold storage (`cold.sqlite` via `core/memory/dart_db.py`).
3. **Retrospective LIFO Recall:** Bounded reverse-order recall (`4,096`-cell hot ring via `recall_backlog()` and `recall_sequence_range()`) filtered by caller clearance.
4. **Bounded Checkpoint Recovery:** Durable checkpoint snapshots paired with explicit `recovery_scope` declarations. Crucially, *recalling* a historical record (`L1`) does **not** constitute *restoring* the workspace (`L3`).

### 3.2 Three-Level Assurance Contract (`L1 → L2 → L3`)
The handoff contract (`core/ops/notary/dart_notary_contract.py`) enforces strict field ownership (`FIELD_OWNERSHIP`) between DART (state/recovery fields: `transition_id`, `checkpoint_id`, `sequence_number`, `epoch_index`, `dart_merkle_root`, `wal_sha256`, `state_sha256`, `recorded_status`, `recovery_scope`, `restoration_outcome`, `restored_resources`) and Agent Notary (witness/attestation fields: `witness_log_sha256`, `witness_verdict`, `bundle_id`, `bundle_transition_id`, `bundle_sha256`, `signature_spki_sha256`, `notary_verdict`, `observed_assurance_levels`, `attestation_sig_hex`, `attestation_spki_sha256`):

* **L1 (`L1_RECORDED_HISTORICAL_STATE`):** Granted when DART records a valid checkpoint with consistent `sequence_number`, `epoch_index`, and Merkle/SHA-256 digests (`HANDOFF_VALID` even if Notary is absent).
* **L2 (`L2_VERIFIED_HISTORICAL_STATE`):** Granted only when an Agent Notary witness log and Ed25519-signed bundle bind to the exact `transition_id` and artifact digests without mismatch (`ARTIFACT_BINDING_MISMATCH` fails closed).
* **L3 (`L3_SUCCESSFULLY_RESTORED_STATE`):** Granted only when a fresh post-restore evaluation under `DartDb.state_fence()` (POSIX `flock` `LOCK_EX` + `RLock` fencing concurrent `DartDb.record()` mutations, paired with double-read SQLite TOCTOU observation) confirms:
  1. Every resource in `recovery_scope` is present and matches its checkpoint SHA-256 digest (`RESTORATION_STATE_DIVERGENCE` on mismatch; `DART_RECOVERY_OUTSIDE_SCOPE` if undeclared).
  2. SQLite cold storage satisfies table-schema and row-content equivalence (`RESTORATION_SQLITE_TABLE_DIVERGENCE` on mismatch; scope note: compares table definitions, row counts, and row-content digests, not indexes/triggers/views/all PRAGMAs).
  3. Any stale `cold.sqlite-wal` sidecar left by an unclean crash is purged (`RESTORATION_STALE_WAL_SIDECAR` if present).
  4. A fresh Ed25519 attestation is signed *after* restoration, and the `HandoffLedger` advances monotonically (`HANDOFF_REPLAY_DETECTED` or `HANDOFF_SEQUENCE_ROLLBACK` on reuse/rollback).

### 3.3 Application-Level Admission Monitor & Capability Lattice
To filter speculative mutations before disk commit, `core/ops/security/mtpo_state_monitor.py` implements `MTPOStateMonitor`, an **application-level Python admission monitor** (not hardware memory protection or kernel syscall isolation). `inspect_and_filter()` checks: (i) a quarantine circuit breaker (`circuit_breaker_tripped`), (ii) monotonic sequence ordering (`seq > parent_seq`), (iii) non-destructive contraction metadata (`inverse_delta` dict with `target_entry` and finite non-zero `delta` when `agent_rank <= target_rank`), and (iv) Python syntax well-formedness via `ast.parse()`. Actions pass with software tag `"0xBEAF0000"` or fail closed with `"0xDEAD0000"`.

Separately, DART's capability lattice is verified in Z3 (`core/ops/security/cage_containment.smt2`, `unsat`), establishing that no path in the modeled lattice delivers `SEALED` data to an egress-capable cell without a verified downgrade.

### 3.4 Threat Model & Key-Custody Boundary
We target crash-faults (`SIGKILL`), buggy or prompt-injected agent tool invocations, stale SQLite `-wal` sidecars, and cross-process checkpoint replay/rollback attempts (`sequence_number` regression or nonce reuse). We assume the underlying OS filesystem, SQLite `BEGIN IMMEDIATE` locking, and the Agent Notary Ed25519 signing key (`TrustAnchorManifest` / `KeyTrustRegistry`) are not compromised by a root-level host attacker. For offline auditors, `core/ops/scripts/standalone_minimal_verifier.py` verifies Ed25519 signatures, SPKI key digests, and restored artifact hashes using only the detached bundle and `TrustAnchorManifest`, without trusting the agent runtime's in-memory state.

---

## 4. Formal Verification Scope & Proofs

We separate what our formal artifacts **actually prove** from what they **do not model**.

### 4.1 Abstract Log Prefix Preservation (`agm_mtpo_monotonicity.smt2` & `Basic.lean`)
In Z3 `QF_ALIA` (`dist/sovereign_falsification_suite/agm_mtpo_monotonicity.smt2`), a trajectory is modeled as an integer-indexed array `H : (Array Int Int)` of length `n >= 0`. An expansion (`op = 1`) stores `d` at `n` (`n1 = n + 1`); a saga contraction (`op = 2`) appends `-H[k]` at `n` for `0 <= k < n` (`n1 = n + 1`). Using a symbolic witness index `i` (quantifier-free):

```smt2
(set-logic QF_ALIA)
; ...
(assert (=> (= op 1) (and (= H1 (store H n d))                 (= n1 (+ n 1)))))
(assert (=> (= op 2) (and (= H1 (store H n (- (select H k)))) (= n1 (+ n 1)))))

(declare-const i Int)
(assert (or (< n1 n)
            (and (>= i 0) (< i n) (distinct (select H1 i) (select H i)))))
(check-sat) ; expected: unsat
```

* **Z3 Result:** Returns `unsat` (from the array read-over-write axiom), whereas replacing append-only contraction with an in-place overwrite (`store H k 0`) returns `sat`.
* **Lean 4 (`MtpoMonotonicity/Basic.lean`):** Formalizes `(Int → Int) × Int`, `Step` (`Step.expand`, `Step.saga`), `Monotone`, `step_monotone`, and inductive `reaches_monotone`, plus `destructive_not_monotone` and `mutant_not_monotone` (with `#print axioms` auditing foundational axioms `['Quot.sound', 'propext']` only, and `check_lean.py` verifying non-vacuity via `sagaMutant`):

```lean
inductive Step : (Int → Int) × Int → (Int → Int) × Int → Prop
  | expand (H : Int → Int) (n d : Int) : Step (H, n) (store H n d, n + 1)
  | saga   (H : Int → Int) (n k : Int) : Step (H, n) (store H n (-(H k)), n + 1)
```

Because `Step` defines transitions via `store` at index `n` (without embedding `Monotone` as an axiom), `step_monotone` and `reaches_monotone` are non-tautological derivations from array read-over-write.
* **Explicit Scope Limit:** Both `core/ops/security/agm_mtpo_monotonicity.smt2` (identical to `dist/sovereign_falsification_suite/agm_mtpo_monotonicity.smt2`) and `dist/sovereign_falsification_suite/lean/MtpoMonotonicity/Basic.lean` model a **single-writer abstract integer log** (`Int → Int`). Neither Lean 4 nor Z3 models `L1 → L2 → L3` contract transitions, `HandoffLedger` SQLite `BEGIN IMMEDIATE` concurrency, cryptographic signatures, or OS crash semantics; those properties are verified empirically by the adversarial test suites in Section 5.2.

### 4.2 Keyed State-Transition & Inverse-Recovery Proof (`state_inverse_recovery.smt2`)
To prove actual **state recovery** beyond log-prefix preservation, `core/ops/security/state_inverse_recovery.smt2` (`QF_ALIA`) models a keyed state store `S0 : (Array Int Int)` alongside log `H`:
1. **Compensability:** Forward delta `d_k = H[k]` updates `S1 = store(S0, addr_k, S0[addr_k] + d_k)`.
2. **Non-Interference:** An intervening write `d_m` targets `addr_m != addr_k` (`S_mid = store(S1, addr_m, S1[addr_m] + d_m)`).
3. **Saga Inverse:** Appending `-H[k]` to `H` and applying `-H[k]` to `addr_k` yields `S_rec`.

Asserting that either `H` violates prefix-immutability at witness `i` or `S_rec[j] != S0[j]` for any non-interfering key `j != addr_m` returns **`unsat`** in Z3 `4.16.0`. Conversely, `core/ops/security/state_inverse_recovery_non_compensable_cex.smt2` models an unlogged destructive overwrite `S1 = store(S0, addr_k, c)` and returns **`sat`**, demonstrating that compensability is a required precondition. A companion Lean 4 formulation (`MtpoMonotonicity/InverseRecovery.lean`, proving `inverse_recovery_non_interfering` and `inverse_recovery_direct`) also compiles cleanly under Lean `v4.35.0` (`lake build MtpoMonotonicity.InverseRecovery`).

---

## 5. Evaluation

All metrics reported below are backed by committed receipts and runnable test suites in the repository.

### 5.1 Formal & Admission Verification
| Check | Artifact / Command | Expected | Observed |
| :--- | :--- | :---: | :---: |
| Abstract log monotonicity | `z3 -smt2 core/ops/security/agm_mtpo_monotonicity.smt2` | `unsat` | `unsat` (Z3 4.16.0) |
| Keyed inverse recovery (non-interfering) | `z3 -smt2 core/ops/security/state_inverse_recovery.smt2` | `unsat` | `unsat` (Z3 4.16.0) |
| Non-compensable overwrite counterexample | `z3 -smt2 core/ops/security/state_inverse_recovery_non_compensable_cex.smt2` | `sat` | `sat` (Z3 4.16.0) |
| Capability lattice non-egress | `z3 -smt2 core/ops/security/cage_containment.smt2` | `unsat` | `unsat` (Z3 4.16.0) |
| Lean 4 monotonicity & non-vacuity | `python3 dist/sovereign_falsification_suite/check_lean.py` | Pass | `VERDICT: PASS` (Lean v4.35.0) |
| Lean 4 inverse recovery | `lake build MtpoMonotonicity.InverseRecovery` | Pass | Build succeeded (Lean v4.35.0) |
| Application admission monitor | `python3 core/ops/security/mtpo_state_monitor.py` + `tests/test_tier5_adversarial_hardening.py` | Pass | `4/4` self-test, `10/10` pytest |

### 5.2 DART ↔ Agent Notary Persistence Gauntlet & `SIGKILL` Recovery
From `memory/catch_log/DART_NOTARY_PERSISTENCE_GAUNTLET_RECEIPT.json` and `memory/catch_log/DART_RECOVERY_DEMO_RECEIPT.json`:

1. **8-Process Concurrent Handoff Race:** 8 parallel processes compete on the same `HandoffLedger` nonce (`shared-race-nonce-001`). Exactly **1 winner** commits (`consumed_count: 1`, `min_sequence_number: 1`), **7 losers** are rejected, and a post-restart replay attempt returns `HANDOFF_REJECTED` (`HANDOFF_REPLAY_DETECTED:shared-race-nonce-001`).
2. **Crash Recovery Matrix:** Pre-rollback divergent state (`stage_a`) and a simulated mid-rollback crash (`stage_b`) both return `HANDOFF_REJECTED`; after completing restoration and restart (`stage_c`), the contract returns `HANDOFF_VALID` with `L1`, `L2`, and `L3`.
3. **End-to-End `SIGKILL` (`-9`) Demo (`test_dart_recovery_demo.py`):**
   * Pre-restore state after `SIGKILL` (`returncode: -9`) with a dirty `cold.sqlite-wal` sidecar is rejected (`HANDOFF_REJECTED`) with 5 explicit errors (`RESTORATION_STATE_DIVERGENCE:cold.sqlite`, `RESTORATION_SQLITE_TABLE_DIVERGENCE:cold.sqlite`, `RESTORATION_STALE_WAL_SIDECAR:cold.sqlite-wal`, `RESTORATION_STATE_DIVERGENCE:state.json`, `RESTORATION_STATE_DIVERGENCE:wal.jsonl`).
   * Post-restore rollback purges `cold.sqlite-wal` (`false`), restores SQLite table schema/row equivalence (`true`), mints a **fresh post-restore Ed25519 attestation**, achieves `L1–L3` (`HANDOFF_VALID`), and passes `core/ops/scripts/standalone_minimal_verifier.py` (`STANDALONE_VERIFIED`).
   * **Reproducible Pytest Suite (`18 passed`):** Executing `pytest` across `tests/test_dart_recovery_demo.py` (`5 passed`, covering cooperative `flock` fencing, `SIGKILL` recovery, tamper rejection, and TOCTOU barriers), `tests/test_dart_notary_persistence_gauntlet.py` (`2 passed`), `tests/test_dart_notary_contract.py` (`1 passed`), and `tests/test_tier5_adversarial_hardening.py` (`10 passed`) passes cleanly on macOS `arm64` (Python `3.14.7`).

### 5.3 SQLite WAL Growth Scaling (`run_falsification.py`)
With `wal_autocheckpoint=0` (`dist/sovereign_falsification_suite/run_falsification.py`, measured on macOS `26.6` `arm64`, 10 CPUs, Python `3.14.7`), incremental typed-link edge updates avoid quadratic whole-document rewrites in SQLite WAL volume (reported in binary `KiB`/`MiB`, `1 MiB = 1,024 KiB`):

| Commits | Monolithic JSON (macOS `arm64`) | Typed Links (macOS `arm64`) | Ratio (macOS `arm64`) |
| :---: | :---: | :---: | :---: |
| **100** | $953.6\,\text{KiB}$ ($976,440\,\text{B}$) | $414.4\,\text{KiB}$ ($424,360\,\text{B}$) | **$2.30\times$** |
| **500** | $13.61\,\text{MiB}$ ($14,271,680\,\text{B}$) | $2.28\,\text{MiB}$ ($2,389,600\,\text{B}$) | **$5.97\times$** |
| **1,000** | $45.87\,\text{MiB}$ ($48,101,000\,\text{B}$) | $4.78\,\text{MiB}$ ($5,014,040\,\text{B}$) | **$9.59\times$** |

*Explicit Scope Note:* Live LLM prompt-retry baselines, sustained fault-injection throughput, and multi-writer lock contention were **not measured** in `run_falsification.py` (`not_measured`), and no synthetic LLM latency/token comparisons are claimed.

---

## 6. Limitations & Threats to Validity

1. **Compensability Domain:** Mechanical inverse recovery applies only to compensable state transitions. External non-reversible side effects (e.g., outbound network requests or irreversible external API calls) cannot be undone by local checkpoint restoration and require external compensation or human approval.
2. **SQLite Equivalence Scope:** Post-restore SQLite verification checks table definitions, row counts, and row-content digests; it does not cover indexes, triggers, views, or every SQLite `PRAGMA`.
3. **Trust-Anchor & Key-Revocation Persistence:** While signed `TrustAnchorManifest` loading and persisted SPKI reload across restarts are implemented and tested, the underlying `KeyTrustRegistry` class remains in-memory and relies on external manifest provisioning for trust-anchor independence.
4. **Application-Level Monitor Boundary:** `mtpo_state_monitor.py` enforces admission checks in Python (`ast.parse()` and dict/sequence invariants); it does not provide hardware memory isolation or kernel-level syscall sandboxing (container isolation is provided separately in the Linux test harness).

---

## 7. Conclusion

Verifiable crash recovery for stateful AI agents requires more than recalling past log entries or reusing pre-crash signatures. By combining DART's four-component state substrate with Agent Notary's three-level assurance contract (`L1 → L2 → L3`), an atomic cross-process `HandoffLedger`, SQLite table/WAL equivalence checks, and zero-share offline verification, our architecture fails closed on divergence, stale sidecars, and replay—and proves restoration only after fresh post-restore attestation.

---

## References

1. **Alchourrón, C. E., Gärdenfors, P., & Makinson, D. (1985).** On the Logic of Theory Change: Partial Meet Contraction and Revision Functions. *Journal of Symbolic Logic*, 50(2), 510–530.
2. **Lyu, H., Zhang, D., Wu, M., Wei, X., & Chen, H. (SJTU, 2026).** CoAgent: Concurrency Control for Multi-Agent Systems. *arXiv:2606.15376*.
3. **Jadhav, K., & More, S. V. (2026).** AC-Saga: Recoverability-Conditioned Concurrency Control: A Transactional Layer for Agents That Share State. *NeurIPS 2026 Workshop on AgenticOS*.
4. **Dong, Y., He, J., Liu, S., Hou, Y., Du, D., Xu, Z., Yu, S., Yang, B., Xia, Y., & Chen, H. (2026).** DeltaBox: Scaling Stateful AI Agents with Millisecond-Level Sandbox Checkpoint/Rollback. *arXiv:2605.22781*.
5. **Perera, S., Hapuarachchi, K., Leymann, F., & Khalaf, R. (2026).** Robust Agent Compensation (RAC): Teaching AI Agents to Compensate. *Proceedings of ACM CAIS '26*.
6. **Batole, F., Khomh, F., & Rajan, H. (2026).** RefineAct: Automatic Runtime Verification of LLM Agent Actions. *Proceedings of IEEE/ACM ASE '26*.
7. **Grigor, A., de Witt, C. G. O., Birnbach, S., & Martinovic, I. (Oxford, 2026).** VET Your Agent: Towards Host-Independent Autonomy via Verifiable Execution Traces. *Proceedings of ACM ASIA CCS '26*.
8. **Zhang, W., & Xia, J. J. (Thoughtworks, April 28, 2026).** Structured Prompt-Driven Development (SPDD). *martinfowler.com*.
9. **de Moura, L., & Ullrich, S. (Microsoft Research, 2021).** The Lean 4 Theorem Prover and Programming Language. *Proceedings of CADE-28*.
10. **de Moura, L., & Bjørner, N. (Microsoft Research, 2008).** Z3: An Efficient SMT Solver. *Proceedings of TACAS '08*.
