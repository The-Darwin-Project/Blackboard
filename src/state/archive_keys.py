# BlackBoard/src/state/archive_keys.py
# @ai-rules:
# 1. [Pattern]: Single source of truth for all closed-event archive Redis keys, TTLs, and
#    FlowCollector gauge specs (`ARCHIVE_GAUGE_KEYS`). Imported by BlackboardState (with
#    class-level compat aliases), archive worker modules, FlowCollector, and routes.
# 2. [Constraint]: Pure constants module (<= 100 lines, stdlib-only); zero imports from
#    redis, asyncpg, fastapi, or src.agents.*.
"""Canonical Redis keyspace constants for the closed-event archive pipeline."""
from __future__ import annotations

ARCHIVE_QUEUE = "darwin:archive:queue"              # LIST of event ids awaiting archival
ARCHIVE_PENDING = "darwin:archive:pending"          # ZSET id -> enqueue time.time() (coalesce gate)
ARCHIVE_INFLIGHT = "darwin:archive:inflight"        # LIST claimed by the worker (BLMOVE target)
ARCHIVE_DEAD = "darwin:archive:dead"                # ZSET id -> dead-letter time
ARCHIVE_ATTEMPTS = "darwin:archive:attempts"        # HASH id -> attempt count
ARCHIVE_DEEP_RETRY = "darwin:archive:deep_retry"    # ZSET id -> next retry time
ARCHIVE_REBUILD_FLAG = "darwin:archive:rebuild"     # STRING flag: index rebuild requested
ARCHIVE_REBUILD_CURSOR = "darwin:archive:rebuild_cursor"  # STRING JSON [score, event_id] cursor

DEEP_ATTEMPTS = "darwin:archive:deep_attempts"      # HASH id -> failed deep-retry count
CURSOR_PREFIX = "darwin:archive:sweep_cursor:"      # STRING prefix for persisted ZSET keysets
CURSOR_TTL_S = 7 * 86400

WORKER_STATUS_KEY = "darwin:archive:worker_status"  # STRING JSON cross-pod worker health
WORKER_STATUS_TTL_S = 180

OBS_NAMES_SUFFIX = ":obs:_names"                    # SET of obs names per event (no SCAN)
OBS_NAMES_TTL_SECONDS = 30 * 86400

ARCHIVE_NEG_CACHE_MAX = 4096
ARCHIVE_NEG_CACHE_TTL_SECONDS = 30.0

ARCH_EVENTS_KEY = "darwin:events"
ARCH_EVENTS_RETENTION_SECONDS = 30 * 86400
ARCH_EVENTS_MAX = 10000

ARCHIVE_GAUGE_KEYS: tuple[tuple[str, str, str], ...] = (
    ("archive_queue", "llen", ARCHIVE_QUEUE),
    ("archive_inflight", "llen", ARCHIVE_INFLIGHT),
    ("archive_pending", "zcard", ARCHIVE_PENDING),
    ("archive_dead", "zcard", ARCHIVE_DEAD),
    ("archive_deep_retry", "zcard", ARCHIVE_DEEP_RETRY),
)
