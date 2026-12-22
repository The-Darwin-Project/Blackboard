# BlackBoard/src/state/archive_worker_status.py
# @ai-rules:
# 1. [Pattern]: Cross-pod worker health status published to Redis (EX 180) and read zero-I/O
#    by FlowCollector -> GET /health/archive + ArchiveAlertEvaluator.
# 2. [Security]: Validation/sanitization codec lives in archive_status_codec (strict allowlist).
# 3. [Constraint]: <= 100 lines; zero imports from src.agents, src.dependencies, or src.channels.
from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable

from src.state.archive_keys import WORKER_STATUS_KEY, WORKER_STATUS_TTL_S
from src.state.archive_status_codec import (
    VALID_BREAKER_STATES,
    build_worker_status_payload,
    parse_worker_status,
    sanitize_error_name,
)

__all__ = [
    "VALID_BREAKER_STATES",
    "WorkerStatusReporter",
    "parse_worker_status",
    "publish_worker_status",
    "sanitize_error_name",
]

logger = logging.getLogger("darwin.archive.worker_status")


async def publish_worker_status(
    redis: Any, *, consumer_ts: float, sweeper_ts: float, breaker_state: str = "unknown",
    last_error: str | None = None, schema_wedged: bool = False, schema_attempts: int = 0,
    updated_at: float | None = None, ttl_s: int = WORKER_STATUS_TTL_S,
) -> dict[str, Any]:
    """Sanitize and write worker status JSON to Redis with TTL."""
    payload = build_worker_status_payload(
        consumer_ts=consumer_ts, sweeper_ts=sweeper_ts, breaker_state=breaker_state,
        last_error=last_error, schema_wedged=schema_wedged, schema_attempts=schema_attempts,
        updated_at=updated_at,
    )
    await redis.set(WORKER_STATUS_KEY, json.dumps(payload), ex=ttl_s)
    return payload


class WorkerStatusReporter:
    """Tracks boot-initialized consumer/sweeper timestamps and throttles Redis EX 180 updates."""

    def __init__(
        self, redis: Any, *, pool: Any = None, schema_guard: Any = None,
        clock: Callable[[], float] = time.time, publish_interval_s: float = 30.0,
    ) -> None:
        self._redis, self._pool, self._schema = redis, pool, schema_guard
        self._clock, self._interval = clock, publish_interval_s
        self.consumer_ts = self.sweeper_ts = float(clock())
        self._last_publish: float | None = None

    async def report(self, loop_name: str, *, force: bool = False, advance_ts: bool = True) -> bool:
        now = float(self._clock())
        if loop_name == "consumer" and advance_ts:
            self.consumer_ts = now
        elif loop_name == "sweeper":
            self.sweeper_ts = now
        throttled = (
            not force
            and loop_name == "consumer"
            and self._last_publish is not None
            and (now - self._last_publish) < self._interval
        )
        if throttled:
            return True
        try:
            await publish_worker_status(
                self._redis, consumer_ts=self.consumer_ts, sweeper_ts=self.sweeper_ts,
                breaker_state=str(getattr(self._pool, "breaker_state", "unknown") or "unknown"),
                last_error=getattr(self._pool, "last_error", None),
                schema_wedged=bool(getattr(self._schema, "wedged", False)),
                schema_attempts=int(getattr(self._schema, "attempts", 0) or 0), updated_at=now,
            )
            self._last_publish = now
            return True
        except Exception as exc:  # noqa: BLE001 -- status publish is non-fatal
            logger.warning("worker status publish failed (%s): %s", type(exc).__name__, exc)
            return False
