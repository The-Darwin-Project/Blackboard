#!/usr/bin/env bash
# BlackBoard/helm/files/10-ensure-databases.sh
# @ai-rules:
# 1. [Constraint]: Keep <= 100L; single source for Helm ConfigMap + Compose. Sourced under bash -eu (ZERO exit!).
# 2. [Pattern]: Validate owner/psql_user first, isolate per-DB _ensure_one_db calls with rc accumulation, -d postgres, psql -v :'var' \gexec.
# 3. [Gotcha]: Never read inherited stdin; set -e is suppressed inside || so every failure must return 1.

_ensure_one_db() {
  local psql_user="$1" owner="$2" db="$3"
  if [[ ! "$db" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]]; then
    echo "[WARN] database '$db' init skipped: invalid database identifier '$db'" >&2
    return 1
  fi
  if ! psql -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres \
    -v owner="$owner" -v db="$db" <<'EOF'
SELECT format('CREATE DATABASE %I OWNER %I', :'db', :'owner')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db')\gexec
EOF
  then
    echo "[WARN] darwin_iam init failed for database '$db' (non-fatal)" >&2
    return 1
  fi
}

_darwin_ensure_dbs() {
  local owner iam_db kg_db archive_db psql_user ident db rc=0
  owner="${POSTGRESQL_USER:-${POSTGRES_USER:-darwin}}"
  iam_db="${IAM_PG_DB:-darwin_iam}"
  kg_db="${POSTGRESQL_DATABASE:-${POSTGRES_DB:-knowledge_graph}}"
  archive_db="${ARCHIVE_PG_DB:-darwin_events}"
  psql_user="${POSTGRES_USER:-postgres}"

  if [[ ! "$owner" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]]; then
    echo "[WARN] darwin_iam init skipped: invalid owner identifier '$owner'" >&2
    return 1
  fi
  if [[ ! "$psql_user" =~ ^[a-zA-Z0-9_.-]{1,63}$ ]]; then
    echo "[WARN] darwin_iam init skipped: invalid psql user '$psql_user'" >&2
    return 1
  fi

  for db in "$iam_db" "$kg_db" "$archive_db"; do
    _ensure_one_db "$psql_user" "$owner" "$db" || rc=1
  done
  return "$rc"
}

_darwin_ensure_dbs || echo "[WARN] darwin_iam init failed (non-fatal)" >&2
