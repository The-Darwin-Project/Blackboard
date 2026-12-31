# tests/test_argocd_observer.py
# @ai-rules:
# 1. [Constraint]: Pure REST/Stream ArgoCDObserver -- zero kubernetes imports or K8s API calls.
# 2. [Pattern]: Tests exercise _process_application/_process_deleted directly with dict fixtures
#    and uniform {slug}/... Redis keys (PRIMARY_ARGOCD_SLUG="openshift-gitops" by default).
# 3. [Pattern]: Async tests use pytest-asyncio. Callbacks and blackboard are AsyncMock.
# 4. [Pattern]: Observer uses anomaly_callback(target, anomaly_type, metadata) and
#    recovery_callback(target, message, scope) — NOT health_change_callback/sync_change_callback.
# 5. [Constraint]: Preserve all PR-0 recovery invariants (T-9).
"""Unit tests for pure REST/Stream ArgoCDObserver -- uniform {slug}/... keys & PR-0 recovery (T-9)."""
from __future__ import annotations

import ast
import inspect
import json as _json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from src.iam.models import PRIMARY_ARGOCD_SLUG
from src.observers.argocd import ArgoCDObserver

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

_SLUG = PRIMARY_ARGOCD_SLUG
_APP_KEY = f"{_SLUG}/test-app"
_SVC_KEY = f"{_SLUG}/test-namespace/my-service"


def _deployment_resource(
    name: str = "my-service",
    namespace: str = "test-namespace",
    health_status: str = "Healthy",
    sync_status: str = "Synced",
) -> dict:
    return {
        "version": "v1",
        "kind": "Deployment",
        "namespace": namespace,
        "name": name,
        "status": sync_status,
        "health": {"status": health_status},
    }


def _make_application(
    namespace: str = "argocd",
    name: str = "test-app",
    app_health: str = "Healthy",
    app_sync: str = "Synced",
    resources: list[dict] | None = None,
    automated: bool | dict | None = None,
    operation_phase: str = "Succeeded",
    resource_version: str = "999",
    controller_namespace: str = "",
) -> dict:
    spec: dict = {"source": {}}
    if automated is not None:
        spec["syncPolicy"] = {"automated": automated if isinstance(automated, dict) else {}}
    status: dict = {
        "health": {"status": app_health},
        "sync": {"status": app_sync},
        "resources": resources if resources is not None else [_deployment_resource()],
        "operationState": {
            "phase": operation_phase,
            "startedAt": "2026-07-24T10:00:00Z",
            "finishedAt": "2026-07-24T10:01:00Z",
            "syncResult": {"revision": "abc123"},
        },
        "history": [
            {"revision": "rev1", "deployedAt": "2026-07-23T10:00:00Z"},
            {"revision": "rev2", "deployedAt": "2026-07-24T10:00:00Z"},
        ],
    }
    if controller_namespace:
        status["controllerNamespace"] = controller_namespace
    return {
        "metadata": {"namespace": namespace, "name": name, "resourceVersion": resource_version},
        "spec": spec,
        "status": status,
    }


def _make_observer(anomaly_cb=None, recovery_cb=None, broadcast_cb=None) -> ArgoCDObserver:
    bb = AsyncMock()
    return ArgoCDObserver(
        bb,
        anomaly_cb or AsyncMock(),
        recovery_cb or AsyncMock(),
        broadcast_cb or AsyncMock(),
    )


def _extract_hset_fields(hset_mock: AsyncMock, target_key: str) -> dict[str, str]:
    """Collect field/value pairs written to target_key via either mapping= or (field, value)."""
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
# Contract: Pure REST/Stream module (no kubernetes imports) & constructor
# =========================================================================


def test_no_kubernetes_imports_in_argocd_observer():
    """src/observers/argocd.py must contain zero kubernetes imports after REST/Stream refactor."""
    src_path = Path(__file__).resolve().parent.parent / "src" / "observers" / "argocd.py"
    tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
    k8s_imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "kubernetes" or alias.name.startswith("kubernetes."):
                    k8s_imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == "kubernetes" or mod.startswith("kubernetes."):
                k8s_imports.append(mod)
    assert k8s_imports == [], f"Unexpected kubernetes imports in argocd.py: {k8s_imports}"


def test_constructor_preserves_positional_args_and_adds_keyword_only_params():
    """instance_config and client are keyword-only; first 4 params stay positional-compatible."""
    sig = inspect.signature(ArgoCDObserver.__init__)
    params = list(sig.parameters.values())
    positional_names = [p.name for p in params[1:5]]
    assert positional_names == [
        "blackboard",
        "anomaly_callback",
        "recovery_callback",
        "broadcast_callback",
    ]
    assert "instance_config" in sig.parameters
    assert sig.parameters["instance_config"].kind is inspect.Parameter.KEYWORD_ONLY
    assert "client" in sig.parameters
    assert sig.parameters["client"].kind is inspect.Parameter.KEYWORD_ONLY


# =========================================================================
# Test 1: Null/empty status guard
# =========================================================================


@pytest.mark.asyncio
async def test_null_health_guard_skips_processing():
    """Application with no status.health is skipped (freshly-created / ApplicationSet child)."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)
    app = {"metadata": {"namespace": "argocd", "name": "new-app"}, "status": {}}

    await obs._process_application(app)

    anomaly_cb.assert_not_called()
    assert f"{_SLUG}/new-app" not in obs._application_states


@pytest.mark.asyncio
async def test_null_sync_guard_skips_processing():
    """Application with health but no sync status is skipped."""
    app = _make_application()
    app["status"]["sync"] = {}

    obs = _make_observer()
    await obs._process_application(app)

    assert _APP_KEY not in obs._application_states


@pytest.mark.asyncio
async def test_missing_app_name_skipped():
    """Application with no metadata.name is skipped without raising."""
    obs = _make_observer()
    await obs._process_application(
        {"metadata": {}, "status": {"health": {"status": "Healthy"}, "sync": {"status": "Synced"}}}
    )
    assert obs._application_states == {}


# =========================================================================
# Test 2: Initial extraction registers prefixed services & argocd_instance
# =========================================================================


@pytest.mark.asyncio
async def test_initial_extraction_registers_service():
    obs = _make_observer()
    app = _make_application(resources=[_deployment_resource(name="my-service")])

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.add_service.assert_called_once_with(_SVC_KEY)
    obs.blackboard.update_service_argocd_status.assert_called_once()
    kwargs = obs.blackboard.update_service_argocd_status.call_args.kwargs
    assert kwargs["name"] == _SVC_KEY
    assert kwargs["health_status"] == "Healthy"
    assert kwargs["sync_status"] == "Synced"
    assert kwargs["argocd_app"] == _APP_KEY
    assert kwargs["argocd_instance"] == _SLUG
    assert kwargs["namespace"] == "test-namespace"
    assert len(kwargs["last_operations"]) == 3  # 1 current + 2 history


@pytest.mark.asyncio
async def test_initial_sync_suppresses_anomaly_callback():
    """suppress_callbacks=True records state but does NOT fire anomaly_callback."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)
    app = _make_application()

    await obs._process_application(app, suppress_callbacks=True)

    anomaly_cb.assert_not_called()
    assert obs._application_states[_APP_KEY]["resource_health"] == {
        _SVC_KEY: "Healthy",
    }


@pytest.mark.asyncio
async def test_suppress_callbacks_still_persists_app_sync_hash_with_instance():
    """darwin:argocd_app_sync:{app_key} is written unconditionally even on suppress_callbacks=True."""
    obs = _make_observer()
    app = _make_application(app_sync="OutOfSync")

    await obs._process_application(app, suppress_callbacks=True)

    sync_fields = _extract_hset_fields(
        obs.blackboard.redis.hset, f"darwin:argocd_app_sync:{_APP_KEY}"
    )
    assert sync_fields.get("sync_status") == "OutOfSync"
    assert sync_fields.get("argocd_instance") == _SLUG


# =========================================================================
# Test 3: Health transition fires anomaly_callback
# =========================================================================


@pytest.mark.asyncio
async def test_health_transition_fires_anomaly_callback():
    """Healthy->Degraded fires anomaly_callback with prefixed target and subject_type='service'."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)

    healthy_app = _make_application(
        resources=[_deployment_resource(health_status="Healthy")], resource_version="1"
    )
    await obs._process_application(healthy_app, suppress_callbacks=True)

    degraded_app = _make_application(
        app_health="Degraded",
        resources=[_deployment_resource(health_status="Degraded")],
        resource_version="2",
    )
    await obs._process_application(degraded_app)

    anomaly_cb.assert_called_once()
    args = anomaly_cb.call_args
    assert args[0][0] == _SVC_KEY
    assert args[0][1] == "argocd_health_degraded"
    metadata = args[0][2]
    assert metadata["subject_type"] == "service"
    assert metadata["severity"] == "critical"
    assert metadata["argocd_app"] == _APP_KEY


@pytest.mark.asyncio
async def test_health_recovery_fires_recovery_callback():
    """Degraded->Healthy fires recovery_callback with prefixed target and scope='health'."""
    recovery_cb = AsyncMock()
    obs = _make_observer(recovery_cb=recovery_cb)

    degraded_app = _make_application(
        app_health="Degraded",
        resources=[_deployment_resource(health_status="Degraded")],
        resource_version="1",
    )
    await obs._process_application(degraded_app, suppress_callbacks=True)

    healthy_app = _make_application(
        app_health="Healthy",
        resources=[_deployment_resource(health_status="Healthy")],
        resource_version="2",
    )
    await obs._process_application(healthy_app)

    recovery_cb.assert_called_once()
    args = recovery_cb.call_args
    assert args[0][0] == _SVC_KEY
    assert "recovered" in args[0][1].lower() or "Healthy" in args[0][1]
    assert args[0][2] == "health"


@pytest.mark.asyncio
async def test_new_service_first_sighting_does_not_fire_callback():
    """A brand-new Deployment appearing in an already-tracked app does not fire on first sight."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)

    app_v1 = _make_application(resources=[_deployment_resource(name="svc-a")], resource_version="1")
    await obs._process_application(app_v1, suppress_callbacks=True)

    app_v2 = _make_application(
        resources=[_deployment_resource(name="svc-a"), _deployment_resource(name="svc-b")],
        resource_version="2",
    )
    await obs._process_application(app_v2)

    anomaly_cb.assert_not_called()


# =========================================================================
# Test 4: Fingerprint skip -- unchanged resources skip full extraction
# =========================================================================


@pytest.mark.asyncio
async def test_fingerprint_unchanged_skips_extraction():
    obs = _make_observer()
    app = _make_application(resource_version="1")
    await obs._process_application(app, suppress_callbacks=True)
    obs.blackboard.update_service_argocd_status.reset_mock()
    obs.blackboard.add_service.reset_mock()
    obs.blackboard.redis.hset.reset_mock()

    same_app = _make_application(resource_version="2")  # only resourceVersion differs
    await obs._process_application(same_app)

    obs.blackboard.update_service_argocd_status.assert_not_called()
    obs.blackboard.add_service.assert_not_called()
    hset_keys = [c.args[0] for c in obs.blackboard.redis.hset.call_args_list]
    assert f"darwin:service:{_SVC_KEY}" in hset_keys
    assert f"darwin:argocd_app_sync:{_APP_KEY}" in hset_keys
    sync_fields = _extract_hset_fields(
        obs.blackboard.redis.hset, f"darwin:argocd_app_sync:{_APP_KEY}"
    )
    assert sync_fields.get("sync_status") == "Synced"
    assert sync_fields.get("argocd_instance") == _SLUG


@pytest.mark.asyncio
async def test_fingerprint_changed_triggers_extraction():
    obs = _make_observer()
    app = _make_application(
        resources=[_deployment_resource(health_status="Healthy")], resource_version="1"
    )
    await obs._process_application(app, suppress_callbacks=True)
    obs.blackboard.update_service_argocd_status.reset_mock()

    changed_app = _make_application(
        app_health="Degraded",
        resources=[_deployment_resource(health_status="Degraded")],
        resource_version="2",
    )
    await obs._process_application(changed_app)

    obs.blackboard.update_service_argocd_status.assert_called_once()


# =========================================================================
# Test 5: N:1 sync-once -- anomaly_callback fires once per Application
# =========================================================================


@pytest.mark.asyncio
async def test_sync_drift_fires_anomaly_callback_for_multi_service_app():
    """OutOfSync fires anomaly_callback once with prefixed app_key and subject_type='system'."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)

    synced_app = _make_application(
        app_sync="Synced",
        resources=[_deployment_resource(name=f"svc-{i}") for i in range(5)],
        automated={},
        resource_version="1",
    )
    await obs._process_application(synced_app, suppress_callbacks=True)

    out_of_sync_app = _make_application(
        app_sync="OutOfSync",
        resources=[_deployment_resource(name=f"svc-{i}", sync_status="OutOfSync") for i in range(5)],
        automated={},
        resource_version="2",
    )
    await obs._process_application(out_of_sync_app)

    anomaly_cb.assert_called_once()
    args = anomaly_cb.call_args
    assert args[0][0] == _APP_KEY
    assert args[0][1] == "argocd_sync_drift"
    metadata = args[0][2]
    assert metadata["subject_type"] == "system"
    assert metadata["severity"] == "warning"


@pytest.mark.asyncio
async def test_sync_callback_gated_on_automated_key():
    """No spec.syncPolicy.automated key -- anomaly_callback never fires even on drift."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)

    app = _make_application(app_sync="Synced", automated=None, resource_version="1")
    await obs._process_application(app, suppress_callbacks=True)

    drifted = _make_application(app_sync="OutOfSync", automated=None, resource_version="2")
    await obs._process_application(drifted)

    anomaly_cb.assert_not_called()


@pytest.mark.asyncio
async def test_sync_anomaly_fires_on_every_tick_while_out_of_sync():
    """anomaly_callback fires every tick while OutOfSync (level-triggered)."""
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb)

    app_v1 = _make_application(app_sync="Synced", automated={}, resource_version="1")
    await obs._process_application(app_v1, suppress_callbacks=True)

    app_v2 = _make_application(app_sync="OutOfSync", automated={}, resource_version="2")
    await obs._process_application(app_v2)
    assert anomaly_cb.call_count == 1

    app_v3 = _make_application(app_sync="OutOfSync", automated={}, resource_version="3")
    await obs._process_application(app_v3)
    assert anomaly_cb.call_count == 2


@pytest.mark.asyncio
async def test_sync_recovery_fires_recovery_callback():
    """Synced after OutOfSync fires recovery_callback with prefixed app_key and scope='sync'."""
    recovery_cb = AsyncMock()
    anomaly_cb = AsyncMock()
    obs = _make_observer(anomaly_cb=anomaly_cb, recovery_cb=recovery_cb)

    oos_app = _make_application(app_sync="OutOfSync", automated={}, resource_version="1")
    await obs._process_application(oos_app, suppress_callbacks=True)

    synced_app = _make_application(app_sync="Synced", automated={}, resource_version="2")
    await obs._process_application(synced_app)

    recovery_cb.assert_called_once()
    args = recovery_cb.call_args
    assert args[0][0] == _APP_KEY
    assert args[0][2] == "sync"


# =========================================================================
# Test 6: DELETED removes services & cleans pending entries
# =========================================================================


@pytest.mark.asyncio
async def test_deleted_removes_tracked_services():
    obs = _make_observer()
    app = _make_application(
        resources=[_deployment_resource(name="svc-a"), _deployment_resource(name="svc-b")]
    )
    await obs._process_application(app, suppress_callbacks=True)

    await obs._process_deleted(app)

    assert obs.blackboard.remove_service.await_count == 2
    obs.blackboard.remove_service.assert_any_call(f"{_SLUG}/test-namespace/svc-a")
    obs.blackboard.remove_service.assert_any_call(f"{_SLUG}/test-namespace/svc-b")
    assert _APP_KEY not in obs._application_states


@pytest.mark.asyncio
async def test_deleted_unknown_app_is_noop():
    obs = _make_observer()
    app = _make_application(name="never-seen")
    await obs._process_deleted(app)
    obs.blackboard.remove_service.assert_not_called()


@pytest.mark.asyncio
async def test_deleted_cleans_pending_entries():
    """_process_deleted removes aligner pending entries for services AND app sync."""
    obs = _make_observer()
    app = _make_application(
        resources=[_deployment_resource(name="svc-a"), _deployment_resource(name="svc-b")],
        automated={},
    )
    await obs._process_application(app, suppress_callbacks=True)

    await obs._process_deleted(app)

    obs.blackboard.remove_service.assert_any_call(f"{_SLUG}/test-namespace/svc-a")
    obs.blackboard.remove_service.assert_any_call(f"{_SLUG}/test-namespace/svc-b")
    obs.blackboard.remove_aligner_pending.assert_any_call(f"{_APP_KEY}|sync")
    obs.blackboard.redis.delete.assert_any_call(f"darwin:argocd_app_sync:{_APP_KEY}")


# =========================================================================
# Test 7: Name mapping
# =========================================================================


@pytest.mark.asyncio
async def test_name_mapping_translates_resource_name(monkeypatch):
    monkeypatch.setenv("ARGOCD_NAME_MAPPING", _json.dumps({"raw-deploy-name": "mapped-name"}))

    obs = ArgoCDObserver(blackboard=AsyncMock())
    app = _make_application(resources=[_deployment_resource(name="raw-deploy-name")])

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.add_service.assert_called_once_with(f"{_SLUG}/test-namespace/mapped-name")


# =========================================================================
# Test 8: Operation history extraction
# =========================================================================


def test_extract_last_operations_current_and_history():
    status = {
        "operationState": {
            "phase": "Succeeded",
            "startedAt": "t1",
            "finishedAt": "t2",
            "syncResult": {"revision": "rev-current"},
        },
        "history": [
            {"revision": "r1", "deployedAt": "d1"},
            {"revision": "r2", "deployedAt": "d2"},
            {"revision": "r3", "deployedAt": "d3"},
            {"revision": "r4", "deployedAt": "d4"},
            {"revision": "r5", "deployedAt": "d5"},
            {"revision": "r6", "deployedAt": "d6"},
        ],
    }
    ops = ArgoCDObserver._extract_last_operations(status)
    assert ops[0]["type"] == "current"
    assert ops[0]["revision"] == "rev-current"
    assert len(ops) == 6
    assert ops[1]["revision"] == "r2"
    assert ops[-1]["revision"] == "r6"


def test_extract_last_operations_empty_status():
    assert ArgoCDObserver._extract_last_operations({}) == []


# =========================================================================
# Test 9: GitOps repo/path + version extraction
# =========================================================================


@pytest.mark.asyncio
async def test_extracts_gitops_source_and_version():
    obs = _make_observer()
    app = _make_application(resources=[_deployment_resource(name="my-service")])
    app["spec"]["source"] = {"repoURL": "https://github.com/org/repo.git", "path": "helm"}
    app["status"]["summary"] = {"images": ["quay.io/org/image:1784816083-29211b5"]}

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.update_service_discovery.assert_called_once_with(
        name=_SVC_KEY,
        version="1784816083-29211b5",
        gitops_repo_url="https://github.com/org/repo.git",
        gitops_config_path="helm",
    )


@pytest.mark.asyncio
async def test_gitops_source_missing_defaults_to_unknown_version():
    obs = _make_observer()
    app = _make_application(resources=[_deployment_resource(name="my-service")])

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.update_service_discovery.assert_called_once_with(
        name=_SVC_KEY,
        version="unknown",
        gitops_repo_url=None,
        gitops_config_path=None,
    )


@pytest.mark.asyncio
async def test_gitops_fields_skipped_when_fingerprint_unchanged():
    obs = _make_observer()
    app = _make_application(resource_version="1")
    await obs._process_application(app, suppress_callbacks=True)
    obs.blackboard.update_service_discovery.reset_mock()

    same_app = _make_application(resource_version="2")
    await obs._process_application(same_app)

    obs.blackboard.update_service_discovery.assert_not_called()


@pytest.mark.parametrize(
    "images,expected",
    [
        ([], "unknown"),
        (["quay.io/org/image:1784816083-29211b5"], "1784816083-29211b5"),
        (["registry:5000/org/image:v1.2.3"], "v1.2.3"),
        (["quay.io/org/image@sha256:abcdef123456"], "sha256:abcdef123456"),
        (["quay.io/org/image"], "quay.io/org/image"),
    ],
)
def test_first_image_tag(images, expected):
    assert ArgoCDObserver._first_image_tag(images) == expected


@pytest.mark.asyncio
async def test_extracts_gitops_source_from_multisource_chart_first():
    obs = _make_observer()
    app = _make_application(resources=[_deployment_resource(name="my-service")])
    app["spec"].pop("source", None)
    app["spec"]["sources"] = [
        {
            "repoURL": "https://github.com/org/blackboard.git",
            "path": "helm",
            "helm": {"valueFiles": ["values.yaml", "$values/darwin-blackboard/values.yaml"]},
        },
        {
            "repoURL": "https://gitlab.example.com/org/openshift-gitops.git",
            "targetRevision": "main",
            "ref": "values",
        },
    ]
    app["status"]["summary"] = {"images": ["quay.io/org/image:1784816083-29211b5"]}

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.update_service_discovery.assert_called_once_with(
        name=_SVC_KEY,
        version="1784816083-29211b5",
        gitops_repo_url="https://github.com/org/blackboard.git",
        gitops_config_path="helm",
    )


@pytest.mark.asyncio
async def test_extracts_gitops_source_from_multisource_values_ref_first():
    obs = _make_observer()
    app = _make_application(resources=[_deployment_resource(name="my-service")])
    app["spec"].pop("source", None)
    app["spec"]["sources"] = [
        "non-dict-ignored",
        None,
        {
            "repoURL": "https://gitlab.example.com/org/openshift-gitops.git",
            "targetRevision": "main",
            "ref": "values",
        },
        {
            "repoURL": "https://github.com/org/blackboard.git",
            "path": "helm",
        },
    ]
    app["status"]["summary"] = {"images": ["quay.io/org/image:1784816083-29211b5"]}

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.update_service_discovery.assert_called_once_with(
        name=_SVC_KEY,
        version="1784816083-29211b5",
        gitops_repo_url="https://github.com/org/blackboard.git",
        gitops_config_path="helm",
    )


@pytest.mark.asyncio
async def test_extracts_gitops_source_from_multisource_helm_chart_without_path():
    obs = _make_observer()
    app = _make_application(resources=[_deployment_resource(name="my-service")])
    app["spec"].pop("source", None)
    app["spec"]["sources"] = [
        {
            "repoURL": "https://gitlab.example.com/org/openshift-gitops.git",
            "ref": "values",
        },
        {
            "repoURL": "https://charts.example.com/repo",
            "chart": "darwin-chart",
            "targetRevision": "1.2.3",
        },
    ]
    app["status"]["summary"] = {"images": ["quay.io/org/image:v1.2.3"]}

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.update_service_discovery.assert_called_once()
    kwargs = obs.blackboard.update_service_discovery.call_args.kwargs
    assert kwargs["name"] == _SVC_KEY
    assert kwargs["version"] == "v1.2.3"
    assert kwargs["gitops_repo_url"] == "https://charts.example.com/repo"
    assert kwargs["gitops_config_path"] in (None, "")


# =========================================================================
# Test 10: Non-Deployment resources & config-only apps
# =========================================================================


@pytest.mark.asyncio
async def test_non_deployment_resources_ignored():
    obs = _make_observer()
    resources = [
        _deployment_resource(name="my-service"),
        {
            "version": "v1",
            "kind": "Service",
            "namespace": "test-namespace",
            "name": "other-svc",
            "status": "Synced",
            "health": {"status": "Healthy"},
        },
        {
            "version": "v1",
            "kind": "ConfigMap",
            "namespace": "test-namespace",
            "name": "other-config",
            "status": "Synced",
        },
    ]
    app = _make_application(resources=resources)

    await obs._process_application(app, suppress_callbacks=True)

    obs.blackboard.add_service.assert_called_once_with(_SVC_KEY)


@pytest.mark.asyncio
async def test_zero_workload_app_registered_to_redis():
    """Application with 0 workloads is registered in darwin:argocd_apps SET with argocd_instance."""
    obs = _make_observer()
    resources = [
        {
            "version": "v1",
            "kind": "ConfigMap",
            "namespace": "argocd",
            "name": "my-config",
            "status": "Synced",
        },
    ]
    app = _make_application(name="config-app", resources=resources)

    await obs._process_application(app, suppress_callbacks=True)

    cfg_key = f"{_SLUG}/config-app"
    obs.blackboard.redis.sadd.assert_any_call("darwin:argocd_apps", cfg_key)
    fields = _extract_hset_fields(obs.blackboard.redis.hset, f"darwin:argocd_app:{cfg_key}")
    assert fields.get("argocd_instance") == _SLUG


@pytest.mark.asyncio
async def test_config_only_to_workload_transition():
    """App that gains workloads is deregistered from darwin:argocd_apps."""
    obs = _make_observer()
    resources_none = [
        {"version": "v1", "kind": "ConfigMap", "namespace": "argocd", "name": "cfg", "status": "Synced"}
    ]
    app_config = _make_application(name="transitioning-app", resources=resources_none)
    await obs._process_application(app_config, suppress_callbacks=True)

    app_with_workload = _make_application(
        name="transitioning-app", resources=[_deployment_resource(name="my-svc")]
    )
    await obs._process_application(app_with_workload, suppress_callbacks=True)

    t_key = f"{_SLUG}/transitioning-app"
    obs.blackboard.redis.srem.assert_any_call("darwin:argocd_apps", t_key)
    obs.blackboard.redis.delete.assert_any_call(f"darwin:argocd_app:{t_key}")


@pytest.mark.asyncio
async def test_config_only_app_last_seen_refreshed_on_unchanged_tick():
    obs = _make_observer()
    resources_none = [
        {"version": "v1", "kind": "ConfigMap", "namespace": "ns", "name": "c", "status": "Synced"}
    ]
    app = _make_application(name="stable-config-app", resources=resources_none)

    await obs._process_application(app, suppress_callbacks=True)
    first_hset_count = obs.blackboard.redis.hset.call_count

    await obs._process_application(app, suppress_callbacks=True)
    second_hset_count = obs.blackboard.redis.hset.call_count

    assert second_hset_count > first_hset_count


@pytest.mark.asyncio
async def test_app_sync_status_persisted_every_tick():
    obs = _make_observer()
    app_init = _make_application(app_sync="Synced", resource_version="1")
    await obs._process_application(app_init, suppress_callbacks=True)
    obs.blackboard.redis.hset.reset_mock()

    app = _make_application(app_sync="OutOfSync", automated={}, resource_version="2")
    await obs._process_application(app)

    fields = _extract_hset_fields(obs.blackboard.redis.hset, f"darwin:argocd_app_sync:{_APP_KEY}")
    assert fields.get("sync_status") == "OutOfSync"
    assert fields.get("argocd_instance") == _SLUG


@pytest.mark.asyncio
async def test_app_sync_persisted_for_synced_app():
    obs = _make_observer()
    app_init = _make_application(app_sync="OutOfSync", resource_version="1")
    await obs._process_application(app_init, suppress_callbacks=True)
    obs.blackboard.redis.hset.reset_mock()

    app = _make_application(app_sync="Synced", resource_version="2")
    await obs._process_application(app)

    fields = _extract_hset_fields(obs.blackboard.redis.hset, f"darwin:argocd_app_sync:{_APP_KEY}")
    assert fields.get("sync_status") == "Synced"
    assert fields.get("argocd_instance") == _SLUG


@pytest.mark.asyncio
async def test_get_degraded_applications_includes_argocd_instance():
    obs = _make_observer()
    await obs._process_application(
        _make_application(
            name="bad-app",
            app_health="Degraded",
            resources=[_deployment_resource(health_status="Degraded")],
        ),
        suppress_callbacks=True,
    )
    degraded = obs.get_degraded_applications()
    assert len(degraded) == 1
    assert degraded[0]["argocd_app"] == f"{_SLUG}/bad-app"
    assert degraded[0]["argocd_instance"] == _SLUG
    assert degraded[0]["health"] == "Degraded"


# =========================================================================
# Test 11 (T-9): PR-0 recovery invariants preserved under uniform {slug}/... keys
# =========================================================================


@pytest.mark.asyncio
async def test_degraded_progressing_healthy_fires_recovery_callback():
    """T-9: Degraded -> Progressing -> Healthy still fires recovery_callback."""
    recovery_cb = AsyncMock()
    obs = _make_observer(recovery_cb=recovery_cb)
    obs.blackboard.get_incident_suppression = AsyncMock(return_value=None)
    obs.blackboard.get_escalation_flag = AsyncMock(return_value=None)

    await obs._process_application(
        _make_application(
            app_health="Degraded",
            resources=[_deployment_resource(health_status="Degraded")],
            resource_version="1",
        ),
        suppress_callbacks=True,
    )
    await obs._process_application(
        _make_application(
            app_health="Progressing",
            resources=[_deployment_resource(health_status="Progressing")],
            resource_version="2",
        ),
    )
    recovery_cb.assert_not_called()

    await obs._process_application(
        _make_application(
            app_health="Healthy",
            resources=[_deployment_resource(health_status="Healthy")],
            resource_version="3",
        ),
    )
    recovery_cb.assert_called_once()
    assert recovery_cb.call_args[0][0] == _SVC_KEY
    assert recovery_cb.call_args[0][2] == "health"
    assert _SVC_KEY not in obs._unhealthy_services


@pytest.mark.asyncio
async def test_progressing_to_healthy_after_restart_with_active_suppression_recovers():
    """T-9: Post-restart Progressing -> Healthy fires recovery_callback when suppression is active."""
    recovery_cb = AsyncMock()
    obs = _make_observer(recovery_cb=recovery_cb)
    obs.blackboard.get_incident_suppression = AsyncMock(return_value="VMER-3254|evt-1|degraded")
    obs.blackboard.get_escalation_flag = AsyncMock(return_value=None)

    await obs._process_application(
        _make_application(
            app_health="Progressing",
            resources=[_deployment_resource(health_status="Progressing")],
            resource_version="1",
        ),
        suppress_callbacks=True,
    )
    await obs._process_application(
        _make_application(
            app_health="Healthy",
            resources=[_deployment_resource(health_status="Healthy")],
            resource_version="2",
        ),
    )
    recovery_cb.assert_called_once()
    assert recovery_cb.call_args[0][0] == _SVC_KEY
    assert recovery_cb.call_args[0][2] == "health"


@pytest.mark.asyncio
async def test_benign_healthy_progressing_healthy_does_not_fire_recovery():
    """T-9: Benign deploy Healthy -> Progressing -> Healthy with no flag/suppression skips recovery."""
    recovery_cb = AsyncMock()
    obs = _make_observer(recovery_cb=recovery_cb)
    obs.blackboard.get_incident_suppression = AsyncMock(return_value=None)
    obs.blackboard.get_escalation_flag = AsyncMock(return_value=None)

    await obs._process_application(
        _make_application(
            app_health="Healthy",
            resources=[_deployment_resource(health_status="Healthy")],
            resource_version="1",
        ),
        suppress_callbacks=True,
    )
    await obs._process_application(
        _make_application(
            app_health="Progressing",
            resources=[_deployment_resource(health_status="Progressing")],
            resource_version="2",
        ),
    )
    await obs._process_application(
        _make_application(
            app_health="Healthy",
            resources=[_deployment_resource(health_status="Healthy")],
            resource_version="3",
        ),
    )
    recovery_cb.assert_not_called()


@pytest.mark.asyncio
async def test_deleted_clears_unhealthy_services_set():
    """T-9: DELETED clears _unhealthy_services entry for prefixed service key."""
    obs = _make_observer()
    app = _make_application(
        app_health="Degraded",
        resources=[_deployment_resource(name="svc-a", health_status="Degraded")],
    )
    svc_a_key = f"{_SLUG}/test-namespace/svc-a"
    await obs._process_application(app, suppress_callbacks=True)
    assert svc_a_key in obs._unhealthy_services

    await obs._process_deleted(app)
    assert svc_a_key not in obs._unhealthy_services


@pytest.mark.asyncio
async def test_suppress_callbacks_healthy_clears_pre_restart_suppression_and_expired_binding():
    """T-9: suppress_callbacks=True on Healthy clears active suppression + flag without callback,
    and clears lingering binding when suppression expired."""
    recovery_cb = AsyncMock()
    obs = _make_observer(recovery_cb=recovery_cb)
    obs.blackboard.get_incident_suppression = AsyncMock(return_value="VMER-3254|evt-1|degraded")
    obs.blackboard.get_escalation_flag = AsyncMock(return_value=None)

    healthy_app = _make_application(
        app_health="Healthy",
        resources=[_deployment_resource(health_status="Healthy")],
        resource_version="1",
    )
    await obs._process_application(healthy_app, suppress_callbacks=True)

    obs.blackboard.clear_escalation_flag.assert_awaited_once_with(
        _SVC_KEY, scope="health",
    )
    obs.blackboard.clear_incident_suppression.assert_not_awaited()
    recovery_cb.assert_not_called()

    obs2 = _make_observer(recovery_cb=recovery_cb)
    obs2.blackboard.get_incident_suppression = AsyncMock(return_value=None)
    obs2.blackboard.get_escalation_flag = AsyncMock(return_value=None)

    await obs2._process_application(healthy_app, suppress_callbacks=True)

    obs2.blackboard.clear_escalation_flag.assert_not_awaited()
    obs2.blackboard.clear_incident_suppression.assert_awaited_once_with(
        _SVC_KEY, scope="health",
    )
    recovery_cb.assert_not_called()


@pytest.mark.asyncio
async def test_progressing_to_healthy_with_expired_suppression_clears_lingering_binding():
    """T-9: Progressing -> Healthy with expired suppression clears lingering binding without callback."""
    recovery_cb = AsyncMock()
    obs = _make_observer(recovery_cb=recovery_cb)
    obs.blackboard.get_incident_suppression = AsyncMock(return_value=None)
    obs.blackboard.get_escalation_flag = AsyncMock(return_value=None)

    await obs._process_application(
        _make_application(
            app_health="Progressing",
            resources=[_deployment_resource(health_status="Progressing")],
            resource_version="1",
        ),
        suppress_callbacks=True,
    )
    obs.blackboard.clear_incident_suppression.reset_mock()

    await obs._process_application(
        _make_application(
            app_health="Healthy",
            resources=[_deployment_resource(health_status="Healthy")],
            resource_version="2",
        ),
    )

    obs.blackboard.clear_incident_suppression.assert_awaited_once_with(
        _SVC_KEY, scope="health",
    )
    recovery_cb.assert_not_called()


# =========================================================================
# Test 12: Round-1 ai-review regressions (reconnect, 410 relist, post-restart G7)
# =========================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize("set_key,member", [
    ("darwin:services", f"{_SLUG}/ns-a/svc-a"),
    ("darwin:argocd_apps", f"{_SLUG}/cfg-app"),
])
async def test_post_restart_empty_relist_guard_protects_redis_topology(set_key: str, member: str):
    """Post-restart (prev_apps empty): empty API response triggers G7 if Redis holds {slug}/... members."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(
        side_effect=lambda k: {member} if k == set_key else set()
    )
    client = AsyncMock()
    client.list_applications = AsyncMock(return_value=([], "10"))
    obs = ArgoCDObserver(bb, client=client)

    synced = await obs._initial_sync(suppress_callbacks=True)

    assert synced is False
    assert obs.get_runtime_status().status == "degraded"
    assert obs.get_runtime_status().last_error == "empty_relist"
    assert obs._has_synced is False
    bb.remove_service.assert_not_called()


@pytest.mark.asyncio
async def test_post_restart_empty_relist_ignores_other_instance_and_redis_errors():
    """Post-restart empty relist allows sync when Redis only holds other instances or smembers fails."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value={"other-slug/ns/svc"})
    client = AsyncMock()
    client.list_applications = AsyncMock(return_value=([], "10"))
    obs = ArgoCDObserver(bb, client=client)

    assert await obs._initial_sync(suppress_callbacks=True) is True
    assert obs.get_runtime_status().status == "connected"
    assert obs._has_synced is True

    bb_err = AsyncMock()
    bb_err.redis.smembers = AsyncMock(side_effect=RuntimeError("redis blip"))
    obs_err = ArgoCDObserver(bb_err, client=client)
    assert await obs_err._initial_sync(suppress_callbacks=True) is True


@pytest.mark.asyncio
async def test_watch_loop_reconnects_with_relist_and_410_relists_with_callbacks(monkeypatch):
    """_watch_loop relists on every reconnect with suppress_callbacks=False; 410 also relists."""
    from src.observers.argocd_client import ArgoCDResourceVersionExpiredError

    anomaly_cb = AsyncMock()
    broadcast_cb = AsyncMock()
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())

    healthy = _make_application(
        resources=[_deployment_resource(health_status="Healthy")], resource_version="1"
    )
    degraded = _make_application(
        app_health="Degraded",
        resources=[_deployment_resource(health_status="Degraded")],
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
                return  # simulate idle stream close after receiving event
            if len(self.stream_rvs) == 2:
                raise ArgoCDResourceVersionExpiredError()
            obs._running = False
            if False:
                yield {}

    fake_client = _FakeClient()
    obs = ArgoCDObserver(
        bb,
        anomaly_callback=anomaly_cb,
        broadcast_callback=broadcast_cb,
        client=fake_client,
    )
    obs._running = True
    sleep_calls: list[float] = []

    async def _spy_sleep(delay: float) -> None:
        sleep_calls.append(delay)

    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", _spy_sleep)
    await obs._watch_loop()

    # Cold boot list (10) -> stream(10) closes -> reconnect relist (20) -> stream(20) 410 -> relist (30)
    assert fake_client.list_calls == 3
    assert fake_client.stream_rvs == ["10", "20", "30"]
    assert sleep_calls == []
    # Reconnect relist ran with suppress_callbacks=False so Healthy -> Degraded fired anomaly_callback!
    anomaly_cb.assert_awaited_once()
    assert anomaly_cb.await_args.args[0] == _SVC_KEY
    assert anomaly_cb.await_args.args[1] == "argocd_health_degraded"
    assert broadcast_cb.await_count >= 3


@pytest.mark.asyncio
async def test_watch_loop_instant_eof_backs_off_and_long_stream_resets_delay(monkeypatch):
    """Instant empty EOF backs off exponentially; stream lasting >=30s resets retry_delay without sleep."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    now = [0.0]

    class _FakeClient:
        def __init__(self) -> None:
            self.list_calls = 0
            self.stream_calls = 0

        async def list_applications(self):
            self.list_calls += 1
            return [], "10"

        async def stream_applications(self, rv: str):
            self.stream_calls += 1
            if self.stream_calls == 4:
                now[0] += 35.0  # simulate long-lived idle stream (>=30s)
            elif self.stream_calls >= 5:
                obs._running = False
            if False:
                yield {}

    fake_client = _FakeClient()
    obs = ArgoCDObserver(bb, client=fake_client)
    obs._running = True
    sleep_calls: list[float] = []

    async def _spy_sleep(delay: float) -> None:
        sleep_calls.append(delay)

    monkeypatch.setattr("src.observers.argocd.time.monotonic", lambda: now[0])
    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", _spy_sleep)
    await obs._watch_loop()

    assert fake_client.list_calls == 5
    assert sleep_calls == [1, 2, 4]


# =========================================================================
# Test 13: Round-3 ai-review regressions (status recovery on reconnect)
# =========================================================================


@pytest.mark.asyncio
async def test_watch_loop_recovers_connected_on_http_200_reconnect(monkeypatch):
    """on_stream_connected callback recovers status='connected' and clears last_error on reconnect."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    app = _make_application(resources=[_deployment_resource(health_status="Healthy")], resource_version="1")

    class _FakeClient:
        def __init__(self) -> None:
            self.on_stream_connected = None
            self.list_calls = 0
            self.stream_calls = 0
            self.status_when_connected = None

        async def list_applications(self):
            self.list_calls += 1
            return [app], "10"

        async def stream_applications(self, rv: str):
            self.stream_calls += 1
            if self.stream_calls == 1:
                raise RuntimeError("transient disconnect")
            assert self.on_stream_connected is not None
            self.on_stream_connected()
            self.status_when_connected = obs.get_runtime_status()
            obs._running = False
            if False:
                yield {}

    client = _FakeClient()
    obs = ArgoCDObserver(bb, client=client)
    obs._running = True
    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", AsyncMock())

    await obs._watch_loop()

    assert client.list_calls == 2
    assert client.status_when_connected is not None
    assert client.status_when_connected.status == "connected"
    assert client.status_when_connected.last_error is None
    assert client.status_when_connected.last_sync_ts is not None
    assert client.status_when_connected.app_count == 1
    assert client.status_when_connected.service_count == 1


@pytest.mark.asyncio
async def test_watch_loop_recovers_connected_on_event_or_long_stream_without_hook(monkeypatch):
    """Mock clients without on_stream_connected still recover connected on event receipt or >=30s close."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    app = _make_application(resources=[_deployment_resource(health_status="Healthy")], resource_version="1")
    now = [0.0]

    class _NoHookClient:
        def __init__(self) -> None:
            self.stream_calls = 0

        async def list_applications(self):
            return [app], "10"

        async def stream_applications(self, rv: str):
            self.stream_calls += 1
            if self.stream_calls == 1:
                raise RuntimeError("blip1")
            if self.stream_calls == 2:
                yield {"type": "MODIFIED", "application": app}
                assert obs.get_runtime_status().status == "connected"
                assert obs.get_runtime_status().last_error is None
                return
            if self.stream_calls == 3:
                raise RuntimeError("blip2")
            if self.stream_calls == 4:
                now[0] += 31.0
                return
            obs._running = False
            if False:
                yield {}

    obs = ArgoCDObserver(bb, client=_NoHookClient())
    obs._running = True
    monkeypatch.setattr("src.observers.argocd.time.monotonic", lambda: now[0])
    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", AsyncMock())

    await obs._watch_loop()

    assert obs.get_runtime_status().status == "connected"
    assert obs.get_runtime_status().last_error is None
    assert obs.get_runtime_status().last_sync_ts is not None


# =========================================================================
# Test 14: Round-4 ai-review regressions (H1, M2, M10, M12, moved workload)
# =========================================================================


@pytest.mark.asyncio
async def test_watch_loop_reconnect_relists_detects_missed_deletion_and_fires_callbacks(monkeypatch):
    """H1: reconnect relists with suppress_callbacks=False, removes deleted app, and fires anomaly callback."""
    anomaly_cb = AsyncMock()
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())

    app_a_ok = _make_application(
        name="app-a",
        resources=[_deployment_resource(name="svc-a", health_status="Healthy")],
        resource_version="1",
    )
    app_b_ok = _make_application(
        name="app-b",
        resources=[_deployment_resource(name="svc-b", health_status="Healthy")],
        resource_version="1",
    )
    app_a_bad = _make_application(
        name="app-a",
        app_health="Degraded",
        resources=[_deployment_resource(name="svc-a", health_status="Degraded")],
        resource_version="2",
    )

    class _Client:
        def __init__(self) -> None:
            self.list_calls = 0

        async def list_applications(self):
            self.list_calls += 1
            if self.list_calls == 1:
                return [app_a_ok, app_b_ok], "10"
            return [app_a_bad], "20"

        async def stream_applications(self, rv: str):
            if rv == "10":
                raise RuntimeError("transient network drop")
            obs._running = False
            if False:
                yield {}

    obs = ArgoCDObserver(bb, anomaly_callback=anomaly_cb, client=_Client())
    obs._running = True
    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", AsyncMock())

    await obs._watch_loop()

    assert f"{_SLUG}/app-a" in obs._application_states
    assert f"{_SLUG}/app-b" not in obs._application_states
    bb.remove_service.assert_any_await(f"{_SLUG}/test-namespace/svc-b")
    anomaly_cb.assert_awaited_once()
    assert anomaly_cb.await_args.args[0] == f"{_SLUG}/test-namespace/svc-a"
    assert anomaly_cb.await_args.args[1] == "argocd_health_degraded"


@pytest.mark.asyncio
async def test_initial_sync_retains_services_for_listed_app_missing_health_or_raising():
    """M2: listed app temporarily lacking health/sync or raising during processing retains its prior services."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    app_ok = _make_application(
        name="flaky-app",
        resources=[_deployment_resource(name="flaky-svc", health_status="Healthy")],
    )
    app_no_health = _make_application(
        name="flaky-app",
        resources=[_deployment_resource(name="flaky-svc", health_status="Healthy")],
    )
    app_no_health["status"] = {}

    app_raise = _make_application(
        name="raise-app",
        resources=[_deployment_resource(name="raise-svc", health_status="Healthy")],
    )

    client = AsyncMock()
    client.list_applications = AsyncMock(return_value=([app_ok, app_raise], "1"))
    obs = ArgoCDObserver(bb, client=client)
    assert await obs._initial_sync(suppress_callbacks=True) is True

    # Relist: flaky-app lacks health/sync (returns None), raise-app raises transient Redis error
    orig_proc = obs._process_application

    async def _flaky_proc(app: dict, suppress_callbacks: bool = False):
        if (app.get("metadata") or {}).get("name") == "raise-app":
            raise RuntimeError("transient redis error")
        return await orig_proc(app, suppress_callbacks=suppress_callbacks)

    obs._process_application = _flaky_proc  # type: ignore[method-assign]
    client.list_applications = AsyncMock(return_value=([app_no_health, app_raise], "2"))
    assert await obs._initial_sync(suppress_callbacks=False) is True

    assert f"{_SLUG}/flaky-app" in obs._application_states
    assert f"{_SLUG}/raise-app" in obs._application_states
    bb.remove_service.assert_not_awaited()


@pytest.mark.asyncio
async def test_initial_sync_moved_workload_not_deleted_when_app_a_replaced_by_app_b():
    """Moved workload LOW: service moved from deleted app A to app B in the same relist is NOT deleted."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    shared_workload = _deployment_resource(name="shared-svc", health_status="Healthy")
    app_a = _make_application(name="app-a", resources=[shared_workload])
    app_b = _make_application(name="app-b", resources=[shared_workload])

    client = AsyncMock()
    client.list_applications = AsyncMock(return_value=([app_a], "1"))
    obs = ArgoCDObserver(bb, client=client)
    assert await obs._initial_sync(suppress_callbacks=True) is True

    client.list_applications = AsyncMock(return_value=([app_b], "2"))
    assert await obs._initial_sync(suppress_callbacks=False) is True

    assert f"{_SLUG}/app-a" not in obs._application_states
    assert f"{_SLUG}/app-b" in obs._application_states
    bb.remove_service.assert_not_awaited()


@pytest.mark.asyncio
async def test_watch_loop_consecutive_410_backs_off_after_first_immediate_relist(monkeypatch):
    """M10: 1st 410 relists immediately; consecutive 410s back off exponentially; event resets counter."""
    from src.observers.argocd_client import ArgoCDResourceVersionExpiredError

    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    app = _make_application(resources=[_deployment_resource(health_status="Healthy")], resource_version="1")
    sleep_calls: list[float] = []

    class _Client:
        def __init__(self) -> None:
            self.stream_calls = 0

        async def list_applications(self):
            return [app], str(self.stream_calls + 1)

        async def stream_applications(self, rv: str):
            self.stream_calls += 1
            if self.stream_calls in (1, 2, 3, 4):
                raise ArgoCDResourceVersionExpiredError()
            if self.stream_calls == 5:
                yield {"type": "MODIFIED", "application": app}
                return  # resets consecutive_410
            if self.stream_calls == 6:
                raise ArgoCDResourceVersionExpiredError()  # immediate relist again
            obs._running = False
            if False:
                yield {}

    async def _spy_sleep(delay: float) -> None:
        sleep_calls.append(delay)

    obs = ArgoCDObserver(bb, client=_Client())
    obs._running = True
    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", _spy_sleep)

    await obs._watch_loop()

    # Call 1: immediate (no sleep); Calls 2,3,4: sleep 1, 2, 4; Call 5: event resets; Call 6: immediate
    assert sleep_calls == [1, 2, 4]


@pytest.mark.asyncio
async def test_watch_loop_invokes_on_synced_callback_on_initial_and_reconnect_syncs(monkeypatch):
    """M12: on_synced_callback runs after initial sync AND after reconnect syncs."""
    bb = AsyncMock()
    bb.redis.smembers = AsyncMock(return_value=set())
    synced_cb = AsyncMock()

    class _Client:
        def __init__(self) -> None:
            self.calls = 0

        async def list_applications(self):
            self.calls += 1
            return [], str(self.calls)

        async def stream_applications(self, rv: str):
            if self.calls == 1:
                raise RuntimeError("drop")
            obs._running = False
            if False:
                yield {}

    obs = ArgoCDObserver(bb, client=_Client(), on_synced_callback=synced_cb)
    obs._running = True
    monkeypatch.setattr("src.observers.argocd.asyncio.sleep", AsyncMock())

    await obs._watch_loop()

    assert synced_cb.await_count == 2
