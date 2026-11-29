# BlackBoard/src/routes/iam_inbox.py
# @ai-rules:
# 1. [Constraint]: <= 100L; join-request & assistance-request CRUD with 409 cap and requester-only cache bust.
# 2. [Constraint]: Join requests NEVER call invalidate_global(); decision busts only requester_email.
"""IAM inbox routes for team join requests and onboarding assistance requests."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.iam.authz_identity import resolve_principal
from src.iam.authz_privilege import require_any_admin, require_iam_enabled, require_platform_admin
from src.iam.models import IAMError, PrincipalContext
from src.iam.runtime import get_iam_cache
from src.routes.iam_schemas import (
    AssistanceRequestCreate, AssistanceResolveRequest, JoinDecisionRequest,
    JoinRequestCreate, active_repo_or_503, raise_iam_http, serialize_record,
)

inbox_router = APIRouter(prefix="/api/iam", tags=["iam"])


@inbox_router.get("/inbox")
async def list_inbox(principal: PrincipalContext = Depends(require_any_admin), _: None = Depends(require_iam_enabled)) -> dict[str, list[dict[str, Any]]]:
    """List pending join requests (scoped to admin's teams) and assistance requests (platform admin)."""
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    repo, is_pa = active_repo_or_503(), principal.is_platform_admin is True
    try:
        joins = await repo.list_join_requests(status="pending", team_slugs=None if is_pa else principal.managed_team_slugs())
        assists = await repo.list_assistance_requests(status="pending") if is_pa else []
        return {"join_requests": [serialize_record(j) for j in joins], "assistance_requests": [serialize_record(a) for a in assists]}
    except IAMError as exc: raise_iam_http(exc)


@inbox_router.post("/join-requests", status_code=201)
async def create_join_request(body: JoinRequestCreate, principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled)) -> dict[str, Any]:
    """Submit a pending team join request (409 if pending duplicate exists)."""
    if not principal.email: raise HTTPException(status_code=401, detail="Authentication required")
    repo = active_repo_or_503()
    try:
        rec = await repo.create_join_request(team_slug=body.team_slug, requester_email=principal.email, requested_role=body.requested_role, message=body.message)
        return serialize_record(rec)
    except IAMError as exc: raise_iam_http(exc)


@inbox_router.post("/join-requests/{request_id}/decision")
async def decide_join_request(
    request_id: str,
    body: JoinDecisionRequest,
    principal: PrincipalContext = Depends(require_any_admin),
    _: None = Depends(require_iam_enabled),
) -> dict[str, Any]:
    """Approve or reject a join request; busts only requester's authz cache."""
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    repo = active_repo_or_503()
    try:
        if principal.is_platform_admin is not True:
            pending = await repo.list_join_requests(status="pending")
            target = next((r for r in pending if r.id == request_id), None)
            if target is not None and target.team_slug not in principal.managed_team_slugs():
                raise HTTPException(status_code=403, detail="Not a team_admin for target team")
        rec = await repo.decide_join_request(request_id=request_id, approve=body.approve, actor_email=principal.email or "", role=body.role)
    except IAMError as exc: raise_iam_http(exc)
    if body.approve and (cache := get_iam_cache()) is not None: await cache.invalidate_user(rec.requester_email)
    return serialize_record(rec)


@inbox_router.post("/assistance-request", status_code=201)
async def create_assistance_request(body: AssistanceRequestCreate, principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled)) -> dict[str, Any]:
    """Submit an onboarding assistance request (409 if pending request exists)."""
    if not principal.email: raise HTTPException(status_code=401, detail="Authentication required")
    repo = active_repo_or_503()
    try: return serialize_record(await repo.create_assistance_request(requester_email=principal.email, message=body.message))
    except IAMError as exc: raise_iam_http(exc)


@inbox_router.post("/assistance-requests/{request_id}/resolve")
async def resolve_assistance_request(request_id: str, body: AssistanceResolveRequest, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    """Resolve an assistance request (Platform Admin only) and optionally pre-assign a team."""
    repo = active_repo_or_503()
    try:
        rec = await repo.resolve_assistance_request(request_id=request_id, actor_email=principal.email or "", assigned_team_slug=body.assigned_team_slug, role=body.role)
    except IAMError as exc: raise_iam_http(exc)
    if body.assigned_team_slug and (cache := get_iam_cache()) is not None: await cache.invalidate_user(rec.requester_email)
    return serialize_record(rec)
