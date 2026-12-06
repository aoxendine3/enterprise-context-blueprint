"""Adversarial tests for UdpHexCellReceiver, Level 4 InnovatorEngine, and Level 5 OrgCoordinator."""

from __future__ import annotations

import socket
import struct
import time
from pathlib import Path

import silicon_bridge as sb
from innovator_engine import ACTOR as L4_ACTOR, Hypothesis, InnovatorEngine
from org_coordinator import ACTOR as L5_ACTOR, OrgCoordinator
from session_scribe import SessionScribe
from sophia_sdk import FacultyRegistry
from verifier_pipeline import SophiaVerificationPipeline


def _pack_hex_cell(
    magic: int,
    seq: int,
    flags: int,
    payload: bytes,
    override_payload_len: int | None = None,
) -> bytes:
    padded = payload + b"\x00" * (sb.HEX_CELL_DATA_BYTES - len(payload))
    plen = len(payload) if override_payload_len is None else override_payload_len
    return struct.pack(
        f"<QQII{sb.HEX_CELL_DATA_BYTES}s",
        magic,
        seq,
        flags,
        plen,
        padded,
    )


class TestUdpHexCellReceiver:
    def test_loopback_udp_send_receive_and_short_datagram_rejection(self) -> None:
        magic = 0x584F524153313134
        seq = 42
        flags = 0x00010007
        payload = b"XORAS-SILICON-LOOPBACK-HEXCELL-TEST"
        valid_pkt = _pack_hex_cell(magic=magic, seq=seq, flags=flags, payload=payload)
        bad_plen_pkt = _pack_hex_cell(
            magic=magic,
            seq=seq + 1,
            flags=flags,
            payload=payload,
            override_payload_len=sb.HEX_CELL_DATA_BYTES + 1,
        )

        with sb.UdpHexCellReceiver(host="127.0.0.1", port=0) as receiver:
            assert receiver.port > 0
            assert sb.is_cache_aligned(receiver.buffer_address) is True
            assert receiver.recv_once() is None

            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                target = ("127.0.0.1", receiver.port)
                # 1. Short datagrams (< 3200 bytes) must be rejected.
                sender.sendto(b"short-udp-frame", target)
                sender.sendto(b"\x01" * (sb.HEX_CELL_BYTES - 1), target)
                # 2. Invalid payload_len header must be rejected.
                sender.sendto(bad_plen_pkt, target)
                # 3. Valid 3200-byte HexCell3200 datagram must transmute cleanly.
                sender.sendto(valid_pkt, target)

                packets: list[sb.HexCellPacket] = []
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    packets.extend(receiver.drain(max_packets=16))
                    if (
                        receiver.packets_received >= 1
                        and receiver.packets_rejected >= 3
                    ):
                        break
                    time.sleep(0.005)

            assert len(packets) == 1
            pkt = packets[0]
            assert isinstance(pkt, sb.HexCellPacket)
            assert pkt.magic == magic
            assert pkt.seq == seq
            assert pkt.flags == flags
            assert pkt.payload_len == len(payload)
            assert pkt.payload == payload

            assert receiver.packets_received == 1
            assert receiver.packets_rejected == 3
            assert receiver.bytes_transmuted == sb.HEX_CELL_BYTES


class TestInnovatorEngine:
    def test_innovator_rejects_falsifiable_hypothesis_and_promotes_verified(
        self, tmp_path: Path
    ) -> None:
        verifier = SophiaVerificationPipeline(
            receipts_path=tmp_path / "verification_receipts.jsonl"
        )
        scribe = SessionScribe(out_dir=tmp_path / "scribe", enable_dart=False)
        engine = InnovatorEngine(verifier=verifier, scribe=scribe)

        buggy = Hypothesis(
            name="nonnegative_decrement_claim",
            code="def step(x: int) -> int:\n    return x - 1\n",
            tests="assert step(1) == 0",
            z3_spec={"vars": ["x"], "pre": ["x >= 0"], "post": ["x - 1 >= 0"]},
            description="Falsifiable claim that decrementing a non-negative int stays >= 0.",
        )
        valid = Hypothesis(
            name="nonnegative_increment_claim",
            code="def step(x: int) -> int:\n    return x + 1\n",
            tests="assert step(0) == 1\nassert step(41) == 42",
            z3_spec={"vars": ["x"], "pre": ["x >= 0"], "post": ["x + 1 > 0"]},
            description="Formally verified claim that incrementing a non-negative int is > 0.",
        )

        batch = engine.discover_batch([buggy, valid])
        assert batch["actor"] == L4_ACTOR
        assert batch["total"] == 2
        assert batch["falsified_count"] == 1
        assert batch["verified_count"] == 1

        falsified_res = batch["falsified"][0]
        assert falsified_res["hypothesis"] == "nonnegative_decrement_claim"
        assert falsified_res["status"] == "FALSIFIED"
        assert falsified_res["promoted"] is False
        assert falsified_res["badge"] == "FAILED"
        assert falsified_res["counterexample"] == {"x": 0}
        assert falsified_res["scribe_entry"]["actor"] == L4_ACTOR
        assert falsified_res["scribe_entry"]["event"] == "HYPOTHESIS_FALSIFIED"

        verified_res = batch["verified"][0]
        assert verified_res["hypothesis"] == "nonnegative_increment_claim"
        assert verified_res["status"] == "VERIFIED"
        assert verified_res["promoted"] is True
        assert verified_res["badge"] == "FORMALLY_VERIFIED"
        assert verified_res["counterexample"] is None
        assert verified_res["scribe_entry"]["actor"] == L4_ACTOR
        assert verified_res["scribe_entry"]["event"] == "DISCOVERY_VERIFIED"

        chain = scribe.verify_chain()
        assert chain["valid"] is True
        assert chain["entries"] == 2


class TestOrgCoordinator:
    def test_org_coordinator_3_chair_e2e_and_hash_chain(
        self, tmp_path: Path
    ) -> None:
        verifier = SophiaVerificationPipeline(
            receipts_path=tmp_path / "verification_receipts.jsonl"
        )
        scribe = SessionScribe(out_dir=tmp_path / "scribe", enable_dart=False)
        coordinator = OrgCoordinator(
            registry=FacultyRegistry(),
            verifier=verifier,
            scribe=scribe,
        )

        result = coordinator.run_workflow(
            task_name="monotonic_buffer_index",
            code="def next_idx(i: int) -> int:\n    return i + 1\n",
            tests="assert next_idx(0) == 1\nassert next_idx(7) == 8",
            z3_spec={"vars": ["i"], "pre": ["i >= 0"], "post": ["i + 1 > 0"]},
            chairs=(
                "01_formal_verification",
                "02_systems_and_security",
                "06_pedagogy_and_mentorship",
            ),
        )

        assert result["actor"] == L5_ACTOR
        assert result["status"] == "COMPLETED"
        assert result["completed"] is True
        assert result["final_chair"] == "06_pedagogy_and_mentorship"
        assert result["blocked_at_chair"] is None
        assert result["badge"] == "FORMALLY_VERIFIED"
        assert len(result["handoffs"]) == 2
        assert result["handoffs"][0].from_chair == "01_formal_verification"
        assert result["handoffs"][0].to_chair == "02_systems_and_security"
        assert result["handoffs"][1].from_chair == "02_systems_and_security"
        assert result["handoffs"][1].to_chair == "06_pedagogy_and_mentorship"
        assert all(entry["actor"] == L5_ACTOR for entry in result["scribe_entries"])

        chain = scribe.verify_chain()
        assert chain["valid"] is True
        assert chain["entries"] == 4  # START + 2 HANDOFFs + COMPLETE

    def test_org_coordinator_enforces_verification_before_final_handoff(
        self, tmp_path: Path
    ) -> None:
        verifier = SophiaVerificationPipeline(
            receipts_path=tmp_path / "verification_receipts.jsonl"
        )
        scribe = SessionScribe(out_dir=tmp_path / "scribe", enable_dart=False)
        coordinator = OrgCoordinator(
            registry=FacultyRegistry(),
            verifier=verifier,
            scribe=scribe,
        )

        # 1. Z3 counterexample must block final handoff.
        z3_blocked = coordinator.run_workflow(
            task_name="unsafe_decrement",
            code="def dec(x: int) -> int:\n    return x - 1\n",
            tests="assert dec(1) == 0",
            z3_spec={"vars": ["x"], "pre": ["x >= 0"], "post": ["x - 1 >= 0"]},
        )
        assert z3_blocked["status"] == "BLOCKED"
        assert z3_blocked["completed"] is False
        assert z3_blocked["final_chair"] is None
        assert z3_blocked["blocked_at_chair"] == "06_pedagogy_and_mentorship"
        assert z3_blocked["badge"] == "FAILED"
        assert z3_blocked["scribe_entries"][-1]["event"] == "ORG_HANDOFF_BLOCKED"
        assert z3_blocked["scribe_entries"][-1]["actor"] == L5_ACTOR

        # 2. AST-blocked code must also block final handoff.
        ast_blocked = coordinator.run_workflow(
            task_name="blocked_os_import",
            code="import os\ndef f(x: int) -> int:\n    return x + 1\n",
            tests="assert f(0) == 1",
            z3_spec={"vars": ["x"], "pre": ["x >= 0"], "post": ["x + 1 > 0"]},
        )
        assert ast_blocked["status"] == "BLOCKED"
        assert ast_blocked["completed"] is False
        assert ast_blocked["badge"] == "BLOCKED"

        chain = scribe.verify_chain()
        assert chain["valid"] is True
        assert chain["entries"] == 6
