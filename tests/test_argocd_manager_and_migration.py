# BlackBoard/tests/test_argocd_manager_and_migration.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Step 4 (T-8, T-10, T-11, T-12): multi-instance ArgoCDObserver,
#    G7 empty-relist guard, G8 namespace filter, F-3 identifier validation, two-phase legacy Redis
#    migration (D-2, C-3), ArgoCDObserverManager supervision (G2, G3, D-4), purge_argocd_instance_state,
#    handlers_lookup 2-segment suffix matching, and topology /service/{service_name:path} route (F-7).
# 2. [Pattern]: Layer 3 drivers wrap real fakeredis.aioredis.FakeRedis (bytes & str modes, KEYS banned),
#    scripted REST clients, and ASGI TestClient/httpx transport; zero real K8s/network calls.
# 3. [Constraint]: Lazy imports for Step 4 new symbols (argocd_manager) for clean RED collection.
# 4. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for Step 4: multi-instance ArgoCD observer, manager, migration, purge, lookup & topology."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import httpx
import pytest
from fastapi import FastAPI

from src.agents.handlers_lookup import handle_lookup_service
from src.dependencies import get_blackboard
from src.iam.models import IAMDatabaseUnavailableError, PRIMARY_ARGOCD_SLUG
from src.models import AppNode, EventDocument, EventInput, Service
from src.observers.argocd import ArgoCDObserver
from src.observers.argocd_models import ArgoCDCredentials, ArgoCDInstanceConfig
from src.routes.topology import router as topology_router
from src.state.blackboard import BlackboardState

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


# =========================================================================
# Layer 3: Protocol Drivers / Test Helpers
# =========================================================================


class NoKeysFakeRedisDriver:
    """Real fakeredis driver supporting str/bytes mode and forbidding redis.keys()."""

    def __init__(self, *, decode_responses: bool = True) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=decode_responses)
        self.keys_called = False
        self.scan_iter_called = False

        async def _forbid_keys(*args: Any, **kwargs: Any) -> Any:
            self.keys_called = True
            raise AssertionError("redis.keys() is forbidden -- use scan_iter()")

        orig_scan_iter = self.redis.scan_iter

        async def _tracked_scan_iter(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            self.scan_iter_called = True
            async for item in orig_scan_iter(*args, **kwargs):
                yield item

        self.redis.keys = _forbid_keys  # type: ignore[method-assign]
        self.redis.scan_iter = _tracked_scan_iter  # type: ignore[method-assign]
        self.bb = BlackboardState(self.redis)

    async def close(self) -> None:
        await self.redis.aclose()


def _make_config(
    slug: str = "p02",
    *,
    server_url: str = "https://argocd-p02.example.com",
    secret_name: str = "argocd-p02-creds",
    enabled: bool = True,
    alerting_enabled: bool = True,
    app_namespace_filter: str = "",
    access_mode: str = "readonly",
) -> ArgoCDInstanceConfig:
    return ArgoCDInstanceConfig(
        slug=slug,
        display_name=f"Instance {slug}",
        server_url=server_url,
        secret_name=secret_name,
        enabled=enabled,
        alerting_enabled=alerting_enabled,
        app_namespace_filter=app_namespace_filter,
        access_mode=access_mode,  # type: ignore[arg-type]
    )


def _deployment(
    name: str = "payments",
    namespace: str = "team-a",
    health_status: str = "Healthy",
    sync_status: str = "Synced",
) -> dict[str, Any]:
    return {
        "version": "v1",
        "kind": "Deployment",
        "namespace": namespace,
        "name": name,
        "status": sync_status,
        "health": {"status": health_status},
    }


def _make_app(
    name: str = "payments-app",
    *,
    namespace: str = "openshift-gitops",
    controller_namespace: str = "",
    destination_namespace: str = "",
    app_health: str = "Healthy",
    app_sync: str = "Synced",
    resources: list[dict[str, Any]] | None = None,
    automated: bool = False,
    resource_version: str = "1",
) -> dict[str, Any]:
    spec: dict[str, Any] = {"source": {}}
    if destination_namespace:
        spec["destination"] = {"namespace": destination_namespace}
    if automated:
        spec["syncPolicy"] = {"automated": {}}
    status: dict[str, Any] = {
        "health": {"status": app_health},
        "sync": {"status": app_sync},
        "resources": resources if resources is not None else [_deployment(name=name)],
    }
    if controller_namespace:
        status["controllerNamespace"] = controller_namespace
    return {
        "metadata": {
            "name": name,
            "namespace": namespace,
            "resourceVersion": resource_version,
        },
        "spec": spec,
        "status": status,
    }


class _ScriptedRestClient:
    """In-memory ArgoCDRestClient double for observer/manager supervision tests."""

    def __init__(
        self,
        *,
        list_responses: (
            list[tuple[list[dict[str, Any]], str] | Exception] | None
        ) = None,
        stream_events: list[dict[str, Any] | Exception] | None = None,
        list_delay_s: float = 0.0,
        hold_stream_open: bool = True,
    ) -> None:
        self.list_responses = list(list_responses or [([], "1")])
        self.stream_events = list(stream_events or [])
        self.list_delay_s = list_delay_s
        self.hold_stream_open = hold_stream_open
        self.list_calls = 0
        self.closed = False

    async def list_applications(
        self, *args: Any, **kwargs: Any
    ) -> tuple[list[dict[str, Any]], str]:
        self.list_calls += 1
        if self.list_delay_s > 0:
            await asyncio.sleep(self.list_delay_s)
        item = (
            self.list_responses[0]
            if len(self.list_responses) == 1
            else self.list_responses.pop(0)
        )
        if isinstance(item, Exception):
            raise item
        return item

    async def stream_applications(
        self, resource_version: str
    ) -> AsyncIterator[dict[str, Any]]:
        del resource_version
        for ev in self.stream_events:
            if isinstance(ev, Exception):
                raise ev
            yield ev
        if self.hold_stream_open:
            await asyncio.Event().wait()

    async def test_connection(self) -> dict[str, Any]:
        return {
            "ok": True,
            "latency_ms": 1.0,
            "server_version": "v2.12.0",
            "app_count": 1,
            "auth_mode": "bearer",
            "error": None,
        }

    async def aclose(self) -> None:
        self.closed = True


class _FakeSecretResolver:
    async def resolve(self, secret_name: str, slug: str = "") -> ArgoCDCredentials:
        del secret_name, slug
        return ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token="fake-token-value-123",
            username="admin",
            token_type="bearer",
        )


def _make_lookup_ctx(bb: Any) -> Any:
    ctx = MagicMock()
    ctx.get_blackboard.return_value = bb
    ctx.next_turn_number = AsyncMock(return_value=2)
    ctx.append_and_broadcast = AsyncMock()
    return ctx


def _make_topology_app(bb: BlackboardState) -> FastAPI:
    app = FastAPI()
    app.include_router(topology_router)
    app.dependency_overrides[get_blackboard] = lambda: bb
    return app


def _extract_hset_fields(hset_mock: AsyncMock, target_key: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for call in hset_mock.call_args_list:
        if not call.args or call.args[0] != target_key:
            continue
        if "mapping" in call.kwargs and isinstance(call.kwargs["mapping"], dict):
            fields.update(call.kwargs["mapping"])
        elif len(call.args) >= 3:
            fields[call.args[1]] = call.args[2]
    return fields


# =========================================================================
# T-8: Multi-instance Observer, Models, Graph metadata, G7, G8, F-3, Alerting
# =========================================================================


def test_models_include_optional_argocd_instance():
    """T-8: Service and AppNode expose Optional[str] argocd_instance defaulting to None."""
    svc = Service(name="p02/ns/api")
    assert svc.argocd_instance is None
    svc_with = Service(name="p02/ns/api", argocd_instance="p02")
    assert svc_with.argocd_instance == "p02"

    app = AppNode(
        name="api",
        health="Healthy",
        sync_status="Synced",
        namespace="openshift-gitops",
        argocd_app="p02/api",
    )
    assert app.argocd_instance is None
    app_with = AppNode(
        name="api",
        health="Healthy",
        sync_status="Synced",
        namespace="openshift-gitops",
        argocd_app="p02/api",
        argocd_instance="p02",
    )
    assert app_with.argocd_instance == "p02"


@pytest.mark.asyncio
async def test_blackboard_persists_argocd_instance_in_service_app_and_graph():
    """T-8: Blackboard persists & hydrates argocd_instance across service, config-only app, and graph."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        bb = drv.bb
        await bb.add_service("p02/team-a/api")
        await bb.update_service_argocd_status(
            name="p02/team-a/api",
            health_status="Healthy",
            sync_status="Synced",
            argocd_app="p02/api-app",
            namespace="team-a",
            argocd_instance="p02",
        )
        svc = await bb.get_service("p02/team-a/api")
        assert svc is not None
        assert svc.argocd_instance == "p02"

        await drv.redis.sadd("darwin:argocd_apps", "p02/cfg-app")
        await drv.redis.hset(
            "darwin:argocd_app:p02/cfg-app",
            mapping={
                "name": "cfg-app",
                "health": "Healthy",
                "sync_status": "Synced",
                "namespace": "openshift-gitops",
                "argocd_instance": "p02",
                "last_seen": str(time.time()),
            },
        )
        graph = await bb.get_graph_data()
        svc_node = next(n for n in graph.nodes if n.id == "p02/team-a/api")
        assert svc_node.metadata["argocd_instance"] == "p02"
        app_node = next(a for a in graph.apps if a.argocd_app == "p02/cfg-app")
        assert app_node.argocd_instance == "p02"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_app_in_any_namespace_uses_3_segment_key_and_standard_uses_2_segment():
    """T-8: controllerNamespace != metadata.namespace -> 3-seg {slug}/{app_ns}/{app_name}; else 2-seg."""
    bb = AsyncMock()
    obs = ArgoCDObserver(bb, instance_config=_make_config("p02"))

    standard = _make_app(
        "std-app",
        namespace="openshift-gitops",
        controller_namespace="openshift-gitops",
        resources=[_deployment(name="std-svc", namespace="ns-std")],
    )
    any_ns = _make_app(
        "team-app",
        namespace="team-apps",
        controller_namespace="openshift-gitops",
        resources=[_deployment(name="team-svc", namespace="team-apps")],
    )

    await obs._process_application(standard, suppress_callbacks=True)
    await obs._process_application(any_ns, suppress_callbacks=True)

    assert "p02/std-app" in obs._application_states
    assert "p02/team-apps/team-app" in obs._application_states
    bb.add_service.assert_any_call("p02/ns-std/std-svc")
    bb.add_service.assert_any_call("p02/team-apps/team-svc")

    # _process_deleted handles missing controllerNamespace via 2-seg/3-seg fallback
    any_ns_deleted = {
        "metadata": {"name": "team-app", "namespace": "team-apps"},
        "status": {},
    }
    await obs._process_deleted(any_ns_deleted)
    assert "p02/team-apps/team-app" not in obs._application_states
    bb.remove_service.assert_any_call("p02/team-apps/team-svc")


@pytest.mark.asyncio
async def test_argocd_instance_written_to_both_app_and_sync_hashes_even_when_suppressed():
    """T-8/C-3: Both darwin:argocd_app:{key} and darwin:argocd_app_sync:{key} store argocd_instance."""
    bb = AsyncMock()
    obs = ArgoCDObserver(bb, instance_config=_make_config("p02"))
    cfg_app = _make_app("cfg-only", resources=[], app_sync="OutOfSync")

    await obs._process_application(cfg_app, suppress_callbacks=True)

    app_fields = _extract_hset_fields(bb.redis.hset, "darwin:argocd_app:p02/cfg-only")
    sync_fields = _extract_hset_fields(
        bb.redis.hset, "darwin:argocd_app_sync:p02/cfg-only"
    )
    assert app_fields.get("argocd_instance") == "p02"
    assert sync_fields.get("argocd_instance") == "p02"
    assert sync_fields.get("sync_status") == "OutOfSync"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_app",
    [
        _make_app("bad/name", namespace="openshift-gitops"),
        _make_app("good-app", namespace="ns|inject"),
        _make_app(
            "good-app", namespace="openshift-gitops", controller_namespace="ctrl:bad"
        ),
        _make_app(
            "good-app",
            namespace="openshift-gitops",
            resources=[_deployment(name="svc\nctrl")],
        ),
        _make_app(
            "good-app",
            namespace="openshift-gitops",
            resources=[_deployment(name="svc", namespace="ns/bad")],
        ),
    ],
)
async def test_malformed_remote_identifiers_skipped_safely(bad_app, caplog):
    """T-8/F-3: Delimiter/control-char remote identifiers are skipped with a redacted warning."""
    bb = AsyncMock()
    obs = ArgoCDObserver(bb, instance_config=_make_config("p02"))

    with caplog.at_level(logging.WARNING):
        await obs._process_application(bad_app, suppress_callbacks=True)

    bb.add_service.assert_not_called()
    assert obs._application_states == {}
    assert any(rec.levelno >= logging.WARNING for rec in caplog.records)


@pytest.mark.asyncio
async def test_app_namespace_filter_matches_metadata_or_destination_namespace():
    """T-8/G8: app_namespace_filter matches metadata.namespace OR spec.destination.namespace."""
    bb = AsyncMock()
    obs = ArgoCDObserver(
        bb,
        instance_config=_make_config("p02", app_namespace_filter="ns-meta, ns-dest"),
    )
    match_meta = _make_app(
        "app-meta",
        namespace="ns-meta",
        destination_namespace="other",
        resources=[_deployment(name="svc-meta", namespace="ns-meta")],
    )
    match_dest = _make_app(
        "app-dest",
        namespace="argocd",
        destination_namespace="ns-dest",
        resources=[_deployment(name="svc-dest", namespace="ns-dest")],
    )
    no_match = _make_app(
        "app-skip",
        namespace="argocd",
        destination_namespace="unrelated",
        resources=[_deployment(name="svc-skip", namespace="unrelated")],
    )

    await obs._process_application(match_meta, suppress_callbacks=True)
    await obs._process_application(match_dest, suppress_callbacks=True)
    await obs._process_application(no_match, suppress_callbacks=True)

    assert "p02/app-meta" in obs._application_states
    assert "p02/app-dest" in obs._application_states
    assert "p02/app-skip" not in obs._application_states


@pytest.mark.asyncio
async def test_g7_empty_relist_retains_topology_and_marks_degraded():
    """T-8/G7: When prev_apps > 0 and raw unfiltered API returns items=[], skip orphan wipe & mark degraded."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        app_v1 = _make_app(
            "kept-app",
            namespace="openshift-gitops",
            resources=[_deployment(name="kept-svc", namespace="team-a")],
        )
        client = _ScriptedRestClient(
            list_responses=[
                ([app_v1], "1"),
                ([], "2"),
            ]
        )
        obs = ArgoCDObserver(
            drv.bb,
            instance_config=_make_config("p02"),
            client=client,
        )
        await obs._initial_sync()
        assert "p02/kept-app" in obs._application_states
        assert await drv.redis.sismember("darwin:services", "p02/team-a/kept-svc")

        await obs._initial_sync()

        assert "p02/kept-app" in obs._application_states
        assert await drv.redis.sismember("darwin:services", "p02/team-a/kept-svc")
        status = (
            obs.get_runtime_status()
            if hasattr(obs, "get_runtime_status")
            else obs._runtime_status
        )
        assert status.status == "degraded"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_g7_checks_raw_unfiltered_items_before_namespace_filter():
    """T-8/G7/G8: Non-empty raw API response filtered down to 0 apps is NOT treated as empty-relist outage."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        allowed_app = _make_app(
            "allowed-app",
            namespace="allowed-ns",
            destination_namespace="allowed-ns",
            resources=[_deployment(name="allowed-svc", namespace="allowed-ns")],
        )
        other_ns_app = _make_app(
            "other-app",
            namespace="other-ns",
            destination_namespace="other-ns",
            resources=[_deployment(name="other-svc", namespace="other-ns")],
        )
        client = _ScriptedRestClient(
            list_responses=[
                ([allowed_app], "1"),
                ([other_ns_app], "2"),  # raw non-empty, but 0 match filter
            ]
        )
        obs = ArgoCDObserver(
            drv.bb,
            instance_config=_make_config("p02", app_namespace_filter="allowed-ns"),
            client=client,
        )
        await obs._initial_sync()
        assert "p02/allowed-app" in obs._application_states

        await obs._initial_sync()

        # Raw response was non-empty -> normal reconciliation ran, NOT degraded empty-relist guard
        assert "p02/allowed-app" not in obs._application_states
        assert not await drv.redis.sismember(
            "darwin:services", "p02/allowed-ns/allowed-svc"
        )
        status = (
            obs.get_runtime_status()
            if hasattr(obs, "get_runtime_status")
            else obs._runtime_status
        )
        assert status.status != "degraded"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_alerting_disabled_suppresses_anomalies_but_keeps_topology_and_recoveries():
    """T-8: alerting_enabled=False suppresses anomaly_callback while still clearing health & sync recoveries."""
    anomaly_cb = AsyncMock()
    recovery_cb = AsyncMock()
    bb = AsyncMock()
    bb.get_incident_suppression = AsyncMock(return_value=None)
    bb.get_escalation_flag = AsyncMock(return_value=None)

    obs = ArgoCDObserver(
        bb,
        anomaly_callback=anomaly_cb,
        recovery_callback=recovery_cb,
        instance_config=_make_config("p02", alerting_enabled=False),
    )

    initial_bad = _make_app(
        "svc-app",
        app_health="Degraded",
        app_sync="OutOfSync",
        automated=True,
        resources=[
            _deployment(
                name="api",
                namespace="ns-a",
                health_status="Degraded",
                sync_status="OutOfSync",
            )
        ],
        resource_version="1",
    )
    await obs._process_application(initial_bad, suppress_callbacks=True)
    bb.add_service.assert_any_call("p02/ns-a/api")

    # Degrade again from Healthy -> still no anomaly_callback
    recovered = _make_app(
        "svc-app",
        app_health="Healthy",
        app_sync="Synced",
        automated=True,
        resources=[
            _deployment(
                name="api",
                namespace="ns-a",
                health_status="Healthy",
                sync_status="Synced",
            )
        ],
        resource_version="2",
    )
    await obs._process_application(recovered)

    # Both health AND decoupled sync recovery_callback fired
    calls = {(c.args[0], c.args[2]) for c in recovery_cb.call_args_list}
    assert ("p02/ns-a/api", "health") in calls
    assert ("p02/svc-app", "sync") in calls

    re_degraded = _make_app(
        "svc-app",
        app_health="Degraded",
        app_sync="OutOfSync",
        automated=True,
        resources=[
            _deployment(
                name="api",
                namespace="ns-a",
                health_status="Degraded",
                sync_status="OutOfSync",
            )
        ],
        resource_version="3",
    )
    await obs._process_application(re_degraded)
    anomaly_cb.assert_not_called()


# =========================================================================
# T-10: Two-phase Legacy Redis Migration (D-2, C-3)
# =========================================================================


@pytest.mark.asyncio
async def test_migration_0_app_cold_upgrade_does_not_trigger_migration():
    """T-10/D-2: Primary initial sync with 0 apps must NOT run migrate_legacy_argocd_keys."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        store = AsyncMock()
        primary_cfg = _make_config(PRIMARY_ARGOCD_SLUG)
        store.list_instances.return_value = [primary_cfg]

        client = _ScriptedRestClient(list_responses=[([], "1")])
        spy_migrate = AsyncMock(return_value={})
        drv.bb.migrate_legacy_argocd_keys = spy_migrate  # type: ignore[method-assign]

        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=store,
            secret_resolver=_FakeSecretResolver(),
        )
        with patch(
            "src.observers.argocd_manager.ArgoCDRestClient", return_value=client
        ):
            await mgr.start()
            await asyncio.sleep(0.05)
            await mgr.stop()

        spy_migrate.assert_not_awaited()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_migration_mid_failure_releases_lock_without_setting_sentinel():
    """T-10/D-2: Mid-migration Redis error deletes ephemeral lock and skips permanent sentinel so retry succeeds."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        r = drv.redis
        await r.sadd("darwin:services", "ns-a/degraded-svc")
        await r.hset(
            "darwin:service:ns-a/degraded-svc",
            mapping={"argocd_app": "argocd/degraded-app", "health_status": "Degraded"},
        )
        await r.sadd("darwin:services", "openshift-gitops/ns-a/degraded-svc")
        await r.hset(
            "darwin:service:openshift-gitops/ns-a/degraded-svc",
            mapping={
                "argocd_app": "openshift-gitops/degraded-app",
                "argocd_instance": "openshift-gitops",
                "health_status": "Degraded",
            },
        )

        orig_pipeline = r.pipeline

        def _failing_pipeline(*args: Any, **kwargs: Any) -> Any:
            pipe = orig_pipeline(*args, **kwargs)
            pipe.execute = AsyncMock(side_effect=RuntimeError("simulated redis blip"))
            return pipe

        with patch.object(r, "pipeline", side_effect=_failing_pipeline):
            with pytest.raises(RuntimeError, match="simulated redis blip"):
                await drv.bb.migrate_legacy_argocd_keys(
                    PRIMARY_ARGOCD_SLUG,
                    registered_slugs={PRIMARY_ARGOCD_SLUG},
                )

        assert await r.get("darwin:argocd:legacy_migrated_v1:lock") is None
        assert await r.get("darwin:argocd:legacy_migrated_v1") is None

        # Retry succeeds and commits permanent sentinel
        await drv.bb.migrate_legacy_argocd_keys(
            PRIMARY_ARGOCD_SLUG,
            registered_slugs={PRIMARY_ARGOCD_SLUG},
        )
        assert await r.get("darwin:argocd:legacy_migrated_v1") == "1"
        assert await r.get("darwin:argocd:legacy_migrated_v1:lock") is None
        assert not await r.sismember("darwin:services", "ns-a/degraded-svc")
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_migration_handles_bytes_redis_and_discriminates_solely_by_argocd_instance():
    """T-10/D-2/C-3: Works with raw bytes Redis; migrates legacy 2-seg openshift-gitops/argocd-server,
    preserves post-PR-1 3-seg openshift-gitops/openshift-gitops/argocd-server & sibling p02 keys,
    removes unregistered cnv-eng-gitops/* app entries, and preserves degraded-only suppressions with PTTL.
    """
    drv = NoKeysFakeRedisDriver(decode_responses=False)
    try:
        r = drv.redis
        # Legacy 2-seg service whose K8s namespace EQUALS primary slug (NO argocd_instance)
        await r.sadd("darwin:services", "openshift-gitops/argocd-server")
        await r.hset(
            "darwin:service:openshift-gitops/argocd-server",
            mapping={
                "argocd_app": "openshift-gitops/argocd",
                "health_status": "Degraded",
                "escalation_flag:health": "evt-legacy|degraded",
            },
        )
        await r.set(
            "darwin:escalation:incident:health:openshift-gitops/argocd-server",
            "VMER-1|evt-legacy|bad",
            ex=3600,
        )
        await r.set(
            "darwin:escalation:incident_binding:health:openshift-gitops/argocd-server",
            "VMER-1",
            ex=7200,
        )

        # Post-PR-1 3-seg target (HAS argocd_instance, still Degraded)
        await r.sadd(
            "darwin:services", "openshift-gitops/openshift-gitops/argocd-server"
        )
        await r.hset(
            "darwin:service:openshift-gitops/openshift-gitops/argocd-server",
            mapping={
                "argocd_app": "openshift-gitops/argocd",
                "argocd_instance": "openshift-gitops",
                "health_status": "Degraded",
            },
        )

        # Already-Healthy service during upgrade -> must NOT resurrect stale suppression
        await r.sadd("darwin:services", "ns-b/healthy-svc")
        await r.hset(
            "darwin:service:ns-b/healthy-svc",
            mapping={
                "argocd_app": "argocd/healthy-app",
                "health_status": "Degraded",
                "escalation_flag:health": "evt-old|stale",
            },
        )
        await r.set(
            "darwin:escalation:incident:health:ns-b/healthy-svc",
            "VMER-2|evt-old|stale",
            ex=3600,
        )
        await r.set(
            "darwin:escalation:incident_binding:health:ns-b/healthy-svc",
            "VMER-2",
            ex=7200,
        )
        await r.sadd("darwin:services", "openshift-gitops/ns-b/healthy-svc")
        await r.hset(
            "darwin:service:openshift-gitops/ns-b/healthy-svc",
            mapping={
                "argocd_app": "openshift-gitops/healthy-app",
                "argocd_instance": "openshift-gitops",
                "health_status": "Healthy",
            },
        )

        # Sibling p02 app/sync entries (in registered_slugs) -> MUST remain untouched
        await r.sadd("darwin:argocd_apps", "p02/sib-cfg")
        await r.hset(
            "darwin:argocd_app:p02/sib-cfg",
            mapping={"name": "sib-cfg", "health": "Healthy"},
        )
        await r.hset(
            "darwin:argocd_app_sync:p02/sib-cfg", mapping={"sync_status": "Synced"}
        )

        # Unregistered cnv-eng-gitops/* app/sync entries -> MUST be removed
        await r.sadd("darwin:argocd_apps", "cnv-eng-gitops/stale-app")
        await r.hset(
            "darwin:argocd_app:cnv-eng-gitops/stale-app", mapping={"name": "stale-app"}
        )
        await r.hset(
            "darwin:argocd_app_sync:cnv-eng-gitops/stale-app",
            mapping={"sync_status": "OutOfSync"},
        )

        # Non-ArgoCD service (no argocd_app) -> MUST remain untouched
        await r.sadd("darwin:services", "custom/non-argocd")
        await r.hset("darwin:service:custom/non-argocd", mapping={"version": "1.0"})

        await drv.bb.migrate_legacy_argocd_keys(
            PRIMARY_ARGOCD_SLUG,
            registered_slugs={PRIMARY_ARGOCD_SLUG, "p02"},
        )

        assert not drv.keys_called
        assert await r.get("darwin:argocd:legacy_migrated_v1") == b"1"

        # Legacy 2-seg openshift-gitops/argocd-server removed; post-PR-1 3-seg target kept & migrated
        assert not await r.sismember(
            "darwin:services", "openshift-gitops/argocd-server"
        )
        assert await r.sismember(
            "darwin:services", "openshift-gitops/openshift-gitops/argocd-server"
        )
        target_flag = await r.hget(
            "darwin:service:openshift-gitops/openshift-gitops/argocd-server",
            "escalation_flag:health",
        )
        assert target_flag == b"evt-legacy|degraded"
        target_supp = await r.get(
            "darwin:escalation:incident:health:openshift-gitops/openshift-gitops/argocd-server"
        )
        assert target_supp == b"VMER-1|evt-legacy|bad"
        target_pttl = await r.pttl(
            "darwin:escalation:incident:health:openshift-gitops/openshift-gitops/argocd-server"
        )
        assert 0 < target_pttl <= 3600_000
        target_bind = await r.get(
            "darwin:escalation:incident_binding:health:openshift-gitops/openshift-gitops/argocd-server"
        )
        assert target_bind == b"VMER-1"
        # Old legacy suppression/binding keys deleted
        assert (
            await r.get(
                "darwin:escalation:incident:health:openshift-gitops/argocd-server"
            )
            is None
        )
        assert (
            await r.get(
                "darwin:escalation:incident_binding:health:openshift-gitops/argocd-server"
            )
            is None
        )

        # Healthy target did NOT resurrect stale suppression; old keys deleted
        assert not await r.sismember("darwin:services", "ns-b/healthy-svc")
        assert await r.sismember("darwin:services", "openshift-gitops/ns-b/healthy-svc")
        assert (
            await r.hget(
                "darwin:service:openshift-gitops/ns-b/healthy-svc",
                "escalation_flag:health",
            )
            is None
        )
        assert (
            await r.get(
                "darwin:escalation:incident:health:openshift-gitops/ns-b/healthy-svc"
            )
            is None
        )
        assert await r.get("darwin:escalation:incident:health:ns-b/healthy-svc") is None
        assert (
            await r.get("darwin:escalation:incident_binding:health:ns-b/healthy-svc")
            is None
        )

        # Sibling p02 untouched; unregistered cnv-eng-gitops/* removed; non-ArgoCD untouched
        assert await r.sismember("darwin:argocd_apps", "p02/sib-cfg")
        assert (
            await r.hget("darwin:argocd_app_sync:p02/sib-cfg", "sync_status")
            == b"Synced"
        )
        assert not await r.sismember("darwin:argocd_apps", "cnv-eng-gitops/stale-app")
        assert await r.hgetall("darwin:argocd_app:cnv-eng-gitops/stale-app") == {}
        assert await r.hgetall("darwin:argocd_app_sync:cnv-eng-gitops/stale-app") == {}
        assert await r.sismember("darwin:services", "custom/non-argocd")
    finally:
        await drv.close()


# =========================================================================
# T-11: ArgoCDObserverManager & purge_argocd_instance_state (G2, G3, D-4)
# =========================================================================


def test_manager_exported_from_observers_package():
    """T-11: ArgoCDObserverManager is re-exported from src.observers."""
    from src.observers import ArgoCDObserverManager

    assert ArgoCDObserverManager is not None


@pytest.mark.asyncio
async def test_purge_argocd_instance_state_disable_vs_delete_and_prefix_safety():
    """T-11/G2: scan_iter-based exact '{slug}/' purge; p0 never touches p02/*;
    clear_suppressions=False preserves suppressions; True removes them."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        r = drv.redis
        for slug in ("p0", "p02"):
            await r.sadd("darwin:services", f"{slug}/ns/api")
            await r.hset(
                f"darwin:service:{slug}/ns/api", mapping={"argocd_instance": slug}
            )
            await r.sadd("darwin:argocd_apps", f"{slug}/cfg")
            await r.hset(
                f"darwin:argocd_app:{slug}/cfg", mapping={"argocd_instance": slug}
            )
            await r.hset(
                f"darwin:argocd_app_sync:{slug}/cfg",
                mapping={"argocd_instance": slug, "sync_status": "Synced"},
            )
            await r.zadd(
                "darwin:aligner:pending",
                {f"{slug}/ns/api|health": 1.0, f"{slug}/cfg|sync": 2.0},
            )
            await r.hset(
                "darwin:aligner:pending:meta",
                mapping={f"{slug}/ns/api|health": "m1", f"{slug}/cfg|sync": "m2"},
            )
            await r.set(
                f"darwin:escalation:incident:health:{slug}/ns/api",
                "VMER-10|e1|r1",
                ex=3600,
            )
            await r.set(
                f"darwin:escalation:incident:sync:{slug}/cfg", "VMER-11|e2|r2", ex=3600
            )
            await r.set(
                f"darwin:escalation:incident_binding:health:{slug}/ns/api",
                "VMER-10",
                ex=7200,
            )
            await r.set(
                f"darwin:escalation:incident_binding:sync:{slug}/cfg",
                "VMER-11",
                ex=7200,
            )

        # Disable purge (clear_suppressions=False)
        await drv.bb.purge_argocd_instance_state("p0", clear_suppressions=False)

        assert not drv.keys_called
        assert drv.scan_iter_called
        assert not await r.sismember("darwin:services", "p0/ns/api")
        assert await r.hgetall("darwin:service:p0/ns/api") == {}
        assert not await r.sismember("darwin:argocd_apps", "p0/cfg")
        assert await r.hgetall("darwin:argocd_app:p0/cfg") == {}
        assert await r.hgetall("darwin:argocd_app_sync:p0/cfg") == {}
        assert await r.zscore("darwin:aligner:pending", "p0/ns/api|health") is None
        assert await r.zscore("darwin:aligner:pending", "p0/cfg|sync") is None
        assert await r.hget("darwin:aligner:pending:meta", "p0/ns/api|health") is None
        assert await r.hget("darwin:aligner:pending:meta", "p0/cfg|sync") is None
        # Suppressions preserved on disable
        assert (
            await r.get("darwin:escalation:incident:health:p0/ns/api")
            == "VMER-10|e1|r1"
        )
        assert await r.get("darwin:escalation:incident:sync:p0/cfg") == "VMER-11|e2|r2"
        assert (
            await r.get("darwin:escalation:incident_binding:health:p0/ns/api")
            == "VMER-10"
        )
        assert (
            await r.get("darwin:escalation:incident_binding:sync:p0/cfg") == "VMER-11"
        )
        # p02 completely untouched
        assert await r.sismember("darwin:services", "p02/ns/api")
        assert await r.zscore("darwin:aligner:pending", "p02/ns/api|health") == 1.0
        assert await r.hget("darwin:aligner:pending:meta", "p02/cfg|sync") == "m2"
        assert (
            await r.get("darwin:escalation:incident:health:p02/ns/api")
            == "VMER-10|e1|r1"
        )

        # Delete purge (clear_suppressions=True)
        await drv.bb.purge_argocd_instance_state("p0", clear_suppressions=True)
        assert await r.get("darwin:escalation:incident:health:p0/ns/api") is None
        assert await r.get("darwin:escalation:incident:sync:p0/cfg") is None
        assert (
            await r.get("darwin:escalation:incident_binding:health:p0/ns/api") is None
        )
        assert await r.get("darwin:escalation:incident_binding:sync:p0/cfg") is None
        # p02 suppressions still untouched
        assert (
            await r.get("darwin:escalation:incident:health:p02/ns/api")
            == "VMER-10|e1|r1"
        )
        assert (
            await r.get("darwin:escalation:incident_binding:sync:p02/cfg") == "VMER-11"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_start_non_blocking_isolated_siblings_and_aggregated_degraded():
    """T-11: Unreachable/hanging remote does NOT block start()/reload(); healthy sibling keeps observing;
    get_degraded_applications() aggregates across active observers with argocd_instance.
    """
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        store = AsyncMock()
        cfg_good = _make_config(PRIMARY_ARGOCD_SLUG)
        cfg_slow = _make_config("p02")
        store.list_instances.return_value = [cfg_good, cfg_slow]

        bad_app = _make_app(
            "bad-app",
            app_health="Degraded",
            resources=[
                _deployment(name="bad-svc", namespace="ns-1", health_status="Degraded")
            ],
        )
        good_client = _ScriptedRestClient(list_responses=[([bad_app], "1")])
        slow_client = _ScriptedRestClient(list_delay_s=30.0)

        def _make_client(
            cfg: ArgoCDInstanceConfig, *args: Any, **kwargs: Any
        ) -> _ScriptedRestClient:
            del args, kwargs
            return good_client if cfg.slug == PRIMARY_ARGOCD_SLUG else slow_client

        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=store,
            secret_resolver=_FakeSecretResolver(),
        )
        with patch(
            "src.observers.argocd_manager.ArgoCDRestClient", side_effect=_make_client
        ):
            # start() must return immediately even though p02 hangs for 30s
            await asyncio.wait_for(mgr.start(), timeout=1.0)
            await asyncio.sleep(0.1)

            # Concurrent reload() calls must be serialized without blocking or duplicating tasks
            await asyncio.wait_for(
                asyncio.gather(mgr.reload(), mgr.reload()), timeout=1.0
            )

            degraded = mgr.get_degraded_applications()
            assert any(
                d["argocd_app"] == f"{PRIMARY_ARGOCD_SLUG}/bad-app"
                and d["argocd_instance"] == PRIMARY_ARGOCD_SLUG
                for d in degraded
            )
            assert await drv.redis.sismember(
                "darwin:services", f"{PRIMARY_ARGOCD_SLUG}/ns-1/bad-svc"
            )
            await mgr.stop()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_cold_boot_pg_outage_fallback_and_on_db_ready(monkeypatch):
    """T-11/G3/D-4: PG outage on start() enters is_fallback_mode=True with env-seeded openshift-gitops;
    on_db_ready() switches cleanly to DB-backed rows."""
    from src.observers.argocd_manager import ArgoCDObserverManager
    from src.iam.models import IAMDatabaseUnavailableError

    monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
    monkeypatch.setenv("ARGOCD_SERVER", "argocd.example.com:443")

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        store = AsyncMock()
        store.list_instances.side_effect = [
            IAMDatabaseUnavailableError("pg booting"),
            [_make_config(PRIMARY_ARGOCD_SLUG), _make_config("p02")],
        ]
        store.seed_default_once = AsyncMock(return_value=True)

        client = _ScriptedRestClient(list_responses=[([], "1")])
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=store,
            secret_resolver=_FakeSecretResolver(),
        )
        with patch(
            "src.observers.argocd_manager.ArgoCDRestClient", return_value=client
        ):
            await asyncio.wait_for(mgr.start(), timeout=1.0)
            assert mgr.is_fallback_mode is True
            statuses_fallback = mgr.get_runtime_statuses()
            assert PRIMARY_ARGOCD_SLUG in statuses_fallback

            await asyncio.wait_for(mgr.on_db_ready(), timeout=1.0)
            assert mgr.is_fallback_mode is False
            statuses_db = mgr.get_runtime_statuses()
            assert PRIMARY_ARGOCD_SLUG in statuses_db
            assert "p02" in statuses_db
            await mgr.stop()
    finally:
        await drv.close()


# =========================================================================
# T-12: handlers_lookup 2-segment suffix & routes/topology :path route (F-7)
# =========================================================================


@pytest.mark.asyncio
async def test_lookup_service_resolves_unambiguous_2_segment_and_prompts_on_ambiguity():
    """T-12: 'ns/workload' resolves unambiguous 3-seg '{slug}/ns/workload' showing ArgoCD Instance;
    ambiguous matches prompt 'instance/namespace/name'."""
    from src.agents.handlers_lookup import handle_lookup_service
    from src.state.blackboard import EventDocument, EventInput
    from src.models import Service

    bb = AsyncMock()
    bb.get_event.return_value = EventDocument(
        source="chat",
        service="ns/api",
        subject_type="service",
        event=EventInput(reason="test", evidence="test"),
    )
    bb.get_service = AsyncMock(
        side_effect=lambda name: (
            Service(
                name="p02/ns/api",
                argocd_instance="p02",
                argocd_app="p02/api",
                health_status="Healthy",
                sync_status="Synced",
            )
            if name == "p02/ns/api"
            else None
        )
    )
    bb.get_services = AsyncMock(return_value=["p02/ns/api", "p02/other/web"])
    bb.get_incident_suppression = AsyncMock(return_value=None)

    ctx = _make_lookup_ctx(bb)
    await handle_lookup_service(ctx, "evt-1", {"service_name": "ns/api"}, None)
    turn = ctx.append_and_broadcast.call_args.args[1]
    assert "ArgoCD Instance" in turn.evidence
    assert "p02" in turn.evidence

    # Ambiguous case across two instances
    bb.get_services = AsyncMock(return_value=["openshift-gitops/ns/api", "p02/ns/api"])
    ctx2 = _make_lookup_ctx(bb)
    await handle_lookup_service(ctx2, "evt-1", {"service_name": "ns/api"}, None)
    turn2 = ctx2.append_and_broadcast.call_args.args[1]
    assert "instance/namespace/name" in turn2.evidence
    assert "openshift-gitops/ns/api" in turn2.evidence
    assert "p02/ns/api" in turn2.evidence


@pytest.mark.asyncio
async def test_topology_service_path_route_serves_slashed_names_and_sanitizes_errors():
    """T-12/F-7: /topology/service/{service_name:path} serves 3-segment names, rejects invalid paths,
    and returns static 404 'Service not found' without echoing raw input."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        bb = drv.bb
        await bb.add_service("p02/my-ns/my-svc")
        await bb.update_service_argocd_status(
            name="p02/my-ns/my-svc",
            health_status="Healthy",
            sync_status="Synced",
            argocd_app="p02/my-app",
            namespace="my-ns",
            argocd_instance="p02",
        )
        app = _make_topology_app(bb)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            resp = await client.get("/topology/service/p02/my-ns/my-svc")
            assert resp.status_code == 200
            body = resp.json()
            assert body["name"] == "p02/my-ns/my-svc"
            assert body["argocd_instance"] == "p02"

            # Unknown valid path -> static 404 without echoing input
            secret_probe = "p02/missing-ns/probe-echo-sentinel"
            nf = await client.get(f"/topology/service/{secret_probe}")
            assert nf.status_code == 404
            assert nf.json()["detail"] == "Service not found"
            assert secret_probe not in nf.text

            # Invalid patterns: glob chars, traversal, control chars, >256 len
            for bad_path in (
                "p02/ns/bad*svc",
                "p02/ns/bad?svc",
                "p02/ns/bad[0]",
                "p02/../etc/passwd",
                "a/" + "x" * 260,
            ):
                bad_resp = await client.get(f"/topology/service/{bad_path}")
                assert bad_resp.status_code in (
                    400,
                    404,
                    422,
                ), f"Unexpected {bad_resp.status_code} for {bad_path!r}"
                assert bad_path not in bad_resp.text
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_c1_1_concurrent_reload_while_deleted_does_not_crash():
    """C1-1: concurrent asyncio.gather(mgr.reload(), ...) while an instance is deleted does not leave a zombie task or crash."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver()
    try:
        store = AsyncMock()
        store.list_instances.return_value = [_make_config("p02")]
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb, store=store, secret_resolver=_FakeSecretResolver()
        )

        with patch(
            "src.observers.argocd_manager.ArgoCDRestClient",
            return_value=_ScriptedRestClient(),
        ):
            await mgr.start()

            store.list_instances.return_value = []
            await asyncio.gather(mgr.reload(), mgr.reload(), mgr.reload())

            assert len(mgr._entries) == 0

        await mgr.stop()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_c4_1_mgr_stop_completes_promptly_when_list_instances_blocked():
    """C4-1: mgr.stop() completes promptly without deadlocking while store.list_instances() inside mgr.reload() is blocked on an asyncio.Event."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver()
    try:
        blocked_event = asyncio.Event()
        store = AsyncMock()

        async def _blocked_list():
            await blocked_event.wait()
            return []

        store.list_instances.side_effect = _blocked_list
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb, store=store, secret_resolver=_FakeSecretResolver()
        )

        reload_task = asyncio.create_task(mgr.reload())
        await asyncio.sleep(0.01)

        stop_task = asyncio.create_task(mgr.stop())
        done, pending = await asyncio.wait([stop_task], timeout=1.0)

        assert stop_task in done
        assert stop_task.exception() is None

        blocked_event.set()
        await reload_task
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_c4_2_stream_instant_eof_backs_off_exponentially():
    """C4-2: stream returning instant EOF (0 events) backs off exponentially rather than resetting retry_delay to 1.0."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver()
    try:
        store = AsyncMock()
        store.list_instances.return_value = [_make_config("p02")]

        client = _ScriptedRestClient(stream_events=[], hold_stream_open=False)
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb, store=store, secret_resolver=_FakeSecretResolver()
        )

        sleep_calls = []

        async def _spy_sleep(delay):
            sleep_calls.append(delay)
            if len(sleep_calls) >= 3:
                raise asyncio.CancelledError()

        with patch(
            "src.observers.argocd_manager.ArgoCDRestClient", return_value=client
        ):
            with patch(
                "src.observers.argocd_manager.asyncio.sleep", side_effect=_spy_sleep
            ):
                await mgr.start()
                if "p02" in mgr._entries:
                    try:
                        await mgr._entries["p02"].task
                    except asyncio.CancelledError:
                        pass

        await mgr.stop()

        assert len(sleep_calls) >= 3
        assert sleep_calls[0] < sleep_calls[1] < sleep_calls[2]
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_warns_when_zero_enabled_instances_and_default_secret_unset(
    monkeypatch, caplog
):
    """start() and reload() emit loud upgrade warning when 0 enabled instances and no default secret."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    monkeypatch.delenv("ARGOCD_DEFAULT_SECRET_NAME", raising=False)
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        store = AsyncMock()
        store.list_instances.return_value = []
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb, store=store, secret_resolver=_FakeSecretResolver()
        )

        with caplog.at_level(logging.WARNING, logger="src.observers.argocd_manager"):
            await mgr.start()
        assert any(
            "argocd.enabled=true" in r.getMessage() and "Admin -> ArgoCD" in r.getMessage()
            for r in caplog.records
            if r.levelno >= logging.WARNING
        )

        caplog.clear()
        store.list_instances.return_value = [_make_config("disabled-one", enabled=False)]
        with caplog.at_level(logging.WARNING, logger="src.observers.argocd_manager"):
            await mgr.reload()
        assert any(
            "argocd.enabled=true" in r.getMessage() and "Admin -> ArgoCD" in r.getMessage()
            for r in caplog.records
            if r.levelno >= logging.WARNING
        )

        # Suppressed when ARGOCD_DEFAULT_SECRET_NAME is set
        caplog.clear()
        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
        with caplog.at_level(logging.WARNING, logger="src.observers.argocd_manager"):
            await mgr.reload()
        assert not any("argocd.enabled=true" in r.getMessage() for r in caplog.records)

        await mgr.stop()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_run_instance_task_relists_on_reconnect_and_410():
    """ArgoCDObserverManager._run_instance_task delegates to _watch_loop, relisting on reconnect and 410."""
    from src.observers.argocd_client import ArgoCDResourceVersionExpiredError
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        cfg = _make_config("p02")
        anomaly_cb = AsyncMock()
        healthy = _make_app("web", resources=[_deployment(name="web", health_status="Healthy")], resource_version="1")
        degraded = _make_app(
            "web",
            app_health="Degraded",
            resources=[_deployment(name="web", health_status="Degraded")],
            resource_version="2",
        )

        class _FakeClient:
            def __init__(self) -> None:
                self.list_calls = 0
                self.stream_rvs: list[str] = []

            async def list_applications(self):
                self.list_calls += 1
                if self.list_calls == 1:
                    return [healthy], "10"
                if self.list_calls == 2:
                    return [degraded], "20"
                return [degraded], "30"

            async def stream_applications(self, rv: str):
                self.stream_rvs.append(rv)
                if len(self.stream_rvs) == 1:
                    yield {"type": "MODIFIED", "application": {**healthy, "metadata": {**healthy["metadata"], "resourceVersion": "11"}}}
                    return
                if len(self.stream_rvs) == 2:
                    raise ArgoCDResourceVersionExpiredError()
                obs._running = False
                if False:
                    yield {}

        client = _FakeClient()
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=AsyncMock(),
            secret_resolver=_FakeSecretResolver(),
            anomaly_callback=anomaly_cb,
        )
        obs = ArgoCDObserver(
            drv.bb,
            anomaly_callback=anomaly_cb,
            instance_config=cfg,
            client=client,
        )
        mgr._running = True
        obs._running = True

        await mgr._run_instance_task(cfg, obs, client)

        assert client.list_calls == 3
        assert client.stream_rvs == ["10", "20", "30"]
        anomaly_cb.assert_awaited_once()
        assert anomaly_cb.await_args.args[1] == "argocd_health_degraded"
    finally:
        await drv.close()


# =========================================================================
# Round-3 ai-review regressions
# =========================================================================


@pytest.mark.asyncio
async def test_manager_run_instance_task_recovers_connected_via_hook_and_event(monkeypatch):
    """_run_instance_task wires on_stream_connected and recovers connected on HTTP 200 or event receipt."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        cfg = _make_config("p02")
        app = _make_app("web", resources=[_deployment(name="web", health_status="Healthy")], resource_version="1")

        class _HookClient:
            def __init__(self) -> None:
                self.on_stream_connected = None
                self.stream_calls = 0
                self.status_on_hook = None

            async def list_applications(self):
                return [app], "10"

            async def stream_applications(self, rv: str):
                self.stream_calls += 1
                if self.stream_calls == 1:
                    raise RuntimeError("drop 1")
                if self.stream_calls == 2:
                    assert self.on_stream_connected is not None
                    self.on_stream_connected()
                    self.status_on_hook = obs.get_runtime_status()
                    raise RuntimeError("drop 2")
                yield {"type": "MODIFIED", "application": app}
                assert obs.get_runtime_status().status == "connected"
                assert obs.get_runtime_status().last_error is None
                obs._running = False

        client = _HookClient()
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=AsyncMock(),
            secret_resolver=_FakeSecretResolver(),
        )
        obs = ArgoCDObserver(drv.bb, instance_config=cfg, client=client)
        mgr._running = True
        obs._running = True
        monkeypatch.setattr("src.observers.argocd_manager.asyncio.sleep", AsyncMock())

        await mgr._run_instance_task(cfg, obs, client)

        assert client.stream_calls == 3
        assert client.status_on_hook is not None
        assert client.status_on_hook.status == "connected"
        assert client.status_on_hook.last_error is None
        assert client.status_on_hook.last_sync_ts is not None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_pg_outage_fallback_warns_on_invalid_argocd_server(monkeypatch, caplog):
    """Invalid ARGOCD_SERVER during PG-outage fallback logs a warning and starts with 0 instances."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", "darwin-argocd-creds")
    monkeypatch.setenv("ARGOCD_SERVER", "http://169.254.169.254/latest/meta-data")
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        store = AsyncMock()
        store.list_instances.side_effect = IAMDatabaseUnavailableError("pg down")
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=store,
            secret_resolver=_FakeSecretResolver(),
        )
        with caplog.at_level(logging.WARNING, logger="src.observers.argocd_manager"):
            await asyncio.wait_for(mgr.start(), timeout=1.0)
        assert mgr.is_fallback_mode is True
        assert mgr.get_runtime_statuses() == {}
        warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
        assert any("invalid" in m.lower() and "ValidationError" in m for m in warnings)
        assert not any("169.254.169.254" in m for m in warnings)
        await mgr.stop()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_locked_migration_leaves_flag_false_and_retries():
    """migrate_legacy_argocd_keys returning {'locked': 1} leaves _migration_done False so retry runs."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        cfg = _make_config(PRIMARY_ARGOCD_SLUG)
        drv.bb.migrate_legacy_argocd_keys = AsyncMock(
            side_effect=[{"locked": 1}, {"migrated": 1}]
        )
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=AsyncMock(),
            secret_resolver=_FakeSecretResolver(),
        )
        obs = ArgoCDObserver(drv.bb, instance_config=cfg)
        obs._application_states[f"{PRIMARY_ARGOCD_SLUG}/app"] = {"resource_health": {}}

        await mgr._maybe_migrate_legacy(cfg, obs)
        assert mgr._migration_done is False

        await mgr._maybe_migrate_legacy(cfg, obs)
        assert mgr._migration_done is True
        assert drv.bb.migrate_legacy_argocd_keys.await_count == 2
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_cleanup_loop_runs_even_when_an_observer_is_degraded(monkeypatch):
    """M22: _cleanup_loop runs cleanup_stale_services even while an observer status != 'connected'."""
    from src.observers.argocd_manager import ArgoCDObserverManager, _ManagedEntry
    from src.observers.argocd_models import ArgoCDInstanceRuntimeStatus

    bb = AsyncMock()
    bb.cleanup_stale_services = AsyncMock(return_value=0)
    mgr = ArgoCDObserverManager(
        blackboard=bb,
        store=AsyncMock(),
        secret_resolver=_FakeSecretResolver(),
    )
    mgr._running = True

    obs_ok = MagicMock()
    obs_ok.get_runtime_status.return_value = ArgoCDInstanceRuntimeStatus(status="connected")
    obs_deg = MagicMock()
    obs_deg.get_runtime_status.return_value = ArgoCDInstanceRuntimeStatus(status="degraded", last_error="timeout")

    dummy_task = asyncio.create_task(asyncio.sleep(0))
    await dummy_task
    mgr._entries["a"] = _ManagedEntry(config=_make_config("a"), observer=obs_ok, client=MagicMock(), task=dummy_task)
    mgr._entries["b"] = _ManagedEntry(config=_make_config("b"), observer=obs_deg, client=MagicMock(), task=dummy_task)

    ticks = 0

    async def _fast_sleep(_delay: float) -> None:
        nonlocal ticks
        ticks += 1
        if ticks == 2:
            obs_deg.get_runtime_status.return_value = ArgoCDInstanceRuntimeStatus(status="connected")
        elif ticks >= 3:
            mgr._running = False

    monkeypatch.setattr("src.observers.argocd_manager.asyncio.sleep", _fast_sleep)
    await mgr._cleanup_loop()

    assert bb.cleanup_stale_services.await_count == 2


# =========================================================================
# Round-4 ai-review regressions (M7, M3, M12)
# =========================================================================


@pytest.mark.asyncio
async def test_manager_on_db_ready_survives_invalid_default_config_and_loads_pg_instances(caplog):
    """M7: on_db_ready catches ValueError from seed_default_argocd_instance (logging type only) and loads DB instances."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        store = AsyncMock()
        store.list_instances.return_value = [_make_config("p02")]
        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=store,
            secret_resolver=_FakeSecretResolver(),
        )
        mgr._running = True
        mgr._is_fallback_mode = True
        leaked_url = "http://user:topsecret@169.254.169.254"
        with (
            patch(
                "src.observers.argocd_manager.seed_default_argocd_instance",
                new=AsyncMock(side_effect=ValueError(f"bad url {leaked_url}")),
            ),
            patch(
                "src.observers.argocd_manager.ArgoCDRestClient",
                return_value=_ScriptedRestClient(list_responses=[([], "1")]),
            ),
            caplog.at_level(logging.WARNING, logger="src.observers.argocd_manager"),
        ):
            await mgr.on_db_ready()

        assert mgr.is_fallback_mode is False
        assert "p02" in mgr.get_runtime_statuses()
        warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
        assert any("ValueError" in m for m in warnings)
        assert not any("topsecret" in m or "169.254.169.254" in m for m in warnings)
        await mgr.stop()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_cleanup_stale_services_preserves_instance_owned_config_only_apps():
    """M3: cleanup_stale_services keeps argocd_instance-owned config-only apps regardless of age."""
    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        r = drv.redis
        # Instance-owned config-only app with very old last_seen -> MUST BE KEPT
        await r.sadd("darwin:argocd_apps", "p02/owned-cfg")
        await r.hset(
            "darwin:argocd_app:p02/owned-cfg",
            mapping={"name": "owned-cfg", "argocd_instance": "p02", "last_seen": "0"},
        )
        # Legacy config-only app without argocd_instance and very old last_seen -> REMOVED
        await r.sadd("darwin:argocd_apps", "legacy/old-cfg")
        await r.hset(
            "darwin:argocd_app:legacy/old-cfg",
            mapping={"name": "old-cfg", "last_seen": "0"},
        )
        # Orphan set member with missing hash -> REMOVED
        await r.sadd("darwin:argocd_apps", "ghost/missing-hash")

        removed = await drv.bb.cleanup_stale_services()

        assert removed == 2
        assert await r.sismember("darwin:argocd_apps", "p02/owned-cfg")
        assert not await r.sismember("darwin:argocd_apps", "legacy/old-cfg")
        assert not await r.sismember("darwin:argocd_apps", "ghost/missing-hash")
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_manager_retries_legacy_migration_on_reconnect_sync(monkeypatch):
    """M12: _run_instance_task retries legacy migration on reconnect relist after lock contention."""
    from src.observers.argocd_manager import ArgoCDObserverManager

    drv = NoKeysFakeRedisDriver(decode_responses=True)
    try:
        cfg = _make_config(PRIMARY_ARGOCD_SLUG)
        drv.bb.migrate_legacy_argocd_keys = AsyncMock(
            side_effect=[{"locked": 1}, {"migrated": 1}]
        )
        app = _make_app("web", resources=[_deployment(name="web", health_status="Healthy")])

        class _Client:
            def __init__(self) -> None:
                self.calls = 0

            async def list_applications(self):
                self.calls += 1
                return [app], str(self.calls)

            async def stream_applications(self, rv: str):
                if self.calls == 1:
                    raise RuntimeError("drop")
                obs._running = False
                if False:
                    yield {}

        mgr = ArgoCDObserverManager(
            blackboard=drv.bb,
            store=AsyncMock(),
            secret_resolver=_FakeSecretResolver(),
        )
        obs = ArgoCDObserver(drv.bb, instance_config=cfg, client=_Client())
        mgr._running = True
        obs._running = True
        mgr._registered_slugs = {PRIMARY_ARGOCD_SLUG}
        monkeypatch.setattr("src.observers.argocd.asyncio.sleep", AsyncMock())

        await mgr._run_instance_task(cfg, obs, obs._client)

        assert mgr._migration_done is True
        assert drv.bb.migrate_legacy_argocd_keys.await_count == 2
    finally:
        await drv.close()
