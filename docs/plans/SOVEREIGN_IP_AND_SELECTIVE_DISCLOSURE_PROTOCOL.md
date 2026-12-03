# XORAS Systems — Sovereign IP & Selective Disclosure Protocol

**Status:** ACTIVE GOVERNANCE PROPOSAL (For Executive & Patent-Counsel Review — Not Formal Legal Advice)  
**Author:** XORAS Collective (Maxx)  
**Date:** 2026-12-02  
**Canonical Path:** `docs/plans/SOVEREIGN_IP_AND_SELECTIVE_DISCLOSURE_PROTOCOL.md`

---

## 1. Executive Objective: "Verification Without Full Disclosure"

XORAS needs external engineers, investors, and researchers to **see the work and verify that it passes hard, falsifiable gates**, without surrendering:
1. **Trade secret protection** under the U.S. Defend Trade Secrets Act (**DTSA**, 18 U.S.C. § 1839(3)), or
2. **Patent eligibility and novelty** under **35 U.S.C. §§ 101, 102, and 112**.

The solution used by top deep-tech and security engineering organizations is **Dual-Layer Selective Disclosure**:
- **Show the Proof Surface:** Architecture diagrams, empirical gate receipts, isolated blackbox test harnesses, and comparative benchmarks (*proves it works*).
- **Patent the Observable Mechanism:** File a comprehensive U.S. Provisional Patent Application covering the concrete technical improvements (*protects how it works*).
- **Vault the Operational Know-How:** Keep tuned parameters, synthetic/DPO training corpora, failure-case datasets, internal playbooks, and unreleased runtime tuning strictly local and air-gapped from public repos and consumer AI tools (*preserves trade secrets*).

---

## 2. Empirical Exposure Baseline (2026-12-02 Audit)

An automated audit of the local `SSOT_Agentic_Brain` workspace established the exact current boundary:
- **Public Remote (`origin`):** `https://github.com/aoxendine3/enterprise-context-blueprint` is **public** (HTTP `200`).
- **Latest Public Commit:** `985a0ae3c` (`2026-12-01 19:05:22 -0500`), tracking **`6,898` files** (`4,208` in `core/`, `575` in `workspaces/`, `504` in `memory/`, `489` in `barn/`, `351` in `docs/`, `310` in `labs/`, `67` in `tests/`, `44` in `Xoras_agent_cards/`, `14` in `mtpo/`, `3` in `sovra_rust_bridge/`).
- **Unpushed Local State:** **`12,024` uncommitted/untracked local items** remain strictly local (including `barn/data_center/synthetic_training/`, `world_file.db`, `knowledge_objects.jsonl`, `pyproject.toml`, `ops/docker/Dockerfile.isolated`, `.github/workflows/ci.yml`, and the hardened `SeventhLayerGuard` bypass regression suite).

### Legal Implication of This Baseline
- **U.S. 12-Month Grace Period (35 U.S.C. § 102(b)(1)):** Anything already pushed to `enterprise-context-blueprint`, Medium (`medium.com/@xoras.systems`), or a public Gamma link constitutes a public disclosure. In the U.S., this starts a strict **12-month clock** from the earliest public commit/post date to file a patent application.
- **Foreign Absolute Novelty Trap (EU / China / PCT):** Jurisdictions without a grace period treat public GitHub commits as prior art on Day 0. Foreign patent rights on *already-pushed* commits are likely forfeited, **but new, unpushed improvements and unreleased subsystems remain eligible** if a priority application is filed *before* they are pushed or published.

---

## 3. Legal Mechanics Governing Software & AI IP

### 3.1 Trade Secrets (DTSA — 18 U.S.C. § 1839(3))
To enforce trade secret rights, the owner must prove:
1. Independent economic value from not being generally known, **and**
2. **"Reasonable measures" to maintain secrecy**.

**Critical Modern Vulnerabilities:**
- **Consumer AI Chat Leakage (*Trinidad v. OpenAI*):** Pasting proprietary source code, system prompts, weights, or unreleased roadmaps into consumer-tier AI web chats whose Terms of Service permit model training or lack strict enterprise confidentiality can legally destroy trade secret status by failing "reasonable measures."
- **Overbroad Secrecy Claims:** Courts reject blanket assertions that "everything is secret." You must maintain an explicit **Crown Jewel Classification Inventory** separating public assets from trade secrets.

### 3.2 Software Patents (*Alice/Mayo* § 101 & Written Description § 112)
- **Clearing *Alice* (§ 101):** Claims framed as abstract ideas ("governing AI agents on a computer") fail. Claims must target **specific technical improvements to computer functionality itself** — e.g., deterministic bounded ring-buffer memory management, Z3 formal cage-containment gating, constant-time native FFI verification against timing side-channels, and atomic capability-escrowed filesystem commits.
- **Provisional Depth (§ 112):** A provisional application only protects what it *enables* with technical specificity (data flow, state transitions, invariants, and algorithmic steps — not marketing summaries).

---

## 4. Three-Tier Asset Classification Matrix

| Tier | Protection Mechanism | Included XORAS Assets | Public Visibility Rule |
| :--- | :--- | :--- | :--- |
| **Tier 1: Public Proof Surface** | Copyright + Open-Source / Marketing Attribution | High-level 3-node diagrams, Gamma deck, Medium whitepaper, aggregate Reality Gate metrics (`9/9` pass, `4/4` side-channel axes), `exp001d` & `exp002` public harness concepts, `SeventhLayerGuard` AST-allowlist pattern | **Safe to show** for credibility and "eyes on the work" |
| **Tier 2: Patent-Candidate Mechanisms** | U.S. Provisional Patent Application (then Non-Provisional / PCT) | `DART` deterministic WAL + bounded ring-buffer cold spill + Merkle epoch seal + `Z3` cage containment; `IntentEscrow` + `MTPO` + `SovereignFileWriter` atomic commit gate; `XORAS_REQUIRE_NATIVE_CT=1` 4-axis side-channel CI gate; `UPGP v5.0` anti-replay/bit-flip falsification protocol | **Hold deeper specs, USENIX paper, video, and wiki** until provisional filing is reviewed with patent counsel |
| **Tier 3: Sovereign Trade Secret Vault** | DTSA "Reasonable Measures" (Local-Only / Encrypted / Air-Gapped) | `XMARS` / `Lead 9` synthetic & DPO training corpora (`barn/data_center/synthetic_training/`), tuned routing weights, gate-calibration thresholds, private adversarial red-team/bypass datasets, signing keys, `Xoras_agent_cards` internal prompts/seals, unreleased `5.0.0-rc.1` runtime tuning | **NEVER** push to GitHub, **NEVER** include in papers/videos, **NEVER** paste into consumer AI chats |

---

## 5. Mandatory Operating Procedures ("Reasonable Measures")

1. **Immediate Publication & Push Hold:**
   - Do **not** `git push` `SSOT_Agentic_Brain` directly to `aoxendine3/enterprise-context-blueprint`.
   - Hold the USENIX/NeurIPS paper, public walkthrough video, and wiki until patent counsel reviews the Tier-2 Provisional list and confirms the earliest public disclosure dates on `enterprise-context-blueprint`.
2. **Repository Separation (Public Showcase vs. Private SSOT Vault):**
   - Keep `SSOT_Agentic_Brain` strictly local / private remote only.
   - Export only explicitly cleared Tier-1 showcase artifacts (diagrams, sanitized receipts, public SDK/harness interfaces) to any public GitHub repository.
3. **Zero Consumer-AI Exposure Rule:**
   - Never paste Tier-3 code, weights, corpora, keys, or unreleased Tier-2 specifications into consumer-tier AI web interfaces.
   - Keep Tier-3 synthesis 100% local on Apple Silicon (M4 / Ollama) or strictly under zero-data-retention enterprise agreements.
4. **Pre-Release Gate Check:**
   - Before any commit, upload, or external demo: verify no `.env`, `.pem`, `.key`, `synthetic_training/`, `world_file.db`, or Tier-3 calibration files are staged, and run `bash ops/scripts/reality_gate.sh` to generate a verifiable Tier-1 receipt without exposing Tier-3 internals.
