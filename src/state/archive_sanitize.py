# BlackBoard/src/state/archive_sanitize.py
# @ai-rules:
# 1. [Constraint]: Pure domain module -- stdlib only (no asyncpg/redis/fastapi/src.agents); <= 100L.
# 2. [Pattern]: Recursive, NON-mutating scrub of NUL bytes + lone UTF-16 surrogates in dict keys,
#    values and list items so PostgreSQL JSONB/TEXT accepts the payload.
# 3. [Gotcha]: Callers hash the RAW Redis GET string (sha1 CAS) BEFORE sanitizing.
# 4. [Gotcha]: Non-finite floats (NaN/Infinity) are invalid in JSONB; replaced with None.
"""PostgreSQL-safe sanitization for archived Redis JSON payloads (VMER-2983)."""
from __future__ import annotations

import math
import re
from typing import Any

# NUL + any surrogate code point. In a Python str every surrogate code point is "lone" (valid
# astral characters are single code points), so removing the whole range only drops bad data.
_UNSAFE_RE = re.compile("[\x00\ud800-\udfff]")


def sanitize_text(value: str) -> str:
    """Return `value` with NUL bytes and lone surrogates removed (e.g. markdown TEXT cols)."""
    return _UNSAFE_RE.sub("", value) if _UNSAFE_RE.search(value) else value


def sanitize_col(value: Any) -> Any:
    """Sanitize TEXT column arguments while passing non-string SQL parameters through unchanged."""
    return sanitize_text(value) if isinstance(value, str) else value


def sanitize_archive_payload(value: Any) -> Any:
    """Return a sanitized deep copy of a JSON-like value; the input is never mutated.

    Dict keys and str values are scrubbed; lists/tuples become lists; scalars pass through.
    """
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, dict):
        return {
            (sanitize_text(k) if isinstance(k, str) else k): sanitize_archive_payload(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [sanitize_archive_payload(v) for v in value]
    return value
