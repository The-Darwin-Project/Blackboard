#!/usr/bin/env bash
# BlackBoard/helm/files/10-ensure-databases.sh
# @ai-rules:
# 1. [Constraint]: Keep <= 100L; single source for Helm ConfigMap + Compose. Sourced under bash -eu (ZERO exit!).
# 2. [Pattern]: Wrap in _darwin_ensure_dbs() || WARN; use ${VAR:-}, explicit return 1, -d postgres, psql -v :'var' \gexec.
# 3. [Gotcha]: Never read inherited stdin; set -e is suppressed inside || so every failure must return 1.

_darwin_ensure_dbs() {
  local owner iam_db kg_db archive_db psql_user ident
  owner="${POSTGRESQL_USER:-${POSTGRES_USER:-darwin}}"
  iam_db="${IAM_PG_DB:-darwin_iam}"
  kg_db="${POSTGRESQL_DATABASE:-${POSTGRES_DB:-knowledge_graph}}"
  archive_db="${ARCHIVE_PG_DB:-darwin_events}"
  psql_user="${POSTGRES_USER:-postgres}"

  for ident in "$owner" "$iam_db" "$kg_db" "$archive_db"; do
    if [[ ! "$ident" =~ ^[a-zA-Z_][a-zA-Z0-9_]*$ ]]; then
      echo "[WARN] darwin_iam init skipped: invalid identifier '$ident'" >&2
      return 1
    fi
  done

  psql -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres \
    -v owner="$owner" -v iam_db="$iam_db" -v kg_db="$kg_db" -v archive_db="$archive_db" <<'EOF' || return 1
SELECT format('CREATE DATABASE %I OWNER %I', :'iam_db', :'owner')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'iam_db')\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'kg_db', :'owner')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'kg_db')\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'archive_db', :'owner')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'archive_db')\gexec
EOF
}

_darwin_ensure_dbs || echo "[WARN] darwin_iam init failed (non-fatal)" >&2
