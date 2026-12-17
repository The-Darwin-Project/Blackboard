# BlackBoard/src/state/archive_deep_retry.py
# @ai-rules:
# 1. [Pattern]: C4-N5 -- deep_retry is bounded. Every failed deep attempt (archive_event False, undecodable
#    cold copy) HINCRBYs darwin:archive:deep_attempts; at MAX_DEEP_ATTEMPTS the id is dead-lettered in one
#    MULTI (ZADD dead, ZREM deep_retry, HDEL deep_attempts), else rescheduled DEEP_RETRY_DELAY_S out.
# 2. [Gotcha]: Counter loss (Redis blip) only reschedules -- never a premature dead-letter. Success/ABSENT
#    clears both the schedule and the counter. Logs carry event_id only.
# 3. [Constraint]: <= 100 lines; Redis-only (no PG); never import src.agents.*.
"""Bounded deep-memory retry scheduling for the archive worker (VMER-2983)."""
from __future__ import annotations

import logging
import time
from typing import Any

from src.state.archive_errors import DEEP_RETRY_DELAY_S
from src.state.blackboard import BlackboardState as BB

logger = logging.getLogger("darwin.archive.deep_retry")
DEEP_ATTEMPTS = "darwin:archive:deep_attempts"  # HASH id -> failed deep-retry count
MAX_DEEP_ATTEMPTS = 12  # x DEEP_RETRY_DELAY_S (300s) ~= 1h of retries before the DLQ


async def safe_cold_get(repo: Any, event_id: str) -> tuple[Any, Any]:
    """(status, event) from repo.get_event; an undecodable cold copy (D-4 raise) -> (None, None)."""
    try:
        result = await repo.get_event(event_id)
    except Exception as exc:  # noqa: BLE001 -- per-id failure: the caller spends a deep attempt
        logger.warning("cold copy %s unreadable (%s)", event_id, type(exc).__name__)
        return None, None
    return result.status, result.event


async def reschedule_or_dead(redis: Any, event_id: str) -> bool:
    """Record a failed deep attempt; True when the id was dead-lettered instead of rescheduled."""
    try:
        attempts = int(await redis.hincrby(DEEP_ATTEMPTS, event_id, 1))
    except Exception as exc:  # noqa: BLE001 -- counter loss reschedules, never dead-letters
        logger.warning("deep attempt counter for %s failed (%s)", event_id, type(exc).__name__)
        attempts = 0
    if attempts < MAX_DEEP_ATTEMPTS:
        await redis.zadd(BB.ARCHIVE_DEEP_RETRY, {event_id: time.time() + DEEP_RETRY_DELAY_S})
        return False
    async with redis.pipeline(transaction=True) as pipe:
        pipe.zadd(BB.ARCHIVE_DEAD, {event_id: time.time()})
        pipe.zrem(BB.ARCHIVE_DEEP_RETRY, event_id)
        pipe.hdel(DEEP_ATTEMPTS, event_id)
        await pipe.execute()
    logger.error("deep_retry for %s exhausted after %d attempts; dead-lettered", event_id, attempts)
    return True


async def clear_deep(redis: Any, event_id: str) -> None:
    """Deep archival done (or nothing left to archive): drop the schedule and the counter."""
    await redis.zrem(BB.ARCHIVE_DEEP_RETRY, event_id)
    await redis.hdel(DEEP_ATTEMPTS, event_id)
