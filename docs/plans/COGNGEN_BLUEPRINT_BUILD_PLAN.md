# CogNGen Blueprint Build Plan

**Status:** Scratch-tier prototype shipped locally. Not production. Not MiniGrid replication.

**Provenance:** Inspired by Ororbia & Kelly CogNGen (arXiv:2204.00619, arXiv:2310.15177). Our engine lives at `scratch/cogngen_engine.py`. We do not claim the published 98.5% MiniGrid figures.

## What is real (runnable on this host)

| Piece | Location / behavior |
| :--- | :--- |
| NGC perceptual circuit | `NGCPerceptualCircuit` — amortized encode, generative `W_g @ tanh(z)`, **Σ-precision error**, paper-form VFE, T-step settling with weights clamped |
| Hebbian Eqs. 5–6 orientation | `hebbian_update` — Learning mode only; Processing mode freezes weights |
| Working memory | 6 HexCell-aligned slots (`HEXCELL_STRIDE=3200`), gated blend update, MINERVA-2 echo (`b=100`, power clipped) |
| Basal ganglia dual control | `a_int` slot gate + `a_ext` tool id (`N_TOOLS=8`) — ids only, no real tool calls |
| Declarative + SWR sleep | Ring ≥256; `sleep_cycle(n)` replays and returns VFE telemetry |
| Optional DART hook | Fail-soft import of `DartMemoryManager.record(..., lattice="INTERNAL")` |
| CLI demo | Seeded 10-step run + sleep JSON + honest `[PASS]` line with measured `vfe_reduction` |

## What is aspirational (not claimed here)

- MiniGrid / maze task performance matching the papers
- Full hierarchical multi-layer NGC stacks and Active-NGC motor circuits as published
- Procedural epistemic/instrumental reward shaping and competitive BG gating dynamics in full
- Production admission under Reality Gate / Golden List
- Any “bare-metal verified production” or market-superiority claim

## Next (when we choose to deepen)

1. Wire sleep-replay telemetry into catch-log receipts (empirical only).
2. Add unit tests for pack/unpack, mode plasticity gate, and VFE Σ identity.
3. Keep marketing text out of the engine path — numbers from the local run only.
