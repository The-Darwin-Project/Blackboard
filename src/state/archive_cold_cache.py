# BlackBoard/src/state/archive_cold_cache.py
# @ai-rules:
# 1. [Constraint]: <= 45L; pure stdlib + archive_keys only (no redis/asyncpg/fastapi/src.agents).
# 2. [Pattern]: Bounded ABSENT-only LRU negative cache (monotonic TTL). UNAVAILABLE never enters.
from __future__ import annotations

import time
from collections import OrderedDict

from .archive_keys import ARCHIVE_NEG_CACHE_MAX, ARCHIVE_NEG_CACHE_TTL_SECONDS


class NegativeMissCache:
    """Bounded LRU storing monotonic expiry timestamps for ABSENT event IDs."""

    def __init__(self, *, max_size: int = ARCHIVE_NEG_CACHE_MAX,
                 ttl_seconds: float = ARCHIVE_NEG_CACHE_TTL_SECONDS) -> None:
        self._entries: OrderedDict[str, float] = OrderedDict()
        self._max_size = max_size
        self._ttl_seconds = ttl_seconds

    def hit(self, event_id: str) -> bool:
        expiry = self._entries.get(event_id)
        if expiry is None:
            return False
        if expiry <= time.monotonic():
            self._entries.pop(event_id, None)
            return False
        self._entries.move_to_end(event_id)
        return True

    def put(self, event_id: str) -> None:
        self._entries[event_id] = time.monotonic() + self._ttl_seconds
        self._entries.move_to_end(event_id)
        while len(self._entries) > self._max_size:
            self._entries.popitem(last=False)

    def invalidate(self, event_id: str) -> None:
        self._entries.pop(event_id, None)

    def __len__(self) -> int:
        return len(self._entries)

    def __bool__(self) -> bool:
        return bool(self._entries)
