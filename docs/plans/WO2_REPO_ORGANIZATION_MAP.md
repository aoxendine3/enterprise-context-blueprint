# WO-2: XORAS Repository Organization & SSOT Map

**Owners:** Jarvis (Orchestration) & Orion (Hardware/Storage)  
**Date:** 2026-12-04  
**Rule:** Read-only map. **Nothing is deleted** until Anthony approves.

---

## 1. Top-Level Directory Map (Find Anything in 5 Minutes)

| Directory | Purpose (What Lives Here & Why) | SSOT Status |
|---|---|---|
| `core/` | Canonical engine source (`core/ops/`, `core/memory/`, `core/governance/`) | **SSOT** |
| `ops/` | Symlink `ops -> core/ops` (legacy convenience path; use `core/ops/` in git) | Symlink |
| `workspaces/` | Active sandboxes & native projects (`tonydb/`, `telemetry_cockpit/`, `sovra_lang_rust/`) | **SSOT (Active)** |
| `memory/` | Live Tri-Brain (`tri_brain/world_file.db`), `agent_logs/knowledge_objects.jsonl`, `catch_log/` | **SSOT (Memory)** |
| `Xoras_agent_cards/` & `identity/` | Write-protected (`0444`) citizen cards & SHA-256 seal (`agent_card_manifest.json`) | **SSOT (Identity)** |
| `docs/plans/` | Architecture specs, validation reports, claims register, and benchmarks | **SSOT (Docs)** |
| `tests/` | Top-level Python/TS/C/Rust integration & regression suites | **SSOT (Tests)** |
| `barn/` | Permanent cold archival storage ("The Barn") | **SSOT (Archive)** |
| `scratch/` | Disposable experiments & temp outputs (`18,612` files, `2.22 GB`) | **Temp / Prune Candidate** |

---

## 2. Duplicates, Stale Docs & Cleanup Candidates (Awaiting Anthony's Approval)

1. **Duplicate `tonydb_core.zig`:**
   - **SSOT:** `workspaces/tonydb/src/tonydb_core.zig` (has the 4 native Zig tests).
   - **Stale Duplicate:** `core/ops/native/zig/tonydb_core.zig` (Nov 9, 18,155 bytes, no tests).
   - **Stale Binaries:** `workspaces/tonydb/libtonydb.dylib` (Nov 9) & `core/ops/native/build/libtonydb.dylib` (Oct 28) predate Dec 3 edits.
2. **Stale `0.74 ms` Benchmark Docs:**
   - `docs/plans/18432D_POINCARE_VALIDATION_REPORT.md` & `docs/plans/XORAS_REMEDIATION_AND_BENCHMARK_LOG.md` still mention `0.74 ms` (superseded by `WO1_CLAIMS_REGISTER.md`: `606.09 ms` / `90.73 ms` real non-DCE).
3. **Database Reconcile Backups & Scratch Bloat:**
   - `memory/tri_brain/world_file.db.reconcile_backup.*` (5+ multi-MB backups from Nov 12–14).
   - `scratch/` (`2.22 GB`, `18,612` files) — primary cause of `ENOSPC` (`97%` disk used).
   - `scratch/break_*.cjs` & `scratch/floor_*.cjs` (temp side-channel leak scripts from this session).
4. **Symlink `ops -> core/ops`:**
   - Causes `git diff ops/...` to return empty; all scripts/docs should reference `core/ops/...` as SSOT.
