# tests/test_vmer3180_codereview_brain.py
"""VMER-3180 codereview regression tests for brain.py and tool_gates.py."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from redis.exceptions import RedisError

from src.agents.brain import Brain
from src.agents.dispatch import RETRYABLE_SENTINEL
from src.agents.handlers_dispatch import handle_select_agent
from src.agents.pod_poison import DispatchMeta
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

    @pytest.mark.asyncio
    async def test_post_cas_reread_failure_returns_true_without_side_effects(self, caplog):
        event = _make_event("evt-reread-fail", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        bb.get_event = AsyncMock(side_effect=[event, RuntimeError("redis blip")])

        with caplog.at_level("WARNING"):
            cleared = await brain._clear_deferred_on_agent_completion("evt-reread-fail")

        assert cleared is True
        bb.transition_event_status.assert_awaited_once_with("evt-reread-fail", "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_not_awaited()
        brain._state_watcher.cancel.assert_not_called()
        brain._broadcast.assert_not_awaited()
        warnings = [r.message for r in caplog.records if r.levelname == "WARNING"]
        assert any("Failed to re-read event evt-reread-fail after deferred CAS: RuntimeError" in m for m in warnings)

    @pytest.mark.asyncio
    async def test_watcher_cancel_failure_still_broadcasts_and_returns_true(self, caplog):
        event = _make_event("evt-cancel-fail", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        brain._state_watcher.cancel.side_effect = RuntimeError("watcher boom")

        with caplog.at_level("WARNING"):
            cleared = await brain._clear_deferred_on_agent_completion("evt-cancel-fail")

        assert cleared is True
        bb.redis.delete.assert_awaited_once_with("darwin:event:evt-cancel-fail:defer_until")
        brain._broadcast.assert_awaited_once_with({
            "type": "event_status_changed",
            "event_id": "evt-cancel-fail",
            "status": EventStatus.ACTIVE.value,
        })
        warnings = [r.message for r in caplog.records if r.levelname == "WARNING"]
        assert any("Failed to cancel state watcher for evt-cancel-fail: RuntimeError" in m for m in warnings)

    @pytest.mark.asyncio
    async def test_broadcast_failure_still_returns_true(self, caplog):
        event = _make_event("evt-bcast-fail", status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        brain._broadcast = AsyncMock(side_effect=RuntimeError("ws boom"))

        with caplog.at_level("WARNING"):
            cleared = await brain._clear_deferred_on_agent_completion("evt-bcast-fail")

        assert cleared is True
        bb.redis.delete.assert_awaited_once_with("darwin:event:evt-bcast-fail:defer_until")
        brain._state_watcher.cancel.assert_called_once_with("evt-bcast-fail")
        warnings = [r.message for r in caplog.records if r.levelname == "WARNING"]
        assert any("Failed to broadcast active status for evt-bcast-fail: RuntimeError" in m for m in warnings)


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
            ("Deferring event for 59s: just under boundary", 0),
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

    @pytest.mark.asyncio
    async def test_infra_defer_reasons_round_trip_grant_zero_refills(self, monkeypatch):
        from src.agents.llm.quota_registry import get_quota_registry, reset_quota_registry
        from src.agents.llm.types import PROVIDER_VERTEX_CLAUDE

        captured_reasons: list[tuple[int, str]] = []

        def _make_dispatch_ctx(event_doc: EventDocument, *, dispatch_locked: bool) -> MagicMock:
            ctx = MagicMock()
            ctx.is_task_running = MagicMock(return_value=False)
            ctx.is_dispatch_locked = MagicMock(return_value=dispatch_locked)
            bb = MagicMock()
            bb.get_event = AsyncMock(return_value=event_doc)
            bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 1, "active_events": 1})
            ctx.get_blackboard = MagicMock(return_value=bb)

            async def _capture(handler: str, _eid: str, args: dict, _rp):
                assert handler == "defer_event"
                captured_reasons.append((args["delay_seconds"], args["reason"]))
                return False

            ctx.dispatch_handler = AsyncMock(side_effect=_capture)
            return ctx

        # 1. WIP-cap defer
        evt_wip = _make_event("evt-rt-wip", status=EventStatus.ACTIVE)
        evt_wip.source = "headhunter"
        await handle_select_agent(
            _make_dispatch_ctx(evt_wip, dispatch_locked=True),
            evt_wip.id,
            {"agent_name": "developer", "task_instruction": "run"},
            None,
        )

        # 2. TPM-reserve defer
        monkeypatch.setenv("ENMAAS_ENABLED", "false")
        monkeypatch.setenv("LLM_TPM_LIMIT_CLAUDE", "100000")
        monkeypatch.setenv("LLM_TPM_NORMAL_CEILING_RATIO", "0.85")
        reset_quota_registry()
        try:
            get_quota_registry().get(PROVIDER_VERTEX_CLAUDE).record_post_hoc(86_000)
            evt_tpm = _make_event("evt-rt-tpm", status=EventStatus.ACTIVE)
            evt_tpm.source = "headhunter"
            with (
                patch("src.agents.handlers_dispatch.get_registry_and_bridge", return_value=(MagicMock(), None)),
                patch("src.agents.handlers_dispatch.resolve_sidecar_provider", AsyncMock(return_value=PROVIDER_VERTEX_CLAUDE)),
            ):
                await handle_select_agent(
                    _make_dispatch_ctx(evt_tpm, dispatch_locked=False),
                    evt_tpm.id,
                    {"agent_name": "developer", "task_instruction": "run"},
                    None,
                )
        finally:
            reset_quota_registry()

        # 3. empty_output_retries_exhausted defer via real _process_with_llm exhaustion path
        from tests.test_brain_fc_terminal_guard import (
            MockStream,
            _Chunk,
            _make_brain as _make_llm_brain,
        )

        evt_empty = _make_event("evt-rt-empty", status=EventStatus.ACTIVE)
        evt_empty.source = "headhunter"
        llm_brain = _make_llm_brain(lambda **kw: MockStream([_Chunk(text="[!call:broken:args!]"), _Chunk(done=True)]))
        llm_brain.blackboard.get_event = AsyncMock(return_value=evt_empty)

        async def _capture_fc(_eid: str, name: str, args: dict):
            assert name == "defer_event"
            captured_reasons.append((args["delay_seconds"], args["reason"]))

        llm_brain._execute_function_call = AsyncMock(side_effect=_capture_fc)
        for _ in range(3):
            await llm_brain._process_with_llm(evt_empty.id, evt_empty, response_emitted=False)

        assert len(captured_reasons) == 3
        for delay_s, reason in captured_reasons:
            assert reason.startswith(INFRA_DEFER_MARKER), f"missing marker in {reason!r}"
            thoughts = f"Deferring event for {delay_s}s: {reason}"
            turns = [
                _turn(1, "brain", "phase", waiting_for="refresh_gitlab_context"),
                _turn(2, "brain", "defer", thoughts=thoughts),
            ]
            ctx = self._build_ctx(turns)
            assert ctx.defer_refills == 0, f"expected 0 refills for {thoughts!r}"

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

    @pytest.mark.asyncio
    @pytest.mark.parametrize("wake_result", ["Completed task output", ""])
    async def test_handle_wake_task_clears_deferred_on_deliverable_and_empty(self, wake_result):
        eid = "evt-wake-deliv" if wake_result else "evt-wake-empty"
        event = _make_event(eid, status=EventStatus.DEFERRED)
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
                {"event_id": eid, "role": "developer", "task_id": "task-1"},
                agent_id="dev-1",
            )

        assert event.status == EventStatus.ACTIVE
        bb.transition_event_status.assert_awaited_once_with(eid, "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_awaited_once_with(f"darwin:event:{eid}:defer_until")
        brain._state_watcher.cancel.assert_called_once_with(eid)

    @pytest.mark.asyncio
    async def test_handle_wake_task_clears_deferred_on_exception(self):
        eid = "evt-wake-exc"
        event = _make_event(eid, status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        registry = MagicMock()
        registry.mark_idle = AsyncMock()
        bridge = MagicMock()
        bridge.delete_queue = MagicMock()

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.dispatch.consume_wake_task", AsyncMock(side_effect=RuntimeError("wake boom"))),
        ):
            await brain.handle_wake_task(
                {"event_id": eid, "role": "developer", "task_id": "task-1"},
                agent_id="dev-1",
            )

        assert event.status == EventStatus.ACTIVE
        bb.transition_event_status.assert_awaited_once_with(eid, "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_awaited_once_with(f"darwin:event:{eid}:defer_until")
        brain._state_watcher.cancel.assert_called_once_with(eid)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("parallel,expect_clear", [(False, True), (True, False)])
    async def test_finalize_agent_turn_clears_deferred_only_when_not_parallel(self, parallel, expect_clear):
        eid = f"evt-fin-{'par' if parallel else 'seq'}"
        event = _make_event(eid, status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        brain._write_terminal_turn = AsyncMock()
        brain._reenqueue_if_open = AsyncMock()

        await brain._finalize_agent_turn(eid, "developer", "execute", "done", parallel=parallel)

        if expect_clear:
            assert event.status == EventStatus.ACTIVE
            bb.transition_event_status.assert_awaited_once_with(eid, "deferred", EventStatus.ACTIVE)
        else:
            assert event.status == EventStatus.DEFERRED
            bb.transition_event_status.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("parallel,expect_clear", [(False, True), (True, False)])
    async def test_run_agent_task_exception_clears_deferred_only_when_not_parallel(self, parallel, expect_clear):
        eid = f"evt-exc-{'par' if parallel else 'seq'}"
        event = _make_event(eid, status=EventStatus.DEFERRED)
        brain, bb = _make_brain(event)
        agent = MagicMock()
        agent.process = AsyncMock(side_effect=RuntimeError("agent crash"))

        await brain._run_agent_task(eid, "developer", agent, "do work", "/tmp/evt.md", parallel=parallel)

        if expect_clear:
            assert event.status == EventStatus.ACTIVE
            bb.transition_event_status.assert_awaited_once_with(eid, "deferred", EventStatus.ACTIVE)
        else:
            assert event.status == EventStatus.DEFERRED
            bb.transition_event_status.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_poison_strike_clears_deferred_before_defer(self):
        eid = "evt-poison-clear"
        event = _make_event(eid, status=EventStatus.DEFERRED)
        brain, _bb = _make_brain(event)
        call_order: list[str] = []

        async def _track_clear(_eid: str) -> bool:
            call_order.append("clear")
            return True

        async def _track_defer(_eid: str, _delay: int, _reason: str) -> bool:
            call_order.append("defer")
            return True

        brain._clear_deferred_on_agent_completion = AsyncMock(side_effect=_track_clear)
        brain._defer_event_safely = AsyncMock(side_effect=_track_defer)
        brain._clear_agent_session = AsyncMock()
        meta = DispatchMeta(poisoned=True, pod_name="pod-bad-1", agent_id="dev-1")

        await brain._handle_poisoned_result(eid, "developer", "Error: poisoned", meta, parallel=False)

        assert call_order == ["clear", "defer"]

    @pytest.mark.asyncio
    async def test_token_store_error_clears_deferred_before_defer(self):
        eid = "evt-tokerr-clear"
        event = _make_event(eid, status=EventStatus.DEFERRED)
        brain, _bb = _make_brain(event)
        brain._ws_mode = "reverse"
        brain._ephemeral_provisioner = None
        brain.write_event_to_volume = AsyncMock()
        call_order: list[str] = []

        async def _track_clear(_eid: str) -> bool:
            call_order.append("clear")
            return True

        async def _track_defer(_eid: str, _delay: int, _reason: str) -> bool:
            call_order.append("defer")
            return True

        brain._clear_deferred_on_agent_completion = AsyncMock(side_effect=_track_clear)
        brain._defer_event_safely = AsyncMock(side_effect=_track_defer)

        registry = MagicMock()
        bridge = MagicMock()
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(side_effect=RedisError("token store down"))),
        ):
            await brain._run_agent_task(eid, "developer", None, "task", "/tmp/evt.md", parallel=False)

        assert call_order == ["clear", "defer"]
