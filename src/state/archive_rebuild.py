# BlackBoard/src/state/archive_rebuild.py
# @ai-rules:
# 1. [Pattern]: deep_retry drain -- ids whose Qdrant/LLM archival returned False are retried from the PG cold copy
#    (Redis warm copy may be gone); success/ABSENT -> clear, failure/undecodable (D-4) -> reschedule_or_dead (C4-N5).
# 2. [Pattern]: Deep-memory rebuild is requested via the Redis flag darwin:archive:rebuild (set by Brain routes);
#    the worker streams PG closed_events by (closed_score, event_id) keyset with 2..4 bounded concurrent streams
#    (ARCHIVE_REBUILD_STREAMS) + pacing, BYPASSING the uuid5 existence pre-check, then DELs the flag.
# 3. [Constraint]: <= 100 lines; never import src.agents.* (archivist instance is injected).
"""Archive worker deep_retry drain and Qdrant rebuild (VMER-2983)."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from src.state.archive_breaker import bulk_read_scope
from src.state.archive_deep_retry import clear_deep, reschedule_or_dead, safe_cold_get
from src.state.archive_models import ColdLookupStatus
from src.state.blackboard import BlackboardState as BB

logger = logging.getLogger("darwin.archive.rebuild")
PAGE = 100


def rebuild_streams() -> int:
    try:
        return min(4, max(2, int(os.getenv("ARCHIVE_REBUILD_STREAMS", "2"))))
    except ValueError:
        return 2


class ArchiveRebuilder:
    """Drains deep_retry and executes flag-requested Qdrant rebuilds from the PG cold tier."""

    def __init__(self, *, redis: Any, event_repo: Any, archivist: Any, pace_s: float | None = None) -> None:
        self.redis, self.repo, self.archivist = redis, event_repo, archivist
        self.pace_s = float(os.getenv("ARCHIVE_REBUILD_PACE_S", "0.5")) if pace_s is None else pace_s

    async def drain_deep_retry(self, limit: int = 50) -> int:
        """Retry due deep_retry ids from PG; returns successes (C4-N5: attempt-capped)."""
        due = await self.redis.zrangebyscore(
            BB.ARCHIVE_DEEP_RETRY, "-inf", time.time(), start=0, num=limit)
        done = 0
        for event_id in due:
            status, event = await safe_cold_get(self.repo, event_id)
            if status == ColdLookupStatus.UNAVAILABLE:
                logger.warning("deep_retry paused: PG cold tier unavailable")
                break
            ok = status == ColdLookupStatus.FOUND and await self._archive(event)
            if ok or status == ColdLookupStatus.ABSENT:
                await clear_deep(self.redis, event_id)
                done += int(ok)
            else:
                await reschedule_or_dead(self.redis, event_id)
        return done

    async def rebuild_if_requested(self) -> int:
        """Run a full PG-keyset rebuild when the Redis flag is set; returns archived count."""
        if not await self.redis.get(BB.ARCHIVE_REBUILD_FLAG):
            return 0
        streams = rebuild_streams()
        sem, archived = asyncio.Semaphore(streams), 0
        before_score: float | None = None
        before_id: str | None = None
        logger.info("deep-memory rebuild started (streams=%d)", streams)

        async def _one(event_id: str) -> bool:
            async with sem:
                status, event = await safe_cold_get(self.repo, event_id)
                ok = status == ColdLookupStatus.FOUND and await self._archive(event)
                await asyncio.sleep(self.pace_s)
                return ok

        while True:
            with bulk_read_scope():  # NEW-2: scan 57014 must not trip the point-lookup breaker
                rows = await self.repo.list_closed_summaries(
                    limit=PAGE, before_score=before_score, before_id=before_id)
            ids = [r.get("id") for r in rows if r.get("id")]
            if not ids:
                break
            archived += sum(await asyncio.gather(*(_one(i) for i in ids)))
            before_score, before_id = rows[-1].get("closed_score"), rows[-1].get("id")
        await self.redis.delete(BB.ARCHIVE_REBUILD_FLAG)
        logger.info("deep-memory rebuild finished (archived=%d)", archived)
        return archived

    async def _archive(self, event: Any) -> bool:
        try:
            return bool(await self.archivist.archive_event(event))
        except Exception as exc:  # noqa: BLE001 -- archive_event should not raise; treat as retryable
            logger.warning("archive_event %s raised (%s)", getattr(event, "id", "?"), type(exc).__name__)
            return False
