# src/state/archive_rebuild_cursor.py
# @ai-rules:
# 1. [Pattern]: Persisted [closed_score, event_id] cursor; rejects bad JSON, non-finite, bad id.
# 2. [Constraint]: <= 100 lines; zero asyncpg/fastapi/src.agents.* imports.
from __future__ import annotations
import asyncio, json, logging, math
from typing import Any
from src.state.archive_cold_tier import is_valid_event_id
from src.state.archive_deep_retry import clear_deep, reschedule_or_dead, safe_cold_get
from src.state.archive_keys import ARCHIVE_REBUILD_CURSOR
from src.state.archive_models import ColdLookupStatus
logger = logging.getLogger("darwin.archive.rebuild")
OUTAGE_BACKOFF_BASE_S, OUTAGE_BACKOFF_MAX_S = 30.0, 300.0
def next_outage_backoff(attempt: int) -> float:
    return min(OUTAGE_BACKOFF_MAX_S, OUTAGE_BACKOFF_BASE_S * (2 ** max(0, attempt)))
def _valid_cursor_pair(score: Any, event_id: Any) -> bool:
    return (not isinstance(score, bool) and isinstance(score, (int, float)) and math.isfinite(score)
            and isinstance(event_id, str) and is_valid_event_id(event_id))
def parse_cursor(raw: str | bytes | None) -> tuple[float, str] | None:
    if raw is None or len(raw) > 256:
        if raw:
            logger.warning("corrupt rebuild cursor ignored (oversized)")
        return None
    try:
        v = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        if isinstance(v, list) and len(v) == 2 and _valid_cursor_pair(v[0], v[1]):
            return float(v[0]), v[1]
        logger.warning("corrupt rebuild cursor ignored")
    except (ValueError, TypeError) as exc:
        logger.warning("corrupt rebuild cursor ignored (%s)", type(exc).__name__)
    return None
async def checkpoint_cursor(redis: Any, score: float, event_id: str) -> bool:
    if not _valid_cursor_pair(score, event_id):
        logger.warning("refusing to persist invalid rebuild cursor")
        return False
    try:
        val = json.dumps([float(score), event_id], allow_nan=False)
        await redis.set(ARCHIVE_REBUILD_CURSOR, val)
        return True
    except Exception as exc:
        logger.warning("rebuild cursor checkpoint failed (%s)", type(exc).__name__)
        return False
async def cooperative_sleep(stop: asyncio.Event | None, delay_s: float) -> bool:
    if stop is None:
        await asyncio.sleep(delay_s)
        return False
    try:
        await asyncio.wait_for(stop.wait(), timeout=delay_s)
        return True
    except TimeoutError:
        return False
async def run_rebuild_page(
    redis: Any, repo: Any, archive_fn: Any, ids: list[str],
    sem: asyncio.Semaphore, stop: asyncio.Event | None
) -> tuple[int, bool, bool]:
    paused = incomplete = False
    async def _one(event_id: str) -> bool:
        nonlocal paused, incomplete
        if paused or (stop and stop.is_set()):
            incomplete = True
            return False
        async with sem:
            if paused or (stop and stop.is_set()):
                incomplete = True
                return False
            status, event = await safe_cold_get(repo, event_id)
            if status == ColdLookupStatus.UNAVAILABLE or paused or (stop and stop.is_set()):
                paused = paused or status == ColdLookupStatus.UNAVAILABLE
                incomplete = True
                return False
            if status == ColdLookupStatus.ABSENT:
                return False
            ok = status == ColdLookupStatus.FOUND and bool(await archive_fn(event))
            if ok:
                try:
                    await clear_deep(redis, event_id)
                except Exception as e:
                    logger.debug("clear_deep %s failed (%s)", event_id, type(e).__name__)
                return True
            if paused or (stop and stop.is_set()):
                incomplete = True
            else:
                try:
                    await reschedule_or_dead(redis, event_id)
                except Exception as e:
                    logger.warning("reschedule_or_dead %s failed (%s)", event_id, type(e).__name__)
                    incomplete = True
            return False
    results = await asyncio.gather(*(_one(i) for i in ids), return_exceptions=True)
    count = 0
    for r in results:
        if isinstance(r, asyncio.CancelledError):
            raise r
        if isinstance(r, BaseException):
            logger.warning("rebuild task failed (%s)", type(r).__name__)
            incomplete = True
        else:
            count += int(r is True)
    return count, paused, incomplete
