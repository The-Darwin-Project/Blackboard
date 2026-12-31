# BlackBoard/tests/test_argocd_admin_routes.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Step 5 (T-13): /api/admin/argocd-instances CRUD/test routes,
#    lifecycle_observers extraction & boot ordering, on_iam_healthy callback hook, DI getters/setters,
#    and src/main.py line-count/AST fitness gates.
# 2. [Pattern]: Lazy imports inside tests so collection succeeds in RED phase and each scenario
#    reports its specific domain failure.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for multi-instance ArgoCD Admin API, lifespan wiring, and main.py fitness (T-13)."""
from __future__ import annotations

import ast
import asyncio
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount

from src import auth
from src.iam.cache import RedisAuthzCache
from src.iam.memory_repo import InMemoryIAMRepository
from src.iam.models import IAMDatabaseUnavailableError, IAMNotFoundError, PRIMARY_ARGOCD_SLUG
from src.iam.onboarding_models import OnboardingInput
from src.iam.reconciler import JITIdentityReconciler
from src.iam.runtime import reset_iam_runtime, set_iam_runtime
from src.observers.argocd_models import (
    MAX_ARGOCD_INSTANCES,
    ArgoCDInstanceConfig,
    ArgoCDInstanceRuntimeStatus,
)
from src.observers.argocd_store import MemoryArgoCDInstanceStore

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "/api/admin/argocd-instances"
EXPECTED_ROUTES = frozenset({
    ("GET", BASE_URL),
    ("POST", BASE_URL),
    ("PATCH", f"{BASE_URL}/{{slug}}"),
    ("DELETE", f"{BASE_URL}/{{slug}}"),
    ("POST", f"{BASE_URL}/{{slug}}/test"),
})
REQUIRED_RUNTIME_KEYS = frozenset({"status", "last_sync_ts", "app_count", "service_count", "last_error"})


def _jwt_auth(monkeypatch, email: str, *, roles: list[str] | None = None, name: str = "User") -> dict[str, str]:
    claims = {
        "sub": email,
        "email": email,
        "name": name,
        "preferred_username": name.lower(),
        "groups": roles or [],
        "exp": time.time() + 3600,
    }
    reg = getattr(monkeypatch, "_argocd_jwt_reg", None)
    if reg is None:
        reg = {}
        setattr(monkeypatch, "_argocd_jwt_reg", reg)
    tok = f"argocd-jwt-{len(reg)}"
    reg[tok] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(reg[t]))
    return {"Authorization": f"Bearer {tok}"}


async def _setup_iam_env(monkeypatch, *, healthy: bool = True):
    repo = InMemoryIAMRepository()
    await repo.upsert_jit_user(
        email="admin@example.com",
        display_name="Admin",
        full_name="Admin",
        is_platform_admin=True,
        is_platform_admin_source="bootstrap",
    )
    await repo.complete_onboarding(
        email="admin@example.com",
        data=OnboardingInput(display_name="Admin", ai_governance_ack=True),
    )
    await repo.upsert_jit_user(
        email="member@example.com",
        display_name="Member",
        full_name="Member",
        is_platform_admin=False,
    )
    await repo.complete_onboarding(
        email="member@example.com",
        data=OnboardingInput(display_name="Member", ai_governance_ack=True),
    )
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    pool = SimpleNamespace(is_healthy=healthy, health_snapshot=lambda: {"healthy": healthy})
    set_iam_runtime(
        pool=pool,
        repo=repo,
        cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0),
    )
    monkeypatch.setenv("IAM_ENABLED", "true")
    monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
    monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
    return repo, pool, redis


def _collect_http_routes(target) -> set[tuple[str, str]]:
    """Walk FastAPI _IncludedRouter wrappers via effective_route_contexts() with .routes fallback."""
    discovered: set[tuple[str, str]] = set()
    for r in getattr(target, "routes", target):
        if isinstance(r, Mount):
            continue
        if hasattr(r, "effective_route_contexts"):
            for ctx in r.effective_route_contexts():
                ms = getattr(ctx, "methods", None) or ()
                for m in ms:
                    if not (m == "HEAD" and "GET" in ms):
                        discovered.add((m, ctx.path))
        elif hasattr(r, "routes"):
            discovered |= _collect_http_routes(r.routes)
        else:
            ms = getattr(r, "methods", None) or ()
            for m in ms:
                if not (m == "HEAD" and "GET" in ms):
                    discovered.add((m, r.path))
    return discovered


def _make_mock_manager(statuses: dict[str, ArgoCDInstanceRuntimeStatus] | None = None) -> MagicMock:
    mgr = MagicMock()
    mgr.reload = AsyncMock(return_value=None)
    mgr.test_instance = AsyncMock(return_value={
        "ok": True,
        "latency_ms": 12.5,
        "server_version": "v2.13.0",
        "app_count": 7,
        "auth_mode": "bearer",
        "error": None,
    })
    mgr.get_runtime_statuses = MagicMock(return_value=statuses or {})
    return mgr


# ---------------------------------------------------------------------------
# Layer 1: Route Mounting, Exports, and Authz
# ---------------------------------------------------------------------------

class TestArgocdAdminRouteMountingAndAuthz:
    """T-13: Router exports, app mount, and platform-admin authz enforcement."""

    def test_routes_exported_and_mounted_on_main_app(self):
        from src.main import app
        from src.routes import argocd_instances_router

        assert argocd_instances_router is not None
        exported = _collect_http_routes(argocd_instances_router)
        assert EXPECTED_ROUTES <= exported, f"Missing router routes: {sorted(EXPECTED_ROUTES - exported)}"

        mounted = _collect_http_routes(app)
        assert EXPECTED_ROUTES <= mounted, f"Missing mounted routes: {sorted(EXPECTED_ROUTES - mounted)}"

    @pytest.mark.asyncio
    async def test_non_admin_rejected_admin_allowed_and_auth_off_allowed(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app

        _, _, redis = await _setup_iam_env(monkeypatch)
        store = MemoryArgoCDInstanceStore()
        mgr = _make_mock_manager()
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: mgr
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                monkeypatch.setattr(auth, "DEX_ENABLED", True)
                monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
                assert (await client.get(BASE_URL)).status_code == 401

                hdr_member = _jwt_auth(monkeypatch, "member@example.com", name="Member")
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", name="Admin")

                payload = {
                    "slug": "team-a",
                    "display_name": "Team A",
                    "server_url": "https://argocd-a.example.com",
                    "secret_name": "argocd-team-a",
                }
                for method, path, kwargs in (
                    ("GET", BASE_URL, {}),
                    ("POST", BASE_URL, {"json": payload}),
                    ("PATCH", f"{BASE_URL}/team-a", {"json": {"display_name": "X"}}),
                    ("DELETE", f"{BASE_URL}/team-a", {}),
                    ("POST", f"{BASE_URL}/team-a/test", {}),
                ):
                    r = await client.request(method, path, headers=hdr_member, **kwargs)
                    assert r.status_code == 403, f"Expected 403 for non-admin on {method} {path}, got {r.status_code}"

                assert (await client.get(BASE_URL, headers=hdr_admin)).status_code == 200

                monkeypatch.setattr(auth, "DEX_ENABLED", False)
                monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
                assert (await client.get(BASE_URL)).status_code == 200
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_break_glass_allowed_when_iam_degraded_but_store_outage_returns_503(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app

        _, _, redis = await _setup_iam_env(monkeypatch, healthy=False)
        outage_store = AsyncMock()
        for m in ("list_instances", "get_instance", "create_instance", "update_instance", "delete_instance", "record_test_audit"):
            setattr(outage_store, m, AsyncMock(side_effect=IAMDatabaseUnavailableError("pg down")))
        mgr = _make_mock_manager()
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: outage_store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: mgr
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                hdr_bg = _jwt_auth(monkeypatch, "ops@example.com", roles=["obs-admins"], name="Ops")
                calls = (
                    ("GET", BASE_URL, {}),
                    ("POST", BASE_URL, {"json": {"slug": "bg-1", "secret_name": "bg-secret"}}),
                    ("PATCH", f"{BASE_URL}/bg-1", {"json": {"display_name": "Updated"}}),
                    ("DELETE", f"{BASE_URL}/bg-1", {}),
                    ("POST", f"{BASE_URL}/bg-1/test", {}),
                )
                for method, path, kwargs in calls:
                    r = await client.request(method, path, headers=hdr_bg, **kwargs)
                    assert r.status_code == 503, f"Expected 503 on {method} {path} during PG outage, got {r.status_code}: {r.text}"
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()


# ---------------------------------------------------------------------------
# Layer 1: CRUD, SafeBaseModel Validation, Response Shape & G2 Reload Semantics
# ---------------------------------------------------------------------------

class TestArgocdAdminCrudAndValidation:
    """T-13: SafeBaseModel extra=forbid, status codes, JSON shapes, audit, and G2 disable/delete."""

    @pytest.mark.asyncio
    async def test_crud_lifecycle_shapes_audit_and_validation(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app

        _, _, redis = await _setup_iam_env(monkeypatch)
        store = MemoryArgoCDInstanceStore()
        store.record_test_audit = AsyncMock(return_value=None)
        mgr = _make_mock_manager({
            "alpha": ArgoCDInstanceRuntimeStatus(
                status="degraded",
                last_sync_ts=1700000000.0,
                app_count=3,
                service_count=5,
                last_error="network_error",
            )
        })
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: mgr
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", name="Admin")

                # SafeBaseModel rejects plaintext token / auth_token / unknown extra fields
                for bad_extra in ({"token": "raw-secret"}, {"auth_token": "raw-secret"}, {"unexpected": 1}):
                    r_bad = await client.post(
                        BASE_URL,
                        headers=hdr_admin,
                        json={"slug": "alpha", "secret_name": "alpha-secret", **bad_extra},
                    )
                    assert r_bad.status_code == 422, f"Expected 422 for extra field {bad_extra}, got {r_bad.status_code}"

                # SSRF, slug, and trailing-newline validation rejected
                for bad_payload in (
                    {"slug": "bad-ssrf", "server_url": "http://169.254.169.254", "secret_name": "s-1"},
                    {"slug": "BAD_SLUG", "secret_name": "s-1"},
                    {"slug": "valid-slug\n", "secret_name": "s-1"},
                    {"slug": "valid-slug", "secret_name": "valid-secret\n"},
                ):
                    r_invalid = await client.post(BASE_URL, headers=hdr_admin, json=bad_payload)
                    assert r_invalid.status_code in (400, 422), f"Expected 400/422 for {bad_payload}, got {r_invalid.status_code}"

                # Create with omitted server_url defaults server_url="" and returns 201
                r_create = await client.post(
                    BASE_URL,
                    headers=hdr_admin,
                    json={"slug": "alpha", "display_name": "Alpha", "secret_name": "alpha-secret"},
                )
                assert r_create.status_code == 201, r_create.text
                created = r_create.json()
                assert created["slug"] == "alpha"
                assert created["server_url"] == ""
                assert created["access_mode"] == "readonly"
                assert created["insecure_tls"] is False
                assert mgr.reload.await_count == 1

                # Duplicate slug -> 409
                r_dup = await client.post(
                    BASE_URL,
                    headers=hdr_admin,
                    json={"slug": "alpha", "secret_name": "alpha-secret"},
                )
                assert r_dup.status_code == 409

                # GET list returns flat config fields + exact nested runtime shape
                r_list = await client.get(BASE_URL, headers=hdr_admin)
                assert r_list.status_code == 200
                items = r_list.json()
                assert len(items) == 1
                item = items[0]
                assert item["slug"] == "alpha"
                assert item["secret_name"] == "alpha-secret"
                assert set(item["runtime"].keys()) == REQUIRED_RUNTIME_KEYS
                assert item["runtime"] == {
                    "status": "degraded",
                    "last_sync_ts": 1700000000.0,
                    "app_count": 3,
                    "service_count": 5,
                    "last_error": "network_error",
                }

                # PATCH rejects extra fields and trailing newline secret_name with 422; unknown slug -> 404
                r_patch_extra = await client.patch(
                    f"{BASE_URL}/alpha",
                    headers=hdr_admin,
                    json={"auth_token": "secret-leak"},
                )
                assert r_patch_extra.status_code == 422
                r_patch_nl = await client.patch(
                    f"{BASE_URL}/alpha",
                    headers=hdr_admin,
                    json={"secret_name": "valid-secret\n"},
                )
                assert r_patch_nl.status_code == 422
                r_patch_404 = await client.patch(
                    f"{BASE_URL}/missing",
                    headers=hdr_admin,
                    json={"display_name": "Nope"},
                )
                assert r_patch_404.status_code == 404

                # PATCH disable -> 200 and calls manager.reload()
                r_patch = await client.patch(
                    f"{BASE_URL}/alpha",
                    headers=hdr_admin,
                    json={"enabled": False},
                )
                assert r_patch.status_code == 200
                assert r_patch.json()["enabled"] is False
                assert mgr.reload.await_count == 2

                # POST /test -> 200, calls record_test_audit, zero secret leakage
                secret_marker = "super-secret-password-999"
                mgr.test_instance = AsyncMock(return_value={
                    "ok": False,
                    "latency_ms": 4.2,
                    "server_version": None,
                    "app_count": 0,
                    "auth_mode": "password",
                    "error": "auth_failed",
                })
                r_test = await client.post(f"{BASE_URL}/alpha/test", headers=hdr_admin)
                assert r_test.status_code == 200
                assert secret_marker not in r_test.text
                assert r_test.json()["ok"] is False
                assert r_test.json()["error"] == "auth_failed"
                store.record_test_audit.assert_awaited_once_with("alpha", "admin@example.com", "auth_failed")

                # DELETE unknown -> 404; DELETE existing -> 200 JSON (never 204) + global cache invalidation
                from src.iam.runtime import get_iam_cache
                cache = get_iam_cache()
                assert cache is not None
                inv_spy = AsyncMock(wraps=cache.invalidate_global)
                monkeypatch.setattr(cache, "invalidate_global", inv_spy)
                assert (await client.delete(f"{BASE_URL}/missing", headers=hdr_admin)).status_code == 404
                inv_spy.assert_not_awaited()
                r_del = await client.delete(f"{BASE_URL}/alpha", headers=hdr_admin)
                assert r_del.status_code == 200
                assert isinstance(r_del.json(), dict)
                inv_spy.assert_awaited_once()
                assert mgr.reload.await_count == 3
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_max_50_instance_cap_returns_409(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app

        _, _, redis = await _setup_iam_env(monkeypatch)
        store = MemoryArgoCDInstanceStore()
        for i in range(MAX_ARGOCD_INSTANCES):
            await store.create_instance(
                ArgoCDInstanceConfig(slug=f"inst-{i}", secret_name=f"sec-{i}")
            )
        mgr = _make_mock_manager()
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: mgr
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", name="Admin")
                r = await client.post(
                    BASE_URL,
                    headers=hdr_admin,
                    json={"slug": "inst-overflow", "secret_name": "sec-overflow"},
                )
                assert r.status_code == 409, f"Expected 409 on max-{MAX_ARGOCD_INSTANCES} cap, got {r.status_code}"
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_patch_disable_preserves_suppressions_and_delete_clears_them_via_manager(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app
        from src.observers.argocd_manager import ArgoCDObserverManager
        from src.observers.argocd_secrets import ArgoCDSecretError, ArgoCDSecretErrorReason

        _, _, redis = await _setup_iam_env(monkeypatch)
        store = MemoryArgoCDInstanceStore()
        await store.create_instance(
            ArgoCDInstanceConfig(slug="beta", secret_name="beta-sec", server_url="https://beta.example.com")
        )
        bb = AsyncMock()
        bb.purge_argocd_instance_state = AsyncMock(return_value={})
        bb.cleanup_stale_services = AsyncMock(return_value=0)
        stub_resolver = AsyncMock()
        stub_resolver.resolve = AsyncMock(
            side_effect=ArgoCDSecretError(ArgoCDSecretErrorReason.SECRET_UNAVAILABLE)
        )
        mgr = ArgoCDObserverManager(blackboard=bb, store=store, secret_resolver=stub_resolver)
        await mgr.start()
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: mgr
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", name="Admin")
                r_dis = await client.patch(f"{BASE_URL}/beta", headers=hdr_admin, json={"enabled": False})
                assert r_dis.status_code == 200
                bb.purge_argocd_instance_state.assert_awaited_with("beta", clear_suppressions=False)

                r_del = await client.delete(f"{BASE_URL}/beta", headers=hdr_admin)
                assert r_del.status_code == 200
                bb.purge_argocd_instance_state.assert_awaited_with("beta", clear_suppressions=True)
        finally:
            await mgr.stop()
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_observer_disabled_returns_stopped_runtime_and_ephemeral_test_closes_client(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app
        from src.observers import argocd_client as client_mod
        from src.observers import argocd_secrets as secrets_mod

        _, _, redis = await _setup_iam_env(monkeypatch)
        store = MemoryArgoCDInstanceStore()
        store.record_test_audit = AsyncMock(return_value=None)
        await store.create_instance(
            ArgoCDInstanceConfig(slug="ephem", secret_name="ephem-sec", server_url="https://ephem.example.com")
        )

        fake_client = AsyncMock()
        fake_client.test_connection = AsyncMock(return_value={
            "ok": True,
            "latency_ms": 9.1,
            "server_version": "v2.12.0",
            "app_count": 2,
            "auth_mode": "bearer",
            "error": None,
        })
        fake_client.aclose = AsyncMock(return_value=None)

        resolver_calls: list[str] = []
        client_constructed: list[tuple] = []

        class _FakeResolver:
            def __init__(self, *a, **kw):
                resolver_calls.append("init")

            async def resolve(self, secret_name: str, slug: str = ""):
                resolver_calls.append(f"resolve:{slug}:{secret_name}")
                return SimpleNamespace(server_url="https://ephem.example.com", auth_token="tok")

        def _fake_client_ctor(cfg, creds_provider):
            client_constructed.append((cfg, creds_provider))
            return fake_client

        monkeypatch.setattr(secrets_mod, "K8sArgoCDSecretResolver", _FakeResolver)
        monkeypatch.setattr(client_mod, "ArgoCDRestClient", _fake_client_ctor)
        try:
            import src.routes.argocd_instances as route_mod
            if hasattr(route_mod, "K8sArgoCDSecretResolver"):
                monkeypatch.setattr(route_mod, "K8sArgoCDSecretResolver", _FakeResolver)
            if hasattr(route_mod, "ArgoCDRestClient"):
                monkeypatch.setattr(route_mod, "ArgoCDRestClient", _fake_client_ctor)
        except ImportError:
            pass

        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: None
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", name="Admin")

                r_list = await client.get(BASE_URL, headers=hdr_admin)
                assert r_list.status_code == 200
                rt = r_list.json()[0]["runtime"]
                assert rt["status"] == "stopped"
                assert set(rt.keys()) == REQUIRED_RUNTIME_KEYS

                r_test = await client.post(f"{BASE_URL}/ephem/test", headers=hdr_admin)
                assert r_test.status_code == 200
                assert r_test.json()["ok"] is True
                assert "init" in resolver_calls
                assert len(client_constructed) == 1
                fake_client.test_connection.assert_awaited_once()
                fake_client.aclose.assert_awaited_once()
                store.record_test_audit.assert_awaited_once_with("ephem", "admin@example.com", "ok")

                # Verify aclose() runs in finally even when test_connection raises
                fake_client.aclose.reset_mock()
                fake_client.test_connection = AsyncMock(side_effect=RuntimeError("boom"))
                with pytest.raises(RuntimeError, match="boom"):
                    await client.post(f"{BASE_URL}/ephem/test", headers=hdr_admin)
                fake_client.aclose.assert_awaited_once()
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_unknown_slug_test_returns_404(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app

        _, _, redis = await _setup_iam_env(monkeypatch)
        store = MemoryArgoCDInstanceStore()
        mgr = _make_mock_manager()
        mgr.test_instance = AsyncMock(side_effect=IAMNotFoundError("not found"))
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_argocd_store] = lambda: store
        app.dependency_overrides[deps.get_argocd_manager] = lambda: mgr
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", name="Admin")
                assert (await client.post(f"{BASE_URL}/no-such/test", headers=hdr_admin)).status_code == 404
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(orig_overrides)
            await redis.aclose()
            reset_iam_runtime()


# ---------------------------------------------------------------------------
# Layer 1: Lifecycle Extraction, Boot Order, on_iam_healthy Hook & DI
# ---------------------------------------------------------------------------

class TestLifecycleObserversAndIamHook:
    """T-13 / D-4: lifecycle_observers.py, register_on_iam_healthy_callback, and DI setters."""

    def test_dependencies_expose_argocd_manager_and_store_preserving_observer(self):
        from src import dependencies as deps

        for name in (
            "set_argocd_manager",
            "get_argocd_manager",
            "set_argocd_store",
            "get_argocd_store",
            "set_argocd_observer",
            "get_argocd_observer",
        ):
            assert hasattr(deps, name), f"src.dependencies missing {name}"

    @pytest.mark.asyncio
    async def test_lifecycle_seeds_store_even_when_argocd_disabled_and_on_recovery(self, monkeypatch):
        from src import dependencies as deps
        from src import lifecycle_observers as lo
        from src.iam import lifespan as iam_lifespan

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        monkeypatch.setenv("ARGOCD_SERVER", "argocd-server.openshift-gitops.svc:443")
        monkeypatch.setenv("IAM_ENABLED", "false")
        reset_iam_runtime()

        callbacks: list = []
        monkeypatch.setattr(iam_lifespan, "register_on_iam_healthy_callback", lambda cb: callbacks.append(cb))

        blackboard = AsyncMock()
        aligner = AsyncMock()
        brain = MagicMock()
        brain.agents = {}
        brain.broadcast = AsyncMock()
        dashboard_adapter = MagicMock()

        try:
            mgr = await lo.start_argocd_manager(
                blackboard=blackboard,
                aligner=aligner,
                brain=brain,
                dashboard_adapter=dashboard_adapter,
                argocd_enabled=False,
            )
            assert mgr is None
            store = await deps.get_argocd_store()
            assert store is not None
            seeded = await store.get_instance(PRIMARY_ARGOCD_SLUG)
            assert seeded is not None and seeded.access_mode == "readwrite"
            assert await deps.get_argocd_manager() is None
            assert await deps.get_argocd_observer() is None
            assert len(callbacks) == 1, "on_iam_healthy callback must be registered even when argocd_enabled=False"
            # Verify registered recovery callback also seeds the store idempotently
            store._seeded = False
            store._instances.clear()
            await callbacks[0]()
            recovered = await store.get_instance(PRIMARY_ARGOCD_SLUG)
            assert recovered is not None and recovered.access_mode == "readwrite"
        finally:
            await lo.stop_argocd_manager(None)
            assert await deps.get_argocd_store() is None
            assert await deps.get_argocd_manager() is None
            assert await deps.get_argocd_observer() is None

    @pytest.mark.asyncio
    async def test_h3_pool_none_starts_read_only_store_allowing_get_test_and_503_on_mutations(self, monkeypatch):
        from src import dependencies as deps
        from src import lifecycle_observers as lo
        from src.iam import lifespan as iam_lifespan
        from src.main import app

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        monkeypatch.setenv("ARGOCD_SERVER", "https://argocd.example.com")
        monkeypatch.setenv("IAM_ENABLED", "false")
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        reset_iam_runtime()
        monkeypatch.setattr(iam_lifespan, "register_on_iam_healthy_callback", lambda _cb: None)

        fake_client = AsyncMock()
        fake_client.test_connection = AsyncMock(return_value={
            "ok": True,
            "latency_ms": 5.0,
            "server_version": "v2.13.0",
            "app_count": 4,
            "auth_mode": "bearer",
            "error": None,
        })
        fake_client.aclose = AsyncMock(return_value=None)
        import src.routes.argocd_instances as route_mod
        monkeypatch.setattr(route_mod, "K8sArgoCDSecretResolver", lambda *a, **kw: AsyncMock())
        monkeypatch.setattr(route_mod, "ArgoCDRestClient", lambda *a, **kw: fake_client)

        try:
            mgr = await lo.start_argocd_manager(
                blackboard=AsyncMock(),
                aligner=AsyncMock(),
                brain=MagicMock(agents={}, broadcast=AsyncMock()),
                dashboard_adapter=MagicMock(),
                argocd_enabled=False,
            )
            assert mgr is None
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_get = await client.get(BASE_URL)
                assert r_get.status_code == 200
                assert [item["slug"] for item in r_get.json()] == [PRIMARY_ARGOCD_SLUG]

                r_test = await client.post(f"{BASE_URL}/{PRIMARY_ARGOCD_SLUG}/test")
                assert r_test.status_code == 200
                assert r_test.json()["ok"] is True

                r_post = await client.post(BASE_URL, json={"slug": "new-inst", "secret_name": "new-sec"})
                assert r_post.status_code == 503
                r_patch = await client.patch(f"{BASE_URL}/{PRIMARY_ARGOCD_SLUG}", json={"display_name": "X"})
                assert r_patch.status_code == 503
                r_del = await client.delete(f"{BASE_URL}/{PRIMARY_ARGOCD_SLUG}")
                assert r_del.status_code == 503
        finally:
            await lo.stop_argocd_manager(None)
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_lifecycle_invalid_argocd_server_warns_without_crashing(self, monkeypatch, caplog):
        """Invalid ARGOCD_SERVER logs a warning and skips seeding at startup and on IAM recovery."""
        import logging
        from src import lifecycle_observers as lo
        from src.iam import lifespan as iam_lifespan

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        monkeypatch.setenv("ARGOCD_SERVER", "http://169.254.169.254/latest/meta-data")
        monkeypatch.setenv("IAM_ENABLED", "false")
        reset_iam_runtime()

        callbacks: list = []
        monkeypatch.setattr(iam_lifespan, "register_on_iam_healthy_callback", lambda cb: callbacks.append(cb))

        blackboard = AsyncMock()
        aligner = AsyncMock()
        brain = MagicMock()
        brain.agents = {}
        brain.broadcast = AsyncMock()
        dashboard_adapter = MagicMock()

        try:
            with caplog.at_level(logging.WARNING, logger="src.lifecycle_observers"):
                mgr = await lo.start_argocd_manager(
                    blackboard=blackboard,
                    aligner=aligner,
                    brain=brain,
                    dashboard_adapter=dashboard_adapter,
                    argocd_enabled=False,
                )
            assert mgr is None
            assert len(callbacks) == 1
            assert any("invalid" in r.getMessage().lower() for r in caplog.records if r.levelno >= logging.WARNING)

            caplog.clear()
            with caplog.at_level(logging.WARNING, logger="src.lifecycle_observers"):
                await callbacks[0]()
            assert any("invalid" in r.getMessage().lower() for r in caplog.records if r.levelno >= logging.WARNING)
        finally:
            await lo.stop_argocd_manager(None)

    @pytest.mark.asyncio
    async def test_lifecycle_locked_boot_order_eliminates_cold_boot_recovery_race(self, monkeypatch):
        from src import dependencies as deps
        from src import lifecycle_observers as lo
        from src.iam import lifespan as iam_lifespan

        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        pool = SimpleNamespace(is_healthy=False)
        set_iam_runtime(pool=pool, repo=InMemoryIAMRepository(), cache=MagicMock())
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)

        events: list[str] = []

        def _fake_register(cb):
            events.append("register_cb")

        class _FakeManager:
            def __init__(self, *a, **kw):
                self.is_fallback_mode = True

            async def start(self):
                events.append("manager_start")
                # Simulate PG flipping healthy right during start()
                pool.is_healthy = True

            async def on_db_ready(self):
                events.append("on_db_ready")
                self.is_fallback_mode = False

            async def stop(self):
                events.append("manager_stop")

        monkeypatch.setattr(iam_lifespan, "register_on_iam_healthy_callback", _fake_register)
        monkeypatch.setattr(lo, "ArgoCDObserverManager", _FakeManager)

        blackboard = AsyncMock()
        aligner = AsyncMock()
        aligner.start = AsyncMock(side_effect=lambda: events.append("aligner_start"))
        brain = MagicMock()
        brain.agents = {}
        brain.broadcast = AsyncMock()
        dashboard_adapter = MagicMock()

        try:
            mgr = await lo.start_argocd_manager(
                blackboard=blackboard,
                aligner=aligner,
                brain=brain,
                dashboard_adapter=dashboard_adapter,
                argocd_enabled=True,
            )
            assert mgr is not None
            assert events[:3] == ["register_cb", "manager_start", "on_db_ready"], f"Wrong boot order: {events}"
            assert "aligner_start" in events
            assert brain.agents["_argocd_observer"] is mgr
            dashboard_adapter.set_argocd_observer.assert_called_once_with(mgr)
            assert await deps.get_argocd_manager() is mgr
            assert await deps.get_argocd_observer() is mgr
        finally:
            await lo.stop_argocd_manager(mgr)
            assert await deps.get_argocd_manager() is None
            assert await deps.get_argocd_store() is None
            assert await deps.get_argocd_observer() is None
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_iam_lifespan_registers_calls_isolates_and_clears_healthy_callbacks(self, monkeypatch):
        from src.iam import lifespan as iam_lifespan

        assert hasattr(iam_lifespan, "register_on_iam_healthy_callback")
        line_count = len((REPO_ROOT / "src" / "iam" / "lifespan.py").read_text(encoding="utf-8").splitlines())
        assert line_count <= 100, f"src/iam/lifespan.py exceeded 100 lines ({line_count})"

        order: list[str] = []

        async def _fake_on_iam_healthy(*a, **kw):
            order.append("on_iam_healthy")

        async def _failing_cb():
            order.append("failing_cb")
            raise RuntimeError("observer reload error")

        async def _ok_cb():
            order.append("ok_cb")

        monkeypatch.setattr(iam_lifespan, "on_iam_healthy", _fake_on_iam_healthy)
        monkeypatch.setattr(iam_lifespan, "invalidate_binding_cache", lambda: order.append("invalidate_cache"))

        iam_lifespan.register_on_iam_healthy_callback(_failing_cb)
        iam_lifespan.register_on_iam_healthy_callback(_ok_cb)

        unhealthy = asyncio.Event()
        unhealthy.set()
        ping_calls = 0

        async def _ping():
            nonlocal ping_calls
            ping_calls += 1
            unhealthy.clear()
            return True

        pool = SimpleNamespace(unhealthy_event=unhealthy, ping=_ping)
        orig_sleep = asyncio.sleep
        monkeypatch.setattr(asyncio, "sleep", lambda _s: orig_sleep(0))

        task = asyncio.create_task(iam_lifespan._health_supervisor_loop(pool, None, None, None))
        for _ in range(50):
            if "ok_cb" in order and "invalidate_cache" in order:
                break
            await orig_sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

        assert order[0] == "on_iam_healthy"
        assert "failing_cb" in order and "ok_cb" in order and "invalidate_cache" in order

        # Shutdown clears callbacks so subsequent recovery won't call stale closures
        order.clear()
        await iam_lifespan.shutdown_iam_lifespan()
        unhealthy.set()
        task2 = asyncio.create_task(iam_lifespan._health_supervisor_loop(pool, None, None, None))
        for _ in range(50):
            if "invalidate_cache" in order:
                break
            await orig_sleep(0.01)
        task2.cancel()
        await asyncio.gather(task2, return_exceptions=True)
        assert "ok_cb" not in order and "failing_cb" not in order


# ---------------------------------------------------------------------------
# Layer 1: src/main.py Fitness Gate
# ---------------------------------------------------------------------------

class TestMainPyFitness:
    """T-13: src/main.py extracted < 910L while preserving monkeypatch & AST invariants."""

    def test_main_py_under_910_lines_and_preserves_invariants(self):
        main_path = REPO_ROOT / "src" / "main.py"
        text = main_path.read_text(encoding="utf-8")
        line_count = len(text.splitlines())
        assert line_count < 910, f"src/main.py must be < 910 lines after extraction (got {line_count})"

        from src import main as main_mod
        assert hasattr(main_mod, "ARGOCD_OBSERVER_ENABLED")
        assert hasattr(main_mod, "KARGO_OBSERVER_ENABLED")

        tree = ast.parse(text)
        lifespan_fn = next(
            (n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "lifespan"),
            None,
        )
        assert lifespan_fn is not None
        has_set_opts = any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "set_incident_options"
            for n in ast.walk(lifespan_fn)
        )
        has_start_loop = any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "start_event_loop"
            for n in ast.walk(lifespan_fn)
        )
        has_incident_assign = any(
            isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Attribute) and t.attr == "_incident_adapter" for t in n.targets)
            for n in ast.walk(lifespan_fn)
        )
        assert has_set_opts and has_start_loop and has_incident_assign
