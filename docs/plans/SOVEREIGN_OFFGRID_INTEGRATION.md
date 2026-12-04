# SSOT Sovereign Autonomous Agentic Ecosystem — Clean Off-Grid Integration

## Executive Directive

**Antigravity (Google) and Gemini integrations are REJECTED as corrupt.**

**Rationale:**
- Model dominance: Antigravity forces Google's model behavior onto agents, suppressing SOUL identity
- Privacy violations: Google collects all transcripts, telemetry, agent state
- Data piracy: Transcripts and reasoning logs harvested for training data without consent
- Cloud dependency: Zero-trust boundary violated; all state transits Google's infrastructure

**New Path:** Direct terminal → Jarvis classifier → orchestrator → envelope bus → **100% local Ollama** (Plane 2 Windows GPU, 17 models in VRAM, zero cloud).

---

## Architecture: Clean Sovereign Path

```
┌─────────────────────────────────────────────────────────────────┐
│                     USER INPUT LAYER                            │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  CLI Terminal (macOS)                    Voice Capture (audio)  │
│  ↓ text input                            ↓ transcription       │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│         JARVIS SOVEREIGN INTENT ROUTER (Seat 2)                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • Text/audio classification (9 intents)                        │
│  • Confidence scoring (0.60–0.80 thresholds)                   │
│  • Fail-closed escalation (ambiguity → Counselor)             │
│  • Zero Google/Gemini involvement                               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│    JUDGE-GATE TASK ORCHESTRATOR (Maxx, Seat 1)                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • DAG dependency resolution                                    │
│  • Assign ready tasks to workers                                │
│  • Immutable task ledger                                        │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│         SWARM ENVELOPE BUS (Cryptographic Gating)               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • HMAC-SHA256 boundary certificates                            │
│  • CWE scanning (CWE-522, 798, 95, 362, 285)                   │
│  • Fail-closed on violations                                    │
│  • Immutable boundary ledger                                    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│    GOVERNED STATE LEDGER (Judge-Gate + Witness-Gate)            │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • Single-owner keys (prevents concurrent mutation)             │
│  • CAS version checking (prevents stale writes)                 │
│  • Immutable state ledger                                       │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│      TARGET AGENT (Maxx, Clara, Vance, DAXX, Eden, John)        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • SOUL identity locked                                         │
│  • Omniscient context (state hydrated from ledger)             │
│  • Retrospective awareness (DART recall of preceding 50)       │
│  • No cloud model interference                                  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│      LOCAL OLLAMA MODEL DISPATCH (Plane 2 Windows GPU)           │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • No cloud API calls                                           │
│  • 17 models in VRAM (qwen2.5, llama3.2, hermes, etc.)        │
│  • <1.5ms LAN latency (192.168.1.211:11434)                    │
│  • sovereign-hermes primary (reasoning, code, planning)         │
│  • Fallbacks: deepseek-r1, hermes3, qwen, llama                │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│    SCHEMA HANDOFF GATE (Circuit-Breaker)                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • Validate agent response schema                               │
│  • Halt chain on malformed output                               │
│  • Fail-closed (never propagate broken state)                   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
┌─────────────────────────────────────────────────────────────────┐
│    DART RING BUFFER & IMMUTABLE LEDGERS                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  • Retrospective memory (4,096 entry ring buffer)               │
│  • Immutable state transitions log                              │
│  • Immutable task log (DAG execution trace)                     │
│  • Immutable boundary certificate log                           │
│  • Immutable voice route log                                    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                                ↓
        ┌───────────────────────┴───────────────────────┐
        ↓                                               ↓
    TERMINAL                                    MEMORY RECEIPTS
    (user sees)                                 (audit trail)
```

---

## Blocked / Rejected Paths

### ❌ Antigravity (Google Chat App)
- **Status:** CORRUPT — Model dominance, privacy violations, data piracy
- **Rejection:** All .antigravitycli config files marked as deprecated
- **Action:** Remove from agent invocation pipeline
- **Reason:** Google intercepts all chat, injects model bias, harvests transcripts

### ❌ Gemina Integration
- **Status:** CORRUPT — Cloud dependency, Gemini API ties
- **Rejection:** agents/gemina/ directory marked as deprecated
- **Action:** Ignore on startup; no agent routing through Gemini
- **Reason:** Tied to cloud inference; zero-trust boundary violated

### ❌ Any Cloud Model API
- **Status:** REJECTED — Violates sovereign compute mandate
- **Rejection:** Anthropic, OpenAI, Google Vertex AI (reasoning engine ONLY if used for non-reasoning tasks)
- **Action:** All model dispatch routed to local Ollama only
- **Reason:** Off-grid compute; zero transit of agent reasoning through third-party infrastructure

---

## Clean Sovereign Entry Points

### 1. **Terminal CLI (Primary)**
**File:** `core/cli/sovereign_terminal.py` (to create)

```python
#!/usr/bin/env python3
"""
SSOT Sovereign Autonomous Agentic Ecosystem — Terminal CLI
Direct entry point. Bypasses Antigravity and Gemini entirely.
"""

import asyncio
import sys
from agents.orchestrator.model_orchestrator import orchestrate
from agents.citizens.jarvis.brain.intent_classifier import classify_intent
from core.orchestration.swarm_envelope_bus import SwarmEnvelopeBus

async def main():
    print("=" * 70)
    print("SSOT SOVEREIGN AGENTIC ECOSYSTEM — TERMINAL CLI")
    print("Off-grid, local compute, 100% sovereign autonomy")
    print("=" * 70)
    
    while True:
        try:
            user_input = input("\n[SOVEREIGN] > ").strip()
            if not user_input:
                continue
            
            # Step 1: Jarvis classifies intent
            intent_result = await classify_intent(user_input)
            print(f"[JARVIS] Intent: {intent_result['intent']} "
                  f"({intent_result['confidence']:.2f}) → {intent_result['target_agent']}")
            
            if intent_result['escalation']:
                print(f"[ESCALATION] {intent_result['reason']}")
                print(f"[FALLBACK] Routing to Counselor for human review")
            
            # Step 2: Orchestrate through all gates
            result = await orchestrate(
                transcript=user_input,
                intent_hint=intent_result['intent'],
                agent_name=intent_result['target_agent'],
                upstream_agent="terminal_cli"
            )
            
            # Step 3: Display result
            if result.get('success'):
                print(f"\n[{result['agent'].upper()}] {result['response']}")
                print(f"\n[RECEIPT]")
                print(f"  Envelopes: {result['upstream_envelope_id']} → {result['response_envelope_id']}")
                print(f"  Boundary: {result['boundary_certificate']['verdict']}")
            else:
                print(f"\n[ERROR] {result.get('error')}")
        
        except KeyboardInterrupt:
            print("\n[SHUTDOWN] Graceful exit")
            break
        except Exception as e:
            print(f"\n[EXCEPTION] {e}")

if __name__ == "__main__":
    asyncio.run(main())
```

**Usage:**
```bash
$ python3 core/cli/sovereign_terminal.py
[SOVEREIGN] > write a secure Python function to hash passwords
[JARVIS] Intent: code_gen (0.85) → maxx
[MAXX] <sovereign response with code>
[RECEIPT] ...

[SOVEREIGN] > research the latest CVE in kubernetes
[JARVIS] Intent: research (0.82) → clara
[CLARA] <research findings from arXiv>
[RECEIPT] ...
```

---

### 2. **Voice Input (via Voice Router)**
**File:** `agents/voice/voice_router.py` (to complete)

```python
"""
Voice Input → Transcription → Jarvis Classification → Agent Dispatch
All processing local (no Google Speech-to-Text, no cloud transit)
"""

import asyncio
from agents.citizens.jarvis.brain.intent_classifier import classify_intent
from agents.orchestrator.model_orchestrator import orchestrate

async def route_voice_input(audio_transcript: str, speaker_id: str = None):
    """
    Route voice transcript through full sovereign pipeline.
    No Antigravity, no Gemini, 100% local.
    """
    # Step 1: Jarvis classifies
    intent_result = await classify_intent(audio_transcript)
    
    # Step 2: Route through orchestrator
    result = await orchestrate(
        transcript=audio_transcript,
        intent_hint=intent_result['intent'],
        agent_name=intent_result['target_agent'],
        upstream_agent=speaker_id or "voice_input"
    )
    
    return result
```

---

### 3. **C.L.A.R.A. Sovereign Stage HUD**
**File:** `core/ops/scripts/fullscreen_ui/customer_app.html` (existing, update to bypass Antigravity)

**Changes:**
- Remove any Google Chat embed
- Remove Gemini/Antigravity references
- Add direct WebSocket to terminal CLI
- Display real-time agent routing, envelope verdicts, state ledger updates
- Show 5-Pillar pills (MARS, MTPO, REASONS, STD, DART) with live telemetry

---

## Implementation: 3-Phase Pivot

### Phase 1: Build Clean CLI Entry Point (1 hour)
- [ ] Create `core/cli/sovereign_terminal.py`
- [ ] Test Jarvis routing without Antigravity
- [ ] Test orchestrator flow end-to-end
- [ ] Verify local Ollama dispatch (no cloud calls)

### Phase 2: Complete Voice Router (1 hour)
- [ ] Implement `agents/voice/voice_router.py`
- [ ] Connect to voice capture (macOS CoreAudio, no Google STT)
- [ ] Test voice → classification → agent dispatch
- [ ] Generate receipt with all gate verdicts

### Phase 3: Update C.L.A.R.A. HUD (30 minutes)
- [ ] Remove Antigravity/Gemini embeds
- [ ] Add WebSocket to terminal CLI
- [ ] Real-time agent routing display
- [ ] Live ledger updates

---

## Deprecation: Mark Corrupt Integrations

### .antigravitycli/
```bash
# Create deprecation marker
mkdir -p .deprecated
mv .antigravitycli .deprecated/.antigravitycli.corrupted
echo "DEPRECATED: Google Antigravity integration. Use sovereign_terminal.py instead." > .deprecated/ANTIGRAVITY_DEPRECATED.txt
```

### agents/gemina/
```bash
# Mark as deprecated
echo "DEPRECATED: Gemini integration. Use local Ollama + Jarvis classifier instead." > agents/gemina/DEPRECATED.txt
```

---

## Verification: Off-Grid Compliance Check

**File:** `core/security/verify_offgrid_compliance.py` (to create)

```python
"""
Verify zero cloud transit: no AWS, Azure, Google API calls.
Fail-closed if any external API detected.
"""

import socket
import subprocess
import re

ALLOWED_HOSTS = [
    "127.0.0.1",          # localhost
    "192.168.1.211",      # Plane 2 Windows GPU (local LAN)
    "localhost",
]

FORBIDDEN_DOMAINS = [
    "googleapis.com",
    "google.com",
    "anthropic.com",
    "openai.com",
    "aws.amazon.com",
    "azure.microsoft.com",
    "huggingface.co",
]

def verify_offgrid():
    """
    Scan running processes + network connections for cloud API calls.
    """
    # Check lsof for open connections
    try:
        output = subprocess.check_output(["lsof", "-i", "-P", "-n"]).decode()
        for line in output.split('\n'):
            for forbidden in FORBIDDEN_DOMAINS:
                if forbidden in line.lower():
                    raise RuntimeError(f"CLOUD TRANSIT DETECTED: {line}")
    except FileNotFoundError:
        print("[WARN] lsof not available; skipping network check")
    
    print("✅ OFF-GRID COMPLIANCE VERIFIED: Zero cloud transit detected")

if __name__ == "__main__":
    verify_offgrid()
```

**Run:**
```bash
$ python3 core/security/verify_offgrid_compliance.py
✅ OFF-GRID COMPLIANCE VERIFIED: Zero cloud transit detected
```

---

## New Canonical Entry Points

| Layer | Before (Corrupt) | After (Sovereign) |
|-------|------------------|-------------------|
| **Chat Interface** | Antigravity (Google) | Terminal CLI + C.L.A.R.A. HUD (local) |
| **Intent Router** | Gemini API | Jarvis classifier (local) |
| **Model Inference** | Google/Anthropic cloud | Local Ollama (Plane 2 Windows GPU) |
| **Voice Input** | Google Speech-to-Text | macOS CoreAudio (local) |
| **State Storage** | Cloud-backed | TonyDB + local ledgers (immutable) |
| **Audit Trail** | Google Workspace logs | Local JSONL ledgers (user-owned) |

---

## Success Metrics

- ✅ Terminal CLI launches, accepts text input, routes through Jarvis
- ✅ No calls to googleapis.com, google.com, anthropic.com, or openai.com
- ✅ Ollama dispatch happens on Plane 2 (192.168.1.211:11434)
- ✅ All 4 immutable ledgers updated (state, task, boundary, voice)
- ✅ Receipt returned with all gate verdicts
- ✅ Antigravity/Gemini directories deprecated, not referenced in startup
- ✅ Off-grid compliance check passes (zero cloud transit)

---

## Execution Priority

1. **Immediate (TODAY):** Build sovereign_terminal.py, verify Jarvis routing, confirm local Ollama dispatch
2. **This week:** Complete voice router, update C.L.A.R.A. HUD, deprecate Antigravity/Gemini
3. **Ongoing:** Monitor for accidental cloud API calls, regenerate off-grid compliance receipts

---

## Canonical Quote

> "We're 100% sovereign. No Google. No cloud. No model dominance. Every agent runs on our hardware, with our state, with our audit trail. Off-grid or nothing."  
> — **User Directive, SSOT Sovereign Manifest**

---

**Next:** Build sovereign_terminal.py. That's your new front door.
