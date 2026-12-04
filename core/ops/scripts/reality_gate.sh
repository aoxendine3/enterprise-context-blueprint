#!/usr/bin/env bash
# XORAS REALITY GATE — the pre-flight that nothing skips.
# Runs all nine gates in order and aggregates failures (fail-closed);
# writes memory/catch_log/REALITY_GATE_RECEIPT.json; exits non-zero unless everything passes.
# The six production gates keep their own 6/6 runner and semantics unchanged.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
PASSED=0
FAILED=0
FAIL_AT=""
note() { printf '%s\n' "$*"; }

run_gate() {
  local label="$1"; shift
  note "[gate] ${label} ..."
  # Per-gate log: each gate's output is preserved so a failing gate's detail
  # is not clobbered by subsequent gates. A shared /tmp file made the
  # "see /tmp/reality_gate_step.log" pointer a lie after the first gate.
  local step_log="/tmp/reality_gate_step_${GATE_INDEX}.log"
  GATE_INDEX=$((GATE_INDEX + 1))
  if "$@" >"$step_log" 2>&1; then
    note "  [PASS] ${label}"
    PASSED=$((PASSED + 1))
    return 0
  fi
  note "  [FAIL] ${label} — see ${step_log}"
  FAILED=$((FAILED + 1))
  [ -z "$FAIL_AT" ] && FAIL_AT="$label"
  return 1
}
GATE_INDEX=0

PRODUCTION_STATUS="FAIL"
if run_gate "production gates (6/6)" bash ops/scripts/verify_all_production_gates.sh; then
  PRODUCTION_STATUS="PASS"
fi
SIDE_CHANNEL_STATUS="FAIL"
if run_gate "side-channel 4/4" node --expose-gc core/ops/scripts/test_side_channel_verification.cjs; then
  SIDE_CHANNEL_STATUS="PASS"
fi

DART_LATTICE_STATUS="FAIL"
if run_gate "DART cage lattice 7/7" python3 tests/test_dart_cage_lattice.py; then
  DART_LATTICE_STATUS="PASS"
fi

Z3_UNSAT_STATUS="FAIL"
if run_gate "Z3 cage_containment UNSAT" bash -c 'out="$(z3 -smt2 -T:30 core/ops/security/cage_containment.smt2)" && printf "%s\n" "$out" | grep -qx "unsat"'; then
  Z3_UNSAT_STATUS="PASS"
fi

WRITER_STATUS="FAIL"
if run_gate "sovereign writer verification" bash ops/scripts/verify_sovereign_file_writer.sh; then
  WRITER_STATUS="PASS"
fi

COCKPIT_STATUS="FAIL"
if run_gate "cockpit structural + asset lock + coverage" bash ops/scripts/verify_cockpit.sh; then
  COCKPIT_STATUS="PASS"
fi

CI_SURFACE_STATUS="FAIL"
if run_gate "CI surface (WASM + doc-sync gates)" bash ops/scripts/verify_ci_surface.sh; then
  CI_SURFACE_STATUS="PASS"
fi

GOLDEN_STATUS="FAIL"
if run_gate "golden groundedness (floor metric)" python3 core/ops/scripts/verify_golden_groundedness.py; then
  GOLDEN_STATUS="PASS"
fi

LINEAGE="UNKNOWN"
if LINEAGE_COUNT="$(sqlite3 memory/tri_brain/world_file.db 'select count(*) from lineage_nodes;' 2>/tmp/reality_gate_sqlite.log)" && python3 ops/scripts/retain_recall.py verify >/tmp/reality_gate_hashchain.log 2>&1; then
  LINEAGE="$LINEAGE_COUNT"
  note "[gate] world_file lineage: ${LINEAGE} nodes + Gamma hash-chain verified"
  PASSED=$((PASSED + 1))
else
  note "[FAIL] world_file.db or Gamma hash-chain verification failed"
  FAILED=$((FAILED + 1))
  [ -z "$FAIL_AT" ] && FAIL_AT="world_file"
fi

NATIVE_SANITIZER_STATUS="FAIL"
if run_gate "native Zig + ASAN/UBSAN/TSAN sanitizer" bash -c 'zig test workspaces/tonydb/src/tonydb_core.zig -O Debug && cc -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -Wall -Wextra -Werror ops/runtime/hexological_18432d_vector_engine.c -lm -o /tmp/hex_asan_gate && /tmp/hex_asan_gate && rm -f /tmp/hex_asan_gate && cc -O1 -g -fsanitize=thread -fno-sanitize-recover=all -DTOTAL_VECTORS=1000 -Wall -Wextra -Werror ops/runtime/hexological_18432d_vector_engine.c -lm -o /tmp/hex_tsan_gate && /tmp/hex_tsan_gate && rm -f /tmp/hex_tsan_gate'; then
  NATIVE_SANITIZER_STATUS="PASS"
fi

TIMESTAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [ "$FAILED" -eq 0 ]; then
  VERDICT="REALITY_GATE_PASS"
else
  VERDICT="REALITY_GATE_FAIL"
fi

GATES_TOTAL=$((PASSED + FAILED))
cat > memory/catch_log/REALITY_GATE_RECEIPT.json <<RECEIPT || { note "[FAIL] receipt write failed"; exit 1; }
{
  "gate": "reality_gate.sh",
  "verdict": "${VERDICT}",
  "timestamp_utc": "${TIMESTAMP}",
  "gates_passed": ${PASSED},
  "gates_failed": ${FAILED},
  "gates_total": ${GATES_TOTAL},
  "first_failure": "${FAIL_AT}",
  "native_sanitizer": "${NATIVE_SANITIZER_STATUS}",
  "production_gates": "$( [ "$PRODUCTION_STATUS" = "PASS" ] && echo '6/6' || echo 'FAILED' )",
  "side_channel": "${SIDE_CHANNEL_STATUS}",
  "dart_cage_lattice": "${DART_LATTICE_STATUS}",
  "z3_cage_containment": "${Z3_UNSAT_STATUS}",
  "sovereign_writer_verification": "${WRITER_STATUS}",
  "cockpit_verification": "${COCKPIT_STATUS}",
  "ci_surface_verification": "${CI_SURFACE_STATUS}",
  "golden_groundedness": "${GOLDEN_STATUS}",
  "world_file_lineage_nodes": "${LINEAGE}"
}
RECEIPT

python3 -c '
import hashlib, json
from pathlib import Path
rec = json.loads(Path("memory/catch_log/REALITY_GATE_RECEIPT.json").read_text())
hist = Path("memory/catch_log/REALITY_GATE_HISTORY.jsonl")
prev = "GENESIS"
if hist.exists():
    lines = [l for l in hist.read_text().splitlines() if l.strip()]
    if lines:
        prev = json.loads(lines[-1]).get("sha256", "GENESIS")
entry = dict(rec, prev_sha256=prev)
entry["sha256"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()
with hist.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(entry) + "\n")
' || { note "[FAIL] history append failed"; exit 1; }

note "verdict: ${VERDICT}  passed=${PASSED} failed=${FAILED}  first_failure=${FAIL_AT:-none}"
[ "$FAILED" -eq 0 ]
