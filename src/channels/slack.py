# BlackBoard/src/channels/slack.py
# @ai-rules:
# 1. [Constraint]: Single Socket Mode connection. If Brain scales, only one replica enables Slack.
# 2. [Pattern]: agent_view model. DMs arrive as message.im events. Top-level DMs (no thread_ts) create events;
#    threaded replies map to existing events. No AsyncAssistant middleware — all routing is in on_dm_message.
# 3. [Pattern]: Phase 2 -- Aligner events auto-open #darwin-infra threads on brain.route (agent dispatched). Trivial auto-closed events stay silent.
# 4. [Pattern]: broadcast_handler routes by message["type"]. DM threads: brain_thinking -> setStatus only,
#    turn -> Block Kit. Legacy: brain_thinking -> emoji, turn -> Block Kit.
# 5. [Gotcha]: Bolt's AsyncIgnoringSelfEvents middleware prevents infinite loops from bot's own thread replies.
# 6. [Pattern]: safe_react fails gracefully if reactions:write scope is missing.
# 7. [Pattern]: _dm_context stores {channel, thread_ts, user_id, team_id, _last_status_at} per event for setStatus
#    calls and DM routing. Populated in on_dm_message create branch, handle_create_event_modal, and
#    open_dm_thread. Self-heals on reply if missing (restart recovery).
#    Lazy hydration via _ensure_dm_context() in broadcast_handler (protects against BRPOP race).
# 8. [Pattern]: _INTERNAL_TURNS (actor, action) frozenset prevents internal turns from leaking into
#    user Slack threads. Applied in _handle_legacy_turn via tuple matching. Extensible for non-brain
#    actors (e.g., system.notification). The is_quiet whitelist is the inverse for infra threads.
#    tool_result is handled separately: _USER_VISIBLE_TOOL_RESULTS whitelist + slack_thread_ts gate.
# 9. [Pattern]: SlackAccessGate (OCP Group-based) gates entry points via _gate_check; admit_slack_user
#    enforces IAM onboarding when IAM_ENFORCE_ONBOARDING=true (stashing prompts & replaying via _ingest_*).
#    Intentionally ungated: handle_feedback (feedback on rejection messages).
#    Approve/reject share _authorize_plan_decision (gate -> closed-event -> identity -> onboarding -> can_approve_event).
#    Maintainers (SlackAccessGate.is_maintainer) get APPROVER_GROUPS/OBS_ADMIN_GROUPS roles only when
#    configured; unset groups yield no roles (fail-closed, never a synthesized "admin") and retain
#    stateless break-glass on _authorize_plan_decision during PG16 outages.
#    users_info returns AsyncSlackResponse (not a dict): read via .get(), never isinstance(dict).
#    Home tab forks to access-denied or onboarding-CTA view for unauthorized/un-onboarded users.
# 10. [Gotcha]: chat.postMessage(channel=user_id) returns the real DM channel_id in result["channel"].
#    Always use result["channel"] for mappings, never user_id.
# 11. [Pattern]: Tool-driven progress messages (feature-flagged via SLACK_PROGRESS_ENABLED) replace raw
#    LLM text streaming. On brain.tool_result turns in DM threads, _progress_ts/_progress_last_phrase
#    post/update a single ephemeral status message per event (see _TOOL_PROGRESS_PHRASES). Deleted via
#    chat_delete when brain.response arrives or on event_closed (orphan cleanup). _SLACK_API_TIMEOUT
#    (5s) on all Slack API calls in broadcast path. All chat.delete calls wrapped in try/except --
#    Block Kit response posting proceeds unconditionally even if cleanup fails.
# 12. [Pattern]: _ensure_dm_context lazy hydration: if _dm_context missing at broadcast time,
#    queries blackboard for DM channel events (source=slack, channel starts with "D").
#    Protects against Brain BRPOP race consuming event before on_dm_message dict assignment.
# 13. [Gotcha]: Thread-mapped lookups are tri-state (NEW-3, lookup_event). UNAVAILABLE -> in-thread
#    notice and return; never treat as a miss (no orphan create, no thread remap).
"""SlackChannel adapter -- bidirectional Slack integration via Socket Mode."""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
import re
import time
from typing import TYPE_CHECKING, Any, NamedTuple

from slack_bolt.async_app import AsyncApp
from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
from slack_sdk.errors import SlackApiError

from .formatter import (
    format_turn, format_event_summary, get_turn_attachment_color,
    get_agent_notification_text, extract_tables, table_block_to_code_block,
    truncate_text, MAX_SECTION_TEXT,
)
from .slack_tenancy import (
    can_slack_user_mutate_event, filter_slack_events_for_user,
    resolve_slack_intake_stamp, resolve_slack_principal, resolve_slack_target_channel,
)
from ..agents.event_namer import spawn_event_namer_task
from ..iam.authz_tenancy import LEGACY_UNOWNED_OWNER, canonical_workspace_id
from ..iam.binding_resolver import get_all_team_slack_channels
from ..iam.models import IAMForbiddenError
from ..iam.runtime import is_tenancy_enforced
from ..state.archive_cold_tier import lookup_event
from ..state.archive_models import ColdLookupStatus
from ..utils.followup_context import build_followup_turns
from ..utils.prompt_sanitize import fallback_title
from ..models import ConversationTurn, EventEvidence

if TYPE_CHECKING:
    from ..agents.brain import Brain
    from ..auth import UserContext
    from ..slack_gate import SlackAccessGate
    from ..state.blackboard import BlackboardState

logger = logging.getLogger("darwin.slack")

_CANONICAL_WORKER_ROLES = (
    "architect", "sysadmin", "developer", "qe",
    "security_analyst", "code_reviewer", "explorer",
)
_WORKER_ACTIONS = (
    "execute", "plan_step", "run_command", "cancel",
    "error", "message", "huddle", "teammate",
)

_INTERNAL_TURNS = frozenset(
    {
        ("brain", "triage"), ("brain", "phase"), ("brain", "respond_jarvis"),
        ("brain", "hold_watch"), ("brain", "intermediate"),
        ("brain", "hold_watch_wake"), ("brain", "think"),
        ("brain", "plan"),
        ("system", "notification"),
        ("system", "steering"),
        ("system", "restart_resume"),
        ("jarvis", "message"), ("jarvis", "evidence"), ("jarvis", "insight"),
        ("dispatcher", "acknowledge"), ("dispatcher", "connected"),
        ("dispatcher", "paused"), ("dispatcher", "failed"),
    }
    | {
        (role, action)
        for role in _CANONICAL_WORKER_ROLES
        for action in _WORKER_ACTIONS
    }
)

# Tools whose tool_result turns contain user-relevant confirmations/data.
# Maintenance: add new user-facing tools here when created.
_USER_VISIBLE_TOOL_RESULTS = frozenset({
    "take_note",
})

_SLACK_API_TIMEOUT = 5.0
_ARCHIVE_UNAVAILABLE_TEXT = (
    ":hourglass: The event archive is temporarily unavailable; please try again shortly."
)

# Tool-driven progress phrases shown in DM threads while FRIDAY works.
# Maintenance: add new phrases here as tools are added; unknown tools fall back
# to a generic phrase via .get().
_TOOL_PROGRESS_PHRASES: dict[str, str] = {
    "classify_event": "Assessing the situation...",
    "consult_deep_memory": "Checking knowledge base...",
    "refresh_github_context": "Reviewing GitHub status...",
    "refresh_gitlab_context": "Checking GitLab pipeline...",
    "search_open_incidents": "Looking for related incidents...",
    "set_phase": "Working on your request...",
    "take_note": "Taking notes...",
    "record_observation": "Taking notes...",
    "list_observations": "Reviewing observations...",
}


class _PlanDecision(NamedTuple):
    """Result of a passed approve/reject authorization check."""
    event_doc: Any
    display_name: str
    email: str
    clean_ident: str
    clean_name: str
    user_ctx: "UserContext | None" = None


class SlackChannel:
    """Adapter wrapping Slack Bolt AsyncApp with Socket Mode."""

    def __init__(
        self,
        bot_token: str = "",
        app_token: str = "",
        infra_channel: str = "",
        mr_fallback_channel: str = "",
        blackboard: "BlackboardState | None" = None,
        brain: "Brain | None" = None,
        access_gate: "SlackAccessGate | None" = None,
    ) -> None:
        self._app_token = app_token
        self._access_gate = access_gate
        self._infra_channel = infra_channel
        self._mr_fallback_channel = mr_fallback_channel
        self._blackboard = blackboard
        self._brain = brain
        self._handler: AsyncSocketModeHandler | None = None
        self._user_name_cache: dict[str, tuple[str, float]] = {}
        self._user_email_cache: dict[str, str] = {}
        self._USER_CACHE_TTL = 3600
        self._thinking_msg: dict[str, tuple[str, str]] = {}  # event_id -> (channel, msg_ts)
        self._dm_context: dict[str, dict] = {}  # event_id -> {channel, thread_ts, user_id, team_id, _last_status_at}
        self._quiet_events: set[str] = set()  # events from @mention -- suppress noise, show only results
        self._quiet_cache: dict[str, bool] = {}  # negative-only L1 cache for Redis quiet-mode misses

        # Tool-driven progress messages (DM only, feature-flagged)
        self._progress_ts: dict[str, str] = {}  # event_id -> Slack message ts
        self._progress_last_phrase: dict[str, str] = {}  # event_id -> last posted phrase (dedup)
        self._progress_failed: set[str] = set()  # event_id -> circuit breaker (skip after post/update failure)
        self._progress_locks: dict[str, asyncio.Lock] = {}  # event_id -> serializes post/update/cleanup
        self._progress_enabled = os.getenv("SLACK_PROGRESS_ENABLED", "false").lower() == "true"
        self._bg_tasks: set[asyncio.Task[Any]] = set()

        if bot_token:
            self._app = AsyncApp(token=bot_token)
            self._register_handlers()
        else:
            self._app = None

    async def _resolve_display_name(self, client: Any, user_id: str) -> str:
        """Resolve Slack user_id to display name with TTL cache.

        ``users_info`` returns ``AsyncSlackResponse`` in production (not a ``dict``
        subclass), so the payload is read via ``.get()`` rather than ``isinstance(dict)``.
        Failed lookups or a missing ``user`` object are NOT cached: caching an empty
        email would make SlackAccessGate deny the user (``no_email``) until restart.
        """
        name_cache = getattr(self, "_user_name_cache", None)
        if name_cache is None:
            name_cache = {}
            self._user_name_cache = name_cache
        email_cache = getattr(self, "_user_email_cache", None)
        if email_cache is None:
            email_cache = {}
            self._user_email_cache = email_cache
        email_ts = getattr(self, "_user_email_ts", None)
        if email_ts is None: email_ts = {}; self._user_email_ts = email_ts
        ttl = getattr(self, "_USER_CACHE_TTL", 3600)
        cached = name_cache.get(user_id)
        if cached and (time.time() - cached[1]) < ttl:
            return cached[0]
        try:
            info = await asyncio.wait_for(client.users_info(user=user_id), timeout=_SLACK_API_TIMEOUT)
            user_obj = info.get("user") if hasattr(info, "get") else None
            if not user_obj or not hasattr(user_obj, "get"):
                logger.warning(f"users_info for {user_id} returned no user object; not caching")
                return user_id
            profile = user_obj.get("profile") or {}
            name = profile.get("display_name") or user_obj.get("real_name") or user_id
            email = profile.get("email", "")
            name = str(name) if isinstance(name, str) else user_id
            email = str(email) if isinstance(email, str) else ""
            name_cache[user_id] = (name, time.time())
            email_cache[user_id] = email
            email_ts[user_id] = time.time()
            return name
        except Exception as e:
            logger.warning(f"Failed to resolve display name for {user_id}: {e}")
            return user_id

    def _get_cached_email(self, user_id: str) -> str | None:
        """Return cached email for a Slack user_id, or None on cache miss.

        Returns empty string if profile was resolved but had no email.
        Distinguishes 'not checked yet' (None) from 'checked, no email' ("")."""
        email_cache = getattr(self, "_user_email_cache", None)
        if email_cache is None:
            return None
        email_ts = getattr(self, "_user_email_ts", None)
        if email_ts is not None and user_id in email_ts and (time.time() - email_ts[user_id]) >= getattr(self, "_USER_CACHE_TTL", 3600):
            return None
        return email_cache.get(user_id)

    async def _gate_check(self, client: Any, user_id: str) -> bool:
        """Check if a Slack user is authorized via the OCP Group gate.

        Resolves email on cache miss (first interaction from new user).
        Returns True if no gate is configured (gate disabled).
        """
        if not self._access_gate:
            return True
        email = self._get_cached_email(user_id)
        if email is None:
            await self._resolve_display_name(client, user_id)
            email = self._get_cached_email(user_id) or ""
        res = self._access_gate.check(email)
        return bool(await res) if inspect.isawaitable(res) else bool(res)

    def _maintainer_roles(self, email: str) -> list[str]:
        """Map a verified Slack maintainer email onto the configured approver groups.

        Maintainer status is established by SlackAccessGate (static maintainer emails).
        It grants approve/reject rights only when APPROVER_GROUPS (or, failing that,
        OBS_ADMIN_GROUPS) is configured: the maintainer is given those group names as
        roles so can_approve_event's role check applies unchanged. When both are unset
        this returns [] -- no placeholder role is synthesized -- so unowned events stay
        fail-closed (can_approve_event denies when auth is enabled).
        """
        from ..auth import APPROVER_GROUPS, OBS_ADMIN_GROUPS

        if not (self._access_gate and email and self._access_gate.is_maintainer(email)):
            return []
        return list(APPROVER_GROUPS or OBS_ADMIN_GROUPS)

    async def _authorize_plan_decision(
        self,
        client: Any,
        *,
        event_id: str,
        user: str,
        channel: str,
        thread_ts: str,
        verb: str,
    ) -> "_PlanDecision | None":
        """Shared gate + closed-event + identity + RBAC checks for approve/reject buttons.

        Returns a _PlanDecision when the user may act, or None after the denial (or
        closed/missing event) has been handled. ``verb`` is "approve" or "reject".
        """
        from ..auth import (
            get_user_from_slack, can_approve_event, resolve_approval_identity,
            warm_approval_target_binding, DEX_ENABLED, TRUSTED_PROXY_ENABLED,
        )
        from ..slack_gate import _mask_email

        async def _deny(text: str, log_label: str) -> None:
            if not (channel and user):
                return
            try:
                await asyncio.wait_for(
                    client.chat_postEphemeral(
                        channel=channel, user=user, thread_ts=thread_ts, text=text,
                    ),
                    timeout=_SLACK_API_TIMEOUT,
                )
            except Exception as e:
                logger.warning(f"Slack {verb} {log_label} ephemeral failed: {e}")

        if not await self._gate_check(client, user):
            await _deny(
                ":lock: Access denied. Contact the app maintainer to be added to the authorized group.",
                "gate",
            )
            return None

        event_doc = await self._blackboard.get_event(event_id)
        if not event_doc or getattr(event_doc, "status", None) == "closed":
            return None

        display_name = await self._resolve_display_name(client, user)
        email = self._get_cached_email(user)
        email_str = email if isinstance(email, str) else ""
        clean_ident, clean_name = resolve_approval_identity(email_str, display_name, fallback=user)
        clean_name_str = clean_name if isinstance(clean_name, str) else user
        clean_ident_str = clean_ident if isinstance(clean_ident, str) else user

        maintainer_roles = self._maintainer_roles(email_str)
        from ..iam.authz_onboarding import classify_onboarding, is_onboarding_enforced
        if is_tenancy_enforced():
            principal = await resolve_slack_principal(self, user, client=client)
            if is_onboarding_enforced():
                ob_outcome = classify_onboarding(principal, stateless_break_glass=bool(maintainer_roles))
                if ob_outcome == "unauthenticated": await _deny(":lock: Unable to read Slack email (requires `users:read.email` scope).", "unauthenticated"); return None
                if ob_outcome == "iam_unavailable": await _deny(":warning: IAM database is temporarily unavailable; please try again.", "iam_unavailable"); return None
                if ob_outcome == "onboarding_required": await _deny(":lock: Please complete Darwin onboarding before approving or rejecting plans.", "onboarding_required"); return None
            elif getattr(principal, "iam_degraded", False) and not maintainer_roles:
                await _deny(":warning: IAM database is temporarily unavailable; please try again.", "iam_unavailable"); return None
            authorized = await can_slack_user_mutate_event(self, user, event_doc, min_team_role="maintainer", client=client, principal=principal)
            user_ctx = principal
        else:
            user_ctx = get_user_from_slack(user, display_name, email_str, roles=maintainer_roles)
            _slack_auth = bool(DEX_ENABLED or TRUSTED_PROXY_ENABLED)
            if _slack_auth:
                await warm_approval_target_binding(event_doc)
            authorized = can_approve_event(user_ctx, event_doc, auth_enabled=_slack_auth)
        if not authorized:
            logger.warning(f"Slack {verb} forbidden on {event_id} by {user} ({_mask_email(email_str)})")
            noun = "approve" if verb == "approve" else "reject"
            plural = "Approvals" if verb == "approve" else "Rejections"
            await _deny(
                f":lock: You are not authorized to {noun} this plan on event {event_id}. "
                f"{plural} require ownership or approver permissions.",
                "forbidden",
            )
            return None

        return _PlanDecision(
            event_doc=event_doc,
            display_name=display_name,
            email=email_str,
            clean_ident=clean_ident_str,
            clean_name=clean_name_str,
            user_ctx=user_ctx,
        )

    async def _post_followup_denied(self, client: Any, channel: str, user: str, thread_ts: str, *, is_im: bool = False) -> None:
        msg = ":lock: You are not authorized to follow up on this event."
        try:
            if is_im: await client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=msg)
            else: await asyncio.wait_for(client.chat_postEphemeral(channel=channel, user=user, thread_ts=thread_ts, text=msg), timeout=_SLACK_API_TIMEOUT)
        except Exception:
            pass

    async def _lookup_thread_event(
        self, client: Any, event_id: str, channel: str, thread_ts: str,
    ) -> tuple[Any, bool]:
        """Tri-state read of a thread-mapped event (NEW-3). Returns (doc_or_None, available).

        available=False means the cold archive is UNAVAILABLE: the user is told in-thread and the
        caller MUST stop (never treat it as a miss and create/remap a new event).
        """
        lookup = await lookup_event(self._blackboard, event_id)
        if lookup.status != ColdLookupStatus.UNAVAILABLE:
            return lookup.event, True
        logger.warning("Slack thread lookup: archive unavailable for %s; not creating", event_id)
        try:
            await asyncio.wait_for(client.chat_postMessage(
                channel=channel, thread_ts=thread_ts, text=_ARCHIVE_UNAVAILABLE_TEXT,
            ), timeout=_SLACK_API_TIMEOUT)
        except Exception as exc:
            logger.debug("archive-unavailable notice failed for %s: %s", event_id, exc)
        return None, False

    async def _create_followup_event(
        self, event_doc: Any, original_id: str, text: str,
        channel: str, thread_ts: str, user_id: str, display_name: str,
    ) -> str:
        """Create a follow-up event from a closed event with prior context seeding.

        Returns the new event ID. Caller handles UI-specific actions (set_title, react).
        """
        # Seeded WITH the event (create_event persists them before LPUSH) so the Brain
        # never pops a blank event (evt-996e33ec). create_event renumbers them 1..N.
        user_turn = ConversationTurn(
            turn=2, actor="user", action="message",
            thoughts=text, source="slack",
            user_name=display_name,
        )
        email = self._get_cached_email(user_id) or ""
        created_by_email = email or None
        fallback = fallback_title(text)
        tenant_kw: dict[str, Any] = {}
        if is_tenancy_enforced():
            principal = await resolve_slack_principal(self, user_id)
            try: stamp = await resolve_slack_intake_stamp(principal, parent_event=event_doc)
            except IAMForbiddenError: logger.warning("[Audit] Denied Slack follow-up: event_id=%s user_id=%s", original_id, user_id); return ""
            tenant_kw = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
            created_by_email = stamp.created_by_email or created_by_email
        new_event_id = await self._blackboard.create_event(
            source="slack",
            service=event_doc.service,
            reason=f"Follow-up on {original_id}: {text[:200]}",
            evidence=EventEvidence(
                display_text=f"Follow-up on [{original_id}]: {text}",
                source_type="slack",
                triggered_by=display_name,
                domain="disorder",
                severity="info",
            ),
            slack_channel_id=channel,
            slack_thread_ts=thread_ts,
            slack_user_id=user_id,
            created_by_email=created_by_email,
            initial_turns=build_followup_turns(event_doc, user_turn),
            followup_from=original_id,
            title=fallback,
            title_source="fallback",
            **tenant_kw,
        )
        parent_event_id = getattr(event_doc, "id", None)
        if parent_event_id and await self._is_quiet_event(parent_event_id):
            await self._mark_quiet_event(new_event_id)
        try:
            spawn_event_namer_task(self._blackboard, self._brain, new_event_id, text, "slack")
        except Exception as e:
            logger.warning("Failed to spawn event namer task for %s: %s", new_event_id, e)
        await self._blackboard.set_slack_mapping(channel, thread_ts, new_event_id)
        return new_event_id

    _EVENT_ID_RE = re.compile(r"\A[a-zA-Z0-9_-]{1,64}\Z")

    @staticmethod
    def _extract_action_context(body: Any) -> tuple[str, str, str, str, str]:
        """Safely extract (raw_value, user_id, channel_id, thread_ts, message_ts) from a Slack action body."""
        if not isinstance(body, dict):
            return "", "", "", "", ""
        actions = body.get("actions")
        raw_val = actions[0].get("value") if isinstance(actions, list) and actions and isinstance(actions[0], dict) else ""
        val = raw_val if isinstance(raw_val, str) else ""
        user_obj = body.get("user")
        raw_user = user_obj.get("id") if isinstance(user_obj, dict) else ""
        user = raw_user if isinstance(raw_user, str) else ""
        chan_obj = body.get("channel")
        raw_chan = chan_obj.get("id") if isinstance(chan_obj, dict) else ""
        channel = raw_chan if isinstance(raw_chan, str) else ""
        msg = body.get("message")
        raw_ts = (msg.get("thread_ts") or msg.get("ts")) if isinstance(msg, dict) else ""
        thread_ts = raw_ts if isinstance(raw_ts, str) else ""
        msg_ts = msg.get("ts") if isinstance(msg, dict) else ""
        message_ts = msg_ts if isinstance(msg_ts, str) else ""
        return val, user, channel, thread_ts, message_ts

    @staticmethod
    def _extract_action_fields(body: Any) -> tuple[str, str, str, str]:
        val, user, chan, thread, _ = SlackChannel._extract_action_context(body)
        return val, user, chan, thread

    async def _complete_slack_approve(
        self,
        client: Any,
        *,
        event_id: str,
        user: str,
        channel: str,
        thread_ts: str,
        expected_sha: str | None = None,
        message_ts: str | None = None,
        decision: Any = None,
    ) -> None:
        from ..utils.vcs_approval import check_approval_sha_drift, is_already_resolved_non_waiting, resolve_live_head_sha

        if decision is None:
            decision = await self._authorize_plan_decision(
                client, event_id=event_id, user=user, channel=channel,
                thread_ts=thread_ts, verb="approve",
            )
            if decision is None:
                return
        from ..models import PendingApproval
        if isinstance(getattr(decision.event_doc, "pending_approval", None), PendingApproval):
            from .slack_approvals import _process_decision
            from ..routes.approval_decision_helpers import DecisionRequest
            await _process_decision(
                client, self, event_id, user, channel, thread_ts, "",
                legacy_mode="approve",
                req=DecisionRequest(expected_sha=expected_sha),
                message_ts=message_ts,
                decision=decision,
            )
            return
        if is_already_resolved_non_waiting(decision.event_doc):
            try:
                await client.chat_postEphemeral(
                    channel=channel,
                    user=user,
                    thread_ts=thread_ts,
                    text="This approval request has already been resolved or closed.",
                )
            except Exception:
                pass
            return
        event_doc = decision.event_doc
        email_str = decision.email
        clean_name_str = decision.clean_name
        clean_ident_str = decision.clean_ident

        try:
            mr_id, mr_sha = await resolve_live_head_sha(event_doc)
        except Exception as exc:
            logger.warning("Slack approve: resolve_live_head_sha failed for %s (%s)", event_id, type(exc).__name__)
            mr_id, mr_sha = None, None
        fresh_doc = await self._blackboard.get_event(event_id)
        if not fresh_doc:
            return
        drift = check_approval_sha_drift(fresh_doc, mr_sha, expected_sha=expected_sha)
        if not drift.allowed:
            if drift.code == "sha_drift" and drift.live_sha:
                req_short = (drift.approval_requested_sha or "unknown")[:8]
                live_short = drift.live_sha[:8]
                warn_text = (
                    f":warning: HEAD SHA changed since approval was requested "
                    f"(`{req_short}` -> `{live_short}`). Confirm approval for `{live_short}`?"
                )
                blocks = [
                    {
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": warn_text},
                    },
                    {
                        "type": "actions",
                        "elements": [
                            {
                                "type": "button",
                                "text": {
                                    "type": "plain_text",
                                    "text": f"Approve New SHA ({live_short})",
                                },
                                "style": "primary",
                                "action_id": "darwin_approve_sha",
                                "value": f"{event_id}:{drift.live_sha}",
                            },
                        ],
                    },
                ]
                try:
                    await client.chat_postMessage(
                        channel=channel,
                        thread_ts=thread_ts,
                        text=warn_text,
                        blocks=blocks,
                    )
                except Exception as e:
                    logger.warning(f"Slack SHA drift prompt failed for {event_id}: {e}")
            else:
                try:
                    await client.chat_postMessage(
                        channel=channel,
                        thread_ts=thread_ts,
                        text=f":warning: Approval blocked: {drift.detail}",
                    )
                except Exception as e:
                    logger.warning(f"Slack approval block message failed for {event_id}: {e}")
            return

        raw_fresh_req = getattr(fresh_doc, "approval_requested_sha", None)
        fresh_req_sha = raw_fresh_req if isinstance(raw_fresh_req, str) else None
        stamp_res = self._blackboard.stamp_event(
            event_id,
            _expected_requested_sha=fresh_req_sha,
            _require_no_pending=True,
            approved_by=clean_ident_str,
            approved_mr_id=mr_id,
            approved_mr_sha=mr_sha,
            approval_requested_sha=None,
            approved_category=("git_merge" if mr_sha else None),
        )
        stamped = await stamp_res if inspect.isawaitable(stamp_res) else stamp_res
        if stamped is False:
            try:
                await client.chat_postMessage(
                    channel=channel,
                    thread_ts=thread_ts,
                    text=":warning: Approval blocked: Event state changed concurrently; please refresh and retry.",
                )
            except Exception as e:
                logger.warning(f"Slack CAS conflict message failed for {event_id}: {e}")
            return

        thought_msg = "User approved the plan."
        if mr_id and mr_sha:
            thought_msg = f"User approved plan for MR/PR !{mr_id} at HEAD {mr_sha[:8]}."

        conv_len = len(fresh_doc.conversation) if fresh_doc and fresh_doc.conversation else 0
        turn = ConversationTurn(
            turn=conv_len + 1,
            actor="user",
            action="approve",
            thoughts=thought_msg,
            source="slack",
            user=clean_name_str,
            user_name=clean_name_str,
            user_email=email_str,
            approved_by=clean_ident_str,
            approved_mr_id=mr_id,
            approved_mr_sha=mr_sha,
        )
        try:
            await self._blackboard.append_turn(event_id, turn)
        except RuntimeError as exc:
            logger.warning(f"Slack approve append_turn failed on {event_id}: {exc}")
            await self._post_ephemeral_notice(client, channel=channel, user=user, text="Decision recorded, but appending turn failed due to concurrent update error.")
        self._brain.clear_waiting(event_id)
        await self._brain.resume_if_parked(event_id)
        self._brain.enqueue_for_processing(event_id)
        
        if message_ts:
            try:
                from .approval_blocks import format_frozen_approval_blocks
                from ..models import ApprovalResolution
                res = ApprovalResolution(
                    outcome="closed",
                    effect="approve",
                    resolved_by=clean_name_str,
                    resolved_at=time.time(),
                    option_id="approve",
                    option_label="Approve plan",
                )
                plan_text = "Plan ready for review."
                if fresh_doc.conversation:
                    req_turn = next((t for t in reversed(fresh_doc.conversation) if t.action == "request_approval"), None)
                    if req_turn:
                        plan_text = req_turn.plan or req_turn.thoughts or plan_text
                blocks = format_frozen_approval_blocks(plan_text, [], res)
                await client.chat_update(channel=channel, ts=message_ts, text="Decision recorded", blocks=blocks)
            except Exception as e:
                logger.warning(f"Failed to freeze approval message: {e}")

        await self._safe_react(client, channel, thread_ts, "white_check_mark")
        logger.info(f"Slack approve on {event_id} by {user} (mr_id={mr_id}, sha={mr_sha})")

    def _spawn_bg_task(self, coro: Any) -> asyncio.Task[Any]:
        """Track background tasks on SlackChannel (lazy-safe for __new__ harnesses)."""
        tasks = getattr(self, "_bg_tasks", None)
        if tasks is None:
            tasks = set()
            self._bg_tasks = tasks
        task = asyncio.create_task(coro)
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return task

    async def _resolve_slack_principal(self, client: Any, user_id: str) -> Any:
        """Resolve a Slack user into PrincipalContext with stateless_break_glass=False."""
        from ..auth import get_user_from_slack
        from ..iam.authz_identity import resolve_principal_from_user

        cached_email = self._get_cached_email(user_id)
        display_name = await self._resolve_display_name(client, user_id)
        email = self._get_cached_email(user_id) or cached_email or ""
        return await resolve_principal_from_user(get_user_from_slack(user_id, display_name, email, roles=[]))

    async def _post_onboarding_notice(
        self, client: Any, user_id: str, text: str, *, blocks: list[dict] | None = None,
        channel_id: str = "", thread_ts: str | None = None, respond: Any = None,
    ) -> None:
        """Deliver an onboarding notice or CTA via respond, ephemeral channel message, or DM."""
        kw: dict[str, Any] = {"text": text, **({"blocks": blocks} if blocks else {})}
        if callable(respond):
            try:
                await respond(**kw); return
            except Exception as exc: logger.debug("Onboarding respond failed, falling back: %s", exc)
        if channel_id and not channel_id.startswith(("D", "U")):
            eph_kw = {**kw, "channel": channel_id, "user": user_id, **({"thread_ts": thread_ts} if thread_ts else {})}
            try:
                await asyncio.wait_for(client.chat_postEphemeral(**eph_kw), timeout=_SLACK_API_TIMEOUT); return
            except Exception as exc: logger.debug("Onboarding ephemeral failed, falling back to DM: %s", exc)
        dm_chan = channel_id if channel_id.startswith("D") else user_id
        dm_kw = {**kw, "channel": dm_chan, **({"thread_ts": thread_ts} if thread_ts and dm_chan == channel_id else {})}
        try: await asyncio.wait_for(client.chat_postMessage(**dm_kw), timeout=_SLACK_API_TIMEOUT)
        except Exception as exc: logger.warning("Failed to deliver onboarding notice to %s: %s", user_id, exc)

    async def _open_onboarding_modal(
        self, client: Any, user_id: str, channel_id: str, nonce: str, trigger_id: str, principal: Any,
        budget_fn: Any, *, respond: Any = None, thread_ts: str | None = None, skip_teams: bool = False, stash_failed: bool = False,
    ) -> None:
        """Fetch teams within remaining trigger_id budget and open onboarding modal (or CTA fallback)."""
        from ..iam.runtime import get_iam_repo
        from .onboarding_blocks import build_onboarding_cta_blocks, build_onboarding_modal
        from .slack_signing import sign_onboarding_token
        repo, teams = get_iam_repo(), []
        if not skip_teams and repo is not None:
            async def _safe_teams() -> list[Any]:
                try: return await repo.list_teams()
                except Exception: return []
            t = self._spawn_bg_task(_safe_teams())
            try: teams = await asyncio.wait_for(asyncio.shield(t), timeout=budget_fn())
            except asyncio.TimeoutError: teams = []
        cached_dn = (getattr(self, "_user_name_cache", None) or {}).get(user_id, ("", 0))[0]
        tok = sign_onboarding_token({"u": user_id, "n": nonce, **({"f": 1} if stash_failed else {})})
        view = build_onboarding_modal(
            teams=teams, private_metadata=tok,
            display_name=getattr(principal, "display_name", "") or cached_dn or "",
            github_username=getattr(principal, "github_username", "") or "",
            gitlab_username=getattr(principal, "gitlab_username", "") or "",
            is_platform_admin=getattr(principal, "is_platform_admin", False) is True,
            default_view=getattr(principal, "default_view", "workspace") or "workspace",
            default_scope=getattr(principal, "default_scope", "private") or "private",
        )
        try: await asyncio.wait_for(client.views_open(trigger_id=trigger_id, view=view), timeout=_SLACK_API_TIMEOUT)
        except (SlackApiError, OSError, asyncio.TimeoutError):
            cta = build_onboarding_cta_blocks(nonce=tok)
            await self._post_onboarding_notice(client, user_id, "Session expired — click below to open onboarding:", blocks=cta, channel_id=channel_id, thread_ts=thread_ts, respond=respond)

    async def _finish_delayed_onboarding(self, task: asyncio.Task[Any], nonce: str, user_id: str, client: Any, *, stash_failed: bool = False) -> None:
        """Await a slow (>2.2s) onboarding commit and replay stashed prompt or DM retry CTA."""
        from ..iam.models import DuplicatePendingRequestError, IAMDatabaseUnavailableError, IAMForbiddenError, IAMNotFoundError, IAMValidationError
        from .onboarding_blocks import build_onboarding_cta_blocks
        from .slack_iam_blocks import _escape_mrkdwn
        from .slack_signing import sign_onboarding_token
        _tok = lambda: sign_onboarding_token({"u": user_id, "n": nonce, **({"f": 1} if stash_failed else {})})
        try: await task
        except IAMDatabaseUnavailableError:
            cta = build_onboarding_cta_blocks(nonce=_tok(), text="IAM database unavailable — click to retry:")
            await self._post_onboarding_notice(client, user_id, ":warning: IAM database unavailable; please retry.", blocks=cta); return
        except (IAMValidationError, IAMForbiddenError, IAMNotFoundError, DuplicatePendingRequestError) as exc:
            cta = build_onboarding_cta_blocks(nonce=_tok(), text=f"Onboarding failed ({_escape_mrkdwn(str(exc))}) — click to retry:")
            await self._post_onboarding_notice(client, user_id, ":warning: Onboarding failed; please retry.", blocks=cta); return
        except Exception as exc:
            logger.warning("Delayed Slack onboarding failed for %s: %s", user_id, exc)
            cta = build_onboarding_cta_blocks(nonce=_tok(), text="Onboarding failed — click to retry:")
            await self._post_onboarding_notice(client, user_id, ":warning: Onboarding failed; please retry.", blocks=cta); return
        await self.replay_stashed_prompt(nonce, user_id, client=client, stash_failed=stash_failed)

    async def replay_stashed_prompt(self, nonce: str, user_id: str, *, client: Any, stash_failed: bool = False) -> None:
        """Claim a stashed prompt (done EX 86400) and replay via native _ingest_* handlers."""
        async def _refresh_home() -> None:
            if getattr(self, "_blackboard", None) is not None:
                try: await self._publish_home_tab(client, user_id)
                except Exception: pass
        if not nonce:
            await self._post_onboarding_notice(client, user_id, ":warning: Onboarding complete! Your earlier prompt could not be saved — please re-send it." if stash_failed else ":white_check_mark: Onboarding complete!")
            await _refresh_home(); return
        redis = getattr(getattr(self, "_blackboard", None), "redis", None)
        if redis is None: await self._post_onboarding_notice(client, user_id, ":warning: Onboarding complete, but replaying your prompt failed. Please re-send it."); return
        from .slack_stash import claim_stash, mark_stash_done
        kind: Any = None
        try:
            status, payload = await claim_stash(redis, nonce, user_id=user_id)
            if status == "already_claimed": return
            if status in ("missing", "forbidden") or not payload:
                await self._post_onboarding_notice(client, user_id, ":information_source: Onboarding complete! Your earlier stashed prompt expired — please re-send your request."); return
            await mark_stash_done(redis, nonce, user_id=user_id)
            kind = payload.get("kind")
            if kind == "slash": await self._ingest_slash(payload["text"], user_id, payload["channel_id"], client=client)
            elif kind == "mention": await self._ingest_mention(payload["text"], user_id, payload["channel_id"], payload.get("thread_ts") or payload.get("event_ts", ""), payload.get("event_ts", ""), client=client)
            elif kind == "dm": await self._ingest_dm(payload["text"], user_id, payload["channel_id"], payload.get("channel_type") or "im", payload.get("thread_ts") or payload.get("event_ts", ""), payload.get("event_ts", ""), payload.get("team_id", ""), client=client)
            elif kind == "modal": await self._ingest_modal(payload["text"], user_id, client=client)
            logger.info("[Audit] slack_stash_replayed kind=%s user=%s", kind, user_id)
            await _refresh_home()
        except Exception as exc:
            logger.warning("Failed to replay stashed %s prompt for %s: %s", kind, user_id, exc)
            await self._post_onboarding_notice(client, user_id, ":warning: Onboarding complete, but replaying your prompt failed. Please re-send it.")

    async def _ingest_slash(self, text: str, user_id: str, channel_id: str, *, client: Any) -> None:
        """Ingest a /darwin slash command with private-channel DM fallback."""
        display_name = await self._resolve_display_name(client, user_id)
        email = self._get_cached_email(user_id) or ""
        created_by_email = email or None
        stamp = None
        tenant_kw: dict[str, Any] = {}
        if is_tenancy_enforced():
            principal = await resolve_slack_principal(self, user_id, client=client)
            try: stamp = await resolve_slack_intake_stamp(principal, channel_id=channel_id, infra_channel=self._infra_channel)
            except IAMForbiddenError:
                await self._post_onboarding_notice(client, user_id, ":lock: You are not authorized to create events in this team channel.", channel_id=channel_id); return
            tenant_kw = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
            created_by_email = stamp.created_by_email or created_by_email
        event_id = await self._blackboard.create_event(
            source="slack",
            service="general",
            reason=text,
            evidence=EventEvidence(
                display_text=text, source_type="slack", triggered_by=display_name, domain="disorder", severity="info",
            ),
            created_by_email=created_by_email,
            initial_turns=[ConversationTurn(turn=1, actor="user", action="message", thoughts=text, source="slack", user_name=display_name)],
            title=fallback_title(text),
            title_source="fallback",
            **tenant_kw,
        )
        try:
            spawn_event_namer_task(self._blackboard, self._brain, event_id, text, "slack")
        except Exception as e:
            logger.warning("Failed to spawn event namer task for %s: %s", event_id, e)

        event_doc = await self._blackboard.get_event(event_id)
        blocks = format_event_summary(event_doc) if event_doc else []
        dm_ch = channel_id
        fell_back_to_dm = False
        try: result = await asyncio.wait_for(client.chat_postMessage(channel=channel_id, text=f"Event `{event_id}` created: {text}", blocks=blocks), timeout=_SLACK_API_TIMEOUT)
        except SlackApiError as exc:
            err = exc.response.get("error") if getattr(exc, "response", None) and hasattr(exc.response, "get") else ""
            if err not in ("channel_not_found", "not_in_channel"): raise
            result = await asyncio.wait_for(client.chat_postMessage(channel=user_id, text=f"Event `{event_id}` created: {text}", blocks=blocks), timeout=_SLACK_API_TIMEOUT)
            dm_ch, fell_back_to_dm = (result.get("channel") or user_id), True
        if fell_back_to_dm and is_tenancy_enforced():
            owner = (stamp.created_by_email if stamp else None) or email or LEGACY_UNOWNED_OWNER
            if await self._blackboard.update_event_tenant(event_id, workspace_scope="private", team_id=None, workspace_id=canonical_workspace_id("private", owner_email=owner)) is None:
                logger.warning("update_event_tenant returned None during DM fallback for %s", event_id)
        thread_ts = result["ts"]
        await self._blackboard.update_event_slack_context(event_id, dm_ch, thread_ts, user_id)
        await self._blackboard.set_slack_mapping(dm_ch, thread_ts, event_id)
        if isinstance(dm_ch, str) and dm_ch.startswith("D"):
            self._dm_context[event_id] = {"channel": dm_ch, "thread_ts": thread_ts, "user_id": user_id, "team_id": "", "_last_status_at": 0}
        await self._safe_react(client, dm_ch, thread_ts, "ticket")
        logger.info(f"Slack /darwin: event {event_id} by {user_id} in {dm_ch}")

    async def _ingest_mention(self, text: str, user_id: str, channel: str, thread_ts: str, event_ts: str, *, client: Any) -> None:
        """Ingest an @Darwin app_mention (new quiet event, active reply, or closed follow-up)."""
        existing_event_id = await self._blackboard.get_event_by_slack_thread(channel, thread_ts)
        if existing_event_id:
            event_doc, available = await self._lookup_thread_event(
                client, existing_event_id, channel, thread_ts,
            )
            if not available:
                return
            if event_doc and is_tenancy_enforced() and not await can_slack_user_mutate_event(self, user_id, event_doc, min_team_role="member", client=client):
                try: await asyncio.wait_for(client.chat_postEphemeral(channel=channel, user=user_id, thread_ts=thread_ts, text=":lock: You are not authorized to reply to this event."), timeout=_SLACK_API_TIMEOUT)
                except Exception: pass
                return
            if event_doc and event_doc.status == "closed":
                display_name = await self._resolve_display_name(client, user_id)
                new_event_id = await self._create_followup_event(event_doc, existing_event_id, text, channel, thread_ts, user_id, display_name)
                if not new_event_id: await self._post_followup_denied(client, channel, user_id, thread_ts); return
                await self._safe_react(client, channel, event_ts, "brain")
                logger.info(f"Slack @mention: smart-routed to new event {new_event_id} (original {existing_event_id} was closed)")
                return
            if event_doc and event_doc.status != "closed":
                display_name = await self._resolve_display_name(client, user_id)
                turn = ConversationTurn(turn=len(event_doc.conversation) + 1, actor="user", action="message", thoughts=text, source="slack", user_name=display_name)
                try:
                    await self._blackboard.append_turn(existing_event_id, turn)
                except RuntimeError as exc:
                    logger.warning(f"Slack app_mention append_turn failed on {existing_event_id}: {exc}")
                    await self._post_ephemeral_notice(client, channel=channel, user=user_id, thread_ts=thread_ts, text="Failed to record message due to a concurrent update error; please retry.")
                    return
                self._brain.clear_waiting(existing_event_id)
                await self._brain.resume_if_parked(existing_event_id)
                self._brain.enqueue_for_processing(existing_event_id)
                await self._safe_react(client, channel, event_ts, "eyes")
                logger.info(f"Slack @mention: reply on {existing_event_id} from {display_name}")
                return

        display_name = await self._resolve_display_name(client, user_id)
        email = self._get_cached_email(user_id) or ""
        created_by_email = email or None
        tenant_kw: dict[str, Any] = {}
        if is_tenancy_enforced():
            principal = await resolve_slack_principal(self, user_id, client=client)
            try: stamp = await resolve_slack_intake_stamp(principal, channel_id=channel, infra_channel=self._infra_channel)
            except IAMForbiddenError:
                try: await asyncio.wait_for(client.chat_postEphemeral(channel=channel, user=user_id, thread_ts=thread_ts, text=":lock: You are not authorized to create events in this team channel."), timeout=_SLACK_API_TIMEOUT)
                except Exception: pass
                return
            tenant_kw = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
            created_by_email = stamp.created_by_email or created_by_email
        event_id = await self._blackboard.create_event(
            source="slack",
            service="general",
            reason=text,
            evidence=EventEvidence(display_text=text, source_type="slack", triggered_by=display_name, domain="disorder", severity="info"),
            created_by_email=created_by_email,
            slack_channel_id=channel,
            slack_thread_ts=thread_ts,
            slack_user_id=user_id,
            initial_turns=[ConversationTurn(turn=1, actor="user", action="message", thoughts=text, source="slack", user_name=display_name)],
            title=fallback_title(text),
            title_source="fallback",
            **tenant_kw,
        )
        try:
            spawn_event_namer_task(self._blackboard, self._brain, event_id, text, "slack")
        except Exception as e:
            logger.warning("Failed to spawn event namer task for %s: %s", event_id, e)
        await self._blackboard.set_slack_mapping(channel, thread_ts, event_id)
        await self._mark_quiet_event(event_id)
        await self._safe_react(client, channel, event_ts, "brain")
        logger.info(f"Slack @mention: event {event_id} (quiet) by {user_id} in thread {thread_ts}")

    async def _ingest_dm(
        self, text: str, user: str, channel: str, channel_type: str, thread_ts: str, event_ts: str, team_id: str = "", *, client: Any,
    ) -> None:
        """Ingest a Slack DM or #darwin-infra/team thread message (create, active reply, or follow-up)."""
        event_id = await self._blackboard.get_event_by_slack_thread(channel, thread_ts)
        if not event_id and channel_type == "im":
            display_name = await self._resolve_display_name(client, user)
            user_email = self._get_cached_email(user)
            created_by_email = user_email or None
            tenant_kw: dict[str, Any] = {}
            if is_tenancy_enforced():
                principal = await resolve_slack_principal(self, user, client=client)
                stamp = await resolve_slack_intake_stamp(principal, channel_id=channel, channel_type=channel_type)
                tenant_kw = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
                created_by_email = stamp.created_by_email or created_by_email
            try:
                await client.assistant_threads_setStatus(channel_id=channel, thread_ts=thread_ts, status="FRIDAY is thinking...")
            except Exception as e:
                logger.debug(f"setStatus failed (non-fatal): {e}")
            event_id = await self._blackboard.create_event(
                source="slack", service="general", reason=text,
                evidence=EventEvidence(display_text=text, source_type="slack", triggered_by=display_name, domain="disorder", severity="info"),
                created_by_email=created_by_email, slack_channel_id=channel, slack_thread_ts=thread_ts, slack_user_id=user,
                initial_turns=[ConversationTurn(turn=1, actor="user", action="message", thoughts=text, source="slack", user_name=display_name)],
                title=fallback_title(text), title_source="fallback",
                **tenant_kw,
            )
            try:
                spawn_event_namer_task(self._blackboard, self._brain, event_id, text, "slack")
            except Exception as e:
                logger.warning("Failed to spawn event namer task for %s: %s", event_id, e)
            self._dm_context[event_id] = {"channel": channel, "thread_ts": thread_ts, "user_id": user, "team_id": team_id, "_last_status_at": time.time()}
            await self._blackboard.set_slack_mapping(channel, thread_ts, event_id)
            try:
                await client.assistant_threads_setTitle(channel_id=channel, thread_ts=thread_ts, title=f"{event_id}: {text[:50]}")
            except Exception as e:
                logger.debug(f"setTitle failed for {event_id}: {e}")
            logger.info(f"agent_view DM: new event {event_id} by {user}")
            return

        if not event_id:
            return
        event_doc, _available = await self._lookup_thread_event(
            client, event_id, channel, thread_ts,
        )
        if not event_doc:
            return
        if is_tenancy_enforced() and not await can_slack_user_mutate_event(self, user, event_doc, min_team_role="member", client=client):
            try:
                if channel_type != "im": await asyncio.wait_for(client.chat_postEphemeral(channel=channel, user=user, thread_ts=thread_ts, text=":lock: You are not authorized to reply to this event."), timeout=_SLACK_API_TIMEOUT)
                else: await client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=":lock: You are not authorized to reply to this event.")
            except Exception: pass
            return
        display_name = await self._resolve_display_name(client, user)
        if channel_type == "im" and event_id not in self._dm_context:
            self._dm_context[event_id] = {"channel": channel, "thread_ts": thread_ts, "user_id": user, "team_id": team_id, "_last_status_at": 0}
        if event_doc.status == "closed":
            new_event_id = await self._create_followup_event(event_doc, event_id, text, channel, thread_ts, user, display_name)
            if not new_event_id: await self._post_followup_denied(client, channel, user, thread_ts, is_im=(channel_type == "im")); return
            if channel_type == "im":
                self._dm_context[new_event_id] = {"channel": channel, "thread_ts": thread_ts, "user_id": user, "team_id": team_id, "_last_status_at": 0}
            try:
                await client.assistant_threads_setTitle(channel_id=channel, thread_ts=thread_ts, title=f"{new_event_id}: {text[:50]}")
            except Exception:
                pass
            await self._safe_react(client, channel, event_ts, "brain")
            logger.info(f"DM reply: follow-up {new_event_id} (original {event_id} closed)")
            return

        is_channel_thread = channel_type != "im"
        turn = ConversationTurn(turn=len(event_doc.conversation) + 1, actor="user", action="message", thoughts=text, source="slack", user_name=display_name)
        try:
            await self._blackboard.append_turn(event_id, turn)
        except RuntimeError as exc:
            logger.warning(f"Slack on_dm_message append_turn failed on {event_id}: {exc}")
            if is_channel_thread:
                await self._post_ephemeral_notice(client, channel=channel, user=user, text="Failed to record message due to concurrent update error.")
            else:
                try:
                    await asyncio.wait_for(client.chat_postMessage(channel=channel, thread_ts=thread_ts, text="Failed to record message due to concurrent update error."), timeout=_SLACK_API_TIMEOUT)
                except Exception:
                    pass
            return
        if is_channel_thread:
            await self._safe_react(client, channel, event_ts, "eyes")
            logger.info(f"Infra thread reply on {event_id} from {display_name}")
        else:
            self._brain.clear_waiting(event_id)
            await self._brain.resume_if_parked(event_id)
            self._brain.enqueue_for_processing(event_id)
            await self._safe_react(client, channel, event_ts, "eyes")
            if event_doc.slack_channel_id and event_doc.slack_thread_ts and event_doc.slack_channel_id != channel:
                try:
                    workspace = os.environ.get("SLACK_WORKSPACE_DOMAIN", "app.slack.com/client")
                    ts_nodot = event_doc.slack_thread_ts.replace(".", "")
                    thread_link = f"https://{workspace}/archives/{event_doc.slack_channel_id}/p{ts_nodot}"
                    target_label = "#darwin-infra" if (event_doc.slack_channel_id == self._infra_channel or not is_tenancy_enforced()) else "thread"
                    await client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=f":white_check_mark: Message received. :point_right: <{thread_link}|Continue in {target_label}>")
                except Exception as e:
                    logger.warning(f"DM ack failed for {event_id}: {e}")
            logger.info(f"DM reply on {event_id} from {display_name}")

    async def _ingest_modal(self, text: str, user_id: str, *, client: Any) -> None:
        """Ingest a darwin_create_event_modal submission and open its DM thread."""
        clean = text.strip()
        display_name = await self._resolve_display_name(client, user_id)
        email = self._get_cached_email(user_id) or ""
        created_by_email = email or None
        tenant_kw: dict[str, Any] = {}
        if is_tenancy_enforced():
            principal = await resolve_slack_principal(self, user_id, client=client)
            stamp = await resolve_slack_intake_stamp(principal, channel_type="modal")
            tenant_kw = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
            created_by_email = stamp.created_by_email or created_by_email
        event_id = await self._blackboard.create_event(
            source="slack", service="general", reason=clean,
            evidence=EventEvidence(display_text=clean, source_type="slack", triggered_by=display_name, domain="disorder", severity="info"),
            created_by_email=created_by_email,
            initial_turns=[ConversationTurn(turn=1, actor="user", action="message", thoughts=clean, source="slack", user_name=display_name)],
            title=fallback_title(clean), title_source="fallback",
            **tenant_kw,
        )
        try:
            spawn_event_namer_task(self._blackboard, self._brain, event_id, clean, "slack")
        except Exception as e:
            logger.warning("Failed to spawn event namer task for %s: %s", event_id, e)
        event_doc = await self._blackboard.get_event(event_id)
        blocks = format_event_summary(event_doc) if event_doc else []
        result = await client.chat_postMessage(channel=user_id, text=f"Event `{event_id}` created: {clean[:100]}", blocks=blocks)
        thread_ts, dm_channel = result["ts"], result["channel"]
        await self._blackboard.update_event_slack_context(event_id, dm_channel, thread_ts, user_id)
        await self._blackboard.set_slack_mapping(dm_channel, thread_ts, event_id)
        self._dm_context[event_id] = {"channel": dm_channel, "thread_ts": thread_ts, "user_id": user_id, "team_id": "", "_last_status_at": 0}
        logger.info(f"Home tab create event: {event_id} by {user_id} in {dm_channel} (thread={thread_ts})")

    def _register_handlers(self) -> None:
        """Register Slack event listeners on the Bolt app."""
        from .slack_approvals import register_approval_handlers
        from .slack_iam_actions import register_iam_action_handlers
        from .slack_onboarding import admit_slack_user, register_onboarding_handlers

        register_approval_handlers(self._app, self)
        register_onboarding_handlers(self._app, self)
        register_iam_action_handlers(self._app, self)

        @self._app.command("/darwin")
        async def handle_darwin_command(ack: Any, body: dict, client: Any, respond: Any) -> None:
            started_at = time.monotonic()
            await ack()
            text = (body.get("text", "")).strip()
            user_id = body.get("user_id", "")
            channel_id = body.get("channel_id", "")
            if not text:
                await respond(text="Usage: `/darwin <describe the issue or task>`")
                return
            if not await self._gate_check(client, user_id):
                if respond:
                    await respond(text=":lock: You don't have access to Darwin. Contact the app maintainer to be added.")
                return
            if not await admit_slack_user(
                self, client, user_id, channel_id, kind="slash", text=text,
                trigger_id=body.get("trigger_id"), respond=respond, started_at=started_at,
            ):
                return
            await self._ingest_slash(text, user_id, channel_id, client=client)

        @self._app.event("app_mention")
        async def handle_app_mention(event: dict, client: Any) -> None:
            if event.get("bot_id") or event.get("subtype"):
                return
            channel, user_id = event.get("channel", ""), event["user"]
            if not await self._gate_check(client, user_id):
                try:
                    await asyncio.wait_for(
                        client.chat_postEphemeral(channel=channel, user=user_id, text=":lock: You don't have access to Darwin. Contact the app maintainer to be added."),
                        timeout=_SLACK_API_TIMEOUT,
                    )
                except Exception as e:
                    logger.debug(f"Slack app_mention gate ephemeral failed: {e}")
                return
            text = re.sub(r"<@[A-Z0-9]+>\s*", "", event.get("text", ""), count=1).strip()
            if not text:
                return
            thread_ts = event.get("thread_ts", event["ts"])
            if not await admit_slack_user(
                self, client, user_id, channel, kind="mention", text=text, thread_ts=thread_ts, event_ts=event["ts"],
            ):
                return
            await self._ingest_mention(text, user_id, channel, thread_ts, event["ts"], client=client)

        @self._app.event("message")
        async def on_dm_message(event: dict, client: Any) -> None:
            if event.get("bot_id") or event.get("subtype"):
                return
            text = event.get("text", "")
            if re.match(r"<@[A-Z0-9]+>", text):
                return
            channel_type, channel = event.get("channel_type", ""), event.get("channel", "")
            thread_ts, is_top_level_dm = event.get("thread_ts"), False
            if thread_ts is None:
                if channel_type != "im":
                    return
                thread_ts, is_top_level_dm = event["ts"], True
            mapped_event_id: str | None = None
            if channel_type != "im" and channel != self._infra_channel:
                if not is_tenancy_enforced():
                    return
                team_channels = await get_all_team_slack_channels()
                if channel not in team_channels:
                    mapped_event_id = await self._blackboard.get_event_by_slack_thread(channel, thread_ts)
                    if not mapped_event_id:
                        return
            user = event["user"]
            if not await self._gate_check(client, user):
                if is_top_level_dm:
                    await client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=":lock: You don't have access to Darwin.")
                return
            if channel_type != "im":
                has_thread = mapped_event_id or await self._blackboard.get_event_by_slack_thread(channel, thread_ts)
                if not has_thread:
                    return
            if not await admit_slack_user(
                self, client, user, channel, kind="dm", text=text, channel_type=channel_type,
                thread_ts=thread_ts, event_ts=event["ts"], team_id=event.get("team", ""),
            ):
                return
            await self._ingest_dm(text, user, channel, channel_type, thread_ts, event["ts"], event.get("team", ""), client=client)

        @self._app.action("darwin_approve")
        async def handle_approve(ack: Any, body: dict, client: Any) -> None:
            await ack()
            event_id, user, channel, thread_ts, msg_ts = self._extract_action_context(body)
            if not self._EVENT_ID_RE.match(event_id):
                logger.warning("Slack darwin_approve rejected invalid event_id from user=%s", user)
                return
                
            decision = await self._authorize_plan_decision(
                client, event_id=event_id, user=user, channel=channel,
                thread_ts=thread_ts, verb="approve",
            )
            if decision is None:
                return

            event_doc = decision.event_doc
            from ..models import PendingApproval
            if isinstance(getattr(event_doc, "pending_approval", None), PendingApproval):
                from .slack_approvals import _process_decision
                await _process_decision(client, self, event_id, user, channel, thread_ts, "", legacy_mode="approve", message_ts=msg_ts, decision=decision)
                return

            await self._complete_slack_approve(
                client,
                event_id=event_id,
                user=user,
                channel=channel,
                thread_ts=thread_ts,
                expected_sha=None,
                message_ts=msg_ts,
                decision=decision,
            )

        @self._app.action("darwin_approve_sha")
        async def handle_approve_sha(ack: Any, body: dict, client: Any) -> None:
            from ..utils.vcs_approval import HEX_SHA_RE

            await ack()
            raw_val, user, channel, thread_ts, msg_ts = self._extract_action_context(body)
            container = body.get("container") if isinstance(body, dict) else None
            if not thread_ts and isinstance(container, dict) and isinstance(container.get("thread_ts"), str):
                thread_ts = container["thread_ts"]
            orig_msg_ts = ""
            if raw_val.startswith("{"):
                try:
                    payload = json.loads(raw_val)
                    if not isinstance(payload, dict):
                        raise ValueError("Payload must be a JSON object")
                    event_id = payload.get("e") if isinstance(payload.get("e"), str) else ""
                    expected_sha = payload.get("s") if isinstance(payload.get("s"), str) else ""
                    approval_id = payload.get("a") if isinstance(payload.get("a"), str) else ""
                    option_id = payload.get("o") if isinstance(payload.get("o"), str) else ""
                    orig_msg_ts = payload.get("m") if isinstance(payload.get("m"), str) else ""
                except Exception:
                    logger.warning("Slack darwin_approve_sha rejected invalid JSON payload from user=%s", user)
                    return
            else:
                event_id, sep, expected_sha = raw_val.rpartition(":")
                approval_id = ""
                option_id = ""
                if sep != ":":
                    logger.warning("Slack darwin_approve_sha rejected malformed payload from user=%s", user)
                    return

            if not self._EVENT_ID_RE.match(event_id) or not HEX_SHA_RE.match(expected_sha):
                logger.warning(
                    "Slack darwin_approve_sha rejected malformed payload from user=%s", user,
                )
                return

            is_ephemeral = isinstance(container, dict) and bool(container.get("is_ephemeral"))
            target_msg_ts = orig_msg_ts or ("" if is_ephemeral else msg_ts)
            if not thread_ts:
                thread_ts = target_msg_ts

            decision = await self._authorize_plan_decision(
                client, event_id=event_id, user=user, channel=channel,
                thread_ts=thread_ts, verb="approve",
            )
            if decision is None:
                return

            from ..models import PendingApproval
            if option_id or approval_id or orig_msg_ts or isinstance(getattr(decision.event_doc, "pending_approval", None), PendingApproval):
                from .slack_approvals import _process_decision
                from ..routes.approval_decision_helpers import DecisionRequest
                req = DecisionRequest(approval_id=approval_id or None, option_id=option_id, expected_sha=expected_sha)
                await _process_decision(
                    client, self, event_id, user, channel, thread_ts, option_id,
                    msg=None, legacy_mode=None if option_id else "approve",
                    req=req, message_ts=target_msg_ts, approval_id=approval_id or None, decision=decision,
                )
                return

            await self._complete_slack_approve(
                client,
                event_id=event_id,
                user=user,
                channel=channel,
                thread_ts=thread_ts,
                expected_sha=expected_sha,
                message_ts=target_msg_ts,
                decision=decision,
            )

        @self._app.action("darwin_reject")
        async def handle_reject(ack: Any, body: dict, client: Any) -> None:
            await ack()
            event_id, user, channel, thread_ts, msg_ts = self._extract_action_context(body)
            if not self._EVENT_ID_RE.match(event_id):
                logger.warning("Slack darwin_reject rejected invalid event_id from user=%s", user)
                return
                
            decision = await self._authorize_plan_decision(
                client, event_id=event_id, user=user, channel=channel,
                thread_ts=thread_ts, verb="reject",
            )
            if decision is None:
                return
                
            event_doc = decision.event_doc
            from ..models import PendingApproval
            if isinstance(getattr(event_doc, "pending_approval", None), PendingApproval):
                from .slack_approvals import _process_decision
                await _process_decision(client, self, event_id, user, channel, thread_ts, "", legacy_mode="reject", message_ts=msg_ts, decision=decision)
                return

            email_str = decision.email
            clean_name_str = decision.clean_name

            # A rejection supersedes any prior approval stamp (see queue.py reject_event) --
            # otherwise GET /{event_id}/approval keeps reporting a stale approved_mr_sha.
            if (
                event_doc.approved_by
                or event_doc.approved_mr_id
                or event_doc.approved_mr_sha
                or getattr(event_doc, "approval_requested_sha", None)
                or getattr(event_doc, "approved_category", None)
            ):
                clear_res = self._blackboard.stamp_event(
                    event_id,
                    approved_by=None,
                    approved_mr_id=None,
                    approved_mr_sha=None,
                    approval_requested_sha=None,
                    approved_category=None,
                )
                if inspect.isawaitable(clear_res):
                    await clear_res

            conv_len = len(event_doc.conversation) if event_doc and event_doc.conversation else 0
            turn = ConversationTurn(
                turn=conv_len + 1,
                actor="user",
                action="reject",
                thoughts="User rejected the plan.",
                source="slack",
                user=clean_name_str,
                user_name=clean_name_str,
                user_email=email_str,
            )
            try:
                await self._blackboard.append_turn(event_id, turn)
            except RuntimeError as exc:
                logger.warning(f"Slack reject append_turn failed on {event_id}: {exc}")
                await self._post_ephemeral_notice(client, channel=channel, user=user, thread_ts=msg_ts, text="Rejection not recorded due to a concurrent update error; please retry.")
                return
            self._brain.clear_waiting(event_id)
            await self._brain.resume_if_parked(event_id)
            self._brain.enqueue_for_processing(event_id)
            
            if msg_ts:
                try:
                    from .approval_blocks import format_frozen_approval_blocks
                    from ..models import ApprovalResolution
                    res = ApprovalResolution(
                        outcome="closed",
                        effect="reject",
                        option_id="reject",
                        option_label="Reject plan",
                        resolved_by=clean_name_str,
                        resolved_at=time.time(),
                    )
                    plan_text = "Plan ready for review."
                    if event_doc.conversation:
                        req_turn = next((t for t in reversed(event_doc.conversation) if t.action == "request_approval"), None)
                        if req_turn:
                            plan_text = req_turn.plan or req_turn.thoughts or plan_text
                    blocks = format_frozen_approval_blocks(plan_text, [], res)
                    await client.chat_update(channel=channel, ts=msg_ts, text="Decision recorded", blocks=blocks)
                except Exception as e:
                    logger.warning(f"Failed to freeze reject message: {e}")

            await self._safe_react(client, channel, thread_ts, "x")
            logger.info(f"Slack reject on {event_id} by {user}")

        @self._app.action("darwin_feedback")
        async def handle_feedback(ack: Any, body: dict, client: Any) -> None:
            await ack()
            actions = body.get("actions", [])
            feedback = actions[0].get("value") if actions and isinstance(actions[0], dict) else ""
            user_id = (body.get("user") or {}).get("id", "")
            channel_id = (body.get("channel") or {}).get("id", "")
            msg = body.get("message") or {}
            msg_ts = msg.get("ts", "")
            logger.info(f"Feedback: {feedback} from {user_id} on {msg_ts}")
            text = (
                "Thanks for the feedback!"
                if feedback == "positive"
                else "Sorry about that. Your feedback helps Darwin improve."
            )
            if channel_id and user_id:
                try:
                    await asyncio.wait_for(
                        client.chat_postEphemeral(
                            channel=channel_id, user=user_id,
                            thread_ts=msg_ts, text=text,
                        ),
                        timeout=_SLACK_API_TIMEOUT,
                    )
                except Exception as e:
                    logger.warning(f"Slack feedback ephemeral failed: {e}")

        @self._app.event("app_home_opened")
        async def handle_app_home_opened(event: dict, client: Any) -> None:
            tab = event.get("tab")
            user_id = event["user"]

            if tab == "messages":
                try:
                    prompts: list[dict[str, str]] = []
                    authorized = await self._gate_check(client, user_id)
                    if authorized:
                        event_ids = await self._blackboard.get_active_events()
                        if is_tenancy_enforced():
                            principal = await resolve_slack_principal(self, user_id, client=client)
                            if getattr(principal, "email", None):
                                loaded = [ev for eid in event_ids if (ev := await self._blackboard.get_event(eid)) is not None]
                                visible = await filter_slack_events_for_user(principal, loaded)
                                event_ids = [ev.id for ev in visible]
                            else:
                                event_ids = []
                        if event_ids:
                            prompts.append({
                                "title": f"What's happening with {event_ids[0]}?",
                                "message": f"Give me a full status update on event {event_ids[0]} -- current phase, what agents have done, and what's pending.",
                            })
                    prompts.append({
                        "title": "Run a pipeline retest",
                        "message": "Retest the latest failed pipeline on this MR: <paste MR URL>",
                    })
                    prompts.append({
                        "title": "Investigate a failure",
                        "message": "Investigate why this service is failing: <paste service name or error>",
                    })
                    await client.assistant_threads_setSuggestedPrompts(
                        channel_id=event.get("channel", ""),
                        prompts=prompts,
                    )
                except Exception as e:
                    logger.debug(f"setSuggestedPrompts failed: {e}")
                return

            if tab != "home":
                return
            try:
                await self._publish_home_tab(client, user_id)
            except Exception as e:
                logger.warning(f"Home tab publish failed for {user_id}: {e}")

        @self._app.action("darwin_home_create_event")
        async def handle_home_create_event(ack: Any, body: dict, client: Any) -> None:
            started_at = time.monotonic()
            await ack()
            user_id = body["user"]["id"]
            if not await self._gate_check(client, user_id):
                return
            if not await admit_slack_user(
                self, client, user_id, user_id, kind="home", trigger_id=body.get("trigger_id"), started_at=started_at,
            ):
                return
            await client.views_open(
                trigger_id=body["trigger_id"],
                view={
                    "type": "modal",
                    "callback_id": "darwin_create_event_modal",
                    "title": {"type": "plain_text", "text": "Create Event"},
                    "submit": {"type": "plain_text", "text": "Submit"},
                    "close": {"type": "plain_text", "text": "Cancel"},
                    "blocks": [
                        {
                            "type": "input",
                            "block_id": "event_description",
                            "label": {"type": "plain_text", "text": "Describe the issue or task"},
                            "element": {
                                "type": "plain_text_input",
                                "action_id": "description_input",
                                "multiline": True,
                                "placeholder": {"type": "plain_text", "text": "e.g., darwin-store backend is returning 500 errors on /products"},
                            },
                        },
                    ],
                },
            )

        @self._app.view("darwin_create_event_modal")
        async def handle_create_event_modal(ack: Any, body: dict, client: Any, view: dict) -> None:
            await ack()
            user_id = body["user"]["id"]
            if not await self._gate_check(client, user_id):
                return
            text = view["state"]["values"]["event_description"]["description_input"]["value"]
            if not text or not text.strip():
                return
            if not await admit_slack_user(
                self, client, user_id, user_id, kind="modal", text=text.strip(), channel_type="im",
            ):
                return
            await self._ingest_modal(text.strip(), user_id, client=client)

        @self._app.action("darwin_home_open_dashboard")
        async def handle_home_open_dashboard(ack: Any, body: dict) -> None:
            await ack()

    async def _publish_home_tab(self, client: Any, user_id: str) -> None:
        """Gather data and publish the Home tab view for a user."""
        if not await self._gate_check(client, user_id):
            from .formatter import build_access_denied_home_view
            view = build_access_denied_home_view()
            await client.views_publish(user_id=user_id, view=view)
            return

        from ..iam.authz_onboarding import classify_onboarding, is_onboarding_enforced
        principal = None
        if is_tenancy_enforced():
            try: principal = await resolve_slack_principal(self, user_id, client=client)
            except Exception as exc: logger.debug("Home tab principal check degraded for %s: %s", user_id, exc)
        if is_onboarding_enforced():
            try:
                if principal is None: principal = await self._resolve_slack_principal(client, user_id)
                ob = classify_onboarding(principal, allow_degraded_read=True)
            except Exception as exc:
                logger.debug("Home tab onboarding check degraded for %s: %s", user_id, exc); ob = "allow"
            if ob == "unauthenticated":
                from .formatter import build_access_denied_home_view
                await client.views_publish(user_id=user_id, view=build_access_denied_home_view()); return
            if ob != "allow":
                from .formatter import build_onboarding_home_tab_view
                from .slack_signing import sign_onboarding_token
                from .slack_stash import get_user_stash_nonce
                try: nonce = await get_user_stash_nonce(getattr(getattr(self, "_blackboard", None), "redis", None), user_id)
                except Exception: nonce = ""
                await client.views_publish(user_id=user_id, view=build_onboarding_home_tab_view(nonce=sign_onboarding_token({"u": user_id, "n": nonce}))); return

        from .formatter import build_home_tab_view
        active_docs = [ev for eid in await self._blackboard.get_active_events() if (ev := await self._blackboard.get_event(eid))]
        if is_tenancy_enforced(): active_docs = await filter_slack_events_for_user(principal, active_docs)
        visible_active_ids = {event.id for event in active_docs}
        active_events = []
        for e in active_docs:
            ev_obj = getattr(e.event, "evidence", None)
            if isinstance(ev_obj, dict):
                jc = ev_obj.get("jira_context")
            elif ev_obj is not None and not isinstance(ev_obj, str):
                jc = getattr(ev_obj, "jira_context", None)
            else:
                jc = None
            if not isinstance(jc, dict):
                jc = {}
            active_events.append({
                "id": e.id,
                "source": e.source,
                "service": e.service,
                "subject_type": getattr(e, "subject_type", "service"),
                "title": getattr(e, "title", None),
                "jira_key": jc.get("issue_key"),
                "issue_url": jc.get("issue_url"),
                "status": e.status.value,
                "reason": e.event.reason,
                "turns": len(e.conversation),
            })

        import time as _time
        closed_ids = await self._blackboard.redis.zrangebyscore(self._blackboard.EVENT_CLOSED, _time.time() - 86400, "+inf")
        closed_docs = []
        if closed_ids:
            async with self._blackboard.redis.pipeline(transaction=False) as pipe:
                for eid in list(closed_ids)[-200:]: pipe.get(f"{self._blackboard.EVENT_PREFIX}{eid}")
                raw = await pipe.execute()
            import json as _json
            for raw_doc in raw:
                if not raw_doc: continue
                try:
                    if isinstance((doc := _json.loads(raw_doc)), dict): closed_docs.append(doc)
                except Exception: continue
        if is_tenancy_enforced(): closed_docs = await filter_slack_events_for_user(principal, closed_docs)
        recent_closed = [{
            "id": d.get("id", "?"), "service": d.get("service", "general"),
            "summary": ((d.get("conversation") or [{}])[-1].get("thoughts") or (d.get("conversation") or [{}])[-1].get("result") or "Closed"),
        } for d in closed_docs[-8:]]

        agents = await self._brain.list_connected_agents()
        if is_tenancy_enforced() and agents:
            scoped_agents = []
            for ag in agents:
                cur_eid = ag.get("current_event_id") if isinstance(ag, dict) else None
                if cur_eid and cur_eid not in visible_active_ids:
                    ev = await self._blackboard.get_event(cur_eid)
                    if not (ev and await filter_slack_events_for_user(principal, [ev])): ag = {**ag, "current_event_id": ""}
                scoped_agents.append(ag)
            agents = scoped_agents

        import os as _os
        dashboard_url = _os.getenv("DARWIN_DASHBOARD_URL", "")

        view = build_home_tab_view(active_events, recent_closed, agents, dashboard_url)
        await client.views_publish(user_id=user_id, view=view)

    # =========================================================================
    # Broadcast handler (registered on Brain via register_channel)
    # Unified Block Kit router for all thread types.
    # =========================================================================

    def _get_quiet_events(self) -> set[str]:
        quiet_events = getattr(self, "_quiet_events", None)
        if quiet_events is None:
            quiet_events = set()
            self._quiet_events = quiet_events
        return quiet_events

    def _get_quiet_cache(self) -> dict[str, bool]:
        quiet_cache = getattr(self, "_quiet_cache", None)
        if quiet_cache is None:
            quiet_cache = {}
            self._quiet_cache = quiet_cache
        return quiet_cache

    def _quiet_ttl(self) -> int:
        raw_ttl = getattr(self._blackboard, "SLACK_MAPPING_TTL", 86400)
        if isinstance(raw_ttl, int) and not isinstance(raw_ttl, bool) and raw_ttl > 0:
            return raw_ttl
        return 86400

    async def _is_quiet_event(self, event_id: str, is_dm: bool = False) -> bool:
        if is_dm or not event_id:
            return False
        quiet_events = self._get_quiet_events()
        quiet_cache = self._get_quiet_cache()
        if event_id in quiet_events:
            return True
        if quiet_cache.get(event_id) is False:
            return False
        redis = getattr(self._blackboard, "redis", None)
        if redis is None:
            return False
        try:
            raw = await redis.get(f"darwin:slack:quiet:{event_id}")
        except Exception as exc:
            logger.debug("Redis quiet-mode GET failed for %s: %s", event_id, exc)
            return False
        if raw in (b"1", "1"):
            quiet_events.add(event_id)
            quiet_cache.pop(event_id, None)
            return True
        if len(quiet_cache) >= 4096:
            quiet_cache.clear()
        quiet_cache[event_id] = False
        return False

    async def _mark_quiet_event(self, event_id: str) -> None:
        if not event_id:
            return
        self._get_quiet_events().add(event_id)
        self._get_quiet_cache().pop(event_id, None)
        redis = getattr(self._blackboard, "redis", None)
        if redis is not None:
            try:
                await redis.set(f"darwin:slack:quiet:{event_id}", "1", ex=self._quiet_ttl())
            except Exception as exc:
                logger.debug("Redis quiet-mode SET failed for %s: %s", event_id, exc)

    async def _clear_quiet_event(self, event_id: str) -> None:
        if not event_id:
            return
        self._get_quiet_events().discard(event_id)
        self._get_quiet_cache().pop(event_id, None)
        redis = getattr(self._blackboard, "redis", None)
        if redis is not None:
            try:
                await redis.delete(f"darwin:slack:quiet:{event_id}")
            except Exception as exc:
                logger.debug("Redis quiet-mode DELETE failed for %s: %s", event_id, exc)

    async def broadcast_handler(self, message: dict) -> None:
        """Route Brain broadcasts to Block Kit path for all thread types."""
        msg_type = message.get("type")
        event_id = message.get("event_id", "")
        is_dm = await self._ensure_dm_context(event_id)
        is_quiet = await self._is_quiet_event(event_id, is_dm=is_dm)

        if msg_type == "brain_thinking":
            if is_quiet:
                if event_id not in self._thinking_msg:
                    await self._handle_legacy_thinking(event_id, message)
                return

            if is_dm:
                await self._refresh_thinking_status(event_id)
            else:
                await self._handle_legacy_thinking(event_id, message)
            return

        if msg_type == "brain_thinking_done":
            if is_dm:
                await self._clear_thinking_status(event_id)
            return

        if msg_type == "turn":
            turn_data = message.get("turn", {})
            action = turn_data.get("action", "")
            if is_quiet:
                if action not in ("execute", "request_approval", "error", "wait", "close", "response"):
                    return
            await self._handle_legacy_turn(event_id, message)

        elif msg_type == "event_status_changed":
            status = message.get("status")
            if status == "deferred":
                # Event deferred — clean up progress bubble (FRIDAY is waiting, not working)
                await self._cleanup_progress_bubble(event_id, "deferred")

        elif msg_type == "event_title_updated":
            title = message.get("title")
            if title and event_id:
                event_doc = await self._blackboard.get_event(event_id)
                if event_doc and event_doc.slack_channel_id and event_doc.slack_thread_ts:
                    if event_doc.slack_channel_id.startswith("D") or is_dm:
                        try:
                            await self._app.client.assistant_threads_setTitle(
                                channel_id=event_doc.slack_channel_id,
                                thread_ts=event_doc.slack_thread_ts,
                                title=title[:100],
                            )
                        except Exception as e:
                            logger.debug("Slack title sync ignored: %s", e)

        elif msg_type == "event_closed":
            # Orphan progress message cleanup
            await self._cleanup_progress_bubble(event_id, "event_closed")

            # Orphan thinking indicator message cleanup for channel threads (T-8)
            thinking = self._thinking_msg.pop(event_id, None)
            if thinking:
                ch, ts = (thinking["channel"], thinking["ts"]) if isinstance(thinking, dict) else thinking
                if ch and ts and not ch.startswith("D"):
                    try:
                        await asyncio.wait_for(
                            self._app.client.chat_delete(channel=ch, ts=ts),
                            timeout=_SLACK_API_TIMEOUT,
                        )
                    except Exception as exc:
                        logger.debug("Failed to delete thinking message on event_closed for %s: %s", event_id, exc)

            event_doc = await self._blackboard.get_event(event_id)
            if event_doc and event_doc.slack_thread_ts:
                summary = message.get("summary", "Event closed.")
                await self._post_to_thread(
                    event_doc.slack_channel_id,
                    event_doc.slack_thread_ts,
                    f":heavy_check_mark: *Event `{event_id}` closed:* {summary}",
                )
                await self._safe_react(
                    self._app.client, event_doc.slack_channel_id,
                    event_doc.slack_thread_ts, "heavy_check_mark",
                )
                await self._blackboard.delete_slack_mapping(
                    event_doc.slack_channel_id, event_doc.slack_thread_ts,
                )
            self._dm_context.pop(event_id, None)
            self._thinking_msg.pop(event_id, None)
            await self._clear_quiet_event(event_id)
            self._progress_locks.pop(event_id, None)

    # =========================================================================
    # DM status path (agent_view — setStatus debounce)
    # =========================================================================

    async def _refresh_thinking_status(self, event_id: str) -> None:
        """Refresh setStatus for DM events with 20s debounce."""
        ctx = self._dm_context.get(event_id)
        if not ctx:
            return
        now = time.time()
        if now - ctx.get("_last_status_at", 0) < 20:
            return
        ctx["_last_status_at"] = now
        try:
            await asyncio.wait_for(
                self._app.client.assistant_threads_setStatus(
                    channel_id=ctx["channel"], thread_ts=ctx["thread_ts"],
                    status="FRIDAY is thinking...",
                ),
                timeout=_SLACK_API_TIMEOUT,
            )
        except Exception as e:
            logger.warning(f"setStatus refresh failed for {event_id}: {e}")

    async def _clear_thinking_status(self, event_id: str) -> None:
        """Clear setStatus for DM events."""
        ctx = self._dm_context.get(event_id)
        if not ctx:
            return
        # Reset phrase dedup so the next tool progress phrase re-posts after a clear.
        ctx.pop("_last_tool_phrase", None)
        try:
            await asyncio.wait_for(
                self._app.client.assistant_threads_setStatus(
                    channel_id=ctx["channel"], thread_ts=ctx["thread_ts"],
                    status="",
                ),
                timeout=_SLACK_API_TIMEOUT,
            )
        except Exception as e:
            logger.debug(f"Clear setStatus failed for {event_id}: {e}")

    async def _ensure_dm_context(self, event_id: str) -> bool:
        """Lazily hydrate _dm_context from event document if missing. Returns True if DM."""
        if event_id in self._dm_context:
            return True
        event_doc = await self._blackboard.get_event(event_id)
        if not event_doc:
            return False
        ch = event_doc.slack_channel_id or ""
        if event_doc.source == "slack" and ch.startswith("D"):
            self._dm_context[event_id] = {
                "channel": ch,
                "thread_ts": event_doc.slack_thread_ts or "",
                "user_id": event_doc.slack_user_id or "",
                "team_id": "",
                "_last_status_at": 0,
            }
            return True
        return False

    def _get_progress_lock(self, event_id: str) -> asyncio.Lock:
        """Return the per-event lock serializing progress-bubble post/update/cleanup.

        Lazily initializes _progress_locks so this works even for instances built
        via SlackChannel.__new__() (as the test suite does) without running __init__.
        """
        locks = getattr(self, "_progress_locks", None)
        if locks is None:
            locks = {}
            self._progress_locks = locks
        lock = locks.get(event_id)
        if lock is None:
            lock = asyncio.Lock()
            locks[event_id] = lock
        return lock

    async def _cleanup_progress_bubble(self, event_id: str, reason: str) -> None:
        """Pop progress-bubble tracking state for event_id and delete its Slack message.

        Shared teardown for the defer, close, and response call sites -- the
        tool-driven-progress equivalent of the old single _cleanup_stream() helper.
        """
        async with self._get_progress_lock(event_id):
            progress_ts = self._progress_ts.pop(event_id, None)
            self._progress_last_phrase.pop(event_id, None)
            self._progress_failed.discard(event_id)
        if not progress_ts:
            return
        ctx = self._dm_context.get(event_id, {})
        try:
            await asyncio.wait_for(
                self._app.client.chat_delete(
                    channel=ctx.get("channel", ""), ts=progress_ts,
                ),
                timeout=_SLACK_API_TIMEOUT,
            )
        except Exception as e:
            logger.warning(f"Progress cleanup ({reason}) failed for {event_id}: {e}")

    # =========================================================================
    # Legacy path (channel threads, infra threads, all turn delivery)
    # =========================================================================

    async def _handle_legacy_thinking(self, event_id: str, message: dict) -> None:
        """Post emoji thinking indicator for non-Assistant threads."""
        if event_id in self._thinking_msg:
            return
        event_doc = await self._blackboard.get_event(event_id)
        if not event_doc or not event_doc.slack_thread_ts:
            return
        try:
            result = await self._app.client.chat_postMessage(
                channel=event_doc.slack_channel_id,
                thread_ts=event_doc.slack_thread_ts,
                text=":thinkingemoji: Darwin is thinking...",
            )
            self._thinking_msg[event_id] = (event_doc.slack_channel_id, result["ts"])
        except Exception as e:
            logger.warning(f"Slack thinking indicator failed: {e}")

    async def _handle_tool_progress(self, turn: ConversationTurn, event_doc: Any) -> None:
        """Update DM assistant status and channel thinking message with active tool progress."""
        if not turn.waitingFor:
            return

        event_id = getattr(event_doc, "id", "")
        phrase = _TOOL_PROGRESS_PHRASES.get(turn.waitingFor, "FRIDAY is working...")

        # Channel thinking indicator update (T-7)
        if event_id in self._thinking_msg:
            thinking = self._thinking_msg[event_id]
            ch, ts = (thinking["channel"], thinking["ts"]) if isinstance(thinking, dict) else thinking
            if ch and ts:
                try:
                    await asyncio.wait_for(
                        self._app.client.chat_update(
                            channel=ch,
                            ts=ts,
                            text=f":thinkingemoji: {phrase}",
                        ),
                        timeout=_SLACK_API_TIMEOUT,
                    )
                except Exception as exc:
                    logger.debug("Failed to update channel thinking indicator for %s: %s", event_id, exc)
                    # Keep the tracking entry on transient errors so the indicator can still
                    # be deleted later; drop it only when Slack says the message is gone.
                    if isinstance(exc, SlackApiError) and getattr(exc, "response", None) is not None:
                        err = exc.response.get("error") if hasattr(exc.response, "get") else None
                        if err in ("message_not_found", "channel_not_found"):
                            self._thinking_msg.pop(event_id, None)

        # DM assistant status update
        if event_id in self._dm_context:
            ctx = self._dm_context[event_id]
            if ctx.get("_last_tool_phrase") != phrase:
                ctx["_last_tool_phrase"] = phrase
                try:
                    await asyncio.wait_for(
                        self._app.client.assistant_threads_setStatus(
                            channel_id=ctx["channel"],
                            thread_ts=ctx["thread_ts"],
                            status=phrase,
                        ),
                        timeout=_SLACK_API_TIMEOUT,
                    )
                except Exception as e:
                    logger.debug("assistant_threads_setStatus failed for %s: %s", event_id, e)

            # Progress message update (whitelist-independent, DM only) -- fires
            # BEFORE the _USER_VISIBLE_TOOL_RESULTS gate.
            if (
                self._progress_enabled
                and event_id not in self._progress_failed
            ):
                async with self._get_progress_lock(event_id):
                    if self._progress_last_phrase.get(event_id) != phrase:
                        try:
                            if event_id not in self._progress_ts:
                                result = await asyncio.wait_for(
                                    self._app.client.chat_postMessage(
                                        channel=ctx["channel"], thread_ts=ctx["thread_ts"],
                                        text=phrase,
                                    ),
                                    timeout=_SLACK_API_TIMEOUT,
                                )
                                self._progress_ts[event_id] = result["ts"]
                            else:
                                await asyncio.wait_for(
                                    self._app.client.chat_update(
                                        channel=ctx["channel"], ts=self._progress_ts[event_id],
                                        text=phrase,
                                    ),
                                    timeout=_SLACK_API_TIMEOUT,
                                )
                            self._progress_last_phrase[event_id] = phrase
                        except Exception as e:
                            logger.warning(f"Progress message failed for {event_id}: {e}")
                            self._progress_failed.add(event_id)

    async def _handle_legacy_turn(self, event_id: str, message: dict) -> None:
        """Post turn via Block Kit for all thread types (DM + legacy)."""
        event_doc = await self._blackboard.get_event(event_id)
        if not event_doc:
            return
        turn = ConversationTurn(**message["turn"])

        if turn.actor == "brain" and turn.action == "response":
            # Clean up progress message before posting the Block Kit response.
            # Always proceeds to post regardless of chat_delete success/failure.
            await self._cleanup_progress_bubble(event_id, "response")

        if turn.actor == "brain" and turn.action == "thoughts":
            return

        if turn.actor == "brain" and turn.action == "tool_result":
            await self._handle_tool_progress(turn, event_doc)
            if not (event_doc.slack_thread_ts and turn.waitingFor in _USER_VISIBLE_TOOL_RESULTS):
                return

        if (turn.actor, turn.action) in _INTERNAL_TURNS:
            return

        if (
            not event_doc.slack_thread_ts
            and event_doc.source in ("aligner", "headhunter")
            and (self._infra_channel or is_tenancy_enforced())
            and turn.actor == "brain"
            and turn.action in ("triage", "route")
        ):
            target_channel = await resolve_slack_target_channel(event_doc, self._infra_channel)
            if target_channel:
                logger.info(f"Opening infra thread for {event_id} (source={event_doc.source}, channel={target_channel})")
                await self.open_infra_thread(event_doc, event_doc.event.reason)
                event_doc = await self._blackboard.get_event(event_id)
        elif not event_doc.slack_thread_ts and event_doc.source in ("aligner", "headhunter"):
            logger.warning(
                f"Infra thread skipped for {event_id}: "
                f"thread_ts={event_doc.slack_thread_ts}, source={event_doc.source}, "
                f"infra_channel={'set' if self._infra_channel else 'EMPTY'}, "
                f"turn={turn.actor}.{turn.action}"
            )

        if not event_doc or not event_doc.slack_thread_ts:
            return
        if turn.actor == "user" and turn.source == "slack":
            return

        if turn.actor == "brain" and turn.action == "wait" and event_doc.slack_user_id:
            if turn.thoughts and f"<@{event_doc.slack_user_id}>" not in turn.thoughts:
                turn.thoughts = f"<@{event_doc.slack_user_id}> {turn.thoughts}"

        thinking = self._thinking_msg.pop(event_id, None)
        if thinking:
            await self._update_turn_in_thread(thinking, event_doc, turn)
        else:
            await self._send_turn_to_thread(event_doc, turn)

    # =========================================================================
    # Outbound helpers
    # =========================================================================

    async def _send_turn_to_thread(self, event_doc: Any, turn: Any) -> None:
        """Format a ConversationTurn and post it to the event's Slack thread."""
        raw_text = turn.result or turn.thoughts or ""
        cleaned, table_blocks = extract_tables(raw_text)

        original_result, original_thoughts = turn.result, turn.thoughts
        if turn.result:
            turn.result = cleaned
        else:
            turn.thoughts = cleaned

        blocks = format_turn(turn, event_id=event_doc.id)
        turn.result, turn.thoughts = original_result, original_thoughts

        fallback = f"{turn.actor}.{turn.action}: {raw_text}"[:200]
        color = get_turn_attachment_color(turn)
        await self._post_to_thread(
            event_doc.slack_channel_id, event_doc.slack_thread_ts,
            get_agent_notification_text(turn) if color else fallback,
            blocks, attachment_color=color,
            table_blocks=table_blocks[:1],
        )

    async def _update_turn_in_thread(
        self, thinking: tuple[str, str] | dict[str, str], event_doc: Any, turn: Any,
    ) -> None:
        """Replace the thinking indicator message with the formatted turn.

        If the turn contains tables, delete the thinking indicator and post a
        new message via _send_turn_to_thread (chat_update cannot render table blocks).
        """
        channel, msg_ts = thinking
        raw_text = turn.result or turn.thoughts or ""
        _, table_blocks = extract_tables(raw_text)

        if table_blocks:
            try:
                await asyncio.wait_for(
                    self._app.client.chat_delete(channel=channel, ts=msg_ts),
                    timeout=_SLACK_API_TIMEOUT,
                )
            except Exception:
                pass
            await self._send_turn_to_thread(event_doc, turn)
            return

        blocks = format_turn(turn, event_id=event_doc.id)
        fallback = f"{turn.actor}.{turn.action}: {turn.thoughts or turn.result or ''}"[:200]
        color = get_turn_attachment_color(turn)
        try:
            kwargs: dict[str, Any] = {"channel": channel, "ts": msg_ts, "text": get_agent_notification_text(turn) if color else fallback}
            if color and blocks:
                kwargs["attachments"] = [{"color": color, "blocks": blocks}]
            elif blocks:
                kwargs["blocks"] = blocks
            await asyncio.wait_for(
                self._app.client.chat_update(**kwargs),
                timeout=_SLACK_API_TIMEOUT,
            )
        except Exception as e:
            logger.warning(f"Slack thinking->turn update failed, falling back to new post: {e}")
            await self._send_turn_to_thread(event_doc, turn)

    async def _post_to_thread(
        self, channel: str, thread_ts: str, text: str,
        blocks: list | None = None, attachment_color: str | None = None,
        table_blocks: list | None = None,
    ) -> None:
        """Post a message to a Slack thread.

        If attachment_color is set, blocks are wrapped in a legacy attachment
        to render a colored side bar (per-agent visual identity).
        table_blocks are appended as a separate attachment (one table per message).
        """
        try:
            kwargs: dict[str, Any] = {
                "channel": channel, "thread_ts": thread_ts, "text": text,
            }
            attachments: list[dict] = []
            if attachment_color and blocks:
                attachments.append({"color": attachment_color, "blocks": blocks})
            elif blocks:
                kwargs["blocks"] = blocks
            if table_blocks:
                attachments.append({"blocks": table_blocks})
            if attachments:
                kwargs["attachments"] = attachments
            await self._app.client.chat_postMessage(**kwargs)
        except SlackApiError as e:
            if table_blocks and any(err in str(e) for err in ("invalid_blocks", "invalid_attachments", "uneven_table_rows_not_allowed")):
                logger.warning("Slack rejected table blocks (%s); falling back to monospaced code block", e)
                retry_attachments = [a for a in attachments if a.get("blocks") is not table_blocks]
                fallback_section_blocks = []
                for tb in table_blocks:
                    code_block = table_block_to_code_block(tb)
                    fallback_text = truncate_text(code_block, MAX_SECTION_TEXT)
                    fallback_section_blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": fallback_text}})
                retry_kwargs: dict[str, Any] = {
                    "channel": channel, "thread_ts": thread_ts, "text": text,
                }
                if retry_attachments:
                    # In Slack, top-level blocks render above attachments.
                    # When attachment_color is used, append fallback sections to the attachment
                    # so the table appears below the message body.
                    if "blocks" in retry_attachments[0]:
                        retry_attachments[0]["blocks"] = list(retry_attachments[0]["blocks"]) + fallback_section_blocks
                    else:
                        retry_attachments.append({"blocks": fallback_section_blocks})
                    retry_kwargs["attachments"] = retry_attachments
                else:
                    fallback_blocks = list(kwargs.get("blocks", [])) + fallback_section_blocks
                    if fallback_blocks:
                        retry_kwargs["blocks"] = fallback_blocks
                try:
                    await self._app.client.chat_postMessage(**retry_kwargs)
                except Exception as retry_err:
                    logger.warning("Slack fallback post failed: %s", retry_err)
            else:
                logger.warning("Slack post failed: %s", e)
        except Exception as e:
            logger.warning(f"Slack post failed: {e}")

    async def post_nightwatcher_summary(self, summary: str) -> None:
        """Post a Nightwatcher shift summary to the infra channel."""
        if not self._infra_channel:
            logger.warning("post_nightwatcher_summary: SLACK_INFRA_CHANNEL is empty, skipping")
            return
        truncated = summary[:3900] if len(summary) > 4000 else summary
        try:
            result = await self._app.client.chat_postMessage(
                channel=self._infra_channel,
                text=truncated,
            )
            if result.get("ok"):
                logger.info("Nightwatcher shift summary posted to %s (%d chars)", self._infra_channel, len(truncated))
            else:
                error = result.get("error", "unknown")
                logger.warning("Nightwatcher Slack summary rejected: %s", error)
                raise RuntimeError(f"Slack API rejected: {error}")
        except RuntimeError:
            raise
        except Exception as e:
            error_detail = ""
            if hasattr(e, "response") and hasattr(e.response, "data"):
                error_detail = e.response.data.get("error", "")
            logger.warning("Nightwatcher Slack summary failed: %s (detail: %s)", e, error_detail)
            raise RuntimeError(f"Slack post failed: {error_detail or e}") from e

    async def post_infra_alert(self, text: str) -> None:
        """Post an archive infrastructure alert/recovery notice to #darwin-infra (non-fatal)."""
        if not self._infra_channel or self._app is None or not text:
            return
        from .slack_iam_blocks import _escape_mrkdwn

        escaped = _escape_mrkdwn(text)
        if len(escaped) > 3900:
            truncated = escaped[:3900]
            amp = truncated.rfind("&")
            if amp != -1 and amp >= len(truncated) - 4 and ";" not in truncated[amp:]:
                truncated = truncated[:amp]
        else:
            truncated = escaped
        try:
            await asyncio.wait_for(
                self._app.client.chat_postMessage(channel=self._infra_channel, text=truncated),
                timeout=_SLACK_API_TIMEOUT,
            )
        except Exception as exc:  # noqa: BLE001 -- infra alerting must remain non-fatal
            logger.warning("post_infra_alert failed (%s): %s", type(exc).__name__, exc)

    async def open_infra_thread(self, event_doc: Any, summary: str) -> None:
        """Post an event to its resolved team or #darwin-infra channel and store thread_ts (Phase 2)."""
        target_channel = await resolve_slack_target_channel(event_doc, self._infra_channel)
        if not target_channel:
            if not self._infra_channel:
                logger.warning("open_infra_thread: SLACK_INFRA_CHANNEL is empty, skipping")
            else:
                logger.info("open_infra_thread: skipping private event %s", getattr(event_doc, "id", "?"))
            return
        blocks = format_event_summary(event_doc)
        post_channel = target_channel
        try:
            try:
                result = await asyncio.wait_for(self._app.client.chat_postMessage(channel=post_channel, text=f"Event `{event_doc.id}`: {summary[:200]}", blocks=blocks), timeout=_SLACK_API_TIMEOUT)
            except SlackApiError as exc:
                err = exc.response.get("error") if getattr(exc, "response", None) and hasattr(exc.response, "get") else ""
                if err not in ("not_in_channel", "channel_not_found") or not self._infra_channel or post_channel == self._infra_channel: raise
                logger.warning("Team Slack channel %s unavailable (%s); falling back to %s for %s", post_channel, err, self._infra_channel, event_doc.id)
                post_channel = self._infra_channel
                result = await asyncio.wait_for(self._app.client.chat_postMessage(channel=post_channel, text=f"Event `{event_doc.id}`: {summary[:200]}", blocks=blocks), timeout=_SLACK_API_TIMEOUT)
            thread_ts = result["ts"]
            await self._blackboard.update_event_slack_context(event_doc.id, post_channel, thread_ts)
            await self._blackboard.set_slack_mapping(post_channel, thread_ts, event_doc.id)
            logger.info(f"Infra thread created: {event_doc.id} -> {post_channel}/{thread_ts}")
        except Exception as e:
            logger.error(f"Infra thread post FAILED for {event_doc.id} to {post_channel}: {e}")

    async def open_dm_thread(self, slack_user_id: str, event_doc: Any, summary: str) -> None:
        """Open a DM with a user for an event (Phase 3)."""
        try:
            dm = await self._app.client.conversations_open(users=slack_user_id)
            channel_id = dm["channel"]["id"]
            blocks = format_event_summary(event_doc)
            result = await self._app.client.chat_postMessage(
                channel=channel_id,
                text=f"Event `{event_doc.id}`: {summary}",
                blocks=blocks,
            )
            thread_ts = result["ts"]
            await self._blackboard.update_event_slack_context(
                event_doc.id, channel_id, thread_ts, slack_user_id,
            )
            await self._blackboard.set_slack_mapping(channel_id, thread_ts, event_doc.id)
            self._dm_context[event_doc.id] = {
                "channel": channel_id, "thread_ts": thread_ts,
                "user_id": slack_user_id, "team_id": "",
                "_last_status_at": 0,
            }
        except Exception as e:
            logger.warning(f"DM thread open failed: {e}")

    # =========================================================================
    # Lifecycle
    # =========================================================================

    async def start(self) -> None:
        """Start Socket Mode connection."""
        self._handler = AsyncSocketModeHandler(self._app, self._app_token)
        await self._handler.connect_async()
        logger.info("Slack Socket Mode connected")

    async def stop(self) -> None:
        """Graceful shutdown."""
        tasks = set(getattr(self, "_bg_tasks", None) or ())
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=5.0)
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
        for event_id in list(self._progress_ts.keys()):
            await self._cleanup_progress_bubble(event_id, "shutdown")
        if self._handler:
            await self._handler.close_async()
            logger.info("Slack Socket Mode disconnected")

    async def _post_ephemeral_notice(self, client, *, channel: str, user: str, text: str, thread_ts: str | None = None) -> None:
        try:
            kwargs = {"channel": channel, "user": user, "text": text}
            if thread_ts:
                kwargs["thread_ts"] = thread_ts
            await asyncio.wait_for(client.chat_postEphemeral(**kwargs), timeout=_SLACK_API_TIMEOUT)
        except Exception:
            pass

    @staticmethod
    async def _safe_react(client: Any, channel: str, ts: str, reaction: str) -> None:
        """Add reaction emoji, fail gracefully if scope missing."""
        try:
            await client.reactions_add(channel=channel, timestamp=ts, name=reaction)
        except Exception as e:
            logger.debug(f"Reaction :{reaction}: failed: {e}")
