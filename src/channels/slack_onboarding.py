# BlackBoard/src/channels/slack_onboarding.py
# @ai-rules:
# 1. [Constraint]: <= 95L; Slack onboarding admission, 1.5s modal-open, and 2.2s shielded 3s view_submission ACK.
# 2. [Pattern]: 0 I/O when not is_onboarding_enforced(); sync pure field validation before shielded resolve+submit.
"""Slack onboarding gate, modal-open budget, and 3s view_submission ACK handlers."""
from __future__ import annotations
import asyncio, logging, time
from typing import Any
from ..iam.authz_onboarding import classify_onboarding, is_onboarding_enforced
from ..iam.models import DuplicatePendingRequestError, IAMDatabaseUnavailableError, IAMForbiddenError, IAMNotFoundError, IAMValidationError
from ..iam.onboarding import submit_user_onboarding
from ..iam.onboarding_models import normalize_vcs_username, validate_display_name
from ..iam.runtime import get_iam_cache, get_iam_notifier, get_iam_repo
from .onboarding_blocks import build_onboarding_cta_blocks, parse_onboarding_view_state
from .slack_signing import sign_onboarding_token, verify_onboarding_token
from .slack_stash import get_user_stash_nonce, stash_pending_prompt
logger = logging.getLogger("darwin.slack.onboarding")
_FIELD_TO_BLOCK = {"display_name": "blk_display_name", "github_username": "blk_github", "gitlab_username": "blk_gitlab", "ai_governance_ack": "blk_gov_ack"}
_budget = lambda started_at: min(1.5, max(0.3, 2.4 - (time.monotonic() - started_at))) if started_at is not None else 1.5
_NO_EMAIL, _DB_ERR = ":lock: Unable to read Slack email (requires `users:read.email` scope).", ":warning: IAM database unavailable; please retry."

async def admit_slack_user(
    channel: Any, client: Any, user_id: str, channel_id: str, *, kind: str = "dm", text: str = "",
    channel_type: str = "", thread_ts: str | None = None, event_ts: str | None = None,
    team_id: str | None = None, trigger_id: str | None = None, respond: Any = None, started_at: float | None = None,
) -> bool:
    """Enforce Slack onboarding when active; stash pending prompts and open modal or post CTA."""
    if not is_onboarding_enforced(): return True
    t0, redis = (time.monotonic() if started_at is None else started_at), getattr(getattr(channel, "_blackboard", None), "redis", None)
    note = lambda msg, blocks=None: channel._post_onboarding_notice(client, user_id, msg, blocks=blocks, channel_id=channel_id, thread_ts=thread_ts, respond=respond)
    stash_failed, replaced = False, []
    async def _safe_stash() -> str | None:
        nonlocal stash_failed
        if not text or redis is None: stash_failed = bool(text); return ""
        try: return await stash_pending_prompt(redis, user_id=user_id, payload={"kind": kind, "text": text, "channel_id": channel_id, "channel_type": channel_type, "thread_ts": thread_ts or "", "event_ts": event_ts or "", "team_id": team_id or ""}, replaced_out=replaced)
        except ValueError as exc: await note(f":warning: {exc}"); return None
        except Exception as exc: logger.warning("Slack stash failed for %s: %s", user_id, exc); stash_failed = True; return ""
    _tok = lambda n: sign_onboarding_token({"u": user_id, "n": n, **({"f": 1} if stash_failed else {})})
    _cta = lambda: ("Complete onboarding to continue (your prompt could not be saved — please re-send it afterward):" if stash_failed else ("Complete onboarding to continue (replaced your earlier pending prompt with this latest message):" if replaced else "Complete onboarding to continue:"))
    try: p = await asyncio.wait_for(channel._resolve_slack_principal(client, user_id), timeout=_budget(t0) if trigger_id else 5.0)
    except IAMDatabaseUnavailableError: await note(_DB_ERR); return False
    except asyncio.TimeoutError:
        if (nonce := await _safe_stash()) is None: return False
        await note(_cta(), blocks=build_onboarding_cta_blocks(nonce=_tok(nonce), text=_cta())); return False
    outcome = classify_onboarding(p, stateless_break_glass=False)
    if outcome == "allow": return True
    if outcome in ("unauthenticated", "iam_unavailable"): await note(_NO_EMAIL if outcome == "unauthenticated" else _DB_ERR); return False
    if (nonce := await _safe_stash()) is None: return False
    if trigger_id and kind in ("slash", "home"): await channel._open_onboarding_modal(client, user_id, channel_id, nonce, trigger_id, p, lambda: _budget(t0), respond=respond, thread_ts=thread_ts, stash_failed=stash_failed)
    else: await note(_cta(), blocks=build_onboarding_cta_blocks(nonce=_tok(nonce), text=_cta()))
    return False

def register_onboarding_handlers(app: Any, channel: Any) -> None:
    """Register darwin_open_onboarding button and darwin_onboarding_modal view handlers."""
    @app.action("darwin_open_onboarding")
    async def _handle_open(ack: Any, body: dict, client: Any, respond: Any = None) -> None:
        await ack(); t0 = time.monotonic()
        uid, chan = (body.get("user") or {}).get("id", ""), (body.get("channel") or {}).get("id", "") or ""
        if not await channel._gate_check(client, uid): return
        note = lambda msg: channel._post_onboarding_notice(client, uid, msg, channel_id=chan or uid, respond=respond)
        stash_failed = False
        try: meta = verify_onboarding_token(((body.get("actions") or [{}])[0] or {}).get("value", ""), expected_user_id=uid); nonce, stash_failed = meta["n"], bool(meta.get("f"))
        except Exception: nonce = await get_user_stash_nonce(getattr(getattr(channel, "_blackboard", None), "redis", None), uid)
        try: p = await asyncio.wait_for(channel._resolve_slack_principal(client, uid), timeout=_budget(t0))
        except IAMDatabaseUnavailableError: await note(_DB_ERR); return
        except asyncio.TimeoutError: p = None
        if p is not None and classify_onboarding(p) == "allow":
            await note(":white_check_mark: You're already onboarded!")
            if nonce or stash_failed: channel._spawn_bg_task(channel.replay_stashed_prompt(nonce, uid, client=client, stash_failed=stash_failed))
            return
        if p is not None and (not getattr(p, "email", None) or getattr(p, "iam_degraded", False)): await note(_NO_EMAIL if not getattr(p, "email", None) else _DB_ERR); return
        await channel._open_onboarding_modal(client, uid, chan or uid, nonce, body.get("trigger_id", ""), p, lambda: _budget(t0), respond=respond, skip_teams=(p is None), stash_failed=stash_failed)

    @app.view("darwin_onboarding_modal")
    async def _handle_view(ack: Any, body: dict, client: Any, view: dict | None = None) -> None:
        t0, v, uid = time.monotonic(), view or body.get("view") or {}, (body.get("user") or {}).get("id", "")
        try:
            if not await asyncio.wait_for(channel._gate_check(client, uid), timeout=0.8): return await ack()
        except asyncio.TimeoutError: return await ack()
        try: meta = verify_onboarding_token(v.get("private_metadata", ""), expected_user_id=uid); nonce, stash_failed = meta["n"], bool(meta.get("f"))
        except Exception: return await ack(response_action="errors", errors={"blk_display_name": "Session expired. Please re-open onboarding."})
        data = parse_onboarding_view_state(v)
        try:
            validate_display_name(data.display_name); normalize_vcs_username(data.github_username, "github"); normalize_vcs_username(data.gitlab_username, "gitlab")
            if not data.ai_governance_ack: raise IAMValidationError("AI governance acknowledgment is required", field="ai_governance_ack")
        except IAMValidationError as exc: return await ack(response_action="errors", errors={_FIELD_TO_BLOCK.get(exc.field or "", "blk_display_name"): str(exc)})
        async def _resolve_and_submit() -> Any:
            p = await channel._resolve_slack_principal(client, uid)
            if getattr(p, "iam_degraded", False) or not getattr(p, "email", None): raise IAMDatabaseUnavailableError("IAM unavailable")
            if classify_onboarding(p, stateless_break_glass=False) == "allow" and not data.join_team_slugs and not data.request_assistance: return p
            return await submit_user_onboarding(repo=get_iam_repo(), cache=get_iam_cache(), notifier=get_iam_notifier(), principal=p, data=data)
        task = channel._spawn_bg_task(_resolve_and_submit())
        try: await asyncio.wait_for(asyncio.shield(task), timeout=min(2.2, max(0.3, 2.5 - (time.monotonic() - t0))))
        except asyncio.TimeoutError: await ack(); channel._spawn_bg_task(channel._finish_delayed_onboarding(task, nonce, uid, client, stash_failed=stash_failed)); return
        except IAMValidationError as exc: return await ack(response_action="errors", errors={_FIELD_TO_BLOCK.get(exc.field or "", "blk_display_name"): str(exc)})
        except IAMForbiddenError as exc: return await ack(response_action="errors", errors={"blk_scope": str(exc)})
        except (IAMNotFoundError, DuplicatePendingRequestError) as exc: return await ack(response_action="errors", errors={"blk_teams": str(exc)})
        except Exception: await ack(); return await channel._post_onboarding_notice(client, uid, _DB_ERR, blocks=build_onboarding_cta_blocks(nonce=sign_onboarding_token({"u": uid, "n": nonce, **({"f": 1} if stash_failed else {})}), text="Onboarding failed — click to retry:"))
        await ack(); channel._spawn_bg_task(channel.replay_stashed_prompt(nonce, uid, client=client, stash_failed=stash_failed))
