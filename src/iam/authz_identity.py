# BlackBoard/src/iam/authz_identity.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: 6-column Matrix resolution, surface-gated stateless break-glass, and require_onboarded_mutation.
"""IAM principal identity resolution and auth-aware authentication dependencies."""
from __future__ import annotations
import logging
from fastapi import HTTPException, Request
from src import auth
from src.iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from src.iam.models import PrincipalContext
from src.iam.runtime import get_iam_cache, is_iam_enabled
logger = logging.getLogger("darwin.iam.authz_identity")

def _lower_set(values: object) -> frozenset[str]:
    return frozenset(str(v).strip().lower() for v in (values or ()) if str(v).strip())

def has_stateless_admin(user: object) -> bool:
    if getattr(user, "source", "dashboard") != "dashboard": return False
    obs = _lower_set(getattr(auth, "OBS_ADMIN_GROUPS", ()))
    return bool(obs and not obs.isdisjoint(_lower_set(getattr(user, "roles", ()))))

def has_stateless_approver(user: object) -> bool:
    if getattr(user, "source", "dashboard") != "dashboard": return False
    allowed = _lower_set(getattr(auth, "OBS_ADMIN_GROUPS", ())) | _lower_set(getattr(auth, "APPROVER_GROUPS", ()))
    return bool(allowed and not allowed.isdisjoint(_lower_set(getattr(user, "roles", ()))))

async def resolve_principal_from_user(user: auth.UserContext) -> PrincipalContext:
    """Resolve UserContext into PrincipalContext according to the 6-column Matrix."""
    if not auth.is_auth_enabled():
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=True, iam_degraded=False, break_glass_eligible=True)
    if not getattr(user, "email", None):
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=False)
    break_glass = has_stateless_admin(user)
    if not is_iam_enabled():
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=break_glass, break_glass_eligible=break_glass)
    cache = get_iam_cache()
    if cache is None:
        return PrincipalContext.from_user(user, resolution="degraded", iam_degraded=True, break_glass_eligible=break_glass)
    try:
        return await cache.resolve(user)
    except Exception as exc:
        logger.warning("IAM principal resolution degraded (%s): %s", type(exc).__name__, exc)
        return PrincipalContext.from_user(user, resolution="degraded", iam_degraded=True, break_glass_eligible=break_glass)

async def resolve_principal(request: Request) -> PrincipalContext:
    """FastAPI Depends() resolving caller identity into PrincipalContext."""
    return await resolve_principal_from_user(auth.get_user_from_request(request))

async def require_authenticated_if_enabled(request: Request) -> PrincipalContext:
    """Enforce 401 when auth enabled; resolve PrincipalContext whenever IAM+auth active (D7 allows degraded reads)."""
    user = auth.get_user_from_request(request)
    if auth.is_auth_enabled() and not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    if is_iam_enabled() and auth.is_auth_enabled():
        principal = await resolve_principal_from_user(user)
        if is_onboarding_enforced():
            assert_onboarded(principal, allow_degraded_read=True)
        return principal
    bg = has_stateless_admin(user)
    return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=not auth.is_auth_enabled() or bg, break_glass_eligible=bg)

async def require_onboarded_mutation(request: Request) -> PrincipalContext:
    """Enforce 401 + IAM/onboarding (with OBS_ADMIN_GROUPS break-glass on PG outage) for user mutations."""
    user = auth.get_user_from_request(request)
    if not auth.is_auth_enabled():
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=True, iam_degraded=False, break_glass_eligible=True)
    if not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    bg = has_stateless_admin(user)
    if is_iam_enabled():
        principal = await resolve_principal_from_user(user)
        if is_onboarding_enforced():
            assert_onboarded(principal, stateless_break_glass=bg)
        elif getattr(principal, "iam_degraded", False) and not bg:
            raise HTTPException(status_code=503, detail="iam_unavailable")
        return principal
    return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=bg, break_glass_eligible=bg)
