# BlackBoard/tests/test_headhunter_jira_recovery.py
# @ai-rules:
# 1. [Constraint]: No real Jira, Claude, or Redis API calls. All mocked via unittest.mock.
# 2. [Pattern]: Reuses _make_issue and _make_mock_redis helpers from tests/test_headhunter_jira.py.
# 3. [Purpose]: Pin VMER-2483 waiting_approval active-key parity, bounded 1-shot duplicate recovery,
#    per-issue Redis state isolation, and _should_retry_duplicate_event edge cases.
"""Unit tests for HeadhunterJira waiting_approval parity and bounded duplicate-close recovery."""
from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest

from src.agents.headhunter_jira import HeadhunterJira
from src.state.archive_models import (
    ABSENT_RESULT,
    UNAVAILABLE_RESULT,
    ColdLookupResult,
    ColdLookupStatus,
)
from tests.test_headhunter_jira import _make_issue, _make_mock_redis


@pytest.fixture
def stub_blackboard():
    bb = MagicMock()
    bb.create_event = AsyncMock(return_value="evt-jira-001")
    bb.get_active_events = AsyncMock(return_value=[])
    bb.get_waiting_approval_events = AsyncMock(return_value=[])
    bb.get_active_events_with_status = AsyncMock(return_value={})
    bb.get_event = AsyncMock(return_value=None)
    bb.redis = _make_mock_redis()
    return bb


@pytest.fixture
def jira_head(stub_blackboard, monkeypatch):
    monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
    monkeypatch.setenv("JIRA_EMAIL", "bot@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "test-token")
    monkeypatch.setenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "bot-acct-123")
    monkeypatch.setenv("HEADHUNTER_JIRA_LABEL", "darwin")
    return HeadhunterJira(stub_blackboard)


def _make_stub_jira_event(
    *,
    status: str = "active",
    issue_key: str | None = "VMER-2464",
    source: str = "headhunter",
    subject_type: str = "jira",
    close_evidence: str | None = None,
    raw_evidence: object = None,
    use_raw_evidence: bool = False,
    turns: list | None = None,
) -> MagicMock:
    """Build a stub Blackboard EventDocument for HeadhunterJira dedup & recovery tests."""
    ev = MagicMock()
    ev.source = source
    ev.subject_type = subject_type
    ev.status = MagicMock()
    ev.status.value = status
    ev.event = MagicMock()
    if use_raw_evidence:
        ev.event.evidence = raw_evidence
    else:
        ev.event.evidence = MagicMock()
        ev.event.evidence.jira_context = {"issue_key": issue_key}
    if turns is not None:
        ev.conversation = turns
    elif close_evidence is not None:
        triage_turn = MagicMock()
        triage_turn.action = "triage"
        triage_turn.evidence = None
        close_turn = MagicMock()
        close_turn.action = "close"
        close_turn.evidence = close_evidence
        ev.conversation = [triage_turn, close_turn]
    else:
        ev.conversation = []
    return ev


def _make_bot_analysis_comment(comment_id: str = "c-bot", text: str = "Approved mission plan") -> dict:
    return {
        "id": comment_id,
        "author": {"accountId": "bot-acct-123"},
        "body": text,
    }


def _make_turn_stub(action: str, evidence: str | None = None) -> MagicMock:
    turn = MagicMock()
    turn.action = action
    turn.evidence = evidence
    return turn


class TestWaitingApprovalAndDuplicateRecovery:
    """VMER-2483: waiting_approval active-key parity and bounded 1-shot duplicate recovery."""

    @pytest.mark.asyncio
    async def test_get_active_jira_keys_includes_waiting_approval_dedups_ids_and_excludes_none(
        self, jira_head, stub_blackboard
    ):
        """Given active + waiting_approval Jira events with an overlapping ID and an explicit
        issue_key=None entry, _get_active_jira_keys unions and dedups IDs and excludes None."""
        events = {
            "evt-active": _make_stub_jira_event(status="active", issue_key="VMER-2463"),
            "evt-overlap": _make_stub_jira_event(status="waiting_approval", issue_key="VMER-2464"),
            "evt-waiting": _make_stub_jira_event(status="waiting_approval", issue_key="VMER-2465"),
            "evt-none-key": _make_stub_jira_event(status="active", issue_key=None),
        }
        stub_blackboard.get_active_events = AsyncMock(return_value=["evt-active", "evt-overlap", "evt-none-key"])
        stub_blackboard.get_waiting_approval_events = AsyncMock(return_value=["evt-overlap", "evt-waiting"])
        stub_blackboard.get_event = AsyncMock(side_effect=lambda eid: events.get(eid))

        keys = await jira_head._get_active_jira_keys()

        assert keys == {"VMER-2463", "VMER-2464", "VMER-2465"}
        assert None not in keys
        assert stub_blackboard.get_event.await_count == 4

    @pytest.mark.asyncio
    async def test_get_active_jira_keys_handles_dict_and_str_evidence(self, jira_head, stub_blackboard):
        """_get_active_jira_keys normalizes dict-typed evidence keys and safely skips legacy str evidence."""
        events = {
            "evt-dict": _make_stub_jira_event(
                status="active",
                use_raw_evidence=True,
                raw_evidence={"jira_context": {"issue_key": " vmer-2466 "}},
            ),
            "evt-str": _make_stub_jira_event(
                status="active",
                use_raw_evidence=True,
                raw_evidence="legacy string evidence",
            ),
        }
        stub_blackboard.get_active_events = AsyncMock(return_value=["evt-dict", "evt-str"])
        stub_blackboard.get_waiting_approval_events = AsyncMock(return_value=[])
        stub_blackboard.get_event = AsyncMock(side_effect=lambda eid: events.get(eid))

        keys = await jira_head._get_active_jira_keys()

        assert keys == {"VMER-2466"}

    @pytest.mark.asyncio
    async def test_get_active_jira_keys_isolates_poison_pill_value_error_but_propagates_transport_error(
        self, jira_head, stub_blackboard, caplog
    ):
        """Per-event ValueError/decode corruption is logged and skipped; transport errors propagate fail-closed."""
        good_ev = _make_stub_jira_event(status="active", issue_key="VMER-2467")

        async def _poison_get_event(eid: str):
            if eid == "evt-corrupt":
                raise ValueError("Pydantic validation error")
            return good_ev

        stub_blackboard.get_active_events = AsyncMock(return_value=["evt-corrupt", "evt-good"])
        stub_blackboard.get_waiting_approval_events = AsyncMock(return_value=[])
        stub_blackboard.get_event = AsyncMock(side_effect=_poison_get_event)

        with caplog.at_level("WARNING", logger="src.agents.headhunter_jira"):
            keys = await jira_head._get_active_jira_keys()

        assert keys == {"VMER-2467"}
        assert any("evt-corrupt" in r.message for r in caplog.records)

        stub_blackboard.get_event = AsyncMock(side_effect=ConnectionError("Redis unavailable"))
        with pytest.raises(ConnectionError, match="Redis unavailable"):
            await jira_head._get_active_jira_keys()

    @pytest.mark.asyncio
    async def test_poll_phase2_skips_active_key_scan_when_todo_empty(self, jira_head, stub_blackboard):
        """Idle-cycle optimization: when poll_todo returns [], get_active_events is never called."""
        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
        ):
            await jira_head.poll_and_process()

        stub_blackboard.get_active_events.assert_not_called()
        stub_blackboard.get_waiting_approval_events.assert_not_called()

    @pytest.mark.asyncio
    async def test_poll_phase2_case_insensitive_active_key_skip(self, jira_head, stub_blackboard):
        """Active Jira event with lowercase 'vmer-2464' prevents duplicate creation for 'VMER-2464'."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        active_ev = _make_stub_jira_event(status="active", issue_key="vmer-2464")
        stub_blackboard.get_active_events = AsyncMock(return_value=["evt-lower"])
        stub_blackboard.get_waiting_approval_events = AsyncMock(return_value=[])
        stub_blackboard.get_event = AsyncMock(side_effect=lambda eid: active_ev if eid == "evt-lower" else None)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await jira_head.poll_and_process()

        mock_create.assert_not_called()

    @pytest.mark.asyncio
    async def test_poll_phase2_skips_ticket_with_parked_waiting_approval_event(
        self, jira_head, stub_blackboard
    ):
        """Given a To Do ticket with no Redis event_created state but a parked waiting_approval event,
        poll_and_process Phase 2 skips it and creates no duplicate event."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        parked = _make_stub_jira_event(status="waiting_approval", issue_key="VMER-2464")
        stub_blackboard.get_active_events = AsyncMock(return_value=[])
        stub_blackboard.get_waiting_approval_events = AsyncMock(return_value=["evt-parked"])
        stub_blackboard.get_event = AsyncMock(side_effect=lambda eid: parked if eid == "evt-parked" else None)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="analysis"),
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-unexpected") as mock_create,
        ):
            await jira_head.poll_and_process()

        mock_create.assert_not_called()

    @pytest.mark.asyncio
    async def test_poll_phase2_retries_once_on_duplicate_closed_event_then_stays_parked(
        self, jira_head, stub_blackboard, caplog
    ):
        """Given phase='event_created' pointing to a closed duplicate event, Phase 2 retries once,
        persists duplicate_retried=True, and skips any subsequent poll even if the retry also closes as duplicate."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        issue["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await jira_head._set_issue_state("VMER-2464", {"phase": "event_created", "event_id": "evt-dup-1"})

        dup_events = {
            "evt-dup-1": _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate"),
            "evt-retry-2": _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate"),
        }
        stub_blackboard.get_event = AsyncMock(side_effect=lambda eid: dup_events.get(eid))

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_claude_analysis", new_callable=AsyncMock) as mock_analyze,
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-retry-2") as mock_create,
            caplog.at_level("INFO", logger="src.agents.headhunter_jira"),
        ):
            # Poll 1: recovers once from duplicate-closed event
            await jira_head.poll_and_process()

            mock_analyze.assert_not_called()
            mock_create.assert_called_once()
            assert any("recovering from prior duplicate-closed event evt-dup-1" in r.message for r in caplog.records)
            state = await jira_head._get_issue_state("VMER-2464")
            assert state["phase"] == "event_created"
            assert state["event_id"] == "evt-retry-2"
            assert state.get("duplicate_retried") is True

            # Poll 2: even though evt-retry-2 also closed as duplicate, monotonic guard stays parked
            await jira_head.poll_and_process()
            mock_create.assert_called_once()

    @pytest.mark.asyncio
    async def test_poll_phase2_flow_gate_closed_mid_cycle_suppresses_recovery_log_and_preserves_state(
        self, jira_head, stub_blackboard, caplog
    ):
        """Given a duplicate-closed event and a flow gate that closes mid-cycle, Phase 2 must NOT
        create an event, must NOT emit the recovery INFO log, and must leave duplicate_retried unset."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        issue["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await jira_head._set_issue_state("VMER-2464", {"phase": "event_created", "event_id": "evt-dup-1"})
        dup_ev = _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate")
        stub_blackboard.get_event = AsyncMock(return_value=dup_ev)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "check_flow_gate", new_callable=AsyncMock, side_effect=[True, False]) as mock_gate,
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-unexpected") as mock_create,
            caplog.at_level("INFO", logger="src.agents.headhunter_jira"),
        ):
            await jira_head.poll_and_process()

        assert mock_gate.await_count == 2
        mock_create.assert_not_called()
        assert not any("recovering from prior duplicate-closed event" in r.message for r in caplog.records)
        state = await jira_head._get_issue_state("VMER-2464")
        assert not state.get("duplicate_retried")

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state_payload,close_evidence",
        [
            ({"phase": "event_created", "event_id": "evt-dup-1", "duplicate_retried": True}, "duplicate"),
            ({"phase": "event_created", "event_id": "evt-res-1"}, "resolved"),
        ],
    )
    async def test_poll_phase2_skips_when_already_retried_or_closed_resolved(
        self, jira_head, stub_blackboard, state_payload, close_evidence
    ):
        """Given duplicate_retried=True OR prior event closed with evidence='resolved',
        Phase 2 skips the issue and creates no new event."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        await jira_head._set_issue_state("VMER-2464", state_payload)
        prior_ev = _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence=close_evidence)
        stub_blackboard.get_event = AsyncMock(return_value=prior_ev)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-unexpected") as mock_create,
        ):
            await jira_head.poll_and_process()

        mock_create.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "bad_state,get_event_side_effect,expected_event_id,expect_warning",
        [
            ({"phase": "event_created"}, lambda eid: None, None, False),
            ({"phase": "event_created", "event_id": ""}, lambda eid: None, None, False),
            ({"phase": "event_created", "event_id": "   "}, lambda eid: None, None, False),
            ({"phase": "event_created", "event_id": 123}, lambda eid: None, None, False),
            ({"phase": "event_created", "event_id": "evt-missing"}, lambda eid: None, "evt-missing", False),
            ({"phase": "event_created", "event_id": "evt-boom"}, RuntimeError("Redis timeout"), "evt-boom", True),
        ],
    )
    async def test_poll_phase2_fail_closed_on_missing_none_or_error_and_continues_loop(
        self,
        jira_head,
        stub_blackboard,
        caplog,
        bad_state,
        get_event_side_effect,
        expected_event_id,
        expect_warning,
    ):
        """Given invalid/missing event_id, get_event() returning None, or get_event() raising RuntimeError,
        Phase 2 fails closed for that issue and continues processing subsequent To Do issues."""
        bad_issue = _make_issue(key="VMER-2461", status="To Do")
        healthy_issue = _make_issue(key="VMER-2462", status="To Do")
        healthy_issue["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await jira_head._set_issue_state("VMER-2461", bad_state)

        stub_blackboard.get_event = AsyncMock(side_effect=get_event_side_effect)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[bad_issue, healthy_issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-2462") as mock_create,
            caplog.at_level("WARNING", logger="src.agents.headhunter_jira"),
        ):
            await jira_head.poll_and_process()

        mock_create.assert_called_once()
        assert mock_create.call_args[0][0]["key"] == "VMER-2462"
        if expected_event_id is None:
            stub_blackboard.get_event.assert_not_called()
        else:
            stub_blackboard.get_event.assert_awaited_once_with(expected_event_id)
        if expect_warning:
            assert any(expected_event_id in r.message for r in caplog.records)

    @pytest.mark.asyncio
    async def test_bot_comment_recovery_preclaims_budget_when_brain_plan_raises(
        self, jira_head, stub_blackboard
    ):
        """Bot-comment path + _run_brain_plan raising across 3 cycles is bounded to 1 attempt via pre-claim."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        issue["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await jira_head._set_issue_state("VMER-2464", {"phase": "event_created", "event_id": "evt-dup-1"})
        dup_ev = _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate")
        stub_blackboard.get_event = AsyncMock(return_value=dup_ev)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, side_effect=RuntimeError("LLM down")) as mock_plan,
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            for _ in range(3):
                await jira_head.poll_and_process()

        assert mock_plan.await_count == 1
        mock_create.assert_not_called()
        state = await jira_head._get_issue_state("VMER-2464")
        assert state["duplicate_retried"] is True

    @pytest.mark.asyncio
    async def test_bot_comment_recovery_bounded_when_create_event_or_post_state_write_raises(
        self, jira_head, stub_blackboard
    ):
        """Bot-comment recovery stays bounded to 1 attempt if create_jira_event raises, AND if
        post-create _set_issue_state raises after creating an event that subsequently closes."""
        # Case A: create_jira_event raises
        issue_a = _make_issue(key="VMER-2464", status="To Do")
        issue_a["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await jira_head._set_issue_state("VMER-2464", {"phase": "event_created", "event_id": "evt-dup-a"})
        dup_ev = _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate")
        stub_blackboard.get_event = AsyncMock(return_value=dup_ev)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue_a]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, side_effect=RuntimeError("BB write failed")) as mock_create_a,
        ):
            await jira_head.poll_and_process()
            await jira_head.poll_and_process()

        assert mock_create_a.await_count == 1

        # Case B: post-create _set_issue_state raises after pre-claim succeeded
        issue_b = _make_issue(key="VMER-2465", status="To Do")
        issue_b["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await jira_head._set_issue_state("VMER-2465", {"phase": "event_created", "event_id": "evt-dup-b"})
        dup_ev_b = _make_stub_jira_event(status="closed", issue_key="VMER-2465", close_evidence="duplicate")
        stub_blackboard.get_event = AsyncMock(return_value=dup_ev_b)

        real_set = jira_head._set_issue_state
        call_count = 0

        async def _flaky_set_state(key: str, state: dict) -> None:
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise RuntimeError("Redis blip on final save")
            await real_set(key, state)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue_b]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-retry-b") as mock_create_b,
            patch.object(jira_head, "_set_issue_state", side_effect=_flaky_set_state),
        ):
            await jira_head.poll_and_process()
            # Next poll: even with retry event already closed, pre-claimed duplicate_retried blocks a 2nd event
            await jira_head.poll_and_process()

        mock_create_b.assert_called_once()
        state_b = await jira_head._get_issue_state("VMER-2465")
        assert state_b["duplicate_retried"] is True

    @pytest.mark.asyncio
    async def test_direct_to_todo_duplicate_retry_preserves_flag_across_record_analysis_failure(
        self, jira_head, stub_blackboard
    ):
        """Direct-to-To-Do retry: when _run_claude_analysis runs and _run_brain_plan raises on cycle 1,
        _record_analysis must persist duplicate_retried=True on phase='analyzed'; cycle 2 creates the event
        preserving duplicate_retried=True; cycle 3 stays parked even if the retry event closes as duplicate."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        await jira_head._set_issue_state("VMER-2464", {"phase": "event_created", "event_id": "evt-dup-1"})

        dup_events = {
            "evt-dup-1": _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate"),
            "evt-retry-2": _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate"),
        }
        stub_blackboard.get_event = AsyncMock(side_effect=lambda eid: dup_events.get(eid))

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="Fresh analysis") as mock_analyze,
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, side_effect=RuntimeError("transient")) as mock_plan,
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-retry-2") as mock_create,
        ):
            # Cycle 1: analysis runs & caches, then _run_brain_plan raises
            await jira_head.poll_and_process()

            mock_analyze.assert_called_once()
            mock_create.assert_not_called()
            state_after_c1 = await jira_head._get_issue_state("VMER-2464")
            assert state_after_c1["phase"] == "analyzed"
            assert state_after_c1["analysis"] == "Fresh analysis"
            assert state_after_c1.get("duplicate_retried") is True
            assert state_after_c1.get("plan_failures") == 1

            # Cycle 2: _run_brain_plan succeeds, reuses cached analysis, creates event with duplicate_retried=True
            mock_plan.side_effect = None
            mock_plan.return_value = "plan: ok"
            await jira_head.poll_and_process()

            mock_analyze.assert_called_once()
            mock_create.assert_called_once()
            state_after_c2 = await jira_head._get_issue_state("VMER-2464")
            assert state_after_c2["phase"] == "event_created"
            assert state_after_c2["event_id"] == "evt-retry-2"
            assert state_after_c2.get("duplicate_retried") is True

            # Cycle 3: even if evt-retry-2 also closes as duplicate, never >1 created event
            await jira_head.poll_and_process()
            mock_create.assert_called_once()

    @pytest.mark.asyncio
    async def test_direct_to_todo_persistent_brain_plan_failure_bounded_at_max_retries(
        self, jira_head, stub_blackboard
    ):
        """Direct-to-To-Do recovery with persistent _run_brain_plan errors stops at _MAX_RECOVERY_PLAN_FAILURES (2)."""
        issue = _make_issue(key="VMER-2464", status="To Do")
        await jira_head._set_issue_state("VMER-2464", {"phase": "event_created", "event_id": "evt-dup-1"})
        dup_ev = _make_stub_jira_event(status="closed", issue_key="VMER-2464", close_evidence="duplicate")
        stub_blackboard.get_event = AsyncMock(return_value=dup_ev)

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="Fresh analysis") as mock_analyze,
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, side_effect=RuntimeError("persistent")) as mock_plan,
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            for _ in range(4):
                await jira_head.poll_and_process()

        assert mock_analyze.await_count == 1
        assert mock_plan.await_count == jira_head._MAX_RECOVERY_PLAN_FAILURES
        mock_create.assert_not_called()
        state = await jira_head._get_issue_state("VMER-2464")
        assert state["phase"] == "analyzed"
        assert state["plan_failures"] == jira_head._MAX_RECOVERY_PLAN_FAILURES

    @pytest.mark.asyncio
    @pytest.mark.parametrize("corrupt_payload", ["{bad", "[]"])
    async def test_poll_phase2_isolates_corrupt_redis_state_per_issue(
        self, jira_head, stub_blackboard, caplog, corrupt_payload
    ):
        """Corrupt JSON or non-dict JSON in Redis for VMER-2461 fails closed while VMER-2462 still proceeds."""
        bad_issue = _make_issue(key="VMER-2461", status="To Do")
        healthy_issue = _make_issue(key="VMER-2462", status="To Do")
        healthy_issue["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        stub_blackboard.redis._store[f"{jira_head.REDIS_PREFIX}VMER-2461"] = corrupt_payload

        with (
            patch.object(jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(jira_head, "poll_todo", new_callable=AsyncMock, return_value=[bad_issue, healthy_issue]),
            patch.object(jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[], create=True),
            patch.object(jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-2462") as mock_create,
            caplog.at_level("WARNING", logger="src.agents.headhunter_jira"),
        ):
            await jira_head.poll_and_process()

        mock_create.assert_called_once()
        assert mock_create.call_args[0][0]["key"] == "VMER-2462"
        assert any("VMER-2461" in r.message for r in caplog.records)


class TestShouldRetryDuplicateEvent:
    """Direct unit tests for HeadhunterJira._should_retry_duplicate_event edge cases."""

    @pytest.mark.asyncio
    async def test_multi_close_turns_uses_latest_close_turn(self, jira_head, stub_blackboard):
        """Reverse scan inspects the most recent close turn."""
        ev_resolved_last = _make_stub_jira_event(
            status="closed",
            turns=[_make_turn_stub("close", "duplicate"), _make_turn_stub("close", "resolved")],
        )
        stub_blackboard.get_event = AsyncMock(return_value=ev_resolved_last)
        assert await jira_head._should_retry_duplicate_event("VMER-2464", {"event_id": "evt-1"}) is False

        ev_dup_last = _make_stub_jira_event(
            status="closed",
            turns=[_make_turn_stub("close", "resolved"), _make_turn_stub("close", "duplicate")],
        )
        stub_blackboard.get_event = AsyncMock(return_value=ev_dup_last)
        assert await jira_head._should_retry_duplicate_event("VMER-2464", {"event_id": "evt-1"}) is True

    @pytest.mark.asyncio
    async def test_closed_event_without_close_turns_returns_false(self, jira_head, stub_blackboard):
        """Closed event with no action='close' turn fails closed (False)."""
        ev = _make_stub_jira_event(status="closed", turns=[_make_turn_stub("triage", None)])
        stub_blackboard.get_event = AsyncMock(return_value=ev)
        assert await jira_head._should_retry_duplicate_event("VMER-2464", {"event_id": "evt-1"}) is False

    @pytest.mark.asyncio
    async def test_active_non_closed_event_returns_false(self, jira_head, stub_blackboard):
        """Non-closed event returns False even if a close turn exists."""
        ev = _make_stub_jira_event(status="active", turns=[_make_turn_stub("close", "duplicate")])
        stub_blackboard.get_event = AsyncMock(return_value=ev)
        assert await jira_head._should_retry_duplicate_event("VMER-2464", {"event_id": "evt-1"}) is False

    @pytest.mark.asyncio
    async def test_dict_shaped_turns_supported(self, jira_head, stub_blackboard):
        """Dict-shaped conversation turns are handled identically to ConversationTurn models."""
        ev = _make_stub_jira_event(
            status="closed",
            turns=[
                {"action": "triage", "evidence": None},
                {"action": "close", "evidence": "duplicate"},
            ],
        )
        stub_blackboard.get_event = AsyncMock(return_value=ev)
        assert await jira_head._should_retry_duplicate_event("VMER-2464", {"event_id": "evt-1"}) is True


# =========================================================================
# Step 3: Probe T-7, Tri-State Reconciler, WIP-Decoupling & T-6 Feedback
# =========================================================================


class _FakeRedisBlackboard:
    """Concrete stub BlackboardState backed by fakeredis.aioredis.FakeRedis.

    Defines get_event_lookup and Jira mission state facade methods on the CLASS
    so inspect.iscoroutinefunction(getattr(type(bb), method_name, None)) is True.
    """

    JIRA_MISSION_PREFIX = "darwin:headhunter:jira:"
    JIRA_MISSION_DISMISSED_PREFIX = "darwin:headhunter:jira:dismissed:"

    def __init__(self, redis_client) -> None:
        self.redis = redis_client
        self.created_events: list[dict] = []
        self.active_ids: list[str] = []
        self.waiting_ids: list[str] = []
        self.events_by_id: dict[str, object] = {}
        self.lookup_handler = None
        self.get_active_events_calls = 0
        self.get_waiting_approval_events_calls = 0

    async def get_jira_mission_state(self, issue_key: str) -> dict | None:
        raw = await self.redis.get(f"{self.JIRA_MISSION_PREFIX}{issue_key}")
        if not raw:
            return None
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except (TypeError, ValueError):
            return None

    async def set_jira_mission_state(
        self, issue_key: str, state: dict, ttl_seconds: int = 604800,
    ) -> None:
        await self.redis.set(
            f"{self.JIRA_MISSION_PREFIX}{issue_key}",
            json.dumps(state),
            ex=max(1, int(ttl_seconds)),
        )

    async def get_jira_mission_states(self, issue_keys: list[str]) -> dict[str, dict | None]:
        if not issue_keys:
            return {}
        raw_values = await self.redis.mget([f"{self.JIRA_MISSION_PREFIX}{k}" for k in issue_keys])
        out: dict[str, dict | None] = {}
        for k, raw in zip(issue_keys, raw_values):
            if not raw:
                out[k] = None
                continue
            text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            try:
                parsed = json.loads(text)
                out[k] = parsed if isinstance(parsed, dict) else None
            except (TypeError, ValueError):
                out[k] = None
        return out

    async def set_jira_mission_dismissed(self, issue_key: str, ttl_seconds: int = 300) -> None:
        await self.redis.set(
            f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}",
            "1",
            ex=max(1, int(ttl_seconds)),
        )

    async def is_jira_mission_dismissed(self, issue_key: str) -> bool:
        return bool(await self.redis.exists(f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}"))

    async def clear_jira_mission_dismissed(self, issue_key: str) -> None:
        await self.redis.delete(f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}")

    async def clear_jira_mission_state(self, issue_key: str) -> None:
        await self.redis.delete(f"{self.JIRA_MISSION_PREFIX}{issue_key}")

    async def get_active_events(self) -> list[str]:
        self.get_active_events_calls += 1
        return list(self.active_ids)

    async def get_waiting_approval_events(self) -> list[str]:
        self.get_waiting_approval_events_calls += 1
        return list(self.waiting_ids)

    async def get_active_events_with_status(self) -> dict[str, str]:
        return {eid: "active" for eid in self.active_ids}

    async def get_event(self, event_id: str):
        return self.events_by_id.get(event_id)

    async def get_event_lookup(self, event_id: str) -> ColdLookupResult:
        if self.lookup_handler is not None:
            return await self.lookup_handler(event_id)
        ev = self.events_by_id.get(event_id)
        if ev is not None:
            return ColdLookupResult(ColdLookupStatus.FOUND, ev)
        return ABSENT_RESULT

    async def create_event(self, **kwargs) -> str:
        eid = f"evt-created-{len(self.created_events) + 1}"
        self.created_events.append(kwargs)
        return eid


def _extract_snapshot_items(snap) -> tuple[list[dict], int | None]:
    """Normalize dict or dataclass snapshot payload to (list_of_item_dicts, pending_count)."""
    if isinstance(snap, dict):
        raw_items = snap.get("items") or []
        pending = snap.get("pending_count")
    else:
        raw_items = getattr(snap, "items", []) or []
        pending = getattr(snap, "pending_count", None)
    items: list[dict] = []
    for item in raw_items:
        if isinstance(item, dict):
            items.append(item)
        else:
            items.append(dict(vars(item)))
    return items, pending


def _make_watcher_mention_comment(comment_id: str = "c-human", author_id: str = "watcher-1") -> dict:
    return {
        "id": comment_id,
        "author": {"accountId": author_id},
        "body": {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "mention", "attrs": {"id": "bot-acct-123", "text": "@bot"}},
                        {"type": "text", "text": " please re-evaluate"},
                    ],
                }
            ],
        },
    }


@pytest.fixture
def fake_redis():
    return fakeredis.aioredis.FakeRedis(decode_responses=True)


@pytest.fixture
def fake_bb(fake_redis):
    return _FakeRedisBlackboard(fake_redis)


@pytest.fixture
def step3_jira_head(fake_bb, monkeypatch):
    monkeypatch.setenv("JIRA_URL", "https://jira.example.com")
    monkeypatch.setenv("JIRA_EMAIL", "bot@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "test-token")
    monkeypatch.setenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "bot-acct-123")
    monkeypatch.setenv("HEADHUNTER_JIRA_LABEL", "darwin")
    return HeadhunterJira(fake_bb)


class TestStep3TriStateReconcilerAndProbe:
    """Step 3 Red-First ATDD: Probe T-7 TOCTOU CAS, T-4/T-5 tri-state reconciler, WIP decoupling, T-6 feedback."""

    # -----------------------------------------------------------------
    # Probe T-7: Barrier-controlled interleaving with fakeredis.aioredis
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step3_probe_t7_proj101_dismiss_mid_analysis_aborts_comment_and_omits_snapshot(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """Given PROJ-101 in Planning with no state, when dismissed mid-analysis,
        then post_comment is NOT called, Redis state is absent, and snapshot omits PROJ-101."""
        issue = _make_issue(key="PROJ-101", status="Planning")
        entered = asyncio.Event()
        release = asyncio.Event()

        async def _slow_analysis(_content: str, _prompt: str | None = None) -> str:
            entered.set()
            await release.wait()
            return "Draft analysis for PROJ-101"

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", side_effect=_slow_analysis),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-1") as mock_post,
        ):
            poll_task = asyncio.create_task(step3_jira_head.poll_and_process())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5.0)
                await fake_bb.clear_jira_mission_state("PROJ-101")
                await fake_bb.set_jira_mission_dismissed("PROJ-101")
            finally:
                release.set()
            await asyncio.wait_for(poll_task, timeout=5.0)

        mock_post.assert_not_called()
        assert await fake_redis.exists(f"{step3_jira_head.REDIS_PREFIX}PROJ-101") == 0
        items, _ = _extract_snapshot_items(step3_jira_head.get_platform_snapshot())
        assert "PROJ-101" not in {i["key"] for i in items}

    @pytest.mark.asyncio
    async def test_step3_probe_t7_proj102_superseded_reanalyze_nonce_skips_comment_then_reruns(
        self, step3_jira_head, fake_bb
    ):
        """Given PROJ-102 in Planning with reanalyze_requested op_nonce='n1', when re-requested with 'n2'
        mid-analysis, stale 'n1' emits zero comments, Redis retains 'n2', and next poll settles to 'analyzed'."""
        issue = _make_issue(key="PROJ-102", status="Planning")
        await fake_bb.set_jira_mission_state(
            "PROJ-102",
            {"phase": "reanalyze_requested", "op_nonce": "n1", "analysis": "old", "last_comment_id": "c-old"},
        )
        entered = asyncio.Event()
        release = asyncio.Event()
        calls = 0

        async def _barried_analysis(_content: str, _prompt: str | None = None) -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                entered.set()
                await release.wait()
                return "Stale analysis n1"
            return "Fresh analysis n2"

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", side_effect=_barried_analysis),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-n2") as mock_post,
        ):
            poll1 = asyncio.create_task(step3_jira_head.poll_and_process())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5.0)
                await fake_bb.set_jira_mission_state(
                    "PROJ-102",
                    {"phase": "reanalyze_requested", "op_nonce": "n2", "analysis": "old", "last_comment_id": "c-old"},
                )
            finally:
                release.set()
            await asyncio.wait_for(poll1, timeout=5.0)

            mock_post.assert_not_called()
            mid_state = await fake_bb.get_jira_mission_state("PROJ-102")
            assert mid_state is not None
            assert mid_state["phase"] == "reanalyze_requested"
            assert mid_state["op_nonce"] == "n2"

            await step3_jira_head.poll_and_process()

        mock_post.assert_awaited_once()
        final_state = await fake_bb.get_jira_mission_state("PROJ-102")
        assert final_state is not None
        assert final_state["phase"] == "analyzed"
        assert final_state["analysis"] == "Fresh analysis n2"

    @pytest.mark.asyncio
    async def test_step3_probe_t7_proj104_dismiss_mid_brain_plan_aborts_create_event(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """Given PROJ-104 in To Do (analyzed), when dismissed mid-_run_brain_plan,
        then create_jira_event is NOT called and Redis/snapshot omit PROJ-104."""
        issue = _make_issue(key="PROJ-104", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-104",
            {"phase": "analyzed", "analysis": "Approved plan", "last_comment_id": "c-1"},
        )
        entered = asyncio.Event()
        release = asyncio.Event()

        async def _slow_plan(_content: str, _analysis: str) -> str:
            entered.set()
            await release.wait()
            return "plan: ok\nsteps: []"

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_brain_plan", side_effect=_slow_plan),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-zombie") as mock_create,
        ):
            poll_task = asyncio.create_task(step3_jira_head.poll_and_process())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5.0)
                await fake_bb.clear_jira_mission_state("PROJ-104")
                await fake_bb.set_jira_mission_dismissed("PROJ-104")
            finally:
                release.set()
            await asyncio.wait_for(poll_task, timeout=5.0)

        mock_create.assert_not_called()
        assert await fake_redis.exists(f"{step3_jira_head.REDIS_PREFIX}PROJ-104") == 0
        items, _ = _extract_snapshot_items(step3_jira_head.get_platform_snapshot())
        assert "PROJ-104" not in {i["key"] for i in items}

    # -----------------------------------------------------------------
    # T-4 & T-5: Tri-state lookup, empty event_id, orphan, Planning reset, TTL
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step3_t4_event_created_empty_event_id_transitions_to_stalled(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """event_created with event_id='' transitions to stalled (missing_event_id), preserves analysis/anchor, refreshes TTL."""
        issue = _make_issue(key="PROJ-103", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-103",
            {"phase": "event_created", "event_id": "", "analysis": "kept-analysis", "last_comment_id": "c-keep"},
            ttl_seconds=60,
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        mock_create.assert_not_called()
        state = await fake_bb.get_jira_mission_state("PROJ-103")
        assert state is not None
        assert state["phase"] == "stalled"
        assert state["close_reason"] == "missing_event_id"
        assert state["event_id"] is None
        assert state["analysis"] == "kept-analysis"
        assert state["last_comment_id"] == "c-keep"
        assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

    @pytest.mark.asyncio
    @pytest.mark.parametrize("mode", ["unavailable", "raises"])
    async def test_step3_t5_lookup_unavailable_or_raises_holds_event_created_and_refreshes_ttl(
        self, step3_jira_head, fake_bb, fake_redis, mode
    ):
        """PG16 UNAVAILABLE or raised exception holds event_created and refreshes TTL without stalling."""
        issue = _make_issue(key="PROJ-103", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-103",
            {"phase": "event_created", "event_id": "evt-cold"},
            ttl_seconds=60,
        )

        async def _lookup(_eid: str) -> ColdLookupResult:
            if mode == "raises":
                raise RuntimeError("pg down")
            return UNAVAILABLE_RESULT

        fake_bb.lookup_handler = _lookup

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        mock_create.assert_not_called()
        state = await fake_bb.get_jira_mission_state("PROJ-103")
        assert state is not None
        assert state["phase"] == "event_created"
        assert state["event_id"] == "evt-cold"
        assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

    @pytest.mark.asyncio
    async def test_step3_t4_lookup_absent_transitions_to_stalled_and_refreshes_ttl(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """ABSENT event transitions to stalled with TTL refreshed on initial and subsequent polls."""
        issue = _make_issue(key="PROJ-103", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-103",
            {"phase": "event_created", "event_id": "evt-cold", "analysis": "a1", "last_comment_id": "c1"},
            ttl_seconds=60,
        )

        async def _lookup(_eid: str) -> ColdLookupResult:
            return ABSENT_RESULT

        fake_bb.lookup_handler = _lookup

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()
            state = await fake_bb.get_jira_mission_state("PROJ-103")
            assert state is not None
            assert state["phase"] == "stalled"
            assert state["event_id"] == "evt-cold"
            assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

            await fake_redis.expire(f"{step3_jira_head.REDIS_PREFIX}PROJ-103", 60)
            await step3_jira_head.poll_and_process()
            assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

        mock_create.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("close_evidence", ["timeout", "resolved"])
    async def test_step3_t4_lookup_closed_non_duplicate_transitions_to_stalled(
        self, step3_jira_head, fake_bb, fake_redis, close_evidence
    ):
        """FOUND(closed, timeout/resolved) transitions to stalled preserving event_id/close_reason and refreshes TTL."""
        issue = _make_issue(key="PROJ-103", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-103",
            {"phase": "event_created", "event_id": "evt-cold", "analysis": "a1", "last_comment_id": "c1"},
            ttl_seconds=60,
        )
        closed_ev = _make_stub_jira_event(status="closed", issue_key="PROJ-103", close_evidence=close_evidence)
        fake_bb.events_by_id["evt-cold"] = closed_ev

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()
            state = await fake_bb.get_jira_mission_state("PROJ-103")
            assert state is not None
            assert state["phase"] == "stalled"
            assert state["event_id"] == "evt-cold"
            assert state["close_reason"] == close_evidence
            assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

            await fake_redis.expire(f"{step3_jira_head.REDIS_PREFIX}PROJ-103", 60)
            await step3_jira_head.poll_and_process()
            assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

        mock_create.assert_not_called()

    @pytest.mark.asyncio
    async def test_step3_t4_lookup_closed_duplicate_retries_once_then_stalls(
        self, step3_jira_head, fake_bb
    ):
        """FOUND(closed, duplicate) retries once on 1st occurrence, then transitions to stalled on 2nd."""
        issue = _make_issue(key="PROJ-103", status="To Do")
        issue["fields"]["comment"]["comments"] = [_make_bot_analysis_comment()]
        await fake_bb.set_jira_mission_state("PROJ-103", {"phase": "event_created", "event_id": "evt-dup-1"})
        fake_bb.events_by_id["evt-dup-1"] = _make_stub_jira_event(status="closed", issue_key="PROJ-103", close_evidence="duplicate")
        fake_bb.events_by_id["evt-dup-2"] = _make_stub_jira_event(status="closed", issue_key="PROJ-103", close_evidence="duplicate")

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-dup-2") as mock_create,
        ):
            await step3_jira_head.poll_and_process()
            state1 = await fake_bb.get_jira_mission_state("PROJ-103")
            assert state1 is not None
            assert state1["phase"] == "event_created"
            assert state1["event_id"] == "evt-dup-2"
            assert state1["duplicate_retried"] is True

            await step3_jira_head.poll_and_process()
            state2 = await fake_bb.get_jira_mission_state("PROJ-103")
            assert state2 is not None
            assert state2["phase"] == "stalled"
            assert state2["event_id"] == "evt-dup-2"
            assert state2["duplicate_retried"] is True

        mock_create.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initial_phase", ["stalled", "event_created"])
    async def test_step3_t4_move_to_planning_autoresets_stalled_and_event_created_to_analyzed(
        self, step3_jira_head, fake_bb, initial_phase
    ):
        """Moving a stalled or event_created ticket back to Planning auto-resets to analyzed anchored to bot comment."""
        issue = _make_issue(key="PROJ-103", status="Planning")
        issue["fields"]["comment"]["comments"] = [
            _make_bot_analysis_comment("c-bot", "Prior bot plan"),
            _make_watcher_mention_comment("c-human", "watcher-1"),
        ]
        await fake_bb.set_jira_mission_state(
            "PROJ-103",
            {"phase": initial_phase, "event_id": "evt-old", "close_reason": "timeout"},
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "get_watchers", new_callable=AsyncMock, return_value={"watcher-1"}),
            patch.object(step3_jira_head, "analyze_and_comment", new_callable=AsyncMock, return_value=("c-new", "Re-evaluated")) as mock_analyze,
        ):
            await step3_jira_head.poll_and_process()

        mock_analyze.assert_awaited_once()
        state = await fake_bb.get_jira_mission_state("PROJ-103")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["last_comment_id"] == "c-new"

    @pytest.mark.asyncio
    async def test_step3_t4_in_progress_orphan_records_stalled_without_spawning(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """In Progress ticket with no Redis state and no live event records stalled(orphaned_in_progress)."""
        issue = _make_issue(key="PROJ-103", status="In Progress")

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        mock_create.assert_not_called()
        state = await fake_bb.get_jira_mission_state("PROJ-103")
        assert state is not None
        assert state["phase"] == "stalled"
        assert state["close_reason"] == "orphaned_in_progress"
        assert state["event_id"] is None
        assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-103") > 60_000

    # -----------------------------------------------------------------
    # WIP-Full Decoupling & Active-Event Dict Self-Healing
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step3_wip_full_decouples_poll_reconcile_ttl_and_snapshot(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """With check_flow_gate() -> False, all 3 statuses are polled, stalled TTL refreshes,
        snapshot includes PROJ-105 (wip_blocked=True), PROJ-106, PROJ-107, and zero events spawn."""
        i105 = _make_issue(key="PROJ-105", status="To Do")
        i106 = _make_issue(key="PROJ-106", status="In Progress")
        i107 = _make_issue(key="PROJ-107", status="To Do")
        await fake_bb.set_jira_mission_state("PROJ-105", {"phase": "analyzed", "analysis": "ready"})
        await fake_bb.set_jira_mission_state("PROJ-106", {"phase": "event_created", "event_id": "evt-106"})
        await fake_bb.set_jira_mission_state("PROJ-107", {"phase": "stalled", "close_reason": "timeout"}, ttl_seconds=60)
        fake_bb.events_by_id["evt-106"] = _make_stub_jira_event(status="active", issue_key="PROJ-106")
        fake_bb.active_ids = ["evt-106"]

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]) as p_plan,
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[i105, i107]) as p_todo,
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[i106]) as p_ip,
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=False),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        p_plan.assert_awaited_once()
        p_todo.assert_awaited_once()
        p_ip.assert_awaited_once()
        mock_create.assert_not_called()
        assert await fake_redis.ttl(f"{step3_jira_head.REDIS_PREFIX}PROJ-107") > 60_000

        items, _ = _extract_snapshot_items(step3_jira_head.get_platform_snapshot())
        by_key = {i["key"]: i for i in items}
        assert {"PROJ-105", "PROJ-106", "PROJ-107"}.issubset(by_key.keys())
        assert by_key["PROJ-105"].get("wip_blocked") is True

    @pytest.mark.asyncio
    async def test_step3_get_active_jira_events_returns_dict_and_skips_when_both_empty(
        self, step3_jira_head, fake_bb
    ):
        """_get_active_jira_events returns norm_key -> event_id; skipped only when BOTH todo & in_progress empty."""
        fake_bb.active_ids = ["evt-105"]
        fake_bb.waiting_ids = ["evt-106"]
        fake_bb.events_by_id = {
            "evt-105": _make_stub_jira_event(status="active", issue_key="proj-105"),
            "evt-106": _make_stub_jira_event(status="waiting_approval", issue_key="PROJ-106"),
        }

        mapping = await step3_jira_head._get_active_jira_events()
        assert mapping == {"PROJ-105": "evt-105", "PROJ-106": "evt-106"}

        fake_bb.get_active_events_calls = 0
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
        ):
            await step3_jira_head.poll_and_process()
        assert fake_bb.get_active_events_calls == 0

        ip_issue = _make_issue(key="PROJ-106", status="In Progress")
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[ip_issue]),
        ):
            await step3_jira_head.poll_and_process()
        assert fake_bb.get_active_events_calls == 1

    @pytest.mark.asyncio
    async def test_step3_missing_redis_state_self_heals_from_active_jira_events(
        self, step3_jira_head, fake_bb
    ):
        """Missing Redis state with key present in _get_active_jira_events self-heals to event_created."""
        issue = _make_issue(key="PROJ-106", status="In Progress")
        fake_bb.active_ids = ["evt-live-106"]
        fake_bb.events_by_id["evt-live-106"] = _make_stub_jira_event(status="active", issue_key="PROJ-106")

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        mock_create.assert_not_called()
        state = await fake_bb.get_jira_mission_state("PROJ-106")
        assert state is not None
        assert state["phase"] == "event_created"
        assert state["event_id"] == "evt-live-106"

    # -----------------------------------------------------------------
    # Snapshot exclusions, pending_count, patch/remove & 32KB analysis cap
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step3_snapshot_excludes_dismissed_counts_pending_and_supports_patch_remove(
        self, step3_jira_head, fake_bb
    ):
        """Snapshot excludes dismissed keys, counts Planning + unspawned non-stalled To Do, and supports patch/remove."""
        i101 = _make_issue(key="PROJ-101", status="Planning")
        i102 = _make_issue(key="PROJ-102", status="Planning")
        i103 = _make_issue(key="PROJ-103", status="To Do")
        i104 = _make_issue(key="PROJ-104", status="To Do")
        i105 = _make_issue(key="PROJ-105", status="In Progress")

        await fake_bb.set_jira_mission_dismissed("PROJ-101")
        await fake_bb.set_jira_mission_state("PROJ-102", {"phase": "analyzed", "last_comment_id": "c-2"})
        await fake_bb.set_jira_mission_state("PROJ-103", {"phase": "analyzed", "analysis": "ready"})
        await fake_bb.set_jira_mission_state("PROJ-104", {"phase": "stalled", "close_reason": "timeout"})
        await fake_bb.set_jira_mission_state("PROJ-105", {"phase": "event_created", "event_id": "evt-105"})
        fake_bb.events_by_id["evt-105"] = _make_stub_jira_event(status="active", issue_key="PROJ-105")
        fake_bb.active_ids = ["evt-105"]

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[i101, i102]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[i103, i104]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[i105]),
            patch.object(step3_jira_head, "has_reeval_signal", new_callable=AsyncMock, return_value=False),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=False),
        ):
            await step3_jira_head.poll_and_process()

        items, pending = _extract_snapshot_items(step3_jira_head.get_platform_snapshot())
        keys = {i["key"] for i in items}
        assert "PROJ-101" not in keys
        assert {"PROJ-102", "PROJ-103", "PROJ-104", "PROJ-105"}.issubset(keys)
        assert pending == 2  # PROJ-102 (Planning) + PROJ-103 (unspawned non-stalled To Do)

        step3_jira_head.patch_snapshot_item("PROJ-102", status="To Do")
        items_after_patch, _ = _extract_snapshot_items(step3_jira_head.get_platform_snapshot())
        by_key = {i["key"]: i for i in items_after_patch}
        assert by_key["PROJ-102"]["status"] == "To Do"

        step3_jira_head.remove_snapshot_item("PROJ-103")
        items_after_rm, _ = _extract_snapshot_items(step3_jira_head.get_platform_snapshot())
        assert "PROJ-103" not in {i["key"] for i in items_after_rm}

    @pytest.mark.asyncio
    async def test_step3_record_analysis_caps_cached_analysis_at_32kb(
        self, step3_jira_head, fake_bb
    ):
        """Cached analysis stored in Redis is capped at 32_768 bytes."""
        oversized = "A" * 40_000
        await step3_jira_head._record_analysis("PROJ-101", "c-1", oversized)
        state = await fake_bb.get_jira_mission_state("PROJ-101")
        assert state is not None
        assert len(state["analysis"].encode("utf-8")) <= 32_768

    # -----------------------------------------------------------------
    # T-6: Templated Tier-1 AI-attributed interruption feedback
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step3_t6_post_interruption_feedback_templated_ai_attributed_and_no_transition(
        self, step3_jira_head
    ):
        """post_interruption_feedback posts a single Tier-1 AI-attributed templated note via post_comment,
        excludes raw close_turn.thoughts and unallowlisted close_reason text, and never transitions Jira status."""
        close_turn = _make_turn_stub("close", "timeout")
        close_turn.thoughts = "RAW SECRET LEAK sk-live-secret-token-123456"
        ev = _make_stub_jira_event(status="closed", issue_key="PROJ-103", turns=[close_turn])
        ev.id = "evt-timeout-1"

        with (
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-fb-1") as mock_comment,
            patch.object(step3_jira_head, "_post", new_callable=AsyncMock) as mock_raw_post,
            patch.object(step3_jira_head, "_put", new_callable=AsyncMock) as mock_raw_put,
        ):
            await step3_jira_head.post_interruption_feedback(ev, "timeout")
            await step3_jira_head.post_interruption_feedback(ev, "evil<script>injection")

        assert mock_comment.await_count == 2
        mock_raw_post.assert_not_called()
        mock_raw_put.assert_not_called()

        key1, body1 = mock_comment.call_args_list[0].args
        assert key1 == "PROJ-103"
        assert "Generated by AI" in body1
        assert "evt-timeout-1" in body1
        assert "timeout" in body1
        assert "RAW SECRET LEAK" not in body1
        assert "sk-live-secret-token" not in body1

        _, body2 = mock_comment.call_args_list[1].args
        assert "Generated by AI" in body2
        assert "evil<script>injection" not in body2
        assert "evt-timeout-1" in body2

    # -----------------------------------------------------------------
    # Regression tests: R2-2, C4-2, C4-3, C6-2
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_r2_2_duplicate_recovery_cached_analysis_plan_failure_preserves_retry_budget(
        self, step3_jira_head, fake_bb
    ):
        """R2-2: Duplicate recovery with cached analysis + 1st _run_brain_plan failure resets to analyzed
        with plan_failures=1 and duplicate_retried=True instead of burning the retry budget immediately."""
        issue = _make_issue(key="PROJ-220", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-220",
            {
                "phase": "event_created",
                "event_id": "evt-dup-orig",
                "analysis": "Cached BA analysis",
                "last_comment_id": "c-anchor",
            },
        )
        fake_bb.events_by_id["evt-dup-orig"] = _make_stub_jira_event(
            status="closed", issue_key="PROJ-220", close_evidence="duplicate"
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(
                step3_jira_head,
                "_run_brain_plan",
                new_callable=AsyncMock,
                side_effect=RuntimeError("transient planner error"),
            ),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock) as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        mock_create.assert_not_called()
        state = await fake_bb.get_jira_mission_state("PROJ-220")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["duplicate_retried"] is True
        assert state["plan_failures"] == 1
        assert state["analysis"] == "Cached BA analysis"
        assert state["last_comment_id"] == "c-anchor"

    @pytest.mark.asyncio
    async def test_c4_2_reconciler_dismissed_tombstone_prevents_resurrection_after_lookup(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """C4-2: Dismissing while lookup_event is in flight prevents reconciler from resurrecting Redis state."""
        issue = _make_issue(key="PROJ-221", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-221", {"phase": "event_created", "event_id": "evt-slow-221"}
        )
        entered = asyncio.Event()
        release = asyncio.Event()

        async def _slow_lookup(_eid: str) -> ColdLookupResult:
            entered.set()
            await release.wait()
            return ABSENT_RESULT

        fake_bb.lookup_handler = _slow_lookup

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
        ):
            poll_task = asyncio.create_task(step3_jira_head.poll_and_process())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5.0)
                await fake_bb.clear_jira_mission_state("PROJ-221")
                await fake_bb.set_jira_mission_dismissed("PROJ-221")
            finally:
                release.set()
            await asyncio.wait_for(poll_task, timeout=5.0)

        assert await fake_redis.exists(f"{step3_jira_head.REDIS_PREFIX}PROJ-221") == 0

    @pytest.mark.asyncio
    async def test_c4_3_mid_create_dismiss_abort_does_not_insert_orphan_in_active_map(
        self, step3_jira_head, fake_bb, fake_redis
    ):
        """C4-3: If dismissed during create_jira_event, orphan event_id is not inserted into active_jira_events."""
        issue = _make_issue(key="PROJ-222", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-222", {"phase": "analyzed", "analysis": "Approved plan", "last_comment_id": "c-222"}
        )
        captured_active: dict[str, str] = {}

        async def _dismiss_during_create(*_args, **_kwargs) -> str:
            await fake_bb.clear_jira_mission_state("PROJ-222")
            await fake_bb.set_jira_mission_dismissed("PROJ-222")
            return "evt-orphan-222"

        async def _capture_snapshot(*_args, active_jira_events=None, **_kwargs):
            captured_active.update(active_jira_events or {})

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", side_effect=_dismiss_during_create),
            patch.object(step3_jira_head, "_assemble_snapshot", side_effect=_capture_snapshot),
        ):
            await step3_jira_head.poll_and_process()

        assert "PROJ-222" not in captured_active
        assert await fake_redis.exists(f"{step3_jira_head.REDIS_PREFIX}PROJ-222") == 0

    @pytest.mark.asyncio
    async def test_c6_2_malformed_planning_issue_does_not_abort_subsequent_issues(
        self, step3_jira_head, fake_bb
    ):
        """C6-2: A malformed Planning payload must not abort subsequent Planning or To Do issues."""
        bad_issue = {"key": "PROJ-223", "fields": "not-a-dict"}
        good_planning = _make_issue(key="PROJ-224", status="Planning")
        good_todo = _make_issue(key="PROJ-225", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-225", {"phase": "analyzed", "analysis": "Ready", "last_comment_id": "c-225"}
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[bad_issue, good_planning]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[good_todo]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="Good analysis"),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-224") as mock_comment,
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-225") as mock_create,
        ):
            await step3_jira_head.poll_and_process()

        mock_comment.assert_awaited_once()
        assert mock_comment.call_args.args[0] == "PROJ-224"
        mock_create.assert_awaited_once()
        assert (await fake_bb.get_jira_mission_state("PROJ-225"))["event_id"] == "evt-225"

    @pytest.mark.asyncio
    async def test_c4_7_phaseless_nonce_state_is_analyzed_not_wedged(
        self, step3_jira_head, fake_bb
    ):
        """C4-7: A phase-less {'op_nonce': 'n1', 'updated_at': '...'} record left by a failed
        pre-HTTP approve/dismiss is analyzed as unanalyzed instead of wedging Planning."""
        issue = _make_issue(key="PROJ-226", status="Planning")
        await fake_bb.set_jira_mission_state(
            "PROJ-226", {"op_nonce": "n1", "updated_at": "2026-12-31T00:00:00Z"}
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="Recovered analysis"),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-226") as mock_post,
        ):
            await step3_jira_head.poll_and_process()

        mock_post.assert_awaited_once()
        state = await fake_bb.get_jira_mission_state("PROJ-226")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["analysis"] == "Recovered analysis"
        assert state["last_comment_id"] == "c-226"

    def test_latest_bot_comment_skips_interruption_feedback_note(self, step3_jira_head):
        """skip_non_analysis skips post_interruption_feedback notes and falls back to earlier real analysis or ''."""
        interruption_note = {
            "id": "c-int",
            "author": {"accountId": "bot-acct-123"},
            "body": (
                "> 🤖 **Generated by AI** *(via user credentials)*\n\n"
                "Darwin execution `evt-int-1` ended without closing this Jira issue (reason: `timeout`).\n\n"
                "The Jira ticket status was not changed. Review the mission in Operations Center to retry or dismiss it."
            ),
        }
        issue_with_prior = _make_issue(key="PROJ-227", status="Planning")
        issue_with_prior["fields"]["comment"]["comments"] = [
            _make_bot_analysis_comment(comment_id="c-analysis", text="Real BA analysis"),
            interruption_note,
        ]
        assert step3_jira_head._latest_bot_comment(issue_with_prior, skip_non_analysis=True)["id"] == "c-analysis"
        assert step3_jira_head._find_bot_comment_text(issue_with_prior) == "Real BA analysis"

        issue_only_feedback = _make_issue(key="PROJ-227B", status="Planning")
        issue_only_feedback["fields"]["comment"]["comments"] = [interruption_note]
        assert step3_jira_head._latest_bot_comment(issue_only_feedback, skip_non_analysis=True) is None
        assert step3_jira_head._find_bot_comment_text(issue_only_feedback) == ""

    @pytest.mark.asyncio
    async def test_poll_event_created_state_preserves_analysis_and_last_comment_id(
        self, step3_jira_head, fake_bb
    ):
        """After create_jira_event succeeds, committed event_created state keeps analysis and last_comment_id."""
        issue = _make_issue(key="PROJ-228", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-228",
            {"phase": "analyzed", "analysis": "Approved BA analysis", "last_comment_id": "c-228"},
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-228"),
        ):
            await step3_jira_head.poll_and_process()

        state = await fake_bb.get_jira_mission_state("PROJ-228")
        assert state is not None
        assert state["phase"] == "event_created"
        assert state["event_id"] == "evt-228"
        assert state["analysis"] == "Approved BA analysis"
        assert state["last_comment_id"] == "c-228"

    @pytest.mark.asyncio
    async def test_record_analysis_cas_persists_expected_nonce(self, step3_jira_head, fake_bb):
        """_record_analysis(..., expected_nonce='n1', use_cas=True) persists op_nonce='n1' in saved state."""
        await fake_bb.set_jira_mission_state(
            "PROJ-229", {"phase": "reanalyze_requested", "op_nonce": "n1"}
        )

        committed = await step3_jira_head._record_analysis(
            "PROJ-229", "c-229", "Updated analysis", expected_nonce="n1", use_cas=True
        )

        assert committed is True
        state = await fake_bb.get_jira_mission_state("PROJ-229")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["last_comment_id"] == "c-229"
        assert state["analysis"] == "Updated analysis"
        assert state["op_nonce"] == "n1"

    # -----------------------------------------------------------------
    # Hardening tests: M1, M3, M4, S2
    # -----------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_m1_blackboard_cas_set_jira_mission_state_with_fakeredis(self):
        """M1: cas_set_jira_mission_state enforces nonce, dismissed tombstone, and forbid_phases atomically."""
        from src.state.blackboard import BlackboardState

        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        try:
            await bb.set_jira_mission_state(
                "PROJ-301", {"phase": "reanalyze_requested", "op_nonce": "n1"}, ttl_seconds=604800
            )

            # Mismatched nonce returns False and leaves state untouched
            ok_bad = await bb.cas_set_jira_mission_state(
                "PROJ-301", "wrong-nonce", {"phase": "analyzed", "op_nonce": "wrong-nonce"}
            )
            assert ok_bad is False
            assert (await bb.get_jira_mission_state("PROJ-301"))["phase"] == "reanalyze_requested"

            # Forbidden phase returns False and leaves state untouched
            ok_forbid = await bb.cas_set_jira_mission_state(
                "PROJ-301",
                "n1",
                {"phase": "analyzed", "op_nonce": "n1"},
                forbid_phases=("reanalyze_requested",),
            )
            assert ok_forbid is False
            assert (await bb.get_jira_mission_state("PROJ-301"))["phase"] == "reanalyze_requested"

            # Matching nonce returns True and persists new state
            ok_good = await bb.cas_set_jira_mission_state(
                "PROJ-301", "n1", {"phase": "analyzed", "analysis": "ok", "op_nonce": "n1"}
            )
            assert ok_good is True
            saved = await bb.get_jira_mission_state("PROJ-301")
            assert saved["phase"] == "analyzed"
            assert saved["analysis"] == "ok"

            # Dismissed tombstone returns False and does not overwrite state
            await bb.set_jira_mission_dismissed("PROJ-301", ttl_seconds=1800)
            ok_dismissed = await bb.cas_set_jira_mission_state(
                "PROJ-301", "n1", {"phase": "event_created", "event_id": "evt-x", "op_nonce": "n1"}
            )
            assert ok_dismissed is False
            assert (await bb.get_jira_mission_state("PROJ-301"))["phase"] == "analyzed"
        finally:
            await fake_redis.aclose()

    @pytest.mark.asyncio
    async def test_f8_cas_set_jira_mission_state_returns_false_on_watch_error(self):
        """F8: Concurrent write during WATCH raises WatchError; CAS returns False and preserves concurrent value."""
        from src.state.blackboard import BlackboardState

        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        state_key = f"{bb.JIRA_MISSION_PREFIX}PROJ-306"
        concurrent_state = {"phase": "event_created", "event_id": "evt-concurrent", "op_nonce": "n2"}
        orig_pipeline = fake_redis.pipeline

        def _racing_pipeline(*args, **kwargs):
            pipe = orig_pipeline(*args, **kwargs)
            orig_execute = pipe.execute

            async def _execute_with_concurrent_write(*e_args, **e_kwargs):
                await fake_redis.set(state_key, json.dumps(concurrent_state))
                return await orig_execute(*e_args, **e_kwargs)

            pipe.execute = _execute_with_concurrent_write
            return pipe

        try:
            await bb.set_jira_mission_state(
                "PROJ-306", {"phase": "stalled", "analysis": "old", "op_nonce": "n1"}, ttl_seconds=604800
            )
            with patch.object(fake_redis, "pipeline", side_effect=_racing_pipeline):
                committed = await bb.cas_set_jira_mission_state(
                    "PROJ-306", "n1", {"phase": "analyzed", "analysis": "retry", "op_nonce": "n3"}
                )

            assert committed is False
            assert await bb.get_jira_mission_state("PROJ-306") == concurrent_state
        finally:
            await fake_redis.aclose()

    @pytest.mark.asyncio
    async def test_cas_set_jira_mission_state_ignore_dismissed_tombstone_contract(self):
        """Given a dismissed tombstone, ignore_dismissed enforces nonce match and atomically clears tombstone."""
        from src.state.blackboard import BlackboardState

        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        initial_state = {"phase": "stalled", "analysis": "cached", "op_nonce": "n1"}
        new_state = {"phase": "analyzed", "analysis": "cached", "op_nonce": "n2"}
        try:
            await bb.set_jira_mission_state("PROJ-307", initial_state, ttl_seconds=604800)
            await bb.set_jira_mission_dismissed("PROJ-307", ttl_seconds=1800)

            # Matching nonce with ignore_dismissed=False returns False and leaves state + tombstone intact
            ok_blocked = await bb.cas_set_jira_mission_state(
                "PROJ-307", "n1", new_state, ignore_dismissed=False
            )
            assert ok_blocked is False
            assert await bb.is_jira_mission_dismissed("PROJ-307") is True
            assert await bb.get_jira_mission_state("PROJ-307") == initial_state

            # Mismatched nonce with ignore_dismissed=True returns False and leaves BOTH state + tombstone intact
            ok_mismatch = await bb.cas_set_jira_mission_state(
                "PROJ-307", "wrong-nonce", new_state, ignore_dismissed=True
            )
            assert ok_mismatch is False
            assert await bb.is_jira_mission_dismissed("PROJ-307") is True
            assert await bb.get_jira_mission_state("PROJ-307") == initial_state

            # Matching nonce with ignore_dismissed=True writes new_state and atomically deletes tombstone
            ok_override = await bb.cas_set_jira_mission_state(
                "PROJ-307", "n1", new_state, ignore_dismissed=True
            )
            assert ok_override is True
            assert await bb.is_jira_mission_dismissed("PROJ-307") is False
            assert await bb.get_jira_mission_state("PROJ-307") == new_state
        finally:
            await fake_redis.aclose()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initial_phase", ["stalled", "event_created"])
    async def test_m3_planning_return_with_only_interruption_note_runs_fresh_analysis(
        self, step3_jira_head, fake_bb, initial_phase
    ):
        """M3: Moving stalled/event_created back to Planning with no stored analysis and only an
        interruption feedback note resets to unanalyzed and triggers fresh analysis."""
        interruption_note = {
            "id": "c-int",
            "author": {"accountId": "bot-acct-123"},
            "body": (
                "> Generated by AI (via user credentials)\n\n"
                "Darwin execution `evt-int-1` ended without closing this Jira issue (reason: `timeout`).\n\n"
                "The Jira ticket status was not changed. Review the mission in Operations Center to retry or dismiss it."
            ),
        }
        issue = _make_issue(key="PROJ-302", status="Planning")
        issue["fields"]["comment"]["comments"] = [interruption_note]
        await fake_bb.set_jira_mission_state(
            "PROJ-302",
            {"phase": initial_phase, "event_id": "evt-int-1", "close_reason": "timeout"},
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="Fresh BA analysis") as mock_analyze,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-fresh") as mock_post,
        ):
            await step3_jira_head.poll_and_process()

        mock_analyze.assert_awaited_once()
        mock_post.assert_awaited_once()
        state = await fake_bb.get_jira_mission_state("PROJ-302")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["analysis"] == "Fresh BA analysis"
        assert state["last_comment_id"] == "c-fresh"

    @pytest.mark.asyncio
    async def test_m3_cold_start_ignores_interruption_note_and_runs_fresh_analysis(
        self, step3_jira_head, fake_bb
    ):
        """M3: Cold-start (no Redis state) ignores interruption feedback note and runs fresh analysis."""
        interruption_note = {
            "id": "c-int-cold",
            "author": {"accountId": "bot-acct-123"},
            "body": (
                "> Generated by AI (via user credentials)\n\n"
                "Darwin execution `evt-int-2` ended without closing this Jira issue (reason: `timeout`).\n\n"
                "The Jira ticket status was not changed. Review the mission in Operations Center to retry or dismiss it."
            ),
        }
        issue = _make_issue(key="PROJ-303", status="Planning")
        issue["fields"]["comment"]["comments"] = [interruption_note]

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="Cold-start fresh analysis") as mock_analyze,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-cold-fresh") as mock_post,
        ):
            await step3_jira_head.poll_and_process()

        mock_analyze.assert_awaited_once()
        mock_post.assert_awaited_once()
        state = await fake_bb.get_jira_mission_state("PROJ-303")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["analysis"] == "Cold-start fresh analysis"
        assert state["last_comment_id"] == "c-cold-fresh"

    @pytest.mark.asyncio
    async def test_m4_poll_and_process_tracks_last_cycle_partial_error(self, step3_jira_head):
        """M4: Per-issue failure sets last_cycle_partial_error (non-empty str); clean cycle resets it to None."""
        bad_issue = _make_issue(key="PROJ-304", status="Planning")

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[bad_issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_process_planning_issue", new_callable=AsyncMock, side_effect=RuntimeError("boom on issue")),
        ):
            await step3_jira_head.poll_and_process()

        partial_err = step3_jira_head.last_cycle_partial_error
        assert isinstance(partial_err, str) and partial_err.strip()

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head.last_cycle_partial_error is None

    @pytest.mark.asyncio
    async def test_s2_record_analysis_redacts_secrets_before_redis_persist(self, step3_jira_head, fake_bb):
        """S2: _record_analysis redacts secret tokens before writing analysis text to Redis."""
        gl_tok = "glpat-SuperSecretToken1234567890"
        gh_tok = "ghp_1234567890abcdefghijklmnopqrstuvwxyz1234"
        raw = f"Summary uses {gl_tok} and {gh_tok} for auth."

        await step3_jira_head._record_analysis("PROJ-305", "c-sec", raw)

        state = await fake_bb.get_jira_mission_state("PROJ-305")
        assert state is not None
        assert gl_tok not in state["analysis"]
        assert gh_tok not in state["analysis"]
        assert "Summary uses" in state["analysis"]

    @pytest.mark.asyncio
    async def test_poll_event_created_state_redacts_secrets_in_analysis(
        self, step3_jira_head, fake_bb
    ):
        """Secret tokens in cached analysis are redacted when carried into event_created state."""
        gl_tok = "glpat-CarryOverSecret1234567890"
        gh_tok = "ghp_0987654321abcdefghijklmnopqrstuvwxyz1234"
        issue = _make_issue(key="PROJ-401", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-401",
            {
                "phase": "analyzed",
                "analysis": f"Auth uses {gl_tok} and {gh_tok}.",
                "last_comment_id": "c-401",
            },
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-401"),
        ):
            await step3_jira_head.poll_and_process()

        state = await fake_bb.get_jira_mission_state("PROJ-401")
        assert state is not None
        assert state["phase"] == "event_created"
        assert state["event_id"] == "evt-401"
        assert gl_tok not in state["analysis"]
        assert gh_tok not in state["analysis"]
        assert "Auth uses" in state["analysis"]

    @pytest.mark.asyncio
    async def test_reanalyze_requested_hydrates_comment_tail_when_truncated(
        self, step3_jira_head, fake_bb
    ):
        """reanalyze_requested triggers _hydrate_comment_tail when total > len(comments)."""
        issue = _make_issue(key="PROJ-402", status="Planning")
        issue["fields"]["comment"] = {
            "total": 40,
            "comments": [{"id": "1", "author": {"accountId": "u1"}, "body": "old"}],
        }
        await fake_bb.set_jira_mission_state(
            "PROJ-402", {"phase": "reanalyze_requested", "op_nonce": "n-402"}
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_hydrate_comment_tail", new_callable=AsyncMock, return_value=True) as mock_hydrate,
            patch.object(step3_jira_head, "_analyze_and_comment_guarded", new_callable=AsyncMock, return_value=("c-402", "Fresh analysis")),
        ):
            await step3_jira_head.poll_and_process()

        mock_hydrate.assert_awaited_once_with(issue)

    @pytest.mark.asyncio
    async def test_analyze_and_comment_failure_records_cycle_error(self, step3_jira_head):
        """analyze_and_comment exception calls _record_cycle_error and populates last_cycle_partial_error."""
        issue = _make_issue(key="PROJ-403", status="Planning")
        step3_jira_head._last_cycle_errors = []

        with (
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=RuntimeError("claude timeout")),
        ):
            result = await step3_jira_head.analyze_and_comment(issue)

        assert result is None
        partial_err = step3_jira_head.last_cycle_partial_error
        assert isinstance(partial_err, str) and partial_err.strip()
        assert "PROJ-403" in partial_err

    @pytest.mark.asyncio
    async def test_reconcile_event_created_stores_event_status_closed_when_stalling(
        self, step3_jira_head, fake_bb
    ):
        """Stalling from a closed event records event_status='closed' in stalled state."""
        closed_evt = _make_stub_jira_event(status="closed", issue_key="PROJ-405", close_evidence="timeout")
        fake_bb.events_by_id["evt-405"] = closed_evt
        state = {"phase": "event_created", "event_id": "evt-405"}
        await fake_bb.set_jira_mission_state("PROJ-405", state)

        allow_retry, recovering_id = await step3_jira_head._reconcile_event_created(
            "PROJ-405", state, allow_duplicate_retry=False
        )

        assert allow_retry is False
        assert recovering_id is None
        saved = await fake_bb.get_jira_mission_state("PROJ-405")
        assert saved is not None
        assert saved["phase"] == "stalled"
        assert saved["close_reason"] == "timeout"
        assert saved["event_status"] == "closed"

    @pytest.mark.asyncio
    async def test_m3_max_analyses_per_cycle_caps_fresh_planning_analyses_and_finishes_next_cycle(
        self, step3_jira_head, fake_bb
    ):
        """M3: With 7 unanalyzed Planning issues and no bot comments, cycle 1 runs 5 LLM analyses and cycle 2 runs the remaining 2."""
        issues = [_make_issue(key=f"PROJ-50{i}", status="Planning") for i in range(1, 8)]
        analyzed_keys: list[str] = []

        async def _fake_analysis(jira_content: str, _prompt: str) -> str:
            for iss in issues:
                if iss["key"] in jira_content:
                    analyzed_keys.append(iss["key"])
                    break
            return "Fresh BA plan"

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=issues),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_resolve_system_prompt", new_callable=AsyncMock, return_value="prompt"),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=_fake_analysis) as mock_llm,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-gen"),
        ):
            await step3_jira_head.poll_and_process()
            assert mock_llm.await_count == step3_jira_head._MAX_ANALYSES_PER_CYCLE == 5
            first_cycle_keys = list(analyzed_keys)
            assert len(first_cycle_keys) == 5

            await step3_jira_head.poll_and_process()
            assert mock_llm.await_count == 7
            assert len(set(analyzed_keys)) == 7

        for i in range(1, 8):
            st = await fake_bb.get_jira_mission_state(f"PROJ-50{i}")
            assert st is not None
            assert st["phase"] == "analyzed"

    @pytest.mark.asyncio
    async def test_m4_cold_start_anchors_all_12_issues_with_existing_bot_comments(
        self, step3_jira_head, fake_bb
    ):
        """M4: Cold-start cap removed — 12 Planning issues with existing bot comments all anchor with 0 LLM calls."""
        issues = []
        for i in range(1, 13):
            iss = _make_issue(key=f"PROJ-6{i:02d}", status="Planning")
            iss["fields"]["comment"]["comments"] = [
                {
                    "id": f"c-bot-{i}",
                    "author": {"accountId": "bot-acct-123"},
                    "body": f"Existing bot analysis for PROJ-6{i:02d}",
                }
            ]
            issues.append(iss)

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=issues),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock) as mock_llm,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock) as mock_post,
        ):
            await step3_jira_head.poll_and_process()

        mock_llm.assert_not_awaited()
        mock_post.assert_not_awaited()
        for i in range(1, 13):
            st = await fake_bb.get_jira_mission_state(f"PROJ-6{i:02d}")
            assert st is not None
            assert st["phase"] == "analyzed"
            assert st["last_comment_id"] == f"c-bot-{i}"
            assert st["analysis"] == f"Existing bot analysis for PROJ-6{i:02d}"

    @pytest.mark.asyncio
    async def test_m4_last_cycle_all_failed_distinguishes_non_auth_auth_and_partial_success(
        self, step3_jira_head
    ):
        """M4: last_cycle_all_failed is True only when all attempted issues raise non-auth exceptions."""
        import httpx

        issues = [_make_issue(key="PROJ-701", status="Planning"), _make_issue(key="PROJ-702", status="Planning")]
        req = httpx.Request("GET", "https://jira.example.com/rest/api/3/issue/PROJ-701")

        # All non-auth exceptions -> True
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=issues),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_process_planning_issue", new_callable=AsyncMock, side_effect=RuntimeError("boom")),
        ):
            await step3_jira_head.poll_and_process()
        assert step3_jira_head.last_cycle_all_failed is True

        # All HTTP 401/403 auth exceptions -> last_cycle_all_failed False, last_cycle_all_auth_failed True
        auth_errors = [
            httpx.HTTPStatusError("unauth", request=req, response=httpx.Response(401, request=req)),
            httpx.HTTPStatusError("forbidden", request=req, response=httpx.Response(403, request=req)),
        ]
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=issues),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_process_planning_issue", new_callable=AsyncMock, side_effect=auth_errors),
        ):
            await step3_jira_head.poll_and_process()
        assert step3_jira_head.last_cycle_all_failed is False
        assert step3_jira_head.last_cycle_all_auth_failed is True

        # One fails, one succeeds -> False (and last_cycle_all_auth_failed False)
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=issues),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(
                step3_jira_head,
                "_process_planning_issue",
                new_callable=AsyncMock,
                side_effect=[RuntimeError("one failed"), 0],
            ),
        ):
            await step3_jira_head.poll_and_process()
        assert step3_jira_head.last_cycle_all_failed is False
        assert step3_jira_head.last_cycle_all_auth_failed is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize("initial_phase", ["stalled", "event_created"])
    async def test_low2_planning_auto_reset_redacts_secrets_from_comment_analysis(
        self, step3_jira_head, fake_bb, initial_phase
    ):
        """LOW #2: Auto-reset from stalled/event_created redacts secret tokens in comment-sourced analysis."""
        gh_tok = "ghp_1234567890abcdefghijklmnopqrstuvwxyz1234"
        gl_tok = "glpat-AutoResetSecret1234567890"
        issue = _make_issue(key="PROJ-710", status="Planning")
        issue["fields"]["comment"]["comments"] = [
            {
                "id": "c-bot-sec",
                "author": {"accountId": "bot-acct-123"},
                "body": f"Prior analysis leaked {gh_tok} and {gl_tok}.",
            }
        ]
        await fake_bb.set_jira_mission_state(
            "PROJ-710",
            {"phase": initial_phase, "event_id": "evt-old-710"},
        )

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock) as mock_llm,
        ):
            await step3_jira_head.poll_and_process()

        mock_llm.assert_not_awaited()
        state = await fake_bb.get_jira_mission_state("PROJ-710")
        assert state is not None
        assert state["phase"] == "analyzed"
        assert state["last_comment_id"] == "c-bot-sec"
        assert gh_tok not in state["analysis"]
        assert gl_tok not in state["analysis"]
        assert "Prior analysis leaked" in state["analysis"]

    @pytest.mark.asyncio
    async def test_m2_cas_clear_dismissed_false_preserves_tombstone(self):
        """M2: cas_set_jira_mission_state(..., ignore_dismissed=True, clear_dismissed=False) keeps tombstone intact."""
        from src.state.blackboard import BlackboardState

        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        s0 = {"phase": "stalled", "analysis": "cached", "op_nonce": "n0"}
        s1 = {"phase": "stalled", "analysis": "cached", "op_nonce": "n1"}
        s2 = {"phase": "analyzed", "analysis": "cached", "op_nonce": "n2"}
        try:
            await bb.set_jira_mission_state("PROJ-720", s0, ttl_seconds=604800)
            await bb.set_jira_mission_dismissed("PROJ-720", ttl_seconds=1800)

            # clear_dismissed=False writes state while preserving dismissed tombstone
            ok_keep = await bb.cas_set_jira_mission_state(
                "PROJ-720", "n0", s1, ignore_dismissed=True, clear_dismissed=False
            )
            assert ok_keep is True
            assert await bb.is_jira_mission_dismissed("PROJ-720") is True
            assert await bb.get_jira_mission_state("PROJ-720") == s1

            # Default clear_dismissed=None with ignore_dismissed=True deletes tombstone
            ok_clear = await bb.cas_set_jira_mission_state(
                "PROJ-720", "n1", s2, ignore_dismissed=True
            )
            assert ok_clear is True
            assert await bb.is_jira_mission_dismissed("PROJ-720") is False
            assert await bb.get_jira_mission_state("PROJ-720") == s2
        finally:
            await fake_redis.aclose()

    @pytest.mark.asyncio
    async def test_f1_full_llm_outage_with_cap_skipped_planning_sets_last_cycle_all_failed(
        self, step3_jira_head
    ):
        """F1: 7 unanalyzed Planning issues (5 fail + 2 cap-skipped) sets last_cycle_all_failed=True."""
        issues = [_make_issue(key=f"PROJ-80{i}", status="Planning") for i in range(1, 8)]
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=issues),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(
                step3_jira_head,
                "_run_claude_analysis",
                new_callable=AsyncMock,
                side_effect=RuntimeError("LLM outage"),
            ) as mock_llm,
        ):
            await step3_jira_head.poll_and_process()

        assert mock_llm.await_count == 5
        assert len(step3_jira_head._last_cycle_attempted_keys) == 5
        assert step3_jira_head.last_cycle_all_failed is True

    @pytest.mark.asyncio
    async def test_f1_idle_analyzed_planning_does_not_dilute_last_cycle_all_failed(
        self, step3_jira_head, fake_bb
    ):
        """F1: Idle analyzed Planning issue (no reeval signal) + 2 failing unanalyzed sets last_cycle_all_failed=True."""
        idle_issue = _make_issue(key="PROJ-810", status="Planning")
        fail_issues = [
            _make_issue(key="PROJ-811", status="Planning"),
            _make_issue(key="PROJ-812", status="Planning"),
        ]
        await fake_bb.set_jira_mission_state(
            "PROJ-810",
            {"phase": "analyzed", "last_comment_id": "c-1", "analysis": "done", "op_nonce": "n-1"},
        )
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[idle_issue, *fail_issues]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "has_reeval_signal", new_callable=AsyncMock, return_value=False),
            patch.object(
                step3_jira_head,
                "_run_claude_analysis",
                new_callable=AsyncMock,
                side_effect=RuntimeError("LLM outage"),
            ),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-811", "PROJ-812"}
        assert step3_jira_head.last_cycle_all_failed is True

    @pytest.mark.asyncio
    async def test_f2_single_poison_pill_failure_does_not_trip_last_cycle_all_failed(
        self, step3_jira_head
    ):
        """F2: Single failing issue (attempted==1) sets last_cycle_all_failed=False."""
        issue = _make_issue(key="PROJ-820", status="Planning")
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(
                step3_jira_head,
                "_run_claude_analysis",
                new_callable=AsyncMock,
                side_effect=RuntimeError("poison pill"),
            ),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-820"}
        assert step3_jira_head.last_cycle_all_failed is False

    @pytest.mark.asyncio
    async def test_f3_todo_reserved_budget_and_cycle2_backoff_unblock_healthy_issues(
        self, step3_jira_head, fake_bb
    ):
        """F3/L2: To Do runs before Planning (2 To Do -> 3 slots left for Planning); parked To Do uses 0 slots; Cycle 2 backoff unblocks capped Planning."""
        planning = [_make_issue(key=f"PROJ-83{i}", status="Planning") for i in range(1, 6)]
        todo_a = _make_issue(key="PROJ-840", status="To Do")
        todo_b = _make_issue(key="PROJ-841", status="To Do")

        async def _llm_c1(content: str, _prompt: str) -> str:
            if "PROJ-840" in content or "PROJ-841" in content:
                return "Healthy To Do analysis"
            raise RuntimeError("Planning failure")

        # Cycle 1: 2 healthy To Do run first (slots 1-2), then 3 failing Planning (slots 3-5); PROJ-834..835 capped
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=planning),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[todo_a, todo_b]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=_llm_c1) as mock_c1,
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, side_effect=["evt-840", "evt-841"]),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-1"),
        ):
            await step3_jira_head.poll_and_process()

        assert mock_c1.await_count == 5
        assert step3_jira_head._cycle_analyses_run == 5
        assert step3_jira_head._is_analysis_backed_off("PROJ-831") is True
        assert step3_jira_head._is_analysis_backed_off("PROJ-832") is True
        assert step3_jira_head._is_analysis_backed_off("PROJ-833") is True
        assert step3_jira_head._is_analysis_backed_off("PROJ-834") is False
        assert step3_jira_head._is_analysis_backed_off("PROJ-835") is False
        assert step3_jira_head.last_cycle_all_failed is False

        # Cycle 2 (before backoff expires): parked To Do consumes 0 slots, PROJ-831..833 skipped without consuming budget -> PROJ-834 & PROJ-835 run
        parked_todo = _make_issue(key="PROJ-849", status="To Do")
        await fake_bb.set_jira_mission_state("PROJ-849", {"phase": "stalled", "op_nonce": "n-park"})
        analyzed_keys_c2: list[str] = []

        async def _llm_c2(content: str, _prompt: str) -> str:
            for k in ("PROJ-831", "PROJ-832", "PROJ-833", "PROJ-834", "PROJ-835"):
                if k in content:
                    analyzed_keys_c2.append(k)
            return "Healthy Planning analysis"

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=planning),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[parked_todo]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=_llm_c2),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-ok"),
        ):
            await step3_jira_head.poll_and_process()

        assert analyzed_keys_c2 == ["PROJ-834", "PROJ-835"]

        # Cycle 3: parked To Do issues consume 0 slots so all 5 slots remain available for Planning
        fresh_planning = [_make_issue(key=f"PROJ-93{i}", status="Planning") for i in range(1, 6)]
        parked_live = _make_issue(key="PROJ-848", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-848", {"phase": "event_created", "event_id": "evt-live-848", "op_nonce": "n-live"}
        )
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=fresh_planning),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[parked_todo, parked_live]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_get_active_jira_events", new_callable=AsyncMock, return_value={"PROJ-848": "evt-live-848"}),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="ok") as mock_c3,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-ok"),
        ):
            await step3_jira_head.poll_and_process()

        assert mock_c3.await_count == 5
        assert step3_jira_head._cycle_analyses_run == 5

    @pytest.mark.asyncio
    async def test_f5_todo_cap_and_budget_consumption(self, step3_jira_head):
        """F5: Extra unanalyzed To Do skips fresh analysis when cap reached; fresh To Do increments _cycle_analyses_run."""
        todos = [_make_issue(key=f"PROJ-85{i}", status="To Do") for i in range(1, 7)]
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=todos),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="ok analysis") as mock_llm,
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(
                step3_jira_head,
                "create_jira_event",
                new_callable=AsyncMock,
                side_effect=[f"evt-85{i}" for i in range(1, 7)],
            ),
        ):
            await step3_jira_head.poll_and_process()

        # 5 allowed by _MAX_ANALYSES_PER_CYCLE, 6th skipped
        assert mock_llm.await_count == 5
        assert step3_jira_head._cycle_analyses_run == 5

    @pytest.mark.asyncio
    async def test_f5_todo_idle_vs_active_attempt_counting(self, step3_jira_head, fake_bb):
        """F5: Idle To Do (stalled / matching live event TTL refresh) is not attempted; active heal/reconcile/create is."""
        stalled_todo = _make_issue(key="PROJ-860", status="To Do")
        matching_live_todo = _make_issue(key="PROJ-861", status="To Do")
        await fake_bb.set_jira_mission_state("PROJ-860", {"phase": "stalled", "op_nonce": "n-st"})
        await fake_bb.set_jira_mission_state(
            "PROJ-861", {"phase": "event_created", "event_id": "evt-live-861", "op_nonce": "n-live"}
        )

        # Idle-only cycle -> zero attempted
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[stalled_todo, matching_live_todo]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "_get_active_jira_events", new_callable=AsyncMock, return_value={"PROJ-861": "evt-live-861"}),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == set()
        assert step3_jira_head.last_cycle_all_failed is False

        # Active heal + active event_created reconcile + active event creation all fail -> last_cycle_all_failed=True
        heal_todo = _make_issue(key="PROJ-862", status="To Do")
        reconcile_todo = _make_issue(key="PROJ-863", status="To Do")
        create_todo = _make_issue(key="PROJ-864", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-863", {"phase": "event_created", "event_id": "evt-863", "op_nonce": "n-863"}
        )
        await fake_bb.set_jira_mission_state(
            "PROJ-864", {"phase": "analyzed", "analysis": "ready", "op_nonce": "n-864"}
        )

        async def _commit_fail(key: str, *_a, **_kw):
            if key == "PROJ-862":
                raise RuntimeError("heal failed")
            return True

        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(
                step3_jira_head,
                "poll_todo",
                new_callable=AsyncMock,
                return_value=[stalled_todo, matching_live_todo, heal_todo, reconcile_todo, create_todo],
            ),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(
                step3_jira_head,
                "_get_active_jira_events",
                new_callable=AsyncMock,
                return_value={"PROJ-861": "evt-live-861", "PROJ-862": "evt-live-862"},
            ),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_commit_issue_state", side_effect=_commit_fail),
            patch.object(
                step3_jira_head,
                "_reconcile_event_created",
                new_callable=AsyncMock,
                side_effect=RuntimeError("reconcile failed"),
            ),
            patch.object(
                step3_jira_head,
                "_run_brain_plan",
                new_callable=AsyncMock,
                side_effect=RuntimeError("plan failed"),
            ),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-862", "PROJ-863", "PROJ-864"}
        assert step3_jira_head.last_cycle_all_failed is True

    @pytest.mark.asyncio
    async def test_f5_in_progress_idle_vs_active_attempt_counting(self, step3_jira_head, fake_bb):
        """F5: Idle stalled In Progress TTL refresh is not attempted; active In Progress reconcile is counted."""
        stalled_ip = _make_issue(key="PROJ-870", status="In Progress")
        active_ip_a = _make_issue(key="PROJ-871", status="In Progress")
        active_ip_b = _make_issue(key="PROJ-872", status="In Progress")
        await fake_bb.set_jira_mission_state("PROJ-870", {"phase": "stalled", "op_nonce": "n-st"})
        await fake_bb.set_jira_mission_state(
            "PROJ-871", {"phase": "event_created", "event_id": "evt-871", "op_nonce": "n-871"}
        )
        await fake_bb.set_jira_mission_state(
            "PROJ-872", {"phase": "event_created", "event_id": "evt-872", "op_nonce": "n-872"}
        )

        # Idle stalled IP only -> zero attempted
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[stalled_ip]),
            patch.object(step3_jira_head, "_get_active_jira_events", new_callable=AsyncMock, return_value={}),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == set()
        assert step3_jira_head.last_cycle_all_failed is False

        # Idle stalled + 2 failing active IP reconciles -> only active counted -> last_cycle_all_failed=True
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[stalled_ip, active_ip_a, active_ip_b]),
            patch.object(step3_jira_head, "_get_active_jira_events", new_callable=AsyncMock, return_value={}),
            patch.object(
                step3_jira_head,
                "_reconcile_event_created",
                new_callable=AsyncMock,
                side_effect=RuntimeError("ip reconcile boom"),
            ),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-871", "PROJ-872"}
        assert step3_jira_head.last_cycle_all_failed is True

    @pytest.mark.asyncio
    async def test_l1_dup_recovery_without_analysis_does_not_commit_duplicate_retried_when_capped(
        self, step3_jira_head, fake_bb
    ):
        """L1: Dup-recovery To Do issue with no saved analysis/bot comment keeps duplicate_retried unset when cap exhausted."""
        todo_fills = [_make_issue(key=f"PROJ-88{i}", status="To Do") for i in range(1, 6)]
        dup_todo = _make_issue(key="PROJ-890", status="To Do")
        await fake_bb.set_jira_mission_state(
            "PROJ-890",
            {"phase": "event_created", "event_id": "evt-dup-890", "op_nonce": "n-dup"},
        )

        async def _reconcile(key: str, _state: dict, **_kw):
            if key == "PROJ-890":
                return True, "evt-dup-890"
            return False, None

        # Cycle 1: To Do runs before Planning -> 5 unanalyzed fill issues exhaust _MAX_ANALYSES_PER_CYCLE=5
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(
                step3_jira_head,
                "poll_todo",
                new_callable=AsyncMock,
                return_value=[*todo_fills, dup_todo],
            ),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_reconcile_event_created", side_effect=_reconcile),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="analysis") as mock_llm,
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(
                step3_jira_head,
                "create_jira_event",
                new_callable=AsyncMock,
                side_effect=[f"evt-88{i}" for i in range(1, 6)],
            ),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-ok"),
        ):
            await step3_jira_head.poll_and_process()

        assert mock_llm.await_count == 5
        assert step3_jira_head._cycle_analyses_run == 5
        st_after_c1 = await fake_bb.get_jira_mission_state("PROJ-890")
        assert st_after_c1 is not None
        assert not st_after_c1.get("duplicate_retried")

        # Cycle 2: budget available -> PROJ-890 runs fresh analysis and creates recovery event with duplicate_retried=True
        with (
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[dup_todo]),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_reconcile_event_created", side_effect=_reconcile),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="recovered analysis") as mock_llm_c2,
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-890-retry") as mock_create_c2,
        ):
            await step3_jira_head.poll_and_process()

        mock_llm_c2.assert_awaited_once()
        mock_create_c2.assert_awaited_once()
        st_after_c2 = await fake_bb.get_jira_mission_state("PROJ-890")
        assert st_after_c2 is not None
        assert st_after_c2["phase"] == "event_created"
        assert st_after_c2["event_id"] == "evt-890-retry"
        assert st_after_c2.get("duplicate_retried") is True

    @pytest.mark.asyncio
    async def test_m1_mixed_executing_and_failing_planning_vs_partial_analysis(
        self, step3_jira_head, fake_bb
    ):
        """M1: Healthy executing IP + live To Do do not dilute last_cycle_all_failed; 1 ok + 1 fail analysis sets False."""
        ip_issue = _make_issue(key="PROJ-901", status="In Progress")
        todo_live = _make_issue(key="PROJ-902", status="To Do")
        plan_fail_a = _make_issue(key="PROJ-903", status="Planning")
        plan_fail_b = _make_issue(key="PROJ-904", status="Planning")
        await fake_bb.set_jira_mission_state(
            "PROJ-901", {"phase": "event_created", "event_id": "evt-901", "op_nonce": "n-901"}
        )
        await fake_bb.set_jira_mission_state(
            "PROJ-902", {"phase": "event_created", "event_id": "evt-902", "op_nonce": "n-902"}
        )
        from src.state.archive_models import ColdLookupResult, ColdLookupStatus

        live_lookup = ColdLookupResult(
            status=ColdLookupStatus.FOUND,
            event=MagicMock(status=MagicMock(value="in_progress")),
        )

        # Subcase A: healthy executing IP + live To Do + 2 failing Planning -> all_failed True
        with (
            patch("src.agents.headhunter_jira.lookup_event", new_callable=AsyncMock, return_value=live_lookup),
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[ip_issue]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[todo_live]),
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[plan_fail_a, plan_fail_b]),
            patch.object(step3_jira_head, "_get_active_jira_events", new_callable=AsyncMock, return_value={"PROJ-901": "evt-901", "PROJ-902": "evt-902"}),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=RuntimeError("LLM down")),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-903", "PROJ-904"}
        assert step3_jira_head.last_cycle_all_failed is True

        # Subcase B: 1 succeeding analysis + 1 failing analysis -> all_failed False
        plan_ok = _make_issue(key="PROJ-905", status="Planning")
        plan_bad = _make_issue(key="PROJ-906", status="Planning")

        async def _mixed_llm(content: str, _prompt: str) -> str:
            if "PROJ-905" in content:
                return "ok analysis"
            raise RuntimeError("transient LLM error")

        with (
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[plan_ok, plan_bad]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=_mixed_llm),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-ok"),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-905", "PROJ-906"}
        assert step3_jira_head.last_cycle_all_failed is False

    @pytest.mark.asyncio
    async def test_m3_poll_and_process_order_in_progress_todo_then_planning(
        self, step3_jira_head
    ):
        """M3: poll_in_progress and poll_todo are polled and processed strictly before poll_planning and Planning LLM calls."""
        events_order: list[str] = []
        ip_issue = _make_issue(key="PROJ-911", status="In Progress")
        todo_issue = _make_issue(key="PROJ-912", status="To Do")
        plan_issue = _make_issue(key="PROJ-913", status="Planning")

        async def _poll_ip():
            events_order.append("poll_in_progress")
            return [ip_issue]

        async def _poll_todo():
            events_order.append("poll_todo")
            return [todo_issue]

        async def _poll_planning():
            events_order.append("poll_planning")
            return [plan_issue]

        async def _reconcile_ip(issue, _active):
            events_order.append(f"process_in_progress:{issue['key']}")

        async def _llm(content: str, _prompt: str) -> str:
            if "PROJ-912" in content:
                events_order.append("process_todo_llm:PROJ-912")
            elif "PROJ-913" in content:
                events_order.append("process_planning_llm:PROJ-913")
            return "ok"

        with (
            patch.object(step3_jira_head, "poll_in_progress", side_effect=_poll_ip),
            patch.object(step3_jira_head, "poll_todo", side_effect=_poll_todo),
            patch.object(step3_jira_head, "poll_planning", side_effect=_poll_planning),
            patch.object(step3_jira_head, "_reconcile_in_progress_issue", side_effect=_reconcile_ip),
            patch.object(step3_jira_head, "_get_active_jira_events", new_callable=AsyncMock, return_value={}),
            patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_claude_analysis", side_effect=_llm),
            patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
            patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-912"),
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-913"),
        ):
            await step3_jira_head.poll_and_process()

        assert events_order.index("poll_in_progress") < events_order.index("poll_planning")
        assert events_order.index("poll_todo") < events_order.index("poll_planning")
        assert events_order.index("process_in_progress:PROJ-911") < events_order.index("poll_planning")
        assert events_order.index("process_todo_llm:PROJ-912") < events_order.index("poll_planning")
        assert events_order.index("poll_planning") < events_order.index("process_planning_llm:PROJ-913")

    @pytest.mark.asyncio
    async def test_m4_backoff_bypassed_and_cleared_on_reanalyze_and_reeval_but_not_cold_start(
        self, step3_jira_head, fake_bb
    ):
        """M4: Explicit reanalyze_requested and watcher @mention reeval_signal bypass and clear backoff; automatic cold-start stays backed off."""
        # Subcase 1: cold-start stays backed off
        cs_issue = _make_issue(key="PROJ-921", status="Planning")
        step3_jira_head._record_analysis_failure("PROJ-921")
        assert step3_jira_head._is_analysis_backed_off("PROJ-921") is True
        with (
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[cs_issue]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="ok") as mock_cs,
        ):
            await step3_jira_head.poll_and_process()
        mock_cs.assert_not_awaited()
        assert step3_jira_head._is_analysis_backed_off("PROJ-921") is True
        assert step3_jira_head.last_cycle_is_neutral is True

        # Subcase 2: phase='reanalyze_requested' bypasses and clears backoff
        ra_issue = _make_issue(key="PROJ-922", status="Planning")
        await fake_bb.set_jira_mission_state(
            "PROJ-922", {"phase": "reanalyze_requested", "op_nonce": "n-ra-1"}
        )
        step3_jira_head._record_analysis_failure("PROJ-922")
        assert step3_jira_head._is_analysis_backed_off("PROJ-922") is True
        with (
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[ra_issue]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="reanalyzed") as mock_ra,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-ra"),
        ):
            await step3_jira_head.poll_and_process()
        mock_ra.assert_awaited_once()
        assert step3_jira_head._is_analysis_backed_off("PROJ-922") is False
        assert "PROJ-922" not in step3_jira_head._analysis_fail_backoff

        # Subcase 3: watcher @mention reeval_signal bypasses and clears backoff
        re_issue = _make_issue(key="PROJ-923", status="Planning")
        await fake_bb.set_jira_mission_state(
            "PROJ-923", {"phase": "analyzed", "last_comment_id": "c-1", "analysis": "old", "op_nonce": "n-re-1"}
        )
        step3_jira_head._record_analysis_failure("PROJ-923")
        assert step3_jira_head._is_analysis_backed_off("PROJ-923") is True
        with (
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[re_issue]),
            patch.object(step3_jira_head, "has_reeval_signal", new_callable=AsyncMock, return_value=True),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="reevaluated") as mock_re,
            patch.object(step3_jira_head, "post_comment", new_callable=AsyncMock, return_value="c-re"),
        ):
            await step3_jira_head.poll_and_process()
        mock_re.assert_awaited_once()
        assert step3_jira_head._is_analysis_backed_off("PROJ-923") is False
        assert "PROJ-923" not in step3_jira_head._analysis_fail_backoff

    @pytest.mark.asyncio
    async def test_m7_l7_todo_backoff_neutral_exponential_cap_expiry_and_overflow(
        self, step3_jira_head
    ):
        """M7/L7: To Do backoff skip is neutral & zero-budget; exponential schedule caps at 3600s; count=2000 avoids OverflowError."""
        fake_mono = [2000.0]
        todo_issue = _make_issue(key="PROJ-931", status="To Do")

        with patch("src.agents.headhunter_jira.time.monotonic", side_effect=lambda: fake_mono[0]):
            # Exponential backoff growth: 360 -> 720 -> 1440 -> 2880 -> 3600 (cap)
            expected_delays = [360.0, 720.0, 1440.0, 2880.0, 3600.0, 3600.0]
            for idx, exp_delay in enumerate(expected_delays, start=1):
                step3_jira_head._record_analysis_failure("PROJ-931")
                count, retry_after = step3_jira_head._analysis_fail_backoff["PROJ-931"]
                assert count == idx
                assert retry_after - fake_mono[0] == pytest.approx(exp_delay)

            # Exponent cap: count=2000 must NOT raise OverflowError and delay stays <= 3600.0
            step3_jira_head._analysis_fail_backoff["PROJ-931"] = (1999, fake_mono[0])
            step3_jira_head._record_analysis_failure("PROJ-931")
            count, retry_after = step3_jira_head._analysis_fail_backoff["PROJ-931"]
            assert count == 2000
            assert retry_after - fake_mono[0] == pytest.approx(3600.0)
            assert retry_after - fake_mono[0] <= step3_jira_head._ANALYSIS_BACKOFF_MAX_S

            # While backed off, To Do skip consumes 0 slots and marks cycle neutral
            with (
                patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
                patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[todo_issue]),
                patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
                patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
                patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="ok") as mock_skip,
            ):
                await step3_jira_head.poll_and_process()
            mock_skip.assert_not_awaited()
            assert step3_jira_head._cycle_analyses_run == 0
            assert step3_jira_head.last_cycle_is_neutral is True

            # After expiry, To Do runs and clears backoff on success
            fake_mono[0] += 3601.0
            with (
                patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
                patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[todo_issue]),
                patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[]),
                patch.object(step3_jira_head, "check_flow_gate", new_callable=AsyncMock, return_value=True),
                patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, return_value="recovered") as mock_ok,
                patch.object(step3_jira_head, "_run_brain_plan", new_callable=AsyncMock, return_value="plan: ok"),
                patch.object(step3_jira_head, "create_jira_event", new_callable=AsyncMock, return_value="evt-931"),
            ):
                await step3_jira_head.poll_and_process()
            mock_ok.assert_awaited_once()
            assert step3_jira_head.last_cycle_is_neutral is False
            assert "PROJ-931" not in step3_jira_head._analysis_fail_backoff

    @pytest.mark.asyncio
    async def test_m6_l15_mixed_auth_non_auth_cycle_and_backoff_eviction(
        self, step3_jira_head
    ):
        """M6/L15: Mixed 401 + 500 sets both all_failed and all_auth_failed False; backoff map evicts oldest retry_after at max entries."""
        import httpx

        req = httpx.Request("POST", "https://jira.example.com/rest/api/3/issue/PROJ-941/comment")
        err_401 = httpx.HTTPStatusError("401", request=req, response=httpx.Response(401, request=req))
        err_500 = httpx.HTTPStatusError("500", request=req, response=httpx.Response(500, request=req))
        p_auth = _make_issue(key="PROJ-941", status="Planning")
        p_srv = _make_issue(key="PROJ-942", status="Planning")

        async def _mixed_err(content: str, _prompt: str) -> str:
            if "PROJ-941" in content:
                raise err_401
            raise err_500

        with (
            patch.object(step3_jira_head, "poll_in_progress", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_todo", new_callable=AsyncMock, return_value=[]),
            patch.object(step3_jira_head, "poll_planning", new_callable=AsyncMock, return_value=[p_auth, p_srv]),
            patch.object(step3_jira_head, "_run_claude_analysis", new_callable=AsyncMock, side_effect=_mixed_err),
        ):
            await step3_jira_head.poll_and_process()

        assert step3_jira_head._last_cycle_attempted_keys == {"PROJ-941", "PROJ-942"}
        assert step3_jira_head._last_cycle_auth_failed_keys == {"PROJ-941"}
        assert step3_jira_head._last_cycle_non_auth_failed_keys == {"PROJ-942"}
        assert step3_jira_head.last_cycle_all_failed is False
        assert step3_jira_head.last_cycle_all_auth_failed is False

        # L15: Backoff map eviction at _ANALYSIS_BACKOFF_MAX_ENTRIES drops earliest retry_after
        step3_jira_head._analysis_fail_backoff.clear()
        cap = step3_jira_head._ANALYSIS_BACKOFF_MAX_ENTRIES
        fake_mono = [100.0]
        with patch("src.agents.headhunter_jira.time.monotonic", side_effect=lambda: fake_mono[0]):
            for i in range(cap + 1):
                fake_mono[0] += 1.0
                step3_jira_head._record_analysis_failure(f"EVICT-{i}")
        assert len(step3_jira_head._analysis_fail_backoff) == cap
        assert "EVICT-0" not in step3_jira_head._analysis_fail_backoff
        assert f"EVICT-{cap}" in step3_jira_head._analysis_fail_backoff
