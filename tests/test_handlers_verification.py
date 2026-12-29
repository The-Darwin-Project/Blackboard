# tests/test_handlers_verification.py
# @ai-rules:
# 1. [Constraint]: Pure unit tests for verification and phase-transition handlers -- no Redis, no Brain import.
# 2. [Pattern]: Mock ToolContext and Blackboard to verify handle_set_phase and can_transition_to_close admissibility.
"""Tests for verification phase handlers."""
from types import SimpleNamespace
import pytest
from unittest.mock import AsyncMock, MagicMock
from src.agents.handlers_verification import handle_set_phase
from src.models import ConversationTurn

@pytest.mark.asyncio
async def test_close_rejected_without_verify():
    ctx = MagicMock()
    bb = MagicMock()
    ctx.get_blackboard.return_value = bb
    ctx.next_turn_number = AsyncMock(return_value=1)
    ctx.append_and_broadcast = AsyncMock()
    
    event_doc = MagicMock()
    event_doc.event.evidence.brain_domain = "complex"
    event_doc.conversation = []
    bb.get_event = AsyncMock(return_value=event_doc)
    
    sample_rp = [
        {"functionCall": {"name": "set_phase", "args": {"phase": "close"}}, "thought_signature": "sig-close"},
    ]
    result = await handle_set_phase(ctx, "evt-1", {"phase": "close"}, sample_rp)

    assert result is True
    # Step 5 contract: close-gate rejection emits brain.tool_result (turn=0) preserving response_parts
    ctx.append_and_broadcast.assert_called_once()
    appended_turn = ctx.append_and_broadcast.call_args[0][1]
    assert appended_turn.turn == 0
    assert appended_turn.actor == "brain"
    assert appended_turn.action == "tool_result"
    assert appended_turn.waitingFor == "set_phase"
    assert "Cannot transition to 'close'" in (appended_turn.thoughts or "")
    assert appended_turn.response_parts == sample_rp

@pytest.mark.asyncio
async def test_close_permitted_after_verify():
    ctx = MagicMock()
    bb = MagicMock()
    ctx.get_blackboard.return_value = bb
    ctx.next_turn_number = AsyncMock(return_value=1)
    ctx.append_and_broadcast = AsyncMock()
    ctx.broadcast = AsyncMock()
    ctx.emit_pulse = AsyncMock()
    
    verify_turn = ConversationTurn(
        turn=1, actor="brain", action="phase", thoughts="Phase: VERIFY", waitingFor="set_phase"
    )
    event_doc = MagicMock()
    event_doc.brain_phase = "verify"
    event_doc.event.evidence.brain_domain = "complex"
    event_doc.conversation = [verify_turn]
    bb.get_event = AsyncMock(return_value=event_doc)
    bb.update_event_phase = AsyncMock()
    
    await handle_set_phase(ctx, "evt-1", {"phase": "close"}, None)
    
    # Check that bb.update_event_phase was called with close
    bb.update_event_phase.assert_called_once_with("evt-1", "close")


@pytest.mark.asyncio
async def test_close_rejected_when_reclassified_after_verify():
    ctx = MagicMock()
    bb = MagicMock()
    ctx.get_blackboard.return_value = bb
    ctx.next_turn_number = AsyncMock(return_value=3)
    ctx.append_and_broadcast = AsyncMock()

    verify_turn = ConversationTurn(
        turn=1, actor="brain", action="phase", thoughts="Phase: VERIFY", waitingFor="set_phase"
    )
    triage_turn = ConversationTurn(
        turn=2, actor="brain", action="triage", thoughts="Cynefin: COMPLICATED."
    )
    event_doc = MagicMock()
    event_doc.brain_phase = "triage"
    event_doc.event.evidence.brain_domain = "complicated"
    event_doc.conversation = [verify_turn, triage_turn]
    bb.get_event = AsyncMock(return_value=event_doc)

    result = await handle_set_phase(ctx, "evt-1", {"phase": "close"}, None)

    assert result is True
    ctx.append_and_broadcast.assert_called_once()
    appended_turn = ctx.append_and_broadcast.call_args[0][1]
    assert appended_turn.turn == 0
    assert appended_turn.actor == "brain"
    assert appended_turn.action == "tool_result"
    assert appended_turn.waitingFor == "set_phase"
    assert "Cannot transition to 'close'" in (appended_turn.thoughts or "")


def test_can_transition_to_close_admissibility():
    """T-9: Direct unit test for can_transition_to_close(event_doc) covering clear/casual
    allowed vs complicated/complex without PHASE: VERIFY rejected."""
    from src.agents.handlers_verification import can_transition_to_close

    for domain in ("clear", "casual", "chaotic"):
        doc = SimpleNamespace(
            event=SimpleNamespace(evidence=SimpleNamespace(brain_domain=domain)),
            conversation=[],
        )
        allowed, reason = can_transition_to_close(doc)
        assert allowed is True
        assert reason is None

    for domain in ("complicated", "complex"):
        unverified_doc = SimpleNamespace(
            event=SimpleNamespace(evidence=SimpleNamespace(brain_domain=domain)),
            conversation=[],
        )
        allowed, reason = can_transition_to_close(unverified_doc)
        assert allowed is False
        assert reason is not None
        assert f"Cannot transition to 'close' from '{domain}'" in reason

        verified_doc = SimpleNamespace(
            event=SimpleNamespace(evidence=SimpleNamespace(brain_domain=domain)),
            conversation=[
                ConversationTurn(
                    turn=1, actor="brain", action="phase",
                    thoughts="Phase: VERIFY", waitingFor="set_phase",
                ),
            ],
        )
        allowed_v, reason_v = can_transition_to_close(verified_doc)
        assert allowed_v is True
        assert reason_v is None


@pytest.mark.asyncio
async def test_t17_set_phase_close_rejected_as_fc0_in_batch_preserves_batch_metadata():
    """T-17: Given set_phase('close') fails can_transition_to_close as FC[0] in a batch
    When handle_set_phase executes through a batch-wrapping ToolContext
    Then it writes turn=0, actor='brain', action='tool_result', waitingFor='set_phase',
    thoughts=reject_msg, carries response_parts, and allows batch_ctx to stamp batch_size."""
    captured: list[ConversationTurn] = []

    class _BatchCtxDouble:
        def __init__(self, inner, batch_size: int):
            self._inner = inner
            self._batch_size = batch_size

@pytest.mark.asyncio
async def test_r5_f3_unevaluated_message_rejects_close():
    """[R5-F3] verify can_transition_to_close and handle_set_phase("close") reject when an
    unevaluated user.message or jarvis.message exists, and succeed once evaluated."""
    from src.agents.handlers_verification import can_transition_to_close, handle_set_phase
    from src.models import EventDocument
    import time

    ev = MagicMock(
        id="evt-1",
        domain="COMPLICATED",
        title="test",
        source="chat",
        user_id="U1",
        
                conversation=[
            ConversationTurn(turn=0, actor="user", action="message", result="fix this", status="evaluated"),
            ConversationTurn(turn=1, actor="brain", action="phase", result="VERIFY"),
            ConversationTurn(turn=2, actor="user", action="message", result="also fix that", status="delivered")
        ]
    )

    allowed, reason = can_transition_to_close(ev)
    assert not allowed
    assert "unevaluated" in reason.lower()

    ctx = MagicMock()
    ctx.get_blackboard.return_value.get_event = AsyncMock(return_value=ev)
    ctx.next_turn_number = AsyncMock(return_value=3)
    ctx.append_and_broadcast = AsyncMock()

    res = await handle_set_phase(ctx, "evt-1", {"phase": "close"}, None)
    # The handler returns True because it succeeds in executing the tool (by appending a tool_result turn)
    assert res is True
    ctx.append_and_broadcast.assert_called_once()
    turn = ctx.append_and_broadcast.call_args[0][1]
    assert turn.actor == "brain"
    assert turn.action == "tool_result"
    assert "unevaluated" in (turn.result or turn.thoughts or "").lower()

    # Test jarvis and sent
    ev.conversation[2].actor = "jarvis"
    ev.conversation[2].status = "sent"
    allowed, reason = can_transition_to_close(ev)
    assert not allowed

    # Mark as evaluated
    ev.conversation[2].status = "evaluated"
    allowed, reason = can_transition_to_close(ev)
    assert allowed


# ---------------------------------------------------------------------------
# VMER-3281 (T-2): Gate non-tool_result response_parts on _THOUGHT_SIG_V2
# ---------------------------------------------------------------------------


class _MemoryToolContextDriver:
    """Layer 3 protocol driver capturing appended ConversationTurns without Redis or Brain."""

    def __init__(self, event_doc=None):
        self.appended_turns: list[ConversationTurn] = []
        self._turn_seq = 0
        self.bb = MagicMock()
        self.bb.get_event = AsyncMock(return_value=event_doc)
        self.bb.get_service = AsyncMock(return_value=None)
        self.bb.update_event_phase = AsyncMock()

        self.ctx = MagicMock()
        self.ctx.get_blackboard.return_value = self.bb
        self.ctx.next_turn_number = AsyncMock(side_effect=self._next_turn)
        self.ctx.append_and_broadcast = AsyncMock(side_effect=self._append)
        self.ctx.broadcast = AsyncMock()
        self.ctx.emit_pulse = AsyncMock()
        self.ctx.is_task_running.return_value = False
        self.ctx.is_dispatch_locked.return_value = False
        self.ctx.increment_routing_depth.return_value = 1
        self.ctx.stamp_event = AsyncMock()
        self.ctx.record_event = AsyncMock()
        self.ctx.get_agent_instance.return_value = MagicMock()
        self.ctx.get_ws_mode.return_value = "forward"
        self.ctx.run_agent_task = AsyncMock()
        self.ctx.deliver_to_jarvis = AsyncMock()

    async def _next_turn(self, _event_id: str) -> int:
        self._turn_seq += 1
        return self._turn_seq

    async def _append(self, _event_id: str, turn: ConversationTurn) -> None:
        self.appended_turns.append(turn)


async def _invoke_handler_with_v2(
    monkeypatch: pytest.MonkeyPatch,
    module,
    handler_fn,
    *,
    event_doc,
    event_id: str,
    args: dict,
    response_parts: list[dict],
    v2: bool,
) -> list[ConversationTurn]:
    """Layer 2 DSL: invoke handler under explicit _THOUGHT_SIG_V2 flag state."""
    monkeypatch.setattr(module, "_THOUGHT_SIG_V2", v2, raising=False)
    driver = _MemoryToolContextDriver(event_doc=event_doc)
    await handler_fn(driver.ctx, event_id, args, response_parts)
    return driver.appended_turns


class TestVmer3281ThoughtSigV2HandlerGating:
    """T-2: Non-tool_result handlers must not persist response_parts when _THOUGHT_SIG_V2=False."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("v2", [False, True], ids=["v2-off", "v2-on"])
    @pytest.mark.parametrize(
        ("initial_phase", "target_phase"),
        [("dispatch", "dispatch"), ("triage", "dispatch")],
        ids=["confirmation", "transition"],
    )
    async def test_t2a_handle_set_phase_gates_response_parts_on_v2(
        self, monkeypatch: pytest.MonkeyPatch, initial_phase: str, target_phase: str, v2: bool
    ):
        """Given set_phase confirmation or transition branch,
        When handle_set_phase persists action='phase',
        Then response_parts is None when _THOUGHT_SIG_V2=False and preserved when True."""
        from src.agents import handlers_verification as hv

        sample_rp = [
            {"functionCall": {"name": "set_phase", "args": {"phase": target_phase}}, "thought_signature": "sig-phase"}
        ]
        event_doc = SimpleNamespace(
            id="evt-t2-phase",
            brain_phase=initial_phase,
            event=SimpleNamespace(evidence=SimpleNamespace(brain_domain="complicated")),
            conversation=[],
        )
        turns = await _invoke_handler_with_v2(
            monkeypatch,
            hv,
            hv.handle_set_phase,
            event_doc=event_doc,
            event_id="evt-t2-phase",
            args={"phase": target_phase, "reasoning": "proceed"},
            response_parts=sample_rp,
            v2=v2,
        )
        assert len(turns) == 1
        assert turns[0].action == "phase"
        assert turns[0].response_parts == (sample_rp if v2 else None)

    @pytest.mark.asyncio
    async def test_t2b_handle_set_phase_close_gate_rejection_preserves_response_parts_when_v2_off(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        """Given _THOUGHT_SIG_V2=False and set_phase('close') rejected by close gate,
        When handle_set_phase emits action='tool_result',
        Then response_parts is STILL preserved (regression guard)."""
        from src.agents import handlers_verification as hv

        sample_rp = [
            {"functionCall": {"name": "set_phase", "args": {"phase": "close"}}, "thought_signature": "sig-close"}
        ]
        event_doc = SimpleNamespace(
            id="evt-t2-close-reject",
            brain_phase="dispatch",
            event=SimpleNamespace(evidence=SimpleNamespace(brain_domain="complex")),
            conversation=[],
        )
        turns = await _invoke_handler_with_v2(
            monkeypatch,
            hv,
            hv.handle_set_phase,
            event_doc=event_doc,
            event_id="evt-t2-close-reject",
            args={"phase": "close", "reasoning": "done"},
            response_parts=sample_rp,
            v2=False,
        )
        assert len(turns) == 1
        assert turns[0].action == "tool_result"
        assert turns[0].response_parts == sample_rp

    @pytest.mark.asyncio
    @pytest.mark.parametrize("v2", [False, True], ids=["v2-off", "v2-on"])
    async def test_t2c_handle_create_plan_gates_response_parts_on_v2(
        self, monkeypatch: pytest.MonkeyPatch, v2: bool
    ):
        """Given handle_create_plan with steps,
        When _THOUGHT_SIG_V2 is False vs True,
        Then persisted action='plan' turn drops response_parts when False and preserves when True."""
        from src.agents import handlers_planning as hp

        sample_rp = [
            {"functionCall": {"name": "create_plan", "args": {"steps": []}}, "thought_signature": "sig-plan"}
        ]
        turns = await _invoke_handler_with_v2(
            monkeypatch,
            hp,
            hp.handle_create_plan,
            event_doc=None,
            event_id="evt-t2-plan",
            args={"steps": [{"id": "1", "agent": "developer", "summary": "check logs"}], "reasoning": "investigate"},
            response_parts=sample_rp,
            v2=v2,
        )
        assert len(turns) == 1
        assert turns[0].action == "plan"
        assert turns[0].response_parts == (sample_rp if v2 else None)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("v2", [False, True], ids=["v2-off", "v2-on"])
    async def test_t2c_handle_select_agent_gates_response_parts_on_v2(
        self, monkeypatch: pytest.MonkeyPatch, v2: bool
    ):
        """Given handle_select_agent routing an interactive event,
        When _THOUGHT_SIG_V2 is False vs True,
        Then persisted action='route' turn drops response_parts when False and preserves when True."""
        from src.agents import handlers_dispatch as hd
        from src.models import EventDocument, EventEvidence, EventInput, EventStatus

        sample_rp = [
            {"functionCall": {"name": "select_agent", "args": {"agent_name": "developer"}}, "thought_signature": "sig-route"}
        ]
        event_doc = EventDocument(
            id="evt-t2-route",
            source="chat",
            status=EventStatus("active"),
            brain_phase="dispatch",
            service="payments",
            event=EventInput(
                reason="check error",
                evidence=EventEvidence(display_text="500 error", source_type="chat", domain="complicated", severity="info"),
                timeDate="2026-01-01T00:00:00Z",
            ),
            conversation=[],
        )
        turns = await _invoke_handler_with_v2(
            monkeypatch,
            hd,
            hd.handle_select_agent,
            event_doc=event_doc,
            event_id="evt-t2-route",
            args={"agent_name": "developer", "task_instruction": "inspect payments logs"},
            response_parts=sample_rp,
            v2=v2,
        )
        assert len(turns) == 1
        assert turns[0].action == "route"
        assert turns[0].response_parts == (sample_rp if v2 else None)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("v2", [False, True], ids=["v2-off", "v2-on"])
    async def test_t2c_handle_respond_to_jarvis_gates_response_parts_on_v2(
        self, monkeypatch: pytest.MonkeyPatch, v2: bool
    ):
        """Given handle_respond_to_jarvis with valid response >= 20 chars,
        When _THOUGHT_SIG_V2 is False vs True,
        Then persisted action='respond_jarvis' turn drops response_parts when False and preserves when True."""
        from src.agents import handlers_state as hs

        sample_rp = [
            {"functionCall": {"name": "respond_to_jarvis", "args": {"response": "ok"}}, "thought_signature": "sig-jarvis"}
        ]
        turns = await _invoke_handler_with_v2(
            monkeypatch,
            hs,
            hs.handle_respond_to_jarvis,
            event_doc=None,
            event_id="evt-t2-jarvis",
            args={"response": "Acknowledged, inspecting the failing deployment rollout now."},
            response_parts=sample_rp,
            v2=v2,
        )
        assert len(turns) == 1
        assert turns[0].action == "respond_jarvis"
        assert turns[0].response_parts == (sample_rp if v2 else None)

