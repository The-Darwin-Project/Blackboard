# tests/test_thinking_pulse_observers.py
# @ai-rules:
# 1. [Constraint]: Covers the downstream consumers of thinking pulses added in PR #281:
#    PulseTracker redaction, LiveAPIAdapter observer throttle + pulse-history tally.
# 2. [Pattern]: LiveAPIAdapter built via __new__ with only the attributes the method under test reads
#    (same convention as test_live_api_adapter._make_connect_adapter). No live Redis / Live API.
"""Tests for thinking-pulse consumers: PulseTracker redaction and LiveAPIAdapter handling."""
from __future__ import annotations

import json
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.adapters import live_api_adapter as adapter_mod
from src.adapters.live_api_adapter import LiveAPIAdapter
from src.memory.pulse import Pulse, PulseBatch
from src.memory.pulse_tracker import LOG_KEY, PulseTracker

SECRET = "hunter2hunter2hunter2"


def _thinking_batch(event_id="evt-1", reasoning="reasoning"):
    return PulseBatch(
        event_id=event_id, pulses=[Pulse("thinking:friday", "thinking", 1.0, True)],
        reasoning=reasoning, event_source="chat",
    )


# ---------------------------------------------------------------------------
# PulseTracker: reasoning is redacted before Redis log, broadcast, observers
# ---------------------------------------------------------------------------
class TestPulseTrackerRedaction:
    def _tracker(self):
        pipe = MagicMock()
        pipe.execute = AsyncMock()
        redis = MagicMock()
        redis.pipeline = MagicMock(return_value=pipe)
        broadcast = AsyncMock()
        return PulseTracker(redis, broadcast), pipe, broadcast

    @pytest.mark.asyncio
    async def test_reasoning_redacted_in_log_and_broadcast_and_observer(self):
        tracker, pipe, broadcast = self._tracker()
        observer = MagicMock()
        observer.send_pulse = AsyncMock()
        tracker.add_observer(observer)
        batch = _thinking_batch(reasoning=f"call tal@example.com with password={SECRET} now")

        await tracker.on_pulse_batch(batch)

        logged = json.loads(pipe.xadd.call_args.args[1]["batch"])["reasoning"]
        broadcasted = broadcast.await_args.args[0]["batch"]["reasoning"]
        for text in (logged, broadcasted):
            assert SECRET not in text and "tal@example.com" not in text
        import asyncio
        await asyncio.sleep(0)  # let the observer task run
        assert SECRET not in observer.send_pulse.await_args.args[0].reasoning
        assert pipe.xadd.call_args.args[0] == LOG_KEY

    @pytest.mark.asyncio
    async def test_original_batch_not_mutated_and_none_reasoning_ok(self):
        tracker, pipe, _ = self._tracker()
        batch = _thinking_batch(reasoning=f"password={SECRET}")
        await tracker.on_pulse_batch(batch)
        assert SECRET in batch.reasoning  # caller's object untouched (dataclasses.replace)

        none_batch = _thinking_batch(reasoning=None)
        await tracker.on_pulse_batch(none_batch)
        assert json.loads(pipe.xadd.call_args.args[1]["batch"])["reasoning"] is None


# ---------------------------------------------------------------------------
# LiveAPIAdapter.send_pulse: thinking-only pulses are throttled per event
# ---------------------------------------------------------------------------
def _observer_adapter():
    a = LiveAPIAdapter.__new__(LiveAPIAdapter)
    a._last_pulse_event_id = None
    a._last_pulse_time = 0
    a._active_meta_event_id = None
    a._generating_report = False
    a._last_thinking_forward = {}
    a._session = MagicMock()
    a._session.send = AsyncMock()
    a._seen_neurons = set()
    a._neuron_labels = {}
    return a


class TestObserverThinkingThrottle:
    @pytest.mark.asyncio
    async def test_second_thinking_pulse_within_window_is_dropped(self):
        a = _observer_adapter()
        await a.send_pulse(_thinking_batch())
        await a.send_pulse(_thinking_batch())
        assert a._session.send.await_count == 1

    @pytest.mark.asyncio
    async def test_thinking_pulse_forwarded_again_after_window(self):
        a = _observer_adapter()
        await a.send_pulse(_thinking_batch())
        a._last_thinking_forward["evt-1"] -= adapter_mod._THINKING_FORWARD_MIN_INTERVAL_S + 1
        await a.send_pulse(_thinking_batch())
        assert a._session.send.await_count == 2

    @pytest.mark.asyncio
    async def test_throttle_is_per_event(self):
        a = _observer_adapter()
        await a.send_pulse(_thinking_batch("evt-1"))
        await a.send_pulse(_thinking_batch("evt-2"))
        assert a._session.send.await_count == 2

    @pytest.mark.asyncio
    async def test_non_thinking_and_mixed_pulses_never_throttled(self):
        a = _observer_adapter()
        tool = PulseBatch(event_id="evt-1", pulses=[Pulse("tool:classify_event", "tool", 1.0, True)])
        mixed = PulseBatch(event_id="evt-1", pulses=[
            Pulse("thinking:friday", "thinking", 1.0, True), Pulse("tool:set_phase", "tool", 1.0, True),
        ])
        await a.send_pulse(_thinking_batch())   # arms the throttle
        await a.send_pulse(tool)
        await a.send_pulse(tool)
        await a.send_pulse(mixed)
        assert a._session.send.await_count == 4

    @pytest.mark.asyncio
    async def test_forwarded_text_is_redacted(self):
        a = _observer_adapter()
        await a.send_pulse(_thinking_batch(reasoning=f"password={SECRET}"))
        assert SECRET not in a._session.send.await_args.kwargs["input"]

    @pytest.mark.asyncio
    async def test_throttle_timestamp_not_recorded_if_send_fails(self):
        a = _observer_adapter()
        a._session.send = AsyncMock(side_effect=RuntimeError("connection dropped"))
        await a.send_pulse(_thinking_batch("evt-fail"))
        assert "evt-fail" not in a._last_thinking_forward


# ---------------------------------------------------------------------------
# _tool_get_pulse_history: thinking tally
# ---------------------------------------------------------------------------
class TestPulseHistoryThinkingTally:
    @pytest.mark.asyncio
    async def test_thinking_pulses_tallied_and_not_counted_as_tools(self):
        a = LiveAPIAdapter.__new__(LiveAPIAdapter)
        now = time.time()
        a._pulse_tracker = MagicMock()
        a._pulse_tracker.get_batches = AsyncMock(return_value=[
            {"timestamp": now, "pulses": [{"neuron_id": "thinking:friday", "neuron_type": "thinking"}]},
            {"timestamp": now, "pulses": [{"neuron_id": "thinking:friday", "neuron_type": "thinking"}]},
            {"timestamp": now, "pulses": [{"neuron_id": "tool:classify_event", "neuron_type": "tool"}]},
            {"timestamp": now, "pulses": [{"neuron_id": "phase:triage", "neuron_type": "phase"}]},
        ])
        a._blackboard = MagicMock()
        a._blackboard.get_event = AsyncMock(return_value=None)

        out = await a._tool_get_pulse_history("evt-1", 10)

        assert "Thinking pulses: 2" in out
        assert "thinking:friday (2 times)" in out
        assert "Tool trail: [classify_event x1]" in out  # thinking never leaks into the trail
        assert "triage" in out

    @pytest.mark.asyncio
    async def test_zero_thinking_pulses_reported_as_zero(self):
        a = LiveAPIAdapter.__new__(LiveAPIAdapter)
        a._pulse_tracker = MagicMock()
        a._pulse_tracker.get_batches = AsyncMock(return_value=[
            {"timestamp": time.time(), "pulses": [{"neuron_id": "tool:x", "neuron_type": "tool"}]},
        ])
        a._blackboard = MagicMock()
        a._blackboard.get_event = AsyncMock(return_value=None)
        assert "Thinking pulses: 0" in await a._tool_get_pulse_history("evt-1", 10)


class TestPulseHistoryWaitStateAndFetchCount:
    """T-10, T-13 (step-3 / #367): single get_event fetch across tenancy modes,
    current status/wait-state reporting, and no stale active defer reason."""

    @staticmethod
    def _adapter(event):
        a = LiveAPIAdapter.__new__(LiveAPIAdapter)
        a._pulse_tracker = MagicMock()
        a._pulse_tracker.get_batches = AsyncMock(return_value=[
            {"timestamp": time.time(), "pulses": [{"neuron_id": "tool:defer_event", "neuron_type": "tool"}]},
        ])
        a._blackboard = MagicMock()
        a._blackboard.get_event = AsyncMock(return_value=event)
        return a

    @pytest.mark.asyncio
    async def test_get_event_called_once_with_tenancy_disabled(self, monkeypatch):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, EventStatus
        event = EventDocument(
            id="evt-1", source="headhunter", status=EventStatus.DEFERRED, brain_phase="verify", service="svc",
            event=EventInput(reason="r", evidence=EventEvidence(display_text="d", source_type="headhunter", domain="complicated", severity="info")),
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: waiting CI")],
        )
        a = self._adapter(event)
        monkeypatch.setattr("src.iam.runtime.is_tenancy_enforced", lambda: False)

        out = await a._tool_get_pulse_history("evt-1", 10)

        assert a._blackboard.get_event.await_count == 1
        assert "deferred" in out.lower()
        assert "Last defer reason: waiting CI" in out

    @pytest.mark.asyncio
    async def test_get_event_called_once_with_tenancy_enabled(self, monkeypatch):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, EventStatus
        event = EventDocument(
            id="evt-1", source="headhunter", status=EventStatus.DEFERRED, brain_phase="verify", service="svc",
            workspace_scope="global",
            event=EventInput(reason="r", evidence=EventEvidence(display_text="d", source_type="headhunter", domain="complicated", severity="info")),
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: waiting CI")],
        )
        a = self._adapter(event)
        monkeypatch.setattr("src.iam.runtime.is_tenancy_enforced", lambda: True)

        out = await a._tool_get_pulse_history("evt-1", 10)

        assert a._blackboard.get_event.await_count == 1
        assert "Last defer reason: waiting CI" in out

    @pytest.mark.asyncio
    async def test_private_event_suppressed_with_tenancy_enabled(self, monkeypatch):
        from src.models import EventDocument, EventEvidence, EventInput, EventStatus
        priv = EventDocument(
            id="evt-priv", source="chat", status=EventStatus.ACTIVE, brain_phase="triage", service="svc",
            workspace_scope="private",
            event=EventInput(reason="r", evidence=EventEvidence(display_text="d", source_type="chat", domain="casual", severity="info")),
            conversation=[],
        )
        a = self._adapter(priv)
        monkeypatch.setattr("src.iam.runtime.is_tenancy_enforced", lambda: True)

        out = await a._tool_get_pulse_history("evt-priv", 10)

        assert out == "No pulse batches for evt-priv in last 10 minutes."
        assert a._blackboard.get_event.await_count == 1

    @pytest.mark.asyncio
    async def test_get_event_none_preserved(self, monkeypatch):
        a = self._adapter(None)
        monkeypatch.setattr("src.iam.runtime.is_tenancy_enforced", lambda: False)

        out = await a._tool_get_pulse_history("evt-missing", 10)

        assert "Pulse history for evt-missing" in out
        assert "Last defer reason:" not in out
        assert a._blackboard.get_event.await_count == 1

    @pytest.mark.asyncio
    async def test_parked_on_user_with_prior_defer_omits_stale_defer_reason(self, monkeypatch):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, EventStatus
        event = EventDocument(
            id="evt-wait", source="headhunter", status=EventStatus.ACTIVE, brain_phase="verify", service="svc",
            event=EventInput(reason="r", evidence=EventEvidence(display_text="d", source_type="headhunter", domain="complicated", severity="info")),
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: stale reason"),
                ConversationTurn(turn=2, actor="brain", action="wait", thoughts="Need user input", waitingFor="user"),
            ],
        )
        a = self._adapter(event)
        monkeypatch.setattr("src.iam.runtime.is_tenancy_enforced", lambda: False)

        out = await a._tool_get_pulse_history("evt-wait", 10)

        assert "waiting_for_user" in out.lower()
        assert "Last defer reason:" not in out
        assert "stale reason" not in out

    @pytest.mark.asyncio
    async def test_waiting_approval_and_active_non_deferred_omit_stale_defer_reason(self, monkeypatch):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, EventStatus
        for status, expected in ((EventStatus.WAITING_APPROVAL, "waiting_approval"), (EventStatus.ACTIVE, "active")):
            event = EventDocument(
                id="evt-x", source="headhunter", status=status, brain_phase="verify", service="svc",
                event=EventInput(reason="r", evidence=EventEvidence(display_text="d", source_type="headhunter", domain="complicated", severity="info")),
                conversation=[
                    ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: old defer"),
                ],
            )
            a = self._adapter(event)
            monkeypatch.setattr("src.iam.runtime.is_tenancy_enforced", lambda: False)

            out = await a._tool_get_pulse_history("evt-x", 10)

            assert expected in out.lower()
            assert "Last defer reason:" not in out
            assert "old defer" not in out

# ---------------------------------------------------------------------------
# T-9d: End-to-end recall drain logic
# ---------------------------------------------------------------------------
class TestEndToEndRecallDrain:
    @pytest.mark.asyncio
    async def test_executive_pulse_drains_buffer_and_adds_injected(self):
        from src.agents.brain import Brain
        from src.memory.pulse import Pulse

        brain = Brain.__new__(Brain)
        brain.pulse_port = MagicMock()
        brain.pulse_port.on_pulse_batch = AsyncMock()
        brain.blackboard = MagicMock()
        brain.blackboard.get_event = AsyncMock(return_value=None)
        brain._defer_wake_events = set()
        brain._reasoning_by_event = {}
        brain._recall_pulses_by_event = {
            "evt-1": {
                "service:svc": Pulse("service:svc", "service", 1.0, True),
                "event:evt": Pulse("event:evt", "event", 1.0, True),
                "fix:fix": Pulse("fix:fix", "fix", 1.0, True),
                "lesson:1": Pulse("lesson:1", "lesson", 0.36, True),
                "knowledge:2": Pulse("knowledge:2", "knowledge", 0.8, True)
            }
        }
        
        # Setup PulseTracker and LiveAPIAdapter mock
        tracker = PulseTracker(MagicMock(), AsyncMock())
        adapter = _observer_adapter()
        tracker.add_observer(adapter)
        
        async def mock_post_batch(batch):
            await tracker.on_pulse_batch(batch)
            
        brain.pulse_port.on_pulse_batch = AsyncMock(side_effect=mock_post_batch)

        # 1. Preceding thinking-only pulse stays throttled and does NOT drain
        await brain._emit_thinking_pulse("evt-1", "first thought", 0)
        import asyncio
        await asyncio.sleep(0)
        assert adapter._session.send.await_count == 1
        assert "evt-1" in brain._recall_pulses_by_event
        
        await brain._emit_thinking_pulse("evt-1", "first thought + more", 13)
        await asyncio.sleep(0)
        assert adapter._session.send.await_count == 1
        assert "evt-1" in brain._recall_pulses_by_event

        await brain._emit_executive_pulse("evt-1", [("tool:classify_event", "tool")])

        # Buffer should be drained
        assert "evt-1" not in brain._recall_pulses_by_event
        
        import asyncio
        await asyncio.sleep(0)  # let observer task run
        
        # Verify adapter's session was called twice total (1st thinking, 2nd executive with INJECTED)
        assert adapter._session.send.await_count == 2
        args, kwargs = adapter._session.send.await_args
        assert kwargs.get("end_of_turn") is True
        text = kwargs.get("input", "")
        assert "service:svc (1.00, INJECTED)" in text
        assert "event:evt (1.00, INJECTED)" in text
        assert "fix:fix (1.00, INJECTED)" in text
        assert "lesson:1 (0.36, INJECTED)" in text
        assert "knowledge:2 (0.80, INJECTED)" in text
        assert "tool:classify_event (1.00, INJECTED)" in text

    @pytest.mark.asyncio
    async def test_executive_pulse_restore_on_error(self):
        from src.agents.brain import Brain, _buffer_recall_pulses
        from src.memory.pulse import Pulse
    
        brain = Brain.__new__(Brain)
        brain.pulse_port = MagicMock()
        
        async def mock_error(*args, **kwargs):
            brain._recall_pulses_by_event.setdefault("evt-1", {})["lesson:1"] = Pulse("lesson:1", "lesson", 0.2, False)
            raise RuntimeError("boom")
            
        brain.pulse_port.on_pulse_batch = AsyncMock(side_effect=mock_error)
        brain.blackboard = MagicMock()
        brain.blackboard.get_event = AsyncMock(return_value=None)
        brain._defer_wake_events = set()
        brain._reasoning_by_event = {}
        brain._recall_emitted_by_event = {}
    
        p = Pulse("lesson:1", "lesson", 0.4, True)
        brain._recall_pulses_by_event = {"evt-1": {"lesson:1": p}}
    
        await brain._emit_executive_pulse("evt-1", [("tool:t1", "tool")])
        
        # Buffer must be restored
        assert "evt-1" in brain._recall_pulses_by_event
        assert "lesson:1" in brain._recall_pulses_by_event["evt-1"]
        assert brain._recall_pulses_by_event["evt-1"]["lesson:1"].score == 0.4
        assert brain._recall_pulses_by_event["evt-1"]["lesson:1"].injected is True
        assert "evt-1" not in brain._recall_emitted_by_event

        # newly buffered item merges and keeps max
        _buffer_recall_pulses(brain, "evt-1", [Pulse("lesson:1", "lesson", 0.9, True), Pulse("knowledge:2", "knowledge", 0.8, True)])
        assert brain._recall_pulses_by_event["evt-1"]["lesson:1"].score == 0.9

        # Next successful call
        brain.pulse_port.on_pulse_batch.side_effect = None
        
        await brain._emit_executive_pulse("evt-1", [("tool:t1", "tool")])

        # Drained and emitted
        assert "evt-1" not in brain._recall_pulses_by_event
        assert "evt-1" in brain._recall_emitted_by_event
        assert "lesson:1" in brain._recall_emitted_by_event["evt-1"]
        assert "knowledge:2" in brain._recall_emitted_by_event["evt-1"]
        
        batch = brain.pulse_port.on_pulse_batch.await_args.args[0]
        pulse_tuples = [(p.neuron_id, p.score, p.injected) for p in batch.pulses]
        assert ("lesson:1", 0.9, True) in pulse_tuples
        assert ("knowledge:2", 0.8, True) in pulse_tuples

    @pytest.mark.asyncio
    async def test_multi_iteration_heat_deamplification(self):
        from src.agents.brain import Brain
        from src.memory.pulse import Pulse
    
        brain = Brain.__new__(Brain)
        brain.pulse_port = MagicMock()
        brain.pulse_port.on_pulse_batch = AsyncMock()
        brain.blackboard = MagicMock()
        brain.blackboard.get_event = AsyncMock(return_value=None)
        brain._defer_wake_events = set()
        brain._reasoning_by_event = {}
        brain._recall_pulses_by_event = {}
        brain._recall_emitted_by_event = {}
        brain._recall_lessons = {}
    
        # Turn K
        brain._recall_pulses_by_event["evt-1"] = {"lesson:1": Pulse("lesson:1", "lesson", 0.9, True)}
        await brain._emit_executive_pulse("evt-1", [("tool:t1", "tool")])
    
        assert "evt-1" not in brain._recall_pulses_by_event
        assert "lesson:1" in brain._recall_emitted_by_event.get("evt-1", set())

        # Turn K+1 format block
        from types import SimpleNamespace
        event = SimpleNamespace(id="evt-1")
        brain._recall_lessons["evt-1"] = [{"id": "1", "score": 0.9, "payload": {"title": "L1"}}]
        brain._format_recall_block(event)

        # Should not be re-buffered
        assert "evt-1" not in brain._recall_pulses_by_event or "lesson:1" not in brain._recall_pulses_by_event.get("evt-1", {})

        # cleanup
        brain._jarvis_wait_count = {}
        brain._jarvis_recovery_rounds = {}
        brain._waiting_for_jarvis = {}
        brain._jarvis_wait_tasks = {}
        brain._frozen_anchors = {}
        brain._poison_recycle_count = {}
        brain._poison_recycle_until = {}
        brain._poisoned_pods_seen = {}
        brain._empty_output_retries = {}
        brain._stabilization_waits = {}
        brain._active_tasks = {}
        brain._reflex_fired_for = set()
        
        brain.cleanup_jarvis_event_state("evt-1")
        assert "evt-1" not in brain._recall_emitted_by_event

        # _close_and_broadcast test as well
        brain._recall_emitted_by_event["evt-1"] = {"lesson:1"}
        brain._journal_cache = {}
        brain._waiting_for_user = {}
        brain.blackboard.close_event = AsyncMock()
        brain.blackboard.broadcast_status = AsyncMock()
        brain.blackboard.append_journal = AsyncMock()
        brain.blackboard.record_event = AsyncMock()
        brain._ephemeral_provisioner = None
        brain._state_watcher = None
        brain.agents = {}
        brain._cycle_id_for_event = {}
        brain._session_timeout_tasks = {}
        brain._hold_watch_events = {}
        brain._hold_watch_park_time = {}
        brain._routing_depth = {}
        brain._idle_timeout = MagicMock()
        brain._idle_timeout.cancel = MagicMock()
        brain._waiting_for_agent = {}
        brain._last_processed = {}
        brain._orphan_requeue_count = {}
        brain._orphan_last_attempt = {}
        brain._last_error_retry = {}
        brain._escalated_error_events = set()
        brain._thinking_bypass_time = {}
        brain._thinking_bypass_count = {}
        brain._escalated_thinking_events = set()
        brain._response_emitted_for = set()
        brain._event_locks = {}
        brain._active_agent_for_event = {}
        brain._get_session_store = MagicMock(return_value=AsyncMock())
        brain._agent_error_streak = {}
        brain._incident_created = set()
        brain._enriched_turns = set()
        brain._broadcast_targets = []
        event.status = SimpleNamespace(value="active")
        event.conversation = []
        event.service = "focal"
        event.source = "chat"
        brain.blackboard.get_event = AsyncMock(return_value=event)
        
        await brain._close_and_broadcast("evt-1", "summary")
        assert "evt-1" not in brain._recall_emitted_by_event

    @pytest.mark.asyncio
    async def test_thinking_pulse_does_not_drain(self):
        from src.agents.brain import Brain
        from src.memory.pulse import Pulse
        from unittest.mock import MagicMock, AsyncMock
        brain = Brain.__new__(Brain)
        brain.pulse_port = MagicMock()
        brain.pulse_port.on_pulse_batch = AsyncMock()
        brain.blackboard = MagicMock()
        brain.blackboard.get_event = AsyncMock(return_value=None)
        brain._defer_wake_events = set()
        brain._reasoning_by_event = {}
        brain._recall_emitted_by_event = {}
        brain._recall_pulses_by_event = {"evt-1": {"service:s": Pulse("service:s", "service", 1.0, True)}}
        await brain._emit_thinking_pulse("evt-1", "some thinking text", 0)
        assert "service:s" in brain._recall_pulses_by_event["evt-1"]

    @pytest.mark.asyncio
    async def test_system_pulse_does_not_drain(self):
        from src.agents.brain import Brain
        from src.memory.pulse import Pulse
        from unittest.mock import MagicMock, AsyncMock
        brain = Brain.__new__(Brain)
        brain.pulse_port = MagicMock()
        brain.pulse_port.on_pulse_batch = AsyncMock()
        brain.blackboard = MagicMock()
        brain.blackboard.get_event = AsyncMock(return_value=None)
        brain._defer_wake_events = set()
        brain._reasoning_by_event = {}
        brain._recall_emitted_by_event = {}
        brain._recall_pulses_by_event = {"evt-1": {"service:s": Pulse("service:s", "service", 1.0, True)}}
        await brain._emit_executive_pulse("evt-1", [("dispatcher:paused", "system")])
        assert "service:s" in brain._recall_pulses_by_event["evt-1"]
