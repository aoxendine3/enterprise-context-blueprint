# Proposal: clarity edits to AGENTS.md and ROOTS.md

Status: **proposed, not applied.** Both files are locked (AGENTS.md §11.1). Only Anthony authorizes a change. The change itself is unlock, edit, then `identity_scope_guard.py --seal`.

Source: `claims_guard.py AGENTS.md ROOTS.md` on 2026-12-04 reports 18 findings, measured against `docs/standards/COMMUNICATION_STANDARD.md`. Five are rules or names, not claims, and we recommend keeping them. The checker can't tell a requirement from a claim, which is why a person reviews this list.

| # | File | Now | Proposed | Why |
|---|---|---|---|---|
| 1 | both | `STATUS: METICULOUS // FLAME-TESTED // CERTIFIED FOR ACTIVE PRODUCTION` | `STATUS: in force. Verified by bash ops/scripts/reality_gate.sh (receipt: memory/catch_log/REALITY_GATE_RECEIPT.json)` | Points to the check instead of asserting the result |
| 2 | AGENTS §1 | `We run 100% local-first on physical Apple Silicon M4` | `We run local-first, on Apple Silicon M4 and the Windows node. A hosted service is used only on Anthony's explicit command.` | Matches the standing knowledge object, and the Windows node is real. Note: `core/ops/cloud/qdrant_client.py` defaults to a hosted Qdrant cluster. |
| 3 | AGENTS §1 | `provide production-ready solutions` | `provide solutions with their tests and receipts, and say plainly what isn't tested yet` | Defines the bar instead of naming it |
| 4 | AGENTS §4 | `real-time input intake` | `turn-by-turn input intake` | Describes the behavior |
| 5 | AGENTS §4 | `with zero data loss` | `nothing is deleted; raw sources stay readable (§11.3)` | Restates the actual rule |
| 6 | AGENTS §7 | `To guarantee Kokoro M4 ... sounds natural` | `So Kokoro speech sounds natural and fits a corporate presentation:` | It's a goal, not a guarantee |
| 7 | AGENTS §7.1 | `to guarantee the crisp long 'i' sound` | `to get the long 'i' sound` | Same |
| 8 | AGENTS §7.3 | `canonical locked zero-gap pipeline` | `canonical locked pipeline` | The measured gap is given in the next sentence (<0.50 s) |
| 9 | AGENTS §7.3 | `to guarantee zero voice collisions` | `so only one voice plays at a time` | Describes what the lock does |
| 10 | ROOTS | `To guarantee natural sounding speech` | `For natural-sounding speech` | Same as 6 |
| 11 | ROOTS | `with real-time Three.js wave geometry` | `with Three.js wave geometry driven by the audio` | Describes the behavior |
| 12–15 | both | `certified and admitted to the Golden List` | **Keep** | A process step, not a claim |
| 16 | AGENTS §9 | `Require 5x-10x improvement over existing market alternatives` | **Keep, and add**: "measured on a named benchmark, with the receipt" | A requirement; the addition makes it checkable |
| 17 | AGENTS §11.3 | `Lossless Retain & Recall` | **Keep the name** | Section 11.3 defines what lossless means (append-only, retract never deletes) |
| 18 | ROOTS | second `CERTIFIED` in the status line | Covered by 1 | |

Also proposed: a §12 that adopts `docs/standards/COMMUNICATION_STANDARD.md` by reference, so the standard carries the constitution's authority.
