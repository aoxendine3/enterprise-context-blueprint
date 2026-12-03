import threading
from ring_buffer import SequenceRingBuffer


def test_capacity_16_collision_preserves_original():
    rb = SequenceRingBuffer(16)
    assert rb.write(1, b"alpha") is True
    assert rb.write(17, b"beta") is False
    assert rb.read(1) == b"alpha"
    assert rb.read(17) is None


def test_capacity_1024_collision_preserves_original():
    rb = SequenceRingBuffer(1024)
    assert rb.write(1, b"one") is True
    assert rb.write(1025, b"collision") is False
    assert rb.read(1) == b"one"
    assert rb.read(1025) is None


def test_active_vs_retired_and_wraparound():
    rb = SequenceRingBuffer(16)
    for epoch in range(4):
        base = epoch * 16 + 1
        for seq in range(base, base + 16):
            assert rb.write(seq, f"p-{seq}".encode()) is True
        for seq in range(base, base + 16):
            assert rb.read(seq) == f"p-{seq}".encode()
            assert rb.retire(seq) is True
            assert rb.write(seq, b"replay") is False


def test_counter_boundaries_and_invalid_seq():
    rb = SequenceRingBuffer(16)
    assert rb.write(0, b"zero") is False
    assert rb.write(-5, b"neg") is False
    max_seq = (1 << 63) - 1
    assert rb.write(max_seq, b"boundary") is True
    assert rb.read(max_seq) == b"boundary"
    assert rb.retire(max_seq) is True


def test_concurrent_producers_and_consumers():
    rb = SequenceRingBuffer(64)
    errors = []

    def producer(start: int, count: int) -> None:
        for i in range(count):
            seq = start + i
            if not rb.write(seq, f"v-{seq}".encode()):
                errors.append(("write_fail", seq))

    def consumer(start: int, count: int) -> None:
        for i in range(count):
            seq = start + i
            for _ in range(50):
                val = rb.read(seq)
                if val is not None:
                    if val != f"v-{seq}".encode():
                        errors.append(("corrupt", seq, val))
                    rb.retire(seq)
                    break

    t1 = threading.Thread(target=producer, args=(1, 32))
    t2 = threading.Thread(target=producer, args=(33, 32))
    c1 = threading.Thread(target=consumer, args=(1, 32))
    c2 = threading.Thread(target=consumer, args=(33, 32))
    for t in (t1, t2, c1, c2):
        t.start()
    for t in (t1, t2, c1, c2):
        t.join()
    assert errors == []
