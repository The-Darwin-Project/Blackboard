# BlackBoard/tests/test_argocd_instance_store.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Step 1 (T-1, T-2, T-3 model/store): IAM argocd_instance, schema v4, G4 SSRF validation, G6 readwrite seed, and Memory/Postgres ArgoCDInstanceStore.
# 2. [Pattern]: Layer 3 drivers wrap fake PG16 conn/pool, MemoryArgoCDInstanceStore, and PostgresArgoCDInstanceStore; imports SUT lazily inside tests so pytest collects cleanly in RED phase.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files; keep assertions focused on public API contracts.
"""ATDD specs for Step 1: Schema v4, ArgoCD instance models (G4/G6/G8), and instance stores (T-1..T-3)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, get_args
from unittest.mock import AsyncMock, patch

import asyncpg
import pytest

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

_NOW = datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc)


def _sample_row(
    slug: str = "p02",
    *,
    display_name: str = "Cluster P02",
    server_url: str = "https://argocd-p02.example.com",
    secret_name: str = "argocd-p02-creds",
    insecure_tls: bool = True,
    access_mode: str = "readonly",
    enabled: bool = True,
    alerting_enabled: bool = True,
    app_namespace_filter: str = "",
) -> dict[str, Any]:
    return {
        "slug": slug,
        "display_name": display_name,
        "server_url": server_url,
        "secret_name": secret_name,
        "insecure_tls": insecure_tls,
        "access_mode": access_mode,
        "enabled": enabled,
        "alerting_enabled": alerting_enabled,
        "app_namespace_filter": app_namespace_filter,
        "created_at": _NOW,
        "updated_at": _NOW,
    }


class _FakeSqlstateError(asyncpg.PostgresError):
    """Test helper simulating asyncpg.PostgresError with an explicit SQLSTATE."""

    def __init__(self, message: str, sqlstate: str) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


class _FakeTransaction:
    def __init__(self, conn: _FakeSchemaConn) -> None:
        self._conn = conn

    async def __aenter__(self) -> _FakeTransaction:
        self._conn.tx_depth += 1
        self._conn.tx_count += 1
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self._conn.tx_depth -= 1
        return False


class _FakeSchemaConn:
    """Layer 3: Captures SQL statements, transaction boundaries, and scripted responses."""

    def __init__(
        self,
        *,
        fetchval_results: list[Any] | None = None,
        fetch_results: list[list[dict[str, Any]]] | None = None,
        fetchrow_results: list[dict[str, Any] | None] | None = None,
        execute_results: list[str] | None = None,
        execute_exc: BaseException | None = None,
        fetch_exc: BaseException | None = None,
        fetchval_exc: BaseException | None = None,
        fetchrow_exc: BaseException | None = None,
    ) -> None:
        self.executed: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.fetchvals: list[tuple[str, tuple[Any, ...]]] = []
        self.fetches: list[tuple[str, tuple[Any, ...]]] = []
        self.fetchrows: list[tuple[str, tuple[Any, ...]]] = []
        self.tx_depth = 0
        self.tx_count = 0
        self._fetchval_q = list(fetchval_results or [])
        self._fetch_q = list(fetch_results or [])
        self._fetchrow_q = list(fetchrow_results or [])
        self._execute_q = list(execute_results or [])
        self._execute_exc = execute_exc
        self._fetch_exc = fetch_exc
        self._fetchval_exc = fetchval_exc
        self._fetchrow_exc = fetchrow_exc

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction(self)

    async def execute(self, sql: str, *args: Any, **kwargs: Any) -> str:
        self.executed.append((sql, args, kwargs))
        if self._execute_exc is not None:
            raise self._execute_exc
        if self._execute_q:
            return self._execute_q.pop(0)
        return "OK"

    async def fetchval(self, sql: str, *args: Any, **kwargs: Any) -> Any:
        self.fetchvals.append((sql, args))
        if self._fetchval_exc is not None:
            raise self._fetchval_exc
        if self._fetchval_q:
            return self._fetchval_q.pop(0)
        return None

    async def fetch(self, sql: str, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        self.fetches.append((sql, args))
        if self._fetch_exc is not None:
            raise self._fetch_exc
        if self._fetch_q:
            return self._fetch_q.pop(0)
        return []

    async def fetchrow(self, sql: str, *args: Any, **kwargs: Any) -> dict[str, Any] | None:
        self.fetchrows.append((sql, args))
        if self._fetchrow_exc is not None:
            raise self._fetchrow_exc
        if self._fetchrow_q:
            return self._fetchrow_q.pop(0)
        return None


class _FakeAsyncPool:
    """Layer 3: Mimics IAMDatabasePool recording acquire() call signatures & health transitions."""

    def __init__(self, conn: _FakeSchemaConn, *, is_healthy: bool = True) -> None:
        self._conn = conn
        self.is_healthy = is_healthy
        self.acquire_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.unhealthy_reasons: list[str] = []
        self.success_count = 0
        self.timeout_count = 0

    def mark_unhealthy(self, reason: str = "unavailable") -> None:
        self.is_healthy = False
        self.unhealthy_reasons.append(reason)

    def record_success(self) -> None:
        self.success_count += 1

    def record_timeout(self) -> None:
        self.timeout_count += 1

    @asynccontextmanager
    async def acquire(self, *args: Any, **kwargs: Any):
        self.acquire_calls.append((args, kwargs))
        yield self._conn


class _ArgoCDStoreDSL:
    """Layer 2: Domain operations over any ArgoCDInstanceStorePort."""

    def __init__(self, store: Any) -> None:
        self.store = store

    async def register_instance(
        self,
        slug: str = "p02",
        *,
        display_name: str = "Cluster P02",
        server_url: str = "https://argocd-p02.example.com",
        secret_name: str = "argocd-p02-creds",
        insecure_tls: bool = True,
        access_mode: str = "readonly",
        enabled: bool = True,
        alerting_enabled: bool = True,
        app_namespace_filter: str = "",
        actor_email: str = "admin@example.com",
    ) -> Any:
        from src.observers.argocd_models import ArgoCDInstanceConfig

        cfg = ArgoCDInstanceConfig(
            slug=slug,
            display_name=display_name,
            server_url=server_url,
            secret_name=secret_name,
            insecure_tls=insecure_tls,
            access_mode=access_mode,
            enabled=enabled,
            alerting_enabled=alerting_enabled,
            app_namespace_filter=app_namespace_filter,
        )
        return await self.store.create_instance(cfg, actor_email=actor_email)

    async def update_instance(self, slug: str, *, actor_email: str = "admin@example.com", **fields: Any) -> Any:
        from src.observers.argocd_models import ArgoCDInstancePatch

        patch_obj = ArgoCDInstancePatch(**fields)
        return await self.store.update_instance(slug, patch_obj, actor_email=actor_email)

    async def delete_instance(self, slug: str, *, actor_email: str = "admin@example.com") -> Any:
        return await self.store.delete_instance(slug, actor_email=actor_email)

    async def list_instances(self) -> list[Any]:
        return await self.store.list_instances()

    async def get_instance(self, slug: str) -> Any:
        return await self.store.get_instance(slug)

    async def seed_default_instance(self) -> Any:
        from src.observers.argocd_store import seed_default_argocd_instance

        return await seed_default_argocd_instance(self.store)

    async def record_test_audit(self, slug: str, actor_email: str, outcome_class: str) -> Any:
        return await self.store.record_test_audit(slug, actor_email, outcome_class)


# =============================================================================
# T-1: IAM models, REQUESTS_SCHEMA_DDL, and schema_v4 idempotency
# =============================================================================


class TestT1IamModelsAndSchemaV4:
    """Layer 1: T-1 — IAM argocd_instance type, PRIMARY_ARGOCD_SLUG, and version-gated schema_v4."""

    def test_t1_iam_models_expose_argocd_instance_and_primary_slug(self):
        from src.iam.models import PRIMARY_ARGOCD_SLUG, VALID_RESOURCE_TYPES, ResourceType

        assert "argocd_instance" in get_args(ResourceType)
        assert "argocd_instance" in VALID_RESOURCE_TYPES
        assert PRIMARY_ARGOCD_SLUG == "openshift-gitops"

    def test_t1_requests_schema_ddl_allows_argocd_instance(self):
        from src.iam.schema_requests import REQUESTS_SCHEMA_DDL

        assert "'argocd_instance'" in REQUESTS_SCHEMA_DDL

    @pytest.mark.asyncio
    async def test_t1_apply_schema_v4_migrates_constraints_and_creates_tables(self):
        from src.iam.schema_v4 import apply_schema_v4

        conn = _FakeSchemaConn(
            fetchval_results=[4],
            fetch_results=[
                [
                    {"conname": "team_resource_bindings_resource_type_check"},
                    {"conname": "legacy_rtype_chk"},
                ]
            ],
        )

        applied = await apply_schema_v4(conn)

        assert applied is True
        assert any(
            "INSERT INTO iam_schema_version (version) VALUES (4)" in sql
            and "ON CONFLICT" in sql
            and "RETURNING version" in sql
            for sql, _ in conn.fetchvals
        )
        assert any(
            "pg_constraint" in sql and "resource_type" in sql
            for sql, _ in conn.fetches
        )
        all_sql = "\n".join(sql for sql, _, _ in conn.executed)
        assert "DROP CONSTRAINT IF EXISTS" in all_sql
        assert "team_resource_bindings_resource_type_check" in all_sql
        assert "legacy_rtype_chk" in all_sql
        assert "chk_team_resource_bindings_resource_type" in all_sql
        assert "'argocd_instance'" in all_sql
        assert "CREATE TABLE IF NOT EXISTS argocd_instances" in all_sql
        assert "insecure_tls BOOLEAN NOT NULL DEFAULT FALSE" in all_sql
        assert "access_mode TEXT NOT NULL DEFAULT 'readonly'" in all_sql
        assert "CHECK (access_mode IN ('readonly', 'readwrite'))" in all_sql
        assert "app_namespace_filter TEXT NOT NULL DEFAULT ''" in all_sql
        assert "slug" in all_sql and "secret_name" in all_sql
        assert "CREATE TABLE IF NOT EXISTS argocd_instance_seed_meta" in all_sql
        assert "CHECK (id = 1)" in all_sql

    @pytest.mark.asyncio
    async def test_t1_apply_schema_v4_is_idempotent_when_version_already_applied(self):
        from src.iam.schema_v4 import apply_schema_v4

        conn = _FakeSchemaConn(fetchval_results=[None])

        applied = await apply_schema_v4(conn)

        assert applied is False
        assert conn.executed == []
        assert conn.fetches == []

    @pytest.mark.asyncio
    async def test_t1_ensure_iam_schema_invokes_schema_v4(self):
        from src.iam.schema import ensure_iam_schema

        # v2 -> None (already applied), v3 -> None (already applied), v4 -> 4 (run now)
        conn = _FakeSchemaConn(fetchval_results=[None, None, 4], fetch_results=[[]])

        await ensure_iam_schema(conn)

        assert any(
            "INSERT INTO iam_schema_version (version) VALUES (4)" in sql
            for sql, _ in conn.fetchvals
        )
        all_sql = "\n".join(sql for sql, _, _ in conn.executed)
        assert "CREATE TABLE IF NOT EXISTS argocd_instances" in all_sql
        assert "CREATE TABLE IF NOT EXISTS argocd_instance_seed_meta" in all_sql


# =============================================================================
# T-3 (model portion): ArgoCD models, G4 SSRF validation, segment & key builders
# =============================================================================


class TestT3ArgoCDModelsAndValidation:
    """Layer 1: T-3 — ArgoCD model contracts, G4 SSRF/URL normalization, and canonical key builders."""

    def test_t3_model_constants_defaults_and_contracts(self):
        from src.iam import models as iam_models
        from src.observers import argocd_models

        assert argocd_models.PRIMARY_ARGOCD_SLUG == iam_models.PRIMARY_ARGOCD_SLUG == "openshift-gitops"
        assert argocd_models.MAX_ARGOCD_INSTANCES == 50

        cfg = argocd_models.ArgoCDInstanceConfig(
            slug="p02",
            display_name="Cluster P02",
            server_url="argocd-p02.example.com:443/",
            secret_name="argocd-p02-creds",
        )
        assert cfg.access_mode == "readonly"
        assert cfg.insecure_tls is False
        assert cfg.enabled is True
        assert cfg.alerting_enabled is True
        assert cfg.app_namespace_filter == ""
        assert cfg.server_url == "https://argocd-p02.example.com:443"

        patch_obj = argocd_models.ArgoCDInstancePatch(enabled=False, alerting_enabled=False)
        assert patch_obj.enabled is False and patch_obj.alerting_enabled is False

        status = argocd_models.ArgoCDInstanceRuntimeStatus(
            status="connected", last_sync_ts=123.0, app_count=10, service_count=20, last_error=None
        )
        assert status.status == "connected" and status.app_count == 10 and status.service_count == 20

        creds = argocd_models.ArgoCDCredentials(
            server_url="https://argocd-p02.example.com",
            auth_token="dummy-token",
            username="admin",
            token_type="bearer",
        )
        assert creds.server_url == "https://argocd-p02.example.com" and creds.token_type == "bearer"

    @pytest.mark.parametrize(
        ("raw_url", "expected"),
        [
            ("", ""),
            ("argocd.example.com:443", "https://argocd.example.com:443"),
            ("argocd.example.com:443/", "https://argocd.example.com:443"),
            ("https://argocd.example.com/", "https://argocd.example.com"),
            ("http://argocd-server.openshift-gitops.svc:8080/", "http://argocd-server.openshift-gitops.svc:8080"),
            ("http://argocd-server.argocd.svc.cluster.local", "http://argocd-server.argocd.svc.cluster.local"),
        ],
    )
    def test_t3_valid_server_urls_and_normalization(self, raw_url: str, expected: str):
        from src.observers.argocd_models import ArgoCDInstanceConfig

        cfg = ArgoCDInstanceConfig(
            slug="p02", display_name="P02", server_url=raw_url, secret_name="argocd-p02-creds"
        )
        assert cfg.server_url == expected

    @pytest.mark.parametrize(
        "bad_url",
        [
            "http://external.example.com",
            "https://user:pass@argocd.example.com",
            "ftp://argocd.example.com",
            "file:///etc/passwd",
            "https://argocd.example.com?x=1",
            "https://argocd.example.com#frag",
            "https://argocd.example.com/a/../b",
            "https://argocd.example.com\r\nX-Injected: 1",
            "https://argocd.example.com\x00",
            "https://localhost",
            "https://foo.localhost",
            "https://localhost.",
            "https://127.0.0.1",
            "https://[::1]",
            "https://169.254.169.254",
            "https://[fe80::1]",
            "https://0.0.0.0",
            "https://0.1.2.3",
            "https://[::]",
            "https://[::ffff:127.0.0.1]",
            "https://[::ffff:169.254.169.254]",
            "https://[fd00:ec2::254]",
            "https://metadata.google.internal",
            "https://100.64.0.1",
            "https://100.100.100.200",
            "https://224.0.0.1",
            "https://[ff02::1]",
        ],
    )
    def test_t3_rejects_ssrf_and_invalid_server_urls(self, bad_url: str):
        from src.observers.argocd_models import ArgoCDInstanceConfig

        with pytest.raises(ValueError):
            ArgoCDInstanceConfig(
                slug="p02", display_name="P02", server_url=bad_url, secret_name="argocd-p02-creds"
            )

    @pytest.mark.parametrize("bad_slug", ["", "Upper", "-leading", "a/b", "has space", "a" * 64, "my-slug-", "valid-slug\n"])
    def test_t3_rejects_invalid_slugs(self, bad_slug: str):
        from src.observers.argocd_models import ArgoCDInstanceConfig

        with pytest.raises(ValueError):
            ArgoCDInstanceConfig(
                slug=bad_slug,
                display_name="Bad",
                server_url="https://argocd.example.com",
                secret_name="argocd-creds",
            )

    @pytest.mark.parametrize(
        "bad_secret", ["", "Upper", "-leading", "trailing-", "bad_underscore", "a" * 254, "valid-secret\n"]
    )
    def test_t3_rejects_invalid_rfc1123_secret_names(self, bad_secret: str):
        from src.observers.argocd_models import ArgoCDInstanceConfig

        with pytest.raises(ValueError):
            ArgoCDInstanceConfig(
                slug="p02",
                display_name="Bad Secret",
                server_url="https://argocd.example.com",
                secret_name=bad_secret,
            )

    @pytest.mark.parametrize(
        "bad_segment", ["", "a/b", "a|b", "a:b", "a*", "a?", "a[0]", "a]b", "a b", "a\nb", "a\x00b"]
    )
    def test_t3_validate_argocd_segment_rejects_unsafe_chars(self, bad_segment: str):
        from src.observers.argocd_models import validate_argocd_segment

        with pytest.raises(ValueError):
            validate_argocd_segment(bad_segment)

    def test_t3_build_app_key_and_build_service_key(self):
        from src.observers.argocd_models import build_app_key, build_service_key

        assert build_app_key("openshift-gitops", "openshift-gitops", "payments", "openshift-gitops") == (
            "openshift-gitops/payments"
        )
        assert build_app_key("openshift-gitops", "openshift-gitops", "payments", "") == (
            "openshift-gitops/payments"
        )
        assert build_app_key("p02", "team-alpha", "payments", "openshift-gitops") == (
            "p02/team-alpha/payments"
        )
        assert build_service_key("p02", "prod-ns", "api-gateway") == "p02/prod-ns/api-gateway"

        with pytest.raises(ValueError):
            build_app_key("p02", "a" * 100, "b" * 160, "controller-ns")
        with pytest.raises(ValueError):
            build_service_key("p02", "a" * 100, "b" * 160)


# =============================================================================
# T-2: MemoryArgoCDInstanceStore CRUD, caps, and one-shot idempotent seeding
# =============================================================================


class TestT2MemoryArgoCDInstanceStoreAndSeeding:
    """Layer 1: T-2 — MemoryArgoCDInstanceStore CRUD, conflict/cap/404, and no-resurrection seed."""

    @pytest.mark.asyncio
    async def test_t2_memory_store_full_crud_conflict_not_found_and_cap(self):
        from src.iam.models import IAMDatabaseUnavailableError, IAMError, IAMNotFoundError
        from src.observers.argocd_models import MAX_ARGOCD_INSTANCES
        from src.observers.argocd_store import MemoryArgoCDInstanceStore

        store = MemoryArgoCDInstanceStore()
        dsl = _ArgoCDStoreDSL(store)

        assert await dsl.list_instances() == []
        assert await dsl.get_instance("missing") is None

        created = await dsl.register_instance("p02", display_name="P02")
        assert created.slug == "p02" and created.access_mode == "readonly"
        assert (await dsl.get_instance("p02")).slug == "p02"
        assert [i.slug for i in await dsl.list_instances()] == ["p02"]

        with pytest.raises(IAMError) as dup_exc:
            await dsl.register_instance("p02", display_name="Dup")
        assert not isinstance(dup_exc.value, (IAMNotFoundError, IAMDatabaseUnavailableError))

        updated = await dsl.update_instance("p02", display_name="P02 Updated", enabled=False)
        assert updated.display_name == "P02 Updated" and updated.enabled is False

        await dsl.record_test_audit("p02", "admin@example.com", "ok")

        with pytest.raises(IAMNotFoundError):
            await dsl.update_instance("nonexistent", display_name="X")
        with pytest.raises(IAMNotFoundError):
            await dsl.delete_instance("nonexistent")

        await dsl.delete_instance("p02")
        assert await dsl.get_instance("p02") is None

        for idx in range(MAX_ARGOCD_INSTANCES):
            await dsl.register_instance(f"inst-{idx:02d}", display_name=f"Inst {idx}")
        with pytest.raises(IAMError) as cap_exc:
            await dsl.register_instance("inst-overflow", display_name="Overflow")
        assert not isinstance(cap_exc.value, (IAMNotFoundError, IAMDatabaseUnavailableError))

    @pytest.mark.asyncio
    async def test_t2_seed_default_readwrite_and_no_resurrection_after_delete_or_disable(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from src.iam.models import PRIMARY_ARGOCD_SLUG
        from src.observers.argocd_store import MemoryArgoCDInstanceStore

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        monkeypatch.setenv("ARGOCD_SERVER", "")
        monkeypatch.setenv("ARGOCD_INSECURE", "true")

        store = MemoryArgoCDInstanceStore()
        dsl = _ArgoCDStoreDSL(store)

        await dsl.seed_default_instance()
        primary = await dsl.get_instance(PRIMARY_ARGOCD_SLUG)
        assert primary is not None
        assert primary.slug == PRIMARY_ARGOCD_SLUG
        assert primary.secret_name == "darwin-argocd-creds"
        assert primary.server_url == ""
        assert primary.access_mode == "readwrite"
        assert primary.insecure_tls is True
        assert primary.enabled is True

        # Disable then re-seed -> must NOT re-enable
        await dsl.update_instance(PRIMARY_ARGOCD_SLUG, enabled=False)
        await dsl.seed_default_instance()
        assert (await dsl.get_instance(PRIMARY_ARGOCD_SLUG)).enabled is False

        # Delete then re-seed -> must NOT resurrect
        await dsl.delete_instance(PRIMARY_ARGOCD_SLUG)
        await dsl.seed_default_instance()
        assert await dsl.get_instance(PRIMARY_ARGOCD_SLUG) is None

    @pytest.mark.asyncio
    async def test_t2_seed_noop_when_default_secret_name_unset(self, monkeypatch: pytest.MonkeyPatch):
        from src.observers.argocd_store import MemoryArgoCDInstanceStore

        monkeypatch.delenv("ARGOCD_DEFAULT_SECRET_NAME", raising=False)
        store = MemoryArgoCDInstanceStore()
        dsl = _ArgoCDStoreDSL(store)

        await dsl.seed_default_instance()
        assert await dsl.list_instances() == []

    @pytest.mark.asyncio
    async def test_h3_memory_store_read_only_allows_reads_seed_audit_and_blocks_mutations(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from src.iam.models import IAMDatabaseUnavailableError, PRIMARY_ARGOCD_SLUG
        from src.observers.argocd_models import ArgoCDInstanceConfig, ArgoCDInstancePatch
        from src.observers.argocd_store import MemoryArgoCDInstanceStore

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        monkeypatch.setenv("ARGOCD_SERVER", "https://argocd.example.com")

        store = MemoryArgoCDInstanceStore(read_only=True)
        dsl = _ArgoCDStoreDSL(store)

        assert await dsl.seed_default_instance() is True
        items = await dsl.list_instances()
        assert [i.slug for i in items] == [PRIMARY_ARGOCD_SLUG]
        assert (await dsl.get_instance(PRIMARY_ARGOCD_SLUG)) is not None
        await dsl.record_test_audit(PRIMARY_ARGOCD_SLUG, "admin@example.com", "ok")

        with pytest.raises(IAMDatabaseUnavailableError, match="PostgreSQL persistence"):
            await store.create_instance(
                ArgoCDInstanceConfig(slug="new-inst", secret_name="new-sec"),
                actor_email="admin@example.com",
            )
        with pytest.raises(IAMDatabaseUnavailableError, match="PostgreSQL persistence"):
            await store.update_instance(
                PRIMARY_ARGOCD_SLUG,
                ArgoCDInstancePatch(display_name="Edited"),
                actor_email="admin@example.com",
            )
        with pytest.raises(IAMDatabaseUnavailableError, match="PostgreSQL persistence"):
            await store.delete_instance(PRIMARY_ARGOCD_SLUG, actor_email="admin@example.com")


# =============================================================================
# T-2: PostgresArgoCDInstanceStore contract (mocked IAMDatabasePool)
# =============================================================================


class TestT2PostgresArgoCDInstanceStore:
    """Layer 1: T-2 — PostgresArgoCDInstanceStore fast-fail, 0-arg acquire, audit log, sentinel seed, SQLSTATE mapping."""

    @pytest.mark.asyncio
    async def test_t2_pg_store_fast_fails_when_pool_unhealthy_without_calling_acquire(self):
        from src.iam.models import IAMDatabaseUnavailableError
        from src.observers.argocd_store import PostgresArgoCDInstanceStore

        conn = _FakeSchemaConn()
        pool = _FakeAsyncPool(conn, is_healthy=False)
        store = PostgresArgoCDInstanceStore(pool)

        with pytest.raises(IAMDatabaseUnavailableError):
            await store.list_instances()
        assert pool.acquire_calls == []

    @pytest.mark.asyncio
    async def test_t2_pg_store_zero_arg_acquire_and_audit_log_in_transaction(self):
        from src.observers.argocd_store import PostgresArgoCDInstanceStore

        conn = _FakeSchemaConn(
            fetchval_results=[0],  # count check < MAX_ARGOCD_INSTANCES
            fetchrow_results=[_sample_row("p02")],
        )
        pool = _FakeAsyncPool(conn, is_healthy=True)
        store = PostgresArgoCDInstanceStore(pool)
        dsl = _ArgoCDStoreDSL(store)

        with patch("src.iam.repo_admin.append_audit_log", new_callable=AsyncMock) as audit_spy:
            created = await dsl.register_instance("p02", actor_email="")
            assert created.slug == "p02"
            assert pool.acquire_calls == [((), {})]
            assert conn.tx_count == 1
            audit_spy.assert_awaited_once()
            assert audit_spy.await_args.args[0] is conn
            assert audit_spy.await_args.kwargs["actor_email"] == "system"

            await dsl.record_test_audit("p02", "admin@example.com", "ok")
            assert audit_spy.await_count == 2
            assert pool.acquire_calls == [((), {}), ((), {})]
            assert audit_spy.await_args.kwargs["actor_email"] == "admin@example.com"

    @pytest.mark.asyncio
    async def test_t2_pg_store_atomic_seed_sentinel_seeds_once_only(self, monkeypatch: pytest.MonkeyPatch):
        from src.observers.argocd_store import PostgresArgoCDInstanceStore

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        monkeypatch.setenv("ARGOCD_SERVER", "")

        conn_first = _FakeSchemaConn(fetchval_results=[1])
        pool_first = _FakeAsyncPool(conn_first, is_healthy=True)
        await _ArgoCDStoreDSL(PostgresArgoCDInstanceStore(pool_first)).seed_default_instance()

        assert pool_first.acquire_calls == [((), {})]
        assert conn_first.tx_count == 1
        assert any(
            "INSERT INTO argocd_instance_seed_meta (id) VALUES (1)" in sql
            and "ON CONFLICT DO NOTHING RETURNING id" in sql
            for sql, _ in conn_first.fetchvals
        )
        assert any(
            "INSERT INTO argocd_instances" in sql and "readwrite" in (sql + str(args))
            for sql, args, _ in conn_first.executed
        )

        # Second run: sentinel returns None -> MUST NOT insert openshift-gitops again
        conn_second = _FakeSchemaConn(fetchval_results=[None])
        pool_second = _FakeAsyncPool(conn_second, is_healthy=True)
        await _ArgoCDStoreDSL(PostgresArgoCDInstanceStore(pool_second)).seed_default_instance()

        assert pool_second.acquire_calls == [((), {})]
        assert not any("INSERT INTO argocd_instances" in sql for sql, _, _ in conn_second.executed)

    @pytest.mark.parametrize(
        "exc",
        [
            _FakeSqlstateError("conn lost", "08006"),
            _FakeSqlstateError("too many conns", "53300"),
            _FakeSqlstateError("admin shutdown", "57P01"),
            _FakeSqlstateError("system error", "58000"),
            _FakeSqlstateError("internal error", "XX000"),
            asyncpg.UndefinedTableError("42P01"),
        ],
    )
    @pytest.mark.asyncio
    async def test_t2_pg_store_maps_unhealthy_sqlstates_and_marks_pool_unhealthy(self, exc: BaseException):
        from src.iam.models import IAMDatabaseUnavailableError
        from src.observers.argocd_store import PostgresArgoCDInstanceStore

        conn = _FakeSchemaConn(fetch_exc=exc)
        pool = _FakeAsyncPool(conn, is_healthy=True)
        store = PostgresArgoCDInstanceStore(pool)

        with pytest.raises(IAMDatabaseUnavailableError):
            await store.list_instances()
        assert pool.is_healthy is False
        assert pool.unhealthy_reasons == [type(exc).__name__]

    @pytest.mark.asyncio
    async def test_t2_pg_store_maps_unique_violation_and_missing_row(self):
        from src.iam.models import IAMDatabaseUnavailableError, IAMError, IAMNotFoundError
        from src.observers.argocd_store import PostgresArgoCDInstanceStore

        conn_dup = _FakeSchemaConn(
            fetchval_results=[0],
            fetchrow_exc=asyncpg.UniqueViolationError("duplicate key value"),
        )
        pool_dup = _FakeAsyncPool(conn_dup, is_healthy=True)
        with pytest.raises(IAMError) as dup_exc:
            await _ArgoCDStoreDSL(PostgresArgoCDInstanceStore(pool_dup)).register_instance("p02")
        assert not isinstance(dup_exc.value, (IAMNotFoundError, IAMDatabaseUnavailableError))
        assert pool_dup.is_healthy is True

        conn_miss = _FakeSchemaConn(fetchrow_results=[None], execute_results=["OK", "DELETE 0"])
        pool_miss = _FakeAsyncPool(conn_miss, is_healthy=True)
        dsl_miss = _ArgoCDStoreDSL(PostgresArgoCDInstanceStore(pool_miss))
        with pytest.raises(IAMNotFoundError):
            await dsl_miss.update_instance("missing", display_name="Nope")
        with pytest.raises(IAMNotFoundError):
            await dsl_miss.delete_instance("missing")

    @pytest.mark.asyncio
    async def test_c7_3_delete_instance_cascades_bindings_before_instance(self):
        """C7-3: verify PostgresArgoCDInstanceStore.delete_instance executes DELETE FROM team_resource_bindings BEFORE DELETE FROM argocd_instances."""
        from src.observers.argocd_store import PostgresArgoCDInstanceStore
        
        conn = _FakeSchemaConn(execute_results=["DELETE 1", "DELETE 1"])
        pool = _FakeAsyncPool(conn, is_healthy=True)
        store = PostgresArgoCDInstanceStore(pool)
        
        with patch("src.iam.repo_admin.append_audit_log", new_callable=AsyncMock):
            await store.delete_instance("p02", actor_email="admin@example.com")
            
        assert conn.tx_count == 1
        executed_sqls = [sql for sql, _, _ in conn.executed]
        delete_bindings_idx = next((i for i, sql in enumerate(executed_sqls) if "DELETE FROM team_resource_bindings" in sql), -1)
        delete_instance_idx = next((i for i, sql in enumerate(executed_sqls) if "DELETE FROM argocd_instances" in sql), -1)
        assert delete_bindings_idx != -1
        assert delete_instance_idx != -1
        assert delete_bindings_idx < delete_instance_idx
        delete_bindings_sql, delete_bindings_args, _ = conn.executed[delete_bindings_idx]
        assert "resource_key" in delete_bindings_sql
        assert "resource_id" not in delete_bindings_sql
        assert "resource_type = 'argocd_app' AND LOWER(resource_key) LIKE $2" in delete_bindings_sql
        assert "resource_type = 'service' AND LOWER(resource_key) LIKE $3" in delete_bindings_sql
        assert delete_bindings_args == ("p02", "p02/%", "p02/%/%")
