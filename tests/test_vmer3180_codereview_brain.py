# tests/test_vmer3180_codereview_brain.py
"""VMER-3180 codereview regression tests for brain.py and tool_gates.py."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agents.brain import Brain
from src.agents.dispatch import RETRYABLE_SENTINEL
from src.agents.tool_gates import (
    GateContext,
    INFRA_DEFER_MARKER,
    NON_AGENT_ACTORS,
    _msg_domain_complex,
    _pred_domain_complex,
    build_gate_context,
)
from src.models import (
    ConversationTurn,
    EventDocument,
    EventEvidence,
    EventInput,
    EventStatus,
    EventType,
    MessageStatus,
)


def _make_event(
    event_id: str = "evt-cr-1",
    *,
    status: EventStatus = EventStatus.DEFERRED,
    conversation: list[ConversationTurn] | None = None,
    brain_phase: str = "verify",
) -> EventDocument:
    evidence = EventEvidence(
        display_text="test",
        source_type="aligner",
        domain="complicated",
        severity="error",
    )
    return EventDocument(
        id=event_id,
        source="aligner",
        type=EventType.ALIGNER_OBSERVATION,
        service="svc-a",
        status=status,
        brain_phase=brain_phase,
        event=EventInput(reason="test", evidence=evidence, timeDate="2026-01-01T00:00:00Z"),
        conversation=conversation or [],
    )


def _make_brain(event: EventDocument) -> tuple[Brain, MagicMock]:
    bb = MagicMock()
    bb.EVENT_PREFIX = "darwin:event:"
    bb.get_event = AsyncMock(side_effect=lambda _eid: event)
    bb.append_turn = AsyncMock(return_value=1)
    bb.mark_turn_status = AsyncMock()
    bb.stamp_event = AsyncMock()
    bb.record_event = AsyncMock()
    bb.mark_turns_evaluated = AsyncMock()
    bb.mark_turns_processed = AsyncMock()
    bb.mark_turns_status = AsyncMock()
    bb.redis = MagicMock()
    bb.redis.get = AsyncMock(return_value=None)
    bb.redis.delete = AsyncMock(return_value=1)

    async def _transition(_eid: str, expected: str, target: EventStatus) -> bool:
        if event.status.value == expected:
            event.status = target
            return True
        return False

    bb.transition_event_status = AsyncMock(side_effect=_transition)

    brain = Brain(blackboard=bb, agents={})
    brain._ws_mode = "legacy"
    brain._broadcast = AsyncMock()
    brain._broadcast_status_update = AsyncMock()
    brain._append_and_broadcast = AsyncMock(return_value=1)
    brain._next_turn_number = AsyncMock(return_value=2)
    brain._is_event_closed = AsyncMock(return_value=False)
    brain._scheduler = MagicMock()
    brain._scheduler.enqueue = MagicMock()
    brain._state_watcher = MagicMock()
    brain._defer_wake_events = {event.id}
    return brain, bb


def _turn(
    turn: int,
    actor: str,
    action: str,
    *,
    thoughts: str | None = None,
    waiting_for: str | None = None,
    status: MessageStatus = MessageStatus.EVALUATED,
) -> ConversationTurn:
    return ConversationTurn(
        turn=turn,
        actor=actor,
        action=action,
        thoughts=thoughts,
        waitingFor=waiting_for,
        status=status,
        timestamp=time.time(),
    )


class TestClearDeferredHardening:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("post_cas_status", [EventStatus.DEFERRED, EventStatus.CLOSED])
    async def test_toctou_status_change_after_cas_skips_side_effects(self, post_cas_status):
        event = _make_event("evt-toctou", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        after_cas = _make_event("evt-toctou", status=post_cas_status)
        bb.get_event = AsyncMock(side_effect=[event, after_cas])

        cleared = await brain._clear_deferred_on_agent_completion("evt-toctou")

        assert cleared is True
        bb.transition_event_status.assert_awaited_once_with("evt-toctou", "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_not_awaited()
        brain._state_watcher.cancel.assert_not_called()
        brain._broadcast.assert_not_awaited()
        assert "evt-toctou" not in brain._defer_wake_events

    @pytest.mark.asyncio
    async def test_side_effect_failures_are_isolated_and_do_not_leak_raw_exception(self, caplog):
        event = _make_event("evt-iso", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        secret_msg = "secret-redis-password-123"
        bb.redis.delete = AsyncMock(side_effect=RuntimeError(secret_msg))

        with caplog.at_level("WARNING"):
            cleared = await brain._clear_deferred_on_agent_completion("evt-iso")

        assert cleared is True
        brain._state_watcher.cancel.assert_called_once_with("evt-iso")
        brain._broadcast.assert_awaited_once_with({
            "type": "event_status_changed",
            "event_id": "evt-iso",
            "status": EventStatus.ACTIVE.value,
        })
        warnings = [r.message for r in caplog.records if r.levelname == "WARNING"]
        assert any("RuntimeError" in msg and "evt-iso" in msg for msg in warnings)
        assert all(secret_msg not in msg for msg in warnings)


class TestDeferRefillExclusions:
    @staticmethod
    def _build_ctx(turns: list[ConversationTurn]) -> GateContext:
        event = SimpleNamespace(
            source="aligner",
            conversation=turns,
            event=None,
            unread_notes=0,
        )
        return build_gate_context(event=event, brain_phase="verify", context_flags={})

    @pytest.mark.parametrize(
        "thoughts,expected_refills",
        [
            (f"Deferring event for 120s: {INFRA_DEFER_MARKER} retry backoff", 0),
            (f"{INFRA_DEFER_MARKER} manual infra defer", 0),
            ("Deferring event for 30s: quick retry", 0),
            ("Deferring event for 60s: waiting on CI", 1),
            ("Deferring event for 120s: waiting on MR checks", 1),
            ("wait for CI", 1),
        ],
    )
    def test_defer_refill_filtering(self, thoughts, expected_refills):
        turns = [
            _turn(1, "brain", "phase", waiting_for="refresh_gitlab_context"),
            _turn(2, "brain", "defer", thoughts=thoughts),
        ]
        ctx = self._build_ctx(turns)
        assert ctx.defer_refills == expected_refills
        assert ctx.refresh_budget == 4 + expected_refills

    def test_fourteen_refresh_and_qualifying_defer_cycles_leave_budget_five(self):
        turns: list[ConversationTurn] = []
        seq = 1
        for i in range(14):
            turns.append(_turn(seq, "brain", "phase", waiting_for="refresh_gitlab_context"))
            seq += 1
            turns.append(_turn(seq, "brain", "defer", thoughts=f"Deferring event for 60s: cycle {i}"))
            seq += 1

        ctx = self._build_ctx(turns)
        assert ctx.refresh_count == 14
        assert ctx.defer_refills == 14
        assert ctx.refresh_budget == 5

    def test_system_actor_excluded_from_complex_agent_rounds(self):
        assert "system" in NON_AGENT_ACTORS
        turns = [_turn(i + 1, "system", "notification") for i in range(5)]
        ctx = GateContext(
            brain_phase="dispatch",
            event_source="aligner",
            context_flags={"brain_has_classified": True, "event_domain": "complex"},
            conversation=turns,
            is_defer_wake=False,
            iteration=0,
            has_kargo_context=False,
            has_github_context=False,
            unread_notes=0,
        )
        assert _pred_domain_complex(ctx) is True
        assert "0 agent rounds completed" in _msg_domain_complex("close_event", ctx)


class TestDeferEventSafelyPrefix:
    @pytest.mark.asyncio
    async def test_does_not_double_prefix_infra_marker(self):
        event = _make_event("evt-prefix", status=EventStatus.ACTIVE)
        brain, _bb = _make_brain(event)
        brain.execute_tool_locked = AsyncMock(return_value=True)

        assert await brain._defer_event_safely("evt-prefix", 60, f"{INFRA_DEFER_MARKER} already marked") is True
        brain.execute_tool_locked.assert_awaited_once_with(
            "evt-prefix",
            "defer_event",
            {"delay_seconds": 60, "reason": f"{INFRA_DEFER_MARKER} already marked"},
        )


class TestIsDeferWakeResetRules:
    @staticmethod
    async def _capture_is_defer_wake(event_id: str, turns: list[ConversationTurn]) -> bool:
        event = _make_event(event_id, status=EventStatus.ACTIVE, conversation=turns)
        event.processing_started_at = time.time() - 5.0
        brain, _bb = _make_brain(event)
        brain._get_adapter = AsyncMock(return_value=MagicMock())
        brain._process_with_llm = AsyncMock(return_value=False)

        await brain._process_event_inner(event_id)

        brain._process_with_llm.assert_awaited_once()
        return brain._process_with_llm.call_args.kwargs["is_defer_wake"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "actor,action",
        [
            ("user", "message"),
            ("headhunter", "message"),
            ("developer", "cancel"),
        ],
    )
    async def test_is_defer_wake_false_after_resetting_turns(self, actor, action):
        turns = [
            _turn(1, "brain", "defer", thoughts="Deferring event for 60s: wait"),
            _turn(2, actor, action, status=MessageStatus.SENT),
        ]
        assert await self._capture_is_defer_wake(f"evt-dw-{actor}-{action}", turns) is False

    @pytest.mark.asyncio
    async def test_is_defer_wake_remains_true_after_system_notification(self):
        turns = [
            _turn(1, "brain", "defer", thoughts="Deferring event for 60s: wait"),
            _turn(2, "system", "notification", status=MessageStatus.SENT),
        ]
        assert await self._capture_is_defer_wake("evt-dw-system-notif", turns) is True


class TestExitPathsClearDeferred:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "wake_result",
        [RETRYABLE_SENTINEL, json.dumps({"type": "agent_busy", "message": "busy"})],
    )
    async def test_handle_wake_task_clears_deferred_on_retryable_and_busy(self, wake_result):
        event = _make_event("evt-wake-exit", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        registry = MagicMock()
        registry.mark_idle = AsyncMock()
        bridge = MagicMock()
        bridge.delete_queue = MagicMock()

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.dispatch.consume_wake_task", AsyncMock(return_value=(wake_result, None))),
        ):
            await brain.handle_wake_task(
                {"event_id": "evt-wake-exit", "role": "developer", "task_id": "task-1"},
                agent_id="dev-1",
            )

        assert event.status == EventStatus.ACTIVE
        bb.transition_event_status.assert_awaited_once_with("evt-wake-exit", "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_awaited_once_with("darwin:event:evt-wake-exit:defer_until")
        brain._state_watcher.cancel.assert_called_once_with("evt-wake-exit")

    @pytest.mark.asyncio
    async def test_message_mode_no_deliverable_clears_deferred(self):
        event = _make_event("evt-msg-nodeliv", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        agent = MagicMock()
        agent.process = AsyncMock(return_value=("Done.", "sess-1"))

        await brain._run_agent_task(
            "evt-msg-nodeliv", "developer", agent, "reply", "/tmp/evt.md", mode="message",
        )

        assert event.status == EventStatus.ACTIVE
        bb.transition_event_status.assert_awaited_once_with("evt-msg-nodeliv", "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_awaited_once_with("darwin:event:evt-msg-nodeliv:defer_until")
        brain._state_watcher.cancel.assert_called_once_with("evt-msg-nodeliv")
