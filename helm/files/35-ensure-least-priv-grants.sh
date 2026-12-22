#!/usr/bin/env bash
# BlackBoard/helm/files/35-ensure-least-priv-grants.sh
# @ai-rules:
# 1. [Constraint]: Keep <= 100L; sourced under bash -eu (ZERO exit!). Non-fatal D-6 behavior.
# 2. [Security]: Strict minimal DML (D-4: zero DELETE/TRUNCATE/report UPDATE); 5-DB PUBLIC == 'f'.
# 3. [Gotcha]: Per-role/DB BEGIN..COMMIT calls; validates identifiers independently of 30-.
_lp35_bad_role() {
  local LC_ALL=C r="$1" owner="$2" psql_user="$3" rl="${1,,}"
  [[ ! "$r" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ || "$rl" == "${owner,,}" || "$rl" == "${psql_user,,}" ]] && return 0
  case "$rl" in darwin|postgres|public|pg_*) return 0 ;; esac; return 1
}
_lp35_bad_db() {
  local LC_ALL=C d="$1" dl="${1,,}"
  [[ ! "$d" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ ]] && return 0
  case "$dl" in postgres|template0|template1) return 0 ;; esac; return 1
}
_lp35_db_exists() {
  local psql_user="$1" db="$2" ex="" rc=0
  ex="$(psql -X -tAq -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres -v db="$db" <<'EOF'
SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') THEN '1' ELSE '0' END;
EOF
)" || rc=$?
  [[ "$rc" -ne 0 ]] && { echo "[WARN] db existence check failed for '$db' (rc=$rc)" >&2; return 1; }
  [[ "$ex" == "0" ]] && { echo "[WARN] db '$db' missing; skipping grants" >&2; return 1; }
  return 0
}
_lp35_revoke_db() {
  local psql_user="$1" role="$2" db="$3" rc=0
  if psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres -v role="$role" -v db="$db" <<'EOF'
BEGIN;
SELECT format('REVOKE ALL ON DATABASE %I FROM %I', :'db', :'role') WHERE EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db') AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'role')\gexec
COMMIT;
EOF
  then :; else rc=$?; echo "[WARN] revoke db '$db' for '$role' failed (rc=$rc)" >&2; fi; return 0
}
_darwin_ensure_least_priv_grants() {
  local LC_ALL=C secret_dir owner iam_db kg_db archive_db psql_user rw ro kg_rw f found=0 pub_conn rc=0 role db arch_ok=0 kg_ok=0
  secret_dir="${PG_ROLES_SECRET_DIR:-/var/run/secrets/darwin-pg-roles}"
  owner="${POSTGRESQL_USER:-${POSTGRES_USER:-darwin}}" psql_user="${POSTGRES_USER:-postgres}"
  iam_db="${IAM_PG_DB:-darwin_iam}" kg_db="${POSTGRESQL_DATABASE:-${POSTGRES_DB:-knowledge_graph}}" archive_db="${ARCHIVE_PG_DB:-darwin_events}"
  rw="${ARCHIVE_RW_USER:-darwin_archive_rw}" ro="${ARCHIVE_RO_USER:-darwin_archive_ro}" kg_rw="${KG_RW_USER:-darwin_kg_rw}"
  [[ "${_DARWIN_ROLES_ABORTED:-0}" == "1" || "${_DARWIN_ROLES_SKIPPED:-0}" == "1" || ! -d "$secret_dir" ]] && { echo "[INFO] least-privilege grants skipped (roles skipped or aborted)" >&2; return 0; }
  for f in "$secret_dir/archive-rw/password" "$secret_dir/archive-ro/password" "$secret_dir/kg-rw/password"; do [[ -f "$f" && -r "$f" && -s "$f" ]] && found=1; done
  [[ "$found" -eq 0 ]] && { echo "[INFO] least-privilege grants skipped (no role secrets mounted)" >&2; return 0; }
  if [[ ! "$owner" =~ ^[a-zA-Z_][a-zA-Z0-9_]{0,62}$ || ! "$psql_user" =~ ^[a-zA-Z0-9_.-]{1,63}$ ]] \
    || _lp35_bad_db "$iam_db" || _lp35_bad_db "$kg_db" || _lp35_bad_db "$archive_db" \
    || [[ "${iam_db,,}" == "${kg_db,,}" || "${iam_db,,}" == "${archive_db,,}" || "${kg_db,,}" == "${archive_db,,}" ]] \
    || _lp35_bad_role "$rw" "$owner" "$psql_user" || _lp35_bad_role "$ro" "$owner" "$psql_user" || _lp35_bad_role "$kg_rw" "$owner" "$psql_user" \
    || [[ "${rw,,}" == "${ro,,}" || "${rw,,}" == "${kg_rw,,}" || "${ro,,}" == "${kg_rw,,}" ]]; then
    echo "[WARN] least-privilege grants aborted: invalid, reserved, or duplicate identifier" >&2; return 0
  fi
  pub_conn="$(psql -X -tAq -v ON_ERROR_STOP=1 -U "$psql_user" -d postgres -v iam_db="$iam_db" -v kg_db="$kg_db" -v archive_db="$archive_db" <<'EOF'
SELECT bool_or(has_database_privilege('public', datname, 'CONNECT')) FROM pg_database WHERE datname = ANY(ARRAY[:'iam_db', :'kg_db', :'archive_db', 'postgres', 'template1']);
EOF
)" || rc=$?
  [[ "$rc" -ne 0 || "$pub_conn" != "f" ]] && { echo "[INFO] least-privilege grants skipped (PUBLIC check rc=$rc val='$pub_conn')" >&2; return 0; }
  for role in "$rw" "$ro" "$kg_rw"; do for db in "$iam_db" "$kg_db" "$archive_db" postgres template1; do _lp35_revoke_db "$psql_user" "$role" "$db"; done; done
  if _lp35_db_exists "$psql_user" "$archive_db"; then
    if psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$archive_db" -v owner="$owner" <<'EOF'
BEGIN;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SELECT s FROM (VALUES (1,format('GRANT USAGE, CREATE ON SCHEMA public TO %I',:'owner'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (2,'REVOKE ALL ON TABLE public.closed_events FROM PUBLIC',to_regclass('public.closed_events') IS NOT NULL), (3,'REVOKE ALL ON TABLE public.closed_reports FROM PUBLIC',to_regclass('public.closed_reports') IS NOT NULL)) AS v(o,s,c) WHERE c ORDER BY o\gexec
COMMIT;
EOF
    then arch_ok=1; else echo "[WARN] archive public reset failed" >&2; fi
  fi
  if [[ "$arch_ok" -eq 1 ]]; then
    if ! psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$archive_db" -v rw="$rw" -v owner="$owner" -v archive_db="$archive_db" <<'EOF'
BEGIN;
SELECT s FROM (VALUES (1,format('GRANT CONNECT ON DATABASE %I TO %I',:'archive_db',:'rw'),true), (2,format('REVOKE ALL ON SCHEMA public FROM %I',:'rw'),true), (3,format('GRANT USAGE ON SCHEMA public TO %I',:'rw'),true), (4,format('REVOKE ALL ON TABLE public.closed_events FROM %I',:'rw'),to_regclass('public.closed_events') IS NOT NULL), (5,format('REVOKE ALL ON TABLE public.closed_reports FROM %I',:'rw'),to_regclass('public.closed_reports') IS NOT NULL), (6,format('GRANT SELECT, INSERT, UPDATE ON TABLE public.closed_events TO %I',:'rw'),to_regclass('public.closed_events') IS NOT NULL), (7,format('GRANT SELECT, INSERT ON TABLE public.closed_reports TO %I',:'rw'),to_regclass('public.closed_reports') IS NOT NULL), (8,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON TABLES FROM %I',:'owner',:'rw'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (9,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT ON TABLES TO %I',:'owner',:'rw'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner'))) AS v(o,s,c) WHERE c AND EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'rw') ORDER BY o\gexec
COMMIT;
EOF
    then echo "[WARN] archive rw grants failed for '$rw' on '$archive_db'" >&2; fi
    if ! psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$archive_db" -v ro="$ro" -v owner="$owner" -v archive_db="$archive_db" <<'EOF'
BEGIN;
SELECT s FROM (VALUES (1,format('GRANT CONNECT ON DATABASE %I TO %I',:'archive_db',:'ro'),true), (2,format('REVOKE ALL ON SCHEMA public FROM %I',:'ro'),true), (3,format('GRANT USAGE ON SCHEMA public TO %I',:'ro'),true), (4,format('REVOKE ALL ON TABLE public.closed_events FROM %I',:'ro'),to_regclass('public.closed_events') IS NOT NULL), (5,format('REVOKE ALL ON TABLE public.closed_reports FROM %I',:'ro'),to_regclass('public.closed_reports') IS NOT NULL), (6,format(CASE WHEN to_regclass('public.closed_events') IS NOT NULL AND to_regclass('public.closed_reports') IS NOT NULL THEN 'GRANT SELECT ON TABLE public.closed_events, public.closed_reports TO %I' WHEN to_regclass('public.closed_events') IS NOT NULL THEN 'GRANT SELECT ON TABLE public.closed_events TO %I' ELSE 'GRANT SELECT ON TABLE public.closed_reports TO %I' END,:'ro'),(to_regclass('public.closed_events') IS NOT NULL OR to_regclass('public.closed_reports') IS NOT NULL)), (7,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON TABLES FROM %I',:'owner',:'ro'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (8,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT ON TABLES TO %I',:'owner',:'ro'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner'))) AS v(o,s,c) WHERE c AND EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'ro') ORDER BY o\gexec
COMMIT;
EOF
    then echo "[WARN] archive ro grants failed for '$ro' on '$archive_db'" >&2; fi
  fi
  if _lp35_db_exists "$psql_user" "$kg_db"; then
    if psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$kg_db" -v owner="$owner" <<'EOF'
BEGIN;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SELECT s FROM (VALUES (1,format('GRANT USAGE, CREATE ON SCHEMA public TO %I',:'owner'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (2,'REVOKE ALL ON TABLE public.kg_entities FROM PUBLIC',to_regclass('public.kg_entities') IS NOT NULL), (3,'REVOKE ALL ON TABLE public.kg_relationships FROM PUBLIC',to_regclass('public.kg_relationships') IS NOT NULL), (4,'REVOKE ALL ON SEQUENCE public.kg_entities_id_seq FROM PUBLIC',to_regclass('public.kg_entities_id_seq') IS NOT NULL), (5,'REVOKE ALL ON SEQUENCE public.kg_relationships_id_seq FROM PUBLIC',to_regclass('public.kg_relationships_id_seq') IS NOT NULL)) AS v(o,s,c) WHERE c ORDER BY o\gexec
COMMIT;
EOF
    then kg_ok=1; else echo "[WARN] kg public reset failed" >&2; fi
  fi
  if [[ "$kg_ok" -eq 1 ]]; then
    if ! psql -X -q -v ON_ERROR_STOP=1 -U "$psql_user" -d "$kg_db" -v kg_rw="$kg_rw" -v owner="$owner" -v kg_db="$kg_db" <<'EOF'
BEGIN;
SELECT s FROM (VALUES (1,format('GRANT CONNECT ON DATABASE %I TO %I',:'kg_db',:'kg_rw'),true), (2,format('REVOKE ALL ON SCHEMA public FROM %I',:'kg_rw'),true), (3,format('GRANT USAGE ON SCHEMA public TO %I',:'kg_rw'),true), (4,format('REVOKE ALL ON TABLE public.kg_entities FROM %I',:'kg_rw'),to_regclass('public.kg_entities') IS NOT NULL), (5,format('REVOKE ALL ON TABLE public.kg_relationships FROM %I',:'kg_rw'),to_regclass('public.kg_relationships') IS NOT NULL), (6,format('REVOKE ALL ON SEQUENCE public.kg_entities_id_seq FROM %I',:'kg_rw'),to_regclass('public.kg_entities_id_seq') IS NOT NULL), (7,format('REVOKE ALL ON SEQUENCE public.kg_relationships_id_seq FROM %I',:'kg_rw'),to_regclass('public.kg_relationships_id_seq') IS NOT NULL), (8,format(CASE WHEN to_regclass('public.kg_entities') IS NOT NULL AND to_regclass('public.kg_relationships') IS NOT NULL THEN 'GRANT SELECT, INSERT, UPDATE ON TABLE public.kg_entities, public.kg_relationships TO %I' WHEN to_regclass('public.kg_entities') IS NOT NULL THEN 'GRANT SELECT, INSERT, UPDATE ON TABLE public.kg_entities TO %I' ELSE 'GRANT SELECT, INSERT, UPDATE ON TABLE public.kg_relationships TO %I' END,:'kg_rw'),(to_regclass('public.kg_entities') IS NOT NULL OR to_regclass('public.kg_relationships') IS NOT NULL)), (9,format(CASE WHEN to_regclass('public.kg_entities_id_seq') IS NOT NULL AND to_regclass('public.kg_relationships_id_seq') IS NOT NULL THEN 'GRANT USAGE, SELECT ON SEQUENCE public.kg_entities_id_seq, public.kg_relationships_id_seq TO %I' WHEN to_regclass('public.kg_entities_id_seq') IS NOT NULL THEN 'GRANT USAGE, SELECT ON SEQUENCE public.kg_entities_id_seq TO %I' ELSE 'GRANT USAGE, SELECT ON SEQUENCE public.kg_relationships_id_seq TO %I' END,:'kg_rw'),(to_regclass('public.kg_entities_id_seq') IS NOT NULL OR to_regclass('public.kg_relationships_id_seq') IS NOT NULL)), (10,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON TABLES FROM %I',:'owner',:'kg_rw'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (11,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT, UPDATE ON TABLES TO %I',:'owner',:'kg_rw'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (12,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %I',:'owner',:'kg_rw'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner')), (13,format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO %I',:'owner',:'kg_rw'),EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'owner'))) AS v(o,s,c) WHERE c AND EXISTS(SELECT 1 FROM pg_roles WHERE rolname=:'kg_rw') ORDER BY o\gexec
COMMIT;
EOF
    then echo "[WARN] kg rw grants failed for '$kg_rw' on '$kg_db'" >&2; fi
  fi; return 0
}
_darwin_ensure_least_priv_grants || echo "[WARN] least-privilege grants failed (non-fatal)" >&2
