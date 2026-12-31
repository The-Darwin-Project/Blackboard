# BlackBoard/src/iam/models.py
# @ai-rules:
# 1. [Constraint]: Pure domain models & exceptions -- NEVER import fastapi, asyncpg, redis, src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: PrincipalContext extends UserContext (non-frozen) preserving raw email case while normalize_email() is used for keys.
"""IAM domain value objects, PrincipalContext, role predicates, and exceptions."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Optional

from src.auth import UserContext

TeamRole = Literal["viewer", "member", "maintainer", "team_admin"]
MembershipSource = Literal["idp", "manual", "join_request", "bootstrap", "task_token"]
AdminSource = Literal["manual", "idp", "bootstrap"]
ResolutionMode = Literal["l1", "db", "degraded", "stateless", "task_token"]
WorkspaceScope = Literal["private", "team", "global"]
ResourceType = Literal["service", "gitlab_repo", "github_repo", "kargo_project", "argocd_app", "argocd_instance", "ci_job", "jira_project"]

ROLE_RANK: dict[str, int] = {"viewer": 1, "member": 2, "maintainer": 3, "team_admin": 4}
VALID_TEAM_ROLES: frozenset[str] = frozenset(ROLE_RANK)
VALID_RESOURCE_TYPES: frozenset[str] = frozenset({
    "service", "gitlab_repo", "github_repo", "kargo_project", "argocd_app", "argocd_instance", "ci_job", "jira_project",
})
PRIMARY_ARGOCD_SLUG: str = "openshift-gitops"


def normalize_email(email: str | None) -> str | None:
    """Normalize an email address to stripped lowercase, or None if empty."""
    if not email or not isinstance(email, str) or not email.isascii():
        return None
    cleaned = email.strip().lower()
    if not cleaned or len(cleaned) > 254 or any(ord(c) < 32 or ord(c) == 127 for c in cleaned):
        return None
    return cleaned

class IAMError(Exception): """Base domain exception for IAM operations."""
class IAMValidationError(IAMError):
    """Raised when validation fails."""
    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message); self.field = field
class IAMForbiddenError(IAMError): """Raised when caller lacks permission for an IAM action (403)."""
class IAMDatabaseUnavailableError(IAMError): """Raised when authoritative IAM Postgres pool is unavailable or times out."""
class IdpManagedError(IAMError): """Raised when mutating an IdP-managed membership or admin grant (409)."""
class AdminGuardrailError(IAMError): """Raised when violating self-demote, last-admin, or role-ceiling guardrails."""
class DuplicatePendingRequestError(IAMError): """Raised when a pending join or assistance request already exists (409)."""
class ResourceAlreadyBoundError(IAMError): """Raised when binding an already-bound resource (409)."""
class IAMNotFoundError(IAMError): """Raised when an IAM record does not exist."""
class IAMInternalError(IAMError): """Raised on unexpected internal IAM storage errors (500)."""


@dataclass(frozen=True)
class TeamMembershipClaim:
    """Immutable team membership claim carried on PrincipalContext."""
    team_slug: str
    role: TeamRole
    source: MembershipSource = "manual"


@dataclass
class PrincipalContext(UserContext):
    """Hydrated authorization principal extending UserContext with IAM state."""
    resolution: ResolutionMode = "stateless"
    iam_degraded: bool = False
    break_glass_eligible: bool = False
    is_platform_admin: bool = False
    is_platform_admin_source: Optional[AdminSource] = None
    onboarding_completed_at: Optional[datetime] = None
    ai_governance_ack_at: Optional[datetime] = None
    github_username: Optional[str] = None
    gitlab_username: Optional[str] = None
    default_view: str = "workspace"
    default_scope: WorkspaceScope = "private"
    team_memberships: tuple[TeamMembershipClaim, ...] = ()

    def has_team_role(self, slug: str, min_role: TeamRole) -> bool:
        """Return True if principal holds at least min_role on team slug."""
        min_rank = ROLE_RANK.get(min_role, 99)
        return any(m.team_slug == slug and ROLE_RANK.get(m.role, 0) >= min_rank for m in self.team_memberships)

    def managed_team_slugs(self) -> list[str]:
        """Return team slugs where principal holds team_admin."""
        return [m.team_slug for m in self.team_memberships if m.role == "team_admin"]

    @classmethod
    def from_user(cls, user: UserContext, **overrides: Any) -> PrincipalContext:
        """Construct PrincipalContext from UserContext, copying roles before merging overrides."""
        base: dict[str, Any] = {
            "user_id": getattr(user, "user_id", "anonymous"), "display_name": getattr(user, "display_name", None),
            "email": getattr(user, "email", None), "source": getattr(user, "source", "dashboard"),
            "roles": list(getattr(user, "roles", ()) or ()), "full_name": getattr(user, "full_name", None),
            "jwt_exp": getattr(user, "jwt_exp", None),
            "groups_claim_present": bool(getattr(user, "groups_claim_present", False)),
        }
        if "roles" in overrides and overrides["roles"] is not None:
            overrides["roles"] = list(overrides["roles"])
        base.update(overrides)
        return cls(**base)
