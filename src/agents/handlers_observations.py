# BlackBoard/src/agents/handlers_observations.py
# @ai-rules:
# 1. [Pattern]: Observation + field notes handlers. Minimal ToolContext surface.
# 2. [Constraint]: No Brain import. All state access via ToolContext protocol.
# 3. [Pattern]: Every handler returns bool (True = re-invoke LLM, False = stop).
# 4. [Constraint]: Called within per-event asyncio.Lock — MUST NOT re-acquire.
# 5. [Pattern]: handle_take_note prefixes the thoughts turn with `[{category}]` (e.g. "Noted [correction]").
#    Archivist's archive_event() reads this text to detect field-note corrections during archival.
"""Observation and field notes tool handlers."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..iam.authz_tenancy import infer_tenant_stamp, is_private_casual_general
from ..iam.runtime import is_iam_enabled
from ..models import ConversationTurn
from .tenant_tail import is_cross_event_visible

if TYPE_CHECKING:
    from .tool_router import ToolContext


async def handle_record_observation(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    from ..state.blackboard import BlackboardState
    name = args.get("name", "")
    try:
        BlackboardState.validate_obs_name(name)
    except ValueError as exc:
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="tool_result",
            thoughts=f"Observation rejected: {exc}",
            waitingFor="record_observation", response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True
    value = args.get("value", 0)
    unit = args.get("unit", "")
    reason = args.get("reason", "")
    result = await ctx.get_blackboard().record_observation(event_id, name, value, unit, reason=reason)
    note_suffix = " (global timeline skipped for private event)" if result.get("skipped_global") else ""
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        thoughts=(
            f"Recorded observation '{name}' = {value}"
            f"{(' ' + unit) if unit else ''}"
            f" (point #{result['count']}, event age {result['event_age_minutes']}m){note_suffix}"
        ),
        waitingFor="record_observation",
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def handle_list_observations(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    from ..state.blackboard import BlackboardState
    bb = ctx.get_blackboard()
    ev = await bb.get_event(event_id)
    if is_iam_enabled():
        result = await bb.list_observations(
            point_pred=lambda pt: is_cross_event_visible(ev, BlackboardState._stamp_from_ws_id(pt.get("workspace_id") or "global")),
        )
    else:
        result = await bb.list_observations()
    if not result["observations"]:
        summary_text = "No observations recorded yet."
    else:
        lines = [f"{len(result['observations'])} observation series (global, last 7 days):"]
        for s in result["observations"]:
            events_in_series = {p.get("event_id", "") for p in s["points"] if p.get("event_id")}
            lines.append(
                f"  • {s['name']}: {s['count']} pts, "
                f"range [{s['min']}–{s['max']}] {s['unit']}, "
                f"latest={s['latest_value']}, trend={s['trend']}, "
                f"span={s['span_minutes']}m, "
                f"events={len(events_in_series)}"
            )
        summary_text = "\n".join(lines)

    if ev and ev.source in ("chat", "slack"):
        last_user = next(
            (t for t in reversed(ev.conversation) if t.actor == "user"), None
        )
        if last_user:
            user_text = last_user.evidence or last_user.thoughts or ""
            if user_text:
                summary_text += f"\n\n---\nRespond to the user: {user_text}"

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        thoughts=summary_text,
        waitingFor="list_observations",
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def handle_take_note(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    content = args.get("content", "")
    category = args.get("category", "convention")
    bb = ctx.get_blackboard()
    if category not in bb.VALID_CATEGORIES:
        category = "convention"
    if is_iam_enabled():
        caller_event = await bb.get_event(event_id)
        if caller_event is not None and infer_tenant_stamp(caller_event).workspace_scope == "private":
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain",
                action="tool_result",
                thoughts="Skipped shared FieldNote notebook write: private chats do not write to the shared FieldNote notebook.",
                waitingFor="take_note",
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
    result = await bb.take_note(event_id, content, category)
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        thoughts=f"Noted [{category}] ({result['note_id'][:8]}): {content}",
        waitingFor="take_note",
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def handle_review_notes(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    bb = ctx.get_blackboard()
    notes = await bb.get_notes()
    if is_iam_enabled():
        ev = await bb.get_event(event_id)
        notes = [n for n in notes if is_cross_event_visible(ev, n)]
    if not notes:
        summary_text = "No field notes recorded yet."
    else:
        lines = [f"{len(notes)} field notes in notebook:"]
        for n in notes:
            lines.append(
                f"  • [{n.get('category', '?')}] {n.get('content', '')}"
                f" (evt:{n.get('event_id', '?')[:8]}, {n.get('timestamp', '?')})"
            )
        summary_text = "\n".join(lines)
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        thoughts=summary_text,
        waitingFor="review_notes",
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# Registry registration
# ---------------------------------------------------------------------------
from .tool_router import HANDLER_REGISTRY

HANDLER_REGISTRY["record_observation"] = handle_record_observation
HANDLER_REGISTRY["list_observations"] = handle_list_observations
HANDLER_REGISTRY["take_note"] = handle_take_note
HANDLER_REGISTRY["review_notes"] = handle_review_notes
