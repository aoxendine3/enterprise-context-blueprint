#!/usr/bin/env bash
# Single-command outsider reproducer: Reality Gate (9/9) + Blackboard/MCP Head-to-Head + Fuzz/Unit Suites.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd -P)"
cd "$ROOT"

export XORAS_REQUIRE_NATIVE_CT=1

echo "[1/5] Running fail-closed Reality Gate (9/9)..."
bash ops/scripts/reality_gate.sh

echo "[2/5] Running cross-platform native xoras_ct build & disassembly audit..."
python3 ops/scripts/verify_native_ct_cross_platform.py

echo "[3/5] Running identical-workload Blackboard + MCP head-to-head..."
python3 core/ops/benchmarks/blackboard_mcp_head_to_head.py

echo "[4/5] Running browser-independent Agent Notary bundle verifier..."
python3 core/ops/scripts/verify_bundle_independent.py

echo "[5/5] Running all assurance, notaryd/witnessd, chaos, falsification, and voice suites..."
python3 -m pytest -q \
  tests/test_blackboard_mcp_head_to_head.py \
  tests/test_retain_recall.py \
  tests/test_retain_recall_fuzz.py \
  tests/test_windows_sovereign_client.py \
  tests/test_collective_report_voice.py \
  tests/test_upstream_claim_gate.py \
  tests/test_verify_bundle_independent.py \
  tests/test_agent_notary_adapter.py \
  tests/test_adversarial_witness.py \
  tests/test_witness_gauntlet.py \
  tests/test_observer_boundaries.py \
  tests/test_observer_independence.py \
  tests/test_dart_notary_contract.py \
  tests/test_dart_notary_persistence_gauntlet.py \
  tests/test_doc_truth_audit.py \
  tests/test_priority123_hardening.py \
  tests/test_priority1234_comprehensive.py \
  tests/test_sqlite_metadata_and_intent_escrow.py \
  tests/test_integrated_xoras_assurance_e2e.py \
  tests/test_notaryd_and_wal_chaos.py \
  tests/test_hard_problems_chaos_and_capabilities.py \
  tests/test_falsification_sprint.py \
  tests/test_dart_recovery_demo.py

echo "REPRODUCE_ALL_PASS: Reality Gate (9/9), Blackboard+MCP head-to-head, independent bundle verifier, and all targeted suites verified."
