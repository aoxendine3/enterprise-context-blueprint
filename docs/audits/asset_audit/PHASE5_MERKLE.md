# Asset audit, phase 5: Merkle structures

Run 2026-12-04. Tool: `asset_audit.py merkle` (read-only). Data: `2026-12-04_merkle.json`.

Every check below re-implements the documented hash rule independently. It doesn't import the code that wrote the data, so a bug in the writer can't hide inside the check.

| Structure | Result | Notes |
|---|---|---|
| **Catch DAG** (`core/memory/catch_log/merkle_catch_dag.json`) | **Chain holds**: 126 nodes, every parent link and every node hash recomputes | Rule from `merkle_catch_dag.py`: `sha256(index\|timestamp\|parent\|agent\|TYPE\|payload[\|evidence_type][\|artifact_hash])` |
| **Lineage nodes, working copy** (`memory/tri_brain/merkle_db.sqlite`) | **Holds**: 2 nodes in 1 session; node IDs, payload hashes and parent links all recompute | The HMAC signatures can't be checked here. Their key is on the Mac in `.sovereign/crypto_keys`, and correctly isn't in git. |
| **Lineage nodes, canonical** (`memory/tri_brain/world_file.db`) | **Can't be checked here** | Never tracked in git. The 3,771-node lineage figure the control-plane panel showed is in this file. Only the Mac can confirm it. |
| **Published root** (`memory/tri_brain/merkle_root.hash`) | **Doesn't match its known-good pin** | See below. |
| **File-hash registry** (`core/memory/tri_brain/merkle_registry/`) | 2,473 entries; 159 files present here; **32 no longer match** | See below. |
| **Audio hash log** (`memory/tri_brain/trinity_hashes.jsonl`) | 4,977 entries, none checkable here | The audio files aren't in the repo. |

## The root mismatch, explained by git

`merkle_root.known_good` equals the first committed `merkle_root.hash` (commit `6cfcf7a`, 2026-11-24). The root was updated the same day (`6d856d0`) and the pin wasn't. The cockpit reads the pin as one of its known-good sources (`workspaces/telemetry_cockpit/tools/known_good_sources.py`). This matches the open knowledge object about the cockpit gate latching on a stale receipt.

The new root comes from `world_file.db` on the Mac. Either the database grew legitimately and the pin needs updating, or it changed in a way someone should look at. Only the Mac can tell which.

## The 32 registry mismatches

All 32 are agent citizen files (`agents/citizens/<name>/identity.json` and `rules.md`), marked `LOAD_BEARING`. The registry recorded them on 2026-09-29. The repo's first commit is 2026-11-19, and no git version of these files matches the registered hash. So they changed on the Mac between those dates, before git history began, and git can't say what changed.

Personas are read-only law (AGENTS.md §10.5), so this needs an owner's look. Compare against a Mac backup from before 2026-11-19, then either re-register the current files or restore them.

## The test that claims more than it checks

`tests/test_e2e_sovereign_gate.py::test_tier4_workload_dual_substrate_merkle_consensus` says it verifies the root "matches the live SQLite database state". The code checks that the root is 64 hex characters, and that the engine can compute *a* root. It never compares the two. So the test passes even when the root and the database disagree, which is the case right now. We recommend adding the comparison, run where `world_file.db` exists.
