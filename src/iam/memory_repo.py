# BlackBoard/src/iam/memory_repo.py
# @ai-rules:
# 1. [Constraint]: <= 100L; InMemoryIAMRepository implementing IAMRepositoryPort with full PG parity.
# 2. [Pattern]: Reuses validate_admin_demotion & MemoryTeamsMixin so unit parity mirrors PG16 behavior.
"""In-memory IAM repository adapter for fast unit and ATDD parity testing."""
from __future__ import annotations
from dataclasses import replace
from typing import Sequence
from src.iam.memory_store import MemoryIAMStore, now_utc, require_email
from src.iam.memory_teams_repo import MemoryTeamsMixin
from src.iam.models import ROLE_RANK, AdminGuardrailError, AdminSource, DuplicatePendingRequestError, IAMNotFoundError, ResourceType, TeamRole, normalize_email
from src.iam.records import AssistanceRequestRecord, IamAuditRecord, JoinRequestRecord, ResourceBindingRecord, TeamMemberRecord, UserRecord, validate_admin_demotion, validate_membership_change
_JOIN_ROLES = frozenset({"viewer", "member", "maintainer"})
class InMemoryIAMRepository(MemoryTeamsMixin):
    """In-memory adapter implementing IAMRepositoryPort."""
    def __init__(self) -> None: self._store = MemoryIAMStore()
    async def ensure_schema(self) -> None: return None
    async def upsert_jit_user(self, *, email: str, display_name: str = "", full_name: str = "", is_platform_admin: bool = False, is_platform_admin_source: AdminSource | None = None, touch_last_seen: bool = True) -> UserRecord:
        norm = require_email(email)
        cur = self._store.users.get(norm)
        if cur is None:
            if is_platform_admin and is_platform_admin_source == "idp":
                self._store.append_audit("idp_sync", "idp_admin_change", "user", norm, {"is_platform_admin": True})
            rec = UserRecord(email=norm, display_name=display_name, full_name=full_name, is_platform_admin=is_platform_admin, is_platform_admin_source=is_platform_admin_source, last_seen_at=now_utc(), created_at=now_utc())
        else:
            src, new_admin, new_src = cur.is_platform_admin_source, cur.is_platform_admin, cur.is_platform_admin_source
            if src == "idp" and cur.is_platform_admin and not is_platform_admin and sum(1 for u in self._store.users.values() if u.is_platform_admin) <= 1:
                self._store.append_audit("idp_sync", "idp_admin_revoke_skipped_sole_admin", "user", norm, {"reason": "sole_platform_admin"})
            elif src in (None, "idp") and (is_platform_admin_source == "idp" or (src == "idp" and not is_platform_admin)):
                new_admin, new_src = is_platform_admin, (is_platform_admin_source if is_platform_admin else None)
            if new_admin != cur.is_platform_admin:
                self._store.append_audit("idp_sync", "idp_admin_change", "user", norm, {"is_platform_admin": new_admin})
            rec = replace(cur, display_name=display_name, full_name=full_name, is_platform_admin=new_admin, is_platform_admin_source=new_src, last_seen_at=now_utc() if touch_last_seen else cur.last_seen_at)
        self._store.users[norm] = rec
        return replace(rec, team_memberships=self._store.claims_for(norm))
    async def ensure_private_workspace(self, email: str) -> str:
        norm = require_email(email)
        self._store.workspaces.setdefault(f"private:{norm}", {"id": f"private:{norm}", "scope": "private", "owner_email": norm, "name": norm})
        return f"private:{norm}"
    async def fetch_principal(self, email: str) -> UserRecord | None:
        norm = normalize_email(email)
        rec = self._store.users.get(norm) if norm else None
        return replace(rec, team_memberships=self._store.claims_for(norm)) if rec and norm else None
    async def list_users(self, *, limit: int = 200) -> list[UserRecord]:
        return [replace(self._store.users[k], team_memberships=self._store.claims_for(k)) for k in sorted(self._store.users)[:limit]]
    async def set_platform_admin(self, *, target_email: str, is_admin: bool, actor_email: str, force: bool = False) -> UserRecord:
        target, actor = require_email(target_email), require_email(actor_email)
        cur = self._store.users.get(target)
        if cur is None: raise IAMNotFoundError(f"User not found: {target}")
        cnt = sum(1 for u in self._store.users.values() if u.is_platform_admin)
        validate_admin_demotion(target_email=target, actor_email=actor, is_admin=is_admin, current_source=cur.is_platform_admin_source, current_is_admin=cur.is_platform_admin, admin_count=cnt, force=force)
        self._store.users[target] = replace(cur, is_platform_admin=is_admin, is_platform_admin_source="manual")
        self._store.append_audit(actor, "set_platform_admin", "user", target, {"is_platform_admin": is_admin, "force": force})
        return replace(self._store.users[target], team_memberships=self._store.claims_for(target))
    async def promote_bootstrap_admins(self, admin_emails: Sequence[str]) -> int:
        count = 0
        for norm in (normalize_email(raw) for raw in admin_emails):
            if not norm: continue
            cur = self._store.users.get(norm)
            if cur is None:
                self._store.users[norm] = UserRecord(email=norm, display_name=norm.split("@", 1)[0], full_name=norm.split("@", 1)[0], is_platform_admin=True, is_platform_admin_source="bootstrap", created_at=now_utc()); count += 1
            elif cur.is_platform_admin_source is None:
                self._store.users[norm] = replace(cur, is_platform_admin=True, is_platform_admin_source="bootstrap"); count += 1
            await self.ensure_private_workspace(norm)
        return count
    async def create_join_request(self, *, team_slug: str, requester_email: str, requested_role: TeamRole = "member", message: str = "") -> JoinRequestRecord:
        if requested_role not in _JOIN_ROLES: raise AdminGuardrailError("Join request role must be viewer, member, or maintainer")
        norm = require_email(requester_email)
        if team_slug not in self._store.teams or norm not in self._store.users: raise IAMNotFoundError(f"Team or user not found: {team_slug}/{norm}")
        if any(r.team_slug == team_slug and r.requester_email == norm and r.status == "pending" for r in self._store.join_requests.values()): raise DuplicatePendingRequestError("Pending join request already exists")
        rec = JoinRequestRecord(self._store.next_id("jr"), team_slug, norm, requested_role, message, created_at=now_utc())
        self._store.join_requests[rec.id] = rec; return rec
    async def list_join_requests(self, *, status: str = "pending", team_slugs: Sequence[str] | None = None) -> list[JoinRequestRecord]:
        return [r for r in self._store.join_requests.values() if r.status == status and (team_slugs is None or r.team_slug in team_slugs)]
    async def decide_join_request(self, *, request_id: str, approve: bool, actor_email: str, role: TeamRole | None = None) -> JoinRequestRecord:
        actor, cur = require_email(actor_email), self._store.join_requests.get(request_id)
        if cur is None: raise IAMNotFoundError(f"Join request not found: {request_id}")
        if cur.status != "pending": raise AdminGuardrailError("Join request already decided")
        final_role = role or cur.requested_role
        if final_role not in _JOIN_ROLES: raise AdminGuardrailError("Join request decision cannot grant team_admin")
        st = "approved" if approve else "rejected"
        upd = replace(cur, status=st, decided_by=actor, decided_at=now_utc())
        if approve:
            ex = self._store.memberships.get((cur.team_slug, cur.requester_email))
            eff_role = ex.role if (ex and ROLE_RANK.get(ex.role, 0) > ROLE_RANK.get(final_role, 0)) else final_role
            validate_membership_change(action="upsert", role=eff_role, current_role=ex.role if ex else None, current_source=ex.source if ex else None, team_admin_count=self._team_admin_count(cur.team_slug))
            self._store.memberships[(cur.team_slug, cur.requester_email)] = TeamMemberRecord(cur.team_slug, cur.requester_email, eff_role, "idp" if (ex and ex.source == "idp") else "join_request", actor, ex.created_at if ex else now_utc())
        self._store.join_requests[request_id] = upd
        self._store.append_audit(actor, f"join_request_{st}", "team_join_request", request_id); return upd
    async def create_assistance_request(self, *, requester_email: str, message: str = "") -> AssistanceRequestRecord: return self._store.create_assistance_request(requester_email=requester_email, message=message)
    async def list_assistance_requests(self, *, status: str = "pending") -> list[AssistanceRequestRecord]: return [r for r in self._store.assistance_requests.values() if r.status == status]
    async def resolve_assistance_request(self, *, request_id: str, actor_email: str, assigned_team_slug: str | None = None, role: TeamRole = "member") -> AssistanceRequestRecord: return self._store.resolve_assistance_request(request_id=request_id, actor_email=actor_email, assigned_team_slug=assigned_team_slug, role=role)
    async def count_pending_inbox(self, *, is_platform_admin: bool, managed_team_slugs: Sequence[str]) -> int:
        if is_platform_admin: return sum(1 for r in self._store.join_requests.values() if r.status == "pending") + sum(1 for r in self._store.assistance_requests.values() if r.status == "pending")
        return sum(1 for r in self._store.join_requests.values() if r.status == "pending" and r.team_slug in managed_team_slugs) if managed_team_slugs else 0
    async def create_binding(self, *, team_slug: str, resource_type: ResourceType, resource_key: str, actor_email: str) -> ResourceBindingRecord: return self._store.create_binding(team_slug=team_slug, resource_type=resource_type, resource_key=resource_key, actor_email=actor_email)
    async def list_bindings(self, *, team_slug: str | None = None) -> list[ResourceBindingRecord]: return [b for b in self._store.bindings.values() if not team_slug or b.team_slug == team_slug]
    async def update_binding(self, *, binding_id: str, team_slug: str, actor_email: str) -> ResourceBindingRecord: return self._store.update_binding(binding_id=binding_id, team_slug=team_slug, actor_email=actor_email)
    async def delete_binding(self, *, binding_id: str, actor_email: str) -> None: self._store.delete_binding(binding_id=binding_id, actor_email=actor_email)
    async def list_audit_log(self, *, limit: int = 100) -> list[IamAuditRecord]: return list(reversed(self._store.audit_log[-limit:]))
