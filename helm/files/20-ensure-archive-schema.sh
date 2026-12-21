#!/usr/bin/env bash
# BlackBoard/helm/files/20-ensure-archive-schema.sh
# @ai-rules:
# 1. [Constraint]: Keep <= 100L; sourced under bash -eu (ZERO exit!). Non-fatal D-6 behavior.
# 2. [Pattern]: Pre-creates darwin_events tables/indexes owned by owner so DML-only roles skip DDL.
# 3. [Gotcha]: Match src/state/archive_schema.py DDL; grant schema before role switch.

_darwin_ensure_archive_schema() {
  local LC_ALL=C owner psql_user archive_db rc=0
  owner="${POSTGRESQL_USER:-${POSTGRES_USER:-darwin}}"
  psql_user="${POSTGRES_USER:-postgres}"
  archive_db="${ARCHIVE_PG_DB:-darwin_events}"

  if [[ ! "$owner" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]]; then
    echo "[WARN] archive schema init skipped: invalid owner '$owner'" >&2
    return 0
  fi
  if [[ ! "$psql_user" =~ ^[a-zA-Z0-9_.-]{1,63}$ ]]; then
    echo "[WARN] archive schema init skipped: invalid psql user '$psql_user'" >&2
    return 0
  fi
  if [[ ! "$archive_db" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]]; then
    echo "[WARN] archive schema init skipped: invalid archive db '$archive_db'" >&2
    return 0
  fi

  if psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$archive_db" \
    -v owner="$owner" <<'EOF'
BEGIN;
SELECT pg_advisory_xact_lock(29830001);
SELECT format('GRANT USAGE, CREATE ON SCHEMA public TO %I', :'owner')\gexec
SELECT format('SET LOCAL ROLE %I', :'owner')\gexec
SET LOCAL search_path = public, pg_catalog;
CREATE TABLE IF NOT EXISTS closed_events (
  event_id TEXT COLLATE "C" PRIMARY KEY,
  source TEXT NOT NULL,
  service TEXT NOT NULL,
  status TEXT NOT NULL,
  workspace_scope TEXT,
  team_id TEXT,
  workspace_id TEXT,
  created_by_email TEXT,
  closed_at DOUBLE PRECISION,
  closed_score DOUBLE PRECISION NOT NULL,
  doc_version BIGINT NOT NULL DEFAULT 0,
  followup_from TEXT,
  has_binary BOOLEAN NOT NULL DEFAULT FALSE,
  binary_pruned_at TIMESTAMPTZ,
  summary_json JSONB NOT NULL,
  document_json JSONB NOT NULL,
  archived_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
SELECT 'ALTER TABLE closed_events ADD COLUMN IF NOT EXISTS raw_sha1 TEXT'
  WHERE NOT EXISTS (SELECT 1 FROM pg_attribute
    WHERE attrelid = 'public.closed_events'::regclass
      AND attname = 'raw_sha1' AND NOT attisdropped)\gexec
CREATE TABLE IF NOT EXISTS closed_reports (
  report_id TEXT COLLATE "C" PRIMARY KEY,
  event_id TEXT COLLATE "C" NOT NULL,
  service TEXT,
  workspace_scope TEXT,
  team_id TEXT,
  workspace_id TEXT,
  created_by_email TEXT,
  indexed_at DOUBLE PRECISION NOT NULL,
  meta_json JSONB NOT NULL,
  markdown TEXT NOT NULL,
  archived_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS closed_events_score_idx
  ON closed_events (closed_score DESC, event_id COLLATE "C" DESC);
CREATE INDEX IF NOT EXISTS closed_events_service_idx ON closed_events (service, closed_score DESC);
CREATE INDEX IF NOT EXISTS closed_events_workspace_idx
  ON closed_events (workspace_id, closed_score DESC);
CREATE INDEX IF NOT EXISTS closed_events_followup_idx
  ON closed_events (followup_from) WHERE followup_from IS NOT NULL;
CREATE INDEX IF NOT EXISTS closed_events_binary_prune_idx
  ON closed_events (closed_at) WHERE has_binary AND binary_pruned_at IS NULL;
CREATE INDEX IF NOT EXISTS closed_reports_indexed_idx
  ON closed_reports (indexed_at DESC, report_id COLLATE "C" DESC);
CREATE INDEX IF NOT EXISTS closed_reports_event_idx ON closed_reports (event_id);
CREATE INDEX IF NOT EXISTS closed_reports_service_idx ON closed_reports (service, indexed_at DESC);
COMMIT;
EOF
  then :; else
    rc=$?
    echo "[WARN] archive schema init failed for '$archive_db' (rc=$rc; non-fatal)" >&2
  fi
  return 0
}

_darwin_ensure_archive_schema || echo "[WARN] archive schema init failed (non-fatal)" >&2
