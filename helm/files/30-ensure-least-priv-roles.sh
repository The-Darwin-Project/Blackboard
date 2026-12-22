#!/usr/bin/env bash
# BlackBoard/helm/files/30-ensure-least-priv-roles.sh
# @ai-rules:
# 1. [Constraint]: Keep <= 100L; sourced under bash -eu (ZERO exit!). Non-fatal D-6 behavior.
# 2. [Security]: Atomic 5-DB PUBLIC revoke BEFORE roles; \getenv + log suppression + member revoke.
# 3. [Gotcha]: _DARWIN_ROLES_ABORTED and _DARWIN_ROLES_SKIPPED are top-level globals shared with 35-.
_DARWIN_ROLES_ABORTED=0
_DARWIN_ROLES_SKIPPED=0
_lp30_bad_role() {
  local LC_ALL=C r="$1" owner="$2" psql_user="$3" rl="${1,,}"
  [[ ! "$r" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]] && return 0
  [[ "$rl" == "${owner,,}" || "$rl" == "${psql_user,,}" ]] && return 0
  case "$rl" in darwin|postgres|public|pg_*) return 0 ;; esac
  return 1
}
_lp30_bad_db() {
  local LC_ALL=C d="$1" dl="${1,,}"
  [[ ! "$d" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]] && return 0
  case "$dl" in postgres|template0|template1) return 0 ;; esac
  return 1
}
_lp30_sync_role() {
  local psql_user="$1" role="$2" file="$3" bad pw rc=0
  if [[ ! -e "$file" ]]; then
    if [[ -z "${KG_RW_USER:-}" && "$role" == "darwin_kg_rw" ]]; then echo "[INFO] role '$role' secret file absent; skipping" >&2
    else echo "[WARN] role '$role' secret file absent; skipping" >&2; fi
    return 0
  fi
  [[ ! -f "$file" || ! -r "$file" ]] && { echo "[WARN] role '$role' secret file unreadable; skipping" >&2; return 0; }
  [[ ! -s "$file" ]] && { echo "[WARN] role '$role' secret file empty; skipping" >&2; return 0; }
  bad="$(LC_ALL=C tr -cd '\000\r\n' < "$file" | wc -c)"
  [[ "${bad//[[:space:]]/}" != "0" ]] && { echo "[WARN] role '$role' secret file contains CR/LF/NUL; skipping" >&2; return 0; }
  pw="$(cat "$file")"
  [[ -z "${pw//[[:space:]]/}" ]] && { echo "[WARN] role '$role' secret file whitespace-only; skipping" >&2; return 0; }
  if _DARWIN_PW="$pw" psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres -v role="$role" 2>/dev/null <<'EOF'
SET password_encryption = 'scram-sha-256';
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
SET log_min_duration_statement = -1;
SET log_min_duration_sample = -1;
SET log_transaction_sample_rate = 0;
\getenv pw _DARWIN_PW
SELECT format(CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'role') THEN 'ALTER ROLE %1$I WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %2$L' ELSE 'CREATE ROLE %1$I WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %2$L' END, :'role', :'pw')\gexec
SELECT format('REVOKE %I FROM %I', r.rolname, :'role') FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid WHERE m.member = (SELECT oid FROM pg_roles WHERE rolname = :'role')\gexec
EOF
  then :; else rc=$?; fi
  unset _DARWIN_PW pw
  [[ "$rc" -ne 0 ]] && echo "[WARN] role '$role' sync failed (rc=$rc; non-fatal)" >&2
  return 0
}
_darwin_ensure_least_priv_roles() {
  local LC_ALL=C secret_dir owner iam_db kg_db archive_db psql_user rw ro kg_rw f found=0 rc=0
  secret_dir="${PG_ROLES_SECRET_DIR:-/var/run/secrets/darwin-pg-roles}"
  owner="${POSTGRESQL_USER:-${POSTGRES_USER:-darwin}}"
  iam_db="${IAM_PG_DB:-darwin_iam}" kg_db="${POSTGRESQL_DATABASE:-${POSTGRES_DB:-knowledge_graph}}"
  archive_db="${ARCHIVE_PG_DB:-darwin_events}" psql_user="${POSTGRES_USER:-postgres}"
  rw="${ARCHIVE_RW_USER:-darwin_archive_rw}" ro="${ARCHIVE_RO_USER:-darwin_archive_ro}" kg_rw="${KG_RW_USER:-darwin_kg_rw}"
  if [[ ! -d "$secret_dir" ]]; then
    _DARWIN_ROLES_SKIPPED=1; echo "[INFO] least-privilege role sync skipped (no role secrets mounted)" >&2; return 0
  fi
  if [[ ! "$owner" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ || ! "$psql_user" =~ ^[a-zA-Z0-9_.-]{1,63}$ ]] \
    || _lp30_bad_db "$iam_db" || _lp30_bad_db "$kg_db" || _lp30_bad_db "$archive_db" \
    || [[ "${iam_db,,}" == "${kg_db,,}" || "${iam_db,,}" == "${archive_db,,}" || "${kg_db,,}" == "${archive_db,,}" ]] \
    || _lp30_bad_role "$rw" "$owner" "$psql_user" || _lp30_bad_role "$ro" "$owner" "$psql_user" \
    || _lp30_bad_role "$kg_rw" "$owner" "$psql_user" \
    || [[ "${rw,,}" == "${ro,,}" || "${rw,,}" == "${kg_rw,,}" || "${ro,,}" == "${kg_rw,,}" ]]; then
    _DARWIN_ROLES_ABORTED=1; echo "[WARN] least-privilege role sync aborted: invalid, reserved, or duplicate identifier" >&2; return 0
  fi
  for f in "$secret_dir/archive-rw/password" "$secret_dir/archive-ro/password" "$secret_dir/kg-rw/password"; do
    [[ -f "$f" && -r "$f" && -s "$f" ]] && found=1
  done
  if [[ "$found" -eq 0 ]]; then
    _DARWIN_ROLES_SKIPPED=1; echo "[WARN] least-privilege role sync skipped: no readable non-empty role files in secret dir" >&2; return 0
  fi
  if ! psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres \
    -v iam_db="$iam_db" -v kg_db="$kg_db" -v archive_db="$archive_db" -v owner="$owner" <<'EOF'
BEGIN;
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', d) FROM unnest(ARRAY[:'iam_db', :'kg_db', :'archive_db', 'postgres', 'template1']) AS d WHERE EXISTS (SELECT 1 FROM pg_database WHERE datname = d)\gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO %I', d, :'owner') FROM unnest(ARRAY[:'iam_db', :'kg_db', :'archive_db']) AS d WHERE EXISTS (SELECT 1 FROM pg_database WHERE datname = d) AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner')\gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', 'postgres', :'owner') WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner')\gexec
COMMIT;
EOF
  then rc=1; fi
  if [[ "$rc" -ne 0 ]] || ! psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$iam_db" -v owner="$owner" <<'EOF'
BEGIN;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SELECT format('GRANT USAGE, CREATE ON SCHEMA public TO %I', :'owner') WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'owner')\gexec
COMMIT;
EOF
  then _DARWIN_ROLES_ABORTED=1; echo "[WARN] least-privilege role sync aborted: PUBLIC revoke failed (non-fatal)" >&2; return 0; fi
  _lp30_sync_role "$psql_user" "$rw" "$secret_dir/archive-rw/password"
  _lp30_sync_role "$psql_user" "$ro" "$secret_dir/archive-ro/password"
  _lp30_sync_role "$psql_user" "$kg_rw" "$secret_dir/kg-rw/password"
  return 0
}
_darwin_ensure_least_priv_roles || echo "[WARN] least-privilege role sync failed (non-fatal)" >&2
