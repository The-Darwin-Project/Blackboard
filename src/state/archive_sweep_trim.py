# BlackBoard/src/state/archive_sweep_trim.py
# @ai-rules:
# 1. [Pattern]: >7d PG-verified hot-index trim. Per-index ZsetKeysetCursor ("trim:<index>") walks
#    ids older than TRIM_AGE_S; alive ids (Redis key present) are stepped past, so an alive-old
#    head can never block trimming of missing ids behind it. Short page (age cutoff / end) wraps.
# 2. [Constraint]: The cursor advances only AFTER get_doc_versions succeeds; a PG outage raises,
#    the page is retried next tick (no id is ever skipped unverified). Ghosts (absent in Redis
#    AND PG) are logged, then removed with the rest of the missing ids.
# 3. [Constraint]: No Brain/agents imports; Redis client + repo injected.
from __future__ import annotations

import logging
import time
from typing import Any

from src.state.archive_sweep_scan import ZsetKeysetCursor

logger = logging.getLogger("darwin.archive.sweeper")
TRIM_AGE_S = 7 * 86400


async def trim_index(redis: Any, repo: Any, index: str, prefix: str, *, batch: int,
                     max_batches: int) -> int:
    """ZREM ids of `index` older than TRIM_AGE_S whose `prefix<id>` key is gone; returns count."""
    cursor = ZsetKeysetCursor(redis, index, f"trim:{index}")
    trimmed = 0
    for _ in range(max_batches):
        rows = await cursor.next_page(batch, max_score=time.time() - TRIM_AGE_S)
        missing = await _missing(redis, prefix, [eid for eid, _score in rows])
        if missing:
            pg = await repo.get_doc_versions(missing)  # raises on outage -> page retried
            ghosts = [i for i in missing if i not in pg]
            if ghosts:
                logger.warning("trimming %d ghost ids from %s (absent in Redis and PG): %s",
                               len(ghosts), index, ghosts[:5])
            trimmed += int(await redis.zrem(index, *missing) or 0)
        await cursor.advance(rows, batch)
        if len(rows) < batch:
            break
    return trimmed


async def _missing(redis: Any, prefix: str, ids: list[str]) -> list[str]:
    if not ids:
        return []
    pipe = redis.pipeline(transaction=False)
    for eid in ids:
        pipe.exists(f"{prefix}{eid}")
    return [eid for eid, alive in zip(ids, await pipe.execute()) if not alive]
