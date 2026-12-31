# BlackBoard/src/observers/argocd.py
# @ai-rules:
# 1. [Pattern]: Pure REST/Stream ArgoCD Application observer (zero kubernetes imports).
# 2. [Constraint]: AIR GAP -- lives in src/observers/, not src/agents/. No agent-side imports.
# 3. [Pattern]: Uniform {slug}/... Redis keys via build_app_key / build_service_key; validate all
#    remote segments upfront via validate_argocd_segment() (F-3).
# 4. [Pattern]: G7 empty-relist guard checks RAW UNFILTERED items BEFORE G8 dual namespace filter
#    (metadata.namespace OR spec.destination.namespace).
# 5. [Constraint]: Callbacks are async -- never raise into the watch loop. Wrap in try/except.
# 6. [Pattern]: alerting_enabled=False suppresses anomaly_callback only; topology writes, PR-0
#    health recovery clearing, and decoupled sync recovery_callback remain active.
# 7. [Pattern]: darwin:argocd_app_sync:{app_key} and darwin:argocd_app:{app_key} always persist
#    argocd_instance unconditionally (even when suppress_callbacks=True).
"""
Pure REST/Stream ArgoCD Application Observer.

Consumes ArgoCDRestClient.list_applications() and stream_applications() for a
single registered ArgoCD instance. Each Application explodes into N Darwin
services ({slug}/{svc_ns}/{mapped_name}), and per-resource health/sync drives
Aligner escalation deterministically.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import TYPE_CHECKING, Any, Awaitable, Callable, Optional

from src.observers.argocd_client import (
    ArgoCDClientError,
    ArgoCDResourceVersionExpiredError,
    ArgoCDRestClient,
)
from src.observers.argocd_models import (
    MAX_ARGOCD_KEY_LENGTH,
    PRIMARY_ARGOCD_SLUG,
    ArgoCDInstanceConfig,
    ArgoCDInstanceRuntimeStatus,
    build_app_key,
    build_service_key,
)

if TYPE_CHECKING:
    from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)

ARGOCD_OBSERVER_ENABLED = os.getenv("ARGOCD_OBSERVER_ENABLED", "false").lower() == "true"

_WORKLOAD_KINDS = frozenset({"Deployment", "StatefulSet", "DaemonSet", "CronJob", "Job"})
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


def _sanitize_remote_str(value: Any, max_len: int = 512) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = _CONTROL_CHAR_RE.sub("", value).strip()
    return cleaned[:max_len]


def _safe_error_reason(exc: BaseException) -> str:
    if isinstance(exc, ArgoCDClientError):
        return exc.reason.value
    return type(exc).__name__


def _load_name_mapping() -> dict[str, str]:
    """Parse ARGOCD_NAME_MAPPING (JSON string) into a raw-resource-name -> service-name dict."""
    raw = os.getenv("ARGOCD_NAME_MAPPING", "")
    if not raw:
        return {}
    try:
        mapping = json.loads(raw)
        return mapping if isinstance(mapping, dict) else {}
    except (json.JSONDecodeError, TypeError):
        logger.warning("ARGOCD_NAME_MAPPING is not valid JSON -- ignoring")
        return {}


def _extract_app_source(spec: dict[str, Any]) -> dict[str, Any]:
    """Resolve the primary GitOps/chart source from spec.source or spec.sources[]."""
    source = spec.get("source")
    if isinstance(source, dict) and source:
        return source
    sources = spec.get("sources")
    if isinstance(sources, list):
        for src in sources:
            if isinstance(src, dict) and (src.get("path") or src.get("chart")):
                return src
        for src in sources:
            if isinstance(src, dict) and src.get("repoURL") and not src.get("ref"):
                return src
    return {}


def _parse_namespace_filter(raw: str) -> frozenset[str]:
    if not raw:
        return frozenset()
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


class ArgoCDObserver:
    """Observes one ArgoCD instance via REST/Stream API and updates Blackboard topology."""

    def __init__(
        self,
        blackboard: "BlackboardState",
        anomaly_callback: Optional[Callable[..., Awaitable[None]]] = None,
        recovery_callback: Optional[Callable[..., Awaitable[None]]] = None,
        broadcast_callback: Optional[Callable[..., Awaitable[None]]] = None,
        *,
        instance_config: Optional[ArgoCDInstanceConfig] = None,
        client: Optional[ArgoCDRestClient] = None,
        on_synced_callback: Optional[Callable[[], Awaitable[None]]] = None,
    ):
        self.blackboard = blackboard
        self.anomaly_callback = anomaly_callback
        self.recovery_callback = recovery_callback
        self.broadcast_callback = broadcast_callback
        self._name_mapping = _load_name_mapping()

        self._instance_config = instance_config
        self._instance_slug = instance_config.slug if instance_config is not None else PRIMARY_ARGOCD_SLUG
        self._alerting_enabled = instance_config.alerting_enabled if instance_config is not None else True
        self._app_namespace_filter = (
            _parse_namespace_filter(instance_config.app_namespace_filter)
            if instance_config is not None
            else frozenset()
        )
        self._client: Any = client
        self._on_synced_callback = on_synced_callback
        if self._client is not None and hasattr(self._client, "on_stream_connected"):
            self._client.on_stream_connected = self._mark_connected

        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._resource_version: str = ""
        self._has_synced: bool = False
        self._runtime_status = ArgoCDInstanceRuntimeStatus(status="starting")

        # app_key ("{slug}/{name}" or "{slug}/{app_ns}/{name}") -> state dict
        self._application_states: dict[str, dict] = {}
        # Services observed Degraded/Missing so Degraded -> Progressing -> Healthy still recovers.
        self._unhealthy_services: set[str] = set()

    def get_runtime_status(self) -> ArgoCDInstanceRuntimeStatus:
        """Return a snapshot copy of this observer's runtime status."""
        return self._runtime_status.model_copy()

    def _mark_connected(self) -> None:
        """Recover connected status and clear last_error once streaming resumes."""
        if self._runtime_status.status != "connected" or self._runtime_status.last_error is not None:
            svc_count = sum(len(s.get("resource_health", {})) for s in self._application_states.values())
            self._runtime_status = self._runtime_status.model_copy(
                update={
                    "status": "connected",
                    "last_error": None,
                    "app_count": len(self._application_states),
                    "service_count": svc_count,
                }
            )

    def get_degraded_applications(self) -> list[dict]:
        """Return current non-Healthy application snapshots for dashboard broadcast."""
        return [
            {
                "argocd_app": key,
                "argocd_instance": self._instance_slug,
                "namespace": state.get("namespace", ""),
                "health": state.get("health", ""),
            }
            for key, state in self._application_states.items()
            if state.get("health") not in ("Healthy", None)
        ]

    async def start(self) -> None:
        if self._running:
            logger.warning("ArgoCDObserver[%s] already running", self._instance_slug)
            return
        if self._client is None:
            self._runtime_status = self._runtime_status.model_copy(
                update={"status": "error", "last_error": "missing_client"}
            )
            logger.warning("ArgoCDObserver[%s] disabled: REST client not configured", self._instance_slug)
            return
        self._running = True
        self._task = asyncio.create_task(self._watch_loop())
        logger.info("ArgoCDObserver[%s] started", self._instance_slug)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("ArgoCDObserver[%s] stopped", self._instance_slug)

    async def _fire_broadcast(self) -> None:
        if self.broadcast_callback:
            try:
                await self.broadcast_callback()
            except Exception as e:
                logger.error("ArgoCDObserver[%s] broadcast_callback error: %s", self._instance_slug, e)

    def _build_app_key_from_doc(self, app: dict) -> Optional[str]:
        """Extract and validate the canonical app_key from an Application dict, or None if invalid."""
        meta = app.get("metadata") or {}
        app_ns = meta.get("namespace", "")
        app_name = meta.get("name", "")
        if not app_name:
            return None
        status = app.get("status") or {}
        controller_ns = status.get("controllerNamespace") or ""
        try:
            return build_app_key(self._instance_slug, app_ns, app_name, controller_ns)
        except ValueError:
            return None

    def _matches_namespace_filter(self, app: dict) -> bool:
        """Match G8 dual namespace filter against metadata.namespace OR spec.destination.namespace."""
        if not self._app_namespace_filter:
            return True
        meta_ns = (app.get("metadata") or {}).get("namespace") or ""
        dest_ns = ((app.get("spec") or {}).get("destination") or {}).get("namespace") or ""
        return meta_ns in self._app_namespace_filter or dest_ns in self._app_namespace_filter

    async def _redis_has_instance_topology(self) -> bool:
        """Check whether Redis already holds services or apps for this instance (post-restart G7)."""
        prefix = f"{self._instance_slug}/"
        for set_key in ("darwin:services", "darwin:argocd_apps"):
            try:
                members = await self.blackboard.redis.smembers(set_key)
            except Exception as exc:
                logger.debug(
                    "ArgoCDObserver[%s] empty-relist topology check skipped for %s (%s)",
                    self._instance_slug,
                    set_key,
                    type(exc).__name__,
                )
                continue
            if not isinstance(members, (set, list, tuple, frozenset)):
                continue
            for raw in members:
                name = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                if name.startswith(prefix):
                    return True
        return False

    async def _initial_sync(self, *, suppress_callbacks: bool = True) -> bool:
        """List all Applications via REST, apply G7/G8 guards, and reconcile instance-scoped orphans."""
        if self._client is None:
            return False
        try:
            raw_items, new_rv = await self._client.list_applications()
            items = raw_items if isinstance(raw_items, list) else []
            prev_apps = dict(self._application_states)

            # G7: empty-relist guard evaluated on RAW UNFILTERED items BEFORE G8 filter
            if len(items) == 0:
                has_existing_topology = len(prev_apps) > 0
                if not has_existing_topology:
                    has_existing_topology = await self._redis_has_instance_topology()
                if has_existing_topology:
                    logger.warning(
                        "ArgoCDObserver[%s]: unexpected empty relist (prev_apps=%d) -- retaining topology",
                        self._instance_slug,
                        len(prev_apps),
                    )
                    self._runtime_status = self._runtime_status.model_copy(
                        update={"status": "degraded", "last_error": "empty_relist"}
                    )
                    return False

            seen_app_keys: set[str] = set()
            seen_services: set[str] = set()
            for app in items:
                if not isinstance(app, dict):
                    continue
                if not self._matches_namespace_filter(app):
                    continue
                candidate_key = self._build_app_key_from_doc(app)
                if candidate_key:
                    seen_app_keys.add(candidate_key)
                try:
                    processed_key = await self._process_application(
                        app, suppress_callbacks=suppress_callbacks
                    )
                    if processed_key:
                        seen_app_keys.add(processed_key)
                        state = self._application_states.get(processed_key)
                        if state:
                            seen_services.update(state.get("resource_health", {}).keys())
                    elif candidate_key and candidate_key in prev_apps:
                        seen_services.update(
                            prev_apps[candidate_key].get("resource_health", {}).keys()
                        )
                except Exception as app_err:
                    if candidate_key and candidate_key in prev_apps:
                        seen_services.update(
                            prev_apps[candidate_key].get("resource_health", {}).keys()
                        )
                    logger.warning(
                        "ArgoCDObserver[%s]: skipping malformed Application during sync (%s)",
                        self._instance_slug,
                        type(app_err).__name__,
                    )

            await self._reconcile_orphans(prev_apps, seen_app_keys, seen_services)
            self._resource_version = str(new_rv or "")
            svc_count = sum(len(s.get("resource_health", {})) for s in self._application_states.values())
            self._runtime_status = ArgoCDInstanceRuntimeStatus(
                status="connected",
                last_sync_ts=time.time(),
                app_count=len(self._application_states),
                service_count=svc_count,
                last_error=None,
            )
            self._has_synced = True
            logger.info(
                "ArgoCDObserver[%s] initial sync: rv=%s, apps=%d, services=%d",
                self._instance_slug,
                self._resource_version,
                len(self._application_states),
                svc_count,
            )
            return True
        except Exception as exc:
            reason = _safe_error_reason(exc)
            self._runtime_status = self._runtime_status.model_copy(
                update={"status": "degraded", "last_error": reason}
            )
            logger.warning(
                "ArgoCDObserver[%s] initial sync failed (previous state preserved): %s",
                self._instance_slug,
                reason,
            )
            return False

    async def _reconcile_orphans(
        self,
        prev_apps: dict[str, dict],
        seen_app_keys: set[str],
        seen_services: set[str],
    ) -> None:
        """Remove apps and services owned by THIS instance that disappeared in a full relist."""
        prefix = f"{self._instance_slug}/"
        orphan_apps = set(prev_apps.keys()) - seen_app_keys
        orphan_services: set[str] = set()
        for app_key in orphan_apps:
            prev_state = self._application_states.pop(app_key, None) or prev_apps.get(app_key, {})
            orphan_services.update(prev_state.get("resource_health", {}).keys())
            try:
                await self.blackboard.redis.srem("darwin:argocd_apps", app_key)
                await self.blackboard.redis.delete(f"darwin:argocd_app:{app_key}")
                await self.blackboard.redis.delete(f"darwin:argocd_app_sync:{app_key}")
                await self.blackboard.remove_aligner_pending(f"{app_key}|sync")
            except Exception as exc:
                logger.warning("ArgoCDObserver[%s] orphan app cleanup failed (%s)", self._instance_slug, type(exc).__name__)

        for app_key in seen_app_keys:
            if app_key in prev_apps:
                prev_svcs = set(prev_apps[app_key].get("resource_health", {}).keys())
                orphan_services.update(prev_svcs - seen_services)

        # Also clean post-restart Redis orphans scoped strictly to this instance prefix
        try:
            raw_svcs = await self.blackboard.redis.smembers("darwin:services")
            if isinstance(raw_svcs, (set, list, tuple, frozenset)):
                for raw in raw_svcs:
                    svc_name = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                    if svc_name.startswith(prefix) and svc_name not in seen_services:
                        orphan_services.add(svc_name)
        except Exception as exc:
            logger.debug("ArgoCDObserver[%s] orphan service scan skipped (%s)", self._instance_slug, type(exc).__name__)

        orphan_services -= seen_services
        for svc_name in orphan_services:
            self._unhealthy_services.discard(svc_name)
            try:
                await self.blackboard.remove_service(svc_name)
            except Exception as exc:
                logger.warning("ArgoCDObserver[%s] orphan service remove failed (%s)", self._instance_slug, type(exc).__name__)

    async def _watch_loop(self) -> None:
        retry_delay = 1
        consecutive_410 = 0
        while self._running:
            try:
                synced = await self._initial_sync(suppress_callbacks=not self._has_synced)
                if not synced:
                    if not self._running:
                        break
                    try:
                        await asyncio.sleep(retry_delay)
                    except asyncio.CancelledError:
                        break
                    retry_delay = min(retry_delay * 2, 30)
                    continue
                if self._on_synced_callback is not None:
                    try:
                        await self._on_synced_callback()
                    except Exception as exc:
                        logger.warning(
                            "ArgoCDObserver[%s] on_synced_callback error (%s)",
                            self._instance_slug,
                            type(exc).__name__,
                        )
                await self._fire_broadcast()

                stream_started = time.monotonic()
                received_event = False
                async for event in self._client.stream_applications(self._resource_version):
                    if not self._running:
                        break
                    if not isinstance(event, dict):
                        continue
                    self._mark_connected()
                    received_event = True
                    consecutive_410 = 0
                    retry_delay = 1
                    event_type = event.get("type", "")
                    obj = event.get("application") or event.get("object") or {}
                    if not isinstance(obj, dict):
                        continue
                    rv = (obj.get("metadata") or {}).get("resourceVersion", "")
                    if rv:
                        self._resource_version = str(rv)
                    if not self._matches_namespace_filter(obj):
                        continue
                    if event_type in ("ADDED", "MODIFIED"):
                        await self._process_application(obj)
                    elif event_type == "DELETED":
                        await self._process_deleted(obj)
                if not self._running:
                    break
                if received_event or (time.monotonic() - stream_started >= 30.0):
                    self._mark_connected()
                    consecutive_410 = 0
                    retry_delay = 1
                    continue
            except ArgoCDResourceVersionExpiredError:
                logger.warning("ArgoCDObserver[%s] stream resourceVersion expired -- re-listing", self._instance_slug)
                self._resource_version = ""
                consecutive_410 += 1
                if consecutive_410 == 1:
                    retry_delay = 1
                    continue
            except asyncio.CancelledError:
                break
            except Exception as exc:
                reason = _safe_error_reason(exc)
                self._runtime_status = self._runtime_status.model_copy(
                    update={"status": "degraded", "last_error": reason}
                )
                logger.warning("ArgoCDObserver[%s] stream error: %s", self._instance_slug, reason)

            if not self._running:
                break
            try:
                await asyncio.sleep(retry_delay)
            except asyncio.CancelledError:
                break
            retry_delay = min(retry_delay * 2, 30)

    async def _process_application(self, app: dict, suppress_callbacks: bool = False) -> Optional[str]:
        """Validate identifiers, extract workload resources, persist state, and fire callbacks."""
        if not self._matches_namespace_filter(app):
            return None

        meta = app.get("metadata") or {}
        app_ns = meta.get("namespace", "")
        app_name = meta.get("name", "")
        if not app_name:
            return None

        status = app.get("status") or {}
        app_key = self._build_app_key_from_doc(app)
        if not app_key:
            logger.warning(
                "ArgoCDObserver[%s]: skipping Application with invalid identifier segment",
                self._instance_slug,
            )
            return None

        health = status.get("health") or {}
        sync = status.get("sync") or {}
        app_health = health.get("status")
        app_sync = sync.get("status")
        if not app_health or not app_sync:
            return None

        resources = status.get("resources") or []
        workloads = [r for r in resources if isinstance(r, dict) and r.get("kind") in _WORKLOAD_KINDS]

        # Validate all workload resource segments upfront (F-3) before mutating state
        validated_workloads: list[tuple[dict, str, str, str]] = []
        for r in workloads:
            raw_name = r.get("name", "")
            if not raw_name:
                continue
            svc_ns = r.get("namespace") or app_ns
            mapped_name = self._name_mapping.get(raw_name, raw_name)
            try:
                service_name = build_service_key(self._instance_slug, svc_ns, mapped_name)
            except ValueError:
                logger.warning(
                    "ArgoCDObserver[%s]: skipping Application due to invalid workload identifier segment",
                    self._instance_slug,
                )
                return None
            validated_workloads.append((r, service_name, svc_ns, mapped_name))

        spec = app.get("spec") or {}
        automated = "automated" in (spec.get("syncPolicy") or {})

        source = _extract_app_source(spec)
        gitops_repo_url = _sanitize_remote_str(source.get("repoURL") or "", 512)
        gitops_config_path = _sanitize_remote_str(source.get("path") or "", 512)
        images = (status.get("summary") or {}).get("images") or []
        version = _sanitize_remote_str(self._first_image_tag(images), 256) or "unknown"

        fingerprint = frozenset(
            (r.get("name", ""), (r.get("health") or {}).get("status", ""), r.get("status", ""))
            for r, _svc, _ns, _m in validated_workloads
        )

        prev = self._application_states.get(app_key, {})
        prev_fingerprint = prev.get("fingerprint")
        prev_resource_health: dict[str, str] = prev.get("resource_health", {})
        prev_app_sync = prev.get("sync")
        is_new_app = app_key not in self._application_states

        last_operations = self._extract_last_operations(status)

        now_str = str(time.time())
        if not validated_workloads:
            await self.blackboard.redis.sadd("darwin:argocd_apps", app_key)
            await self.blackboard.redis.hset(
                f"darwin:argocd_app:{app_key}",
                mapping={
                    "name": app_name,
                    "health": app_health,
                    "sync_status": app_sync,
                    "namespace": app_ns,
                    "argocd_instance": self._instance_slug,
                    "last_seen": now_str,
                },
            )
            if prev_resource_health:
                for svc_name in prev_resource_health:
                    try:
                        await self.blackboard.remove_service(svc_name)
                    except Exception as e:
                        logger.warning("ArgoCDObserver[%s]: failed removing transitioned service %s: %s", self._instance_slug, svc_name, e)
        else:
            await self.blackboard.redis.srem("darwin:argocd_apps", app_key)
            await self.blackboard.redis.delete(f"darwin:argocd_app:{app_key}")

        if is_new_app or fingerprint != prev_fingerprint:
            resource_health = await self._extract_and_update(
                app_key,
                app_ns,
                validated_workloads,
                prev_resource_health,
                last_operations,
                suppress_callbacks,
                version,
                gitops_repo_url,
                gitops_config_path,
            )
            removed_services = set(prev_resource_health.keys()) - set(resource_health.keys())
            for svc_name in removed_services:
                try:
                    await self.blackboard.remove_service(svc_name)
                except Exception as e:
                    logger.warning("ArgoCDObserver[%s]: failed removing orphaned service %s: %s", self._instance_slug, svc_name, e)
        else:
            resource_health = prev_resource_health
            await self._touch_last_seen(resource_health)

        # Decouple sync recovery_callback from alerting_enabled / anomaly_callback
        if automated and not suppress_callbacks:
            try:
                if app_sync != "Synced":
                    if self._alerting_enabled and self.anomaly_callback:
                        display_text = (
                            f"ArgoCD sync: {prev_app_sync or 'unknown'} -> {app_sync} for {app_key} "
                            f"(out of sync, auto-sync enabled)"
                        )
                        await self.anomaly_callback(
                            app_key,
                            "argocd_sync_drift",
                            {
                                "display_text": display_text,
                                "severity": "warning",
                                "domain": "clear",
                                "argocd_app": app_key,
                                "argocd_instance": self._instance_slug,
                                "namespace": app_ns,
                                "subject_type": "system",
                            },
                        )
                elif app_sync == "Synced" and prev_app_sync and prev_app_sync != "Synced":
                    if self.recovery_callback:
                        await self.recovery_callback(app_key, "", "sync")
            except Exception as e:
                logger.error("ArgoCDObserver[%s] sync callback error for %s: %s", self._instance_slug, app_key, e)

        # Persist app-level sync_status + argocd_instance unconditionally (even when suppress_callbacks=True)
        try:
            await self.blackboard.redis.hset(
                f"darwin:argocd_app_sync:{app_key}",
                mapping={
                    "sync_status": app_sync,
                    "argocd_instance": self._instance_slug,
                },
            )
        except Exception as e:
            logger.debug("ArgoCDObserver[%s] app sync persist failed for %s: %s", self._instance_slug, app_key, e)

        self._application_states[app_key] = {
            "fingerprint": fingerprint,
            "resource_health": resource_health,
            "sync": app_sync,
            "health": app_health,
            "automated": automated,
            "namespace": app_ns,
        }

        if not suppress_callbacks:
            await self._fire_broadcast()
        return app_key

    async def _extract_and_update(
        self,
        app_key: str,
        app_ns: str,
        validated_workloads: list[tuple[dict, str, str, str]],
        prev_resource_health: dict[str, str],
        last_operations: list[dict],
        suppress_callbacks: bool,
        version: str,
        gitops_repo_url: str,
        gitops_config_path: str,
    ) -> dict[str, str]:
        """Write workload service state and fire per-service health callbacks preserving PR-0 invariants."""
        del app_ns
        resource_health: dict[str, str] = {}
        for resource, service_name, svc_ns, _mapped_name in validated_workloads:
            r_health = (resource.get("health") or {}).get("status") or "Unknown"
            r_sync = resource.get("status") or "Unknown"
            resource_health[service_name] = r_health

            try:
                await self.blackboard.add_service(service_name)
                await self.blackboard.update_service_argocd_status(
                    name=service_name,
                    health_status=r_health,
                    sync_status=r_sync,
                    argocd_app=app_key,
                    namespace=svc_ns,
                    last_operations=last_operations,
                    argocd_instance=self._instance_slug,
                )
                await self.blackboard.update_service_discovery(
                    name=service_name,
                    version=version,
                    gitops_repo_url=gitops_repo_url or None,
                    gitops_config_path=gitops_config_path or None,
                )
            except Exception as e:
                logger.error("ArgoCDObserver[%s] failed to update service %s: %s", self._instance_slug, service_name, e)

            old_health = prev_resource_health.get(service_name)
            if r_health in ("Degraded", "Missing"):
                self._unhealthy_services.add(service_name)
            elif r_health == "Healthy":
                was_unhealthy = (
                    old_health in ("Degraded", "Missing")
                    or service_name in self._unhealthy_services
                )
                self._unhealthy_services.discard(service_name)
                if suppress_callbacks:
                    try:
                        supp = await self.blackboard.get_incident_suppression(service_name, scope="health")
                        flag = await self.blackboard.get_escalation_flag(service_name, scope="health")
                        if (isinstance(supp, str) and bool(supp)) or (isinstance(flag, str) and bool(flag)):
                            await self.blackboard.clear_escalation_flag(service_name, scope="health")
                        else:
                            await self.blackboard.clear_incident_suppression(service_name, scope="health")
                    except Exception as exc:
                        logger.warning(
                            "ArgoCDObserver[%s] failed to reconcile health suppression for %s (%s)",
                            self._instance_slug,
                            service_name,
                            type(exc).__name__,
                        )
                elif old_health is not None and old_health != r_health:
                    if not was_unhealthy and old_health == "Progressing":
                        try:
                            supp = await self.blackboard.get_incident_suppression(service_name, scope="health")
                            flag = await self.blackboard.get_escalation_flag(service_name, scope="health")
                            was_unhealthy = (isinstance(supp, str) and bool(supp)) or (isinstance(flag, str) and bool(flag))
                        except Exception:
                            was_unhealthy = False
                        if not was_unhealthy:
                            try:
                                await self.blackboard.clear_incident_suppression(service_name, scope="health")
                            except Exception as exc:
                                logger.warning(
                                    "ArgoCDObserver[%s] failed to clear stale health binding for %s (%s)",
                                    self._instance_slug,
                                    service_name,
                                    type(exc).__name__,
                                )
                    if was_unhealthy and self.recovery_callback:
                        recovery_msg = f"ArgoCD health recovered: {old_health} -> {r_health} for {service_name}"
                        try:
                            await self.recovery_callback(service_name, recovery_msg, "health")
                        except Exception as e:
                            logger.error("ArgoCDObserver[%s] recovery_callback error for %s: %s", self._instance_slug, service_name, e)
            if (
                not suppress_callbacks
                and self._alerting_enabled
                and old_health is not None
                and old_health != r_health
                and r_health in ("Degraded", "Missing")
                and old_health not in ("Degraded", "Missing")
                and self.anomaly_callback
            ):
                severity = "critical" if r_health == "Degraded" else "warning"
                display_text = (
                    f"ArgoCD health: {old_health} -> {r_health} "
                    f"(service={service_name}, namespace={svc_ns}, app={app_key})"
                )
                try:
                    anomaly_type = "argocd_health_degraded" if r_health == "Degraded" else "argocd_health_missing"
                    await self.anomaly_callback(
                        service_name,
                        anomaly_type,
                        {
                            "display_text": display_text,
                            "severity": severity,
                            "domain": "complicated",
                            "argocd_app": app_key,
                            "argocd_instance": self._instance_slug,
                            "namespace": svc_ns,
                            "subject_type": "service",
                        },
                    )
                except Exception as e:
                    logger.error("ArgoCDObserver[%s] anomaly_callback error for %s: %s", self._instance_slug, service_name, e)
        return resource_health

    async def _touch_last_seen(self, resource_health: dict[str, str]) -> None:
        """Cheap last_seen refresh for unchanged Applications -- avoids full re-extraction."""
        now_str = str(time.time())
        for service_name in resource_health:
            try:
                await self.blackboard.redis.hset(f"darwin:service:{service_name}", "last_seen", now_str)
            except Exception as e:
                logger.debug("ArgoCDObserver[%s] last_seen touch failed for %s: %s", self._instance_slug, service_name, e)

    async def _process_deleted(self, app: dict) -> None:
        """Application removed from cluster -- clean up topology and config-only app entries."""
        meta = app.get("metadata") or {}
        app_ns = meta.get("namespace", "")
        app_name = meta.get("name", "")
        if not app_name:
            return
        status = app.get("status") or {}
        controller_ns = status.get("controllerNamespace") or ""
        try:
            app_key = build_app_key(self._instance_slug, app_ns, app_name, controller_ns)
        except ValueError:
            logger.warning(
                "ArgoCDObserver[%s]: skipping deleted Application with invalid identifier segment",
                self._instance_slug,
            )
            return

        candidate_keys = [app_key]
        if not controller_ns and app_ns:
            alt_key = f"{self._instance_slug}/{app_ns}/{app_name}"
            if len(alt_key) <= MAX_ARGOCD_KEY_LENGTH and alt_key not in candidate_keys:
                candidate_keys.append(alt_key)

        resolved_key = next((k for k in candidate_keys if k in self._application_states), app_key)
        prev = self._application_states.pop(resolved_key, None)

        await self.blackboard.redis.srem("darwin:argocd_apps", resolved_key)
        await self.blackboard.redis.delete(f"darwin:argocd_app:{resolved_key}")
        await self.blackboard.redis.delete(f"darwin:argocd_app_sync:{resolved_key}")
        await self.blackboard.remove_aligner_pending(f"{resolved_key}|sync")

        if not prev:
            return
        for service_name in prev.get("resource_health", {}):
            self._unhealthy_services.discard(service_name)
            try:
                await self.blackboard.remove_service(service_name)
            except Exception as e:
                logger.error("ArgoCDObserver[%s] remove_service failed for %s: %s", self._instance_slug, service_name, e)
        logger.info(
            "ArgoCDObserver[%s]: Application %s deleted, removed %d services",
            self._instance_slug,
            resolved_key,
            len(prev.get("resource_health", {})),
        )
        await self._fire_broadcast()

    @staticmethod
    def _first_image_tag(images: list[str]) -> str:
        """Extract the tag from the first status.summary.images[] entry."""
        if not images:
            return "unknown"
        first = images[0]
        if "@" in first:
            return first.rsplit("@", 1)[-1]
        if ":" in first:
            candidate = first.rsplit(":", 1)[-1]
            if "/" not in candidate:
                return candidate
        return first

    @staticmethod
    def _extract_last_operations(status: dict) -> list[dict]:
        """Parse operationState (current) + history[] (last 5) into a compact operation log."""
        ops: list[dict] = []
        op_state = status.get("operationState") or {}
        if op_state:
            sync_result = op_state.get("syncResult") or {}
            ops.append(
                {
                    "type": "current",
                    "phase": op_state.get("phase", ""),
                    "startedAt": op_state.get("startedAt", ""),
                    "finishedAt": op_state.get("finishedAt", ""),
                    "revision": sync_result.get("revision", ""),
                }
            )
        history = status.get("history") or []
        for entry in history[-5:]:
            ops.append(
                {
                    "type": "history",
                    "revision": entry.get("revision", ""),
                    "deployedAt": entry.get("deployedAt", ""),
                }
            )
        return ops
