# BlackBoard/src/iam/repo_team_reconcile.py
# @ai-rules:
# 1. [Constraint]: <= 100L; hosts team lookup helpers (ensure/list/get/members) and SQL D2 IdP reconciliation.
"""PostgreSQL IAM repository helpers for team lookups and SQL D2 IdP reconciliation."""
from __future__ import annotations

from typing import Sequence

from src.iam.models import IAMNotFoundError
from src.iam.pool import IAMDatabasePool
from src.iam.records import TeamMemberRecord, TeamRecord
from src.iam.repo_admin import append_audit_log
from src.iam.repo_teams import row_to_team
from src.iam.repo_users import require_email


async def ensure_team(pool: IAMDatabasePool, *, slug: str, name: str, idp_groups: Sequence[str] = ()) -> TeamRecord:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("INSERT INTO teams (slug, name, idp_groups) VALUES ($1, $2, $3) ON CONFLICT (slug) DO NOTHING RETURNING *", slug, name, list(idp_groups))
            if row is None: row = await conn.fetchrow("SELECT * FROM teams WHERE slug = $1", slug)
            if row is None: raise IAMNotFoundError(f"Team not found after ensure: {slug}")
            await conn.execute("INSERT INTO workspaces (id, scope, team_slug, name) VALUES ($1, 'team', $2, $3) ON CONFLICT (id) DO NOTHING", f"team:{slug}", slug, name)
    return row_to_team(row)


async def list_teams(pool: IAMDatabasePool) -> list[TeamRecord]:
    async with pool.acquire() as conn:
        return [row_to_team(r) for r in await conn.fetch("SELECT * FROM teams ORDER BY slug ASC")]


async def get_team(pool: IAMDatabasePool, slug: str) -> TeamRecord | None:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM teams WHERE slug = $1", slug)
        return row_to_team(row) if row is not None else None


async def list_team_members(pool: IAMDatabasePool, team_slug: str) -> list[TeamMemberRecord]:
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM team_memberships WHERE team_slug = $1 ORDER BY user_email ASC", team_slug)
    return [TeamMemberRecord(r["team_slug"], r["user_email"], r["role"], r["source"], r["granted_by"], r["created_at"]) for r in rows]


async def reconcile_idp_memberships(pool: IAMDatabasePool, email: str, matched_team_slugs: Sequence[str], revocable_team_slugs: Sequence[str]) -> None:
    norm, matched, revocable = require_email(email), list(dict.fromkeys(matched_team_slugs)), list(dict.fromkeys(revocable_team_slugs))
    all_teams = sorted(list(set(matched) | set(revocable)))
    async with pool.acquire() as conn:
        async with conn.transaction():
            if all_teams:
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || s)) FROM unnest($1::text[]) AS s ORDER BY s", all_teams)
            if matched:
                inserted = await conn.fetch("INSERT INTO team_memberships (team_slug, user_email, role, source, granted_by) SELECT t.slug, $2, 'member', 'idp', 'idp_sync' FROM teams t WHERE t.slug = ANY($1::text[]) AND jsonb_array_length(t.idp_groups) > 0 ON CONFLICT (team_slug, user_email) DO NOTHING RETURNING team_slug", matched, norm)
                for r in inserted:
                    await append_audit_log(conn, actor_email="idp_sync", action="idp_membership_grant", target_type="team_membership", target_id=f"{r['team_slug']}:{norm}", detail={"role": "member", "source": "idp"})
            if revocable:
                skipped = await conn.fetch("SELECT tm.team_slug FROM team_memberships tm WHERE tm.user_email = $1 AND tm.source = 'idp' AND tm.team_slug = ANY($2::text[]) AND tm.role = 'team_admin' AND (SELECT COUNT(*) FROM team_memberships m2 WHERE m2.team_slug = tm.team_slug AND m2.role = 'team_admin') <= 1", norm, revocable)
                for r in skipped:
                    await append_audit_log(conn, actor_email="idp_sync", action="idp_revoke_skipped_sole_team_admin", target_type="team_membership", target_id=f"{r['team_slug']}:{norm}")
                deleted = await conn.fetch("DELETE FROM team_memberships tm WHERE tm.user_email = $1 AND tm.source = 'idp' AND tm.team_slug = ANY($2::text[]) AND NOT (tm.role = 'team_admin' AND (SELECT COUNT(*) FROM team_memberships m2 WHERE m2.team_slug = tm.team_slug AND m2.role = 'team_admin') <= 1) RETURNING team_slug", norm, revocable)
                for r in deleted:
                    await append_audit_log(conn, actor_email="idp_sync", action="idp_membership_revoke", target_type="team_membership", target_id=f"{r['team_slug']}:{norm}")
