# BlackBoard/src/state/archive_breaker.py
# @ai-rules:
# 1. [Constraint]: Pure state machine (no I/O, no asyncpg import) for ArchiveDatabasePool's breaker:
#    closed -> open (reset_s) -> half_open (exactly ONE probe in flight).
# 2. [Pattern]: HARD failures (connect refused, 3D000/42P01, 57P0x, 08xxx) trip immediately. SOFT
#    failures (acquire TimeoutError, 57014 statement timeout, 53300 too-many-connections) trip only after
#    `soft_threshold` CONSECUTIVE failures. Local pool exhaustion never counts (it is our own backlog).
# 3. [Gotcha]: Callers MUST release the probe slot on every exit path (incl. CancelledError) via
#    release_probe(); a leaked probing=True wedges the breaker in half_open forever.
# 4. [Pattern]: bulk list/search reads run inside bulk_read_scope(); their 57014 statement timeouts
#    (tenant-predicate scans) never count, so they cannot make point get_event UNAVAILABLE (NEW-2).
from __future__ import annotations

import contextvars
import logging
import time
from contextlib import contextmanager
from typing import Iterator

from src.state.archive_models import ArchiveUnavailableError

logger = logging.getLogger("darwin.archive.pool")
_SOFT_SQLSTATES = frozenset({"57014", "53300"})
_BULK_READ: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "archive_bulk_read", default=False
)


@contextmanager
def bulk_read_scope() -> Iterator[None]:
    """Mark archive reads in this task as bulk list/search (57014 excluded from the breaker)."""
    token = _BULK_READ.set(True)
    try:
        yield
    finally:
        _BULK_READ.reset(token)


def in_bulk_read() -> bool:
    return _BULK_READ.get()


def is_soft_failure(exc: BaseException) -> bool:
    """Timeout-shaped failures that may be load spikes rather than an outage."""
    if isinstance(exc, TimeoutError):
        return True
    return getattr(exc, "sqlstate", None) in _SOFT_SQLSTATES


class ArchiveBreaker:
    """Consecutive-failure circuit breaker with a single half-open probe."""

    def __init__(self, reset_s: float = 15.0, soft_threshold: int = 3) -> None:
        self._reset_s = reset_s
        self._soft_threshold = max(1, soft_threshold)
        self._soft_count = 0
        self.opened_at: float | None = None
        self.probing = False
        self.last_error: str | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        if time.monotonic() - self.opened_at < self._reset_s:
            return "open"
        return "half_open"

    def admit(self) -> bool:
        """Return True when this caller is the half-open probe; raise when not admitted."""
        state = self.state
        if state == "open" or (state == "half_open" and self.probing):
            raise ArchiveUnavailableError(f"archive breaker {state}")
        self.probing = state == "half_open"
        return self.probing

    def release_probe(self) -> None:
        self.probing = False

    def success(self) -> None:
        self.opened_at, self.probing, self.last_error, self._soft_count = None, False, None, 0

    def failure(self, exc: BaseException, *, exhausted: bool = False) -> None:
        """Record a failure. `exhausted` = local pool saturated (never trips the breaker)."""
        self.probing = False
        if exhausted or (in_bulk_read() and getattr(exc, "sqlstate", None) == "57014"):
            return
        if self.opened_at is None and is_soft_failure(exc):
            self._soft_count += 1
            if self._soft_count < self._soft_threshold:
                return
        self._trip(exc)

    def _trip(self, exc: BaseException) -> None:
        if self.opened_at is None:
            logger.warning("archive PG breaker OPEN (%s): %s", type(exc).__name__, exc)
        self.opened_at, self.last_error = time.monotonic(), type(exc).__name__
        self._soft_count = 0
