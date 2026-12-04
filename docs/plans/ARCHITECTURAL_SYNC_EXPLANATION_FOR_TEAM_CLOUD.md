# ARCHITECTURAL CLARIFICATION FOR TEAM CLOUD: "SYNCED" DEFINITION & CONCURRENCY BOUNDARIES
### DOCUMENT IDENTIFIER: `ARCH-SPEC-SYNC-DEFINITION-20261024`
### GOVERNANCE: XORAS SYSTEMS // SOVRA ZERO-TRUST AUTONOMOUS WORKFORCE STANDARD
### AUDIENCE: Google Cloud Team, DAXX Cloud Brain Architects, Anthony (Xoras/CEO)

---

## 1. The Core Question

> **"Does 'synced' mean they share files through Git, share memory, or message each other live? Those are very different, and the answer decides what can go wrong, like two machines editing the same thing at once."**

---

## 2. Direct Answer: The 3 Distinct Layers of "Sync"

In XORAS Systems, **"synced" does NOT mean a sloppy shared folder, an open Git branch where conflicts collide, or physical RAM chips shared over the internet.** That would cause write-after-write hazards, race conditions, and corrupted files.

Instead, we enforce a **strict three-tier synchronization model** where each boundary has its own physics, protocol, and conflict elimination guarantee:

```mermaid
flowchart TD
    subgraph Layer_1 ["1. INTRA-NODE (Within the Mac M4 Machine)"]
        direction TB
        L1_DESC["SHARED PHYSICAL MEMORY (Zero-Copy HexCells)\n• POSIX mmap with MAP_SHARED\n• 512-byte cache-aligned cells\n• Sub-microsecond ring buffer\n• Lock: POSIX kernel atomic locks"]
    end

    subgraph Layer_2 ["2. INTER-NODE LAN (Mac M4 <---> Bare-Metal Windows Node)"]
        direction TB
        L2_DESC["LIVE CRYPTOGRAPHIC MESSAGE PASSING (Zero-Trust RPC)\n• Port 11435 Sovereign Auth Gateway\n• HMAC-SHA256 Signed X-SOVRA-DEEP-LOCK\n• Drift window < 5.0s, nonce replay tracking\n• Windows Node does NOT edit Mac files directly!"]
    end

    subgraph Layer_3 ["3. LOCAL-TO-CLOUD (Mac M4 <---> Google Cloud Vertex AI DAXX)"]
        direction TB
        L3_DESC["ASYMMETRIC DIRECT RPC DISPATCH (Client-to-Brain Protocol)\n• Local M4 sends mission directives via Google ADK\n• Cloud DAXX reasons & returns immutable code/verdicts\n• Cloud DAXX CANNOT write to Mac disk directly.\n• Local Sentry (Vance) audits, compiles, & commits."]
    end

    subgraph Layer_4 ["4. STATE REST & ARCHIVE (Cross-System Durability)"]
        direction TB
        L4_DESC["MERKLE-JOURNALED GIT & THE BARN (Append-Only Ledgers)\n• Local Git repository is strictly append-only receipts\n• Write permissions are single-writer locked\n• Solana on-chain attestation anchors the Merkle root"]
    end

    Layer_1 --> Layer_2
    Layer_2 --> Layer_3
    Layer_3 --> Layer_4
```

---

## 3. Detailed Breakdown of the Three Synchronization Pathways

### A. Level 1: What is "Shared Memory"? (Strictly Intra-Node on M4)
*   **Where it lives:** Exclusively inside physical Apple Silicon M4 unified memory.
*   **How it works:** Local agents (Maxx, Clara, Jarvis, Vance) communicate via POSIX `mmap` with `MAP_SHARED` (`core/ops/native/build/libsovra_simd.dylib`).
*   **Data structure:** 512-byte **HexCells** aligned to 64-byte L1 cache-line boundaries.
*   **Concurrency protection:** No two agents write to the same cell simultaneously. Ring buffer pointers advance atomically using CPU compare-and-swap (CAS). If two agents need to speak, the atomic directory lock `/tmp/coreaudio_single_speaker.lock` serializes audio playback.
*   **Can the Cloud or Windows touch this RAM?** **No.** Hardware RAM cannot span an IP network.

### B. Level 2: How Does the Mac Sync with the Windows Node? (Live Cryptographic Messaging)
*   **Where it lives:** Local Gigabit LAN between Mac (`192.168.1.x`) and Windows Bare-Metal Node (`192.168.1.211`).
*   **How it works:** Live message-passing over port `11435` via [`sovereign_auth_gateway.py`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/ops/scripts/sovereign_auth_gateway.py).
*   **Conflict Prevention:**
    - The Windows node **NEVER mounts or edits the Mac's file system directly**.
    - The Windows node is treated as a high-compute worker (running off-grid 18,432-D AVX-512 SIMD and bare-metal Ollama on port `11434`).
    - Requests require an `X-SOVRA-DEEP-LOCK` HMAC-SHA256 token generated with a shared secret and a nanosecond timestamp. If the timestamp drifts $> 5.0\text{ seconds}$ or a nonce is reused, the gateway drops the packet immediately with HTTP 401.

### C. Level 3: How Does the Mac Sync with Google Cloud DAXX? (Asymmetric Direct RPC)
*   **Where it lives:** Between the local M4 workstation and Google Cloud Vertex AI (`Project: 262277406581`, Location: `us-central1`, `Gemini 2.5 Pro`).
*   **How it works:** Live HTTPS message passing via [`ops/scripts/daxx_direct_runner.py`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/ops/scripts/daxx_direct_runner.py) using `google.adk` and Google ADC credentials.
*   **Conflict Prevention:**
    - **Cloud DAXX does NOT write to Mac files or git branches directly.**
    - Cloud DAXX acts as the **Master Systems Architect & Reasoning Brain**. It accepts mission specifications, coordinates high-level planning, and emits structured plans, code blocks, and audit verdicts.
    - When the response arrives on the Mac, it is treated as a candidate artifact. The local Sentry agent (**Vance**) subjects the code to the **Four Ruthless Gates**:
      1. Anti-basic filter
      2. Immediate purpose check
      3. Dynamic sandbox compile & torture test
      4. Flawlessness verification
    - Only after passing local compilation and testing does the code get admitted to the workspace.

---

## 4. How We Prevent "Two Machines Editing the Same Thing at Once"

To ensure zero merge conflicts and zero file corruptions across machines:

1. **Single-Writer Rule for Code Files:**
   - Only the physical Mac M4 workstation writes to the local code tree (`workspaces/`, `ops/`, `docs/`).
   - Neither Google Cloud nor the Windows node have write-mounts to the Mac filesystem.
2. **Append-Only Ledgers for Memory:**
   - Agent memories and logs are strictly **append-only JSONL streams** (`memory/agent_logs/`, `memory/catch_log/`).
   - Writes are atomic appends with millisecond timestamps and unique UUIDs. There is no in-place overwriting of shared records.
3. **Receipt-Driven State Commits:**
   - Every major event produces a signed cryptographic receipt (e.g., [`GAUNTLET_PHASE_1_AUTONOMOUS_ENGINEERING_RECEIPT.json`](file:///Users/ajoxendine68/Desktop/SSOT_Agentic_Brain/memory/catch_log/GAUNTLET_PHASE_1_AUTONOMOUS_ENGINEERING_RECEIPT.json)).
   - State freezes compute a composite Merkle root over all active files and anchor that hash with a Solana attestation memo (`SOVRA:PHASE1_GAUNTLET:...`).
4. **Git as an Archive, Not an Uncontrolled Working Buffer:**
   - Git is not used as a chaotic live edit channel where two machines push and pull haphazardly.
   - Git serves as the immutable versioned timeline. Changes are staged, audited, and committed with Conventional Commit signatures only after local compilation passes 100%.

---

## 5. Summary Matrix for Team Cloud

| Question Dimension | Intra-Mac M4 | Mac <---> Windows Node | Mac <---> Google Cloud DAXX |
| :--- | :--- | :--- | :--- |
| **Communication Medium** | POSIX `mmap` Shared Memory | LAN HTTPS / TCP Socket | WAN HTTPS Vertex AI API |
| **Protocol** | 512-byte HexCells (SIMD) | `X-SOVRA-DEEP-LOCK` HMAC-SHA256 | Google ADK / Gemini 2.5 Pro |
| **Latency** | **1.59 microseconds** | **0.8 - 2.5 milliseconds** | **0.5 - 2.0 seconds** (Reasoning) |
| **Can it edit the same file?** | No (Single writer per cell) | **No** (Windows never touches Mac disk) | **No** (Cloud emits text, Local writes) |
| **Failure Mode** | Process abort / Lock timeout | Connection timeout / 401 drop | Cloud API retry / Local fallback |
| **Data Integrity Proof** | CPU Atomic Compare-and-Swap | HMAC-SHA256 Nonce Verification | Local Blackbox Sentry (Vance) Test |
