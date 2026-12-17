# BlackBoard/src/state/archive_memory_base.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure (no asyncpg/redis); shared by the in-memory archive twins only.
# 2. [Pattern]: keyset_rows mirrors PG `ORDER BY score DESC, id DESC` + strict
#    `(score, id) < cursor` (Python str order == COLLATE "C").
# 3. [Pattern]: OutageSwitch.available=False simulates a PG outage.
"""Shared helpers for the in-memory archive repositories (VMER-2983)."""
from __future__ import annotations

from src.state.archive_models import ArchiveUnavailableError


def keyset_rows(rows: list[tuple[float, str, dict]], limit: int, before_score: float | None,
                before_id: str | None) -> list[tuple[float, str, dict]]:
    """Newest-first keyset page over (score, id, payload) tuples."""
    rows = sorted(rows, key=lambda r: (r[0], r[1]), reverse=True)
    cursor = (before_score, before_id or "")
    return [r for r in rows if before_score is None or (r[0], r[1]) < cursor][:int(limit)]


class OutageSwitch:
    """Mixin: flip `available = False` to make every guarded call raise like a PG outage."""

    available = True

    def _check(self) -> None:
        if not self.available:
            raise ArchiveUnavailableError("in-memory archive marked unavailable")
