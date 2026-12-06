# BlackBoard/src/routes/iam_inbox.py
# @ai-rules:
# 1. [Constraint]: <= 100L; join-request & assistance-request CRUD with 409 cap and requester-only cache bust.
# 2. [Constraint]: Join requests NEVER call invalidate_global(); decision busts only requester_email.
"""IAM inbox routes for team join requests and onboarding assistance requests."""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from src.iam.authz_identity import resolve_principal
from src.iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from src.iam.authz_privilege import require_iam_enabled, require_onboarded_any_admin, require_platform_admin
from src.iam.models import AdminGuardrailError, IAMError, PrincipalContext
from src.iam.request_decisions import create_assistance_with_notify, create_join_with_notify, decide_join_request_use_case, resolve_assistance_use_case
from src.iam.runtime import get_iam_cache, get_iam_notifier
from src.routes.iam_schemas import (
    AssistanceRequestCreate, AssistanceResolveRequest, JoinDecisionRequest,
    JoinRequestCreate, active_repo_or_503, raise_iam_http, serialize_record,
)
inbox_router = APIRouter(prefix="/api/iam", tags=["iam"])

@inbox_router.get("/inbox")
async def list_inbox(principal: PrincipalContext = Depends(require_onboarded_any_admin), _: None = Depends(require_iam_enabled)) -> dict[str, list[dict[str, Any]]]:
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
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    if is_onboarding_enforced(): assert_onboarded(principal)
    repo = active_repo_or_503()
    try:
        rec = await create_join_with_notify(repo=repo, notifier=get_iam_notifier(), principal=principal, team_slug=body.team_slug, requested_role=body.requested_role, message=body.message)
        return serialize_record(rec)
    except IAMError as exc: raise_iam_http(exc)

@inbox_router.post("/join-requests/{request_id}/decision")
async def decide_join_request(
    request_id: str, body: JoinDecisionRequest,
    principal: PrincipalContext = Depends(require_onboarded_any_admin), _: None = Depends(require_iam_enabled),
) -> dict[str, Any]:
    """Approve or reject a join request; busts only requester's authz cache."""
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    repo = active_repo_or_503()
    try:
        outcome = await decide_join_request_use_case(repo=repo, cache=get_iam_cache(), notifier=get_iam_notifier(), actor=principal, request_id=request_id, approve=body.approve, role=body.role)
        if outcome.already_decided: raise AdminGuardrailError("Request already decided")
        return serialize_record(outcome.record)
    except IAMError as exc: raise_iam_http(exc)

@inbox_router.post("/assistance-request", status_code=201)
async def create_assistance_request(body: AssistanceRequestCreate, principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled)) -> dict[str, Any]:
    """Submit an onboarding assistance request (409 if pending request exists)."""
    if not principal.email: raise HTTPException(status_code=401, detail="Authentication required")
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    if is_onboarding_enforced(): assert_onboarded(principal)
    repo = active_repo_or_503()
    try: return serialize_record(await create_assistance_with_notify(repo=repo, notifier=get_iam_notifier(), principal=principal, message=body.message))
    except IAMError as exc: raise_iam_http(exc)

@inbox_router.post("/assistance-requests/{request_id}/resolve")
async def resolve_assistance_request(request_id: str, body: AssistanceResolveRequest, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    """Resolve an assistance request (Platform Admin only) and optionally pre-assign a team."""
    repo = active_repo_or_503()
    try:
        outcome = await resolve_assistance_use_case(repo=repo, cache=get_iam_cache(), notifier=get_iam_notifier(), actor=principal, request_id=request_id, assigned_team_slug=body.assigned_team_slug, role=body.role)
        if outcome.already_decided: raise AdminGuardrailError("Request already decided")
        return serialize_record(outcome.record)
    except IAMError as exc: raise_iam_http(exc)
