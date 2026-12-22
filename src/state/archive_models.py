# BlackBoard/src/state/archive_models.py
# @ai-rules:
# 1. [Constraint]: Pure domain module -- no asyncpg/redis/fastapi/src.agents imports; <= 100 lines.
# 2. [Pattern]: 3-state ColdLookupResult (FOUND/ABSENT/UNAVAILABLE): only ABSENT may be negative-cached;
#    UNAVAILABLE (PG down, 42P01/3D000, timeout, breaker open) must never poison caches.
# 3. [Pattern]: summary_json is an enumerated 19-field projection (no conversation, no binary) kept separate
#    from the TOAST document_json; binary helpers are NON-mutating and dedup turn.image -> image_ref "att:{i}".
"""Cold-archive domain types and document projections (VMER-2983)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from src.state.archive_binary import (
    BINARY_KINDS,
    as_dict as _as_dict,
    dedup_turn_images,
    has_binary_payloads,
    restore_image_refs,
    strip_archived_binary_payloads,
)

__all__ = [
    "ABSENT_RESULT", "BINARY_KINDS", "REPORT_STAMP_FIELDS", "TENANT_STAMP_FIELDS",
    "UNAVAILABLE_RESULT", "ArchiveCorruptError", "ArchiveUnavailableError",
    "ColdLookupResult", "ColdLookupStatus", "build_summary_json", "dedup_turn_images",
    "has_binary_payloads", "restore_image_refs", "strip_archived_binary_payloads",
]
TENANT_STAMP_FIELDS = (
    "workspace_scope", "team_id", "workspace_id", "created_by_email", "source", "service",
)
REPORT_STAMP_FIELDS = TENANT_STAMP_FIELDS[:4]


class ArchiveUnavailableError(RuntimeError):
    """The PG cold tier is unreachable (breaker open, pool timeout, missing DB/table)."""

class ArchiveCorruptError(RuntimeError):
    """A cold copy exists but cannot be decoded/validated (D-4: non-transient, consumes attempts)."""

class ColdLookupStatus(str, Enum):
    FOUND = "found"
    ABSENT = "absent"
    UNAVAILABLE = "unavailable"

@dataclass(frozen=True)
class ColdLookupResult:
    status: ColdLookupStatus
    event: Optional[Any] = None  # EventDocument when FOUND

ABSENT_RESULT = ColdLookupResult(ColdLookupStatus.ABSENT, None)
UNAVAILABLE_RESULT = ColdLookupResult(ColdLookupStatus.UNAVAILABLE, None)


def _evidence(doc: dict) -> dict:
    ev = (doc.get("event") or {}).get("evidence")
    if isinstance(ev, dict):
        return {k: v for k, v in ev.items() if not (isinstance(v, str) and v.startswith("data:"))}
    return {
        "display_text": str(ev or ""),
        "source_type": doc.get("source"),
        "domain": "complicated",
        "severity": "warning",
    }


def build_summary_json(doc: Any) -> dict:
    """Project an EventDocument (model or dict) into the 19-field closed-list summary row."""
    d = _as_dict(doc)
    event, usage = d.get("event") or {}, d.get("token_usage") or {}
    return {
        "id": d.get("id"),
        "title": d.get("title"),
        "title_source": d.get("title_source"),
        "source": d.get("source"),
        "service": d.get("service"),
        "subject_type": d.get("subject_type") or "service",
        "status": d.get("status"),
        "reason": event.get("reason"),
        "evidence": _evidence(d),
        "turns": len(d.get("conversation") or []),
        "created": event.get("timeDate"),
        "created_by_email": d.get("created_by_email"),
        "workspace_scope": d.get("workspace_scope"),
        "team_id": d.get("team_id"),
        "workspace_id": d.get("workspace_id"),
        "closed_at": d.get("closed_at"),
        "token_total": usage.get("total_tokens") if isinstance(usage, dict) else None,
        "followup_from": d.get("followup_from"),
        "binary_pruned_at": d.get("binary_pruned_at"),
    }
