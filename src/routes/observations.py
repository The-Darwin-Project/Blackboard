# BlackBoard/src/routes/observations.py
# @ai-rules:
# 1. [Pattern]: Follows queue.py pattern -- APIRouter with prefix, Depends(get_blackboard).
# 2. [Constraint]: Read-only endpoint. All writes go through Brain tool calls only.
# 3. [Pattern]: Two routers -- global (/api/observations) and event-scoped (/api/queue/{id}/observations).
"""Observation series API -- exposes FRIDAY's numeric observations."""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, Query, Request

from ..auth import require_authenticated_if_enabled
from ..dependencies import get_blackboard
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.models import PrincipalContext
from ..state.blackboard import BlackboardState
from .tenant_http_helpers import _is_break_glass, assert_can_view_item_or_403, filter_items_for_request, is_tenant_iam_active

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/queue", tags=["observations"])
global_router = APIRouter(prefix="/api/observations", tags=["observations"])


def build_obs_point_pred(request: Request, user: Any) -> Callable[[dict], bool] | None:
    """Return a point-level tenant visibility predicate for global observation reads, or None when IAM inactive."""
    if not is_tenant_iam_active():
        return None
    if getattr(user, "iam_degraded", False) and not (getattr(user, "is_platform_admin", False) is True or _is_break_glass(user)):
        return lambda _pt: False
    return lambda pt: bool(filter_items_for_request(request, user, [BlackboardState._stamp_from_ws_id(pt.get("workspace_id") or "global")]))


@global_router.get("")
async def get_global_observations(
    request: Request,
    name: Optional[str] = Query(None, description="Filter by observation name"),
    service: Optional[str] = Query(None, description="Filter by service"),
    blackboard: BlackboardState = Depends(get_blackboard),
    _user=Depends(require_authenticated_if_enabled),
):
    """Return all observation series across all events (global 7-day timeline)."""
    pred = build_obs_point_pred(request, _user)
    return await blackboard.list_observations(service=service, name=name, **({"point_pred": pred} if pred is not None else {}))


@router.get("/{event_id}/observations")
async def get_event_observations(
    event_id: str,
    blackboard: BlackboardState = Depends(get_blackboard),
    caller: PrincipalContext = Depends(require_tenant_read),
):
    """Return all observation series for a specific event (drill-down)."""
    event = await blackboard.get_event(event_id)
    assert_can_view_item_or_403(caller, event, not_found_detail=f"Event {event_id} not found")
    return await blackboard.list_observations(event_id=event_id)
