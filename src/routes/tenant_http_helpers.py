# BlackBoard/src/routes/tenant_http_helpers.py
# @ai-rules:
# 1. [Constraint]: <= 100L; shared REST tenancy enforcement helpers (BFF probe, 404-then-403, scope filter, resource bindings).
# 2. [Pattern]: No-op pass-through when IAM or auth is disabled; preserves 503 iam_unavailable on degraded mutations.
"""Shared FastAPI route helpers for workspace-scope tenancy filtering and RBAC."""
from __future__ import annotations
from collections.abc import Callable, Iterable, Sequence
from typing import Any, TypeVar
from fastapi import HTTPException, Request, params as fastapi_params
from .. import auth
from ..iam.authz_identity import has_stateless_admin, has_stateless_approver, resolve_principal_from_user
from ..iam.authz_tenancy import can_mutate_tenant_item, can_view_tenant_item, infer_tenant_stamp, matches_active_scope_filter
from ..iam.authz_tenant_deps import extract_requested_scope, resolve_d8_optional_caller
from ..iam.binding_resolver import resolve_automated_stamp
from ..iam.d8_task_token import is_verified_global_task_token_for_event
from ..iam.models import PrincipalContext, TeamRole
from ..iam.runtime import is_tenancy_enforced; T = TypeVar("T")
def is_tenant_iam_active() -> bool: return is_tenancy_enforced()
def _is_break_glass(principal: Any) -> bool: return bool(getattr(principal, "iam_degraded", False) is True and getattr(principal, "break_glass_eligible", False) is True)
def is_bff_service_probe(request: Request) -> bool: return bool(auth.TRUSTED_PROXY_ENABLED and (t := auth._get_header(request.headers, "x-bff-token")) and auth.is_valid_bff_token(t) and not auth._get_header(request.headers, "x-forwarded-email").strip())
async def resolve_active_queue_caller(request: Request) -> PrincipalContext | None:
    """Resolve caller for GET /queue/active; returns None on valid BFF probe, skips 403 onboarding."""
    if is_bff_service_probe(request): return None
    user, has_bff_tok = auth.get_user_from_request(request), bool((auth._get_header(request.headers, "x-bff-token") or "").strip())
    if auth.is_auth_enabled() and (is_tenancy_enforced() or has_bff_tok) and not getattr(user, "email", None): raise HTTPException(status_code=401, detail="Authentication required")
    principal = await resolve_principal_from_user(user)
    if is_tenant_iam_active() and getattr(principal, "iam_degraded", False) and not has_stateless_admin(user): raise HTTPException(status_code=503, detail="iam_unavailable")
    return principal
async def resolve_d8_caller(request: Request, *, allow_degraded_read: bool = False) -> PrincipalContext | None:
    """D8 dual-mode wrapper ensuring [Audit] logging and 401 on invalid auth headers when tenancy enforced."""
    caller = await resolve_d8_optional_caller(request, allow_degraded_read=allow_degraded_read)
    if caller is not None and not getattr(caller, "email", None) and is_tenancy_enforced(): raise HTTPException(status_code=401, detail="Authentication required")
    return caller
def _reject_unwrapped_depends(principal: Any) -> None:
    if is_tenant_iam_active() and isinstance(principal, fastapi_params.Depends): raise HTTPException(status_code=401, detail="Authentication required")
def filter_items_for_request(request: Request | None, principal: Any, items: Iterable[T]) -> list[T]:
    """Filter tenant-stamped records by caller visibility and active scope selection (G-2)."""
    _reject_unwrapped_depends(principal)
    if request is None or not is_tenant_iam_active() or _is_break_glass(principal): return list(items)
    scope, team_id = extract_requested_scope(request)
    return [it for it in items if matches_active_scope_filter(principal, it, scope=scope, team_id=team_id)]
def _view_allowed(principal: Any, item: Any, *, allow_stateless_approver: bool = False) -> bool:
    if not is_tenant_iam_active() or _is_break_glass(principal) or can_view_tenant_item(principal, item): return True
    if getattr(principal, "iam_degraded", False) is True:
        if allow_stateless_approver and has_stateless_approver(principal) and infer_tenant_stamp(item).workspace_scope != "private": return True
        raise HTTPException(status_code=503, detail="iam_unavailable")
    return False
def assert_can_view_item_or_403(principal: Any, item: Any, *, not_found_detail: str = "Event not found") -> Any:
    """Enforce 404-when-missing then 403-when-unauthorized for single-item reads (G-5)."""
    _reject_unwrapped_depends(principal)
    if item is None: raise HTTPException(status_code=404, detail=not_found_detail)
    if not _view_allowed(principal, item): raise HTTPException(status_code=403, detail="Forbidden")
    return item
def assert_can_view_item_or_404(principal: Any, item: Any, *, not_found_detail: str = "Event not found", allow_stateless_approver: bool = False) -> Any:
    """Enforce uniform 404 when missing or unauthorized for item reads, preserving 503 on degraded IAM."""
    _reject_unwrapped_depends(principal)
    if item is None or not _view_allowed(principal, item, allow_stateless_approver=allow_stateless_approver): raise HTTPException(status_code=404, detail=not_found_detail)
    return item
def assert_can_mutate_item_or_403(principal: Any, item: Any, *, min_team_role: TeamRole = "member", allow_stateless_approver: bool = False, not_found_detail: str = "Event not found", view_404: bool = False) -> Any:
    """Enforce 404-when-missing/unreadable then 403/503 for single-item mutations (G-2/G-5)."""
    _reject_unwrapped_depends(principal)
    if item is None: raise HTTPException(status_code=404, detail=not_found_detail)
    if is_tenant_iam_active():
        if can_mutate_tenant_item(principal, item, min_team_role=min_team_role): return item
        if getattr(principal, "iam_degraded", False) is True:
            if _is_break_glass(principal) or (allow_stateless_approver and has_stateless_approver(principal) and infer_tenant_stamp(item).workspace_scope != "private"): return item
            raise HTTPException(status_code=503, detail="iam_unavailable")
        if view_404 and not can_view_tenant_item(principal, item): raise HTTPException(status_code=404, detail=not_found_detail)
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
    scope, team_id = extract_requested_scope(request)
    return [it for it in items if matches_active_scope_filter(principal, await resolve_automated_stamp(candidates_fn(it)), scope=scope, team_id=team_id)]
async def check_bound_item_mutate_or_403(principal: Any, candidates: Sequence[tuple[str, str]], *, min_team_role: TeamRole = "maintainer", allow_stateless_approver: bool = False) -> None:
    """Enforce team role or platform_admin on a resource-bound external item mutation."""
    _reject_unwrapped_depends(principal)
    if not is_tenant_iam_active(): return
    assert_can_mutate_item_or_403(principal, await resolve_automated_stamp(candidates), min_team_role=min_team_role, allow_stateless_approver=allow_stateless_approver)
def assert_d8_item_access(request: Request, caller: Any, event: Any, *, mutate: bool = False, not_found_detail: str = "Event not found") -> Any:
    """Enforce 404-first, task-token event binding, authenticated D8 RBAC, and active-agent binding."""
    if event is None: raise HTTPException(404, detail=not_found_detail)
    claims, eid = getattr(getattr(request, "state", None), "task_token_claims", None), (getattr(event, "id", None) or getattr(event, "event_id", None))
    if claims is not None and getattr(claims, "event_id", None) != eid: raise HTTPException(404, detail=not_found_detail)
    if claims is not None and ((mutate and is_verified_global_task_token_for_event(claims, eid) and infer_tenant_stamp(event).workspace_scope == "global") or (getattr(claims, "workspace_scope", None) == "private" and getattr(claims, "created_by_email", None) is None and infer_tenant_stamp(event).workspace_id == "private:__legacy_unowned__")): return event
    if caller is not None:
        return (assert_can_mutate_item_or_403(caller, event, min_team_role="member", not_found_detail=not_found_detail, view_404=True) if mutate else assert_can_view_item_or_404(caller, event, not_found_detail=not_found_detail))
    if is_tenancy_enforced() and infer_tenant_stamp(event).workspace_scope == "private":
        reg, req_host = getattr(getattr(getattr(request, "app", None), "state", None), "agent_registry", None), (getattr(getattr(request, "client", None), "host", None) or "").strip()
        if not reg or not any((getattr(c, "current_event_id", None) == eid or getattr(c, "bound_event_id", None) == eid) and req_host and (ws_h := (getattr(getattr(getattr(c, "ws", None), "client", None), "host", None) or "").strip()) and req_host == ws_h for c in (getattr(reg, "_agents", None) or {}).values()):
            raise HTTPException(404, detail=not_found_detail)
    return event
