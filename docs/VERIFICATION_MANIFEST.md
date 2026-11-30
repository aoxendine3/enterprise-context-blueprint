# XORAS Verification Manifest (Consolidated Cross-Platform Evidence)

This manifest preserves the exact commit, container digest, test inventory, skip justifications, cryptographic hashes, and clean-checkout reproduction commands for the verified `main` baseline.

---

## 1. Verified Baseline Identifiers

- **Repository:** `https://github.com/aoxendine3/enterprise-context-blueprint`
- **Verified `main` Commit (PR #11):** `f4dc24e5c` (`fix/full-linux-e2e-parity-and-symlink-tests`)
- **Native Mac M4 Host Runtime:** `Darwin Mac.lan 25.6.0 RELEASE_ARM64_T8132 arm64` | `Python 3.14.7`
- **Linux Container Image Digest:** `python:3.11-slim@sha256:e88e9763f943ec1834f992a4b51e0f24500486803e8bc534e5767af9ea65f6ce`
- **Linux Container Runtime:** `Linux aarch64 GNU/Linux` | `Python 3.11.17` | `pytest` + `cryptography` + `z3-solver` + `numpy`

---

## 2. Verification Results Summary

| Environment | Scope | Result | Authoritative Receipt |
| --- | --- | --- | --- |
| **Native Mac M4** | Maximum Verification Gauntlet (`6` stages) | **`MAXIMUM_GAUNTLET_PASS (6/6)`** | `memory/catch_log/MAXIMUM_VERIFICATION_RECEIPT.json` |
| **Native Mac M4** | Reality Gate (`9` top-level gates) | **`REALITY_GATE_PASS (9/9)`** (`PREMERGE_PASS`) | `memory/catch_log/REALITY_GATE_RECEIPT.json` |
| **Native Mac M4** | Telemetry Cockpit (`build.sh`) | **`74/74` Node tests, `95.42%` coverage** | `workspaces/telemetry_cockpit/dist/assets.lock.json` |
| **Linux Docker (`python:3.11-slim`)** | Full 14-suite run (incl. `test_e2e_sovereign_gate.py` x3) | **`129 passed, 16 skipped, 0 failed, 0 deselected`** (`4.88s`) | Reproduced via `-rs` inventory below |
| **Linux Docker (`python:3.11-slim`)** | Legacy container-gauntlet snapshot (pre-E2E parity) | `MAXIMUM_GAUNTLET_FAIL (4/6)` | `memory/catch_log/CONTAINER_GAUNTLET_RECEIPT.json` |

---

## 3. Complete 16-Skip Inventory (Linux Container Run)

Every skip in the `129 passed, 16 skipped, 0 failed` Linux container run is explicitly platform- or UID-scoped:

1. **13 skips — macOS Mach-O `.dylib` native loader suite (`tests/test_e2e_sovereign_gate.py`):**
   - Lines `214, 225, 237, 250, 270, 676, 684, 702, 714, 1126, 1295, 1334, 1387` (`sys.platform != "darwin"`).
   - Note: Linux `aarch64` native MTPO verification runs via `core/native/lib/libsovra_mtpo.so` in `tests/test_tier5_adversarial_hardening.py` and `core/ops/bin/sovrac_linux_arm64` in `tests/test_sovra_cache_poisoning_falsification.py`.
2. **1 skip — POSIX `chmod 0444` write-refusal check under UID 0 (`tests/test_e2e_sovereign_gate.py:1004`):**
   - `os.geteuid() == 0` (`root` inside default Docker containers bypasses POSIX `0444` mode bits).
3. **2 skips — macOS host app-bundle binary checks (`tests/test_m1_challenger2_boundary_and_fuzz_gauntlet.py:97, 134`):**
   - `sys.platform != "darwin"` (verifies macOS `/Applications/...` host bundle path isolation).

---

## 4. Independent Clean-Checkout Reproduction

### A. Native Host Reproduction
```bash
git clone https://github.com/aoxendine3/enterprise-context-blueprint.git
cd enterprise-context-blueprint
bash ops/scripts/reproduce_all.sh
python3 core/ops/benchmarks/maximum_verification_gauntlet.py
python3 core/ops/scripts/verify_bundle_independent.py
```

### A2. Browser-Independent Bundle Verification (Outside Cockpit JS)
An external reviewer can verify `workspaces/telemetry_cockpit/dist/evidence-bundle.json` against the pinned public key `identity/cockpit_bundle_pub.pem` and out-of-band SPKI SHA-256 trust-anchor fingerprint (`2aee557b124bca5558ea4d2da6570de9efdb43ef74bdc4079b8a26990f022db3`) without trusting any browser JavaScript:
```bash
python3 core/ops/scripts/verify_bundle_independent.py \
  --bundle workspaces/telemetry_cockpit/dist/evidence-bundle.json \
  --pub-pem identity/cockpit_bundle_pub.pem \
  --expected-spki-sha256 2aee557b124bca5558ea4d2da6570de9efdb43ef74bdc4079b8a26990f022db3
```

### B. Linux Container Reproduction (Exact Image Digest)
```bash
docker run --rm -v "$(pwd):/workspace" -w /workspace \
  python:3.11-slim@sha256:e88e9763f943ec1834f992a4b51e0f24500486803e8bc534e5767af9ea65f6ce \
  bash -lc '
    pip install --no-cache-dir -q pytest cryptography z3-solver numpy
    python3 -m pytest -q -rs \
      tests/test_e2e_sovereign_gate.py \
      tests/test_blackboard_mcp_head_to_head.py \
      tests/test_retain_recall.py \
      tests/test_retain_recall_fuzz.py \
      tests/test_upstream_claim_gate.py \
      tests/test_windows_sovereign_client.py \
      tests/test_collective_report_voice.py \
      tests/test_collective_voice_guard.py \
      tests/test_mtpo_scale_confluence.py \
      tests/test_sqlite_governed_cas_8x256.py \
      tests/test_m1_challenger2_boundary_and_fuzz_gauntlet.py \
      tests/test_sovra_cache_poisoning_falsification.py \
      tests/test_adversarial_evasion_corpus.py \
      tests/test_tier5_adversarial_hardening.py
  '
```

Scope qualification: Linux container verification establishes compatibility in the pinned `python:3.11-slim` (`aarch64`) container environment; it does not claim universal compatibility across every Linux distribution or kernel without independent execution on that target.

---

## 5. Live Verified Data & Resource Registry (2026-11-30)

All resources below were probed live on `2026-11-30` with zero simulated responses:

### A. Live Local & LAN Substrates
- **Gamma Journal (`memory/agent_logs/knowledge_objects.jsonl`):** `retain_recall.verify_chain()` -> `True` (`chain intact at head 265673000eae987b`).
- **SQLite Beta Ledger (`memory/tri_brain/world_file.db`):** `lineage_nodes = 3289`, `task_checkpoints = 5`.
- **LanceDB Local Vault (`data_center/research/lancedb_vault/`):** Table `sovereign_swarm_autoresearch_corpus` -> `10` rows (`recall_with_vault()` verified `lancedb_available: True`).
- **Neon PostgreSQL (`core/ops/cloud/neon_postgres_client.py`):** Fail-closed optional cloud sink (`NO_POSTGRES_DRIVER_INSTALLED` / `NO_POSTGRES_DSN_CONFIGURED`, `offline_mock: True`).
- **Mac M4 Ollama (`127.0.0.1:11434`):** `3` models live (`xoras-golden:latest`, `sovereign-m4:latest`, `llama3.2:1b`).
- **Windows GPU Plane 2 (`192.168.1.211:11434`):** Live probe via `WindowsSovereignNodeClient(model='qwen2.5:0.5b', num_ctx=4096)` -> `ok: True`, `elapsed_sec: 0.342`, response `'OK.'`.

### B. Live External URLs (All `HTTP 200` Verified)
| Resource | URL | Live HTTP Status |
| --- | --- | --- |
| Primary Verifier Repo | `https://github.com/aoxendine3/enterprise-context-blueprint` | `HTTP 200` |
| Proving Ground Repo | `https://github.com/aoxendine3/upgp-proving-ground` | `HTTP 200` |
| XORAS Showcase Repo | `https://github.com/aoxendine3/xoras` | `HTTP 200` |
| PyPI Package | `https://pypi.org/project/xoras-agent-framework/` | `HTTP 200` |
| XORAS Web | `https://aoxendine3.github.io/xoras/` | `HTTP 200` |
| MTPO Web | `https://aoxendine3.github.io/mtpo/` | `HTTP 200` |
| MARS Web | `https://aoxendine3.github.io/mars/` | `HTTP 200` |
| Demo Video | `https://www.youtube.com/watch?v=A6GzjcGhUQw` | `HTTP 200` |
| Technical Article | `https://medium.com/@xoras.systems/beyond-the-blackboard-why-mcps-and-shared-state-need-fail-closed-governance-4a6490dddf69` | `HTTP 200` |
| AIXoras Portal | `https://aixoras.com` | `HTTP 200` |
| Xoras Info Portal | `https://xoras.info` | `HTTP 200` |
