# BlackBoard/src/state/archive_backoff.py
# @ai-rules:
# 1. [Pattern]: Exponential backoff with FULL jitter (AWS style): delay = uniform(0, min(cap, base * 2**n)).
#    next() grows the exponent; reset() returns to the idle floor (0.0) after any successful archive.
# 2. [Constraint]: Pure, no sleeping -- the worker loop waits on stop.wait(timeout=delay) so SIGTERM
#    stays responsive. Injectable rng for deterministic tests.
from __future__ import annotations

import random
from typing import Callable


class Backoff:
    """Stateful exponential backoff; `current` is the last delay handed out (0.0 when reset)."""

    def __init__(self, *, base_s: float = 0.5, cap_s: float = 30.0,
                 rng: Callable[[float, float], float] | None = None) -> None:
        self.base_s, self.cap_s = base_s, cap_s
        self._rng = rng or random.uniform
        self.failures = 0
        self.current = 0.0

    def ceiling(self) -> float:
        """Upper bound of the next delay window (exponent capped to avoid float overflow)."""
        return min(self.cap_s, self.base_s * (2 ** min(self.failures, 32)))

    def next(self) -> float:
        top = self.ceiling()
        self.failures += 1
        self.current = max(self.base_s / 2, min(top, self._rng(0.0, top)))
        return self.current

    def reset(self) -> None:
        self.failures, self.current = 0, 0.0
