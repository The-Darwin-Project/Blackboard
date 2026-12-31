# BlackBoard/src/routes/headhunter_operator_helpers.py
# @ai-rules:
# 1. [Constraint]: <= 100L; shared Headhunter operator auth, DI, poll-lock, and bounded debounce helpers (excluded from locked LINE_BUDGET_FILES count).
# 2. [Security]: assert_onboarded runs when onboarding is enforced BEFORE is_platform_admin/repo_candidates/RBAC; degraded IAM break-glass is OBS_ADMIN_GROUPS-only.
"""Shared operator auth, dependency resolution, poll-lock, and bounded debounce helpers."""
from __future__ import annotations
import asyncio
import inspect
import logging
import time
from typing import Any
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from .. import auth
from ..dependencies import get_brain
from ..iam.authz_identity import has_stateless_admin, has_stateless_approver, resolve_principal_from_user
from ..iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from ..iam.models import PrincipalContext
from ..iam.runtime import is_iam_enabled
from .tenant_http_helpers import check_bound_item_mutate_or_403
logger = logging.getLogger(__name__)
DEFAULT_OPERATOR_DEBOUNCE_S = 10.0
DEFAULT_DEBOUNCE_MAX_ENTRIES = 1024

def is_debounced(store: dict[Any, float], key: Any, *, window_s: float = DEFAULT_OPERATOR_DEBOUNCE_S, now: float | None = None) -> bool:
    """Return True iff key was recorded within window_s without mutating store."""
    ts = time.monotonic() if now is None else now
    last_ts = store.get(key)
    return last_ts is not None and (ts - last_ts) < window_s

def check_and_record_debounce(store: dict[Any, float], key: Any, *, window_s: float = DEFAULT_OPERATOR_DEBOUNCE_S, max_entries: int = DEFAULT_DEBOUNCE_MAX_ENTRIES, now: float | None = None) -> bool:
    """Return True if debounced within window_s; else prune expired/LRU entries and record."""
    ts = time.monotonic() if now is None else now
    for expired in [k for k, v in store.items() if (ts - v) >= window_s]: store.pop(expired, None)
    last_ts = store.get(key)
    if last_ts is not None and (ts - last_ts) < window_s: return True
    store.pop(key, None)
    store[key] = ts
    limit, evicted = max(1, int(max_entries)), 0
    while len(store) > limit:
        store.pop(next(iter(store)))
        evicted += 1
    if evicted:
        logger.warning("Operator debounce cache saturated at %d entries; evicted %d", limit, evicted)
    return False

def _deny(action: str, detail: str, status: int = 403, reason: str | None = None, email: str | None = None) -> None:
    logger.warning("[Audit] Denied Headhunter operator %s%s: %s", action, f" for {email}" if email else "", reason or detail)
    raise HTTPException(status_code=status, detail=detail)

async def _require_headhunter_operator(request: Request, action: str, repo_candidates: list[tuple[str, str]] | None = None) -> PrincipalContext:
    user = auth.get_user_from_request(request)
    if not auth.is_auth_enabled(): return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=True)
    if not user or not getattr(user, "email", None): _deny(action, "Authentication required", status=401, reason="unauthenticated")
    admin_bg, enforced, forbidden = has_stateless_admin(user), is_onboarding_enforced(), "Forbidden: Headhunter operator group membership required"
    if not is_iam_enabled():
        if has_stateless_approver(user) or admin_bg:
            logger.info("[Audit] Allowed Headhunter operator %s for %s (stateless)", action, user.email)
            return PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=admin_bg)
        _deny(action, forbidden, reason=f"(roles={user.roles})", email=user.email)
    principal = await resolve_principal_from_user(user)
    if enforced:
        assert_onboarded(principal, stateless_break_glass=admin_bg)
    elif getattr(principal, "iam_degraded", False) is True and not admin_bg:
        raise HTTPException(status_code=503, detail="iam_unavailable")
    degraded = getattr(principal, "iam_degraded", False) is True
    if getattr(principal, "is_platform_admin", False) is True or (degraded and admin_bg):
        mode = "stateless" if degraded and admin_bg else "platform_admin"
        logger.info("[Audit] Allowed Headhunter operator %s for %s (%s)", action, user.email, mode)
        return principal
    if repo_candidates:
        await check_bound_item_mutate_or_403(principal, repo_candidates, min_team_role="maintainer")
        logger.info("[Audit] Allowed Headhunter operator %s for %s (team_maintainer)", action, user.email)
        return principal
    _deny(action, forbidden, reason=f"(roles={user.roles})", email=user.email)

async def _resolve_di(request: Request | None, dep_fn: Any) -> Any:
    if request is not None and hasattr(request, "app"):
        override = getattr(request.app, "dependency_overrides", {}).get(dep_fn)
        if override is not None:
            val = override()
            return await val if inspect.isawaitable(val) else val
    return await dep_fn()

async def _get_headhunter_or_503(request: Request | None = None) -> Any:
    try: brain = await _resolve_di(request, get_brain)
    except RuntimeError: raise HTTPException(status_code=503, detail="Brain not initialized")
    hh = brain.agents.get("_headhunter") if brain else None
    if hh is None: raise HTTPException(status_code=503, detail="Headhunter not initialized")
    return hh

async def _acquire_hh_poll_lock(hh: Any) -> tuple[bool, asyncio.Lock | None]:
    lock = getattr(hh, "_poll_lock", None)
    if lock is None: return True, None
    try: await asyncio.wait_for(lock.acquire(), timeout=5.0)
    except asyncio.TimeoutError: return False, None
    return True, lock

def _busy_lock_response() -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": "Headhunter poll cycle is currently busy; retry shortly."}, headers={"Retry-After": "5"})
