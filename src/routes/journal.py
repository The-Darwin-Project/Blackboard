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
import re
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from ..dependencies import get_blackboard
from ..iam.authz_tenancy import TenantStamp, can_view_tenant_item, infer_tenant_stamp
from ..iam.binding_resolver import resolve_automated_stamp
from ..iam.d8_task_token import task_token_allows_private_event
from ..iam.runtime import is_tenancy_enforced
from ..state.blackboard import BlackboardState
from .tenant_http_helpers import _is_break_glass, assert_can_view_item_or_404, is_tenant_iam_active, resolve_d8_caller
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/journal", tags=["journal"])
_SVC_TAG_RE = re.compile(r"^\[([^\]]+)\]\s")
_EID_TAG_RE = re.compile(r"\[(evt-[A-Za-z0-9_-]+)\]")
_GLOBAL_D8_STAMP = TenantStamp("global", None, "global", None)


async def _filter_journal_entries(
    caller: Any,
    entries: list[Any],
    blackboard: BlackboardState,
    *,
    check_service_tag: bool,
    claims: Any = None,
) -> list[Any]:
    if not entries:
        return entries
    svc_cache: dict[str, Any] = {}
    ev_cache: dict[str, Any] = {}
    out: list[Any] = []
    is_tok = claims is not None or getattr(caller, "resolution", None) == "task_token"
    for raw in entries:
        text = raw.decode() if isinstance(raw, bytes) else str(raw)
        if check_service_tag and (m := _SVC_TAG_RE.match(text)) and (svc := m.group(1)) != "general":
            if svc not in svc_cache:
                svc_cache[svc] = await resolve_automated_stamp([("service", svc)])
            if not can_view_tenant_item(caller, svc_cache[svc]):
                continue
        allowed = True
        for eid in _EID_TAG_RE.findall(text):
            if eid not in ev_cache:
                ev_cache[eid] = await blackboard.get_event(eid)
            ev = ev_cache[eid]
            if ev is None or not can_view_tenant_item(caller, ev):
                allowed = False
                break
            if (
                is_tok
                and infer_tenant_stamp(ev).workspace_scope == "private"
                and not task_token_allows_private_event(claims, caller, eid)
            ):
                allowed = False
                break
        if allowed:
            out.append(raw)
    return out


@router.get("/")
async def get_all_journal(request: Request, blackboard: BlackboardState = Depends(get_blackboard)):
    """Get recent ops journal entries across all services (hides private general entries)."""
    caller = await resolve_d8_caller(request, allow_degraded_read=True)
    claims = getattr(getattr(request, "state", None), "task_token_claims", None)
    include_priv = bool(caller is not None and getattr(caller, "is_platform_admin", False) is True)
    iam_caller = caller if (caller is not None and is_tenant_iam_active() and not (include_priv or _is_break_glass(caller))) else None
    is_priv_tok = getattr(claims, "workspace_scope", None) == "private"
    entries = await blackboard.get_recent_journal_entries(
        include_private_general=(include_priv or is_priv_tok),
        caller=iam_caller,
        general_global_only=(caller is None and is_tenancy_enforced()),
    )
    if iam_caller is not None:
        entries = await _filter_journal_entries(iam_caller, entries, blackboard, check_service_tag=True, claims=claims)
    return {"entries": entries}


@router.get("/{service_name}")
async def get_service_journal(service_name: str, request: Request, blackboard: BlackboardState = Depends(get_blackboard)):
    """Get ops journal entries for a specific service (D8 dual-mode; hides private general entries)."""
    caller = await resolve_d8_caller(request, allow_degraded_read=True)
    claims = getattr(getattr(request, "state", None), "task_token_claims", None)
    stamp = await resolve_automated_stamp([("service", service_name)]) if caller is not None and is_tenant_iam_active() and service_name != "general" else None
    if stamp is not None:
        assert_can_view_item_or_404(caller, stamp, not_found_detail="Service not found")
    include_priv = bool(caller is not None and getattr(caller, "is_platform_admin", False) is True)
    iam_caller = caller if (caller is not None and is_tenant_iam_active() and not (include_priv or _is_break_glass(caller))) else None
    viewer_ev = _GLOBAL_D8_STAMP if (caller is None and is_tenancy_enforced() and service_name == "general") else None
    is_priv_tok = getattr(claims, "workspace_scope", None) == "private"
    entries = await blackboard.get_journal(
        service_name,
        include_private_general=(include_priv or is_priv_tok),
        viewer_event=viewer_ev,
        caller=iam_caller,
    )
    if iam_caller is not None:
        entries = await _filter_journal_entries(iam_caller, entries, blackboard, check_service_tag=False, claims=claims)
    if stamp is not None and not entries and stamp.workspace_scope == "global" and await blackboard.get_service(service_name) is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return {"service": service_name, "entries": entries}
