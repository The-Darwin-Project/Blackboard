# BlackBoard/src/routes/iam_onboarding.py
# @ai-rules:
# 1. [Constraint]: <= 100L; serves GET /api/iam/me/requests, POST /api/iam/onboarding, PATCH /api/iam/me/preferences.
# 2. [Pattern]: Unconditional 401/503 across all 3 routes; PATCH /me/preferences enforces dual-timestamp onboarding even when enforcement off.
"""HTTP endpoints for user onboarding submission, profile preferences, and pending requests."""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from src.iam.authz_identity import resolve_principal
from src.iam.authz_privilege import require_iam_enabled
from src.iam.models import IAMError, PrincipalContext
from src.iam.onboarding import submit_user_onboarding, update_user_preferences
from src.iam.onboarding_models import OnboardingInput, PreferencesInput
from src.iam.runtime import get_iam_cache, get_iam_notifier
from src.routes.iam_onboarding_schemas import OnboardingSubmitRequest, PreferencesPatchRequest
from src.routes.iam_schemas import active_repo_or_503, raise_iam_http, serialize_record

onboarding_router = APIRouter(prefix="/api/iam", tags=["iam"])

def _require_ready_user(principal: PrincipalContext) -> str:
    if not principal.email: raise HTTPException(status_code=401, detail="Authentication required")
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    return principal.email

@onboarding_router.get("/me/requests")
async def list_my_pending_requests(
    principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled),
) -> dict[str, list[dict[str, Any]]]:
    """List the caller's pending join and assistance requests."""
    email, repo = _require_ready_user(principal), active_repo_or_503()
    try:
        joins, assists = await repo.list_user_requests(email)
        return {"join_requests": [serialize_record(j) for j in joins], "assistance_requests": [serialize_record(a) for a in assists]}
    except IAMError as exc: raise_iam_http(exc)

@onboarding_router.post("/onboarding")
async def post_onboarding(
    body: OnboardingSubmitRequest,
    principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled),
) -> dict[str, Any]:
    """Complete user onboarding, commit preferences/requests, and fan out Slack admin cards."""
    _require_ready_user(principal)
    repo = active_repo_or_503()
    data = OnboardingInput(
        display_name=body.display_name, github_username=body.github_username, gitlab_username=body.gitlab_username,
        default_view=body.default_view, default_scope=body.default_scope, join_team_slugs=tuple(body.join_team_slugs),
        request_assistance=body.request_assistance, assistance_message=body.assistance_message,
        ai_governance_ack=body.ai_governance_ack, surface="web",
    )
    try:
        res = await submit_user_onboarding(repo=repo, cache=get_iam_cache(), notifier=get_iam_notifier(), principal=principal, data=data)
    except IAMError as exc: raise_iam_http(exc)
    return {
        "user": serialize_record(res.user),
        "created_join_requests": [serialize_record(r) for r in res.created_join_requests],
        "created_assistance_request": serialize_record(res.created_assistance_request) if res.created_assistance_request else None,
    }

@onboarding_router.patch("/me/preferences")
async def patch_my_preferences(
    body: PreferencesPatchRequest,
    principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled),
) -> dict[str, Any]:
    """Update profile preferences (requires completed onboarding + AI governance ack)."""
    _require_ready_user(principal)
    if principal.onboarding_completed_at is None or principal.ai_governance_ack_at is None:
        raise HTTPException(status_code=403, detail="onboarding_required")
    if body.display_name is not None and not body.display_name.strip():
        raise HTTPException(status_code=400, detail="Display name must be between 1 and 120 characters")
    clear_gh = body.github_username is not None and not body.github_username.strip()
    clear_gl = body.gitlab_username is not None and not body.gitlab_username.strip()
    data = PreferencesInput(
        display_name=body.display_name, github_username=None if clear_gh else body.github_username, clear_github=clear_gh,
        gitlab_username=None if clear_gl else body.gitlab_username, clear_gitlab=clear_gl,
        default_view=body.default_view, default_scope=body.default_scope,
    )
    repo = active_repo_or_503()
    try: updated = await update_user_preferences(repo=repo, cache=get_iam_cache(), principal=principal, data=data)
    except IAMError as exc: raise_iam_http(exc)
    return {"user": serialize_record(updated)}
