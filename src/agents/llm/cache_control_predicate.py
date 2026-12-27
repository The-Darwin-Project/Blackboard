# src/agents/llm/cache_control_predicate.py
# @ai-rules:
# 1. [Constraint]: Stdlib-only; zero google.*, Redis, or token_meter imports.
# 2. [Security]: Strict allowlists for policy/mode/TTLs; never inject raw env strings.
# 3. [Pattern]: Structured HTTP 400/INVALID_ARGUMENT + anchored protobuf prefix on message field only.
"""Env allowlists and structured error predicate for Vertex AI cacheControl opt-out."""
from __future__ import annotations

from collections.abc import Mapping
import os, re
from typing import Any
from .token_attribution import normalize_location, normalize_model_id

_POLICIES = frozenset({"disabled", "auto", "enforce"})
_MODES = frozenset({"OFF", "off"})
_TTL_MIN_DEF, _TTL_MAX_DEF, _TTL_FLOOR, _TTL_CEIL = 3600, 21600, 60, 86400
_INT_RE = re.compile(r"^[+-]?\d+$")
_UNKNOWN_CACHE_CONTROL_PREFIX = 'Invalid JSON payload received. Unknown name "cacheControl"'
__all__ = [
    "resolve_policy", "resolve_mode", "resolve_ttl_bounds",
    "is_unsupported_cache_control_error", "build_extra_body",
    "normalize_location", "normalize_model_id",
]

def resolve_policy(env: Mapping[str, str] | None = None) -> str:
    """Return allowlisted policy: 'disabled' | 'auto' | 'enforce' (default 'auto')."""
    raw = str((os.environ if env is None else env).get("LLM_CACHE_CONTROL_POLICY", "") or "").strip().lower()
    return raw if raw in _POLICIES else "auto"

def resolve_mode(env: Mapping[str, str] | None = None) -> str:
    """Return allowlisted wire mode: 'OFF' | 'off' (default 'OFF')."""
    raw = str((os.environ if env is None else env).get("LLM_CACHE_CONTROL_MODE", "") or "").strip()
    return raw if raw in _MODES else "OFF"

def _parse_ttl(raw: object, default: int) -> int:
    if isinstance(raw, bool) or raw is None:
        return default
    if isinstance(raw, int):
        return max(_TTL_FLOOR, min(_TTL_CEIL, raw))
    if isinstance(raw, str) and _INT_RE.match(s := raw.strip()):
        return max(_TTL_FLOOR, min(_TTL_CEIL, int(s)))
    return default

def resolve_ttl_bounds(env: Mapping[str, str] | None = None) -> tuple[int, int]:
    """Return clamped finite (min_sec, max_sec) in [60, 86400] with min <= max."""
    src = os.environ if env is None else env
    lo = _parse_ttl(src.get("LLM_CACHE_CONTROL_LATCH_TTL_MIN_SEC"), _TTL_MIN_DEF)
    hi = _parse_ttl(src.get("LLM_CACHE_CONTROL_LATCH_TTL_MAX_SEC"), _TTL_MAX_DEF)
    return (lo, max(lo, hi))

def is_unsupported_cache_control_error(exc: BaseException) -> bool:
    """True iff structured 400/INVALID_ARGUMENT message starts with protobuf Unknown name prefix."""
    details = getattr(exc, "details", None)
    inner = details.get("error") if isinstance(details, Mapping) else None
    err: Mapping[str, Any] = inner if isinstance(inner, Mapping) else (details if isinstance(details, Mapping) else {})
    code = next((v for v in (getattr(exc, "code", None), getattr(exc, "status_code", None), err.get("code")) if type(v) is int), None)
    status = next((v for v in (getattr(exc, "status", None), err.get("status")) if isinstance(v, str) and v), None)
    msg = next((v for v in (getattr(exc, "message", None), err.get("message")) if isinstance(v, str) and v), None)
    return bool(msg and msg.startswith(_UNKNOWN_CACHE_CONTROL_PREFIX) and (code == 400 or (status and status.upper() == "INVALID_ARGUMENT")))

def build_extra_body(mode: str | None = None) -> dict[str, dict[str, str]]:
    """Return sanitized Vertex AI extra_body payload with allowlisted cacheControl.mode."""
    validated = resolve_mode() if mode is None else (mode if mode in _MODES else "OFF")
    return {"cacheControl": {"mode": validated}}
