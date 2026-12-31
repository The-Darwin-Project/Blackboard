# BlackBoard/src/routes/flow.py
# @ai-rules:
# 1. [Pattern]: Flow observability endpoints (/flow, /flow/history, /flow/{event_id}) extracted from main.py.
# 2. [Gotcha]: Reads dependencies._blackboard / dependencies.get_brain() at call time (via `from .. import dependencies`)
#    so tests patching dependencies._blackboard / dependencies._brain observe overrides cleanly.
# 3. [Constraint]: Static routes /flow/history and /flow/redis MUST stay registered before /flow/{event_id}.
"""Flow observability routes (leading indicators and value-stream timing)."""
from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import dependencies
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.models import PrincipalContext
from ..models import FlowMetricsResponse, FlowSnapshot
from ..observers.flow_collector import default_redis_health
from ..state.wip_meta import count_interactive_sessions, fetch_active_events_meta
from .tenant_http_helpers import assert_can_view_item_or_403, authorized_team_slugs

logger = logging.getLogger(__name__)

router = APIRouter(tags=["flow"])


@router.get("/flow", response_model=FlowMetricsResponse)
async def get_flow_metrics(
    _caller: PrincipalContext = Depends(require_tenant_read),
) -> FlowMetricsResponse:
    """Flow health metrics -- leading indicators for system throughput.

    Separate from /health (which stays zero-Redis for K8s probes).
    Returns queue depth, active events, and per-role agent utilization.
    """
    blackboard = dependencies._blackboard
    flow = {"queue_depth": 0, "active_events": 0}
    if blackboard is not None:
        flow = await blackboard.get_flow_metrics()

    busy = 0
    idle = 0
    by_role: dict[str, dict[str, int]] = {}
    try:
        registry, _ = dependencies.get_registry_and_bridge()
        if registry:
            agents = await registry.list_agents()
            for a in agents:
                role = a.get("role", "unknown")
                if role not in by_role:
                    by_role[role] = {"busy": 0, "idle": 0}
                if a.get("busy"):
                    busy += 1
                    by_role[role]["busy"] += 1
                else:
                    idle += 1
                    by_role[role]["idle"] += 1
    except Exception:
        pass

    staleness_guards: list[dict] = []
    active_subs = 0
    brain = None
    try:
        brain = await dependencies.get_brain()
        if brain:
            staleness_guards = brain.get_staleness_guard_metrics()
            active_subs = brain.get_active_subscription_count()
    except Exception:
        pass

    # Read latest persisted snapshot for enriched fields (O(1) Redis op)
    latest = None
    try:
        if blackboard is not None:
            latest = await blackboard.get_latest_flow_snapshot()
    except Exception as exc:
        logger.warning("Flow enrichment from snapshot failed: %s", exc)

    hh_pending, hh_gl_pending, hh_gh_pending, hh_jira_pending = 0, 0, 0, 0
    hh_gl_breaker, hh_gh_breaker, hh_jira_breaker = "closed", "closed", "closed"
    aligner_pending_count = 0
    wip_used = 0
    wip_cap = int(os.getenv("MAX_ACTIVE_EVENTS", "20"))
    try:
        if brain is None:
            brain = await dependencies.get_brain()
        hh = brain.agents.get("_headhunter") if brain else None
        if hh:
            hh_pending, hh_gl_pending, hh_gh_pending, hh_gl_breaker, hh_gh_breaker = (
                hh.pending_count,
                hh.gitlab_pending_count,
                hh.github_pending_count,
                hh.gitlab_breaker_state,
                hh.github_breaker_state,
            )
            raw_jira_pending = getattr(hh, "jira_pending_count", 0)
            hh_jira_pending = (
                raw_jira_pending
                if isinstance(raw_jira_pending, int) and not isinstance(raw_jira_pending, bool)
                else 0
            )
            raw_jira_breaker = getattr(hh, "jira_breaker_state", "closed")
            hh_jira_breaker = (
                raw_jira_breaker
                if isinstance(raw_jira_breaker, str) and raw_jira_breaker
                else "closed"
            )
        aligner_ref = brain.agents.get("_aligner") if brain else None
        if aligner_ref:
            aligner_pending_count = aligner_ref.pending_count
        if brain:
            wip_used = await brain.count_global_wip()
    except Exception:
        pass
    wip_utilization_pct = (wip_used / wip_cap * 100) if wip_cap > 0 else 0.0
    wip_available = max(0, wip_cap - wip_used)

    jenkins_pending = 0
    jenkins_breaker_open = False
    jenkins_view_unhealthy = False
    try:
        jenkins_ref = brain.agents.get("_jenkins_observer") if brain else None
        if jenkins_ref:
            jenkins_pending = jenkins_ref.pending_count
            jenkins_breaker_open = jenkins_ref.breaker_open
            jenkins_view_unhealthy = jenkins_ref.view_unhealthy
    except Exception:
        pass

    active_user_sessions = 0
    try:
        if blackboard is not None:
            meta_map = await fetch_active_events_meta(blackboard)
            active_user_sessions = count_interactive_sessions(meta_map)
    except Exception:
        pass

    peak_pool_util = latest.peak_pool_utilization_pct if latest else 0.0
    gem_used = latest.gemini_tpm_used if latest else 0
    gem_lim = latest.gemini_tpm_limit if latest else 0
    claude_used = latest.claude_tpm_used if latest else 0
    claude_lim = latest.claude_tpm_limit if latest else 0
    enmaas_used = latest.enmaas_tpm_used if latest else 0
    enmaas_lim = latest.enmaas_tpm_limit if latest else 0
    try:
        from ..agents.llm import get_quota_registry
        all_stats = get_quota_registry().get_all_stats()
        pools = all_stats.get("pools", {})
        g_stats = all_stats.get("global", {})
        enmaas_active = bool(all_stats.get("enmaas_active", False))
        if pools:
            gem = pools.get("vertex_gemini", {})
            cld = pools.get("vertex_claude", {})
            enm = pools.get("enmaas", {})
            peak_pool_util = float(g_stats.get("peak_pool_utilization_pct", 0.0) or 0.0)
            gem_used = int(gem.get("tokens_used_60s", 0) or 0)
            gem_lim = int(gem.get("tpm_limit", 0) or 0)
            claude_used = int(cld.get("tokens_used_60s", 0) or 0)
            claude_lim = int(cld.get("tpm_limit", 0) or 0)
            enmaas_used = int(enm.get("tokens_used_60s", 0) or 0)
            enmaas_lim = int(enm.get("tpm_limit", 0) or 0) if enmaas_active else 0
    except Exception:
        pass

    raw_wip = dict(getattr(latest, "wip_by_team", None) or {}) if latest else {}
    allowed_teams = authorized_team_slugs(_caller)
    wip_by_team = raw_wip if allowed_teams is None else {k: v for k, v in raw_wip.items() if k in allowed_teams}

    return FlowMetricsResponse(
        queue_depth=flow["queue_depth"],
        active_events=flow["active_events"],
        busy_agents=busy,
        idle_agents=idle,
        active_subscriptions=active_subs,
        avg_event_age_sec=latest.avg_event_age_sec if latest else 0.0,
        deferred_events=latest.deferred_events if latest else 0,
        waiting_approval_events=flow.get("waiting_approval_events", 0),
        headhunter_pending=hh_pending,
        headhunter_gitlab_pending=hh_gl_pending,
        headhunter_github_pending=hh_gh_pending,
        headhunter_gitlab_breaker=hh_gl_breaker,
        headhunter_github_breaker=hh_gh_breaker,
        headhunter_jira_pending=hh_jira_pending,
        headhunter_jira_breaker=hh_jira_breaker,
        aligner_pending=aligner_pending_count,
        jenkins_pending=jenkins_pending,
        jenkins_breaker_open=jenkins_breaker_open,
        jenkins_view_unhealthy=jenkins_view_unhealthy,
        wip_used=wip_used,
        wip_cap=wip_cap,
        wip_utilization_pct=round(wip_utilization_pct, 1),
        wip_available=wip_available,
        avg_reconcile_ms=latest.avg_reconcile_ms if latest else 0.0,
        token_total_60s=latest.token_total_delta if latest else 0,
        token_input_60s=latest.token_input_delta if latest else 0,
        token_cached_60s=latest.token_cached_delta if latest else 0,
        cache_hit_rate_pct=round((latest.token_cached_delta / latest.token_input_delta * 100), 1) if latest and latest.token_input_delta else 0.0,
        brain_cache_hit_rate_pct=round((latest.brain_token_cached_delta / latest.brain_token_input_delta * 100), 1) if latest and latest.brain_token_input_delta else 0.0,
        token_calls_60s=latest.token_calls_delta if latest else 0,
        snapshot_timestamp=latest.timestamp if latest else None,
        agents_by_role=by_role,
        staleness_guards=staleness_guards,
        active_user_sessions=active_user_sessions,
        peak_pool_utilization_pct=peak_pool_util,
        gemini_tpm_used=gem_used,
        gemini_tpm_limit=gem_lim,
        claude_tpm_used=claude_used,
        claude_tpm_limit=claude_lim,
        enmaas_tpm_used=enmaas_used,
        enmaas_tpm_limit=enmaas_lim,
        wip_by_team=wip_by_team,
    )


@router.get("/flow/history", response_model=list[FlowSnapshot])
async def get_flow_history(
    range_seconds: int = Query(3600, ge=60, le=604800),
    caller: PrincipalContext = Depends(require_tenant_read),
) -> list[FlowSnapshot]:
    """Time-series flow snapshots with server-side downsampling for large ranges."""
    blackboard = dependencies._blackboard
    if blackboard is None:
        return []
    snapshots, allowed = await blackboard.get_flow_history(range_seconds=range_seconds), authorized_team_slugs(caller)
    if allowed is None: return snapshots
    return [s.model_copy(update={"wip_by_team": {k: v for k, v in s.wip_by_team.items() if k in allowed}}) if getattr(s, "wip_by_team", None) else s for s in snapshots]


@router.get("/flow/redis")
async def get_flow_redis(
    _caller: PrincipalContext = Depends(require_tenant_read),
) -> dict[str, Any]:
    """Cached zero-I/O Redis and archive health telemetry from FlowCollector."""
    collector = dependencies.get_flow_collector()
    cached = getattr(collector, "redis_health", None) if collector is not None else None
    if isinstance(cached, dict) and cached:
        return dict(cached)
    return default_redis_health()


@router.get("/flow/{event_id}")
async def get_event_flow(event_id: str, caller: PrincipalContext = Depends(require_tenant_read)) -> dict:
    """Value stream breakdown for a single event (404-then-403)."""
    blackboard = dependencies._blackboard
    if blackboard is None: raise HTTPException(status_code=503, detail="Blackboard not initialized")
    event = assert_can_view_item_or_403(caller, await blackboard.get_event(event_id), not_found_detail=f"Event {event_id} not found")

    t = {
        "queued_at": event.queued_at,
        "processing_started_at": event.processing_started_at,
        "last_dispatched_at": event.last_dispatched_at,
        "last_completed_at": event.last_completed_at,
        "closed_at": event.closed_at,
    }

    def delta(a: str, b: str) -> float | None:
        va, vb = t.get(a), t.get(b)
        return round(vb - va, 3) if va is not None and vb is not None else None

    agent_turns = sum(
        1 for turn in event.conversation
        if turn.actor in ("architect", "sysadmin", "developer", "qe", "security_analyst", "code_reviewer", "explorer")
    )

    return {
        "event_id": event_id,
        "timestamps": t,
        "intervals": {
            "queue_wait_s": delta("queued_at", "processing_started_at"),
            "routing_s": delta("processing_started_at", "last_dispatched_at"),
            "execution_s": delta("last_dispatched_at", "last_completed_at"),
            "total_lead_time_s": delta("queued_at", "closed_at"),
        },
        "agent_turns": agent_turns,
    }
