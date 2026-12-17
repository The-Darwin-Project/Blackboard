# BlackBoard/src/state/archive_sweep_scan.py
# @ai-rules:
# 1. [Pattern]: ZsetKeysetCursor = persisted (score, member) keyset over a ZSET. Continuation is
#    rank-based (ZRANK + ZRANGE) so ids sharing one score are never starved. If the cursor member
#    vanished or was re-scored, the rank of the first (score, member) > cursor is located by paging
#    the same-score run from ZCOUNT(-inf, (score). A short page means the scan wrapped -> head.
# 2. [Pattern]: relief_attempts drops ids that are provably unrelievable by RELIEF_SCRIPT (TTL -1 =
#    unarchived, or pending) with one TTL/ZSCORE pipeline, so they never cost an EVAL.
# 3. [Constraint]: No Brain/agents imports; Redis client injected (decode_responses=True); cursor
#    keys are tiny STRINGs with a TTL.
from __future__ import annotations

import json
import math
from typing import Any

CURSOR_PREFIX = "darwin:archive:sweep_cursor:"
CURSOR_TTL_S = 7 * 86400

Row = tuple[str, float]


class ZsetKeysetCursor:
    """Resumable (score, member) scan of `index`; position survives restarts via a STRING."""

    def __init__(self, redis: Any, index: str, name: str) -> None:
        self.redis, self.index, self.key = redis, index, f"{CURSOR_PREFIX}{name}"

    async def _load(self) -> tuple[float, str] | None:
        raw = await self.redis.get(self.key)
        try:
            score, member = json.loads(raw) if raw else (None, None)
            return None if member is None else (float(score), str(member))
        except (TypeError, ValueError):
            return None

    async def next_page(self, batch: int, max_score: float = math.inf) -> list[Row]:
        """Up to `batch` rows after the cursor with score <= max_score (does not advance)."""
        pos = await self._load()
        start = 0 if pos is None else await self._start_rank(pos, batch)
        if start is None:
            return []
        rows = await self.redis.zrange(self.index, start, start + batch - 1, withscores=True)
        return [(m, float(s)) for m, s in rows if float(s) <= max_score]

    async def _start_rank(self, pos: tuple[float, str], batch: int) -> int | None:
        """Rank of the first row strictly after `pos`, or None when the index is exhausted."""
        score, member = pos
        pipe = self.redis.pipeline(transaction=False)
        pipe.zrank(self.index, member).zscore(self.index, member)
        pipe.zcount(self.index, "-inf", f"({score}")
        rank, current, base = await pipe.execute()
        if rank is not None and current is not None and float(current) == score:
            return int(rank) + 1
        offset = int(base)
        while True:  # bounded by the length of the same-score run at `score`
            rows = await self.redis.zrange(self.index, offset, offset + batch - 1, withscores=True)
            for i, (m, s) in enumerate(rows):
                if (float(s), m) > (score, member):
                    return offset + i
            if len(rows) < batch:
                return None
            offset += batch

    async def advance(self, rows: list[Row], batch: int) -> None:
        """Persist the last row of a full page; a short page wraps the scan back to the head."""
        if len(rows) < batch:
            await self.redis.delete(self.key)
            return
        member, score = rows[-1]
        await self.redis.set(self.key, json.dumps([score, member]), ex=CURSOR_TTL_S)


async def relief_attempts(redis: Any, ids: list[str], prefix: str, pending: str) -> list[str]:
    """Ids worth a RELIEF_SCRIPT EVAL: not pending and not a TTL-less (unarchived) doc."""
    if not ids:
        return []
    pipe = redis.pipeline(transaction=False)
    for eid in ids:
        pipe.ttl(f"{prefix}{eid}").zscore(pending, eid)
    res = await pipe.execute()
    return [eid for k, eid in enumerate(ids) if res[2 * k] != -1 and res[2 * k + 1] is None]
