# BlackBoard/src/iam/authz_chat_scope.py
# @ai-rules:
# 1. [Constraint]: Pure domain module -- imports only src.iam.*. No fastapi/redis/asyncpg/src.agents/
#    src.routes/src.adapters/src.channels/src.dependencies (enforced by test_modularity_and_boundaries).
# 2. [Pattern]: resolve_chat_stamp is the SINGLE chat/WS create-path clamp: requested "global" -> private,
#    and any resolved global stamp re-clamps to private (interactive chat never creates Global Fleet events).
# 3. [Security]: resolve_followup_stamp (D-5) fails closed: caller must be able to MUTATE the closed parent
#    (non-admin on a global parent, or a non-owner on a private parent -> IAMForbiddenError -> 403).
#    Private/team parents keep their workspace; global/legacy-unowned parents re-home to private:{caller}.
from __future__ import annotations

from typing import Any

from src.iam.authz_tenancy import (
    LEGACY_UNOWNED_WORKSPACE_ID,
    TenantStamp,
    can_mutate_tenant_item,
    infer_tenant_stamp,
    resolve_interactive_scope,
)
from src.iam.models import IAMForbiddenError, normalize_email


def resolve_chat_stamp(user: Any, req_scope: str | None, req_team: str | None) -> TenantStamp:
    """Resolve the TenantStamp for a NEW interactive chat event (global always clamps to private)."""
    scope = req_scope.strip().lower() if isinstance(req_scope, str) and req_scope.strip() else None
    if scope == "global":
        scope = "private"
    team = req_team if isinstance(req_team, str) and req_team.strip() else None
    stamp = resolve_interactive_scope(user, requested_scope=scope, requested_team=team)
    if stamp.workspace_scope == "global":
        stamp = resolve_interactive_scope(user, requested_scope="private")
    return stamp


def resolve_followup_stamp(user: Any, parent: Any) -> TenantStamp:
    """Resolve the TenantStamp for a follow-up of a closed parent event (D-5, fail closed)."""
    caller = normalize_email(getattr(user, "email", None))
    if not caller or "@" not in caller:
        raise IAMForbiddenError("Follow-up requires an authenticated email")
    if not can_mutate_tenant_item(user, parent, min_team_role="member"):
        raise IAMForbiddenError("Not authorized to follow up on this event")
    stamp = infer_tenant_stamp(parent)
    if stamp.workspace_scope == "global" or stamp.workspace_id == LEGACY_UNOWNED_WORKSPACE_ID:
        return TenantStamp("private", None, f"private:{caller}", caller)
    return TenantStamp(stamp.workspace_scope, stamp.team_id, stamp.workspace_id, caller)
