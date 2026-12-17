# BlackBoard/src/state/archive_claim.py
# @ai-rules:
# 1. [Pattern]: Redis claim primitives for the archive consumer. claim_batch: one BLMOVE (blocks block_s when
#    idle) then up to batch-1 non-blocking LMOVEs queue(RIGHT) -> inflight(LEFT).
# 2. [Pattern]: oom_tail: LMOVE/BLMOVE are denyoom, so under OOM the tail is processed IN PLACE
#    (LINDEX inflight -1, then queue -1); the CAS/quarantine scripts LREM from that source list.
# 3. [Constraint]: Raises Redis errors to the caller (consumer sets _recover); never import src.agents.*.
from __future__ import annotations

from typing import Any

from src.state.blackboard import BlackboardState as BB


async def claim_batch(redis: Any, batch: int, block_s: int) -> list[tuple[str, str]]:
    first = await redis.blmove(BB.ARCHIVE_QUEUE, BB.ARCHIVE_INFLIGHT, block_s, "RIGHT", "LEFT")
    ids = [first] if first else []
    while ids and len(ids) < batch:
        if not (nxt := await redis.lmove(BB.ARCHIVE_QUEUE, BB.ARCHIVE_INFLIGHT, "RIGHT", "LEFT")):
            break
        ids.append(nxt)
    return [(i, BB.ARCHIVE_INFLIGHT) for i in ids]


async def oom_tail(redis: Any) -> list[tuple[str, str]]:
    for source in (BB.ARCHIVE_INFLIGHT, BB.ARCHIVE_QUEUE):
        if (eid := await redis.lindex(source, -1)):
            return [(eid, source)]
    return []
