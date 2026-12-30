# BlackBoard/src/main.py
# @ai-rules:
# 1. [Pattern]: clear_waiting(event_id) called in both user_message and approve WS branches.
# 2. [Gotcha]: Brain instance accessed via app.state.brain, guarded by hasattr check.
# 3. [Constraint]: Static files mount MUST be last -- API routes take precedence.
# 4. [Pattern]: emergency_stop WS handler cancels all active tasks and responds with cancelled count.
# 5. [Pattern]: Slack channel init is conditional on SLACK_BOT_TOKEN + SLACK_APP_TOKEN env vars. Graceful degradation if missing.
# 6. [Pattern]: /agent/ws endpoint delegates to agent_ws_handler.py. Registry + Bridge on app.state, initialized in lifespan().
# 7. [Pattern]: headhunter_close_signal gates _feedback_loop startup. Signal is never .set() —
#     feedback loop relies on poll-interval timeout. Brain calls process_event_feedback directly on close.
# 8. [Pattern]: auth_enabled on DashboardWSAdapter is (DEX_ENABLED or TRUSTED_PROXY_ENABLED) -- fail-closed when either auth mode is active.
"""
Darwin Blackboard (Brain) - FastAPI Application

The central nervous system of Darwin, hosting:
- Blackboard state (Redis-backed)
- 9 agents: Brain, Aligner, Archivist, Architect, SysAdmin, Developer, QE, Headhunter, Nightwatcher
- React Dashboard, Slack integration, Generic WS Clients (External Portals/BFFs)
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from typing import Any
from pathlib import Path

from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.staticfiles import StaticFiles

from .brain_signal_hooks import install as install_shutdown_hooks, restore as restore_signal_handlers
from .dependencies import set_agents, set_archivist, set_blackboard, set_brain, set_argocd_observer, set_infra_notify, set_kargo_observer, set_kg_store, set_pulse_tracker, set_registry_and_bridge
from .models import HealthResponse
from .routes import (
    chat_router,
    cognitive_graph_router,
    dex_proxy_router,
    events_router,
    feedback_router,
    flow_router,
    iam_router,
    auth_me_router,
    incidents_router,
    jira_router,
    journal_router,
    kargo_router,
    knowledge_graph_router,
    notebook_router,
    observations_router,
    observations_global_router,
    observations_mgmt_router,
    queue_router,
    reports_router,
    shifts_router,
    telemetry_router,
    timekeeper_router,
    topology_router,
)
from . import auth as _auth
from .auth import DEX_ENABLED, TRUSTED_PROXY_ENABLED, is_auth_enabled, set_oidc_adapter
from .iam.authz_identity import resolve_principal_from_user
from .iam.authz_onboarding import is_onboarding_enforced
from .iam.authz_tenant_deps import require_tenant_read
from .iam.lifespan import init_iam_lifespan, shutdown_iam_lifespan
from .iam.models import PrincipalContext
from .iam.runtime import (
    get_iam_notifier, get_task_token_port, is_iam_enabled, set_iam_notifier, set_task_token_port,
)
from .adapters.task_token_redis import TaskTokenRedisAdapter
from .oidc_prewarm import OIDCKeyPrewarmMiddleware
from .state.blackboard import BlackboardState
from .state.redis_client import RedisClient, close_redis
from .observers.kargo import KargoObserver, KARGO_OBSERVER_ENABLED
from .observers.argocd import ArgoCDObserver, ARGOCD_OBSERVER_ENABLED
from .observers.timekeeper import TimeKeeperObserver, TIMEKEEPER_ENABLED
from .agents.agent_registry import AgentRegistry
from .agents.task_bridge import TaskBridge
from .agents.agent_ws_handler import agent_websocket_handler

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if os.getenv("DEBUG") else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Squelch noisy loggers that pollute Brain output
for noisy in (
    "kubernetes.client.rest", "urllib3.connectionpool",
    "slack_bolt", "slack_bolt.AsyncApp", "slack_bolt.IgnoringSelfEvents",
    "slack_sdk", "slack_sdk.socket_mode", "slack_sdk.web.async_client",
):
    logging.getLogger(noisy).setLevel(logging.WARNING)

# WebSocket logger: keep agent TEXT frames, drop PING/PONG/CLOSE/EOF noise
class _WSFrameFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return "TEXT" in msg or "text" in msg
_ws_logger = logging.getLogger("websockets.client")
_ws_logger.addFilter(_WSFrameFilter())


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    
    Initializes Redis connection, Blackboard state, and agents on startup.
    Cleans up connections on shutdown.
    """
    prev_handlers: dict[int, Any] = {}
    logger.info("Darwin Blackboard starting up...")
    
    # Initialize Redis connection
    # Redis is REQUIRED - without it, the Brain cannot function
    redis_client = RedisClient()
    
    try:
        redis = await redis_client.connect()
        logger.info("Redis connection established")
    except Exception as e:
        logger.error(f"CRITICAL: Failed to connect to Redis: {e}")
        raise RuntimeError(
            f"Failed to connect to Redis after retries: {e}. "
            "Redis state store is required for Darwin Blackboard operation."
        ) from e
    
    # Closed-event archive tiering (VMER-2983): RO PG pool is lazy-connect (zero I/O here);
    # ARCHIVIST_WORKER_EXTERNAL moves report/archive/backfill ownership to darwin-archivist.
    from .dependencies import archive_read_enabled, archivist_worker_external, set_archive_pool
    worker_external = archivist_worker_external()
    archive_pool = event_archive_repo = report_archive_repo = None
    if archive_read_enabled():
        from .state.archive_pool import ArchiveDatabasePool
        from .state.archive_repo_pg import PgEventArchiveRepository
        from .state.archive_reports_pg import PgReportArchiveRepository
        archive_pool = ArchiveDatabasePool(read_only=True)
        event_archive_repo = PgEventArchiveRepository(archive_pool)
        report_archive_repo = PgReportArchiveRepository(archive_pool)
        set_archive_pool(archive_pool)
        logger.info("Archive cold-read enabled (RO PG pool, lazy connect)")

    # Initialize Blackboard state
    if redis:
        blackboard = BlackboardState(
            redis,
            archivist_worker_external=worker_external,
            event_archive_repo=event_archive_repo,
            report_archive_repo=report_archive_repo,
        )
        set_blackboard(blackboard)
        logger.info("Blackboard state initialized")
        
        # Initialize agents (WebSocket clients to sidecars)
        from .agents import Aligner, Archivist, Architect, SysAdmin, Developer, Brain
        import asyncio
        
        aligner = Aligner(blackboard)

        kg_store = None
        kg_postgres_url = os.getenv("KG_POSTGRES_URL", "")
        if kg_postgres_url:
            from .memory.knowledge_graph import KnowledgeGraphStore
            kg_store = KnowledgeGraphStore(url=kg_postgres_url)
            set_kg_store(kg_store)
            logger.info("KnowledgeGraphStore initialized (postgres)")

        archivist = Archivist(kg_store=kg_store)
        set_archivist(archivist)
        architect = Architect()
        sysadmin = SysAdmin()
        developer = Developer()
        
        # Connect agent WebSocket clients (legacy mode only -- sidecars connect to Brain in reverse mode)
        ws_mode = os.getenv("AGENT_WS_MODE", "legacy")
        if ws_mode != "reverse":
            await architect.connect()
            await sysadmin.connect()
            await developer.connect()
        
        set_agents(aligner, architect, sysadmin, developer)
        logger.info(f"Agents initialized (ws_mode={ws_mode})")
        
        # Initialize Brain orchestrator (no broadcast in constructor -- registered via adapters)
        brain = Brain(
            blackboard=blackboard,
            agents={
                "architect": architect,
                "sysadmin": sysadmin,
                "developer": developer,
                "_aligner": aligner,
                "_archivist_memory": archivist,
            },
        )
        set_brain(brain)
        app.state.brain = brain
        prev_handlers = install_shutdown_hooks(brain)
        try:
            aligner.set_wip_counter(brain.count_global_wip)

            # Dashboard WebSocket adapter (implements BroadcastPort)
            # kargo_observer may not exist yet; attached after Kargo init below
            from .adapters.dashboard_ws import DashboardWSAdapter
            dashboard_adapter = DashboardWSAdapter(brain=brain, blackboard=blackboard, auth_enabled=(DEX_ENABLED or TRUSTED_PROXY_ENABLED))
            dashboard_adapter.set_iam_resolver(resolve_principal_from_user)
            brain.register_channel(dashboard_adapter)
            app.state.dashboard_adapter = dashboard_adapter
            logger.info("Brain orchestrator initialized with Dashboard WS adapter")

            # === PULSE TRACKING (Cognitive Recall Graph -- Layer 1) ===
            if os.getenv("PULSE_TRACKING_ENABLED", "false").lower() == "true":
                from .memory.pulse_tracker import PulseTracker
                pulse_tracker = PulseTracker(redis=redis, broadcast=brain.broadcast)
                archivist.pulse_port = pulse_tracker
                brain.pulse_port = pulse_tracker
                app.state.pulse_tracker = pulse_tracker
                set_pulse_tracker(pulse_tracker)
                logger.info("PulseTracker enabled (cognitive recall graph Layer 1)")

                # === CORTEX OBSERVER (Cognitive Recall Graph -- Layer 2) ===
                if os.getenv("SYSTEM2_ENABLED", "false").lower() == "true":
                    from .adapters.live_api_adapter import LiveAPIAdapter
                    live_adapter = LiveAPIAdapter(
                        blackboard=blackboard,
                        archivist=archivist,
                        pulse_tracker=pulse_tracker,
                        broadcast=dashboard_adapter,
                        brain=brain,
                    )
                    pulse_tracker.add_observer(live_adapter)
                    brain.set_live_adapter(live_adapter)
                    app.state.live_adapter = live_adapter
                    logger.info("Cortex observer registered (on-demand, will activate on first pulse, shadow=%s)",
                                os.getenv("SYSTEM2_SHADOW", "true"))
                else:
                    logger.info("Cortex observer disabled (SYSTEM2_ENABLED=false)")
            else:
                logger.info("PulseTracker disabled (PULSE_TRACKING_ENABLED=false)")

            # Initialize Agent Registry + TaskBridge (Phase A -- additive, no dispatch changes yet)
            agent_registry = AgentRegistry()
            task_bridge = TaskBridge()
            agent_registry.set_task_orphaned_callback(task_bridge.put_error)
            app.state.agent_registry = agent_registry
            app.state.task_bridge = task_bridge
            set_registry_and_bridge(agent_registry, task_bridge)
            task_token_port = TaskTokenRedisAdapter(redis)
            set_task_token_port(task_token_port)
            app.state.task_token_port = task_token_port
            logger.info("AgentRegistry + TaskBridge initialized")

            el_url = os.getenv("TEKTON_EVENTLISTENER_URL", "")
            if el_url:
                from .agents.ephemeral_provisioner import EphemeralProvisioner

                health_port = None
                try:
                    from .adapters.spawn_health import KubernetesSpawnHealthAdapter
                    health_port = KubernetesSpawnHealthAdapter(
                        namespace=os.getenv("POD_NAMESPACE", "darwin"),
                    )
                except Exception:
                    logger.warning("SpawnHealthAdapter unavailable — provisioner will use blind wait", exc_info=True)

                nonce_secret_port = None
                try:
                    from .adapters.k8s_nonce_secret import K8sNonceSecretAdapter
                    nonce_secret_port = K8sNonceSecretAdapter(
                        namespace=os.getenv("POD_NAMESPACE", "darwin"),
                    )
                except Exception:
                    logger.warning("K8sNonceSecretAdapter unavailable — registration nonces will not use K8s Secrets", exc_info=True)

                provisioner = EphemeralProvisioner(
                    registry=agent_registry,
                    event_listener_url=el_url,
                    health_port=health_port,
                    deadline_sec=float(os.getenv("EPHEMERAL_SPAWN_DEADLINE_SEC", "300")),
                    poll_interval_sec=float(os.getenv("EPHEMERAL_POLL_INTERVAL_SEC", "10")),
                    stall_timeout_sec=float(os.getenv("EPHEMERAL_STALL_TIMEOUT_SEC", "60")),
                    token_port=task_token_port,
                    nonce_secret_port=nonce_secret_port,
                )
                agent_registry.set_ephemeral_registered_callback(provisioner.on_ephemeral_registered)
                brain.set_ephemeral_provisioner(provisioner)
                logger.info(
                    "EphemeralProvisioner initialized (url=%s, health_port=%s)",
                    el_url, type(health_port).__name__ if health_port else "None",
                )

            # === DEX OIDC Key Adapter ===
            if DEX_ENABLED:
                from .adapters.oidc_adapter import OIDCKeyAdapter
                dex_internal_url = os.getenv("DEX_INTERNAL_URL", "")
                oidc_adapter = OIDCKeyAdapter(f"{dex_internal_url}/dex/keys")
                await oidc_adapter.start()
                set_oidc_adapter(oidc_adapter)
                app.state.oidc_adapter = oidc_adapter
            _auth.warn_if_non_iam_approver_groups_empty()

            # Headhunter close signal must exist before Brain startup cleanup runs stale closures
            # (start_event_loop runs below after all channels/observers/IAM/incident adapters start).
            headhunter_enabled = os.getenv("HEADHUNTER_ENABLED", "false").lower() == "true"
            gitlab_host = os.getenv("GITLAB_HOST", "")
            github_configured = (
                os.getenv("HEADHUNTER_GITHUB_ENABLED", "false").lower() == "true"
                and bool(os.getenv("GITHUB_APP_ID"))
            )
            should_start_headhunter = (headhunter_enabled and bool(gitlab_host)) or github_configured
            headhunter_close_signal: asyncio.Event | None = None
            if should_start_headhunter:
                headhunter_close_signal = asyncio.Event()
                brain.set_headhunter_close_signal(headhunter_close_signal)

            # Lock Jira incident enum options into BRAIN_TOOL_SCHEMAS BEFORE Brain starts
            # its event loop so Brain's first cached wire_tools includes configured enums.
            from .agents.llm.types import set_incident_options
            incident_options: dict[str, list[str]] = {}
            for env_key, opt_key in (
                ("JIRA_INCIDENT_PLATFORMS", "platforms"),
                ("JIRA_INCIDENT_PRIORITIES", "priorities"),
                ("JIRA_INCIDENT_STATUSES", "statuses"),
            ):
                raw = os.getenv(env_key, "")
                if raw:
                    incident_options[opt_key] = [v.strip() for v in raw.split(",") if v.strip()]
            set_incident_options(incident_options)

            # === SLACK ACCESS GATE (OCP Group-based authorization) ===
            access_gate = None
            if os.getenv("SLACK_ACCESS_ENABLED", "false").lower() == "true":
                from .slack_gate import SlackAccessGate
                groups = [g.strip() for g in os.getenv("SLACK_ACCESS_GROUPS", "").split(",") if g.strip()]
                maintainers = {m.strip() for m in os.getenv("SLACK_ACCESS_MAINTAINER_EMAILS", "").split(",") if m.strip()}
                email_domain = os.getenv("SLACK_ACCESS_EMAIL_DOMAIN", "")
                if not maintainers:
                    logger.warning(
                        "SLACK_ACCESS_ENABLED=true but SLACK_ACCESS_MAINTAINER_EMAILS is empty. "
                        "If K8s API is unavailable, ALL Slack users will be denied (no maintainer bypass)."
                    )
                access_gate = SlackAccessGate(
                    groups, maintainers, email_domain,
                    int(os.getenv("SLACK_ACCESS_SYNC_INTERVAL", "300")),
                )
                await access_gate.start()
                logger.info(
                    "Slack access gate enabled (%d groups, %d maintainers, domain=%s, healthy=%s)",
                    len(groups), len(maintainers), email_domain or "direct", access_gate._healthy,
                )

            # === IAM POSTGRES + REDIS L1 + OCP GROUP SYNC ===
            await init_iam_lifespan(redis, access_gate=access_gate)

            # === SLACK CHANNEL ===
            # Bidirectional Slack integration via Socket Mode (conditional on env vars)
            slack_bot_token = os.getenv("SLACK_BOT_TOKEN", "")
            slack_app_token = os.getenv("SLACK_APP_TOKEN", "")
            if slack_bot_token and slack_app_token:
                from .channels.slack import SlackChannel
                slack = SlackChannel(
                    bot_token=slack_bot_token,
                    app_token=slack_app_token,
                    infra_channel=os.getenv("SLACK_INFRA_CHANNEL", ""),
                    mr_fallback_channel=os.getenv("SLACK_MR_CHANNEL", ""),
                    blackboard=blackboard,
                    brain=brain,
                    access_gate=access_gate,
                )
                brain.register_channel(slack.broadcast_handler)
                await slack.start()
                app.state.slack = slack
                set_infra_notify(slack.post_infra_alert)
                if is_iam_enabled() and is_auth_enabled():
                    from .channels.slack_iam_notifier import SlackIamNotifier
                    set_iam_notifier(SlackIamNotifier(slack, redis))
                    logger.info("SlackIamNotifier registered")
                logger.info("Slack channel started (Socket Mode)")
            else:
                logger.info("Slack channel disabled (SLACK_BOT_TOKEN/SLACK_APP_TOKEN not set)")

            # === HEADHUNTER (VCS Todo/PR Poller) ===
            headhunter = None
            headhunter_task = None
            if should_start_headhunter:
                from .agents.headhunter import start_headhunter_task
                headhunter, headhunter_task = start_headhunter_task(
                    blackboard,
                    brain,
                    headhunter_close_signal,
                    gitlab_enabled=headhunter_enabled,
                )
                platforms = []
                if headhunter_enabled and gitlab_host:
                    platforms.append("GitLab")
                if github_configured:
                    platforms.append("GitHub")
                logger.info(f"Headhunter started ({', '.join(platforms)})")
            else:
                if headhunter_enabled and not gitlab_host and not github_configured:
                    logger.warning("HEADHUNTER_ENABLED=true but no VCS platform configured -- Headhunter disabled")
                else:
                    logger.info("Headhunter disabled (HEADHUNTER_ENABLED=false and HEADHUNTER_GITHUB_ENABLED=false)")

            # === KARGO OBSERVER ===
            kargo_observer = None
            if KARGO_OBSERVER_ENABLED:
                async def kargo_failure_callback(**kwargs) -> Optional[str]:
                    return await aligner.handle_failed_promotion(**kwargs)

                async def kargo_recovery_callback(**kwargs) -> None:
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
            else:
                logger.info("KargoObserver disabled (KARGO_OBSERVER_ENABLED=false)")

            # === ARGOCD OBSERVER ===
            # Sole discovery, health, and sync source -- replaces KubernetesObserver.
            argocd_observer = None
            if ARGOCD_OBSERVER_ENABLED:
                async def argocd_anomaly_callback(
                    target: str, anomaly_type: str, metadata: dict,
                ) -> None:
                    scope = "sync" if metadata.get("subject_type") == "system" else "health"
                    key = f"{target}|{scope}"
                    await blackboard.stage_aligner_signal(key, {**metadata, "anomaly_type": anomaly_type})

                async def argocd_recovery_callback(
                    target: str, message: str, scope: str,
                ) -> None:
                    await aligner.handle_recovery(target, message, scope)

                async def argocd_broadcast_callback() -> None:
                    await brain.broadcast({
                        "type": "argocd_health_update",
                        "applications": argocd_observer.get_degraded_applications(),
                    })

                argocd_observer = ArgoCDObserver(
                    blackboard=blackboard,
                    anomaly_callback=argocd_anomaly_callback,
                    recovery_callback=argocd_recovery_callback,
                    broadcast_callback=argocd_broadcast_callback,
                )
                brain.agents["_argocd_observer"] = argocd_observer
                await argocd_observer.start()
                await aligner.start()
                dashboard_adapter.set_argocd_observer(argocd_observer)
                set_argocd_observer(argocd_observer)
                logger.info("ArgoCDObserver + Aligner poll loop started")
            else:
                logger.info("ArgoCDObserver disabled (ARGOCD_OBSERVER_ENABLED=false)")

            # === TIMEKEEPER OBSERVER ===
            timekeeper_observer = None
            if is_auth_enabled() and TIMEKEEPER_ENABLED:
                timekeeper_observer = TimeKeeperObserver(blackboard=blackboard)
                await timekeeper_observer.start()
                logger.info("TimeKeeperObserver started (Auth + TIMEKEEPER enabled)")
            elif TIMEKEEPER_ENABLED and not is_auth_enabled():
                logger.warning("TIMEKEEPER_ENABLED=true but auth is disabled -- TimeKeeper requires auth, disabled")
            else:
                logger.info("TimeKeeperObserver disabled (TIMEKEEPER_ENABLED=false)")

            # === JIRA INCIDENT ADAPTER ===
            incident_adapter = None
            jira_url = os.getenv("JIRA_URL", "").rstrip("/")
            jira_email = os.getenv("JIRA_EMAIL", "")
            jira_token = os.getenv("JIRA_API_TOKEN", "")
            jira_project = os.getenv("JIRA_INCIDENT_PROJECT_KEY", "")
            if jira_url and jira_email and jira_token and jira_project:
                from .adapters.jira_incident import JiraIncidentAdapter
                platforms_raw = os.getenv("JIRA_INCIDENT_PLATFORMS", "")
                platforms = [p.strip() for p in platforms_raw.split(",") if p.strip()] if platforms_raw else []
                incident_adapter = JiraIncidentAdapter(
                    base_url=jira_url, email=jira_email, api_token=jira_token,
                    project_key=jira_project, platforms=platforms,
                )
                logger.info("JiraIncidentAdapter initialized (project=%s)", jira_project)
            else:
                logger.info("JiraIncidentAdapter not configured (missing JIRA_URL/EMAIL/TOKEN/PROJECT_KEY)")

            brain._incident_adapter = incident_adapter
            app.state.incident_adapter = incident_adapter

            # === NIGHTWATCHER OBSERVER ===
            nightwatcher_enabled = os.getenv("NIGHTWATCHER_ENABLED", "false").lower() == "true"
            nightwatcher_observer = None
            if nightwatcher_enabled:
                from .observers.nightwatcher import NightwatcherObserver
                slack_inst = getattr(app.state, 'slack', None)
                nightwatcher_observer = NightwatcherObserver(
                    blackboard=blackboard,
                    registry=agent_registry,
                    bridge=task_bridge,
                    provisioner=brain.get_ephemeral_provisioner(),
                    incident_adapter=incident_adapter,
                    archivist=archivist,
                    slack_notify=slack_inst.post_nightwatcher_summary if slack_inst else None,
                    broadcast=brain.broadcast,
                )
                await nightwatcher_observer.start()
                logger.info("NightwatcherObserver started")
            else:
                logger.info("NightwatcherObserver disabled (NIGHTWATCHER_ENABLED=false)")

            # === JENKINS OBSERVER (CI gating reconcile) ===
            jenkins_observer = None
            if os.getenv("JENKINS_OBSERVER_ENABLED", "false").lower() == "true":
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
                jenkins_observer = JenkinsObserver(
                    blackboard=blackboard,
                    jenkins_adapter=jenkins_adapter,
                )
                jenkins_observer.set_wip_counter(brain.count_global_wip)
                if not jenkins_adapter:
                    logger.warning("JenkinsObserver started WITHOUT adapter (missing JENKINS_URL/USER/TOKEN) — will no-op until config is complete")
                await jenkins_observer.start()
                brain.agents["_jenkins_observer"] = jenkins_observer
                logger.info("JenkinsObserver started")
            else:
                logger.info("JenkinsObserver disabled (JENKINS_OBSERVER_ENABLED=false)")

            # Start Brain event loop (after channels, IAM, observers, and incident adapter)
            asyncio.create_task(brain.start_event_loop())
            logger.info("Brain event loop started - WebSocket conversation queue active")

            # === BACKFILL MISSED ARCHIVES (non-blocking, fire-and-forget) ===
            # Skipped when darwin-archivist owns archival (its sweeper/rebuilder converge instead).
            async def _backfill_on_startup():
                await asyncio.sleep(10)
                await archivist.backfill_archives(blackboard)
                await archivist.backfill_knowledge_graph(blackboard)

            if worker_external:
                logger.info("Archive backfill delegated to darwin-archivist (ARCHIVIST_WORKER_EXTERNAL=true)")
            else:
                asyncio.create_task(_backfill_on_startup())
        except BaseException:
            restore_signal_handlers(prev_handlers)
            raise

    logger.info("Darwin Blackboard ready")
    
    yield  # Application runs here
    
    # Cleanup
    logger.info("Darwin Blackboard shutting down...")
    restore_signal_handlers(prev_handlers)
    
    # Stop Brain event loop + close agent WebSocket connections
    if redis:
        await brain.stop_event_loop()
        await architect.close()
        await sysadmin.close()
        await developer.close()
        logger.info("Brain event loop stopped, agent WebSocket connections closed")
    
    # Stop OIDC key adapter
    if hasattr(app.state, "oidc_adapter"):
        await app.state.oidc_adapter.stop()

    # Stop Slack access gate
    if access_gate:
        await access_gate.stop()
        logger.info("Slack access gate stopped")

    # Stop IAM notifier before Slack channel
    if (notifier := get_iam_notifier()) is not None and hasattr(notifier, "close"):
        await notifier.close()
    set_iam_notifier(None)
    set_infra_notify(None)
    set_task_token_port(None)
    app.state.task_token_port = None

    # Stop Slack channel
    if hasattr(app.state, "slack"):
        await app.state.slack.stop()
        logger.info("Slack channel stopped")
    
    # Stop Headhunter before closing shared GitHub installation manager
    if headhunter_task:
        if not headhunter_task.done():
            headhunter_task.cancel()
        await asyncio.gather(headhunter_task, return_exceptions=True)
        logger.info("Headhunter task stopped")
    if headhunter is not None and hasattr(headhunter, "_gitlab") and hasattr(headhunter._gitlab, "close"):
        try:
            await headhunter._gitlab.close()
        except Exception as e:
            logger.warning(f"Failed to close Headhunter GitLab client: {e}")

    # Close shared GitHub App installation manager (sole teardown owner)
    try:
        from .utils.github_app import close_installation_manager
        await close_installation_manager()
    except Exception as e:
        logger.warning(f"Failed to close shared GitHub installation manager: {e}")
    
    # Stop ArgoCD observer
    if redis and argocd_observer:
        await argocd_observer.stop()
        logger.info("ArgoCDObserver stopped")

    # Stop Aligner poll loop (idempotent when never started)
    if redis:
        await aligner.stop()
        logger.info("Aligner poll loop stopped")

    # Stop Kargo observer
    if redis and kargo_observer:
        await kargo_observer.stop()
        logger.info("KargoObserver stopped")
    
    # Stop TimeKeeper observer
    if redis and timekeeper_observer:
        await timekeeper_observer.stop()
        logger.info("TimeKeeperObserver stopped")
    
    # Stop Cortex observer
    live_adapter = getattr(app.state, "live_adapter", None)
    if live_adapter:
        await live_adapter.stop()
        logger.info("Cortex observer stopped")

    # Stop Nightwatcher observer
    if redis and nightwatcher_observer:
        await nightwatcher_observer.stop()
        logger.info("NightwatcherObserver stopped")

    # Stop JenkinsObserver
    if redis and jenkins_observer:
        await jenkins_observer.stop()
        logger.info("JenkinsObserver stopped")
    
    await shutdown_iam_lifespan(slack_access_gate=access_gate)
    if kg_store is not None:
        try:
            await kg_store.close()
        except Exception as e:
            logger.warning("Failed to close KnowledgeGraphStore: %s", e)
    if archive_pool is not None:
        try:
            await archive_pool.close()
        except Exception as e:
            logger.warning("Failed to close archive PG pool: %s", e)
        set_archive_pool(None)

    await close_redis()
    logger.info("Redis connection closed")


# Create FastAPI application
app = FastAPI(
    title="Darwin Blackboard",
    description="The central nervous system of Darwin - autonomous infrastructure management",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(OIDCKeyPrewarmMiddleware)


# =============================================================================
# Health Endpoint
# =============================================================================

@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check() -> HealthResponse:
    """
    Health check endpoint for liveness/readiness probes.
    
    Returns {"status": "brain_online"} when the Brain is operational.
    Returns 503 Service Unavailable if Blackboard is not initialized.
    """
    from .dependencies import _blackboard
    
    if _blackboard is None:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=503,
            detail="Blackboard not initialized - Redis connection may have failed"
        )
    
    return HealthResponse(status="brain_online")


@app.get("/health/archive", tags=["health"])
async def archive_health_check() -> dict:
    """Cold-archive status from cached pool/FlowCollector attributes only (zero I/O; never probes PG)."""
    from .dependencies import archive_read_enabled, archivist_worker_external, get_archive_pool, get_flow_collector
    from .state.archive_worker_status import sanitize_error_name

    pool = get_archive_pool()
    fc = get_flow_collector()
    rh = (getattr(fc, "redis_health", None) or {}) if fc is not None else {}
    gauges = {
        key: int(rh.get(key, 0) or 0)
        for key in ("archive_queue", "archive_inflight", "archive_pending", "archive_dead", "archive_deep_retry")
    }
    raw_worker = rh.get("worker_status")
    worker = None
    if isinstance(raw_worker, dict):
        worker = {
            k: raw_worker.get(k)
            for k in (
                "updated_at", "consumer_ts", "sweeper_ts", "breaker_state",
                "last_error", "schema_wedged", "schema_attempts",
            )
        }
        worker["last_error"] = sanitize_error_name(worker.get("last_error"))
    raw_ts = rh.get("collected_at")
    return {
        "read_enabled": archive_read_enabled(),
        "worker_external": archivist_worker_external(),
        "breaker_state": pool.breaker_state if pool is not None else "disabled",
        "last_error": sanitize_error_name(pool.last_error) if pool is not None else None,
        "collected_at": raw_ts if isinstance(raw_ts, (int, float)) and not isinstance(raw_ts, bool) else None,
        "gauges": gauges,
        "worker": worker,
    }


# =============================================================================
# Public Configuration (AI Transparency & Compliance)
# =============================================================================

@app.get("/config", tags=["config"])
async def get_config() -> dict:
    """Public configuration for the UI (no secrets). Reads auth/IAM state dynamically."""
    dex_on = bool(_auth.DEX_ENABLED)
    proxy_on = bool(_auth.TRUSTED_PROXY_ENABLED)
    config: dict = {
        "contactEmail": os.getenv("DARWIN_CONTACT_EMAIL", ""),
        "feedbackFormUrl": os.getenv("DARWIN_FEEDBACK_FORM_URL", ""),
        "appVersion": os.getenv("APP_VERSION", "1.0.0"),
        "trustedProxyEnabled": proxy_on,
        "loginDisclaimer": os.getenv("DEX_LOGIN_DISCLAIMER", ""),
        "iam": {
            "enabled": bool(is_iam_enabled() and _auth.is_auth_enabled()),
            "enforceOnboarding": is_onboarding_enforced(),
        },
    }
    if dex_on:
        config["auth"] = {
            "enabled": True,
            "issuerUrl": os.getenv("DEX_ISSUER_URL", ""),
            "clientId": os.getenv("DEX_CLIENT_ID", "darwin-dashboard"),
            "loginDisclaimer": os.getenv("DEX_LOGIN_DISCLAIMER", ""),
        }
    else:
        config["auth"] = {"enabled": False}
    config["nightwatcher"] = {
        "enabled": os.getenv("NIGHTWATCHER_ENABLED", "false").lower() == "true",
    }
    return config


# =============================================================================
# WebSocket Endpoint (UI real-time communication)
# =============================================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time UI communication. Delegates to DashboardWSAdapter."""
    adapter = getattr(app.state, 'dashboard_adapter', None)
    if not adapter:
        await websocket.close(code=1013, reason="Dashboard adapter not initialized")
        return
    await adapter.websocket_handler(websocket)


# =============================================================================
# Agent WebSocket Endpoint (sidecar connections -- reversed WS direction)
# =============================================================================

@app.websocket("/agent/ws")
async def agent_ws_endpoint(websocket: WebSocket):
    """WebSocket endpoint for agent sidecar connections (reverse mode)."""
    registry = getattr(app.state, 'agent_registry', None)
    bridge = getattr(app.state, 'task_bridge', None)
    if not registry or not bridge:
        await websocket.close(code=1013, reason="Registry not initialized")
        return
    from .dependencies import _blackboard
    from .agents.agent_session_store import AgentSessionStore
    brain = getattr(app.state, 'brain', None)
    on_wake = brain.handle_wake_task if brain else None
    session_store = AgentSessionStore(_blackboard.redis) if _blackboard else None
    token_port = get_task_token_port() or getattr(app.state, "task_token_port", None)
    await agent_websocket_handler(
        websocket, registry, bridge,
        blackboard=_blackboard, on_wake=on_wake, session_store=session_store,
        token_port=token_port,
    )


# =============================================================================
# Agent Registry REST Endpoint
# =============================================================================

@app.get("/api/agents", tags=["agents"])
async def list_agents(
    request: Request,
    caller: PrincipalContext = Depends(require_tenant_read),
) -> list[dict]:
    """Connected agent sidecars with role, status, and current event (tenant-filtered)."""
    registry = getattr(app.state, "agent_registry", None)
    if not registry:
        return []
    agents = await registry.list_agents()
    from .dependencies import _blackboard
    from .routes.tenant_http_helpers import filter_items_for_request, is_tenant_iam_active
    if not is_tenant_iam_active() or _blackboard is None:
        return agents
    ev_cache: dict[str, Any] = {}
    out: list[dict] = []
    for a in agents:
        bound_eid = a.get("bound_event_id")
        curr_eid = a.get("current_event_id")
        eid = bound_eid or curr_eid
        if eid:
            if eid not in ev_cache:
                ev_cache[eid] = await _blackboard.get_event(eid)
            ev = ev_cache[eid]
            if ev is not None and not filter_items_for_request(request, caller, [ev]):
                if bound_eid:
                    continue
                a = {**a, "current_event_id": None, "current_task_id": None}
        out.append(a)
    return out


# =============================================================================
# Mount Routers
# =============================================================================

app.include_router(telemetry_router)
app.include_router(topology_router)
app.include_router(flow_router)
app.include_router(queue_router)
app.include_router(notebook_router)
app.include_router(observations_router)
app.include_router(observations_global_router)
app.include_router(observations_mgmt_router)
app.include_router(cognitive_graph_router)
app.include_router(journal_router)
app.include_router(chat_router)
app.include_router(events_router)
app.include_router(feedback_router)
app.include_router(reports_router)
app.include_router(incidents_router)
app.include_router(kargo_router)
app.include_router(jira_router)
app.include_router(iam_router)
app.include_router(auth_me_router)
if DEX_ENABLED:
    app.include_router(dex_proxy_router)
if is_auth_enabled():
    app.include_router(timekeeper_router)
    app.include_router(shifts_router)
    app.include_router(knowledge_graph_router)


# =============================================================================
# API Info
# =============================================================================

@app.get("/info", tags=["info"])
async def api_info() -> dict:
    """Get API information and available endpoints."""
    return {
        "name": "Darwin Blackboard",
        "version": "1.0.0",
        "description": "Central nervous system for autonomous infrastructure management",
        "endpoints": {
            "health": "GET /health",
            "config": "GET /config",
            "chat": "POST /chat/",
            "queue": {
                "active": "GET /queue/active",
                "get": "GET /queue/{event_id}",
                "turns": "GET /queue/{event_id}/turns",
                "approve": "POST /queue/{event_id}/approve",
                "reject": "POST /queue/{event_id}/reject",
                "close": "POST /queue/{event_id}/close",
                "closed": "GET /queue/closed/list",
                "headhunter_pending": "GET /queue/headhunter/pending",
            },
            "reports": {
                "list": "GET /reports/list",
                "search": "GET /reports/search",
                "get": "GET /reports/{event_id}",
            },
            "topology": {
                "list": "GET /topology/",
                "graph": "GET /topology/graph",
                "mermaid": "GET /topology/mermaid",
            },
            "flow": {
                "overview": "GET /flow",
                "event": "GET /flow/{event_id}",
            },
            "events": "GET /events/",
            "feedback": "POST /feedback",
            "journal": "GET /api/journal",
            "agents": "GET /api/agents",
            "timekeeper": "POST|GET /api/timekeeper",
            "shifts": "GET /shifts/list",
            "incidents": "GET /incidents/list",
            "kargo": "GET /api/kargo/stages",
            "telemetry": "GET /telemetry/llm",
        },
        "websocket": {
            "dashboard": "WS /ws",
            "agents": "WS /agent/ws",
        },
        "ui": "GET / (React Dashboard)",
    }


# =============================================================================
# Skills Version (diagnostics)
# =============================================================================

@app.get("/skills/version", tags=["diagnostics"])
async def skills_version():
    """Return current brain skills version and reconciler sync state."""
    from .state.redis_client import get_redis
    redis = await get_redis()
    version = await redis.get("darwin:skills:version")
    sync_state = await redis.hgetall("darwin:skills:sync_state") if version else {}
    last_error = sync_state.get("last_error", "")
    return {
        "version": version,
        "source": "redis" if version else "filesystem",
        "last_success_at": sync_state.get("last_success_at"),
        "file_count": sync_state.get("file_count"),
        "last_error": last_error.split(":", 1)[0] if last_error else None,
    }


# =============================================================================
# Static Files (React SPA) - MUST be mounted LAST
# =============================================================================
# Mount static assets (JS, CSS, images) at root, then add SPA fallback
# for client-side routes (/callback, /reports, /guide, etc.)
static_dir = Path(__file__).parent.parent / "ui" / "dist"
if static_dir.exists():
    app.mount("/assets", StaticFiles(directory=str(static_dir / "assets")), name="static-assets")

    _index_html = (static_dir / "index.html").read_bytes()

    @app.get("/{path:path}", include_in_schema=False)
    async def spa_fallback(path: str):
        if path.startswith("api/"):
            from starlette.responses import JSONResponse
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        file_path = static_dir / path
        if file_path.is_file():
            from starlette.responses import FileResponse
            return FileResponse(file_path)
        from starlette.responses import HTMLResponse
        return HTMLResponse(content=_index_html)
