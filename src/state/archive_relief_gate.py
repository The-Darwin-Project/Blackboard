# BlackBoard/src/state/archive_relief_gate.py
# @ai-rules:
# 1. [Pattern]: Gates for archive memory relief -- memory_ratio (used/maxmemory, -1 when unbounded
#    or INFO fails) and IntervalGate, a clock-injected "at most once per interval" limiter used for
#    forced-relief throttling (M9) and the escalation log (NEW-5, counts suppressed hits).
# 2. [Constraint]: No Brain/agents imports; Redis client + clock injected (tests pass a fake clock).
from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger("darwin.archive.relief")


async def memory_ratio(redis: Any) -> float:
    """used_memory / maxmemory, or -1.0 when maxmemory is 0 (unbounded) or INFO is unavailable."""
    try:
        info = await redis.info("memory")
    except Exception as exc:  # noqa: BLE001
        logger.debug("INFO memory failed (%s)", type(exc).__name__)
        return -1.0
    maxmem = int(info.get("maxmemory") or 0)
    if maxmem <= 0:
        return -1.0
    return float(info.get("used_memory") or 0) / maxmem


class IntervalGate:
    """allow() is True at most once per `interval_s` of `clock`; denied calls are counted."""

    def __init__(self, interval_s: float, clock: Callable[[], float]) -> None:
        self.interval_s, self._clock = interval_s, clock
        self._last: float | None = None
        self.suppressed = 0

    def allow(self) -> bool:
        now = self._clock()
        if self._last is not None and now - self._last < self.interval_s:
            self.suppressed += 1
            return False
        self._last = now
        return True

    def mark(self, now: float | None = None) -> None:
        """Record a timestamp directly without evaluating allow()."""
        self._last = self._clock() if now is None else now
