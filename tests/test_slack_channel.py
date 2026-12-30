# tests/test_slack_channel.py
# @ai-rules:
# 1. [Constraint]: Tests invoke actual SlackChannel methods — broadcast_handler(), _handle_legacy_turn()
#    (via broadcast_handler), _ensure_dm_context(), _refresh_thinking_status(), and captured
#    on_dm_message callback. No re-implementation of production logic.
# 2. [Pattern]: Mock AsyncApp with decorator-capturing factory. _register_handlers() populates
#    captured dict. Callbacks invoked directly with mock event payloads.
# 3. [Pattern]: Assert on STATE CHANGES: _dm_context, _thinking_msg, _progress_ts,
#    _progress_last_phrase — not just on mock call args, though call args are inspected for
#    progress bubble text/target since chat_postMessage/chat_update/chat_delete are the only
#    externally-observable side effects of the progress-bubble mechanism.
# 4. [Pattern]: Use pytest-asyncio mode="auto". AsyncMock for all awaitable dependencies.
# 5. [Gotcha]: _access_gate = None bypasses gate checks. Pre-populate _dm_context to avoid
#    _ensure_dm_context blackboard queries in tests that don't test hydration.
# 6. [Pattern]: Post-streaming-removal (slack-port-unification), progress feedback during
#    tool_result turns is a single-bubble post/update/delete lifecycle (_progress_ts,
#    _progress_last_phrase, _TOOL_PROGRESS_PHRASES) gated by _progress_enabled and
#    turn.waitingFor truthiness — not the old chat_stream-based token streaming.
"""Unit tests for SlackChannel — agent_view DM handling and progress-bubble messaging."""
from __future__ import annotations

import asyncio
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_channel() -> tuple:
    """Create a SlackChannel with mocked deps and captured handler callbacks.

    Returns (sc, captured) where captured maps "event:message" etc. to callbacks.
    """
    from src.channels.slack import SlackChannel

    captured: dict[str, Any] = {}

    mock_app = MagicMock()
    mock_app.client = AsyncMock()

    def _make_registrar(kind: str):
        def registrar(name: str):
            def decorator(fn):
                captured[f"{kind}:{name}"] = fn
                return fn
            return decorator
        return registrar

    mock_app.event = _make_registrar("event")
    mock_app.command = _make_registrar("command")
    mock_app.action = _make_registrar("action")
    mock_app.view = _make_registrar("view")

    sc = SlackChannel.__new__(SlackChannel)
    sc._app = mock_app
    sc._app_token = "xapp-test"
    sc._access_gate = None
    sc._infra_channel = "C_INFRA"
    sc._mr_fallback_channel = "C_MR"
    sc._blackboard = AsyncMock()
    sc._brain = MagicMock()
    sc._brain.clear_waiting = MagicMock()
    sc._brain.resume_if_parked = AsyncMock()
    sc._handler = None
    sc._user_name_cache = {}
    sc._user_email_cache = {}
    sc._USER_CACHE_TTL = 3600
    sc._thinking_msg = {}
    sc._quiet_events = set()
    sc._dm_context = {}

    # Progress-bubble state (replaces the removed streaming state post slack-port-unification).
    sc._progress_ts = {}
    sc._progress_last_phrase = {}
    sc._progress_failed = set()
    sc._progress_locks = {}  # event_id -> asyncio.Lock, serializes post/update/cleanup (TOCTOU fix)
    sc._progress_enabled = False

    sc._register_handlers()

    return sc, captured


def _dm_ctx(
    channel: str = "D_DM",
    thread_ts: str = "1700000001.000001",
    user_id: str = "U_USER",
) -> dict:
    """Build a _dm_context entry."""
    return {
        "channel": channel, "thread_ts": thread_ts,
        "user_id": user_id, "team_id": "T_TEAM", "_last_status_at": 0,
    }


def _dm_event(
    *,
    text: str = "hello",
    channel: str = "D_DM",
    user: str = "U_USER",
    ts: str = "1700000001.000001",
    thread_ts: str | None = None,
    channel_type: str = "im",
    team: str = "T_TEAM",
) -> dict:
    """Build a Slack message event payload for DM testing."""
    ev: dict[str, Any] = {
        "text": text,
        "channel": channel,
        "user": user,
        "ts": ts,
        "channel_type": channel_type,
        "team": team,
    }
    if thread_ts is not None:
        ev["thread_ts"] = thread_ts
    return ev


def _mock_event_doc(
    *,
    event_id: str = "evt-abc12345",
    status: str = "active",
    source: str = "slack",
    slack_channel_id: str = "D_DM",
    slack_thread_ts: str | None = "1700000001.000001",
    slack_user_id: str = "U_USER",
    conversation: list | None = None,
):
    """Build a mock event document."""
    doc = MagicMock()
    doc.id = event_id
    doc.status = status
    doc.source = source
    doc.slack_channel_id = slack_channel_id
    doc.slack_thread_ts = slack_thread_ts
    doc.slack_user_id = slack_user_id
    doc.conversation = conversation or []
    doc.service = "general"
    doc.event = MagicMock()
    doc.event.reason = "test event"
    return doc


def _user_info_response(name: str = "Alice", email: str = "alice@example.com") -> dict:
    """Build a users_info API response."""
    return {
        "user": {
            "profile": {"display_name": name, "email": email},
            "real_name": name,
        }
    }


def _find_call_with_text(mock_calls: list, needle: str) -> dict | None:
    """Return the kwargs of the first call whose 'text' kwarg contains needle, else None."""
    for call in mock_calls:
        kwargs = call[1] if call[1] else {}
        if needle in kwargs.get("text", ""):
            return kwargs
    return None


# ---------------------------------------------------------------------------
# Test: on_dm_message handler (captured from _register_handlers)
# ---------------------------------------------------------------------------


class TestOnDmMessage:
    """Invoke the actual on_dm_message callback with mock payloads."""

    @pytest.mark.asyncio
    async def test_on_dm_message_caught_append_turn_runtime_error(self):
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        sc._blackboard.get_event_by_slack_thread.return_value = "evt-dm-err"
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-dm-err")
        sc._blackboard.append_turn.side_effect = RuntimeError("redis down")

        client = AsyncMock()
        client.users_info.return_value = _user_info_response()

        await on_dm(_dm_event(thread_ts="1700000001.000001"), client)

        client.reactions_add.assert_not_called()
        client.chat_postMessage.assert_called_once()
        msg = client.chat_postMessage.call_args[1]["text"]
        assert "unavailable" in msg.lower() or "retry" in msg.lower() or "error" in msg.lower()

    @pytest.mark.asyncio
    async def test_top_level_dm_creates_event(self):
        """Top-level DM (thread_ts=None) → event created, _dm_context populated."""
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        sc._blackboard.get_event_by_slack_thread.return_value = None
        sc._blackboard.create_event.return_value = "evt-new00001"

        client = AsyncMock()
        client.users_info.return_value = _user_info_response()

        await on_dm(_dm_event(thread_ts=None), client)

        assert "evt-new00001" in sc._dm_context
        ctx = sc._dm_context["evt-new00001"]
        assert ctx["channel"] == "D_DM"
        assert ctx["thread_ts"] == "1700000001.000001"
        assert ctx["user_id"] == "U_USER"
        assert ctx["team_id"] == "T_TEAM"
        sc._blackboard.create_event.assert_called_once()
        sc._blackboard.set_slack_mapping.assert_called_once_with(
            "D_DM", "1700000001.000001", "evt-new00001",
        )

    @pytest.mark.asyncio
    async def test_top_level_dm_seeds_user_turn(self):
        """B-T7 (evt-996e33ec): top-level DM creates the event WITH its first user turn."""
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        sc._blackboard.get_event_by_slack_thread.return_value = None
        sc._blackboard.create_event.return_value = "evt-seed0001"

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Alice")

        await on_dm(_dm_event(text="Hi Friday", thread_ts=None), client)

        seeded = sc._blackboard.create_event.call_args.kwargs["initial_turns"]
        assert len(seeded) == 1
        assert seeded[0].actor == "user"
        assert seeded[0].source == "slack"
        assert seeded[0].thoughts == "Hi Friday"
        assert seeded[0].user_name == "Alice"
        sc._blackboard.append_turn.assert_not_called()

    @pytest.mark.asyncio
    async def test_im_with_thread_ts_no_mapping_creates_event(self):
        """IM with thread_ts but no slack mapping → creates event (widened cutover gate)."""
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        sc._blackboard.get_event_by_slack_thread.return_value = None
        sc._blackboard.create_event.return_value = "evt-cutover1"

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Bob", "bob@ex.com")

        await on_dm(_dm_event(thread_ts="1700000001.000001"), client)

        assert "evt-cutover1" in sc._dm_context
        sc._blackboard.create_event.assert_called_once()

    @pytest.mark.asyncio
    async def test_threaded_reply_appends_turn_and_hydrates_context(self):
        """Reply in known thread → turn appended, _dm_context hydrated, brain resumed."""
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        event_doc = _mock_event_doc(event_id="evt-exist01", status="active")
        sc._blackboard.get_event_by_slack_thread.return_value = "evt-exist01"
        sc._blackboard.get_event.return_value = event_doc

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Charlie")

        await on_dm(
            _dm_event(text="follow up", thread_ts="1700000001.000001"),
            client,
        )

        assert "evt-exist01" in sc._dm_context
        sc._blackboard.append_turn.assert_called_once()
        appended_turn = sc._blackboard.append_turn.call_args[0][1]
        assert appended_turn.actor == "user"
        assert appended_turn.thoughts == "follow up"
        sc._brain.clear_waiting.assert_called_once_with("evt-exist01")
        sc._brain.resume_if_parked.assert_called_once_with("evt-exist01")
        sc._brain.enqueue_for_processing.assert_called_once_with("evt-exist01")

    @pytest.mark.asyncio
    async def test_non_im_no_thread_drops(self):
        """Non-IM channel with no thread_ts → silently dropped."""
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        client = AsyncMock()
        await on_dm(
            _dm_event(thread_ts=None, channel_type="channel", channel="C_RANDOM"),
            client,
        )

        sc._blackboard.create_event.assert_not_called()
        sc._blackboard.get_event_by_slack_thread.assert_not_called()

    @pytest.mark.asyncio
    async def test_non_im_non_infra_with_thread_drops(self):
        """Non-IM, non-infra channel (even with thread_ts) → early return."""
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        client = AsyncMock()
        await on_dm(
            _dm_event(
                thread_ts="1700000001.000001",
                channel_type="channel",
                channel="C_RANDOM",
            ),
            client,
        )

        sc._blackboard.create_event.assert_not_called()


# ---------------------------------------------------------------------------
# Test: message ingestion paths call enqueue_for_processing (evt-4eeff00c Fix 1)
# ---------------------------------------------------------------------------


class TestAppMentionReplyEnqueues:
    """@mention reply on an existing open event (RC-1 ingestion path #1)."""

    @pytest.mark.asyncio
    async def test_app_mention_caught_append_turn_runtime_error(self):
        sc, captured = _make_channel()
        on_mention = captured["event:app_mention"]

        event_doc = _mock_event_doc(event_id="evt-ment-err", status="active")
        sc._blackboard.get_event_by_slack_thread.return_value = "evt-ment-err"
        sc._blackboard.get_event.return_value = event_doc
        sc._blackboard.append_turn.side_effect = RuntimeError("redis down")

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Dana")

        await on_mention(
            {
                "channel": "C_INFRA",
                "user": "U_USER",
                "text": "<@BOT> follow up question",
                "ts": "1700000002.000001",
                "thread_ts": "1700000001.000001",
            },
            client,
        )

        client.reactions_add.assert_not_called()
        client.chat_postEphemeral.assert_called_once()
        kwargs = client.chat_postEphemeral.call_args.kwargs or client.chat_postEphemeral.call_args[1]
        msg = kwargs["text"]
        assert "unavailable" in msg.lower() or "retry" in msg.lower() or "error" in msg.lower()
        assert "thread_ts" in kwargs
        assert "timeout" not in kwargs

    @pytest.mark.asyncio
    async def test_reply_on_open_event_enqueues(self):
        sc, captured = _make_channel()
        on_mention = captured["event:app_mention"]

        event_doc = _mock_event_doc(event_id="evt-open0001", status="active")
        sc._blackboard.get_event_by_slack_thread.return_value = "evt-open0001"
        sc._blackboard.get_event.return_value = event_doc

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Dana")

        await on_mention(
            {
                "channel": "C_INFRA",
                "user": "U_USER",
                "text": "<@BOT> follow up question",
                "ts": "1700000002.000001",
                "thread_ts": "1700000001.000001",
            },
            client,
        )

        sc._blackboard.append_turn.assert_called_once()
        sc._brain.clear_waiting.assert_called_once_with("evt-open0001")
        sc._brain.resume_if_parked.assert_called_once_with("evt-open0001")
        sc._brain.enqueue_for_processing.assert_called_once_with("evt-open0001")


class TestSlackEventSeeding:
    """evt-996e33ec: user-initiated Slack events are created with their turns (no append race)."""

    @pytest.mark.asyncio
    async def test_followup_event_seeds_context_and_user_turns(self):
        """B-T8: closed-thread follow-up seeds [brain.context, user.message]; no append_turn."""
        sc, captured = _make_channel()
        on_mention = captured["event:app_mention"]

        closed_doc = _mock_event_doc(event_id="evt-closed01", status="closed")
        sc._blackboard.get_event_by_slack_thread.return_value = "evt-closed01"
        sc._blackboard.get_event.return_value = closed_doc
        sc._blackboard.create_event.return_value = "evt-follow01"

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Dana")

        await on_mention(
            {
                "channel": "C_INFRA", "user": "U_USER",
                "text": "<@BOT> one more thing", "ts": "1700000002.000001",
                "thread_ts": "1700000001.000001",
            },
            client,
        )

        kwargs = sc._blackboard.create_event.call_args.kwargs
        seeded = kwargs["initial_turns"]
        assert [(t.actor, t.action) for t in seeded] == [("brain", "context"), ("user", "message")]
        assert seeded[0].source == "system"
        assert seeded[1].source == "slack"
        assert seeded[1].thoughts == "one more thing"
        assert seeded[1].user_name == "Dana"
        sc._blackboard.append_turn.assert_not_called()
        sc._blackboard.set_slack_mapping.assert_called_once_with(
            "C_INFRA", "1700000001.000001", "evt-follow01",
        )

    @pytest.mark.asyncio
    async def test_app_mention_passes_slack_context_and_seed(self):
        """B-T9: new @mention event gets slack context + first turn at create time."""
        sc, captured = _make_channel()
        on_mention = captured["event:app_mention"]

        sc._blackboard.get_event_by_slack_thread.return_value = None
        sc._blackboard.create_event.return_value = "evt-mention1"

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Eve")

        await on_mention(
            {
                "channel": "C_INFRA", "user": "U_USER",
                "text": "<@BOT> please look", "ts": "1700000009.000001",
            },
            client,
        )

        kwargs = sc._blackboard.create_event.call_args.kwargs
        assert kwargs["slack_channel_id"] == "C_INFRA"
        assert kwargs["slack_thread_ts"] == "1700000009.000001"
        assert kwargs["slack_user_id"] == "U_USER"
        assert kwargs["initial_turns"][0].thoughts == "please look"
        sc._blackboard.update_event_slack_context.assert_not_called()
        sc._blackboard.append_turn.assert_not_called()
        sc._blackboard.set_slack_mapping.assert_called_once_with(
            "C_INFRA", "1700000009.000001", "evt-mention1",
        )


class TestSlackCommandAndModalSeeding:
    """evt-996e33ec: slash-command and Home-modal events are created WITH their first turn."""

    @pytest.mark.asyncio
    async def test_slash_command_seeds_user_turn(self):
        sc, captured = _make_channel()
        on_command = captured["command:/darwin"]
        sc._blackboard.create_event.return_value = "evt-slash001"
        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Frank")
        client.chat_postMessage.return_value = {"ts": "1700000010.000001"}
        respond = AsyncMock()

        await on_command(
            AsyncMock(), {"text": " check the store ", "user_id": "U_USER", "channel_id": "C_INFRA"},
            client, respond,
        )

        seeded = sc._blackboard.create_event.call_args.kwargs["initial_turns"]
        assert len(seeded) == 1
        assert (seeded[0].actor, seeded[0].action, seeded[0].source) == ("user", "message", "slack")
        assert seeded[0].thoughts == "check the store"
        assert seeded[0].user_name == "Frank"
        sc._blackboard.append_turn.assert_not_called()

    @pytest.mark.asyncio
    async def test_home_modal_seeds_user_turn(self):
        sc, captured = _make_channel()
        on_modal = captured["view:darwin_create_event_modal"]
        sc._blackboard.create_event.return_value = "evt-modal001"
        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Gina")
        client.chat_postMessage.return_value = {"ts": "1700000011.000001", "channel": "D_GINA"}
        view = {"state": {"values": {"event_description": {"description_input": {"value": "  store is down "}}}}}

        await on_modal(AsyncMock(), {"user": {"id": "U_GINA"}}, client, view)

        seeded = sc._blackboard.create_event.call_args.kwargs["initial_turns"]
        assert len(seeded) == 1
        assert (seeded[0].actor, seeded[0].action, seeded[0].source) == ("user", "message", "slack")
        assert seeded[0].thoughts == "store is down"
        assert seeded[0].user_name == "Gina"
        sc._blackboard.append_turn.assert_not_called()


class TestApproveRejectActionsEnqueue:
    """darwin_approve / darwin_reject Block Kit actions (RC-1 ingestion paths #2, #3)."""

    @staticmethod
    def _action_body(event_id: str = "evt-appr0001") -> dict:
        return {
            "user": {"id": "U_USER"},
            "channel": {"id": "C_INFRA"},
            "message": {"ts": "1700000001.000001"},
            "actions": [{"value": event_id}],
        }

    @pytest.mark.asyncio
    async def test_approve_enqueues(self):
        sc, captured = _make_channel()
        handle_approve = captured["action:darwin_approve"]
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-appr0001")
        ack = AsyncMock()
        client = AsyncMock()

        await handle_approve(ack, self._action_body(), client)

        ack.assert_awaited_once()
        sc._blackboard.append_turn.assert_called_once()
        sc._brain.clear_waiting.assert_called_once_with("evt-appr0001")
        sc._brain.resume_if_parked.assert_called_once_with("evt-appr0001")
        sc._brain.enqueue_for_processing.assert_called_once_with("evt-appr0001")

    @pytest.mark.asyncio
    async def test_reject_enqueues(self):
        sc, captured = _make_channel()
        handle_reject = captured["action:darwin_reject"]
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-rej00001")
        ack = AsyncMock()
        client = AsyncMock()

        await handle_reject(ack, self._action_body(event_id="evt-rej00001"), client)

        ack.assert_awaited_once()
        sc._blackboard.append_turn.assert_called_once()
        sc._brain.clear_waiting.assert_called_once_with("evt-rej00001")
        sc._brain.resume_if_parked.assert_called_once_with("evt-rej00001")
        sc._brain.enqueue_for_processing.assert_called_once_with("evt-rej00001")

    @pytest.mark.asyncio
    async def test_approve_no_enqueue_when_event_missing(self):
        sc, captured = _make_channel()
        handle_approve = captured["action:darwin_approve"]
        sc._blackboard.get_event.return_value = None
        ack = AsyncMock()
        client = AsyncMock()

        await handle_approve(ack, self._action_body(), client)

        sc._brain.enqueue_for_processing.assert_not_called()

    @pytest.mark.asyncio
    async def test_approve_enqueues_on_append_turn_runtime_error(self):
        sc, captured = _make_channel()
        handle_approve = captured["action:darwin_approve"]
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-appr-err")
        sc._blackboard.append_turn.side_effect = RuntimeError("redis down")
        ack = AsyncMock()
        client = AsyncMock()

        await handle_approve(ack, self._action_body(event_id="evt-appr-err"), client)

        ack.assert_awaited_once()
        sc._brain.clear_waiting.assert_called_once_with("evt-appr-err")
        sc._brain.resume_if_parked.assert_called_once_with("evt-appr-err")
        sc._brain.enqueue_for_processing.assert_called_once_with("evt-appr-err")

    @pytest.mark.asyncio
    async def test_reject_aborts_without_waking_on_append_turn_runtime_error(self):
        sc, captured = _make_channel()
        handle_reject = captured["action:darwin_reject"]
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-rej-err")
        sc._blackboard.append_turn.side_effect = RuntimeError("redis down")
        ack = AsyncMock()
        client = AsyncMock()

        await handle_reject(ack, self._action_body(event_id="evt-rej-err"), client)

        ack.assert_awaited_once()
        sc._brain.clear_waiting.assert_not_called()
        sc._brain.resume_if_parked.assert_not_called()
        sc._brain.enqueue_for_processing.assert_not_called()
        client.chat_postEphemeral.assert_called_once()
        kwargs = client.chat_postEphemeral.call_args.kwargs or client.chat_postEphemeral.call_args[1]
        assert "thread_ts" in kwargs
        assert "timeout" not in kwargs


# ---------------------------------------------------------------------------
# Test: legacy turn routing — brain.response / brain.thoughts (T-1, T-2)
# ---------------------------------------------------------------------------


class TestLegacyTurnRouting:
    """Post-unification: no stream-delivered dedup guard remains on brain.response."""

    @pytest.mark.asyncio
    async def test_response_always_posts_block_kit(self):
        """T-1: brain.response always posts Block Kit — no dedup gating."""
        sc, _ = _make_channel()
        eid = "evt-resp-always"
        sc._dm_context[eid] = _dm_ctx()
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "response", "thoughts": "Done."},
        })

        sc._app.client.chat_postMessage.assert_called()

    @pytest.mark.asyncio
    async def test_thoughts_turn_suppressed(self):
        """T-2: brain.thoughts never reaches Slack."""
        sc, _ = _make_channel()
        eid = "evt-thoughts-suppressed"
        sc._dm_context[eid] = _dm_ctx()
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "thoughts", "thoughts": "Internal reasoning"},
        })

        sc._app.client.chat_postMessage.assert_not_called()
        sc._app.client.chat_update.assert_not_called()


# ---------------------------------------------------------------------------
# Test: brain_thinking status refresh + event_closed cleanup (T-3, T-4, T-5)
# ---------------------------------------------------------------------------


class TestBrainThinkingAndClosure:
    """Streaming removed: brain_thinking is now setStatus-only; closure clears progress too."""

    @pytest.mark.asyncio
    async def test_empty_text_brain_thinking_preserves_set_status(self):
        """T-3: empty-text brain_thinking for a DM still refreshes setStatus."""
        sc, _ = _make_channel()
        eid = "evt-thinking-empty"
        sc._dm_context[eid] = _dm_ctx()
        sc._refresh_thinking_status = AsyncMock()

        await sc.broadcast_handler({
            "type": "brain_thinking", "event_id": eid, "text": "", "is_thought": False,
        })

        sc._refresh_thinking_status.assert_called_once_with(eid)

    @pytest.mark.asyncio
    async def test_brain_thinking_with_text_is_noop(self):
        """T-4: brain_thinking WITH text is a no-op — no streaming call remains (net-new)."""
        sc, _ = _make_channel()
        eid = "evt-thinking-text"
        sc._dm_context[eid] = _dm_ctx()

        await sc.broadcast_handler({
            "type": "brain_thinking", "event_id": eid, "text": "Hello", "is_thought": False,
        })

        sc._app.client.chat_postMessage.assert_not_called()
        sc._app.client.chat_update.assert_not_called()
        assert not hasattr(sc._app.client, "chat_stream") or not sc._app.client.chat_stream.called

    @pytest.mark.asyncio
    async def test_event_closed_cleans_all_state_incl_progress(self):
        """T-5: event_closed clears _dm_context, _thinking_msg, _progress_ts; deletes progress msg."""
        sc, _ = _make_channel()
        eid = "evt-closing-progress"
        sc._dm_context[eid] = _dm_ctx()
        sc._thinking_msg[eid] = ("D_DM", "1700000001.000003")
        sc._progress_ts[eid] = "progress_ts_value"

        event_doc = _mock_event_doc(event_id=eid, slack_thread_ts=None)
        sc._blackboard.get_event.return_value = event_doc

        await sc.broadcast_handler({
            "type": "event_closed", "event_id": eid, "summary": "resolved",
        })

        assert eid not in sc._dm_context
        assert eid not in sc._thinking_msg
        assert eid not in sc._progress_ts
        sc._app.client.chat_delete.assert_called_once()
        _, del_kwargs = sc._app.client.chat_delete.call_args
        assert del_kwargs.get("ts") == "progress_ts_value"
        assert del_kwargs.get("channel") == "D_DM"


# ---------------------------------------------------------------------------
# Test: progress-bubble lifecycle for tool_result turns (T-6..T-16)
# ---------------------------------------------------------------------------


class TestProgressMessages:
    """Post/update/delete lifecycle of the single tool_result progress bubble."""

    @pytest.mark.asyncio
    async def test_progress_posted_on_first_tool_result(self):
        """T-6: DM + progress enabled + first tool_result → chat_postMessage with mapped phrase."""
        sc, _ = _make_channel()
        eid = "evt-progress-first"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)
        sc._app.client.chat_postMessage = AsyncMock(return_value={"ts": "progress_ts_value"})

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "consult_deep_memory"},
        })

        progress_call = _find_call_with_text(
            sc._app.client.chat_postMessage.call_args_list, "Checking knowledge base...",
        )
        assert progress_call is not None, "Expected a progress bubble post with the mapped phrase"
        assert progress_call.get("channel") == "D_DM"
        assert sc._progress_ts[eid] == "progress_ts_value"

    @pytest.mark.asyncio
    async def test_progress_updated_on_subsequent_tool_result(self):
        """T-7: second (different) tool_result while a bubble exists → chat_update, new phrase."""
        from src.channels.slack import _TOOL_PROGRESS_PHRASES

        sc, _ = _make_channel()
        eid = "evt-progress-update"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)
        sc._app.client.chat_postMessage = AsyncMock(return_value={"ts": "progress_ts_value"})

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "consult_deep_memory"},
        })
        assert sc._progress_ts[eid] == "progress_ts_value"

        first_phrase = _TOOL_PROGRESS_PHRASES.get("consult_deep_memory", "")
        other_tool = next(
            (k for k, v in _TOOL_PROGRESS_PHRASES.items() if v != first_phrase),
            None,
        )
        assert other_tool is not None, "Need a second tool with a distinct phrase to test update"

        sc._app.client.chat_update = AsyncMock()
        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 2, "actor": "brain", "action": "tool_result",
                     "waitingFor": other_tool},
        })

        sc._app.client.chat_update.assert_called_once()
        _, update_kwargs = sc._app.client.chat_update.call_args
        assert update_kwargs.get("ts") == "progress_ts_value"
        assert update_kwargs.get("channel") == "D_DM"
        assert _TOOL_PROGRESS_PHRASES[other_tool] in update_kwargs.get("text", "")

    @pytest.mark.asyncio
    async def test_progress_deleted_and_response_posted(self):
        """T-8: brain.response with a lingering progress bubble → delete, then post Block Kit."""
        sc, _ = _make_channel()
        eid = "evt-progress-response"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 2, "actor": "brain", "action": "response",
                     "thoughts": "Here's the answer."},
        })

        sc._app.client.chat_delete.assert_called_once()
        _, del_kwargs = sc._app.client.chat_delete.call_args
        assert del_kwargs.get("ts") == "progress_ts_value"
        sc._app.client.chat_postMessage.assert_called()
        assert eid not in sc._progress_ts

    @pytest.mark.asyncio
    async def test_chat_delete_failure_does_not_block_response(self):
        """T-9: chat_delete raising must not prevent the Block Kit response from posting."""
        sc, _ = _make_channel()
        eid = "evt-progress-delete-fail"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"
        sc._app.client.chat_delete = AsyncMock(side_effect=Exception("API error"))
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 2, "actor": "brain", "action": "response",
                     "thoughts": "Here's the answer."},
        })

        sc._app.client.chat_postMessage.assert_called()

    @pytest.mark.asyncio
    async def test_progress_cleaned_on_event_closed_orphan(self):
        """T-10: lingering progress bubble (no thinking indicator) is still deleted on close."""
        sc, _ = _make_channel()
        eid = "evt-orphan-progress"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "orphan_ts_value"

        event_doc = _mock_event_doc(event_id=eid, slack_thread_ts=None)
        sc._blackboard.get_event.return_value = event_doc

        await sc.broadcast_handler({
            "type": "event_closed", "event_id": eid, "summary": "resolved",
        })

        sc._app.client.chat_delete.assert_called_once()
        _, del_kwargs = sc._app.client.chat_delete.call_args
        assert del_kwargs.get("ts") == "orphan_ts_value"
        assert eid not in sc._progress_ts

    @pytest.mark.asyncio
    async def test_progress_not_posted_for_non_dm(self):
        """T-11: no _dm_context (non-DM/legacy thread) → progress bubble never posted."""
        sc, _ = _make_channel()
        eid = "evt-non-dm-progress"
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(
            event_id=eid, source="aligner", slack_channel_id="C_INFRA", slack_thread_ts=None,
        )

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "some_new_tool"},
        })

        sc._app.client.chat_postMessage.assert_not_called()
        assert eid not in sc._progress_ts

    @pytest.mark.asyncio
    async def test_unknown_tool_uses_default_phrase(self):
        """T-12: waitingFor not in _TOOL_PROGRESS_PHRASES → falls back to the default phrase."""
        sc, _ = _make_channel()
        eid = "evt-unknown-tool"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)
        sc._app.client.chat_postMessage = AsyncMock(return_value={"ts": "progress_ts_value"})

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "some_new_tool"},
        })

        progress_call = _find_call_with_text(
            sc._app.client.chat_postMessage.call_args_list, "FRIDAY is working...",
        )
        assert progress_call is not None, "Expected default progress phrase for unmapped tool"

    @pytest.mark.asyncio
    async def test_progress_survives_brain_thinking_done(self):
        """T-13: brain_thinking_done must NOT clear the progress bubble state."""
        sc, _ = _make_channel()
        eid = "evt-progress-survives"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"

        await sc.broadcast_handler({"type": "brain_thinking_done", "event_id": eid})

        assert sc._progress_ts.get(eid) == "progress_ts_value"

    @pytest.mark.asyncio
    async def test_progress_not_posted_when_disabled(self):
        """T-14: _progress_enabled=False → no progress bubble posted."""
        sc, _ = _make_channel()
        eid = "evt-progress-disabled"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = False
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "some_new_tool"},
        })

        sc._app.client.chat_postMessage.assert_not_called()
        assert eid not in sc._progress_ts

    @pytest.mark.asyncio
    async def test_phrase_dedup_skips_identical_update(self):
        """T-15: same tool reported twice → second update is skipped (phrase unchanged)."""
        sc, _ = _make_channel()
        eid = "evt-progress-dedup"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._progress_ts[eid] = "progress_ts_value"  # bubble already posted
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)
        sc._app.client.chat_update = AsyncMock()

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "some_new_tool"},
        })
        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 2, "actor": "brain", "action": "tool_result",
                     "waitingFor": "some_new_tool"},
        })

        sc._app.client.chat_update.assert_called_once()

    @pytest.mark.asyncio
    async def test_gate_rejection_empty_waiting_for_no_progress(self):
        """T-16: falsy waitingFor filters gate-rejection turns → no progress bubble."""
        sc, _ = _make_channel()
        eid = "evt-empty-waitingfor"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result", "waitingFor": None},
        })

        sc._app.client.chat_postMessage.assert_not_called()
        assert eid not in sc._progress_ts


# ---------------------------------------------------------------------------
# Test: circuit breaker symmetry (HIGH #2 fix regression coverage)
# ---------------------------------------------------------------------------


class TestCircuitBreakerSymmetry:
    """Pre-fix, only the initial chat_postMessage failure armed _progress_failed;
    a chat_update failure (bubble already posted) was logged but never armed the
    breaker, so outages/rate-limits/deleted-message/revoked-scope errors retried
    on every future tool_result turn. The fix arms the breaker on ANY post/update
    exception -- these tests cover both arms plus the post-arming skip behavior.
    """

    @pytest.mark.asyncio
    async def test_initial_post_failure_arms_breaker(self):
        """T-17: chat_postMessage failure (no bubble yet) arms the breaker."""
        sc, _ = _make_channel()
        eid = "evt-breaker-post-fail"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)
        sc._app.client.chat_postMessage = AsyncMock(side_effect=Exception("rate limited"))

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "consult_deep_memory"},
        })

        assert eid in sc._progress_failed
        assert eid not in sc._progress_ts

    @pytest.mark.asyncio
    async def test_chat_update_failure_arms_breaker(self):
        """T-18: HIGH #2 regression -- a chat_update failure (bubble already exists)
        must also arm the breaker, not just the initial post failure."""
        from src.channels.slack import _TOOL_PROGRESS_PHRASES

        sc, _ = _make_channel()
        eid = "evt-breaker-update-fail"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)
        sc._app.client.chat_postMessage = AsyncMock(return_value={"ts": "progress_ts_value"})

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 1, "actor": "brain", "action": "tool_result",
                     "waitingFor": "consult_deep_memory"},
        })
        assert sc._progress_ts[eid] == "progress_ts_value"
        assert eid not in sc._progress_failed

        first_phrase = _TOOL_PROGRESS_PHRASES.get("consult_deep_memory", "")
        other_tool = next(
            (k for k, v in _TOOL_PROGRESS_PHRASES.items() if v != first_phrase),
            None,
        )
        assert other_tool is not None, "Need a second tool with a distinct phrase to reach chat_update"

        sc._app.client.chat_update = AsyncMock(side_effect=Exception("channel_not_found"))

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 2, "actor": "brain", "action": "tool_result",
                     "waitingFor": other_tool},
        })

        assert eid in sc._progress_failed, (
            "chat_update failure must arm the breaker -- pre-fix this path was silently "
            "retried on every future turn since only the initial-post branch armed it"
        )

    @pytest.mark.asyncio
    async def test_breaker_armed_via_update_failure_stops_further_attempts(self):
        """T-19: once armed (via an update failure), later tool_result turns for the
        same event must not attempt a progress-bubble chat_postMessage/chat_update.

        Uses a tool NOT in _USER_VISIBLE_TOOL_RESULTS so the only chat_postMessage/
        chat_update call site reachable is the progress-bubble one -- otherwise the
        turn's own (unrelated) Block Kit content post would confound the assertion.
        """
        sc, _ = _make_channel()
        eid = "evt-breaker-armed"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._progress_ts[eid] = "progress_ts_value"
        sc._progress_failed.add(eid)
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {"turn": 3, "actor": "brain", "action": "tool_result",
                     "waitingFor": "classify_event"},
        })

        sc._app.client.chat_update.assert_not_called()
        sc._app.client.chat_postMessage.assert_not_called()


# ---------------------------------------------------------------------------
# Test: deferred cleanup branch (event_status_changed, HIGH #4 consolidation)
# ---------------------------------------------------------------------------


class TestDeferredCleanupBranch:
    """The event_status_changed/deferred branch had zero test coverage pre-fix.
    It now shares _cleanup_progress_bubble() with the event_closed and response
    teardown sites (HIGH #4); these tests exercise it directly.
    """

    @pytest.mark.asyncio
    async def test_deferred_status_cleans_up_progress_bubble(self):
        """T-20: status='deferred' deletes the open bubble and clears all tracking state."""
        sc, _ = _make_channel()
        eid = "evt-deferred-cleanup"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"
        sc._progress_last_phrase[eid] = "Checking knowledge base..."
        sc._progress_failed.add(eid)

        await sc.broadcast_handler({
            "type": "event_status_changed", "event_id": eid, "status": "deferred",
        })

        sc._app.client.chat_delete.assert_called_once()
        _, del_kwargs = sc._app.client.chat_delete.call_args
        assert del_kwargs.get("ts") == "progress_ts_value"
        assert del_kwargs.get("channel") == "D_DM"
        assert eid not in sc._progress_ts
        assert eid not in sc._progress_last_phrase
        assert eid not in sc._progress_failed

    @pytest.mark.asyncio
    async def test_deferred_status_noop_when_no_bubble(self):
        """T-21: no open bubble → deferred status change is a silent no-op."""
        sc, _ = _make_channel()
        eid = "evt-deferred-no-bubble"
        sc._dm_context[eid] = _dm_ctx()

        await sc.broadcast_handler({
            "type": "event_status_changed", "event_id": eid, "status": "deferred",
        })

        sc._app.client.chat_delete.assert_not_called()

    @pytest.mark.asyncio
    async def test_non_deferred_status_change_leaves_bubble_untouched(self):
        """T-22: only status=='deferred' triggers cleanup -- other status values must not."""
        sc, _ = _make_channel()
        eid = "evt-status-active"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"

        await sc.broadcast_handler({
            "type": "event_status_changed", "event_id": eid, "status": "active",
        })

        sc._app.client.chat_delete.assert_not_called()
        assert sc._progress_ts.get(eid) == "progress_ts_value"

    @pytest.mark.asyncio
    async def test_event_title_updated_syncs_dm_thread_title(self):
        """event_title_updated broadcast invokes assistant_threads_setTitle for DMs."""
        sc, _ = _make_channel()
        eid = "evt-title-sync"
        doc = _mock_event_doc(
            event_id=eid,
            slack_channel_id="D123456",
            slack_thread_ts="1234567890.123456",
        )
        sc._blackboard.get_event.return_value = doc
        sc._app.client.assistant_threads_setTitle = AsyncMock()

        await sc.broadcast_handler({
            "type": "event_title_updated",
            "event_id": eid,
            "title": "Investigate High CPU",
            "title_source": "user",
        })

        sc._app.client.assistant_threads_setTitle.assert_awaited_once_with(
            channel_id="D123456",
            thread_ts="1234567890.123456",
            title="Investigate High CPU",
        )

    @pytest.mark.asyncio
    async def test_event_title_updated_ignores_non_dm_channel(self):
        """event_title_updated broadcast does NOT call assistant_threads_setTitle for non-DM channels."""
        sc, _ = _make_channel()
        eid = "evt-title-public"
        doc = _mock_event_doc(
            event_id=eid,
            slack_channel_id="C123456",
            slack_thread_ts="1234567890.123456",
        )
        sc._blackboard.get_event.return_value = doc
        sc._app.client.assistant_threads_setTitle = AsyncMock()

        await sc.broadcast_handler({
            "type": "event_title_updated",
            "event_id": eid,
            "title": "Investigate High CPU",
            "title_source": "user",
        })

        sc._app.client.assistant_threads_setTitle.assert_not_called()


# ---------------------------------------------------------------------------
# Test: stop() shutdown behavior (HIGH #1 fix)
# ---------------------------------------------------------------------------


class TestStopShutdown:
    """Pre-fix, stop() disconnected the Socket Mode handler without cleaning up
    _progress_ts, permanently orphaning any open "FRIDAY is working..." DM on
    graceful shutdown/redeploy. These tests cover the new sweep.
    """

    @pytest.mark.asyncio
    async def test_stop_cleans_up_all_open_progress_bubbles(self):
        """T-23: stop() tears down every open progress bubble across all events."""
        sc, _ = _make_channel()
        eid1, eid2 = "evt-shutdown-1", "evt-shutdown-2"
        sc._dm_context[eid1] = _dm_ctx(channel="D_DM1")
        sc._dm_context[eid2] = _dm_ctx(channel="D_DM2")
        sc._progress_ts[eid1] = "ts1"
        sc._progress_ts[eid2] = "ts2"
        sc._handler = None

        await sc.stop()

        assert sc._app.client.chat_delete.call_count == 2
        deleted_ts = {
            call.kwargs.get("ts") for call in sc._app.client.chat_delete.call_args_list
        }
        assert deleted_ts == {"ts1", "ts2"}
        assert eid1 not in sc._progress_ts
        assert eid2 not in sc._progress_ts

    @pytest.mark.asyncio
    async def test_stop_with_no_open_bubbles_still_disconnects_handler(self):
        """T-24: no open bubbles → no chat_delete calls, but the handler still disconnects."""
        sc, _ = _make_channel()
        sc._handler = AsyncMock()

        await sc.stop()

        sc._app.client.chat_delete.assert_not_called()
        sc._handler.close_async.assert_called_once()

    @pytest.mark.asyncio
    async def test_stop_cleans_up_bubbles_before_disconnecting_handler(self):
        """T-25: cleanup must complete before the Socket Mode handler disconnects."""
        sc, _ = _make_channel()
        eid = "evt-shutdown-order"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"
        sc._handler = AsyncMock()

        call_order: list[str] = []
        sc._app.client.chat_delete.side_effect = lambda **kw: call_order.append("chat_delete")
        sc._handler.close_async.side_effect = lambda: call_order.append("close_async")

        await sc.stop()

        assert call_order == ["chat_delete", "close_async"]

    @pytest.mark.asyncio
    async def test_stop_bubble_delete_failure_does_not_block_handler_disconnect(self):
        """T-26: a chat_delete failure during shutdown sweep must not prevent the
        handler from disconnecting (mirrors the existing response-path resilience test)."""
        sc, _ = _make_channel()
        eid = "evt-shutdown-delete-fail"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_ts[eid] = "progress_ts_value"
        sc._app.client.chat_delete = AsyncMock(side_effect=Exception("API error"))
        sc._handler = AsyncMock()

        await sc.stop()

        sc._handler.close_async.assert_called_once()


# ---------------------------------------------------------------------------
# Test: progress lock serializes concurrent post/update (HIGH #3 TOCTOU fix)
# ---------------------------------------------------------------------------


class TestProgressLockConcurrency:
    """Pre-fix, the 'no ts yet' check and the self._progress_ts[event_id] write were
    separated by an unguarded await on chat_postMessage, so two concurrent tool_result
    turns for the same event_id could both observe "no ts yet" and double-post. The
    fix serializes the whole check-through-write under a per-event asyncio.Lock.
    """

    @pytest.mark.asyncio
    async def test_concurrent_tool_result_turns_do_not_double_post(self):
        """T-27: two tool_result turns racing on the same event_id must result in
        exactly one chat_postMessage; the second (once serialized by the lock) sees
        the ts already populated and updates instead of posting again.

        Uses two tools NOT in _USER_VISIBLE_TOOL_RESULTS (distinct phrases, to avoid
        the dedup check masking the race) so _handle_legacy_turn returns right after
        the progress-bubble block -- otherwise the turn's own (unrelated) Block Kit
        content post would confound the chat_postMessage call-count assertion.
        """
        from src.channels.slack import _TOOL_PROGRESS_PHRASES, _USER_VISIBLE_TOOL_RESULTS

        sc, _ = _make_channel()
        eid = "evt-toctou"
        sc._dm_context[eid] = _dm_ctx()
        sc._progress_enabled = True
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        async def slow_post(**kwargs):
            await asyncio.sleep(0)  # yield control mid-call, simulating network latency
            return {"ts": "progress_ts_value"}

        sc._app.client.chat_postMessage = AsyncMock(side_effect=slow_post)
        sc._app.client.chat_update = AsyncMock()

        tool_a = "classify_event"
        assert tool_a not in _USER_VISIBLE_TOOL_RESULTS
        phrase_a = _TOOL_PROGRESS_PHRASES.get(tool_a, "")
        tool_b = next(
            (k for k, v in _TOOL_PROGRESS_PHRASES.items()
             if v != phrase_a and k not in _USER_VISIBLE_TOOL_RESULTS),
            None,
        )
        assert tool_b is not None, "Need a second tool with a distinct phrase to avoid dedup masking the race"

        await asyncio.gather(
            sc.broadcast_handler({
                "type": "turn", "event_id": eid,
                "turn": {"turn": 1, "actor": "brain", "action": "tool_result", "waitingFor": tool_a},
            }),
            sc.broadcast_handler({
                "type": "turn", "event_id": eid,
                "turn": {"turn": 2, "actor": "brain", "action": "tool_result", "waitingFor": tool_b},
            }),
        )

        assert sc._app.client.chat_postMessage.call_count == 1, (
            "lock must serialize the check-then-post so only one of the two racing "
            "turns ever posts the initial bubble"
        )
        assert sc._app.client.chat_update.call_count == 1, (
            "the second turn, once serialized, should see the ts already set and update"
        )
        assert sc._progress_ts[eid] == "progress_ts_value"


# ---------------------------------------------------------------------------
# Test: _ensure_dm_context lazy hydration (F2)
# ---------------------------------------------------------------------------


class TestEnsureDmContext:
    """Invoke _ensure_dm_context to verify lazy hydration from blackboard."""

    @pytest.mark.asyncio
    async def test_returns_true_if_already_populated(self):
        sc, _ = _make_channel()
        sc._dm_context["evt-x"] = _dm_ctx(thread_ts="1.1")

        result = await sc._ensure_dm_context("evt-x")

        assert result is True
        sc._blackboard.get_event.assert_not_called()

    @pytest.mark.asyncio
    async def test_hydrates_from_event_doc(self):
        """Missing _dm_context + DM event → hydrated from blackboard (F2)."""
        sc, _ = _make_channel()
        event_doc = _mock_event_doc(
            event_id="evt-race",
            source="slack",
            slack_channel_id="D_RACE",
            slack_thread_ts="1700000002.000001",
            slack_user_id="U_FAST",
        )
        sc._blackboard.get_event.return_value = event_doc

        result = await sc._ensure_dm_context("evt-race")

        assert result is True
        ctx = sc._dm_context["evt-race"]
        assert ctx["channel"] == "D_RACE"
        assert ctx["thread_ts"] == "1700000002.000001"
        assert ctx["user_id"] == "U_FAST"

    @pytest.mark.asyncio
    async def test_returns_false_for_non_dm_event(self):
        """Non-DM event (channel doesn't start with D) → not hydrated."""
        sc, _ = _make_channel()
        event_doc = _mock_event_doc(
            source="aligner",
            slack_channel_id="C_INFRA",
        )
        sc._blackboard.get_event.return_value = event_doc

        result = await sc._ensure_dm_context("evt-infra")

        assert result is False
        assert "evt-infra" not in sc._dm_context

    @pytest.mark.asyncio
    async def test_returns_false_for_missing_event(self):
        sc, _ = _make_channel()
        sc._blackboard.get_event.return_value = None

        result = await sc._ensure_dm_context("evt-gone")

        assert result is False


# ---------------------------------------------------------------------------
# Test: _refresh_thinking_status debounce (F4)
# ---------------------------------------------------------------------------


class TestRefreshThinkingStatus:
    """Invoke _refresh_thinking_status to verify debounce + timestamp-before-try."""

    @pytest.mark.asyncio
    async def test_debounce_bumps_before_api_call(self):
        """Timestamp bumped BEFORE API call — failure still prevents retry storm (F4)."""
        sc, _ = _make_channel()
        eid = "evt-debounce"
        sc._dm_context[eid] = {
            "channel": "D_DM", "thread_ts": "1.1",
            "user_id": "U", "team_id": "T",
            "_last_status_at": 0,
        }

        sc._app.client.assistant_threads_setStatus = AsyncMock(
            side_effect=Exception("rate_limited"),
        )

        before = time.time()
        await sc._refresh_thinking_status(eid)

        assert sc._dm_context[eid]["_last_status_at"] >= before

        await sc._refresh_thinking_status(eid)
        sc._app.client.assistant_threads_setStatus.assert_called_once()

    @pytest.mark.asyncio
    async def test_debounce_skips_within_window(self):
        sc, _ = _make_channel()
        eid = "evt-skip"
        sc._dm_context[eid] = {
            "channel": "D_DM", "thread_ts": "1.1",
            "user_id": "U", "team_id": "T",
            "_last_status_at": time.time(),
        }

        await sc._refresh_thinking_status(eid)

        sc._app.client.assistant_threads_setStatus.assert_not_called()


# ---------------------------------------------------------------------------
# Test: System-initiated DM context population (F8)
# ---------------------------------------------------------------------------


class TestSystemInitiatedDmContext:
    """Verify _dm_context populated for system-initiated DMs."""

    @pytest.mark.asyncio
    async def test_open_dm_thread_populates_context(self):
        """open_dm_thread → _dm_context populated (F8)."""
        sc, _ = _make_channel()
        event_doc = _mock_event_doc(event_id="evt-sysdm")

        sc._app.client.conversations_open = AsyncMock(
            return_value={"channel": {"id": "D_SYSDM"}},
        )
        sc._app.client.chat_postMessage = AsyncMock(
            return_value={"ts": "1700000003.000001", "channel": "D_SYSDM"},
        )

        await sc.open_dm_thread("U_TARGET", event_doc, "Alert triggered")

        assert "evt-sysdm" in sc._dm_context
        ctx = sc._dm_context["evt-sysdm"]
        assert ctx["channel"] == "D_SYSDM"
        assert ctx["thread_ts"] == "1700000003.000001"
        assert ctx["user_id"] == "U_TARGET"

    @pytest.mark.asyncio
    async def test_create_event_modal_populates_context(self):
        """handle_create_event_modal → _dm_context populated (F8)."""
        sc, captured = _make_channel()
        modal_handler = captured["view:darwin_create_event_modal"]

        sc._blackboard.create_event.return_value = "evt-modal1"
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-modal1")

        ack = AsyncMock()
        client = AsyncMock()
        client.users_info.return_value = _user_info_response()
        client.chat_postMessage = AsyncMock(return_value={
            "ts": "1700000004.000001",
            "channel": "D_MODAL",
        })

        body = {"user": {"id": "U_USER"}}
        view = {
            "state": {
                "values": {
                    "event_description": {
                        "description_input": {"value": "test issue"},
                    },
                },
            },
        }

        await modal_handler(ack, body, client, view)

        assert "evt-modal1" in sc._dm_context
        ctx = sc._dm_context["evt-modal1"]
        assert ctx["channel"] == "D_MODAL"
        assert ctx["thread_ts"] == "1700000004.000001"
        assert ctx["user_id"] == "U_USER"


# ---------------------------------------------------------------------------
# Test: Cross-thread redirect ack
# ---------------------------------------------------------------------------


class TestCrossThreadRedirectAck:
    """Verify DM reply on event with different slack_channel_id → redirect posted."""

    @pytest.mark.asyncio
    async def test_cross_thread_redirect_posts_link(self):
        sc, captured = _make_channel()
        on_dm = captured["event:message"]

        event_doc = _mock_event_doc(
            event_id="evt-redirect",
            status="active",
            slack_channel_id="C_INFRA",
            slack_thread_ts="1700000002.000001",
        )
        sc._blackboard.get_event_by_slack_thread.return_value = "evt-redirect"
        sc._blackboard.get_event.return_value = event_doc

        client = AsyncMock()
        client.users_info.return_value = _user_info_response("Dave")

        await on_dm(
            _dm_event(text="any update?", channel="D_DM",
                      thread_ts="1700000001.000001"),
            client,
        )

        redirect_call = _find_call_with_text(
            client.chat_postMessage.call_args_list, "Continue in #darwin-infra",
        )
        assert redirect_call is not None
        assert redirect_call["channel"] == "D_DM"
        assert "C_INFRA" in redirect_call["text"]


# ---------------------------------------------------------------------------
# Test: Table Rejection Fallback Retry
# ---------------------------------------------------------------------------


class TestTableRejectionFallback:
    """Verify SlackApiError on table_blocks triggers monospaced code block retry."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("error_code", ["invalid_blocks", "invalid_attachments"])
    async def test_table_rejection_fallback_retries_with_code_block(self, error_code):
        from slack_sdk.errors import SlackApiError

        sc, _ = _make_channel()

        first_call_error = SlackApiError(
            message="The request to the Slack API failed.",
            response={"ok": False, "error": error_code},
        )
        sc._app.client.chat_postMessage.side_effect = [
            first_call_error,
            {"ok": True, "ts": "1700000001.000002"},
        ]

        table_blocks = [
            {
                "type": "table",
                "rows": [
                    [{"type": "raw_text", "text": "ColA"}, {"type": "raw_text", "text": "ColB"}],
                    [{"type": "raw_text", "text": "Val1"}, {"type": "raw_text", "text": "Val2"}],
                ],
            }
        ]

        await sc._post_to_thread(
            channel="C_TEST",
            thread_ts="1700000001.000001",
            text="Report with table",
            table_blocks=table_blocks,
        )

        assert sc._app.client.chat_postMessage.call_count == 2

        # First call included table_blocks in attachments
        first_call_kwargs = sc._app.client.chat_postMessage.call_args_list[0].kwargs
        assert first_call_kwargs["channel"] == "C_TEST"
        assert first_call_kwargs["attachments"] == [{"blocks": table_blocks}]

        # Second call removed table_blocks from attachments and appended section code block
        second_call_kwargs = sc._app.client.chat_postMessage.call_args_list[1].kwargs
        assert second_call_kwargs["channel"] == "C_TEST"
        assert second_call_kwargs["thread_ts"] == "1700000001.000001"
        assert second_call_kwargs["text"] == "Report with table"

        # Attachments should no longer have table_blocks
        retry_attachments = second_call_kwargs.get("attachments", [])
        for att in retry_attachments:
            assert att.get("blocks") is not table_blocks

        # Fallback section block must contain ASCII code block with table data
        retry_blocks = second_call_kwargs.get("blocks", [])
        assert len(retry_blocks) >= 1
        fallback_block = retry_blocks[-1]
        assert fallback_block.get("type") == "section"
        block_text = fallback_block.get("text", {}).get("text", "")
        assert block_text.startswith("```")
        assert "ColA" in block_text
        assert "ColB" in block_text
        assert "Val1" in block_text
        assert "Val2" in block_text

    @pytest.mark.asyncio
    async def test_post_to_thread_table_blocks_fallback_with_colored_attachment(self):
        """When attachment_color is set, fallback code block is appended to the colored attachment."""
        from slack_sdk.errors import SlackApiError

        sc, _ = _make_channel()
        error_response = {
            "ok": False,
            "error": "invalid_blocks",
        }
        sc._app.client.chat_postMessage.side_effect = [
            SlackApiError(message="invalid_blocks", response=error_response),
            {"ok": True, "ts": "1700000002.000001"},
        ]

        main_block = {"type": "section", "text": {"type": "mrkdwn", "text": "Agent message"}}
        table_blocks = [
            {
                "type": "table",
                "rows": [
                    [{"type": "raw_text", "text": "Col1"}],
                    [{"type": "raw_text", "text": "Val1"}],
                ],
            }
        ]

        await sc._post_to_thread(
            channel="C_TEST",
            thread_ts="1700000001.000001",
            text="Fallback colored test",
            blocks=[main_block],
            attachment_color="#3b82f6",
            table_blocks=table_blocks,
        )

        assert sc._app.client.chat_postMessage.call_count == 2
        retry_kwargs = sc._app.client.chat_postMessage.call_args_list[1].kwargs

        # Top-level blocks should NOT contain the fallback block (which would render above the colored attachment)
        assert "blocks" not in retry_kwargs

        # Attachment blocks should contain main block followed by the fallback table code block
        attachments = retry_kwargs.get("attachments", [])
        assert len(attachments) == 1
        assert attachments[0]["color"] == "#3b82f6"
        att_blocks = attachments[0]["blocks"]
        assert len(att_blocks) == 2
        assert att_blocks[0] == main_block
        assert att_blocks[1]["type"] == "section"
        assert "Col1" in att_blocks[1]["text"]["text"]


# ---------------------------------------------------------------------------
# Test: Slack Connector Remediation (VMER-2270 / Scenarios T-1 through T-10)
# ---------------------------------------------------------------------------


class TestSlackConnectorRemediation:
    """Acceptance & unit tests for Slack connector noise suppression, thinking lifecycle, and RBAC approval."""

    @pytest.mark.asyncio
    async def test_t1_cognitive_tool_result_suppressed(self):
        """T-1: consult_deep_memory tool_result is suppressed from human chat."""
        sc, _ = _make_channel()
        eid = "evt-c474dfe7"
        sc._dm_context[eid] = _dm_ctx()
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {
                "turn": 10,
                "actor": "brain",
                "action": "tool_result",
                "waitingFor": "consult_deep_memory",
                "evidence": '{"embeddings": [0.1, 0.2], "matches": []}',
            },
        })

        sc._app.client.chat_postMessage.assert_not_called()

    @pytest.mark.asyncio
    async def test_t2_user_confirmation_tool_result_posted(self):
        """T-2: take_note tool_result is user-visible and posted to thread."""
        sc, _ = _make_channel()
        eid = "evt-note-001"
        sc._dm_context[eid] = _dm_ctx()
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {
                "turn": 11,
                "actor": "brain",
                "action": "tool_result",
                "waitingFor": "take_note",
                "evidence": "Note has been saved to blackboard.",
            },
        })

        sc._app.client.chat_postMessage.assert_called()

    @pytest.mark.asyncio
    async def test_t3_subagent_worker_turns_suppressed(self):
        """T-3: explorer.execute and subagent turns suppressed by _INTERNAL_TURNS."""
        sc, _ = _make_channel()
        eid = "evt-subagent-worker"
        sc._dm_context[eid] = _dm_ctx()
        sc._blackboard.get_event.return_value = _mock_event_doc(event_id=eid)

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {
                "turn": 25,
                "actor": "explorer",
                "action": "execute",
                "result": "7KB terminal bash dump",
            },
        })

        sc._app.client.chat_postMessage.assert_not_called()

    @pytest.mark.asyncio
    async def test_t4_approve_cold_cache_resolves_email_first(self):
        """T-4: handle_approve resolves email BEFORE checking can_approve_event, stamps turn."""
        from unittest.mock import patch
        sc, captured = _make_channel()
        handle_approve = captured["action:darwin_approve"]
        eid = "evt-abb39748"
        doc = _mock_event_doc(event_id=eid)
        doc.created_by_email = "approver@redhat.com"
        sc._blackboard.get_event.return_value = doc

        client = AsyncMock()
        client.users_info.return_value = {
            "ok": True,
            "user": {
                "profile": {
                    "display_name": "Approver User",
                    "real_name": "Approver User",
                    "email": "approver@redhat.com",
                }
            }
        }

        body = {
            "user": {"id": "U_APPROVER"},
            "channel": {"id": "C_CHAN"},
            "message": {"ts": "1700000000.123", "thread_ts": "1700000000.100"},
            "actions": [{"value": eid}],
        }
        ack = AsyncMock()

        with patch("src.auth.DEX_ENABLED", True):
            await handle_approve(ack, body, client)

        ack.assert_awaited_once()
        sc._blackboard.append_turn.assert_called_once()
        turn_arg = sc._blackboard.append_turn.call_args.args[1]
        assert turn_arg.action == "approve"
        assert turn_arg.user == "Approver User"
        assert turn_arg.user_email == "approver@redhat.com"

    @pytest.mark.asyncio
    async def test_t5_approve_unauthorized_sends_ephemeral_rejection(self):
        """T-5: Unauthorized user approval receives chat_postEphemeral and appends no turn."""
        from unittest.mock import patch
        sc, captured = _make_channel()
        handle_approve = captured["action:darwin_approve"]
        eid = "evt-unauth-001"
        doc = _mock_event_doc(event_id=eid)
        doc.created_by_email = "owner@redhat.com"
        sc._blackboard.get_event.return_value = doc

        client = AsyncMock()
        client.users_info.return_value = {
            "ok": True,
            "user": {
                "profile": {
                    "display_name": "Eve Attacker",
                    "real_name": "Eve Attacker",
                    "email": "eve@unauthorized.com",
                }
            }
        }

        body = {
            "user": {"id": "U_EVE"},
            "channel": {"id": "C_CHAN"},
            "message": {"ts": "1700000000.123", "thread_ts": "1700000000.100"},
            "actions": [{"value": eid}],
        }
        ack = AsyncMock()

        with patch("src.auth.DEX_ENABLED", True):
            await handle_approve(ack, body, client)

        ack.assert_awaited_once()
        sc._blackboard.append_turn.assert_not_called()
        client.chat_postEphemeral.assert_called_once()
        ephemeral_text = client.chat_postEphemeral.call_args.kwargs.get("text", "")
        assert "not authorized to approve" in ephemeral_text

    @pytest.mark.asyncio
    async def test_t6_create_event_passes_created_by_email(self):
        """T-6: Event creation sites resolve and pass created_by_email."""
        from unittest.mock import patch
        sc, captured = _make_channel()
        handle_cmd = captured["command:/darwin"]

        client = AsyncMock()
        client.users_info.return_value = {
            "ok": True,
            "user": {
                "profile": {
                    "display_name": "Alice Bob",
                    "real_name": "Alice Bob",
                    "email": "alice@redhat.com",
                }
            }
        }
        cmd_body = {
            "user_id": "U_ALICE",
            "channel_id": "C_DEV",
            "text": "investigate memory spike",
            "trigger_id": "trig-123",
        }
        ack = AsyncMock()
        respond = AsyncMock()

        sc._blackboard.create_event.return_value = _mock_event_doc(event_id="evt-cmd-001")

        await handle_cmd(ack, cmd_body, client, respond)

        ack.assert_awaited_once()
        sc._blackboard.create_event.assert_called_once()
        call_kwargs = sc._blackboard.create_event.call_args.kwargs
        assert call_kwargs.get("created_by_email") == "alice@redhat.com"

    @pytest.mark.asyncio
    async def test_t7_channel_thread_tool_progress_updates_thinking_msg(self):
        """T-7: Channel thread tool progress updates thinking message in-place."""
        sc, _ = _make_channel()
        eid = "evt-channel-progress"
        doc = _mock_event_doc(event_id=eid, slack_channel_id="C_TEAM", slack_thread_ts="1700.1")
        sc._blackboard.get_event.return_value = doc
        sc._thinking_msg[eid] = ("C_TEAM", "1700.2")

        await sc.broadcast_handler({
            "type": "turn",
            "event_id": eid,
            "turn": {
                "turn": 5,
                "actor": "brain",
                "action": "tool_result",
                "waitingFor": "classify_event",
                "evidence": "Analysis started",
            },
        })

        sc._app.client.chat_update.assert_called_once()
        call_kwargs = sc._app.client.chat_update.call_args.kwargs
        assert call_kwargs.get("channel") == "C_TEAM"
        assert call_kwargs.get("ts") == "1700.2"
        assert "Assessing the situation" in call_kwargs.get("text", "")

    @pytest.mark.asyncio
    async def test_t8_event_closed_deletes_thinking_message(self):
        """T-8: Event closed broadcast deletes any remaining thinking message."""
        sc, _ = _make_channel()
        eid = "evt-closed-cleanup"
        sc._thinking_msg[eid] = ("C_TEAM", "1700.99")

        await sc.broadcast_handler({
            "type": "event_closed",
            "event_id": eid,
        })

        sc._app.client.chat_delete.assert_called_once_with(
            channel="C_TEAM",
            ts="1700.99",
        )
        assert eid not in sc._thinking_msg

    @pytest.mark.asyncio
    async def test_t9_brain_route_turn_fires_open_infra_thread(self):
        """T-9: brain.route turn triggers open_infra_thread and is not suppressed."""
        from unittest.mock import patch
        sc, _ = _make_channel()
        eid = "evt-aligner-infra"
        doc = _mock_event_doc(event_id=eid, source="aligner")
        doc.slack_channel_id = None
        doc.slack_thread_ts = None
        sc._blackboard.get_event.return_value = doc

        with patch.object(sc, "open_infra_thread", AsyncMock()) as mock_open:
            await sc.broadcast_handler({
                "type": "turn",
                "event_id": eid,
                "turn": {
                    "turn": 2,
                    "actor": "brain",
                    "action": "route",
                    "thoughts": "Dispatching to aligner agent",
                },
            })
            mock_open.assert_called_once()

    @pytest.mark.asyncio
    async def test_t10_ephemeral_failure_does_not_crash_action_handler(self):
        """T-10: Ephemeral post timeout/failure does not crash handle_approve."""
        from unittest.mock import patch
        sc, captured = _make_channel()
        handle_approve = captured["action:darwin_approve"]
        eid = "evt-timeout-001"
        doc = _mock_event_doc(event_id=eid)
        doc.created_by_email = "owner@redhat.com"
        sc._blackboard.get_event.return_value = doc

        client = AsyncMock()
        client.users_info.return_value = {
            "ok": True,
            "user": {
                "profile": {
                    "display_name": "Eve Attacker",
                    "real_name": "Eve Attacker",
                    "email": "eve@unauthorized.com",
                }
            }
        }
        client.chat_postEphemeral.side_effect = Exception("Slack API Timeout")

        body = {
            "user": {"id": "U_EVE"},
            "channel": {"id": "C_CHAN"},
            "message": {"ts": "1700000000.123", "thread_ts": "1700000000.100"},
            "actions": [{"value": eid}],
        }
        ack = AsyncMock()

        with patch("src.auth.DEX_ENABLED", True):
            await handle_approve(ack, body, client)

        ack.assert_awaited_once()
        sc._blackboard.append_turn.assert_not_called()




# ---------------------------------------------------------------------------
# Test: realistic AsyncSlackResponse handling, RBAC via access gate, created_by_email
# ---------------------------------------------------------------------------


class _FakeAsyncSlackResponse:
    """Mimics slack_sdk AsyncSlackResponse: NOT a dict subclass, but supports .get()/[]."""

    def __init__(self, data: dict) -> None:
        self.data = data

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self.data[key]


def _fake_user_info(name: str = "Alice", email: str | None = "alice@redhat.com") -> _FakeAsyncSlackResponse:
    profile: dict[str, Any] = {"display_name": name}
    if email is not None:
        profile["email"] = email
    return _FakeAsyncSlackResponse({"ok": True, "user": {"profile": profile, "real_name": name}})


class TestResolveDisplayNameAsyncSlackResponse:
    """Regression: users_info returns a non-dict AsyncSlackResponse in production."""

    @pytest.mark.asyncio
    async def test_resolves_and_caches_name_and_email_from_non_dict_response(self):
        sc, _ = _make_channel()
        resp = _fake_user_info("Alice Real", "alice@redhat.com")
        assert not isinstance(resp, dict)
        client = AsyncMock()
        client.users_info.return_value = resp

        name = await sc._resolve_display_name(client, "U_ALICE")

        assert name == "Alice Real"
        assert sc._get_cached_email("U_ALICE") == "alice@redhat.com"
        # Second call is served from cache -- no extra API round trip.
        assert await sc._resolve_display_name(client, "U_ALICE") == "Alice Real"
        client.users_info.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_gate_check_allows_maintainer_via_non_dict_response(self):
        """End-to-end of the prod bug: gate must see the email, not 'no_email'."""
        from src.slack_gate import SlackAccessGate

        sc, _ = _make_channel()
        sc._access_gate = SlackAccessGate([], {"alice@redhat.com"})
        client = AsyncMock()
        client.users_info.return_value = _fake_user_info("Alice", "alice@redhat.com")

        assert await sc._gate_check(client, "U_ALICE") is True

    @pytest.mark.asyncio
    async def test_lookup_exception_does_not_cache_empty_email(self):
        sc, _ = _make_channel()
        client = AsyncMock()
        client.users_info.side_effect = Exception("ratelimited")

        assert await sc._resolve_display_name(client, "U_X") == "U_X"
        assert sc._get_cached_email("U_X") is None
        assert "U_X" not in sc._user_name_cache

        # Recovery: next call retries and caches the real email.
        client.users_info.side_effect = None
        client.users_info.return_value = _fake_user_info("Xavier", "x@redhat.com")
        assert await sc._resolve_display_name(client, "U_X") == "Xavier"
        assert sc._get_cached_email("U_X") == "x@redhat.com"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("payload", [
        {"ok": False, "error": "user_not_found"},
        {"ok": True, "user": None},
        {"ok": True, "user": {}},
    ])
    async def test_missing_user_object_does_not_cache_empty_email(self, payload):
        sc, _ = _make_channel()
        client = AsyncMock()
        client.users_info.return_value = _FakeAsyncSlackResponse(payload)

        assert await sc._resolve_display_name(client, "U_Y") == "U_Y"
        assert sc._get_cached_email("U_Y") is None
        assert "U_Y" not in sc._user_name_cache

    @pytest.mark.asyncio
    async def test_profile_without_email_caches_empty_string(self):
        """A resolved profile that genuinely has no email IS cached as '' (checked, none)."""
        sc, _ = _make_channel()
        client = AsyncMock()
        client.users_info.return_value = _fake_user_info("Botty", None)

        assert await sc._resolve_display_name(client, "U_B") == "Botty"
        assert sc._get_cached_email("U_B") == ""


class TestApproveRejectRBAC:
    """RBAC for darwin_approve / darwin_reject (shared _authorize_plan_decision helper)."""

    MAINT = "maint@redhat.com"
    MEMBER = "member@redhat.com"
    OWNER = "owner@redhat.com"

    @staticmethod
    def _gate(maintainers: set[str], members: set[str]):
        from src.slack_gate import SlackAccessGate

        gate = SlackAccessGate(["g"], maintainers)
        gate._allowed_emails = frozenset(members)
        gate._healthy = True
        return gate

    @staticmethod
    def _body(eid: str, user: str = "U_USER") -> dict:
        return {
            "user": {"id": user},
            "channel": {"id": "C_CHAN"},
            "message": {"ts": "1700000000.123", "thread_ts": "1700000000.100"},
            "actions": [{"value": eid}],
        }

    async def _run(
        self,
        verb: str,
        *,
        email: str,
        created_by: str | None,
        status: str = "active",
        gate=None,
        auth: bool = True,
        approver_groups: frozenset = frozenset({"darwin-approvers"}),
        obs_groups: frozenset = frozenset(),
    ):
        from unittest.mock import patch

        sc, captured = _make_channel()
        sc._access_gate = gate
        eid = f"evt-rbac-{verb}"
        doc = _mock_event_doc(event_id=eid, status=status)
        doc.created_by_email = created_by
        sc._blackboard.get_event.return_value = doc
        client = AsyncMock()
        client.users_info.return_value = _fake_user_info("Some User", email)
        handler = captured[f"action:darwin_{verb}"]

        with patch("src.auth.DEX_ENABLED", auth), \
                patch("src.auth.TRUSTED_PROXY_ENABLED", False), \
                patch("src.auth.APPROVER_GROUPS", approver_groups), \
                patch("src.auth.OBS_ADMIN_GROUPS", obs_groups), \
                patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=(None, None))):
            await handler(AsyncMock(), self._body(eid), client)
        return sc, client, eid

    @staticmethod
    def _assert_allowed(sc, eid):
        sc._blackboard.append_turn.assert_called_once()
        sc._brain.enqueue_for_processing.assert_called_once_with(eid)

    @staticmethod
    def _assert_denied(sc, client, verb):
        sc._blackboard.append_turn.assert_not_called()
        sc._brain.enqueue_for_processing.assert_not_called()
        client.chat_postEphemeral.assert_called_once()
        assert f"not authorized to {verb}" in client.chat_postEphemeral.call_args.kwargs["text"]

    # -- gate / closed-event ------------------------------------------------

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_gate_denied_user_gets_access_denied(self, verb):
        gate = self._gate({self.MAINT}, set())
        sc, client, _ = await self._run(
            verb, email="stranger@redhat.com", created_by="stranger@redhat.com", gate=gate,
        )
        sc._blackboard.append_turn.assert_not_called()
        sc._brain.enqueue_for_processing.assert_not_called()
        sc._blackboard.get_event.assert_not_awaited()
        client.chat_postEphemeral.assert_called_once()
        assert "Access denied" in client.chat_postEphemeral.call_args.kwargs["text"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_closed_event_returns_early_silently(self, verb):
        sc, client, _ = await self._run(
            verb, email=self.OWNER, created_by=self.OWNER, status="closed",
        )
        sc._blackboard.append_turn.assert_not_called()
        sc._brain.enqueue_for_processing.assert_not_called()
        client.chat_postEphemeral.assert_not_called()

    # -- can_approve_event (no access gate) ---------------------------------

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_non_owner_denied_when_auth_enabled(self, verb):
        sc, client, _ = await self._run(verb, email="eve@redhat.com", created_by=self.OWNER)
        self._assert_denied(sc, client, verb)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_creator_allowed_when_auth_enabled(self, verb):
        sc, client, eid = await self._run(verb, email=self.OWNER, created_by=self.OWNER)
        self._assert_allowed(sc, eid)
        client.chat_postEphemeral.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_creator_match_is_case_insensitive(self, verb):
        sc, _, eid = await self._run(verb, email="Owner@RedHat.com", created_by=self.OWNER)
        self._assert_allowed(sc, eid)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_auth_disabled_is_open(self, verb):
        sc, _, eid = await self._run(verb, email="eve@redhat.com", created_by=self.OWNER, auth=False)
        self._assert_allowed(sc, eid)

    # -- access-gate maintainer -> roles path --------------------------------

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_maintainer_allowed_on_unowned_event(self, verb):
        gate = self._gate({self.MAINT}, {self.MEMBER})
        sc, client, eid = await self._run(verb, email=self.MAINT, created_by=None, gate=gate)
        self._assert_allowed(sc, eid)
        client.chat_postEphemeral.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_maintainer_allowed_via_obs_admin_groups_fallback(self, verb):
        gate = self._gate({self.MAINT}, set())
        sc, _, eid = await self._run(
            verb, email=self.MAINT, created_by=None, gate=gate,
            approver_groups=frozenset(), obs_groups=frozenset({"obs-admins"}),
        )
        self._assert_allowed(sc, eid)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_non_maintainer_denied_on_unowned_event(self, verb):
        gate = self._gate({self.MAINT}, {self.MEMBER})
        sc, client, _ = await self._run(verb, email=self.MEMBER, created_by=None, gate=gate)
        self._assert_denied(sc, client, verb)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_event_creator_allowed_through_gate(self, verb):
        gate = self._gate({self.MAINT}, {self.MEMBER})
        sc, _, eid = await self._run(verb, email=self.MEMBER, created_by=self.MEMBER, gate=gate)
        self._assert_allowed(sc, eid)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_fail_closed_when_no_approver_groups_configured(self, verb):
        """Both APPROVER_GROUPS and OBS_ADMIN_GROUPS unset: no synthesized role, maintainer denied."""
        gate = self._gate({self.MAINT}, set())
        sc, client, _ = await self._run(
            verb, email=self.MAINT, created_by=None, gate=gate,
            approver_groups=frozenset(), obs_groups=frozenset(),
        )
        self._assert_denied(sc, client, verb)

    @pytest.mark.asyncio
    async def test_maintainer_roles_empty_without_configured_groups(self):
        from unittest.mock import patch

        sc, _ = _make_channel()
        sc._access_gate = self._gate({self.MAINT}, set())
        with patch("src.auth.APPROVER_GROUPS", frozenset()), patch("src.auth.OBS_ADMIN_GROUPS", frozenset()):
            assert sc._maintainer_roles(self.MAINT) == []
        with patch("src.auth.APPROVER_GROUPS", frozenset({"darwin-approvers"})):
            assert sc._maintainer_roles(self.MAINT) == ["darwin-approvers"]
            assert sc._maintainer_roles(self.MEMBER) == []
            assert sc._maintainer_roles("") == []

    # -- log hygiene ---------------------------------------------------------

    @pytest.mark.asyncio
    @pytest.mark.parametrize("verb", ["approve", "reject"])
    async def test_forbidden_log_masks_email(self, verb, caplog):
        import logging

        with caplog.at_level(logging.WARNING, logger="darwin.slack"):
            await self._run(verb, email="eve@redhat.com", created_by=self.OWNER)
        text = caplog.text
        assert "forbidden" in text
        assert "eve@redhat.com" not in text
        assert "e***@redhat.com" in text


class TestCreatedByEmailPropagation:
    """created_by_email reaches create_event on every Slack creation path (non-dict users_info)."""

    @staticmethod
    def _client(email: str | None = "alice@redhat.com"):
        client = AsyncMock()
        client.users_info.return_value = _fake_user_info("Alice", email)
        client.chat_postMessage.return_value = {"ts": "1700000010.000001", "channel": "D_ALICE"}
        return client

    async def _fire(self, path: str, client) -> Any:
        sc, captured = _make_channel()
        sc._blackboard.get_event_by_slack_thread.return_value = None
        sc._blackboard.create_event.return_value = "evt-new-x"

        if path == "app_mention":
            await captured["event:app_mention"](
                {"channel": "C_INFRA", "user": "U_A", "text": "<@BOT> go", "ts": "1700000009.000001"},
                client,
            )
        elif path == "app_mention_followup":
            sc._blackboard.get_event_by_slack_thread.return_value = "evt-closed01"
            sc._blackboard.get_event.return_value = _mock_event_doc(event_id="evt-closed01", status="closed")
            await captured["event:app_mention"](
                {
                    "channel": "C_INFRA", "user": "U_A", "text": "<@BOT> more",
                    "ts": "1700000002.000001", "thread_ts": "1700000001.000001",
                },
                client,
            )
        elif path == "slash_command":
            await captured["command:/darwin"](
                AsyncMock(), {"text": "do it", "user_id": "U_A", "channel_id": "C_INFRA"},
                client, AsyncMock(),
            )
        elif path == "dm":
            await captured["event:message"](_dm_event(user="U_A", thread_ts=None), client)
        elif path == "home_modal":
            view = {"state": {"values": {"event_description": {"description_input": {"value": "x"}}}}}
            await captured["view:darwin_create_event_modal"](
                AsyncMock(), {"user": {"id": "U_A"}}, client, view,
            )
        else:  # pragma: no cover
            raise AssertionError(path)
        return sc

    PATHS = ["app_mention", "app_mention_followup", "slash_command", "dm", "home_modal"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("path", PATHS)
    async def test_email_propagates(self, path):
        sc = await self._fire(path, self._client("alice@redhat.com"))
        sc._blackboard.create_event.assert_called_once()
        assert sc._blackboard.create_event.call_args.kwargs["created_by_email"] == "alice@redhat.com"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("path", PATHS)
    async def test_missing_email_yields_none_not_empty_string(self, path):
        sc = await self._fire(path, self._client(None))
        sc._blackboard.create_event.assert_called_once()
        assert sc._blackboard.create_event.call_args.kwargs["created_by_email"] is None


class TestThinkingIndicatorLifecycle:
    @pytest.mark.asyncio
    async def test_transient_chat_update_error_keeps_thinking_msg(self):
        sc, _ = _make_channel()
        eid = "evt-think-1"
        sc._thinking_msg[eid] = ("C_TEAM", "1700.5")
        sc._app.client.chat_update.side_effect = Exception("timeout")
        turn = MagicMock()
        turn.waitingFor = "some_tool"
        doc = _mock_event_doc(event_id=eid)

        await sc._handle_tool_progress(turn, doc)

        assert sc._thinking_msg[eid] == ("C_TEAM", "1700.5")

    @pytest.mark.asyncio
    async def test_message_not_found_drops_thinking_msg(self):
        from slack_sdk.errors import SlackApiError

        sc, _ = _make_channel()
        eid = "evt-think-2"
        sc._thinking_msg[eid] = ("C_TEAM", "1700.5")
        sc._app.client.chat_update.side_effect = SlackApiError(
            "gone", {"ok": False, "error": "message_not_found"},
        )
        turn = MagicMock()
        turn.waitingFor = "some_tool"

        await sc._handle_tool_progress(turn, _mock_event_doc(event_id=eid))

        assert eid not in sc._thinking_msg

    @pytest.mark.asyncio
    async def test_clear_thinking_status_resets_last_tool_phrase(self):
        sc, _ = _make_channel()
        eid = "evt-think-3"
        sc._dm_context[eid] = {**_dm_ctx(), "_last_tool_phrase": "FRIDAY is working..."}

        await sc._clear_thinking_status(eid)

        assert "_last_tool_phrase" not in sc._dm_context[eid]
        sc._app.client.assistant_threads_setStatus.assert_awaited_once()


# ---------------------------------------------------------------------------
# Test: 4-Layer ATDD — Approval Binding Slack Blocks & Ephemeral Drift Freeze (T-5, T-6)
# ---------------------------------------------------------------------------


_SHA_1 = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"
_SHA_2 = "f0e1d2c3b4a5f0e1d2c3b4a5f0e1d2c3b4a5f0e1"


class _SlackApprovalBindingDSL:
    """Layer 2/3 DSL + protocol driver for Slack approval binding and drift freeze."""

    def __init__(self) -> None:
        self.sc, self.captured = _make_channel()
        self.sc._brain.complete_approval_resume = AsyncMock()
        self.sc._brain.enqueue_for_processing = MagicMock()
        self.client = AsyncMock()
        self.client.users_info.return_value = _fake_user_info("Alice", "alice@redhat.com")

    @staticmethod
    def build_bound_turn(
        *,
        platform: str = "github",
        repo: str = "org/repo",
        mr_id: str = "42",
        target_url: str = "https://github.com/org/repo/pull/42",
        sha: str = _SHA_1,
        approval_id: str = "apv-1",
        resolution: Any = None,
    ):
        from src.models import ApprovalOption, ConversationTurn

        return ConversationTurn(
            turn=1,
            actor="brain",
            action="request_approval",
            plan="Merge release PR after green CI.",
            pendingApproval=resolution is None,
            approval_id=approval_id,
            approval_options=[
                ApprovalOption(id="opt_approve", label="Approve Merge", effect="approve"),
                ApprovalOption(id="opt_reject", label="Reject", effect="reject"),
            ],
            approval_binding={
                "category": "git_merge",
                "binding_status": "bound",
                "vcs": {
                    "platform": platform,
                    "repo": repo,
                    "mr_id": mr_id,
                    "target_url": target_url,
                    "sha": sha,
                },
            },
            approval_resolution=resolution,
        )

    @staticmethod
    def build_parked_merge_event(
        *,
        event_id: str = "evt-drift-1",
        approval_id: str = "apv-1",
        requested_sha: str = _SHA_1,
        target_url: str = "https://github.com/org/repo/pull/42",
        target_repo: str = "org/repo",
        target_mr_id: str = "42",
    ):
        from src.models import (
            ApprovalOption,
            ConversationTurn,
            EventDocument,
            EventEvidence,
            EventInput,
            EventStatus,
            PendingApproval,
        )

        opts = [
            ApprovalOption(id="opt_approve", label="Approve Merge", effect="approve"),
            ApprovalOption(id="opt_reject", label="Reject", effect="reject"),
        ]
        req_turn = ConversationTurn(
            turn=1,
            actor="brain",
            action="request_approval",
            plan="Merge PR #42 after green CI.",
            pendingApproval=True,
            approval_id=approval_id,
            approval_options=opts,
            approval_binding={
                "category": "git_merge",
                "binding_status": "bound",
                "vcs": {
                    "platform": "github",
                    "repo": target_repo,
                    "mr_id": target_mr_id,
                    "target_url": target_url,
                    "sha": requested_sha,
                },
            },
        )
        return EventDocument(
            id=event_id,
            source="slack",
            status=EventStatus.WAITING_APPROVAL,
            service="general",
            created_by_email="alice@redhat.com",
            event=EventInput(
                reason="Merge PR #42",
                evidence=EventEvidence(display_text="Chat merge request", source_type="slack"),
            ),
            conversation=[req_turn],
            approval_requested_sha=requested_sha,
            pending_approval=PendingApproval(
                approval_id=approval_id,
                summary="Merge PR #42",
                options=opts,
                requested_sha=requested_sha,
                category="git_merge",
                target_url=target_url,
                target_platform="github",
                target_repo=target_repo,
                target_mr_id=target_mr_id,
            ),
        )

    def wire_stateful_blackboard(self, event_doc: Any) -> AsyncMock:
        from src.models import ApprovalCommitResult, EventStatus

        async def _get_event(eid: str):
            return event_doc if eid == event_doc.id else None

        async def _resolve(
            *,
            event_id: str,
            approval_id: str = "",
            effect: str = "approve",
            expected_sha: str | None = None,
            user_turn: Any = None,
            resolution: Any = None,
            approved_by: str | None = None,
            approved_mr_id: str | None = None,
            approved_mr_sha: str | None = None,
        ):
            if event_doc.status != EventStatus.WAITING_APPROVAL:
                return ApprovalCommitResult(code="not_waiting", event_doc=event_doc)
            req_turn = next(
                (t for t in reversed(event_doc.conversation) if getattr(t, "pendingApproval", False)),
                None,
            )
            req_apv = getattr(req_turn, "approval_id", None) if req_turn else None
            if approval_id and req_apv and approval_id != req_apv:
                return ApprovalCommitResult(code="stale_approval", event_doc=event_doc)
            if req_turn is not None:
                req_turn.pendingApproval = False
                req_turn.approval_resolution = resolution
            event_doc.status = EventStatus.ACTIVE
            event_doc.pending_approval = None
            event_doc.approval_requested_sha = None
            event_doc.approved_by = approved_by
            event_doc.approved_mr_id = approved_mr_id
            event_doc.approved_mr_sha = approved_mr_sha
            if user_turn is not None:
                event_doc.conversation.append(user_turn)
            return ApprovalCommitResult(
                code="ok", request_turn=req_turn, user_turn=user_turn, event_doc=event_doc,
            )

        self.sc._blackboard.get_event = AsyncMock(side_effect=_get_event)
        resolve_mock = AsyncMock(side_effect=_resolve)
        self.sc._blackboard.resolve_approval_decision = resolve_mock
        return resolve_mock

    @staticmethod
    def context_texts(blocks: list[dict[str, Any]]) -> list[str]:
        texts: list[str] = []
        for blk in blocks:
            if blk.get("type") == "context":
                for el in blk.get("elements", []):
                    if isinstance(el, dict) and isinstance(el.get("text"), str):
                        texts.append(el["text"])
        return texts


class TestApprovalBindingSlackBlocks:
    """T-5/T-6 Slack Block Kit binding context for active and frozen approval cards."""

    @pytest.mark.parametrize(
        "platform,repo,mr_id,url,expected_label",
        [
            ("github", "org/repo", "42", "https://github.com/org/repo/pull/42", "org/repo #42"),
            (
                "gitlab",
                "group/repo",
                "17",
                "https://gitlab.example.com/group/repo/-/merge_requests/17",
                "group/repo !17",
            ),
        ],
    )
    def test_active_card_renders_clickable_target_and_short_sha_pill_when_bound(
        self, platform: str, repo: str, mr_id: str, url: str, expected_label: str,
    ):
        """Given a bound merge request/PR approval turn
        When build_approval_blocks renders the active card
        Then a context block displays a clickable PR/MR link and short SHA pill."""
        from src.channels.approval_blocks import build_approval_blocks

        turn = _SlackApprovalBindingDSL.build_bound_turn(
            platform=platform, repo=repo, mr_id=mr_id, target_url=url, sha=_SHA_1,
        )
        blocks = build_approval_blocks(turn, "evt-bind-1")
        ctx_texts = _SlackApprovalBindingDSL.context_texts(blocks)

        assert ctx_texts, "Expected at least one Slack context block for bound approval"
        joined = " ".join(ctx_texts)
        assert f"<{url}|{expected_label}>" in joined
        assert _SHA_1[:7] in joined
        assert _SHA_1 not in joined

    def test_frozen_card_renders_clickable_target_and_short_sha_pill_when_bound(self):
        """Given a resolved merge approval with bound target and approved SHA
        When format_frozen_approval_blocks and build_approval_blocks render the frozen card
        Then both include a context block with clickable PR link and short SHA pill."""
        from src.channels.approval_blocks import build_approval_blocks, format_frozen_approval_blocks
        from src.models import ApprovalResolution

        url = "https://github.com/org/repo/pull/42"
        res = ApprovalResolution(
            approval_id="apv-1",
            outcome="option",
            option_id="opt_approve",
            option_label="Approve Merge",
            effect="approve",
            resolved_by="Alice",
            resolved_at=1700000000.0,
            approved_mr_id="42",
            approved_mr_sha=_SHA_2,
            target_url=url,
            target_repo="org/repo",
            category="git_merge",
        )

        frozen_direct = format_frozen_approval_blocks("Merge PR #42", [], res)
        direct_ctx = " ".join(_SlackApprovalBindingDSL.context_texts(frozen_direct))
        assert f"<{url}|org/repo #42>" in direct_ctx
        assert _SHA_2[:7] in direct_ctx
        assert _SHA_2 not in direct_ctx

        turn = _SlackApprovalBindingDSL.build_bound_turn(
            target_url=url, sha=_SHA_2, resolution=res,
        )
        frozen_via_build = build_approval_blocks(turn, "evt-bind-2")
        build_ctx = " ".join(_SlackApprovalBindingDSL.context_texts(frozen_via_build))
        assert f"<{url}|org/repo #42>" in build_ctx
        assert _SHA_2[:7] in build_ctx

    def test_unbound_merge_risk_renders_warning_lane_assist_context_block(self):
        """Given a git_merge approval with binding_status == 'unbound_merge_risk'
        When build_approval_blocks renders the card
        Then a context block renders a :warning: unbound-merge lane-assist notice."""
        from src.channels.approval_blocks import build_approval_blocks

        turn = _SlackApprovalBindingDSL.build_bound_turn()
        turn.approval_binding = {
            "category": "git_merge",
            "binding_status": "unbound_merge_risk",
            "vcs": None,
        }
        blocks = build_approval_blocks(turn, "evt-unbound-1")
        ctx_texts = _SlackApprovalBindingDSL.context_texts(blocks)

        assert ctx_texts, "Expected :warning: context block for unbound_merge_risk"
        joined = " ".join(ctx_texts).lower()
        assert ":warning:" in joined
        assert "unbound" in joined or "head sha" in joined or "target" in joined

    def test_not_applicable_binding_stays_silent_with_binding_module(self):
        """Given a non-merge operational approval with binding_status == 'not_applicable'
        When approval_binding_blocks and approval_blocks render active and frozen cards
        Then no binding or warning context block is emitted."""
        import importlib
        from src.channels.approval_blocks import build_approval_blocks, format_frozen_approval_blocks
        from src.models import ApprovalResolution

        mod = importlib.import_module("src.channels.approval_binding_blocks")
        assert mod is not None

        turn = _SlackApprovalBindingDSL.build_bound_turn()
        turn.approval_binding = {
            "category": "operational",
            "binding_status": "not_applicable",
            "vcs": None,
        }
        active_blocks = build_approval_blocks(turn, "evt-ops-1")
        assert _SlackApprovalBindingDSL.context_texts(active_blocks) == []

        res = ApprovalResolution(
            approval_id="apv-ops",
            outcome="option",
            option_id="opt_approve",
            option_label="Restart Pod",
            effect="approve",
            resolved_by="Alice",
            resolved_at=1700000000.0,
            category="operational",
        )
        frozen_blocks = format_frozen_approval_blocks("Restart deployment", [], res)
        assert _SlackApprovalBindingDSL.context_texts(frozen_blocks) == []


class TestSlackEphemeralDriftFreezeAndIdempotency:
    """T-6 Slack ephemeral drift-retry message_ts freeze and duplicate/stale click idempotency."""

    @pytest.mark.asyncio
    async def test_ephemeral_drift_button_embeds_original_message_ts(self):
        """Given a parked merge approval whose remote PR HEAD drifted to _SHA_2
        When the user submits approval on the original thread card (ts=1700000001.000001)
        Then the ephemeral darwin_approve_sha button payload embeds 'm': '1700000001.000001'."""
        import json
        from unittest.mock import patch

        dsl = _SlackApprovalBindingDSL()
        event_doc = dsl.build_parked_merge_event(event_id="evt-drift-1", approval_id="apv-drift-1")
        dsl.wire_stateful_blackboard(event_doc)
        handle_submit = dsl.captured["action:darwin_approval_submit"]

        card_ts = "1700000001.000001"
        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "message": {"ts": card_ts, "thread_ts": card_ts},
            "actions": [{"action_id": "darwin_approval_submit", "value": "evt-drift-1|apv-drift-1"}],
            "state": {
                "values": {
                    "blk": {
                        "darwin_approval_radio": {
                            "selected_option": {"value": "opt_approve"},
                        }
                    }
                }
            },
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("42", _SHA_2))),
        ):
            await handle_submit(AsyncMock(), body, dsl.client)

        dsl.client.chat_postEphemeral.assert_awaited_once()
        eph_blocks = dsl.client.chat_postEphemeral.call_args.kwargs["blocks"]
        btn = next(
            el
            for blk in eph_blocks
            if blk.get("type") == "actions"
            for el in blk.get("elements", [])
            if el.get("action_id") == "darwin_approve_sha"
        )
        payload = json.loads(btn["value"])
        assert payload["e"] == "evt-drift-1"
        assert payload["a"] == "apv-drift-1"
        assert payload["o"] == "opt_approve"
        assert payload["s"] == _SHA_2
        assert payload["m"] == card_ts

    @pytest.mark.asyncio
    async def test_handle_approve_sha_from_ephemeral_freezes_original_thread_card(self):
        """Given an ephemeral darwin_approve_sha click whose container.message_ts differs from 'm'
        When handle_approve_sha confirms the drifted SHA
        Then chat_update freezes the original thread card ts=='m' with bound PR/SHA context."""
        import json
        from unittest.mock import patch

        dsl = _SlackApprovalBindingDSL()
        event_doc = dsl.build_parked_merge_event(event_id="evt-drift-2", approval_id="apv-drift-2")
        resolve_mock = dsl.wire_stateful_blackboard(event_doc)
        handle_approve_sha = dsl.captured["action:darwin_approve_sha"]

        orig_card_ts = "1700000001.000001"
        eph_container_ts = "1700000099.999999"
        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "container": {
                "type": "message",
                "message_ts": eph_container_ts,
                "thread_ts": orig_card_ts,
                "is_ephemeral": True,
            },
            "actions": [
                {
                    "action_id": "darwin_approve_sha",
                    "value": json.dumps({
                        "e": "evt-drift-2",
                        "a": "apv-drift-2",
                        "o": "opt_approve",
                        "s": _SHA_2,
                        "m": orig_card_ts,
                    }),
                }
            ],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("42", _SHA_2))),
        ):
            await handle_approve_sha(AsyncMock(), body, dsl.client)

        resolve_mock.assert_awaited_once()
        dsl.client.chat_update.assert_awaited_once()
        upd_kwargs = dsl.client.chat_update.call_args.kwargs
        assert upd_kwargs["channel"] == "C_INFRA"
        assert upd_kwargs["ts"] == orig_card_ts
        assert upd_kwargs["ts"] != eph_container_ts
        ctx_joined = " ".join(_SlackApprovalBindingDSL.context_texts(upd_kwargs["blocks"]))
        assert "<https://github.com/org/repo/pull/42|org/repo #42>" in ctx_joined
        assert _SHA_2[:7] in ctx_joined

    @pytest.mark.asyncio
    async def test_duplicate_and_stale_approve_sha_clicks_are_idempotent(self):
        """Given duplicate clicks on an already-resolved card or stale clicks with an old approval_id
        When handle_approve_sha executes
        Then only the first valid click resolves and freezes the original card; subsequent/stale clicks do not double-resolve or corrupt the frozen card."""
        import json
        from unittest.mock import patch

        dsl = _SlackApprovalBindingDSL()
        event_doc = dsl.build_parked_merge_event(event_id="evt-drift-3", approval_id="apv-3")
        resolve_mock = dsl.wire_stateful_blackboard(event_doc)
        handle_approve_sha = dsl.captured["action:darwin_approve_sha"]

        orig_card_ts = "1700000001.000001"
        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "container": {
                "type": "message",
                "message_ts": "1700000099.999999",
                "thread_ts": orig_card_ts,
                "is_ephemeral": True,
            },
            "actions": [
                {
                    "action_id": "darwin_approve_sha",
                    "value": json.dumps({
                        "e": "evt-drift-3",
                        "a": "apv-3",
                        "o": "opt_approve",
                        "s": _SHA_2,
                        "m": orig_card_ts,
                    }),
                }
            ],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("42", _SHA_2))),
        ):
            await handle_approve_sha(AsyncMock(), body, dsl.client)
            await handle_approve_sha(AsyncMock(), body, dsl.client)

        assert resolve_mock.await_count == 1
        dsl.sc._brain.complete_approval_resume.assert_awaited_once()
        dsl.client.chat_update.assert_awaited_once()
        assert dsl.client.chat_update.call_args.kwargs["ts"] == orig_card_ts
        dsl.client.chat_postEphemeral.assert_awaited_once()

        # Stale approval_id click against a newly parked approval_id must also refuse cleanly
        dsl2 = _SlackApprovalBindingDSL()
        fresh_event = dsl2.build_parked_merge_event(event_id="evt-drift-4", approval_id="apv-new")
        stale_resolve_mock = dsl2.wire_stateful_blackboard(fresh_event)
        stale_handler = dsl2.captured["action:darwin_approve_sha"]
        stale_body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "container": {
                "type": "message",
                "message_ts": "1700000099.999999",
                "thread_ts": orig_card_ts,
                "is_ephemeral": True,
            },
            "actions": [
                {
                    "action_id": "darwin_approve_sha",
                    "value": json.dumps({
                        "e": "evt-drift-4",
                        "a": "apv-old",
                        "o": "opt_approve",
                        "s": _SHA_2,
                        "m": orig_card_ts,
                    }),
                }
            ],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("42", _SHA_2))),
        ):
            await stale_handler(AsyncMock(), stale_body, dsl2.client)

        stale_resolve_mock.assert_not_awaited()
        dsl2.sc._brain.complete_approval_resume.assert_not_awaited()
        dsl2.client.chat_update.assert_not_awaited()
        dsl2.client.chat_postEphemeral.assert_awaited_once()


# =============================================================================
# Review-Fix Red-First ATDD Regressions (R2-1, C7-1, C2-1, C2-2, C1-6)
# =============================================================================


class TestSlackApprovalReviewRegressions:
    """Red-First ATDD regressions for R2-1, C7-1, C2-1, C2-2, and C1-6."""

    @staticmethod
    def _build_legacy_event_doc(
        *,
        event_id: str = "evt-slk-reg",
        status: str = "waiting_approval",
        approved_by: str | None = None,
        approved_mr_id: str | None = None,
        approved_mr_sha: str | None = None,
        approval_requested_sha: str | None = None,
        approved_category: str | None = None,
        github_context: dict | None = None,
    ):
        from src.models import EventDocument, EventEvidence, EventInput, EventStatus

        return EventDocument(
            id=event_id,
            source="slack",
            status=EventStatus(status),
            service="general",
            created_by_email="alice@redhat.com",
            event=EventInput(
                reason="approval regression",
                evidence=EventEvidence(
                    display_text="slack",
                    source_type="slack",
                    github_context=github_context,
                ),
            ),
            approved_by=approved_by,
            approved_mr_id=approved_mr_id,
            approved_mr_sha=approved_mr_sha,
            approval_requested_sha=approval_requested_sha,
            approved_category=approved_category,
            pending_approval=None,
        )

    @pytest.mark.asyncio
    async def test_r2_1_duplicate_ephemeral_approve_sha_json_with_cleared_pending_routes_to_process_decision(self):
        """R2-1: Duplicate click on ephemeral darwin_approve_sha JSON button
        {"e": event_id, "s": SHA_2, "a": "apv-1", "o": "", "m": "1700.0001"} when pending_approval
        is already None routes through _process_decision (not_waiting), NOT _complete_slack_approve."""
        import json
        from unittest.mock import patch

        dsl = _SlackApprovalBindingDSL()
        resolved_doc = self._build_legacy_event_doc(
            event_id="evt-r2-1",
            status="active",
            approved_by="alice@redhat.com",
            approved_mr_id="42",
            approved_mr_sha=_SHA_2,
            approved_category="git_merge",
        )
        dsl.sc._blackboard.get_event = AsyncMock(return_value=resolved_doc)
        dsl.sc._blackboard.stamp_event = AsyncMock(return_value=True)
        dsl.sc._blackboard.append_turn = AsyncMock(return_value=1)
        handle_approve_sha = dsl.captured["action:darwin_approve_sha"]

        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "container": {
                "type": "message",
                "message_ts": "1700.9999",
                "thread_ts": "1700.0001",
                "is_ephemeral": True,
            },
            "actions": [
                {
                    "action_id": "darwin_approve_sha",
                    "value": json.dumps({
                        "e": "evt-r2-1",
                        "s": _SHA_2,
                        "a": "apv-1",
                        "o": "",
                        "m": "1700.0001",
                    }),
                }
            ],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("42", _SHA_2))),
        ):
            await handle_approve_sha(AsyncMock(), body, dsl.client)

        dsl.sc._blackboard.stamp_event.assert_not_awaited()
        dsl.client.chat_postMessage.assert_not_awaited()
        dsl.client.chat_postEphemeral.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("approved_by", ["alice@redhat.com", None])
    async def test_c7_1_legacy_darwin_reject_clears_approved_category(self, approved_by):
        """C7-1: Legacy darwin_reject clears approved_category=None even when only approved_category is non-None."""
        from unittest.mock import patch

        dsl = _SlackApprovalBindingDSL()
        event_doc = self._build_legacy_event_doc(
            event_id="evt-c7-1-slk",
            status="waiting_approval",
            approved_by=approved_by,
            approved_mr_id=None,
            approved_mr_sha=None,
            approval_requested_sha=None,
            approved_category="operational",
        )
        dsl.sc._blackboard.get_event = AsyncMock(return_value=event_doc)
        dsl.sc._blackboard.stamp_event = AsyncMock(return_value=True)
        dsl.sc._blackboard.append_turn = AsyncMock(return_value=1)
        handle_reject = dsl.captured["action:darwin_reject"]

        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "message": {"ts": "1700000001.000001"},
            "actions": [{"value": "evt-c7-1-slk"}],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
        ):
            await handle_reject(AsyncMock(), body, dsl.client)

        dsl.sc._blackboard.stamp_event.assert_awaited_once_with(
            "evt-c7-1-slk",
            approved_by=None,
            approved_mr_id=None,
            approved_mr_sha=None,
            approval_requested_sha=None,
            approved_category=None,
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "live_result,expected_category",
        [
            (("42", _SHA_1), "git_merge"),
            ((None, None), None),
        ],
    )
    async def test_c2_1_c2_2_legacy_complete_slack_approve_stamps_approved_category(
        self, live_result, expected_category
    ):
        """C2-1/C2-2: Legacy _complete_slack_approve stamps approved_category='git_merge' when mr_sha
        is non-empty and approved_category=None when mr_sha is None."""
        from unittest.mock import patch
        from src.models import EventStatus

        dsl = _SlackApprovalBindingDSL()
        gh_ctx = {"owner": "org", "repo": "repo", "pr_number": 42} if live_result[1] else None
        event_doc = self._build_legacy_event_doc(
            event_id="evt-c2-slk",
            status=EventStatus.WAITING_APPROVAL,
            approved_category="operational",
            github_context=gh_ctx,
        )
        dsl.sc._blackboard.get_event = AsyncMock(return_value=event_doc)
        dsl.sc._blackboard.stamp_event = AsyncMock(return_value=True)
        dsl.sc._blackboard.append_turn = AsyncMock(return_value=1)

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=live_result)),
        ):
            await dsl.sc._complete_slack_approve(
                dsl.client,
                event_id="evt-c2-slk",
                user="U_ALICE",
                channel="C_INFRA",
                thread_ts="1700.0001",
            )

        dsl.sc._blackboard.stamp_event.assert_awaited_once()
        stamp_kwargs = dsl.sc._blackboard.stamp_event.call_args.kwargs
        assert "approved_category" in stamp_kwargs
        assert stamp_kwargs["approved_category"] == expected_category

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ["legacy_stamped_active", "resolved_turn_active"])
    async def test_slack_repeat_approve_on_active_already_resolved_event_rejected(self, case):
        """Given an ACTIVE event with pending_approval=None that was already resolved
        When Slack darwin_approve / _complete_slack_approve is invoked
        Then it posts an ephemeral warning and never calls stamp_event, append_turn, or enqueue_for_processing."""
        from unittest.mock import patch
        from src.models import ApprovalResolution, ConversationTurn, EventStatus

        dsl = _SlackApprovalBindingDSL()
        if case == "legacy_stamped_active":
            event_doc = self._build_legacy_event_doc(
                event_id=f"evt-slk-rep-{case}",
                status=EventStatus.ACTIVE,
                approved_by="alice@redhat.com",
                approved_category="operational",
            )
        else:
            event_doc = self._build_legacy_event_doc(
                event_id=f"evt-slk-rep-{case}",
                status=EventStatus.ACTIVE,
            )
            event_doc.conversation = [
                ConversationTurn(
                    turn=1,
                    actor="brain",
                    action="request_approval",
                    pendingApproval=False,
                    approval_id="apv-prev",
                    approval_resolution=ApprovalResolution(
                        approval_id="apv-prev",
                        outcome="option",
                        option_id="opt_approve",
                        option_label="Approve",
                        effect="approve",
                        resolved_by="alice@redhat.com",
                        resolved_at=1700000000.0,
                        category="operational",
                    ),
                )
            ]

        dsl.sc._blackboard.get_event = AsyncMock(return_value=event_doc)
        dsl.sc._blackboard.stamp_event = AsyncMock(return_value=True)
        dsl.sc._blackboard.append_turn = AsyncMock(return_value=1)
        handle_approve = dsl.captured["action:darwin_approve"]

        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "message": {"ts": "1700000001.000001"},
            "actions": [{"value": event_doc.id}],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=(None, None))),
        ):
            await handle_approve(AsyncMock(), body, dsl.client)

        dsl.client.chat_postEphemeral.assert_awaited_once()
        dsl.sc._blackboard.stamp_event.assert_not_awaited()
        dsl.sc._blackboard.append_turn.assert_not_awaited()
        dsl.sc._brain.enqueue_for_processing.assert_not_called()

    def test_c1_6_approval_binding_blocks_unreachable_safe_url_and_frozen_fallbacks(self):
        """C1-6: Unit tests for approval_binding_blocks: target_unreachable block,
        _safe_url rejecting javascript:/</|, and build_frozen_binding_context_blocks fallbacks."""
        from src.channels.approval_binding_blocks import (
            _safe_url,
            build_binding_context_blocks,
            build_frozen_binding_context_blocks,
        )
        from src.models import ApprovalResolution

        unreachable_blocks = build_binding_context_blocks({
            "category": "git_merge",
            "binding_status": "target_unreachable",
            "vcs": None,
        })
        assert len(unreachable_blocks) == 1
        assert "unreachable" in unreachable_blocks[0]["elements"][0]["text"].lower()

        for bad_url in (
            "javascript:alert(1)",
            "https://github.com/org/repo/pull/1<bad",
            "https://github.com/org/repo/pull/1|bad",
            "https://github.com/org/repo/pull/1>bad",
            "https://github.com/org/repo/pull/1 bad",
            123,
        ):
            assert _safe_url(bad_url) is None
        assert _safe_url("https://github.com/org/repo/pull/42") == "https://github.com/org/repo/pull/42"

        unbound_res = ApprovalResolution(
            approval_id="apv-unb",
            outcome="option",
            option_id="o1",
            option_label="Approve",
            effect="approve",
            resolved_by="Alice",
            resolved_at=1700000000.0,
            category="git_merge",
        )
        unbound_frozen = build_frozen_binding_context_blocks(unbound_res, binding=None)
        assert len(unbound_frozen) == 1
        assert ":warning:" in unbound_frozen[0]["elements"][0]["text"]

        fallback_binding = {
            "category": "git_merge",
            "binding_status": "bound",
            "vcs": {
                "platform": "github",
                "repo": "org/repo",
                "mr_id": "42",
                "target_url": "https://github.com/org/repo/pull/42",
                "sha": _SHA_1,
            },
        }
        bound_fallback = build_frozen_binding_context_blocks(unbound_res, binding=fallback_binding)
        assert len(bound_fallback) == 1
        assert "<https://github.com/org/repo/pull/42|org/repo #42>" in bound_fallback[0]["elements"][0]["text"]
        assert _SHA_1[:7] in bound_fallback[0]["elements"][0]["text"]

    @pytest.mark.asyncio
    async def test_c1_6_ephemeral_approve_sha_omitting_m_does_not_update_ephemeral_container(self):
        """C1-6: handle_approve_sha with container={'is_ephemeral': True} omitting 'm' resolves
        the approval without calling chat_update on the ephemeral container."""
        import json
        from unittest.mock import patch

        dsl = _SlackApprovalBindingDSL()
        event_doc = dsl.build_parked_merge_event(event_id="evt-c1-6-nom", approval_id="apv-nom")
        resolve_mock = dsl.wire_stateful_blackboard(event_doc)
        handle_approve_sha = dsl.captured["action:darwin_approve_sha"]

        body = {
            "user": {"id": "U_ALICE"},
            "channel": {"id": "C_INFRA"},
            "container": {
                "type": "message",
                "message_ts": "1700000099.999999",
                "thread_ts": "1700000001.000001",
                "is_ephemeral": True,
            },
            "actions": [
                {
                    "action_id": "darwin_approve_sha",
                    "value": json.dumps({
                        "e": "evt-c1-6-nom",
                        "a": "apv-nom",
                        "o": "opt_approve",
                        "s": _SHA_2,
                    }),
                }
            ],
        }

        with (
            patch("src.channels.slack.is_tenancy_enforced", return_value=False),
            patch("src.auth.DEX_ENABLED", False),
            patch("src.auth.TRUSTED_PROXY_ENABLED", False),
            patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("42", _SHA_2))),
        ):
            await handle_approve_sha(AsyncMock(), body, dsl.client)

        resolve_mock.assert_awaited_once()
        dsl.client.chat_update.assert_not_awaited()
