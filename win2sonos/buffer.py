"""Thread-safe byte ring buffer: overflow drops oldest, underrun yields silence.

Backed by a deque of chunks rather than a flat bytearray: write()/read() only
ever copy or trim at the chunk boundary (bounded by a single ~block-sized
chunk), not the whole remaining buffer -- O(1) amortized instead of O(n) per
call on every 10ms pace tick.
"""

import threading
from collections import deque


class RingBuffer:
    def __init__(self, capacity: int) -> None:
        self._chunks: deque[bytes] = deque()
        self._len = 0
        self._capacity = capacity
        self._lock = threading.Lock()
        self._data = threading.Condition(self._lock)
        self.overflows = 0

    def write(self, data: bytes) -> None:
        with self._lock:
            if data:
                self._chunks.append(data)
                self._len += len(data)
            if self._len > self._capacity:
                self.overflows += 1
                while self._len > self._capacity:
                    excess = self._len - self._capacity
                    head = self._chunks[0]
                    if len(head) <= excess:
                        self._chunks.popleft()
                        self._len -= len(head)
                    else:
                        self._chunks[0] = head[excess:]
                        self._len -= excess
            self._data.notify_all()

    def read(self, n: int, timeout: float | None = None) -> bytes:
        """Return up to n bytes; on underrun after timeout, pad with silence (zeros)."""
        return self.read_with_shortfall(n, timeout)[0]

    def read_with_shortfall(self, n: int, timeout: float | None = None) -> tuple[bytes, int]:
        """Like read(), but also reports how many bytes were silence-padded.

        Single lock acquisition -- avoids the TOCTOU of checking len() then
        calling read() separately, which can report a shortfall that's
        already stale by the time read() actually runs.
        """
        with self._lock:
            if timeout:
                self._data.wait_for(lambda: self._len >= n, timeout=timeout)
            take = min(n, self._len)
            parts = []
            remaining = take
            while remaining > 0:
                head = self._chunks[0]
                if len(head) <= remaining:
                    parts.append(head)
                    self._chunks.popleft()
                    remaining -= len(head)
                else:
                    parts.append(head[:remaining])
                    self._chunks[0] = head[remaining:]
                    remaining = 0
            self._len -= take
            out = b"".join(parts)
        shortfall = n - take
        if shortfall:
            out += b"\x00" * shortfall
        return out, shortfall

    def __len__(self) -> int:
        with self._lock:
            return self._len
