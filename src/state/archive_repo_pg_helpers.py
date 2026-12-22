# src/state/archive_repo_pg_helpers.py
# @ai-rules:
# 1. [Constraint]: Parameterized SQL constants + pure row-arg/decode helpers; <= 55 lines.
# 2. [Pattern]: SQL columns & summary derive from validated EventDocument; document_json keeps
#    sanitized/deduped raw_doc when supplied (VMER-3021 D-8).
"""SQL constants and row helpers for PgEventArchiveRepository (VMER-3021)."""
from __future__ import annotations

import logging
import time
from typing import Any

from src.models import EventDocument
from src.state.archive_models import (
    REPORT_STAMP_FIELDS, ArchiveCorruptError, ColdLookupResult, ColdLookupStatus,
    build_summary_json, dedup_turn_images, has_binary_payloads, restore_image_refs,
)
from src.state.archive_sanitize import sanitize_archive_payload, sanitize_col

logger = logging.getLogger("darwin.archive.repo")
_DECODE_ERRORS = (ValueError, TypeError, AttributeError, KeyError)
DOC_VERSION_SQL = "SELECT doc_version FROM closed_events WHERE event_id = $1"
DOC_VERSIONS_SQL = (
    "SELECT event_id, doc_version FROM closed_events WHERE event_id = ANY($1::text[])"
)
TENANT_STAMPS_SQL = (
    "SELECT event_id, workspace_scope, team_id, workspace_id, created_by_email, "
    "source, service FROM closed_events WHERE event_id = ANY($1::text[])"
)


def build_upsert_args(
    event: EventDocument, *, raw_sha1: str | None = None, raw_doc: dict | None = None,
) -> list[Any]:
    """Build sanitized positional args for UPSERT_EVENT_SQL from validated EventDocument."""
    meta = sanitize_archive_payload(dedup_turn_images(event))
    doc = meta if raw_doc is None else sanitize_archive_payload(dedup_turn_images(raw_doc))
    args = [
        meta.get("id"), meta.get("source") or "", meta.get("service") or "",
        meta.get("status") or "", *(meta.get(c) for c in REPORT_STAMP_FIELDS),
        meta.get("closed_at"), float(meta.get("closed_at") or time.time()),
        int(meta.get("doc_version") or 0), meta.get("followup_from"),
        has_binary_payloads(meta), build_summary_json(meta), doc, raw_sha1,
    ]
    return [sanitize_col(v) for v in args]


def decode_event_doc(event_id: str, doc: dict) -> ColdLookupResult:
    """Validate stored JSONB into EventDocument; raise ArchiveCorruptError on invalid data."""
    try:
        return ColdLookupResult(ColdLookupStatus.FOUND, EventDocument(**restore_image_refs(doc)))
    except _DECODE_ERRORS as exc:
        logger.warning("cold get_event %s: stored copy invalid (%s)", event_id, type(exc).__name__)
        raise ArchiveCorruptError(f"cold copy of {event_id} fails validation") from exc
