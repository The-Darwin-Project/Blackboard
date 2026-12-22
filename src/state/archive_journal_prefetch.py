# BlackBoard/src/state/archive_journal_prefetch.py
# @ai-rules:
# 1. [Constraint]: <= 45L; no asyncpg/fastapi/src.agents imports (BlackboardState duck type).
# 2. [Pattern]: Batched journal stamp prefetch (M3) extracted from archive_cold_tier.
"""Batched tenant-stamp prefetch helpers for ops journal pages (VMER-3021)."""
from __future__ import annotations

from typing import Any, Iterable


def journal_event_ids(bb: Any, raws: Iterable[Any]) -> list[str]:
    """Distinct [evt-*] tags in untagged journal entries (ws-tagged ones carry own stamp)."""
    ids: dict[str, None] = {}
    for raw in raws:
        ws_id, clean = bb._split_journal_ws(raw)
        if ws_id is None:
            ids.update(dict.fromkeys(bb._JOURNAL_EID_TAG_RE.findall(clean)))
    return list(ids)


async def prefetch_journal_stamps(bb: Any, raws: Iterable[Any]) -> dict[str, Any]:
    """One batched get_tenant_stamps call for a journal page (M3); unresolved ids map to None."""
    ids = journal_event_ids(bb, raws)
    if not ids:
        return {}
    stamps = await bb.get_tenant_stamps(ids)
    return {eid: stamps.get(eid) for eid in ids}
