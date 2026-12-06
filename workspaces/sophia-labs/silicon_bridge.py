"""Direct-to-silicon ctypes bridge for Apple Silicon NEON and cache-aligned buffers."""

from __future__ import annotations

import ctypes
import socket
import time
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Iterable, Sequence, Union

CACHE_LINE_BYTES = 128
UDP_PORT = 11434
HEX_CELL_BYTES = 3200
HEX_CELL_HEADER_BYTES = 24
HEX_CELL_DATA_BYTES = HEX_CELL_BYTES - HEX_CELL_HEADER_BYTES
HEX_CELL_ED25519_HEADER_BYTES = 64
HEX_CELL_ED25519_RESERVED_BYTES = 40
HEX_CELL_ED25519_VEC_DIMS = 768
HEX_CELL_ED25519_SIG_BYTES = 64

VECTOR_DIMS = 18432
FRACTAL_HEADS = 24
HEAD_DIMS = VECTOR_DIMS // FRACTAL_HEADS


class HardwareChannel(IntEnum):
    """Hardware channel identifiers for 18,432D channel frames."""

    PERCEPTION = 0
    INTENT = 1
    CONCURRENCY = 2
    VERIFICATION = 3


class HexCell3200(ctypes.Structure):
    """C-layout mirror of the 3200-byte contiguous UDP hex-cell."""

    _fields_ = [
        ("magic", ctypes.c_uint64),
        ("seq", ctypes.c_uint64),
        ("flags", ctypes.c_uint32),
        ("payload_len", ctypes.c_uint32),
        ("data", ctypes.c_uint8 * HEX_CELL_DATA_BYTES),
    ]


class HexCellEd25519Frame(ctypes.Structure):
    """C-layout mirror of the 3200-byte Ed25519-authenticated 768D hex-cell."""

    _fields_ = [
        ("magic", ctypes.c_uint64),
        ("seq", ctypes.c_uint64),
        ("flags", ctypes.c_uint32),
        ("payload_len", ctypes.c_uint32),
        ("reserved", ctypes.c_uint8 * HEX_CELL_ED25519_RESERVED_BYTES),
        ("vec", ctypes.c_float * HEX_CELL_ED25519_VEC_DIMS),
        ("ed25519_sig", ctypes.c_uint8 * HEX_CELL_ED25519_SIG_BYTES),
    ]


class ChannelFrame18432(ctypes.Structure):
    """C-layout mirror of the 18,432D hardware channel frame."""

    _fields_ = [
        ("channel", ctypes.c_int),
        ("tick", ctypes.c_uint64),
        ("vec", ctypes.c_float * VECTOR_DIMS),
    ]


@dataclass(frozen=True)
class HexCellPacket:
    """Validated view of a transmuted 3200-byte hex-cell packet."""

    magic: int
    seq: int
    flags: int
    payload_len: int
    data: bytes

    @property
    def payload(self) -> bytes:
        """Return the active payload slice up to payload_len bytes."""
        return self.data[: self.payload_len]


def _default_lib_path() -> Path:
    return Path(__file__).resolve().parent / "native" / "libxoras_silicon.dylib"


def _load_silicon_lib(lib_path: Path | None = None) -> ctypes.CDLL:
    path = lib_path or _default_lib_path()
    if not path.exists():
        raise FileNotFoundError(f"Native silicon library not found at {path}")
    lib = ctypes.CDLL(str(path))

    lib.xoras_aligned_alloc_f32.argtypes = [ctypes.c_size_t]
    lib.xoras_aligned_alloc_f32.restype = ctypes.c_void_p

    lib.xoras_aligned_free.argtypes = [ctypes.c_void_p]
    lib.xoras_aligned_free.restype = None

    lib.xoras_neon_dot_f32.argtypes = [
        ctypes.POINTER(ctypes.c_float),
        ctypes.POINTER(ctypes.c_float),
        ctypes.c_size_t,
    ]
    lib.xoras_neon_dot_f32.restype = ctypes.c_double

    lib.xoras_is_cache_aligned.argtypes = [ctypes.c_void_p]
    lib.xoras_is_cache_aligned.restype = ctypes.c_int

    lib.xoras_transmute_udp_buffer_3200.argtypes = [
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_size_t,
    ]
    lib.xoras_transmute_udp_buffer_3200.restype = ctypes.POINTER(HexCell3200)

    lib.xoras_transmute_ed25519_3200.argtypes = [
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_size_t,
    ]
    lib.xoras_transmute_ed25519_3200.restype = ctypes.POINTER(HexCellEd25519Frame)

    lib.xoras_channel_energy.argtypes = [ctypes.POINTER(ChannelFrame18432)]
    lib.xoras_channel_energy.restype = ctypes.c_double

    return lib


_lib = _load_silicon_lib()


def is_cache_aligned(target: Union["AlignedBuffer", int, ctypes.c_void_p, None]) -> bool:
    """Return True if the given buffer or pointer address is 128-byte aligned."""
    if isinstance(target, AlignedBuffer):
        return target.is_cache_aligned()
    if target is None:
        return False
    if isinstance(target, ctypes.c_void_p):
        addr = target.value
        if addr is None:
            return False
        return bool(_lib.xoras_is_cache_aligned(ctypes.c_void_p(addr)))
    if isinstance(target, int):
        if target == 0:
            return False
        return bool(_lib.xoras_is_cache_aligned(ctypes.c_void_p(target)))
    raise TypeError(f"Unsupported pointer type: {type(target).__name__}")


class AlignedBuffer:
    """Deterministic 128-byte cache-line-aligned float32 buffer."""

    def __init__(self, count: int) -> None:
        if not isinstance(count, int) or isinstance(count, bool):
            raise TypeError("count must be an integer")
        if count <= 0:
            raise ValueError("count must be a positive integer")

        ptr = _lib.xoras_aligned_alloc_f32(ctypes.c_size_t(count))
        if not ptr:
            raise MemoryError(f"Failed to allocate {count} aligned float32 elements")

        self._count = count
        self._ptr: int | None = int(ptr)
        self._array = (ctypes.c_float * count).from_address(self._ptr)
        self._f32_ptr = ctypes.cast(self._ptr, ctypes.POINTER(ctypes.c_float))

    @property
    def count(self) -> int:
        return self._count

    @property
    def address(self) -> int:
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        return self._ptr

    @property
    def pointer(self) -> ctypes.POINTER(ctypes.c_float):
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        return self._f32_ptr

    def is_cache_aligned(self) -> bool:
        if self._ptr is None:
            return False
        return bool(_lib.xoras_is_cache_aligned(ctypes.c_void_p(self._ptr)))

    def fill(self, values: Sequence[float] | Iterable[float]) -> None:
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        if isinstance(values, Sequence):
            if len(values) != self._count:
                raise ValueError(
                    f"Expected {self._count} values, got {len(values)}"
                )
            for idx, val in enumerate(values):
                self._array[idx] = val
            return

        filled = 0
        for idx, val in enumerate(values):
            if idx >= self._count:
                raise ValueError(f"Iterable exceeded buffer size {self._count}")
            self._array[idx] = val
            filled += 1
        if filled != self._count:
            raise ValueError(f"Expected {self._count} values, got {filled}")

    def fill_constant(self, value: float) -> None:
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        c_val = float(value)
        for idx in range(self._count):
            self._array[idx] = c_val

    def __len__(self) -> int:
        return self._count

    def __getitem__(self, index: int) -> float:
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        return float(self._array[index])

    def __setitem__(self, index: int, value: float) -> None:
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        self._array[index] = float(value)

    def __enter__(self) -> "AlignedBuffer":
        if self._ptr is None:
            raise ValueError("AlignedBuffer is closed")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def close(self) -> None:
        ptr = getattr(self, "_ptr", None)
        if ptr is not None:
            self._ptr = None
            self._array = None
            self._f32_ptr = None
            _lib.xoras_aligned_free(ctypes.c_void_p(ptr))

    def __del__(self) -> None:
        self.close()


def _resolve_f32_ptr(
    buf: Union[AlignedBuffer, int, ctypes.c_void_p], n: int
) -> ctypes.POINTER(ctypes.c_float):
    if isinstance(buf, AlignedBuffer):
        if n > len(buf):
            raise ValueError(f"Requested n={n} exceeds buffer length {len(buf)}")
        if not buf.is_cache_aligned():
            raise ValueError("Buffer is not 128-byte cache-line aligned")
        return buf.pointer

    if isinstance(buf, ctypes.c_void_p):
        addr = buf.value
    elif isinstance(buf, int):
        addr = buf
    else:
        raise TypeError(f"Unsupported buffer type: {type(buf).__name__}")

    if not addr:
        raise ValueError("Null pointer passed to neon_dot")
    if not is_cache_aligned(addr):
        raise ValueError("Unaligned pointer rejected: must be 128-byte aligned")
    return ctypes.cast(addr, ctypes.POINTER(ctypes.c_float))


def neon_dot(
    buf_a: Union[AlignedBuffer, int, ctypes.c_void_p],
    buf_b: Union[AlignedBuffer, int, ctypes.c_void_p],
    n: int | None = None,
) -> float:
    """Compute the ARM64 NEON dot product of two 128-byte aligned float32 buffers."""
    if n is None:
        if isinstance(buf_a, AlignedBuffer):
            n = len(buf_a)
        else:
            raise ValueError("n must be provided for raw pointers")
    if not isinstance(n, int) or isinstance(n, bool):
        raise TypeError("n must be an integer")
    if n < 0:
        raise ValueError("n must be non-negative")

    ptr_a = _resolve_f32_ptr(buf_a, n)
    ptr_b = _resolve_f32_ptr(buf_b, n)
    if n == 0:
        return 0.0
    return float(_lib.xoras_neon_dot_f32(ptr_a, ptr_b, ctypes.c_size_t(n)))


def transmute_udp_3200(raw_bytes: bytes | bytearray | memoryview) -> HexCellPacket:
    """Zero-copy transmute a raw UDP buffer (>= 3200 bytes) into a HexCellPacket."""
    if not isinstance(raw_bytes, (bytes, bytearray, memoryview)):
        raise TypeError("raw_bytes must be bytes, bytearray, or memoryview")

    raw_len = len(raw_bytes)
    if raw_len < HEX_CELL_BYTES:
        raise ValueError(
            f"UDP buffer too short: expected >= {HEX_CELL_BYTES} bytes, got {raw_len}"
        )

    c_buf = (ctypes.c_uint8 * raw_len).from_buffer_copy(raw_bytes)
    cell_ptr = _lib.xoras_transmute_udp_buffer_3200(c_buf, ctypes.c_size_t(raw_len))
    if not cell_ptr:
        raise ValueError("Native transmutation returned NULL")

    cell = cell_ptr.contents
    payload_len = int(cell.payload_len)
    if payload_len > HEX_CELL_DATA_BYTES:
        raise ValueError(
            f"Invalid payload_len={payload_len}; max is {HEX_CELL_DATA_BYTES}"
        )

    return HexCellPacket(
        magic=int(cell.magic),
        seq=int(cell.seq),
        flags=int(cell.flags),
        payload_len=payload_len,
        data=bytes(cell.data),
    )


def transmute_ed25519_3200(
    raw_bytes: bytes | bytearray | memoryview,
) -> HexCellEd25519Frame:
    """Zero-copy transmute a raw buffer (>= 3200 bytes) into a HexCellEd25519Frame."""
    if not isinstance(raw_bytes, (bytes, bytearray, memoryview)):
        raise TypeError("raw_bytes must be bytes, bytearray, or memoryview")

    raw_len = len(raw_bytes)
    if raw_len < HEX_CELL_BYTES:
        raise ValueError(
            f"Ed25519 hex-cell buffer too short: expected >= {HEX_CELL_BYTES} bytes, got {raw_len}"
        )

    c_buf = (ctypes.c_uint8 * raw_len).from_buffer_copy(raw_bytes)
    frame_ptr = _lib.xoras_transmute_ed25519_3200(c_buf, ctypes.c_size_t(raw_len))
    if not frame_ptr:
        raise ValueError("Native Ed25519 transmutation returned NULL")

    max_vec_bytes = HEX_CELL_ED25519_VEC_DIMS * ctypes.sizeof(ctypes.c_float)
    if int(frame_ptr.contents.payload_len) > max_vec_bytes:
        raise ValueError(
            f"Invalid payload_len={frame_ptr.contents.payload_len}; max is {max_vec_bytes}"
        )

    out = HexCellEd25519Frame()
    ctypes.memmove(ctypes.byref(out), frame_ptr, HEX_CELL_BYTES)
    return out


def channel_energy(frame: ChannelFrame18432) -> float:
    """Compute the L2 energy of an 18,432D hardware channel frame."""
    if not isinstance(frame, ChannelFrame18432):
        raise TypeError("frame must be a ChannelFrame18432 instance")
    return float(_lib.xoras_channel_energy(ctypes.byref(frame)))


def benchmark_neon_throughput(
    n: int = VECTOR_DIMS, iterations: int = 5000
) -> dict[str, float | int]:
    """Run a live NEON dot-product throughput benchmark and return measured metrics."""
    if n <= 0:
        raise ValueError("n must be positive")
    if iterations <= 0:
        raise ValueError("iterations must be positive")

    with AlignedBuffer(n) as buf_a, AlignedBuffer(n) as buf_b:
        for i in range(n):
            buf_a[i] = ((i % 13) + 1) * 0.125
            buf_b[i] = ((i % 7) + 1) * 0.25

        ptr_a = buf_a.pointer
        ptr_b = buf_b.pointer
        c_n = ctypes.c_size_t(n)
        dot_fn = _lib.xoras_neon_dot_f32

        # Warm up cache lines
        _ = dot_fn(ptr_a, ptr_b, c_n)

        checksum = 0.0
        t0 = time.perf_counter()
        for _ in range(iterations):
            checksum += dot_fn(ptr_a, ptr_b, c_n)
        t1 = time.perf_counter()

    elapsed_s = max(t1 - t0, 1e-12)
    total_bytes = iterations * 2 * n * ctypes.sizeof(ctypes.c_float)
    mb_per_sec = (total_bytes / (1024.0 * 1024.0)) / elapsed_s

    return {
        "n": n,
        "iterations": iterations,
        "elapsed_s": elapsed_s,
        "total_bytes": total_bytes,
        "mb_per_sec": mb_per_sec,
        "checksum": checksum,
    }


class UdpHexCellReceiver:
    """Non-blocking UDP receiver for 3200-byte hex-cell datagrams into 128-byte aligned memory."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = UDP_PORT,
        buffer_bytes: int = 4096,
    ) -> None:
        if buffer_bytes < HEX_CELL_BYTES:
            raise ValueError(
                f"buffer_bytes must be >= {HEX_CELL_BYTES}, got {buffer_bytes}"
            )
        float_count = (buffer_bytes + 3) // 4
        self._aligned_buf = AlignedBuffer(float_count)
        self._buf_bytes = float_count * 4
        raw_array = (ctypes.c_uint8 * self._buf_bytes).from_address(
            self._aligned_buf.address
        )
        self._buf_view = memoryview(raw_array)

        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            for rcvbuf in (4 * 1024 * 1024, 2 * 1024 * 1024):
                try:
                    self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
                    break
                except OSError:
                    continue
            self._sock.setblocking(False)
            self._sock.bind((host, port))
        except Exception:
            self.close()
            raise

        bound_host, bound_port = self._sock.getsockname()
        self.host: str = str(bound_host)
        self.port: int = int(bound_port)

        self.packets_received: int = 0
        self.packets_rejected: int = 0
        self.bytes_transmuted: int = 0

    @property
    def buffer_address(self) -> int:
        """Return the 128-byte aligned base address of the receive buffer."""
        if self._aligned_buf is None:
            raise ValueError("UdpHexCellReceiver is closed")
        return self._aligned_buf.address

    def fileno(self) -> int:
        """Return the underlying socket file descriptor."""
        if self._sock is None:
            raise ValueError("UdpHexCellReceiver is closed")
        return self._sock.fileno()

    def _recv_step(self) -> tuple[str, HexCellPacket | None]:
        if self._sock is None or self._buf_view is None:
            raise ValueError("UdpHexCellReceiver is closed")
        try:
            nbytes, _addr = self._sock.recvfrom_into(self._buf_view)
        except BlockingIOError:
            return ("empty", None)

        if nbytes < HEX_CELL_BYTES:
            self.packets_rejected += 1
            return ("rejected", None)

        try:
            packet = transmute_udp_3200(self._buf_view[:nbytes])
        except ValueError:
            self.packets_rejected += 1
            return ("rejected", None)

        self.packets_received += 1
        self.bytes_transmuted += nbytes
        return ("ok", packet)

    def recv_once(self) -> HexCellPacket | None:
        """Receive and transmute at most one datagram without blocking."""
        _status, packet = self._recv_step()
        return packet

    def drain(self, max_packets: int = 64) -> list[HexCellPacket]:
        """Drain up to max_packets datagrams from the non-blocking socket."""
        packets: list[HexCellPacket] = []
        for _ in range(max_packets):
            status, packet = self._recv_step()
            if status == "empty":
                break
            if status == "ok" and packet is not None:
                packets.append(packet)
        return packets

    def close(self) -> None:
        """Close the UDP socket and release the aligned buffer."""
        sock = getattr(self, "_sock", None)
        if sock is not None:
            self._sock = None
            try:
                sock.close()
            except OSError:
                pass
        aligned_buf = getattr(self, "_aligned_buf", None)
        if aligned_buf is not None:
            self._aligned_buf = None
            self._buf_view = None
            aligned_buf.close()

    def __enter__(self) -> "UdpHexCellReceiver":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def __del__(self) -> None:
        self.close()
