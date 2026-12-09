# BlackBoard/src/routes/tenant_http_helpers.py
# @ai-rules:
# 1. [Constraint]: <= 100L; shared REST tenancy enforcement helpers (BFF probe, 404-then-403, scope filter, resource bindings).
# 2. [Pattern]: No-op pass-through when IAM or auth is disabled; preserves 503 iam_unavailable on degraded mutations.
"""Shared FastAPI route helpers for workspace-scope tenancy filtering and RBAC."""
from __future__ import annotations
import logging
from collections.abc import Callable, Iterable, Sequence
from typing import Any, TypeVar
from fastapi import HTTPException, Request, params as fastapi_params
from .. import auth
from ..iam.authz_identity import has_stateless_admin, has_stateless_approver, resolve_principal_from_user
from ..iam.authz_tenancy import can_mutate_tenant_item, can_view_tenant_item, infer_tenant_stamp, matches_active_scope_filter
from ..iam.authz_tenant_deps import extract_requested_scope, resolve_d8_optional_caller
from ..iam.binding_resolver import resolve_automated_stamp
from ..iam.models import PrincipalContext, TeamRole
from ..iam.runtime import is_iam_enabled, is_tenancy_enforced
T = TypeVar("T")
_log = logging.getLogger("darwin.routes.tenant_http_helpers")
def is_tenant_iam_active() -> bool: return is_tenancy_enforced()
def _is_break_glass(principal: Any) -> bool:
    return bool(getattr(principal, "iam_degraded", False) is True and getattr(principal, "break_glass_eligible", False) is True)
def is_bff_service_probe(request: Request) -> bool:
    """Return True for valid Release Console X-BFF-Token-only health probes (empty X-Forwarded-Email)."""
    if not auth.TRUSTED_PROXY_ENABLED: return False
    token, email = auth._get_header(request.headers, "x-bff-token"), auth._get_header(request.headers, "x-forwarded-email")
    return bool(token and auth.is_valid_bff_token(token) and not email.strip())
async def resolve_active_queue_caller(request: Request) -> PrincipalContext | None:
    """Resolve caller for GET /queue/active; returns None on valid BFF probe, skips 403 onboarding."""
    if is_bff_service_probe(request): return None
    user = auth.get_user_from_request(request)
    has_bff_tok = bool((auth._get_header(request.headers, "x-bff-token") or "").strip())
    if auth.is_auth_enabled() and (is_iam_enabled() or has_bff_tok) and not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    principal = await resolve_principal_from_user(user)
    if is_tenant_iam_active() and getattr(principal, "iam_degraded", False) and not has_stateless_admin(user):
        raise HTTPException(status_code=503, detail="iam_unavailable")
    return principal
async def resolve_d8_caller(request: Request, *, allow_degraded_read: bool = False) -> PrincipalContext | None:
    """D8 dual-mode wrapper ensuring [Audit] logging and 401 on invalid auth headers when IAM active."""
    caller = await resolve_d8_optional_caller(request, allow_degraded_read=allow_degraded_read)
    if caller is None and is_iam_enabled() and not auth.is_auth_enabled():
        _log.info("[Audit] D8 unauthenticated callback: %s %s", request.method, request.url.path)
    if caller is not None and not getattr(caller, "email", None) and (auth.is_auth_enabled() or is_iam_enabled()):
        raise HTTPException(status_code=401, detail="Authentication required")
    return caller
def _reject_unwrapped_depends(principal: Any) -> None:
    if is_tenant_iam_active() and isinstance(principal, fastapi_params.Depends): raise HTTPException(status_code=401, detail="Authentication required")
def filter_items_for_request(request: Request | None, principal: Any, items: Iterable[T]) -> list[T]:
    """Filter tenant-stamped records by caller visibility and active scope selection (G-2)."""
    _reject_unwrapped_depends(principal)
    if request is None or not is_tenant_iam_active() or _is_break_glass(principal): return list(items)
    scope, team_id = extract_requested_scope(request)
    return [it for it in items if matches_active_scope_filter(principal, it, scope=scope, team_id=team_id)]
def assert_can_view_item_or_403(principal: Any, item: Any, *, not_found_detail: str = "Event not found") -> Any:
    """Enforce 404-when-missing then 403-when-unauthorized for single-item reads (G-5)."""
    _reject_unwrapped_depends(principal)
    if item is None: raise HTTPException(status_code=404, detail=not_found_detail)
    if is_tenant_iam_active() and not _is_break_glass(principal) and not can_view_tenant_item(principal, item): raise HTTPException(status_code=403, detail="Forbidden")
    return item
def assert_can_mutate_item_or_403(principal: Any, item: Any, *, min_team_role: TeamRole = "member", allow_stateless_approver: bool = False, not_found_detail: str = "Event not found") -> Any:
    """Enforce 404-when-missing then 403/503 for single-item mutations (G-2/G-5)."""
    _reject_unwrapped_depends(principal)
    if item is None: raise HTTPException(status_code=404, detail=not_found_detail)
    if is_tenant_iam_active():
        if can_mutate_tenant_item(principal, item, min_team_role=min_team_role): return item
        if getattr(principal, "iam_degraded", False) is True:
            if _is_break_glass(principal) or (allow_stateless_approver and has_stateless_approver(principal) and infer_tenant_stamp(item).workspace_scope != "private"): return item
            raise HTTPException(status_code=503, detail="iam_unavailable")
        raise HTTPException(status_code=403, detail="Forbidden")
    return item
def authorized_team_slugs(principal: Any) -> set[str] | None:
    """Return authorized team slugs for team-keyed metrics, or None when unrestricted."""
    _reject_unwrapped_depends(principal)
    if not is_tenant_iam_active() or getattr(principal, "is_platform_admin", False) is True or _is_break_glass(principal): return None
    return {m.team_slug for m in getattr(principal, "team_memberships", ()) if getattr(m, "team_slug", None)}
async def filter_bound_records_for_request(request: Request | None, principal: Any, items: Iterable[T], candidates_fn: Callable[[T], Sequence[tuple[str, str]]]) -> list[T]:
    """Filter pending/external records via BindingResolver + active scope selection."""
    _reject_unwrapped_depends(principal)
    if request is None or not is_tenant_iam_active() or _is_break_glass(principal): return list(items)
    scope, team_id = extract_requested_scope(request); out: list[T] = []
    for it in items:
        if matches_active_scope_filter(principal, await resolve_automated_stamp(candidates_fn(it)), scope=scope, team_id=team_id): out.append(it)
    return out
async def check_bound_item_mutate_or_403(principal: Any, candidates: Sequence[tuple[str, str]], *, min_team_role: TeamRole = "maintainer", allow_stateless_approver: bool = False) -> None:
    """Enforce team role or platform_admin on a resource-bound external item mutation."""
    _reject_unwrapped_depends(principal)
    if not is_tenant_iam_active(): return
    assert_can_mutate_item_or_403(principal, await resolve_automated_stamp(candidates), min_team_role=min_team_role, allow_stateless_approver=allow_stateless_approver)
def assert_d8_item_access(request: Request, caller: Any, event: Any, *, mutate: bool = False, not_found_detail: str = "Event not found") -> Any:
    """Enforce 404-first, authenticated D8 RBAC, and active-agent binding on headerless private callbacks."""
    if event is None: raise HTTPException(404, detail=not_found_detail)
    if caller is not None:
        return (assert_can_mutate_item_or_403(caller, event, min_team_role="member", not_found_detail=not_found_detail) if mutate else assert_can_view_item_or_403(caller, event, not_found_detail=not_found_detail))
    if is_tenancy_enforced() and infer_tenant_stamp(event).workspace_scope == "private":
        reg, req_host = getattr(getattr(getattr(request, "app", None), "state", None), "agent_registry", None), (getattr(getattr(request, "client", None), "host", None) or "").strip()
        eid = getattr(event, "id", None) or getattr(event, "event_id", None)
        if not reg or not any((getattr(c, "current_event_id", None) == eid or getattr(c, "bound_event_id", None) == eid) and req_host and (ws_h := (getattr(getattr(getattr(c, "ws", None), "client", None), "host", None) or "").strip()) and req_host == ws_h for c in (getattr(reg, "_agents", None) or {}).values()):
            raise HTTPException(403, detail="Forbidden")
    return event
