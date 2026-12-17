# BlackBoard/src/state/archive_cold_tier.py
# @ai-rules:
# 1. [Constraint]: <= 100L; no asyncpg/fastapi/src.agents imports (BlackboardState duck type).
# 2. [Pattern]: Tri-state read (FOUND / ABSENT / UNAVAILABLE). UNAVAILABLE is NEVER neg-cached;
#    follow-up creators MUST refuse (503 / archive_unavailable) instead of treating it as a miss.
# 3. [Gotcha]: ids failing EVENT_ID_RE are ABSENT without a cold query (M6); the hot GET still
#    runs so legacy Redis-only ids keep resolving byte-identically.
# 4. [Pattern]: lookup_event dispatches on the explicit EventRepository.get_event_lookup port,
#    resolved on the CLASS (never instance __dict__); duck types lacking it get 2-state get_event.
"""Cold-tier (PG archive) read helpers extracted from BlackboardState (VMER-2983 fix A)."""
from __future__ import annotations

import inspect
import logging
import re
from typing import Any, Iterable

from ..models import EventDocument
from .archive_models import ABSENT_RESULT, UNAVAILABLE_RESULT, ColdLookupResult, ColdLookupStatus

logger = logging.getLogger("darwin.archive.cold_tier")

# Mirrors src/channels/slack_approval_helpers.EVENT_ID_RE (state must not import channels).
EVENT_ID_RE = re.compile(r"\A[a-zA-Z0-9_-]{1,64}\Z")


def is_valid_event_id(event_id: Any) -> bool:
    """True when event_id is a well-formed event id safe to send to the cold tier."""
    return isinstance(event_id, str) and EVENT_ID_RE.match(event_id) is not None


def _found(event: Any) -> ColdLookupResult:
    return ColdLookupResult(ColdLookupStatus.FOUND, event)


async def cold_lookup(bb: Any, event_id: str) -> ColdLookupResult:
    """Redis first, then (opt-in) cold archive; 3-state result with a 30s ABSENT-only LRU."""
    event = await bb.get_event_hot(event_id)
    if event is not None:
        return _found(event)
    if not bb._cold_events_enabled() or not is_valid_event_id(event_id):
        return ABSENT_RESULT
    if bb._neg_cache_hit(event_id):
        return ABSENT_RESULT
    try:
        result = await bb._event_archive_repo.get_event(event_id)
    except Exception as exc:  # UNAVAILABLE: repo outage must not poison the cache
        logger.warning("archive get_event unavailable for %s: %s", event_id, type(exc).__name__)
        return UNAVAILABLE_RESULT
    if result.status == ColdLookupStatus.ABSENT:
        bb._neg_cache_put(event_id)
        return ABSENT_RESULT
    if result.status != ColdLookupStatus.FOUND or result.event is None:
        return UNAVAILABLE_RESULT  # never cached
    cold = result.event
    if not isinstance(cold, EventDocument):
        cold = EventDocument(**cold)
    bb._notify_stamp_listeners(cold)
    return _found(cold)


def _uses_tri_state(bb: Any) -> bool:
    """True when bb's class implements the tri-state get_event_lookup port (coroutine method)."""
    return inspect.iscoroutinefunction(getattr(type(bb), "get_event_lookup", None))


async def lookup_event(bb: Any, event_id: str) -> ColdLookupResult:
    """Route-facing tri-state read; falls back to get_event (FOUND/ABSENT only) for duck types."""
    if _uses_tri_state(bb):
        return await bb.get_event_lookup(event_id)
    event = await bb.get_event(event_id)
    return _found(event) if event is not None else ABSENT_RESULT


def journal_event_ids(bb: Any, raws: Iterable[Any]) -> list[str]:
    """Distinct [evt-*] tags in untagged journal entries (ws-tagged ones carry own stamp)."""
    ids: dict[str, None] = {}
    for raw in raws:
        ws_id, clean = bb._split_journal_ws(raw)
        if ws_id is None:
            ids.update(dict.fromkeys(bb._JOURNAL_EID_TAG_RE.findall(clean)))
    return list(ids)


async def prefetch_journal_stamps(bb: Any, raws: Iterable[Any]) -> dict[str, Any]:
    """One batched get_tenant_stamps call for a journal page (M3); unresolved ids map to None."""
    ids = journal_event_ids(bb, raws)
    if not ids:
        return {}
    stamps = await bb.get_tenant_stamps(ids)
    return {eid: stamps.get(eid) for eid in ids}
