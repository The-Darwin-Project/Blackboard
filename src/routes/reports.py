# BlackBoard/src/routes/reports.py
# @ai-rules:
# 1. [Gotcha]: GET /reports/ (SPA handler) MUST be first. GET /reports/list and /reports/search
#    MUST stay before GET /reports/{event_id} (path param catch-all).
# 2. [Pattern]: Reports are persisted snapshots (90-day TTL), NOT live-generated like queue/{id}/report.
# 3. [Gotcha]: GET /reports/ serves index.html so the SPA loads when browser navigates to /reports.
#    Without this, FastAPI's router intercepts the request and returns 404 (no bare /reports handler).
# 4. [Pattern]: /reports/search uses compound cursor pagination (score:event_id) for stable keyset
#    pagination. Filters operate on ZSET score (indexed_at), not closed_at ISO string.
# 5. [Pattern]: list/search pass `tenant` (cold-tier SQL prefilter) alongside `predicate`; the
#    predicate stays authoritative -- tenant only prevents short cold pages (VMER-2983 M2).
"""
Reports API - Persisted event report management.

Provides endpoints for the Report Viewer UI to:
- Serve SPA for /reports page (browser navigation)
- List all persisted reports (metadata only)
- Get a specific report (full markdown content)
"""
from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from ..dependencies import get_blackboard
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.models import PrincipalContext
from ..state.archive_tenant_filter import build_tenant_filter
from ..state.blackboard import BlackboardState
from .tenant_http_helpers import assert_can_view_item_or_404, filter_items_for_request, is_tenant_iam_active

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])

# SPA static dir (built React app) -- same path as main.py static mount
_static_dir = Path(__file__).parent.parent.parent / "ui" / "dist"


def _serve_spa():
    """Serve SPA index.html so React Router can render the ReportsPage."""
    index = _static_dir / "index.html"
    if index.exists():
        return FileResponse(index, media_type="text/html")
    # In dev mode (Vite dev server), dist doesn't exist -- return a redirect hint
    raise HTTPException(
        status_code=404,
        detail="UI not built. In dev mode, navigate via Vite dev server (e.g. http://localhost:5173/reports).",
    )


# Both with and without trailing slash to avoid redirect issues
@router.get("", include_in_schema=False)
async def reports_spa_no_slash():
    """Serve SPA for /reports (no trailing slash)."""
    return _serve_spa()


@router.get("/", include_in_schema=False)
async def reports_spa_with_slash():
    """Serve SPA for /reports/ (with trailing slash)."""
    return _serve_spa()


def _report_predicate(request: Request, caller: PrincipalContext):
    if not is_tenant_iam_active(): return None
    from ..iam.authz_tenancy import matches_active_scope_filter
    from ..iam.authz_tenant_deps import extract_requested_scope
    from .tenant_http_helpers import _is_break_glass
    if _is_break_glass(caller): return None
    scope, team_id = extract_requested_scope(request)
    return lambda item: matches_active_scope_filter(caller, item, scope=scope, team_id=team_id)


def _report_filters(request: Request, caller: PrincipalContext) -> dict:
    """predicate = authoritative row check; tenant = cold-tier SQL prefilter superset (M2)."""
    pred = _report_predicate(request, caller)
    if pred is None:
        return {}
    from ..iam.authz_tenant_deps import extract_requested_scope
    scope, team_id = extract_requested_scope(request)
    tenant = build_tenant_filter(caller, enforced=True, scope=scope, team_id=team_id)
    return {"predicate": pred, **({"tenant": tenant} if tenant is not None else {})}


@router.get("/list")
async def list_reports(
    request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    service: Optional[str] = Query(None, description="Filter by service name"),
    cursor: Optional[str] = Query(None, description="Compound cursor: {score}:{event_id}"),
    blackboard: BlackboardState = Depends(get_blackboard), caller: PrincipalContext = Depends(require_tenant_read),
):
    """Get all persisted report metadata, sorted newest first."""
    try:
        return await blackboard.list_reports(
            limit=limit, offset=offset, service=service, cursor=cursor,
            **_report_filters(request, caller),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/search")
async def search_reports(
    request: Request, cursor: Optional[str] = Query(None, description="Compound cursor: {score}:{event_id}"),
    limit: int = Query(50, ge=1, le=200), start_time: Optional[float] = Query(None, description="Unix epoch start (ZSET indexed_at)"),
    end_time: Optional[float] = Query(None, description="Unix epoch end (ZSET indexed_at)"),
    service: Optional[str] = Query(None), source: Optional[str] = Query(None), domain: Optional[str] = Query(None),
    severity: Optional[str] = Query(None), q: Optional[str] = Query(None, description="Substring search on event_id, service, reason"),
    blackboard: BlackboardState = Depends(get_blackboard), caller: PrincipalContext = Depends(require_tenant_read),
):
    """Search reports with compound cursor pagination and facet filters."""
    for bound_name, bound_val in (("start_time", start_time), ("end_time", end_time)):
        if bound_val is not None and not math.isfinite(bound_val):
            raise HTTPException(status_code=400, detail=f"Invalid {bound_name} (must be finite)")
    kwargs = dict(limit=limit, cursor=cursor, start_time=start_time, end_time=end_time, service=service, source=source, domain=domain, severity=severity, q=q)
    kwargs.update(_report_filters(request, caller))
    try:
        return await blackboard.search_reports(**kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{event_id}")
async def get_report(event_id: str, blackboard: BlackboardState = Depends(get_blackboard), caller: PrincipalContext = Depends(require_tenant_read)):
    """Get a persisted report by event ID (full markdown content)."""
    return assert_can_view_item_or_404(caller, await blackboard.get_report(event_id), not_found_detail=f"Report for {event_id} not found or expired")
