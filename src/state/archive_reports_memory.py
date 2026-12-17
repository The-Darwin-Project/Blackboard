# BlackBoard/src/state/archive_reports_memory.py
# @ai-rules:
# 1. [Pattern]: In-memory contract twin of archive_reports_pg (immutable first-write-wins insert,
#    report_id OR event_id reads, keyset list, tenant prefilter parity via matches_tenant_filter).
# 2. [Constraint]: <= 100L; pure (no asyncpg/redis). Re-exported by archive_repo_memory.
"""In-memory ReportArchiveRepository (tests / contract parity, VMER-2983)."""
from __future__ import annotations

import copy
from typing import Any

from src.state.archive_memory_base import OutageSwitch, keyset_rows
from src.state.archive_reports_pg import report_key
from src.state.archive_sanitize import sanitize_archive_payload
from src.state.archive_tenant_filter import matches_tenant_filter


def _score(report: dict) -> float:
    return float(report.get("indexed_at") or report.get("closed_at") or 0.0)


class InMemoryReportArchiveRepository(OutageSwitch):
    def __init__(self) -> None:
        self._reports: dict[str, dict] = {}

    async def insert_report_if_absent(self, report: dict) -> bool:
        self._check()
        clean = sanitize_archive_payload(report)
        # first write wins (archived reports are immutable)
        return self._reports.setdefault(report_key(report), clean) is clean

    async def get_report(self, report_id: str) -> dict | None:
        self._check()
        hit = self._reports.get(report_id) or next(
            (r for r in self._reports.values() if r.get("event_id") == report_id), None)
        return copy.deepcopy(hit) if hit is not None else None

    async def has_report(self, report_id: str) -> bool:
        return await self.get_report(report_id) is not None

    async def list_report_meta(self, *, limit: int = 50, before_score: float | None = None,
                               before_id: str | None = None, service: str | None = None,
                               tenant: Any = None) -> list[dict]:
        self._check()
        rows = [(_score(r), k, {x: y for x, y in r.items() if x != "markdown"})
                for k, r in self._reports.items()
                if (service is None or r.get("service") == service)
                and matches_tenant_filter(tenant, r)]
        page = keyset_rows(rows, limit, before_score, before_id)
        return [{**m, "indexed_score": s} for s, _, m in page]
