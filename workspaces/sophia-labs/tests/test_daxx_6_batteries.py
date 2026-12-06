"""XORAS Systems — DAXX 6-Battery Diagnostic Sweep Test Suite (Unmocked)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import daxx_diagnostics as daxx
from session_scribe import SessionScribe


def test_battery_1_bare_metal_telemetry() -> None:
    res = daxx.run_battery_1_bare_metal(n=18432, iterations=5000)
    assert res["passed"] is True
    assert res["neon"]["n"] == 18432
    assert res["neon"]["iterations"] == 5000
    assert res["neon"]["mb_per_sec"] > 0.0
    assert res["alignment"]["aligned_buffer_128b"] is True
    assert res["alignment"]["hex_cell_3200_bytes"] == 3200
    assert res["alignment"]["hex_cell_ed25519_bytes"] == 3200
    assert res["alignment"]["ed25519_vec_offset"] == 64
    assert res["alignment"]["ed25519_sig_offset"] == 64 + 3072


def test_battery_2_socket_burst_and_tcp_slo() -> None:
    res = daxx.run_battery_2_network_gauntlet(
        burst_count=500, tcp_samples=100, tcp_slo_p95_ms=5.0
    )
    assert res["passed"] is True
    assert res["udp_burst"]["packets_sent"] == 500
    assert res["udp_burst"]["packets_received"] == 500
    assert res["udp_burst"]["packets_rejected"] == 0
    assert res["udp_burst"]["drop_rate"] == 0.0
    assert res["udp_burst"]["mb_per_sec"] > 0.0
    assert res["tcp_control_plane"]["p95_ms"] < 5.0


def test_battery_3_crypto_and_adversarial_security() -> None:
    res = daxx.run_battery_3_crypto_adversarial(bench_iterations=1000)
    assert res["passed"] is True
    assert res["ed25519"]["verifies_per_sec"] > 0.0
    assert res["ed25519"]["valid_envelope_verified"] is True
    assert res["bit_flip_injection"]["rejection_rate"] == 1.0
    assert res["replay_failsafe"]["duplicate_nonce_rejected"] is True
    assert res["replay_failsafe"]["ledger_row_count"] == 1


def test_battery_4_mtpo_saga_rollback_and_advisory() -> None:
    res = daxx.run_battery_4_mtpo_saga()
    assert res["passed"] is True
    assert res["sha256_exact_match"] is True
    assert res["rolled_back"] is True
    assert res["advisory_signals_delivered"] == 1


def test_battery_5_mars_4_layer_mechanical_gate() -> None:
    res = daxx.run_battery_5_mars_gate(ROOT_DIR)
    assert res["passed"] is True
    assert res["layer_1_ast"]["syntax_failures"] == 0
    assert res["layer_2_sast"]["unsafe_calls"] == 0
    assert res["layer_2_sast"]["secret_hits"] == 0
    assert res["layer_3_native_dylib"]["exists"] is True
    assert res["layer_3_native_dylib"]["missing_symbols"] == []
    assert res["layer_4_sanitizer_clean"]["clean"] is True


def test_battery_6_trepo_fault_localization_and_guards() -> None:
    res = daxx.run_battery_6_trepo_localization()
    assert res["passed"] is True
    assert res["earliest_trusted_frame"] is not None
    assert res["scalar_range_guards"]["valid_in_domain"] is True
    assert res["scalar_range_guards"]["nan_rejected"] is True
    assert res["scalar_range_guards"]["inf_rejected"] is True
    assert res["scalar_range_guards"]["oob_rejected"] is True
    assert res["pointer_guards"]["live_buffer_mapped"] is True
    assert res["pointer_guards"]["closed_buffer_rejected"] is True
    assert res["pointer_guards"]["null_rejected"] is True
    assert res["pointer_guards"]["unaligned_rejected"] is True


def test_full_daxx_6_battery_sweep_and_scribe_receipt() -> None:
    telemetry = daxx.run_daxx_6_battery_sweep(emit_receipt=True, log_to_scribe=True)
    assert telemetry["all_passed"] is True
    assert telemetry["batteries_passed"] == 6
    assert telemetry["batteries_total"] == 6

    receipt_path = ROOT_DIR / "receipts" / "DAXX_DIAGNOSTIC_TELEMETRY.json"
    assert receipt_path.exists()
    loaded = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert loaded["all_passed"] is True
    assert loaded["batteries_passed"] == 6
    assert "scribe_seq" in loaded

    chain = SessionScribe().verify_chain()
    assert chain["valid"] is True
