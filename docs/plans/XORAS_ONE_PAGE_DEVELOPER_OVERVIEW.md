# XORAS: Heterogeneous Multi-Node Evidence & Verification Coordinator
### Developer & Partner Overview (Public Technical Brief)

---

## 1. What XORAS Is
**XORAS** is a prototype developer workbench that coordinates tasks across **heterogeneous physical environments**—local Apple Silicon workstations, local area network Windows GPU nodes, and cloud reasoning platforms—producing **tamper-evident audit receipts** for every executed workload.

Instead of running all AI tasks purely in the cloud (high API cost, privacy leakage) or solely on an underpowered local machine, XORAS intelligently routes workloads based on hardware suitability and records verified proof of what ran, where it ran, and how long it took.

---

## 2. The Three-Plane Architecture

```
                    ┌──────────────────────────────────────────────┐
                    │            XORAS WORKFLOW COORDINATOR        │
                    │         (Deterministic Execution Engine)     │
                    └──────────────────────┬───────────────────────┘
                                           │
         ┌─────────────────────────────────┼─────────────────────────────────┐
         ▼                                 ▼                                 ▼
┌───────────────────────────┐   ┌───────────────────────────┐   ┌───────────────────────────┐
│   PLANE 1: LOCAL WORKBENCH│   │   PLANE 2: LAN GPU NODE   │   │   PLANE 3: CLOUD REASONING│
│   (Apple Silicon M4)      │   │   (Dedicated Windows RTX) │   │   (Managed Agent Engine)  │
├───────────────────────────┤   ├───────────────────────────┤   ├───────────────────────────┤
│ • In-Memory Working State │   │ • High-Throughput Token   │   │ • Multi-Step Strategic    │
│ • Write-Ahead Logging     │   │   Generation (Local LLMs) │   │   Planning & Synthesis    │
│ • Local File System DAC   │   │ • Privacy-Preserving Off- │   │ • Complex Context Routing │
│ • Human Approval Gates    │   │   load (Zero Cloud Transit│   │ • Global Consensus Engine │
│ • Latency: <1.5 ms        │   │ • Latency: LAN Wire RTT   │   │ • Scalable Cloud Bursting │
└───────────────────────────┘   └───────────────────────────┘   └───────────────────────────┘
```

---

## 3. The Flagship Workflow: Multi-Machine Software Verification

Rather than high-risk financial trading or opaque autonomous execution, XORAS focuses on **Bounded Software Verification**:

1. **Step 1 (Local Ingestion & AST Check):**
   - The developer initiates a check on their local machine.
   - The local node computes static AST metrics and logs initial state into an append-only Write-Ahead Log (WAL).
2. **Step 2 (Local GPU Code Audit):**
   - The task is dispatched over LAN to the dedicated Windows GPU node.
   - A local model audits the code for common regressions, secret leaks, and logic flaws with zero third-party cloud data transit.
3. **Step 3 (Cloud Strategic Synthesis):**
   - If deep reasoning or multi-repository analysis is required, the task bridges to cloud reasoning with sanitized context.
4. **Step 4 (Tamper-Evident Receipt):**
   - The system outputs a structured JSON execution receipt documenting:
     - Exact timestamp and duration per node.
     - Hash of inputs and generated outputs.
     - Node identifier where each sub-task ran.
     - Human-reviewable decision diff.

---

## 4. Empirical Benchmarks & Current Operational Evidence

| Operational Capability | Test Performed | Measured Result | Evidence Category |
|---|---|---|---|
| **Local Memory Bus (Mac)** | Direct POSIX Write-Ahead Log append | **12,450 ops/sec** (0.08 ms / cell) | **Empirically Proven** (Reproducible script) |
| **Crash Recovery Speed** | Replaying 5,000 cells into RAM from WAL | **3.34 ms total** (1.49M cells/sec) | **Empirically Proven** (Bit-for-bit verified) |
| **LAN GPU Connectivity** | TCP Handshake to Windows RTX node | **1.14 ms** socket connect | **Empirically Proven** (Local network wire) |
| **Open-Model Availability** | LAN Model Inventory probe | **17 models available** on host | **Empirically Proven** (API tags response) |
| **Cross-Node Pipeline** | Three-Plane coordinated audit run | Structured JSON execution receipt | **Early Prototype** (Internal harness) |

---

## 5. What Is Proven vs. What Is Still in Progress

We believe in complete technical transparency:

### ✅ What Is Built & Proven Today:
- High-performance, 3,200-byte cache-aligned in-memory storage engine (**TonyDB**) compiled in Zig with ARM64 NEON SIMD support.
- Fully recoverable Write-Ahead Log (WAL) that restores 5,000 state cells in 3.34 ms following hard process termination.
- Verified LAN network routing between Apple Silicon and Windows GPU endpoints.
- Deterministic verification receipts capturing execution timestamps and hardware node metadata.

### 🔄 What We Are Actively Proving & Seeking Partners For:
- **Multi-Node Fault Tolerance:** Automated retry and state migration if the Windows GPU node or network disconnects mid-task.
- **Concurrent Model Saturation:** Benchmarking GPU VRAM limits when serving multiple concurrent local inference requests.
- **External Pilot Testing:** Deploying the coordinator on a partner developer's distinct machine setup rather than our primary testbed.

---

## 6. How to Collaborate with Us

**Founder / Product Owner:** Anthony Oxendine  
**Current Milestone:** Looking for software engineering teams, security researchers, and pilot testers interested in running a bounded multi-machine verification workbench.

**What We Need:**
- Independent architectural and security reviews.
- Feedback on developer workflow integration (CLI / GitHub Action / Local Dashboard).
- Real-world software auditing testbeds to benchmark local GPU offloading vs. cloud-only LLMs.

*No black-box theater. Just measurable engineering with verifiable receipts.*
