# BlackBoard/src/agents/dispatch.py
# @ai-rules:
# 1. [Constraint]: Security check (FORBIDDEN_PATTERNS) is the FIRST thing -- before any WS send. Single enforcement point.
# 2. [Pattern]: Queue loop reads progress/partial_result/huddle_message/result/error/busy/_error_sentinel from TaskBridge.
# 3. [Pattern]: agent_id parameter enables session affinity (follow-up rounds route to same agent).
# 4. [Pattern]: Retryable errors return ("__RETRYABLE__", None) sentinel ONLY if no partial_result exists.
#    If partial_result was already captured, return it instead -- the agent recovered from the transient error.
#    "busy" (sidecar rejected the task before starting) always returns the sentinel -- no
#    partial_result is possible since nothing ran. NEVER return a plain "Error: ..." string for a
#    transient busy/retryable condition -- brain.py treats any "Error:"-prefixed result as terminal
#    and permanently closes the event after MAX_AGENT_ERROR_STREAK consecutive occurrences.
# 5. [Constraint]: finally block: mark_idle only if sidecar accepted the task (accepted flag).
#    If rejected, restore previous agent state. delete_queue always runs.
# 6. [Pattern]: consume_wake_task shares _consume_queue's asyncio.wait_for ceiling (_dispatch_timeout_s())
#    and busy/RETRYABLE_SENTINEL handling, but skips queue creation + task send -- queue pre-created by WS handler.
# 7. [Pattern]: `mode` is forwarded on the task WS JSON for sidecar MCP/stop-hook (e.g. message vs implement).
# 8. [Pattern]: Unknown non-empty mode values log a warning; dispatch still proceeds (fail-open).
# 9. [Pattern]: WAKE_REGISTER_MODES — allowed `mode` on wake_register WS from sidecar (see handle_wake_task).
# 10. [Pattern]: `model`/`effort` mirror the `mode` forwarding pattern (rules 7-8). `model` is only
#     non-empty for ephemeral dispatches (gated by caller); `effort` passes through for all dispatches.
# 11. [Constraint]: "result" messages carry a status field ("success"/"failed"). A "failed" status is
#     a genuine failure even though the type is "result" (not "error") -- treat it as an Error: result
#     and drop the (typically null/stale) session_id rather than falling back to a prior session_id.
# 12. [Pattern]: On asyncio.wait_for timeout, call send_cancel() before returning so the sidecar aborts
#     a task it may still be alive and running, instead of leaving it orphaned while the registry marks
#     the agent idle again.
"""Unified dispatch -- sends tasks to agent sidecars via persistent WebSocket."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from typing import Any, Callable

from .agent_registry import AgentRegistry
from .llm.quota_registry import parse_tpm_limit
from .llm.types import TokenUsage
from .sidecar_usage import (
    _VALID_PROVIDERS,
    normalize_sidecar_provider,
    record_sidecar_usage,
    validate_usage_payload,
)
from .task_bridge import TaskBridge, ERROR_SENTINEL_TYPE
from .pod_poison import DispatchMeta
from .security import FORBIDDEN_PATTERNS, SecurityError

logger = logging.getLogger(__name__)

RETRYABLE_SENTINEL = "__RETRYABLE__"
SIDECAR_MAX_TASK_TOKENS = parse_tpm_limit("SIDECAR_MAX_TASK_TOKENS", 1_500_000)

_TOOL_MARKER_RE = re.compile(r'\[tool\]\s*\S+', re.IGNORECASE)


def _dispatch_timeout_s() -> int:
    """Safety ceiling for a full dispatch round-trip (task send -> sidecar processing -> result).

    Must stay safely above the sidecar's own largest per-task timeout (gemini-sidecar/config.js
    ROLE_TIMEOUTS -- currently code_reviewer at 2700s/45min, the largest CLI role ceiling) so Brain
    never aborts a task the sidecar itself would still let finish. Bump the default here if that
    file's timeouts grow. Read on every call (not module-cached) so ops can override via env
    without a process restart, and so dispatch_to_agent and consume_wake_task always agree.
    """
    return int(os.environ.get("DISPATCH_TIMEOUT_S", "3000"))


def _commit_with_task_cap(
    caller: str,
    u_obj: TokenUsage,
    *,
    cli: str,
    prov: str,
    model: str,
    event_id: str,
    team_id: str | None,
    streamed_by_provider: dict[str, dict[str, int]],
) -> int:
    """Enforce cumulative SIDECAR_MAX_TASK_TOKENS cap and record pre-validated TokenUsage."""
    if u_obj.total_tokens <= 0:
        return 0
    task_total = sum(v.get("total_tokens", 0) for v in streamed_by_provider.values())
    remaining = max(0, SIDECAR_MAX_TASK_TOKENS - task_total)
    if remaining <= 0:
        logger.warning(
            "Sidecar task token cap (%d) reached for event=%s caller=%s; dropping frame (%d tokens)",
            SIDECAR_MAX_TASK_TOKENS, event_id, caller, u_obj.total_tokens,
        )
        return 0
    if u_obj.total_tokens > remaining:
        logger.warning(
            "Clamping sidecar task tokens for event=%s caller=%s (%d -> %d, cap=%d)",
            event_id, caller, u_obj.total_tokens, remaining, SIDECAR_MAX_TASK_TOKENS,
        )
        u_obj = TokenUsage(
            input_tokens=min(u_obj.input_tokens, remaining),
            output_tokens=min(u_obj.output_tokens, remaining),
            thinking_tokens=min(u_obj.thinking_tokens, remaining),
            cached_tokens=min(u_obj.cached_tokens, remaining),
            total_tokens=remaining,
            model_version=u_obj.model_version,
        )
    delta = record_sidecar_usage(
        cli=cli,
        raw_provider=prov,
        model=model,
        event_id=event_id,
        team_id=team_id,
        parsed=(caller, u_obj),
    )
    if delta > 0:
        acc = streamed_by_provider.setdefault(prov, {})
        for k in ("input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "total_tokens"):
            acc[k] = acc.get(k, 0) + getattr(u_obj, k, 0)
    return delta


def _record_live_token_usage(
    msg: dict,
    streamed_by_provider: dict[str, dict[str, int]],
    event_id: str,
    *,
    default_cli: str,
    default_provider: str,
    team_id: str | None = None,
) -> None:
    """Record live WS token_usage delta non-blockingly and accumulate per-provider streamed totals."""
    cli = default_cli or str(msg.get("cli") or "")
    raw_prov = str(msg.get("provider") or default_provider)
    prov = normalize_sidecar_provider(cli, raw_prov)
    parsed = validate_usage_payload(msg.get("usage"), cli)
    if parsed is None:
        return
    caller, u_obj = parsed
    _commit_with_task_cap(
        caller,
        u_obj,
        cli=cli,
        prov=prov,
        model=str(msg.get("model") or ""),
        event_id=event_id,
        team_id=team_id,
        streamed_by_provider=streamed_by_provider,
    )


def _reconcile_terminal_token_usage(
    msg: dict,
    streamed_by_provider: dict[str, dict[str, int]],
    event_id: str,
    *,
    default_cli: str,
    default_provider: str,
    team_id: str | None = None,
) -> None:
    """Reconcile terminal result/error cumulative usage minus streamed per-provider deltas."""
    cli = default_cli or str(msg.get("cli") or "")
    model = str(msg.get("used_model") or msg.get("model") or "")
    by_prov = msg.get("usage_by_provider")
    entries: list[tuple[str, Any]] = []
    if isinstance(by_prov, dict) and by_prov:
        entries = [(str(p), u) for p, u in by_prov.items() if str(p) in _VALID_PROVIDERS]
    elif msg.get("usage") is not None:
        entries = [(str(msg.get("provider") or default_provider), msg.get("usage"))]
    for raw_prov, u_dict in entries:
        prov = normalize_sidecar_provider(cli, raw_prov)
        parsed = validate_usage_payload(u_dict, cli, max_tokens=SIDECAR_MAX_TASK_TOKENS)
        if parsed is None:
            continue
        caller, final_u = parsed
        streamed = streamed_by_provider.get(prov, {})
        res_total = max(0, final_u.total_tokens - streamed.get("total_tokens", 0))
        if res_total <= 0:
            continue
        residual_u = TokenUsage(
            input_tokens=max(0, final_u.input_tokens - streamed.get("input_tokens", 0)),
            output_tokens=max(0, final_u.output_tokens - streamed.get("output_tokens", 0)),
            thinking_tokens=max(0, final_u.thinking_tokens - streamed.get("thinking_tokens", 0)),
            cached_tokens=max(0, final_u.cached_tokens - streamed.get("cached_tokens", 0)),
            total_tokens=res_total,
        )
        _commit_with_task_cap(
            caller,
            residual_u,
            cli=cli,
            prov=prov,
            model=model,
            event_id=event_id,
            team_id=team_id,
            streamed_by_provider=streamed_by_provider,
        )


def _sanitize_stdout(raw: str) -> str:
    """Strip CLI tool markers from raw stdout used as fallback agent result.

    When an agent exits without calling team_send_results, the raw stdout
    contains interleaved [tool] markers that confuse the Brain's LLM.
    """
    cleaned = _TOOL_MARKER_RE.sub('', raw)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
    if not cleaned or len(cleaned) < 20:
        return "(Agent completed but did not send a structured report. Raw output was tool execution logs.)"
    return cleaned

KNOWN_AGENT_MODES = frozenset({
    "message", "implement", "execute", "investigate", "test",
    "plan", "review", "rollback", "analyze",
})

KNOWN_EFFORT_LEVELS = frozenset({"low", "medium", "high", "max"})

KNOWN_WORK_STYLES = frozenset({"autonomous", "pair", "atdd_red", "atdd_green", "spike"})

# Modes the sidecar may send on wake_register (subset of task modes; extend if tryWake diversifies).
WAKE_REGISTER_MODES = frozenset({"implement"})

AGENT_VOLUME_PATHS = {
    "architect": "/data/gitops-architect",
    "sysadmin": "/data/gitops-sysadmin",
    "developer": "/data/gitops-developer",
    "qe": "/data/gitops-qe",
    "security_analyst": "/data/workspace",
    "explorer": "/data/workspace",
    "code_reviewer": "/data/workspace",
}


def _build_prompt(task: str, event_md_path: str) -> str:
    parts = []
    if event_md_path:
        parts.append(f"Read the event document at {event_md_path} for full context.")
        parts.append(
            "Use bb_catch_up to read the blackboard for plan steps and progress. "
            "Use bb_update_plan_step to mark steps as in_progress or completed."
        )
    parts.append(f"Execute the following task:\n\n{task}")
    return " ".join(parts) if event_md_path else task


def _check_security(prompt: str) -> None:
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, prompt, re.IGNORECASE):
            raise SecurityError(f"Blocked forbidden pattern: {pattern}")


async def dispatch_to_agent(
    registry: AgentRegistry,
    bridge: TaskBridge,
    role: str,
    event_id: str,
    task: str,
    on_progress: Callable | None = None,
    on_huddle: Callable | None = None,
    agent_id: str | None = None,
    session_id: str | None = None,
    event_md_path: str = "",
    cwd: str = "",
    mode: str = "",
    model: str = "",
    effort: str = "",
    work_style: str = "autonomous",
    team_id: str | None = None,
    *, meta_out: DispatchMeta | None = None,
) -> tuple[str, str | None]:
    """Send task to an available agent via persistent WS, return (result, session_id)."""
    if mode and mode not in KNOWN_AGENT_MODES:
        logger.warning(
            "dispatch_to_agent: unknown mode %r for role=%s event=%s",
            mode, role, event_id,
        )
    if effort and effort not in KNOWN_EFFORT_LEVELS:
        logger.warning(
            "dispatch_to_agent: unknown effort %r for role=%s event=%s",
            effort, role, event_id,
        )
    if not work_style or work_style not in KNOWN_WORK_STYLES:
        if work_style:
            logger.warning(
                "dispatch_to_agent: unknown work_style %r for role=%s event=%s, defaulting to autonomous",
                work_style, role, event_id,
            )
        work_style = "autonomous"
    prompt = _build_prompt(task, event_md_path)
    _check_security(prompt)

    # --- Resolve agent (session affinity or role-based) ---
    if agent_id:
        agent_conn = await registry.get_by_id(agent_id)
        if agent_conn and agent_conn.busy:
            logger.warning(
                "dispatch_to_agent: agent %s is busy (task=%s) but dispatching via agent_id override",
                agent_id, agent_conn.current_task_id,
            )
    else:
        agent_conn = await registry.get_available(role)

    if not agent_conn:
        if meta_out is not None:
            if agent_id:
                cand = await registry.get_by_id(agent_id, include_poisoned=True)
                if cand and getattr(cand, "poisoned", False):
                    meta_out.poisoned = True
                    meta_out.agent_id = cand.agent_id
                    meta_out.pod_name = getattr(cand, "pod_name", "") or ""
                    return RETRYABLE_SENTINEL, None
            elif hasattr(registry, "get_all_by_event"):
                cands = await registry.get_all_by_event(event_id, include_poisoned=True)
                for cand in cands:
                    if getattr(cand, "poisoned", False) and (cand.role == role or role in getattr(cand, "capabilities", ())):
                        meta_out.poisoned = True
                        meta_out.agent_id = cand.agent_id
                        meta_out.pod_name = getattr(cand, "pod_name", "") or ""
                        return RETRYABLE_SENTINEL, None
        return f"Error: No available agent for role {role}", None
    else:
        if meta_out is not None:
            meta_out.agent_id = getattr(agent_conn, "agent_id", "")
            meta_out.pod_name = getattr(agent_conn, "pod_name", "") or ""

    task_id = str(uuid.uuid4())
    queue = bridge.create_queue(task_id)

    prev_busy = agent_conn.busy
    prev_event_id = agent_conn.current_event_id
    prev_task_id = agent_conn.current_task_id
    prev_role = agent_conn.current_role
    accepted = False

    try:
        default_cwd = "/data/workspace" if getattr(agent_conn, "ephemeral", False) else AGENT_VOLUME_PATHS.get(role, "/data/workspace")
        await agent_conn.ws.send_json({
            "type": "task",
            "task_id": task_id,
            "event_id": event_id,
            "role": role,
            "prompt": prompt,
            "cwd": cwd or default_cwd,
            "autoApprove": True,
            "session_id": session_id,
            "mode": mode,
            "model": model,
            "effort": effort,
            "work_style": work_style,
        })
        await registry.mark_busy(agent_conn.agent_id, event_id, task_id, role=role)

        latest_callback_result: str | None = None
        returned_session_id = session_id
        streamed_by_provider: dict[str, dict[str, int]] = {}
        conn_cli = getattr(agent_conn, "cli", "") or ""
        conn_prov = getattr(agent_conn, "provider", "") or ""

        # Safety timeout: prevent indefinite blocking when sidecar never responds.
        # See _dispatch_timeout_s() docstring for the ceiling rationale.
        timeout_s = _dispatch_timeout_s()

        async def _consume_queue():
            nonlocal latest_callback_result, returned_session_id, accepted
            while True:
                msg = await queue.get()
                msg_type = msg.get("type", "")

                if msg_type == "token_usage":
                    accepted = True
                    _record_live_token_usage(
                        msg, streamed_by_provider, event_id,
                        default_cli=conn_cli, default_provider=conn_prov, team_id=team_id,
                    )

                elif msg_type == "progress":
                    accepted = True
                    if on_progress:
                        await on_progress({
                            "actor": role,
                            "event_id": event_id,
                            "message": msg.get("message", ""),
                            "source": msg.get("source", ""),
                        })

                elif msg_type == "partial_result":
                    accepted = True
                    latest_callback_result = msg.get("content", "")
                    if on_progress:
                        await on_progress({
                            "actor": role,
                            "event_id": event_id,
                            "message": f"[deliverable updated: {len(latest_callback_result)} chars]",
                            "source": "callback",
                        })

                elif msg_type == "huddle_message":
                    accepted = True
                    if on_huddle:
                        await on_huddle({
                            "agent_id": agent_conn.agent_id,
                            "task_id": task_id,
                            "event_id": event_id,
                            "content": msg.get("content", ""),
                        })

                elif msg_type == "result":
                    accepted = True
                    _reconcile_terminal_token_usage(
                        msg, streamed_by_provider, event_id,
                        default_cli=conn_cli, default_provider=conn_prov, team_id=team_id,
                    )
                    status = msg.get("status", "success")
                    if msg.get("poisoned") is True and meta_out is not None:
                        meta_out.poisoned = True
                        cb = msg.get("callback_result") or latest_callback_result
                        if cb:
                            meta_out.salvaged_callback = str(cb)
                    output = msg.get("output", "")
                    source = msg.get("source", "stdout")
                    if isinstance(output, dict):
                        output = json.dumps(output, indent=2)
                    if latest_callback_result and source == "stdout":
                        output = latest_callback_result
                    elif source == "stdout" and not latest_callback_result:
                        output = _sanitize_stdout(str(output))
                    if status == "failed":
                        # Sidecar's own retry-without-resume (cli-executor.js exit-42 handling)
                        # was already exhausted. session_id is typically null on this path --
                        # do not fall back to the prior returned_session_id, or the caller would
                        # keep resuming a session the sidecar itself gave up on.
                        logger.warning(
                            "dispatch_to_agent: sidecar reported failed result for %s [%s]",
                            role, event_id,
                        )
                        return f"Error: {output or 'Agent task failed'}", msg.get("session_id")
                    returned_session_id = msg.get("session_id") or returned_session_id
                    return str(output), returned_session_id

                elif msg_type == "error":
                    _reconcile_terminal_token_usage(
                        msg, streamed_by_provider, event_id,
                        default_cli=conn_cli, default_provider=conn_prov, team_id=team_id,
                    )
                    error_msg = msg.get("error", msg.get("message", "Unknown error"))
                    if msg.get("poisoned") is True and meta_out is not None:
                        meta_out.poisoned = True
                        cb = msg.get("callback_result") or latest_callback_result
                        if cb:
                            meta_out.salvaged_callback = str(cb)
                    if msg.get("retryable") and not (msg.get("poisoned") is True and meta_out is not None):
                        if latest_callback_result:
                            logger.info(
                                "Retryable error from %s [%s] but partial_result exists (%d chars), returning it",
                                role, event_id, len(latest_callback_result),
                            )
                            return latest_callback_result, returned_session_id
                        logger.warning("Retryable error from %s [%s]: %s", role, event_id, error_msg)
                        return RETRYABLE_SENTINEL, None
                    return f"Error: {error_msg}", returned_session_id

                elif msg_type == ERROR_SENTINEL_TYPE:
                    if msg.get("retryable") is True:
                        return (latest_callback_result, returned_session_id) if latest_callback_result else (RETRYABLE_SENTINEL, None)
                    return f"Error: {msg.get('message', 'Agent disconnected')}", returned_session_id

                elif msg_type == "busy":
                    logger.warning(
                        "dispatch_to_agent: agent rejected task (busy) for role=%s event=%s",
                        role, event_id,
                    )
                    return RETRYABLE_SENTINEL, None

        try:
            return await asyncio.wait_for(_consume_queue(), timeout=timeout_s)
        except asyncio.TimeoutError:
            logger.error(
                "dispatch_to_agent TIMEOUT after %ds for role=%s event=%s task=%s -- sidecar never responded",
                timeout_s, role, event_id, task_id,
            )
            await send_cancel(registry, bridge, event_id)
            return f"Error: Agent dispatch timed out after {timeout_s}s (sidecar unresponsive)", returned_session_id

    finally:
        if accepted:
            await registry.mark_idle(agent_conn.agent_id)
        elif prev_busy:
            await registry.mark_busy(
                agent_conn.agent_id, prev_event_id, prev_task_id, role=prev_role
            )
            logger.debug(
                "Dispatch rejected, restored previous state for %s (task=%s)",
                agent_conn.agent_id, prev_task_id,
            )
        else:
            await registry.mark_idle(agent_conn.agent_id)
        bridge.delete_queue(task_id)


async def consume_wake_task(
    bridge: TaskBridge,
    registry: AgentRegistry,
    agent_id: str,
    task_id: str,
    event_id: str,
    role: str,
    on_progress: Callable | None = None,
    on_huddle: Callable | None = None,
    team_id: str | None = None,
    *, meta_out: DispatchMeta | None = None,
) -> tuple[str, str | None]:
    """Consume a self-initiated wake task's messages from a pre-created TaskBridge queue.

    Unlike dispatch_to_agent, this does NOT create the queue (WS handler did it
    synchronously) and does NOT send a task message (sidecar already started).
    """
    queue = bridge.get_queue(task_id)
    if not queue:
        return "Error: Wake task queue not found", None

    latest_callback_result: str | None = None
    returned_session_id: str | None = None
    timeout_s = _dispatch_timeout_s()
    streamed_by_provider: dict[str, dict[str, int]] = {}
    conn = await registry.get_by_id(agent_id, include_poisoned=True) if registry is not None else None
    if conn is not None and meta_out is not None:
        meta_out.agent_id = agent_id
        meta_out.pod_name = getattr(conn, "pod_name", "") or ""
    conn_cli = getattr(conn, "cli", "") if conn is not None else ""
    conn_prov = getattr(conn, "provider", "") if conn is not None else ""

    async def _consume():
        nonlocal latest_callback_result, returned_session_id
        while True:
            msg = await queue.get()
            msg_type = msg.get("type", "")

            if msg_type == "token_usage":
                _record_live_token_usage(
                    msg, streamed_by_provider, event_id,
                    default_cli=conn_cli, default_provider=conn_prov, team_id=team_id,
                )

            elif msg_type == "progress":
                if on_progress:
                    await on_progress({
                        "actor": role, "event_id": event_id,
                        "message": msg.get("message", ""),
                        "source": msg.get("source", ""),
                    })

            elif msg_type == "partial_result":
                latest_callback_result = msg.get("content", "")
                if on_progress:
                    await on_progress({
                        "actor": role, "event_id": event_id,
                        "message": f"[deliverable updated: {len(latest_callback_result)} chars]",
                        "source": "callback",
                    })

            elif msg_type == "huddle_message":
                if on_huddle:
                    await on_huddle({
                        "agent_id": agent_id, "task_id": task_id,
                        "event_id": event_id,
                        "content": msg.get("content", ""),
                    })

            elif msg_type == "agent_teammate_message":
                if on_progress:
                    await on_progress({
                        "actor": msg.get("from", role), "event_id": event_id,
                        "message": msg.get("content", ""),
                        "source": "teammate",
                    })

            elif msg_type == "result":
                _reconcile_terminal_token_usage(
                    msg, streamed_by_provider, event_id,
                    default_cli=conn_cli, default_provider=conn_prov, team_id=team_id,
                )
                status = msg.get("status", "success")
                if msg.get("poisoned") is True and meta_out is not None:
                    meta_out.poisoned = True
                    cb = msg.get("callback_result") or latest_callback_result
                    if cb:
                        meta_out.salvaged_callback = str(cb)
                output = msg.get("output", "")
                source = msg.get("source", "stdout")
                if isinstance(output, dict):
                    output = json.dumps(output, indent=2)
                if latest_callback_result and source == "stdout":
                    output = latest_callback_result
                elif source == "stdout" and not latest_callback_result:
                    output = _sanitize_stdout(str(output))
                if status == "failed":
                    logger.warning(
                        "consume_wake_task: sidecar reported failed result for %s [%s]",
                        role, event_id,
                    )
                    return f"Error: {output or 'Agent task failed'}", msg.get("session_id")
                returned_session_id = msg.get("session_id") or returned_session_id
                return str(output), returned_session_id

            elif msg_type == "error":
                _reconcile_terminal_token_usage(
                    msg, streamed_by_provider, event_id,
                    default_cli=conn_cli, default_provider=conn_prov, team_id=team_id,
                )
                error_msg = msg.get("error", msg.get("message", "Unknown error"))
                if msg.get("poisoned") is True and meta_out is not None:
                    meta_out.poisoned = True
                    cb = msg.get("callback_result") or latest_callback_result
                    if cb:
                        meta_out.salvaged_callback = str(cb)
                if msg.get("retryable") and not (msg.get("poisoned") is True and meta_out is not None):
                    if latest_callback_result:
                        logger.info(
                            "Retryable wake error from %s [%s] but partial_result exists (%d chars), returning it",
                            role, event_id, len(latest_callback_result),
                        )
                        return latest_callback_result, returned_session_id
                    logger.warning("Retryable wake error from %s [%s]: %s", role, event_id, error_msg)
                    return RETRYABLE_SENTINEL, None
                return f"Error: {error_msg}", returned_session_id

            elif msg_type == ERROR_SENTINEL_TYPE:
                if msg.get("retryable") is True:
                    return (latest_callback_result, returned_session_id) if latest_callback_result else (RETRYABLE_SENTINEL, None)
                return f"Error: {msg.get('message', 'Agent disconnected')}", returned_session_id

            elif msg_type == "busy":
                logger.warning(
                    "consume_wake_task: agent rejected wake task (busy) for role=%s event=%s",
                    role, event_id,
                )
                return RETRYABLE_SENTINEL, None

    try:
        return await asyncio.wait_for(_consume(), timeout=timeout_s)
    except asyncio.TimeoutError:
        logger.error(
            "consume_wake_task TIMEOUT after %ds for role=%s event=%s task=%s -- sidecar never responded",
            timeout_s, role, event_id, task_id,
        )
        await send_cancel(registry, bridge, event_id)
        return f"Error: Wake task timed out after {timeout_s}s (sidecar unresponsive)", returned_session_id
    finally:
        await registry.mark_idle(agent_id)
        bridge.delete_queue(task_id)


async def send_cancel(registry: AgentRegistry, bridge: TaskBridge, event_id: str) -> None:
    """Send cancel to the agent working on *event_id*. Fallback: inject error sentinel."""
    agent = await registry.get_by_event(event_id)
    if not agent or not agent.current_task_id:
        return
    task_id = agent.current_task_id
    try:
        await agent.ws.send_json({"type": "cancel", "task_id": task_id})
        # Wait up to 5s for sidecar to respond (queue deleted = dispatch unblocked)
        for _ in range(50):
            if not bridge.get_queue(task_id):
                return  # sidecar responded, queue already consumed
            await asyncio.sleep(0.1)
        # Sidecar didn't respond in 5s -- force unblock
        bridge.put_error(task_id, "Cancel timeout -- forced")
    except Exception:
        bridge.put_error(task_id, "Cancel send failed")
