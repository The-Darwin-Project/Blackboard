# BlackBoard/src/state/archive_sweep_fetch.py
# @ai-rules:
# 1. [Pattern]: cheap_candidates pipelines O(1) TTL/STRLEN/ZSCORE checks; fetch_docs GETs ONLY the
#    survivors in byte-budgeted pipelines, so multi-MB reply buffers never pile up toward maxmemory.
# 2. [Constraint]: TTL == -1 (key exists, no expiry) AND not pending AND not dead -> candidate.
# 3. [Constraint]: No Brain/agents imports; Redis client injected (decode_responses=True).
from __future__ import annotations

import json
from typing import Any, AsyncIterator

from src.state.archive_sweep_scan import Row

GET_BYTES_BUDGET = 8 * 1024 * 1024  # summed STRLEN per GET pipeline (one oversized doc still fits)


def safe_doc_version(raw: str) -> int | None:
    """Parse Redis event JSON for sweeper CAS TTL: missing/None->0, corrupt/non-dict/bool/<0->None."""
    try:
        doc = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(doc, dict):
        return None
    ver = doc.get("doc_version")
    if ver is None:
        return 0
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 0:
        return None
    return ver


async def cheap_candidates(redis: Any, rows: list[Row], prefix: str, pending: str,
                           dead: str) -> list[tuple[str, int]]:
    """(event_id, byte_len) for rows with a TTL-less doc that is neither pending nor dead."""
    if not rows:
        return []
    pipe = redis.pipeline(transaction=False)
    for eid, _score in rows:
        pipe.ttl(f"{prefix}{eid}").strlen(f"{prefix}{eid}")
        pipe.zscore(pending, eid).zscore(dead, eid)
    res = await pipe.execute()
    return [(eid, int(res[4 * k + 1] or 0)) for k, (eid, _s) in enumerate(rows)
            if res[4 * k] == -1 and res[4 * k + 2] is None and res[4 * k + 3] is None]


async def fetch_docs(redis: Any, cands: list[tuple[str, int]], prefix: str,
                     budget: int = GET_BYTES_BUDGET) -> AsyncIterator[dict[str, str]]:
    """Yield {event_id: raw_json} chunks whose summed size stays within `budget` bytes."""
    chunk: list[str] = []
    size = 0
    for eid, nbytes in cands:
        if chunk and size + nbytes > budget:
            yield await _get_many(redis, prefix, chunk)
            chunk, size = [], 0
        chunk.append(eid)
        size += nbytes
    if chunk:
        yield await _get_many(redis, prefix, chunk)


async def _get_many(redis: Any, prefix: str, ids: list[str]) -> dict[str, str]:
    pipe = redis.pipeline(transaction=False)
    for eid in ids:
        pipe.get(f"{prefix}{eid}")
    return {eid: raw for eid, raw in zip(ids, await pipe.execute()) if raw}
