# BlackBoard/src/channels/slack_followup.py
# @ai-rules:
# 1. [Security]: D-5 Slack follow-up stamp. Healthy IAM delegates to iam.authz_chat_scope
#    .resolve_followup_stamp (the SAME clamp chat/WS use): global/legacy-unowned parents re-home to
#    private:{caller}, even for platform admins. Unresolved caller email -> IAMForbiddenError.
# 2. [Pattern]: IAM-degraded keeps the Slack break-glass gate (private: can_view; team/global:
#    platform admin or break-glass), then applies the identical D-5 clamp. Imports src.iam.* only.
"""Slack follow-up TenantStamp resolution (locked decision D-5, fail closed)."""
from __future__ import annotations

from typing import Any

from ..iam.authz_chat_scope import resolve_followup_stamp
from ..iam.authz_tenancy import (
    LEGACY_UNOWNED_WORKSPACE_ID,
    TenantStamp,
    can_view_tenant_item,
    canonical_workspace_id,
    infer_tenant_stamp,
)
from ..iam.models import IAMForbiddenError, normalize_email


def _degraded_allowed(principal: Any, parent_event: Any, scope: str) -> bool:
    """Break-glass gate while IAM is degraded (team roles unavailable)."""
    if scope == "private":
        return bool(can_view_tenant_item(principal, parent_event))
    if getattr(principal, "is_platform_admin", False) is True:
        return True
    return bool(getattr(principal, "break_glass_eligible", False))


def resolve_slack_followup_stamp(principal: Any, parent_event: Any) -> TenantStamp:
    """Resolve the TenantStamp for a Slack follow-up of a closed parent (D-5)."""
    owner = normalize_email(getattr(principal, "email", None))
    if not owner or "@" not in owner:
        raise IAMForbiddenError("Follow-up requires a resolved Slack email")
    if not getattr(principal, "iam_degraded", False):
        return resolve_followup_stamp(principal, parent_event)
    ps = infer_tenant_stamp(parent_event)
    if not _degraded_allowed(principal, parent_event, ps.workspace_scope):
        raise IAMForbiddenError("Not authorized to follow up on this event")
    if ps.workspace_scope == "global" or ps.workspace_id == LEGACY_UNOWNED_WORKSPACE_ID:
        private_id = canonical_workspace_id("private", owner_email=owner)
        return TenantStamp("private", None, private_id, owner)
    return TenantStamp(ps.workspace_scope, ps.team_id, ps.workspace_id, owner)
