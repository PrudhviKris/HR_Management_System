"""Sliding-window, per-process rate limiter. With several API workers each one keeps its own counters;
put a shared limiter (e.g. at the reverse proxy) in front if you need a strict global limit."""

import math
import threading
import time
from collections import deque

from app.exceptions import RateLimitError

MAX_KEYS = 10_000


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str | None) -> None:
        """Count one attempt; raises RateLimitError once the limit for the window is used up."""
        key = key or "unknown"
        now = time.monotonic()
        with self._lock:
            if len(self._hits) >= MAX_KEYS:
                self._hits = {k: q for k, q in self._hits.items() if q and q[-1] > now - self.window}
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise RateLimitError(retry_after=max(1, math.ceil(q[0] + self.window - now)))
            q.append(now)

    def forgive(self, key: str | None) -> None:
        """Undo one counted attempt (used after a successful login)."""
        with self._lock:
            q = self._hits.get(key or "unknown")
            if q:
                q.pop()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
