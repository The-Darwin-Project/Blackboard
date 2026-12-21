# BlackBoard/tests/test_archive_least_privilege_runtime.py
# @ai-rules:
# 1. [Pattern]: VMER-3022 Phase 4A ATDD runtime unit tests (T-6..T-8) covering verify-first schema
#    readiness (OID + conjunctive AND single-privilege calls), 42501/28000/28P01 outage/wedge/no-DLQ
#    classification, KnowledgeGraphStore discrete KG_POSTGRES_* env + pool close, and archivist_wiring.
# 2. [Constraint]: Zero live DB/Redis; use AsyncMock/MagicMock and fakeredis (LuaCompatFakeRedis).
# 3. [Constraint]: Zero literal workstation paths or local URI schemes.
"""Runtime unit tests for archive & KG least-privilege readiness and outage handling (VMER-3022)."""
from __future__ import annotations

import asyncio
import logging
import re
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import asyncpg.exceptions as pgx
import pytest

from tests.archive_dsl import make_lua_redis

AUTH_PRIV_EXCEPTIONS = (
    ("42501", lambda: pgx.InsufficientPrivilegeError("permission denied")),
    ("28000", lambda: pgx.InvalidAuthorizationSpecificationError("no pg_hba entry")),
    ("28P01", lambda: pgx.InvalidPasswordError("password authentication failed")),
)

_COMMA_PRIV_CALL_RE = re.compile(
    r"has_(?:table|sequence|schema)_privilege\s*\([^)]*'[^']*,[^']*'\s*\)",
    re.IGNORECASE,
)


def _wrap_unavailable(exc: BaseException):
    from src.state.archive_models import ArchiveUnavailableError

    try:
        raise ArchiveUnavailableError(f"wrapped {type(exc).__name__}") from exc
    except ArchiveUnavailableError as wrapped:
        return wrapped


def _mock_conn_with_tx(row):
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=row)
    conn.execute = AsyncMock(return_value="OK")

    @asynccontextmanager
    async def _tx():
        yield

    conn.transaction = MagicMock(side_effect=_tx)
    return conn


def _mock_pool_for_conn(conn):
    pool = MagicMock()
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=conn)
    ctx.__aexit__ = AsyncMock(return_value=False)
    pool.acquire.return_value = ctx
    pool.close = AsyncMock()
    pool.terminate = MagicMock()
    return pool


def _assert_conjunctive_oid_sql(sql: str, *, required_objects: tuple[str, ...]) -> None:
    """Guard against PG comma-list OR semantics and text-name 42P01 traps."""
    assert not _COMMA_PRIV_CALL_RE.search(sql), (
        f"Comma-separated privilege list found (PG evaluates as OR): {sql}"
    )
    upper = sql.upper()
    assert not re.search(r"\bOR\b", upper), f"Unexpected OR operator in readiness SQL: {sql}"
    assert "COALESCE(" in upper and "FALSE" in upper
    assert "HAS_SCHEMA_PRIVILEGE" in upper
    assert "'PUBLIC'" in upper and "'USAGE'" in upper
    for obj in required_objects:
        assert f"to_regclass('public.{obj}')" in sql, f"Missing to_regclass OID for {obj}"


# --------------------------------------------------------------------------- T-6: archive_schema
class TestArchiveSchemaVerifyFirst:
    """T-6: Verify-first OID + conjunctive AND checks in archive_schema.ensure_schema()."""

    def test_schema_ready_sql_uses_oid_coalesce_and_single_priv_calls(self):
        from src.state import archive_schema

        sql = getattr(archive_schema, "_SCHEMA_READY_SQL", None)
        assert isinstance(sql, str) and sql.strip(), "_SCHEMA_READY_SQL must be defined"
        _assert_conjunctive_oid_sql(sql, required_objects=("closed_events", "closed_reports"))
        assert "pg_attribute" in sql and "raw_sha1" in sql and "attisdropped" in sql

        for table, privs in (
            ("closed_events", ("'SELECT'", "'INSERT'", "'UPDATE'")),
            ("closed_reports", ("'SELECT'", "'INSERT'")),
        ):
            for priv in privs:
                pattern = re.compile(
                    rf"has_table_privilege\s*\(\s*current_user\s*,\s*"
                    rf"to_regclass\('public\.{table}'\)\s*,\s*{priv}\s*\)",
                    re.IGNORECASE,
                )
                assert pattern.search(sql), f"Missing single-priv check {table} {priv}"

    @pytest.mark.asyncio
    async def test_skips_ddl_when_tables_and_privs_ok(self):
        from src.state import archive_schema

        conn = _mock_conn_with_tx({"tables_ok": True, "privs_ok": True})
        await archive_schema.ensure_schema(conn)

        conn.fetchrow.assert_awaited_once()
        checked_sql = conn.fetchrow.call_args.args[0]
        _assert_conjunctive_oid_sql(
            checked_sql, required_objects=("closed_events", "closed_reports")
        )
        conn.transaction.assert_not_called()
        conn.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_raises_42501_when_tables_ok_and_privs_missing_including_ro_only(self):
        from src.state import archive_schema

        conn = _mock_conn_with_tx({"tables_ok": True, "privs_ok": False})
        with pytest.raises(pgx.InsufficientPrivilegeError) as exc_info:
            await archive_schema.ensure_schema(conn)

        assert exc_info.value.sqlstate == "42501"
        conn.transaction.assert_not_called()
        conn.execute.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("row", [{"tables_ok": False, "privs_ok": False}, None])
    async def test_runs_advisory_locked_ddl_fallback_when_tables_missing_or_row_none(self, row):
        from src.state import archive_schema

        conn = _mock_conn_with_tx(row)
        await archive_schema.ensure_schema(conn)

        conn.fetchrow.assert_awaited_once()
        conn.transaction.assert_called_once()
        executed = [c.args[0] for c in conn.execute.call_args_list]
        assert any("pg_advisory_xact_lock" in sql for sql in executed)
        assert archive_schema.CLOSED_EVENTS_DDL in executed
        assert archive_schema.RAW_SHA1_DDL in executed
        assert archive_schema.CLOSED_REPORTS_DDL in executed
        for idx_ddl in archive_schema.INDEX_DDL:
            assert idx_ddl in executed


# --------------------------------------------------------------------------- T-7: outage + wedge + ledger
class TestPrivilegeAndAuthOutageClassification:
    """T-7: 42501/28000/28P01 are outages, wedge SchemaGuard, and never DLQ-quarantine."""

    @pytest.mark.parametrize("sqlstate,factory", AUTH_PRIV_EXCEPTIONS)
    @pytest.mark.parametrize("wrapped", [False, True])
    def test_is_archive_unavailable_and_is_missing_schema_for_auth_priv_errors(
        self, sqlstate, factory, wrapped
    ):
        from src.state.archive_outage import is_archive_unavailable, is_missing_schema

        raw = factory()
        assert raw.sqlstate == sqlstate
        exc = _wrap_unavailable(raw) if wrapped else raw
        assert is_archive_unavailable(exc) is True
        assert is_missing_schema(exc) is True

    @pytest.mark.parametrize("sqlstate,factory", AUTH_PRIV_EXCEPTIONS)
    def test_generic_exception_with_sqlstate_classified(self, sqlstate, factory):
        from src.state.archive_outage import is_archive_unavailable, is_missing_schema

        class _SyntheticPgError(RuntimeError):
            pass

        err = _SyntheticPgError(f"pg {sqlstate}")
        err.sqlstate = sqlstate  # type: ignore[attr-defined]
        assert is_archive_unavailable(err) is True
        assert is_missing_schema(err) is True
        wrapped = _wrap_unavailable(err)
        assert is_archive_unavailable(wrapped) is True
        assert is_missing_schema(wrapped) is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize("sqlstate,factory", AUTH_PRIV_EXCEPTIONS)
    @pytest.mark.parametrize("wrapped", [False, True])
    async def test_schema_guard_wedges_and_blocks_cold_tier_ready(
        self, sqlstate, factory, wrapped
    ):
        from src.state.archive_outage import cold_tier_ready
        from src.state.archive_schema_guard import SchemaGuard

        exc = _wrap_unavailable(factory()) if wrapped else factory()
        guard = SchemaGuard([])
        guard.ready = True
        assert guard.observe(exc) is True
        assert guard.wedged is True
        assert guard.ready is False

        async def _fail():
            raise exc

        ensuring_guard = SchemaGuard([_fail], min_interval_s=30.0, clock=lambda: 100.0)
        assert await ensuring_guard.maybe_ensure(force=True) is False
        assert ensuring_guard.wedged is True
        assert ensuring_guard.ready is False
        assert await cold_tier_ready(pool=None, schema=ensuring_guard) is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "sqlstate,factory,expected_msg",
        [
            ("42501", lambda: pgx.InsufficientPrivilegeError("denied"), "archive auth/privilege failure"),
            ("28000", lambda: pgx.InvalidAuthorizationSpecificationError("bad hba"), "archive auth/privilege failure"),
            ("28P01", lambda: pgx.InvalidPasswordError("bad pw"), "archive auth/privilege failure"),
            ("42P01", lambda: pgx.UndefinedTableError("missing table"), "archive schema missing"),
            ("3D000", lambda: pgx.InvalidCatalogNameError("missing db"), "archive schema missing"),
        ],
    )
    async def test_schema_guard_logs_root_sqlstate_distinctly_and_unwedges_on_recovery(
        self, caplog, sqlstate, factory, expected_msg
    ):
        from src.state.archive_schema_guard import SchemaGuard

        state = {"ok": False}

        async def _ensure():
            if not state["ok"]:
                raise _wrap_unavailable(factory())

        guard = SchemaGuard([_ensure], min_interval_s=0.0)
        guard.ready = True
        with caplog.at_level(logging.ERROR, logger="darwin.archive.schema"):
            assert guard.observe(_wrap_unavailable(factory())) is True
        assert guard.wedged is True and guard.ready is False
        assert expected_msg in caplog.text
        assert f"sqlstate={sqlstate}" in caplog.text

        state["ok"] = True
        assert await guard.maybe_ensure(force=True) is True
        assert guard.wedged is False and guard.ready is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize("sqlstate,factory", AUTH_PRIV_EXCEPTIONS)
    @pytest.mark.parametrize("wrapped", [False, True])
    async def test_failure_ledger_treats_auth_priv_errors_as_transient_zero_dlq(
        self, sqlstate, factory, wrapped
    ):
        from src.state import archive_keys as AK
        from src.state.archive_errors import MAX_ATTEMPTS, FailureLedger

        redis = await make_lua_redis()
        ledger = FailureLedger(redis)
        event_id = f"evt-auth-{sqlstate.lower()}-{'w' if wrapped else 'd'}"
        exc = _wrap_unavailable(factory()) if wrapped else factory()

        for _ in range(MAX_ATTEMPTS + 2):
            await redis.lpush(AK.ARCHIVE_INFLIGHT, event_id)
            handled = await ledger.handle(event_id, AK.ARCHIVE_INFLIGHT, exc)
            assert handled is True

        assert await redis.zcard(AK.ARCHIVE_DEAD) == 0
        assert await redis.hget(AK.ARCHIVE_ATTEMPTS, event_id) is None
        assert event_id in await redis.lrange(AK.ARCHIVE_QUEUE, 0, -1)
        assert event_id not in await redis.lrange(AK.ARCHIVE_INFLIGHT, 0, -1)

    @pytest.mark.asyncio
    async def test_non_outage_error_still_quarantines_control(self):
        from src.state import archive_keys as AK
        from src.state.archive_errors import MAX_ATTEMPTS, FailureLedger
        from src.state.archive_outage import is_archive_unavailable, is_missing_schema
        from src.state.archive_schema_guard import SchemaGuard

        err = ValueError("corrupt payload")
        assert is_archive_unavailable(err) is False
        assert is_missing_schema(err) is False

        guard = SchemaGuard([])
        guard.ready = True
        assert guard.observe(err) is False
        assert guard.wedged is False
        assert guard.ready is True

        redis = await make_lua_redis()
        ledger = FailureLedger(redis)
        for _ in range(MAX_ATTEMPTS):
            await redis.lpush(AK.ARCHIVE_INFLIGHT, "evt-bad-01")
            await ledger.handle("evt-bad-01", AK.ARCHIVE_INFLIGHT, err)
        assert await redis.zscore(AK.ARCHIVE_DEAD, "evt-bad-01") is not None


# --------------------------------------------------------------------------- T-8: KG store + wiring
class TestKnowledgeGraphVerifyFirstAndDiscreteConfig:
    """T-8: Verify-first _KG_SCHEMA_READY_SQL, guaranteed pool close, discrete KG_POSTGRES_* env."""

    def test_kg_schema_ready_sql_uses_oid_coalesce_and_single_priv_calls(self):
        from src.memory import knowledge_graph as kg

        sql = getattr(kg, "_KG_SCHEMA_READY_SQL", None)
        assert isinstance(sql, str) and sql.strip(), "_KG_SCHEMA_READY_SQL must be defined"
        _assert_conjunctive_oid_sql(
            sql,
            required_objects=(
                "kg_entities",
                "kg_relationships",
                "kg_entities_id_seq",
                "kg_relationships_id_seq",
            ),
        )
        for table in ("kg_entities", "kg_relationships"):
            for priv in ("'SELECT'", "'INSERT'", "'UPDATE'"):
                pat = re.compile(
                    rf"has_table_privilege\s*\(\s*current_user\s*,\s*"
                    rf"to_regclass\('public\.{table}'\)\s*,\s*{priv}\s*\)",
                    re.IGNORECASE,
                )
                assert pat.search(sql), f"Missing single-priv table check {table} {priv}"
        for seq in ("kg_entities_id_seq", "kg_relationships_id_seq"):
            for priv in ("'USAGE'", "'SELECT'"):
                pat = re.compile(
                    rf"has_sequence_privilege\s*\(\s*current_user\s*,\s*"
                    rf"to_regclass\('public\.{seq}'\)\s*,\s*{priv}\s*\)",
                    re.IGNORECASE,
                )
                assert pat.search(sql), f"Missing single-priv sequence check {seq} {priv}"
        for col in ("summary", "evidence", "source_event_id", "source_event_ids", "weight"):
            assert col in sql, f"Missing column check for {col}"

    @pytest.mark.asyncio
    async def test_ensure_initialized_skips_ddl_when_tables_and_privs_ok(self):
        from src.memory.knowledge_graph import (
            KG_ACQUIRE_TIMEOUT_SECONDS,
            KG_QUERY_TIMEOUT_SECONDS,
            KnowledgeGraphStore,
        )

        conn = _mock_conn_with_tx({"tables_ok": True, "privs_ok": True})
        pool = _mock_pool_for_conn(conn)
        create_pool = AsyncMock(return_value=pool)
        store = KnowledgeGraphStore(url="postgresql://kg:pw@localhost:5432/knowledge_graph")

        with patch("asyncpg.create_pool", create_pool):
            ok = await store._ensure_initialized()

        assert ok is True
        assert store._initialized is True
        assert store._pool is pool
        _, create_kw = create_pool.call_args
        assert create_kw["timeout"] == KG_ACQUIRE_TIMEOUT_SECONDS
        assert create_kw["command_timeout"] == KG_QUERY_TIMEOUT_SECONDS
        conn.fetchrow.assert_awaited_once()
        _assert_conjunctive_oid_sql(
            conn.fetchrow.call_args.args[0],
            required_objects=(
                "kg_entities",
                "kg_relationships",
                "kg_entities_id_seq",
                "kg_relationships_id_seq",
            ),
        )
        conn.execute.assert_not_awaited()
        pool.close.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_ensure_initialized_closes_pool_when_tables_ok_and_privs_missing(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore

        conn = _mock_conn_with_tx({"tables_ok": True, "privs_ok": False})
        pool = _mock_pool_for_conn(conn)
        store = KnowledgeGraphStore(url="postgresql://kg:pw@localhost:5432/knowledge_graph")

        with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
            ok = await store._ensure_initialized()

        assert ok is False
        assert store._initialized is False
        assert store._pool is None
        conn.execute.assert_not_awaited()
        pool.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_ensure_initialized_cancelled_error_closes_or_terminates_pool(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore

        conn = _mock_conn_with_tx({"tables_ok": True, "privs_ok": True})
        conn.fetchrow = AsyncMock(side_effect=asyncio.CancelledError())
        pool = _mock_pool_for_conn(conn)
        pool.close = AsyncMock(side_effect=asyncio.TimeoutError())
        store = KnowledgeGraphStore(url="postgresql://kg:pw@localhost:5432/knowledge_graph")

        with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
            with pytest.raises(asyncio.CancelledError):
                await store._ensure_initialized()

        pool.close.assert_awaited_once()
        pool.terminate.assert_called_once()
        assert store._pool is None and store._initialized is False

    @pytest.mark.asyncio
    async def test_close_pool_propagates_cancelled_error_and_swallows_exceptions(self):
        from src.memory.knowledge_graph import _close_pool

        cancelled_pool = _mock_pool_for_conn(AsyncMock())
        cancelled_pool.close = AsyncMock(side_effect=asyncio.CancelledError())
        with pytest.raises(asyncio.CancelledError):
            await _close_pool(cancelled_pool)
        cancelled_pool.terminate.assert_called_once()

        for exc in (asyncio.TimeoutError(), RuntimeError("boom")):
            err_pool = _mock_pool_for_conn(AsyncMock())
            err_pool.close = AsyncMock(side_effect=exc)
            await _close_pool(err_pool)
            err_pool.terminate.assert_called_once()

    @pytest.mark.asyncio
    async def test_ensure_initialized_retry_cooldown_and_reset_on_close(self, monkeypatch):
        from src.memory import knowledge_graph as kg

        now = {"t": 100.0}
        monkeypatch.setattr(kg.time, "monotonic", lambda: now["t"])
        create_pool = AsyncMock(side_effect=pgx.InvalidPasswordError("bad secret-pw-123"))
        store = kg.KnowledgeGraphStore(url="postgresql://u:secret-pw-123@host:5432/kg")

        with patch("asyncpg.create_pool", create_pool):
            assert await store._ensure_initialized() is False
            assert create_pool.await_count == 1
            now["t"] = 120.0
            assert await store._ensure_initialized() is False
            assert create_pool.await_count == 1  # suppressed by 30s cooldown
            now["t"] = 131.0
            assert await store._ensure_initialized() is False
            assert create_pool.await_count == 2  # retried after cooldown
            await store.close()
            assert store._last_fail_ts is None
            assert await store._ensure_initialized() is False
            assert create_pool.await_count == 3  # close() cleared cooldown

    @pytest.mark.asyncio
    async def test_init_failure_warning_does_not_leak_dsn_or_password(self, caplog):
        from src.memory.knowledge_graph import KnowledgeGraphStore

        secret = "SuperSecretPw!99"
        dsn = f"postgresql://darwin:{secret}@pg.internal:5432/knowledge_graph"
        store = KnowledgeGraphStore(url=dsn)
        with (
            patch("asyncpg.create_pool", AsyncMock(side_effect=RuntimeError(f"boom {dsn}"))),
            caplog.at_level(logging.WARNING, logger="src.memory.knowledge_graph"),
        ):
            assert await store._ensure_initialized() is False

        assert "RuntimeError" in caplog.text
        assert secret not in caplog.text
        assert dsn not in caplog.text

    @pytest.mark.asyncio
    @pytest.mark.parametrize("row", [{"tables_ok": False, "privs_ok": False}, None])
    async def test_ensure_initialized_runs_advisory_locked_ddl_fallback_and_rechecks(self, row):
        from src.memory.knowledge_graph import _SCHEMA_DDL, KnowledgeGraphStore

        conn = _mock_conn_with_tx(row)
        pool = _mock_pool_for_conn(conn)
        store = KnowledgeGraphStore(url="postgresql://owner:pw@localhost:5432/knowledge_graph")

        with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
            ok = await store._ensure_initialized()

        assert ok is True
        conn.transaction.assert_called_once()
        assert conn.fetchrow.await_count == 2
        _assert_conjunctive_oid_sql(
            conn.fetchrow.call_args_list[0].args[0],
            required_objects=(
                "kg_entities",
                "kg_relationships",
                "kg_entities_id_seq",
                "kg_relationships_id_seq",
            ),
        )
        executed = [c.args[0] for c in conn.execute.call_args_list]
        assert executed == ["SELECT pg_advisory_xact_lock(29830002)", _SCHEMA_DDL]
        pool.close.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "recheck_row,expect_ok,expect_closed",
        [
            ({"tables_ok": True, "privs_ok": True}, True, False),
            ({"tables_ok": True, "privs_ok": False}, False, True),
        ],
    )
    async def test_ensure_initialized_recheck_under_lock_skips_ddl_after_concurrent_create(
        self, recheck_row, expect_ok, expect_closed
    ):
        from src.memory.knowledge_graph import _SCHEMA_DDL, KnowledgeGraphStore

        conn = _mock_conn_with_tx(None)
        conn.fetchrow = AsyncMock(side_effect=[{"tables_ok": False, "privs_ok": False}, recheck_row])
        pool = _mock_pool_for_conn(conn)
        store = KnowledgeGraphStore(url="postgresql://owner:pw@localhost:5432/knowledge_graph")

        with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
            ok = await store._ensure_initialized()

        assert ok is expect_ok
        conn.transaction.assert_called_once()
        executed = [c.args[0] for c in conn.execute.call_args_list]
        assert "SELECT pg_advisory_xact_lock(29830002)" in executed
        assert _SCHEMA_DDL not in executed
        assert (pool.close.await_count == 1) is expect_closed

    @pytest.mark.asyncio
    async def test_discrete_env_overrides_nonempty_module_global_with_special_password(
        self, monkeypatch
    ):
        from src.memory import knowledge_graph as kg

        special_pw = "p@ss:w/rd?#%"
        monkeypatch.setattr(kg, "KG_POSTGRES_URL", "postgresql://darwin:stale@old-host:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_URL", "postgresql://darwin:stale@old-host:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_HOST", "pg-kg.internal")
        monkeypatch.setenv("KG_POSTGRES_PORT", "5433")
        monkeypatch.setenv("KG_POSTGRES_DB", "kg_custom")
        monkeypatch.setenv("KG_POSTGRES_USER", "darwin_kg_rw")
        monkeypatch.setenv("KG_POSTGRES_PASSWORD", special_pw)

        conn = _mock_conn_with_tx({"tables_ok": True, "privs_ok": True})
        pool = _mock_pool_for_conn(conn)
        create_pool = AsyncMock(return_value=pool)
        store = kg.KnowledgeGraphStore(url="")

        with patch("asyncpg.create_pool", create_pool):
            ok = await store._ensure_initialized()

        assert ok is True
        create_pool.assert_awaited_once()
        args, kwargs = create_pool.call_args
        assert (args[0] if args else kwargs.get("dsn")) is None
        assert kwargs["host"] == "pg-kg.internal"
        assert kwargs["port"] == 5433
        assert kwargs["database"] == "kg_custom"
        assert kwargs["user"] == "darwin_kg_rw"
        assert kwargs["password"] == special_pw

    @pytest.mark.asyncio
    async def test_malformed_kg_postgres_port_stays_fail_open(self, monkeypatch):
        from src.memory import knowledge_graph as kg

        monkeypatch.setattr(kg, "KG_POSTGRES_URL", "postgresql://darwin:owner@old:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_URL", "postgresql://darwin:owner@old:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_HOST", "pg-kg.internal")
        monkeypatch.setenv("KG_POSTGRES_PORT", "not-a-port")
        monkeypatch.setenv("KG_POSTGRES_USER", "darwin_kg_rw")
        monkeypatch.setenv("KG_POSTGRES_PASSWORD", "secret")

        create_pool = AsyncMock()
        store = kg.KnowledgeGraphStore(url="")
        with patch("asyncpg.create_pool", create_pool):
            ok = await store._ensure_initialized()

        assert ok is False
        assert store._initialized is False
        create_pool.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("blank_user", ["", "   "])
    async def test_blank_kg_postgres_user_with_host_returns_false_without_pool(
        self, monkeypatch, blank_user
    ):
        from src.memory import knowledge_graph as kg

        monkeypatch.setattr(kg, "KG_POSTGRES_URL", "postgresql://darwin:owner@old:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_HOST", "pg-kg.internal")
        monkeypatch.setenv("KG_POSTGRES_PORT", "5432")
        monkeypatch.setenv("KG_POSTGRES_USER", blank_user)
        monkeypatch.setenv("KG_POSTGRES_PASSWORD", "secret")

        create_pool = AsyncMock()
        store = kg.KnowledgeGraphStore(url="")
        with patch("asyncpg.create_pool", create_pool):
            ok = await store._ensure_initialized()

        assert ok is False
        assert store._initialized is False
        create_pool.assert_not_awaited()

    def test_resolve_kg_connect_args_defaults_whitespace_host_and_explicit_empty_url(self, monkeypatch):
        from src.memory import knowledge_graph as kg

        # Defaults: port=5432, database="knowledge_graph"
        monkeypatch.setenv("KG_POSTGRES_HOST", "pg-kg.internal")
        monkeypatch.setenv("KG_POSTGRES_USER", "darwin_kg_rw")
        monkeypatch.delenv("KG_POSTGRES_PORT", raising=False)
        monkeypatch.delenv("KG_POSTGRES_DB", raising=False)
        monkeypatch.delenv("KG_POSTGRES_PASSWORD", raising=False)
        dsn, kw = kg._resolve_kg_connect_args("")
        assert dsn is None
        assert kw == {
            "host": "pg-kg.internal",
            "port": 5432,
            "database": "knowledge_graph",
            "user": "darwin_kg_rw",
            "password": "",
        }

        # Whitespace KG_POSTGRES_HOST refuses connect (never falls back to KG_POSTGRES_URL)
        monkeypatch.setattr(kg, "KG_POSTGRES_URL", "postgresql://darwin:owner@old:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_URL", "postgresql://darwin:owner@old:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_HOST", "   ")
        assert kg._resolve_kg_connect_args("") == (None, {})

        # Explicit KG_POSTGRES_URL="" (when KG_POSTGRES_HOST absent) disables KG despite module global
        monkeypatch.delenv("KG_POSTGRES_HOST", raising=False)
        monkeypatch.setenv("KG_POSTGRES_URL", "")
        assert kg._resolve_kg_connect_args("") == (None, {})


class TestArchivistWiring:
    """T-8: archivist_wiring deduplicates SchemaGuard, guards blank host, and registers closers."""

    @pytest.mark.asyncio
    async def test_build_deduplicates_schema_guard_and_passes_empty_url_when_kg_host_set(
        self, monkeypatch
    ):
        from src import archivist_wiring

        monkeypatch.setenv("KG_POSTGRES_HOST", "pg-kg.internal")
        monkeypatch.setenv("KG_POSTGRES_URL", "postgresql://darwin:owner@legacy:5432/kg")
        monkeypatch.setenv("KG_POSTGRES_USER", "darwin_kg_rw")
        monkeypatch.setenv("KG_POSTGRES_PASSWORD", "pw")

        captured_ensurers = []
        captured_kg_urls = []

        class _FakeGuard:
            def __init__(self, ensurers, **_kw):
                captured_ensurers.extend(ensurers)
                self.ready = True
                self.wedged = False

            async def maybe_ensure(self, *, force=False):
                return True

        class _FakeKG:
            def __init__(self, url=""):
                captured_kg_urls.append(url)

            async def close(self):
                pass

        redis = await make_lua_redis()
        closers: list = []
        with (
            patch("src.state.archive_schema_guard.SchemaGuard", _FakeGuard),
            patch("src.memory.knowledge_graph.KnowledgeGraphStore", _FakeKG),
        ):
            await archivist_wiring.build(redis, closers)

        assert len(captured_ensurers) == 1, f"Expected 1 ensurer, got {len(captured_ensurers)}"
        assert captured_kg_urls == [""]
        assert any(getattr(fn, "__qualname__", "").endswith("_FakeKG.close") for fn in closers)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "host_val,url_val",
        [("   ", "postgresql://darwin:owner@legacy:5432/kg"), (None, ""), (None, None)],
    )
    async def test_build_disables_kg_on_whitespace_host_or_absent_url(
        self, monkeypatch, host_val, url_val
    ):
        from src import archivist_wiring

        if host_val is None:
            monkeypatch.delenv("KG_POSTGRES_HOST", raising=False)
        else:
            monkeypatch.setenv("KG_POSTGRES_HOST", host_val)
        if url_val is None:
            monkeypatch.delenv("KG_POSTGRES_URL", raising=False)
        else:
            monkeypatch.setenv("KG_POSTGRES_URL", url_val)

        redis = await make_lua_redis()
        closers: list = []
        with patch("src.memory.knowledge_graph.KnowledgeGraphStore") as fake_kg:
            consumer, _ = await archivist_wiring.build(redis, closers)

        fake_kg.assert_not_called()
        assert consumer.items.archivist.kg_store is None
        assert len(closers) == 1  # pool.close only

    @pytest.mark.asyncio
    async def test_build_uses_kg_url_when_only_url_env_set(self, monkeypatch):
        from src import archivist_wiring

        monkeypatch.delenv("KG_POSTGRES_HOST", raising=False)
        monkeypatch.setenv("KG_POSTGRES_URL", "postgresql://darwin:owner@legacy:5432/kg")

        captured_kg_urls = []

        class _FakeKG:
            def __init__(self, url=""):
                captured_kg_urls.append(url)

            async def close(self):
                pass

        redis = await make_lua_redis()
        closers: list = []
        with patch("src.memory.knowledge_graph.KnowledgeGraphStore", _FakeKG):
            await archivist_wiring.build(redis, closers)

        assert captured_kg_urls == ["postgresql://darwin:owner@legacy:5432/kg"]
