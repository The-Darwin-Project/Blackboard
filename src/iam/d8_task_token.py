# BlackBoard/src/iam/d8_task_token.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure module -- NEVER import fastapi, starlette, asyncpg, redis, src.dependencies, src.agents, src.adapters, src.channels, or src.routes.
# 2. [Pattern]: Resolves opaque X-Darwin-Task-Token into a scoped PrincipalContext; created_by_email applies strictly to workspace_scope == "private".
# 3. [Security]: External requests carrying X-Darwin-Task-Token are rejected in all active modes; raw tokens are NEVER logged.
"""Pure task-token caller resolution, global-event predicate, and missing-token counter."""
from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from src.auth import UserContext
from src.iam.models import PrincipalContext, TeamMembershipClaim
from src.iam.ports_task_token import TaskTokenClaims, TaskTokenPort

logger = logging.getLogger("darwin.iam.d8_task_token")
_TASK_TOKEN_HEADER = "x-darwin-task-token"
_MAX_ROUTE_BUCKETS = 256
_MISSING_COUNTS: dict[str, int] = {}


@dataclass(frozen=True)
class TaskTokenResolution:
    """Outcome of resolving X-Darwin-Task-Token on a D8 callback."""
    principal: PrincipalContext | None
    claims: TaskTokenClaims | None
    status: str  # "verified" | "missing_audit" | "missing_enforce" | "invalid" | "redis_unavailable" | "off"
    detail: str = ""


def extract_task_token(headers: Mapping[str, str]) -> str:
    """Extract stripped X-Darwin-Task-Token from case-insensitive headers."""
    for k, v in headers.items():
        if isinstance(k, str) and k.lower() == _TASK_TOKEN_HEADER and isinstance(v, str):
            return v.strip()
    return ""


def is_verified_global_task_token_for_event(claims: Any, eid: str | None) -> bool:
    """Return True iff claims are a verified global-scope task token bound to eid."""
    return isinstance(claims, TaskTokenClaims) and bool(eid) and claims.workspace_scope == "global" and claims.event_id == eid

def task_token_allows_private_event(claims: Any, caller: Any, item_eid: str | None) -> bool:
    """Restrict private-scoped task-token callers to their own bound event_id on collections."""
    if claims is None and getattr(caller, "resolution", None) != "task_token": return True
    if claims is None: return False
    if getattr(claims, "workspace_scope", None) == "private": return bool(item_eid) and getattr(claims, "event_id", None) == item_eid
    return True

def record_task_token_missing(route: str) -> int:
    """Increment bounded in-process counter for tokenless D8 callbacks in audit mode."""
    key = route if (route in _MISSING_COUNTS or len(_MISSING_COUNTS) < _MAX_ROUTE_BUCKETS) else "_other"
    _MISSING_COUNTS[key] = _MISSING_COUNTS.get(key, 0) + 1
    return _MISSING_COUNTS[key]


def get_task_token_missing_counts() -> dict[str, int]:
    """Return a shallow copy of missing task-token counts by route."""
    return dict(_MISSING_COUNTS)


def reset_task_token_missing_counts() -> None:
    """Clear in-process missing task-token counts."""
    _MISSING_COUNTS.clear()


def _build_principal(claims: TaskTokenClaims) -> PrincipalContext:
    role_label = claims.role or "agent"
    email = claims.created_by_email if (claims.workspace_scope == "private" and claims.created_by_email) else f"task-token+{role_label}@darwin.internal"
    memberships = (TeamMembershipClaim(team_slug=claims.team_id, role="member", source="task_token"),) if (claims.workspace_scope == "team" and claims.team_id) else ()
    return PrincipalContext.from_user(
        UserContext(user_id=f"task-token:{role_label}:{claims.task_id}", email=email, display_name=f"agent:{role_label}", source="task_token"),
        resolution="task_token", is_platform_admin=False, team_memberships=memberships,
    )


async def resolve_task_caller(headers: Mapping[str, str], port: TaskTokenPort | None, mode: str, *, is_external: bool = False) -> TaskTokenResolution:
    """Resolve X-Darwin-Task-Token against TaskTokenPort under mode ('off' | 'audit' | 'enforce')."""
    if mode == "off":
        return TaskTokenResolution(None, None, "off", "Task token verification disabled")
    token = extract_task_token(headers)
    if not token:
        return TaskTokenResolution(None, None, "missing_enforce" if mode == "enforce" else "missing_audit", "Task token required" if mode == "enforce" else "Missing task token in audit mode")
    if is_external:
        logger.warning("Rejected external request carrying X-Darwin-Task-Token")
        return TaskTokenResolution(None, None, "invalid", "Task token rejected on external request")
    if port is None:
        logger.warning("TaskTokenPort not configured while X-Darwin-Task-Token present")
        return TaskTokenResolution(None, None, "redis_unavailable", "Task token verification unavailable")
    try:
        claims = await port.verify(token)
    except Exception as exc:
        logger.warning("Task token verification unavailable (%s)", type(exc).__name__)
        return TaskTokenResolution(None, None, "redis_unavailable", "Task token verification unavailable")
    if claims is None:
        return TaskTokenResolution(None, None, "invalid", "Invalid or expired task token")
    return TaskTokenResolution(_build_principal(claims), claims, "verified", "")
