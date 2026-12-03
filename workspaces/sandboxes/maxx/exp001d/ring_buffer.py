import threading
from typing import Dict, Optional, Tuple


class SequenceRingBuffer:
    """Thread-safe (threading.Lock-protected, not lock-free) sequence ring buffer."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._lock = threading.Lock()
        self._slots: Dict[int, Tuple[int, bytes]] = {}
        self._retired: set[int] = set()

    def write(self, seq: int, payload: bytes) -> bool:
        if seq <= 0:
            return False
        with self._lock:
            if seq in self._retired:
                return False
            idx = seq % self.capacity
            existing = self._slots.get(idx)
            if existing is not None:
                existing_seq, _ = existing
                if existing_seq != seq:
                    return False
                return False
            self._slots[idx] = (seq, payload)
            return True

    def read(self, seq: int) -> Optional[bytes]:
        if seq <= 0:
            return None
        with self._lock:
            idx = seq % self.capacity
            existing = self._slots.get(idx)
            if existing is None:
                return None
            existing_seq, payload = existing
            return payload if existing_seq == seq else None

    def retire(self, seq: int) -> bool:
        if seq <= 0:
            return False
        with self._lock:
            idx = seq % self.capacity
            existing = self._slots.get(idx)
            if existing is None or existing[0] != seq:
                return False
            del self._slots[idx]
            self._retired.add(seq)
            return True
