# BlackBoard/src/iam/schema_v4.py
# @ai-rules:
# 1. [Constraint]: <= 100L; version-gated v4 schema migration executed inside ensure_iam_schema() advisory lock.
# 2. [Pattern]: Drops all matching pg_constraint resource_type checks before adding named chk_team_resource_bindings_resource_type.
"""Version-gated PostgreSQL 16 schema v4 migration for multi-instance ArgoCD registry."""
from __future__ import annotations

from typing import Any

_CONSTRAINT_QUERY = """
SELECT conname FROM pg_constraint
WHERE conrelid = 'team_resource_bindings'::regclass
  AND contype = 'c'
  AND pg_get_constraintdef(oid) LIKE '%resource_type%'
"""

_ADD_BINDING_CHECK_SQL = """
ALTER TABLE team_resource_bindings
ADD CONSTRAINT chk_team_resource_bindings_resource_type
CHECK (
    resource_type IN (
        'service', 'gitlab_repo', 'github_repo',
        'kargo_project', 'argocd_app', 'argocd_instance', 'ci_job', 'jira_project'
    )
)
"""

_ARGOCD_TABLES_DDL = """
CREATE TABLE IF NOT EXISTS argocd_instances (
    slug TEXT PRIMARY KEY CHECK (slug ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'),
    display_name TEXT NOT NULL DEFAULT '',
    server_url TEXT NOT NULL DEFAULT '',
    secret_name TEXT NOT NULL CHECK (secret_name ~ '^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$'),
    insecure_tls BOOLEAN NOT NULL DEFAULT FALSE,
    access_mode TEXT NOT NULL DEFAULT 'readonly' CHECK (access_mode IN ('readonly', 'readwrite')),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    alerting_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    app_namespace_filter TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS argocd_instance_seed_meta (
    id INT PRIMARY KEY CHECK (id = 1),
    seeded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


async def apply_schema_v4(conn: Any) -> bool:
    """Update binding CHECK for argocd_instance and create ArgoCD registry tables once."""
    inserted = await conn.fetchval(
        "INSERT INTO iam_schema_version (version) VALUES (4) ON CONFLICT DO NOTHING RETURNING version",
        timeout=30.0,
    )
    if inserted != 4:
        return False

    rows = await conn.fetch(_CONSTRAINT_QUERY, timeout=30.0)
    for row in rows:
        conname = row["conname"]
        if conname:
            await conn.execute(
                f"ALTER TABLE team_resource_bindings DROP CONSTRAINT IF EXISTS {_quote_ident(str(conname))}",
                timeout=30.0,
            )
    await conn.execute(
        "ALTER TABLE team_resource_bindings DROP CONSTRAINT IF EXISTS chk_team_resource_bindings_resource_type",
        timeout=30.0,
    )
    await conn.execute(_ADD_BINDING_CHECK_SQL, timeout=30.0)
    await conn.execute(_ARGOCD_TABLES_DDL, timeout=30.0)
    return True
