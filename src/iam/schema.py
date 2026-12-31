# BlackBoard/src/iam/schema.py
# @ai-rules:
# 1. [Constraint]: Idempotent PG16 DDL inside conn.transaction() + pg_advisory_xact_lock('darwin_iam_ddl').
# 2. [Constraint]: Zero superuser extensions (no CREATE EXTENSION); non-superuser role compatible.
# 3. [Pattern]: IAM_BOOTSTRAP_TEAMS & IAM_BOOTSTRAP_ADMINS seed on startup via bootstrap.py.
"""Authoritative PostgreSQL 16 DDL for core IAM tables and advisory-locked migration."""
from __future__ import annotations

from typing import Any

from src.iam.schema_requests import REQUESTS_SCHEMA_DDL
from src.iam.schema_v2 import apply_schema_v2
from src.iam.schema_v3 import apply_schema_v3
from src.iam.schema_v4 import apply_schema_v4

CORE_SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS iam_schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    email TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT '',
    full_name TEXT NOT NULL DEFAULT '',
    is_platform_admin BOOLEAN NOT NULL DEFAULT FALSE,
    is_platform_admin_source TEXT CHECK (is_platform_admin_source IN ('manual', 'idp', 'bootstrap')),
    onboarding_completed_at TIMESTAMPTZ,
    ai_governance_ack_at TIMESTAMPTZ,
    github_username TEXT,
    gitlab_username TEXT,
    default_view TEXT NOT NULL DEFAULT 'workspace' CONSTRAINT chk_users_default_view CHECK (default_view IN ('workspace', 'ops')),
    default_scope TEXT NOT NULL DEFAULT 'private' CHECK (default_scope IN ('private', 'team', 'global')),
    last_seen_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower ON users (lower(email));

CREATE TABLE IF NOT EXISTS teams (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    idp_groups JSONB NOT NULL DEFAULT '[]'::jsonb,
    slack_channel_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS team_memberships (
    team_slug TEXT NOT NULL REFERENCES teams(slug) ON DELETE CASCADE,
    user_email TEXT NOT NULL REFERENCES users(email) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('viewer', 'member', 'maintainer', 'team_admin')),
    source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('idp', 'manual', 'join_request', 'bootstrap')),
    granted_by TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (team_slug, user_email)
);
CREATE INDEX IF NOT EXISTS idx_team_memberships_user ON team_memberships (user_email);

CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL CHECK (scope IN ('private', 'team', 'global')),
    owner_email TEXT REFERENCES users(email) ON DELETE CASCADE,
    team_slug TEXT REFERENCES teams(slug) ON DELETE CASCADE,
    name TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


async def ensure_iam_schema(conn: Any) -> None:
    """Create all IAM tables and indexes atomically under a transactional advisory lock."""
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtext('darwin_iam_ddl'))", timeout=30.0)
        await conn.execute(CORE_SCHEMA_DDL, timeout=30.0)
        await conn.execute(REQUESTS_SCHEMA_DDL, timeout=30.0)
        await conn.execute(
            "INSERT INTO iam_schema_version (version) VALUES (1) ON CONFLICT (version) DO NOTHING",
            timeout=30.0,
        )
        await apply_schema_v2(conn)
        await apply_schema_v3(conn)
        await apply_schema_v4(conn)
