# BlackBoard/src/iam/repo_admin.py
# @ai-rules:
# 1. [Constraint]: <= 100L; uses pg_advisory_xact_lock + FOR UPDATE + validate_admin_demotion.
# 2. [Pattern]: promote_bootstrap_admins uses WHERE users.is_platform_admin_source IS NULL to preserve manual demotions.
"""PostgreSQL IAM repository helpers for platform-admin mutations, bootstrap, and audit logs."""
from __future__ import annotations

from typing import Any, Sequence

from src.iam.models import IAMNotFoundError, normalize_email
from src.iam.pool import IAMDatabasePool
from src.iam.records import IamAuditRecord, UserRecord, validate_admin_demotion
from src.iam.repo_users import fetch_principal, require_email


async def append_audit_log(
    conn: Any, *, actor_email: str, action: str, target_type: str, target_id: str, detail: dict[str, Any] | None = None,
) -> None:
    """Append an immutable IAM audit record on an active connection/transaction."""
    await conn.execute(
        "INSERT INTO iam_audit_log (actor_email, action, target_type, target_id, detail) VALUES ($1, $2, $3, $4, $5)",
        normalize_email(actor_email) or actor_email, action, target_type, target_id, detail or {},
    )


async def set_platform_admin(pool: IAMDatabasePool, *, target_email: str, is_admin: bool, actor_email: str, force: bool = False) -> UserRecord:
    """Toggle platform-admin grant with advisory lock, IdP lock, self-demote & last-admin guards."""
    target, actor = require_email(target_email), require_email(actor_email)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('darwin_iam_admin'))")
            row = await conn.fetchrow("SELECT * FROM users WHERE email = $1 FOR UPDATE", target)
            if row is None:
                raise IAMNotFoundError(f"User not found: {target}")
            cnt = int(await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_platform_admin = TRUE"))
            validate_admin_demotion(
                target_email=target, actor_email=actor, is_admin=is_admin,
                current_source=row["is_platform_admin_source"], current_is_admin=bool(row["is_platform_admin"]),
                admin_count=cnt, force=force,
            )
            await conn.execute(
                "UPDATE users SET is_platform_admin = $2, is_platform_admin_source = 'manual', "
                "default_scope = CASE WHEN NOT $2 AND default_scope = 'global' THEN 'private' ELSE default_scope END WHERE email = $1",
                target, is_admin,
            )
            await append_audit_log(conn, actor_email=actor, action="set_platform_admin", target_type="user", target_id=target, detail={"is_platform_admin": is_admin, "force": force})
    user = await fetch_principal(pool, target)
    assert user is not None
    return user


async def promote_bootstrap_admins(pool: IAMDatabasePool, admin_emails: Sequence[str]) -> int:
    """Seed or promote unclaimed bootstrap admins (WHERE is_platform_admin_source IS NULL)."""
    emails = [e for e in (normalize_email(raw) for raw in admin_emails) if e]
    if not emails:
        return 0
    count = 0
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('darwin_iam_bootstrap'))")
            for email in emails:
                res = await conn.execute(
                    "INSERT INTO users (email, display_name, full_name, is_platform_admin, is_platform_admin_source, default_view) "
                    "VALUES ($1, $2, $2, TRUE, 'bootstrap', 'ops') ON CONFLICT (email) DO UPDATE "
                    "SET is_platform_admin = TRUE, is_platform_admin_source = 'bootstrap', "
                    "default_view = CASE WHEN users.onboarding_completed_at IS NULL THEN 'ops' ELSE users.default_view END "
                    "WHERE users.is_platform_admin_source IS NULL",
                    email, email.split("@", 1)[0],
                )
                await conn.execute("INSERT INTO workspaces (id, scope, owner_email, name) VALUES ($1, 'private', $2, $2) ON CONFLICT (id) DO NOTHING", f"private:{email}", email)
                if not res.endswith("0"):
                    count += 1
    return count


async def list_audit_log(pool: IAMDatabasePool, *, limit: int = 100) -> list[IamAuditRecord]:
    """Return recent IAM audit log entries newest first."""
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM iam_audit_log ORDER BY created_at DESC, id DESC LIMIT $1", limit)
    return [IamAuditRecord(r["id"], r["actor_email"], r["action"], r["target_type"], r["target_id"], dict(r["detail"] or {}), r["created_at"]) for r in rows]


async def count_pending_inbox(pool: IAMDatabasePool, *, is_platform_admin: bool, managed_team_slugs: Sequence[str]) -> int:
    """Count pending join + assistance requests visible to the caller."""
    async with pool.acquire() as conn:
        if is_platform_admin:
            j = await conn.fetchval("SELECT COUNT(*) FROM team_join_requests WHERE status = 'pending'")
            a = await conn.fetchval("SELECT COUNT(*) FROM assistance_requests WHERE status = 'pending'")
            return int(j) + int(a)
        if not managed_team_slugs:
            return 0
        return int(await conn.fetchval("SELECT COUNT(*) FROM team_join_requests WHERE status = 'pending' AND team_slug = ANY($1::text[])", list(managed_team_slugs)))
