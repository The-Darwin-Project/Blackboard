# BlackBoard/src/iam/authz_identity.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: Implements 6-column Matrix identity resolution + stateless authN-only require_authenticated_if_enabled (zero Redis/PG calls; is_platform_admin reflects OBS_ADMIN_GROUPS / auth-off only).
"""IAM principal identity resolution and auth-aware authentication dependencies."""
from __future__ import annotations

import logging

from fastapi import HTTPException, Request

from src import auth
from src.iam.models import PrincipalContext
from src.iam.runtime import get_iam_cache, is_iam_enabled

logger = logging.getLogger("darwin.iam.authz_identity")


def _lower_set(values: object) -> frozenset[str]:
    return frozenset(str(v).strip().lower() for v in (values or ()) if str(v).strip())


def has_stateless_admin(user: object) -> bool:
    """True when user's JWT roles intersect OBS_ADMIN_GROUPS."""
    obs = _lower_set(getattr(auth, "OBS_ADMIN_GROUPS", ()))
    roles = _lower_set(getattr(user, "roles", ()))
    return bool(obs and not obs.isdisjoint(roles))


def has_stateless_approver(user: object) -> bool:
    """True when user's JWT roles intersect OBS_ADMIN_GROUPS or APPROVER_GROUPS."""
    allowed = _lower_set(getattr(auth, "OBS_ADMIN_GROUPS", ())) | _lower_set(getattr(auth, "APPROVER_GROUPS", ()))
    roles = _lower_set(getattr(user, "roles", ()))
    return bool(allowed and not allowed.isdisjoint(roles))


async def resolve_principal_from_user(user: auth.UserContext) -> PrincipalContext:
    """Resolve UserContext into PrincipalContext according to the 6-column Matrix."""
    auth_on = auth.is_auth_enabled()
    if not auth_on:
        return PrincipalContext.from_user(
            user, resolution="stateless", is_platform_admin=True, iam_degraded=False, break_glass_eligible=True,
        )
    if not getattr(user, "email", None):
        return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=False)
    break_glass = has_stateless_admin(user)
    if not is_iam_enabled():
        return PrincipalContext.from_user(
            user, resolution="stateless", is_platform_admin=break_glass, break_glass_eligible=break_glass,
        )
    cache = get_iam_cache()
    if cache is None:
        return PrincipalContext.from_user(
            user, resolution="degraded", iam_degraded=True, break_glass_eligible=break_glass,
        )
    try:
        return await cache.resolve(user)
    except Exception as exc:
        logger.warning("IAM principal resolution degraded (%s): %s", type(exc).__name__, exc)
        return PrincipalContext.from_user(
            user, resolution="degraded", iam_degraded=True, break_glass_eligible=break_glass,
        )


async def resolve_principal(request: Request) -> PrincipalContext:
    """FastAPI Depends() resolving caller identity into PrincipalContext."""
    user = auth.get_user_from_request(request)
    return await resolve_principal_from_user(user)


async def require_authenticated_if_enabled(request: Request) -> PrincipalContext:
    """Stateless authN-only gate (zero Redis/PG calls); enforces 401 when auth is enabled.
    is_platform_admin reflects stateless OBS_ADMIN_GROUPS / auth-off only (not DB grants).
    """
    user = auth.get_user_from_request(request)
    if auth.is_auth_enabled() and not getattr(user, "email", None):
        raise HTTPException(status_code=401, detail="Authentication required")
    return PrincipalContext.from_user(
        user,
        resolution="stateless",
        is_platform_admin=not auth.is_auth_enabled() or has_stateless_admin(user),
        break_glass_eligible=has_stateless_admin(user),
    )
