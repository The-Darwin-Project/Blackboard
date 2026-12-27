# BlackBoard/tests/test_scan_reconcile_guards.py
# @ai-rules:
# 1. [Constraint]: Acceptance tests for Brain._scan_active_for_reconcile pre-branch error backoff, escalation, and thinking loop pacing.
# 2. [Pattern]: Validates T-3, T-4, T-5, T-6 using real Brain instance with mocked blackboard.
"""Unit and acceptance tests for reconcile scan error backoff, human escalation, and thinking loop pacing."""
import time
from unittest.mock import AsyncMock
import pytest

from src.agents.brain import Brain
from src.models import (
    ConversationTurn,
    EventDocument,
    EventEvidence,
    EventInput,
    EventStatus,
    MessageStatus,
)


def _make_event(
    event_id: str = "evt-err",
    status: str = "active",
    source: str = "aligner",
    service: str = "test-service",
    conversation: list | None = None,
) -> EventDocument:
    evidence = EventEvidence(display_text="test", source_type=source, domain="complicated", severity="error")
    event_input = EventInput(reason="test", evidence=evidence, timeDate="2026-01-01T00:00:00Z")
    return EventDocument(
        id=event_id,
        source=source,
        status=EventStatus(status),
        brain_phase="triage",
        service=service,
        event=event_input,
        conversation=conversation or [],
    )


def _make_brain(event: EventDocument) -> Brain:
    bb = AsyncMock()
    bb.get_active_events_with_status = AsyncMock(return_value={event.id: event.status.value})
    bb.get_event = AsyncMock(return_value=event)
    bb.mark_turns_delivered = AsyncMock()
    brain = Brain(blackboard=bb, agents={})
    brain._active_tasks = {}
    return brain


class TestScanReconcileGuards:
    @pytest.mark.asyncio
    async def test_t3_error_turn_within_backoff_is_not_enqueued(self):
        """T-3: When the trailing turn is action='error' and backoff has not elapsed, event is NOT enqueued."""
        turns = [
            ConversationTurn(
                turn=1,
                actor="brain",
                action="error",
                status=MessageStatus.SENT,
                thoughts="LLM stream timed out (no chunks for 120.0s) after 2 attempts",
                timestamp=time.time(),
            )
        ]
        event = _make_event("evt-err-1", conversation=turns)
        brain = _make_brain(event)

        # First scan attempt within backoff window (e.g. 10s into 30s backoff)
        brain._last_error_retry["evt-err-1"] = time.time() - 10.0
        result = await brain._scan_active_for_reconcile()

        assert "evt-err-1" not in result

    @pytest.mark.asyncio
    async def test_t4_error_turn_after_backoff_is_enqueued_and_paces_next(self):
        """T-4: When backoff has elapsed for 1 error, event is enqueued once, _last_error_retry updated, and next scan skips."""
        turns = [
            ConversationTurn(
                turn=1,
                actor="brain",
                action="error",
                status=MessageStatus.SENT,
                thoughts="LLM stream timed out",
                timestamp=time.time() - 35.0,
            )
        ]
        event = _make_event("evt-err-2", conversation=turns)
        brain = _make_brain(event)
        brain._last_processed["evt-err-2"] = time.time() - 35.0
        brain._last_error_retry["evt-err-2"] = time.time() - 35.0

        # First scan: backoff (30s) expired -> enqueued
        result = await brain._scan_active_for_reconcile()
        assert "evt-err-2" in result
        # Check retry anchor was updated to current time
        assert time.time() - brain._last_error_retry["evt-err-2"] < 2.0

        # Immediate subsequent scan within new backoff -> skipped
        result_subsequent = await brain._scan_active_for_reconcile()
        assert "evt-err-2" not in result_subsequent

    @pytest.mark.asyncio
    async def test_t5_three_consecutive_errors_escalates_to_human(self):
        """T-5: When 3 consecutive errors occur, _escalate_to_human is invoked once and event is skipped."""
        turns = [
            ConversationTurn(turn=1, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="Err 1"),
            ConversationTurn(turn=2, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="Err 2"),
            ConversationTurn(turn=3, actor="brain", action="error", status=MessageStatus.SENT, thoughts="Err 3"),
        ]
        event = _make_event("evt-err-3", conversation=turns)
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()

        result = await brain._scan_active_for_reconcile()

        assert "evt-err-3" not in result
        assert "evt-err-3" in brain._escalated_error_events
        brain._escalate_to_human.assert_called_once()
        args, _ = brain._escalate_to_human.call_args
        assert args[0] == "evt-err-3"
        assert args[2] == 3  # consecutive errors

        # Next scan does NOT call escalation again (de-duped)
        brain._escalate_to_human.reset_mock()
        result_2 = await brain._scan_active_for_reconcile()
        assert "evt-err-3" not in result_2
        brain._escalate_to_human.assert_not_called()

    @pytest.mark.asyncio
    async def test_error_escalation_cleared_when_non_error_turn_breaks_streak(self):
        """When a non-error turn breaks trailing errors streak, _escalated_error_events is cleared and future streak can escalate again."""
        turns = [
            ConversationTurn(turn=1, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="Err 1"),
            ConversationTurn(turn=2, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="Err 2"),
            ConversationTurn(turn=3, actor="brain", action="error", status=MessageStatus.SENT, thoughts="Err 3"),
        ]
        event = _make_event("evt-err-recovery", conversation=turns)
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()

        # Step 1: 3 errors -> escalated
        await brain._scan_active_for_reconcile()
        assert "evt-err-recovery" in brain._escalated_error_events
        assert brain._escalate_to_human.call_count == 1

        # Step 2: Non-error turn (e.g. user reply or brain response) breaks the streak
        event.conversation.append(
            ConversationTurn(turn=4, actor="user", action="message", status=MessageStatus.DELIVERED, thoughts="Let's retry")
        )
        brain._last_processed["evt-err-recovery"] = time.time() - 100.0

        # Scan should clear escalated status and enqueue event
        result = await brain._scan_active_for_reconcile()
        assert "evt-err-recovery" in result
        assert "evt-err-recovery" not in brain._escalated_error_events
        assert "evt-err-recovery" not in brain._last_error_retry

        # Step 3: Later, 3 fresh errors occur
        event.conversation.extend([
            ConversationTurn(turn=5, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="New Err 1"),
            ConversationTurn(turn=6, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="New Err 2"),
            ConversationTurn(turn=7, actor="brain", action="error", status=MessageStatus.SENT, thoughts="New Err 3"),
        ])
        brain._escalate_to_human.reset_mock()
        await brain._scan_active_for_reconcile()

        # Should escalate again for the new streak
        assert "evt-err-recovery" in brain._escalated_error_events
        assert brain._escalate_to_human.call_count == 1

    @pytest.mark.asyncio
    async def test_escalation_failure_backs_off_and_does_not_retry_storm(self):
        """When _escalate_to_human raises an exception, the event backs off 60s without spamming on every scan."""
        turns = [
            ConversationTurn(turn=1, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="Err 1"),
            ConversationTurn(turn=2, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="Err 2"),
            ConversationTurn(turn=3, actor="brain", action="error", status=MessageStatus.SENT, thoughts="Err 3"),
        ]
        event = _make_event("evt-err-storm", conversation=turns)
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock(side_effect=RuntimeError("Slack unavailable"))

        # Scan 1: Escalation fails
        result = await brain._scan_active_for_reconcile()
        assert "evt-err-storm" not in result
        assert "evt-err-storm" not in brain._escalated_error_events
        assert brain._escalate_to_human.call_count == 1

        # Scan 2 (immediate / within 60s): Backoff active, no retry storm
        result_2 = await brain._scan_active_for_reconcile()
        assert "evt-err-storm" not in result_2
        assert brain._escalate_to_human.call_count == 1  # Not called again

        # Scan 3 (after 60s backoff): Retries escalation
        brain._last_error_retry["evt-err-storm"] = time.time() - 65.0
        result_3 = await brain._scan_active_for_reconcile()
        assert "evt-err-storm" not in result_3
        assert brain._escalate_to_human.call_count == 2

    @pytest.mark.asyncio
    async def test_escalate_to_human_failure_does_not_mutate_waiting_for_user(self):
        """_escalate_to_human sets _waiting_for_user only after successful completion, not on partial failure."""
        event = _make_event("evt-esc-fail")
        brain = _make_brain(event)
        brain._execute_function_call = AsyncMock(side_effect=RuntimeError("Slack down"))

        with pytest.raises(RuntimeError):
            await brain._escalate_to_human("evt-esc-fail", event, 3, 180.0)

        assert "evt-esc-fail" not in brain._waiting_for_user

    @pytest.mark.asyncio
    async def test_t6_thinking_loop_guard_paces_re_enqueue_after_30m(self):
        """T-6: When trailing_thoughts >= 2 and idle >= 1800s, event re-enqueues once, paces for 300s, and next scan skips."""
        turns = [
            ConversationTurn(turn=1, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="Plan A"),
            ConversationTurn(turn=2, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="Plan B"),
        ]
        event = _make_event("evt-think-1", conversation=turns)
        brain = _make_brain(event)

        # Under 1800s (e.g. 500s) -> suppressed by thinking loop guard
        brain._last_processed["evt-think-1"] = time.time() - 500.0
        result_early = await brain._scan_active_for_reconcile()
        assert "evt-think-1" not in result_early

        # Over 1800s (e.g. 1900s) -> re-enqueued with bypass pacing
        brain._last_processed["evt-think-1"] = time.time() - 1900.0
        result_due = await brain._scan_active_for_reconcile()
        assert "evt-think-1" in result_due
        assert "evt-think-1" in brain._thinking_bypass_time

        # Next scan before 300s bypass pacing elapsed -> skipped
        result_paced = await brain._scan_active_for_reconcile()
        assert "evt-think-1" not in result_paced

    @pytest.mark.asyncio
    async def test_thinking_loop_guard_bypassed_by_unread_turn(self):
        """Unread delivered turn enqueues immediately even if trailing turns had consecutive thoughts."""
        turns = [
            ConversationTurn(turn=1, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="Plan A"),
            ConversationTurn(turn=2, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="Plan B"),
            ConversationTurn(turn=3, actor="user", action="message", status=MessageStatus.DELIVERED, thoughts="Hello?"),
        ]
        event = _make_event("evt-think-unread", conversation=turns)
        brain = _make_brain(event)
        brain._last_processed["evt-think-unread"] = time.time() - 100.0

        result = await brain._scan_active_for_reconcile()
        assert "evt-think-unread" in result

    @pytest.mark.asyncio
    async def test_thinking_loop_guard_escalates_to_human_after_three_bypasses(self):
        """After 3 bypass attempts, thinking loop escalates to human oncall and does not re-enqueue."""
        turns = [
            ConversationTurn(turn=1, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="Plan A"),
            ConversationTurn(turn=2, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="Plan B"),
        ]
        event = _make_event("evt-think-esc", conversation=turns)
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()

        # Set 3 prior bypass attempts and idle >= 1800s
        brain._thinking_bypass_count["evt-think-esc"] = 3
        brain._last_processed["evt-think-esc"] = time.time() - 1900.0

        result = await brain._scan_active_for_reconcile()
        assert "evt-think-esc" not in result
        brain._escalate_to_human.assert_called_once()
        assert "evt-think-esc" in brain._escalated_thinking_events


def _nudge_turn(n: int, status: MessageStatus = MessageStatus.EVALUATED) -> ConversationTurn:
    return ConversationTurn(
        turn=n, actor="user", action="message", source="automated", status=status,
        thoughts="Automated health check: idle.",
    )


def _running_task():
    from unittest.mock import MagicMock
    task = MagicMock()
    task.done.return_value = False
    return task


class TestEscalationRaceGuard:
    """M2: re-verify no live worker / held lock immediately before _escalate_to_human."""

    @staticmethod
    def _three_errors(eid: str):
        return [
            ConversationTurn(turn=1, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="E1"),
            ConversationTurn(turn=2, actor="brain", action="error", status=MessageStatus.DELIVERED, thoughts="E2"),
            ConversationTurn(turn=3, actor="brain", action="error", status=MessageStatus.EVALUATED, thoughts="E3"),
        ]

    @pytest.mark.asyncio
    async def test_error_escalation_skipped_when_worker_starts_after_guard1(self):
        eid = "evt-race-task"
        event = _make_event(eid, conversation=self._three_errors(eid))
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()

        async def get_event_then_worker_starts(_eid):
            brain._active_tasks[_eid] = _running_task()  # Guard 1 already passed; worker appears now
            return event

        brain.blackboard.get_event = AsyncMock(side_effect=get_event_then_worker_starts)

        result = await brain._scan_active_for_reconcile()

        assert eid not in result
        brain._escalate_to_human.assert_not_called()
        # Nothing stamped, so the next scan can still escalate once the worker is gone
        assert eid not in brain._escalated_error_events
        assert eid not in brain._last_error_retry

    @pytest.mark.asyncio
    async def test_error_escalation_skipped_when_event_lock_held_then_proceeds_after_release(self):
        eid = "evt-race-lock"
        event = _make_event(eid, conversation=self._three_errors(eid))
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()

        async with brain._event_locks[eid]:
            result = await brain._scan_active_for_reconcile()
            assert eid not in result
            brain._escalate_to_human.assert_not_called()
            assert eid not in brain._escalated_error_events

        await brain._scan_active_for_reconcile()
        brain._escalate_to_human.assert_called_once()
        assert eid in brain._escalated_error_events

    @pytest.mark.asyncio
    async def test_finished_task_does_not_block_escalation(self):
        from unittest.mock import MagicMock
        eid = "evt-race-done"
        event = _make_event(eid, conversation=self._three_errors(eid))
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()
        done_task = MagicMock()
        done_task.done.return_value = True

        async def get_event_with_done_task(_eid):
            brain._active_tasks[_eid] = done_task
            return event

        brain.blackboard.get_event = AsyncMock(side_effect=get_event_with_done_task)
        # Guard 1 sees no task on entry; the done task registered mid-scan must not block
        await brain._scan_active_for_reconcile()

        brain._escalate_to_human.assert_called_once()

    @pytest.mark.asyncio
    async def test_thinking_escalation_skipped_when_worker_starts_after_guard1(self):
        eid = "evt-race-think"
        turns = [
            ConversationTurn(turn=1, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="A"),
            ConversationTurn(turn=2, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="B"),
        ]
        event = _make_event(eid, conversation=turns)
        brain = _make_brain(event)
        brain._escalate_to_human = AsyncMock()
        brain._thinking_bypass_count[eid] = 3
        brain._last_processed[eid] = time.time() - 1900.0

        async def get_event_then_worker_starts(_eid):
            brain._active_tasks[_eid] = _running_task()
            return event

        brain.blackboard.get_event = AsyncMock(side_effect=get_event_then_worker_starts)

        await brain._scan_active_for_reconcile()

        brain._escalate_to_human.assert_not_called()
        assert eid not in brain._escalated_thinking_events
        assert eid not in brain._thinking_bypass_time


class TestThinkingBypassNotResetByNudge:
    """M4: automated nudge turns must not reset _thinking_bypass_count (3-strike cap)."""

    @staticmethod
    def _thoughts_then_nudge():
        return [
            ConversationTurn(turn=1, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="A"),
            ConversationTurn(turn=2, actor="brain", action="thoughts", status=MessageStatus.EVALUATED, thoughts="B"),
            _nudge_turn(3),
        ]

    @pytest.mark.asyncio
    async def test_scan_keeps_bypass_count_when_trailing_turn_is_nudge(self):
        eid = "evt-nudge-scan"
        event = _make_event(eid, conversation=self._thoughts_then_nudge())
        brain = _make_brain(event)
        brain._thinking_bypass_count[eid] = 2
        brain._thinking_bypass_time[eid] = time.time() - 400
        brain._escalated_thinking_events.add(eid)
        brain._last_processed[eid] = time.time() - 120.0

        await brain._scan_active_for_reconcile()

        assert brain._thinking_bypass_count.get(eid) == 2
        assert eid in brain._thinking_bypass_time
        assert eid in brain._escalated_thinking_events

    @pytest.mark.asyncio
    async def test_scan_still_resets_on_real_progress_turn(self):
        eid = "evt-progress-scan"
        turns = self._thoughts_then_nudge() + [
            ConversationTurn(turn=4, actor="developer", action="execute", status=MessageStatus.EVALUATED, result="done"),
        ]
        event = _make_event(eid, conversation=turns)
        brain = _make_brain(event)
        brain._thinking_bypass_count[eid] = 2
        brain._thinking_bypass_time[eid] = time.time() - 400
        brain._last_processed[eid] = time.time() - 120.0

        await brain._scan_active_for_reconcile()

        assert eid not in brain._thinking_bypass_count
        assert eid not in brain._thinking_bypass_time

    @pytest.mark.asyncio
    @pytest.mark.parametrize("trailing,expect_kept", [("nudge", True), ("agent", False)])
    async def test_process_event_reset_site_respects_nudge(self, trailing, expect_kept):
        """The process_event reset (brain.py 'Clear thinking bypass count') keeps state across nudges only."""
        from unittest.mock import MagicMock
        eid = "evt-nudge-proc"
        last = _nudge_turn(3) if trailing == "nudge" else ConversationTurn(
            turn=3, actor="developer", action="execute", status=MessageStatus.DELIVERED, result="done",
        )
        turns = self._thoughts_then_nudge()[:2] + [last]
        event = _make_event(eid, conversation=turns)
        brain = _make_brain(event)
        bb = brain.blackboard
        bb.EVENT_PREFIX = "darwin:event:"
        bb.get_event = AsyncMock(return_value=event)
        bb.stamp_event = AsyncMock()
        bb.record_event = AsyncMock()
        brain._broadcast = AsyncMock()
        brain._get_adapter = AsyncMock(side_effect=RuntimeError("stop here"))
        brain._thinking_bypass_count[eid] = 2
        brain._thinking_bypass_time[eid] = 123.0
        event.processing_started_at = time.time() - 5

        with pytest.raises(Exception):
            await brain._process_event_inner(eid)

        assert (eid in brain._thinking_bypass_count) is expect_kept
        assert (eid in brain._thinking_bypass_time) is expect_kept


class TestHeadhunterEvidenceWake:
    """Headhunter appends trusted GitHub review feedback as actor=headhunter/action=evidence.

    Parked events (deferred, waiting_for_user) must treat it like new user input, and must NOT
    wake again once Brain has answered it (defer anchor / PROCESSED status).
    """

    @staticmethod
    def _defer_turn(n: int) -> ConversationTurn:
        return ConversationTurn(turn=n, actor="brain", action="defer", status=MessageStatus.EVALUATED,
                                thoughts="waiting for CI")

    @staticmethod
    def _hh_turn(n: int, action: str = "evidence", status=MessageStatus.SENT) -> ConversationTurn:
        return ConversationTurn(turn=n, actor="headhunter", action=action, status=status,
                                evidence="New GitHub review feedback on org/repo#42")

    @staticmethod
    def _deferred_brain(event: EventDocument) -> Brain:
        brain = _make_brain(event)
        brain.blackboard.EVENT_PREFIX = "darwin:event:"
        brain.blackboard.redis = AsyncMock()
        brain.blackboard.redis.get = AsyncMock(return_value=str(time.time() + 600))
        brain._wake_deferred_event = AsyncMock(return_value=True)
        return brain

    @pytest.mark.asyncio
    async def test_deferred_event_woken_by_headhunter_evidence(self):
        event = _make_event("evt-hh-d1", status="deferred", source="headhunter",
                            conversation=[self._defer_turn(1), self._hh_turn(2)])
        brain = self._deferred_brain(event)
        result = await brain._scan_active_for_reconcile()
        brain._wake_deferred_event.assert_awaited_once_with("evt-hh-d1")
        assert "evt-hh-d1" in result

    @pytest.mark.asyncio
    async def test_deferred_event_not_woken_without_new_input(self):
        event = _make_event("evt-hh-d2", status="deferred", source="headhunter",
                            conversation=[self._defer_turn(1)])
        brain = self._deferred_brain(event)
        assert await brain._scan_active_for_reconcile() == []
        brain._wake_deferred_event.assert_not_called()

    @pytest.mark.asyncio
    async def test_deferred_event_not_woken_by_other_headhunter_actions(self):
        event = _make_event("evt-hh-d3", status="deferred", source="headhunter",
                            conversation=[self._defer_turn(1), self._hh_turn(2, action="triage")])
        brain = self._deferred_brain(event)
        assert await brain._scan_active_for_reconcile() == []
        brain._wake_deferred_event.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_repeat_wake_after_brain_redefers(self):
        """Evidence turn precedes the NEW defer turn -> anchored out, no wake loop."""
        event = _make_event("evt-hh-d4", status="deferred", source="headhunter",
                            conversation=[self._defer_turn(1), self._hh_turn(2, status=MessageStatus.EVALUATED),
                                          ConversationTurn(turn=3, actor="brain", action="response",
                                                           status=MessageStatus.EVALUATED),
                                          self._defer_turn(4)])
        brain = self._deferred_brain(event)
        assert await brain._scan_active_for_reconcile() == []
        brain._wake_deferred_event.assert_not_called()

    @pytest.mark.asyncio
    async def test_waiting_for_user_event_woken_by_headhunter_evidence(self):
        turn = self._hh_turn(1)
        event = _make_event("evt-hh-w1", status="active", source="headhunter", conversation=[turn])
        brain = _make_brain(event)
        brain._waiting_for_user["evt-hh-w1"] = time.time()
        result = await brain._scan_active_for_reconcile()
        assert result == ["evt-hh-w1"]
        assert "evt-hh-w1" not in brain._waiting_for_user
        assert turn.status == MessageStatus.DELIVERED

    @pytest.mark.asyncio
    async def test_waiting_for_user_not_woken_by_other_headhunter_actions(self):
        event = _make_event("evt-hh-w2", status="active", source="headhunter",
                            conversation=[self._hh_turn(1, action="triage")])
        brain = _make_brain(event)
        brain._waiting_for_user["evt-hh-w2"] = time.time()
        assert await brain._scan_active_for_reconcile() == []
        assert "evt-hh-w2" in brain._waiting_for_user

    @pytest.mark.asyncio
    async def test_no_repeat_wake_after_brain_processed_evidence_and_reparked(self):
        """Once Brain answered (turn EVALUATED) and re-parked, the evidence turn can't wake it again."""
        turns = [
            self._hh_turn(1, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=2, actor="brain", action="wait", waitingFor="user",
                             status=MessageStatus.EVALUATED),
        ]
        event = _make_event("evt-hh-w3", status="active", source="headhunter", conversation=turns)
        brain = _make_brain(event)
        brain._waiting_for_user["evt-hh-w3"] = time.time()
        for _ in range(3):  # repeated scans stay quiet
            assert await brain._scan_active_for_reconcile() == []
        assert "evt-hh-w3" in brain._waiting_for_user


    @pytest.mark.asyncio
    async def test_waiting_approval_gate_not_cleared_by_headhunter_evidence(self):
        """WAITING_APPROVAL is a human gate: headhunter evidence must not clear waiting_for_user."""
        turn = self._hh_turn(1)
        event = _make_event("evt-hh-wa1", status="waiting_approval", source="headhunter", conversation=[turn])
        brain = _make_brain(event)
        brain._waiting_for_user["evt-hh-wa1"] = time.time()
        assert await brain._scan_active_for_reconcile() == []
        assert "evt-hh-wa1" in brain._waiting_for_user

    @pytest.mark.asyncio
    async def test_waiting_approval_still_cleared_by_real_user_turn(self):
        turn = ConversationTurn(turn=1, actor="user", action="message", status=MessageStatus.SENT)
        event = _make_event("evt-hh-wa2", status="waiting_approval", source="headhunter", conversation=[turn])
        brain = _make_brain(event)
        brain._waiting_for_user["evt-hh-wa2"] = time.time()
        assert await brain._scan_active_for_reconcile() == ["evt-hh-wa2"]
        assert "evt-hh-wa2" not in brain._waiting_for_user


# ---------------------------------------------------------------------------
# VMER-3180 step-1 / #376 (T-1 streak==1, T-2, T-3, T-4)
# ---------------------------------------------------------------------------

def _make_deferred_runtime_brain(event: EventDocument):
    """Build real Brain with stateful transition/defer fakes and call-order log."""
    from unittest.mock import MagicMock

    call_log: list[tuple[str, object]] = []
    bb = MagicMock()
    bb.EVENT_PREFIX = "darwin:event:"
    bb.get_event = AsyncMock(side_effect=lambda _eid: event)
    bb.append_turn = AsyncMock(return_value=1)
    bb.mark_turn_status = AsyncMock()
    bb.stamp_event = AsyncMock()
    bb.record_event = AsyncMock()
    bb.redis = MagicMock()
    bb.redis.get = AsyncMock(return_value=None)
    bb.redis.delete = AsyncMock(side_effect=lambda k: call_log.append(("redis_delete", k)))

    async def _transition(eid: str, expected: str, target: EventStatus):
        call_log.append(("transition", (expected, target)))
        if event.status.value == expected:
            event.status = target
            return True
        return False

    async def _defer(eid: str, defer_until: float, delay: int):
        call_log.append(("defer_event_status", delay))
        event.status = EventStatus.DEFERRED
        return True

    bb.transition_event_status = AsyncMock(side_effect=_transition)
    bb.defer_event_status = AsyncMock(side_effect=_defer)

    brain = Brain(blackboard=bb, agents={})
    brain._ws_mode = "legacy"
    brain._broadcast = AsyncMock()
    brain._append_and_broadcast = AsyncMock(return_value=1)
    brain._next_turn_number = AsyncMock(return_value=2)
    brain._is_event_closed = AsyncMock(return_value=False)
    brain._scheduler = MagicMock()
    brain._scheduler.enqueue = MagicMock()
    brain._state_watcher = MagicMock()
    brain._defer_wake_events = {event.id}
    _ = brain._event_locks[event.id]  # execute_tool_locked uses .get(event_id)
    return brain, bb, call_log


class TestAgentCompletionDeferredStateGuards:
    """T-1 (streak==1), T-2 (parallel/on_progress/poison cooldown), T-3 (streak>=2/RETRYABLE_SENTINEL)."""

    @pytest.mark.asyncio
    async def test_t1_single_error_streak_1_clears_stale_deferred(self):
        """Given a DEFERRED event with empty error streak,
        When _run_agent_task returns a single error result (streak == 1),
        Then stale DEFERRED clears, :defer_until is deleted, watcher is canceled,
        active status is broadcast, and scheduler re-enqueues."""
        eid = "evt-err-s1"
        event = _make_event(eid, status="deferred")
        brain, bb, _ = _make_deferred_runtime_brain(event)
        agent = AsyncMock()
        agent.process = AsyncMock(return_value=("Error: transient fetch failure", None))

        await brain._run_agent_task(eid, "developer", agent, "check", "/tmp/evt.md")

        bb.transition_event_status.assert_awaited_once_with(eid, "deferred", EventStatus.ACTIVE)
        bb.redis.delete.assert_awaited_once_with(f"{bb.EVENT_PREFIX}{eid}:defer_until")
        brain._state_watcher.cancel.assert_called_once_with(eid)
        assert event.status == EventStatus.ACTIVE
        assert eid not in brain._defer_wake_events
        assert any(
            c.args and isinstance(c.args[0], dict)
            and c.args[0].get("type") == "event_status_changed"
            and c.args[0].get("event_id") == eid
            and c.args[0].get("status") == "active"
            for c in brain._broadcast.call_args_list
        )
        brain._scheduler.enqueue.assert_called_once_with(eid)

    @pytest.mark.asyncio
    async def test_t3_streak_2_backoff_clears_stale_deferred_before_scheduling_backoff(self):
        """Given a DEFERRED event with prior error streak == 1,
        When _run_agent_task fails again (streak == 2 backoff exit),
        Then stale DEFERRED clears BEFORE defer_event_status runs so the backoff defer
        is applied instead of being swallowed by PR #189."""
        eid = "evt-err-s2"
        event = _make_event(eid, status="deferred")
        brain, bb, call_log = _make_deferred_runtime_brain(event)
        brain._agent_error_streak[eid] = 1
        agent = AsyncMock()
        agent.process = AsyncMock(return_value=("Error: still failing", None))

        await brain._run_agent_task(eid, "developer", agent, "check", "/tmp/evt.md")

        ops = [name for name, _ in call_log]
        assert "transition" in ops, f"expected transition before defer, got {call_log}"
        assert "defer_event_status" in ops, f"backoff defer was skipped (PR #189 stale DEFERRED): {call_log}"
        assert ops.index("transition") < ops.index("defer_event_status")
        assert event.status == EventStatus.DEFERRED

    @pytest.mark.asyncio
    async def test_t3_retryable_sentinel_releases_task_state_and_clears_deferred_before_30s_defer(self):
        """Given a DEFERRED event with active task state,
        When _run_agent_task returns RETRYABLE_SENTINEL,
        Then task state releases and stale DEFERRED clears BEFORE the 30s defer."""
        from unittest.mock import MagicMock
        from src.agents.dispatch import RETRYABLE_SENTINEL

        eid = "evt-retry-30"
        event = _make_event(eid, status="deferred")
        brain, bb, call_log = _make_deferred_runtime_brain(event)
        brain._active_tasks[eid] = MagicMock(done=MagicMock(return_value=False))
        brain._active_agent_for_event[eid] = "developer"
        brain._routing_turn_for_event[eid] = 7

        task_state_at_defer: list[bool] = []
        orig_defer = bb.defer_event_status.side_effect

        async def _tracking_defer(ev_id: str, defer_until: float, delay: int):
            task_state_at_defer.append(ev_id not in brain._active_tasks)
            return await orig_defer(ev_id, defer_until, delay)

        bb.defer_event_status.side_effect = _tracking_defer
        agent = AsyncMock()
        agent.process = AsyncMock(return_value=(RETRYABLE_SENTINEL, None))

        await brain._run_agent_task(eid, "developer", agent, "check", "/tmp/evt.md")

        ops = [name for name, _ in call_log]
        assert "transition" in ops, f"expected transition before 30s defer, got {call_log}"
        assert "defer_event_status" in ops, f"30s defer was skipped (PR #189 stale DEFERRED): {call_log}"
        assert ops.index("transition") < ops.index("defer_event_status")
        assert task_state_at_defer == [True], "task state must be released before defer_event_status"
        defer_delays = [val for name, val in call_log if name == "defer_event_status"]
        assert defer_delays == [30]

    @pytest.mark.asyncio
    async def test_t2_parallel_completion_leaves_deferred_intact(self):
        """Given a DEFERRED event,
        When a parallel=True agent task completes with a deliverable,
        Then the event stays DEFERRED (no transition, delete, or watcher cancel)."""
        eid = "evt-par-keep"
        event = _make_event(eid, status="deferred")
        brain, bb, _ = _make_deferred_runtime_brain(event)
        agent = AsyncMock()
        agent.process = AsyncMock(return_value=("Parallel follow-up complete.", "sess-p"))

        await brain._run_agent_task(eid, "developer", agent, "side check", "/tmp/evt.md", parallel=True)

        bb.transition_event_status.assert_not_awaited()
        bb.redis.delete.assert_not_awaited()
        brain._state_watcher.cancel.assert_not_called()
        assert event.status == EventStatus.DEFERRED

    @pytest.mark.asyncio
    async def test_t2_on_progress_leaves_deferred_intact(self):
        """Given a DEFERRED event with a running agent,
        When the agent emits an intermediate on_progress update,
        Then the event stays DEFERRED while the agent is still running."""
        eid = "evt-prog-keep"
        event = _make_event(eid, status="deferred")
        brain, bb, _ = _make_deferred_runtime_brain(event)
        checked: dict[str, object] = {}

        async def _agent_with_progress(**kwargs):
            await kwargs["on_progress"]({"source": "agent_message", "actor": "developer", "message": "still working"})
            checked["status"] = event.status
            checked["transitions"] = bb.transition_event_status.await_count
            return "final deliverable", "sess-prog"

        agent = AsyncMock()
        agent.process = AsyncMock(side_effect=_agent_with_progress)

        await brain._run_agent_task(eid, "developer", agent, "work", "/tmp/evt.md")

        assert checked == {"status": EventStatus.DEFERRED, "transitions": 0}

    @pytest.mark.asyncio
    async def test_t2_poison_cooldown_not_is_new_strike_preserves_active_deferral(self):
        """Given a DEFERRED event with an active poison-recycle cooldown (not is_new_strike),
        When _handle_poisoned_result runs for the already-seen pod,
        Then the active poison deferral is preserved intact."""
        from src.agents.dispatch import DispatchMeta

        eid = "evt-poison-cd"
        event = _make_event(eid, status="deferred")
        brain, bb, _ = _make_deferred_runtime_brain(event)
        brain._poisoned_pods_seen[eid] = {"pod-1"}
        brain._poison_recycle_until[eid] = time.monotonic() + 300.0
        brain._poison_recycle_count[eid] = 1
        meta = DispatchMeta(pod_name="pod-1", poisoned=True)

        await brain._handle_poisoned_result(eid, "developer", "", meta, parallel=False)

        bb.transition_event_status.assert_not_awaited()
        bb.redis.delete.assert_not_awaited()
        brain._state_watcher.cancel.assert_not_called()
        bb.defer_event_status.assert_not_awaited()
        assert event.status == EventStatus.DEFERRED


class TestIsDeferWakeIndexScan:
    """T-4 (#376): _process_event_inner determines is_defer_wake via index-based scan."""

    @staticmethod
    async def _run_and_capture_is_defer_wake(event_id: str, conversation: list[ConversationTurn]) -> bool:
        from unittest.mock import MagicMock

        event = _make_event(event_id, status="active", conversation=conversation)
        event.processing_started_at = time.time() - 5.0
        brain = _make_brain(event)
        bb = brain.blackboard
        bb.EVENT_PREFIX = "darwin:event:"
        bb.stamp_event = AsyncMock()
        bb.record_event = AsyncMock()
        bb.mark_turns_evaluated = AsyncMock()
        bb.mark_turns_processed = AsyncMock()
        brain._broadcast = AsyncMock()
        brain._broadcast_status_update = AsyncMock()
        brain._get_adapter = AsyncMock(return_value=MagicMock())
        brain._process_with_llm = AsyncMock(return_value=False)

        await brain._process_event_inner(event_id)

        brain._process_with_llm.assert_awaited_once()
        return brain._process_with_llm.call_args.kwargs["is_defer_wake"]

    @pytest.mark.asyncio
    async def test_is_defer_wake_false_when_no_defer_turn_exists(self):
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="brain", action="route", status=MessageStatus.EVALUATED, timestamp=now - 10),
            ConversationTurn(turn=2, actor="developer", action="execute", status=MessageStatus.SENT, timestamp=now - 5),
        ]
        assert await self._run_and_capture_is_defer_wake("evt-dw-none", turns) is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize("agent_action", ["execute", "plan", "error", "question", "busy"])
    async def test_is_defer_wake_false_after_route_defer_terminal_agent_turn(self, agent_action):
        """Given brain.route -> brain.defer -> agent.{execute,plan,error,question,busy},
        When _process_event_inner evaluates the next cycle,
        Then is_defer_wake is False (stale defer superseded by terminal agent turn)."""
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="brain", action="route", status=MessageStatus.EVALUATED, timestamp=now - 20),
            ConversationTurn(turn=2, actor="brain", action="defer", status=MessageStatus.EVALUATED, timestamp=now - 10),
            ConversationTurn(turn=3, actor="developer", action=agent_action, status=MessageStatus.SENT, timestamp=now - 2),
        ]
        assert await self._run_and_capture_is_defer_wake(f"evt-dw-{agent_action}", turns) is False

    @pytest.mark.asyncio
    async def test_is_defer_wake_false_on_defer_then_route_with_skewed_timestamp(self):
        """Index scan ignores clock skew: brain.defer followed by brain.route -> False."""
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="brain", action="defer", status=MessageStatus.EVALUATED, timestamp=now - 5),
            ConversationTurn(turn=2, actor="brain", action="route", status=MessageStatus.EVALUATED, timestamp=now - 10),
        ]
        assert await self._run_and_capture_is_defer_wake("evt-dw-skew", turns) is False

    @pytest.mark.asyncio
    async def test_is_defer_wake_true_on_defer_then_system_notification(self):
        """Given brain.defer -> system.notification (StateWatcher wake),
        When _process_event_inner evaluates the wake cycle,
        Then is_defer_wake remains True."""
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="brain", action="defer", status=MessageStatus.EVALUATED, timestamp=now - 10),
            ConversationTurn(
                turn=2, actor="system", action="notification",
                thoughts="GitHub PR #42 checks finished", status=MessageStatus.SENT, timestamp=now - 2,
            ),
        ]
        assert await self._run_and_capture_is_defer_wake("evt-dw-sw", turns) is True

