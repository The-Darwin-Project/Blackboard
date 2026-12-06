# BlackBoard/src/iam/memory_store.py
# @ai-rules:
# 1. [Constraint]: <= 100L; backing state store & constraint helpers for InMemoryIAMRepository.
# 2. [Pattern]: Pure in-memory dicts mirroring PostgresIAMRepository constraints (unique bindings, pending caps, JOIN_ROLES).
"""In-memory IAM state store, audit, assistance, and resource binding helpers."""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any
from src.iam.models import (
    ROLE_RANK, VALID_RESOURCE_TYPES, AdminGuardrailError, DuplicatePendingRequestError,
    IAMNotFoundError, IAMValidationError, ResourceAlreadyBoundError, ResourceType, TeamMembershipClaim,
    TeamRole, normalize_email,
)
from src.iam.onboarding_models import JOIN_ROLES
from src.iam.records import (
    AssistanceRequestRecord, IamAuditRecord, JoinRequestRecord,
    ResourceBindingRecord, TeamMemberRecord, TeamRecord, UserRecord, validate_membership_change,
)
def now_utc() -> datetime: return datetime.now(timezone.utc)
def require_email(email: str | None) -> str:
    norm = normalize_email(email)
    if not norm: raise ValueError("Email must be a non-empty string")
    if "@" not in norm and norm not in ("system", "idp_sync", "admin"): raise IAMValidationError(f"Invalid email format: {email}")
    return norm
@dataclass
class MemoryIAMStore:
    """Mutable in-memory tables mirroring darwin_iam schema."""
    users: dict[str, UserRecord] = field(default_factory=dict)
    teams: dict[str, TeamRecord] = field(default_factory=dict)
    memberships: dict[tuple[str, str], TeamMemberRecord] = field(default_factory=dict)
    workspaces: dict[str, dict[str, Any]] = field(default_factory=dict)
    join_requests: dict[str, JoinRequestRecord] = field(default_factory=dict)
    assistance_requests: dict[str, AssistanceRequestRecord] = field(default_factory=dict)
    bindings: dict[str, ResourceBindingRecord] = field(default_factory=dict)
    audit_log: list[IamAuditRecord] = field(default_factory=list)
    _seq: int = 0
    def next_id(self, prefix: str) -> str:
        self._seq += 1; return f"{prefix}-{self._seq}"
    def append_audit(self, actor_email: str, action: str, target_type: str, target_id: str, detail: dict[str, Any] | None = None) -> None:
        self._seq += 1; self.audit_log.append(IamAuditRecord(self._seq, normalize_email(actor_email) or actor_email, action, target_type, target_id, detail or {}, now_utc()))
    def claims_for(self, email: str) -> tuple[TeamMembershipClaim, ...]:
        return tuple(TeamMembershipClaim(m.team_slug, m.role, m.source) for (_, u), m in sorted(self.memberships.items()) if u == email)
    def create_assistance_request(self, *, requester_email: str, message: str = "") -> AssistanceRequestRecord:
        norm = require_email(requester_email)
        if norm not in self.users: raise IAMNotFoundError(f"User not found: {norm}")
        if any(r.requester_email == norm and r.status == "pending" for r in self.assistance_requests.values()):
            raise DuplicatePendingRequestError("Pending assistance request already exists")
        rec = AssistanceRequestRecord(self.next_id("ar"), norm, message, created_at=now_utc())
        self.assistance_requests[rec.id] = rec; return rec
    def resolve_assistance_request(self, *, request_id: str, actor_email: str, assigned_team_slug: str | None = None, role: TeamRole = "member") -> AssistanceRequestRecord:
        if role not in JOIN_ROLES: raise AdminGuardrailError("Assistance resolution cannot grant team_admin")
        actor, cur = require_email(actor_email), self.assistance_requests.get(request_id)
        if cur is None: raise IAMNotFoundError(f"Assistance request not found: {request_id}")
        if cur.status != "pending": raise AdminGuardrailError("Assistance request already resolved")
        if assigned_team_slug:
            if assigned_team_slug not in self.teams: raise IAMNotFoundError(f"Team not found: {assigned_team_slug}")
            ex = self.memberships.get((assigned_team_slug, cur.requester_email))
            eff_role = ex.role if (ex and ROLE_RANK.get(ex.role, 0) > ROLE_RANK.get(role, 0)) else role
            cnt = sum(1 for (s, _), m in self.memberships.items() if s == assigned_team_slug and m.role == "team_admin")
            validate_membership_change(action="upsert", role=eff_role, current_role=ex.role if ex else None, current_source=ex.source if ex else None, team_admin_count=cnt)
            self.memberships[(assigned_team_slug, cur.requester_email)] = TeamMemberRecord(assigned_team_slug, cur.requester_email, eff_role, "idp" if (ex and ex.source == "idp") else "manual", actor, ex.created_at if ex else now_utc())
        upd = replace(cur, status="resolved", resolved_by=actor, assigned_team_slug=assigned_team_slug, resolved_at=now_utc())
        self.assistance_requests[request_id] = upd
        self.append_audit(actor, "resolve_assistance_request", "assistance_request", request_id); return upd
    def create_binding(self, *, team_slug: str, resource_type: ResourceType, resource_key: str, actor_email: str) -> ResourceBindingRecord:
        if resource_type not in VALID_RESOURCE_TYPES: raise ValueError(f"Invalid resource_type: {resource_type}")
        actor = require_email(actor_email)
        if team_slug not in self.teams: raise IAMNotFoundError(f"Team not found: {team_slug}")
        if any(b.resource_type == resource_type and b.resource_key == resource_key for b in self.bindings.values()):
            raise ResourceAlreadyBoundError(f"Resource already bound: {resource_type}:{resource_key}")
        rec = ResourceBindingRecord(self.next_id("rb"), team_slug, resource_type, resource_key, actor, now_utc())
        self.bindings[rec.id] = rec
        self.append_audit(actor, "create_binding", "resource_binding", f"{resource_type}:{resource_key}", {"team_slug": team_slug}); return rec
    def update_binding(self, *, binding_id: str, team_slug: str, actor_email: str) -> ResourceBindingRecord:
        actor, cur = require_email(actor_email), self.bindings.get(binding_id)
        if cur is None or team_slug not in self.teams: raise IAMNotFoundError(f"Binding or team not found: {binding_id}/{team_slug}")
        upd = replace(cur, team_slug=team_slug); self.bindings[binding_id] = upd
        self.append_audit(actor, "update_binding", "resource_binding", binding_id, {"team_slug": team_slug}); return upd
    def delete_binding(self, *, binding_id: str, actor_email: str) -> None:
        actor = require_email(actor_email)
        if binding_id not in self.bindings: raise IAMNotFoundError(f"Binding not found: {binding_id}")
        del self.bindings[binding_id]; self.append_audit(actor, "delete_binding", "resource_binding", binding_id)
