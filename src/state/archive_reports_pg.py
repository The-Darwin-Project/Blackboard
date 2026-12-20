# BlackBoard/src/state/archive_reports_pg.py
# @ai-rules:
# 1. [Constraint]: Parameterized SQL only ($1..$N) -- zero f-strings / interpolation inside queries.
# 2. [Pattern]: Reports are immutable once archived: INSERT ... ON CONFLICT (report_id) DO NOTHING (idempotent).
# 3. [Gotcha]: report_id = report["id"] or report["event_id"] (Redis darwin:report:{event_id} has no own id);
#    reads match report_id OR event_id. markdown TEXT is NUL-scrubbed (PG TEXT rejects \x00).
# 4. [Pattern]: list_report_meta(tenant=) reuses archive_tenant_sql's shared predicate ($5..$9).
"""asyncpg adapter for ReportArchiveRepository over darwin_events.closed_reports (VMER-2983)."""
from __future__ import annotations

import time
from typing import Any

from src.state.archive_models import REPORT_STAMP_FIELDS
from src.state.archive_sanitize import sanitize_archive_payload, sanitize_text
from src.state.archive_schema import ensure_schema as _ensure_schema
from src.state.archive_tenant_filter import ArchiveTenantFilter, tenant_sql_args
from src.state.archive_tenant_sql import LIST_REPORTS_SQL

_INSERT = """INSERT INTO closed_reports (report_id, event_id, service, workspace_scope, team_id,
  workspace_id, created_by_email, indexed_at, meta_json, markdown)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
ON CONFLICT (report_id) DO NOTHING RETURNING report_id"""
_GET = """SELECT meta_json, markdown FROM closed_reports WHERE report_id = $1 OR event_id = $1
ORDER BY (report_id = $1) DESC LIMIT 1"""
_HAS = "SELECT EXISTS (SELECT 1 FROM closed_reports WHERE report_id = $1 OR event_id = $1)"


def report_key(report: dict) -> str:
    """Stable PK for an archived report (explicit id, else the owning event id)."""
    return str(report.get("id") or report["event_id"])


def _indexed_at(report: dict) -> float:
    for key in ("indexed_at", "closed_at"):
        try:
            return float(report[key])
        except (KeyError, TypeError, ValueError):
            continue
    return time.time()


class PgReportArchiveRepository:
    """ReportArchiveRepository over an ArchiveDatabasePool."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def ensure_schema(self) -> None:
        async with self._pool.acquire() as conn:
            await _ensure_schema(conn)

    async def insert_report_if_absent(self, report: dict) -> bool:
        clean = sanitize_archive_payload(report)
        meta = {k: v for k, v in clean.items() if k != "markdown"}
        args = (
            sanitize_text(report_key(report)), clean["event_id"], clean.get("service"),
            *(clean.get(c) for c in REPORT_STAMP_FIELDS), _indexed_at(clean), meta,
            clean.get("markdown") or "",
        )
        async with self._pool.acquire() as conn:
            return await conn.fetchval(_INSERT, *args) is not None

    async def get_report(self, report_id: str) -> dict | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, report_id)
        return None if row is None else {**row["meta_json"], "markdown": row["markdown"]}

    async def has_report(self, report_id: str) -> bool:
        async with self._pool.acquire() as conn:
            return bool(await conn.fetchval(_HAS, report_id))

    async def list_report_meta(self, *, limit: int = 50, before_score: float | None = None,
                               before_id: str | None = None, service: str | None = None,
                               tenant: ArchiveTenantFilter | None = None) -> list[dict]:
        """Keyset page; `tenant` pushes the visibility superset into SQL (M2, no short pages)."""
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(LIST_REPORTS_SQL, before_score, before_id, service, int(limit),
                                    *tenant_sql_args(tenant))
        return [{**r["meta_json"], "indexed_score": r["indexed_at"]} for r in rows]
