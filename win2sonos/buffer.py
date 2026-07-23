"""Thread-safe byte ring buffer: overflow drops oldest, underrun yields silence."""

import threading


class RingBuffer:
    def __init__(self, capacity: int) -> None:
        self._buf = bytearray()
        self._capacity = capacity
        self._lock = threading.Lock()
        self._data = threading.Condition(self._lock)
        self.overflows = 0

    def write(self, data: bytes) -> None:
        with self._lock:
            self._buf.extend(data)
            if len(self._buf) > self._capacity:
                drop = len(self._buf) - self._capacity
                del self._buf[:drop]
                self.overflows += 1
            self._data.notify_all()

    def read(self, n: int, timeout: float | None = None) -> bytes:
        """Return up to n bytes; on underrun after timeout, pad with silence (zeros)."""
        with self._lock:
            if timeout:
                self._data.wait_for(lambda: len(self._buf) >= n, timeout=timeout)
            take = min(n, len(self._buf))
            out = bytes(self._buf[:take])
            del self._buf[:take]
        if take < n:
            out += b"\x00" * (n - take)
        return out

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)
