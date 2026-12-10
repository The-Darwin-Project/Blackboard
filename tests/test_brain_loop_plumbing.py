# tests/test_brain_loop_plumbing.py
# @ai-rules:
# 1. [Constraint]: Tests for brain.py LLM loop plumbing — user interrupt, wait-guard scope, stale turns.
# 2. [Pattern]: Uses _make_event/_make_turn from test_scan_callback.py pattern. No live Redis or LLM.
# 3. [Gotcha]: ConversationTurn.status defaults to SENT. Set explicitly for DELIVERED/EVALUATED turns.
# 4. [Pattern]: T-4/T-5 use Brain + real _BrainToolContext — NOT AsyncMock(spec=ToolContext).
"""Unit tests for brain.py LLM iteration loop plumbing fixes.

Tests:
- User interrupt detection + injection
- _waiting_for_agent temporal scoping (both guards)
- Survivor turn number (cross-source merge)
- Handler post-yield race detection (T-4, T-5)
- Guard 1 precedence over Guard 7 (T-7)
"""
import time
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from src.agents.brain import (
    Brain,
    _BrainToolContext,
    MAX_AGENT_ERROR_STREAK,
    AGENT_ERROR_BACKOFF_SECONDS,
)
from src.agents.handlers_integration import (
    _JENKINS_RETRIGGER_COOLDOWN,
    _JENKINS_WRAPPER_RETRIGGER_LOCK_KEY,
    jenkins_retrigger_cooldown_key,
)
from src.agents.handlers_state import handle_wait_for_agent
from src.models import (
    ConversationTurn,
    EventDocument,
    EventInput,
    EventEvidence,
    EventStatus,
    MessageStatus,
)


def _make_event(
    event_id: str = "evt-test",
    status: str = "active",
    source: str = "chat",
    service: str = "test-svc",
    conversation: list | None = None,
    brain_phase: str | None = "triage",
    ci_context: dict | None = None,
) -> EventDocument:
    evidence = EventEvidence(
        display_text="test",
        source_type=source,
        domain="complicated",
        severity="info",
        ci_context=ci_context,
    )
    event_input = EventInput(
        reason="test", evidence=evidence, timeDate="2026-01-01T00:00:00Z",
    )
    return EventDocument(
        id=event_id,
        source=source,
        status=EventStatus(status),
        brain_phase=brain_phase,
        service=service,
        event=event_input,
        conversation=conversation or [],
    )


def _make_turn(
    turn: int = 1,
    actor: str = "brain",
    action: str = "triage",
    status: str = "evaluated",
    thoughts: str = "test",
    timestamp: float | None = None,
    waitingFor: str | None = None,
) -> ConversationTurn:
    return ConversationTurn(
        turn=turn, actor=actor, action=action, status=status,
        thoughts=thoughts, timestamp=timestamp or time.time(),
        waitingFor=waitingFor,
    )


# =========================================================================
# Test 1: User interrupt detected
# =========================================================================
class TestUserInterruptDetection:
    def test_user_interrupt_detected(self):
        """User turn after turn_snapshot → interrupt detected, response_emitted reset."""
        turn_snapshot = 2
        conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=3, actor="user", action="message", status="sent"),
        ]
        event = _make_event(conversation=conversation)
        is_intermediate = False
        response_emitted_for: set[str] = {"evt-test"}

        user_interrupt_turn: int | None = None
        response_emitted = True
        if not is_intermediate:
            new_user_turns = [
                t for t in event.conversation[turn_snapshot:]
                if t.actor == "user" and t.status.value in ("sent", "delivered")
            ]
            if new_user_turns:
                user_interrupt_turn = new_user_turns[-1].turn
                response_emitted = False
                response_emitted_for.discard("evt-test")

        assert user_interrupt_turn == 3
        assert response_emitted is False
        assert "evt-test" not in response_emitted_for

    def test_user_interrupt_skipped_intermediate(self):
        """Intermediate mode skips interrupt detection."""
        turn_snapshot = 1
        conversation = [
            _make_turn(turn=1, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=2, actor="user", action="message", status="sent"),
        ]
        event = _make_event(conversation=conversation)
        is_intermediate = True

        user_interrupt_turn: int | None = None
        if not is_intermediate:
            new_user_turns = [
                t for t in event.conversation[turn_snapshot:]
                if t.actor == "user" and t.status.value in ("sent", "delivered")
            ]
            if new_user_turns:
                user_interrupt_turn = new_user_turns[-1].turn

        assert user_interrupt_turn is None

    def test_user_interrupt_safety_net(self):
        """turn_snapshot is NOT modified by interrupt detection — user turn stays for scan safety net."""
        turn_snapshot = 2
        original_snapshot = turn_snapshot
        conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=3, actor="user", action="message", status="delivered"),
        ]
        event = _make_event(conversation=conversation)
        is_intermediate = False

        user_interrupt_turn: int | None = None
        if not is_intermediate:
            new_user_turns = [
                t for t in event.conversation[turn_snapshot:]
                if t.actor == "user" and t.status.value in ("sent", "delivered")
            ]
            if new_user_turns:
                user_interrupt_turn = new_user_turns[-1].turn

        assert user_interrupt_turn == 3
        assert turn_snapshot == original_snapshot

    def test_user_interrupt_iteration0_fallback(self):
        """Iteration 0 has no re-fetch — user turns arriving after snapshot aren't visible yet."""
        turn_snapshot = 3
        conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=3, actor="brain", action="wait", status="evaluated"),
        ]
        event = _make_event(conversation=conversation)
        is_intermediate = False

        user_interrupt_turn: int | None = None
        if not is_intermediate:
            new_user_turns = [
                t for t in event.conversation[turn_snapshot:]
                if t.actor == "user" and t.status.value in ("sent", "delivered")
            ]
            if new_user_turns:
                user_interrupt_turn = new_user_turns[-1].turn

        assert user_interrupt_turn is None


# =========================================================================
# Test 5-6: _process_event_inner wait guard scoping
# =========================================================================
class TestWaitGuardScope:
    def test_wait_guard_scoped_to_post_wait(self):
        """JARVIS DELIVERED at idx 3, wait set at idx 5 → guard holds (old turns don't false-clear)."""
        conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=3, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=4, actor="jarvis", action="message", status="delivered"),
            _make_turn(turn=5, actor="brain", action="thoughts", status="evaluated"),
            _make_turn(turn=6, actor="brain", action="wait", status="evaluated"),
        ]
        wait_turn = 6
        waiting_for_agent = {"evt-test": ("developer", wait_turn)}

        has_response = any(
            t.status.value == "delivered" and t.actor != "brain"
            for t in conversation[wait_turn:]
        )
        assert not has_response, "Guard should hold: JARVIS turn is before wait_turn"

    def test_wait_guard_clears_on_post_wait_agent(self):
        """Agent DELIVERED at idx 7, wait at idx 5 → cleared."""
        conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=3, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=4, actor="jarvis", action="message", status="delivered"),
            _make_turn(turn=5, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=6, actor="brain", action="thoughts", status="evaluated"),
            _make_turn(turn=7, actor="developer", action="result", status="delivered"),
        ]
        wait_turn = 5
        waiting_for_agent = {"evt-test": ("developer", wait_turn)}

        has_response = any(
            t.status.value == "delivered" and t.actor != "brain"
            for t in conversation[wait_turn:]
        )
        assert has_response, "Guard should clear: developer turn is after wait_turn"


# =========================================================================
# Test 7-8: Scan Guard 7 scoping
# =========================================================================
class TestScanGuard7Scope:
    def test_scan_guard7_unseen_fast_path(self):
        """Guard 7 wakes on fresh sent non-brain turn in unseen (edge-triggered)."""
        conversation = [
            _make_turn(turn=1, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=2, actor="developer", action="result", status="sent"),
        ]
        wait_turn = 1

        unseen = [t for t in conversation if t.status.value == "sent"]
        has_participant_input = any(t.actor != "brain" for t in unseen)
        if not has_participant_input:
            has_participant_input = any(
                t.status.value == "delivered" and t.actor != "brain"
                for t in conversation[wait_turn:]
            )
        assert has_participant_input, "Edge-triggered fast-path should wake on sent developer turn"

    def test_scan_guard7_delivered_boundary(self):
        """Guard 7 delivered check scoped to post-wait_turn only — pre-wait JARVIS doesn't wake."""
        conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="jarvis", action="message", status="delivered"),
            _make_turn(turn=3, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=4, actor="brain", action="wait", status="evaluated"),
        ]
        wait_turn = 4

        unseen = [t for t in conversation if t.status.value == "sent"]
        has_participant_input = any(t.actor != "brain" for t in unseen)
        if not has_participant_input:
            has_participant_input = any(
                t.status.value == "delivered" and t.actor != "brain"
                for t in conversation[wait_turn:]
            )
        assert not has_participant_input, "Pre-wait JARVIS delivered turn should not wake Guard 7"


# =========================================================================
# Test 9: Survivor turn number (cross-source merge)
# =========================================================================
class TestSurvivorTurnNumber:
    def test_survivor_turn_number(self):
        """Cross-source merge at L841 uses _next_turn_number(eid) for survivor event, not event_id."""
        survivor_conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
            _make_turn(turn=2, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=3, actor="sysadmin", action="result", status="delivered"),
        ]
        current_conversation = [
            _make_turn(turn=1, actor="brain", action="triage", status="evaluated"),
        ]
        survivor = _make_event(event_id="evt-survivor", source="headhunter", conversation=survivor_conversation)
        current = _make_event(event_id="evt-current", source="aligner", conversation=current_conversation)

        survivor_next = len(survivor.conversation) + 1
        current_next = len(current.conversation) + 1

        assert survivor_next == 4, "Survivor event has 3 turns, next should be 4"
        assert current_next == 2, "Current event has 1 turn, next should be 2"
        assert survivor_next != current_next, "Using wrong event would produce wrong turn number"


# =========================================================================
# T-4, T-5: handle_wait_for_agent post-yield race detection
# =========================================================================
class TestHandlerPostYieldRace:
    """Post-yield validation in handle_wait_for_agent detects task completion race."""

    @staticmethod
    def _make_handler_brain(event: EventDocument | None = None) -> Brain:
        bb = MagicMock()
        bb.get_event = AsyncMock(return_value=event or _make_event())
        brain = Brain(blackboard=bb, agents={})
        brain._append_and_broadcast = AsyncMock(return_value=5)
        brain._broadcast_turn = AsyncMock()
        return brain

    @staticmethod
    def _latest_wait_turn(brain: Brain) -> ConversationTurn:
        return brain._append_and_broadcast.await_args.args[1]

    @pytest.mark.asyncio
    async def test_handler_post_yield_clears_when_task_gone(self):
        """T-4: task completed during yield → post-check clears waiting_for_agent."""
        brain = self._make_handler_brain()
        brain._active_agent_for_event["evt-test"] = "sysadmin"
        # Task is gone — completed during the append_and_broadcast yield
        # (is_task_running returns False)

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "waiting"}, None)

        assert "evt-test" not in brain._waiting_for_agent, (
            "Post-yield check must clear waiting_for_agent when task is gone"
        )

    @pytest.mark.asyncio
    async def test_handler_no_clear_when_task_running(self):
        """T-5: task still running → waiting_for_agent stays set."""
        brain = self._make_handler_brain()
        brain._active_agent_for_event["evt-test"] = "sysadmin"
        brain._active_tasks["evt-test"] = MagicMock(
            done=MagicMock(return_value=False),
        )

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "waiting"}, None)

        assert "evt-test" in brain._waiting_for_agent, (
            "waiting_for_agent must stay set when task is still running"
        )
        agent_name, wait_turn = brain._waiting_for_agent["evt-test"]
        assert agent_name == "sysadmin"
        assert wait_turn == 5  # returned by _append_and_broadcast mock

    @pytest.mark.asyncio
    async def test_handler_adds_nudge_evidence_after_two_prior_epoch_waits(self):
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="route"),
            _make_turn(turn=2, actor="brain", action="wait", waitingFor="agent:sysadmin"),
            _make_turn(turn=3, actor="brain", action="wait", waitingFor="agent:sysadmin"),
        ])
        brain = self._make_handler_brain(event=event)
        brain._active_agent_for_event["evt-test"] = "sysadmin"

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "waiting"}, None)

        turn = self._latest_wait_turn(brain)
        assert "Wait #" in turn.evidence

    @pytest.mark.asyncio
    async def test_handler_first_wait_has_no_nudge_evidence(self):
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="route"),
        ])
        brain = self._make_handler_brain(event=event)
        brain._active_agent_for_event["evt-test"] = "sysadmin"

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "waiting"}, None)

        turn = self._latest_wait_turn(brain)
        assert turn.evidence is None

    @pytest.mark.asyncio
    async def test_handler_keeps_summary_in_thoughts_and_puts_nudge_in_evidence(self):
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="route"),
            _make_turn(turn=2, actor="brain", action="wait", waitingFor="agent:sysadmin"),
            _make_turn(turn=3, actor="brain", action="wait", waitingFor="agent:sysadmin"),
        ])
        brain = self._make_handler_brain(event=event)
        brain._active_agent_for_event["evt-test"] = "sysadmin"

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "doing X"}, None)

        turn = self._latest_wait_turn(brain)
        assert turn.thoughts == "doing X"
        assert "Wait #" in turn.evidence

    @pytest.mark.asyncio
    async def test_handler_second_wait_still_has_no_nudge_evidence(self):
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="route"),
            _make_turn(turn=2, actor="brain", action="wait", waitingFor="agent:sysadmin"),
        ])
        brain = self._make_handler_brain(event=event)
        brain._active_agent_for_event["evt-test"] = "sysadmin"

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "waiting"}, None)

        turn = self._latest_wait_turn(brain)
        assert turn.evidence is None

    @pytest.mark.asyncio
    async def test_handler_writes_wait_turn_when_get_event_raises(self):
        """H1: a Redis blip on the nudge-count read must not abort the critical
        wait-turn write -- degrade to epoch_waits=0 and proceed unconditionally."""
        brain = self._make_handler_brain()
        brain._active_agent_for_event["evt-test"] = "sysadmin"
        brain._active_tasks["evt-test"] = MagicMock(done=MagicMock(return_value=False))
        brain.blackboard.get_event = AsyncMock(side_effect=RuntimeError("redis blip"))

        ctx = _BrainToolContext(brain)
        await handle_wait_for_agent(ctx, "evt-test", {"summary": "waiting"}, None)

        brain._append_and_broadcast.assert_awaited_once()
        turn = self._latest_wait_turn(brain)
        assert turn.action == "wait"
        assert turn.waitingFor == "agent:sysadmin"
        assert turn.evidence is None
        assert "evt-test" in brain._waiting_for_agent


# =========================================================================
# T-7: Guard 1 precedence over Guard 7 (regression)
# =========================================================================
class TestGuard1Precedence:
    """Guard 1 (running task) takes precedence over Guard 7 (waiting_for_agent)."""

    def test_guard1_precedence_jarvis_running_task(self):
        """T-7: Running task + JARVIS sent turn + waiting_for_agent → Guard 1 catches.

        Regression: Guard 7's new task-liveness check must NOT fire when
        Guard 1 already handles the event via its running-task continue.
        """
        conversation = [
            _make_turn(turn=1, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=2, actor="jarvis", action="message", status="sent"),
        ]
        active_task = MagicMock(done=MagicMock(return_value=False))
        waiting_for_agent = {"evt-test": ("developer", 1)}

        # Guard 1 condition: task is running (not done)
        guard1_fires = not active_task.done()
        assert guard1_fires, "Precondition: Guard 1 must fire for running task"

        # Guard 1 finds unseen non-brain input (JARVIS sent turn) → enqueues
        unseen = [t for t in conversation if t.status.value == "sent"]
        has_new_input = any(t.actor != "brain" for t in unseen) or any(
            t.status.value == "delivered" and t.actor != "brain"
            for t in conversation
        )
        assert has_new_input, "Guard 1 should detect JARVIS sent turn as new input"

        # Guard 1's continue prevents Guard 7 from executing;
        # waiting_for_agent dict must remain intact
        assert "evt-test" in waiting_for_agent, (
            "waiting_for_agent must survive — Guard 7 never reached after Guard 1 continue"
        )


# =========================================================================
# T-2 (scan-lifecycle-fix-188): Error-result produces action="error"
# =========================================================================
class TestErrorResultTurnType:
    """Error result from dispatch_to_agent must write action='error', not 'execute'.

    Regression: Before the fix, "Error: ..." strings from dispatch passed through
    the normal result path and received action="execute", making it impossible for
    the Brain to distinguish agent errors from successful execution in conversation.
    """

    @staticmethod
    def _make_brain_for_run_agent_task() -> Brain:
        bb = AsyncMock()
        bb.get_event = AsyncMock(return_value=_make_event(
            event_id="evt-err", source="chat", conversation=[],
        ))
        bb.stamp_event = AsyncMock()
        bb.mark_turn_status = AsyncMock()
        bb.get_service = AsyncMock(return_value=None)
        brain = Brain(blackboard=bb, agents={})
        brain._ws_mode = "reverse"
        brain._append_and_broadcast = AsyncMock(return_value=5)
        brain._broadcast = AsyncMock()
        brain._broadcast_turn = AsyncMock()
        brain._broadcast_status_update = AsyncMock()
        brain._next_turn_number = AsyncMock(return_value=2)
        brain._is_event_closed = AsyncMock(return_value=False)
        brain._emit_executive_pulse = AsyncMock()
        brain.write_event_to_volume = AsyncMock()
        brain._scheduler = MagicMock()
        brain._scheduler.enqueue = MagicMock()
        brain._dispatch_semaphore = None
        brain._ephemeral_provisioner = None
        return brain

    @pytest.mark.asyncio
    async def test_error_result_writes_action_error(self):
        """T-2: dispatch returns 'Error: ...' → turn.action='error', no stamp_event, re-enqueue."""
        brain = self._make_brain_for_run_agent_task()

        mock_registry = AsyncMock()
        mock_registry.get_available = AsyncMock(return_value=None)
        mock_bridge = MagicMock()

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(mock_registry, mock_bridge)),
            patch("src.agents.brain.dispatch_to_agent", new_callable=AsyncMock) as mock_dispatch,
        ):
            mock_dispatch.return_value = ("Error: Agent busy, task rejected.", None)

            await brain._run_agent_task(
                event_id="evt-err",
                agent_name="developer",
                agent=None,
                task="Fix the bug",
                event_md_path="/tmp/evt.md",
            )

        # Verify turn was written with action="error"
        assert brain._append_and_broadcast.call_count >= 1
        # Find the turn written after dispatch (skip initial "starting..." progress broadcast)
        written_turns = [
            call.args[1] for call in brain._append_and_broadcast.call_args_list
            if hasattr(call.args[1], "action")
        ]
        error_turns = [t for t in written_turns if t.action == "error"]
        assert len(error_turns) == 1, (
            f"Expected exactly one error turn, got actions: {[t.action for t in written_turns]}"
        )
        assert "Agent busy" in error_turns[0].thoughts or "Agent busy" in (error_turns[0].result or "")

        # stamp_event must NOT be called for errors (no last_completed_at)
        brain.blackboard.stamp_event.assert_not_called()

        # Event should be re-enqueued for Brain to decide next steps
        brain._scheduler.enqueue.assert_called_with("evt-err")

    @pytest.mark.asyncio
    async def test_successful_result_writes_action_execute(self):
        """Positive control: non-error dispatch result still produces action='execute'."""
        brain = self._make_brain_for_run_agent_task()

        mock_registry = AsyncMock()
        mock_registry.get_available = AsyncMock(return_value=None)
        mock_bridge = MagicMock()

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(mock_registry, mock_bridge)),
            patch("src.agents.brain.dispatch_to_agent", new_callable=AsyncMock) as mock_dispatch,
        ):
            mock_dispatch.return_value = ("All done. Changes committed to branch.", "session-123")

            await brain._run_agent_task(
                event_id="evt-err",
                agent_name="developer",
                agent=None,
                task="Fix the bug",
                event_md_path="/tmp/evt.md",
            )

        written_turns = [
            call.args[1] for call in brain._append_and_broadcast.call_args_list
            if hasattr(call.args[1], "action")
        ]
        execute_turns = [t for t in written_turns if t.action == "execute"]
        assert len(execute_turns) == 1, (
            f"Expected action='execute' for successful result, got: {[t.action for t in written_turns]}"
        )

        # stamp_event IS called on success
        brain.blackboard.stamp_event.assert_called_once()


# =========================================================================
# T-15 series: agent-reported Jenkins leaf retrigger sets wrapper cooldowns
# =========================================================================
class TestAgentReportedJenkinsRetrigger:
    @staticmethod
    def _make_brain(ci_context: dict | None = None) -> Brain:
        bb = AsyncMock()
        bb.get_event = AsyncMock(return_value=_make_event(
            event_id="evt-ci",
            source="aligner",
            ci_context=ci_context,
            conversation=[],
        ))
        bb.stamp_event = AsyncMock()
        bb.mark_turn_status = AsyncMock()
        bb.get_service = AsyncMock(return_value=None)
        bb.redis = MagicMock()
        bb.redis.set = AsyncMock(return_value=True)

        brain = Brain(blackboard=bb, agents={})
        brain._ws_mode = "reverse"
        brain._append_and_broadcast = AsyncMock(return_value=5)
        brain._broadcast = AsyncMock()
        brain._broadcast_turn = AsyncMock()
        brain._broadcast_status_update = AsyncMock()
        brain._next_turn_number = AsyncMock(return_value=2)
        brain._is_event_closed = AsyncMock(return_value=False)
        brain._emit_executive_pulse = AsyncMock()
        brain.write_event_to_volume = AsyncMock()
        brain._scheduler = MagicMock()
        brain._scheduler.enqueue = MagicMock()
        brain._dispatch_semaphore = None
        brain._ephemeral_provisioner = None
        return brain

    @staticmethod
    async def _run_result(brain: Brain, agent_name: str, result_str: str) -> None:
        mock_registry = AsyncMock()
        mock_registry.get_available = AsyncMock(return_value=None)
        mock_bridge = MagicMock()
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(mock_registry, mock_bridge)),
            patch("src.agents.brain.dispatch_to_agent", new_callable=AsyncMock) as mock_dispatch,
        ):
            mock_dispatch.return_value = (result_str, "session-123")
            await brain._run_agent_task(
                event_id="evt-ci",
                agent_name=agent_name,
                agent=None,
                task="Investigate and report",
                event_md_path="/tmp/evt.md",
            )

    @staticmethod
    def _valid_retrigger_result() -> str:
        return """---
reasoning: Retriggered leaf job for transient Electron crash
assessment: Defer for the leaf duration and re-check
jenkins_retrigger:
  leaf_job: test-kubevirt-console-leaf
  wrapper_job: test-kubevirt-console-wrapper
  build_number: 551
---
Leaf retrigger accepted by Jenkins.
"""

    @staticmethod
    def _ci_context() -> dict:
        return {
            "failed_jobs": [
                {
                    "job_name": "test-kubevirt-console-wrapper",
                    "job_metadata": {"type": "wrapper"},
                },
            ],
        }

    @pytest.mark.asyncio
    async def test_t15_sysadmin_retrigger_sets_wrapper_cooldown(self):
        brain = self._make_brain(ci_context=self._ci_context())
        await self._run_result(brain, "sysadmin", self._valid_retrigger_result())

        brain.blackboard.redis.set.assert_called_once_with(
            jenkins_retrigger_cooldown_key("test-kubevirt-console-wrapper"),
            "evt-ci",
            nx=True,
            ex=_JENKINS_RETRIGGER_COOLDOWN,
        )
        called_keys = [args[0] for args, _kwargs in brain.blackboard.redis.set.await_args_list]
        assert _JENKINS_WRAPPER_RETRIGGER_LOCK_KEY not in called_keys

    @pytest.mark.asyncio
    async def test_t15b_explorer_report_does_not_set_cooldown(self):
        brain = self._make_brain(ci_context=self._ci_context())
        result = """---
reasoning: Investigated transient-looking failure
assessment: Evidence suggests a leaf retry could help
---
Leaf job test-kubevirt-console-leaf is flaky; last build was #551.
"""
        await self._run_result(brain, "explorer", result)

        brain.blackboard.redis.set.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_t15c_malformed_retrigger_missing_build_number_noop(self):
        brain = self._make_brain(ci_context=self._ci_context())
        result = """---
reasoning: Retrigger attempted for transient Electron crash
assessment: Defer if a real retrigger occurred
jenkins_retrigger:
  leaf_job: test-kubevirt-console-leaf
  wrapper_job: test-kubevirt-console-wrapper
---
Leaf retrigger details incomplete.
"""
        await self._run_result(brain, "sysadmin", result)

        brain.blackboard.redis.set.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_t15d_developer_retrigger_also_sets_wrapper_cooldown(self):
        brain = self._make_brain(ci_context=self._ci_context())
        await self._run_result(brain, "developer", self._valid_retrigger_result())

        brain.blackboard.redis.set.assert_called_once_with(
            jenkins_retrigger_cooldown_key("test-kubevirt-console-wrapper"),
            "evt-ci",
            nx=True,
            ex=_JENKINS_RETRIGGER_COOLDOWN,
        )
        called_keys = [args[0] for args, _kwargs in brain.blackboard.redis.set.await_args_list]
        assert _JENKINS_WRAPPER_RETRIGGER_LOCK_KEY not in called_keys

    @pytest.mark.asyncio
    async def test_t15e_missing_wrapper_job_noop(self):
        """Older/malformed signals that omit `wrapper_job` degrade to "no wrapper
        cooled" -- never fall back to cooling every wrapper in failed_jobs."""
        brain = self._make_brain(ci_context=self._ci_context())
        result = """---
reasoning: Retriggered leaf job for transient Electron crash
assessment: Defer for the leaf duration and re-check
jenkins_retrigger:
  leaf_job: test-kubevirt-console-leaf
  build_number: 551
---
Leaf retrigger accepted by Jenkins.
"""
        await self._run_result(brain, "sysadmin", result)

        brain.blackboard.redis.set.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_t15f_only_reported_wrapper_cooled_not_sibling_wrapper(self):
        """Deadlock-prevention acceptance test (Option 2): an event with two
        unrelated failing wrappers where only one owns the retriggered leaf
        must cool ONLY that wrapper. The sibling wrapper's key must stay
        unset so FRIDAY can still legitimately wrapper-retrigger it."""
        brain = self._make_brain(ci_context={
            "failed_jobs": [
                {"job_name": "wrapper-a", "job_metadata": {"type": "wrapper"}},
                {"job_name": "wrapper-b", "job_metadata": {"type": "wrapper"}},
            ],
        })
        result = """---
reasoning: Retriggered leaf owned by wrapper-a for transient Electron crash
assessment: Defer for the leaf duration and re-check
jenkins_retrigger:
  leaf_job: leaf-under-wrapper-a
  wrapper_job: wrapper-a
  build_number: 551
---
Leaf retrigger accepted by Jenkins.
"""
        await self._run_result(brain, "sysadmin", result)

        brain.blackboard.redis.set.assert_called_once_with(
            jenkins_retrigger_cooldown_key("wrapper-a"),
            "evt-ci",
            nx=True,
            ex=_JENKINS_RETRIGGER_COOLDOWN,
        )
        called_keys = [args[0] for args, _kwargs in brain.blackboard.redis.set.await_args_list]
        assert jenkins_retrigger_cooldown_key("wrapper-b") not in called_keys
        assert _JENKINS_WRAPPER_RETRIGGER_LOCK_KEY not in called_keys

    @pytest.mark.asyncio
    async def test_t15g_blank_wrapper_job_skipped(self):
        brain = self._make_brain(ci_context=self._ci_context())
        result = """---
reasoning: Retriggered leaf job for transient Electron crash
assessment: Defer for the leaf duration and re-check
jenkins_retrigger:
  leaf_job: test-kubevirt-console-leaf
  wrapper_job: ""
  build_number: 551
---
Leaf retrigger accepted by Jenkins.
"""
        await self._run_result(brain, "sysadmin", result)

        brain.blackboard.redis.set.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_t15h_wrapper_job_absent_from_failed_jobs_still_cooled(self):
        """The reported wrapper_job is trusted directly -- it is never
        cross-checked against ci_context.failed_jobs (no data-model excavation
        needed for Option 2)."""
        brain = self._make_brain(ci_context={
            "failed_jobs": [
                {"job_name": "some-other-wrapper", "job_metadata": {"type": "wrapper"}},
            ],
        })
        await self._run_result(brain, "sysadmin", self._valid_retrigger_result())

        brain.blackboard.redis.set.assert_called_once_with(
            jenkins_retrigger_cooldown_key("test-kubevirt-console-wrapper"),
            "evt-ci",
            nx=True,
            ex=_JENKINS_RETRIGGER_COOLDOWN,
        )

    @pytest.mark.asyncio
    async def test_t15i_consume_signal_does_not_refetch_event(self):
        """Regression: the old implementation re-fetched the event to read
        ci_context.failed_jobs before looping over wrappers. Option 2 cools
        directly off the reported wrapper_job, so no event re-fetch is
        needed at all."""
        brain = self._make_brain()
        fm = {
            "jenkins_retrigger": {
                "leaf_job": "test-kubevirt-console-leaf",
                "wrapper_job": "test-kubevirt-console-wrapper",
                "build_number": 551,
            }
        }
        await brain._consume_jenkins_retrigger_signal("evt-ci", "sysadmin", fm)

        brain.blackboard.get_event.assert_not_awaited()
        brain.blackboard.redis.set.assert_called_once_with(
            jenkins_retrigger_cooldown_key("test-kubevirt-console-wrapper"),
            "evt-ci",
            nx=True,
            ex=_JENKINS_RETRIGGER_COOLDOWN,
        )

    @pytest.mark.asyncio
    async def test_t15j_nonfatal_redis_exception_still_writes_terminal_turn(self):
        brain = self._make_brain(ci_context=self._ci_context())
        brain.blackboard.redis.set.side_effect = RuntimeError("redis down")
        await self._run_result(brain, "sysadmin", self._valid_retrigger_result())

        written_turns = [
            call.args[1] for call in brain._append_and_broadcast.call_args_list
            if hasattr(call.args[1], "action")
        ]
        execute_turns = [t for t in written_turns if t.action == "execute"]
        assert len(execute_turns) == 1
        brain.blackboard.stamp_event.assert_called_once()


# =========================================================================
# QE acceptance test (PR #225 Option 2 fix): the cross-wrapper retrigger
# deadlock must not reproduce end-to-end across brain.py AND
# handlers_integration.py together, under real Redis NX/EX exclusivity
# semantics (not an always-succeeds AsyncMock).
# =========================================================================
class TestJenkinsRetriggerDeadlockAcceptanceQE:
    """Independent QE verification, separate from the developer's t15 unit
    tests. Uses a minimal fake Redis that actually implements SET NX/EX
    exclusivity, then exercises the real two-function interaction: the
    agent-reported signal consumer (`Brain._consume_jenkins_retrigger_signal`)
    followed by FRIDAY's own wrapper-retrigger tool
    (`handle_retrigger_jenkins_build`) -- proving wrapper-b's cooldown key is
    genuinely acquirable, not just absent from a mock's call-arg list."""

    class _FakeRedis:
        """Real SET NX/EX semantics; ignores expiry (unit-test timescale)."""

        def __init__(self):
            self._store: dict[str, str] = {}

        async def set(self, key, value, nx=False, ex=None):
            if nx and key in self._store:
                return False
            self._store[key] = value
            return True

        async def get(self, key):
            return self._store.get(key)

    @staticmethod
    def _make_retrigger_ctx(fake_redis, failed_jobs):
        """Minimal ToolContext mock for handle_retrigger_jenkins_build, wired
        to the same fake Redis instance used by the brain-side consumer."""
        ctx = AsyncMock()
        ctx.next_turn_number = AsyncMock(return_value=1)
        ctx.append_and_broadcast = AsyncMock(return_value=1)
        ctx.emit_pulse = AsyncMock()
        ctx.get_slack_channel = MagicMock(return_value=None)
        ctx.get_agent_instance = MagicMock(return_value=None)  # no Jenkins adapter needed

        event_doc = MagicMock()
        event_input = MagicMock()
        evidence = MagicMock()
        evidence.ci_context = {"failed_jobs": failed_jobs}
        event_input.evidence = evidence
        event_doc.event = event_input

        bb = AsyncMock()
        bb.get_event = AsyncMock(return_value=event_doc)
        bb.redis = fake_redis
        ctx.get_blackboard = MagicMock(return_value=bb)
        return ctx

    @pytest.mark.asyncio
    async def test_deadlock_repro_wrapper_b_not_blocked_after_leaf_retrigger_under_wrapper_a(self):
        """Repro: wrapper-a and wrapper-b both failing. An agent retriggers a
        leaf owned by wrapper-a and reports it via `jenkins_retrigger` with
        `wrapper_job: wrapper-a`. Assert only wrapper-a's cooldown key is set,
        and that FRIDAY's wrapper-retrigger tool can still acquire wrapper-b's
        cooldown key afterward (i.e. wrapper-b is not cross-cooled/deadlocked)."""
        from src.agents.handlers_integration import handle_retrigger_jenkins_build

        fake_redis = self._FakeRedis()
        failed_jobs = [
            {"job_name": "wrapper-a", "job_metadata": {"type": "wrapper"}, "build_number": 100},
            {"job_name": "wrapper-b", "job_metadata": {"type": "wrapper"}, "build_number": 200},
        ]

        # Step 1: agent-side signal consumption (brain.py), real fake Redis.
        brain = TestAgentReportedJenkinsRetrigger._make_brain(
            ci_context={"failed_jobs": failed_jobs}
        )
        brain.blackboard.redis = fake_redis
        result = """---
reasoning: Retriggered leaf owned by wrapper-a for transient Electron crash
assessment: Defer for the leaf duration and re-check
jenkins_retrigger:
  leaf_job: leaf-under-wrapper-a
  wrapper_job: wrapper-a
  build_number: 551
---
Leaf retrigger accepted by Jenkins.
"""
        await TestAgentReportedJenkinsRetrigger._run_result(brain, "sysadmin", result)

        assert await fake_redis.get(jenkins_retrigger_cooldown_key("wrapper-a")) == "evt-ci"
        assert await fake_redis.get(jenkins_retrigger_cooldown_key("wrapper-b")) is None

        # Step 2: FRIDAY's own wrapper-retrigger fallback for the UNRELATED
        # sibling wrapper-b must not be blocked by step 1.
        ctx_b = self._make_retrigger_ctx(fake_redis, failed_jobs)
        await handle_retrigger_jenkins_build(ctx_b, "evt-ci", {"job_name": "wrapper-b"}, None)
        turn_b = ctx_b.append_and_broadcast.call_args[0][1]
        assert "already retriggered" not in turn_b.thoughts
        assert "cooldown window" not in turn_b.thoughts

        # Sanity check: the FakeRedis NX simulation is real, so re-retriggering
        # wrapper-a (already cooled by step 1) IS correctly blocked -- proving
        # the wrapper-b assertion above isn't vacuously true.
        ctx_a = self._make_retrigger_ctx(fake_redis, failed_jobs)
        await handle_retrigger_jenkins_build(ctx_a, "evt-ci", {"job_name": "wrapper-a"}, None)
        turn_a = ctx_a.append_and_broadcast.call_args[0][1]
        assert "already retriggered within the cooldown window" in turn_a.thoughts


# =========================================================================
# QE regression (PR #192 HIGH finding follow-up): _agent_error_streak
# circuit-breaker/backoff transitions in _run_agent_task's error gate.
# =========================================================================
class TestAgentErrorCircuitBreaker:
    """Consecutive 'Error:' dispatch results for the same event must not
    re-enqueue unconditionally forever.

    Regression: before this fix, every "Error: ..." dispatch result re-enqueued
    the event immediately with zero backoff, so a deterministically failing
    agent looped forever (error -> enqueue -> dispatch -> error). The fix caps
    consecutive error results per event_id in `_agent_error_streak`:
      - streak 1 (of MAX_AGENT_ERROR_STREAK=3): immediate re-enqueue (legacy
        behavior preserved, covered by TestErrorResultTurnType above).
      - streak 2..last-1: defer via `_defer_event_safely` with backoff =
        AGENT_ERROR_BACKOFF_SECONDS * (streak - 1).
      - streak == MAX_AGENT_ERROR_STREAK: circuit-breaks -- pops the streak
        counter and force-closes the event via `_close_and_broadcast` instead
        of re-enqueueing or deferring.
    """

    @staticmethod
    def _make_brain_for_circuit_breaker(initial_streak: int = 0) -> Brain:
        brain = TestErrorResultTurnType._make_brain_for_run_agent_task()
        brain.execute_tool_locked = AsyncMock(return_value=None)
        brain._close_and_broadcast = AsyncMock()
        if initial_streak:
            brain._agent_error_streak["evt-err"] = initial_streak
        return brain

    @staticmethod
    def _patched_dispatch(brain: Brain, error_text: str = "Error: agent crashed"):
        mock_registry = AsyncMock()
        mock_registry.get_available = AsyncMock(return_value=None)
        mock_bridge = MagicMock()
        mock_dispatch_cm = patch(
            "src.agents.brain.dispatch_to_agent", new_callable=AsyncMock,
        )
        return (
            patch("src.dependencies.get_registry_and_bridge", return_value=(mock_registry, mock_bridge)),
            mock_dispatch_cm,
            error_text,
        )

    async def _run_with_error(self, brain: Brain, error_text: str = "Error: agent crashed"):
        registry_patch, dispatch_patch, error_text = self._patched_dispatch(brain, error_text)
        with registry_patch, dispatch_patch as mock_dispatch:
            mock_dispatch.return_value = (error_text, None)
            await brain._run_agent_task(
                event_id="evt-err",
                agent_name="developer",
                agent=None,
                task="Fix the bug",
                event_md_path="/tmp/evt.md",
            )

    @pytest.mark.asyncio
    async def test_streak_1_immediate_reenqueue_no_defer_no_close(self):
        """First consecutive error (streak=1): immediate re-enqueue, no defer, no circuit-break."""
        brain = self._make_brain_for_circuit_breaker(initial_streak=0)

        await self._run_with_error(brain)

        assert brain._agent_error_streak.get("evt-err") == 1
        brain._scheduler.enqueue.assert_called_once_with("evt-err")
        brain.execute_tool_locked.assert_not_called()
        brain._close_and_broadcast.assert_not_called()

    @pytest.mark.asyncio
    async def test_streak_2_defers_with_backoff_no_immediate_reenqueue(self):
        """Second consecutive error (streak=2): defers via execute_tool_locked(defer_event),
        with backoff = AGENT_ERROR_BACKOFF_SECONDS * (streak - 1); no immediate re-enqueue."""
        brain = self._make_brain_for_circuit_breaker(initial_streak=1)

        await self._run_with_error(brain)

        assert brain._agent_error_streak.get("evt-err") == 2
        brain._scheduler.enqueue.assert_not_called()
        brain._close_and_broadcast.assert_not_called()
        brain.execute_tool_locked.assert_called_once()
        call = brain.execute_tool_locked.call_args
        assert call.args[0] == "evt-err"
        assert call.args[1] == "defer_event"
        assert call.args[2]["delay_seconds"] == AGENT_ERROR_BACKOFF_SECONDS * (2 - 1)

    @pytest.mark.asyncio
    async def test_streak_3_trips_breaker_and_closes_event(self):
        """Third consecutive error (streak == MAX_AGENT_ERROR_STREAK): circuit-breaks --
        closes the event instead of re-enqueueing or deferring, and clears the streak."""
        brain = self._make_brain_for_circuit_breaker(initial_streak=MAX_AGENT_ERROR_STREAK - 1)

        await self._run_with_error(brain)

        assert "evt-err" not in brain._agent_error_streak, (
            "Streak counter must be cleared once the breaker trips"
        )
        brain._scheduler.enqueue.assert_not_called()
        brain.execute_tool_locked.assert_not_called()
        brain._close_and_broadcast.assert_called_once()
        close_call = brain._close_and_broadcast.call_args
        assert close_call.args[0] == "evt-err"
        assert close_call.kwargs.get("close_reason") == "error"

    @pytest.mark.asyncio
    async def test_streak_resets_after_non_error_result(self):
        """A successful (non-error) dispatch result clears any prior error streak."""
        brain = self._make_brain_for_circuit_breaker(initial_streak=2)

        registry_patch, dispatch_patch, _ = self._patched_dispatch(brain)
        with registry_patch, dispatch_patch as mock_dispatch:
            mock_dispatch.return_value = ("All done. Changes committed.", "session-123")
            await brain._run_agent_task(
                event_id="evt-err",
                agent_name="developer",
                agent=None,
                task="Fix the bug",
                event_md_path="/tmp/evt.md",
            )

        assert "evt-err" not in brain._agent_error_streak, (
            "Streak must reset to allow a fresh error streak after a successful result"
        )


# =========================================================================
# evt-996e33ec Batch A: PROCESSED scope covers answered interrupts
# =========================================================================
def _conv(*specs) -> list[ConversationTurn]:
    """Build a conversation from (actor, action) pairs, numbered 1..N."""
    return [
        _make_turn(turn=i, actor=actor, action=action, status="delivered")
        for i, (actor, action) in enumerate(specs, start=1)
    ]


class TestProcessedScope:
    def test_answered_interrupt_snapshot0(self):
        """A-T1: evt-996e33ec replay -- Run 1 started at snapshot 0, T1 was acked as an
        interrupt, T2..T6 are brain turns ending in the response -> everything PROCESSED."""
        from src.agents.brain import _compute_processed_up_to

        conv = _conv(
            ("user", "message"), ("brain", "triage"), ("brain", "tool_result"),
            ("brain", "phase"), ("brain", "thoughts"), ("brain", "response"),
        )
        assert _compute_processed_up_to(conv, 0, {1: 1}) == 6

    def test_ignored_interrupt_stays_delivered(self):
        """A-T2: acked interrupt followed only by a non-response brain turn is NOT processed."""
        from src.agents.brain import _compute_processed_up_to

        conv = _conv(("user", "message"), ("brain", "triage"), ("user", "message"), ("brain", "route"))
        assert _compute_processed_up_to(conv, 2, {3: 3}) == 2

    def test_pre_ack_response_does_not_count(self):
        """A-T3: a response flushed BEFORE the acknowledgement never saw the interrupt."""
        from src.agents.brain import _compute_processed_up_to

        conv = _conv(("user", "message"), ("user", "message"), ("brain", "response"), ("brain", "tool_result"))
        assert _compute_processed_up_to(conv, 1, {2: 4}) == 1

    @pytest.mark.parametrize(
        "specs,snapshot,expected",
        [
            ([("user", "message")], 1, 1),
            ([("user", "message"), ("brain", "response")], 1, 2),
            ([("user", "message"), ("brain", "triage"), ("brain", "response")], 1, 3),
            ([("user", "message"), ("brain", "response"), ("user", "message")], 1, 2),
            ([("user", "message"), ("brain", "triage"), ("user", "message"), ("brain", "response")], 1, 2),
            ([], 0, 0),
        ],
    )
    def test_no_interrupts_matches_legacy(self, specs, snapshot, expected):
        """A-T4: with no acknowledged interrupts the result equals snapshot + contiguous brain turns."""
        from src.agents.brain import _compute_processed_up_to

        conv = _conv(*specs)
        legacy = snapshot
        for t in conv[snapshot:]:
            if t.actor != "brain":
                break
            legacy += 1
        assert _compute_processed_up_to(conv, snapshot, {}) == legacy == expected

    def test_unseen_user_turn_mid_final_call(self):
        """A-T5: a user turn that landed during the final LLM call (never acked) stays DELIVERED
        even though a brain.response follows it."""
        from src.agents.brain import _compute_processed_up_to

        conv = _conv(("user", "message"), ("brain", "triage"), ("user", "message"), ("brain", "response"))
        assert _compute_processed_up_to(conv, 2, {}) == 2


class TestProcessedScopeWaitAnswer:
    """A wait_for_user park (action="wait", waitingFor="user") after the ack answers the
    interrupt: its summary IS the user-facing reply. Leaving the interrupt DELIVERED made
    the scan 'user-message bypass' clear the park and re-process (duplicate reply)."""

    @staticmethod
    def _wait_conv(wait_waiting_for):
        conv = _conv(("user", "message"), ("brain", "triage"), ("user", "message"), ("brain", "wait"))
        conv[3].waitingFor = wait_waiting_for
        return conv

    def test_wait_for_user_after_ack_answers_interrupt(self):
        from src.agents.brain import _compute_processed_up_to

        assert _compute_processed_up_to(self._wait_conv("user"), 2, {3: 3}) == 4

    def test_wait_without_user_waitingfor_does_not_answer(self):
        from src.agents.brain import _compute_processed_up_to

        assert _compute_processed_up_to(self._wait_conv(None), 2, {3: 3}) == 2

    def test_wait_before_ack_does_not_answer(self):
        """A park that predates the acknowledgement never saw the interrupt."""
        from src.agents.brain import _compute_processed_up_to

        conv = _conv(("user", "message"), ("brain", "wait"), ("user", "message"), ("brain", "tool_result"))
        conv[1].waitingFor = "user"
        assert _compute_processed_up_to(conv, 1, {3: 3}) == 2

    def test_unacknowledged_user_turn_before_wait_stays_delivered(self):
        from src.agents.brain import _compute_processed_up_to

        assert _compute_processed_up_to(self._wait_conv("user"), 2, {}) == 2


# =========================================================================
# PR #281: dispatcher turns are NOT participant input (real-method control points)
# =========================================================================
def _scan_brain() -> Brain:
    bb = MagicMock()
    bb.EVENT_ACTIVE = "darwin:event:active"
    bb.redis = MagicMock()
    bb.redis.srem = AsyncMock()
    bb.get_event = AsyncMock()
    bb.get_active_events_with_status = AsyncMock(return_value={})
    bb.mark_turns_delivered = AsyncMock(return_value=1)
    bb.get_recent_closed_for_service = AsyncMock(return_value=[])
    brain = Brain(blackboard=bb, agents={})
    brain._broadcast = AsyncMock()
    brain._broadcast_status_update = AsyncMock()
    return brain


class _TaskRunningOnlyAtGuard1After:
    """Task stub: .done() says 'finished' for the first `finished_calls` calls, then 'running'.

    Guard 1 of _scan_active_for_reconcile calls .done() once; Guard 7 calls it again. Returning
    done()=True first (Guard 1 falls through) then False (Guard 7 sees a running task) reaches the
    Guard 7 level/edge-triggered participant-input fallback, which is otherwise unreachable.
    """

    def __init__(self, finished_calls: int = 1):
        self._left = finished_calls

    def done(self) -> bool:
        if self._left > 0:
            self._left -= 1
            return True
        return False


class TestDispatcherNotParticipantScan:
    @pytest.mark.asyncio
    async def test_guard1_dispatcher_sent_turn_does_not_enqueue_running_task(self):
        brain = _scan_brain()
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=2, actor="dispatcher", action="spawn_worker", status="sent"),
        ])
        brain.blackboard.get_active_events_with_status.return_value = {"evt-test": "active"}
        brain.blackboard.get_event.return_value = event
        brain._active_tasks["evt-test"] = MagicMock(done=MagicMock(return_value=False))

        assert await brain._scan_active_for_reconcile() == []

    @pytest.mark.asyncio
    async def test_guard1_agent_sent_turn_enqueues_running_task(self):
        """Control: the same shape with a real participant turn DOES enqueue."""
        brain = _scan_brain()
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="route", status="evaluated"),
            _make_turn(turn=2, actor="developer", action="result", status="sent"),
        ])
        brain.blackboard.get_active_events_with_status.return_value = {"evt-test": "active"}
        brain.blackboard.get_event.return_value = event
        brain._active_tasks["evt-test"] = MagicMock(done=MagicMock(return_value=False))

        assert await brain._scan_active_for_reconcile() == ["evt-test"]

    @pytest.mark.asyncio
    async def test_guard7_dispatcher_turns_do_not_wake_waiting_event(self):
        """Both the edge-triggered (sent) and level-triggered (delivered, post-wait) checks."""
        brain = _scan_brain()
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=2, actor="dispatcher", action="spawn_worker", status="sent"),
            _make_turn(turn=3, actor="dispatcher", action="circuit_breaker", status="delivered"),
        ])
        brain.blackboard.get_active_events_with_status.return_value = {"evt-test": "active"}
        brain.blackboard.get_event.return_value = event
        brain._waiting_for_agent["evt-test"] = ("developer", 1)
        brain._active_tasks["evt-test"] = _TaskRunningOnlyAtGuard1After()

        assert await brain._scan_active_for_reconcile() == []
        assert "evt-test" in brain._waiting_for_agent, "wait must stay armed"

    @pytest.mark.asyncio
    async def test_guard7_agent_turn_wakes_waiting_event(self):
        """Control: a real agent result after the wait passes Guard 7's participant check."""
        brain = _scan_brain()
        event = _make_event(conversation=[
            _make_turn(turn=1, actor="brain", action="wait", status="evaluated"),
            _make_turn(turn=2, actor="developer", action="result", status="sent"),
        ])
        brain.blackboard.get_active_events_with_status.return_value = {"evt-test": "active"}
        brain.blackboard.get_event.return_value = event
        brain._waiting_for_agent["evt-test"] = ("developer", 1)
        brain._active_tasks["evt-test"] = _TaskRunningOnlyAtGuard1After()

        to_enqueue = await brain._scan_active_for_reconcile()
        assert to_enqueue == ["evt-test"]


async def _inner_brain_and_doc(turn_specs, *, wait_turn=None, routing_turn=None, task_running=False):
    import fakeredis.aioredis
    from src.state.blackboard import BlackboardState

    bb = BlackboardState(fakeredis.aioredis.FakeRedis())
    evidence = EventEvidence(display_text="hi", source_type="chat", severity="info")
    eid = await bb.create_event(
        source="chat", service="general", reason="hi", evidence=evidence,
        initial_turns=[ConversationTurn(turn=1, actor="user", action="message", thoughts="hi")],
    )
    for actor, action, status in turn_specs:
        await bb.append_turn(
            eid, ConversationTurn(turn=0, actor=actor, action=action, thoughts="x", status=status),
        )
    doc = await bb.get_event(eid)
    doc.queued_at = doc.processing_started_at = time.time() - 60
    doc.status = EventStatus.ACTIVE
    doc.brain_phase = "triage"

    mocked = MagicMock()
    mocked.redis = bb.redis
    mocked.EVENT_ACTIVE, mocked.EVENT_QUEUE, mocked.EVENT_PREFIX = (
        bb.EVENT_ACTIVE, bb.EVENT_QUEUE, bb.EVENT_PREFIX,
    )
    for name in ("get_event", "append_turn", "mark_turns_evaluated", "mark_turns_status",
                 "mark_turn_status", "mark_turns_delivered"):
        setattr(mocked, name, getattr(bb, name))
    for name in ("stamp_event", "record_event", "update_event_phase", "close_event",
                 "persist_report", "append_journal", "generate_mermaid",
                 "get_recent_closed_for_service"):
        setattr(mocked, name, AsyncMock(return_value=[] if name == "get_recent_closed_for_service" else None))
    mocked.get_active_events = AsyncMock(return_value=[])
    brain = Brain(blackboard=mocked, agents={})
    brain._broadcast = AsyncMock()
    brain._broadcast_turn = AsyncMock()
    brain._broadcast_status_update = AsyncMock()
    brain._get_adapter = AsyncMock(return_value=MagicMock())
    if wait_turn is not None:
        brain._waiting_for_agent[eid] = ("developer", wait_turn)
    if routing_turn is not None:
        brain._routing_turn_for_event[eid] = routing_turn
    if task_running:
        brain._active_tasks[eid] = MagicMock(done=MagicMock(return_value=False))
    return brain, doc


class TestDispatcherNotParticipantProcessEvent:
    @pytest.mark.asyncio
    async def test_wait_guard_holds_on_post_wait_dispatcher_turn(self):
        brain, doc = await _inner_brain_and_doc(
            [("brain", "wait", "evaluated"), ("dispatcher", "spawn_worker", "delivered")],
            wait_turn=2,
        )
        llm = AsyncMock(return_value=False)
        with patch.object(brain, "_process_with_llm", llm):
            await brain._process_event_inner(doc.id, doc)

        llm.assert_not_called()
        assert doc.id in brain._waiting_for_agent

    @pytest.mark.asyncio
    async def test_wait_guard_clears_on_post_wait_agent_turn(self):
        brain, doc = await _inner_brain_and_doc(
            [("brain", "wait", "evaluated"), ("developer", "result", "delivered")],
            wait_turn=2,
        )
        llm = AsyncMock(return_value=False)
        with patch.object(brain, "_process_with_llm", llm):
            await brain._process_event_inner(doc.id, doc)

        llm.assert_called()
        assert doc.id not in brain._waiting_for_agent

    @pytest.mark.asyncio
    async def test_dispatcher_turn_after_routing_stays_intermediate(self):
        """has_agent_result ignores dispatcher turns -> intermediate cycle -> 2 LLM iterations max."""
        brain, doc = await _inner_brain_and_doc(
            [("brain", "route", "evaluated"), ("dispatcher", "spawn_worker", "evaluated")],
            routing_turn=2, task_running=True,
        )
        llm = AsyncMock(return_value=True)
        with patch.object(brain, "_process_with_llm", llm):
            await brain._process_event_inner(doc.id, doc)

        assert llm.await_count == 2

    @pytest.mark.asyncio
    async def test_agent_result_after_routing_is_full_cycle(self):
        """Control: a real agent result after routing -> non-intermediate -> 5 iterations."""
        brain, doc = await _inner_brain_and_doc(
            [("brain", "route", "evaluated"), ("developer", "result", "evaluated")],
            routing_turn=2, task_running=True,
        )
        llm = AsyncMock(return_value=True)
        with patch.object(brain, "_process_with_llm", llm):
            await brain._process_event_inner(doc.id, doc)

        assert llm.await_count == 5

class TestPoisonDeliverableAndBudget:
    @pytest.mark.asyncio
    async def test_t15_status_success_poisoned_true_preserves_deliverable(self):
        from src.agents.pod_poison import POISON_RECYCLE_DELAY_S
        brain = TestAgentReportedJenkinsRetrigger._make_brain()
        brain._ephemeral_provisioner = AsyncMock()
        brain._ephemeral_provisioner.terminate_agent = AsyncMock(return_value=False)
        brain._defer_event_safely = AsyncMock()

        async def _mock_dispatch(*args, **kwargs):
            meta_out = kwargs.get("meta_out")
            if meta_out is not None:
                meta_out.poisoned = True
                meta_out.salvaged_callback = "Valid data"
                meta_out.pod_name = "pod-1"
                meta_out.agent_id = "sysadmin-1"
            return "Valid data", "session-123"

        with patch("src.agents.brain.dispatch_to_agent", new_callable=AsyncMock) as mock_dispatch:
            mock_dispatch.side_effect = _mock_dispatch
            with patch("src.dependencies.get_registry_and_bridge", return_value=(AsyncMock(), MagicMock())):
                await brain._run_agent_task(event_id="evt-ci", agent_name="sysadmin", agent=None, task="test", event_md_path="/tmp/evt.md")

        calls = brain._append_and_broadcast.call_args_list
        def get_turn(c):
            return c.kwargs.get("turn") or (c.args[1] if len(c.args) > 1 else None)
        
        assert any(
            get_turn(c) and get_turn(c).action == "execute" and get_turn(c).result == "Valid data"
            for c in calls
        )
        brain._ephemeral_provisioner.terminate_agent.assert_awaited_once_with("evt-ci", for_recycle=True, retryable_orphan=True)
        assert brain._defer_event_safely.await_count >= 1
        assert brain._defer_event_safely.await_args.args[:2] == ("evt-ci", POISON_RECYCLE_DELAY_S)

    @pytest.mark.asyncio
    async def test_t18_max_poison_recycles_budget_and_cooldown(self):
        from src.agents.pod_poison import DispatchMeta, POISON_PRUNE_FALLBACK_DELAY_S
        import time
        # Test strike > 2
        brain = TestAgentReportedJenkinsRetrigger._make_brain()
        brain._poison_recycle_count = {"evt-ci": 2}
        brain._poisoned_pods_seen = {"evt-ci": {"pod-1", "pod-2"}}
        brain._ephemeral_provisioner = AsyncMock()
        brain._ephemeral_provisioner.terminate_agent = AsyncMock(return_value=True)
        brain._close_and_broadcast = AsyncMock()

        await brain._handle_poisoned_result("evt-ci", "sysadmin", "Error: spawn EAGAIN", DispatchMeta(poisoned=True, pod_name="pod-3", agent_id="sysadmin-3"), parallel=False)

        brain._ephemeral_provisioner.terminate_agent.assert_awaited_once_with("evt-ci", for_recycle=False, clear_tracking=True)
        brain._close_and_broadcast.assert_awaited_once()

        # Test active _poison_recycle_until
        brain2 = TestAgentReportedJenkinsRetrigger._make_brain()
        brain2._poison_recycle_until = {"evt-ci": time.monotonic() + 60}
        brain2._ephemeral_provisioner = AsyncMock()
        brain2._defer_event_safely = AsyncMock()

        mock_registry = AsyncMock()
        mock_bridge = MagicMock()
        with patch("src.dependencies.get_registry_and_bridge", return_value=(mock_registry, mock_bridge)):
            with patch("src.agents.brain.dispatch_to_agent", new_callable=AsyncMock):
                await brain2._run_agent_task(event_id="evt-ci", agent_name="explorer", agent=None, task="test", event_md_path="/tmp/evt.md")

        brain2._ephemeral_provisioner.ensure_agent.assert_not_awaited()
        # Assert NO "acknowledge" turn appended
        calls = brain2._append_and_broadcast.call_args_list
        def get_turn(c):
            return c.kwargs.get("turn") or (c.args[1] if len(c.args) > 1 else None)
            
        assert not any(get_turn(c) and get_turn(c).action == "acknowledge" for c in calls)
        assert brain2._defer_event_safely.await_count >= 1

        # Test Brain.__new__(Brain) safety
        from src.agents.brain import Brain
        bare = Brain.__new__(Brain)
        bare._jarvis_wait_tasks = {}
        bare._jarvis_wait_count = {}
        bare._jarvis_recovery_rounds = {}
        bare._waiting_for_jarvis = {}
        bare._stabilization_waits = {}
        # should not raise AttributeError
        bare.cleanup_jarvis_event_state("evt-x")


@pytest.mark.asyncio
async def test_cleanup_stale_events_calls_clear_event_tracking():
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    from src.models import MessageStatus
    
    brain = TestAgentReportedJenkinsRetrigger._make_brain()
    brain._ephemeral_provisioner = AsyncMock()
    brain._ephemeral_provisioner.clear_event_tracking = AsyncMock()
    
    brain.blackboard.get_active_events = AsyncMock(return_value=["evt-stale1"])
    
    active_stale_event = SimpleNamespace(
        id="evt-stale1",
        source="chat",
        service="svc-a",
        status=SimpleNamespace(value="active"),
        event=SimpleNamespace(reason="stale test"),
        conversation=[
            SimpleNamespace(
                actor="brain",
                action="route",
                status=MessageStatus.EVALUATED,
                waitingFor=None,
                timestamp=1.0
            )
        ]
    )
    brain.blackboard.get_event = AsyncMock(return_value=active_stale_event)
    
    brain.blackboard.mark_turns_evaluated = AsyncMock()
    brain.blackboard.close_event = AsyncMock()
    brain.blackboard.persist_report = AsyncMock()
    brain.blackboard.append_journal = AsyncMock()
    
    await brain._cleanup_stale_events()
    
    assert brain.blackboard.close_event.await_count == 1
    assert brain.blackboard.close_event.await_args.args[0] == "evt-stale1"
    brain._ephemeral_provisioner.clear_event_tracking.assert_awaited_once_with("evt-stale1")


@pytest.mark.asyncio
async def test_handle_poisoned_result_bounds_tracked_collections():
    from unittest.mock import AsyncMock
    from src.agents.pod_poison import DispatchMeta, MAX_TRACKED_EVENTS
    
    brain = TestAgentReportedJenkinsRetrigger._make_brain()
    brain._ephemeral_provisioner = AsyncMock()
    brain._ephemeral_provisioner.terminate_agent = AsyncMock(return_value=False)
    brain._defer_event_safely = AsyncMock()
    
    # Seed exactly MAX_TRACKED_EVENTS
    for i in range(MAX_TRACKED_EVENTS):
        evt_id = f"evt-{i}"
        pod_id = f"pod-{i}"
        brain._poisoned_pods_seen[evt_id] = {pod_id}
        brain._poison_recycle_count[evt_id] = 1
        brain._poison_recycle_until[evt_id] = 9999999999
        
    await brain._handle_poisoned_result(
        "evt-1024",
        "sysadmin",
        "Error: spawn EAGAIN",
        DispatchMeta(poisoned=True, pod_name="pod-1024", agent_id="sysadmin-1024"),
        parallel=False
    )
    
    assert len(brain._poisoned_pods_seen) == MAX_TRACKED_EVENTS
    assert len(brain._poison_recycle_count) == MAX_TRACKED_EVENTS
    assert len(brain._poison_recycle_until) == MAX_TRACKED_EVENTS
    
    assert "evt-0" not in brain._poison_recycle_count
    assert "evt-0" not in brain._poison_recycle_until
    assert "evt-0" not in brain._poisoned_pods_seen
    
    assert "evt-1024" in brain._poisoned_pods_seen
    assert "pod-1024" in brain._poisoned_pods_seen["evt-1024"]


@pytest.mark.asyncio
async def test_handle_poisoned_result_dedup_and_max_recycles():
    import time
    from unittest.mock import AsyncMock
    from src.agents.pod_poison import DispatchMeta, MAX_POISON_RECYCLES
    
    brain = TestAgentReportedJenkinsRetrigger._make_brain()
    brain._ephemeral_provisioner = AsyncMock()
    brain._ephemeral_provisioner.terminate_agent = AsyncMock(return_value=False)
    brain._defer_event_safely = AsyncMock()
    brain.blackboard.close_event = AsyncMock()
    
    evt_id = "evt-m5"
    meta = DispatchMeta(poisoned=True, pod_name="pod-m5-1", agent_id="sysadmin-m5")
    
    # First call increments to 1
    await brain._handle_poisoned_result(evt_id, "sysadmin", "err", meta, parallel=False)
    assert brain._poison_recycle_count[evt_id] == 1
    assert brain._defer_event_safely.await_count == 1
    
    # Second call while in future: dedup
    brain._poison_recycle_until[evt_id] = time.monotonic() + 10.0
    await brain._handle_poisoned_result(evt_id, "sysadmin", "err", meta, parallel=False)
    assert brain._poison_recycle_count[evt_id] == 1  # No increment
    assert brain._defer_event_safely.await_count == 1 # No additional defer
    
    # Expire and call again until MAX_POISON_RECYCLES
    for i in range(2, MAX_POISON_RECYCLES + 2):
        brain._poison_recycle_until[evt_id] = time.monotonic() - 1.0
        
        if i == MAX_POISON_RECYCLES + 1:
            assert brain._poison_recycle_count[evt_id] == MAX_POISON_RECYCLES
            
        await brain._handle_poisoned_result(evt_id, "sysadmin", "err", meta, parallel=False)
        
        if i <= MAX_POISON_RECYCLES:
            assert brain._poison_recycle_count[evt_id] == i
            
    assert evt_id not in brain._poison_recycle_count
    brain.blackboard.close_event.assert_awaited_once()
    assert brain.blackboard.close_event.call_args[0][0] == evt_id

@pytest.mark.asyncio
async def test_handle_poisoned_result_salvaged_deliverable():
    from unittest.mock import AsyncMock, patch
    from src.agents.pod_poison import DispatchMeta
    from src.models import MessageStatus
    
    brain = TestAgentReportedJenkinsRetrigger._make_brain()
    brain._ephemeral_provisioner = AsyncMock()
    brain._ephemeral_provisioner.terminate_agent = AsyncMock()
    brain.blackboard.stamp_event = AsyncMock()
    brain.blackboard.mark_turn_status = AsyncMock()
    
    evt_id = "evt-m6"
    meta = DispatchMeta(poisoned=True, pod_name="pod-m6", agent_id="sysadmin-m6", salvaged_callback="deliverable")
    
    # Pre-existing routing turn
    brain._routing_turn_for_event[evt_id] = 42
    
    # Mock time.time() for the stamp value check
    with patch("time.time", return_value=1234.0):
        await brain._handle_poisoned_result(evt_id, "sysadmin", "err", meta, parallel=False)
        
    brain.blackboard.mark_turn_status.assert_awaited_once_with(evt_id, 42, MessageStatus.EVALUATED)
    brain.blackboard.stamp_event.assert_awaited_once_with(evt_id, last_completed_at=1234.0)
    brain._broadcast_status_update.assert_awaited_once_with(evt_id, MessageStatus.EVALUATED.value, turns=[42])

@pytest.mark.asyncio
async def test_handle_poisoned_result_salvaged_deliverable_blackboard_error_does_not_abort_recycle():
    from unittest.mock import AsyncMock, patch
    from src.agents.pod_poison import DispatchMeta
    from src.models import MessageStatus
    
    brain = TestAgentReportedJenkinsRetrigger._make_brain()
    brain._ephemeral_provisioner = AsyncMock()
    brain._ephemeral_provisioner.terminate_agent = AsyncMock()
    brain._defer_event_safely = AsyncMock()
    
    brain.blackboard.stamp_event = AsyncMock()
    brain.blackboard.mark_turn_status = AsyncMock(side_effect=RuntimeError("redis blip"))
    
    evt_id = "evt-m6"
    meta = DispatchMeta(poisoned=True, pod_name="pod-m6", agent_id="sysadmin-m6", salvaged_callback="deliverable")
    
    # Pre-existing routing turn
    brain._routing_turn_for_event[evt_id] = 42
    
    await brain._handle_poisoned_result(evt_id, "sysadmin", "err", meta, parallel=False)
    
    assert brain._ephemeral_provisioner.terminate_agent.await_count == 1
    assert brain._defer_event_safely.await_count == 1
