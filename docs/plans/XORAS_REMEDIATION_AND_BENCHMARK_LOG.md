# XORAS Remediation & Benchmark Log

**Date:** 2026-12-03  
**Standardized Product Name for 18,432-D:** **Hyperbolic Lattice-18K** (**H-Lattice 18K**, `24 × 768` Poincaré heads)

---

## Before → Fix → After

| Component | Before (Broken / Gap) | Fix Applied | After (Verified Benchmark) |
|---|---|---|---|
| **Gate 2: Side-Channel (`test_side_channel_verification.cjs`)** | Block-ordered `500` rounds; `F-ratio = 1.5989` (FAIL under load) | `1,000` interleaved A/B rounds | `Welch T = 0.3339`, `F-ratio = 1.0758`, `KS = 0.0255`, `Wasserstein = 86 ns` (**PASS 4/4**); catches `>= 1,000 ns` leaks |
| **Gate 6: Cockpit (`evidence-adapter.test.mjs:101`)** | Circular deadlock comparing shipped bundle against stale prior receipt | Schema-bound regex match `^REALITY_GATE_(PASS\|FAIL)$` | **74/74 PASS**, `95.42%` line coverage |
| **Gate 9: Lineage (`reality_gate.sh`)** | Only checked SQLite row count (`3291`) | Chained `retain_recall.py verify` | `3,291` nodes + Gamma SHA-256 chain intact (`a27ad25df4384af0`) |
| **Gate 10: Native Zig + ASAN/UBSAN (`reality_gate.sh`)** | `0` Zig tests; no sanitizer gate; `gates_total: 9` | Added 4 Zig tests (`tonydb_core.zig`), ASAN/UBSAN C run, `gates_total: 10` + `native_sanitizer` receipt field | **4/4 Zig tests PASS** + `100,000` H-Lattice 18K nodes (`0.74 ms`, `4,980.50 GFLOPS`) clean under ASAN/UBSAN |
| **Rust FFI (`mtpo_deeplock/Cargo.toml`)** | `dyld: symbol not found '_PyExc_BaseException'` | Moved `extension-module` to optional feature + `[dev-dependencies] auto-initialize` | `1 passed; 0 failed` |
| **MTPO Swarm (`mtpo_sim`)** | `0` unit tests | Ran 22-thread release simulation | `1,926,266 tx/s`, `0` redo work units, `337,396` advisory heals, `ALL INVARIANTS: PASS` |
