# src/state/archive_rebuild.py
# @ai-rules:
# 1. [Pattern]: deep_retry drain retries failed ids from PG; rebuild uses persisted Redis cursor.
# 2. [Pattern]: Pause on UNAVAILABLE/stop without advancing cursor/flag; clear both at EOF.
# 3. [Constraint]: <= 100 lines; never import src.agents.* (archivist is injected).
from __future__ import annotations
import asyncio
import logging
import os
import time
from typing import Any
from src.state import archive_rebuild_cursor as rc
from src.state.archive_breaker import bulk_read_scope
from src.state.archive_deep_retry import clear_deep, reschedule_or_dead, safe_cold_get
from src.state.archive_keys import ARCHIVE_DEEP_RETRY, ARCHIVE_REBUILD_FLAG, ARCHIVE_REBUILD_CURSOR
from src.state.archive_models import ArchiveUnavailableError, ColdLookupStatus
logger = logging.getLogger("darwin.archive.rebuild")
PAGE = 100
def rebuild_streams() -> int:
    try:
        return min(4, max(2, int(os.getenv("ARCHIVE_REBUILD_STREAMS", "2"))))
    except ValueError:
        return 2
class ArchiveRebuilder:
    """Drains deep_retry and executes Qdrant rebuilds from PG."""
    def __init__(
        self, *, redis: Any, event_repo: Any, archivist: Any, pace_s: float | None = None
    ) -> None:
        self.redis, self.repo, self.archivist = redis, event_repo, archivist
        default_pace = float(os.getenv("ARCHIVE_REBUILD_PACE_S", "0.5"))
        self.pace_s = default_pace if pace_s is None else pace_s
        self.next_delay_s = 0.0
        self._outage_attempt = 0
    def _set_backoff(self, pause: bool) -> None:
        self.next_delay_s = rc.next_outage_backoff(self._outage_attempt) if pause else 0.0
        self._outage_attempt = self._outage_attempt + 1 if pause else 0
    async def drain_deep_retry(self, limit: int = 50) -> int:
        due = await self.redis.zrangebyscore(
            ARCHIVE_DEEP_RETRY, "-inf", time.time(), start=0, num=limit)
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
    async def rebuild_if_requested(self, *, stop: asyncio.Event | None = None) -> int:
        if not await self.redis.get(ARCHIVE_REBUILD_FLAG):
            self._set_backoff(False)
            return 0
        cursor = rc.parse_cursor(await self.redis.get(ARCHIVE_REBUILD_CURSOR))
        before_score, before_id = cursor if cursor else (None, None)
        logger.info("deep-memory rebuild started (cursor=%s)", before_id or "start")
        sem, archived = asyncio.Semaphore(rebuild_streams()), 0
        while not (stop is not None and stop.is_set()):
            try:
                with bulk_read_scope():
                    rows = await self.repo.list_closed_summaries(
                        limit=PAGE, before_score=before_score, before_id=before_id)
            except ArchiveUnavailableError:
                self._set_backoff(True)
                logger.warning("deep-memory rebuild paused (backoff=%.0fs)", self.next_delay_s)
                return archived
            ids = [r["id"] for r in rows if r.get("id")]
            if not ids:
                self._set_backoff(False)
                await self.redis.delete(ARCHIVE_REBUILD_CURSOR)
                await self.redis.delete(ARCHIVE_REBUILD_FLAG)
                logger.info("deep-memory rebuild finished (archived=%d)", archived)
                return archived
            count, paused, incomplete = await rc.run_rebuild_page(
                self.redis, self.repo, self._archive, ids, sem, stop)
            archived += count
            if paused:
                self._set_backoff(True)
                logger.warning("deep-memory rebuild paused (backoff=%.0fs)", self.next_delay_s)
            if paused or incomplete:
                return archived
            self._set_backoff(False)
            before_score, before_id = rows[-1].get("closed_score"), rows[-1].get("id")
            if before_score is not None and before_id:
                if not await rc.checkpoint_cursor(self.redis, before_score, before_id):
                    return archived
            if (stop is not None and stop.is_set()) or (
                    self.pace_s > 0 and await rc.cooperative_sleep(stop, self.pace_s)):
                return archived
        return archived
    async def _archive(self, event: Any) -> bool:
        try:
            return bool(await self.archivist.archive_event(event))
        except Exception as exc:  # noqa: BLE001
            logger.warning("archive_event %s raised (%s)", getattr(event, "id", "?"),
                           type(exc).__name__)
            return False
