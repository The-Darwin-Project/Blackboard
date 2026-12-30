# BlackBoard/src/channels/slack_approvals.py
# @ai-rules:
# 1. [Constraint]: Register Slack Bolt handlers for approvals. <= 100 lines.
from __future__ import annotations

import json, logging, time
from typing import Any

from .. import auth
from ..auth import UserContext, get_user_from_slack
from ..models import ApprovalResolution, WRITE_IN_OPTION_ID
from ..routes.approval_decision import execute_approval_decision
from ..routes.approval_decision_helpers import DecisionRequest
from .approval_blocks import build_writein_modal, format_frozen_approval_blocks, verify_writein_metadata
from .formatter import _md_to_mrkdwn, _truncate
from .slack_approval_helpers import (
    EVENT_ID_RE, extract_action_context, extract_selected_option,
    extract_view_fields, get_slack_user_context, post_slack_ephemeral_error, split_approval_value,
)

logger = logging.getLogger(__name__)

def register_approval_handlers(app: Any, channel: Any) -> None:
    @app.action("darwin_approval_radio")
    async def handle_radio(ack: Any, body: dict, client: Any) -> None:
        await ack()

    @app.action("darwin_approval_submit")
    async def handle_submit(ack: Any, body: dict, client: Any, respond: Any = None) -> None:
        await ack()
        raw_val, user_id, chan_id, thread_ts, msg_ts = extract_action_context(body)
        event_id, approval_id = split_approval_value(raw_val)
        if not event_id or not EVENT_ID_RE.match(event_id): return
        selected = extract_selected_option(body)
        if not selected: return await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: Please select an option.")
        opt_val = selected.get("value")
        if opt_val == WRITE_IN_OPTION_ID:
            try: await client.views_open(trigger_id=body.get("trigger_id"), view=build_writein_modal(event_id, chan_id, thread_ts, msg_ts, approval_id, user_id=user_id))
            except Exception as e: logger.warning(f"Failed to open write-in modal: {e}")
            return
        await _process_decision(client, channel, event_id, user_id, chan_id, thread_ts, opt_val, message_ts=msg_ts, approval_id=approval_id or None)

    @app.view("darwin_approval_writein_modal")
    async def handle_writein_modal(ack: Any, body: dict, client: Any, respond: Any = None) -> None:
        meta, user_id, msg, _, _ = extract_view_fields(body)
        try:
            p = verify_writein_metadata(meta)
            if not p.get("u") or p["u"] != user_id: raise ValueError("User mismatch")
            event_id = p.get("e") or p.get("id", "")
            chan_id, thread_ts, msg_ts, approval_id = p.get("c", ""), p.get("th", ""), p.get("m", ""), p.get("a", "")
        except Exception: return await ack(response_action="errors", errors={"writein_input_block": "Invalid or expired session."})
        if not event_id or not EVENT_ID_RE.match(event_id): return await ack(response_action="errors", errors={"writein_input_block": "Invalid event ID."})
        if not msg.strip(): return await ack(response_action="errors", errors={"writein_input_block": "Message cannot be empty."})
        await ack()
        await _process_decision(client, channel, event_id, user_id, chan_id, thread_ts, WRITE_IN_OPTION_ID, msg, message_ts=msg_ts, approval_id=approval_id or None)

async def _process_decision(client, channel, event_id, user_id, chan_id, thread_ts, opt_id, msg=None, legacy_mode=None, req=None, message_ts=None, approval_id=None, decision=None):
    try:
        auth_enabled = bool(auth.DEX_ENABLED or auth.TRUSTED_PROXY_ENABLED)
        if decision:
            d_ctx = getattr(decision, "user_ctx", None)
            user_ctx = d_ctx if isinstance(d_ctx, UserContext) else get_user_from_slack(user_id, decision.display_name, decision.email, roles=channel._maintainer_roles(decision.email))
        elif getattr(channel, "_authorize_plan_decision", None) is not None:
            decision = await channel._authorize_plan_decision(client, event_id=event_id, user=user_id, channel=chan_id, thread_ts=thread_ts, verb="approve")
            if not decision: return
            d_ctx = getattr(decision, "user_ctx", None)
            user_ctx = d_ctx if isinstance(d_ctx, UserContext) else get_user_from_slack(user_id, decision.display_name, decision.email, roles=channel._maintainer_roles(decision.email))
        else: user_ctx = await get_slack_user_context(client, user_id, auth_enabled)
        out = await execute_approval_decision(
            blackboard=channel._blackboard, brain=channel._brain, event_id=event_id, user=user_ctx,
            auth_enabled=auth_enabled, req=req or DecisionRequest(option_id=opt_id or "", message=msg, approval_id=approval_id),
            legacy_mode=legacy_mode, source="slack", head_sha_resolver=None,
        )
        if out.kind == "auth_rejected" and chan_id: await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":no_entry_sign: Insufficient permissions")
        elif out.kind == "sha_drift" and chan_id:
            payload = {"e": event_id, "a": (req.approval_id if req else approval_id) or "", "o": opt_id or "", "s": out.actual_sha, **({"m": message_ts} if message_ts else {})}
            val = json.dumps(payload) if (opt_id or message_ts) else f"{event_id}:{out.actual_sha}"
            b = [{"type": "section", "text": {"type": "mrkdwn", "text": f":warning: HEAD SHA changed. Confirm for `{(out.actual_sha or 'unknown')[:8]}`?"}}, {"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "Approve New SHA"}, "style": "primary", "action_id": "darwin_approve_sha", "value": val}]}]
            try: await client.chat_postEphemeral(channel=chan_id, user=user_id, thread_ts=thread_ts, text="SHA Drift", blocks=b)
            except Exception: pass
        elif out.kind != "ok" and chan_id:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: Approval blocked: Event state changed" if out.kind in ("not_found", "closed") else f":warning: {out.message}")
        elif out.kind == "ok" and chan_id:
            if message_ts and (out.request_turn or out.turn):
                req_t = out.request_turn or out.turn
                plan_text = req_t.plan or req_t.thoughts or "Plan ready for review."
                res = getattr(req_t, "approval_resolution", None) or ApprovalResolution(outcome="closed", effect="approve", resolved_by=user_ctx.display_name, option_id=opt_id, option_label=opt_id, resolved_at=time.time())
                md_fn = getattr(channel, "_md_to_mrkdwn", None)
                trunc_fn = getattr(channel, "_truncate", None)
                md_fn = md_fn if callable(md_fn) and isinstance(md_fn("x"), str) else _md_to_mrkdwn
                trunc_fn = trunc_fn if callable(trunc_fn) and isinstance(trunc_fn("x"), str) else _truncate
                try: await client.chat_update(channel=chan_id, ts=message_ts, text="Decision recorded", blocks=format_frozen_approval_blocks(plan_text, req_t.approval_options or [], res, md_fn, trunc_fn, binding=getattr(req_t, "approval_binding", None)))
                except Exception as e: logger.warning(f"Failed to freeze approval message: {e}")
            try: await channel._safe_react(client, chan_id, thread_ts, "white_check_mark")
            except Exception: pass
    except Exception as exc:
        logger.warning("Slack approval _process_decision failed for %s: %s", event_id, exc)
        if chan_id:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: Temporary error processing decision; please retry.")
