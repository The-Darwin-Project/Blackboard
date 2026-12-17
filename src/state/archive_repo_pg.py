# BlackBoard/src/state/archive_repo_pg.py
# @ai-rules:
# 1. [Constraint]: Parameterized SQL only ($1..$N, archive_repo_sql) -- zero f-strings / interpolation.
# 2. [Pattern]: upsert_event is doc_version-guarded (stale -> False) and stores raw_sha1 (D-2) when given.
# 3. [Gotcha]: get_event maps connection/SQL failures to UNAVAILABLE (never ABSENT) so outages never poison
#    miss caches; an undecodable/invalid stored copy raises ArchiveCorruptError (D-4, non-transient).
#    batch/version/stamp/prune methods raise (ArchiveUnavailableError) so callers can fail closed.
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from src.models import EventDocument
from src.state.archive_models import (
    ABSENT_RESULT, UNAVAILABLE_RESULT, ArchiveCorruptError, ColdLookupResult, ColdLookupStatus,
    build_summary_json, dedup_turn_images, has_binary_payloads, restore_image_refs,
    strip_archived_binary_payloads)
from src.state.archive_repo_sql import (GET_EVENT_SQL, PRUNE_SELECT_SQL, PRUNE_UPDATE_SQL,
                                        RAW_SHA1S_SQL, UPSERT_EVENT_SQL)
from src.state.archive_sanitize import sanitize_archive_payload, sanitize_text
from src.state.archive_schema import ensure_schema as _ensure_schema
from src.state.archive_tenant_filter import ArchiveTenantFilter, tenant_sql_args
from src.state.archive_tenant_sql import LIST_CLOSED_SQL

logger = logging.getLogger("darwin.archive.repo")
_STAMP_COLS = ("workspace_scope", "team_id", "workspace_id", "created_by_email", "source", "service")
_DECODE_ERRORS = (ValueError, TypeError, AttributeError, KeyError)  # pydantic ValidationError <: ValueError

_col = lambda value: sanitize_text(value) if isinstance(value, str) else value  # noqa: E731 -- NUL-safe TEXT cols

class PgEventArchiveRepository:
    """EventArchiveRepository over an ArchiveDatabasePool (RO for Brain reads, RW for the archivist)."""
    def __init__(self, pool: Any) -> None:
        self._pool = pool
    async def ensure_schema(self) -> None:
        async with self._pool.acquire() as conn:
            await _ensure_schema(conn)
    async def upsert_event(self, event: EventDocument, *, raw_sha1: str | None = None) -> bool:
        doc = sanitize_archive_payload(dedup_turn_images(event))
        closed_score = float(doc.get("closed_at") or time.time())
        args = [doc.get("id"), doc.get("source") or "", doc.get("service") or "", doc.get("status") or "",
                *(doc.get(c) for c in _STAMP_COLS[:4]), doc.get("closed_at"), closed_score,
                int(doc.get("doc_version") or 0), doc.get("followup_from"), has_binary_payloads(doc),
                build_summary_json(doc), doc, raw_sha1]
        async with self._pool.acquire() as conn:
            return await conn.fetchval(UPSERT_EVENT_SQL, *map(_col, args)) is not None
    async def get_event(self, event_id: str) -> ColdLookupResult:
        try:
            async with self._pool.acquire() as conn:
                doc = await conn.fetchval(GET_EVENT_SQL, event_id)
        except json.JSONDecodeError as exc:  # jsonb codec decode failure: the stored row is bad
            raise ArchiveCorruptError(f"cold copy of {event_id} is undecodable") from exc
        except Exception as exc:  # noqa: BLE001 -- connection/SQL failure is UNAVAILABLE, never a miss
            logger.warning("cold get_event %s unavailable (%s)", event_id, type(exc).__name__)
            return UNAVAILABLE_RESULT
        if doc is None:
            return ABSENT_RESULT
        try:
            return ColdLookupResult(ColdLookupStatus.FOUND, EventDocument(**restore_image_refs(doc)))
        except _DECODE_ERRORS as exc:
            logger.warning("cold get_event %s: stored copy invalid (%s)", event_id, type(exc).__name__)
            raise ArchiveCorruptError(f"cold copy of {event_id} fails validation") from exc
    async def get_raw_sha1s(self, event_ids: list[str]) -> dict[str, str | None]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(RAW_SHA1S_SQL, list(event_ids))
        return {r["event_id"]: r["raw_sha1"] for r in rows}
    async def get_doc_version(self, event_id: str) -> int | None:
        async with self._pool.acquire() as conn:
            return await conn.fetchval("SELECT doc_version FROM closed_events WHERE event_id = $1", event_id)
    async def get_doc_versions(self, event_ids: list[str]) -> dict[str, int]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch("SELECT event_id, doc_version FROM closed_events "
                                    "WHERE event_id = ANY($1::text[])", list(event_ids))
        return {r["event_id"]: r["doc_version"] for r in rows}
    async def get_tenant_stamps(self, event_ids: list[str]) -> dict[str, dict]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch("SELECT event_id, workspace_scope, team_id, workspace_id, created_by_email, "
                                    "source, service FROM closed_events WHERE event_id = ANY($1::text[])",
                                    list(event_ids))
        return {r["event_id"]: {c: r[c] for c in _STAMP_COLS} for r in rows}
    async def list_closed_summaries(self, *, limit: int = 50, before_score: float | None = None,
                                    before_id: str | None = None, service: str | None = None,
                                    query: str | None = None,
                                    tenant: ArchiveTenantFilter | None = None) -> list[dict]:
        async with self._pool.acquire() as conn:  # tenant: M2 SQL prefilter ($6..$10)
            rows = await conn.fetch(LIST_CLOSED_SQL, before_score, before_id, _col(service), _col(query),
                                    int(limit), *tenant_sql_args(tenant))
        return [{**r["summary_json"], "closed_score": r["closed_score"]} for r in rows]
    async def prune_binary_payloads(self, *, older_than_s: float, limit: int = 100) -> int:
        pruned_at = datetime.now(timezone.utc).isoformat()
        async with self._pool.acquire() as conn, conn.transaction():
            rows = await conn.fetch(PRUNE_SELECT_SQL, time.time() - older_than_s, int(limit))
            for row in rows:
                doc = strip_archived_binary_payloads(row["document_json"], pruned_at=pruned_at)
                await conn.execute(PRUNE_UPDATE_SQL, row["event_id"], doc, pruned_at)
        return len(rows)
