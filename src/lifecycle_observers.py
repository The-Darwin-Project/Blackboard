# BlackBoard/src/lifecycle_observers.py
# @ai-rules:
# 1. [Pattern]: Extracted observer lifespan helpers keeping src/main.py < 910L; callers pass
#    ARGOCD_OBSERVER_ENABLED / KARGO_OBSERVER_ENABLED / TIMEKEEPER_ENABLED from main.py for monkeypatch parity.
# 2. [Pattern]: D-4 boot order -- seed argocd_store independently of argocd_enabled; when enabled:
#    (1) register on_iam_healthy callback, (2) await manager.start(), (3) re-check fallback & pool.is_healthy.
# 3. [Pattern]: Import iam.lifespan module (not direct fn) so tests monkeypatching register_on_iam_healthy_callback work.
"""Lifespan startup and shutdown helpers for ArgoCD, Kargo, TimeKeeper, and Jenkins observers."""
from __future__ import annotations

import logging
import os
from typing import Any, Optional

from .auth import is_auth_enabled
from .dependencies import (
    set_argocd_manager,
    set_argocd_observer,
    set_argocd_store,
    set_kargo_observer,
)
from .iam import lifespan as iam_lifespan
from .iam.models import IAMDatabaseUnavailableError
from .iam.runtime import get_iam_pool
from .observers.argocd_manager import ArgoCDObserverManager
from .observers.argocd_store import (
    MemoryArgoCDInstanceStore,
    PostgresArgoCDInstanceStore,
    seed_default_argocd_instance,
)
from .observers.kargo import KargoObserver
from .observers.timekeeper import TimeKeeperObserver

logger = logging.getLogger(__name__)


async def start_kargo_observer(
    *,
    blackboard: Any,
    aligner: Any,
    brain: Any,
    dashboard_adapter: Any,
    kargo_enabled: bool,
) -> Optional[KargoObserver]:
    """Start KargoObserver when enabled and register callbacks/DI handles."""
    if not kargo_enabled:
        logger.info("KargoObserver disabled (KARGO_OBSERVER_ENABLED=false)")
        return None

    async def kargo_failure_callback(**kwargs: Any) -> Optional[str]:
        return await aligner.handle_failed_promotion(**kwargs)

    async def kargo_recovery_callback(**kwargs: Any) -> None:
        await aligner.handle_promotion_recovery(**kwargs)

    async def kargo_broadcast_callback() -> None:
        await brain.broadcast({
            "type": "kargo_stages_update",
            "stages": kargo_observer.get_failed_stages(),
        })

    kargo_observer = KargoObserver(
        blackboard=blackboard,
        failure_callback=kargo_failure_callback,
        recovery_callback=kargo_recovery_callback,
        broadcast_callback=kargo_broadcast_callback,
    )
    brain.agents["_kargo_observer"] = kargo_observer
    await kargo_observer.start()
    dashboard_adapter.set_kargo_observer(kargo_observer)
    set_kargo_observer(kargo_observer)
    logger.info("KargoObserver started for promotion state watching")
    return kargo_observer


async def start_argocd_manager(
    *,
    blackboard: Any,
    aligner: Any,
    brain: Any,
    dashboard_adapter: Any,
    argocd_enabled: bool,
) -> Optional[ArgoCDObserverManager]:
    """Initialize/seed ArgoCD store (always) and supervise ArgoCDObserverManager when enabled."""
    pool = get_iam_pool()
    if pool is not None:
        store: Any = PostgresArgoCDInstanceStore(pool)
    else:
        store = MemoryArgoCDInstanceStore(read_only=True)
        logger.info("ArgoCD store running in read-only memory mode (PostgreSQL/IAM disabled)")
    set_argocd_store(store)

    try:
        await seed_default_argocd_instance(store)
    except IAMDatabaseUnavailableError:
        logger.warning("ArgoCD store seed deferred: PG unavailable at boot")
    except ValueError as exc:
        logger.warning(
            "ArgoCD store seed skipped due to invalid ARGOCD_SERVER/ARGOCD_DEFAULT_SECRET_NAME (%s)",
            type(exc).__name__,
        )

    if not argocd_enabled:
        async def _seed_on_iam_recovery() -> None:
            try:
                await seed_default_argocd_instance(store)
            except IAMDatabaseUnavailableError:
                logger.warning("ArgoCD store seed on IAM recovery deferred: PG unavailable")
            except ValueError as exc:
                logger.warning(
                    "ArgoCD store seed on IAM recovery skipped due to invalid "
                    "ARGOCD_SERVER/ARGOCD_DEFAULT_SECRET_NAME (%s)",
                    type(exc).__name__,
                )

        iam_lifespan.register_on_iam_healthy_callback(_seed_on_iam_recovery)
        set_argocd_manager(None)
        set_argocd_observer(None)
        logger.info("ArgoCDObserverManager disabled (ARGOCD_OBSERVER_ENABLED=false)")
        return None

    async def argocd_anomaly_callback(target: str, anomaly_type: str, metadata: dict) -> None:
        scope = "sync" if metadata.get("subject_type") == "system" else "health"
        await blackboard.stage_aligner_signal(f"{target}|{scope}", {**metadata, "anomaly_type": anomaly_type})

    async def argocd_recovery_callback(target: str, message: str, scope: str) -> None:
        await aligner.handle_recovery(target, message, scope)

    manager: Any = None

    async def argocd_broadcast_callback() -> None:
        await brain.broadcast({
            "type": "argocd_health_update",
            "applications": manager.get_degraded_applications(),
        })

    manager = ArgoCDObserverManager(
        blackboard=blackboard,
        store=store,
        anomaly_callback=argocd_anomaly_callback,
        recovery_callback=argocd_recovery_callback,
        broadcast_callback=argocd_broadcast_callback,
    )
    # Locked boot order: (1) register hook -> (2) start manager -> (3) close cold-boot recovery race
    iam_lifespan.register_on_iam_healthy_callback(manager.on_db_ready)
    await manager.start()
    if manager.is_fallback_mode and pool is not None and pool.is_healthy:
        await manager.on_db_ready()

    brain.agents["_argocd_observer"] = manager
    await aligner.start()
    dashboard_adapter.set_argocd_observer(manager)
    set_argocd_manager(manager)
    set_argocd_observer(manager)
    logger.info("ArgoCDObserverManager + Aligner poll loop started")
    return manager


async def stop_argocd_manager(manager: Optional[ArgoCDObserverManager]) -> None:
    """Stop ArgoCDObserverManager (if running) and clear ArgoCD DI globals."""
    if manager is not None:
        await manager.stop()
        logger.info("ArgoCDObserverManager stopped")
    set_argocd_manager(None)
    set_argocd_store(None)
    set_argocd_observer(None)


async def start_timekeeper_observer(*, blackboard: Any, timekeeper_enabled: bool) -> Optional[TimeKeeperObserver]:
    """Start TimeKeeperObserver when both auth and TIMEKEEPER_ENABLED are active."""
    if is_auth_enabled() and timekeeper_enabled:
        observer = TimeKeeperObserver(blackboard=blackboard)
        await observer.start()
        logger.info("TimeKeeperObserver started (Auth + TIMEKEEPER enabled)")
        return observer
    if timekeeper_enabled and not is_auth_enabled():
        logger.warning("TIMEKEEPER_ENABLED=true but auth is disabled -- TimeKeeper requires auth, disabled")
    else:
        logger.info("TimeKeeperObserver disabled (TIMEKEEPER_ENABLED=false)")
    return None


async def start_nightwatcher_observer(
    *,
    app_state: Any,
    blackboard: Any,
    agent_registry: Any,
    task_bridge: Any,
    brain: Any,
    incident_adapter: Any,
    archivist: Any,
) -> Any:
    """Start NightwatcherObserver when NIGHTWATCHER_ENABLED=true."""
    if os.getenv("NIGHTWATCHER_ENABLED", "false").lower() != "true":
        logger.info("NightwatcherObserver disabled (NIGHTWATCHER_ENABLED=false)")
        return None
    from .observers.nightwatcher import NightwatcherObserver

    slack_inst = getattr(app_state, "slack", None)
    observer = NightwatcherObserver(
        blackboard=blackboard,
        registry=agent_registry,
        bridge=task_bridge,
        provisioner=brain.get_ephemeral_provisioner(),
        incident_adapter=incident_adapter,
        archivist=archivist,
        slack_notify=slack_inst.post_nightwatcher_summary if slack_inst else None,
        broadcast=brain.broadcast,
    )
    await observer.start()
    logger.info("NightwatcherObserver started")
    return observer


async def start_jenkins_observer(*, blackboard: Any, brain: Any) -> Any:
    """Start JenkinsObserver when JENKINS_OBSERVER_ENABLED=true."""
    if os.getenv("JENKINS_OBSERVER_ENABLED", "false").lower() != "true":
        logger.info("JenkinsObserver disabled (JENKINS_OBSERVER_ENABLED=false)")
        return None
    from .agents.jenkins_observer import JenkinsObserver
    from .adapters.jenkins import JenkinsAdapter

    jenkins_url = os.getenv("JENKINS_URL", "")
    jenkins_user = os.getenv("JENKINS_USER", "")
    jenkins_token = os.getenv("JENKINS_TOKEN", "")
    jenkins_adapter = None
    if jenkins_url and jenkins_user and jenkins_token:
        jenkins_adapter = JenkinsAdapter(
            base_url=jenkins_url,
            user=jenkins_user,
            token=jenkins_token,
            timeout=float(os.getenv("JENKINS_TIMEOUT", "15")),
            verify_tls=os.getenv("JENKINS_INSECURE_TLS", "false").lower() != "true",
            breaker_threshold=int(os.getenv("JENKINS_CIRCUIT_BREAKER_THRESHOLD", "3")),
            breaker_cooldown_seconds=float(os.getenv("JENKINS_CIRCUIT_BREAKER_COOLDOWN", "300")),
        )
    jenkins_observer = JenkinsObserver(blackboard=blackboard, jenkins_adapter=jenkins_adapter)
    jenkins_observer.set_wip_counter(brain.count_global_wip)
    if not jenkins_adapter:
        logger.warning(
            "JenkinsObserver started WITHOUT adapter (missing JENKINS_URL/USER/TOKEN) — will no-op until config is complete"
        )
    await jenkins_observer.start()
    brain.agents["_jenkins_observer"] = jenkins_observer
    logger.info("JenkinsObserver started")
    return jenkins_observer
