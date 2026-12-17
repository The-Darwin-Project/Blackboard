# BlackBoard/src/state/archive_repo_memory.py
# @ai-rules:
# 1. [Pattern]: In-memory contract twin of archive_repo_pg -- same 3-state reads, doc_version guard
#    (stored < new, else False), sanitize/att:{i} round-trip, keyset, tenant prefilter parity.
#    raw_sha1 (D-2) is kept beside the doc (never inside it) and survives the binary prune.
# 2. [Constraint]: Pure (no asyncpg/redis); `available = False` = PG outage (get_event
#    UNAVAILABLE, everything else raises ArchiveUnavailableError).
# 3. [Pattern]: Report twin lives in archive_reports_memory; re-exported here for callers/tests.
from __future__ import annotations

import copy
import json
import time
from datetime import datetime, timezone
from typing import Any

from src.state.archive_memory_base import OutageSwitch, keyset_rows
from src.state.archive_models import (
    ABSENT_RESULT, UNAVAILABLE_RESULT, ColdLookupResult, ColdLookupStatus, build_summary_json,
    dedup_turn_images, has_binary_payloads, restore_image_refs, strip_archived_binary_payloads)
from src.state.archive_reports_memory import InMemoryReportArchiveRepository
from src.state.archive_sanitize import sanitize_archive_payload
from src.state.archive_tenant_filter import matches_tenant_filter

__all__ = ["InMemoryEventArchiveRepository", "InMemoryReportArchiveRepository"]
_STAMP_COLS = ("workspace_scope", "team_id", "workspace_id", "created_by_email", "source",
               "service")


class InMemoryEventArchiveRepository(OutageSwitch):
    def __init__(self) -> None:
        self._docs: dict[str, dict] = {}
        self._raw_sha1: dict[str, str | None] = {}
    async def upsert_event(self, event: Any, *, raw_sha1: str | None = None) -> bool:
        self._check()
        doc = sanitize_archive_payload(dedup_turn_images(event))
        old = self._docs.get(doc["id"])
        if old is not None and int(old.get("doc_version") or 0) >= int(doc.get("doc_version") or 0):
            return False
        self._docs[doc["id"]] = doc
        self._raw_sha1[doc["id"]] = raw_sha1
        return True
    async def get_event(self, event_id: str) -> ColdLookupResult:
        if not self.available:
            return UNAVAILABLE_RESULT
        from src.models import EventDocument
        doc = self._docs.get(event_id)
        return ABSENT_RESULT if doc is None else ColdLookupResult(
            ColdLookupStatus.FOUND, EventDocument(**restore_image_refs(copy.deepcopy(doc))))
    async def get_doc_version(self, event_id: str) -> int | None:
        self._check()
        return int(self._docs[event_id].get("doc_version") or 0) if event_id in self._docs else None
    async def get_doc_versions(self, event_ids: list[str]) -> dict[str, int]:
        self._check()
        return {e: int(self._docs[e].get("doc_version") or 0) for e in event_ids if e in self._docs}
    async def get_raw_sha1s(self, event_ids: list[str]) -> dict[str, str | None]:
        self._check()
        return {e: self._raw_sha1.get(e) for e in event_ids if e in self._docs}
    async def get_tenant_stamps(self, event_ids: list[str]) -> dict[str, dict]:
        self._check()
        return {e: {c: self._docs[e].get(c) for c in _STAMP_COLS}
                for e in event_ids if e in self._docs}
    async def list_closed_summaries(self, *, limit: int = 50, before_score: float | None = None,
                                    before_id: str | None = None, service: str | None = None,
                                    query: str | None = None, tenant: Any = None) -> list[dict]:
        self._check()
        rows = [(float(d.get("closed_at") or 0.0), i, build_summary_json(d))
                for i, d in self._docs.items()
                if (service is None or d.get("service") == service)
                and matches_tenant_filter(tenant, d)]
        if query:
            needle = query.lower()
            rows = [r for r in rows if needle in json.dumps(r[2], ensure_ascii=False).lower()]
        page = keyset_rows(rows, limit, before_score, before_id)
        return [{**s, "closed_score": score} for score, _, s in page]
    async def prune_binary_payloads(self, *, older_than_s: float, limit: int = 100) -> int:
        self._check()
        cutoff, pruned_at = time.time() - older_than_s, datetime.now(timezone.utc).isoformat()
        due = sorted((float(d.get("closed_at") or 0.0), i) for i, d in self._docs.items()
                     if not d.get("binary_pruned_at") and has_binary_payloads(d)
                     and float(d.get("closed_at") or 0.0) < cutoff)[:int(limit)]
        for _, event_id in due:
            self._docs[event_id] = strip_archived_binary_payloads(
                self._docs[event_id], pruned_at=pruned_at)
        return len(due)
