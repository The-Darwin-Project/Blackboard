# BlackBoard/src/routes/events.py
# @ai-rules:
# 1. [Constraint]: <= 100L; /events/ uses require_tenant_read, /{id}/document and /{id}/tamper use D8 resolve_d8_caller.
# 2. [Pattern]: /events/ resolves linked event_id stamps via BlackboardState for active scope filtering.
"""Events API endpoint for agent activity stream + event document access."""
from __future__ import annotations

import logging
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from ..dependencies import get_blackboard, get_redis
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.models import PrincipalContext
from ..models import ArchitectureEvent
from ..state.blackboard import BlackboardState
from ..utils.event_markdown import event_to_markdown
from .tenant_http_helpers import (
    assert_can_mutate_item_or_403, assert_can_view_item_or_403, filter_items_for_request,
    is_tenant_iam_active, resolve_d8_caller,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/", response_model=List[ArchitectureEvent])
async def list_events(
    request: Request,
    start_time: Optional[float] = Query(None, description="Filter events after this timestamp"),
    end_time: Optional[float] = Query(None, description="Filter events before this timestamp"),
    service: Optional[str] = Query(None, description="Filter by service name"),
    limit: int = Query(100, ge=1, le=1000, description="Max events to return"),
    blackboard: BlackboardState = Depends(get_blackboard),
    caller: PrincipalContext = Depends(require_tenant_read),
) -> List[ArchitectureEvent]:
    """Get architecture events for the agent activity stream (newest first)."""
    if service:
        raw = await blackboard.get_events_for_service(service, start_time, end_time, limit=limit)
    else:
        raw = await blackboard.get_events_in_range(start_time, end_time, limit=limit)
    if not is_tenant_iam_active():
        return raw
    ev_cache: dict[str, Any] = {}
    visible: list[ArchitectureEvent] = []
    for item in raw:
        eid = (item.details or {}).get("event_id") if isinstance(item.details, dict) else None
        target: Any = item
        if isinstance(eid, str) and eid:
            if eid not in ev_cache:
                ev_cache[eid] = await blackboard.get_event(eid)
            if ev_cache[eid] is not None:
                target = ev_cache[eid]
        if filter_items_for_request(request, caller, [target]):
            visible.append(item)
    return visible


@router.get("/{event_id}/document", response_class=PlainTextResponse)
async def get_event_document(
    event_id: str,
    request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
):
    """Return event markdown document for ephemeral agent bootstrap (D8 dual-mode)."""
    caller = await resolve_d8_caller(request)
    event = await blackboard.get_event(event_id)
    if not event:
        raise HTTPException(404, f"Event {event_id} not found")
    if caller is not None:
        assert_can_view_item_or_403(caller, event, not_found_detail=f"Event {event_id} not found")
    service_meta = await blackboard.get_service(event.service)
    content = event_to_markdown(event, service_meta, "")
    return PlainTextResponse(content=content, media_type="text/markdown")


@router.post("/{event_id}/tamper")
async def report_tampering(
    event_id: str,
    request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
    redis = Depends(get_redis),
):
    """Record a test specification tampering attempt reported by the sidecar guard (D8 dual-mode)."""
    caller = await resolve_d8_caller(request)
    event = await blackboard.get_event(event_id)
    if not event:
        raise HTTPException(404, f"Event {event_id} not found")
    if caller is not None:
        assert_can_mutate_item_or_403(caller, event, min_team_role="member", not_found_detail=f"Event {event_id} not found")
    await redis.incr("darwin:flow:tampering_strikes")
    new_count = await redis.incr(f"darwin:flow:tampering_strikes:{event_id}")
    return {"ok": True, "strikes": new_count}

