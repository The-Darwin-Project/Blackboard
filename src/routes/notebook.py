# BlackBoard/src/routes/notebook.py
# @ai-rules:
# 1. [Pattern]: Follows timekeeper.py pattern -- APIRouter with prefix, Depends(get_blackboard), require_auth on mutations.
# 2. [Constraint]: PATCH validates category via Pydantic Literal; extra="forbid" rejects unknown fields.
# 3. [Gotcha]: During Nightwatcher drain (~seconds per 12h cycle), PATCH/DELETE may 404 -- acceptable UX.
"""Field Notes Notebook API -- CRUD for FRIDAY's qualitative knowledge capture."""
from __future__ import annotations

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from ..auth import require_authenticated_if_enabled
from ..dependencies import get_blackboard
from ..iam.authz_privilege import require_platform_admin_if_enabled
from ..state.blackboard import BlackboardState
from .tenant_http_helpers import _is_break_glass, filter_items_for_request, is_tenant_iam_active

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/notebook", tags=["notebook"])

CategoryType = Literal["env-quirk", "correction", "cross-event", "workflow", "convention"]


class NotePatchRequest(BaseModel):
    content: Optional[str] = Field(None, max_length=5000)
    category: Optional[CategoryType] = None
    model_config = ConfigDict(extra="forbid")


@router.get("")
async def get_notebook(
    request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
    _user=Depends(require_authenticated_if_enabled),
):
    """Return all field notes sorted by timestamp."""
    if is_tenant_iam_active():
        if getattr(_user, "iam_degraded", False) and not (getattr(_user, "is_platform_admin", False) is True or _is_break_glass(_user)):
            return {"notes": [], "count": 0}
        notes = filter_items_for_request(request, _user, await blackboard.get_notes())
    else:
        notes = await blackboard.get_notes()
    return {"notes": notes, "count": len(notes)}


@router.patch("/{note_id}")
async def update_notebook_note(
    note_id: str,
    body: NotePatchRequest,
    _user=Depends(require_platform_admin_if_enabled),
    blackboard: BlackboardState = Depends(get_blackboard),
):
    """Update a note's content and/or category."""
    success = await blackboard.update_note(
        note_id, content=body.content, category=body.category,
    )
    if not success:
        raise HTTPException(404, "Note not found")
    return {"status": "updated"}


@router.delete("/{note_id}")
async def delete_notebook_note(
    note_id: str,
    _user=Depends(require_platform_admin_if_enabled),
    blackboard: BlackboardState = Depends(get_blackboard),
):
    """Delete a field note."""
    success = await blackboard.delete_note(note_id)
    if not success:
        raise HTTPException(404, "Note not found")
    return {"status": "deleted"}
