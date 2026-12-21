#!/usr/bin/env bash
# BlackBoard/helm/files/25-ensure-kg-schema.sh
# @ai-rules:
# 1. [Constraint]: Keep <= 100L; sourced under bash -eu (ZERO exit!). Non-fatal D-6 behavior.
# 2. [Pattern]: Pre-creates knowledge_graph schema owned by owner so DML-only roles skip DDL.
# 3. [Gotcha]: Match src/memory/knowledge_graph.py:_SCHEMA_DDL; grant schema before role switch.

_darwin_ensure_kg_schema() {
  local LC_ALL=C owner psql_user kg_db rc=0
  owner="${POSTGRESQL_USER:-${POSTGRES_USER:-darwin}}"
  psql_user="${POSTGRES_USER:-postgres}"
  kg_db="${POSTGRESQL_DATABASE:-${POSTGRES_DB:-knowledge_graph}}"

  if [[ ! "$owner" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]]; then
    echo "[WARN] kg schema init skipped: invalid owner '$owner'" >&2
    return 0
  fi
  if [[ ! "$psql_user" =~ ^[a-zA-Z0-9_.-]{1,63}$ ]]; then
    echo "[WARN] kg schema init skipped: invalid psql user '$psql_user'" >&2
    return 0
  fi
  if [[ ! "$kg_db" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]]; then
    echo "[WARN] kg schema init skipped: invalid kg db '$kg_db'" >&2
    return 0
  fi

  if psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$kg_db" \
    -v owner="$owner" <<'EOF'
BEGIN;
SELECT pg_advisory_xact_lock(29830002);
SELECT format('GRANT USAGE, CREATE ON SCHEMA public TO %I', :'owner')\gexec
SELECT format('SET LOCAL ROLE %I', :'owner')\gexec
SET LOCAL search_path = public, pg_catalog;
CREATE TABLE IF NOT EXISTS kg_entities (
  id SERIAL PRIMARY KEY,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  properties JSONB DEFAULT '{}',
  summary TEXT DEFAULT '',
  created_at TIMESTAMPTZ DEFAULT NOW(),
  last_seen TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(entity_type, entity_id)
);
CREATE TABLE IF NOT EXISTS kg_relationships (
  id SERIAL PRIMARY KEY,
  from_entity_type TEXT NOT NULL,
  from_entity_id TEXT NOT NULL,
  rel_type TEXT NOT NULL,
  to_entity_type TEXT NOT NULL,
  to_entity_id TEXT NOT NULL,
  evidence TEXT DEFAULT '',
  source_event_id TEXT DEFAULT '',
  source_event_ids JSONB DEFAULT '[]'::jsonb,
  weight REAL DEFAULT 1.0,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  last_seen TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(from_entity_type, from_entity_id, rel_type, to_entity_type, to_entity_id)
);
CREATE INDEX IF NOT EXISTS idx_kg_entities_lookup ON kg_entities(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_rel_from ON kg_relationships(from_entity_type, from_entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_entities_last_seen ON kg_entities(last_seen DESC);
CREATE INDEX IF NOT EXISTS idx_kg_rel_to ON kg_relationships(to_entity_type, to_entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_rel_last_seen ON kg_relationships(last_seen DESC);
SELECT 'ALTER TABLE kg_entities ADD COLUMN IF NOT EXISTS summary TEXT DEFAULT '''''
  WHERE NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'public.kg_entities'::regclass
    AND attname = 'summary' AND NOT attisdropped)\gexec
SELECT 'ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS evidence TEXT DEFAULT '''''
  WHERE NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'public.kg_relationships'::regclass
    AND attname = 'evidence' AND NOT attisdropped)\gexec
SELECT 'ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS source_event_id TEXT DEFAULT '''''
  WHERE NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'public.kg_relationships'::regclass
    AND attname = 'source_event_id' AND NOT attisdropped)\gexec
SELECT 'ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS source_event_ids JSONB DEFAULT ''[]'''
  || '::jsonb'
  WHERE NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'public.kg_relationships'::regclass
    AND attname = 'source_event_ids' AND NOT attisdropped)\gexec
SELECT 'ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS weight REAL DEFAULT 1.0'
  WHERE NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'public.kg_relationships'::regclass
    AND attname = 'weight' AND NOT attisdropped)\gexec
COMMIT;
EOF
  then :; else
    rc=$?
    echo "[WARN] kg schema init failed for '$kg_db' (rc=$rc; non-fatal)" >&2
  fi
  return 0
}

_darwin_ensure_kg_schema || echo "[WARN] kg schema init failed (non-fatal)" >&2
