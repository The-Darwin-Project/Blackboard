# BlackBoard/src/routes/topology.py
# @ai-rules:
# 1. [Constraint]: <= 100L; / and /services are D7 shared, /graph uses require_tenant_read, /mermaid & /service/{name} use D8.
# 2. [Pattern]: /mermaid excludes private TicketNodes when headerless (is_tenancy_enforced) and applies active scope when authenticated.
"""Topology query endpoints providing Architecture Graph visualization."""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request

from ..auth import require_authenticated_if_enabled
from ..dependencies import get_blackboard
from ..iam.authz_tenancy import infer_tenant_stamp, matches_active_scope_filter
from ..iam.authz_tenant_deps import extract_requested_scope, require_tenant_read
from ..iam.d8_task_token import task_token_allows_private_event
from ..iam.models import PrincipalContext
from ..iam.runtime import is_tenancy_enforced
from ..models import GraphResponse
from ..state import BlackboardState
from .tenant_http_helpers import filter_items_for_request, is_tenant_iam_active, resolve_d8_caller

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/topology", tags=["topology"])


@router.get("/")
async def get_topology(blackboard: BlackboardState = Depends(get_blackboard), _user=Depends(require_authenticated_if_enabled)) -> dict:
    """Get current topology with full service details (D7 shared)."""
    topology, services = await blackboard.get_topology(), await blackboard.get_all_services()
    return {"services": {name: svc.model_dump() for name, svc in services.items()}, "edges": topology.edges, "service_names": topology.services}

@router.get("/services")
async def list_services(blackboard: BlackboardState = Depends(get_blackboard), _user=Depends(require_authenticated_if_enabled)) -> list[str]:
    """Get list of all registered service names (D7 shared)."""
    services = await blackboard.get_services()
    logger.debug(f"/topology/services returning: {sorted(services)}")
    return services

@router.get("/mermaid")
async def get_mermaid_diagram(request: Request, blackboard: BlackboardState = Depends(get_blackboard)) -> dict:
    """Get topology as Mermaid diagram (D8 dual-mode: excludes private tickets for sidecars)."""
    caller = await resolve_d8_caller(request, allow_degraded_read=False)
    claims = getattr(getattr(request, "state", None), "task_token_claims", None)
    if caller is None: ticket_filter = (lambda t: infer_tenant_stamp(t).workspace_scope != "private") if is_tenancy_enforced() else None
    else:
        scope, team_id = extract_requested_scope(request)
        is_tok = claims is not None or getattr(caller, "resolution", None) == "task_token"
        ticket_filter = (lambda t: matches_active_scope_filter(caller, t, scope=scope, team_id=team_id) and (not is_tok or infer_tenant_stamp(t).workspace_scope != "private" or task_token_allows_private_event(claims, caller, getattr(t, "event_id", None) or getattr(t, "id", None)))) if is_tenant_iam_active() else None
    mermaid = await blackboard.generate_mermaid(ticket_filter=ticket_filter) if ticket_filter is not None else await blackboard.generate_mermaid()
    return {"mermaid": mermaid}

@router.get("/graph", response_model=GraphResponse)
async def get_graph_data(request: Request, blackboard: BlackboardState = Depends(get_blackboard), caller: PrincipalContext = Depends(require_tenant_read)) -> GraphResponse:
    """Get topology graph data with tenant-scoped TicketNodes."""
    graph = await blackboard.get_graph_data()
    if is_tenant_iam_active(): graph.tickets = filter_items_for_request(request, caller, graph.tickets)
    return graph

_INVALID_SVC_PATH_RE = re.compile(r"[\x00-\x1f\x7f*?\[\]]")

@router.get("/service/{service_name:path}")
async def get_service_details(service_name: str, request: Request, blackboard: BlackboardState = Depends(get_blackboard)) -> dict:
    """Get detailed information for a specific service (D8 dual-mode, D7 degraded read)."""
    await resolve_d8_caller(request, allow_degraded_read=True)
    if not service_name or len(service_name) > 256 or ".." in service_name.split("/") or _INVALID_SVC_PATH_RE.search(service_name):
        raise HTTPException(status_code=400, detail="Invalid service name")
    if (service := await blackboard.get_service(service_name)) is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return service.model_dump()
