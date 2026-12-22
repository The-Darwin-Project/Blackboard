# BlackBoard/src/routes/iam_team_members.py
# @ai-rules:
# 1. [Constraint]: <= 100L; team_admin manages viewer|member|maintainer, only platform_admin manages team_admin.
# 2. [Constraint]: IdP rows allow >=member promotion keeping source='idp'; viewer or DELETE raises 409 idp_managed.
"""IAM team membership list, upsert, and delete routes."""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from src.iam.authz_privilege import require_iam_enabled, require_onboarded_any_admin
from src.iam.models import IAMError, PrincipalContext, normalize_email
from src.iam.runtime import get_iam_cache
from src.routes.iam_schemas import MembershipUpsertRequest, active_repo_or_503, raise_iam_http, serialize_record
team_members_router = APIRouter(prefix="/api/iam/teams", tags=["iam"])
def _check_team_scope(principal: PrincipalContext, slug: str, *, requested_role: str | None = None) -> None:
    if principal.is_platform_admin is True:
        return
    if slug not in principal.managed_team_slugs():
        raise HTTPException(status_code=403, detail="Not a team_admin for this team")
    if requested_role == "team_admin":
        raise HTTPException(status_code=403, detail="Only platform_admin may grant team_admin")
@team_members_router.get("/{slug}/members")
async def list_team_members(
    slug: str,
    principal: PrincipalContext = Depends(require_onboarded_any_admin),
    _: None = Depends(require_iam_enabled),
) -> list[dict[str, Any]]:
    """List memberships for a team (Platform Admin or team's own team_admin)."""
    if principal.iam_degraded:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    _check_team_scope(principal, slug)
    repo = active_repo_or_503()
    try:
        return [serialize_record(m) for m in await repo.list_team_members(slug)]
    except IAMError as exc:
        raise_iam_http(exc)
@team_members_router.put("/{slug}/members/{email}")
async def upsert_team_member(
    slug: str,
    email: str,
    body: MembershipUpsertRequest,
    principal: PrincipalContext = Depends(require_onboarded_any_admin),
    _: None = Depends(require_iam_enabled),
) -> dict[str, Any]:
    """Upsert team member role; preserves source='idp' on >=member promo, 409 idp_managed on viewer."""
    norm = normalize_email(email)
    if not norm or len(norm) > 254 or "@" not in norm or norm.startswith("@") or norm.endswith("@") or any(c.isspace() for c in norm):
        raise HTTPException(status_code=400, detail="Invalid email format")
    if principal.iam_degraded:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    _check_team_scope(principal, slug, requested_role=body.role)
    repo = active_repo_or_503()
    try:
        if await repo.get_team(slug) is None:
            raise HTTPException(status_code=404, detail=f"Team not found: {slug}")
        if await repo.fetch_principal(norm) is None:
            await repo.upsert_jit_user(email=norm, touch_last_seen=False)
        if principal.is_platform_admin is not True:
            cur = next((m for m in await repo.list_team_members(slug) if m.user_email == norm), None)
            if cur is not None and cur.role == "team_admin":
                raise HTTPException(status_code=403, detail="Only platform_admin may modify a team_admin")
        rec = await repo.upsert_membership(
            team_slug=slug, user_email=email, role=body.role,
            source="manual", actor_email=principal.email or "",
        )
    except IAMError as exc:
        raise_iam_http(exc)
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_user(email)
    return serialize_record(rec)
@team_members_router.delete("/{slug}/members/{email}")
async def delete_team_member(
    slug: str,
    email: str,
    force: bool = Query(default=False),
    principal: PrincipalContext = Depends(require_onboarded_any_admin),
    _: None = Depends(require_iam_enabled),
) -> dict[str, str]:
    """Remove non-IdP membership; returns 409 idp_managed on source='idp' rows."""
    if len(email) > 254 or "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email format")
    if force and principal.is_platform_admin is not True:
        raise HTTPException(status_code=403, detail="Only platform_admin may use force")
    if principal.iam_degraded:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    _check_team_scope(principal, slug)
    repo = active_repo_or_503()
    norm = normalize_email(email)
    try:
        if principal.is_platform_admin is not True:
            cur = next((m for m in await repo.list_team_members(slug) if m.user_email == norm), None)
            if cur is not None and cur.role == "team_admin":
                raise HTTPException(status_code=403, detail="Only platform_admin may remove a team_admin")
        await repo.remove_membership(team_slug=slug, user_email=email, actor_email=principal.email or "", force=force)
    except IAMError as exc:
        raise_iam_http(exc)
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_user(email)
    return {"status": "removed", "removed": norm or email, "team_slug": slug, "user_email": norm or email}
