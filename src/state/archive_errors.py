# BlackBoard/src/state/archive_errors.py
# @ai-rules:
# 1. [Pattern]: Error taxonomy -- transient (Redis ConnectionError/TimeoutError, PG outage via
#    is_archive_unavailable) never consumes an attempt; OOM is typed.
# 2. [Pattern]: FailureLedger owns attempt counting, 4-KEY quarantine, coalesced requeue,
#    deep_retry ZSET scheduling, and delegates bounded replay buffer to archive_ledger_buffer.
# 3. [Constraint]: <= 100 lines; never import src.agents.*; buffers are bounded (oldest dropped).
"""Archive worker error classification and failure ledger (VMER-2983)."""
from __future__ import annotations

import logging
import time
from typing import Any

import redis.exceptions as rx

from . import archive_keys as AK
from src.state.archive_ledger_buffer import LedgerReplayBuffer
from src.state.archive_lua import LUA_COALESCE_ARCHIVE, QUARANTINE_SCRIPT
from src.state.archive_pool import is_archive_unavailable

logger = logging.getLogger("darwin.archive.errors")
MAX_ATTEMPTS = 5
DEEP_RETRY_DELAY_S = 300.0
BUFFER_MAX = 1024


def is_oom(exc: BaseException) -> bool:
    """True when Redis refused a write because maxmemory (noeviction) is exhausted."""
    return isinstance(exc, rx.OutOfMemoryError) or (
        isinstance(exc, rx.ResponseError) and str(exc).startswith("OOM ")
    )


def is_transient(exc: BaseException) -> bool:
    """True for retry-without-attempt failures: Redis pressure or PG cold-tier outage."""
    if isinstance(exc, (rx.ConnectionError, rx.TimeoutError)):
        return True
    return not isinstance(exc, rx.RedisError) and is_archive_unavailable(exc)


class FailureLedger:
    """Attempts, quarantine, requeue and deep_retry with a bounded OOM-safe memory buffer."""

    def __init__(self, redis: Any) -> None:
        self.redis = redis
        self._buffer = LedgerReplayBuffer(BUFFER_MAX)
        self._deep = self._buffer.deep
        self._lrem = self._buffer.lrem

    async def handle(self, event_id: str, source: str, exc: BaseException) -> bool:
        """Classify + act on a failure. Returns False when id could not leave `source`."""
        retry = is_transient(exc) or is_oom(exc)
        logger.warning(
            "archive %s failed (%s, transient=%s)", event_id, type(exc).__name__, retry
        )
        if not retry and await self._record_failure(event_id) >= MAX_ATTEMPTS:
            await self.quarantine(event_id, source)
            return True
        try:  # claim cleared pending, so ZADD NX succeeds and re-LPUSHes; then drop claimed copy
            await self.redis.eval(
                LUA_COALESCE_ARCHIVE, 2, AK.ARCHIVE_PENDING, AK.ARCHIVE_QUEUE, time.time(), event_id
            )
            await self.redis.lrem(source, 1, event_id)
            return True
        except Exception as requeue_exc:  # noqa: BLE001 -- left in source; recovered by consumer
            logger.warning("requeue %s failed (%s)", event_id, type(requeue_exc).__name__)
            return False

    async def _record_failure(self, event_id: str) -> int:
        try:
            return int(await self.redis.hincrby(AK.ARCHIVE_ATTEMPTS, event_id, 1))
        except Exception as exc:  # noqa: BLE001 -- C4-N2: transient requeues; WRONGTYPE dead
            logger.warning("attempt counter for %s failed (%s)", event_id, type(exc).__name__)
            return 0 if is_transient(exc) or is_oom(exc) else MAX_ATTEMPTS

    async def quarantine(self, event_id: str, source_list: str) -> None:
        """4-KEY allow-oom quarantine: ZADD dead, ZREM pending, LREM source, HDEL attempts."""
        keys = [AK.ARCHIVE_ATTEMPTS, AK.ARCHIVE_DEAD, AK.ARCHIVE_PENDING, source_list]
        try:
            await self.redis.eval(QUARANTINE_SCRIPT, 4, *keys, event_id, time.time())
            logger.error("archive event %s quarantined to %s", event_id, AK.ARCHIVE_DEAD)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "quarantine of %s failed (%s); buffering tail LREM", event_id, type(exc).__name__
            )
            self._buffer.buffer_lrem(source_list, event_id)

    async def schedule_deep_retry(self, event_id: str, delay_s: float = DEEP_RETRY_DELAY_S) -> None:
        when = time.time() + delay_s
        try:
            await self.redis.zadd(AK.ARCHIVE_DEEP_RETRY, {event_id: when})
        except Exception as exc:  # noqa: BLE001
            logger.warning("deep_retry ZADD for %s buffered (%s)", event_id, type(exc).__name__)
            self._buffer.buffer_deep(event_id, when)

    async def flush(self) -> int:
        """Replay buffered deep_retry ZADDs and tail LREMs; stops at first Redis failure."""
        return await self._buffer.flush(self.redis)
