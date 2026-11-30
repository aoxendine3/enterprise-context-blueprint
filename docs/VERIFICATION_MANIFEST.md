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
