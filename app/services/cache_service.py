"""Bounded LRU TTL cache with async singleflight coalescing for high-traffic scale."""

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Optional


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


class TTLCache:
    """Bounded LRU time-to-live in-memory cache with in-flight request coalescing."""

    def __init__(self, default_ttl_seconds: int = 60, max_entries: int = 10000):
        self.default_ttl_seconds = default_ttl_seconds
        self.max_entries = max(1, max_entries)
        self._store: "OrderedDict[str, _CacheEntry]" = OrderedDict()
        self._stale_store: "OrderedDict[str, Any]" = OrderedDict()
        self._inflight: Dict[str, asyncio.Task[Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        """Return cached value if present and unexpired, updating LRU recency."""
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() > entry.expires_at:
            self._store.pop(key, None)
            self._set_stale(key, entry.value)
            return None
        self._store.move_to_end(key)
        return entry.value

    def _set_stale(self, key: str, value: Any) -> None:
        """Keep a bounded fallback copy for serving when upstream is rate-limited/down."""
        if key in self._stale_store:
            self._stale_store.move_to_end(key)
        self._stale_store[key] = value
        while len(self._stale_store) > self.max_entries:
            self._stale_store.popitem(last=False)

    def get_stale(self, key: str) -> Optional[Any]:
        """Return the last-known cached value even if its fresh TTL has expired."""
        if key in self._store:
            return self._store[key].value
        if key in self._stale_store:
            self._stale_store.move_to_end(key)
            return self._stale_store[key]
        return None

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        """Store a value with a TTL in seconds and evict oldest entries when full."""
        ttl = self.default_ttl_seconds if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            return
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = _CacheEntry(
            value=value,
            expires_at=time.monotonic() + ttl,
        )
        self._set_stale(key, value)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)

    async def coalesce(self, key: str, loader: Callable[[], Awaitable[Any]]) -> Any:
        """Deduplicate concurrent upstream calls for the same cache key (singleflight)."""
        existing_task = self._inflight.get(key)
        if existing_task is not None:
            return await asyncio.shield(existing_task)

        task = asyncio.create_task(loader())
        self._inflight[key] = task
        try:
            return await asyncio.shield(task)
        finally:
            if self._inflight.get(key) is task:
                self._inflight.pop(key, None)

    def delete(self, key: str) -> None:
        """Remove a key from the cache."""
        self._store.pop(key, None)
        self._stale_store.pop(key, None)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        self._store.clear()
        self._stale_store.clear()
        self._inflight.clear()

    def __len__(self) -> int:
        return len(self._store)


_railway_cache: Optional[TTLCache] = None
_tts_cache: Optional[TTLCache] = None


def get_railway_cache(default_ttl_seconds: int = 60, max_entries: int = 10000) -> TTLCache:
    """Return the shared singleton TTLCache for RailRadar responses."""
    global _railway_cache
    if _railway_cache is None:
        _railway_cache = TTLCache(default_ttl_seconds=default_ttl_seconds, max_entries=max_entries)
    return _railway_cache


def get_tts_cache(default_ttl_seconds: int = 3600, max_entries: int = 2000) -> TTLCache:
    """Return the shared singleton TTLCache for repeated Sarvam TTS audio clips."""
    global _tts_cache
    if _tts_cache is None:
        _tts_cache = TTLCache(default_ttl_seconds=default_ttl_seconds, max_entries=max_entries)
    return _tts_cache
