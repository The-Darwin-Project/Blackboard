# BlackBoard/tests/test_archive_least_privilege_live_pg.py
# @ai-rules:
# 1. [Pattern]: VMER-3022 Phase 4A live PostgreSQL 16 ATDD suite (T-9..T-12). Gated on
#    ARCHIVE_TEST_DATABASE_URL or IAM_TEST_DATABASE_URL (runs automatically in CI postgres:16-alpine).
# 2. [Security]: NEVER run REVOKE ALL ON DATABASE/SCHEMA ... FROM PUBLIC or non-ephemeral DDL/DML
#    on shared CI databases (darwin_iam, postgres, template1). Guard enforces EPHEMERAL_DBS/ROLES.
# 3. [Cleanup]: Pre-clean stale vmer3022_* resources at setup and tear down in strict order:
#    close pools -> pg_terminate_backend -> DROP DATABASE WITH (FORCE) -> DROP ROLE.
# 4. [Constraint]: Zero literal workstation paths or local URI schemes.
"""Live PostgreSQL 16 least-privilege role enforcement tests (VMER-3022, T-9..T-12)."""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import asyncpg
import asyncpg.exceptions as pgx
import pytest

from tests.archive_dsl import make_event

REPO_ROOT = Path(__file__).resolve().parent.parent
HELM_FILES = REPO_ROOT / "helm" / "files"

LIVE_PG_URL = os.getenv("ARCHIVE_TEST_DATABASE_URL") or os.getenv("IAM_TEST_DATABASE_URL")

EPHEMERAL_IAM_DB = "vmer3022_iam"
EPHEMERAL_EVENTS_DB = "vmer3022_events"
EPHEMERAL_KG_DB = "vmer3022_kg"
EPHEMERAL_DBS = (EPHEMERAL_IAM_DB, EPHEMERAL_EVENTS_DB, EPHEMERAL_KG_DB)
SHARED_PROTECTED_DBS = frozenset({"darwin_iam", "knowledge_graph", "darwin_events", "postgres", "template1"})

OWNER_ROLE = "vmer3022_owner"
RW_ROLE = "vmer3022_archive_rw"
RO_ROLE = "vmer3022_archive_ro"
KG_RW_ROLE = "vmer3022_kg_rw"
EPHEMERAL_ROLES = (RW_ROLE, RO_ROLE, KG_RW_ROLE, OWNER_ROLE)

INIT_SCRIPT_20 = HELM_FILES / "20-ensure-archive-schema.sh"
INIT_SCRIPT_25 = HELM_FILES / "25-ensure-kg-schema.sh"
INIT_SCRIPT_30 = HELM_FILES / "30-ensure-least-priv-roles.sh"
INIT_SCRIPT_35 = HELM_FILES / "35-ensure-least-priv-grants.sh"

_PSQL_BLOCK_RE = re.compile(
    r"psql\b(?P<header>(?:\\\n|[^\n<])*?)<<-?'?(?P<tag>[A-Z_]+)'?\s*\n(?P<body>.*?)\n(?P=tag)\b",
    re.DOTALL,
)
_VAR_FLAG_RE = re.compile(r'-v\s+([a-zA-Z_][a-zA-Z0-9_]*)=(?:"([^"]*)"|\'([^\']*)\'|([^\s\\]+))')
_DB_FLAG_RE = re.compile(r'-d\s+(?:"([^"]+)"|\'([^\']+)\'|([^\s\\]+))')
_PSQL_QIDENT_RE = re.compile(r':"([a-zA-Z_][a-zA-Z0-9_]*)"')
_PSQL_QLIT_RE = re.compile(r":'([a-zA-Z_][a-zA-Z0-9_]*)'")
_REVOKE_PUBLIC_DB_RE = re.compile(
    r"REVOKE\s+ALL\s+(?:PRIVILEGES\s+)?ON\s+DATABASE\s+([^\s;]+)\s+FROM\s+PUBLIC",
    re.IGNORECASE,
)
_REVOKE_PUBLIC_SCHEMA_RE = re.compile(r"ON\s+SCHEMA\s+[^\s;]+\s+FROM\s+PUBLIC", re.IGNORECASE)
_ON_DB_RE = re.compile(r"^(?:REVOKE|GRANT)\s+.+?\s+ON\s+DATABASE\s+\"?([^\s\";]+)\"?", re.IGNORECASE)
_ROLE_STMT_RE = re.compile(
    r"^(?:CREATE|ALTER)\s+ROLE\s+\"?([^\s\";]+)\"?|^REVOKE\s+\"?[^\s\";]+\"?\s+FROM\s+\"?([^\s\";]+)\"?",
    re.IGNORECASE,
)


def _with_db(dsn: str, db: str, *, user: str | None = None, password: str | None = None) -> str:
    parts = urlsplit(dsn)
    host = parts.hostname or "localhost"
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = f"{host}:{parts.port}" if parts.port else host
    u = parts.username if user is None else user
    p = parts.password if password is None else password
    if u is not None:
        creds = quote(u, safe="")
        if p is not None:
            creds = f"{creds}:{quote(p, safe='')}"
        netloc = f"{creds}@{netloc}"
    return urlunsplit((parts.scheme, netloc, f"/{db}", parts.query, parts.fragment))


def _qident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _qlit(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


def _resolve_token(expr: str, sym_map: dict[str, str]) -> str:
    cleaned = expr.strip()
    assert cleaned in sym_map or not cleaned.startswith("$"), f"Unrecognized token {cleaned!r}"
    return sym_map.get(cleaned, cleaned)


def _substitute_psql_vars(sql: str, env_vars: dict[str, str]) -> str:
    def _rep_ident(match: re.Match[str]) -> str:
        key = match.group(1)
        assert key in env_vars, f"Unresolved psql identifier variable :{key!r}"
        return _qident(env_vars[key])

    def _rep_lit(match: re.Match[str]) -> str:
        key = match.group(1)
        assert key in env_vars, f"Unresolved psql literal variable :{key!r}"
        return _qlit(env_vars[key])

    stripped_sql = _PSQL_QLIT_RE.sub("", _PSQL_QIDENT_RE.sub("", sql))
    for cast in ("::regclass", "::jsonb", "::text"):
        stripped_sql = stripped_sql.replace(cast, "")
    assert not re.search(r":['\"]?[a-zA-Z_][a-zA-Z0-9_]*['\"]?(?![a-zA-Z0-9_:])", stripped_sql), (
        f"Unresolved bare psql variable left in SQL: {sql}"
    )
    return _PSQL_QLIT_RE.sub(_rep_lit, _PSQL_QIDENT_RE.sub(_rep_ident, sql))


def _split_statements(sql_text: str) -> list[tuple[str, bool]]:
    lines: list[str] = []
    out: list[tuple[str, bool]] = []
    for raw in sql_text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if stripped.startswith("\\"):
            if stripped.startswith("\\gexec") and lines:
                out.append(("\n".join(lines).strip().rstrip(";"), True))
                lines = []
            continue
        if stripped.endswith("\\gexec"):
            body = stripped[: -len("\\gexec")].strip()
            if body:
                lines.append(body)
            out.append(("\n".join(lines).strip().rstrip(";"), True))
            lines = []
            continue
        lines.append(raw)
        if stripped.endswith(";"):
            stmt = "\n".join(lines).strip().rstrip(";")
            if stmt:
                out.append((stmt, False))
            lines = []
    if lines:
        stmt = "\n".join(lines).strip().rstrip(";")
        if stmt:
            out.append((stmt, False))
    return out


def _assert_safe_stmt(stmt: str, target_db: str, *, is_gexec: bool = False) -> None:
    """Block PUBLIC revokes and non-ephemeral mutations against shared CI databases."""
    stripped = stmt.strip()
    upper = stripped.upper()

    if is_gexec:
        assert upper.startswith("SELECT "), f"Unexpected non-SELECT \\gexec query: {stripped}"
        return

    db_pub = _REVOKE_PUBLIC_DB_RE.search(stripped)
    if db_pub:
        target = db_pub.group(1).strip().strip('"')
        assert target in EPHEMERAL_DBS, f"Blocked REVOKE FROM PUBLIC on non-ephemeral DB {target!r}"

    if _REVOKE_PUBLIC_SCHEMA_RE.search(stripped):
        assert target_db in EPHEMERAL_DBS, f"Blocked ON SCHEMA ... FROM PUBLIC on {target_db!r}"

    if target_db in SHARED_PROTECTED_DBS:
        if upper.startswith(("BEGIN", "COMMIT", "ROLLBACK", "SET ", "SELECT ")):
            return
        db_mut = _ON_DB_RE.match(stripped)
        if db_mut:
            target = db_mut.group(1)
            assert target in EPHEMERAL_DBS, f"Blocked DB grant/revoke on shared DB {target!r}: {stripped}"
            return
        role_mut = _ROLE_STMT_RE.match(stripped)
        if role_mut:
            target = role_mut.group(1) or role_mut.group(2)
            assert target in EPHEMERAL_ROLES, f"Blocked role mutation on non-ephemeral role {target!r}"
            return
        pytest.fail(f"Blocked unexpected statement on shared DB {target_db!r}: {stripped}")


async def _exec_psql_body(
    conn: asyncpg.Connection, body: str, psql_vars: dict[str, str], *, target_db: str
) -> None:
    rendered = _substitute_psql_vars(body, psql_vars)
    for stmt, is_gexec in _split_statements(rendered):
        _assert_safe_stmt(stmt, target_db, is_gexec=is_gexec)
        if is_gexec:
            rows = await conn.fetch(stmt)
            for row in rows:
                generated = row[0]
                if isinstance(generated, str) and generated.strip():
                    _assert_safe_stmt(generated, target_db)
                    await conn.execute(generated)
        else:
            await conn.execute(stmt)


def _extract_psql_blocks(path: Path) -> list[tuple[str, dict[str, str], str]]:
    assert path.exists(), f"Missing companion init script: {path.name}"
    text = path.read_text(encoding="utf-8")
    blocks: list[tuple[str, dict[str, str], str]] = []
    for match in _PSQL_BLOCK_RE.finditer(text):
        header = match.group("header").replace("\\\n", " ")
        db_match = _DB_FLAG_RE.search(header)
        db_expr = next((g for g in db_match.groups() if g), "postgres") if db_match else "postgres"
        raw_vars = {
            m.group(1): next((g for g in m.groups()[1:] if g is not None), "")
            for m in _VAR_FLAG_RE.finditer(header)
        }
        blocks.append((db_expr, raw_vars, match.group("body")))
    return blocks


def _map_script_vars(
    raw_vars: dict[str, str], sym_map: dict[str, str], extra: dict[str, str] | None = None
) -> dict[str, str]:
    resolved = {
        k: _resolve_token(v, sym_map)
        for k, v in raw_vars.items()
        if not (extra and k in extra)
    }
    if extra:
        resolved.update(extra)
    return resolved


def _base_sym_map() -> dict[str, str]:
    return {
        "$owner": OWNER_ROLE,
        "$iam_db": EPHEMERAL_IAM_DB,
        "$archive_db": EPHEMERAL_EVENTS_DB,
        "$kg_db": EPHEMERAL_KG_DB,
        "$rw": RW_ROLE,
        "$ro": RO_ROLE,
        "$kg_rw": KG_RW_ROLE,
    }


async def _apply_schema_script(admin_dsn: str, script_path: Path) -> None:
    sym_map = _base_sym_map()
    blocks = _extract_psql_blocks(script_path)
    assert len(blocks) == 1, f"Expected 1 psql block in {script_path.name}, got {len(blocks)}"
    db_expr, raw_vars, body = blocks[0]
    db_name = _resolve_token(db_expr, sym_map)
    assert db_name in EPHEMERAL_DBS, f"Unexpected target DB {db_name!r} in {script_path.name}"
    conn = await asyncpg.connect(_with_db(admin_dsn, db_name))
    try:
        await _exec_psql_body(conn, body, _map_script_vars(raw_vars, sym_map), target_db=db_name)
    finally:
        await conn.close()


async def _apply_role_script(admin_dsn: str, passwords: dict[str, str]) -> None:
    """Replay 30-ensure-least-priv-roles.sh real blocks, filtering cluster revoke to EPHEMERAL_DBS."""
    sym_map = _base_sym_map()
    blocks = _extract_psql_blocks(INIT_SCRIPT_30)
    assert len(blocks) == 3, f"Expected 3 psql blocks in 30-, got {len(blocks)}"

    rev_block = next(b for b in blocks if "unnest(ARRAY[" in b[2])
    iam_block = next(b for b in blocks if "REVOKE ALL ON SCHEMA public FROM PUBLIC" in b[2])
    role_block = next(b for b in blocks if "CREATE ROLE" in b[2] and "ALTER ROLE" in b[2])

    # Cluster 5-DB revoke: strip 'postgres'/'template1' literals so shared CI DBs stay untouched
    _, rev_vars, rev_body = rev_block
    assert ", 'postgres', 'template1'" in rev_body, "30- cluster revoke ARRAY changed shape"
    filtered_rev_body = "\n".join(
        ln for ln in rev_body.replace(", 'postgres', 'template1'", "").splitlines()
        if "GRANT CONNECT ON DATABASE" not in ln or "'postgres'" not in ln
    )
    pg_conn = await asyncpg.connect(_with_db(admin_dsn, "postgres"))
    try:
        await _exec_psql_body(
            pg_conn, filtered_rev_body, _map_script_vars(rev_vars, sym_map), target_db="postgres"
        )
    finally:
        await pg_conn.close()

    # iam_db schema PUBLIC revoke
    iam_db_expr, iam_vars, iam_body = iam_block
    iam_db = _resolve_token(iam_db_expr, sym_map)
    assert iam_db == EPHEMERAL_IAM_DB
    iam_conn = await asyncpg.connect(_with_db(admin_dsn, iam_db))
    try:
        await _exec_psql_body(iam_conn, iam_body, _map_script_vars(iam_vars, sym_map), target_db=iam_db)
    finally:
        await iam_conn.close()

    # Role CREATE/ALTER + pg_auth_members revoke
    _, role_vars, role_body = role_block
    assert "pg_auth_members" in role_body and re.search(r"\\getenv\s+pw\s+_DARWIN_PW", role_body)
    body_no_getenv = re.sub(r"\\getenv\s+pw\s+_DARWIN_PW", "", role_body)
    pg_conn = await asyncpg.connect(_with_db(admin_dsn, "postgres"))
    try:
        for role_name, password in passwords.items():
            assert role_name in EPHEMERAL_ROLES
            psql_vars = _map_script_vars(role_vars, sym_map, {"role": role_name, "pw": password})
            await _exec_psql_body(pg_conn, body_no_getenv, psql_vars, target_db="postgres")
    finally:
        await pg_conn.close()


async def _apply_grants_script(admin_dsn: str) -> None:
    """Replay 35-ensure-least-priv-grants.sh real blocks scoped to EPHEMERAL_DBS."""
    sym_map = _base_sym_map()
    blocks = _extract_psql_blocks(INIT_SCRIPT_35)
    assert len(blocks) == 8, f"Expected 8 psql blocks in 35-, got {len(blocks)}"

    role_list = (RW_ROLE, RO_ROLE, KG_RW_ROLE)
    for db_expr, raw_vars, body in blocks:
        if "SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_database" in body:
            continue  # _lp35_db_exists helper check
        if "bool_or(has_database_privilege" in body:
            assert ", 'postgres', 'template1'" in body, "35- bool_or ARRAY changed shape"
            filtered = body.replace(", 'postgres', 'template1'", "")
            conn = await asyncpg.connect(_with_db(admin_dsn, "postgres"))
            try:
                stmt = _substitute_psql_vars(filtered, _map_script_vars(raw_vars, sym_map)).strip().rstrip(";")
                assert await conn.fetchval(stmt) is False, "PUBLIC still has CONNECT on an ephemeral DB"
            finally:
                await conn.close()
            continue
        if "REVOKE ALL ON DATABASE %I FROM %I" in body:
            conn = await asyncpg.connect(_with_db(admin_dsn, "postgres"))
            try:
                for role_name in role_list:
                    for eph_db in EPHEMERAL_DBS:
                        await _exec_psql_body(
                            conn, body, {"role": role_name, "db": eph_db}, target_db="postgres"
                        )
            finally:
                await conn.close()
            continue

        db_name = _resolve_token(db_expr, sym_map)
        if db_name not in EPHEMERAL_DBS:
            pytest.fail(f"Unrecognized -d target {db_expr!r} -> {db_name!r} in 35-")
        conn = await asyncpg.connect(_with_db(admin_dsn, db_name))
        try:
            await _exec_psql_body(conn, body, _map_script_vars(raw_vars, sym_map), target_db=db_name)
        finally:
            await conn.close()


async def _cleanup_ephemeral(admin_dsn: str) -> None:
    conn = await asyncpg.connect(_with_db(admin_dsn, "postgres"))
    try:
        for db in EPHEMERAL_DBS:
            await conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = $1 AND pid <> pg_backend_pid()",
                db,
            )
            await conn.execute(f"DROP DATABASE IF EXISTS {_qident(db)} WITH (FORCE)")
        for role in EPHEMERAL_ROLES:
            await conn.execute(f"DROP ROLE IF EXISTS {_qident(role)}")
    finally:
        await conn.close()


@dataclass
class EphemeralPgEnv:
    admin_dsn: str
    passwords: dict[str, str]
    pools_to_close: list[Any]

    def role_dsn(self, role: str, db: str, *, password: str | None = None) -> str:
        pw = self.passwords[role] if password is None else password
        return _with_db(self.admin_dsn, db, user=role, password=pw)


@pytest.fixture
async def eph_pg():
    assert LIVE_PG_URL is not None
    admin_dsn = LIVE_PG_URL
    passwords = {
        OWNER_ROLE: "vmer3022_owner_pw_1!",
        RW_ROLE: "vmer3022_rw_pw_1!",
        RO_ROLE: "vmer3022_ro_pw_1!",
        KG_RW_ROLE: "vmer3022_kg_rw_p@ss:w/rd?#%",
    }
    pools_to_close: list[Any] = []

    await _cleanup_ephemeral(admin_dsn)
    try:
        admin_conn = await asyncpg.connect(_with_db(admin_dsn, "postgres"))
        try:
            await admin_conn.execute(
                f"CREATE ROLE {_qident(OWNER_ROLE)} WITH LOGIN NOSUPERUSER "
                f"NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {_qlit(passwords[OWNER_ROLE])}"
            )
            for db in EPHEMERAL_DBS:
                await admin_conn.execute(f"CREATE DATABASE {_qident(db)} OWNER {_qident(OWNER_ROLE)}")
        finally:
            await admin_conn.close()

        await _apply_schema_script(admin_dsn, INIT_SCRIPT_20)
        await _apply_schema_script(admin_dsn, INIT_SCRIPT_25)
        await _apply_role_script(
            admin_dsn,
            {RW_ROLE: passwords[RW_ROLE], RO_ROLE: passwords[RO_ROLE], KG_RW_ROLE: passwords[KG_RW_ROLE]},
        )
        await _apply_grants_script(admin_dsn)

        yield EphemeralPgEnv(admin_dsn=admin_dsn, passwords=passwords, pools_to_close=pools_to_close)
    finally:
        for res in reversed(pools_to_close):
            try:
                await res.close()
            except Exception:  # noqa: BLE001 -- best-effort pool teardown
                pass
        await _cleanup_ephemeral(admin_dsn)


@pytest.mark.skipif(
    not LIVE_PG_URL,
    reason="live PG least-privilege tests need ARCHIVE_TEST_DATABASE_URL or IAM_TEST_DATABASE_URL",
)
class TestLivePgLeastPrivilege:
    """T-9..T-12: Real PostgreSQL 16 role boundaries, DDL denial, ownership, and rotation."""

    @pytest.mark.asyncio
    async def test_t9_archive_rw_dml_ownership_default_acl_and_legacy_upgrade(self, eph_pg: EphemeralPgEnv):
        from src.state.archive_models import ColdLookupStatus
        from src.state.archive_pool import ArchiveDatabasePool
        from src.state.archive_repo_pg import PgEventArchiveRepository
        from src.state.archive_reports_pg import PgReportArchiveRepository

        # Verify table ownership == OWNER_ROLE
        ev_admin = await asyncpg.connect(_with_db(eph_pg.admin_dsn, EPHEMERAL_EVENTS_DB))
        try:
            owners = {
                r["tablename"]: r["tableowner"]
                for r in await ev_admin.fetch(
                    "SELECT tablename, tableowner FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename = ANY($1::text[])",
                    ["closed_events", "closed_reports"],
                )
            }
            assert owners == {"closed_events": OWNER_ROLE, "closed_reports": OWNER_ROLE}
        finally:
            await ev_admin.close()

        rw_pool = ArchiveDatabasePool(dsn=eph_pg.role_dsn(RW_ROLE, EPHEMERAL_EVENTS_DB), read_only=False)
        eph_pg.pools_to_close.append(rw_pool)
        events = PgEventArchiveRepository(rw_pool)
        reports = PgReportArchiveRepository(rw_pool)

        await events.ensure_schema()
        ev1 = make_event("evt-t9-0001", doc_version=1, service="svc-rw")
        assert await events.upsert_event(ev1) is True
        ev2 = make_event("evt-t9-0001", doc_version=2, service="svc-rw-v2")
        assert await events.upsert_event(ev2) is True
        got = await events.get_event("evt-t9-0001")
        assert got.status == ColdLookupStatus.FOUND and got.event.doc_version == 2

        old_bin = make_event(
            "evt-t9-bin1",
            doc_version=1,
            closed_at=time.time() - 10_000_000,
            conversation=[{"turn": 1, "actor": "user", "action": "message", "image": "data:image/png;base64,AAAA"}],
        )
        assert await events.upsert_event(old_bin) is True
        assert await events.prune_binary_payloads(older_than_s=7_776_000, limit=10) == 1

        report = {"id": "rpt-t9-0001", "event_id": "evt-t9-0001", "markdown": "# report"}
        assert await reports.insert_report_if_absent(report) is True
        assert await reports.insert_report_if_absent({**report, "markdown": "# dup"}) is False
        assert (await reports.get_report("rpt-t9-0001"))["markdown"] == "# report"

        # Default ACL probe: table created by OWNER_ROLE allows RW SELECT+INSERT only (no UPDATE/DELETE)
        owner_conn = await asyncpg.connect(eph_pg.role_dsn(OWNER_ROLE, EPHEMERAL_EVENTS_DB))
        try:
            await owner_conn.execute("CREATE TABLE public.vmer3022_acl_probe (id INT PRIMARY KEY, val TEXT)")
            await owner_conn.execute("INSERT INTO public.vmer3022_acl_probe VALUES (1, 'seed')")
            conn = await asyncpg.connect(eph_pg.role_dsn(RW_ROLE, EPHEMERAL_EVENTS_DB))
            try:
                assert await conn.fetchval("SELECT val FROM public.vmer3022_acl_probe WHERE id = 1") == "seed"
                await conn.execute("INSERT INTO public.vmer3022_acl_probe VALUES (2, 'rw')")
                for denied in (
                    "UPDATE public.vmer3022_acl_probe SET val = 'x' WHERE id = 1",
                    "DELETE FROM public.vmer3022_acl_probe WHERE id = 1",
                ):
                    with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                        await conn.execute(denied)
                    assert exc_info.value.sqlstate == "42501"
            finally:
                await conn.close()
            # Legacy closed_events missing raw_sha1 upgraded non-destructively via 20-
            await owner_conn.execute("ALTER TABLE public.closed_events DROP COLUMN raw_sha1")
            await _apply_schema_script(eph_pg.admin_dsn, INIT_SCRIPT_20)
            row = await owner_conn.fetchrow(
                "SELECT service, raw_sha1 FROM public.closed_events WHERE event_id = 'evt-t9-0001'"
            )
            assert row is not None and row["service"] == "svc-rw-v2" and row["raw_sha1"] is None
        finally:
            await owner_conn.execute("DROP TABLE IF EXISTS public.vmer3022_acl_probe")
            await owner_conn.close()

        for forbidden_db in (EPHEMERAL_IAM_DB, EPHEMERAL_KG_DB):
            with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                c = await asyncpg.connect(eph_pg.role_dsn(RW_ROLE, forbidden_db))
                await c.close()
            assert exc_info.value.sqlstate == "42501"

        conn = await asyncpg.connect(eph_pg.role_dsn(RW_ROLE, EPHEMERAL_EVENTS_DB))
        try:
            for sql in (
                "DELETE FROM closed_events WHERE event_id = 'evt-t9-0001'",
                "DELETE FROM closed_reports WHERE report_id = 'rpt-t9-0001'",
                "UPDATE closed_reports SET markdown = 'tampered' WHERE report_id = 'rpt-t9-0001'",
                "CREATE TABLE vmer3022_illegal (id INT)",
                "ALTER TABLE closed_events ADD COLUMN illegal_col TEXT",
                "DROP TABLE closed_events",
                "TRUNCATE closed_events",
            ):
                with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                    await conn.execute(sql)
                assert exc_info.value.sqlstate == "42501", f"Expected 42501 for: {sql}"
        finally:
            await conn.close()

    @pytest.mark.asyncio
    async def test_t10_archive_ro_reads_only_and_rejects_ensure_schema(self, eph_pg: EphemeralPgEnv):
        from src.state.archive_models import ColdLookupStatus
        from src.state.archive_pool import ArchiveDatabasePool
        from src.state.archive_repo_pg import PgEventArchiveRepository
        from src.state.archive_reports_pg import PgReportArchiveRepository
        from src.state.archive_schema import ensure_schema

        rw_pool = ArchiveDatabasePool(dsn=eph_pg.role_dsn(RW_ROLE, EPHEMERAL_EVENTS_DB), read_only=False)
        eph_pg.pools_to_close.append(rw_pool)
        await PgEventArchiveRepository(rw_pool).upsert_event(
            make_event("evt-t10-0001", doc_version=3, service="svc-ro")
        )
        await PgReportArchiveRepository(rw_pool).insert_report_if_absent(
            {"id": "rpt-t10-0001", "event_id": "evt-t10-0001", "markdown": "# ro"}
        )

        ro_pool = ArchiveDatabasePool(dsn=eph_pg.role_dsn(RO_ROLE, EPHEMERAL_EVENTS_DB), read_only=True)
        eph_pg.pools_to_close.append(ro_pool)
        ro_events = PgEventArchiveRepository(ro_pool)
        ro_reports = PgReportArchiveRepository(ro_pool)

        got = await ro_events.get_event("evt-t10-0001")
        assert got.status == ColdLookupStatus.FOUND and got.event.doc_version == 3
        assert any(s.get("id") == "evt-t10-0001" for s in await ro_events.list_closed_summaries(limit=10))
        assert (await ro_reports.get_report("rpt-t10-0001"))["markdown"] == "# ro"

        async with ro_pool.acquire() as ro_conn:
            with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                await ensure_schema(ro_conn)
            assert exc_info.value.sqlstate == "42501"

        raw_conn = await asyncpg.connect(eph_pg.role_dsn(RO_ROLE, EPHEMERAL_EVENTS_DB))
        try:
            await raw_conn.execute("SET default_transaction_read_only = off")
            for sql in (
                "INSERT INTO closed_events (event_id, source, service, status, closed_score, "
                "summary_json, document_json) VALUES ('x','chat','s','closed',0,'{}','{}')",
                "UPDATE closed_events SET service = 'mutated' WHERE event_id = 'evt-t10-0001'",
                "DELETE FROM closed_events WHERE event_id = 'evt-t10-0001'",
                "INSERT INTO closed_reports (report_id, event_id, indexed_at, meta_json, markdown) "
                "VALUES ('r','e',0,'{}','')",
                "DELETE FROM closed_reports WHERE report_id = 'rpt-t10-0001'",
            ):
                with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                    await raw_conn.execute(sql)
                assert exc_info.value.sqlstate == "42501", f"Expected 42501 for: {sql}"
        finally:
            await raw_conn.close()

        for forbidden_db in (EPHEMERAL_IAM_DB, EPHEMERAL_KG_DB):
            with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                c = await asyncpg.connect(eph_pg.role_dsn(RO_ROLE, forbidden_db))
                await c.close()
            assert exc_info.value.sqlstate == "42501"

    @pytest.mark.asyncio
    async def test_t11_kg_rw_discrete_env_overrides_invalid_url_and_ownership(
        self, eph_pg: EphemeralPgEnv, monkeypatch
    ):
        from src.memory import knowledge_graph as kg

        # Verify KG table & sequence ownership == OWNER_ROLE
        kg_admin = await asyncpg.connect(_with_db(eph_pg.admin_dsn, EPHEMERAL_KG_DB))
        try:
            owners = {
                r["relname"]: r["owner"]
                for r in await kg_admin.fetch(
                    "SELECT relname, pg_get_userbyid(relowner) AS owner FROM pg_class "
                    "WHERE relnamespace = 'public'::regnamespace AND relname = ANY($1::text[])",
                    ["kg_entities", "kg_relationships", "kg_entities_id_seq", "kg_relationships_id_seq"],
                )
            }
            assert owners == {
                "kg_entities": OWNER_ROLE,
                "kg_relationships": OWNER_ROLE,
                "kg_entities_id_seq": OWNER_ROLE,
                "kg_relationships_id_seq": OWNER_ROLE,
            }
        finally:
            await kg_admin.close()

        parts = urlsplit(eph_pg.admin_dsn)
        invalid_url = "postgresql://invalid:invalid@127.0.0.1:1/bad"
        monkeypatch.setattr(kg, "KG_POSTGRES_URL", invalid_url)
        monkeypatch.setenv("KG_POSTGRES_URL", invalid_url)
        monkeypatch.setenv("KG_POSTGRES_HOST", parts.hostname or "localhost")
        monkeypatch.setenv("KG_POSTGRES_PORT", str(parts.port or 5432))
        monkeypatch.setenv("KG_POSTGRES_DB", EPHEMERAL_KG_DB)
        monkeypatch.setenv("KG_POSTGRES_USER", KG_RW_ROLE)
        monkeypatch.setenv("KG_POSTGRES_PASSWORD", eph_pg.passwords[KG_RW_ROLE])

        store = kg.KnowledgeGraphStore(url="")
        eph_pg.pools_to_close.append(store)

        assert await store._ensure_initialized() is True
        await store.upsert_entities(
            [{"type": "Service", "id": "service:vmer3022", "properties": {"tier": "cold"}}],
            [
                {
                    "from_type": "Event",
                    "from_id": "event:evt-t11",
                    "rel_type": "AFFECTED",
                    "to_type": "Service",
                    "to_id": "service:vmer3022",
                    "evidence": "verified",
                    "source_event_id": "evt-t11",
                }
            ],
        )
        assert await store.has_entity("Service", "service:vmer3022") is True
        assert any(r.get("entity_id") == "service:vmer3022" for r in await store.query_related("Event", "event:evt-t11", days=7))

        for forbidden_db in (EPHEMERAL_IAM_DB, EPHEMERAL_EVENTS_DB):
            with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                c = await asyncpg.connect(eph_pg.role_dsn(KG_RW_ROLE, forbidden_db))
                await c.close()
            assert exc_info.value.sqlstate == "42501"

        conn = await asyncpg.connect(eph_pg.role_dsn(KG_RW_ROLE, EPHEMERAL_KG_DB))
        try:
            for sql in (
                "DROP TABLE kg_entities",
                "ALTER TABLE kg_entities ADD COLUMN illegal_col TEXT",
                "DELETE FROM kg_entities",
                "DELETE FROM kg_relationships",
                "TRUNCATE kg_entities",
            ):
                with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                    await conn.execute(sql)
                assert exc_info.value.sqlstate == "42501", f"Expected 42501 for: {sql}"
        finally:
            await conn.close()

    @pytest.mark.asyncio
    async def test_t12_password_rotation_and_membership_revocation_via_real_script_30(
        self, eph_pg: EphemeralPgEnv
    ):
        rotated = {
            RW_ROLE: "vmer3022_rw_rotated_2!",
            RO_ROLE: "vmer3022_ro_rotated_2!",
            KG_RW_ROLE: "vmer3022_kg_rw_rotated_2!",
        }
        old_passwords = dict(eph_pg.passwords)

        admin = await asyncpg.connect(_with_db(eph_pg.admin_dsn, "postgres"))
        try:
            old_hashes = {
                r["rolname"]: r["rolpassword"]
                for r in await admin.fetch(
                    "SELECT rolname, rolpassword FROM pg_authid WHERE rolname = ANY($1::text[])",
                    list(rotated),
                )
            }
            # Grant OWNER_ROLE to RW_ROLE; 30- must revoke membership via pg_auth_members
            await admin.execute(f"GRANT {_qident(OWNER_ROLE)} TO {_qident(RW_ROLE)}")
            assert await admin.fetchval(
                "SELECT count(*) FROM pg_auth_members WHERE member = (SELECT oid FROM pg_roles WHERE rolname = $1)",
                RW_ROLE,
            ) == 1
        finally:
            await admin.close()

        # Rotate passwords AND revoke memberships via 30-'s real ALTER ROLE + pg_auth_members SQL
        await _apply_role_script(eph_pg.admin_dsn, rotated)
        await _apply_grants_script(eph_pg.admin_dsn)

        admin = await asyncpg.connect(_with_db(eph_pg.admin_dsn, "postgres"))
        try:
            new_hashes = {
                r["rolname"]: r["rolpassword"]
                for r in await admin.fetch(
                    "SELECT rolname, rolpassword FROM pg_authid WHERE rolname = ANY($1::text[])",
                    list(rotated),
                )
            }
            for role_name in rotated:
                assert new_hashes[role_name] and new_hashes[role_name].startswith("SCRAM-SHA-256$")
                assert new_hashes[role_name] != old_hashes[role_name]
            assert await admin.fetchval(
                "SELECT count(*) FROM pg_auth_members WHERE member = (SELECT oid FROM pg_roles WHERE rolname = $1)",
                RW_ROLE,
            ) == 0
            rows = await admin.fetch(
                "SELECT rolname, rolcanlogin, rolinherit, rolsuper, rolcreatedb, "
                "rolcreaterole, rolreplication, rolbypassrls FROM pg_roles WHERE rolname = ANY($1::text[])",
                list(rotated),
            )
            assert len(rows) == 3
            for r in rows:
                assert r["rolcanlogin"] is True and not any(
                    r[k] for k in ("rolinherit", "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication", "rolbypassrls")
                )
        finally:
            await admin.close()

        # Verify rotated creds work, DML/42501 intact, SET ROLE denied, and old passwords rejected (28P01)
        for role_name, db_name, allowed_sql, denied_sql in (
            (RW_ROLE, EPHEMERAL_EVENTS_DB, "SELECT count(*) FROM closed_events", f"SET ROLE {_qident(OWNER_ROLE)}"),
            (RO_ROLE, EPHEMERAL_EVENTS_DB, "SELECT count(*) FROM closed_events", "DELETE FROM closed_events"),
            (KG_RW_ROLE, EPHEMERAL_KG_DB, "SELECT count(*) FROM kg_entities", "DELETE FROM kg_entities"),
        ):
            new_conn = await asyncpg.connect(eph_pg.role_dsn(role_name, db_name, password=rotated[role_name]))
            try:
                assert await new_conn.fetchval(allowed_sql) == 0
                with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
                    await new_conn.execute(denied_sql)
                assert exc_info.value.sqlstate == "42501"
            finally:
                await new_conn.close()

            with pytest.raises(pgx.InvalidPasswordError) as exc_info:
                bad = await asyncpg.connect(eph_pg.role_dsn(role_name, db_name, password=old_passwords[role_name]))
                await bad.close()
            assert exc_info.value.sqlstate == "28P01"
