# BlackBoard/src/channels/slack_iam_actions.py
# @ai-rules:
# 1. [Constraint]: <= 100L; Bolt action handlers for Slack IAM join & assistance cards.
# 2. [Security]: Gate check + 30d card HMAC user binding + pure request_decisions use-cases.
"""Slack Bolt action handlers for IAM join-request and assistance-request DM cards."""
from __future__ import annotations

import asyncio, logging
from typing import Any

from .. import auth
from ..iam.authz_onboarding import classify_onboarding, is_onboarding_enforced
from ..iam.models import (
    AdminGuardrailError, IAMDatabaseUnavailableError, IAMError, IAMForbiddenError, IAMNotFoundError, IAMValidationError,
)
from ..iam.request_decisions import decide_join_request_use_case, resolve_assistance_use_case
from ..iam.runtime import get_iam_cache, get_iam_notifier, get_iam_repo, is_iam_enabled
from .slack_approval_helpers import extract_action_context, post_slack_ephemeral_error
from .slack_iam_blocks import format_frozen_assistance_card_blocks, format_frozen_join_card_blocks
from .slack_signing import verify_card_token

logger = logging.getLogger("darwin.slack.iam_actions")
_ACTION_IDS = ("darwin_iam_join_maintainer", "darwin_iam_join_member", "darwin_iam_join_viewer", "darwin_iam_join_reject", "darwin_iam_assist_resolve")


def register_iam_action_handlers(app: Any, channel: Any) -> None:
    """Register interactive Slack IAM admin card action handlers on Bolt app."""

    async def _handle_action(ack: Any, body: dict, client: Any, respond: Any = None) -> None:
        await ack()
        token, user_id, chan_id, thread_ts, msg_ts = extract_action_context(body)
        if not await channel._gate_check(client, user_id):
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":lock: Access denied.")
            return
        try:
            payload = verify_card_token(token, expected_user_id=user_id)
        except Exception:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: Invalid or expired IAM action card.")
            return
        if not (is_iam_enabled() and auth.is_auth_enabled()):
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: IAM is currently disabled.")
            return
        repo = get_iam_repo()
        if repo is None:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: IAM repository unavailable.")
            return
        try:
            actor = await channel._resolve_slack_principal(client, user_id)
        except IAMDatabaseUnavailableError:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: IAM database unavailable.")
            return
        if is_onboarding_enforced():
            status = classify_onboarding(actor)
            if status != "allow":
                msg = ":warning: IAM database unavailable." if status == "iam_unavailable" else ":lock: Complete Darwin onboarding before deciding IAM requests."
                await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, msg)
                return

        cache, notifier = get_iam_cache(), get_iam_notifier()
        kind, req_id, act = payload["k"], payload["id"], payload["act"]
        try:
            if kind == "join":
                out = await decide_join_request_use_case(
                    repo=repo, cache=cache, notifier=notifier, actor=actor, request_id=req_id, approve=(act != "reject"), role=(act if act != "reject" else None),
                )
            else:
                out = await resolve_assistance_use_case(repo=repo, cache=cache, notifier=notifier, actor=actor, request_id=req_id)
        except IAMForbiddenError:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":no_entry_sign: Not authorized for this IAM action."); return
        except (IAMNotFoundError, AdminGuardrailError, IAMValidationError) as exc:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, f":warning: {exc}"); return
        except IAMDatabaseUnavailableError:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: IAM database unavailable."); return
        except IAMError:
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, ":warning: Internal IAM error; please retry."); return

        try: req_u = await repo.fetch_principal(out.record.requester_email)
        except Exception: req_u = None
        req_dn, act_em = (req_u.display_name if req_u else ""), ("" if out.already_decided else (actor.email or ""))
        blocks = (format_frozen_join_card_blocks if kind == "join" else format_frozen_assistance_card_blocks)(
            out.record, actor_email=act_em, requester_display_name=req_dn,
        )
        if out.already_decided:
            by = getattr(out.record, "decided_by", None) or getattr(out.record, "resolved_by", None) or "another admin"
            await post_slack_ephemeral_error(client, chan_id, user_id, thread_ts, f":information_source: Already decided by {by}.")
        if chan_id and msg_ts:
            try: await asyncio.wait_for(client.chat_update(channel=chan_id, ts=msg_ts, text="IAM request decided", blocks=blocks), timeout=5.0)
            except Exception as exc: logger.warning("Failed to self-freeze IAM card %s: %s", req_id, exc)

    for action_id in _ACTION_IDS:
        app.action(action_id)(_handle_action)
