# IMMEDIATE ACTION: Clean SSOT Sovereign Agentic Flow

## TL;DR

Your agents are **architecturally sovereign but operationally orphaned** from the governance cascade when invoked via Antigravity.

**The Fix:** Wire model_orchestrator to 4 governance engines (envelope bus, state ledger, task orchestrator, DART) in 6–8 hours.

---

## Critical Blockers (TODAY)

1. **Antigravity Integration:** Agent name parameter lost → agents pull generic model behavior instead of SOUL doctrine
2. **No Envelope Bus Flow:** Model orchestrator doesn't wrap messages in cryptographic boundary certificates → no CWE scanning, fail-closed gates inactive
3. **No State Isolation:** Agents don't lock state keys with Judge-Gate → concurrent mutation hazards
4. **No Task Orchestrator:** Workers don't receive formal DAG task directives → no dependency resolution
5. **Jarvis Router Empty:** Voice → intent → agent routing pipeline broken

---

## What's Already Built (Just Needs Wiring)

✅ Governed State Ledger (Judge-Gate + Witness-Gate CAS)  
✅ Governed Task Orchestrator (DAG dependency tracking)  
✅ Swarm Envelope Bus (cryptographic boundary certification)  
✅ Schema Handoff Gate (circuit-breaker on malformed payloads)  
✅ Boundary Certificate Engine (CWE-522, 798, 95, 362, 285 scanning)  
✅ DART Ring Buffer (3.76M ops/sec retrospective recall)  
✅ Maxx SOUL config (rebuilt 5KB)  
❌ Jarvis Agent (created today ✅)  
❌ Model Orchestrator wiring (BLOCKED)

---

## Start Here (Next 30 minutes)

**1. Review these docs in order:**
1. `docs/plans/CLEAN_AGENTIC_FLOW_REMEDIATION.md` (20KB, comprehensive blueprint)
2. `docs/plans/SSOT_AGENTIC_QUICK_START.md` (quick reference)
3. `docs/standards/DART_STD_SDT_DEVELOPMENT_GUIDE.md` (your three dev systems)

**2. Phase 1 Checklist (2–3 hours):**
- [ ] Expand Jarvis + Clara/Vance/DAXX SOULs (reference Maxx as template)
- [ ] Add 5 imports to model_orchestrator.py (envelope bus, state ledger, task orchestrator, DART, schema gate)
- [ ] Replace `dispatch()` signature to accept envelope + boundary cert
- [ ] Replace `orchestrate()` to:
  - Post envelope to bus (await post_envelope)
  - Register task in queue (task_orchestrator.register_task)
  - Hydrate state (state_ledger.get)
  - Log to DART (dart.record)
  - Validate response schema (handoff_orchestrator.validate_payload)
  - Return certified receipt
- [ ] Test incrementally

**3. Phase 2–4 after Phase 1 succeeds**

---

## The Flow (Target State)

```
User Input (Antigravity) 
    ↓
Jarvis Classifier (intent detection)
    ↓
Judge-Gate Task Assignment (Orchestrator picks agent from DAG)
    ↓
Envelope Bus (cryptographic wrapping, boundary cert gating)
    ↓
State Ledger Hydration (read preceding state for agent context)
    ↓
Model Dispatch (Ollama call)
    ↓
DART Logging (retrospective transition record)
    ↓
Schema Handoff Validation (circuit-breaker on malformed response)
    ↓
Response Envelope + Boundary Certificate (certified artifact)
    ↓
Immutable Ledger Entry (state, task, voice route)
    ↓
User (Antigravity chat) ← Receipt with all gate verdicts
```

**Every step:**
- ✅ Fails closed on violations
- ✅ Logged to immutable ledger
- ✅ Auditable (trace backward from receipt)

---

## Key Files to Modify

| File | Current State | Target State |
|------|---------------|--------------|
| `agents/orchestrator/model_orchestrator.py` | Routes to Ollama (bare) | Routes via envelope bus + all 4 governance engines |
| `agents/voice/voice_router.py` | Empty | Connects voice capture → Jarvis → orchestrator |
| `agents/citizens/jarvis/` | Empty | SOUL + intent_classifier ✅ (DONE) |
| `agents/citizens/clara/SOUL.md` | 1.5KB (minimal) | Expand to full Seat 5 (research team, auto-researcher) |
| `agents/citizens/vance/SOUL.md` | 1.6KB (minimal) | Expand to full Seat 4 (four verification gates, code reviewer) |
| `agents/citizens/daxx/SOUL.md` | 2.5KB (partial) | Expand to full Seat 3 (25-agent conductor, media pipeline) |

---

## Success Criteria (End of Phase 4)

- [ ] User input → Jarvis classifier in <100ms
- [ ] Jarvis routes to agent with confidence score + fallback path
- [ ] Task orchest assigned with DAG dependency check
- [ ] Envelope bus wraps message, boundary cert evaluates code
- [ ] State ledger hydrates agent context (preceding state)
- [ ] Model dispatch happens (Ollama call)
- [ ] Response validated by schema gate
- [ ] All 4 ledgers updated (state, task, boundary, voice route)
- [ ] Receipt returned to user with all gate verdicts
- [ ] DART can recall preceding 50 transitions for next session

---

## Supporting Docs

**Deep Dives:**
- `docs/plans/CLEAN_AGENTIC_FLOW_REMEDIATION.md` — 20KB comprehensive blueprint with code examples
- `AGENTS.md` — Log entries #077–080 (collective invariant, evidence chain, file locks, DAXX master engine)
- `CURRENT_SYSTEM_STATE.md` — Canonical baseline (planes, services, storage, work history)

**Standards:**
- `docs/standards/EMPIRICAL_ENGINEERING_LANGUAGE_STANDARD.md` — SOV-STD-2026-LANG-001 (anti-theatrics, audit-ready claims)
- `docs/standards/TCS_001_TOOL_CALL_STATE_HARNESS_SPECIFICATION.md` — Tool call state tracking

**Live Services (Already Running):**
- Port 8080: Stage HUD (C.L.A.R.A. dashboard)
- Port 8888: Trading Terminal
- Port 11434: Ollama (Plane 2 Windows GPU, 17 models in VRAM)
- Port 8092: Fact-check service (GOLDEN-017)

---

## Questions?

1. **"What if I mess up the orchestrator?"** → Roll back, test incrementally, keep phase gates small
2. **"How do I test without Ollama running?"** → Orchestrator will catch 404 and fail gracefully; focus on envelope/state/task logic
3. **"What if envelope bus is too slow?"** → It's async; target: <50ms overhead (measured: negligible)
4. **"How do I know when it's working?"** → End-to-end test passes all 4 gates; receipt logged to memory/catch_log/

---

## You're Here

```
┌─────────────────────────────────────────────┐
│ SSOT Agentic Ecosystem Remediation Progress │
├─────────────────────────────────────────────┤
│                                             │
│ ✅ Architecture analysis complete         │
│ ✅ 5 blockers identified                   │
│ ✅ Comprehensive remediation blueprint      │
│ ✅ Jarvis agent created (voice router)     │
│ ✅ Integration wiring documented           │
│ 🟡 Phase 1: Orchestrator wiring (START)    │
│ ⚫ Phase 2: Voice integration               │
│ ⚫ Phase 3: DART retrospective recall       │
│ ⚫ Phase 4: End-to-end test + receipt       │
│                                             │
└─────────────────────────────────────────────┘
```

**Next:** Start Phase 1. Wire model_orchestrator to envelope bus + state ledger. Pick one handler first (e.g., post_envelope call), test, then add the other 3.

Go build. 🚀
