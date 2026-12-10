# BlackBoard/src/iam/schema_v3.py
# @ai-rules:
# 1. [Constraint]: <= 100L; version-gated v3 schema migration executed inside ensure_iam_schema() advisory lock.
# 2. [Pattern]: Uses iam_schema_version (version=3) ON CONFLICT DO NOTHING RETURNING version so DDL runs once.
"""Version-gated PostgreSQL 16 schema v3 migration for team Slack channel bindings."""
from __future__ import annotations

from typing import Any

SCHEMA_V3_SQL = """
ALTER TABLE teams ADD COLUMN IF NOT EXISTS slack_channel_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_teams_slack_channel_id
    ON teams (slack_channel_id) WHERE slack_channel_id IS NOT NULL;
"""


async def apply_schema_v3(conn: Any) -> bool:
    """Add teams.slack_channel_id and its partial unique index once when version 3 is inserted."""
    inserted = await conn.fetchval(
        "INSERT INTO iam_schema_version (version) VALUES (3) ON CONFLICT (version) DO NOTHING RETURNING version",
        timeout=30.0,
    )
    if inserted != 3:
        return False
    await conn.execute(SCHEMA_V3_SQL, timeout=30.0)
    return True
