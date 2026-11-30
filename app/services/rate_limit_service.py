"""Lightweight bounded per-client rate limiter to protect public endpoints and upstream quotas."""

import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class _WindowBucket:
    window_start: float
    count: int


class RateLimiter:
    """Fixed-window per-key rate limiter with bounded memory."""

    def __init__(self, limit_per_minute: int = 120, window_seconds: int = 60, max_keys: int = 50000):
        self.limit_per_minute = max(1, limit_per_minute)
        self.window_seconds = max(1, window_seconds)
        self.max_keys = max(100, max_keys)
        self._buckets: "OrderedDict[str, _WindowBucket]" = OrderedDict()

    def check(self, key: str, limit_override: Optional[int] = None) -> Tuple[bool, int]:
        """Consume one request slot for `key`. Returns (allowed, retry_after_seconds)."""
        limit = max(1, limit_override) if limit_override is not None else self.limit_per_minute
        now = time.monotonic()
        bucket = self._buckets.get(key)

        if bucket is None or (now - bucket.window_start) >= self.window_seconds:
            self._buckets[key] = _WindowBucket(window_start=now, count=1)
            self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
            return True, 0

        self._buckets.move_to_end(key)
        if bucket.count >= limit:
            retry_after = max(1, int(self.window_seconds - (now - bucket.window_start)) + 1)
            return False, retry_after

        bucket.count += 1
        return True, 0

    def clear(self) -> None:
        """Clear all rate-limit buckets."""
        self._buckets.clear()


_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter(limit_per_minute: int = 120) -> RateLimiter:
    """Return shared singleton RateLimiter."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter(limit_per_minute=limit_per_minute)
    return _rate_limiter
