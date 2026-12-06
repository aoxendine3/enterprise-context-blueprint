"""Adversarial test suite for the direct-to-silicon ctypes bridge."""

from __future__ import annotations

import ctypes
import math
import struct
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import silicon_bridge as sb


class TestAllocationAndAlignment:
    """Tests for null/zero-size allocation, deterministic cleanup, and 128B alignment."""

    def test_zero_and_invalid_allocation_rejected(self) -> None:
        with pytest.raises(ValueError, match="positive"):
            sb.AlignedBuffer(0)
        with pytest.raises(ValueError, match="positive"):
            sb.AlignedBuffer(-64)
        with pytest.raises(TypeError):
            sb.AlignedBuffer(True)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            sb.AlignedBuffer(12.5)  # type: ignore[arg-type]

        # Raw C symbol must return NULL (None) for size 0 and tolerate free(NULL).
        raw_null = sb._lib.xoras_aligned_alloc_f32(ctypes.c_size_t(0))
        assert raw_null is None
        sb._lib.xoras_aligned_free(None)
        assert sb._lib.xoras_neon_dot_f32(None, None, ctypes.c_size_t(0)) == 0.0

    @pytest.mark.parametrize("count", [1, 7, 17, 128, 768, 18432])
    def test_128_byte_cache_line_alignment(self, count: int) -> None:
        with sb.AlignedBuffer(count) as buf:
            assert buf.is_cache_aligned() is True
            assert sb._lib.xoras_is_cache_aligned(ctypes.c_void_p(buf.address)) == 1
            assert buf.address % sb.CACHE_LINE_BYTES == 0
            assert len(buf) == count

        # After context exit, buffer is freed and closed.
        assert buf.is_cache_aligned() is False
        with pytest.raises(ValueError, match="closed"):
            _ = buf.address

    def test_unaligned_pointer_rejection(self) -> None:
        with sb.AlignedBuffer(64) as buf_a, sb.AlignedBuffer(64) as buf_b:
            for offset in (1, 4, 8, 16, 64, 127):
                unaligned_addr = buf_a.address + offset
                assert sb._lib.xoras_is_cache_aligned(ctypes.c_void_p(unaligned_addr)) == 0
                assert sb.is_cache_aligned(unaligned_addr) is False
                with pytest.raises(ValueError, match="Unaligned"):
                    sb.neon_dot(unaligned_addr, buf_b, 8)
                with pytest.raises(ValueError, match="Unaligned"):
                    sb.neon_dot(buf_a, unaligned_addr, 8)

        assert sb.is_cache_aligned(None) is False
        assert sb.is_cache_aligned(0) is False
        with pytest.raises(ValueError, match="Null"):
            sb.neon_dot(0, 0, 8)

    def test_bounds_and_lifecycle_guards(self) -> None:
        with sb.AlignedBuffer(16) as buf_a, sb.AlignedBuffer(16) as buf_b:
            with pytest.raises(ValueError, match="exceeds"):
                sb.neon_dot(buf_a, buf_b, 17)
            with pytest.raises(ValueError, match="non-negative"):
                sb.neon_dot(buf_a, buf_b, -1)
            assert sb.neon_dot(buf_a, buf_b, 0) == 0.0


class TestHexCellTransmutation:
    """Tests for 3200-byte UDP hex-cell zero-copy transmutation."""

    @pytest.mark.parametrize("bad_len", [0, 1, 24, 1024, 3199])
    def test_short_udp_buffer_rejected(self, bad_len: int) -> None:
        with pytest.raises(ValueError, match="too short"):
            sb.transmute_udp_3200(b"\xaa" * bad_len)
        assert not sb._lib.xoras_transmute_udp_buffer_3200(
            (ctypes.c_uint8 * bad_len)(*([0xAA] * bad_len)),
            ctypes.c_size_t(bad_len),
        )

    def test_invalid_payload_len_and_type_rejected(self) -> None:
        with pytest.raises(TypeError):
            sb.transmute_udp_3200(None)  # type: ignore[arg-type]

        oversized_payload_len = sb.HEX_CELL_DATA_BYTES + 1
        raw = struct.pack(
            f"<QQII{sb.HEX_CELL_DATA_BYTES}s",
            0x584F524153333230,
            42,
            0x01,
            oversized_payload_len,
            b"\x00" * sb.HEX_CELL_DATA_BYTES,
        )
        with pytest.raises(ValueError, match="payload_len"):
            sb.transmute_udp_3200(raw)

    def test_exact_3200_byte_round_trip(self) -> None:
        magic = 0xCAFEBABEDEADBEEF
        seq = 9876543210
        flags = 0xA5A50003
        payload = b"SOPHIA-SILICON-UDP-11434-HEX-CELL-PAYLOAD"
        padded_data = payload + b"\x00" * (sb.HEX_CELL_DATA_BYTES - len(payload))

        raw = struct.pack(
            f"<QQII{sb.HEX_CELL_DATA_BYTES}s",
            magic,
            seq,
            flags,
            len(payload),
            padded_data,
        )
        assert len(raw) == sb.HEX_CELL_BYTES == 3200

        pkt = sb.transmute_udp_3200(raw)
        assert pkt.magic == magic
        assert pkt.seq == seq
        assert pkt.flags == flags
        assert pkt.payload_len == len(payload)
        assert pkt.payload == payload
        assert len(pkt.data) == sb.HEX_CELL_DATA_BYTES

        # Also verify buffers larger than 3200 bytes transmute the leading 3200B cell.
        pkt_extra = sb.transmute_udp_3200(bytearray(raw + b"\xff" * 256))
        assert pkt_extra.magic == magic
        assert pkt_extra.seq == seq
        assert pkt_extra.payload == payload


class TestNeonDotAndManifold:
    """Tests for 18,432D NEON dot product accuracy and 24-head fractal manifold."""

    @pytest.mark.parametrize("n", [1, 5, 8, 13, 18432])
    def test_neon_dot_accuracy_against_fsum(self, n: int) -> None:
        vals_a = [((i % 29) - 14) * 0.03125 for i in range(n)]
        vals_b = [((i % 19) - 9) * 0.0625 for i in range(n)]

        with sb.AlignedBuffer(n) as buf_a, sb.AlignedBuffer(n) as buf_b:
            buf_a.fill(vals_a)
            buf_b.fill(vals_b)

            neon_result = sb.neon_dot(buf_a, buf_b, n)
            # Compute reference from actual float32-quantized values in buffers.
            expected = math.fsum(buf_a[i] * buf_b[i] for i in range(n))
            assert math.isclose(neon_result, expected, rel_tol=1e-5, abs_tol=1e-6)

    def test_24_head_fractal_manifold_partition(self) -> None:
        assert sb.FRACTAL_HEADS == 24
        assert sb.HEAD_DIMS == 768
        assert sb.VECTOR_DIMS == 18432
        assert sb.FRACTAL_HEADS * sb.HEAD_DIMS == sb.VECTOR_DIMS

        with sb.AlignedBuffer(sb.VECTOR_DIMS) as buf_a, sb.AlignedBuffer(sb.VECTOR_DIMS) as buf_b:
            for i in range(sb.VECTOR_DIMS):
                buf_a[i] = ((i % 11) + 1) * 0.0625
                buf_b[i] = ((i % 5) + 1) * 0.125

            full_dot = sb.neon_dot(buf_a, buf_b, sb.VECTOR_DIMS)
            head_dots = []
            for head in range(sb.FRACTAL_HEADS):
                offset_bytes = head * sb.HEAD_DIMS * ctypes.sizeof(ctypes.c_float)
                ptr_a = buf_a.address + offset_bytes
                ptr_b = buf_b.address + offset_bytes
                # 768 floats * 4 bytes = 3072 bytes = 24 * 128B cache lines -> aligned!
                assert sb.is_cache_aligned(ptr_a) is True
                assert sb.is_cache_aligned(ptr_b) is True
                head_dots.append(sb.neon_dot(ptr_a, ptr_b, sb.HEAD_DIMS))

            assert len(head_dots) == 24
            assert math.isclose(math.fsum(head_dots), full_dot, rel_tol=1e-5)

    def test_channel_frame_energy(self) -> None:
        frame = sb.ChannelFrame18432()
        frame.channel = sb.HardwareChannel.VERIFICATION
        frame.tick = 1024
        for i in range(sb.VECTOR_DIMS):
            frame.vec[i] = 0.5
        energy = sb.channel_energy(frame)
        expected = sb.VECTOR_DIMS * 0.25
        assert math.isclose(energy, expected, rel_tol=1e-5)


class TestThroughputBenchmark:
    """Live NEON throughput benchmark verification."""

    def test_live_neon_throughput_benchmark(self) -> None:
        result = sb.benchmark_neon_throughput(n=18432, iterations=5000)
        print(
            f"\n[SILICON BENCHMARK] n={result['n']} iterations={result['iterations']} "
            f"elapsed_s={result['elapsed_s']:.6f} total_bytes={result['total_bytes']} "
            f"mb_per_sec={result['mb_per_sec']:.2f} checksum={result['checksum']:.4f}"
        )
        assert result["elapsed_s"] > 0.0
        assert result["total_bytes"] == 5000 * 2 * 18432 * 4
        assert result["mb_per_sec"] > 0.0
        assert result["checksum"] > 0.0
