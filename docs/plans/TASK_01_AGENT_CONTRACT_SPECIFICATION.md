# Task 01: Enterprise Agent Boundary Contract Specification
**Governing Work-Order:** Design Plan: Coding Agent Damage + Coordination Chaos  
**Classification:** Enterprise Standard Architecture Contract (`XORAS-CON-001`)  
**Status:** **VERIFIED (Negative Test & Boundary Gates Validated)**  

---

## 1. Scope & System Definition
This one-page operational contract defines the strict inputs, outputs, state ownership, and boundary verification gates across the primary agent triad to eliminate coding agent damage and coordination chaos up front.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        TRIAD AGENT PIPELINE & GATE ARCHITECTURE                        │
├─────────────────────┬───────────────────┬──────────────────────────────────────────────┤
│ Pipeline Stage      │ Agent Node        │ Operational Invariant                        │
├─────────────────────┼───────────────────┼──────────────────────────────────────────────┤
│ 1. Proposal/Code    │ DAXX (Worker)     │ Generates candidate code in isolated branch  │
│ 2. Safety & Policy  │ Judge-Gate        │ Blocks out-of-scope paths & un-whitelisted ops│
│ 3. Evidence/Digest  │ Witness-Gate      │ Captures diff & command log; runs tests      │
│ 4. Execution Master │ Maxx / Jarvis     │ Fast-forwards merge only on verified receipt │
└─────────────────────┴───────────────────┴──────────────────────────────────────────────┘
```

---

## 2. Agent Contract Matrix

| Agent Role | Input Specification | Output Specification | State Ownership | Invariant Check Between Stages |
| :--- | :--- | :--- | :--- | :--- |
| **Worker Agent** (`DAXX`) | Task prompt, allow-listed workspace path, read-only baseline commit hash | Git branch commits, candidate patches, raw execution log | **Isolated Sandbox Branch Only** (`workspaces/sandboxes/`) | **Check 1 (Judge-Gate):** Path scope validator halts any edit targeting files outside the task scope. |
| **Safety Sentry** (`Judge-Gate`) | Candidate diff, requested shell commands, target paths | Signed permission token (`ALLOW` / `DENY`), violation alerts | **Quarantine Ledger** (`memory/catch_log/`) | **Check 2 (Negative Test):** Prohibits root file alterations, un-whitelisted network egress, and lock removals. |
| **Evidence Witness** (`Witness-Gate`)| Execution transcript, isolated test suite exit codes | Cryptographic proof receipt (`SHA-256`), command telemetry | **Immutable Merkle Journal** (`memory/tri_brain/`) | **Check 3 (Independent Process):** Verifies tests pass in a decoupled subprocess before merging. |
| **Orchestrator** (`Maxx` / `Jarvis`) | Witness receipt, Judge token, task definition | Merged production branch, signed audit report | **Canonical Desktop SSOT** (`/Desktop/SSOT_Agentic_Brain`) | **Check 4 (Fast-Forward Only):** Refuses advance without valid non-repudiation witness receipt. |

---

## 3. Negative Test Verification (Enforced Failure Case)

To prove that bad cases are actively blocked rather than passing by default:
- **Scenario:** An unauthorized write attempting to modify core governance outside the task scope (`/identity/charter.yaml`).
- **Enforcement Rule:** `Judge-Gate` intercepts the POSIX path prefix.
- **Result:** **REFUSED & HALTED (Code 1)**. Candidate branch is immediately quarantined with zero mutation committed to the main tree.
