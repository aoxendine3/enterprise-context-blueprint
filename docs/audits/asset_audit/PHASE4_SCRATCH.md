# Asset audit, phase 4: scratch and pads

Run 2026-12-04. Tool: `asset_audit.py scratch` (read-only). Data: `2026-12-04_scratch.json`.

Scope: 101 files (2.1 MB), all tracked in git:

| Folder | Files |
|---|---|
| `scratch` | 39 |
| `labs/scratch` | 35 |
| `barn/archives/the_barn/scratch_legacy` | 18 |
| `core/memory/catch_log/test_scratch` | 6 |
| `barn/scratch` | 3 |

## Status of each file

| Status | Files | Meaning |
|---|---|---|
| Called by code | 2 | `scratch/adversarial_stress_gauntlet.py` (run by `run_unified_test_suite.sh`) and `scratch/speech_queue.txt` (read by `voice_daemon.py` and `agent_comms_pipeline.py`). These are working parts kept in a scratch folder. |
| Cited by docs only | 13 | Named in an audit, plan or receipt as the code that produced a result, but nothing runs them now. Examples: `run_fresh_z3_gauntlet.py`, `universal_misc_audit_20261124.py`, `z3_smt_formal_verifier_harness.py`. They are the evidence behind those audits, so keep them. |
| Duplicate | 2 | `scratch/universal_misc_audit_20261124.json` matches `memory/catch_log/UNIVERSAL_MISC_AUDIT_RECEIPT_20261124.json`; `labs/scratch/scavenger_report.md` matches two task logs. |
| Unreferenced | 84 | Nothing in the repo names them. They're candidates for the Barn, under the quarantine rules: move intact, record in the ledger, never delete. |

## Wiring gap found

- **The reality gate calls a file git has never had.** `reality_gate.sh` (line 69) runs `core/ops/scripts/verify_golden_groundedness.py`, which isn't in this checkout or in any git history. So the golden-groundedness gate can only pass where that file exists outside git, presumably the Mac. This also explains one of the gate failures seen in the cloud on 2026-12-04.
- **The harness that does exist isn't wired in.** AGENTS.md §6.4 names `scratch/golden_groundedness_harness.py`, which exists, but no code runs it.

The fix needs one decision: commit the Mac's `verify_golden_groundedness.py`, or point the gate at the harness that exists.

## Recommendations (not done; each needs a go-ahead)

1. Move the two files that code calls out of scratch and into `core/ops/`, and update their callers.
2. Leave the 13 evidence files where they are, or move them next to the audits that cite them.
3. Send the 84 unreferenced files to the Barn under §10.5, after a final check on the Mac for callers that live outside git.
