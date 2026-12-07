# BlackBoard/src/iam/records.py
# @ai-rules:
# 1. [Constraint]: Pure domain records & guardrail validators -- NEVER import fastapi, asyncpg, redis, src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: validate_admin_demotion & validate_membership_change are shared between Postgres & InMemory repos.
"""IAM persistence record DTOs and shared pure guardrail validators."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Optional

from src.iam.models import (
    AdminGuardrailError, AdminSource, IdpManagedError, MembershipSource,
    ResourceType, TeamMembershipClaim, TeamRole, WorkspaceScope, normalize_email,
)


@dataclass(frozen=True)
class GroupSyncSnapshot:
    """Point-in-time group snapshot from an IdP / OCP group provider."""
    user_groups: frozenset[str] = field(default_factory=frozenset); fetched_groups: frozenset[str] = field(default_factory=frozenset); healthy: bool = True

@dataclass(frozen=True)
class UserRecord:
    """Authoritative persisted user record with hydrated team memberships."""
    email: str; display_name: str = ""; full_name: str = ""
    is_platform_admin: bool = False; is_platform_admin_source: Optional[AdminSource] = None
    onboarding_completed_at: Optional[datetime] = None; ai_governance_ack_at: Optional[datetime] = None
    github_username: Optional[str] = None; gitlab_username: Optional[str] = None
    default_view: str = "workspace"; default_scope: WorkspaceScope = "private"
    team_memberships: tuple[TeamMembershipClaim, ...] = ()
    last_seen_at: Optional[datetime] = None; created_at: Optional[datetime] = None

@dataclass(frozen=True)
class TeamRecord:
    """Persisted team record with raw-case IdP group names."""
    slug: str; name: str; description: str = ""
    idp_groups: tuple[str, ...] = (); created_at: Optional[datetime] = None; slack_channel_id: Optional[str] = None

@dataclass(frozen=True)
class TeamMemberRecord:
    """Persisted team membership row."""
    team_slug: str; user_email: str; role: TeamRole
    source: MembershipSource = "manual"; granted_by: Optional[str] = None; created_at: Optional[datetime] = None

@dataclass(frozen=True)
class JoinRequestRecord:
    """Persisted team join request."""
    id: str; team_slug: str; requester_email: str; requested_role: TeamRole = "member"
    message: str = ""; status: str = "pending"; decided_by: Optional[str] = None
    decided_at: Optional[datetime] = None; created_at: Optional[datetime] = None

@dataclass(frozen=True)
class AssistanceRequestRecord:
    """Persisted onboarding assistance request."""
    id: str; requester_email: str; message: str = ""; status: str = "pending"
    resolved_by: Optional[str] = None; assigned_team_slug: Optional[str] = None
    resolved_at: Optional[datetime] = None; created_at: Optional[datetime] = None

@dataclass(frozen=True)
class ResourceBindingRecord:
    """Persisted unique (resource_type, resource_key) -> team_slug binding."""
    id: str; team_slug: str; resource_type: ResourceType; resource_key: str
    created_by: Optional[str] = None; created_at: Optional[datetime] = None

@dataclass(frozen=True)
class IamAuditRecord:
    """Persisted immutable IAM audit log entry."""
    id: int | str | None = None; actor_email: str = ""; action: str = ""
    target_type: str = ""; target_id: str = ""
    detail: dict[str, Any] = field(default_factory=dict); created_at: Optional[datetime] = None


def validate_admin_demotion(
    *, target_email: str, actor_email: str, is_admin: bool,
    current_source: AdminSource | None, current_is_admin: bool, admin_count: int, force: bool = False,
) -> None:
    """Enforce IdP lock, no self-demotion, and last-platform-admin guardrails."""
    if current_source == "idp" and not force:
        raise IdpManagedError("idp_managed")
    if not is_admin:
        if normalize_email(target_email) == normalize_email(actor_email):
            raise AdminGuardrailError("Cannot demote yourself from platform admin")
        if current_is_admin and admin_count <= 1:
            raise AdminGuardrailError("Cannot demote the last platform admin")


def validate_membership_change(
    *, action: Literal["upsert", "remove"], role: TeamRole | None,
    current_role: TeamRole | None, current_source: MembershipSource | None, team_admin_count: int, force: bool = False,
) -> None:
    """Enforce IdP floor/delete lock (409) and last-team-admin guardrails."""
    if current_source == "idp" and not force:
        if action == "remove" or (action == "upsert" and role == "viewer"):
            raise IdpManagedError("idp_managed")
    if current_role == "team_admin" and team_admin_count <= 1:
        if action == "remove" or (action == "upsert" and role != "team_admin"):
            raise AdminGuardrailError("Cannot remove or downgrade the sole team_admin")
