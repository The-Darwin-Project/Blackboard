# BlackBoard/src/iam/memory_teams_repo.py
# @ai-rules:
# 1. [Constraint]: <= 100L; mirrors repo_teams.py SQL D2 + validate_membership_change + C6-L6 sole team_admin skip/audit.
# 2. [Pattern]: Mixed into InMemoryIAMRepository to preserve <= 100L modularity.
"""In-memory team, membership, and SQL D2 reconciliation mixin."""
from __future__ import annotations
from dataclasses import replace
from typing import Any, Sequence
from src.iam.memory_store import MemoryIAMStore, now_utc, require_email
from src.iam.models import IAMError, IAMNotFoundError, MembershipSource, ResourceAlreadyBoundError, TeamRole
from src.iam.ports import _UNSET
from src.iam.records import TeamMemberRecord, TeamRecord, validate_membership_change
class MemoryTeamsMixin:
    """Team and membership operations sharing validate_membership_change with Postgres."""
    _store: MemoryIAMStore
    async def ensure_team(self, *, slug: str, name: str, idp_groups: Sequence[str] = ()) -> TeamRecord:
        self._store.workspaces.setdefault(f"team:{slug}", {"id": f"team:{slug}", "scope": "team", "team_slug": slug, "name": name})
        if (existing := self._store.teams.get(slug)) is not None:
            return existing
        rec = TeamRecord(slug, name, "", tuple(idp_groups), now_utc())
        self._store.teams[slug] = rec
        return rec
    async def delete_team(self, slug: str, actor_email: str = "system") -> None:
        if slug == "global": raise IAMError("Cannot delete global team")
        t = self._store.teams.pop(slug, None)
        if not t: raise IAMNotFoundError(f"Team not found: {slug}")
        for k in [k for k in self._store.memberships if k[0] == slug]: self._store.memberships.pop(k, None)
        self._store.workspaces.pop(f"team:{slug}", None)
        for k in [k for k in self._store.bindings if self._store.bindings[k].team_slug == slug]: self._store.bindings.pop(k, None)
        for k in [k for k in self._store.join_requests if self._store.join_requests[k].team_slug == slug]: self._store.join_requests.pop(k, None)
        for k, r in list(self._store.assistance_requests.items()):
            if r.assigned_team_slug == slug: self._store.assistance_requests[k] = replace(r, assigned_team_slug=None)
        self._store.append_audit(actor_email, "delete_team", "team", slug)
    async def create_team(self, *, slug: str, name: str, description: str = "", idp_groups: Sequence[str] = (), slack_channel_id: str | None = None, actor_email: str = "system") -> TeamRecord:
        if slug in self._store.teams: raise IAMError(f"Team already exists: {slug}")
        cid = slack_channel_id or None
        if cid is not None and any(t.slack_channel_id == cid for t in self._store.teams.values()): raise ResourceAlreadyBoundError(f"Slack channel already bound: {cid}")
        rec = TeamRecord(slug, name, description, tuple(idp_groups), now_utc(), cid)
        self._store.teams[slug] = rec
        self._store.workspaces[f"team:{slug}"] = {"id": f"team:{slug}", "scope": "team", "team_slug": slug, "name": name}
        self._store.append_audit(actor_email, "create_team", "team", slug, {"slack_channel_id": cid} if cid else None)
        return rec
    async def update_team(self, *, slug: str, name: str | None = None, description: str | None = None, idp_groups: Sequence[str] | None = None, slack_channel_id: Any = _UNSET, actor_email: str = "system") -> TeamRecord:
        if (cur := self._store.teams.get(slug)) is None: raise IAMNotFoundError(f"Team not found: {slug}")
        new_cid = cur.slack_channel_id if slack_channel_id is _UNSET else (slack_channel_id or None)
        if new_cid is not None and any(s != slug and t.slack_channel_id == new_cid for s, t in self._store.teams.items()): raise ResourceAlreadyBoundError(f"Slack channel already bound: {new_cid}")
        updated = replace(cur, name=name if name is not None else cur.name, description=description if description is not None else cur.description, idp_groups=tuple(idp_groups) if idp_groups is not None else cur.idp_groups, slack_channel_id=new_cid)
        self._store.teams[slug] = updated
        if idp_groups is not None and len(updated.idp_groups) == 0:
            promoted, removed = [], []
            for k in [k for k in self._store.memberships if k[0] == slug and self._store.memberships[k].source == "idp"]:
                m = self._store.memberships[k]
                if m.role in ("maintainer", "team_admin"): self._store.memberships[k] = replace(m, source="manual"); promoted.append(m.user_email)
                else: del self._store.memberships[k]; removed.append(m.user_email)
            if promoted or removed: self._store.append_audit(actor_email, "idp_groups_cleared_reconcile", "team", slug, {"promoted": promoted, "removed": removed})
        detail = {**({"slack_channel_id": {"old": cur.slack_channel_id, "new": new_cid}} if new_cid != cur.slack_channel_id else {}), **({"idp_groups": {"old": list(cur.idp_groups), "new": list(updated.idp_groups)}} if updated.idp_groups != cur.idp_groups else {})}
        self._store.append_audit(actor_email, "update_team", "team", slug, detail or None)
        return updated
    async def list_teams(self) -> list[TeamRecord]:
        return [self._store.teams[k] for k in sorted(self._store.teams)]
    async def get_team(self, slug: str) -> TeamRecord | None:
        return self._store.teams.get(slug)
    async def list_team_members(self, team_slug: str) -> list[TeamMemberRecord]:
        return [m for (s, _), m in sorted(self._store.memberships.items()) if s == team_slug]
    def _team_admin_count(self, team_slug: str) -> int:
        return sum(1 for (s, _), m in self._store.memberships.items() if s == team_slug and m.role == "team_admin")
    async def upsert_membership(self, *, team_slug: str, user_email: str, role: TeamRole, source: MembershipSource = "manual", actor_email: str = "system") -> TeamMemberRecord:
        norm, actor = require_email(user_email), require_email(actor_email)
        if team_slug not in self._store.teams or norm not in self._store.users: raise IAMNotFoundError(f"Team or user not found: {team_slug}/{norm}")
        cur, t = self._store.memberships.get((team_slug, norm)), self._store.teams[team_slug]
        eff_cur: MembershipSource | None = ("manual" if (cur.source == "idp" and not t.idp_groups) else cur.source) if cur else None
        validate_membership_change(action="upsert", role=role, current_role=cur.role if cur else None, current_source=eff_cur, team_admin_count=self._team_admin_count(team_slug))
        eff: MembershipSource = "idp" if eff_cur == "idp" else source
        rec = TeamMemberRecord(team_slug, norm, role, eff, actor, cur.created_at if cur else now_utc())
        self._store.memberships[(team_slug, norm)] = rec
        self._store.append_audit(actor, "upsert_membership", "team_membership", f"{team_slug}:{norm}", {"role": role, "source": eff})
        return rec
    async def remove_membership(self, *, team_slug: str, user_email: str, actor_email: str = "system", force: bool = False) -> None:
        norm, actor = require_email(user_email), require_email(actor_email)
        if (cur := self._store.memberships.get((team_slug, norm))) is None: raise IAMNotFoundError(f"Membership not found: {team_slug}:{norm}")
        t = self._store.teams.get(team_slug)
        eff_src: MembershipSource = "manual" if (cur.source == "idp" and (t is None or not t.idp_groups)) else cur.source
        validate_membership_change(action="remove", role=None, current_role=cur.role, current_source=eff_src, team_admin_count=self._team_admin_count(team_slug), force=force)
        del self._store.memberships[(team_slug, norm)]
        self._store.append_audit(actor, "remove_membership", "team_membership", f"{team_slug}:{norm}")
    async def reconcile_idp_memberships(self, email: str, matched_team_slugs: Sequence[str], revocable_team_slugs: Sequence[str]) -> None:
        norm = require_email(email)
        for slug in dict.fromkeys(matched_team_slugs):
            if (t := self._store.teams.get(slug)) is not None and t.idp_groups and (slug, norm) not in self._store.memberships:
                self._store.memberships[(slug, norm)] = TeamMemberRecord(slug, norm, "member", "idp", "idp_sync", now_utc())
                self._store.append_audit("idp_sync", "idp_membership_grant", "team_membership", f"{slug}:{norm}")
        for slug in dict.fromkeys(revocable_team_slugs):
            cur = self._store.memberships.get((slug, norm))
            if cur is not None and cur.source == "idp":
                if cur.role == "team_admin" and self._team_admin_count(slug) <= 1:
                    self._store.append_audit("idp_sync", "idp_revoke_skipped_sole_team_admin", "team_membership", f"{slug}:{norm}")
                    continue
                del self._store.memberships[(slug, norm)]
                self._store.append_audit("idp_sync", "idp_membership_revoke", "team_membership", f"{slug}:{norm}")
