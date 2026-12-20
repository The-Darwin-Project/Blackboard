# BlackBoard/src/state/archive_cold_tier.py
# @ai-rules:
# 1. [Constraint]: <= 100L; no asyncpg/fastapi/src.agents imports (BlackboardState duck type).
# 2. [Pattern]: Tri-state read (FOUND/ABSENT/UNAVAILABLE); UNAVAILABLE is NEVER neg-cached.
# 3. [Gotcha]: ids failing EVENT_ID_RE are ABSENT without cold query; hot GET still runs.
# 4. [Pattern]: lookup_event checks EventRepository.get_event_lookup on the CLASS.
# 5. [Pattern]: list_closed_summaries runs inside bulk_read_scope(); point lookups stay outside.
from __future__ import annotations

import inspect
import logging
import os
import re
from typing import Any

from ..models import EventDocument
from .archive_breaker import bulk_read_scope
from .archive_cold_cache import NegativeMissCache
from .archive_journal_prefetch import journal_event_ids, prefetch_journal_stamps
from .archive_models import ABSENT_RESULT, UNAVAILABLE_RESULT, ColdLookupResult, ColdLookupStatus

__all__ = [
    "EVENT_ID_RE", "ColdReadTier", "cold_lookup", "is_valid_event_id",
    "journal_event_ids", "lookup_event", "prefetch_journal_stamps",
]
logger = logging.getLogger("darwin.archive.cold_tier")
# Mirrors src/channels/slack_approval_helpers.EVENT_ID_RE (state must not import channels).
EVENT_ID_RE = re.compile(r"\A[a-zA-Z0-9_-]{1,64}\Z")

def is_valid_event_id(event_id: Any) -> bool:
    return isinstance(event_id, str) and EVENT_ID_RE.match(event_id) is not None

def _found(event: Any) -> ColdLookupResult:
    return ColdLookupResult(ColdLookupStatus.FOUND, event)

class ColdReadTier:
    """Cold-tier PG read policy, 30s ABSENT LRU cache, and bulk-read scoping."""

    def __init__(self, event_archive_repo: Any = None) -> None:
        self.event_archive_repo = event_archive_repo
        self._neg_cache = NegativeMissCache()

    @staticmethod
    def read_enabled() -> bool:
        return os.getenv("ARCHIVE_READ_ENABLED", "").strip().lower() == "true"

    def cold_events_enabled(self) -> bool:
        return self.event_archive_repo is not None and self.read_enabled()

    async def cold_lookup(self, bb: Any, event_id: str) -> ColdLookupResult:
        event = await bb.get_event_hot(event_id)
        if event is not None:
            return _found(event)
        if not self.cold_events_enabled() or not is_valid_event_id(event_id):
            return ABSENT_RESULT
        if self._neg_cache.hit(event_id):
            return ABSENT_RESULT
        try:
            result = await self.event_archive_repo.get_event(event_id)
        except Exception as exc:
            logger.warning("archive get_event unavailable for %s: %s", event_id, type(exc).__name__)
            return UNAVAILABLE_RESULT
        if result.status == ColdLookupStatus.ABSENT:
            self._neg_cache.put(event_id)
            return ABSENT_RESULT
        if result.status != ColdLookupStatus.FOUND or result.event is None:
            return UNAVAILABLE_RESULT
        cold = result.event
        if not isinstance(cold, EventDocument):
            cold = EventDocument(**cold)
        bb._notify_stamp_listeners(cold)
        return _found(cold)
    async def get_tenant_stamps(self, event_ids: list[str]) -> dict[str, dict]:
        if not event_ids or not self.cold_events_enabled():
            return {}
        try:
            return await self.event_archive_repo.get_tenant_stamps(event_ids)
        except Exception as exc:
            logger.warning("archive get_tenant_stamps unavailable: %s", exc)
            return {}
    async def list_closed_summaries(self, **kwargs: Any) -> list[dict]:
        if not self.cold_events_enabled():
            return []
        with bulk_read_scope():
            return await self.event_archive_repo.list_closed_summaries(**kwargs)


async def cold_lookup(bb: Any, event_id: str) -> ColdLookupResult:
    tier = getattr(bb, "_cold_tier", None)
    if tier is None:
        event = await bb.get_event_hot(event_id)
        return _found(event) if event is not None else ABSENT_RESULT
    return await tier.cold_lookup(bb, event_id)

async def lookup_event(bb: Any, event_id: str) -> ColdLookupResult:
    if inspect.iscoroutinefunction(getattr(type(bb), "get_event_lookup", None)):
        return await bb.get_event_lookup(event_id)
    event = await bb.get_event(event_id)
    return _found(event) if event is not None else ABSENT_RESULT
