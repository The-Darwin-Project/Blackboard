# BlackBoard/src/state/archive_schema_guard.py
# @ai-rules:
# 1. [Pattern]: H2 -- boot ensure_schema is NOT one-shot. Until a run succeeds (`ready`),
#    maybe_ensure() retries lazily, rate-limited to one attempt per `min_interval_s` (default
#    30s > the 15s breaker reset, so the attempt runs as the half-open probe). ensure_schema
#    itself holds the PG advisory lock.
# 2. [Pattern]: observe(exc) flags `wedged` on 42P01/3D000/42501/28000/28P01 anywhere in the
#    cause chain; only a successful ensure clears it. The worker touches the liveness file only
#    while NOT wedged, so a pod stuck on missing schema/auth fails liveness instead of looping.
# 3. [Constraint]: No Redis; never import src.agents.*. Ensurers are zero-arg async callables.
from __future__ import annotations

import logging
import time
from typing import Awaitable, Callable, Iterable

from src.state.archive_outage import missing_schema_sqlstate

logger = logging.getLogger("darwin.archive.schema")
Ensurer = Callable[[], Awaitable[None]]
_AUTH_PRIV_SQLSTATES = frozenset({"42501", "28000", "28P01"})


class SchemaGuard:
    """Tracks archive schema readiness and re-runs ensure_schema on missing-schema errors."""

    def __init__(self, ensurers: Iterable[Ensurer], *, min_interval_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._ensurers = list(ensurers)
        self._min_interval_s, self._clock = min_interval_s, clock
        self._last_attempt: float | None = None
        self.ready = False
        self.wedged = False
        self.attempts = 0

    def observe(self, exc: BaseException) -> bool:
        """Record a failure; True (and wedged) on missing-schema or auth/privilege SQLSTATE."""
        state = missing_schema_sqlstate(exc)
        if state is None:
            return False
        if not self.wedged:
            msg = (
                "archive auth/privilege failure (sqlstate=%s, %s); will re-run ensure_schema"
                if state in _AUTH_PRIV_SQLSTATES
                else "archive schema missing (sqlstate=%s, %s); will re-run ensure_schema"
            )
            logger.error(msg, state, type(exc).__name__)
        self.ready, self.wedged = False, True
        return True

    async def maybe_ensure(self, *, force: bool = False) -> bool:
        """Return True when the schema is ready; otherwise attempt ensure_schema (rate-limited)."""
        if self.ready:
            return True
        now = self._clock()
        last = self._last_attempt
        if not force and last is not None and now - last < self._min_interval_s:
            return False
        self._last_attempt, self.attempts = now, self.attempts + 1
        try:
            for ensure in self._ensurers:
                await ensure()
        except Exception as exc:  # noqa: BLE001 -- retried next window; wedge drives liveness
            self.observe(exc)
            logger.warning("ensure_schema attempt %d failed (%s)",
                           self.attempts, type(exc).__name__)
            return False
        if self.wedged:
            logger.warning("archive schema re-ensured after %d attempt(s)", self.attempts)
        self.ready, self.wedged = True, False
        return True
