# BlackBoard/src/iam/memory_repo.py
# @ai-rules:
# 1. [Constraint]: <= 100L; InMemoryIAMRepository implementing IAMRepositoryPort with full PG parity.
# 2. [Pattern]: Reuses validate_admin_demotion, MemoryTeamsMixin & MemoryOnboardingMixin so unit parity mirrors PG16 behavior.
"""In-memory IAM repository adapter for fast unit and ATDD parity testing."""
from __future__ import annotations
from dataclasses import replace
from typing import Sequence
from src.iam.memory_onboarding_repo import MemoryOnboardingMixin
from src.iam.memory_store import MemoryIAMStore, now_utc, require_email
from src.iam.memory_teams_repo import MemoryTeamsMixin
from src.iam.models import AdminSource, IAMNotFoundError, ResourceType, normalize_email
from src.iam.records import IamAuditRecord, ResourceBindingRecord, UserRecord, validate_admin_demotion
class InMemoryIAMRepository(MemoryTeamsMixin, MemoryOnboardingMixin):
    """In-memory adapter implementing IAMRepositoryPort."""
    def __init__(self) -> None: self._store = MemoryIAMStore()
    async def ensure_schema(self) -> None: return None
    async def upsert_jit_user(self, *, email: str, display_name: str = "", full_name: str = "", is_platform_admin: bool = False, is_platform_admin_source: AdminSource | None = None, touch_last_seen: bool = True) -> UserRecord:
        norm = require_email(email)
        cur = self._store.users.get(norm)
        if cur is None:
            if is_platform_admin and is_platform_admin_source == "idp":
                self._store.append_audit("idp_sync", "idp_admin_change", "user", norm, {"is_platform_admin": True})
            rec = UserRecord(email=norm, display_name=display_name, full_name=full_name, is_platform_admin=is_platform_admin, is_platform_admin_source=is_platform_admin_source, default_view="ops" if is_platform_admin else "workspace", last_seen_at=now_utc(), created_at=now_utc())
        else:
            src, new_admin, new_src = cur.is_platform_admin_source, cur.is_platform_admin, cur.is_platform_admin_source
            if src == "idp" and cur.is_platform_admin and not is_platform_admin and sum(1 for u in self._store.users.values() if u.is_platform_admin) <= 1:
                self._store.append_audit("idp_sync", "idp_admin_revoke_skipped_sole_admin", "user", norm, {"reason": "sole_platform_admin"})
            elif src in (None, "idp") and (is_platform_admin_source == "idp" or (src == "idp" and not is_platform_admin)):
                new_admin, new_src = is_platform_admin, (is_platform_admin_source if is_platform_admin else None)
            if new_admin != cur.is_platform_admin:
                self._store.append_audit("idp_sync", "idp_admin_change", "user", norm, {"is_platform_admin": new_admin})
            eff_display = cur.display_name if (cur.onboarding_completed_at is not None and cur.display_name) else (display_name or cur.display_name)
            eff_view = "ops" if (not cur.is_platform_admin and new_admin and cur.onboarding_completed_at is None) else cur.default_view
            eff_scope = "private" if (not new_admin and cur.default_scope == "global") else cur.default_scope
            rec = replace(cur, display_name=eff_display, full_name=full_name, is_platform_admin=new_admin, is_platform_admin_source=new_src, default_view=eff_view, default_scope=eff_scope, last_seen_at=now_utc() if touch_last_seen else cur.last_seen_at)
        self._store.users[norm] = rec
        await self.ensure_private_workspace(norm)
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
        eff_scope = "private" if (not is_admin and cur.default_scope == "global") else cur.default_scope
        self._store.users[target] = replace(cur, is_platform_admin=is_admin, is_platform_admin_source="manual", default_scope=eff_scope)
        self._store.append_audit(actor, "set_platform_admin", "user", target, {"is_platform_admin": is_admin, "force": force})
        return replace(self._store.users[target], team_memberships=self._store.claims_for(target))
    async def promote_bootstrap_admins(self, admin_emails: Sequence[str]) -> int:
        count = 0
        for norm in (normalize_email(raw) for raw in admin_emails):
            if not norm: continue
            cur = self._store.users.get(norm)
            if cur is None:
                self._store.users[norm] = UserRecord(email=norm, display_name=norm.split("@", 1)[0], full_name=norm.split("@", 1)[0], is_platform_admin=True, is_platform_admin_source="bootstrap", default_view="ops", created_at=now_utc()); count += 1
            elif cur.is_platform_admin_source is None:
                self._store.users[norm] = replace(cur, is_platform_admin=True, is_platform_admin_source="bootstrap", default_view="ops" if cur.onboarding_completed_at is None else cur.default_view); count += 1
            await self.ensure_private_workspace(norm)
        return count
    async def count_pending_inbox(self, *, is_platform_admin: bool, managed_team_slugs: Sequence[str]) -> int:
        if is_platform_admin: return sum(1 for r in self._store.join_requests.values() if r.status == "pending") + sum(1 for r in self._store.assistance_requests.values() if r.status == "pending")
        return sum(1 for r in self._store.join_requests.values() if r.status == "pending" and r.team_slug in managed_team_slugs) if managed_team_slugs else 0
    async def create_binding(self, *, team_slug: str, resource_type: ResourceType, resource_key: str, actor_email: str) -> ResourceBindingRecord: return self._store.create_binding(team_slug=team_slug, resource_type=resource_type, resource_key=resource_key, actor_email=actor_email)
    async def list_bindings(self, *, team_slug: str | None = None) -> list[ResourceBindingRecord]: return [b for b in self._store.bindings.values() if not team_slug or b.team_slug == team_slug]
    async def update_binding(self, *, binding_id: str, team_slug: str, actor_email: str) -> ResourceBindingRecord: return self._store.update_binding(binding_id=binding_id, team_slug=team_slug, actor_email=actor_email)
    async def delete_binding(self, *, binding_id: str, actor_email: str) -> None: self._store.delete_binding(binding_id=binding_id, actor_email=actor_email)
    async def list_audit_log(self, *, limit: int = 100) -> list[IamAuditRecord]: return list(reversed(self._store.audit_log[-limit:]))
