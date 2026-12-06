# BlackBoard/src/iam/authz_privilege.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: 6-column Matrix privilege guards -- Privilege-First onboarding gate, C6-L2/L3 'is True' MagicMock safety.
"""IAM authorization privilege FastAPI dependencies implementing the 6-column Matrix."""
from __future__ import annotations
from fastapi import HTTPException, Request
from src import auth
from src.iam.authz_identity import has_stateless_admin, resolve_principal, resolve_principal_from_user
from src.iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from src.iam.models import PrincipalContext
from src.iam.runtime import is_iam_enabled

def is_effective_iam_active() -> bool:
    """IAM CRUD & UI are active only when BOTH IAM_ENABLED and auth are enabled."""
    return is_iam_enabled() and auth.is_auth_enabled()

async def require_iam_enabled() -> None:
    """Gate IAM CRUD routes: return 503 iam_disabled whenever IAM or auth is off."""
    if not is_effective_iam_active():
        raise HTTPException(status_code=503, detail="iam_disabled")

async def require_platform_admin(request: Request) -> PrincipalContext:
    """Require IAM active + Platform Admin (and onboarded when IAM_ENFORCE_ONBOARDING=true)."""
    await require_iam_enabled()
    principal = await resolve_principal(request)
    if not principal.email:
        raise HTTPException(status_code=401, detail="Authentication required")
    if principal.iam_degraded:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    if getattr(principal, "is_platform_admin", False) is True:
        if is_onboarding_enforced(): assert_onboarded(principal)
        return principal
    raise HTTPException(status_code=403, detail="Platform admin privileges required")

async def require_any_admin(request: Request) -> PrincipalContext:
    """Allow Platform Admins or Team Admins (supports degraded /health & disabled /inbox/count)."""
    principal = await resolve_principal(request)
    if auth.is_auth_enabled() and not principal.email:
        raise HTTPException(status_code=401, detail="Authentication required")
    if not is_effective_iam_active():
        if not auth.is_auth_enabled() or has_stateless_admin(principal): return principal
        raise HTTPException(status_code=403, detail="Admin privileges required")
    if getattr(principal, "is_platform_admin", False) is True or bool(principal.managed_team_slugs()):
        return principal
    if principal.iam_degraded and (principal.break_glass_eligible or has_stateless_admin(principal)):
        return principal
    raise HTTPException(status_code=403, detail="Admin privileges required")

async def require_onboarded_any_admin(request: Request) -> PrincipalContext:
    """Privilege-first admin guard enforcing onboarding for team/inbox CRUD routes."""
    principal = await require_any_admin(request)
    if is_onboarding_enforced():
        assert_onboarded(principal, stateless_break_glass=has_stateless_admin(principal))
    return principal

async def require_platform_admin_if_enabled(request: Request) -> PrincipalContext:
    """Gate /queue/admin/* & bust-cache: open when auth off, else platform_admin or OBS_ADMIN_GROUPS (+ onboarding)."""
    user = auth.get_user_from_request(request)
    if not auth.is_auth_enabled():
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=True, iam_degraded=False, break_glass_eligible=True)
    if not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    bg = has_stateless_admin(user)
    if is_onboarding_enforced():
        principal = await resolve_principal_from_user(user)
        if getattr(principal, "is_platform_admin", False) is True or bg:
            assert_onboarded(principal, stateless_break_glass=bg)
            return principal
        if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
        raise HTTPException(status_code=403, detail="Platform admin privileges required")
    if bg:
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=True, break_glass_eligible=True)
    principal = await resolve_principal_from_user(user)
    if getattr(principal, "is_platform_admin", False) is True:
        return principal
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    raise HTTPException(status_code=403, detail="Platform admin privileges required")
