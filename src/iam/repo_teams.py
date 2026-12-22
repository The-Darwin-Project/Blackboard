# BlackBoard/src/iam/repo_teams.py
# @ai-rules:
# 1. [Constraint]: <= 100L; enforces SQL D2 (ON CONFLICT DO NOTHING, idp promo keeps source='idp' while teams.idp_groups non-empty & releases to 'manual' when empty, C6-L6 sole team_admin skip+audit).
# 2. [Pattern]: Uses validate_membership_change from records.py identically to memory_teams_repo.py.
"""PostgreSQL IAM repository helpers for teams, memberships, and SQL D2 IdP reconciliation."""
from __future__ import annotations
import json
from typing import Any, Sequence
import asyncpg
from src.iam.models import IAMError, IAMNotFoundError, MembershipSource, ResourceAlreadyBoundError, TeamRole
from src.iam.pool import IAMDatabasePool
from src.iam.ports import _UNSET
from src.iam.records import TeamMemberRecord, TeamRecord, validate_membership_change
from src.iam.repo_admin import append_audit_log
from src.iam.repo_users import require_email

def row_to_team(row: Any) -> TeamRecord:
    return TeamRecord(row["slug"], row["name"], row["description"], tuple(row["idp_groups"] or ()), row["created_at"], row["slack_channel_id"] if "slack_channel_id" in row else None)

def _eff_src(cur_src: str | None, t_groups: Any) -> str | None:
    has_groups = bool(json.loads(t_groups) if isinstance(t_groups, str) else t_groups)
    return "manual" if (cur_src == "idp" and not has_groups) else cur_src

def _raise_team_unique(exc: asyncpg.UniqueViolationError, slug: str, cid: Any) -> None:
    if getattr(exc, "constraint_name", "") == "uq_teams_slack_channel_id" or "slack_channel_id" in str(exc): raise ResourceAlreadyBoundError(f"Slack channel already bound: {cid}") from exc
    raise IAMError(f"Team conflict: {slug}") from exc

async def create_team(pool: IAMDatabasePool, *, slug: str, name: str, description: str = "", idp_groups: Sequence[str] = (), slack_channel_id: str | None = None, actor_email: str = "system") -> TeamRecord:
    """Create a new team and team workspace; raises IAMError or ResourceAlreadyBoundError on conflict."""
    cid = slack_channel_id or None
    try:
        async with pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow("INSERT INTO teams (slug, name, description, idp_groups, slack_channel_id) VALUES ($1, $2, $3, $4, $5) RETURNING *", slug, name, description, list(idp_groups), cid)
            await conn.execute("INSERT INTO workspaces (id, scope, team_slug, name) VALUES ($1, 'team', $2, $3) ON CONFLICT (id) DO NOTHING", f"team:{slug}", slug, name)
            await append_audit_log(conn, actor_email=actor_email, action="create_team", target_type="team", target_id=slug, detail={"slack_channel_id": cid} if cid else None)
    except asyncpg.UniqueViolationError as exc: _raise_team_unique(exc, slug, cid)
    return row_to_team(row)

async def update_team(pool: IAMDatabasePool, *, slug: str, name: str | None = None, description: str | None = None, idp_groups: Sequence[str] | None = None, slack_channel_id: Any = _UNSET, actor_email: str = "system") -> TeamRecord:
    try:
        async with pool.acquire() as conn, conn.transaction():
            if idp_groups is not None and len(idp_groups) == 0:
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || $1))", slug)
            cur = await conn.fetchrow("SELECT * FROM teams WHERE slug = $1 FOR UPDATE", slug)
            if cur is None: raise IAMNotFoundError(f"Team not found: {slug}")
            new_cid = cur["slack_channel_id"] if slack_channel_id is _UNSET else (slack_channel_id or None)
            old_g = list(cur["idp_groups"] or ())
            new_g = list(idp_groups) if idp_groups is not None else old_g
            row = await conn.fetchrow("UPDATE teams SET name = $2, description = $3, idp_groups = $4, slack_channel_id = $5 WHERE slug = $1 RETURNING *", slug, name if name is not None else cur["name"], description if description is not None else cur["description"], new_g, new_cid)
            if idp_groups is not None and len(idp_groups) == 0:
                promoted = await conn.fetch("UPDATE team_memberships SET source = 'manual' WHERE team_slug = $1 AND source = 'idp' AND role IN ('maintainer', 'team_admin') RETURNING user_email", slug)
                removed = await conn.fetch("DELETE FROM team_memberships WHERE team_slug = $1 AND source = 'idp' AND role NOT IN ('maintainer', 'team_admin') RETURNING user_email", slug)
                if promoted or removed:
                    await append_audit_log(conn, actor_email=actor_email, action="idp_groups_cleared_reconcile", target_type="team", target_id=slug, detail={"promoted": [r["user_email"] for r in promoted], "removed": [r["user_email"] for r in removed]})
            detail = {**({"slack_channel_id": {"old": cur["slack_channel_id"], "new": new_cid}} if new_cid != cur["slack_channel_id"] else {}), **({"idp_groups": {"old": old_g, "new": new_g}} if new_g != old_g else {})}
            await append_audit_log(conn, actor_email=actor_email, action="update_team", target_type="team", target_id=slug, detail=detail or None)
    except asyncpg.UniqueViolationError as exc: _raise_team_unique(exc, slug, slack_channel_id)
    return row_to_team(row)

async def upsert_membership(pool: IAMDatabasePool, *, team_slug: str, user_email: str, role: TeamRole, source: MembershipSource = "manual", actor_email: str = "system") -> TeamMemberRecord:
    """Upsert team membership; source='idp' is locked while teams.idp_groups is non-empty and releases to 'manual' when empty."""
    norm, actor = require_email(user_email), require_email(actor_email)
    try:
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || $1))", team_slug)
            cur = await conn.fetchrow("SELECT role, source FROM team_memberships WHERE team_slug = $1 AND user_email = $2 FOR UPDATE", team_slug, norm)
            cnt = int(await conn.fetchval("SELECT COUNT(*) FROM team_memberships WHERE team_slug = $1 AND role = 'team_admin'", team_slug))
            t_groups = await conn.fetchval("SELECT idp_groups FROM teams WHERE slug = $1", team_slug)
            eff_cur = _eff_src(cur["source"], t_groups) if cur else None
            validate_membership_change(action="upsert", role=role, current_role=cur["role"] if cur else None, current_source=eff_cur, team_admin_count=cnt)
            eff_src = "idp" if eff_cur == "idp" else source
            row = await conn.fetchrow("INSERT INTO team_memberships (team_slug, user_email, role, source, granted_by) VALUES ($1, $2, $3, $4, $5) ON CONFLICT (team_slug, user_email) DO UPDATE SET role = EXCLUDED.role, source = EXCLUDED.source, granted_by = EXCLUDED.granted_by RETURNING *", team_slug, norm, role, eff_src, actor)
            await append_audit_log(conn, actor_email=actor, action="upsert_membership", target_type="team_membership", target_id=f"{team_slug}:{norm}", detail={"role": role, "source": eff_src})
    except asyncpg.ForeignKeyViolationError as exc:
        raise IAMNotFoundError(f"Team or user not found: {team_slug}/{norm}") from exc
    return TeamMemberRecord(row["team_slug"], row["user_email"], row["role"], row["source"], row["granted_by"], row["created_at"])

async def remove_membership(pool: IAMDatabasePool, *, team_slug: str, user_email: str, actor_email: str = "system", force: bool = False) -> None:
    """Remove membership; source='idp' is locked (409) while teams.idp_groups is non-empty and releases to 'manual' when empty."""
    norm, actor = require_email(user_email), require_email(actor_email)
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || $1))", team_slug)
        cur = await conn.fetchrow("SELECT role, source FROM team_memberships WHERE team_slug = $1 AND user_email = $2 FOR UPDATE", team_slug, norm)
        if cur is None: raise IAMNotFoundError(f"Membership not found: {team_slug}:{norm}")
        t_groups = await conn.fetchval("SELECT idp_groups FROM teams WHERE slug = $1", team_slug)
        eff_source = _eff_src(cur["source"], t_groups)
        cnt = int(await conn.fetchval("SELECT COUNT(*) FROM team_memberships WHERE team_slug = $1 AND role = 'team_admin'", team_slug))
        validate_membership_change(action="remove", role=None, current_role=cur["role"], current_source=eff_source, team_admin_count=cnt, force=force)
        await conn.execute("DELETE FROM team_memberships WHERE team_slug = $1 AND user_email = $2", team_slug, norm)
        await append_audit_log(conn, actor_email=actor, action="remove_membership", target_type="team_membership", target_id=f"{team_slug}:{norm}")

async def delete_team(pool: IAMDatabasePool, slug: str, actor_email: str = "system") -> None:
    if slug == "global": raise IAMError("Cannot delete global team")
    async with pool.acquire() as conn:
        async with conn.transaction():
            res = await conn.execute("DELETE FROM teams WHERE slug = $1", slug)
            if res == "DELETE 0": raise IAMNotFoundError(f"Team not found: {slug}")
            await append_audit_log(conn, actor_email=actor_email, action="delete_team", target_type="team", target_id=slug)
