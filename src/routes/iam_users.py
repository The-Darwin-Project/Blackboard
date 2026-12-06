# BlackBoard/src/routes/iam_users.py
# @ai-rules:
# 1. [Constraint]: <= 100L; user directory, platform-admin toggle (409 idp_managed, guardrails), and bust-cache; exports iam_router.
"""IAM user administration routes and combined iam_router assembly."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from src.iam.authz_privilege import require_iam_enabled, require_platform_admin, require_platform_admin_if_enabled
from src.iam.models import IAMError, PrincipalContext, normalize_email
from src.iam.runtime import get_iam_cache
from src.routes.iam_bindings import bindings_router
from src.routes.iam_inbox import inbox_router
from src.routes.iam_me import me_router
from src.routes.iam_onboarding import onboarding_router
from src.routes.iam_schemas import PlatformAdminPatchRequest, active_repo_or_503, raise_iam_http, serialize_record
from src.routes.iam_team_members import team_members_router
from src.routes.iam_teams import teams_router

users_router = APIRouter(prefix="/api/iam/users", tags=["iam"])


@users_router.get("")
async def list_users(
    limit: int = Query(default=200, ge=1, le=500),
    _principal: PrincipalContext = Depends(require_platform_admin),
) -> list[dict[str, Any]]:
    """List IAM users with team memberships (Platform Admin only)."""
    repo = active_repo_or_503()
    try:
        return [serialize_record(u) for u in await repo.list_users(limit=limit)]
    except IAMError as exc:
        raise_iam_http(exc)


@users_router.patch("/{email}/platform-admin")
async def patch_platform_admin(
    email: str,
    body: PlatformAdminPatchRequest,
    force: bool = Query(default=False),
    principal: PrincipalContext = Depends(require_platform_admin),
) -> dict[str, Any]:
    """Toggle manual platform-admin status (409 idp_managed; 400 on self-demote/last-admin)."""
    is_admin = body.is_platform_admin if body.is_platform_admin is not None else body.is_admin
    if is_admin is None:
        raise HTTPException(status_code=422, detail="is_platform_admin boolean is required")
    repo = active_repo_or_503()
    try:
        rec = await repo.set_platform_admin(
            target_email=email, is_admin=is_admin, actor_email=principal.email or "", force=force,
        )
    except IAMError as exc:
        raise_iam_http(exc)
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_user(email)
    return serialize_record(rec)


@users_router.post("/{email}/bust-cache")
async def bust_user_cache(
    email: str,
    _principal: PrincipalContext = Depends(require_platform_admin_if_enabled),
    _: None = Depends(require_iam_enabled),
) -> dict[str, str]:
    """Invalidate L1 authz cache for a single user (Platform Admin, or OBS_ADMIN_GROUPS break-glass)."""
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_user(email)
    norm = normalize_email(email)
    return {"status": "invalidated", "busted": norm or email, "email": norm or email}


iam_router = APIRouter()
iam_router.include_router(me_router)
iam_router.include_router(onboarding_router)
iam_router.include_router(inbox_router)
iam_router.include_router(teams_router)
iam_router.include_router(team_members_router)
iam_router.include_router(bindings_router)
iam_router.include_router(users_router)
