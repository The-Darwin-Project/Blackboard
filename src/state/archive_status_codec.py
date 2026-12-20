# src/state/archive_status_codec.py
# @ai-rules:
# 1. [Security]: sanitize_error_name enforces strict class-name allowlist (strips DSNs -> "Error").
# 2. [Constraint]: Pure stdlib codec; <= 60 lines; zero Redis/asyncpg/agents imports.
"""Validation and payload codec for worker_status Redis JSON (VMER-3021)."""
from __future__ import annotations

import json
import math
import re
import time
from typing import Any

VALID_BREAKER_STATES = frozenset({"closed", "open", "half_open", "unknown"})
_ERROR_NAME_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

def sanitize_error_name(val: Any) -> str | None:
    if val is None or val == "":
        return None
    s = val if isinstance(val, str) else str(val)
    return (s if _ERROR_NAME_RE.fullmatch(s) else "Error") if s else None

def _is_finite_num(val: Any) -> bool:
    try:
        return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)
    except OverflowError:
        return False

def build_worker_status_payload(
    *, consumer_ts: float, sweeper_ts: float, breaker_state: str = "unknown",
    last_error: str | None = None, schema_wedged: bool = False, schema_attempts: int = 0,
    updated_at: float | None = None,
) -> dict[str, Any]:
    state = breaker_state if breaker_state in VALID_BREAKER_STATES else "unknown"
    err = sanitize_error_name(last_error) or ("SchemaError" if schema_wedged else None)
    return {"updated_at": float(time.time() if updated_at is None else updated_at),
            "consumer_ts": float(consumer_ts), "sweeper_ts": float(sweeper_ts),
            "breaker_state": state, "last_error": err,
            "schema_wedged": bool(schema_wedged), "schema_attempts": max(0, int(schema_attempts))}

def parse_worker_status(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, (str, bytes, bytearray)) or not raw or len(raw) > 1024:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    state, raw_err = data.get("breaker_state"), data.get("last_error")
    nums = [data.get(k) for k in ("updated_at", "consumer_ts", "sweeper_ts")]
    wedged, attempts = data.get("schema_wedged", False), data.get("schema_attempts", 0)
    bad = (not isinstance(state, str) or state not in VALID_BREAKER_STATES
           or not all(_is_finite_num(v) for v in nums) or not isinstance(wedged, bool)
           or isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0
           or (raw_err is not None and not isinstance(raw_err, str)))
    return None if bad else {"updated_at": float(nums[0]), "consumer_ts": float(nums[1]),
                             "sweeper_ts": float(nums[2]), "breaker_state": state,
                             "last_error": sanitize_error_name(raw_err),
                             "schema_wedged": wedged, "schema_attempts": attempts}
