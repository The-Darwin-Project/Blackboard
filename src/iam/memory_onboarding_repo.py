# BlackBoard/src/iam/memory_onboarding_repo.py
# @ai-rules:
# 1. [Constraint]: <= 100L; mirrors repo_requests.py & repo_onboarding.py parity (JOIN_ROLES, <=10 cap, COALESCE timestamps).
# 2. [Pattern]: Mixed into InMemoryIAMRepository alongside MemoryTeamsMixin with zero import cycles.
"""In-memory onboarding, preferences, join-request, and assistance mixin."""
from __future__ import annotations
from dataclasses import replace
from typing import Sequence
from src.iam.memory_store import MemoryIAMStore, now_utc, require_email
from src.iam.models import ROLE_RANK, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError, IAMValidationError, TeamRole
from src.iam.onboarding_models import JOIN_ROLES, MAX_PENDING_JOIN_REQUESTS_PER_USER, OnboardingInput, OnboardingResult, PreferencesInput, normalize_vcs_username, validate_display_name
from src.iam.records import AssistanceRequestRecord, JoinRequestRecord, TeamMemberRecord, UserRecord, validate_membership_change
class MemoryOnboardingMixin:
    """In-memory join/assistance requests and onboarding/preferences parity mixin."""
    _store: MemoryIAMStore
    def _team_admin_count(self, team_slug: str) -> int:
        return sum(1 for (s, _), m in self._store.memberships.items() if s == team_slug and m.role == "team_admin")
    async def create_join_request(self, *, team_slug: str, requester_email: str, requested_role: TeamRole = "member", message: str = "") -> JoinRequestRecord:
        if requested_role not in JOIN_ROLES: raise AdminGuardrailError("Join request role must be viewer, member, or maintainer")
        norm = require_email(requester_email)
        if team_slug not in self._store.teams or norm not in self._store.users: raise IAMNotFoundError(f"Team or user not found: {team_slug}/{norm}")
        cur_mem = self._store.memberships.get((team_slug, norm))
        if cur_mem and ROLE_RANK.get(cur_mem.role, 0) >= ROLE_RANK.get(requested_role, 0): raise DuplicatePendingRequestError("Already holds requested or higher role on this team")
        pending_slugs = {r.team_slug for r in self._store.join_requests.values() if r.requester_email == norm and r.status == "pending"}
        if team_slug in pending_slugs: raise DuplicatePendingRequestError("Pending join request already exists")
        if len(pending_slugs | {team_slug}) > MAX_PENDING_JOIN_REQUESTS_PER_USER: raise DuplicatePendingRequestError("Maximum 10 pending join requests per user")
        rec = JoinRequestRecord(self._store.next_id("jr"), team_slug, norm, requested_role, message, created_at=now_utc())
        self._store.join_requests[rec.id] = rec; return rec
    async def list_join_requests(self, *, status: str = "pending", team_slugs: Sequence[str] | None = None) -> list[JoinRequestRecord]:
        return [r for r in self._store.join_requests.values() if r.status == status and (team_slugs is None or r.team_slug in team_slugs)]
    async def decide_join_request(self, *, request_id: str, approve: bool, actor_email: str, role: TeamRole | None = None) -> JoinRequestRecord:
        actor, cur = require_email(actor_email), self._store.join_requests.get(request_id)
        if cur is None: raise IAMNotFoundError(f"Join request not found: {request_id}")
        if cur.status != "pending": raise AdminGuardrailError("Join request already decided")
        final_role = role or cur.requested_role
        if final_role not in JOIN_ROLES: raise AdminGuardrailError("Join request decision cannot grant team_admin")
        st = "approved" if approve else "rejected"
        upd = replace(cur, status=st, decided_by=actor, decided_at=now_utc())
        if approve:
            ex = self._store.memberships.get((cur.team_slug, cur.requester_email))
            eff_role = ex.role if (ex and ROLE_RANK.get(ex.role, 0) > ROLE_RANK.get(final_role, 0)) else final_role
            validate_membership_change(action="upsert", role=eff_role, current_role=ex.role if ex else None, current_source=ex.source if ex else None, team_admin_count=self._team_admin_count(cur.team_slug))
            self._store.memberships[(cur.team_slug, cur.requester_email)] = TeamMemberRecord(cur.team_slug, cur.requester_email, eff_role, "idp" if (ex and ex.source == "idp") else "join_request", actor, ex.created_at if ex else now_utc())
        self._store.join_requests[request_id] = upd; self._store.append_audit(actor, f"join_request_{st}", "team_join_request", request_id); return upd
    async def create_assistance_request(self, *, requester_email: str, message: str = "") -> AssistanceRequestRecord: return self._store.create_assistance_request(requester_email=requester_email, message=message)
    async def list_assistance_requests(self, *, status: str = "pending") -> list[AssistanceRequestRecord]: return [r for r in self._store.assistance_requests.values() if r.status == status]
    async def resolve_assistance_request(self, *, request_id: str, actor_email: str, assigned_team_slug: str | None = None, role: TeamRole = "member") -> AssistanceRequestRecord: return self._store.resolve_assistance_request(request_id=request_id, actor_email=actor_email, assigned_team_slug=assigned_team_slug, role=role)
    async def complete_onboarding(self, *, email: str, data: OnboardingInput) -> OnboardingResult:
        norm, dn = require_email(email), validate_display_name(data.display_name)
        gh, gl = normalize_vcs_username(data.github_username, "github"), normalize_vcs_username(data.gitlab_username, "gitlab")
        if not data.ai_governance_ack: raise IAMValidationError("AI governance acknowledgment is required", field="ai_governance_ack")
        if data.default_view not in ("workspace", "ops"): raise IAMValidationError("Invalid default_view", field="default_view")
        if data.default_scope not in ("private", "team", "global"): raise IAMValidationError("Invalid default_scope", field="default_scope")
        slugs = list(dict.fromkeys(s.strip() for s in data.join_team_slugs if s and s.strip()))
        for s in slugs:
            if s not in self._store.teams: raise IAMNotFoundError(f"Team not found: {s}")
        cand = [s for s in slugs if not ((m := self._store.memberships.get((s, norm))) and ROLE_RANK.get(m.role, 0) >= ROLE_RANK["member"])]
        pend = {r.team_slug for r in self._store.join_requests.values() if r.requester_email == norm and r.status == "pending"}
        if len(pend | set(cand)) > MAX_PENDING_JOIN_REQUESTS_PER_USER: raise DuplicatePendingRequestError("Maximum 10 pending join requests per user")
        now, cur = now_utc(), self._store.users.get(norm)
        eff_scope = "private" if (data.default_scope == "global" and not (cur and cur.is_platform_admin)) else data.default_scope
        if cur is None: rec = UserRecord(email=norm, display_name=dn, full_name=dn, onboarding_completed_at=now, ai_governance_ack_at=now, github_username=gh, gitlab_username=gl, default_view=data.default_view, default_scope=eff_scope, last_seen_at=now, created_at=now)
        else: rec = replace(cur, display_name=dn, onboarding_completed_at=cur.onboarding_completed_at or now, ai_governance_ack_at=cur.ai_governance_ack_at or now, github_username=(gh or cur.github_username) if cur.onboarding_completed_at is not None else gh, gitlab_username=(gl or cur.gitlab_username) if cur.onboarding_completed_at is not None else gl, default_view=data.default_view, default_scope=eff_scope, last_seen_at=now)
        self._store.users[norm] = rec
        self._store.workspaces.setdefault(f"private:{norm}", {"id": f"private:{norm}", "scope": "private", "owner_email": norm, "name": norm})
        joins: list[JoinRequestRecord] = []
        for s in cand:
            if s not in pend:
                jr = JoinRequestRecord(self._store.next_id("jr"), s, norm, "member", "", created_at=now)
                self._store.join_requests[jr.id] = jr; joins.append(jr); pend.add(s)
        assist = None
        if data.request_assistance and not any(r.requester_email == norm and r.status == "pending" for r in self._store.assistance_requests.values()):
            assist = AssistanceRequestRecord(self._store.next_id("ar"), norm, (data.assistance_message or "").strip()[:1000], created_at=now)
            self._store.assistance_requests[assist.id] = assist
        self._store.append_audit(norm, "complete_onboarding", "user", norm, {"surface": data.surface, "join_count": len(joins), "assistance": assist is not None})
        return OnboardingResult(user=replace(rec, team_memberships=self._store.claims_for(norm)), created_join_requests=tuple(joins), created_assistance_request=assist)
    async def update_preferences(self, *, email: str, data: PreferencesInput) -> UserRecord:
        norm = require_email(email); cur = self._store.users.get(norm)
        if cur is None: raise IAMNotFoundError(f"User not found: {norm}")
        dn = validate_display_name(data.display_name) if data.display_name is not None else cur.display_name
        gh = None if data.clear_github else (normalize_vcs_username(data.github_username, "github") if data.github_username is not None else cur.github_username)
        gl = None if data.clear_gitlab else (normalize_vcs_username(data.gitlab_username, "gitlab") if data.gitlab_username is not None else cur.gitlab_username)
        if data.default_view is not None and data.default_view not in ("workspace", "ops"): raise IAMValidationError("Invalid default_view", field="default_view")
        if data.default_scope is not None and data.default_scope not in ("private", "team", "global"): raise IAMValidationError("Invalid default_scope", field="default_scope")
        req_scope = data.default_scope if data.default_scope is not None else cur.default_scope
        eff_scope = "private" if (req_scope == "global" and not cur.is_platform_admin) else req_scope
        upd = replace(cur, display_name=dn, github_username=gh, gitlab_username=gl, default_view=data.default_view if data.default_view is not None else cur.default_view, default_scope=eff_scope)
        self._store.users[norm] = upd; self._store.append_audit(norm, "update_preferences", "user", norm)
        return replace(upd, team_memberships=self._store.claims_for(norm))
    async def get_join_request(self, request_id: str) -> JoinRequestRecord | None: return self._store.join_requests.get(request_id)
    async def get_assistance_request(self, request_id: str) -> AssistanceRequestRecord | None: return self._store.assistance_requests.get(request_id)
    async def list_user_requests(self, email: str) -> tuple[list[JoinRequestRecord], list[AssistanceRequestRecord]]:
        norm = require_email(email)
        return (sorted([r for r in self._store.join_requests.values() if r.requester_email == norm and r.status == "pending"], key=lambda r: r.created_at or now_utc()), sorted([r for r in self._store.assistance_requests.values() if r.requester_email == norm and r.status == "pending"], key=lambda r: r.created_at or now_utc()))
    async def list_team_admin_emails(self, team_slug: str) -> list[str]: return sorted(u for (s, u), m in self._store.memberships.items() if s == team_slug and m.role == "team_admin")
    async def list_platform_admin_emails(self) -> list[str]: return sorted(u.email for u in self._store.users.values() if u.is_platform_admin)
