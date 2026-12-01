# Post-Merge Verification Package — PR #30 (`3c66e12de`)

> **Scope:** Canonical repository evidence package for PR #30 (`3c66e12ded03bed0dc885036da523ed8ab7792a6`), preserved inside `SSOT_Agentic_Brain`.
> **JSON Package:** `memory/catch_log/POST_MERGE_VERIFICATION_PACKAGE_PR30.json` (SHA-256: `09cc95b4fdee3a4f375721c49926869f1412c9313e3aeab52151c4238a0a6f96`)

---

## 1. Commit Identity & Artifact Integrity

- **PR #30 Merge Commit:** `3c66e12ded03bed0dc885036da523ed8ab7792a6`
- **Observed `HEAD` at Collection:** `3c66e12ded03bed0dc885036da523ed8ab7792a6`

| Artifact | SHA-256 |
| :--- | :--- |
| `core/memory/dart_db.py` | `2a0b6ba5b2cf1e8944339db072f63471fc9d6cbe49e585b5610aa30e964ffb97` |
| `core/ops/notary/dart_notary_contract.py` | `b4027985680ce5d9a3d811e8fc65dd62ebdda407f16fd2cb784bbd9ef9b3a705` |
| `tests/test_dart_notary_persistence_gauntlet.py` | `db070d175de54466b1413319fa90f6688063a4600fb732282141897b0a7ff85f` |
| `core/ops/scripts/reproduce_all.sh` | `cb8a725a1239871670c868c16cf85fd00e02e3b10b6d2711f869522f8be694a5` |
| `memory/catch_log/DART_NOTARY_PERSISTENCE_GAUNTLET_RECEIPT.json` | `b7daa05ae2c2eaaa552d7f5d6fa3ba63339643bf9d589215765aea90089f3c0a` |

---

## 2. Experiment 1 — 8-Process Concurrent Nonce Race & Restart Persistence

- **Ledger State Before Race:** `{"min_sequence_number": 0, "min_epoch_index": 0, "consumed_count": 0}`
- **Ledger State After Race:** `{"min_sequence_number": 1, "min_epoch_index": 0, "consumed_count": 1}`
- **Winners / Losers:** `1` accepted (`HANDOFF_VALID`), `7` rejected (`HANDOFF_REJECTED`)
- **Evidentiary Note:** OS PIDs are execution trace records; authoritative proof is the durable SQLite `BEGIN IMMEDIATE` `HandoffLedger` state (`consumed_count=1`, `min_sequence_number=1`) and restart replay rejection (`HANDOFF_REJECTED`).

| OS PID | Verdict | Errors |
| :--- | :--- | :--- |
| `84035` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |
| `84036` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |
| `84037` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |
| `84038` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |
| `84039` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |
| `84040` | `HANDOFF_VALID` | `[]` |
| `84041` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |
| `84042` | `HANDOFF_REJECTED` | `["HANDOFF_REPLAY_DETECTED:pkg-nonce-1"]` |

---

## 3. Experiment 2 — Multi-Stage Crash-Recovery & Failure Injection

- **Before-Rollback Diverged WAL SHA-256:** `921cb2ee30da310ba926dcb1d9b643b2b615535d622ce568b8bece96a21ffd35`
- **Expected `cp-crash` WAL SHA-256:** `e7d85bd118a58a54836d9fa0f34d2f3d4088af6d56e85ebe8cdd0c79c8af8dee`
- **After-Restore WAL SHA-256:** `e7d85bd118a58a54836d9fa0f34d2f3d4088af6d56e85ebe8cdd0c79c8af8dee`
- **Stage A (Pre-Rollback Diverged):** `HANDOFF_REJECTED`
- **Stage B (Mid-Rollback Partial State):** `HANDOFF_REJECTED`
- **Stage C (Restart + Clean Rollback):** `HANDOFF_VALID` (`L1_RECORDED_HISTORICAL_STATE, L2_VERIFIED_HISTORICAL_STATE, L3_SUCCESSFULLY_RESTORED_STATE`)

---

## 4. Experiment 3 — SQLite WAL (`SIGKILL`) & Sidecar Purge Restoration

- **Before Tables SHA-256:** `f862cdf7b9a3a6f7f0abf7d76bb642fd38d647591cc79bef5d9ca967ff05a98c`
- **After Tables SHA-256:** `f862cdf7b9a3a6f7f0abf7d76bb642fd38d647591cc79bef5d9ca967ff05a98c`
- **Stale `-wal` Sidecar Purged:** `True`
- **Handoff Verdict:** `HANDOFF_VALID` (`L1_RECORDED_HISTORICAL_STATE, L2_VERIFIED_HISTORICAL_STATE, L3_SUCCESSFULLY_RESTORED_STATE`)

---

## 5. Key Rotation & Compromised Key Revocation Across Process Restart

- **Revoked `k1`:** `HANDOFF_REJECTED` (`['NOTARY_KEY_REVOKED_OR_COMPROMISED:ca6c4cd3b29201342e0c5f6300b1042ad3e99c3fe4f951511967b967b7b387b4']`)
- **Rotated `k2`:** `HANDOFF_VALID` (`L1_RECORDED_HISTORICAL_STATE, L2_VERIFIED_HISTORICAL_STATE`)

---

## 6. Collection Incident History

1. **Attempt 1 (exit 1):** Inline `python3 -c` failed with `SyntaxError` on escaped quotes inside an f-string.
2. **Attempt 2 (exit 0):** Replaced with canonical repository script `core/ops/scripts/collect_pr30_package.py`.

---

## 7. Independent Reproduction Commands

```bash
git checkout 3c66e12ded03bed0dc885036da523ed8ab7792a6
python3 tests/test_dart_notary_persistence_gauntlet.py
docker run --rm -v "$PWD:/workspace" -w /workspace \
  python:3.11-slim@sha256:e88e9763f943ec1834f992a4b51e0f24500486803e8bc534e5767af9ea65f6ce \
  bash -lc "pip install -q pytest cryptography && python3 -m pytest -q tests/test_dart_notary_persistence_gauntlet.py tests/test_dart_notary_contract.py"
bash core/ops/scripts/reproduce_all.sh
```
