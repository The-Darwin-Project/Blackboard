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
from src.iam.models import PrincipalContext
from src.iam.runtime import is_iam_enabled

logger = logging.getLogger("darwin.iam.authz_tenant_deps")
_D8_AUTH_HEADERS = ("authorization", "x-bff-token", "x-forwarded-email")
_D8_PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "forwarded")
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


async def require_tenant_read(request: Request) -> PrincipalContext:
    """Enforce 401 + fail-closed 503 iam_unavailable (with OBS_ADMIN_GROUPS break-glass) for tenant reads."""
    user = auth.get_user_from_request(request)
    if auth.is_auth_enabled() and not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    bg = has_stateless_admin(user)
    if is_iam_enabled() and auth.is_auth_enabled():
        principal = await resolve_principal_from_user(user)
        if getattr(principal, "iam_degraded", False) and not bg:
            raise HTTPException(status_code=503, detail="iam_unavailable")
        if is_onboarding_enforced():
            assert_onboarded(principal, stateless_break_glass=bg)
        return principal
    return PrincipalContext.from_user(
        user,
        resolution="stateless",
        is_platform_admin=not auth.is_auth_enabled() or bg,
        break_glass_eligible=bg,
    )


def extract_requested_scope(request: Request) -> tuple[str | None, str | None]:
    """Read requested (scope, team_id) from X-Darwin-Scope/X-Darwin-Team headers or query params."""
    scope_raw = request.headers.get("x-darwin-scope") or request.query_params.get("scope") or ""
    team_raw = request.headers.get("x-darwin-team") or request.query_params.get("team_id") or ""
    scope = scope_raw.strip().lower() or None
    team = team_raw.strip() or None
    return scope, team


def _is_external_d8_request(request: Request) -> bool:
    if any(bool((request.headers.get(h) or "").strip()) for h in _D8_PROXY_HEADERS):
        return True
    host = (getattr(getattr(request, "client", None), "host", None) or "").strip()
    if not host:
        return True
    if host == "testclient":
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_loopback or ip.is_private or (ip.version == 4 and ip in _CGNAT_NET))
    except ValueError:
        return True


async def resolve_d8_optional_caller(
    request: Request,
    *,
    allow_degraded_read: bool = False,
) -> PrincipalContext | None:
    """D8 dual-mode guard: headerless internal sidecar pass-through vs authenticated RBAC (no 403 onboarding)."""
    has_auth_header = any(bool((request.headers.get(h) or "").strip()) for h in _D8_AUTH_HEADERS)
    if not has_auth_header:
        if auth.is_auth_enabled():
            if _is_external_d8_request(request):
                logger.warning("[Audit] Rejected external headerless D8 request: %s %s", request.method, request.url.path)
                raise HTTPException(status_code=401, detail="Authentication required")
            logger.info("[Audit] D8 unauthenticated callback: %s %s", request.method, request.url.path)
        return None
    user = auth.get_user_from_request(request)
    if auth.is_auth_enabled() and not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    bg = has_stateless_admin(user)
    if is_iam_enabled() and auth.is_auth_enabled():
        principal = await resolve_principal_from_user(user)
        if getattr(principal, "iam_degraded", False) and not allow_degraded_read and not bg:
            raise HTTPException(status_code=503, detail="iam_unavailable")
        return principal
    return PrincipalContext.from_user(
        user,
        resolution="stateless",
        is_platform_admin=not auth.is_auth_enabled() or bg,
        break_glass_eligible=bg,
    )
