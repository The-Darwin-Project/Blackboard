# BlackBoard/src/routes/journal.py
# @ai-rules:
# 1. [Pattern]: Read-only endpoints wrapping blackboard.get_journal / get_recent_journal_entries.
# 2. [Constraint]: No mutations. Journal writes happen via blackboard.append_journal in Brain/routes.
# 3. [Pattern]: Mounted at /api/journal prefix in main.py.
"""
Service Ops Journal API — exposes per-service and cross-service operational history
to agent sidecars via the Journal MCP proxy.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request

from ..dependencies import get_blackboard
from ..iam.binding_resolver import resolve_automated_stamp
from ..state.blackboard import BlackboardState
from .tenant_http_helpers import assert_can_view_item_or_403, is_tenant_iam_active, resolve_d8_caller

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/journal", tags=["journal"])


@router.get("/")
async def get_all_journal(
    request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
):
    """Get recent ops journal entries across all services (hides private general entries)."""
    caller = await resolve_d8_caller(request, allow_degraded_read=True)
    include_priv = bool(caller is not None and getattr(caller, "is_platform_admin", False) is True)
    entries = await blackboard.get_recent_journal_entries(include_private_general=include_priv)
    return {"entries": entries}


@router.get("/{service_name}")
async def get_service_journal(
    service_name: str,
    request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
):
    """Get ops journal entries for a specific service (D8 dual-mode; hides private general entries)."""
    caller = await resolve_d8_caller(request, allow_degraded_read=True)
    if caller is not None and is_tenant_iam_active() and service_name != "general":
        stamp = await resolve_automated_stamp([("service", service_name)])
        assert_can_view_item_or_403(caller, stamp, not_found_detail="Service not found")
    include_priv = bool(caller is not None and getattr(caller, "is_platform_admin", False) is True)
    entries = await blackboard.get_journal(service_name, include_private_general=include_priv)
    return {"service": service_name, "entries": entries}
