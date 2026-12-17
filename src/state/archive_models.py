# BlackBoard/src/state/archive_models.py
# @ai-rules:
# 1. [Constraint]: Pure domain module -- no asyncpg/redis/fastapi/src.agents imports; <= 100 lines.
# 2. [Pattern]: 3-state ColdLookupResult (FOUND/ABSENT/UNAVAILABLE): only ABSENT may be negative-cached;
#    UNAVAILABLE (PG down, 42P01/3D000, timeout, breaker open) must never poison caches.
# 3. [Pattern]: summary_json is an enumerated 19-field projection (no conversation, no binary) kept separate
#    from the TOAST document_json; binary helpers are NON-mutating and dedup turn.image -> image_ref "att:{i}".
"""Cold-archive domain types and document projections (VMER-2983)."""
from __future__ import annotations

import copy
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

BINARY_KINDS = ("image", "pdf")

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

def _as_dict(doc: Any) -> dict:
    return doc.model_dump(mode="json") if hasattr(doc, "model_dump") else dict(doc)

def _evidence(doc: dict) -> dict:
    ev = (doc.get("event") or {}).get("evidence")
    if isinstance(ev, dict):
        return {k: v for k, v in ev.items() if not (isinstance(v, str) and v.startswith("data:"))}
    return {"display_text": str(ev or ""), "source_type": doc.get("source"), "domain": "complicated", "severity": "warning"}

def build_summary_json(doc: Any) -> dict:
    """Project an EventDocument (model or dict) into the 19-field closed-list summary row."""
    d = _as_dict(doc)
    event, usage = d.get("event") or {}, d.get("token_usage") or {}
    return {
        "id": d.get("id"), "title": d.get("title"), "title_source": d.get("title_source"),
        "source": d.get("source"), "service": d.get("service"), "subject_type": d.get("subject_type") or "service",
        "status": d.get("status"), "reason": event.get("reason"), "evidence": _evidence(d),
        "turns": len(d.get("conversation") or []), "created": event.get("timeDate"),
        "created_by_email": d.get("created_by_email"), "workspace_scope": d.get("workspace_scope"),
        "team_id": d.get("team_id"), "workspace_id": d.get("workspace_id"), "closed_at": d.get("closed_at"),
        "token_total": usage.get("total_tokens") if isinstance(usage, dict) else None,
        "followup_from": d.get("followup_from"), "binary_pruned_at": d.get("binary_pruned_at"),
    }

def _first_image_index(atts: list) -> Optional[int]:
    return next((i for i, a in enumerate(atts) if isinstance(a, dict) and a.get("kind") == "image"), None)

def dedup_turn_images(doc: Any) -> dict:
    """Copy of `doc` where turn.image duplicating its first image attachment becomes image_ref "att:{i}"."""
    out = copy.deepcopy(_as_dict(doc))
    for turn in out.get("conversation") or []:
        atts = turn.get("attachments") if isinstance(turn.get("attachments"), list) else []
        idx = _first_image_index(atts)
        if turn.get("image") and idx is not None and atts[idx].get("data_url") == turn["image"]:
            turn["image"], turn["image_ref"] = None, f"att:{idx}"
    return out

def restore_image_refs(doc: dict) -> dict:
    """In place on a freshly loaded cold dict: re-inflate turn.image from its "att:{i}" data_url (if unpruned)."""
    for turn in doc.get("conversation") or []:
        ref, atts = turn.pop("image_ref", None), turn.get("attachments") or []
        if isinstance(ref, str) and ref.startswith("att:") and ref[4:].isdigit() and int(ref[4:]) < len(atts):
            turn["image"] = turn.get("image") or (atts[int(ref[4:])] or {}).get("data_url")
    return doc

def has_binary_payloads(doc: Any) -> bool:
    """True when any turn still carries an inline image or image/pdf data_url."""
    for turn in _as_dict(doc).get("conversation") or []:
        if turn.get("image") or any(isinstance(a, dict) and a.get("kind") in BINARY_KINDS and a.get("data_url")
                                    for a in turn.get("attachments") or []):
            return True
    return False

def strip_archived_binary_payloads(doc: Any, *, pruned_at: Optional[str] = None) -> dict:
    """Copy of `doc` with inline image/pdf payloads dropped (metadata + text attachments kept)."""
    out = dedup_turn_images(doc)
    for turn in out.get("conversation") or []:
        turn["image"] = None
        for att in turn.get("attachments") or []:
            if isinstance(att, dict) and att.get("kind") in BINARY_KINDS and att.get("data_url"):
                att.update(data_url=None, binary_pruned=True, binary_pruned_at=pruned_at)
    if pruned_at is not None:
        out["binary_pruned_at"] = pruned_at
    return out
