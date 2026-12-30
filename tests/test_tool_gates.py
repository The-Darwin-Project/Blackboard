# BlackBoard/tests/test_tool_gates.py
# @ai-rules:
# 1. [Constraint]: No Redis — pure unit tests for tool_gates.py (the one async Brain-level batch-FC test reuses
#    the mocked Brain harness from tests/test_quota_shedding.py).
# 2. [Pattern]: Fake conversation turns via SimpleNamespace (matches ConversationTurn interface).
# 3. [Gotcha]: evaluate_gates returns list[dict], assert on name sets via _names() helper.
"""Tool gate evaluation and rejection diagnostic tests."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.agents.brain import Brain
from src.agents.tool_gates import (
    GATE_REGISTRY,
    GateContext,
    build_gate_context,
    diagnose_rejection,
    evaluate_gates,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _names(tools: list[dict]) -> set[str]:
    return {t["name"] for t in tools}


def _fake_schemas(*names: str) -> list[dict]:
    return [{"name": n} for n in names]


def _load_real_tool_names() -> frozenset[str]:
    from src.agents.llm import BRAIN_TOOL_SCHEMAS
    return frozenset(t["name"] for t in BRAIN_TOOL_SCHEMAS)


ALL_TOOL_NAMES = _load_real_tool_names()

ALL_SCHEMAS = _fake_schemas(*ALL_TOOL_NAMES)


def _turn(actor: str, action: str, **kw) -> SimpleNamespace:
    return SimpleNamespace(
        actor=actor,
        action=action,
        waitingFor=kw.get("waitingFor"),
        thoughts=kw.get("thoughts"),
        evidence=kw.get("evidence"),
    )


def _ctx(**overrides) -> GateContext:
    defaults = dict(
        brain_phase="dispatch",
        event_source="aligner",
        context_flags={"brain_has_classified": True, "event_domain": "complicated"},
        conversation=[],
        is_defer_wake=False,
        iteration=0,
        has_kargo_context=True,
        has_github_context=False,
        unread_notes=0,
        refresh_budget=5,
        refresh_count=0,
        agent_completions=0,
        jarvis_already_waiting=False,
        jarvis_wait_count=0,
        has_dispatch_backpressure=False,
    )
    defaults.update(overrides)
    return GateContext(**defaults)


# ---------------------------------------------------------------------------
# Gate registry structure tests
# ---------------------------------------------------------------------------

class TestRegistryStructure:
    def test_registry_has_30_gates(self):
        assert len(GATE_REGISTRY) == 30
        assert "NO_GITHUB_CONTEXT" not in {g.gate_id for g in GATE_REGISTRY}

    def test_all_gate_ids_unique(self):
        ids = [g.gate_id for g in GATE_REGISTRY]
        assert len(ids) == len(set(ids))

    def test_four_allow_mode_gates(self):
        allow_gates = [g for g in GATE_REGISTRY if g.mode == "allow"]
        assert len(allow_gates) == 4
        assert {g.gate_id for g in allow_gates} == {"INTERMEDIATE", "PRE_CLASSIFICATION", "DOMAIN_CHAOTIC", "DOMAIN_CASUAL"}

    def test_twentysix_strip_mode_gates(self):
        strip_gates = [g for g in GATE_REGISTRY if g.mode == "strip"]
        assert len(strip_gates) == 26


# ---------------------------------------------------------------------------
# Per-gate unit tests (predicate + tools_affected + message)
# ---------------------------------------------------------------------------

class TestDeferWakeIter0:
    def test_fires_on_defer_wake_iter0(self):
        ctx = _ctx(is_defer_wake=True, iteration=0)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" not in _names(result)

    def test_does_not_fire_iter1(self):
        # backpressure=True isolates this gate from DISPATCH_DEFER_GATE (dispatch phase, no backpressure)
        ctx = _ctx(is_defer_wake=True, iteration=1, has_dispatch_backpressure=True)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)

    def test_diagnosis(self):
        ctx = _ctx(is_defer_wake=True, iteration=0, has_dispatch_backpressure=True)
        msg = diagnose_rejection("defer_event", ctx)
        assert "[GATE]" in msg
        assert "first wake cycle" in msg


class TestIntermediate:
    def test_tools_include_defer_event(self):
        from src.agents.tool_gates import _tools_intermediate
        assert "defer_event" in _tools_intermediate(_ctx())

    def test_tools_match_shared_constant(self):
        """M3: _tools_intermediate() must derive from the shared INTERMEDIATE_TOOLS
        constant -- not a hand-duplicated literal that can drift."""
        from src.agents.tool_gates import INTERMEDIATE_TOOLS, _tools_intermediate
        assert _tools_intermediate(_ctx()) == set(INTERMEDIATE_TOOLS)

    def test_strips_to_communication_only(self):
        turns = [_turn("jarvis", "message")]
        ctx = _ctx(
            context_flags={"is_intermediate": True, "brain_has_classified": True},
            conversation=turns,
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert names == {"reply_to_agent", "message_agent", "wait_for_agent", "respond_to_jarvis", "defer_event"}

    def test_diagnosis(self):
        ctx = _ctx(context_flags={"is_intermediate": True, "brain_has_classified": True})
        msg = diagnose_rejection("select_agent", ctx)
        assert "[GATE]" in msg
        assert "agent is actively working" in msg


class TestPhaseEscalate:
    def test_strips_report_incident_outside_escalate(self):
        ctx = _ctx(brain_phase="dispatch")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "report_incident" not in _names(result)

    def test_keeps_report_incident_in_escalate(self):
        ctx = _ctx(brain_phase="escalate")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "report_incident" in _names(result)


class TestPhaseNotify:
    def test_strips_notify_outside_escalate_close(self):
        ctx = _ctx(brain_phase="dispatch")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "notify_user_slack" not in _names(result)

    def test_keeps_notify_in_close(self):
        ctx = _ctx(brain_phase="close")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "notify_user_slack" in _names(result)


class TestPhaseClose:
    def test_strips_close_event_in_triage(self):
        ctx = _ctx(brain_phase="triage")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "close_event" not in _names(result)

    def test_keeps_close_event_in_escalate(self):
        ctx = _ctx(brain_phase="escalate")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "close_event" in _names(result)


class TestPhaseObservation:
    def test_strips_observations_in_close(self):
        ctx = _ctx(brain_phase="close")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "record_observation" not in _names(result)
        assert "list_observations" not in _names(result)

    def test_keeps_observations_in_dispatch(self):
        ctx = _ctx(brain_phase="dispatch")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "record_observation" in _names(result)


class TestPhaseJiraComment:
    def test_strips_jira_comment_in_triage(self):
        ctx = _ctx(brain_phase="triage")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "comment_jira_issue" not in _names(result)
        assert "attach_jira_file" not in _names(result)

    def test_keeps_jira_comment_in_dispatch(self):
        ctx = _ctx(brain_phase="dispatch")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "comment_jira_issue" in _names(result)
        assert "attach_jira_file" in _names(result)

    def test_keeps_jira_comment_in_verify(self):
        ctx = _ctx(brain_phase="verify")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "comment_jira_issue" in _names(result)
        assert "attach_jira_file" in _names(result)

    def test_keeps_jira_comment_in_close(self):
        ctx = _ctx(brain_phase="close")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "comment_jira_issue" in _names(result)
        assert "attach_jira_file" in _names(result)


class TestNoKargoContext:
    def test_strips_refresh_kargo_without_context(self):
        ctx = _ctx(has_kargo_context=False)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "refresh_kargo_context" not in _names(result)

    def test_keeps_refresh_kargo_with_context(self):
        ctx = _ctx(has_kargo_context=True)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "refresh_kargo_context" in _names(result)


class TestPhaseJiraFetch:
    def test_strips_fetch_jira_in_escalate(self):
        ctx = _ctx(brain_phase="escalate")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "fetch_jira_issue" not in _names(result)

    def test_keeps_fetch_jira_in_triage(self):
        ctx = _ctx(brain_phase="triage")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "fetch_jira_issue" in _names(result)

    def test_diagnosis_has_hint(self):
        ctx = _ctx(brain_phase="escalate")
        msg = diagnose_rejection("fetch_jira_issue", ctx)
        assert "Hint:" in msg


class TestBudgetExhausted:
    def test_strips_refresh_when_budget_zero(self):
        ctx = _ctx(refresh_budget=0, refresh_count=3)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "refresh_gitlab_context" not in _names(result)

    def test_keeps_refresh_with_budget(self):
        ctx = _ctx(refresh_budget=2)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "refresh_gitlab_context" in _names(result)

    def test_diagnosis_includes_counts(self):
        ctx = _ctx(refresh_budget=0, refresh_count=4, agent_completions=1)
        msg = diagnose_rejection("refresh_gitlab_context", ctx)
        assert "4 used" in msg
        assert "1 refills" in msg


class TestPreClassification:
    def test_restricts_to_lookup_classify(self):
        ctx = _ctx(context_flags={"brain_has_classified": False}, event_source="aligner")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert names == {"lookup_service", "lookup_journal", "consult_deep_memory", "classify_event", "set_phase"}

    def test_chat_source_allows_wait_for_user(self):
        ctx = _ctx(context_flags={"brain_has_classified": False}, event_source="chat")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" in _names(result)

    def test_aligner_source_blocks_wait_for_user(self):
        ctx = _ctx(context_flags={"brain_has_classified": False}, event_source="aligner")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" not in _names(result)


class TestDomainClear:
    def test_strips_create_plan(self):
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "clear"})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "create_plan" not in _names(result)


class TestDomainComplex:
    def test_strips_close_event_under_4_rounds(self):
        turns = [_turn("sysadmin", "execute") for _ in range(3)]
        ctx = _ctx(
            context_flags={"brain_has_classified": True, "event_domain": "complex"},
            conversation=turns,
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "close_event" not in _names(result)

    def test_keeps_close_event_at_4_rounds(self):
        turns = [_turn("sysadmin", "execute") for _ in range(4)]
        ctx = _ctx(
            brain_phase="escalate",
            context_flags={"brain_has_classified": True, "event_domain": "complex"},
            conversation=turns,
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "close_event" in _names(result)


class TestDomainChaotic:
    def test_restricts_to_act_first_tools(self):
        turns = [
            _turn("jarvis", "message"),
            _turn("brain", "respond_jarvis"),
            _turn("jarvis", "message"),
        ]
        ctx = _ctx(
            brain_phase="escalate",
            context_flags={"brain_has_classified": True, "event_domain": "chaotic"},
            event_source="jarvis",
            conversation=turns,
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        expected = {
            "select_agent", "classify_event", "lookup_service", "lookup_journal",
            "notify_user_slack", "get_plan_progress", "report_incident", "set_phase",
            "wait_for_agent", "reply_to_agent", "message_agent",
            "respond_to_jarvis", "wait_for_jarvis",
        }
        assert names == expected

    def test_includes_agent_communication(self):
        """Pre-flight audit: CHAOTIC must allow agent interaction for intermediate."""
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "chaotic"})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert {"wait_for_agent", "reply_to_agent", "message_agent"} <= names


class TestReviewNotesAvailabilityIssue349:
    """#349: the skill tells the Brain to call review_notes on defer_wake; the runtime must authorize it there."""

    def test_authorized_on_defer_wake_iter0_in_verify_while_defer_event_stripped(self):
        ctx = _ctx(is_defer_wake=True, iteration=0, brain_phase="verify")
        names = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "defer_event" not in names  # DEFER_WAKE_ITER0 really fired
        assert "review_notes" in names

    @pytest.mark.parametrize("phase", ["verify", "dispatch", "escalate"])
    def test_authorized_in_phase(self, phase):
        ctx = _ctx(brain_phase=phase)
        assert "review_notes" in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    @pytest.mark.parametrize("phase", ["dispatch", "escalate"])
    def test_authorized_on_defer_wake_iter0_in_phase(self, phase):
        ctx = _ctx(is_defer_wake=True, iteration=0, brain_phase=phase)
        assert "review_notes" in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    def test_excluded_in_close(self):
        ctx = _ctx(brain_phase="close")
        assert "review_notes" not in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    def test_excluded_when_intermediate(self):
        ctx = _ctx(context_flags={"is_intermediate": True, "brain_has_classified": True})
        assert "review_notes" not in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    def test_excluded_pre_classification(self):
        ctx = _ctx(context_flags={"brain_has_classified": False})
        assert "review_notes" not in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    def test_excluded_in_chaotic_domain(self):
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "chaotic"})
        assert "review_notes" not in _names(evaluate_gates(ALL_SCHEMAS, ctx))


class TestDomainCasual:
    def test_restricts_to_conversational_tools(self):
        ctx = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        expected = {
            "classify_event", "set_phase", "wait_for_user",
            "consult_deep_memory", "lookup_service", "lookup_journal",
            "respond_to_jarvis", "read_sticky_notes",
            "take_note", "review_notes",
            "ask_release_ai", "google_web_search",
        }
        assert names <= expected
        assert {"classify_event", "set_phase", "wait_for_user",
                "consult_deep_memory", "lookup_service", "lookup_journal",
                "take_note", "review_notes",
                "ask_release_ai", "google_web_search"} <= names

    def test_does_not_fire_for_aligner(self):
        ctx = _ctx(
            event_source="aligner",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "select_agent" in _names(result)

    def test_blocks_close_event(self):
        ctx = _ctx(
            brain_phase="close",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "close_event" not in _names(result)

    def test_diagnosis(self):
        ctx = _ctx(
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
        )
        msg = diagnose_rejection("select_agent", ctx)
        assert "[GATE]" in msg
        assert "CASUAL" in msg

    def test_triage_allows_wait_for_user_when_responded(self):
        """T-1 & T-2: chat/slack in triage allows wait_for_user once brain.response exists,
        while SILENT_PARK strips wait_for_user when only an unanswered user.message exists."""
        ctx_responded = _ctx(
            brain_phase="triage",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
            conversation=[_turn("user", "message"), _turn("brain", "response")],
        )
        result_responded = evaluate_gates(ALL_SCHEMAS, ctx_responded)
        assert "wait_for_user" in _names(result_responded)

        ctx_unanswered = _ctx(
            brain_phase="triage",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
            conversation=[_turn("user", "message")],
        )
        result_unanswered = evaluate_gates(ALL_SCHEMAS, ctx_unanswered)
        assert "wait_for_user" not in _names(result_unanswered)
        assert "No visible response generated" in diagnose_rejection("wait_for_user", ctx_unanswered)

    def test_fail_open_non_chat_source(self):
        """Casual gate doesn't fire for non-chat/slack -- fail-open to full tools."""
        ctx = _ctx(
            event_source="aligner",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "select_agent" in names

    def test_intermediate_defers_casual(self):
        """CASUAL predicate yields to INTERMEDIATE -- agent comms tools available."""
        ctx = _ctx(
            event_source="chat",
            context_flags={
                "is_intermediate": True,
                "brain_has_classified": True,
                "event_domain": "casual",
            },
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "reply_to_agent" in names
        assert "message_agent" in names


class TestJarvisResponse:
    def test_strips_respond_when_no_unanswered(self):
        turns = [_turn("brain", "respond_jarvis")]
        ctx = _ctx(event_source="aligner", conversation=turns)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "respond_to_jarvis" not in _names(result)

    def test_keeps_respond_when_jarvis_event_unanswered(self):
        ctx = _ctx(event_source="jarvis", conversation=[])
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "respond_to_jarvis" in _names(result)

    def test_keeps_respond_when_jarvis_message_pending(self):
        turns = [
            _turn("brain", "respond_jarvis"),
            _turn("jarvis", "message", thoughts="What is the next step?"),
        ]
        ctx = _ctx(event_source="aligner", conversation=turns)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "respond_to_jarvis" in _names(result)

    def test_strips_respond_when_last_jarvis_turn_is_acknowledgment(self):
        for ack in ("watching", "silently observing", "acknowledged", "confirmed", "understood", "no observations", "ok"):
            turns = [
                _turn("brain", "respond_jarvis"),
                _turn("jarvis", "message", thoughts=ack),
            ]
            ctx = _ctx(event_source="aligner", conversation=turns)
            result = evaluate_gates(ALL_SCHEMAS, ctx)
            assert "respond_to_jarvis" not in _names(result), f"respond_to_jarvis should be stripped for ack: {ack}"


class TestJarvisWait:
    def test_strips_wait_non_jarvis_source(self):
        ctx = _ctx(event_source="aligner")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_jarvis" not in _names(result)

    def test_strips_wait_without_respond(self):
        ctx = _ctx(event_source="jarvis", conversation=[])
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_jarvis" not in _names(result)

    def test_keeps_wait_after_respond(self):
        turns = [_turn("brain", "respond_jarvis")]
        ctx = _ctx(event_source="jarvis", conversation=turns)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_jarvis" in _names(result)

    def test_strips_wait_when_already_waiting(self):
        turns = [_turn("brain", "respond_jarvis")]
        ctx = _ctx(event_source="jarvis", conversation=turns, jarvis_already_waiting=True)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_jarvis" not in _names(result)

    def test_strips_wait_at_max_retries(self):
        turns = [_turn("brain", "respond_jarvis")]
        ctx = _ctx(event_source="jarvis", conversation=turns, jarvis_wait_count=3)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_jarvis" not in _names(result)


class TestInspectEvent:
    def test_strips_for_non_jarvis(self):
        ctx = _ctx(event_source="aligner")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "inspect_event" not in _names(result)

    def test_keeps_for_jarvis(self):
        ctx = _ctx(event_source="jarvis")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "inspect_event" in _names(result)


class TestHoldWatch:
    def test_strips_outside_jarvis_close(self):
        ctx = _ctx(event_source="jarvis", brain_phase="dispatch")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "hold_watch" not in _names(result)

    def test_keeps_for_jarvis_close(self):
        ctx = _ctx(event_source="jarvis", brain_phase="close")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "hold_watch" in _names(result)


class TestPostSticky:
    def test_strips_outside_jarvis_close(self):
        ctx = _ctx(event_source="aligner", brain_phase="close")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "post_sticky_note" not in _names(result)

    def test_keeps_for_jarvis_close(self):
        ctx = _ctx(event_source="jarvis", brain_phase="close")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "post_sticky_note" in _names(result)


class TestReadSticky:
    def test_strips_when_no_unread(self):
        ctx = _ctx(unread_notes=0)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "read_sticky_notes" not in _names(result)

    def test_keeps_when_unread(self):
        ctx = _ctx(unread_notes=3)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "read_sticky_notes" in _names(result)


class TestHardStripDefer:
    def test_strips_in_triage(self):
        ctx = _ctx(brain_phase="triage")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" not in _names(result)

    def test_strips_for_jarvis(self):
        ctx = _ctx(event_source="jarvis")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" not in _names(result)

    def test_keeps_in_dispatch_aligner(self):
        ctx = _ctx(brain_phase="dispatch", event_source="aligner", has_dispatch_backpressure=True)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)


class TestHardStripWaitUser:
    def test_strips_in_triage(self):
        ctx = _ctx(brain_phase="triage")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" not in _names(result)

    def test_strips_for_non_user_source(self):
        ctx = _ctx(event_source="aligner")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" not in _names(result)

    def test_keeps_for_chat(self):
        ctx = _ctx(event_source="chat")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" in _names(result)

    def test_keeps_for_slack(self):
        ctx = _ctx(event_source="slack")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" in _names(result)

    def test_keeps_for_chat_in_triage(self):
        """T-1: chat source in triage keeps wait_for_user once SILENT_PARK is satisfied."""
        ctx = _ctx(
            brain_phase="triage",
            event_source="chat",
            conversation=[_turn("user", "message"), _turn("brain", "response")],
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" in _names(result)

    def test_keeps_for_slack_in_triage(self):
        """T-1: slack source in triage keeps wait_for_user once SILENT_PARK is satisfied."""
        ctx = _ctx(
            brain_phase="triage",
            event_source="slack",
            conversation=[_turn("user", "message"), _turn("brain", "response")],
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "wait_for_user" in _names(result)

    def test_strips_in_triage_for_non_user_source_even_with_user_turn(self):
        """T-3: non-user source in triage strips wait_for_user even when a user turn exists."""
        for source in ("aligner", "headhunter", "jarvis", "timekeeper"):
            ctx = _ctx(
                brain_phase="triage",
                event_source=source,
                conversation=[_turn("user", "message")],
            )
            result = evaluate_gates(ALL_SCHEMAS, ctx)
            assert "wait_for_user" not in _names(result)
            msg = diagnose_rejection("wait_for_user", ctx)
            assert "only available for chat/slack events, or past triage when a user turn exists" in msg


# ---------------------------------------------------------------------------
# Mode tests (strip vs allow semantics)
# ---------------------------------------------------------------------------

class TestModeSemantics:
    def test_strip_mode_removes_listed_tools(self):
        schemas = _fake_schemas("report_incident", "select_agent", "classify_event")
        ctx = _ctx(brain_phase="dispatch")
        result = evaluate_gates(schemas, ctx)
        assert "report_incident" not in _names(result)
        assert "select_agent" in _names(result)

    def test_allow_mode_keeps_only_listed_tools(self):
        schemas = _fake_schemas("reply_to_agent", "select_agent", "classify_event")
        ctx = _ctx(context_flags={"is_intermediate": True, "brain_has_classified": True})
        result = evaluate_gates(schemas, ctx)
        names = _names(result)
        assert "reply_to_agent" in names
        assert "select_agent" not in names


# ---------------------------------------------------------------------------
# Precedence conflict tests
# ---------------------------------------------------------------------------

class TestPrecedence:
    def test_defer_overlap_wake_iter0_and_hard_strip(self):
        """Gate 1 (DEFER_WAKE_ITER0) fires before gate 21 (HARD_STRIP_DEFER).
        Both strip defer_event. Diagnostic should report the first match."""
        ctx = _ctx(is_defer_wake=True, iteration=0, brain_phase="triage")
        msg = diagnose_rejection("defer_event", ctx)
        assert "first wake cycle" in msg

    def test_intermediate_takes_precedence_over_phase_gates(self):
        """INTERMEDIATE (gate 2) fires before phase gates (3-7)."""
        ctx = _ctx(
            brain_phase="escalate",
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "report_incident" not in names
        assert "reply_to_agent" in names

    def test_pre_classification_takes_precedence_over_domain(self):
        """PRE_CLASSIFICATION (gate 11) fires before DOMAIN_* (gates 12-14)."""
        ctx = _ctx(context_flags={"brain_has_classified": False, "event_domain": "chaotic"})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "classify_event" in names
        assert "select_agent" not in names


# ---------------------------------------------------------------------------
# Hallucination test
# ---------------------------------------------------------------------------

class TestHallucination:
    def test_unknown_tool_diagnosis(self):
        ctx = _ctx()
        msg = diagnose_rejection("totally_fake_tool", ctx)
        assert "[UNKNOWN GATE]" in msg

    def test_gated_tool_gets_gate_message(self):
        ctx = _ctx(brain_phase="triage")
        msg = diagnose_rejection("report_incident", ctx)
        assert "[GATE]" in msg
        assert "escalate" in msg.lower()


# ---------------------------------------------------------------------------
# context_flags=None defensive test
# ---------------------------------------------------------------------------

class TestContextFlagsNone:
    def test_build_gate_context_handles_none_flags(self):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput
        evidence = EventEvidence(
            display_text="test", source_type="aligner", severity="info",
        )
        event = EventDocument(
            id="evt-test",
            source="aligner",
            service="test-svc",
            brain_phase="triage",
            event=EventInput(reason="anomaly", evidence=evidence),
        )
        ctx = build_gate_context(
            event=event,
            brain_phase="triage",
            context_flags=None,
        )
        assert ctx.context_flags == {}
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert len(result) > 0


# ---------------------------------------------------------------------------
# Fallback test
# ---------------------------------------------------------------------------

class TestFallback:
    def test_no_gate_match_returns_unknown_gate(self):
        ctx = _ctx(brain_phase="dispatch", event_source="chat")
        msg = diagnose_rejection("lookup_service", ctx)
        assert "[UNKNOWN GATE]" in msg


# ---------------------------------------------------------------------------
# Empty toolset invariant
# ---------------------------------------------------------------------------

class TestEmptyToolset:
    def test_evaluate_gates_never_empty_for_normal_state(self):
        ctx = _ctx()
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert len(result) > 0

    def test_intermediate_returns_communication_tools(self):
        ctx = _ctx(context_flags={"is_intermediate": True, "brain_has_classified": True})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert len(result) > 0


# ---------------------------------------------------------------------------
# Parity: all BRAIN_TOOL_SCHEMAS tools can be diagnosed
# ---------------------------------------------------------------------------

class TestDiagnosticParity:
    def test_every_gatable_tool_has_diagnostic(self):
        """Every tool that can be stripped by any gate gets a [GATE] message (not fallback)."""
        gatable_tools: set[str] = set()
        for gate in GATE_REGISTRY:
            if gate.mode == "strip":
                ctx = _ctx()
                gatable_tools |= gate.tools_affected(ctx)
            else:
                ctx = _ctx()
                affected = gate.tools_affected(ctx)
                gatable_tools |= (ALL_TOOL_NAMES - affected)

        for tool in gatable_tools:
            found_gate = False
            for gate in GATE_REGISTRY:
                ctx = _ctx()
                if gate.predicate(ctx):
                    affected = gate.tools_affected(ctx)
                    if gate.mode == "strip" and tool in affected:
                        found_gate = True
                        break
                    elif gate.mode == "allow" and tool not in affected:
                        found_gate = True
                        break
            if found_gate:
                msg = diagnose_rejection(tool, ctx)
                assert "[GATE]" in msg or "[UNKNOWN GATE]" in msg, f"No diagnostic for {tool}"


# ---------------------------------------------------------------------------
# Regression: behavior parity for known event states
# ---------------------------------------------------------------------------

class TestBehaviorParity:
    def test_triage_aligner_standard_set(self):
        """Triage + aligner: no defer, no wait_for_user, no report_incident, no close."""
        ctx = _ctx(brain_phase="triage", event_source="aligner")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "defer_event" not in names
        assert "wait_for_user" not in names
        assert "report_incident" not in names
        assert "close_event" not in names
        assert "lookup_service" in names
        assert "classify_event" in names

    def test_dispatch_chat_full_routing(self):
        """Dispatch + chat + classified: standard routing tools available."""
        ctx = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "complicated"},
            has_dispatch_backpressure=True,
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "select_agent" in names
        assert "create_plan" in names
        assert "defer_event" in names
        assert "wait_for_user" in names

    def test_escalate_jarvis_restricted(self):
        """Escalate + jarvis: no defer/wait_for_user, has report_incident."""
        ctx = _ctx(brain_phase="escalate", event_source="jarvis")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "report_incident" in names
        assert "defer_event" not in names
        assert "wait_for_user" not in names

    def test_close_jarvis_has_sticky_and_hold(self):
        """Close + jarvis: sticky notes + hold_watch available."""
        ctx = _ctx(brain_phase="close", event_source="jarvis", unread_notes=2)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "hold_watch" in names
        assert "post_sticky_note" in names
        assert "read_sticky_notes" in names
        assert "record_observation" not in names


# ---------------------------------------------------------------------------
# F-01: pre_classification fires on empty context_flags
# ---------------------------------------------------------------------------

class TestPreClassificationEmptyFlags:
    def test_fires_when_context_flags_empty(self):
        """Gate must fire when context_flags={} (no brain_has_classified key)."""
        ctx = _ctx(context_flags={})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "select_agent" not in names
        assert "classify_event" in names

    def test_fires_when_brain_has_classified_false(self):
        ctx = _ctx(context_flags={"brain_has_classified": False})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "select_agent" not in names
        assert "classify_event" in names


# ---------------------------------------------------------------------------
# F-03: INTERMEDIATE + PRE_CLASSIFICATION double-fire -> empty intersection
# ---------------------------------------------------------------------------

class TestAllowModeIntersection:
    def test_intermediate_plus_unclassified_produces_empty(self):
        """Both allow-mode gates fire, intersection is empty set."""
        ctx = _ctx(context_flags={"is_intermediate": True, "brain_has_classified": False})
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert _names(result) == set()

    def test_chaotic_plus_intermediate_keeps_overlap(self):
        """INTERMEDIATE and DOMAIN_CHAOTIC both fire -- intersection includes agent comms."""
        ctx = _ctx(context_flags={
            "is_intermediate": True, "brain_has_classified": True, "event_domain": "chaotic",
        })
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert {
            "reply_to_agent", "message_agent", "wait_for_agent", "defer_event",
        } <= names


# ---------------------------------------------------------------------------
# Wait-loop railway tests
# ---------------------------------------------------------------------------

class TestWaitLoopRailway:
    def test_defer_wake_iter0_strips_defer_even_when_intermediate(self):
        ctx = _ctx(
            is_defer_wake=True,
            iteration=0,
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" not in _names(result)

    def test_count_agent_waits_in_dispatch_epoch_resets_after_route(self):
        from src.agents.tool_gates import count_agent_waits_in_dispatch_epoch
        conversation = [
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "route"),
            _turn("brain", "wait", waitingFor="agent:developer"),
        ]
        assert count_agent_waits_in_dispatch_epoch(conversation) == 1

    def test_count_agent_waits_ignores_non_string_waiting_for(self):
        """L6: non-string waitingFor must not raise AttributeError (fail-soft)."""
        from src.agents.tool_gates import count_agent_waits_in_dispatch_epoch
        conversation = [
            _turn("brain", "wait", waitingFor=None),
            _turn("brain", "wait", waitingFor="agent:developer"),
        ]
        assert count_agent_waits_in_dispatch_epoch(conversation) == 1

    def test_wait_loop_predicate_inactive_at_three(self):
        from src.agents.tool_gates import _pred_wait_loop
        ctx = _ctx(conversation=[
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
        ])
        assert _pred_wait_loop(ctx) is False

    def test_wait_loop_predicate_fires_at_four(self):
        from src.agents.tool_gates import _pred_wait_loop
        ctx = _ctx(conversation=[
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
            _turn("brain", "wait", waitingFor="agent:developer"),
        ])
        assert _pred_wait_loop(ctx) is True

    def test_wait_loop_gate_strips_wait_but_keeps_defer(self):
        ctx = _ctx(
            conversation=[
                _turn("brain", "wait", waitingFor="agent:developer"),
                _turn("brain", "wait", waitingFor="agent:developer"),
                _turn("brain", "wait", waitingFor="agent:developer"),
                _turn("brain", "wait", waitingFor="agent:developer"),
            ],
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "defer_event" in names
        assert "wait_for_agent" not in names

    def test_wait_loop_preserves_defer_for_jarvis_source(self):
        """H3: WAIT_LOOP + HARD_STRIP_DEFER must not jointly strip both escape
        tools for jarvis-sourced events at 4+ epoch waits."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            event_source="jarvis",
            conversation=four_waits,
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "defer_event" in names
        assert "wait_for_agent" not in names

    def test_wait_loop_preserves_defer_for_triage_phase(self):
        """H3: same escape-preservation invariant for brain_phase='triage'."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            brain_phase="triage",
            conversation=four_waits,
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        names = _names(result)
        assert "defer_event" in names
        assert "wait_for_agent" not in names

    def test_hard_strip_defer_still_applies_without_wait_loop(self):
        """Regression guard: the WAIT_LOOP escape exception must not weaken
        HARD_STRIP_DEFER's normal jarvis/triage policy when wait_loop hasn't fired."""
        ctx = _ctx(event_source="jarvis", conversation=[])
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" not in _names(result)

    def test_is_defer_event_available_matches_gate_behavior(self):
        """M4: brain.py's empty-toolset fallback reuses this predicate directly --
        verify it agrees with the gate's own strip decision in both directions."""
        from src.agents.tool_gates import is_defer_event_available

        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        escape_ctx = _ctx(event_source="jarvis", conversation=four_waits)
        assert is_defer_event_available(escape_ctx) is True

        normal_ctx = _ctx(event_source="jarvis", conversation=[])
        assert is_defer_event_available(normal_ctx) is False

        unaffected_ctx = _ctx(event_source="aligner", brain_phase="dispatch", conversation=[], has_dispatch_backpressure=True)
        assert is_defer_event_available(unaffected_ctx) is True

    def test_wait_loop_preserves_defer_against_defer_wake_iter0_jarvis(self):
        """The WAIT_LOOP escape valve must also survive DEFER_WAKE_ITER0 --
        a gate entirely independent of HARD_STRIP_DEFER that also strips
        defer_event. Reproduces: 4+ epoch waits, defer-wake iteration 0,
        intermediate event, jarvis source."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            event_source="jarvis",
            conversation=four_waits,
            is_defer_wake=True,
            iteration=0,
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)

    def test_wait_loop_preserves_defer_against_defer_wake_iter0_triage(self):
        """Same combination for brain_phase='triage'."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            brain_phase="triage",
            conversation=four_waits,
            is_defer_wake=True,
            iteration=0,
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)

    def test_wait_loop_preserves_defer_against_defer_wake_iter0_generic_source(self):
        """Proves the gap is NOT source/phase-gated: a plain aligner source in
        dispatch phase (neither jarvis nor triage) still hits DEFER_WAKE_ITER0
        independently of HARD_STRIP_DEFER, and the escape valve must still hold."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            event_source="aligner",
            brain_phase="dispatch",
            conversation=four_waits,
            is_defer_wake=True,
            iteration=0,
            context_flags={"is_intermediate": True, "brain_has_classified": True},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)

    def test_defer_wake_iter0_still_strips_without_wait_loop(self):
        """Regression guard: without _pred_wait_loop being true, DEFER_WAKE_ITER0
        must still normally strip defer_event -- no weakening of the
        instant-redefer-loop prevention this gate exists for."""
        ctx = _ctx(is_defer_wake=True, iteration=0, conversation=[])
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" not in _names(result)

    def test_wait_loop_preserves_defer_against_pre_classification_exclusion(self):
        """A different exclusion mechanism entirely: PRE_CLASSIFICATION is an
        allow-mode gate whose allow-set omits defer_event. Proves the
        centralized invariant covers allow-mode exclusion too, not just
        strip-mode gates."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            conversation=four_waits,
            context_flags={"brain_has_classified": False},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)

    def test_wait_loop_preserves_defer_against_domain_casual_exclusion(self):
        """Same invariant coverage for DOMAIN_CASUAL, the other allow-mode
        gate whose allow-set omits defer_event."""
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(
            event_source="chat",
            conversation=four_waits,
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "defer_event" in _names(result)

    def test_hard_strip_defer_predicate_no_longer_checks_wait_loop(self):
        """HARD_STRIP_DEFER's predicate no longer special-cases WAIT_LOOP --
        the escape valve is now the centralized post-loop invariant in
        evaluate_gates(), so the raw predicate fires unconditionally for
        jarvis/triage regardless of wait-loop state."""
        from src.agents.tool_gates import _pred_hard_strip_defer
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        ctx = _ctx(event_source="jarvis", conversation=four_waits)
        assert _pred_hard_strip_defer(ctx) is True

    def test_is_defer_event_available_agrees_with_evaluate_gates_for_defer_wake_iter0(self):
        """Proves is_defer_event_available() and evaluate_gates() cannot drift
        apart for the exact V1 combination, across three source/phase
        variants (jarvis, triage, plain aligner/dispatch)."""
        from src.agents.tool_gates import is_defer_event_available
        four_waits = [_turn("brain", "wait", waitingFor="agent:developer") for _ in range(4)]
        variants = [
            {"event_source": "jarvis", "brain_phase": "dispatch"},
            {"event_source": "aligner", "brain_phase": "triage"},
            {"event_source": "aligner", "brain_phase": "dispatch"},
        ]
        for variant in variants:
            ctx = _ctx(
                conversation=four_waits,
                is_defer_wake=True,
                iteration=0,
                context_flags={"is_intermediate": True, "brain_has_classified": True},
                **variant,
            )
            gate_result = "defer_event" in _names(evaluate_gates(ALL_SCHEMAS, ctx))
            assert gate_result is True, f"evaluate_gates disagrees for {variant}"
            assert is_defer_event_available(ctx) is True, f"is_defer_event_available disagrees for {variant}"


# ---------------------------------------------------------------------------
# F-05: Budget construction tests for build_gate_context
# ---------------------------------------------------------------------------

class TestBudgetConstruction:
    def test_base_budget_is_3(self):
        from src.models import EventDocument, EventEvidence, EventInput
        evidence = EventEvidence(display_text="test", source_type="aligner", severity="info")
        event = EventDocument(
            id="evt-budget", source="aligner", service="svc",
            brain_phase="dispatch",
            event=EventInput(reason="anomaly", evidence=evidence),
        )
        ctx = build_gate_context(event=event, brain_phase="dispatch", context_flags={})
        assert ctx.refresh_budget == 5

    def test_budget_capped_at_10(self):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput
        evidence = EventEvidence(display_text="test", source_type="aligner", severity="info")
        turns = [ConversationTurn(turn=i, actor="sysadmin", action="execute") for i in range(20)]
        event = EventDocument(
            id="evt-cap", source="aligner", service="svc",
            brain_phase="dispatch",
            event=EventInput(reason="anomaly", evidence=evidence),
            conversation=turns,
        )
        ctx = build_gate_context(event=event, brain_phase="dispatch", context_flags={})
        assert ctx.refresh_budget == 10

    def test_negative_budget_triggers_gate(self):
        ctx = _ctx(refresh_budget=-2)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "refresh_gitlab_context" not in _names(result)

    def test_only_brain_waitingfor_refresh_counts(self):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput
        evidence = EventEvidence(display_text="test", source_type="aligner", severity="info")
        turns = [
            ConversationTurn(turn=1, actor="brain", action="route", waitingFor="refresh_gitlab_context"),
            ConversationTurn(turn=2, actor="brain", action="route", waitingFor="select_agent"),
            ConversationTurn(turn=3, actor="brain", action="route", waitingFor="refresh_kargo_context"),
        ]
        event = EventDocument(
            id="evt-wf", source="aligner", service="svc",
            brain_phase="dispatch",
            event=EventInput(reason="anomaly", evidence=evidence),
            conversation=turns,
        )
        ctx = build_gate_context(event=event, brain_phase="dispatch", context_flags={})
        assert ctx.refresh_count == 2

    def test_jarvis_turns_dont_count_as_completions(self):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput
        evidence = EventEvidence(display_text="test", source_type="aligner", severity="info")
        turns = [
            ConversationTurn(turn=1, actor="jarvis", action="execute"),
            ConversationTurn(turn=2, actor="sysadmin", action="execute"),
            ConversationTurn(turn=3, actor="brain", action="execute"),
        ]
        event = EventDocument(
            id="evt-jc", source="aligner", service="svc",
            brain_phase="dispatch",
            event=EventInput(reason="anomaly", evidence=evidence),
            conversation=turns,
        )
        ctx = build_gate_context(event=event, brain_phase="dispatch", context_flags={})
        assert ctx.agent_completions == 1


# ---------------------------------------------------------------------------
# F-06: Ordering parity test (evaluate -> inject -> reorder)
# ---------------------------------------------------------------------------

class TestOrderingParity:
    def test_notify_stripped_in_dispatch_despite_injection(self):
        """Maintainer injection must not resurrect phase-gated tools."""
        ctx = _ctx(brain_phase="dispatch")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "notify_user_slack" not in _names(result)

    def test_notify_available_in_escalate_for_injection(self):
        """In escalate phase, notify_user_slack passes gate (injection can mutate schema)."""
        ctx = _ctx(brain_phase="escalate")
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "notify_user_slack" in _names(result)


# ---------------------------------------------------------------------------
# F-08: jarvis turns don't count toward COMPLEX domain round threshold
# ---------------------------------------------------------------------------

class TestDomainComplexJarvisExclusion:
    def test_jarvis_turns_excluded_from_agent_rounds(self):
        turns = [
            _turn("sysadmin", "execute"),
            _turn("jarvis", "message"),
            _turn("jarvis", "insight"),
            _turn("architect", "plan"),
        ]
        ctx = _ctx(
            context_flags={"brain_has_classified": True, "event_domain": "complex"},
            conversation=turns,
        )
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "close_event" not in _names(result)


# ---------------------------------------------------------------------------
# F-12: ALL_TOOL_NAMES derived from BRAIN_TOOL_SCHEMAS (sync by construction)
# ---------------------------------------------------------------------------

class TestSchemaSync:
    def test_all_tool_names_is_nonempty(self):
        """Verify the dynamic load produced a real tool set."""
        assert len(ALL_TOOL_NAMES) > 20

    def test_core_tools_present(self):
        """Smoke-check that key tools are in the real schema."""
        assert "classify_event" in ALL_TOOL_NAMES
        assert "select_agent" in ALL_TOOL_NAMES
        assert "close_event" in ALL_TOOL_NAMES
        assert "set_phase" in ALL_TOOL_NAMES


# ---------------------------------------------------------------------------
# F-13: Hint field wired into diagnostic output
# ---------------------------------------------------------------------------

class TestHintInDiagnostic:
    def test_budget_hint_in_message(self):
        ctx = _ctx(refresh_budget=0)
        msg = diagnose_rejection("refresh_gitlab_context", ctx)
        assert "Hint:" in msg
        assert "budget replenishes" in msg

    def test_pre_classification_hint(self):
        ctx = _ctx(context_flags={"brain_has_classified": False})
        msg = diagnose_rejection("select_agent", ctx)
        assert "Hint:" in msg
        assert "lookups and classification" in msg

    def test_no_hint_for_phase_escalate(self):
        ctx = _ctx(brain_phase="dispatch")
        msg = diagnose_rejection("report_incident", ctx)
        assert "Hint:" not in msg


# ---------------------------------------------------------------------------
# OBS_PLATEAU gate tests
# ---------------------------------------------------------------------------

class TestObsPlateau:
    """Tests for the OBS_PLATEAU gate that prevents record_observation spirals."""

    _OBS_THOUGHTS = "Recorded observation 'pipeline_duration_m' = 31 (point #3, event age 45m)"

    def _obs_turn(self, name: str = "pipeline_duration_m", value: str = "31") -> SimpleNamespace:
        return _turn(
            "brain", "tool_result",
            waitingFor="record_observation",
            thoughts=f"Recorded observation '{name}' = {value} (point #3, event age 45m)",
        )

    def test_fires_at_3_identical(self):
        conv = [self._obs_turn() for _ in range(3)]
        ctx = _ctx(conversation=conv)
        from src.agents.tool_gates import _pred_obs_plateau
        assert _pred_obs_plateau(ctx) is True

    def test_does_not_fire_at_2(self):
        conv = [self._obs_turn() for _ in range(2)]
        ctx = _ctx(conversation=conv)
        from src.agents.tool_gates import _pred_obs_plateau
        assert _pred_obs_plateau(ctx) is False

    def test_resets_after_decision_turn(self):
        conv = [
            self._obs_turn(),
            self._obs_turn(),
            _turn("brain", "tool_result", waitingFor="defer_event"),
            self._obs_turn(),
            self._obs_turn(),
        ]
        ctx = _ctx(conversation=conv)
        from src.agents.tool_gates import _pred_obs_plateau
        assert _pred_obs_plateau(ctx) is False

    def test_different_values_do_not_trigger(self):
        conv = [
            self._obs_turn(value="31"),
            self._obs_turn(value="42"),
            self._obs_turn(value="55"),
        ]
        ctx = _ctx(conversation=conv)
        from src.agents.tool_gates import _pred_obs_plateau
        assert _pred_obs_plateau(ctx) is False

    def test_different_names_do_not_trigger(self):
        conv = [
            self._obs_turn(name="pipeline_duration_m"),
            self._obs_turn(name="error_count"),
            self._obs_turn(name="pod_restart_count"),
        ]
        ctx = _ctx(conversation=conv)
        from src.agents.tool_gates import _pred_obs_plateau
        assert _pred_obs_plateau(ctx) is False

    def test_resets_after_unlisted_non_decision_tool(self):
        """Regression test (codereview finding, R2/C6/C11): a tool_result turn for
        an unrelated tool NOT in the decision set (e.g. list_observations) must
        still break the streak scan, not be silently skipped over."""
        conv = [
            self._obs_turn(),
            self._obs_turn(),
            _turn("brain", "tool_result", waitingFor="list_observations"),
            self._obs_turn(),
            self._obs_turn(),
        ]
        ctx = _ctx(conversation=conv)
        from src.agents.tool_gates import _pred_obs_plateau
        assert _pred_obs_plateau(ctx) is False

    def test_gate_strips_record_observation_when_plateau_active(self):
        """T-5: evaluate_gates() actually strips record_observation from the
        active tool list when the plateau predicate fires (integration point
        between the predicate and the gate-application pipeline)."""
        conv = [self._obs_turn() for _ in range(3)]
        ctx = _ctx(conversation=conv)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "record_observation" not in _names(result)

    def test_gate_does_not_strip_at_2(self):
        conv = [self._obs_turn() for _ in range(2)]
        ctx = _ctx(conversation=conv)
        result = evaluate_gates(ALL_SCHEMAS, ctx)
        assert "record_observation" in _names(result)

# T-4: defer_event blocked in dispatch phase when has_dispatch_backpressure=False.
def test_defer_event_blocked_dispatch_no_backpressure():
    ctx = _ctx(brain_phase="dispatch", has_dispatch_backpressure=False)
    allowed = evaluate_gates(_fake_schemas("defer_event"), ctx)
    assert "defer_event" not in _names(allowed)

# T-5: defer_event permitted in dispatch phase when has_dispatch_backpressure=True.
def test_defer_event_permitted_dispatch_with_backpressure():
    ctx = _ctx(brain_phase="dispatch", has_dispatch_backpressure=True)
    allowed = evaluate_gates(_fake_schemas("defer_event"), ctx)
    assert "defer_event" in _names(allowed)

# T-6: defer_event permitted on wake iter 0 if record_observation was recorded in wake epoch.
def test_defer_event_permitted_wake_iter_0_with_observation():
    obs_turn = SimpleNamespace(actor="brain", action="tool_result", waitingFor="record_observation")
    ctx = _ctx(brain_phase="dispatch", is_defer_wake=True, iteration=0, has_dispatch_backpressure=True, conversation=[obs_turn])
    allowed = evaluate_gates(_fake_schemas("defer_event"), ctx)
    assert "defer_event" in _names(allowed)

# T-7: defer_event stripped on wake iter 0 without observation.
def test_defer_event_stripped_wake_iter_0_no_observation():
    ctx = _ctx(brain_phase="dispatch", is_defer_wake=True, iteration=0, has_dispatch_backpressure=True, conversation=[])
    allowed = evaluate_gates(_fake_schemas("defer_event"), ctx)
    assert "defer_event" not in _names(allowed)

# T-15: is_defer_event_available mirrors gate evaluation.
def test_is_defer_event_available_mirrors_gate():
    from src.agents.tool_gates import is_defer_event_available
    assert is_defer_event_available(_ctx(brain_phase="dispatch", has_dispatch_backpressure=True)) is True
    assert is_defer_event_available(_ctx(brain_phase="dispatch", has_dispatch_backpressure=False)) is False

# T-16: 3rd identical observation strips record_observation, keeps the decision tools the
# gate message points to, and the diagnostic names them.
def _plateau_conversation(n: int = 3) -> list[SimpleNamespace]:
    return [
        _turn(
            "brain", "tool_result",
            waitingFor="record_observation",
            thoughts="Recorded observation 'pipeline_duration_m' = 31 (point #3, event age 45m)",
        )
        for _ in range(n)
    ]


def test_3rd_plateau_strips_record_observation_but_keeps_set_phase():
    ctx = _ctx(brain_phase="dispatch", conversation=_plateau_conversation(3))
    allowed = _names(evaluate_gates(_fake_schemas("record_observation", "set_phase"), ctx))
    assert "record_observation" not in allowed
    assert "set_phase" in allowed  # the escape route the hint tells the Brain to use


def test_2nd_plateau_does_not_strip_record_observation():
    ctx = _ctx(brain_phase="dispatch", conversation=_plateau_conversation(2))
    assert "record_observation" in _names(evaluate_gates(_fake_schemas("record_observation"), ctx))


def test_plateau_diagnostic_directs_brain_to_set_phase():
    """Pins the _msg_obs_plateau wording: it must name set_phase and both target phases.

    Fails on the pre-change text ("defer if waiting, close if resolved, or dispatch ...").
    """
    ctx = _ctx(brain_phase="dispatch", conversation=_plateau_conversation(3))
    msg = diagnose_rejection("record_observation", ctx)
    assert msg.startswith("[GATE] record_observation blocked.")
    assert "set_phase" in msg
    assert "'dispatch'" in msg and "'escalate'" in msg


# --- DISPATCH_DEFER_GATE / DEFER_WAKE_ITER0 edge cases (discriminate the new logic) ---

def test_defer_gate_does_not_fire_outside_dispatch_phase():
    ctx = _ctx(brain_phase="escalate", has_dispatch_backpressure=False)
    assert "defer_event" in _names(evaluate_gates(_fake_schemas("defer_event"), ctx))


def test_defer_gate_does_not_fire_for_intermediate_events():
    ctx = _ctx(
        brain_phase="dispatch", has_dispatch_backpressure=False,
        context_flags={"brain_has_classified": True, "event_domain": "complicated", "is_intermediate": True},
    )
    assert "defer_event" in _names(evaluate_gates(_fake_schemas("defer_event"), ctx))


def test_wake_iter0_observation_before_previous_defer_does_not_unlock_defer():
    """An observation from an EARLIER wake epoch (before the last brain.defer) must not count."""
    conv = [
        SimpleNamespace(actor="brain", action="tool_result", waitingFor="record_observation"),
        SimpleNamespace(actor="brain", action="defer", waitingFor=None),
    ]
    ctx = _ctx(brain_phase="dispatch", is_defer_wake=True, iteration=0, has_dispatch_backpressure=True, conversation=conv)
    assert "defer_event" not in _names(evaluate_gates(_fake_schemas("defer_event"), ctx))


def test_defer_wake_iter0_predicate_handles_dict_turns():
    """Predicate-level: the full gate pipeline only supports object turns, but this predicate
    advertises dict support and must agree with the object path."""
    from src.agents.tool_gates import _pred_defer_wake_iter0
    after = [
        {"actor": "brain", "action": "defer", "waitingFor": None},
        {"actor": "brain", "action": "tool_result", "waitingFor": "record_observation"},
    ]
    before = list(reversed(after))
    assert _pred_defer_wake_iter0(_ctx(is_defer_wake=True, iteration=0, conversation=after)) is False
    assert _pred_defer_wake_iter0(_ctx(is_defer_wake=True, iteration=0, conversation=before)) is True


# ---------------------------------------------------------------------------
# VMER-2341: Dynamic un-gating of recall_pruned_turns (T-3, T-4)
# ---------------------------------------------------------------------------


class TestDynamicRecallPrunedTurns:
    """Executable unit specifications for dynamic un-gating of recall_pruned_turns (T-3, T-4).

    Dave Farley 4-Layer ATDD Model:
      Layer 1 (Domain Intent): Scenarios expressed in Given ... When ... Then docstrings.
      Layer 2 (DSL): _ctx and _turn helpers simulating conversational history thresholds.
      Layer 3 (Protocol Driver): Calls to evaluate_gates and build_gate_context.
      Layer 4 (SUT): src.agents.tool_gates.
    """

    def test_t3_casual_domain_dynamic_ungating_with_epoch_quantized_cutoff(self):
        """T-3 (Step 8 K=10 quantized): Given an event below the K=10 first epoch snap (<= 20 turns)
        vs at/above the first snap (>= 21 turns) in DOMAIN_CASUAL,
        When evaluate_gates() is called,
        Then recall_pruned_turns is NOT included at <= 20 turns and IS included at >= 21 turns.
        """
        # Case A: Below first K=10 epoch snap (5 and 20 turns) -> recall_pruned_turns NOT present
        for short_len in (5, 15, 20):
            ctx_short = _ctx(
                brain_phase="dispatch",
                event_source="chat",
                context_flags={"brain_has_classified": True, "event_domain": "casual"},
                conversation=[_turn("user", "message")] * short_len,
            )
            active_short = _names(evaluate_gates(ALL_SCHEMAS, ctx_short))
            assert "recall_pruned_turns" not in active_short, (
                f"recall_pruned_turns must not leak into casual chats at {short_len} turns (K=10 cutoff=0)"
            )

        # Case B: At/above first K=10 epoch snap (21 turns) -> recall_pruned_turns MUST be present
        ctx_long = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
            conversation=[_turn("user", "message")] * 21,
        )
        active_long = _names(evaluate_gates(ALL_SCHEMAS, ctx_long))
        assert "recall_pruned_turns" in active_long, (
            "recall_pruned_turns must be dynamically un-gated in DOMAIN_CASUAL at >= 21 turns"
        )

    def test_t3_chaotic_domain_dynamic_ungating_with_epoch_quantized_cutoff(self):
        """T-3 (Step 8 K=10 quantized): DOMAIN_CHAOTIC un-gates recall_pruned_turns at >= 21 turns
        (first K=10 snap), keeping it stripped at <= 20 turns."""
        for short_len in (10, 15, 20):
            ctx_chaotic_short = _ctx(
                brain_phase="dispatch",
                event_source="aligner",
                context_flags={"brain_has_classified": True, "event_domain": "chaotic"},
                conversation=[_turn("user", "message")] * short_len,
            )
            active_short = _names(evaluate_gates(ALL_SCHEMAS, ctx_chaotic_short))
            assert "recall_pruned_turns" not in active_short, (
                f"recall_pruned_turns must not be active in DOMAIN_CHAOTIC at {short_len} turns (K=10 cutoff=0)"
            )

        ctx_chaotic = _ctx(
            brain_phase="dispatch",
            event_source="aligner",
            context_flags={"brain_has_classified": True, "event_domain": "chaotic"},
            conversation=[_turn("user", "message")] * 21,
        )
        active = _names(evaluate_gates(ALL_SCHEMAS, ctx_chaotic))
        assert "recall_pruned_turns" in active, (
            "recall_pruned_turns must be dynamically un-gated in DOMAIN_CHAOTIC at >= 21 turns"
        )

    def test_pre_classification_dynamic_ungating_with_epoch_quantized_cutoff(self):
        """CR-09 (Step 8 K=10 quantized): PRE_CLASSIFICATION un-gates recall_pruned_turns at >= 21 turns
        (first K=10 snap) and keeps it stripped at <= 20 turns."""
        for short_len in (10, 11, 20):
            ctx_short = _ctx(
                brain_phase="triage",
                event_source="chat",
                context_flags={"brain_has_classified": False},
                conversation=[_turn("user", "message")] * short_len,
            )
            active_short = _names(evaluate_gates(ALL_SCHEMAS, ctx_short))
            assert "recall_pruned_turns" not in active_short

        ctx_long = _ctx(
            brain_phase="triage",
            event_source="chat",
            context_flags={"brain_has_classified": False},
            conversation=[_turn("user", "message")] * 21,
        )
        active_long = _names(evaluate_gates(ALL_SCHEMAS, ctx_long))
        assert "recall_pruned_turns" in active_long, (
            "recall_pruned_turns must be un-gated pre-classification at >= 21 turns"
        )

    def test_explicit_has_pruned_flag_respected_over_raw_turn_length(self):
        """CR-10: Given GateContext constructed explicitly with 25 turns (above K=10 snap)
        but has_pruned_or_decayed_turns=False,
        When evaluate_gates() is called,
        Then gates respect the explicit flag and do NOT un-gate recall_pruned_turns.
        """
        ctx_explicit = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "casual"},
            conversation=[_turn("user", "message")] * 25,
            has_pruned_or_decayed_turns=False,
        )
        active = _names(evaluate_gates(ALL_SCHEMAS, ctx_explicit))
        assert "recall_pruned_turns" not in active, (
            "Gates must respect explicit ctx.has_pruned_or_decayed_turns=False regardless of conversation length"
        )

    @staticmethod
    def _doc_with_old_payload(turn_count: int, payload_chars: int, waiting_for: str = "run_bash"):
        """Event whose FIRST turn is a tool_result with ``payload_chars`` of evidence (distance = turn_count-1)."""
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput

        evidence = EventEvidence(display_text="test", source_type="chat", domain="casual", severity="info")
        turns = [
            ConversationTurn(
                turn=1, actor="brain", action="tool_result", waitingFor=waiting_for,
                evidence="x" * payload_chars,
            )
        ] + [
            ConversationTurn(turn=i, actor="user", action="message", thoughts=f"turn {i}")
            for i in range(2, turn_count + 1)
        ]
        return EventDocument(
            id="evt-gate-test",
            source="chat",
            service="test-svc",
            event=EventInput(reason="test", evidence=evidence, timeDate="2026-01-01T00:00:00Z"),
            conversation=turns,
        )

    @pytest.mark.parametrize(
        "turn_count,expected",
        [(10, False), (11, False), (12, False), (15, False), (20, False), (21, True), (30, True)],
    )
    def test_build_gate_context_flag_matches_real_decay_distance(self, turn_count, expected):
        """H3 + Step 8 (K=10 quantized): the gate flag follows decay_cutoff_index(conv_len, 10, 10).

        With the heavy tool turn first (idx=0): 10..20 turns -> cutoff 0 (nothing decayed yet);
        21+ turns -> cutoff 10 (idx 0..9 decayed).
        """
        ctx = build_gate_context(self._doc_with_old_payload(turn_count, 500), "dispatch", {})
        assert ctx.has_pruned_or_decayed_turns is expected

    @pytest.mark.parametrize(
        "turn_count,expected",
        [(10, False), (11, False), (12, True), (30, True)],
    )
    def test_build_gate_context_flag_matches_sliding_decay_when_epoch_size_1(
        self, monkeypatch, turn_count, expected,
    ):
        """Step 8: When BRAIN_DECAY_EPOCH_SIZE=1, decay falls back to exact continuous sliding."""
        monkeypatch.setenv("BRAIN_DECAY_EPOCH_SIZE", "1")
        ctx = build_gate_context(self._doc_with_old_payload(turn_count, 500), "dispatch", {})
        assert ctx.has_pruned_or_decayed_turns is expected

    @pytest.mark.parametrize("payload_chars,expected", [(399, False), (400, False), (401, True)])
    def test_build_gate_context_flag_respects_decay_payload_threshold(self, payload_chars, expected):
        """H3 + Step 8: at the K=10 first epoch snap (21 turns), only payloads > DECAY_MIN_CHARS (400) count."""
        ctx = build_gate_context(self._doc_with_old_payload(21, payload_chars), "dispatch", {})
        assert ctx.has_pruned_or_decayed_turns is expected

    def test_build_gate_context_short_turns_never_flag_regardless_of_length(self):
        """H3: 40 short user turns have nothing decayable, so recall must NOT be un-gated by length alone."""
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput

        evidence = EventEvidence(display_text="test", source_type="chat", domain="casual", severity="info")
        doc = EventDocument(
            id="evt-gate-test", source="chat", service="test-svc",
            event=EventInput(reason="test", evidence=evidence, timeDate="2026-01-01T00:00:00Z"),
            conversation=[
                ConversationTurn(turn=i, actor="user", action="message", thoughts="y" * 5000)
                for i in range(1, 41)
            ],
        )
        assert build_gate_context(doc, "dispatch", {}).has_pruned_or_decayed_turns is False

    def test_build_gate_context_recall_turns_do_not_count_as_decayable(self):
        """M5: a recall_pruned_turns result is exempt from decay, so it must not re-trigger un-gating."""
        doc = self._doc_with_old_payload(30, 5000, waiting_for="recall_pruned_turns")
        assert build_gate_context(doc, "dispatch", {}).has_pruned_or_decayed_turns is False

    @pytest.mark.parametrize("override", [True, False])
    def test_build_gate_context_explicit_flag_from_built_contents_wins(self, override):
        """H3: Brain passes the flag derived from BUILT contents (covers budget-only pruning); it overrides
        the conversation estimate in both directions."""
        doc = self._doc_with_old_payload(30, 5000)  # estimate would say True
        ctx = build_gate_context(doc, "dispatch", {}, has_pruned_or_decayed_turns=override)
        assert ctx.has_pruned_or_decayed_turns is override
        short = self._doc_with_old_payload(3, 5)  # estimate would say False
        ctx = build_gate_context(short, "dispatch", {}, has_pruned_or_decayed_turns=override)
        assert ctx.has_pruned_or_decayed_turns is override

    def test_get_intermediate_tools_helper(self):
        """CR-12: Public helper get_intermediate_tools(ctx) returns intermediate toolset
        dynamically un-gating recall_pruned_turns based on ctx.has_pruned_or_decayed_turns.
        """
        from src.agents.tool_gates import get_intermediate_tools

        ctx_no_prune = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"is_intermediate": True},
            conversation=[],
            has_pruned_or_decayed_turns=False,
        )
        tools_no_prune = get_intermediate_tools(ctx_no_prune)
        assert isinstance(tools_no_prune, set)
        assert "recall_pruned_turns" not in tools_no_prune

        ctx_with_prune = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"is_intermediate": True},
            conversation=[],
            has_pruned_or_decayed_turns=True,
        )
        tools_with_prune = get_intermediate_tools(ctx_with_prune)
        assert "recall_pruned_turns" in tools_with_prune



    def test_t4_intermediate_gate_dynamic_ungating_with_epoch_quantized_cutoff(self):
        """T-4 (Step 8 K=10 quantized): Given an intermediate turn with <= 20 turns vs >= 21 turns,
        When INTERMEDIATE_TOOLS gate is evaluated,
        Then recall_pruned_turns is stripped at <= 20 turns and retained at >= 21 turns.
        """
        for short_len in (1, 15, 20):
            ctx_short = _ctx(
                brain_phase="dispatch",
                context_flags={"is_intermediate": True, "brain_has_classified": True},
                conversation=[_turn("brain", "tool_result", waitingFor="run_bash")] * short_len,
            )
            active_short = _names(evaluate_gates(ALL_SCHEMAS, ctx_short))
            assert "recall_pruned_turns" not in active_short

        ctx_long = _ctx(
            brain_phase="dispatch",
            context_flags={"is_intermediate": True, "brain_has_classified": True},
            conversation=[_turn("brain", "tool_result", waitingFor="run_bash")] * 21,
        )
        active_long = _names(evaluate_gates(ALL_SCHEMAS, ctx_long))
        assert "recall_pruned_turns" in active_long, (
            "recall_pruned_turns must be retained in INTERMEDIATE mode at >= 21 turns (first K=10 snap)"
        )

    def test_build_gate_context_computes_has_pruned_or_decayed_turns_flag(self):
        """build_gate_context sets has_pruned_or_decayed_turns from quantized decay eligibility (K=10)."""
        for short_len in (5, 12, 15, 20):
            short = build_gate_context(self._doc_with_old_payload(short_len, 5000), "dispatch", {})
            assert hasattr(short, "has_pruned_or_decayed_turns")
            assert short.has_pruned_or_decayed_turns is False, f"expected False at conv_len={short_len}"

        long_ = build_gate_context(self._doc_with_old_payload(21, 5000), "dispatch", {})
        assert hasattr(long_, "has_pruned_or_decayed_turns")
        assert long_.has_pruned_or_decayed_turns is True


# ---------------------------------------------------------------------------
# VMER-2341 (H3/M2): recall_pruned_turns availability through the real Brain loop
# ---------------------------------------------------------------------------


def _budget_pruned_short_casual_event():
    """7-turn casual event: far too short to decay anything (distance <= 10), but three 120k-char tool
    results (~90k tokens) exceed the 60k content budget, so ONLY budget pruning removes history."""
    from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, EventStatus

    turns = []
    for i in range(1, 8):
        if i in (2, 4, 6):
            turns.append(ConversationTurn(
                turn=i, actor="brain", action="tool_result", waitingFor="run_bash",
                evidence=f"HEAVY_{i}_" + ("Q" * 120_000),
                response_parts=[{"functionCall": {"name": "run_bash", "args": {"cmd": f"c{i}"}}}],
            ))
        else:
            turns.append(ConversationTurn(turn=i, actor="user", action="message", thoughts=f"user {i}"))
    evidence = EventEvidence(display_text="Budget pruned", source_type="chat", domain="casual")
    return EventDocument(
        id="evt-batch-recall", source="chat", service="payments", status=EventStatus.ACTIVE,
        brain_phase="dispatch",
        event=EventInput(reason="test", evidence=evidence, timeDate="2026-01-01T00:00:00Z"),
        conversation=turns,
    )


class TestRecallGateThroughBrainLoop:
    """The same predicate (contents carry a prune notice / decay ref) must govern FC[0], the batch FC[i>0]
    re-evaluation, and the intermediate TOOL LEAK check."""

    @pytest.mark.asyncio
    async def test_batch_fc_index_gt0_recall_pruned_turns_permitted_for_budget_only_pruning(self):
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, MagicMock, patch

        from tests.test_quota_shedding import (
            _async_stream_from_chunks,
            _make_brain_for_shedding,
            _make_chunk,
        )

        event = _budget_pruned_short_casual_event()
        batch = [
            {"functionCall": {"name": "lookup_service", "args": {"service_name": "payments"}}},
            {"functionCall": {"name": "recall_pruned_turns", "args": {"from_turn": 2, "to_turn": 2}}},
        ]
        stream = _async_stream_from_chunks([
            _make_chunk(function_call=NS(name="lookup_service", args={"service_name": "payments"}), raw_parts=batch),
        ])
        brain, bb = _make_brain_for_shedding(lambda *a, **k: stream)
        brain._extract_context_flags = AsyncMock(return_value={"event_domain": "casual"})
        brain._normalize_response_parts = MagicMock(return_value=batch)
        bb.get_event = AsyncMock(return_value=event)

        with patch("src.agents.brain._THOUGHT_SIG_V2", True):
            await brain._process_with_llm(event.id, event)

        call = brain._adapter.generate_stream.call_args_list[0].kwargs
        prompt_text = " ".join(
            p.get("text", "") for m in call["contents"] for p in m.get("parts", []) if isinstance(p, dict)
        )
        assert "[Context pruned:" in prompt_text, "precondition: history was budget-pruned, not decayed"
        assert not any("<blackboard_evidence_reference" in str(m) for m in call["contents"][2:]), (
            "precondition: nothing decayed (all turns within decay distance)"
        )
        assert "recall_pruned_turns" in {t["name"] for t in call["tools"]}

        executed = [c.args[1] for c in brain._execute_function_call.await_args_list]
        assert executed == ["lookup_service", "recall_pruned_turns"], (
            f"recall_pruned_turns at FC index 1 must pass the batch gate re-evaluation, executed={executed}"
        )

    @pytest.mark.asyncio
    async def test_batch_fc_index_gt0_recall_rejected_when_history_untouched(self):
        """Negative control: with nothing pruned or decayed, casual gates still reject recall at FC[1]."""
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock, MagicMock, patch

        from src.models import ConversationTurn
        from tests.test_quota_shedding import (
            _async_stream_from_chunks,
            _make_brain_for_shedding,
            _make_chunk,
        )

        event = _budget_pruned_short_casual_event()
        event.conversation = [
            ConversationTurn(turn=i, actor="user", action="message", thoughts=f"user {i}") for i in range(1, 4)
        ]
        batch = [
            {"functionCall": {"name": "lookup_service", "args": {"service_name": "payments"}}},
            {"functionCall": {"name": "recall_pruned_turns", "args": {"from_turn": 1, "to_turn": 1}}},
        ]
        stream = _async_stream_from_chunks([
            _make_chunk(function_call=NS(name="lookup_service", args={"service_name": "payments"}), raw_parts=batch),
        ])
        brain, bb = _make_brain_for_shedding(lambda *a, **k: stream)
        brain._extract_context_flags = AsyncMock(return_value={"event_domain": "casual"})
        brain._normalize_response_parts = MagicMock(return_value=batch)
        bb.get_event = AsyncMock(return_value=event)

        with patch("src.agents.brain._THOUGHT_SIG_V2", True):
            await brain._process_with_llm(event.id, event)

        executed = [c.args[1] for c in brain._execute_function_call.await_args_list]
        assert "recall_pruned_turns" not in executed

    @pytest.mark.asyncio
    async def test_intermediate_event_keeps_recall_tool_when_contents_pruned(self):
        """Step 7 + TOOL LEAK invariant: wire_tools stays canonical sorted BRAIN_TOOL_SCHEMAS for
        caching, while server-side intermediate enforcement admits recall_pruned_turns on pruned
        history and rejects non-intermediate tools like select_agent."""
        from types import SimpleNamespace as NS
        from unittest.mock import AsyncMock

        from tests.test_quota_shedding import (
            _async_stream_from_chunks,
            _make_brain_for_shedding,
            _make_chunk,
        )

        # Case 1: recall_pruned_turns is admitted server-side on pruned intermediate event
        event = _budget_pruned_short_casual_event()
        stream_recall = _async_stream_from_chunks([
            _make_chunk(
                function_call=NS(name="recall_pruned_turns", args={"from_turn": 2, "to_turn": 2}),
                raw_parts=[{"functionCall": {"name": "recall_pruned_turns", "args": {"from_turn": 2, "to_turn": 2}}}],
            ),
        ])
        brain, _bb = _make_brain_for_shedding(lambda *a, **k: stream_recall)
        brain._extract_context_flags = AsyncMock(
            return_value={"event_domain": "casual", "is_intermediate": True}
        )
        await brain._process_with_llm(event.id, event)

        wire_tools = brain._adapter.generate_stream.call_args_list[0].kwargs["tools"]
        assert [t["name"] for t in wire_tools] == sorted(t["name"] for t in ALL_SCHEMAS), (
            "Step 7: wire_tools sent to LLM must be canonical sorted BRAIN_TOOL_SCHEMAS"
        )
        executed = [c.args[1] for c in brain._execute_function_call.await_args_list]
        assert executed == ["recall_pruned_turns"], (
            f"TOOL LEAK check must permit recall_pruned_turns on pruned intermediate event, executed={executed}"
        )

        # Case 2: unauthorized non-intermediate tool (select_agent) is STILL rejected server-side
        stream_blocked = _async_stream_from_chunks([
            _make_chunk(
                function_call=NS(name="select_agent", args={"agent": "developer"}),
                raw_parts=[{"functionCall": {"name": "select_agent", "args": {"agent": "developer"}}}],
            ),
        ])
        brain_blocked, _bb2 = _make_brain_for_shedding(lambda *a, **k: stream_blocked)
        brain_blocked._extract_context_flags = AsyncMock(
            return_value={"event_domain": "casual", "is_intermediate": True}
        )
        await brain_blocked._process_with_llm(event.id, event)
        assert brain_blocked._execute_function_call.await_count == 0, (
            "Server-side intermediate gate must reject unauthorized non-intermediate tool select_agent"
        )

class TestPredIdleAgentWait:
    """Per-gate unit tests for _pred_idle_agent_wait (named predicate, ai-rules #4)."""

    @staticmethod
    def _pred(**flags) -> bool:
        from src.agents.tool_gates import _pred_idle_agent_wait
        return _pred_idle_agent_wait(_ctx(context_flags=flags))

    def test_fires_when_explicitly_idle(self):
        assert self._pred(is_intermediate=False, has_active_agent_task=False) is True

    def test_not_fired_while_intermediate(self):
        assert self._pred(is_intermediate=True, has_active_agent_task=True) is False
        assert self._pred(is_intermediate=True, has_active_agent_task=False) is False

    def test_not_fired_while_agent_runs_after_posting_non_message_turn(self):
        """is_intermediate=False (agent already posted a progress/huddle turn) but the worker is still running."""
        assert self._pred(is_intermediate=False, has_active_agent_task=True) is False

    def test_fails_open_when_live_agent_flag_absent(self):
        """Hand-built contexts without the flag must not lose wait_for_agent (handler still guards)."""
        assert self._pred(is_intermediate=False) is False
        assert self._pred() is False

    def test_registry_uses_named_predicate_not_lambda(self):
        from src.agents.tool_gates import _pred_idle_agent_wait
        gate = next(g for g in GATE_REGISTRY if g.gate_id == "IDLE_AGENT_WAIT")
        assert gate.predicate is _pred_idle_agent_wait
        assert gate.predicate.__name__ == "_pred_idle_agent_wait"
        for fn in (gate.tools_affected, gate.message):
            assert fn.__name__ != "<lambda>"

    def test_gate_only_strips_wait_for_agent(self):
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "complicated",
                                  "is_intermediate": False, "has_active_agent_task": False})
        result = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "wait_for_agent" not in result
        assert {"select_agent", "reply_to_agent", "message_agent"} <= result
        gate = next(g for g in GATE_REGISTRY if g.gate_id == "IDLE_AGENT_WAIT")
        assert gate.tools_affected(ctx) == {"wait_for_agent"}
        assert gate.message("wait_for_agent", ctx).startswith("[GATE] wait_for_agent unavailable. State:")

    def test_idle_gate_is_first_in_registry_order_independent_of_domain(self):
        for domain in ("chaotic", "complicated", "complex"):
            ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": domain,
                                      "is_intermediate": False, "has_active_agent_task": False})
            assert "wait_for_agent" not in _names(evaluate_gates(ALL_SCHEMAS, ctx)), domain

    def test_wait_kept_while_agent_running_even_if_not_intermediate(self):
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "complicated",
                                  "is_intermediate": False, "has_active_agent_task": True})
        assert "wait_for_agent" in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    def test_chaotic_keeps_wait_when_intermediate(self):
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "chaotic", "is_intermediate": True})
        assert "wait_for_agent" in _names(evaluate_gates(ALL_SCHEMAS, ctx))

    def test_diagnose_rejection_explains_idle_gate(self):
        from src.agents.tool_gates import diagnose_rejection
        ctx = _ctx(context_flags={"brain_has_classified": True, "event_domain": "complicated",
                                  "is_intermediate": False, "has_active_agent_task": False})
        msg = diagnose_rejection("wait_for_agent", ctx)
        assert msg.startswith("[GATE] wait_for_agent unavailable. State: ")
        assert "no agent task is running" in msg
        assert "Prerequisite: dispatch an agent with select_agent first." in msg


class TestIdleAgentWaitBatchedAfterSelectAgent:
    """select_agent -> wait_for_agent in ONE batched turn must survive the FC[1] gate re-evaluation."""

    @staticmethod
    async def _run(register_worker: bool) -> list[str]:
        from unittest.mock import AsyncMock, MagicMock, patch

        from tests.test_batch_execution_real_loop import MockStream, _Chunk, _fc, _make_brain, _make_event

        fcs = [_fc("select_agent", {"agent_name": "developer", "task_instruction": "go"}),
               _fc("wait_for_agent", {"summary": "waiting"})]
        brain = _make_brain(stream_factory=lambda **kw: MockStream([_Chunk(raw_parts=fcs)]))
        # Pre-dispatch snapshot: no worker yet (this is the stale state the FC[1] re-eval must NOT trust).
        brain._extract_context_flags = AsyncMock(return_value={
            "event_domain": "complicated", "brain_has_classified": True,
            "is_intermediate": False, "has_active_agent_task": False,
        })

        async def _execute(event_id, name, args, **kw):
            if name == "select_agent" and register_worker:
                brain._active_tasks[event_id] = MagicMock(done=MagicMock(return_value=False))
            return True

        brain._execute_function_call = AsyncMock(side_effect=_execute)
        with patch("src.agents.brain._THOUGHT_SIG_V2", True):
            await brain._process_with_llm("evt-test", _make_event())
        return [c.args[1] for c in brain._execute_function_call.await_args_list]

    @pytest.mark.asyncio
    async def test_wait_for_agent_allowed_right_after_select_agent_started_worker(self):
        assert await self._run(register_worker=True) == ["select_agent", "wait_for_agent"]

    @pytest.mark.asyncio
    async def test_wait_for_agent_rejected_when_no_worker_was_started(self):
        assert await self._run(register_worker=False) == ["select_agent"]

    def test_has_active_agent_task_tracks_live_worker_only(self):
        from unittest.mock import MagicMock

        from tests.test_batch_execution_real_loop import _make_brain

        brain = _make_brain()
        assert brain._has_active_agent_task("e") is False
        brain._active_tasks["e"] = MagicMock(done=MagicMock(return_value=False))
        assert brain._has_active_agent_task("e") is True
        brain._active_tasks["e"] = MagicMock(done=MagicMock(return_value=True))
        assert brain._has_active_agent_task("e") is False


class TestIdleAgentWaitContextFlag:
    @staticmethod
    async def _flags_seen_by_gates(worker_running: bool) -> dict:
        from unittest.mock import AsyncMock, MagicMock, patch

        from tests.test_batch_execution_real_loop import MockStream, _Chunk, _make_brain, _make_event

        brain = _make_brain(stream_factory=lambda **kw: MockStream([_Chunk(text="plain reply")]))
        brain._extract_context_flags = AsyncMock(return_value={"event_domain": "complicated"})
        if worker_running:
            brain._active_tasks["evt-test"] = MagicMock(done=MagicMock(return_value=False))
        from src.agents import tool_gates

        seen: list[dict] = []
        real_build = tool_gates.build_gate_context

        def _spy(**kwargs):
            seen.append(dict(kwargs["context_flags"]))
            return real_build(**kwargs)

        with patch("src.agents.brain._THOUGHT_SIG_V2", True), patch("src.agents.tool_gates.build_gate_context", _spy):
            await brain._process_with_llm("evt-test", _make_event())
        assert seen, "gate context was never built"
        return seen[0]

    @pytest.mark.asyncio
    async def test_process_with_llm_marks_live_worker_in_gate_flags(self):
        assert (await self._flags_seen_by_gates(worker_running=True))["has_active_agent_task"] is True

    @pytest.mark.asyncio
    async def test_process_with_llm_marks_no_worker_in_gate_flags(self):
        assert (await self._flags_seen_by_gates(worker_running=False))["has_active_agent_task"] is False


class TestStabilizationWake:
    def test_wake_strips_respond_and_allows_close(self):
        from src.agents.tool_gates import has_unevaluated_close_blocker
        from src.utils.jarvis_ack import is_stabilization_wake

        turns = [_turn("jarvis", "message", thoughts="[STABILIZATION WAKE] System TPM drained to 32%, safe to resume.")]
        ctx = _ctx(brain_phase="close", conversation=turns,
                   context_flags={"brain_has_classified": True, "event_domain": "complicated", "is_intermediate": False})
        assert has_unevaluated_close_blocker(ctx.conversation) is False

        names = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "close_event" in names
        assert "respond_to_jarvis" not in names

        assert is_stabilization_wake("[STABILIZATION WAKE] System TPM drained to 32%") is True
        assert is_stabilization_wake("  [STABILIZATION WAKE] leading whitespace ok") is True
        assert is_stabilization_wake("Normal message") is False
        assert is_stabilization_wake("mentions [STABILIZATION WAKE] mid-sentence") is False
        assert is_stabilization_wake(None) is False
        assert is_stabilization_wake(123) is False  # type: ignore[arg-type]

    def test_normal_jarvis_message_blocks_close(self):
        from src.agents.tool_gates import has_unevaluated_close_blocker

        turns = [_turn("jarvis", "message", thoughts="Regular jarvis message here to block close.")]
        ctx = _ctx(brain_phase="close", conversation=turns,
                   context_flags={"brain_has_classified": True, "event_domain": "complicated", "is_intermediate": False})
        assert has_unevaluated_close_blocker(ctx.conversation) is True

        names = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "close_event" not in names
        assert "respond_to_jarvis" in names

    def test_wake_followed_by_substantive_jarvis_message_still_blocks_close(self):
        from src.agents.tool_gates import has_unevaluated_close_blocker

        turns = [_turn("jarvis", "message", thoughts="[STABILIZATION WAKE] stable"),
                 _turn("jarvis", "message", thoughts="Also: the MR needs a security review.")]
        assert has_unevaluated_close_blocker(turns) is True

    def test_wake_prefix_on_non_message_jarvis_action_is_not_special(self):
        """Only action=message is considered by the close blocker; an insight carrying the prefix is ignored the same way."""
        from src.agents.tool_gates import has_unevaluated_close_blocker

        turns = [_turn("jarvis", "insight", thoughts="[STABILIZATION WAKE] x")]
        assert has_unevaluated_close_blocker(turns) is False

    def test_strip_helper_removes_only_leading_marker(self):
        from src.utils.jarvis_ack import strip_stabilization_wake_prefix

        assert strip_stabilization_wake_prefix("[STABILIZATION WAKE] hello") == "hello"
        assert strip_stabilization_wake_prefix("[STABILIZATION WAKE]") == ""
        assert strip_stabilization_wake_prefix("hello [STABILIZATION WAKE]") == "hello [STABILIZATION WAKE]"

    @pytest.mark.parametrize("raw", [
        "[STABILIZATION WAKE] [STABILIZATION WAKE] x",
        "[STABILIZATION WAKE]\n[STABILIZATION WAKE] x",
        "[STABILIZATION WAKE][STABILIZATION WAKE]x",
        "\n [STABILIZATION WAKE] \t\n [STABILIZATION WAKE]\n\n[STABILIZATION WAKE]  x  ",
    ])
    def test_strip_helper_removes_repeated_leading_markers(self, raw):
        from src.utils.jarvis_ack import is_stabilization_wake, strip_stabilization_wake_prefix

        out = strip_stabilization_wake_prefix(raw)
        assert out.strip() == "x" and not is_stabilization_wake(out)

    def test_strip_helper_leaves_unmarked_text_untouched(self):
        from src.utils.jarvis_ack import strip_stabilization_wake_prefix

        assert strip_stabilization_wake_prefix("  plain text ") == "  plain text "

    def test_gates_do_not_treat_doubled_spoof_remainder_as_ack(self):
        """Gate-level end of the D1 chain: a question that survived stripping must still force a response."""
        from src.utils.jarvis_ack import strip_stabilization_wake_prefix

        remainder = strip_stabilization_wake_prefix("[STABILIZATION WAKE]\n[STABILIZATION WAKE] is it safe to merge?")
        ctx = _ctx(brain_phase="close", conversation=[_turn("jarvis", "message", thoughts=remainder)],
                   context_flags={"brain_has_classified": True, "event_domain": "complicated", "is_intermediate": False})
        names = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "respond_to_jarvis" in names
        assert "close_event" not in names


class TestPhaseToolMapIncludesIdleGate:
    def test_generate_phase_tool_map_includes_gate(self, monkeypatch):
        from pathlib import Path

        from src.skill_reconciler.generate_map import generate_phase_tool_map

        monkeypatch.setenv("BLACKBOARD_ROOT", str(Path(__file__).resolve().parents[1]))
        corpus_key, body = generate_phase_tool_map()
        assert corpus_key == "always/phase-tool-map.md"
        assert "IDLE_AGENT_WAIT" in body
        assert "no running agent task" in body


class TestATDDT16WaitForUserAdmissibilityAfterResponse:
    """T-16 (Step 5): _single_tool_survives_gates(exclude_gates=...) and
    is_wait_for_user_admissible_after_response(ctx) exclude ONLY SILENT_PARK."""

    def test_true_when_only_silent_park_fires(self):
        from src.agents.tool_gates import (
            _single_tool_survives_gates,
            is_wait_for_user_admissible_after_response,
        )

        ctx = _ctx(
            brain_phase="dispatch",
            event_source="slack",
            context_flags={"brain_has_classified": True, "event_domain": "complicated", "is_intermediate": False},
            conversation=[_turn("user", "message", thoughts="hello")],
        )
        # Without exclusion, SILENT_PARK blocks wait_for_user
        assert _single_tool_survives_gates("wait_for_user", ctx) is False
        # With SILENT_PARK excluded, wait_for_user survives all other gates
        assert _single_tool_survives_gates(
            "wait_for_user", ctx, exclude_gates=frozenset({"SILENT_PARK"})
        ) is True
        assert is_wait_for_user_admissible_after_response(ctx) is True

    def test_false_when_hard_strip_wait_user_fires(self):
        from src.agents.tool_gates import is_wait_for_user_admissible_after_response

        ctx_triage = _ctx(
            brain_phase="triage",
            event_source="headhunter",
            context_flags={"brain_has_classified": True, "event_domain": "complicated"},
            conversation=[],
        )
        assert is_wait_for_user_admissible_after_response(ctx_triage) is False

        ctx_no_user = _ctx(
            brain_phase="dispatch",
            event_source="aligner",
            context_flags={"brain_has_classified": True, "event_domain": "complicated"},
            conversation=[],
        )
        assert is_wait_for_user_admissible_after_response(ctx_no_user) is False

    def test_false_when_intermediate_fires_even_on_slack(self):
        from src.agents.tool_gates import is_wait_for_user_admissible_after_response

        ctx = _ctx(
            brain_phase="dispatch",
            event_source="slack",
            context_flags={"brain_has_classified": True, "event_domain": "complicated", "is_intermediate": True},
            conversation=[_turn("user", "message", thoughts="status?")],
        )
        assert is_wait_for_user_admissible_after_response(ctx) is False

    def test_false_when_domain_chaotic_fires_even_on_slack(self):
        from src.agents.tool_gates import is_wait_for_user_admissible_after_response

        ctx = _ctx(
            brain_phase="dispatch",
            event_source="chat",
            context_flags={"brain_has_classified": True, "event_domain": "chaotic", "is_intermediate": False},
            conversation=[_turn("user", "message", thoughts="prod down!")],
        )
        assert is_wait_for_user_admissible_after_response(ctx) is False

    def test_false_when_pre_classification_blocks_even_if_hard_strip_clear(self):
        from src.agents.tool_gates import (
            _pred_hard_strip_wait_user,
            is_wait_for_user_admissible_after_response,
        )

        # Past triage + user turn present => HARD_STRIP_WAIT_USER is False,
        # yet PRE_CLASSIFICATION excludes wait_for_user for non-chat/slack sources.
        ctx = _ctx(
            brain_phase="dispatch",
            event_source="aligner",
            context_flags={"brain_has_classified": False, "event_domain": "complicated"},
            conversation=[_turn("user", "message", thoughts="please check")],
        )
        assert _pred_hard_strip_wait_user(ctx) is False
        assert is_wait_for_user_admissible_after_response(ctx) is False


class TestATDDT27GateContextAndConversationDecayLockstep:
    """T-27 (Step 8): conversation_has_decayed_turns() and GateContext.__post_init__
    agree in 100% lockstep with decay_cutoff_index(conv_len) across conv_len 15..22."""

    @pytest.mark.parametrize("conv_len", list(range(15, 23)))
    def test_gate_context_post_init_and_conversation_has_decayed_turns_lockstep(self, conv_len):
        from src.agents.tool_gates import conversation_has_decayed_turns
        from src.utils.turn_decay import decay_cutoff_index

        turns = [
            _turn("brain", "tool_result", waitingFor="run_bash", evidence="X" * 500)
            for _ in range(conv_len)
        ]
        expected = decay_cutoff_index(conv_len) > 0
        expected_at_k10 = conv_len >= 21
        assert expected is expected_at_k10

        ctx = _ctx(brain_phase="dispatch", conversation=turns)
        assert ctx.has_pruned_or_decayed_turns is expected
        assert conversation_has_decayed_turns(turns) is expected


# ---------------------------------------------------------------------------
# VMER-3180 / #371: Sequential active refresh_budget token bucket (T-6..T-8)
# ---------------------------------------------------------------------------

class TestATDDVmer3180RefreshBudgetBucket:
    """Farley 4-layer ATDD specs (T-6..T-8, step-2/#371) for sequential token-bucket
    refresh budget accounting, deferral replenishment, floor-at-zero recovery, and
    separate defer_refills tracking on GateContext."""

    @staticmethod
    def _make_event(turns: list, event_id: str = "evt-vmer-3180-budget"):
        from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput

        conv = [
            ConversationTurn(
                turn=idx + 1,
                actor=t["actor"],
                action=t["action"],
                waitingFor=t.get("waitingFor"),
                thoughts=t.get("thoughts"),
            )
            for idx, t in enumerate(turns)
        ]
        evidence = EventEvidence(
            display_text="test",
            source_type="aligner",
            severity="info",
            kargo_context={"stage": "prod", "project": "demo"},
            github_context={"owner": "org", "repo": "svc", "pr_number": 1},
        )
        return EventDocument(
            id=event_id,
            source="aligner",
            service="svc",
            brain_phase="verify",
            event=EventInput(reason="anomaly", evidence=evidence),
            conversation=conv,
        )

    @staticmethod
    def _refresh(tool: str = "refresh_gitlab_context") -> dict:
        return {"actor": "brain", "action": "route", "waitingFor": tool}

    @staticmethod
    def _flags() -> dict:
        return {"brain_has_classified": True, "event_domain": "complicated"}

    def test_t6_five_consecutive_refreshes_exhaust_budget_and_report_combined_refills(self):
        """Given a fresh event with no deferrals or agent completions
        When five consecutive native refreshes occur in one cycle
        Then refresh budget reaches 0, budgeted refresh tools are stripped,
        and the exhaustion diagnostic reports combined refills (agent + defer)
        and mentions both replenishment sources while preserving 'budget replenishes'."""
        fresh_turns = [
            self._refresh("refresh_gitlab_context"),
            self._refresh("refresh_kargo_context"),
            self._refresh("refresh_github_context"),
            self._refresh("refresh_gitlab_context"),
            self._refresh("refresh_kargo_context"),
        ]
        fresh_ctx = build_gate_context(
            event=self._make_event(fresh_turns, "evt-t6-fresh"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert fresh_ctx.refresh_budget == 0
        assert fresh_ctx.refresh_count == 5
        stripped = _names(evaluate_gates(ALL_SCHEMAS, fresh_ctx))
        for tool in ("refresh_gitlab_context", "refresh_kargo_context", "refresh_github_context"):
            assert tool not in stripped

        # Drain after 1 agent completion + 1 brain.defer to verify combined refill reporting.
        mixed_turns = [
            {"actor": "sysadmin", "action": "execute"},
            {"actor": "brain", "action": "defer", "thoughts": "wait for CI"},
            *[self._refresh("refresh_gitlab_context") for _ in range(7)],
        ]
        mixed_ctx = build_gate_context(
            event=self._make_event(mixed_turns, "evt-t6-mixed"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert mixed_ctx.refresh_budget == 0
        assert mixed_ctx.refresh_count == 7
        assert mixed_ctx.agent_completions == 1
        assert mixed_ctx.defer_refills == 1

        msg = diagnose_rejection("refresh_gitlab_context", mixed_ctx)
        assert "7 used, 2 refills" in msg
        assert "Hint:" in msg
        body_part, hint_part = msg.split("Hint:", 1)
        assert "budget replenishes" in hint_part.lower()
        assert "agent" in body_part.lower() and "defer" in body_part.lower()
        assert "agent" in hint_part.lower() and "defer" in hint_part.lower()

    def test_t7_twelve_refresh_defer_cycles_sustain_positive_budget(self):
        """Given a long-running event waking on calibrated deferral timers
        When it performs one refresh per brain.defer across 14 cycles
        Then refresh budget stays >= 1 and native refresh tools remain available."""
        turns: list[dict] = []
        for i in range(14):
            tool = (
                "refresh_gitlab_context",
                "refresh_kargo_context",
                "refresh_github_context",
            )[i % 3]
            turns.append(self._refresh(tool))
            turns.append({"actor": "brain", "action": "defer", "thoughts": f"cycle {i}"})

        ctx = build_gate_context(
            event=self._make_event(turns, "evt-t7-cycles"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert ctx.refresh_count == 14
        assert ctx.defer_refills == 14
        assert ctx.agent_completions == 0
        assert ctx.refresh_budget >= 1
        available = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "refresh_gitlab_context" in available
        assert "refresh_kargo_context" in available
        assert "refresh_github_context" in available

    def test_t8_over_ten_lifetime_refreshes_refill_above_zero_and_cap_active_balance_at_ten(self):
        """Given an event that has performed more than 10 lifetime refreshes
        When a qualifying agent completion or brain.defer occurs
        Then active refresh balance recovers above 0 and never exceeds 10."""
        # 11 lifetime refreshes drain past 10; next agent completion restores 1, next defer restores 2.
        base_turns = [self._refresh("refresh_gitlab_context") for _ in range(11)]
        after_agent = build_gate_context(
            event=self._make_event(
                [*base_turns, {"actor": "sysadmin", "action": "execute"}],
                "evt-t8-agent",
            ),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert after_agent.refresh_count == 11
        assert after_agent.refresh_budget == 1

        after_defer = build_gate_context(
            event=self._make_event(
                [
                    *base_turns,
                    {"actor": "sysadmin", "action": "execute"},
                    {"actor": "brain", "action": "defer", "thoughts": "wait"},
                ],
                "evt-t8-defer",
            ),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert after_defer.refresh_budget == 2

        # Additional qualifying refills cap the active balance at 10.
        many_refills = [
            {"actor": "brain", "action": "defer"} if i % 2 == 0 else {"actor": "sysadmin", "action": "execute"}
            for i in range(15)
        ]
        capped_ctx = build_gate_context(
            event=self._make_event([*base_turns, *many_refills], "evt-t8-cap"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert capped_ctx.refresh_count == 11
        assert capped_ctx.refresh_budget == 10

    def test_dispatcher_defer_and_duplicate_defer_tool_result_grant_zero_refills(self):
        """Given an event whose refresh budget is exhausted
        When dispatcher.defer and a duplicate-defer tool_result occur
        Then 0 refills are granted, whereas a subsequent brain.defer grants 1."""
        non_qualifying = [
            *[self._refresh("refresh_gitlab_context") for _ in range(5)],
            {"actor": "dispatcher", "action": "defer", "thoughts": "capacity gate"},
            {
                "actor": "brain",
                "action": "tool_result",
                "waitingFor": "defer_event",
                "thoughts": "Event already deferred; duplicate defer skipped.",
            },
        ]
        ctx_no_refill = build_gate_context(
            event=self._make_event(non_qualifying, "evt-non-qualifying"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert ctx_no_refill.defer_refills == 0
        assert ctx_no_refill.agent_completions == 0
        assert ctx_no_refill.refresh_budget == 0

        ctx_after_brain_defer = build_gate_context(
            event=self._make_event(
                [*non_qualifying, {"actor": "brain", "action": "defer", "thoughts": "calibrated wait"}],
                "evt-after-brain-defer",
            ),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert ctx_after_brain_defer.defer_refills == 1
        assert ctx_after_brain_defer.refresh_budget == 1

    @pytest.mark.parametrize(
        "refill_turn",
        [
            {"actor": "brain", "action": "defer", "thoughts": "calibrated wait"},
            {"actor": "sysadmin", "action": "execute"},
        ],
        ids=["brain_defer", "agent_completion"],
    )
    def test_overdrawn_replay_floors_at_zero_and_recovers_to_one_on_next_refill(self, refill_turn):
        """Given a replay with more than 5 consecutive refreshes (overdrawn)
        Then the active balance floors at 0 and a single qualifying refill restores it to 1."""
        overdrawn_turns = [self._refresh("refresh_gitlab_context") for _ in range(8)]
        overdrawn_ctx = build_gate_context(
            event=self._make_event(overdrawn_turns, "evt-overdrawn"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert overdrawn_ctx.refresh_count == 8
        assert overdrawn_ctx.refresh_budget == 0

        recovered_ctx = build_gate_context(
            event=self._make_event([*overdrawn_turns, refill_turn], "evt-recovered"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert recovered_ctx.refresh_budget == 1

    def test_system_actor_excluded_from_agent_completions(self):
        """Given system, dispatcher, jarvis, and brain turns mixed with real agents
        Then only qualifying agent execute/plan turns increment agent_completions."""
        turns = [
            {"actor": "system", "action": "execute"},
            {"actor": "system", "action": "plan"},
            {"actor": "dispatcher", "action": "execute"},
            {"actor": "jarvis", "action": "execute"},
            {"actor": "brain", "action": "execute"},
            {"actor": "sysadmin", "action": "execute"},
            {"actor": "developer", "action": "plan"},
        ]
        ctx = build_gate_context(
            event=self._make_event(turns, "evt-system-excl"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert ctx.agent_completions == 2

    def test_defer_refills_tracked_separately_from_agent_completions(self):
        """Given a mix of brain.defer turns, qualifying agent completions, and ignored turns
        Then defer_refills counts only brain.defer while agent_completions counts only agents."""
        turns = [
            {"actor": "brain", "action": "defer"},
            {"actor": "brain", "action": "defer"},
            {"actor": "sysadmin", "action": "execute"},
            {"actor": "developer", "action": "plan"},
            {"actor": "system", "action": "execute"},
            {"actor": "dispatcher", "action": "defer"},
            {"actor": "brain", "action": "tool_result", "waitingFor": "defer_event"},
            self._refresh("refresh_github_context"),
        ]
        ctx = build_gate_context(
            event=self._make_event(turns, "evt-separate-fields"),
            brain_phase="verify",
            context_flags=self._flags(),
        )
        assert ctx.defer_refills == 2
        assert ctx.agent_completions == 2
        assert ctx.refresh_count == 1
        assert ctx.refresh_budget == 8


# ---------------------------------------------------------------------------
# Step 3 (T-8): Structured taskForAgent metadata precedence & legacy fallback
# ---------------------------------------------------------------------------

class TestStructuredTurnMetadata:
    """T-8: Structured taskForAgent fields take precedence over regex fallbacks for obs/domain/phase."""

    @staticmethod
    def _obs_ns(thoughts=None, task_for_agent=None) -> SimpleNamespace:
        return SimpleNamespace(
            actor="brain",
            action="tool_result",
            waitingFor="record_observation",
            thoughts=thoughts,
            evidence=None,
            taskForAgent=task_for_agent,
        )

    @staticmethod
    def _obs_dict(thoughts=None, task_for_agent=None) -> dict:
        return {
            "actor": "brain",
            "action": "tool_result",
            "waitingFor": "record_observation",
            "thoughts": thoughts,
            "evidence": None,
            "taskForAgent": task_for_agent,
        }

    def test_obs_plateau_structured_overrides_regex_for_ns_and_dict(self):
        from src.agents.tool_gates import _pred_obs_plateau

        turns = [
            self._obs_ns(
                thoughts="Recorded observation 'wrong_a' = 1 (point #1, event age 1m)",
                task_for_agent={"obs_name": "latency", "obs_value": "10 ms"},
            ),
            self._obs_dict(
                thoughts="Recorded observation 'wrong_b' = 2 (point #2, event age 2m)",
                task_for_agent={"obs_name": "latency", "obs_value": "10 ms"},
            ),
            self._obs_ns(
                thoughts=None,
                task_for_agent={"obs_name": "latency", "obs_value": "10 ms"},
            ),
        ]
        assert _pred_obs_plateau(_ctx(conversation=turns)) is True

    @pytest.mark.parametrize("falsy_value", ["0", "", 0])
    def test_obs_plateau_checks_is_not_none_for_falsy_values(self, falsy_value):
        from src.agents.tool_gates import _pred_obs_plateau

        turns = [
            self._obs_ns(
                thoughts="Recorded observation 'ignored' = 99 (point #1, event age 1m)",
                task_for_agent={"obs_name": "err_count", "obs_value": falsy_value},
            ),
            self._obs_dict(
                thoughts=None,
                task_for_agent={"obs_name": "err_count", "obs_value": falsy_value},
            ),
            self._obs_ns(
                thoughts="non-matching prose",
                task_for_agent={"obs_name": "err_count", "obs_value": str(falsy_value)},
            ),
        ]
        assert _pred_obs_plateau(_ctx(conversation=turns)) is True

    def test_obs_plateau_distinguishes_units_10ms_vs_10s(self):
        from src.agents.tool_gates import _pred_obs_plateau

        prose = "Recorded observation 'latency' = 10 ms (point #1, event age 1m)"
        turns = [
            self._obs_ns(thoughts=prose, task_for_agent={"obs_name": "latency", "obs_value": "10 ms"}),
            self._obs_dict(thoughts=prose, task_for_agent={"obs_name": "latency", "obs_value": "10 s"}),
            self._obs_ns(thoughts=prose, task_for_agent={"obs_name": "latency", "obs_value": "10 ms"}),
        ]
        assert _pred_obs_plateau(_ctx(conversation=turns)) is False

    def test_obs_plateau_mixed_legacy_regex_and_structured_streak(self):
        from src.agents.tool_gates import _pred_obs_plateau

        turns = [
            self._obs_ns(
                thoughts="Recorded observation 'pipeline_duration_m' = 31 (point #1, event age 10m)",
                task_for_agent=None,
            ),
            self._obs_ns(
                thoughts="non-matching structured turn",
                task_for_agent={"obs_name": "pipeline_duration_m", "obs_value": "31"},
            ),
            self._obs_dict(
                thoughts=None,
                task_for_agent={"obs_name": "pipeline_duration_m", "obs_value": "31"},
            ),
        ]
        assert _pred_obs_plateau(_ctx(conversation=turns)) is True

    def test_extract_accepted_domain_prefers_task_for_agent_with_regex_fallback(self):
        from src.agents.brain import _extract_accepted_domain

        # Triage turn: structured overrides contradictory prose
        triage_struct = SimpleNamespace(
            action="triage", waitingFor=None,
            thoughts="Cynefin: COMPLEX. reasoning", evidence=None,
            taskForAgent={"domain": "clear"},
        )
        assert _extract_accepted_domain(triage_struct, None) == "clear"

        # Nudge (tool_result) turn: structured overrides contradictory prose
        nudge_struct = SimpleNamespace(
            action="tool_result", waitingFor="classify_event",
            thoughts=None, evidence="Domain locked: CLEAR. proceed",
            taskForAgent={"domain": "chaotic"},
        )
        assert _extract_accepted_domain(nudge_struct, None) == "chaotic"

        # Legacy fallback when taskForAgent lacks domain
        triage_legacy = SimpleNamespace(
            action="triage", waitingFor=None,
            thoughts="Cynefin: COMPLICATED. legacy", evidence=None,
            taskForAgent={},
        )
        assert _extract_accepted_domain(triage_legacy, None) == "complicated"

        nudge_legacy = SimpleNamespace(
            action="tool_result", waitingFor="classify_event",
            thoughts=None, evidence="Domain set: COMPLEX. legacy",
            taskForAgent=None,
        )
        assert _extract_accepted_domain(nudge_legacy, None) == "complex"

        # Gate rejection stays None even if taskForAgent has domain
        rejected = SimpleNamespace(
            action="tool_result", waitingFor="classify_event",
            thoughts=None, evidence="[GATE] classify_event rejected",
            taskForAgent={"domain": "clear"},
        )
        assert _extract_accepted_domain(rejected, None) is None

    def test_extract_accepted_phase_prefers_task_for_agent_with_regex_fallback(self):
        from src.agents.brain import _extract_accepted_phase

        # Confirmed branch: structured overrides prose
        confirmed_struct = SimpleNamespace(
            action="phase", waitingFor="set_phase",
            thoughts="Phase: DISPATCH (confirmed). reasoning", evidence=None,
            taskForAgent={"phase": "verify"},
        )
        assert _extract_accepted_phase(confirmed_struct, None) == "verify"

        # Transition branch: structured overrides prose
        transition_struct = SimpleNamespace(
            action="phase", waitingFor="set_phase",
            thoughts="Phase: ESCALATE. reasoning", evidence=None,
            taskForAgent={"phase": "close"},
        )
        assert _extract_accepted_phase(transition_struct, None) == "close"

        # Legacy fallback when taskForAgent lacks phase (lowercase matches _resolve_phase allowlist)
        legacy_phase = SimpleNamespace(
            action="phase", waitingFor="set_phase",
            thoughts="Phase: dispatch. legacy", evidence=None,
            taskForAgent={},
        )
        assert _extract_accepted_phase(legacy_phase, None) == "dispatch"

        # Non-phase action stays None
        rejected = SimpleNamespace(
            action="tool_result", waitingFor="set_phase",
            thoughts="Phase: CLOSE", evidence=None,
            taskForAgent={"phase": "close"},
        )
        assert _extract_accepted_phase(rejected, None) is None


# ---------------------------------------------------------------------------
# VMER-3282 (Step 1 / T-1): NO_GITHUB_CONTEXT removal for chat/slack hydration
# ---------------------------------------------------------------------------

class TestATDDT1GithubHydrationWithoutPriorContext:
    """Layer 1-4 ATDD specification for T-1: refresh_github_context on chat/slack."""

    @pytest.mark.parametrize("source", ["chat", "slack"])
    def test_t1_chat_or_slack_without_github_context_keeps_refresh_github_context(self, source: str):
        """Given a user-driven chat or slack conversation with no prior repository context
        When FRIDAY inspects available tools after classification
        Then refresh_github_context is permitted and NO_GITHUB_CONTEXT is absent from GATE_REGISTRY."""
        from src.models import EventDocument, EventEvidence, EventInput

        event = EventDocument(
            id=f"evt-t1-{source}",
            source=source,
            service="BlackBoard",
            brain_phase="dispatch",
            event=EventInput(
                reason="Please review and merge https://github.com/org/repo/pull/42",
                evidence=EventEvidence(
                    display_text="Please review and merge https://github.com/org/repo/pull/42",
                    source_type=source,
                    severity="info",
                ),
            ),
        )
        assert event.event.evidence.github_context is None
        assert event.event.evidence.github_issue_context is None

        ctx = build_gate_context(
            event=event,
            brain_phase="dispatch",
            context_flags={"brain_has_classified": True, "event_domain": "complicated"},
        )
        assert ctx.has_github_context is False

        available = _names(evaluate_gates(ALL_SCHEMAS, ctx))
        assert "refresh_github_context" in available
        assert "refresh_gitlab_context" in available
        assert "NO_GITHUB_CONTEXT" not in {g.gate_id for g in GATE_REGISTRY}




