# Asset audit, Daxx seat: databases (phase 2) and logs (phase 3)

Repo @ cc05012. Read-only: this audit wrote nothing to the repo. Another session committed 12b2d8c during the audit, and the tree is clean. Git history starts 2026-11-19, so commit dates are not creation dates.

## Phase 2: databases

The checkout has 2 local databases. Searched by extension, SQLite magic bytes, directory name and tar contents.

| Store | Contents | Integrity | Used by code? |
|---|---|---|---|
| memory/tri_brain/merkle_db.sqlite (36,864 B, tracked despite .gitignore) | lineage_nodes 2 rows, global_evidence_registry 1 row | `integrity_check` ok. Node hashes, parent links and Merkle root recompute | No. No code names it. It is an orphan snapshot |
| barn/data_center/research/lancedb_vault | 1 table, demo_vectors: 3 rows, 4-dim vectors ("first/second/third") | Opened with lancedb 0.42.1 (from a copy) | Written by lancedb_demo_create.py. Every reader (retain_recall.py, live_quad_research_engine.py, multitask_orchestrator.py, cloud_mcp_server.py) points at data_center/research/lancedb_vault, which does not exist |
| world_file.db | Not in the checkout (`*.db` is ignored) | n/a | 33 code files, at least 4 different paths |
| Mongo (Customer-Churn-Prediction) | Remote Atlas only, no dump | n/a | backend/database.py |
| Prisma dev.sqlite, Neon, SurrealDB | Not present | n/a | config or remote clients only |

- The Mac catalog (memory/intelligence/db_catalog.json) lists 103 SQLite DBs and only 1 is here. Code names 48 DB files, and none of them exist in the checkout.
- **Earlier world_file.db error:** reality_gate.sh line 74 queries that file with the `sqlite3` CLI. Here the file is missing and the CLI is not installed.
- No DuckDB, Chroma, Redis, LMDB or FAISS stores.

## Phase 3: logs

554 files (179 .jsonl, 375 .log), 225 MB, all tracked. 79 match .gitignore but are tracked anyway. 175 are empty. docs/ has none.

| Finding | Evidence |
|---|---|
| knowledge_objects.jsonl chain | Intact. 25 records (24 KOs + 1 retraction), head 3d45aae2. Checked with `retain_recall.py verify` (exit 0) and a separate re-implementation |
| activity_trace.jsonl chain | Intact, 22 records |
| evidence_ledger.jsonl | Chain intact (40 rows). Signatures not checked: the key dir is missing, and the tracked tri_brain public keys verify no row. 47 evidence paths missing, 26 drifted |
| quarantine_ledger.jsonl (memory/intelligence) | 48 of 4,626 rows are chained, and all links match. All 47 HMACs verify with the **fallback secret hard-coded in src/native/upgp_seccomp_native.c**, so they can be forged |
| turn_ledger.jsonl | Not hash-chained. Edits would go undetected |
| Large files | 13 files of 1 MB or more. Biggest: MASTER_CATCH.jsonl 77 MB, persona_lock_training.log 24 MB, CATCH_01/02/03 about 19 MB each |
| Duplicates | 3 identical task-*.log files. The chunks/transcript* folders are byte-exact splits of transcript.jsonl and transcript_full.jsonl (10.5 MB duplicated) |
| Unparseable lines | 112 files, mostly chunk-boundary splits. overlap_audit.jsonl is pretty-printed JSON, autonomous_cycles_24_7.jsonl is plain text, CATCH files have 1 to 20 fragments each |
| Writers | By basename search: 127 named in live code, 4 only in tests, 107 only in archived or scratch code, 316 in nothing (289 of those are task-N.log HTTP access logs) |

## Needs the owner's decision
1. 23 private-key .pem files are tracked in git (core/memory/tri_brain/keys, barn/archives/xoras_dot_home). Rotate them and purge them from history?
2. Replace the hard-coded HMAC fallback secret in upgp_seccomp_native.c.
3. Choose one world_file.db path, and decide whether the reality gate should need a DB that is never committed.
4. LanceDB: fix the reader paths, or retire the demo vault.
5. Remove or archive merkle_db.sqlite and the duplicate transcript chunks.
6. Untrack the large CATCH logs and the 79 gitignored logs?
7. Should turn_ledger be hash-chained?

Not checked: lineage-node HMACs and Ed25519 evidence signatures (keys absent), and the live state of the Mac DBs.
