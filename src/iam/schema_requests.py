# BlackBoard/src/iam/schema_requests.py
# @ai-rules:
# 1. [Constraint]: Split from schema.py to keep every IAM module <= 100 lines.
# 2. [Constraint]: Uses PG13+ built-in gen_random_uuid() (no CREATE EXTENSION) and partial unique pending indexes.
"""PostgreSQL 16 DDL for IAM join/assistance requests, resource bindings, and audit log."""
from __future__ import annotations

REQUESTS_SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS team_join_requests (
    id TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    team_slug TEXT NOT NULL REFERENCES teams(slug) ON DELETE CASCADE,
    requester_email TEXT NOT NULL REFERENCES users(email) ON DELETE CASCADE,
    requested_role TEXT NOT NULL DEFAULT 'member' CHECK (requested_role IN ('viewer', 'member', 'maintainer')),
    message TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    decided_by TEXT,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_join_req_pending
    ON team_join_requests (team_slug, requester_email) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS assistance_requests (
    id TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    requester_email TEXT NOT NULL REFERENCES users(email) ON DELETE CASCADE,
    message TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'resolved')),
    resolved_by TEXT,
    assigned_team_slug TEXT REFERENCES teams(slug) ON DELETE SET NULL,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_assist_pending_email
    ON assistance_requests (requester_email) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS team_resource_bindings (
    id TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    team_slug TEXT NOT NULL REFERENCES teams(slug) ON DELETE CASCADE,
    resource_type TEXT NOT NULL CHECK (
        resource_type IN (
            'service', 'gitlab_repo', 'github_repo',
            'kargo_project', 'argocd_app', 'argocd_instance', 'ci_job', 'jira_project'
        )
    ),
    resource_key TEXT NOT NULL,
    created_by TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (resource_type, resource_key)
);

CREATE TABLE IF NOT EXISTS iam_audit_log (
    id BIGSERIAL PRIMARY KEY,
    actor_email TEXT NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_iam_audit_created ON iam_audit_log (created_at DESC);
"""
