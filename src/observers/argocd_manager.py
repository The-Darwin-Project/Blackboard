# BlackBoard/src/observers/argocd_manager.py
# @ai-rules:
# 1. [Constraint]: AIR GAP -- lives in src/observers/, never imports src.agents.*.
# 2. [Pattern]: asyncio.Lock serializes start()/stop()/reload()/on_db_ready(); each observer's
#    _initial_sync() executes in its own background asyncio.Task (never blocks boot or Admin API).
# 3. [Pattern]: G2 semantics -- disable purges topology/pending with clear_suppressions=False,
#    delete purges with clear_suppressions=True, transient disconnect retains topology & marks degraded.
# 4. [Pattern]: G3/D-4 -- cold-boot PG outage enters is_fallback_mode=True with env-seeded primary;
#    on_db_ready() idempotently seeds and transitions to DB-backed rows.
# 5. [Pattern]: D-2/C-3 -- one-shot migrate_legacy_argocd_keys runs ONLY after primary finishes a
#    non-empty initial sync in non-fallback mode with the full registered_slugs allowlist.
"""Supervisor managing one isolated pure REST/Stream ArgoCDObserver task per enabled instance."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Awaitable, Callable, Optional

from src.iam.models import IAMDatabaseUnavailableError, IAMNotFoundError, PRIMARY_ARGOCD_SLUG
from src.observers.argocd import ArgoCDObserver, _safe_error_reason
from src.observers.argocd_client import ArgoCDResourceVersionExpiredError, ArgoCDRestClient
from src.observers.argocd_models import ArgoCDInstanceConfig, ArgoCDInstanceRuntimeStatus
from src.observers.argocd_secrets import ArgoCDSecretResolverPort, K8sArgoCDSecretResolver
from src.observers.argocd_store import (
    ArgoCDInstanceStorePort,
    _build_default_seed_config,
    seed_default_argocd_instance,
)

if TYPE_CHECKING:
    from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)

_CLEANUP_INTERVAL_S = 300.0


def _config_signature(cfg: ArgoCDInstanceConfig) -> tuple[Any, ...]:
    return (
        cfg.slug,
        cfg.server_url,
        cfg.secret_name,
        cfg.insecure_tls,
        cfg.access_mode,
        cfg.enabled,
        cfg.alerting_enabled,
        cfg.app_namespace_filter,
    )


@dataclass
class _ManagedEntry:
    config: ArgoCDInstanceConfig
    observer: ArgoCDObserver
    client: Any
    task: asyncio.Task[None]


class ArgoCDObserverManager:
    """Supervises one isolated ArgoCDObserver task per enabled ArgoCDInstanceConfig."""

    def __init__(
        self,
        blackboard: "BlackboardState",
        store: ArgoCDInstanceStorePort,
        secret_resolver: Optional[ArgoCDSecretResolverPort] = None,
        anomaly_callback: Optional[Callable[..., Awaitable[None]]] = None,
        recovery_callback: Optional[Callable[..., Awaitable[None]]] = None,
        broadcast_callback: Optional[Callable[..., Awaitable[None]]] = None,
    ) -> None:
        self.blackboard = blackboard
        self._store = store
        self._secret_resolver: ArgoCDSecretResolverPort = (
            secret_resolver if secret_resolver is not None else K8sArgoCDSecretResolver()
        )
        self.anomaly_callback = anomaly_callback
        self.recovery_callback = recovery_callback
        self.broadcast_callback = broadcast_callback

        self._lock = asyncio.Lock()
        self._running = False
        self._is_fallback_mode = False
        self._entries: dict[str, _ManagedEntry] = {}
        self._disabled_statuses: dict[str, ArgoCDInstanceRuntimeStatus] = {}
        self._last_known_slugs: set[str] = set()
        self._registered_slugs: set[str] = set()
        self._cleanup_task: Optional[asyncio.Task[None]] = None
        self._migration_done = False
        self._fetch_seq = 0
        self._applied_seq = 0

    @property
    def is_fallback_mode(self) -> bool:
        """True while running on env-seeded primary fallback due to transient PG outage."""
        return self._is_fallback_mode

    async def start(self) -> None:
        """Start supervising all enabled ArgoCD instances without blocking on remote sync."""
        async with self._lock:
            if self._running:
                logger.warning("ArgoCDObserverManager already running")
                return
            self._running = True
            self._fetch_seq += 1
            seq = self._fetch_seq

        try:
            configs = await self._store.list_instances()
        except IAMDatabaseUnavailableError:
            async with self._lock:
                if not self._running or seq < self._applied_seq:
                    return
                self._applied_seq = seq
                self._is_fallback_mode = True
                logger.warning(
                    "ArgoCDObserverManager: PG unavailable at boot -- entering fallback mode"
                )
                try:
                    fallback_cfg = _build_default_seed_config()
                except ValueError as exc:
                    logger.warning(
                        "ArgoCDObserverManager: invalid fallback ArgoCD config (%s) -- continuing with 0 instances",
                        exc,
                    )
                    fallback_cfg = None
                if fallback_cfg is not None:
                    self._registered_slugs = {fallback_cfg.slug}
                    self._last_known_slugs = {fallback_cfg.slug}
                    self._entries[fallback_cfg.slug] = self._spawn_entry(fallback_cfg)
                self._ensure_cleanup_task()
                return

        async with self._lock:
            if not self._running or seq < self._applied_seq:
                return
            self._applied_seq = seq
            self._is_fallback_mode = False
            await self._reconcile_locked(configs)
            self._warn_if_zero_enabled_upgrade(configs)
            self._ensure_cleanup_task()
            logger.info("ArgoCDObserverManager started (%d active instances)", len(self._entries))

    async def stop(self) -> None:
        """Stop all supervised observer tasks, close REST clients, and stop periodic cleanup."""
        async with self._lock:
            self._running = False
            if self._cleanup_task is not None:
                self._cleanup_task.cancel()
                try:
                    await self._cleanup_task
                except asyncio.CancelledError:
                    pass
                self._cleanup_task = None
            entries = list(self._entries.values())
            self._entries.clear()
            for entry in entries:
                await self._stop_entry(entry)
            logger.info("ArgoCDObserverManager stopped")

    async def reload(self) -> None:
        """Diff-reconcile running observer tasks against current store configuration."""
        async with self._lock:
            if not self._running:
                return
            self._fetch_seq += 1
            seq = self._fetch_seq

        try:
            configs = await self._store.list_instances()
        except IAMDatabaseUnavailableError:
            logger.warning("ArgoCDObserverManager reload skipped: PG unavailable")
            return

        async with self._lock:
            if not self._running or seq < self._applied_seq:
                return
            self._applied_seq = seq
            self._is_fallback_mode = False
            await self._reconcile_locked(configs)
            self._warn_if_zero_enabled_upgrade(configs)

    async def on_db_ready(self) -> None:
        """Idempotently seed primary instance and transition from fallback mode to DB rows."""
        async with self._lock:
            self._fetch_seq += 1
            seq = self._fetch_seq

        try:
            await seed_default_argocd_instance(self._store)
            configs = await self._store.list_instances()
        except IAMDatabaseUnavailableError:
            logger.warning("ArgoCDObserverManager on_db_ready deferred: PG unavailable")
            return

        async with self._lock:
            if seq < self._applied_seq:
                return
            self._applied_seq = seq
            self._is_fallback_mode = False
            if self._running:
                await self._reconcile_locked(configs)

    def get_degraded_applications(self) -> list[dict]:
        """Aggregate non-Healthy applications across all active observers."""
        degraded: list[dict] = []
        for entry in list(self._entries.values()):
            degraded.extend(entry.observer.get_degraded_applications())
        return degraded

    def get_runtime_statuses(self) -> dict[str, ArgoCDInstanceRuntimeStatus]:
        """Return live runtime telemetry snapshot per configured ArgoCD instance slug."""
        statuses: dict[str, ArgoCDInstanceRuntimeStatus] = {}
        for slug, entry in list(self._entries.items()):
            statuses[slug] = entry.observer.get_runtime_status()
        for slug, disabled in list(self._disabled_statuses.items()):
            statuses[slug] = disabled.model_copy()
        return statuses

    async def test_instance(self, slug: str) -> dict[str, Any]:
        """Run an isolated on-demand connectivity probe for one registered instance."""
        cfg = await self._store.get_instance(slug)
        if cfg is None:
            raise IAMNotFoundError(f"ArgoCD instance not found: {slug}")
        client = ArgoCDRestClient(cfg, lambda: self._secret_resolver.resolve(cfg.secret_name, slug=cfg.slug))
        try:
            return await client.test_connection()
        finally:
            close_task = asyncio.create_task(client.aclose())
            close_task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
            try:
                await asyncio.shield(close_task)
            except Exception:
                pass

    def _warn_if_zero_enabled_upgrade(self, configs: list[ArgoCDInstanceConfig]) -> None:
        if (
            sum(1 for c in configs if c.enabled) == 0
            and os.getenv("ARGOCD_DEFAULT_SECRET_NAME", "").strip() == ""
        ):
            logger.warning(
                "ArgoCDObserverManager: 0 enabled ArgoCD instances and ARGOCD_DEFAULT_SECRET_NAME is unset. "
                "PR-1 replaced K8s CRD watch with the REST/Stream API; set argocd.enabled=true "
                "(with argocd.existingSecret/argocd.server) in Helm values or register an instance in Admin -> ArgoCD."
            )

    def _ensure_cleanup_task(self) -> None:
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def _reconcile_locked(self, configs: list[ArgoCDInstanceConfig]) -> None:
        by_slug = {c.slug: c for c in configs}
        self._registered_slugs = set(by_slug.keys())

        deleted_slugs = (self._last_known_slugs | set(self._entries.keys())) - set(by_slug.keys())
        for slug in deleted_slugs:
            entry = self._entries.pop(slug, None)
            if entry is not None:
                await self._stop_entry(entry)
            self._disabled_statuses.pop(slug, None)
            try:
                await self.blackboard.purge_argocd_instance_state(slug, clear_suppressions=True)
            except Exception as exc:
                logger.warning("ArgoCDObserverManager[%s] delete purge failed (%s)", slug, type(exc).__name__)

        for slug, cfg in by_slug.items():
            if not cfg.enabled:
                entry = self._entries.pop(slug, None)
                if entry is not None:
                    await self._stop_entry(entry)
                    try:
                        await self.blackboard.purge_argocd_instance_state(slug, clear_suppressions=False)
                    except Exception as exc:
                        logger.warning(
                            "ArgoCDObserverManager[%s] disable purge failed (%s)", slug, type(exc).__name__
                        )
                self._disabled_statuses[slug] = ArgoCDInstanceRuntimeStatus(status="disabled")
                continue

            self._disabled_statuses.pop(slug, None)
            existing = self._entries.get(slug)
            if existing is not None and _config_signature(existing.config) == _config_signature(cfg):
                existing.config = cfg
                continue
            if existing is not None:
                await self._stop_entry(existing)
            self._entries[slug] = self._spawn_entry(cfg)

        self._last_known_slugs = set(by_slug.keys())

    def _spawn_entry(self, cfg: ArgoCDInstanceConfig) -> _ManagedEntry:
        def _creds() -> Awaitable[Any]:
            return self._secret_resolver.resolve(cfg.secret_name, slug=cfg.slug)

        client = ArgoCDRestClient(cfg, _creds)
        observer = ArgoCDObserver(
            self.blackboard,
            self.anomaly_callback,
            self.recovery_callback,
            self.broadcast_callback,
            instance_config=cfg,
            client=client,
        )
        observer._running = True
        if hasattr(client, "on_stream_connected"):
            client.on_stream_connected = observer._mark_connected
        task = asyncio.create_task(self._run_instance_task(cfg, observer, client))
        return _ManagedEntry(config=cfg, observer=observer, client=client, task=task)

    async def _stop_entry(self, entry: _ManagedEntry) -> None:
        entry.observer._running = False
        entry.task.cancel()
        try:
            await entry.task
        except asyncio.CancelledError:
            pass
        await entry.observer.stop()
        try:
            await entry.client.aclose()
        except Exception as exc:
            logger.debug("ArgoCDObserverManager[%s] client close error (%s)", entry.config.slug, type(exc).__name__)

    async def _maybe_migrate_legacy(self, cfg: ArgoCDInstanceConfig, observer: ArgoCDObserver) -> None:
        if (
            self._migration_done
            or self._is_fallback_mode
            or cfg.slug != PRIMARY_ARGOCD_SLUG
            or len(observer._application_states) == 0
        ):
            return
        try:
            result = await self.blackboard.migrate_legacy_argocd_keys(
                PRIMARY_ARGOCD_SLUG,
                registered_slugs=set(self._registered_slugs),
            )
            if not (isinstance(result, dict) and result.get("locked")):
                self._migration_done = True
        except Exception as exc:
            logger.warning(
                "ArgoCDObserverManager legacy Redis migration deferred (%s)", type(exc).__name__
            )

    async def _run_instance_task(
        self,
        cfg: ArgoCDInstanceConfig,
        observer: ArgoCDObserver,
        client: Any,
    ) -> None:
        if hasattr(client, "on_stream_connected"):
            client.on_stream_connected = observer._mark_connected
        retry_delay = 1.0
        while self._running and observer._running:
            try:
                if not observer._resource_version:
                    synced = await observer._initial_sync(suppress_callbacks=not observer._has_synced)
                    if not synced:
                        if not (self._running and observer._running):
                            break
                        await asyncio.sleep(retry_delay)
                        retry_delay = min(retry_delay * 2, 30.0)
                        continue
                    await self._maybe_migrate_legacy(cfg, observer)
                    await observer._fire_broadcast()

                stream_started = time.monotonic()
                received_event = False
                async for event in client.stream_applications(observer._resource_version):
                    if not (self._running and observer._running):
                        break
                    if not isinstance(event, dict):
                        continue
                    observer._mark_connected()
                    received_event = True
                    retry_delay = 1.0
                    event_type = event.get("type", "")
                    obj = event.get("application") or event.get("object") or {}
                    if not isinstance(obj, dict):
                        continue
                    rv = (obj.get("metadata") or {}).get("resourceVersion", "")
                    if rv:
                        observer._resource_version = str(rv)
                    if not observer._matches_namespace_filter(obj):
                        continue
                    if event_type in ("ADDED", "MODIFIED"):
                        await observer._process_application(obj)
                    elif event_type == "DELETED":
                        await observer._process_deleted(obj)
                if not (self._running and observer._running):
                    break
                if received_event or (time.monotonic() - stream_started >= 30.0):
                    observer._mark_connected()
                    retry_delay = 1.0
                    continue
            except ArgoCDResourceVersionExpiredError:
                logger.warning("ArgoCDObserverManager[%s] resourceVersion expired -- relisting", cfg.slug)
                observer._resource_version = ""
                retry_delay = 1.0
                continue
            except asyncio.CancelledError:
                break
            except Exception as exc:
                reason = _safe_error_reason(exc)
                observer._runtime_status = observer._runtime_status.model_copy(
                    update={"status": "degraded", "last_error": reason}
                )
                logger.warning("ArgoCDObserverManager[%s] stream error: %s", cfg.slug, reason)

            if not (self._running and observer._running):
                break
            try:
                await asyncio.sleep(retry_delay)
            except asyncio.CancelledError:
                break
            retry_delay = min(retry_delay * 2, 30.0)

    async def _cleanup_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(_CLEANUP_INTERVAL_S)
                if not self._running:
                    break
                if any(
                    entry.observer.get_runtime_status().status != "connected"
                    for entry in list(self._entries.values())
                ):
                    logger.debug(
                        "ArgoCDObserverManager: skipping cleanup_stale_services while an observer is not connected"
                    )
                    continue
                await self.blackboard.cleanup_stale_services()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("ArgoCDObserverManager cleanup_stale_services failed (%s)", type(exc).__name__)
