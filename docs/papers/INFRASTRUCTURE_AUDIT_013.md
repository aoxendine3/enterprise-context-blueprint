---
title: "Infrastructure & Stability Audit — UPGP Proving Ground & XORAS Core"
date: "2026-12-01"
author: "XORAS Collective (Maxx, Vance, Jarvis)"
status: "UPDATED AUDIT (REPLACES 2026-10-03 DRAFT)"
---

# Infrastructure & Stability Audit (UPGP Proving Ground)

This audit replaces the initial `2026-10-03` draft with an empirical status record grounded in observed test runs, architectural boundaries, and remaining open items across `upgp-proving-ground` and the core `enterprise-context-blueprint` verification substrate.

---

## 1. Resolved Foundations (Since 2026-10-03)

- **IPC & Audio Locking:** Replaced `mkdir` polling locks (`/tmp/coreaudio_single_speaker.lockdir` sleep loops) with POSIX `flock`-serialized dispatch (`council_audio_dispatch.py` / `agent_speak.sh`) in the core SSOT workspace.
- **Core Perimeter & Governance Gates:** Enforced canonical path routing, read-only (`0444`) constitution/citizen-card seals (`identity_scope_guard.py`), and aggregated fail-closed pre-flight verification (`reality_gate.sh`, `verify_all_production_gates.sh`, `enforce_doc_sync_gate.py`) in `enterprise-context-blueprint`.
- **Verification & Desktop Surfaces:** Replaced the scrapped `xoras_studio_v2` prototype with:
  - **DART + Agent Notary (`enterprise-context-blueprint`):** `L1 → L2 → L3` bounded recovery contract, `HandoffLedger` anti-replay, `standalone_minimal_verifier.py`, cooperative `flock` fencing + double-read TOCTOU barriers, and deterministic SQLite value canonicalization.
  - **Xoras Desktop (`xoras-app`):** Tauri 2 + React + SQLite command center (locally hardened with `SSOT_ROOT` path confinement, read-only command/argument allowlist, local-only endpoint validation, and Rust unit tests).

---

## 2. Current Empirical Status in `upgp-proving-ground` (Observed 2026-12-01 on Darwin)

| Check / Surface | Scope & Platform | Observed Result |
| :--- | :--- | :--- |
| **Seccomp Runtime Hooks, Dependency Isolation, Containment Gaps, WASM Module** | `tests/test_seccomp_runtime_hooks.py`, `test_dependency_isolation.py`, `test_missing_containment_gaps.py`, `test_upgp_wasm_module.py` | **6/6 passed** via `pytest` (note: `test_missing_containment_gaps.py` emits 5 `PytestReturnNotNoneWarning` warnings because functions return `bool` instead of using `assert`). |
| **Bit-Flip & Replay Falsification Probes** | `tests/test_bit_flip_falsification.py`, `tests/test_replay_attack_falsification.py` | **2 failed** when run standalone without a live server on `localhost:8443` (`URLError`). Requires starting the target HTTP service or an ephemeral test server. |
| **Side-Channel Diagnostic** | `node --expose-gc tests/test_side_channel_verification.cjs` (Darwin) | **2/4 axes passed, 2/4 failed:** Axis 1 Welch's t-test `1.3170 < 1.96` (**PASS**); Axis 3 KS-test `0.0900 < 0.15` (**PASS**); Axis 2 F-test `847.7216` (**FAIL**); Axis 4 Wasserstein `31316 ns` (**FAIL**). Note: script exits `0` even on `BENCHMARK CHECKPASS FAILED`. |
| **Native Seccomp-BPF Kernel Enforcement** | `src/native/upgp_seccomp_native.c`, `seccomp_upgp.json` | **Linux-only (`x86_64` / `aarch64`).** On Darwin/macOS hosts, enforcement falls back to POSIX emulation and AST/WASM/memory boundary checks rather than Linux `prctl(PR_SET_SECCOMP)`. |

---

## 3. Remaining Open Items

1. **Fix `test_missing_containment_gaps.py` Assertions:** Convert `return True/False` checks to explicit `assert` statements so `pytest` enforces outcomes without `PytestReturnNotNoneWarning`.
2. **Make `test_side_channel_verification.cjs` Fail Closed:** Return a non-zero exit code when any of the 4 statistical axes fail, and separate Darwin timing-jitter calibration from Linux CI gates.
3. **Self-Contained Falsification Fixture (`localhost:8443`):** Embed or spawn an ephemeral test server inside `test_bit_flip_falsification.py` and `test_replay_attack_falsification.py` (or gate them clearly as integration tests) so `pytest` runs deterministically from a clean checkout.
4. **Cross-Repository Synchronization:** Keep `upgp-proving-ground`, `enterprise-context-blueprint`, and `xoras-app` aligned via explicit commit/tag references rather than relying on static prose claims.
