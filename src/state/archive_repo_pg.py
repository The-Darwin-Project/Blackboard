# BlackBoard/src/state/archive_repo_pg.py
# @ai-rules:
# 1. [Constraint]: Parameterized SQL only ($1..$N, archive_repo_sql) -- zero f-strings.
# 2. [Pattern]: upsert_event is doc_version-guarded (stale -> False) and stores raw_sha1 (D-2).
# 3. [Gotcha]: get_event maps connection/SQL failures to UNAVAILABLE (never ABSENT); undecodable
#    stored copy raises ArchiveCorruptError (D-4). Batch methods raise ArchiveUnavailableError.
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from src.models import EventDocument
from src.state.archive_models import (
    ABSENT_RESULT, TENANT_STAMP_FIELDS, UNAVAILABLE_RESULT,
    ArchiveCorruptError, ColdLookupResult, strip_archived_binary_payloads,
)
from src.state.archive_repo_pg_helpers import (
    DOC_VERSION_SQL, DOC_VERSIONS_SQL, TENANT_STAMPS_SQL,
    build_upsert_args, decode_event_doc,
)
from src.state.archive_repo_sql import (GET_EVENT_SQL, PRUNE_SELECT_SQL, PRUNE_UPDATE_SQL,
                                        RAW_SHA1S_SQL, UPSERT_EVENT_SQL)
from src.state.archive_sanitize import sanitize_col
from src.state.archive_schema import ensure_schema as _ensure_schema
from src.state.archive_tenant_filter import ArchiveTenantFilter, tenant_sql_args
from src.state.archive_tenant_sql import LIST_CLOSED_SQL

logger = logging.getLogger("darwin.archive.repo")


class PgEventArchiveRepository:
    """EventArchiveRepository over an ArchiveDatabasePool (RO Brain reads, RW archivist)."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    async def ensure_schema(self) -> None:
        async with self._pool.acquire() as conn:
            await _ensure_schema(conn)

    async def upsert_event(self, event: EventDocument, *, raw_sha1: str | None = None,
                           raw_doc: dict | None = None) -> bool:
        args = build_upsert_args(event, raw_sha1=raw_sha1, raw_doc=raw_doc)
        async with self._pool.acquire() as conn:
            return await conn.fetchval(UPSERT_EVENT_SQL, *args) is not None

    async def get_event(self, event_id: str) -> ColdLookupResult:
        try:
            async with self._pool.acquire() as conn:
                doc = await conn.fetchval(GET_EVENT_SQL, event_id)
        except json.JSONDecodeError as exc:
            raise ArchiveCorruptError(f"cold copy of {event_id} is undecodable") from exc
        except Exception as exc:  # noqa: BLE001 -- connection/SQL failure is UNAVAILABLE
            logger.warning("cold get_event %s unavailable (%s)", event_id, type(exc).__name__)
            return UNAVAILABLE_RESULT
        return ABSENT_RESULT if doc is None else decode_event_doc(event_id, doc)

    async def get_raw_sha1s(self, event_ids: list[str]) -> dict[str, str | None]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(RAW_SHA1S_SQL, list(event_ids))
        return {r["event_id"]: r["raw_sha1"] for r in rows}

    async def get_doc_version(self, event_id: str) -> int | None:
        async with self._pool.acquire() as conn:
            return await conn.fetchval(DOC_VERSION_SQL, event_id)

    async def get_doc_versions(self, event_ids: list[str]) -> dict[str, int]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(DOC_VERSIONS_SQL, list(event_ids))
        return {r["event_id"]: r["doc_version"] for r in rows}

    async def get_tenant_stamps(self, event_ids: list[str]) -> dict[str, dict]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(TENANT_STAMPS_SQL, list(event_ids))
        return {r["event_id"]: {c: r[c] for c in TENANT_STAMP_FIELDS} for r in rows}

    async def list_closed_summaries(
        self, *, limit: int = 50, before_score: float | None = None, before_id: str | None = None,
        service: str | None = None, query: str | None = None,
        tenant: ArchiveTenantFilter | None = None,
    ) -> list[dict]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(LIST_CLOSED_SQL, before_score, before_id, sanitize_col(service),
                                    sanitize_col(query), int(limit), *tenant_sql_args(tenant))
        return [{**r["summary_json"], "closed_score": r["closed_score"]} for r in rows]

    async def prune_binary_payloads(self, *, older_than_s: float, limit: int = 100) -> int:
        pruned_at = datetime.now(timezone.utc).isoformat()
        async with self._pool.acquire() as conn, conn.transaction():
            rows = await conn.fetch(PRUNE_SELECT_SQL, time.time() - older_than_s, int(limit))
            for row in rows:
                doc = strip_archived_binary_payloads(row["document_json"], pruned_at=pruned_at)
                await conn.execute(PRUNE_UPDATE_SQL, row["event_id"], doc, pruned_at)
        return len(rows)
