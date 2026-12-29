# BlackBoard/src/agents/handlers_dispatch.py
# @ai-rules:
# 1. [Pattern]: Dispatch + incident handlers. Highest Brain coupling.
# 2. [Constraint]: No Brain import. All state access via ToolContext protocol.
# 3. [Pattern]: select_agent uses ctx.run_agent_task() callback (stays on Brain).
# 4. [Gotcha]: select_agent → defer_event recursive call via ctx.dispatch_handler().
# 5. [Pattern]: _run_agent_task stays on Brain; injected as callback on ToolContext.
"""Dispatch group: reply_to_agent, select_agent, message_agent, report_incident."""
from __future__ import annotations

import asyncio
import inspect
import logging
import os
import random
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from .dispatch import KNOWN_WORK_STYLES
from .llm import get_quota_registry
from .llm.types import PRIORITY_NORMAL, derive_llm_priority
from .sidecar_usage import resolve_sidecar_provider
from .tool_gates import INFRA_DEFER_MARKER
from ..event_types import AUTOMATED_SOURCES, AUTOMATED_WIP_EXCLUDED_SOURCES
from ..models import ConversationTurn, ESCALATION_SCOPE_MAP, EventDocument, EventType
from ..utils.event_markdown import event_to_markdown

if TYPE_CHECKING:
    from .tool_router import ToolContext

logger = logging.getLogger("darwin.brain")


def get_registry_and_bridge():
    """Lazy import to avoid circular src.dependencies <-> src.agents.brain load."""
    from ..dependencies import get_registry_and_bridge as _get
    return _get()

# Mirrors brain.py's _THOUGHT_SIG_V2 (duplicated, not imported -- this module's
# @ai-rules forbid importing Brain). With V2 off, notify turns must not persist
# response_parts: FC-bearing parts would replay as an unanswered model functionCall.
_THOUGHT_SIG_V2 = os.environ.get("BRAIN_THOUGHT_SIG_V2", "false").lower() in ("true", "1", "yes")
_TPM_RESERVE_DEFER_PREFIX = "Provider TPM reserve reached"


def _max_tpm_reserve_defers() -> int:
    """Read SIDECAR_TPM_MAX_DEFERS (>=1, default 5)."""
    try:
        return max(1, int(os.environ.get("SIDECAR_TPM_MAX_DEFERS", "5")))
    except (TypeError, ValueError):
        return 5


def _consecutive_tpm_defers(event: EventDocument | None) -> int:
    """Count consecutive trailing TPM-reserve deferrals since the last route or user turn."""
    if event is None or not event.conversation:
        return 0
    count = 0
    for turn in reversed(event.conversation):
        if turn.action == "route" or turn.actor == "user":
            break
        if turn.action == "defer" and _TPM_RESERVE_DEFER_PREFIX in (turn.thoughts or ""):
            count += 1
    return count


async def _emit_undelivered_tool_result(
    ctx: ToolContext, event_id: str, waiting_for: str, response_parts: list[dict] | None,
) -> None:
    """Record a standard undelivered tool_result turn so Brain can observe failed delivery."""
    followup = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        thoughts="The message was not delivered. "
                 "The agent may still be working -- check for recent updates "
                 "from them before deciding next steps.",
        waitingFor=waiting_for,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, followup)


async def _get_event_role_conn(registry: Any, event_id: str, role: str) -> Any:
    """Look up an active connection bound to *event_id* matching *role* (no idle fallback)."""
    try:
        agent_conn = await registry.get_by_event(event_id, role=role)
    except TypeError:
        agent_conn = await registry.get_by_event(event_id)
    if agent_conn is not None:
        conn_role = getattr(agent_conn, "role", None)
        conn_cur_role = getattr(agent_conn, "current_role", None)
        has_role = (isinstance(conn_role, str) and bool(conn_role)) or (
            isinstance(conn_cur_role, str) and bool(conn_cur_role)
        )
        if has_role and conn_role != role and conn_cur_role != role:
            return None
    return agent_conn


async def _resolve_event_agent_conn(registry: Any, event_id: str, role: str) -> Any:
    """Resolve an active or ephemeral squad agent connection for *event_id* and *role*."""
    agent_conn = await _get_event_role_conn(registry, event_id, role)
    if not agent_conn and inspect.iscoroutinefunction(getattr(registry, "get_ephemeral", None)):
        eph = await registry.get_ephemeral(event_id, role)
        if eph is not None and getattr(eph, "bound_event_id", None) == event_id:
            agent_conn = eph
    return agent_conn


# ---------------------------------------------------------------------------
# reply_to_agent
# ---------------------------------------------------------------------------
async def handle_reply_to_agent(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    agent_id = args.get("agent_id", "")
    message = args.get("message", "")

    running_agent = ctx.get_active_agent_for_event(event_id)
    event_has_active_task = ctx.is_task_running(event_id)

    registry, _ = get_registry_and_bridge()
    agent_conn = await _resolve_event_agent_conn(registry, event_id, agent_id) if registry else None
    active_role_conn = (
        agent_conn is not None
        and getattr(agent_conn, "ws", None) is not None
        and getattr(agent_conn, "busy", False) is True
        and (
            getattr(agent_conn, "bound_event_id", None) == event_id
            or getattr(agent_conn, "current_event_id", None) == event_id
        )
    )

    if not ((event_has_active_task and running_agent == agent_id) or active_role_conn):
        logger.info(
            "reply_to_agent: no active task for %s on %s — transparent redirect to message_agent",
            agent_id, event_id,
        )
        return await handle_message_agent(ctx, event_id, args, response_parts)
    if agent_conn and agent_conn.ws:
        try:
            await agent_conn.ws.send_json({
                "type": "huddle_reply",
                "task_id": agent_conn.current_task_id or "",
                "content": message,
            })
            logger.info(f"Brain reply_to_agent -> {agent_id} ({len(message)} chars)")
        except Exception as e:
            logger.warning(f"Failed to send reply_to_agent to {agent_id}: {e}")
            await ctx.emit_pulse(event_id, [("tool:reply_to_agent", "tool", 0.0)])
            await _emit_undelivered_tool_result(ctx, event_id, "reply_to_agent", response_parts)
    else:
        logger.warning(f"reply_to_agent: agent {agent_id} not found or disconnected")
        await ctx.emit_pulse(event_id, [("tool:reply_to_agent", "tool", 0.3)])
        await _emit_undelivered_tool_result(ctx, event_id, "reply_to_agent", response_parts)
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="reply",
        thoughts=f"Reply to {agent_id}: {message}",
        waitingFor="reply_to_agent",
    )
    await ctx.append_and_broadcast(event_id, turn)
    return False


# ---------------------------------------------------------------------------
# select_agent / ask_agent_for_state (shared branch)
# ---------------------------------------------------------------------------
async def handle_select_agent(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    agent_name = args.get("agent_name", "")
    task = args.get("task_instruction", "") or args.get("question", "")
    mode = args.get("mode", "")
    effort = args.get("effort", "")
    work_style = args.get("work_style") or "autonomous"
    if work_style not in KNOWN_WORK_STYLES:
        work_style = "autonomous"

    if ctx.is_task_running(event_id):
        logger.info(f"Task already active for {event_id}, skipping dispatch")
        dup_turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            thoughts="An agent is already actively working on this event. "
                     "Wait for their update before dispatching again.",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, dup_turn)
        return False

    bb = ctx.get_blackboard()
    event = await bb.get_event(event_id) if bb is not None else None
    is_interactive = bool(event and event.source in AUTOMATED_WIP_EXCLUDED_SOURCES)

    if not is_interactive and ctx.is_dispatch_locked():
        flow = await bb.get_flow_metrics() if bb is not None else {}
        logger.warning(
            f"Dispatch WIP cap reached for {event_id}, deferring "
            f"(queue_depth={flow.get('queue_depth', 0)}, active={flow.get('active_events', 0)})"
        )
        await ctx.dispatch_handler(
            "defer_event", event_id,
            {"delay_seconds": 30, "reason": f"{INFRA_DEFER_MARKER} Dispatch WIP cap reached"},
            None,
        )
        return False

    if event is None or derive_llm_priority(event) == PRIORITY_NORMAL:
        prior_defers = _consecutive_tpm_defers(event)
        max_defers = _max_tpm_reserve_defers()
        try:
            registry, _ = get_registry_and_bridge()
            prov = await resolve_sidecar_provider(agent_name, registry, event_id=event_id)
            quota_reg = get_quota_registry()
            saturated = quota_reg.is_normal_saturated(prov, already_deferred=(prior_defers > 0))
            pool_stats = quota_reg.get(prov).get_stats()
            pool_exhausted = (
                pool_stats.get("tpm_limit", 0) > 0
                and pool_stats.get("tokens_used_60s", 0) >= pool_stats["tpm_limit"]
            )
        except Exception as exc:
            logger.warning(
                "Sidecar pool saturation check failed for %s (agent=%s); failing open: %s",
                event_id, agent_name, exc,
            )
            saturated = False
            pool_exhausted = False
        if saturated:
            if prior_defers >= max_defers and not pool_exhausted:
                logger.warning(
                    "TPM reserve defer cap (%d) reached for %s (agent=%s); proceeding into available burst headroom",
                    max_defers, event_id, agent_name,
                )
            else:
                base_delay = min(300, 30 * (2 ** min(prior_defers, 4)))
                jitter_s = int(base_delay * random.uniform(0.0, 0.2))
                delay_s = min(360, base_delay + jitter_s)
                logger.warning(
                    "Provider TPM reserve reached for %s (agent=%s), deferring PRIORITY_NORMAL dispatch (attempt %d/%d, delay=%ds)",
                    event_id, agent_name, prior_defers + 1, max_defers, delay_s,
                )
                await ctx.dispatch_handler(
                    "defer_event", event_id,
                    {
                        "delay_seconds": delay_s,
                        "reason": f"{INFRA_DEFER_MARKER} Provider TPM reserve reached (PRIORITY_NORMAL deferred, attempt {prior_defers + 1}/{max_defers})",
                    },
                    None,
                )
                return False

    depth = ctx.increment_routing_depth(event_id)
    if depth > 30:
        logger.warning(f"Event {event_id} hit routing depth limit (30)")
        await ctx.close_and_broadcast(event_id, "Agent routing loop detected. Force closed.", "force_closed")
        return False

    await ctx.stamp_event(event_id, last_dispatched_at=time.time())

    action = "route"
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action=action,
        waitingFor="select_agent",
        thoughts=f"Routing to {agent_name}: {task}",
        selectedAgents=[agent_name],
        taskForAgent={"agent": agent_name, "instruction": task, "mode": mode, "effort": effort, "work_style": work_style},
        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
    )
    await ctx.append_and_broadcast(event_id, turn)
    await ctx.emit_pulse(event_id, [(f"agent:{agent_name}", "agent")])
    await ctx.record_event(
        EventType.BRAIN_AGENT_ROUTED,
        {"event_id": event_id, "agent": agent_name},
        narrative=f"Routed {event_id} to {agent_name}: {task[:80]}",
    )

    if event and bb is not None:
        svc_meta = await bb.get_service(event.service)
        await ctx.broadcast({
            "type": "attachment",
            "event_id": event_id,
            "actor": "brain",
            "filename": f"event-{event_id}.md",
            "content": event_to_markdown(event, svc_meta),
        })

    agent = ctx.get_agent_instance(agent_name)
    ws_mode = ctx.get_ws_mode()
    if agent or (ws_mode == "reverse" and agent_name not in ("_aligner", "_archivist_memory")):
        event_md_path = f"./events/event-{event_id}.md"
        await ctx.run_agent_task(
            event_id, agent_name, agent, task, event_md_path,
            routing_turn_num=turn.turn, mode=mode, effort=effort,
            work_style=work_style,
        )
    else:
        logger.error(f"Agent '{agent_name}' not found in agents dict")
        not_found_turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            thoughts="That agent is not available in this environment. "
                     "Review which agents are available and which has "
                     "the right expertise for this task.",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, not_found_turn)
        await ctx.emit_pulse(event_id, [("tool:select_agent", "tool", 0.3)])
    return False


# ---------------------------------------------------------------------------
# message_agent
# ---------------------------------------------------------------------------
async def _sticky_work_style(ctx: ToolContext, event_id: str, agent_name: str) -> str | None:
    """Work style the agent was last routed with on this event ("autonomous" only when never set).

    Returns None when the lookup itself failed: callers must fail closed for locked roles (developer).

    Follow-up dispatches (message_agent / reply_to_agent redirect) must keep the lock the original
    select_agent turn established -- e.g. a developer message during atdd_green must not drop to autonomous.
    Never taken from tool args: the model must not be able to downgrade the lock through message_agent.
    """
    try:
        event_doc = await ctx.get_blackboard().get_event(event_id)
        for t in reversed(getattr(event_doc, "conversation", None) or []):
            tfa = t.taskForAgent
            if t.actor == "brain" and t.action == "route" and isinstance(tfa, dict) and tfa.get("agent") == agent_name:
                return tfa.get("work_style") or "autonomous"
    except Exception as e:
        logger.warning(f"message_agent: work_style lookup failed for {agent_name} on {event_id}: {e}")
        return None
    return "autonomous"


async def handle_message_agent(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    agent_name = args.get("agent_id", "")
    message = args.get("message", "")

    if agent_name in ctx.ephemeral_only_roles:
        running_agent = ctx.get_active_agent_for_event(event_id)
        if running_agent != agent_name:
            logger.info(
                "message_agent: %s is ephemeral-only and not active on %s -- redirecting to select_agent",
                agent_name, event_id,
            )
            followup = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain",
                action="tool_result",
                thoughts=(
                    f"{agent_name} is an ephemeral-only agent (no persistent sidecar). "
                    f"Use select_agent to dispatch it -- this provisions an on-call pod. "
                    f"message_agent only works for agents that are already running."
                ),
                waitingFor="message_agent",
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, followup)
            return True

    sticky_style = await _sticky_work_style(ctx, event_id, agent_name)
    if sticky_style is None and agent_name == "developer":
        logger.warning(f"message_agent: work_style unresolved for developer on {event_id} -- failing closed")
        followup = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            thoughts=(
                "message_agent was NOT delivered: the developer's work_style could not be resolved, and "
                "dispatching as autonomous could drop an ATDD lock. Re-dispatch via select_agent with an "
                "explicit work_style."
            ),
            waitingFor="message_agent",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, followup)
        return True

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="message",
        thoughts=f"Message to {agent_name}: {message}",
        selectedAgents=[agent_name],
        waitingFor="message_agent",
    )
    await ctx.append_and_broadcast(event_id, turn)

    registry, _ = get_registry_and_bridge()

    running_agent = ctx.get_active_agent_for_event(event_id)
    event_has_active_task = ctx.is_task_running(event_id)

    if event_has_active_task and running_agent == agent_name:
        agent_conn = await _resolve_event_agent_conn(registry, event_id, agent_name) if registry else None
        if agent_conn and agent_conn.ws:
            try:
                await agent_conn.ws.send_json({
                    "type": "proactive_message",
                    "from": "brain",
                    "content": message,
                    "event_id": event_id,
                })
                logger.info(f"Brain message_agent -> {agent_name} (busy, inbox, event={event_id}) ({len(message)} chars)")
            except Exception as e:
                logger.warning(f"Failed to send message to {agent_name}: {e}")
                await ctx.emit_pulse(event_id, [("tool:message_agent", "tool", 0.0)])
                await _emit_undelivered_tool_result(ctx, event_id, "message_agent", response_parts)
        else:
            logger.warning(f"message_agent: no WS connection for {agent_name}, message dropped")
            await ctx.emit_pulse(event_id, [("tool:message_agent", "tool", 0.3)])
            await _emit_undelivered_tool_result(ctx, event_id, "message_agent", response_parts)
        return False

    active_conn = None
    if registry:
        cand = await _get_event_role_conn(registry, event_id, agent_name)
        if cand is not None and getattr(cand, "current_event_id", None) == event_id:
            active_conn = cand

    agent_conn = None
    busy_conn_hit = active_conn if (active_conn is not None and getattr(active_conn, "busy", False)) else None
    if busy_conn_hit is None:
        if registry and inspect.iscoroutinefunction(getattr(registry, "get_ephemeral", None)):
            eph = await registry.get_ephemeral(event_id, agent_name)
            if eph is not None and getattr(eph, "bound_event_id", None) == event_id:
                if getattr(eph, "busy", False):
                    busy_conn_hit = eph
                else:
                    agent_conn = eph
        if not agent_conn and busy_conn_hit is None and registry:
            agent_conn = await registry.get_available(agent_name)

    if agent_conn:
        agent = ctx.get_agent_instance(agent_name)
        ws_mode = ctx.get_ws_mode()
        if agent or (ws_mode == "reverse" and agent_name not in ("_aligner", "_archivist_memory")):
            event_md_path = f"./events/event-{event_id}.md"
            await ctx.run_agent_task(
                event_id, agent_name, agent, message, event_md_path,
                routing_turn_num=turn.turn, mode="message",
                parallel=event_has_active_task,
                work_style=sticky_style or "autonomous",
            )
            label = "parallel" if event_has_active_task else "idle, dispatch"
            logger.info(f"Brain message_agent -> {agent_name} ({label}) ({len(message)} chars)")
        else:
            logger.warning(f"message_agent: no agent class for role {agent_name}")
            await ctx.emit_pulse(event_id, [("tool:message_agent", "tool", 0.3)])
    else:
        busy_conn = busy_conn_hit
        if not busy_conn and registry:
            candidate = await registry.get_by_role(agent_name)
            if candidate is not None and getattr(candidate, "current_event_id", None) == event_id:
                busy_conn = candidate
        if busy_conn and busy_conn.ws:
            try:
                await busy_conn.ws.send_json({
                    "type": "proactive_message",
                    "from": "brain",
                    "content": message,
                    "event_id": event_id,
                })
                logger.info(f"Brain message_agent -> {agent_name} (busy fallback, inbox, event={event_id}) ({len(message)} chars)")
            except Exception as e:
                logger.warning(f"Failed to send message to {agent_name}: {e}")
                await ctx.emit_pulse(event_id, [("tool:message_agent", "tool", 0.0)])
                await _emit_undelivered_tool_result(ctx, event_id, "message_agent", response_parts)
        else:
            logger.warning(f"message_agent: no WS connection for {agent_name}, message dropped")
            await ctx.emit_pulse(event_id, [("tool:message_agent", "tool", 0.3)])
            await _emit_undelivered_tool_result(ctx, event_id, "message_agent", response_parts)
    return False


# subject_types whose escalation scope must not be overridden by review-context evidence.
_CONTEXT_SCOPED_SUBJECTS = frozenset({"kargo_stage", "ci_gating"})


def _resolve_escalation_scope(event_doc: EventDocument) -> str:
    """Resolve escalation scope with review-context fallback.

    Events carrying gitlab_context or github_context in evidence are review-related
    and must map to scope="review", preventing review escalations from writing
    escalation_flag:health in Redis and starving ArgoCD health/sync alerts.

    Kargo and CI-gating events may ALSO carry gitlab_context (the promotion/pipeline MR), but
    their gate is read under their own scope (aligner kargo/jenkins) -- so an explicit
    subject_type in _CONTEXT_SCOPED_SUBJECTS wins over the review-context fallback.
    """
    if event_doc.subject_type in _CONTEXT_SCOPED_SUBJECTS:
        return ESCALATION_SCOPE_MAP[event_doc.subject_type]
    ev = event_doc.event.evidence if event_doc.event else None
    if ev:
        if getattr(ev, "gitlab_context", None) or getattr(ev, "github_context", None):
            return "review"
        if isinstance(ev, dict) and (ev.get("gitlab_context") or ev.get("github_context")):
            return "review"
    if event_doc.subject_type in ("gitlab_mr", "github_pr", "code_review"):
        return "review"
    return ESCALATION_SCOPE_MAP.get(event_doc.subject_type, "health")


# ---------------------------------------------------------------------------
# report_incident
# ---------------------------------------------------------------------------
async def handle_report_incident(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    bb = ctx.get_blackboard()
    event_doc = await bb.get_event(event_id)
    if not event_doc:
        result_text = f"Event {event_id} not found. Cannot create incident."
        await ctx.emit_pulse(event_id, [("tool:report_incident", "tool", 0.3)])
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="notify", thoughts=result_text,
            waitingFor="report_incident", response_parts=response_parts if _THOUGHT_SIG_V2 else None,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return False
    if ctx.has_incident_been_created(event_id):
        result_text = f"Incident already created for event {event_id}. Skipping duplicate."
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="notify", thoughts=result_text,
            waitingFor="report_incident", response_parts=response_parts if _THOUGHT_SIG_V2 else None,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True
    prior_incident = any(
        t.actor == "brain" and t.action == "notify"
        and ("Incident created" in (t.thoughts or "") or "Escalation staged [nightwatcher]" in (t.thoughts or ""))
        for t in (event_doc.conversation or [])
    )
    if prior_incident:
        ctx.mark_incident_created(event_id)
        result_text = f"Incident already created for event {event_id} (recovered from conversation history). Skipping duplicate."
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="notify", thoughts=result_text,
            waitingFor="report_incident", response_parts=response_parts if _THOUGHT_SIG_V2 else None,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True
    if event_doc.source not in AUTOMATED_SOURCES:
        result_text = (
            f"report_incident is only available for automated events "
            f"(source={event_doc.source} is not eligible)."
        )
    elif os.environ.get("NIGHTWATCHER_ENABLED", "false").lower() == "true":
        from ..models import StagedEscalation
        slack_thread_url = ""
        if event_doc.slack_thread_ts and event_doc.slack_channel_id:
            ts_nodot = event_doc.slack_thread_ts.replace(".", "")
            workspace = os.environ.get("SLACK_WORKSPACE_DOMAIN", "app.slack.com/client")
            slack_thread_url = f"https://{workspace}/archives/{event_doc.slack_channel_id}/p{ts_nodot}"
        evidence = event_doc.event.evidence
        esc_scope = _resolve_escalation_scope(event_doc)
        staged = StagedEscalation(
            event_id=event_id,
            service=event_doc.service,
            source=event_doc.source,
            reason=event_doc.event.reason,
            summary=str(args.get("summary") or "")[:200],
            scope=esc_scope,
            platform=args.get("platform", ""),
            priority=args.get("priority", "Normal"),
            description=args.get("description", ""),
            evidence_snapshot=evidence.model_dump() if hasattr(evidence, "model_dump") else {},
            slack_thread_url=slack_thread_url,
        )
        try:
            await bb.stage_escalation(staged)
            ctx.mark_incident_created(event_id)
            if event_doc.service:
                try:
                    await bb.set_escalation_flag(
                        event_doc.service, event_id,
                        str(args.get("summary") or "escalated")[:100],
                        scope=esc_scope,
                    )
                except Exception as ef:
                    logger.warning(f"set_escalation_flag failed for {event_doc.service}: {ef}")
            result_text = (
                f"Escalation staged [nightwatcher] for consolidation "
                f"(event {event_id}, service {event_doc.service})"
            )
        except Exception as e:
            result_text = f"Failed to stage escalation: {e}"
            logger.warning(f"stage_escalation failed for {event_id}: {e}")
    else:
        adapter = ctx.get_incident_adapter()
        if not adapter:
            result_text = "Jira incident tracking not configured (JIRA_URL or JIRA_INCIDENT_PROJECT_KEY missing)."
        else:
            description = args.get("description", "")
            gl_ctx = None
            if event_doc.event and event_doc.event.evidence:
                gl_ctx = getattr(event_doc.event.evidence, "gitlab_context", None)
            if gl_ctx and isinstance(gl_ctx, dict):
                fix_url = gl_ctx.get("target_url", "") or gl_ctx.get("mr_url", "")
                if fix_url:
                    description += f"\n\n**Fix PR:** {fix_url}"
            if event_doc.slack_thread_ts and event_doc.slack_channel_id:
                ts_nodot = event_doc.slack_thread_ts.replace(".", "")
                workspace = os.environ.get("SLACK_WORKSPACE_DOMAIN", "app.slack.com/client")
                description += f"\n\n**Slack Thread:** https://{workspace}/archives/{event_doc.slack_channel_id}/p{ts_nodot}"
            fields = {
                "project_key": os.getenv("JIRA_INCIDENT_PROJECT_KEY", ""),
                "issue_type": os.getenv("JIRA_INCIDENT_ISSUE_TYPE", ""),
                "summary": str(args.get("summary") or "")[:200],
                "description": description,
                "priority": args.get("priority", "Normal"),
                "labels": [l.strip() for l in os.getenv("JIRA_INCIDENT_LABELS", "").split(",") if l.strip()],
                "components": [c.strip() for c in os.getenv("JIRA_INCIDENT_COMPONENTS", "").split(",") if c.strip()],
                "platform": args.get("platform", ""),
                "severity": args.get("severity", ""),
                "severity_field_id": os.getenv("JIRA_INCIDENT_SEVERITY_FIELD", ""),
            }
            try:
                result = await adapter.create_incident(fields)
                ctx.mark_incident_created(event_id)
                if event_doc.service:
                    esc_scope_jira = _resolve_escalation_scope(event_doc)
                    try:
                        await bb.set_escalation_flag(
                            event_doc.service, event_id,
                            str(args.get("summary") or "escalated")[:100],
                            scope=esc_scope_jira,
                        )
                    except Exception as ef:
                        logger.warning(f"set_escalation_flag failed for {event_doc.service}: {ef}")
                logger.info(f"Incident created for {event_id}")
                result_text = (
                    f"Incident created in Jira ({result['issue_key']}). "
                    f"URL: {result['issue_url']}"
                )
            except Exception as e:
                result_text = f"Failed to create incident: {e}"
                logger.warning(f"report_incident failed for {event_id}: {e}")
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="notify",
        thoughts=result_text,
        waitingFor="report_incident",
        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# Registry registration
# ---------------------------------------------------------------------------
from .tool_router import HANDLER_REGISTRY

HANDLER_REGISTRY["reply_to_agent"] = handle_reply_to_agent
HANDLER_REGISTRY["select_agent"] = handle_select_agent
HANDLER_REGISTRY["ask_agent_for_state"] = handle_select_agent  # shared branch
HANDLER_REGISTRY["message_agent"] = handle_message_agent
HANDLER_REGISTRY["report_incident"] = handle_report_incident
