# BlackBoard/src/routes/argocd_instances.py
# @ai-rules:
# 1. [Security]: All 5 endpoints require require_platform_admin_if_enabled; SafeBaseModel extra="forbid"
#    blocks plaintext tokens; zero direct asyncpg calls or secret leakage in responses.
# 2. [Pattern]: G2/G3 -- PATCH enabled=false triggers manager.reload() (clear_suppressions=False);
#    DELETE triggers reload() (clear_suppressions=True); PG outage returns 503 on all 5 endpoints.
# 3. [Pattern]: When ARGOCD_OBSERVER_ENABLED=false (manager=None), GET returns runtime.status="stopped"
#    and POST /{slug}/test runs an ephemeral K8sArgoCDSecretResolver + ArgoCDRestClient closed in finally.
"""Admin REST API for managing multi-instance ArgoCD registry entries."""
from __future__ import annotations

import asyncio
from typing import Any, Literal, Optional
from typing_extensions import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BeforeValidator

from src.dependencies import get_argocd_manager, get_argocd_store
from src.iam.authz_privilege import require_platform_admin_if_enabled
from src.iam.binding_resolver import invalidate_binding_cache
from src.iam.models import IAMError, PrincipalContext
from src.iam.runtime import get_iam_cache
from src.observers.argocd_client import ArgoCDRestClient
from src.observers.argocd_manager import ArgoCDObserverManager
from src.observers.argocd_models import (
    ARGOCD_SLUG_RE,
    RFC1123_SECRET_NAME_RE,
    ArgoCDInstanceConfig,
    ArgoCDInstancePatch,
    ArgoCDInstanceRuntimeStatus,
    normalize_server_url,
)
from src.observers.argocd_secrets import K8sArgoCDSecretResolver
from src.observers.argocd_store import ArgoCDInstanceStorePort
from src.routes.iam_schemas import SafeBaseModel, raise_iam_http

router = APIRouter(prefix="/api/admin/argocd-instances", tags=["admin-argocd"])


def _validate_slug(v: Any) -> Any:
    if isinstance(v, str) and not ARGOCD_SLUG_RE.fullmatch(v):
        raise ValueError("Invalid ArgoCD instance slug")
    return v

def _validate_secret_name(v: Any) -> Any:
    if v is not None and isinstance(v, str) and not RFC1123_SECRET_NAME_RE.fullmatch(v):
        raise ValueError("Invalid RFC-1123 Kubernetes Secret name")
    return v

def _normalize_server_url(v: Any) -> Any:
    if v is not None and isinstance(v, str):
        return normalize_server_url(v)
    return v

ValidatedSlug = Annotated[str, BeforeValidator(_validate_slug)]
ValidatedSecret = Annotated[str, BeforeValidator(_validate_secret_name)]
ValidatedServerUrl = Annotated[str, BeforeValidator(_normalize_server_url)]


class ArgoCDInstanceCreateRequest(SafeBaseModel):
    """Create payload accepting K8s Secret pointer only (never plaintext tokens)."""

    slug: ValidatedSlug
    display_name: str = ""
    server_url: ValidatedServerUrl = ""
    secret_name: ValidatedSecret
    insecure_tls: bool = False
    access_mode: Literal["readonly", "readwrite"] = "readonly"
    enabled: bool = True
    alerting_enabled: bool = True
    app_namespace_filter: str = ""


class ArgoCDInstanceUpdateRequest(SafeBaseModel):
    """Partial update payload rejecting unknown or secret-bearing fields."""

    display_name: Optional[str] = None
    server_url: Optional[ValidatedServerUrl] = None
    secret_name: Optional[ValidatedSecret] = None
    insecure_tls: Optional[bool] = None
    access_mode: Optional[Literal["readonly", "readwrite"]] = None
    enabled: Optional[bool] = None
    alerting_enabled: Optional[bool] = None
    app_namespace_filter: Optional[str] = None


def _require_store(store: Optional[ArgoCDInstanceStorePort]) -> ArgoCDInstanceStorePort:
    if store is None:
        raise HTTPException(status_code=503, detail="argocd_store_unavailable")
    return store


def _serialize_runtime(
    rt: Optional[ArgoCDInstanceRuntimeStatus],
    *,
    manager_present: bool,
) -> dict[str, Any]:
    if not manager_present:
        return {
            "status": "stopped",
            "last_sync_ts": None,
            "app_count": 0,
            "service_count": 0,
            "last_error": None,
        }
    if rt is None:
        return {
            "status": "starting",
            "last_sync_ts": None,
            "app_count": 0,
            "service_count": 0,
            "last_error": None,
        }
    return {
        "status": rt.status,
        "last_sync_ts": rt.last_sync_ts,
        "app_count": rt.app_count,
        "service_count": rt.service_count,
        "last_error": rt.last_error,
    }


def _serialize_instance(
    cfg: ArgoCDInstanceConfig,
    rt: Optional[ArgoCDInstanceRuntimeStatus],
    *,
    manager_present: bool,
) -> dict[str, Any]:
    data = cfg.model_dump(mode="json")
    data["runtime"] = _serialize_runtime(rt, manager_present=manager_present)
    return data


@router.get("")
async def list_argocd_instances(
    _principal: PrincipalContext = Depends(require_platform_admin_if_enabled),
    store: Optional[ArgoCDInstanceStorePort] = Depends(get_argocd_store),
    manager: Optional[ArgoCDObserverManager] = Depends(get_argocd_manager),
) -> list[dict[str, Any]]:
    """List registered ArgoCD instances with nested live runtime telemetry."""
    active_store = _require_store(store)
    try:
        instances = await active_store.list_instances()
    except IAMError as exc:
        raise_iam_http(exc)
    statuses = manager.get_runtime_statuses() if manager is not None else {}
    return [
        _serialize_instance(cfg, statuses.get(cfg.slug), manager_present=(manager is not None))
        for cfg in instances
    ]


@router.post("", status_code=201)
async def create_argocd_instance(
    body: ArgoCDInstanceCreateRequest,
    principal: PrincipalContext = Depends(require_platform_admin_if_enabled),
    store: Optional[ArgoCDInstanceStorePort] = Depends(get_argocd_store),
    manager: Optional[ArgoCDObserverManager] = Depends(get_argocd_manager),
) -> dict[str, Any]:
    """Register a new ArgoCD instance and reload supervised observers."""
    active_store = _require_store(store)
    cfg = ArgoCDInstanceConfig(**body.model_dump())
    try:
        created = await active_store.create_instance(cfg, actor_email=principal.email or "system")
    except IAMError as exc:
        raise_iam_http(exc)
    if manager is not None:
        await manager.reload()
    statuses = manager.get_runtime_statuses() if manager is not None else {}
    return _serialize_instance(created, statuses.get(created.slug), manager_present=(manager is not None))


@router.patch("/{slug}")
async def update_argocd_instance(
    slug: str,
    body: ArgoCDInstanceUpdateRequest,
    principal: PrincipalContext = Depends(require_platform_admin_if_enabled),
    store: Optional[ArgoCDInstanceStorePort] = Depends(get_argocd_store),
    manager: Optional[ArgoCDObserverManager] = Depends(get_argocd_manager),
) -> dict[str, Any]:
    """Update an ArgoCD instance; enabled=false triggers supervisor purge preserving suppressions."""
    active_store = _require_store(store)
    patch = ArgoCDInstancePatch(**body.model_dump(exclude_none=True))
    try:
        updated = await active_store.update_instance(slug, patch, actor_email=principal.email or "system")
    except IAMError as exc:
        raise_iam_http(exc)
    if manager is not None:
        await manager.reload()
    statuses = manager.get_runtime_statuses() if manager is not None else {}
    return _serialize_instance(updated, statuses.get(slug), manager_present=(manager is not None))


@router.delete("/{slug}")
async def delete_argocd_instance(
    slug: str,
    principal: PrincipalContext = Depends(require_platform_admin_if_enabled),
    store: Optional[ArgoCDInstanceStorePort] = Depends(get_argocd_store),
    manager: Optional[ArgoCDObserverManager] = Depends(get_argocd_manager),
) -> dict[str, Any]:
    """Delete an ArgoCD instance; supervisor stops observer and purges topology + suppressions."""
    active_store = _require_store(store)
    try:
        await active_store.delete_instance(slug, actor_email=principal.email or "system")
    except IAMError as exc:
        raise_iam_http(exc)
    invalidate_binding_cache()
    if (cache := get_iam_cache()) is not None:
        await cache.invalidate_global()
    if manager is not None:
        await manager.reload()
    return {"status": "deleted", "deleted": slug}


@router.post("/{slug}/test")
async def test_argocd_instance(
    slug: str,
    principal: PrincipalContext = Depends(require_platform_admin_if_enabled),
    store: Optional[ArgoCDInstanceStorePort] = Depends(get_argocd_store),
    manager: Optional[ArgoCDObserverManager] = Depends(get_argocd_manager),
) -> dict[str, Any]:
    """Probe ArgoCD connectivity/auth for one registered instance and audit outcome class."""
    active_store = _require_store(store)
    try:
        cfg = await active_store.get_instance(slug)
    except IAMError as exc:
        raise_iam_http(exc)
    if cfg is None:
        raise HTTPException(status_code=404, detail=f"ArgoCD instance not found: {slug}")

    if manager is not None:
        try:
            result = await manager.test_instance(slug)
        except IAMError as exc:
            raise_iam_http(exc)
    else:
        resolver = K8sArgoCDSecretResolver()
        client = ArgoCDRestClient(cfg, lambda: resolver.resolve(cfg.secret_name, slug=cfg.slug))
        try:
            result = await client.test_connection()
        finally:
            close_task = asyncio.create_task(client.aclose())
            close_task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
            try:
                await asyncio.shield(close_task)
            except Exception:
                pass

    outcome_class = "ok" if result.get("ok") else str(result.get("error") or "error")
    try:
        await active_store.record_test_audit(slug, principal.email or "system", outcome_class)
    except IAMError as exc:
        raise_iam_http(exc)
    return result
