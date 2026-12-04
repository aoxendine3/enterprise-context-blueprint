# Experiment 002 Specification: Governed Agent Action, IntentEscrow, DART & Agent Notary
**Document ID:** `XORAS-EXP002-SPEC-v1.0`  
**Status:** `SPEC_LOCKED_PENDING_IMPLEMENTATION`  
**Date:** `2026-12-02`

## 1. Objective
Demonstrate end-to-end governance over a consequential (harmless) state change across **IntentEscrow**, **DART**, and **Agent Notary + Witness**, proving that authorized actions succeed, unauthorized/replayed/tampered actions are rejected, and crash recovery is bounded and independently verified.

## 2. Four-Event Lifecycle Distinction
Every action in Experiment 002 must emit and distinguish four separate events:
1. `ACTION_AUTHORIZED` — Capability token & `IntentEscrow` lease issued for exact `(agent_id, target_scope, params_sha256, nonce, expiry)`.
2. `ACTION_ATTEMPTED` — Execution invoked with the escrow token.
3. `ACTION_COMMITTED` — Target state transition persisted in DART.
4. `STATE_VERIFIED` — Agent Notary + independent Witness verify the committed DART state and receipt chain.

## 3. Adversarial Test Matrix (9 Required Cases)
| Case | Scenario | Expected Outcome |
| :---: | :--- | :--- |
| **1** | Valid authorization for intended action | `ACTION_AUTHORIZED` → `ACTION_ATTEMPTED` → `ACTION_COMMITTED` → `STATE_VERIFIED` (`PASS`) |
| **2** | Missing authorization | Rejected fail-closed before attempt (`DENIED_NO_AUTH`) |
| **3** | Expired authorization | Rejected fail-closed (`DENIED_EXPIRED`) |
| **4** | Replayed authorization (same nonce/token) | Duplicate rejected (`DENIED_REPLAY`) |
| **5** | Modified action parameters after authorization | Parameter-hash mismatch rejected (`DENIED_PARAM_TAMPER`) |
| **6** | Partial execution / simulated crash (`SIGKILL`) | Recoverable, explicitly classified state (`RECOVERABLE_PARTIAL` / `HALTED`) |
| **7** | DART state-transition recording | DART records exact pre-state, transition, and post-state |
| **8** | Inconsistent or forged evidence submitted to Agent Notary | Notary rejects forged/mismatched evidence (`NOTARY_REJECT`) |
| **9** | Bounded recovery to intended state | Restores intended state, bytes match checkpoint, independently verified (`RECOVERED_VERIFIED`) |
