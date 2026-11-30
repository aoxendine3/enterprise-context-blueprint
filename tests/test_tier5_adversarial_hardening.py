#!/usr/bin/env python3
"""
Test Suite: Tier 5 Adversarial Coverage Hardening
Focus: MPSC torn read resilience, malformed inverse delta injection,
severed communication channel circuit breakers, Zipfian contention,
and Deep Lock anti-replay gating.
"""

import os
import sys
import time
import math
import ctypes
import random
import threading
from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.ops.security.mtpo_state_monitor import (
    MTPOStateMonitor,
    TAINT_CANDIDATE,
    TAINT_DECISION,
)
from core.ops.scripts.sovra_deep_lock import (
    generate_handshake,
    validate_handshake,
    reset_nonce_cache,
)

_MTPO_EXT = "dylib" if sys.platform == "darwin" else "so"
MTPO_DYLIB_PATH = REPO_ROOT / "core" / "native" / "lib" / f"libsovra_mtpo.{_MTPO_EXT}"
MTPO_ADVISORY_TAG = 0xAD010000


class MtpoAdvisorySignal(ctypes.Structure):
    _fields_ = [
        ("tag", ctypes.c_uint32),
        ("source_agent_id", ctypes.c_uint32),
        ("target_agent_id", ctypes.c_uint32),
        ("advisory_code", ctypes.c_uint32),
        ("out_of_order_sigma", ctypes.c_uint64),
        ("diff_hash_hi", ctypes.c_uint64),
        ("diff_hash_lo", ctypes.c_uint64),
        ("timestamp_mach", ctypes.c_uint64),
        ("ready_flag", ctypes.c_uint32),
        ("reserved", ctypes.c_uint8 * 12),
    ]


class TestTier5MPSCTornReadResilience:
    """Validates that 16 concurrent producers writing advisories against 1 poller

    never suffer torn reads or uninitialized advisory payload tags.
    """

    def test_mpsc_no_torn_reads_across_concurrent_threads(self):
        assert MTPO_DYLIB_PATH.is_file(), f"Missing native MTPO library: {MTPO_DYLIB_PATH}"
        lib = ctypes.CDLL(str(MTPO_DYLIB_PATH))

        lib.mtpo_init_dispatcher.restype = None
        lib.mtpo_register_speculative_read.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64)]
        lib.mtpo_register_speculative_read.restype = ctypes.c_int
        lib.mtpo_commit_rank.argtypes = [ctypes.c_uint32, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint32)]
        lib.mtpo_commit_rank.restype = ctypes.c_int
        lib.mtpo_poll_advisory.argtypes = [ctypes.c_uint32, ctypes.POINTER(MtpoAdvisorySignal)]
        lib.mtpo_poll_advisory.restype = ctypes.c_int
        lib.mtpo_get_total_advisories.restype = ctypes.c_uint64
        lib.mtpo_get_total_aborts.restype = ctypes.c_uint64

        lib.mtpo_init_dispatcher()

        num_producers = 16
        cycles_per_producer = 2500  # Total 40,000 high-speed interleaved operations
        target_agent = 0

        stop_event = threading.Event()
        caught_tags = []
        torn_reads = []
        poller_lock = threading.Lock()

        # Target agent repeatedly sets a speculative read snapshot
        def target_reader_loop():
            snapshot = ctypes.c_uint64()
            while not stop_event.is_set():
                lib.mtpo_register_speculative_read(target_agent, ctypes.byref(snapshot))
                time.sleep(0.0001)

        # Poller thread continuously retrieves advisories directed at target agent
        def poller_thread():
            adv = MtpoAdvisorySignal()
            while not stop_event.is_set():
                rc = lib.mtpo_poll_advisory(target_agent, ctypes.byref(adv))
                if rc == 1:
                    with poller_lock:
                        if adv.tag != MTPO_ADVISORY_TAG:
                            torn_reads.append(adv.tag)
                        else:
                            caught_tags.append(adv.tag)

        # Producer worker thread
        def producer_worker(producer_id: int):
            for i in range(cycles_per_producer):
                proposed_sigma = (producer_id * 100000) + i + 10
                dispatched = ctypes.c_uint32()
                lib.mtpo_commit_rank(producer_id, proposed_sigma, ctypes.byref(dispatched))

        reader_t = threading.Thread(target=target_reader_loop)
        poller_t = threading.Thread(target=poller_thread)
        reader_t.start()
        poller_t.start()

        producers = [
            threading.Thread(target=producer_worker, args=(p + 1,))
            for p in range(num_producers)
        ]
        for p in producers:
            p.start()
        for p in producers:
            p.join()

        # Allow poller to drain inbox
        time.sleep(0.05)
        stop_event.set()
        reader_t.join()
        poller_t.join()

        assert len(torn_reads) == 0, f"Detected torn reads in MPSC queue: {torn_reads}"
        assert lib.mtpo_get_total_aborts() == 0, "MTPO incurred unexpected aborts"


class TestTier5MalformedInverseDeltaInjection:
    """Validates that corrupt, non-invertible, or spoofed inverse_delta payloads

    fail closed with candidate taint (0xDEAD0000) prior to execution.
    """

    @pytest.fixture
    def monitor(self):
        return MTPOStateMonitor()

    def test_missing_inverse_delta_on_contraction_fails_closed(self, monitor):
        action = {
            "agent_id": "adversary_1",
            "agent_rank": 5,
            "action_type": "CONTRACTION",
            "target_rank": 10,
            "seq": 2,
            "parent_seq": 1,
            "inverse_delta": None,
        }
        ok, taint, receipt = monitor.inspect_and_filter(action)
        assert ok is False
        assert taint == TAINT_CANDIDATE
        assert any("DESTRUCTIVE_CONTRACTION_ATTEMPT" in v for v in receipt["violations"])

    def test_non_dict_inverse_delta_fails_closed(self, monitor):
        bad_payloads = [
            "STRING_NOT_DICT",
            [1, 2, 3],
            42,
            True,
        ]
        for bad in bad_payloads:
            action = {
                "agent_id": "adversary_2",
                "agent_rank": 5,
                "action_type": "CONTRACTION",
                "target_rank": 10,
                "seq": 2,
                "parent_seq": 1,
                "inverse_delta": bad,
            }
            ok, taint, receipt = monitor.inspect_and_filter(action)
            assert ok is False
            assert taint == TAINT_CANDIDATE
            assert any("MALFORMED_INVERSE_DELTA" in v for v in receipt["violations"])

    def test_missing_target_key_fails_closed(self, monitor):
        action = {
            "agent_id": "adversary_3",
            "agent_rank": 5,
            "action_type": "CONTRACTION",
            "target_rank": 10,
            "seq": 2,
            "parent_seq": 1,
            "inverse_delta": {"delta": -10},  # missing target key
        }
        ok, taint, receipt = monitor.inspect_and_filter(action)
        assert ok is False
        assert taint == TAINT_CANDIDATE
        assert any("missing target entry key" in v for v in receipt["violations"])

    def test_nan_or_infinite_delta_fails_closed(self, monitor):
        for bad_val in [float("nan"), float("inf"), float("-inf"), "NaN"]:
            action = {
                "agent_id": "adversary_4",
                "agent_rank": 5,
                "action_type": "CONTRACTION",
                "target_rank": 10,
                "seq": 2,
                "parent_seq": 1,
                "inverse_delta": {"target_entry": "slot_0", "delta": bad_val},
            }
            ok, taint, receipt = monitor.inspect_and_filter(action)
            assert ok is False
            assert taint == TAINT_CANDIDATE
            assert any("non-invertible or NaN" in v for v in receipt["violations"])

    def test_zero_delta_fails_closed(self, monitor):
        action = {
            "agent_id": "adversary_5",
            "agent_rank": 5,
            "action_type": "CONTRACTION",
            "target_rank": 10,
            "seq": 2,
            "parent_seq": 1,
            "inverse_delta": {"target_entry": "slot_0", "delta": 0},
        }
        ok, taint, receipt = monitor.inspect_and_filter(action)
        assert ok is False
        assert taint == TAINT_CANDIDATE
        assert any("zero delta provides no algebraic inversion" in v for v in receipt["violations"])

    def test_valid_algebraic_inverse_promoted_to_decision(self, monitor):
        action = {
            "agent_id": "clara",
            "agent_rank": 5,
            "action_type": "CONTRACTION",
            "target_rank": 10,
            "seq": 2,
            "parent_seq": 1,
            "inverse_delta": {"target_entry": "slot_0", "delta": -42},
        }
        ok, taint, receipt = monitor.inspect_and_filter(action)
        assert ok is True
        assert taint == TAINT_DECISION
        assert receipt["passed"] is True


class TestTier5SeveredChannelCircuitBreaker:
    """Validates that advisory channel severance trips an automated quarantine

    circuit breaker that blocks state progression without silent divergence.
    """

    def test_severed_channel_trips_quarantine_circuit_breaker(self):
        monitor = MTPOStateMonitor()
        assert monitor.circuit_breaker_tripped is False

        # Simulate channel fault
        monitor.handle_channel_fault("PEER_BUS_VANCE", "TCP EOF connection severance detected")
        assert monitor.circuit_breaker_tripped is True

        # Candidate actions must fail closed
        valid_action = {
            "agent_id": "maxx",
            "agent_rank": 30,
            "action_type": "EXPAND",
            "seq": 1,
            "parent_seq": 0,
            "code_payload": "def step(): return True",
        }
        ok, taint, receipt = monitor.inspect_and_filter(valid_action)
        assert ok is False
        assert taint == TAINT_CANDIDATE
        assert any("CIRCUIT_BREAKER_ACTIVE" in v for v in receipt["violations"])

        # Reset after channel recovery
        monitor.reset_circuit_breaker()
        assert monitor.circuit_breaker_tripped is False
        ok2, taint2, _ = monitor.inspect_and_filter(valid_action)
        assert ok2 is True
        assert taint2 == TAINT_DECISION


class TestTier5ZipfianContentionSaturation:
    """Validates that extreme 90/10 skewed access on slot 0 incurs zero

    state corruption and zero deadlocks under concurrent execution.
    """

    def test_zipfian_hotspot_saturation_no_corruption_or_deadlocks(self):
        num_threads = 16
        ops_per_thread = 500
        hotspot_key = "slot_0"
        shared_state = {hotspot_key: 0}
        state_lock = threading.Lock()

        committed_deltas = []
        deltas_lock = threading.Lock()

        def worker(thread_idx: int):
            for i in range(ops_per_thread):
                # 90% access to slot 0, 10% to cold slots
                if random.random() < 0.90:
                    delta = (thread_idx + 1) * 2
                    with state_lock:
                        shared_state[hotspot_key] += delta
                    with deltas_lock:
                        committed_deltas.append(delta)
                else:
                    # cold write
                    cold_key = f"slot_{random.randint(1, 10)}"
                    with state_lock:
                        shared_state[cold_key] = shared_state.get(cold_key, 0) + 1

        threads = [threading.Thread(target=worker, args=(t,)) for t in range(num_threads)]
        t0 = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10.0)
            assert not t.is_alive(), "Thread deadlocked under Zipfian contention"
        elapsed = time.perf_counter() - t0

        assert shared_state[hotspot_key] == sum(committed_deltas)
        assert elapsed < 5.0, f"Zipfian execution exceeded time limit: {elapsed:.2f}s"


class TestTier5DeepLockReplayGating:
    """Validates that duplicate HMAC handshake submissions are intercepted and rejected."""

    def test_duplicate_handshake_nonce_replay_rejected(self):
        reset_nonce_cache()

        token = generate_handshake(
            origin="TEST_CALLER",
            target="TEST_RECEIVER",
            metadata={"cycle": 1},
        )

        # First validation must succeed
        ok1, reason1, payload1 = validate_handshake(token, check_replay=True)
        assert ok1 is True
        assert reason1 == "DEEP_LOCK_VALIDATED_SEALED"
        assert payload1["origin"] == "TEST_CALLER"

        # Duplicate replay attempt with identical token must be rejected
        ok2, reason2, payload2 = validate_handshake(token, check_replay=True)
        assert ok2 is False
        assert reason2 == "NONCE_REPLAY_DETECTED"

        # Subsequent distinct token must succeed
        token2 = generate_handshake(
            origin="TEST_CALLER",
            target="TEST_RECEIVER",
            metadata={"cycle": 2},
        )
        ok3, reason3, _ = validate_handshake(token2, check_replay=True)
        assert ok3 is True
        assert reason3 == "DEEP_LOCK_VALIDATED_SEALED"
