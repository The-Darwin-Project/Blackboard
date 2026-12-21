# BlackBoard/src/state/archive_schema.py
# @ai-rules:
# 1. [Constraint]: Static DDL only -- zero f-strings; idempotent IF NOT EXISTS.
# 2. [Pattern]: Verify-first via _SCHEMA_READY_SQL (OID + conjunctive AND); owner fallback locks.
# 3. [Pattern]: D8 tenant columns; summary_json split from document_json; COLLATE "C" ids.
"""PostgreSQL DDL for the darwin_events cold archive (VMER-2983, VMER-3022)."""
from __future__ import annotations

from typing import Any

import asyncpg

SCHEMA_LOCK_KEY = 2983_0001  # pg_advisory_xact_lock key (bigint) for archive DDL bootstrap

_SCHEMA_READY_SQL = (
    "SELECT (to_regclass('public.closed_events') IS NOT NULL"
    " AND to_regclass('public.closed_reports') IS NOT NULL"
    " AND EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = to_regclass('public.closed_events')"
    " AND attname = 'raw_sha1' AND NOT attisdropped)) AS tables_ok,"
    " (COALESCE(has_schema_privilege(current_user, 'public', 'USAGE'), FALSE)"
    " AND COALESCE(has_table_privilege("
    "current_user, to_regclass('public.closed_events'), 'SELECT'), FALSE)"
    " AND COALESCE(has_table_privilege("
    "current_user, to_regclass('public.closed_events'), 'INSERT'), FALSE)"
    " AND COALESCE(has_table_privilege("
    "current_user, to_regclass('public.closed_events'), 'UPDATE'), FALSE)"
    " AND COALESCE(has_table_privilege("
    "current_user, to_regclass('public.closed_reports'), 'SELECT'), FALSE)"
    " AND COALESCE(has_table_privilege("
    "current_user, to_regclass('public.closed_reports'), 'INSERT'), FALSE)) AS privs_ok"
)

CLOSED_EVENTS_DDL = """CREATE TABLE IF NOT EXISTS closed_events (
    event_id         TEXT COLLATE "C" PRIMARY KEY,
    source           TEXT NOT NULL,
    service          TEXT NOT NULL,
    status           TEXT NOT NULL,
    workspace_scope  TEXT,
    team_id          TEXT,
    workspace_id     TEXT,
    created_by_email TEXT,
    closed_at        DOUBLE PRECISION,
    closed_score     DOUBLE PRECISION NOT NULL,
    doc_version      BIGINT NOT NULL DEFAULT 0,
    followup_from    TEXT,
    has_binary       BOOLEAN NOT NULL DEFAULT FALSE,
    binary_pruned_at TIMESTAMPTZ,
    summary_json     JSONB NOT NULL,
    document_json    JSONB NOT NULL,
    archived_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
)"""

RAW_SHA1_DDL = "ALTER TABLE closed_events ADD COLUMN IF NOT EXISTS raw_sha1 TEXT"

CLOSED_REPORTS_DDL = """CREATE TABLE IF NOT EXISTS closed_reports (
    report_id        TEXT COLLATE "C" PRIMARY KEY,
    event_id         TEXT COLLATE "C" NOT NULL,
    service          TEXT,
    workspace_scope  TEXT,
    team_id          TEXT,
    workspace_id     TEXT,
    created_by_email TEXT,
    indexed_at       DOUBLE PRECISION NOT NULL,
    meta_json        JSONB NOT NULL,
    markdown         TEXT NOT NULL,
    archived_at      TIMESTAMPTZ NOT NULL DEFAULT now()
)"""

INDEX_DDL = (
    "CREATE INDEX IF NOT EXISTS closed_events_score_idx"
    ' ON closed_events (closed_score DESC, event_id COLLATE "C" DESC)',
    "CREATE INDEX IF NOT EXISTS closed_events_service_idx"
    " ON closed_events (service, closed_score DESC)",
    "CREATE INDEX IF NOT EXISTS closed_events_workspace_idx"
    " ON closed_events (workspace_id, closed_score DESC)",
    "CREATE INDEX IF NOT EXISTS closed_events_followup_idx ON closed_events (followup_from) "
    "WHERE followup_from IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS closed_events_binary_prune_idx ON closed_events (closed_at) "
    "WHERE has_binary AND binary_pruned_at IS NULL",
    "CREATE INDEX IF NOT EXISTS closed_reports_indexed_idx"
    ' ON closed_reports (indexed_at DESC, report_id COLLATE "C" DESC)',
    "CREATE INDEX IF NOT EXISTS closed_reports_event_idx ON closed_reports (event_id)",
    "CREATE INDEX IF NOT EXISTS closed_reports_service_idx"
    " ON closed_reports (service, indexed_at DESC)",
)


async def ensure_schema(conn: Any) -> None:
    """Verify tables+DML first; run advisory-locked DDL only when schema is absent."""
    row = await conn.fetchrow(_SCHEMA_READY_SQL)
    if row and row["tables_ok"]:
        if row["privs_ok"]:
            return
        raise asyncpg.InsufficientPrivilegeError("missing DML privileges on archive tables")
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock($1)", SCHEMA_LOCK_KEY)
        for ddl in (CLOSED_EVENTS_DDL, RAW_SHA1_DDL, CLOSED_REPORTS_DDL, *INDEX_DDL):
            await conn.execute(ddl)
