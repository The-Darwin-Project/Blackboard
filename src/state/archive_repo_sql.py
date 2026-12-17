# BlackBoard/src/state/archive_repo_sql.py
# @ai-rules:
# 1. [Constraint]: Static, parameterized SQL only ($1..$N) for PgEventArchiveRepository -- zero f-strings.
# 2. [Pattern]: UPSERT is doc_version-guarded (ON CONFLICT ... WHERE stored < EXCLUDED); stale -> no row.
#    raw_sha1 ($16) = sha1 of the raw Redis JSON string (D-2); a winning upsert replaces it (NULL = legacy).
# 3. [Pattern]: 90d prune selects FOR UPDATE SKIP LOCKED; raw_sha1 is kept (it hashes the warm original).
"""SQL statements for the closed_events cold archive (VMER-2983)."""
from __future__ import annotations

UPSERT_EVENT_SQL = """INSERT INTO closed_events (event_id, source, service, status, workspace_scope,
  team_id, workspace_id, created_by_email, closed_at, closed_score, doc_version, followup_from,
  has_binary, summary_json, document_json, raw_sha1)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)
ON CONFLICT (event_id) DO UPDATE SET source = EXCLUDED.source, service = EXCLUDED.service,
  status = EXCLUDED.status, workspace_scope = EXCLUDED.workspace_scope, team_id = EXCLUDED.team_id,
  workspace_id = EXCLUDED.workspace_id, created_by_email = EXCLUDED.created_by_email,
  closed_at = EXCLUDED.closed_at, closed_score = EXCLUDED.closed_score,
  doc_version = EXCLUDED.doc_version, followup_from = EXCLUDED.followup_from,
  has_binary = EXCLUDED.has_binary, binary_pruned_at = NULL, summary_json = EXCLUDED.summary_json,
  document_json = EXCLUDED.document_json, raw_sha1 = EXCLUDED.raw_sha1, updated_at = now()
WHERE closed_events.doc_version < EXCLUDED.doc_version
RETURNING event_id"""
GET_EVENT_SQL = "SELECT document_json FROM closed_events WHERE event_id = $1"
RAW_SHA1S_SQL = "SELECT event_id, raw_sha1 FROM closed_events WHERE event_id = ANY($1::text[])"
PRUNE_SELECT_SQL = """SELECT event_id, document_json FROM closed_events
WHERE has_binary AND binary_pruned_at IS NULL AND closed_at < $1
ORDER BY closed_at LIMIT $2 FOR UPDATE SKIP LOCKED"""
PRUNE_UPDATE_SQL = """UPDATE closed_events SET document_json = $2,
  summary_json = summary_json || jsonb_build_object('binary_pruned_at', $3::text),
  has_binary = FALSE, binary_pruned_at = now(), updated_at = now() WHERE event_id = $1"""
