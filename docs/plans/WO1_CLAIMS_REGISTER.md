# WO-1: XORAS Claims Register (Clara — Verified by Witness Auditor)

**Date:** 2026-12-04  
**Rule:** Every claim is classified strictly as `VERIFIED`, `UNVERIFIED`, `ASPIRATIONAL`, or `FALSE`.

| Claim | Source File | Evidence Path | Status |
|---|---|---|---|
| **10/10 Reality Gate PASS** | `core/ops/scripts/reality_gate.sh` | `memory/catch_log/REALITY_GATE_RECEIPT.json` (`gates_passed=10, gates_total=10`) | **VERIFIED** |
| **Side-Channel 4/4 (1,000 interleaved rounds)** | `core/ops/scripts/test_side_channel_verification.cjs` | Live run: `Welch T=0.3339, F=1.0758, KS=0.0255, W=86ns`; catches `>=1,000 ns` leaks | **VERIFIED** |
| **Gamma SHA-256 Hash-Chain Intact** | `AGENTS.md §11.3` | `python3 ops/scripts/retain_recall.py verify` -> `chain intact at head a27ad25df4384af0` | **VERIFIED** |
| **TonyDB 3,200B HexCell + WAL Recovery (3.52 ms)** | `workspaces/tonydb/src/tonydb_core.zig` | `workspaces/tonydb/benchmarks/test_wal_durability.py` + 4/4 `zig test` | **VERIFIED** |
| **18,432-D C Engine Memory Safety (ASAN+UBSAN+TSAN 1k)** | `ops/runtime/hexological_18432d_vector_engine.c` | Live `-fsanitize=address,undefined` (100k) + `-fsanitize=thread` (1k, exit 0) | **VERIFIED** |
| **18,432-D C Engine 100k nodes in 0.74 ms (9.2 TB/s)** | `docs/plans/18432D_POINCARE_VALIDATION_REPORT.md` | Caused by `-O3` DCE on `(void)dot;`; real `volatile sink` time is **606.09 ms (11.33 GB/s)** | **FALSE (Relabeled)** |
| **Rust `ed25519-dalek` Signature Verification** | `core/ops/src/crypto_swarm/src/main.rs` | `cargo test --manifest-path core/ops/src/crypto_swarm/Cargo.toml` (`1 passed; 0 failed`) | **VERIFIED** |
| **Hybrid Post-Quantum ML-DSA-65 (FIPS 204) Dual-Lock** | `docs/plans/HYBRID_CLASSICAL_PQ_ARCHITECTURE.png` | Designed & diagrammed; FIPS-204 crate not yet wired in `crypto_swarm` | **ASPIRATIONAL** |
| **Windows GPU Node (`192.168.1.211:11434`, 17 models)** | `memory/CURRENT_SYSTEM_STATE.md` | `urllib.request` timed out from Mac in this session | **UNVERIFIED** |
| **Rust Gate 6 ("5 Crates, 20 Tests")** | `core/ops/scripts/verify_all_production_gates.sh:94` | Actually runs **6** unit tests across 5 crates (`/tmp/reality_gate_step_0.log`) | **ASPIRATIONAL (Overstated)** |
