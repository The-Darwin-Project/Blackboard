# BlackBoard/src/state/archive_raw_sha1.py
# @ai-rules:
# 1. [Pattern]: D-2 -- closed_events.raw_sha1 = sha1(raw Redis JSON, UTF-8, pre-sanitize), written at upsert.
#    Warm-TTL confirmation (consumer stale-reject AND sweeper L1) compares raw_sha1 EXACTLY when the PG row
#    has one; legacy NULL rows fall back to archive_content's canonical digest. Exact bytes also close D-3
#    (no JSONB numeric round-trip in the comparison).
# 2. [Gotcha]: Repos/fakes predating raw_sha1 are duck-typed: the upsert kwarg is passed only when the
#    signature accepts it; get_raw_sha1s is optional (absent -> {} -> canonical fallback).
# 3. [Constraint]: <= 100 lines; no I/O beyond the injected repo; event_id-only logs; never import src.agents.*.
"""Raw-JSON sha1 confirmation helpers for warm-TTL decisions (VMER-2983)."""
from __future__ import annotations

import hashlib
import inspect
import json
import logging
from typing import Any, Iterable, Optional

from src.models import EventDocument
from src.state.archive_content import stored_copy_matches

logger = logging.getLogger("darwin.archive.raw_sha1")


def raw_sha1(raw: str | bytes | bytearray) -> str:
    if isinstance(raw, (bytes, bytearray)):
        data = raw
    else:
        data = raw.encode("utf-8", errors="surrogatepass")
    return hashlib.sha1(data).hexdigest()


def _accepts_param(fn: Any, name: str) -> bool:
    try:
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


async def upsert_with_raw_sha1(
    repo: Any, event: EventDocument, sha: str, *, raw_doc: dict | None = None,
) -> bool:
    """repo.upsert_event, passing raw_sha1/raw_doc only when the repo signature accepts them."""
    fn = repo.upsert_event
    kwargs: dict[str, Any] = {}
    if _accepts_param(fn, "raw_sha1"):
        kwargs["raw_sha1"] = sha
    if raw_doc is not None and _accepts_param(fn, "raw_doc"):
        kwargs["raw_doc"] = raw_doc
    return await fn(event, **kwargs)


async def stored_raw_sha1s(repo: Any, event_ids: Iterable[str]) -> dict[str, str]:
    """Non-NULL stored raw_sha1 per id ({} when the repo has no raw_sha1 support)."""
    ids, fn = list(event_ids), getattr(repo, "get_raw_sha1s", None)
    if not ids or not inspect.iscoroutinefunction(fn):
        return {}
    return {k: v for k, v in (await fn(ids)).items() if isinstance(v, str) and v}


async def stale_copy_matches(repo: Any, event: EventDocument, sha: str) -> bool:
    """Consumer stale-reject: exact raw_sha1 when stored, else canonical digest (legacy NULL)."""
    stored = (await stored_raw_sha1s(repo, [event.id])).get(event.id)
    if stored:
        return stored == sha
    return await stored_copy_matches(repo, event)


async def warm_copy_confirmed(repo: Any, raw: str, sha: str, stored: Optional[str]) -> bool:
    """Sweeper L1: may the warm copy get its TTL? Any doubt -> False (caller enqueues instead)."""
    if stored:
        return stored == sha
    try:
        return await stored_copy_matches(repo, EventDocument(**json.loads(raw)))
    except Exception as exc:  # noqa: BLE001 -- unconfirmed is safe: the consumer re-verifies
        logger.debug("L1 legacy content check inconclusive (%s)", type(exc).__name__)
        return False
