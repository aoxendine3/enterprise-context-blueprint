# SOVRA.NEXUS Core (`sovra_core`)

Local Python substrate for `sovra_core` inside `labs/workspaces/sovra_nexus/` (distinct from the separate `aoxendine3/sovra-nexus` Docker/FastAPI container prototype repository).

## Included Modules (`sovra_core/`)
- `hexcell_memory.py` — `3,200`-byte `HexCell` binary record packer/unpacker (`512-D` float vector, `16-D` Poincaré coordinate, `800 B` payload) with strict length and finiteness validation.
- `poincare_hypergraph.py` — `16-D` Poincaré ball geodesic distance and hierarchy projection with dimension and `NaN`/`Inf` validation.
- `pyramidal_distillation.py` — 24→12→7→3→1 distillation pipeline with threshold-based Layer 4 voting and `SOVRA_APEX_SECRET` HMAC-SHA256 mandate signing/verification (`verify_mandate()`).
- `mast_taxonomy.py` — 14-mode safety telemetry scoring (`ADVISORY_ONLY` unless a real remediator callback executes).
- `kernel_drift_detector.py` — SHA-256 directory snapshot and drift detection (pruning `.git`, `__pycache__`, `node_modules` and reporting unreadable files in `errors`).
- `saga_inverse.py` — Full-path-hashed file backup/rollback engine (`SagaInverseEngine`).
- `streaming_entropy.py` — Shannon entropy scoring.
- `sovra_super_simd.py` — NumPy/Python vector similarity helper (not native SIMD intrinsics).

## Verification
```bash
python3 -m pytest labs/workspaces/sovra_nexus/tests/test_sovra_core.py -v
```
