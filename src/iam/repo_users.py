# BlackBoard/src/iam/repo_users.py
# @ai-rules:
# 1. [Constraint]: <= 100L; rejects empty normalized email; preserves manual/bootstrap admin grants & onboarded display_name.
# 2. [Pattern]: Writes users only on L1 miss or profile/idp-admin delta to avoid dead-tuple churn.
"""PostgreSQL IAM repository helpers for users, workspaces, and principal hydration."""
from __future__ import annotations
from typing import Any
from src.iam.models import AdminSource, IAMValidationError, TeamMembershipClaim, normalize_email
from src.iam.pool import IAMDatabasePool
from src.iam.records import UserRecord
def require_email(email: str | None) -> str:
    norm = normalize_email(email)
    if not norm: raise ValueError("Email must be a non-empty string")
    if "@" not in norm and norm not in ("system", "idp_sync", "admin"): raise IAMValidationError(f"Invalid email format: {email}")
    return norm
def _row_to_user(row: Any, memberships: tuple[TeamMembershipClaim, ...] = ()) -> UserRecord:
    return UserRecord(
        email=row["email"], display_name=row["display_name"], full_name=row["full_name"],
        is_platform_admin=bool(row["is_platform_admin"]), is_platform_admin_source=row["is_platform_admin_source"],
        onboarding_completed_at=row["onboarding_completed_at"], ai_governance_ack_at=row["ai_governance_ack_at"],
        github_username=row["github_username"], gitlab_username=row["gitlab_username"],
        default_view=row.get("default_view", "workspace") if isinstance(row, dict) else row["default_view"],
        default_scope=row["default_scope"], team_memberships=memberships,
        last_seen_at=row["last_seen_at"], created_at=row["created_at"],
    )
async def upsert_jit_user(pool: IAMDatabasePool, *, email: str, display_name: str = "", full_name: str = "", is_platform_admin: bool = False, is_platform_admin_source: AdminSource | None = None, touch_last_seen: bool = True) -> UserRecord:
    """Insert or selectively update user row on profile or IdP-admin delta."""
    norm = require_email(email)
    display_name, full_name = _clean(display_name), _clean(full_name)
    init_view = "ops" if is_platform_admin else "workspace"
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('user:' || $1))", norm)
            row = await conn.fetchrow("SELECT * FROM users WHERE email = $1", norm)
            if row is None:
                row = await conn.fetchrow(
                    "INSERT INTO users (email, display_name, full_name, is_platform_admin, is_platform_admin_source, default_view, last_seen_at) "
                    "VALUES ($1, $2, $3, $4, $5, $6, NOW()) ON CONFLICT (email) DO UPDATE SET display_name = CASE "
                    "WHEN users.onboarding_completed_at IS NOT NULL AND users.display_name <> '' THEN users.display_name "
                    "ELSE COALESCE(NULLIF(EXCLUDED.display_name, ''), users.display_name) END RETURNING *",
                    norm, display_name, full_name, is_platform_admin, is_platform_admin_source, init_view,
                )
                if is_platform_admin and is_platform_admin_source == "idp":
                    await conn.execute("INSERT INTO iam_audit_log (actor_email, action, target_type, target_id, detail) VALUES ('idp_sync', 'idp_admin_change', 'user', $1, $2)", norm, {"is_platform_admin": True})
            else:
                src, old_admin = row["is_platform_admin_source"], bool(row["is_platform_admin"])
                new_admin, new_src = old_admin, src
                if src == "idp" and old_admin and not is_platform_admin:
                    await conn.execute("SELECT pg_advisory_xact_lock(hashtext('darwin_iam_admin'))")
                    row = await conn.fetchrow("SELECT * FROM users WHERE email = $1", norm)
                    src, old_admin = row["is_platform_admin_source"], bool(row["is_platform_admin"])
                    new_admin, new_src = old_admin, src
                    if src in (None, "idp") and old_admin:
                        if int(await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_platform_admin = TRUE")) <= 1:
                            await conn.execute("INSERT INTO iam_audit_log (actor_email, action, target_type, target_id, detail) VALUES ('idp_sync', 'idp_admin_revoke_skipped_sole_admin', 'user', $1, $2)", norm, {"reason": "sole_platform_admin"})
                        else: new_admin, new_src = False, None
                elif src in (None, "idp") and (is_platform_admin_source == "idp" or (src == "idp" and not is_platform_admin)):
                    new_admin, new_src = is_platform_admin, (is_platform_admin_source if is_platform_admin else None)
                cur_display = row["display_name"]
                eff_display = cur_display if (row["onboarding_completed_at"] is not None and cur_display) else (display_name or cur_display)
                if eff_display != cur_display or full_name != row["full_name"] or new_admin != old_admin or new_src != src or touch_last_seen or (not new_admin and row["default_scope"] == "global"):
                    row = await conn.fetchrow(
                        "UPDATE users SET display_name = $2, full_name = $3, is_platform_admin = $4, is_platform_admin_source = $5, "
                        "default_view = CASE WHEN $7 AND onboarding_completed_at IS NULL THEN 'ops' ELSE default_view END, "
                        "default_scope = CASE WHEN NOT $4 AND default_scope = 'global' THEN 'private' ELSE default_scope END, "
                        "last_seen_at = CASE WHEN $6 THEN NOW() ELSE last_seen_at END WHERE email = $1 RETURNING *",
                        norm, eff_display, full_name, new_admin, new_src, touch_last_seen, (not old_admin and new_admin),
                    )
                    if new_admin != old_admin:
                        await conn.execute("INSERT INTO iam_audit_log (actor_email, action, target_type, target_id, detail) VALUES ('idp_sync', 'idp_admin_change', 'user', $1, $2)", norm, {"is_platform_admin": new_admin})
            await conn.execute("INSERT INTO workspaces (id, scope, owner_email, name) VALUES ($1, 'private', $2, $2) ON CONFLICT (id) DO NOTHING", f"private:{norm}", norm)
            m_rows = await conn.fetch("SELECT team_slug, role, source FROM team_memberships WHERE user_email = $1 ORDER BY team_slug", norm)
    return _row_to_user(row, tuple(TeamMembershipClaim(r["team_slug"], r["role"], r["source"]) for r in m_rows))
async def ensure_private_workspace(pool: IAMDatabasePool, email: str) -> str:
    norm = require_email(email); ws_id = f"private:{norm}"
    async with pool.acquire() as conn:
        await conn.execute("INSERT INTO workspaces (id, scope, owner_email, name) VALUES ($1, 'private', $2, $2) ON CONFLICT (id) DO NOTHING", ws_id, norm)
    return ws_id
async def fetch_principal(pool: IAMDatabasePool, email: str) -> UserRecord | None:
    norm = normalize_email(email)
    if not norm: return None
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM users WHERE email = $1", norm)
        if row is None: return None
        m_rows = await conn.fetch("SELECT team_slug, role, source FROM team_memberships WHERE user_email = $1 ORDER BY team_slug", norm)
    return _row_to_user(row, tuple(TeamMembershipClaim(r["team_slug"], r["role"], r["source"]) for r in m_rows))
def _clean(val: str) -> str:
    return "".join(c for c in val if c != "\x00" and not (0xD800 <= ord(c) <= 0xDFFF))[:255] if val else ""
async def list_users(pool: IAMDatabasePool, *, limit: int = 200) -> list[UserRecord]:
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM users ORDER BY email ASC LIMIT $1", limit)
        emails = [r["email"] for r in rows]
        m_rows = await conn.fetch("SELECT team_slug, user_email, role, source FROM team_memberships WHERE user_email = ANY($1::text[]) ORDER BY team_slug", emails) if emails else []
    by_user: dict[str, list[TeamMembershipClaim]] = {}
    for m in m_rows: by_user.setdefault(m["user_email"], []).append(TeamMembershipClaim(m["team_slug"], m["role"], m["source"]))
    return [_row_to_user(r, tuple(by_user.get(r["email"], ()))) for r in rows]
