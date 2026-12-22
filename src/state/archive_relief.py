# BlackBoard/src/state/archive_relief.py
# @ai-rules:
# 1. [Pattern]: Memory relief frees ONLY archived warm copies (TTL > 0, not pending) via the atomic
#    allow-oom RELIEF_SCRIPT until used_memory drops below LOW_WATER (70%). C4-N1: the scan resumes
#    from a persisted ZsetKeysetCursor ("relief") over darwin:event:closed and wraps at the end, so
#    an unrelievable head can never starve relief; TTL -1 / pending ids are skipped without EVAL.
# 2. [Constraint]: maxmemory == 0 (unbounded, Step 4a) -> ratio() returns -1 and relief is a no-op
#    unless forced by a typed OutOfMemoryError. Nothing relievable -> escalation log (non-closed
#    pressure), rate-limited to one per ESCALATION_LOG_INTERVAL_S (NEW-5; suppressed count logged).
# 3. [Constraint]: <= 100 lines; never import src.agents.*; never deletes unarchived (TTL -1) docs.
# 4. [Pattern]: M9 -- forced (OOM) relief is rate-limited: at most FORCED_MAX_BATCHES per call, at
#    most one call per FORCED_MIN_INTERVAL_S, and it stops at the first batch whose attempted ids
#    relieve nothing (batches of skipped-only ids do not count). Per-id EVAL is kept (EVALSHA via
#    SCRIPT LOAD is not portable to fakeredis + allow-oom shebang).
"""Warm-tier memory relief for the archive worker (VMER-2983)."""
from __future__ import annotations

import logging
import time
from typing import Any, Callable

from src.state.archive_keys import ARCHIVE_PENDING
from src.state.archive_lua import RELIEF_SCRIPT
from src.state.archive_relief_gate import IntervalGate, memory_ratio
from src.state.archive_sweep_scan import ZsetKeysetCursor, relief_attempts
from src.state.blackboard import BlackboardState as BB

logger = logging.getLogger("darwin.archive.relief")
HIGH_WATER = 0.80
LOW_WATER = 0.70
BATCH = 200
MAX_BATCHES = 50
FORCED_MAX_BATCHES = 5
FORCED_MIN_INTERVAL_S = 1.0
ESCALATION_LOG_INTERVAL_S = 60.0


class MemoryRelief:
    """Cursor-resumed relief of archived warm event+report copies at >= 80% maxmemory or OOM."""

    def __init__(self, redis: Any, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.redis, self._clock = redis, clock
        self._forced_gate = IntervalGate(FORCED_MIN_INTERVAL_S, clock)
        self._escalation_gate = IntervalGate(ESCALATION_LOG_INTERVAL_S, clock)
        self._cursor = ZsetKeysetCursor(redis, BB.EVENT_CLOSED, "relief")

    async def relieve_if_needed(self, *, forced: bool = False) -> int:
        """Return the number of relieved events (0 when below the high-water mark or throttled)."""
        if forced and not self._forced_gate.allow():
            return 0
        ratio = await memory_ratio(self.redis)
        if not forced and ratio < HIGH_WATER:
            return 0
        relieved = scanned = 0
        for _ in range(FORCED_MAX_BATCHES if forced else MAX_BATCHES):
            rows = await self._cursor.next_page(BATCH)
            await self._cursor.advance(rows, BATCH)
            ids = await relief_attempts(self.redis, [eid for eid, _s in rows], BB.EVENT_PREFIX,
                                        ARCHIVE_PENDING)
            batch_relieved = sum([int(await self._relieve_one(event_id) == 1) for event_id in ids])
            scanned, relieved = scanned + len(rows), relieved + batch_relieved
            if len(rows) < BATCH or (forced and ids and batch_relieved == 0):
                break  # end of index (cursor wrapped) or a forced batch that relieved nothing
            ratio = await memory_ratio(self.redis)
            if 0 <= ratio < LOW_WATER or (ratio < 0 and not forced):
                break
        if relieved:
            logger.warning("relieved %d archived warm events (ratio now %.2f)", relieved, ratio)
        elif self._escalation_gate.allow():
            logger.error("memory pressure (ratio=%.2f, forced=%s) with no relievable closed "
                         "events (scanned=%d, suppressed=%d) -- escalate: pressure is from "
                         "non-closed keys",
                         ratio, forced, scanned, self._escalation_gate.suppressed)
            self._escalation_gate.suppressed = 0
        return relieved

    async def _relieve_one(self, event_id: str) -> int:
        keys = [f"{BB.EVENT_PREFIX}{event_id}", f"{BB.REPORT_PREFIX}{event_id}", ARCHIVE_PENDING]
        try:
            return int(await self.redis.eval(RELIEF_SCRIPT, 3, *keys, event_id) or 0)
        except Exception as exc:  # noqa: BLE001 -- best effort, continue with the next id
            logger.debug("relief %s failed (%s)", event_id, type(exc).__name__)
            return 0
