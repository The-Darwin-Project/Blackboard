# BlackBoard/src/state/archive_worker_status.py
# @ai-rules:
# 1. [Pattern]: Cross-pod worker health status published to Redis (`darwin:archive:worker_status`, EX 180)
#    and read zero-I/O by FlowCollector -> GET /health/archive + ArchiveAlertEvaluator.
# 2. [Security]: sanitize_error_name enforces strict class-name allowlist (strips DSNs/secrets -> "Error").
# 3. [Constraint]: <= 100 lines; zero imports from src.agents, src.dependencies, or src.channels.
from __future__ import annotations

import json, logging, math, re, time
from typing import Any, Callable

logger = logging.getLogger("darwin.archive.worker_status")
WORKER_STATUS_KEY, WORKER_STATUS_TTL_S = "darwin:archive:worker_status", 180
VALID_BREAKER_STATES = frozenset({"closed", "open", "half_open", "unknown"})
_ERROR_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


def sanitize_error_name(val: Any) -> str | None:
    """Allow short exception class names only; collapse DSNs, spaces, or oversized strings to 'Error'."""
    if val is None or val == "":
        return None
    s = val if isinstance(val, str) else str(val)
    return (s if _ERROR_NAME_RE.fullmatch(s) else "Error") if s else None


def _is_finite_num(val: Any) -> bool:
    try:
        return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)
    except OverflowError:
        return False

async def publish_worker_status(
    redis: Any, *, consumer_ts: float, sweeper_ts: float, breaker_state: str = "unknown",
    last_error: str | None = None, schema_wedged: bool = False, schema_attempts: int = 0,
    updated_at: float | None = None, ttl_s: int = WORKER_STATUS_TTL_S,
) -> dict[str, Any]:
    """Sanitize and write worker status JSON to Redis with TTL."""
    state = breaker_state if breaker_state in VALID_BREAKER_STATES else "unknown"
    err = sanitize_error_name(last_error) or ("SchemaError" if schema_wedged else None)
    payload = {
        "updated_at": float(time.time() if updated_at is None else updated_at),
        "consumer_ts": float(consumer_ts), "sweeper_ts": float(sweeper_ts),
        "breaker_state": state, "last_error": err,
        "schema_wedged": bool(schema_wedged), "schema_attempts": max(0, int(schema_attempts)),
    }
    await redis.set(WORKER_STATUS_KEY, json.dumps(payload), ex=ttl_s)
    return payload

def parse_worker_status(raw: Any) -> dict[str, Any] | None:
    """Parse and strictly allowlist worker_status JSON; reject invalid enums, NaN/Inf, or bad types."""
    if not isinstance(raw, (str, bytes, bytearray)) or not raw:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    state = data.get("breaker_state")
    nums = [data.get(k) for k in ("updated_at", "consumer_ts", "sweeper_ts")]
    wedged, attempts, raw_err = data.get("schema_wedged", False), data.get("schema_attempts", 0), data.get("last_error")
    if (not isinstance(state, str) or state not in VALID_BREAKER_STATES or not all(_is_finite_num(v) for v in nums)
            or not isinstance(wedged, bool) or isinstance(attempts, bool) or not isinstance(attempts, int)
            or attempts < 0 or (raw_err is not None and not isinstance(raw_err, str))):
        return None
    return {
        "updated_at": float(nums[0]), "consumer_ts": float(nums[1]), "sweeper_ts": float(nums[2]),
        "breaker_state": state, "last_error": sanitize_error_name(raw_err),
        "schema_wedged": wedged, "schema_attempts": attempts,
    }

class WorkerStatusReporter:
    """Tracks boot-initialized consumer/sweeper timestamps and throttles Redis EX 180 updates."""
    def __init__(self, redis: Any, *, pool: Any = None, schema_guard: Any = None,
                 clock: Callable[[], float] = time.time, publish_interval_s: float = 30.0) -> None:
        self._redis, self._pool, self._schema = redis, pool, schema_guard
        self._clock, self._interval = clock, publish_interval_s
        self.consumer_ts = self.sweeper_ts = float(clock())
        self._last_publish: float | None = None

    async def report(self, loop_name: str, *, force: bool = False, advance_ts: bool = True) -> bool:
        now = float(self._clock())
        if loop_name == "consumer" and advance_ts: self.consumer_ts = now
        elif loop_name == "sweeper": self.sweeper_ts = now
        if not force and loop_name == "consumer" and self._last_publish is not None and (now - self._last_publish) < self._interval:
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
