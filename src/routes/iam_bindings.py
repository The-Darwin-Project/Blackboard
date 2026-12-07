# BlackBoard/src/routes/iam_bindings.py
# @ai-rules:
# 1. [Constraint]: <= 100L; resource binding mutations restricted strictly to platform_admin (409 on collision).
"""IAM team resource binding CRUD routes."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from src.iam.authz_identity import resolve_principal
from src.iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from src.iam.authz_privilege import require_iam_enabled, require_platform_admin
from src.iam.binding_resolver import invalidate_binding_cache, normalize_resource_key
from src.iam.models import IAMError, PrincipalContext
from src.iam.runtime import get_iam_cache
from src.routes.iam_schemas import (
    BindingCreateRequest, BindingUpdateRequest, active_repo_or_503, raise_iam_http, serialize_record,
)

bindings_router = APIRouter(prefix="/api/iam/bindings", tags=["iam"])

async def _invalidate_bindings() -> None:
    invalidate_binding_cache()
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_global()

@bindings_router.get("")
async def list_bindings(
    team_slug: Optional[str] = Query(default=None),
    principal: PrincipalContext = Depends(resolve_principal),
    _: None = Depends(require_iam_enabled),
) -> list[dict[str, Any]]:
    """List resource bindings (authenticated users)."""
    if not principal.email:
        raise HTTPException(status_code=401, detail="Authentication required")
    if principal.iam_degraded:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    if is_onboarding_enforced():
        assert_onboarded(principal)
    repo = active_repo_or_503()
    try:
        return [serialize_record(b) for b in await repo.list_bindings(team_slug=team_slug)]
    except IAMError as exc:
        raise_iam_http(exc)


@bindings_router.post("", status_code=201)
async def create_binding(
    body: BindingCreateRequest,
    principal: PrincipalContext = Depends(require_platform_admin),
) -> dict[str, Any]:
    """Bind a resource uniquely to a team (Platform Admin only; 409 on collision)."""
    key = normalize_resource_key(body.resource_type, body.resource_key)
    if not key: raise HTTPException(status_code=400, detail="Invalid resource_key")
    repo = active_repo_or_503()
    try:
        rec = await repo.create_binding(
            team_slug=body.team_slug, resource_type=body.resource_type,
            resource_key=key, actor_email=principal.email or "",
        )
        await _invalidate_bindings()
        return serialize_record(rec)
    except IAMError as exc:
        raise_iam_http(exc)


@bindings_router.patch("/{binding_id}")
async def update_binding(
    binding_id: str,
    body: BindingUpdateRequest,
    principal: PrincipalContext = Depends(require_platform_admin),
) -> dict[str, Any]:
    """Reassign a resource binding to another team (Platform Admin only)."""
    repo = active_repo_or_503()
    try:
        rec = await repo.update_binding(
            binding_id=binding_id, team_slug=body.team_slug, actor_email=principal.email or "",
        )
        await _invalidate_bindings()
        return serialize_record(rec)
    except IAMError as exc:
        raise_iam_http(exc)


@bindings_router.delete("/{binding_id}")
async def delete_binding(
    binding_id: str,
    principal: PrincipalContext = Depends(require_platform_admin),
) -> dict[str, str]:
    """Delete a resource binding (Platform Admin only)."""
    repo = active_repo_or_503()
    try:
        await repo.delete_binding(binding_id=binding_id, actor_email=principal.email or "")
        await _invalidate_bindings()
        return {"status": "deleted", "deleted": binding_id, "id": binding_id}
    except IAMError as exc:
        raise_iam_http(exc)
