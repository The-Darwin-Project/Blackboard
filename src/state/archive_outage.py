# BlackBoard/src/state/archive_outage.py
# @ai-rules:
# 1. [Pattern]: Single source of truth for "cold tier unreachable" classification (UNAVAILABLE, never ABSENT).
#    Re-exported by archive_pool.is_archive_unavailable (sealed tests import it from there).
# 2. [Gotcha]: 42P01 (table missing) and 3D000 (DB missing) are outages; is_missing_schema() lets the
#    worker lazily re-run ensure_schema. 3D000 at acquire arrives as ArchiveUnavailableError.__cause__.
#    Classes 08/53/57 (incl. 57014, 57P01) + 25006 (RO failover), 40001/40P01 are transient (C4-N2).
# 3. [Constraint]: No I/O except cold_tier_ready (delegates to SchemaGuard.maybe_ensure); asyncpg imported
#    only for exception types.
from __future__ import annotations

from typing import Any

import asyncpg

from src.state.archive_models import ArchiveUnavailableError

_OUTAGE_SQLSTATES = frozenset({"42P01", "3D000", "25006", "40001", "40P01"})
_OUTAGE_CLASSES = ("08", "53", "57")  # C4-N2: connection, resources, operator intervention
_MISSING_SCHEMA_SQLSTATES = frozenset({"42P01", "3D000"})
_OUTAGE_TYPES = (ArchiveUnavailableError, TimeoutError, OSError, asyncpg.InterfaceError,
                 asyncpg.PostgresConnectionError, asyncpg.CannotConnectNowError)


def is_archive_unavailable(exc: BaseException) -> bool:
    """True when `exc` means the cold tier is unreachable (never a definite ABSENT)."""
    if isinstance(exc, _OUTAGE_TYPES):
        return True
    state = getattr(exc, "sqlstate", None)
    return isinstance(state, str) and (state in _OUTAGE_SQLSTATES or state.startswith(_OUTAGE_CLASSES))


def is_missing_schema(exc: BaseException | None) -> bool:
    """True when `exc` (or its cause/context chain, depth-bounded) is 42P01 or 3D000."""
    for _ in range(8):
        if exc is None:
            return False
        if getattr(exc, "sqlstate", None) in _MISSING_SCHEMA_SQLSTATES:
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def is_saturated(pool: Any) -> bool:
    """Local asyncpg pool exhaustion (all slots busy) -- our own backlog, not a PG outage."""
    try:
        return pool.get_size() >= pool.get_max_size() and pool.get_idle_size() == 0
    except Exception:  # noqa: BLE001 -- best-effort introspection
        return False


async def cold_tier_ready(pool: Any, schema: Any) -> bool:
    """Claim gate (H2/H3): False while the breaker is open or the schema is wedged."""
    if pool is not None and pool.breaker_state == "open":
        return False
    if schema is None or await schema.maybe_ensure():
        return True
    return not schema.wedged
