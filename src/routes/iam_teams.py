# BlackBoard/src/routes/iam_teams.py
# @ai-rules:
# 1. [Constraint]: <= 100L; team CRUD routes calling set_extra_lookup_groups() BEFORE request_refresh().
# 2. [Pattern]: Team mutations require Platform Admin and trigger invalidate_global() when idp_groups change; non-admin list redacts idp_groups.
"""IAM team listing, creation, and update routes."""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from src.iam.authz_identity import resolve_principal
from src.iam.authz_privilege import require_iam_enabled, require_platform_admin
from src.iam.bootstrap import collect_extra_lookup_groups
from src.iam.models import IAMError, PrincipalContext
from src.iam.runtime import get_iam_cache, get_ocp_group_gate
from src.routes.iam_schemas import (
    TeamCreateRequest, TeamUpdateRequest, active_repo_or_503, raise_iam_http, serialize_record,
)
teams_router = APIRouter(prefix="/api/iam/teams", tags=["iam"])
async def _sync_group_lookup(repo: Any) -> None:
    gate = get_ocp_group_gate()
    if gate is not None:
        gate.set_extra_lookup_groups(collect_extra_lookup_groups(await repo.list_teams()))
        gate.request_refresh()
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_global()
@teams_router.get("")
async def list_teams(
    principal: PrincipalContext = Depends(resolve_principal),
    _: None = Depends(require_iam_enabled),
) -> list[dict[str, Any]]:
    """List IAM teams (idp_groups redacted to [] unless platform_admin or team_admin of that team)."""
    if not principal.email:
        raise HTTPException(status_code=401, detail="Authentication required")
    if principal.iam_degraded:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    repo = active_repo_or_503()
    is_pa, managed = principal.is_platform_admin is True, set(principal.managed_team_slugs())
    try:
        rows = []
        for t in await repo.list_teams():
            d = serialize_record(t)
            if not is_pa and t.slug not in managed: d["idp_groups"] = []
            rows.append(d)
        return rows
    except IAMError as exc:
        raise_iam_http(exc)
@teams_router.post("", status_code=201)
async def create_team(body: TeamCreateRequest, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    """Create a team, sync OCP lookup groups before refresh, and invalidate global L1."""
    repo = active_repo_or_503()
    try:
        rec = await repo.create_team(slug=body.slug, name=body.name, description=body.description, idp_groups=body.idp_groups, actor_email=principal.email or "")
        await _sync_group_lookup(repo)
        return serialize_record(rec)
    except IAMError as exc:
        raise_iam_http(exc)
@teams_router.patch("/{slug}")
async def update_team(slug: str, body: TeamUpdateRequest, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    """Update team metadata / IdP groups; triggers lookup sync & global L1 invalidation on idp_groups change."""
    repo = active_repo_or_503()
    try:
        rec = await repo.update_team(slug=slug, name=body.name, description=body.description, idp_groups=body.idp_groups, actor_email=principal.email or "")
        if body.idp_groups is not None: await _sync_group_lookup(repo)
        return serialize_record(rec)
    except IAMError as exc:
        raise_iam_http(exc)
@teams_router.delete("/{slug}")
async def delete_team(slug: str, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    repo = active_repo_or_503()
    try:
        await repo.delete_team(slug, principal.email or "system")
        await _sync_group_lookup(repo)
        return {"status": "deleted", "deleted": slug}
    except IAMError as exc:
        raise_iam_http(exc)
