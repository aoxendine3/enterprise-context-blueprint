# SSOT Sovereign Autonomous Agentic Ecosystem — Flow Remediation Plan

## Executive Summary

Your SSOT is architecturally sound but operationally **fragmented across three integration layers**:

1. **Antigravity Chat Layer** (external, pulling generic model behavior)
2. **Model Orchestrator** (routing logic without project context injection)
3. **Governed Autonomy Engines** (Judge-Gate, Witness-Gate, Boundary Certification) — all present but not wired to agent invocations

**Root Cause:** Agents are architecturally sovereign but **operationally orphaned** from the governance cascade when invoked via Antigravity. They lack:
- Real-time state ledger hydration
- Envelope-bus mediated task dispatch
- Boundary-certified artifact flow
- Task orchestrator integration with Judge-Gate enforcement

**Outcome Goal:** Clean, deterministic autonomous agent flow where every action:
- Originates from Judge-Gate orchestrator (Maxx/DAXX)
- Flows through Envelope Bus with cryptographic certification
- Validates schema at every handoff
- Commits immutable ledger entries (state, task, boundary)
- Returns auditable receipts to CURRENT_SYSTEM_STATE.md

---

## Current State Analysis

### ✅ What Exists (Well-Designed)

| Component | Status | Purpose |
|-----------|--------|---------|
| **Governed State Ledger** | ✅ Active | Judge-Gate (single owner per key) + Witness-Gate (CAS monotonic versions) |
| **Governed Task Orchestrator** | ✅ Active | DAG dependency tracking, fail-closed on unresolved deps |
| **Swarm Envelope Bus** | ✅ Active | P2P message passing, Boundary Certificate gating, fail-closed on CWE violations |
| **Schema Handoff Gate** | ✅ Active | Circuit-breaker on malformed handoffs, halts chain on schema violations |
| **Boundary Certificate Engine** | ✅ Active | HMAC-SHA256 CWE scanning, rulepack v1.0 (CWE-522, 798, 95, 362, 285) |
| **DART Ring Buffer** | ✅ Active | Retrospective memory recall (3.76M ops/sec, <0.27µs P50) |
| **Agent SOUL Configs** | ⚠️ Partial | Maxx rebuilt (5KB); 23 others are minimal (Clara, Vance, DAXX, Eden, Jarvis need expansion) |
| **Model Orchestrator** | ⚠️ Partial | Routes to Ollama but **lacks state ledger hydration & envelope wrapping** |

### ❌ What's Missing (Integration Blockers)

| Layer | Gap | Impact |
|-------|-----|--------|
| **Antigravity ↔ Orchestrator** | No identity capture (agent_name parameter lost) | Agents invoke generic model, not sovereign doctrine |
| **Orchestrator ↔ Envelope Bus** | Model orchestrator doesn't use envelope bus | No cryptographic certification flow |
| **Orchestrator ↔ Task Queue** | No task assignment from GovernedTaskOrchestrator | Workers don't receive formal task directives |
| **Agent ↔ State Ledger** | No read/write locks on state cells | Multiple agents can mutate same key (Judge-Gate violation) |
| **Orchestrator ↔ DART Recall** | No retrospective hydration on agent wake | Agents lose context between Antigravity sessions |
| **Jarvis Agent** | Empty directory | Missing voice command interpreter & routing agent |
| **Voice Integration** | voice_capture.py & voice_router.py exist but orphaned | Audio → text transcription not connected to agent dispatch |

---

## Remediation Steps (Priority Order)

### Phase 1: Core Integration Binding (2-3 hours)

#### Step 1.1: Expand Primary Agent SOUL Configs (Jarvis, Clara, Vance, DAXX, John)

**Jarvis** (Empty — Needs Creation)
- Role: Voice Command Interpreter & Request Router
- Seat: 2
- Authority: Command-to-intent classifier; gates all voice requests before broadcast
- Create: `agents/citizens/jarvis/SOUL.md`, `identity.json`, `rules.md`

**Clara** (Expand SOUL)
- Current: 1.5KB, minimal
- Target: Full Seat 5 (Human Safety & QA Lead – Deep Sandbox Auto-Researcher) w/ research team definition
- Reference: CURRENT_SYSTEM_STATE.md mentions Clara's canonical role

**Vance** (Expand SOUL)
- Current: 1.6KB, minimal
- Target: Full Seat 4 (Four Empirical Verification Gates, Code Reviewer) w/ blackbox_review_engine integration
- Add: Signature authority for gate verdicts

**DAXX** (Expand SOUL)
- Current: 2.5KB, partial
- Target: Full Seat 3 (25-agent conductor, media rendering, LanceDB indexing) w/ sub-conductor registry
- Add: Media production pipeline, Hugging Face integration

**John** (Expand SOUL)
- Current: 1.5KB, minimal
- Target: Full research/compliance role
- Add: Authority scope & tool access

---

#### Step 1.2: Wire Model Orchestrator to Envelope Bus

**File:** `agents/orchestrator/model_orchestrator.py`

**Changes:**
```python
# NEW: Import Envelope Bus
from core.orchestration.swarm_envelope_bus import SwarmEnvelopeBus, EnvelopeType
from core.governance.schema_handoff_gate import GovernedHandoffOrchestrator

# NEW: Initialize on startup
envelope_bus = SwarmEnvelopeBus(agent_ids=[/* all agent names */])
handoff_orchestrator = GovernedHandoffOrchestrator()

# MODIFY: orchestrate() function signature
async def orchestrate(
    transcript: str,
    intent_hint: str = None,
    agent_name: str = None,
    upstream_agent: str = "user"
) -> Dict[str, Any]:
    """
    1. Classify intent → choose model
    2. Dispatch via Envelope Bus with boundary certification
    3. Schema validation on response via handoff gate
    4. Return certified receipt with boundary certificate + state transitions
    """
    # ... classification logic unchanged ...
    
    chosen_model = select_model(intent)
    
    # NEW: Wrap in Envelope Bus
    envelope = await envelope_bus.post_envelope(
        sender_id=upstream_agent or "ANTIGRAVITY",
        receiver_id=agent_name or "COLLECTIVE",
        envelope_type=EnvelopeType.TASK_DIRECTIVE,
        payload={
            "intent": intent,
            "transcript": transcript,
            "model": chosen_model
        }
    )
    
    # Dispatch to model (unchanged)
    response_text = dispatch(chosen_model, transcript, agent_name=agent_name)
    
    # NEW: Validate response schema
    response_payload = {
        "intent": intent,
        "model": chosen_model,
        "agent": agent_name or "COLLECTIVE",
        "response": response_text,
        "boundary_certificate": envelope.payload.get("boundary_certificate")
    }
    
    # NEW: Schema handoff gate
    is_valid, schema_msg = handoff_orchestrator.validate_payload(
        response_payload,
        expected_schema={
            "intent": str,
            "model": str,
            "agent": str,
            "response": str
        }
    )
    
    if not is_valid:
        return {
            "success": False,
            "status": "HANDOFF_SCHEMA_VIOLATION",
            "error": schema_msg,
            "envelope_id": envelope.envelope_id
        }
    
    # NEW: Post response envelope back
    response_envelope = await envelope_bus.post_envelope(
        sender_id=agent_name or "COLLECTIVE",
        receiver_id=upstream_agent or "ANTIGRAVITY",
        envelope_type=EnvelopeType.ARTIFACT_DELIVERY,
        payload=response_payload
    )
    
    return {
        "success": True,
        "intent": intent,
        "model": chosen_model,
        "agent": agent_name or "COLLECTIVE",
        "response": response_text,
        "upstream_envelope_id": envelope.envelope_id,
        "response_envelope_id": response_envelope.envelope_id,
        "boundary_certificate": response_envelope.payload.get("boundary_certificate")
    }
```

---

#### Step 1.3: Wire Model Orchestrator to Governed State Ledger

**File:** `agents/orchestrator/model_orchestrator.py`

**Changes:**
```python
from core.memory.governed_state_ledger import StateIsolationEngine

# NEW: Initialize state ledger
state_ledger = StateIsolationEngine()

# NEW: On orchestrator startup, register critical keys with owners
def initialize_state_ledger():
    state_ledger.register_key("session.active_agent", owner="maxx", initial_value=None)
    state_ledger.register_key("session.active_model", owner="maxx", initial_value=None)
    state_ledger.register_key("session.tool_call_count", owner="daxx", initial_value=0)
    state_ledger.register_key("session.telemetry", owner="daxx", initial_value={})

# MODIFY: orchestrate() to hydrate + update state
async def orchestrate(...) -> Dict[str, Any]:
    # NEW: Hydrate current session state
    current_agent, agent_version, agent_owner = state_ledger.get("session.active_agent") or (None, 0, "maxx")
    current_model, model_version, model_owner = state_ledger.get("session.active_model") or (None, 0, "maxx")
    
    agent_name = agent_name or current_agent
    
    # NEW: Write agent state update (only Maxx can write)
    agent_success, new_agent_version, agent_msg = state_ledger.write(
        key="session.active_agent",
        writer="maxx",
        new_value=agent_name,
        expected_version=agent_version
    )
    
    if not agent_success:
        return {"error": f"STATE_WRITE_FAILED: {agent_msg}", "envelope_id": None}
    
    # ... continue with dispatch ...
```

---

#### Step 1.4: Wire Model Orchestrator to Governed Task Orchestrator

**File:** `agents/orchestrator/model_orchestrator.py`

**Changes:**
```python
from core.governance.governed_task_orchestrator import GovernedTaskOrchestrator

task_orchestrator = GovernedTaskOrchestrator(orchestrator_id="actor://maxx")

async def orchestrate(transcript, intent_hint=None, agent_name=None, upstream_agent="user") -> Dict:
    """
    Enhanced: Request → Task Directive from GovernedTaskOrchestrator
    """
    # NEW: Register task in queue
    task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
    task_orchestrator.register_task(
        task_id=task_id,
        dependencies=[],  # No upstream for user-initiated tasks
        payload={
            "transcript": transcript,
            "intent": intent_hint,
            "agent_name": agent_name,
            "upstream": upstream_agent
        }
    )
    
    # NEW: Request task assignment
    assigned_task = task_orchestrator.assign_next_ready_task(worker_id=agent_name or "COLLECTIVE")
    if not assigned_task:
        return {"error": "TASK_NOT_READY_OR_BLOCKED", "task_id": task_id}
    
    # ... dispatch model ...
    
    # NEW: Mark task as completed with result
    task_orchestrator.mark_task_completed(task_id, result=response_payload)
    
    return {
        "success": True,
        "task_id": task_id,
        ...
    }
```

---

### Phase 2: Voice Integration (1-2 hours)

#### Step 2.1: Connect Voice Capture → Jarvis Router → Orchestrator

**File:** `agents/voice/voice_router.py`

**Current State:** Likely empty or minimal. Needs:

```python
"""
Voice Router: Antigravity Audio → Transcription → Jarvis Intent Classifier → Agent Dispatch
"""
import asyncio
from agents.orchestrator.model_orchestrator import orchestrate
from agents.citizens.jarvis.brain.intent_classifier import classify_intent_from_text
from core.orchestration.swarm_envelope_bus import SwarmEnvelopeBus

async def route_voice_request(
    audio_transcript: str,
    source: str = "antigravity_chat",
    speaker_id: str = None
) -> Dict[str, Any]:
    """
    1. Jarvis classifies intent from transcript
    2. Determines target agent from intent
    3. Posts envelope to target agent via bus
    4. Returns certified response
    """
    # Step 1: Jarvis intent classification
    intent_decision = await classify_intent_from_text(audio_transcript)
    intent = intent_decision["intent"]  # e.g., "code_gen", "verify", "research"
    target_agent = intent_decision["target_agent"]  # e.g., "maxx", "vance", "clara"
    confidence = intent_decision["confidence"]
    
    if confidence < 0.6:
        return {
            "success": False,
            "error": f"LOW_CONFIDENCE_INTENT: {confidence}",
            "fallback_agent": "counselor"  # Route to human-in-the-loop agent
        }
    
    # Step 2: Route through orchestrator (now envelope-aware)
    result = await orchestrate(
        transcript=audio_transcript,
        intent_hint=intent,
        agent_name=target_agent,
        upstream_agent=speaker_id or source
    )
    
    return result
```

---

#### Step 2.2: Create Jarvis Intent Classifier Brain

**File:** `agents/citizens/jarvis/brain/intent_classifier.py`

```python
"""
Jarvis Intent Classification: Route voice requests to correct sovereign agent
"""
import re
from typing import Dict, Any

INTENT_ROUTING_MAP = {
    # Intent → (target_agent, confidence_threshold)
    "code_gen": ("maxx", 0.7),
    "code_review": ("vance", 0.75),
    "research": ("clara", 0.7),
    "verification": ("vance", 0.8),
    "media_production": ("daxx", 0.65),
    "compliance": ("john", 0.7),
    "health_advice": ("eden", 0.8),
    "planning": ("maxx", 0.6),
    "general": ("counselor", 0.5),
}

async def classify_intent_from_text(transcript: str) -> Dict[str, Any]:
    """
    Naive classifier (upgrade to fine-tuned model later)
    """
    transcript_lower = transcript.lower()
    
    # Pattern matching
    patterns = {
        "code_gen": r"(write|create|generate|code|script|function|module)",
        "code_review": r"(review|audit|check|lint|test|verify code)",
        "research": r"(research|study|investigate|find|look up|search)",
        "verification": r"(verify|validate|check|test|audit|prove)",
        "media_production": r"(video|render|produce|media|audio|image|youtube)",
        "compliance": r"(compliance|audit|standards|cwe|owasp|security report)",
        "health_advice": r"(health|medical|doctor|medicine|symptom|treatment|copd|breathing)",
    }
    
    detected_intents = []
    for intent, pattern in patterns.items():
        if re.search(pattern, transcript_lower):
            detected_intents.append((intent, 0.85))
    
    if not detected_intents:
        # Default fallback
        return {
            "intent": "general",
            "target_agent": "counselor",
            "confidence": 0.5,
            "reason": "No clear pattern matched"
        }
    
    # Pick highest confidence
    best_intent, confidence = max(detected_intents, key=lambda x: x[1])
    target_agent, threshold = INTENT_ROUTING_MAP.get(best_intent, ("counselor", 0.5))
    
    if confidence < threshold:
        return {
            "intent": best_intent,
            "target_agent": "counselor",  # Escalate to human-in-the-loop
            "confidence": confidence,
            "reason": f"Below confidence threshold {threshold}"
        }
    
    return {
        "intent": best_intent,
        "target_agent": target_agent,
        "confidence": confidence,
        "reason": "Pattern match successful"
    }
```

---

### Phase 3: Session State Persistence (1 hour)

#### Step 3.1: Wire DART Ring Buffer to Agent Wake

**File:** `agents/orchestrator/model_orchestrator.py`

**Changes:**
```python
from core.memory.dart_ring_buffer import DartMemoryManager

dart = DartMemoryManager(capacity=4096)

async def orchestrate(...) -> Dict:
    """
    Enhanced: Log every action to DART for retrospective recall
    """
    # NEW: Record invocation start
    action_hash = hash(f"{agent_name}:{intent}:{timestamp}") & 0xFFFFFFFF
    dart.record(
        agent_id=hash(agent_name) & 0xFFFF,
        action_hash=action_hash,
        state_flags=0x01,  # FLAG: INVOCATION_START
        payload_data=transcript[:488].encode()
    )
    
    # ... dispatch logic ...
    
    # NEW: Record invocation end
    dart.record(
        agent_id=hash(agent_name) & 0xFFFF,
        action_hash=action_hash,
        state_flags=0x02,  # FLAG: INVOCATION_COMPLETE
        payload_data=response_text[:488].encode()
    )
    
    return result
```

**Agent Wake Hook:**
```python
async def wake_agent(agent_name: str):
    """
    On agent session start, recall preceding 50 state transitions
    """
    backlog = dart.recall_backlog(limit=50)
    context_window = {
        "agent": agent_name,
        "preceding_transitions": backlog,
        "transition_count": len(backlog)
    }
    
    # Inject into agent SOUL context
    return context_window
```

---

### Phase 4: Testing & Verification (1-2 hours)

#### Step 4.1: End-to-End Flow Test

**File:** `tests/test_sovereign_agentic_flow_e2e.py`

```python
import pytest
import asyncio
from agents.orchestrator.model_orchestrator import orchestrate
from core.orchestration.swarm_envelope_bus import SwarmEnvelopeBus
from core.governance.governed_task_orchestrator import GovernedTaskOrchestrator

@pytest.mark.asyncio
async def test_clean_agentic_flow():
    """
    User input → Jarvis classifier → Task orchestrator → Envelope bus → 
    Model dispatch → Schema gate → State ledger → DART log → Receipt
    """
    
    # Step 1: User invokes orchestrator (simulating Antigravity input)
    result = await orchestrate(
        transcript="Review my Python security code for CWE-522 leaks",
        intent_hint="code_review",
        agent_name="vance",
        upstream_agent="antigravity_user_1"
    )
    
    # Step 2: Verify all gates passed
    assert result["success"] == True, f"Orchestration failed: {result.get('error')}"
    assert result["agent"] == "vance", "Agent routing failed"
    assert "boundary_certificate" in result, "Boundary cert missing"
    assert result["boundary_certificate"]["verdict"] == "PASS", "Security gate failed"
    
    # Step 3: Verify envelope bus recorded entry
    assert "response_envelope_id" in result, "Envelope not created"
    
    # Step 4: Verify state ledger committed
    # (Check ledger JSONL file for entries)
    
    # Step 5: Verify task completed in orchestrator
    # (Check task ledger for COMPLETED state)
    
    # Step 6: Verify DART recorded transitions
    # (Check ring buffer recall)
    
    print(f"✅ CLEAN AGENTIC FLOW VERIFIED")

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
```

---

## Summary: What Gets Fixed

| Layer | Before | After |
|-------|--------|-------|
| **Antigravity Integration** | Agents lose identity, pull generic model behavior | Agent name flows through envelope bus, SOUL injected, boundary certified |
| **State Management** | No coordination, agents can mutate same keys | Judge-Gate enforces single-owner writes, Witness-Gate prevents stale updates |
| **Task Dispatch** | No formal task queue | Orchestrator assigns tasks from DAG queue, workers receive certified directives |
| **Artifact Flow** | No boundary validation | Envelope bus gates all code with cryptographic certificates (CWE scanning) |
| **Schema Safety** | No handoff validation | Circuit-breaker halts chains on schema violations |
| **Memory Persistence** | No retrospective context | DART ring buffer logs all transitions, agents hydrate on wake |
| **Audit Trail** | Ad-hoc logging | Immutable ledgers (state, task, boundary cert, voice route) with receipt generation |

---

## Execution Checklist

- [ ] **1.1** Expand Jarvis + Clara/Vance/DAXX SOUL configs
- [ ] **1.2** Wire model_orchestrator to envelope bus (post_envelope calls)
- [ ] **1.3** Wire model_orchestrator to governed state ledger (register_key, read, write)
- [ ] **1.4** Wire model_orchestrator to task orchestrator (register_task, assign_next_ready_task)
- [ ] **2.1** Implement voice router with Jarvis classifier bridge
- [ ] **2.2** Create Jarvis intent classification brain
- [ ] **3.1** Integrate DART logging into orchestrate() function
- [ ] **4.1** Run end-to-end flow test; generate receipt to `memory/catch_log/`
- [ ] **Final** Update `CURRENT_SYSTEM_STATE.md` with new operational baseline

**Estimated Total Time:** 6-8 hours hands-on development + testing

**Output:** One unified sovereign autonomous agent ecosystem where every invocation is:
- ✅ Identity-bearing (agent name flows end-to-end)
- ✅ Cryptographically certified (boundary gates all artifacts)
- ✅ State-isolated (Judge-Gate single writer, Witness-Gate CAS)
- ✅ Task-orchestrated (DAG dependency resolution)
- ✅ Schema-validated (handoff circuit breakers)
- ✅ Retrospectively auditable (DART recall + immutable ledgers)
- ✅ Self-healing (fail-closed on violations, auto-remediation logged)
