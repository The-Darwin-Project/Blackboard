# BlackBoard/src/routes/iam_me.py
# @ai-rules:
# 1. [Constraint]: <= 100L; serves GET /api/iam/me, GET /auth/me, GET /api/iam/inbox/count, GET /api/iam/health, GET /api/iam/audit.
# 2. [Pattern]: iam_enabled = is_iam_enabled() and auth.is_auth_enabled(); /health degrades cleanly during PG outage.
"""IAM identity (/me), inbox badge count, diagnostics (/health), and audit log routes."""
from __future__ import annotations
import os
import time
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from src.iam.authz_identity import resolve_principal
from src.iam.authz_onboarding import is_onboarding_enforced
from src.iam.authz_privilege import is_effective_iam_active, require_any_admin, require_platform_admin
from src.iam.models import IAMError, PrincipalContext
from src.iam.runtime import get_iam_pool, get_ocp_group_gate
from src.routes.iam_schemas import active_repo_or_503, raise_iam_http, serialize_record
auth_me_router = APIRouter(tags=["iam"])
me_router = APIRouter(prefix="/api/iam", tags=["iam"])
_START_MONOTONIC = time.monotonic()
def _me_payload(p: PrincipalContext) -> dict[str, Any]:
    eff_scope = "private" if (p.default_scope == "global" and p.is_platform_admin is not True) else p.default_scope
    return {
        "email": p.email, "user_id": p.user_id, "display_name": p.display_name, "full_name": p.full_name,
        "iam_enabled": is_effective_iam_active(), "resolution": p.resolution, "iam_degraded": p.iam_degraded,
        "break_glass_eligible": p.break_glass_eligible, "is_platform_admin": p.is_platform_admin,
        "is_platform_admin_source": p.is_platform_admin_source, "enforce_onboarding": is_onboarding_enforced(),
        "onboarding_completed_at": p.onboarding_completed_at.isoformat() if p.onboarding_completed_at else None,
        "ai_governance_ack_at": p.ai_governance_ack_at.isoformat() if p.ai_governance_ack_at else None,
        "github_username": p.github_username, "gitlab_username": p.gitlab_username,
        "default_view": p.default_view, "default_scope": eff_scope,
        "contact_email": os.getenv("DARWIN_CONTACT_EMAIL", ""),
        "team_memberships": [{"team_slug": m.team_slug, "role": m.role, "source": m.source} for m in p.team_memberships],
        "managed_team_slugs": p.managed_team_slugs(),
    }
@me_router.get("/me")
async def get_iam_me(principal: PrincipalContext = Depends(resolve_principal)) -> dict[str, Any]:
    """Return resolved PrincipalContext and IAM runtime flags."""
    return _me_payload(principal)
@auth_me_router.get("/auth/me")
async def get_auth_me(principal: PrincipalContext = Depends(resolve_principal)) -> dict[str, Any]:
    """BFF/UI compatibility alias for GET /api/iam/me."""
    return _me_payload(principal)
@me_router.get("/inbox/count")
async def get_inbox_count(principal: PrincipalContext = Depends(require_any_admin)) -> dict[str, int]:
    """Return pending join + assistance request count (0 when IAM disabled)."""
    if not is_effective_iam_active(): return {"count": 0}
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    repo = active_repo_or_503()
    try:
        cnt = await repo.count_pending_inbox(is_platform_admin=principal.is_platform_admin is True, managed_team_slugs=principal.managed_team_slugs())
        return {"count": cnt}
    except IAMError as exc: raise_iam_http(exc)
@me_router.get("/health")
async def get_iam_health(principal: PrincipalContext = Depends(require_any_admin)) -> dict[str, Any]:
    """Return PG pool, L1 cache, and OCP group sync diagnostics (survives PG outage)."""
    from src.iam.d8_task_token import get_task_token_missing_counts
    from src.iam.runtime import get_iam_cache, get_task_token_port
    pool, gate, cache = get_iam_pool(), get_ocp_group_gate(), get_iam_cache()
    redis_ok = await cache.ping() if cache is not None else False
    pool_snap = pool.health_snapshot() if pool is not None else {"healthy": False, "connected": False}
    local = get_task_token_missing_counts()
    remote: dict[str, int] = {}
    if (tp := get_task_token_port()) is not None and callable(getattr(tp, "get_missing_token_counts", None)):
        try:
            remote = {str(k): int(v) for k, v in (await tp.get_missing_token_counts() or {}).items()}
        except Exception:
            remote = {}
    missing = {k: max(local.get(k, 0), remote.get(k, 0)) for k in set(local) | set(remote)}
    ws_cnt = missing.get("ws_register", 0)
    http_cnt = sum(v for k, v in missing.items() if k != "ws_register")
    return {
        "healthy": bool(pool_snap.get("healthy")) and redis_ok and not principal.iam_degraded,
        "iam_enabled": is_effective_iam_active(), "degraded": principal.iam_degraded,
        "uptime_seconds": round(time.monotonic() - _START_MONOTONIC, 1),
        "pool": pool_snap, "redis": {"healthy": redis_ok},
        "darwin_task_token_missing_total": {"total": ws_cnt + http_cnt, "ws_register": ws_cnt, "http": http_cnt, **missing},
        "ocp_group_sync": {
            "healthy": getattr(gate, "is_healthy", False) if gate is not None else False,
            "fetched_groups": sorted(getattr(gate, "fetched_groups", ())) if (gate is not None and principal.is_platform_admin is True) else [],
            "fetched_count": len(getattr(gate, "fetched_groups", ())) if gate is not None else 0,
        },
    }
@me_router.get("/audit")
async def get_iam_audit(limit: int = Query(default=100, ge=1, le=500), _principal: PrincipalContext = Depends(require_platform_admin)) -> list[dict[str, Any]]:
    """Return recent IAM audit log entries (Platform Admin only)."""
    repo = active_repo_or_503()
    try: return [serialize_record(r) for r in await repo.list_audit_log(limit=limit)]
    except IAMError as exc: raise_iam_http(exc)
