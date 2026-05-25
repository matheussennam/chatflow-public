from __future__ import annotations

import time
from collections import defaultdict, deque
from functools import lru_cache
from threading import Lock

from app.core.config import get_settings


class InMemoryRateLimiter:
    def __init__(self, *, window_seconds: int, max_events: int) -> None:
        self.window_seconds = window_seconds
        self.max_events = max_events
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._events[key]
            while bucket and now - bucket[0] > self.window_seconds:
                bucket.popleft()
            if len(bucket) >= self.max_events:
                return False
            bucket.append(now)
            return True


@lru_cache(maxsize=1)
def get_rate_limiter() -> InMemoryRateLimiter:
    settings = get_settings()
    return InMemoryRateLimiter(
        window_seconds=settings.rate_limit_window_seconds,
        max_events=settings.rate_limit_max_per_contact,
    )
