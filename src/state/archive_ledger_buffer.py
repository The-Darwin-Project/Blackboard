# src/state/archive_ledger_buffer.py
# @ai-rules:
# 1. [Pattern]: Bounded OOM-safe replay buffer (deep_retry ZADD + tail LREM) for FailureLedger.
# 2. [Constraint]: <= 45 lines; oldest entries drop on overflow; never import src.agents.*.
"""Bounded Redis replay buffer for archive failure ledger (VMER-3021)."""
from __future__ import annotations

import logging
from collections import deque
from typing import Any

from . import archive_keys as AK

logger = logging.getLogger("darwin.archive.errors")

class LedgerReplayBuffer:
    """Stores deferred deep_retry ZADDs and tail LREMs until Redis accepts writes again."""

    def __init__(self, maxlen: int) -> None:
        self.deep: deque[tuple[str, float]] = deque(maxlen=maxlen)
        self.lrem: deque[tuple[str, str]] = deque(maxlen=maxlen)

    def buffer_deep(self, event_id: str, when: float) -> None:
        self.deep.append((event_id, when))

    def buffer_lrem(self, source_list: str, event_id: str) -> None:
        self.lrem.append((source_list, event_id))

    async def flush(self, redis: Any) -> int:
        """Replay buffered writes; stop at first Redis failure. Returns replayed count."""
        done = 0
        try:
            while self.deep:
                event_id, when = self.deep[0]
                await redis.zadd(AK.ARCHIVE_DEEP_RETRY, {event_id: when})
                self.deep.popleft()
                done += 1
            while self.lrem:
                source_list, event_id = self.lrem[0]
                await redis.lrem(source_list, 1, event_id)
                self.lrem.popleft()
                done += 1
        except Exception as exc:  # noqa: BLE001
            logger.debug("failure-ledger flush paused (%s)", type(exc).__name__)
        return done
