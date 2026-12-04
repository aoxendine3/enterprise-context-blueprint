# WO-7: Core Architecture One-Pagers (Clara & Daxx)

## 1. MTPO (Monotonic Trajectory Pre-Order)
- **What & Why:** Lock-free optimistic concurrency for multi-agent swarms; eliminates abort-and-redo waste (`243,523` redos in baseline → `0` redos in `mtpo_self_heal`).
- **How:** Committing writers send `Advisory` notifications to concurrent readers so they rebase in-flight rather than aborting.
- **Verified Benchmark:** `22` threads, `8` resources, `440,000` commits → `1,926,266 tx/s`, `0` redo work units, `337,396` advisory heals (`cargo run --release --manifest-path core/ops/src/mtpo_sim/Cargo.toml`).

## 2. XORAS Vector Memory Fabric (18,432-D)
- **What & Why:** `24 × 768` Poincaré hyperbolic lattice (`18,432` float32 dims) backed by 3,200-byte cache-aligned storage cells and ARM64 NEON SIMD.
- **Verified Benchmark:** `100,000` nodes (`7.37 GB`) in `606.09 ms` (`11.33 GB/s`, `6.08 GFLOPS` non-DCE); `0` leaks/races under ASAN+UBSAN (100k) and TSAN (1k).

## 3. MARS (Multi-Agent Runtime Sandbox)
- **What & Why:** Fail-closed formal + runtime containment (`cage_containment.smt2` Z3 UNSAT + `seventh_layer_guard.py` AST allowlist).
- **Verified:** `z3 -smt2 -T:30 core/ops/security/cage_containment.smt2` → `unsat` (Gate 4 PASS).

## 4. DART (Data Accounts Reverse/Recall Tracking)
- **What & Why:** Retrospective state-accounting, transition history, and checkpoint recovery (`core/memory/dart_db.py`, `tests/test_dart_cage_lattice.py`).
- **Verified:** `7/7` DART cage lattice PASS (Gate 3) + `5,000`-cell WAL recovery in `3.20–3.52 ms` (`0.00000000` drift).
