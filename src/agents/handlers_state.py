# BlackBoard/src/agents/handlers_state.py
# @ai-rules:
# 1. [Pattern]: Group B+E "wait-state + subscription + close" handlers. Full ToolContext mutation.
# 2. [Constraint]: No Brain import. All state access via ToolContext protocol.
# 3. [Pattern]: Every handler returns bool (True = re-invoke LLM, False = stop).
# 4. [Constraint]: Called within per-event asyncio.Lock — MUST NOT re-acquire.
# 5. [Gotcha]: defer_event uses ctx.get_blackboard().defer_event_status() (not raw Redis).
# 6. [Gotcha]: close_event delegates to ctx.close_and_broadcast() which stays on Brain.
# 7. [Pattern]: close_event has pessimistic re-check — re-fetches event from Redis, calls
#    has_unevaluated_close_blocker() (shared with gate) to catch late-arriving messages.
# 8. [Pattern]: wait_for_agent shares count_agent_waits_in_dispatch_epoch() (from tool_gates.py)
#    with the WAIT_LOOP gate -- single source of truth for epoch-scoped wait counting.
# 9. [Pattern]: request_user_approval resolves live HEAD SHA and awaits park_for_approval()
#    BEFORE append_and_broadcast(pendingApproval=True) and event_status_changed(waiting_approval),
#    gating both broadcasts on re-reading event.status == WAITING_APPROVAL so the #240 CLOSED-race
#    guard suppresses phantom approval buttons and eliminates pre-park TOCTOU.
#    Mirrors Brain.resume_if_parked()'s symmetric broadcast on the way back out (#240).
# 10. [Constraint]: wait_for_user never schedules ctx.get_idle_timeout() -- it has no idle-timeout
#     backstop and must never auto-close, regardless of duration. classify_event's re-arm (fired
#     while already waiting) is gated on status == WAITING_APPROVAL for the same reason: only
#     request_user_approval parks get an idle timer.
"""Group B+E: 9 wait-state, subscription, and close tool handlers."""
from __future__ import annotations
import logging

import asyncio
import json
import os
import re
import time
from typing import TYPE_CHECKING

from ..models import ConversationTurn, EventStatus, EventType, WRITE_IN_OPTION_ID, _resolve_domain, _resolve_phase
from ..state.ports import VALID_SUPPRESSION_SCOPES
from ..utils.jira_context import is_valid_jira_key, normalize_jira_key
from ..utils.prompt_sanitize import strip_xml_fences
from .tool_gates import count_agent_waits_in_dispatch_epoch, find_unreturned_routed_agents, has_unevaluated_close_blocker

_OPTION_ID_RE = re.compile(r"\A[a-zA-Z0-9_-]{1,64}\Z")

if TYPE_CHECKING:
    from .tool_router import ToolContext

logger = logging.getLogger("darwin.brain")

# Mirrors brain.py's _THOUGHT_SIG_V2 (duplicated, not imported -- this module's
# @ai-rules forbid importing Brain). Keeps classify_event's extra non-tool_result
# response_parts threading opt-in-only, matching the PR's default-off design.
_THOUGHT_SIG_V2 = os.environ.get("BRAIN_THOUGHT_SIG_V2", "false").lower() in ("true", "1", "yes")


# ---------------------------------------------------------------------------
# close_event
# ---------------------------------------------------------------------------
async def _maybe_refresh_incident_suppression(
    ctx: ToolContext, bb: object, fresh: object, event_id: str, args: dict, summary: str,
) -> None:
    """Best-effort TTL refresh when closing an aligner event under an open Jira incident."""
    raw_key = args.get("consolidated_incident")
    if not isinstance(raw_key, str):
        return
    if getattr(fresh, "source", None) != "aligner":
        return
    service = getattr(fresh, "service", None)
    if not isinstance(service, str) or not service or service != service.strip() or len(service) > 256:
        return
    key = normalize_jira_key(raw_key)
    if not is_valid_jira_key(key) or len(key) > 64:
        return
    from .handlers_dispatch import _resolve_escalation_scope

    scope = _resolve_escalation_scope(fresh)
    if scope not in VALID_SUPPRESSION_SCOPES:
        return
    adapter = ctx.get_incident_adapter()
    if adapter is None:
        return
    if scope == "health":
        try:
            svc = await bb.get_service(service)
        except Exception as exc:
            logger.warning(
                "close_event get_service failed for %s svc=%s (%s); skipping health suppression refresh",
                event_id, service, type(exc).__name__,
            )
            return
        health_status = str(getattr(svc, "health_status", "") or "").lower() if svc is not None else ""
        if health_status in ("healthy", "progressing"):
            logger.info(
                "close_event skipped health suppression refresh for %s svc=%s key=%s: service is %s",
                event_id, service, key, health_status,
            )
            return
    try:
        bound = await bb.has_incident_binding(service, scope, key)
    except Exception as exc:
        logger.warning(
            "close_event binding check failed for %s svc=%s scope=%s key=%s (%s); skipping refresh",
            event_id, service, scope, key, type(exc).__name__,
        )
        return
    if bound is not True:
        logger.info(
            "close_event skipped incident suppression refresh for %s svc=%s scope=%s key=%s: no trusted binding",
            event_id, service, scope, key,
        )
        return
    try:
        is_open = await asyncio.wait_for(adapter.is_incident_open(key), timeout=5.0)
    except Exception as exc:
        logger.warning(
            "close_event suppression check failed for %s key=%s (%s); skipping refresh",
            event_id, key, type(exc).__name__,
        )
        return
    if is_open is not True:
        return
    try:
        stored = await bb.set_incident_suppression(service, scope, key, event_id=event_id, reason=summary or "")
    except Exception as exc:
        logger.warning(
            "close_event set_incident_suppression failed for %s svc=%s scope=%s key=%s (%s)",
            event_id, service, scope, key, type(exc).__name__,
        )
        return
    if stored is True:
        logger.info(
            "close_event refreshed incident suppression: event=%s service=%s scope=%s key=%s",
            event_id, service, scope, key,
        )
    else:
        logger.debug(
            "close_event skipped incident suppression refresh (disabled or rejected): event=%s service=%s scope=%s key=%s",
            event_id, service, scope, key,
        )


async def handle_close_event(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    # Pessimistic re-check: a user/jarvis message may have arrived during the
    # LLM stream (after the UNEVALUATED_CLOSE gate evaluated). Re-fetch from
    # Redis and scan for unevaluated turns before committing the close.
    bb = ctx.get_blackboard()
    fresh = await bb.get_event(event_id)
    if not fresh or fresh.status.value == "closed":
        logger.debug("close_event skipped for %s: event gone or already closed", event_id)
        return False
    if has_unevaluated_close_blocker(fresh.conversation):
        abort_turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="Close aborted: unevaluated message arrived during processing. "
                     "Address it before closing.",
            waitingFor="close_event",
            response_parts=response_parts,
        )
        assigned = await ctx.append_and_broadcast(event_id, abort_turn)
        if not assigned:
            logger.warning("close_event abort turn failed to persist for %s", event_id)
        logger.info("close_event aborted for %s: late-arriving unevaluated message", event_id)
        return True
    summary = args.get("summary", "Event closed.")
    await ctx.close_and_broadcast(event_id, summary)
    await _maybe_refresh_incident_suppression(ctx, bb, fresh, event_id, args, summary)
    return False


# ---------------------------------------------------------------------------
# request_user_approval
# ---------------------------------------------------------------------------
async def _reject_approval_request(ctx: ToolContext, event_id: str, thoughts: str) -> bool:
    turn = ConversationTurn(
        turn=0,
        actor="brain",
        action="tool_result",
        thoughts=thoughts,
        waitingFor="request_user_approval",
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def handle_request_user_approval(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    from ..models import ApprovalOption, PendingApproval, ConversationTurn
    from ..state.approval_ops import synthesize_default_options
    from ..utils.vcs_approval import _is_vcs_backed_event, resolve_live_head_sha
    from ..utils.vcs_target import build_approval_binding, extract_evidence_vcs, parse_vcs_target_url
    import uuid

    plan_summary = args.get("plan_summary", "")
    raw_target = args.get("target_url")
    if raw_target is not None and not isinstance(raw_target, str):
        return await _reject_approval_request(ctx, event_id, "Invalid target_url: expected HTTPS PR/MR URL string.")
    target_url = raw_target.strip() if isinstance(raw_target, str) and raw_target.strip() else None

    valid_cats = ("git_merge", "operational", "general")
    raw_category = args.get("category")
    if raw_category is not None and raw_category not in valid_cats:
        return await _reject_approval_request(ctx, event_id, f"Invalid category {raw_category!r}: must be one of {valid_cats}.")

    bb = ctx.get_blackboard()
    pre_park_event = await bb.get_event(event_id)
    lookup_event = pre_park_event
    if target_url is None and pre_park_event is not None and getattr(pre_park_event, "pending_approval", None) is not None:
        if callable(getattr(type(pre_park_event), "model_copy", None)):
            lookup_event = pre_park_event.model_copy(update={"pending_approval": None})
        else:
            from copy import copy
            lookup_event = copy(pre_park_event)
            lookup_event.pending_approval = None

    if raw_category in valid_cats:
        category = raw_category
    else:
        ev_obj = getattr(getattr(lookup_event, "event", None), "evidence", None)
        ev_plat, _, _, _ = extract_evidence_vcs(ev_obj)
        has_vcs = bool(target_url or ev_plat or (lookup_event is not None and _is_vcs_backed_event(lookup_event)))
        category = "git_merge" if has_vcs else "general"

    raw_options = args.get("options")
    parsed_options = []
    if raw_options:
        try:
            for opt in raw_options:
                parsed_options.append(ApprovalOption(**opt))
            if not (2 <= len(parsed_options) <= 5):
                raise ValueError("Options array must contain between 2 and 5 items.")
            seen_ids: set[str] = set()
            for opt in parsed_options:
                if not _OPTION_ID_RE.match(opt.id) or opt.id == WRITE_IN_OPTION_ID:
                    raise ValueError(f"Invalid option id: {opt.id!r}")
                if opt.id in seen_ids:
                    raise ValueError(f"Duplicate option id: {opt.id!r}")
                seen_ids.add(opt.id)
                opt.label = strip_xml_fences(opt.label).strip()
                if not opt.label or len(opt.label) > 75:
                    raise ValueError(f"Invalid option label length for {opt.id!r}")
                if opt.description is not None:
                    opt.description = strip_xml_fences(opt.description).strip()
                    if len(opt.description) > 75:
                        raise ValueError(f"Option description exceeds 75 chars for {opt.id!r}")
                    if not opt.description:
                        opt.description = None
        except Exception as exc:
            return await _reject_approval_request(ctx, event_id, f"Invalid options provided: {exc}")
    else:
        parsed_options = synthesize_default_options()

    live_mr_id: str | None = None
    live_sha: str | None = None
    parsed_target: dict[str, str] | None = None
    if category == "git_merge" or target_url is not None:
        if target_url is not None:
            parsed_target = parse_vcs_target_url(target_url)
            if parsed_target is None:
                return await _reject_approval_request(ctx, event_id, f"Invalid or non-allowlisted VCS target_url: {target_url!r}")
            if lookup_event is not None:
                ev_plat, ev_repo, ev_mr, ev_url = extract_evidence_vcs(
                    getattr(getattr(lookup_event, "event", None), "evidence", None)
                )
                if ev_plat is not None and (ev_mr or ev_url):
                    ep_parsed = parse_vcs_target_url(ev_url) if isinstance(ev_url, str) and ev_url.strip() else None
                    ep = ep_parsed["platform"] if ep_parsed else ev_plat
                    er = (
                        f"{ep_parsed['owner']}/{ep_parsed['repo']}"
                        if ep == "github"
                        else ep_parsed["project_path"]
                    ) if ep_parsed else ev_repo
                    em = ep_parsed["mr_id"] if ep_parsed else ev_mr
                    c_plat = parsed_target["platform"]
                    c_repo = (
                        f"{parsed_target['owner']}/{parsed_target['repo']}"
                        if c_plat == "github"
                        else parsed_target["project_path"]
                    )
                    c_mr = parsed_target["mr_id"]
                    if (
                        ep != c_plat
                        or (em and c_mr and str(em) != str(c_mr))
                        or (er and c_repo and not str(er).isdigit() and str(er).lower() != c_repo.lower())
                    ):
                        return await _reject_approval_request(
                            ctx, event_id, f"target_url {target_url!r} contradicts existing event VCS evidence."
                        )
        elif pre_park_event is not None and getattr(pre_park_event, "pending_approval", None) is not None:
            ev_obj = getattr(getattr(lookup_event, "event", None), "evidence", None)
            if extract_evidence_vcs(ev_obj)[0] is None and not _is_vcs_backed_event(lookup_event):
                return await _reject_approval_request(
                    ctx,
                    event_id,
                    "Cannot park VCS-bound approval: live HEAD SHA could not be resolved from VCS host "
                    "(verify target_url or VCS context; cached head_sha is never used).",
                )
        if lookup_event is not None:
            try:
                live_mr_id, live_sha = await resolve_live_head_sha(lookup_event, target_url=target_url)
            except Exception as exc:
                logger.warning(
                    "handle_request_user_approval: resolve_live_head_sha failed for %s (%s)",
                    event_id,
                    type(exc).__name__,
                )
                live_mr_id, live_sha = None, None
        if not live_sha:
            return await _reject_approval_request(
                ctx,
                event_id,
                "Cannot park VCS-bound approval: live HEAD SHA could not be resolved from VCS host "
                "(verify target_url or VCS context; cached head_sha is never used).",
            )

    t_plat = t_repo = t_mr = t_url = None
    if parsed_target is not None:
        t_plat = parsed_target["platform"]
        t_repo = (
            f"{parsed_target['owner']}/{parsed_target['repo']}"
            if t_plat == "github"
            else parsed_target["project_path"]
        )
        t_mr = live_mr_id or parsed_target["mr_id"]
        t_url = parsed_target["target_url"]
    elif category == "git_merge" and lookup_event is not None:
        ev_plat, ev_repo, ev_mr, ev_url = extract_evidence_vcs(
            getattr(getattr(lookup_event, "event", None), "evidence", None)
        )
        t_plat, t_repo, t_mr = ev_plat, ev_repo, (live_mr_id or ev_mr)
        ev_parsed = parse_vcs_target_url(ev_url) if isinstance(ev_url, str) and ev_url.strip() else None
        if ev_parsed is not None:
            t_plat = ev_parsed["platform"]
            t_repo = (
                f"{ev_parsed['owner']}/{ev_parsed['repo']}"
                if t_plat == "github"
                else ev_parsed["project_path"]
            )
            t_url = ev_parsed["target_url"]
        elif ev_plat == "github" and ev_repo and t_mr:
            gh_canon = parse_vcs_target_url(f"https://github.com/{ev_repo}/pull/{t_mr}")
            t_url = gh_canon["target_url"] if gh_canon else None
            if gh_canon is not None:
                t_repo = f"{gh_canon['owner']}/{gh_canon['repo']}"
        else:
            t_url = None
        if isinstance(t_repo, str) and t_repo.strip().isdigit():
            t_repo = None
        if getattr(lookup_event, "source", None) in ("chat", "slack") and not t_repo:
            return await _reject_approval_request(
                ctx,
                event_id,
                "Cannot park chat/Slack git_merge approval without a canonical repository path; supply target_url.",
            )

    approval_id = str(uuid.uuid4())
    pending = PendingApproval(
        approval_id=approval_id,
        summary=plan_summary,
        options=parsed_options,
        requested_sha=live_sha,
        category=category,
        target_url=t_url,
        target_platform=t_plat,
        target_repo=t_repo,
        target_mr_id=t_mr,
    )

    swept = await bb.park_for_approval(event_id, approval_requested_sha=live_sha, pending_approval=pending)
    if isinstance(swept, list) and swept:
        for t in swept:
            try:
                await ctx.broadcast({"type": "turn_updated", "event_id": event_id, "turn": t.model_dump()})
            except Exception as e:
                logger.error(f"Failed to broadcast swept turn: {e}")

    event = await bb.get_event(event_id)
    if event and event.status.value == "waiting_approval":
        ctx.mark_waiting_for_user(event_id)
        binding = build_approval_binding(event)
        turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="request_approval",
            thoughts=plan_summary,
            pendingApproval=True,
            waitingFor="user",
            approval_id=approval_id,
            approval_options=parsed_options,
            approval_binding=binding,
        )
        await ctx.append_and_broadcast(event_id, turn)
        await ctx.broadcast({
            "type": "event_status_changed",
            "event_id": event_id,
            "status": event.status.value,
            "approval_binding": binding,
        })
        if event.source in ("slack", "chat"):
            ctx.get_idle_timeout().schedule(event_id, warning_sec=ctx.get_conversation_timeout(event))
    return False


# ---------------------------------------------------------------------------
# wait_for_user
# ---------------------------------------------------------------------------
async def handle_wait_for_user(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    bb = ctx.get_blackboard()
    event = await bb.get_event(event_id)
    if event and event.source not in ("chat", "slack"):
        turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="wait_for_user is not available for automated events. "
                     "Use request_user_approval to pause for human authorization, "
                     "or defer_event to wait for external processes.",
            waitingFor="wait_for_user",
        )
        await ctx.append_and_broadcast(event_id, turn)
        return False
    summary = args.get("summary", "")
    ctx.mark_waiting_for_user(event_id)
    turn = ConversationTurn(
        turn=0,
        actor="brain",
        action="wait",
        thoughts=summary,
        waitingFor="user",
    )
    await ctx.append_and_broadcast(event_id, turn)
    # No idle-timeout backstop: wait_for_user must never auto-close, regardless
    # of duration (see @ai-rules #10). Bookkeeping only via mark_waiting_for_user above.
    return False


# ---------------------------------------------------------------------------
# wait_for_agent
# ---------------------------------------------------------------------------
async def handle_wait_for_agent(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    if not ctx.get_active_agent_for_event(event_id):
        logger.info("wait_for_agent rejected: no active agent for %s", event_id)
        try:
            event = await ctx.get_blackboard().get_event(event_id)
        except Exception:
            event = None
        dead_agents = find_unreturned_routed_agents(event.conversation) if event else []
        if dead_agents:
            thoughts = (
                f"No agent is currently running for this event. Prior dispatch(es) ({', '.join(dead_agents)}) "
                "did NOT deliver results (interrupted before completion) and are no longer running. "
                "Do NOT assume prior work completed. To continue: (1) inspect current state/side effects "
                "and dispatch a fresh agent with select_agent if needed, or (2) defer the event with "
                "defer_event to wait for an external process."
            )
        else:
            thoughts = (
                "No agent is currently running for this event. "
                "The agent already delivered results above. To continue: "
                "(1) dispatch another agent with select_agent, or "
                "(2) defer the event with defer_event to wait for an "
                "external process."
            )
        turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts=thoughts,
            waitingFor="wait_for_agent",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return False
    agent_name = ctx.get_active_agent_for_event(event_id) or "unknown"
    summary = args.get("summary", "")
    bb = ctx.get_blackboard()
    # Best-effort read purely to compute the nudge count -- a Redis blip here
    # must not abort the wait-turn write below, which is the critical operation.
    epoch_waits = 0
    try:
        event = await bb.get_event(event_id)
    except Exception as e:
        logger.warning(
            "wait_for_agent: get_event failed for %s while computing nudge count "
            "(degrading to epoch_waits=0, wait-turn write proceeds unconditionally): %s",
            event_id, e,
        )
        event = None
    if event:
        # Epoch-scoped total-wait count (since last brain.route turn) -- immune
        # to JARVIS/dispatcher turns between waits, unlike a "consecutive" count.
        # See count_agent_waits_in_dispatch_epoch() in tool_gates.py for the
        # shared helper also used by the WAIT_LOOP emergency-flange gate.
        epoch_waits = count_agent_waits_in_dispatch_epoch(event.conversation)
    nudge_evidence = None
    if epoch_waits >= 2:
        nudge_evidence = (
            f"Wait #{epoch_waits + 1} in this dispatch epoch — the agent has not "
            f"completed after {epoch_waits} prior waits. If the agent appears stuck "
            f"or disconnected, deferring frees this event slot."
        )
    turn = ConversationTurn(
        turn=0,  # placeholder — overwritten atomically by append_turn
        actor="brain",
        action="wait",
        thoughts=summary or f"Waiting for {agent_name} to complete...",
        # evidence IS included in LLM replay for brain.wait turns (context_parts.py) --
        # that's the point, it's how this nudge reaches the LLM. It is NOT rendered to
        # users via Slack, which reads `thoughts`, not `evidence`.
        evidence=nudge_evidence,
        waitingFor=f"agent:{agent_name}",
    )
    assigned = await ctx.append_and_broadcast(event_id, turn)
    if assigned == 0:
        return False
    ctx.mark_waiting_for_agent(event_id, agent_name, assigned)
    # Post-yield race guard: if task completed during the append_and_broadcast
    # yield, _release_task_state already ran (popping an empty dict). Clear
    # the just-set wait immediately to avoid deadlock.
    if not ctx.is_task_running(event_id):
        ctx.clear_waiting_for_agent(event_id)
        logger.info(
            "wait_for_agent race detected: task completed during yield for %s, "
            "clearing wait immediately", event_id
        )
    return False


# ---------------------------------------------------------------------------
# wait_for_jarvis
# ---------------------------------------------------------------------------
async def handle_wait_for_jarvis(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    if ctx.has_jarvis_waiters() and ctx.get_jarvis_wait_count(event_id) > 0:
        # Already waiting — exit loop
        return False
    context = args.get("context", "")
    bb = ctx.get_blackboard()
    event = await bb.get_event(event_id)
    if not event:
        return False
    last_respond_ts = 0.0
    for t in reversed(event.conversation):
        if t.actor == "brain" and t.action == "respond_jarvis":
            last_respond_ts = t.timestamp or 0.0
            break
    if last_respond_ts:
        existing_reply = next(
            (t for t in event.conversation
             if t.actor == "jarvis" and t.action == "message"
             and (t.timestamp or 0.0) > last_respond_ts),
            None,
        )
        if existing_reply:
            result_text = "JARVIS already replied. Check his message above."
            turn = ConversationTurn(
                turn=0,
                actor="brain", action="tool_result",
                waitingFor="wait_for_jarvis",
                thoughts=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
    turn = ConversationTurn(
        turn=0,
        actor="brain",
        action="wait",
        thoughts=f"Waiting for JARVIS response: {context}",
        waitingFor="jarvis",
    )
    await ctx.append_and_broadcast(event_id, turn)
    ctx.mark_jarvis_wait(event_id, last_respond_ts or time.time())
    ctx.increment_jarvis_wait_count(event_id)
    ctx.update_last_processed(event_id)
    return False


# ---------------------------------------------------------------------------
# hold_watch
# ---------------------------------------------------------------------------
async def handle_hold_watch(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    bb = ctx.get_blackboard()
    event = await bb.get_event(event_id)
    if not event:
        return False
    if event.source != "jarvis" or _resolve_phase(event.brain_phase) != "close":
        reject_turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="hold_watch is only available for jarvis-sourced events in the close phase.",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, reject_turn)
        return True
    ctx.clear_jarvis_wait(event_id)
    active_status_map = await bb.get_active_events_with_status()
    parked_deferred = frozenset(
        eid for eid, status in active_status_map.items()
        if eid != event_id and status == "deferred"
    )
    ctx.set_hold_watch(event_id, parked_deferred)
    ctx.set_hold_watch_park_time(event_id)
    context = args.get("context", "")
    turn = ConversationTurn(
        turn=0,
        actor="brain",
        action="hold_watch",
        thoughts=f"Parking: {context}" if context else "Parking in hold_watch",
        waitingFor="hold_watch",
    )
    await ctx.append_and_broadcast(event_id, turn)
    logger.info(
        "hold_watch parked %s (deferred_snapshot=%d)",
        event_id, len(parked_deferred),
    )
    return False


# ---------------------------------------------------------------------------
# classify_event
# ---------------------------------------------------------------------------
async def handle_classify_event(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    domain = _resolve_domain(args.get("domain", "complicated"))
    reasoning = args.get("reasoning", "")
    severity = args.get("severity")
    intent = args.get("intent")
    bb = ctx.get_blackboard()
    if domain == "casual":
        event_doc = await bb.get_event(event_id)
        if not event_doc:
            logger.warning(f"classify_event: cannot verify source for {event_id}, rejecting casual")
            turn = ConversationTurn(
                turn=0,
                actor="brain", action="tool_result",
                waitingFor="classify_event",
                evidence=(
                    "[GATE] casual domain rejected. State: event not found. "
                    "Constraint: cannot verify source. Reclassify with an operational domain."
                ),
                response_parts=[],
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        if event_doc.source not in ("chat", "slack"):
            turn = ConversationTurn(
                turn=0,
                actor="brain", action="tool_result",
                waitingFor="classify_event",
                evidence=(
                    "[GATE] casual domain rejected. State: source is "
                    f"{event_doc.source}. Constraint: casual is only valid for "
                    "chat/slack events. Reclassify with an operational domain."
                ),
                response_parts=[],
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
    await bb.update_event_domain(event_id, domain)
    thoughts = f"Cynefin: {domain.upper()}."
    if severity:
        await bb.update_event_severity(event_id, severity)
        thoughts += f" Severity: {severity}."
        await ctx.broadcast({"type": "severity_updated", "event_id": event_id, "severity": severity})
    thoughts += f" {reasoning}"
    turn = ConversationTurn(
        turn=0,
        actor="brain", action="triage",
        thoughts=thoughts,
        taskForAgent={"domain": domain},
        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
        timestamp=time.time(),
    )
    await ctx.append_and_broadcast(event_id, turn)
    await ctx.broadcast({"type": "domain_updated", "event_id": event_id, "domain": domain})
    domain_directives = {
        "casual": "Domain locked: CASUAL. Respond to the user conversationally now. Do not reclassify unless the user's next message shifts to a task.",
        "clear": "Domain set: CLEAR. Known solution exists. Execute the best practice or transition phase to proceed.",
        "complicated": "Domain set: COMPLICATED. Classification registered. Transition phase or dispatch an agent to proceed.",
        "complex": "Domain set: COMPLEX. Design a safe-to-fail probe before acting.",
        "chaotic": "Domain set: CHAOTIC. Act immediately to stabilize, then sense.",
    }
    directive = domain_directives.get(domain, f"Domain set: {domain.upper()}. Classification registered. Proceed to next action.")
    if intent and intent.strip():
        directive += f" Your stated intent: {intent.strip()}"
    nudge = ConversationTurn(
        turn=0,
        actor="brain", action="tool_result",
        evidence=directive,
        taskForAgent={"domain": domain},
        waitingFor="classify_event",
        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
        timestamp=time.time(),
    )
    await ctx.append_and_broadcast(event_id, nudge)
    if ctx.is_waiting_for_user(event_id):
        event_doc = await bb.get_event(event_id)
        # Re-arm only for WAITING_APPROVAL (request_user_approval's own backstop).
        # Plain wait_for_user parks (status stays ACTIVE) never get an idle timer --
        # they must never auto-close, regardless of duration.
        if (
            event_doc
            and event_doc.status == EventStatus.WAITING_APPROVAL
            and ctx.is_waiting_for_user(event_id)
        ):
            ctx.get_idle_timeout().schedule(
                event_id, warning_sec=ctx.get_conversation_timeout(event_doc)
            )
    return True


# ---------------------------------------------------------------------------
# defer_event
# ---------------------------------------------------------------------------
async def handle_defer_event(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    if ctx.is_waiting_for_user(event_id):
        logger.warning(f"Ignoring defer_event for {event_id}: waiting for user response")
        turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="This event is currently waiting for user input and "
                     "cannot be deferred until the user responds.",
            waitingFor="defer_event",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return False

    # Idempotency guard: if a prior defer_event call already landed (status
    # persisted) but its confirming turn/response never reached the LLM
    # (e.g. crash mid-batch-replay), the LLM may re-issue this exact call
    # believing it "never happened". No-op instead of deferring twice.
    bb = ctx.get_blackboard()
    existing_event = await bb.get_event(event_id)
    if existing_event and existing_event.status == EventStatus.DEFERRED:
        logger.info(f"Ignoring duplicate defer_event for {event_id}: already deferred")
        dup_turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="This event is already deferred. Skipping duplicate defer_event call.",
            waitingFor="defer_event",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, dup_turn)
        return False

    ctx.clear_waiting_for_agent(event_id)
    reason = args.get("reason", "Deferred by Brain")
    delay = max(30, min(int(args.get("delay_seconds", 60)), 3600))
    defer_started_at = time.time()
    defer_until = defer_started_at + delay
    turn = ConversationTurn(
        turn=0,
        actor="brain",
        action="defer",
        thoughts=f"Deferring event for {delay}s: {reason}",
        waitingFor="defer_event",
    )
    await ctx.append_and_broadcast(event_id, turn)
    success = await bb.defer_event_status(event_id, defer_until, delay)
    if success:
        await ctx.broadcast({
            "type": "event_status_changed",
            "event_id": event_id,
            "status": EventStatus.DEFERRED.value,
            "defer_until": defer_until,
            "defer_started_at": defer_started_at,
        })
    await ctx.record_event(
        EventType.BRAIN_EVENT_DEFERRED,
        {"event_id": event_id, "delay_seconds": delay},
        narrative=f"Event {event_id} deferred for {delay}s: {reason[:80]}",
    )
    logger.info(f"Event {event_id} deferred for {delay}s: {reason}")
    meta_id = ctx.get_active_meta_event_id()
    if meta_id and meta_id != event_id and not ctx.is_in_hold_watch(meta_id):
        event = await bb.get_event(event_id)
        service = event.service if event else "unknown"
        notify_turn = ConversationTurn(
            turn=(await ctx.next_turn_number(meta_id)),
            actor="system",
            action="notification",
            thoughts=f"[SYSTEM] evt-{event_id[:8]} ({service}) entered deferred state.",
        )
        await ctx.append_and_broadcast(meta_id, notify_turn)
        logger.debug("Injected defer notification into active meta-event %s for %s", meta_id, event_id)
    return False


# ---------------------------------------------------------------------------
# respond_to_jarvis
# ---------------------------------------------------------------------------
async def handle_respond_to_jarvis(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    response_text = args.get("response", "").strip()
    if len(response_text) < 20:
        turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="Response was too brief. JARVIS needs to understand your reasoning. "
                     "Include what you observed, whether you agree or disagree, "
                     "and what your next action will be.",
            waitingFor="respond_to_jarvis",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        await ctx.emit_pulse(event_id, [("tool:respond_to_jarvis", "tool", 0.3)])
        return True
    turn = ConversationTurn(
        turn=0,
        actor="brain",
        action="respond_jarvis",
        thoughts=response_text,
        waitingFor="respond_to_jarvis",
        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
    )
    await ctx.append_and_broadcast(event_id, turn)
    await ctx.deliver_to_jarvis(event_id, response_text)
    logger.info(f"Responded to JARVIS for {event_id}")
    return True


# ---------------------------------------------------------------------------
# Registry registration
# ---------------------------------------------------------------------------
from .tool_router import HANDLER_REGISTRY

HANDLER_REGISTRY["close_event"] = handle_close_event
HANDLER_REGISTRY["request_user_approval"] = handle_request_user_approval
HANDLER_REGISTRY["wait_for_user"] = handle_wait_for_user
HANDLER_REGISTRY["wait_for_agent"] = handle_wait_for_agent
HANDLER_REGISTRY["wait_for_jarvis"] = handle_wait_for_jarvis
HANDLER_REGISTRY["hold_watch"] = handle_hold_watch
HANDLER_REGISTRY["classify_event"] = handle_classify_event
HANDLER_REGISTRY["defer_event"] = handle_defer_event
HANDLER_REGISTRY["respond_to_jarvis"] = handle_respond_to_jarvis
