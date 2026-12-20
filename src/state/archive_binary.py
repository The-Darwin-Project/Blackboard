# BlackBoard/src/state/archive_binary.py
# @ai-rules:
# 1. [Constraint]: Pure domain module -- stdlib only (no asyncpg/redis/fastapi/src.agents); <= 60L.
# 2. [Pattern]: Non-mutating binary payload helpers (dedup turn.image -> image_ref "att:{i}", prune).
# 3. [Gotcha]: Guard arbitrary nested raw_doc values with isinstance(..., dict|list) before indexing.
from __future__ import annotations

import copy
from typing import Any, Optional

BINARY_KINDS = ("image", "pdf")

def as_dict(doc: Any) -> dict:
    return doc.model_dump(mode="json") if hasattr(doc, "model_dump") else dict(doc)

def _dict_turns(doc: dict) -> list[dict]:
    return [t for t in (doc.get("conversation") or []) if isinstance(t, dict)] if isinstance(
        doc.get("conversation"), list) else []

def _atts(turn: dict) -> list:
    return turn["attachments"] if isinstance(turn.get("attachments"), list) else []

def _is_binary_att(att: Any) -> bool:
    return isinstance(att, dict) and att.get("kind") in BINARY_KINDS and bool(att.get("data_url"))

def dedup_turn_images(doc: Any) -> dict:
    out = copy.deepcopy(as_dict(doc))
    for turn in _dict_turns(out):
        atts, img = _atts(turn), turn.get("image")
        idx = next((i for i, a in enumerate(atts)
                    if isinstance(a, dict) and a.get("kind") == "image"
                    and img and a.get("data_url") == img), None)
        if idx is not None:
            turn["image"], turn["image_ref"] = None, f"att:{idx}"
    return out

def restore_image_refs(doc: dict) -> dict:
    out = copy.deepcopy(doc)
    for turn in _dict_turns(out):
        ref, atts = turn.pop("image_ref", None), _atts(turn)
        if isinstance(ref, str) and ref.startswith("att:") and ref[4:].isdigit():
            idx = int(ref[4:])
            if idx < len(atts) and isinstance(atts[idx], dict):
                turn["image"] = turn.get("image") or atts[idx].get("data_url")
    return out

def has_binary_payloads(doc: Any) -> bool:
    return any(turn.get("image") or any(_is_binary_att(a) for a in _atts(turn))
               for turn in _dict_turns(as_dict(doc)))

def strip_archived_binary_payloads(doc: Any, *, pruned_at: Optional[str] = None) -> dict:
    out = dedup_turn_images(doc)
    for turn in _dict_turns(out):
        turn["image"] = None
        for att in _atts(turn):
            if _is_binary_att(att):
                att.update(data_url=None, binary_pruned=True, binary_pruned_at=pruned_at)
    if pruned_at is not None:
        out["binary_pruned_at"] = pruned_at
    return out
