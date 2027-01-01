"""
Result Cache
============
A thread-safe LRU cache with a lifetime per entry and two budgets: a number
of entries and a number of bytes (``bytes``/``str`` values count their length;
other values count only against the entry budget). A value larger than the
per-entry cap is not stored at all.

The computation routes keep serialised results here, keyed by
``result_key``: the domain, its algorithm version, the mathcore version and
the validated input, so equivalent requests (a legacy path and its /api/v1
successor, a body with and without its defaults) share one entry, and an
algorithm change never serves stale results. Only complete results are
stored (see DomainPlugin.complete).
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections import OrderedDict
from typing import Any

log = logging.getLogger("math-engine.cache")


def _size_of(value: Any) -> int:
    return len(value) if isinstance(value, (bytes, bytearray, str)) else 0


class LRUTTLCache:
    """Least-recently-used eviction, a lifetime per entry, and entry and byte budgets."""

    def __init__(
        self,
        max_size: int = 1024,
        default_ttl_seconds: int = 3600,
        max_bytes: int | None = None,
        max_entry_bytes: int | None = None,
    ):
        self.max_size = max_size
        self.default_ttl = default_ttl_seconds
        self.max_bytes = max_bytes
        self.max_entry_bytes = max_entry_bytes
        self._cache: OrderedDict[str, tuple[Any, float, int]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.rejected = 0

    def configure(self, *, max_size: int, default_ttl_seconds: int, max_bytes: int, max_entry_bytes: int) -> None:
        with self._lock:
            self.max_size = max_size
            self.default_ttl = default_ttl_seconds
            self.max_bytes = max_bytes
            self.max_entry_bytes = max_entry_bytes
            self._evict()

    def _evict(self) -> None:
        while self._cache and (
            len(self._cache) > self.max_size or (self.max_bytes is not None and self._bytes > self.max_bytes)
        ):
            _, (_, _, size) = self._cache.popitem(last=False)
            self._bytes -= size
            self.evictions += 1

    def get(self, key: str) -> Any | None:
        """The value stored under key, unless it is missing or expired."""
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                self.misses += 1
                return None
            value, expires_at, size = entry
            if time.time() > expires_at:
                del self._cache[key]
                self._bytes -= size
                self.misses += 1
                return None
            self._cache.move_to_end(key)
            self.hits += 1
            return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        """Store value under key. Returns False, storing nothing, when it is larger than the per-entry cap."""
        size = _size_of(value)
        limit = self.max_entry_bytes
        if self.max_bytes is not None:
            limit = self.max_bytes if limit is None else min(limit, self.max_bytes)
        if limit is not None and size > limit:
            with self._lock:
                self.rejected += 1
            return False
        expires_at = time.time() + (ttl if ttl is not None else self.default_ttl)
        with self._lock:
            old = self._cache.pop(key, None)
            if old is not None:
                self._bytes -= old[2]
            self._cache[key] = (value, expires_at, size)
            self._bytes += size
            self._evict()
        return True

    def clear(self) -> None:
        """Remove every entry and reset the counters."""
        with self._lock:
            self._cache.clear()
            self._bytes = 0
            self.hits = self.misses = self.evictions = self.rejected = 0

    def stats(self) -> dict[str, Any]:
        """Sizes, budgets, counters and hit ratio."""
        with self._lock:
            total_requests = self.hits + self.misses
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "bytes": self._bytes,
                "max_bytes": self.max_bytes,
                "max_entry_bytes": self.max_entry_bytes,
                "hits": self.hits,
                "misses": self.misses,
                "evictions": self.evictions,
                "rejected": self.rejected,
                "total_requests": total_requests,
                "hit_ratio": round(self.hits / total_requests, 4) if total_requests else 0.0,
            }


# The process-wide result cache; mde.app applies the configured budgets at startup.
math_cache = LRUTTLCache(max_size=4096, default_ttl_seconds=3600, max_bytes=256 * 1024 * 1024,
                         max_entry_bytes=8 * 1024 * 1024)


def generate_cache_key(path: str, body: bytes) -> str:
    """A SHA-256 fingerprint of a path and a raw body."""
    hasher = hashlib.sha256()
    hasher.update(path.encode("utf-8"))
    hasher.update(b"::")
    hasher.update(body)
    return hasher.hexdigest()


def result_key(domain_id: str, algorithm_version: str, engine_version: str, canonical_input: str) -> str:
    """A SHA-256 fingerprint of one computation: what was computed, by which code, from which validated input."""
    hasher = hashlib.sha256()
    for part in (domain_id, algorithm_version, engine_version, canonical_input):
        hasher.update(part.encode("utf-8"))
        hasher.update(b"\x00")
    return hasher.hexdigest()
