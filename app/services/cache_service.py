"""Lightweight in-memory TTL cache to protect upstream Railway API rate limits."""

import time
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


class TTLCache:
    """Simple time-to-live in-memory key-value cache."""

    def __init__(self, default_ttl_seconds: int = 60):
        self.default_ttl_seconds = default_ttl_seconds
        self._store: Dict[str, _CacheEntry] = {}

    def get(self, key: str) -> Optional[Any]:
        """Return cached value if present and unexpired, else None."""
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() > entry.expires_at:
            self._store.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """Store a value with a TTL in seconds (no-op if ttl <= 0)."""
        ttl = self.default_ttl_seconds if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            return
        self._store[key] = _CacheEntry(
            value=value,
            expires_at=time.monotonic() + ttl,
        )

    def delete(self, key: str) -> None:
        """Remove a key from the cache."""
        self._store.pop(key, None)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        self._store.clear()


_railway_cache: Optional[TTLCache] = None


def get_railway_cache(default_ttl_seconds: int = 60) -> TTLCache:
    """Return the shared singleton TTLCache for RailRadar responses."""
    global _railway_cache
    if _railway_cache is None:
        _railway_cache = TTLCache(default_ttl_seconds=default_ttl_seconds)
    return _railway_cache
