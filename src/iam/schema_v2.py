# BlackBoard/src/iam/schema_v2.py
# @ai-rules:
# 1. [Constraint]: <= 100L; version-gated v2 schema migration executed inside ensure_iam_schema() advisory lock.
# 2. [Pattern]: Uses iam_schema_version (version=2) ON CONFLICT DO NOTHING RETURNING version so DDL+DML runs once.
"""Version-gated PostgreSQL 16 schema v2 migration for onboarding defaults."""
from __future__ import annotations

from typing import Any


async def apply_schema_v2(conn: Any) -> bool:
    """Migrate default_view to 'workspace' once when iam_schema_version 2 is inserted."""
    inserted = await conn.fetchval(
        "INSERT INTO iam_schema_version (version) VALUES (2) ON CONFLICT (version) DO NOTHING RETURNING version",
        timeout=30.0,
    )
    if inserted != 2:
        return False
    await conn.execute("ALTER TABLE users ALTER COLUMN default_view SET DEFAULT 'workspace'", timeout=30.0)
    await conn.execute(
        "UPDATE users SET default_view = 'workspace' "
        "WHERE onboarding_completed_at IS NULL AND is_platform_admin = FALSE AND default_view = 'ops'",
        timeout=30.0,
    )
    await conn.execute("UPDATE users SET default_view = 'workspace' WHERE default_view NOT IN ('workspace', 'ops')", timeout=30.0)
    await conn.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_users_default_view", timeout=30.0)
    await conn.execute("ALTER TABLE users ADD CONSTRAINT chk_users_default_view CHECK (default_view IN ('workspace', 'ops'))", timeout=30.0)
    return True
