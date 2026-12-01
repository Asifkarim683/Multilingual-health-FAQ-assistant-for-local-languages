"""Bounded in-memory TTL/LRU caches matching docs/schema.md section 5."""

from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from threading import Lock
from typing import Generic, TypeVar

T = TypeVar("T")


class BoundedTTLCache(Generic[T]):
    """Thread-safe LRU cache with fixed capacity and per-entry TTL expiration."""

    def __init__(self, max_size: int, ttl_seconds: int) -> None:
        self._max_size = max(1, max_size)
        self._ttl_seconds = max(1, ttl_seconds)
        self._items: OrderedDict[str, tuple[float, T]] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> T | None:
        """Return cached value if present and unexpired, else None."""
        now = time.monotonic()
        with self._lock:
            entry = self._items.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return value

    def set(self, key: str, value: T) -> None:
        """Insert or update entry with fresh TTL, evicting oldest if over capacity."""
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            self._items[key] = (expires_at, value)
            while len(self._items) > self._max_size:
                self._items.popitem(last=False)

    def clear(self) -> None:
        """Remove all entries from cache."""
        with self._lock:
            self._items.clear()


def build_answer_cache_key(
    normalized_query: str,
    language: str,
    kb_version: str,
    prompt_version: str,
) -> str:
    """Compute SHA-256 cache key matching docs/schema.md section 5."""
    payload = "|".join((normalized_query.casefold(), language, kb_version, prompt_version))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
