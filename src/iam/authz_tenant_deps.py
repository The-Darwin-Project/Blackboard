# BlackBoard/src/iam/authz_tenant_deps.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, src.adapters, src.channels, or src.routes.
# 2. [Pattern]: Fail-closed 503 require_tenant_read (with OBS_ADMIN_GROUPS break-glass), scope header/query extraction, and D8 raw-header dual-mode guard.
"""Tenant-scoped FastAPI authentication dependencies and D8 dual-mode caller resolution."""
from __future__ import annotations

import ipaddress
import logging

from fastapi import HTTPException, Request

from src import auth
from src.iam.authz_identity import has_stateless_admin, resolve_principal_from_user
from src.iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from src.iam.d8_task_token import extract_task_token, get_task_token_missing_counts, record_task_token_missing, resolve_task_caller
from src.iam.models import PrincipalContext
from src.iam.runtime import get_task_token_mode, get_task_token_port, is_iam_enabled

logger = logging.getLogger("darwin.iam.authz_tenant_deps")
_D8_AUTH_HEADERS = ("authorization", "x-bff-token", "x-forwarded-email")
_D8_PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded")
_INTERNAL_V4 = tuple(ipaddress.ip_network(n) for n in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"))  # _CGNAT_NET 100.64.0.0/10 covers OVN-K join (100.64.0.0/16) + transit (100.88.0.0/16)
_INTERNAL_V6 = tuple(ipaddress.ip_network(n) for n in ("::1/128", "fc00::/7"))


async def require_tenant_read(request: Request) -> PrincipalContext:
    """Enforce 401 + fail-closed 503 iam_unavailable (with OBS_ADMIN_GROUPS break-glass) for tenant reads."""
    user = auth.get_user_from_request(request)
    if auth.is_auth_enabled() and not getattr(user, "email", None): raise HTTPException(status_code=401, detail="Authentication required")
    bg = has_stateless_admin(user)
    if is_iam_enabled() and auth.is_auth_enabled():
        principal = await resolve_principal_from_user(user)
        if getattr(principal, "iam_degraded", False) and not bg: raise HTTPException(status_code=503, detail="iam_unavailable")
        if is_onboarding_enforced(): assert_onboarded(principal, stateless_break_glass=bg)
        return principal
    return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=not auth.is_auth_enabled() or bg, break_glass_eligible=bg)

def extract_requested_scope(request: Request) -> tuple[str | None, str | None]:
    """Read requested (scope, team_id) from X-Darwin-Scope/X-Darwin-Team headers or query params."""
    s = request.headers.get("x-darwin-scope") or request.query_params.get("scope") or ""
    t = request.headers.get("x-darwin-team") or request.query_params.get("team_id") or ""
    return (s.strip().lower() or None), (t.strip() or None)

def _is_external_d8_request(request: Request) -> bool:
    if any(bool((request.headers.get(h) or "").strip()) for h in _D8_PROXY_HEADERS): return True
    host = (getattr(getattr(request, "client", None), "host", None) or "").strip()
    if not host: return True
    if host == "testclient": return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.version == 6 and ip.ipv4_mapped is not None: ip = ip.ipv4_mapped
        nets = _INTERNAL_V4 if ip.version == 4 else _INTERNAL_V6
        return not any(ip in net for net in nets)
    except ValueError: return True

async def _renew_if_valid_path(request: Request, claims: object, mode: str) -> None:
    path_eid = (getattr(request, "path_params", None) or {}).get("event_id")
    if not path_eid or getattr(claims, "event_id", None) != path_eid: return
    if (port := get_task_token_port()) is None or not (tok := extract_task_token(request.headers)): return
    try: await port.renew(tok)
    except Exception as exc:
        logger.warning("Task token TTL renewal failed (%s)", type(exc).__name__)
        if mode == "enforce": raise HTTPException(status_code=503, detail="service-unavailable") from exc

async def resolve_d8_optional_caller(request: Request, *, allow_degraded_read: bool = False) -> PrincipalContext | None:
    """D8 dual-mode guard: task-token / headerless sidecar pass-through vs authenticated RBAC."""
    mode, is_ext, res_status = get_task_token_mode(), _is_external_d8_request(request), "off"
    if mode != "off":
        res = await resolve_task_caller(request.headers, get_task_token_port(), mode, is_external=is_ext)
        res_status = res.status
        if res.status == "verified" and res.principal is not None:
            if (st := getattr(request, "state", None)) is not None: st.task_token_claims = res.claims
            await _renew_if_valid_path(request, res.claims, mode)
            return res.principal
        if res.status == "invalid": raise HTTPException(status_code=401, detail=res.detail or "Invalid task token")
        if res.status == "redis_unavailable" and mode == "enforce": raise HTTPException(status_code=503, detail="service-unavailable")
    if not any(bool((request.headers.get(h) or "").strip()) for h in _D8_AUTH_HEADERS):
        if mode == "enforce": raise HTTPException(status_code=401, detail="Task token required")
        if auth.is_auth_enabled():
            if is_ext: logger.warning("[Audit] Rejected external headerless D8 request: %s %s", request.method, request.url.path); raise HTTPException(status_code=401, detail="Authentication required")
            if mode == "audit" and res_status == "missing_audit":
                scope = getattr(request, "scope", None)
                route_key = getattr(scope.get("route") if isinstance(scope, dict) else None, "path", None) or request.url.path
                record_task_token_missing(route_key)
                if (tp := get_task_token_port()) is not None and callable(getattr(tp, "record_missing_token", None)):
                    try: await tp.record_missing_token(route_key if route_key in get_task_token_missing_counts() else "_other")
                    except Exception: pass
                logger.warning("[Audit] Missing X-Darwin-Task-Token on D8 callback: %s %s", request.method, request.url.path)
            else: logger.info("[Audit] D8 unauthenticated callback: %s %s", request.method, request.url.path)
        return None
    user = auth.get_user_from_request(request)
    if auth.is_auth_enabled() and not getattr(user, "email", None): raise HTTPException(status_code=401, detail="Authentication required")
    bg = has_stateless_admin(user)
    if is_iam_enabled() and auth.is_auth_enabled():
        principal = await resolve_principal_from_user(user)
        if getattr(principal, "iam_degraded", False) and not allow_degraded_read and not bg: raise HTTPException(status_code=503, detail="iam_unavailable")
        return principal
    return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=not auth.is_auth_enabled() or bg, break_glass_eligible=bg)
