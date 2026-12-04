# Asset audit, phase 1: the audits themselves

Run 2026-12-04 in the cloud checkout of `enterprise-context-blueprint`. Tool: `core/ops/scripts/asset_audit.py audits` (read-only). Full per-file data: `2026-12-04_audits.json` in this folder.

Scope: 728 files in `docs/audits`, `memory/catch_log`, `core/memory/catch_log`, `barn/docs/audits`, `barn/receipts`, and receipt files in `core/memory/agent_logs`. That's 367 JSON, 177 Markdown, 77 logs, 75 signatures, 20 JSONL and 12 others.

## Urgent: private signing keys are in a public repository

GitHub reports `aoxendine3/enterprise-context-blueprint` as **public**. It tracks 27 private key files, first committed 2026-11-19 (`752f949`):

- 23 agent private keys in `core/memory/tri_brain/keys/*_private.pem`
- `barn/archives/xoras_dot_home/private_key.pem`
- 3 test keys in `core/memory/catch_log/test_scratch/keys_test/`

Anyone can download these and sign as any agent. Until the keys are replaced, a valid signature from them doesn't show who made it. Key contents were not opened or printed during this audit.

What it takes, and it needs Anthony's decision because it changes things outside this session:

1. Make new keys outside git.
2. Stop tracking the old ones and ignore `*.pem` key paths.
3. Re-sign what needs signing with the new keys.
4. Optionally rewrite git history to remove the old keys. Rotating the keys is the part that matters, because the old ones have already been public.

## What we found

| Check | Result | What it means |
|---|---|---|
| Unreadable receipts | 4 | `memory/catch_log/GOVERNED_TASK_ORCHESTRATOR_RECEIPT.json` (unquoted key, line 2); `VALIDATOR_TRUTH_REMEDIATION_RECEIPT.json` and `XORAS_SENTRY_INFRASTRUCTURE_GATE_REMEDIATION_RECEIPT.json` (trailing commas); `overlap_audit.jsonl` (7 bad lines). A strict JSON reader rejects them, so any gate that reads them fails or skips them. |
| Manifests of Mac-only files | 12 files, 66,180 entries, none in this checkout | `memory/catch_log/barn_misc_manifests/batch_*.json` list the Barn's misc files, which were never committed. They can only be checked on the Mac. |
| Other cited files | 567 of 1,182 citations not found here | Most point outside the repo (`DaxxCo_Tech/`, `AI_Core/`) or to files that were removed on purpose: `tts_audio_purge_receipt.json` cites the audio it purged, which is correct. "Not found here" doesn't mean the claim is wrong; it means the claim can't be checked from this checkout. |
| Recorded hashes | 840 checked, 59 no longer match | Being classified now: stale receipt (file legitimately changed later) or unexplained change. |
| Signatures | 75 detached Ed25519 signatures; none verified yet | No public key in the repo verifies the raw payload, so the signing scheme is being worked out now. |
| Duplicates | 83 groups, 85 extra copies | 81 of them are `barn/receipts` files that are copies of `docs/audits` files. Same bytes, two places. |
| Overstated wording | 316 findings in 92 docs | 80 are in `core/memory/catch_log/CATCH_LOG.md`. Then `MASTER_SOVEREIGN_SYSTEMS_BENCHMARK_REPORT.md` (17), `MARS_MONOTONIC_ACTION_AND_REASONING_SAFEGUARDS.md` (11), `MTPO_MONOTONIC_TRAJECTORY_PREORDER.md` (9). Each is an absolute or hype phrase without a source in the same sentence (`claims_guard.py`). |

## What we didn't do

- Edit, move or delete any audited file. Fixing the 4 unreadable receipts and removing the duplicates are separate changes, made only with Anthony's go-ahead and following the quarantine rules (AGENTS.md §10.5).
- Check anything that lives only on the Mac.

## Next phases

2 databases, 3 logs (in progress), 4 scratch and pads, 5 the Merkle DAG, 6 LanceDB, Mongo and other stores.
