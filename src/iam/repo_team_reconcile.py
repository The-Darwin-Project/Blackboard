# BlackBoard/src/iam/repo_team_reconcile.py
# @ai-rules:
# 1. [Constraint]: Pure SQL D2 IdP reconciliation logic extracted to meet 100L budget.
"""PostgreSQL IAM repository helpers for SQL D2 IdP reconciliation."""
from __future__ import annotations

from typing import Sequence
from src.iam.pool import IAMDatabasePool
from src.iam.repo_admin import append_audit_log
from src.iam.repo_users import require_email


async def reconcile_idp_memberships(pool: IAMDatabasePool, email: str, matched_team_slugs: Sequence[str], revocable_team_slugs: Sequence[str]) -> None:
    norm, matched, revocable = require_email(email), list(dict.fromkeys(matched_team_slugs)), list(dict.fromkeys(revocable_team_slugs))
    all_teams = sorted(list(set(matched) | set(revocable)))
    
    async with pool.acquire() as conn:
        async with conn.transaction():
            if all_teams:
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || s)) FROM unnest($1::text[]) AS s ORDER BY s", all_teams)
                
            if matched:
                inserted = await conn.fetch("INSERT INTO team_memberships (team_slug, user_email, role, source, granted_by) SELECT t.slug, $2, 'member', 'idp', 'idp_sync' FROM teams t WHERE t.slug = ANY($1::text[]) ON CONFLICT (team_slug, user_email) DO NOTHING RETURNING team_slug", matched, norm)
                for r in inserted:
                    await append_audit_log(conn, actor_email="idp_sync", action="idp_membership_grant", target_type="team_membership", target_id=f"{r['team_slug']}:{norm}", detail={"role": "member", "source": "idp"})
            if revocable:
                skipped = await conn.fetch("SELECT tm.team_slug FROM team_memberships tm WHERE tm.user_email = $1 AND tm.source = 'idp' AND tm.team_slug = ANY($2::text[]) AND tm.role = 'team_admin' AND (SELECT COUNT(*) FROM team_memberships m2 WHERE m2.team_slug = tm.team_slug AND m2.role = 'team_admin') <= 1", norm, revocable)
                for r in skipped:
                    await append_audit_log(conn, actor_email="idp_sync", action="idp_revoke_skipped_sole_team_admin", target_type="team_membership", target_id=f"{r['team_slug']}:{norm}")
                
                deleted = await conn.fetch("DELETE FROM team_memberships tm WHERE tm.user_email = $1 AND tm.source = 'idp' AND tm.team_slug = ANY($2::text[]) AND NOT (tm.role = 'team_admin' AND (SELECT COUNT(*) FROM team_memberships m2 WHERE m2.team_slug = tm.team_slug AND m2.role = 'team_admin') <= 1) RETURNING team_slug", norm, revocable)
                for r in deleted:
                    await append_audit_log(conn, actor_email="idp_sync", action="idp_membership_revoke", target_type="team_membership", target_id=f"{r['team_slug']}:{norm}")
