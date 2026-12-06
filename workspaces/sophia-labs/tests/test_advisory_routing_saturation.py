"""XORAS Systems — Ed25519 HexCell Frame & Advisory Routing Saturation Tests."""

from __future__ import annotations

import ctypes
import math
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import silicon_bridge as sb
from scoped_primitives import PrometheanToolRegistry, ToolPrimitive
from session_scribe import SessionScribe


def test_hex_cell_ed25519_frame_size_and_round_trip() -> None:
    """Verify HexCellEd25519Frame is exactly 3200B (64 + 3072 + 64) and round-trips."""
    assert ctypes.sizeof(sb.HexCellEd25519Frame) == 3200
    assert sb.HexCellEd25519Frame.vec.offset == 64
    assert sb.HexCellEd25519Frame.ed25519_sig.offset == 64 + 3072

    magic = 0x584F524153454432  # "XORASED2"
    seq = 424242
    flags = 0x0000000F
    payload_len = 768 * 4
    reserved = bytes((i % 251) for i in range(40))
    vec_values = [math.sin(i * 0.01) for i in range(768)]
    sig = bytes(((i * 7 + 3) % 256) for i in range(64))

    raw = struct.pack(
        "<QQII40s768f64s",
        magic,
        seq,
        flags,
        payload_len,
        reserved,
        *vec_values,
        sig,
    )
    assert len(raw) == 3200

    frame = sb.transmute_ed25519_3200(raw)
    assert isinstance(frame, sb.HexCellEd25519Frame)
    assert ctypes.sizeof(frame) == 3200
    assert frame.magic == magic
    assert frame.seq == seq
    assert frame.flags == flags
    assert frame.payload_len == payload_len
    assert bytes(frame.reserved) == reserved
    assert bytes(frame.ed25519_sig) == sig
    for idx, expected in enumerate(vec_values):
        assert math.isclose(frame.vec[idx], expected, rel_tol=1e-6, abs_tol=1e-6)

    with pytest.raises(ValueError, match="too short"):
        sb.transmute_ed25519_3200(b"\x00" * 3199)

    bad_raw = struct.pack(
        "<QQII40s768f64s",
        magic,
        seq,
        flags,
        3073,
        reserved,
        *vec_values,
        sig,
    )
    with pytest.raises(ValueError, match="payload_len"):
        sb.transmute_ed25519_3200(bad_raw)


def test_swarm_advisory_routing_saturation_250_messages(tmp_path: Path) -> None:
    """Dispatch 250 concurrent advisory messages via PrometheanToolRegistry + SessionScribe."""
    scribe = SessionScribe(out_dir=tmp_path, enable_dart=True)

    def _route_advisory(chair: str, advisory_id: int, topic: str) -> dict[str, object]:
        entry = scribe.record(
            actor=chair,
            event="ADVISORY_ROUTED",
            summary=f"advisory={advisory_id} topic={topic}",
            refs=[f"adv:{advisory_id:04d}", chair],
            lattice="INTERNAL",
        )
        return {"seq": entry["seq"], "sha256": entry["sha256"], "advisory_id": advisory_id}

    registry = PrometheanToolRegistry(
        [
            ToolPrimitive(
                name="route_advisory",
                domain="swarm_advisory",
                keywords=("advisory", "route", "swarm", "dispatch"),
                schema={
                    "description": "Route a swarm advisory message through SessionScribe.",
                    "properties": {
                        "chair": {"type": "string", "description": "Chair actor identifier"},
                        "advisory_id": {"type": "integer", "description": "Unique advisory id"},
                        "topic": {"type": "string", "description": "Advisory routing topic"},
                    },
                },
                handler=_route_advisory,
            ),
            ToolPrimitive(
                name="unused_diagnostics",
                domain="diagnostics",
                keywords=("health", "probe"),
                schema={"description": "Unrelated diagnostic probe.", "properties": {}},
                handler=lambda: {"ok": True},
            ),
        ]
    )

    total_messages = 250
    chairs = [f"xoras_chair_{i}" for i in range(6)]

    def _dispatch(msg_idx: int) -> dict[str, object]:
        scoped = registry.retrieve_single_schema("route swarm advisory dispatch")
        prim = registry.get(scoped["name"])
        return prim.invoke(
            chair=chairs[msg_idx % len(chairs)],
            advisory_id=msg_idx,
            topic=f"cell_{msg_idx % 24}",
        )

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(_dispatch, range(total_messages)))
    elapsed_s = max(time.perf_counter() - t0, 1e-12)
    throughput = total_messages / elapsed_s

    assert len(results) == total_messages
    assert sorted(r["advisory_id"] for r in results) == list(range(total_messages))
    assert sorted(r["seq"] for r in results) == list(range(1, total_messages + 1))

    chain = scribe.verify_chain()
    assert chain["valid"] is True, f"Hash chain failed: {chain}"
    assert chain["entries"] == total_messages
    assert chain["dart_writes"] == total_messages

    print(
        f"\n[SATURATION] routed={total_messages} drops=0 "
        f"elapsed={elapsed_s:.4f}s throughput={throughput:.2f} msg/s"
    )
