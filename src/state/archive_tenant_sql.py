# BlackBoard/src/state/archive_tenant_sql.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure SQL text only (no asyncpg/redis/fastapi/src.iam imports).
# 2. [Pattern]: ONE tenant predicate template shared by the closed-event and closed-report cold
#    list queries (M2); placeholder numbers are bound at import time -- never user data.
# 3. [Constraint]: Parameterized SQL only; tenant args come from archive_tenant_filter
#    .tenant_sql_args (flag, allow_global, team_ids, private ws id, owner email).
# 4. [Gotcha]: memory twins mirror this via archive_tenant_filter.matches_tenant_filter; btrim
#    set = Python str.strip() ASCII whitespace incl. \x1c-\x1f (prefilter stays a superset).
"""Shared tenant-prefilter SQL for cold archive list queries (VMER-2983 fix pass A, M2)."""
from __future__ import annotations

_TENANT_TEMPLATE = r"""({flag}::boolean IS NOT TRUE
    OR workspace_scope IS NULL OR workspace_scope = ''
    OR ({glob}::boolean AND workspace_scope = 'global')
    OR (workspace_scope = 'team' AND team_id = ANY({teams}::text[]))
    OR (workspace_scope = 'private' AND (workspace_id = {ws}::text
        OR coalesce(btrim(created_by_email, E' \t\n\r\f\v\x1c\x1d\x1e\x1f'), '') = ''
        OR lower(btrim(created_by_email, E' \t\n\r\f\v\x1c\x1d\x1e\x1f')) = {email}::text)))"""


def tenant_predicate_sql(first: int) -> str:
    """Tenant predicate over positional params $first..$first+4 (static, import-time)."""
    keys = ("flag", "glob", "teams", "ws", "email")
    return _TENANT_TEMPLATE.format(**{k: f"${first + i}" for i, k in enumerate(keys)})


LIST_CLOSED_SQL = r"""SELECT summary_json, closed_score FROM closed_events
WHERE ($1::float8 IS NULL OR (closed_score, event_id) < ($1::float8, COALESCE($2::text, '')))
  AND ($3::text IS NULL OR service = $3::text)
  AND ($4::text IS NULL OR strpos(lower(summary_json::text), lower($4::text)) > 0)
  AND """ + tenant_predicate_sql(6) + r"""
ORDER BY closed_score DESC, event_id DESC LIMIT $5"""

LIST_REPORTS_SQL = r"""SELECT meta_json, indexed_at FROM closed_reports
WHERE ($1::float8 IS NULL OR (indexed_at, report_id) < ($1::float8, COALESCE($2::text, '')))
  AND ($3::text IS NULL OR service = $3::text)
  AND """ + tenant_predicate_sql(5) + r"""
ORDER BY indexed_at DESC, report_id DESC LIMIT $4"""
