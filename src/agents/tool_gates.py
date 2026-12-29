# src/agents/tool_gates.py
# @ai-rules:
# 1. [Constraint]: Pure evaluation logic -- no I/O, no async, no Redis, no LLM calls, no sibling imports.
# 2. [Pattern]: GATE_REGISTRY is the single source of truth for both stripping and diagnostics.
# 3. [Pattern]: mode="strip" removes listed tools; mode="allow" keeps ONLY listed tools.
# 4. [Gotcha]: Gate predicates are named functions (not lambdas) for per-gate unit testing.
# 5. [Gotcha]: evaluate_gates() returns list[dict], not set -- preserves tool schema dicts.
# 6. [Constraint]: context_flags is always a dict by the time it reaches GateContext
#    (build_gate_context normalizes None -> {}).
# 7. [Gotcha]: GateDefinition.hint is appended by diagnose_rejection(), not by _msg_* functions.
# 8. [Pattern]: 4 allow-mode gates: INTERMEDIATE, PRE_CLASSIFICATION, CHAOTIC, CASUAL.
# 9. [Pattern]: UNEVALUATED_CLOSE strips close_event when unevaluated jarvis.message or
#    user turns (message, approve, reject, select_option, write_in) exist. Prevents closing over unread interventions.
# 10. [Pattern]: get_intermediate_tools(ctx) (INTERMEDIATE_TOOLS + the dynamic recall_pruned_turns) and
#     is_defer_event_available() are exported so brain.py's empty-toolset fallback and post-gate
#     leak-detector reuse this module's policy instead of hand-duplicating literals that can drift.
#     brain.py must NOT import INTERMEDIATE_TOOLS directly: the static set omits recall_pruned_turns.
# 11. [Pattern]: evaluate_gates() enforces a structural WAIT_LOOP escape-valve
#     invariant AFTER the gate loop -- defer_event is force-restored if any
#     gate combination stripped it while 4+ epoch waits are recorded.
#     is_defer_event_available() mirrors this via _single_tool_survives_gates()
#     so the two functions cannot drift apart, regardless of which gate(s)
#     stripped defer_event (now or in the future).
# 12. [Pattern]: recall_pruned_turns is dynamically un-gated in allow-mode gates (INTERMEDIATE,
#     PRE_CLASSIFICATION, CHAOTIC, CASUAL) by ctx.has_pruned_or_decayed_turns. build_gate_context sets it
#     from, in order: (a) the caller-supplied flag -- brain.py derives it from the BUILT contents
#     (real prune notice or decay reference, incl. budget-only pruning), else (b) conversation_has_decayed_turns():
#     a turn before decay_cutoff_index(len(turns), decay_distance) with a decay-eligible payload > DECAY_MIN_CHARS.
#     A bare conversation length is NOT a signal (short/within-epoch turns have nothing to recall). The tri-state
#     default in GateContext.__post_init__ (decay_cutoff_index(len(conv)) > 0) only serves hand-built contexts;
#     an explicit False is always respected.
"""
Tool gate evaluation and rejection diagnostics.

Single source of truth for which tools are available in a given Brain state
and why a rejected tool was blocked. Extracted from brain.py inline gate logic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Literal, Sequence

if TYPE_CHECKING:
    from ..models import EventDocument

from src.utils.jarvis_ack import is_turn_jarvis_ack_or_wake
from src.utils.turn_decay import (  # noqa: F401 (re-exported)
    DECAY_MIN_CHARS,
    DEFAULT_TURN_DECAY_DISTANCE,
    decay_cutoff_index,
)

NON_AGENT_ACTORS: tuple[str, ...] = (
    "brain", "user", "aligner", "headhunter", "jarvis", "dispatcher", "system",
)
INFRA_DEFER_MARKER = "[infra]"
_MIN_REFILL_DEFER_SECONDS = 60
_DEFER_THOUGHTS_RE = re.compile(r"^Deferring event for (\d+)s:")


def _decay_payload_len(turn: object) -> int:
    """Chars of ``turn`` that evidence decay could replace (0 when the turn type never decays).

    Mirrors context_parts' decay branches: user/jarvis/dispatcher text is stripped, never decayed;
    brain tool_result decays ``evidence or thoughts``; other brain turns decay ``evidence``; agent
    turns decay ``evidence or result or thoughts``. recall_pruned_turns results are exempt (Brain keeps
    them raw so a recall can never ping-pong back into decay).
    """
    actor = getattr(turn, "actor", None)
    if actor in ("user", "jarvis", "dispatcher"):
        return 0
    if getattr(turn, "waitingFor", None) == "recall_pruned_turns":
        return 0
    evidence = getattr(turn, "evidence", None) or ""
    if actor == "brain":
        if getattr(turn, "action", None) == "tool_result":
            return len(evidence or getattr(turn, "thoughts", None) or "")
        return len(evidence)
    return len(evidence or getattr(turn, "result", None) or getattr(turn, "thoughts", None) or "")


def conversation_has_decayed_turns(
    conversation: list, decay_distance: int = DEFAULT_TURN_DECAY_DISTANCE,
) -> bool:
    """True when some turn before the decay cutoff is big enough to have decayed."""
    turns = conversation or []
    cutoff = decay_cutoff_index(len(turns), decay_distance)
    return any(_decay_payload_len(turn) > DECAY_MIN_CHARS for turn in turns[:cutoff])


@dataclass(frozen=True)
class GateContext:
    """All state needed for gate evaluation. Built once per LLM call."""
    brain_phase: str
    event_source: str
    context_flags: dict
    conversation: list
    is_defer_wake: bool
    iteration: int
    has_kargo_context: bool
    has_github_context: bool
    unread_notes: int
    refresh_budget: int = 0
    refresh_count: int = 0
    agent_completions: int = 0
    defer_refills: int = 0
    jarvis_already_waiting: bool = False
    jarvis_wait_count: int = 0
    has_dispatch_backpressure: bool = False
    has_pruned_or_decayed_turns: bool | None = None

    def __post_init__(self):
        if self.has_pruned_or_decayed_turns is None:
            object.__setattr__(
                self,
                "has_pruned_or_decayed_turns",
                decay_cutoff_index(len(self.conversation or [])) > 0,
            )


@dataclass(frozen=True)
class GateDefinition:
    """A single gate in the registry."""
    gate_id: str
    mode: Literal["strip", "allow"]
    predicate: Callable[[GateContext], bool]
    tools_affected: Callable[[GateContext], set[str]]
    message: Callable[[str, GateContext], str]
    hint: str | None = None


# ---------------------------------------------------------------------------
# Gate predicate functions (named for testability)
# ---------------------------------------------------------------------------

def _pred_defer_wake_iter0(ctx: GateContext) -> bool:
    if not (ctx.is_defer_wake and ctx.iteration == 0):
        return False
        
    for t in reversed(ctx.conversation):
        actor = t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        
        if actor == "brain" and action == "defer":
            break
            
        waiting_for = t.get("waitingFor") if isinstance(t, dict) else getattr(t, "waitingFor", None)
        if action == "tool_result" and waiting_for == "record_observation":
            return False
            
    return True


def _pred_intermediate(ctx: GateContext) -> bool:
    return bool(ctx.context_flags.get("is_intermediate"))


def _pred_idle_agent_wait(ctx: GateContext) -> bool:
    """True when wait_for_agent has nothing to wait on: no intermediate state AND no live agent task.

    ``has_active_agent_task`` is supplied by Brain (refreshed per batch FC so a select_agent earlier in the
    same batch is visible). It is also True while an agent that already posted a non-message turn is still
    running (is_intermediate=False in that window). An absent flag means "unknown" (hand-built contexts) and
    fails open -- handle_wait_for_agent still rejects a wait with no active agent.
    """
    flags = ctx.context_flags
    if flags.get("is_intermediate") or flags.get("has_active_agent_task"):
        return False
    return "has_active_agent_task" in flags


def _pred_phase_escalate(ctx: GateContext) -> bool:
    return ctx.brain_phase != "escalate"


def _pred_phase_notify(ctx: GateContext) -> bool:
    return ctx.brain_phase not in ("escalate", "close")


def _pred_phase_close(ctx: GateContext) -> bool:
    return ctx.brain_phase not in ("escalate", "close")


def _pred_phase_observation(ctx: GateContext) -> bool:
    return ctx.brain_phase == "close"


def _pred_phase_jira_comment(ctx: GateContext) -> bool:
    return ctx.brain_phase not in ("dispatch", "verify", "escalate", "close")


def _pred_no_kargo_context(ctx: GateContext) -> bool:
    return not ctx.has_kargo_context


def _pred_no_github_context(ctx: GateContext) -> bool:
    return not ctx.has_github_context


def _pred_phase_jira_fetch(ctx: GateContext) -> bool:
    return ctx.brain_phase not in ("triage", "dispatch", "verify")


def _pred_phase_incident_search(ctx: GateContext) -> bool:
    return ctx.brain_phase not in ("triage", "dispatch", "verify", "escalate")


def _pred_budget_exhausted(ctx: GateContext) -> bool:
    return ctx.refresh_budget <= 0


def _pred_pre_classification(ctx: GateContext) -> bool:
    return not ctx.context_flags.get("brain_has_classified", False)


def _pred_domain_clear(ctx: GateContext) -> bool:
    if not ctx.context_flags or not ctx.context_flags.get("brain_has_classified", False):
        return False
    return ctx.context_flags.get("event_domain", "complicated") == "clear"


def _pred_domain_complex(ctx: GateContext) -> bool:
    if not ctx.context_flags or not ctx.context_flags.get("brain_has_classified", False):
        return False
    if ctx.context_flags.get("event_domain", "complicated") != "complex":
        return False
    if ctx.brain_phase == "close":
        return False
    agent_rounds = sum(
        1 for t in ctx.conversation
        if t.actor not in NON_AGENT_ACTORS
    )
    return agent_rounds < 4


def _pred_domain_chaotic(ctx: GateContext) -> bool:
    if not ctx.context_flags or not ctx.context_flags.get("brain_has_classified", False):
        return False
    return ctx.context_flags.get("event_domain", "complicated") == "chaotic"


def _pred_domain_casual(ctx: GateContext) -> bool:
    if ctx.context_flags and ctx.context_flags.get("is_intermediate"):
        return False
    if not ctx.context_flags or not ctx.context_flags.get("brain_has_classified", False):
        return False
    if ctx.context_flags.get("event_domain", "complicated") != "casual":
        return False
    return ctx.event_source in ("chat", "slack")


def _pred_jarvis_response(ctx: GateContext) -> bool:
    """True when respond_to_jarvis should be STRIPPED (no unanswered jarvis message)."""
    has_unanswered = False
    if ctx.event_source == "jarvis" and not any(
        t.actor == "brain" and t.action == "respond_jarvis" for t in ctx.conversation
    ):
        has_unanswered = True
    else:
        for t in reversed(ctx.conversation):
            if t.actor == "jarvis" and t.action in ("message", "insight"):
                if is_turn_jarvis_ack_or_wake(t):
                    break
                has_unanswered = True
                break
            if t.actor == "brain" and t.action == "respond_jarvis":
                break
    return not has_unanswered


def _pred_jarvis_wait(ctx: GateContext) -> bool:
    """True when wait_for_jarvis should be STRIPPED."""
    if ctx.event_source != "jarvis":
        return True
    has_respond = any(
        t.actor == "brain" and t.action == "respond_jarvis" for t in ctx.conversation
    )
    if not has_respond:
        return True
    if ctx.jarvis_already_waiting:
        return True
    if ctx.jarvis_wait_count >= 3:
        return True
    return False


def _pred_inspect_event(ctx: GateContext) -> bool:
    return ctx.event_source not in ("jarvis", "chat", "slack")


def _pred_hold_watch(ctx: GateContext) -> bool:
    return not (ctx.event_source == "jarvis" and ctx.brain_phase == "close")


def _pred_post_sticky(ctx: GateContext) -> bool:
    return not (ctx.event_source == "jarvis" and ctx.brain_phase == "close")


def _pred_read_sticky(ctx: GateContext) -> bool:
    return ctx.unread_notes <= 0


def _pred_dispatch_defer(ctx: GateContext) -> bool:
    """True when defer_event should be STRIPPED in dispatch phase (no backpressure)."""
    if ctx.brain_phase != "dispatch":
        return False
    if ctx.context_flags.get("is_intermediate", False):
        return False
    return not ctx.has_dispatch_backpressure


def has_unevaluated_close_blocker(conversation: list) -> bool:
    """True if unevaluated jarvis.message or user turn (message, approve, reject, select_option, write_in) exists after last brain.phase/close.

    Shared by the UNEVALUATED_CLOSE gate (pre-LLM) and the handle_close_event
    pessimistic re-check (post-LLM). Handles both dict and object turns.
    """
    for t in reversed(conversation):
        actor = t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        status = t.get("status") if isinstance(t, dict) else getattr(t, "status", None)
        status_val = status.value if hasattr(status, "value") else status
        if actor == "brain":
            if action in ("close", "respond_jarvis", "response"):
                break
            if action == "phase":
                thoughts_str = str(t.get("thoughts") if isinstance(t, dict) else getattr(t, "thoughts", "") or "").upper()
                if thoughts_str.startswith("PHASE: CLOSE"):
                    break
        
        if actor == "jarvis" and action == "message" and is_turn_jarvis_ack_or_wake(t):
            continue

        if actor == "jarvis" and action == "message" and (not status_val or status_val in ("sent", "delivered")):
            return True
        if actor == "user" and action in ("message", "approve", "reject", "select_option", "write_in") and (not status_val or status_val in ("sent", "delivered")):
            return True
    return False


def count_agent_waits_in_dispatch_epoch(conversation: list) -> int:
    """Count brain.wait turns with waitingFor starting with "agent:" since the
    last brain.route turn (current dispatch epoch, NOT a lifetime total).

    Scans backward, stops at the most recent brain.route turn. If no route
    turn exists, counts all matching turns -- fail-soft default for malformed
    or legacy histories. Epoch-scoping prevents cross-agent false positives:
    3 waits for agent A, agent A succeeds, agent B dispatched (brain.route) ->
    count resets to 0 for agent B's waits.

    Shared by handle_wait_for_agent (nudge evidence) and _pred_wait_loop
    (emergency flange) -- single source of truth for epoch-scoped wait
    counting. Handles both dict and object turns, mirroring
    has_unevaluated_close_blocker above.
    """
    count = 0
    for t in reversed(conversation):
        actor = t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        waiting = t.get("waitingFor") if isinstance(t, dict) else getattr(t, "waitingFor", None)
        if actor == "brain" and action == "route":
            break
        if (
            actor == "brain" and action == "wait"
            and isinstance(waiting, str) and waiting.startswith("agent:")
        ):
            count += 1
    return count


def find_unreturned_routed_agents(conversation: Sequence[Any]) -> list[str]:
    """Return routed agent names that have not yet emitted a terminal/reply turn."""
    pending: list[str] = []
    for t in conversation:
        is_dict = isinstance(t, dict)
        actor = t.get("actor") if is_dict else getattr(t, "actor", None)
        action = t.get("action") if is_dict else getattr(t, "action", None)
        if actor == "brain" and action == "route":
            selected = t.get("selectedAgents") if is_dict else getattr(t, "selectedAgents", None)
            routed: list[str] = []
            if isinstance(selected, list):
                routed = [a for a in selected if isinstance(a, str) and a]
            if not routed:
                task_for = t.get("taskForAgent") if is_dict else getattr(t, "taskForAgent", None)
                if isinstance(task_for, dict):
                    agent = task_for.get("agent")
                    if isinstance(agent, str) and agent:
                        routed = [agent]
            for name in routed:
                if name not in pending:
                    pending.append(name)
        elif (
            actor not in NON_AGENT_ACTORS
            and action in ("execute", "plan", "error", "cancel", "question", "busy")
        ):
            if actor in pending:
                pending.remove(actor)
    return pending


def _pred_unevaluated_close(ctx: GateContext) -> bool:
    """Block close_event when unevaluated jarvis.message or user turns (message, approve, reject, select_option, write_in) exist.

    Scan stops at the close phase transition — messages before it triggered
    the close and are by definition addressed.
    """
    return has_unevaluated_close_blocker(ctx.conversation)


def _pred_silent_park(ctx: GateContext) -> bool:
    """Block wait_for_user if no brain.response exists after the last user turn (message, approve, reject, select_option, write_in).

    Only applies to chat/slack events. Prevents FRIDAY from silently parking
    without answering the user. Does NOT fire if there's no user message at all.
    """
    if ctx.event_source not in ("chat", "slack"):
        return False
    found_user_msg = False
    for t in reversed(ctx.conversation):
        actor = t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        if actor == "brain" and action == "response":
            return False
        if actor == "user" and action in ("message", "approve", "reject", "select_option", "write_in"):
            found_user_msg = True
            break
    return found_user_msg


_OBS_PLATEAU_RE = re.compile(r"Recorded observation '(.+?)' = (.+?) \(point #")
_OBS_PLATEAU_THRESHOLD = 3
# Emergency flange (#201): blocks the 5th wait_for_agent attempt after 4 are
# recorded in the current dispatch epoch. The gate evaluates the persisted
# conversation -- the current call has not been appended yet -- so a
# threshold of 4 means "4 waits already happened, block the next (5th) one".
_WAIT_LOOP_THRESHOLD = 4
_WAIT_LOOP_ESCAPE_TOOL = "defer_event"
_OBS_DECISION_TOOLS = frozenset({
    "defer_event", "close_event", "select_agent", "set_phase",
    "classify_event", "report_incident", "refresh_gitlab_context",
    "refresh_kargo_context", "refresh_github_context",
})


def _pred_obs_plateau(ctx: GateContext) -> bool:
    """True if the last N consecutive record_observation results are identical."""
    streak = 0
    last_key: tuple[str, str] | None = None
    for t in reversed(ctx.conversation):
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        waiting = t.get("waitingFor") if isinstance(t, dict) else getattr(t, "waitingFor", None)
        if action == "tool_result" and waiting == "record_observation":
            tfa = t.get("taskForAgent") if isinstance(t, dict) else getattr(t, "taskForAgent", None)
            if (
                isinstance(tfa, dict)
                and "obs_name" in tfa
                and "obs_value" in tfa
                and tfa["obs_name"] is not None
                and tfa["obs_value"] is not None
            ):
                key = (str(tfa["obs_name"]), str(tfa["obs_value"]))
            else:
                thoughts = t.get("thoughts") if isinstance(t, dict) else getattr(t, "thoughts", None)
                if not thoughts:
                    break
                m = _OBS_PLATEAU_RE.search(thoughts)
                if not m:
                    break
                key = (m.group(1), m.group(2))
            if last_key is None:
                last_key = key
            if key != last_key:
                break
            streak += 1
            if streak >= _OBS_PLATEAU_THRESHOLD:
                return True
        else:
            # Any non-matching turn resets the count and stops scanning -- a
            # tool_result for some OTHER tool (e.g. list_observations) must not
            # be silently skipped over, or two genuinely-separated observation
            # cycles would be miscounted as adjacent (codereview finding, R2/C6/C11).
            break
    return False


def _pred_wait_loop(ctx: GateContext) -> bool:
    """True when 4+ agent waits are recorded in the current dispatch epoch.

    Emergency flange, not the steering mechanism -- the railway (fixed
    counter, open defer_event track, embedded nudge) is the primary
    self-correction path. This gate only fires if the railway is ignored.
    """
    return count_agent_waits_in_dispatch_epoch(ctx.conversation) >= _WAIT_LOOP_THRESHOLD


def _pred_hard_strip_defer(ctx: GateContext) -> bool:
    """True when defer_event should be stripped for triage-phase or
    jarvis-sourced events.

    The WAIT_LOOP emergency-flange escape valve is enforced centrally by
    evaluate_gates() after the full gate pipeline runs (and mirrored by
    is_defer_event_available() via _single_tool_survives_gates()), so this
    predicate expresses only the base policy and no longer special-cases
    WAIT_LOOP itself.
    """
    return ctx.brain_phase == "triage" or ctx.event_source == "jarvis"


def _single_tool_survives_gates(
    tool_name: str,
    ctx: GateContext,
    *,
    exclude_gates: frozenset[str] = frozenset(),
) -> bool:
    """Whether `tool_name` would remain in evaluate_gates()'s output for this
    context -- an order-independent projection of the full gate pipeline
    onto one tool.

    A gate can only ever remove tool_name from the active set (strip mode:
    subtraction; allow mode: intersection), never re-add it, so whether
    tool_name survives the full sequential pipeline depends only on whether
    ANY firing gate excludes it -- not on gate order. This lets each gate's
    predicate be skipped entirely when tools_affected(ctx) shows it cannot
    possibly exclude tool_name, so callers with a minimal or partially
    populated GateContext never trip predicates that inspect unrelated
    fields (e.g. READ_STICKY's numeric comparison on ctx.unread_notes).
    """
    for gate in GATE_REGISTRY:
        if gate.gate_id in exclude_gates:
            continue
        affected = gate.tools_affected(ctx)
        excludes_if_fires = (
            tool_name not in affected if gate.mode == "allow" else tool_name in affected
        )
        if not excludes_if_fires:
            continue
        if gate.predicate(ctx):
            return False
    return True


def is_wait_for_user_admissible_after_response(ctx: GateContext) -> bool:
    """Whether wait_for_user survives all gates EXCEPT SILENT_PARK.

    Single source of truth for SILENT_PARK flush and re-admission guards:
    flushing a brain.response satisfies SILENT_PARK, while HARD_STRIP_WAIT_USER,
    INTERMEDIATE, DOMAIN_CHAOTIC, PRE_CLASSIFICATION, and all other gates in
    GATE_REGISTRY remain strictly enforced.
    """
    return _single_tool_survives_gates(
        "wait_for_user", ctx, exclude_gates=frozenset({"SILENT_PARK"}),
    )


def is_defer_event_available(ctx: GateContext) -> bool:
    """Whether defer_event would remain available after full gate evaluation.

    Single source of truth reused by brain.py's empty-toolset recovery
    fallback. Mirrors evaluate_gates()'s exact two-part rule for this one
    tool: per-gate exclusion via _single_tool_survives_gates(), then the
    same WAIT_LOOP escape-valve invariant evaluate_gates() applies
    post-loop -- so the two functions cannot silently diverge as gates are
    added to or changed in GATE_REGISTRY.
    """
    if _pred_wait_loop(ctx):
        return True
    return _single_tool_survives_gates(_WAIT_LOOP_ESCAPE_TOOL, ctx)


def _pred_hard_strip_wait_user(ctx: GateContext) -> bool:
    if ctx.event_source in ("chat", "slack"):
        return False
    if ctx.brain_phase == "triage":
        return True
    has_user_turn = any(
        (t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)) == "user"
        for t in ctx.conversation
    )
    return not has_user_turn


# ---------------------------------------------------------------------------
# Gate tools_affected functions (named for testability)
# ---------------------------------------------------------------------------

def _tools_defer_event(_ctx: GateContext) -> set[str]:
    return {"defer_event"}


# Single source of truth for the INTERMEDIATE allow-set -- brain.py imports
# this directly (empty-toolset fallback, post-gate leak-detector) instead of
# hand-duplicating the literal, so the three sites cannot drift apart.
INTERMEDIATE_TOOLS: frozenset[str] = frozenset({
    "reply_to_agent", "message_agent", "wait_for_agent", "respond_to_jarvis", "defer_event",
})


def get_intermediate_tools(ctx: GateContext) -> set[str]:
    """Return intermediate toolset, dynamically un-gating recall_pruned_turns if history was pruned/decayed."""
    return set(INTERMEDIATE_TOOLS) | ({"recall_pruned_turns"} if ctx.has_pruned_or_decayed_turns else set())


def _tools_intermediate(ctx: GateContext) -> set[str]:
    return get_intermediate_tools(ctx)


def _tools_escalate(_ctx: GateContext) -> set[str]:
    return {"report_incident"}


def _tools_notify(_ctx: GateContext) -> set[str]:
    return {"notify_user_slack"}


def _tools_close(_ctx: GateContext) -> set[str]:
    return {"close_event"}


def _tools_observation(_ctx: GateContext) -> set[str]:
    return {"record_observation", "list_observations", "take_note", "review_notes"}


def _tools_obs_plateau(_ctx: GateContext) -> set[str]:
    return {"record_observation"}


def _tools_wait_loop(_ctx: GateContext) -> set[str]:
    """Strips ONLY wait_for_agent -- defer_event is deliberately left alone.

    This is the entire point of the railway design: the emergency flange
    never removes the escape route (#201).
    """
    return {"wait_for_agent"}


def _tools_jira_comment(_ctx: GateContext) -> set[str]:
    return {"comment_jira_issue", "transition_jira_issue"}


def _tools_wait_for_agent(_ctx: GateContext) -> set[str]:
    return {"wait_for_agent"}


def _tools_kargo(_ctx: GateContext) -> set[str]:
    return {"refresh_kargo_context"}


def _tools_github(_ctx: GateContext) -> set[str]:
    return {"refresh_github_context"}


def _tools_jira_fetch(_ctx: GateContext) -> set[str]:
    return {"fetch_jira_issue"}


def _tools_incident_search(_ctx: GateContext) -> set[str]:
    return {"search_open_incidents"}


_BUDGETED_REFRESH_TOOLS: frozenset[str] = frozenset({
    "refresh_gitlab_context",
    "refresh_kargo_context",
    "refresh_github_context",
})


def _tools_budget(_ctx: GateContext) -> set[str]:
    return set(_BUDGETED_REFRESH_TOOLS)


# Canonical names for the CI/release tools -- single source of truth so gate
# literals can't drift from the real tool names (codereview finding, PR #207).
# ask_release_ai / google_web_search forward attacker-influenceable free text
# (ask_release_ai to a broad-access internal service; google_web_search injects
# unverified external content into context) -- unsafe before an event's source
# has been assessed as trusted, so they're granted only in DOMAIN_CASUAL, which
# already requires event_source in (chat, slack). greenwave's subject_identifier
# is unscoped to the triggering event (IDOR risk, handle_greenwave) and is not
# yet safe to grant from ANY allow-mode gate here -- PRE_CLASSIFICATION and
# DOMAIN_CHAOTIC both admit events regardless of source, and DOMAIN_CHAOTIC's
# tools_affected must stay unconditional (its predicate has no source check,
# unlike DOMAIN_CASUAL) so it can't safely carry a source-gated tool either.
_TOOL_ASK_RELEASE_AI = "ask_release_ai"
_TOOL_GOOGLE_WEB_SEARCH = "google_web_search"


def _tools_pre_classification(ctx: GateContext) -> set[str]:
    allowed = {"lookup_service", "lookup_journal", "consult_deep_memory",
               "classify_event", "set_phase"}
    if ctx.event_source in ("slack", "chat"):
        allowed.add("wait_for_user")
    if ctx.has_pruned_or_decayed_turns:
        allowed.add("recall_pruned_turns")
    return allowed


def _tools_domain_clear(_ctx: GateContext) -> set[str]:
    return {"create_plan"}


def _tools_domain_complex(_ctx: GateContext) -> set[str]:
    return {"close_event"}


def _tools_domain_chaotic(ctx: GateContext) -> set[str]:
    allowed = {
        "select_agent", "classify_event", "lookup_service", "lookup_journal",
        "notify_user_slack", "get_plan_progress", "report_incident", "set_phase",
        "wait_for_agent", "reply_to_agent", "message_agent",
        "respond_to_jarvis", "wait_for_jarvis", "defer_event",
    }
    if ctx.has_pruned_or_decayed_turns:
        allowed.add("recall_pruned_turns")
    return allowed


def _tools_domain_casual(ctx: GateContext) -> set[str]:
    tools = {
        "classify_event", "set_phase", "wait_for_user",
        "consult_deep_memory", "lookup_service", "lookup_journal",
        "respond_to_jarvis", "read_sticky_notes",
        "take_note", "review_notes",
        _TOOL_ASK_RELEASE_AI, _TOOL_GOOGLE_WEB_SEARCH,
    }
    if ctx.has_pruned_or_decayed_turns:
        tools.add("recall_pruned_turns")
    return tools


def _tools_jarvis_response(_ctx: GateContext) -> set[str]:
    return {"respond_to_jarvis"}


def _tools_jarvis_wait(_ctx: GateContext) -> set[str]:
    return {"wait_for_jarvis"}


def _tools_inspect_event(_ctx: GateContext) -> set[str]:
    return {"inspect_event"}


def _tools_hold_watch(_ctx: GateContext) -> set[str]:
    return {"hold_watch"}


def _tools_post_sticky(_ctx: GateContext) -> set[str]:
    return {"post_sticky_note"}


def _tools_read_sticky(_ctx: GateContext) -> set[str]:
    return {"read_sticky_notes"}


def _tools_wait_user(_ctx: GateContext) -> set[str]:
    return {"wait_for_user"}


# ---------------------------------------------------------------------------
# Gate message functions
# ---------------------------------------------------------------------------

def _msg_defer_wake_iter0(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: first wake cycle. Prerequisite: verify state before re-deferring."


def _msg_idle_agent_wait(tool: str, _ctx: GateContext) -> str:
    return (
        f"[GATE] {tool} unavailable. State: no agent task is running for this event. "
        "Prerequisite: dispatch an agent with select_agent first."
    )


def _msg_intermediate(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: agent is actively working. Constraint: communication tools only during active dispatch."


def _msg_phase_escalate(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is {ctx.brain_phase}. Prerequisite: escalate phase."


def _msg_phase_notify(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is {ctx.brain_phase}. Prerequisite: escalate or close phase."


def _msg_phase_close(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is {ctx.brain_phase}. Prerequisite: escalate or close phase."


def _msg_phase_observation(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is close. Constraint: observations not available after close."


def _msg_obs_plateau(tool: str, _ctx: GateContext) -> str:
    return (
        f"[GATE] {tool} blocked. Same observation recorded {_OBS_PLATEAU_THRESHOLD} times "
        "consecutively without a decision. You must use set_phase to transition to 'dispatch' or 'escalate'."
    )


def _msg_wait_loop(tool: str, ctx: GateContext) -> str:
    count = count_agent_waits_in_dispatch_epoch(ctx.conversation)
    return (
        f"[GATE] {tool} blocked. {count} waits in this dispatch epoch with no "
        f"agent completion. Defer with a calibrated timeout."
    )


def _msg_phase_jira_comment(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is {ctx.brain_phase}. Prerequisite: dispatch, verify, escalate, or close phase."


def _msg_no_kargo_context(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: event has no Kargo context. Constraint: only available for Kargo-related events."


def _msg_no_github_context(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: event has no GitHub context. Supply pr_url to hydrate context."


def _msg_phase_jira_fetch(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is {ctx.brain_phase}. Prerequisite: triage, dispatch, or verify phase."


def _msg_phase_incident_search(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase is {ctx.brain_phase}. Prerequisite: triage, dispatch, verify, or escalate phase."


def _msg_budget_exhausted(tool: str, ctx: GateContext) -> str:
    total_refills = ctx.agent_completions + ctx.defer_refills
    return (
        f"[GATE] {tool} unavailable. State: refresh budget exhausted "
        f"({ctx.refresh_count} used, {total_refills} refills). "
        f"Constraint: budget replenishes after agent completion or deferral turns."
    )


def _msg_pre_classification(tool: str, _ctx: GateContext) -> str:
    return (
        f"[GATE] {tool} unavailable. State: domain not yet classified. "
        f"Prerequisite: classification."
    )


def _msg_domain_clear(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: domain is CLEAR. Constraint: CLEAR domain acts directly."


def _msg_domain_complex(tool: str, ctx: GateContext) -> str:
    agent_rounds = sum(
        1 for t in ctx.conversation
        if t.actor not in NON_AGENT_ACTORS
    )
    return (
        f"[GATE] {tool} unavailable. State: domain is COMPLEX, {agent_rounds} agent rounds completed. "
        f"Prerequisite: 4+ agent rounds."
    )


def _msg_domain_chaotic(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: domain is CHAOTIC. Constraint: only act-first tools available."


def _msg_domain_casual(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: domain is CASUAL. Constraint: conversational tools only. Reclassify to access operational tools."


def _msg_jarvis_response(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: no pending JARVIS message in conversation."


def _msg_jarvis_wait(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: wait_for_jarvis prerequisites not met."


def _msg_inspect_event(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: source is {ctx.event_source}. Prerequisite: jarvis, chat, or slack source."


def _msg_hold_watch(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: source={ctx.event_source}, phase={ctx.brain_phase}. Prerequisite: jarvis source + close phase."


def _msg_post_sticky(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: source={ctx.event_source}, phase={ctx.brain_phase}. Prerequisite: jarvis source + close phase."


def _msg_read_sticky(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: no unread sticky notes."


def _tools_unevaluated_close(_ctx: GateContext) -> set[str]:
    return {"close_event"}


def _tools_silent_park(_ctx: GateContext) -> set[str]:
    return {"wait_for_user"}


def _msg_silent_park(tool: str, _ctx: GateContext) -> str:
    return (
        f"[GATE] {tool} blocked. No visible response generated since the last user message. "
        "Generate a text response to the user before parking."
    )


def _msg_unevaluated_close(tool: str, _ctx: GateContext) -> str:
    return f"[GATE] {tool} blocked. Unevaluated jarvis or user message exists. Read and address the message before closing."


def _msg_hard_strip_defer(tool: str, ctx: GateContext) -> str:
    return f"[GATE] {tool} unavailable. State: phase={ctx.brain_phase}, source={ctx.event_source}. Constraint: not available in triage or jarvis events."


def _msg_hard_strip_wait_user(tool: str, ctx: GateContext) -> str:
    return (
        f"[GATE] {tool} unavailable. State: phase={ctx.brain_phase}, source={ctx.event_source}. "
        f"Constraint: only available for chat/slack events, or past triage when a user turn exists."
    )


# ---------------------------------------------------------------------------
# GATE_REGISTRY: ordered list of all gates (precedence order)
# ---------------------------------------------------------------------------

GATE_REGISTRY: list[GateDefinition] = [
    GateDefinition(
        gate_id="IDLE_AGENT_WAIT",
        mode="strip",
        predicate=_pred_idle_agent_wait,
        tools_affected=_tools_wait_for_agent,
        message=_msg_idle_agent_wait,
    ),

    GateDefinition(
        gate_id="DEFER_WAKE_ITER0",
        mode="strip",
        predicate=_pred_defer_wake_iter0,
        tools_affected=_tools_defer_event,
        message=_msg_defer_wake_iter0,
    ),
    GateDefinition(
        gate_id="DISPATCH_DEFER_GATE",
        mode="strip",
        predicate=_pred_dispatch_defer,
        tools_affected=_tools_defer_event,
        message=lambda tool, _ctx: f"[GATE] {tool} blocked. Cannot defer in dispatch phase unless dispatcher reports backpressure.",
    ),
    GateDefinition(
        gate_id="INTERMEDIATE",
        mode="allow",
        predicate=_pred_intermediate,
        tools_affected=_tools_intermediate,
        message=_msg_intermediate,
    ),
    GateDefinition(
        gate_id="PHASE_ESCALATE",
        mode="strip",
        predicate=_pred_phase_escalate,
        tools_affected=_tools_escalate,
        message=_msg_phase_escalate,
    ),
    GateDefinition(
        gate_id="PHASE_NOTIFY",
        mode="strip",
        predicate=_pred_phase_notify,
        tools_affected=_tools_notify,
        message=_msg_phase_notify,
    ),
    GateDefinition(
        gate_id="PHASE_CLOSE",
        mode="strip",
        predicate=_pred_phase_close,
        tools_affected=_tools_close,
        message=_msg_phase_close,
    ),
    GateDefinition(
        gate_id="PHASE_OBSERVATION",
        mode="strip",
        predicate=_pred_phase_observation,
        tools_affected=_tools_observation,
        message=_msg_phase_observation,
    ),
    GateDefinition(
        gate_id="OBS_PLATEAU",
        mode="strip",
        predicate=_pred_obs_plateau,
        tools_affected=_tools_obs_plateau,
        message=_msg_obs_plateau,
        hint="record a different metric, or transition to a decision tool.",
    ),
    GateDefinition(
        gate_id="WAIT_LOOP",
        mode="strip",
        predicate=_pred_wait_loop,
        tools_affected=_tools_wait_loop,
        message=_msg_wait_loop,
        hint="defer_event remains available -- use it to free this event slot.",
    ),
    GateDefinition(
        gate_id="PHASE_JIRA_COMMENT",
        mode="strip",
        predicate=_pred_phase_jira_comment,
        tools_affected=_tools_jira_comment,
        message=_msg_phase_jira_comment,
    ),
    GateDefinition(
        gate_id="NO_KARGO_CONTEXT",
        mode="strip",
        predicate=_pred_no_kargo_context,
        tools_affected=_tools_kargo,
        message=_msg_no_kargo_context,
        hint="agent-based exploration can discover Kargo stage and freight state.",
    ),
    GateDefinition(
        gate_id="NO_GITHUB_CONTEXT",
        mode="strip",
        predicate=_pred_no_github_context,
        tools_affected=_tools_github,
        message=_msg_no_github_context,
        hint="supply pr_url parameter to hydrate GitHub context on any event.",
    ),
    GateDefinition(
        gate_id="PHASE_JIRA_FETCH",
        mode="strip",
        predicate=_pred_phase_jira_fetch,
        tools_affected=_tools_jira_fetch,
        message=_msg_phase_jira_fetch,
        hint="available in triage, dispatch, and verify states.",
    ),
    GateDefinition(
        gate_id="PHASE_INCIDENT_SEARCH",
        mode="strip",
        predicate=_pred_phase_incident_search,
        tools_affected=_tools_incident_search,
        message=_msg_phase_incident_search,
        hint="available in triage, dispatch, verify, and escalate states.",
    ),
    GateDefinition(
        gate_id="BUDGET_EXHAUSTED",
        mode="strip",
        predicate=_pred_budget_exhausted,
        tools_affected=_tools_budget,
        message=_msg_budget_exhausted,
        hint="budget replenishes when agent completion or deferral turns are present.",
    ),
    GateDefinition(
        gate_id="UNEVALUATED_CLOSE",
        mode="strip",
        predicate=_pred_unevaluated_close,
        tools_affected=_tools_unevaluated_close,
        message=_msg_unevaluated_close,
        hint="address the pending jarvis or user message, then close.",
    ),
    GateDefinition(
        gate_id="SILENT_PARK",
        mode="strip",
        predicate=_pred_silent_park,
        tools_affected=_tools_silent_park,
        message=_msg_silent_park,
        hint="respond to the user first, then park.",
    ),
    GateDefinition(
        gate_id="PRE_CLASSIFICATION",
        mode="allow",
        predicate=_pred_pre_classification,
        tools_affected=_tools_pre_classification,
        message=_msg_pre_classification,
        hint="lookups and classification are available in current state.",
    ),
    GateDefinition(
        gate_id="DOMAIN_CLEAR",
        mode="strip",
        predicate=_pred_domain_clear,
        tools_affected=_tools_domain_clear,
        message=_msg_domain_clear,
    ),
    GateDefinition(
        gate_id="DOMAIN_COMPLEX",
        mode="strip",
        predicate=_pred_domain_complex,
        tools_affected=_tools_domain_complex,
        message=_msg_domain_complex,
        hint="additional agent rounds build the evidence base needed for closure.",
    ),
    GateDefinition(
        gate_id="DOMAIN_CHAOTIC",
        mode="allow",
        predicate=_pred_domain_chaotic,
        tools_affected=_tools_domain_chaotic,
        message=_msg_domain_chaotic,
    ),
    GateDefinition(
        gate_id="DOMAIN_CASUAL",
        mode="allow",
        predicate=_pred_domain_casual,
        tools_affected=_tools_domain_casual,
        message=_msg_domain_casual,
        hint="reclassify to complicated or clear to unlock full capabilities.",
    ),
    GateDefinition(
        gate_id="JARVIS_RESPONSE",
        mode="strip",
        predicate=_pred_jarvis_response,
        tools_affected=_tools_jarvis_response,
        message=_msg_jarvis_response,
    ),
    GateDefinition(
        gate_id="JARVIS_WAIT",
        mode="strip",
        predicate=_pred_jarvis_wait,
        tools_affected=_tools_jarvis_wait,
        message=_msg_jarvis_wait,
    ),
    GateDefinition(
        gate_id="INSPECT_EVENT",
        mode="strip",
        predicate=_pred_inspect_event,
        tools_affected=_tools_inspect_event,
        message=_msg_inspect_event,
    ),
    GateDefinition(
        gate_id="HOLD_WATCH",
        mode="strip",
        predicate=_pred_hold_watch,
        tools_affected=_tools_hold_watch,
        message=_msg_hold_watch,
    ),
    GateDefinition(
        gate_id="POST_STICKY",
        mode="strip",
        predicate=_pred_post_sticky,
        tools_affected=_tools_post_sticky,
        message=_msg_post_sticky,
    ),
    GateDefinition(
        gate_id="READ_STICKY",
        mode="strip",
        predicate=_pred_read_sticky,
        tools_affected=_tools_read_sticky,
        message=_msg_read_sticky,
    ),
    GateDefinition(
        gate_id="HARD_STRIP_DEFER",
        mode="strip",
        predicate=_pred_hard_strip_defer,
        tools_affected=_tools_defer_event,
        message=_msg_hard_strip_defer,
    ),
    GateDefinition(
        gate_id="HARD_STRIP_WAIT_USER",
        mode="strip",
        predicate=_pred_hard_strip_wait_user,
        tools_affected=_tools_wait_user,
        message=_msg_hard_strip_wait_user,
    ),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def evaluate_gates(
    all_tools: list[dict],
    ctx: GateContext,
) -> list[dict]:
    """Apply all gates in precedence order, return filtered active_tools list.

    Replaces the inline stripping logic formerly in brain.py L886-1041.

    After the gate loop, enforces the WAIT_LOOP emergency-flange invariant:
    once 4+ epoch waits are recorded, defer_event must survive as the escape
    valve regardless of which gate(s) stripped it -- HARD_STRIP_DEFER,
    DEFER_WAKE_ITER0, an allow-mode gate whose allow-set omits it (e.g.
    PRE_CLASSIFICATION, DOMAIN_CASUAL), or any future gate. A full
    communication lockout is a worse outcome than an out-of-policy defer in
    this narrow emergency case. Only restores defer_event if it was a
    legitimate candidate tool in the input schema to begin with.
    """
    candidate_names: set[str] = {t["name"] for t in all_tools}
    active_names: set[str] = set(candidate_names)

    for gate in GATE_REGISTRY:
        if not gate.predicate(ctx):
            continue

        affected = gate.tools_affected(ctx)

        if gate.mode == "allow":
            active_names &= affected
        else:
            active_names -= affected

    if (
        _WAIT_LOOP_ESCAPE_TOOL in candidate_names
        and _WAIT_LOOP_ESCAPE_TOOL not in active_names
        and _pred_wait_loop(ctx)
    ):
        active_names.add(_WAIT_LOOP_ESCAPE_TOOL)

    return [t for t in all_tools if t["name"] in active_names]


def diagnose_rejection(
    tool_name: str,
    ctx: GateContext,
) -> str:
    """Return a [GATE] diagnostic for the first gate that would block tool_name.

    Iterates the same GATE_REGISTRY in precedence order. First match wins.
    """
    for gate in GATE_REGISTRY:
        if not gate.predicate(ctx):
            continue

        affected = gate.tools_affected(ctx)

        if gate.mode == "allow":
            if tool_name not in affected:
                msg = gate.message(tool_name, ctx)
                if gate.hint:
                    msg += f" Hint: {gate.hint}"
                return msg
        else:
            if tool_name in affected:
                msg = gate.message(tool_name, ctx)
                if gate.hint:
                    msg += f" Hint: {gate.hint}"
                return msg

    return f"[UNKNOWN GATE] {tool_name} stripped by undocumented runtime condition."


def build_gate_context(
    event: "EventDocument",
    brain_phase: str,
    context_flags: dict | None,
    is_defer_wake: bool = False,
    iteration: int = 0,
    jarvis_already_waiting: bool = False,
    jarvis_wait_count: int = 0,
    has_pruned_or_decayed_turns: bool | None = None,
) -> GateContext:
    """Construct GateContext from event + Brain runtime state.

    Defensive: context_flags defaults to {} if None.
    Computes budget state from conversation history.
    has_pruned_or_decayed_turns: authoritative flag derived from the built contents (Brain); when None it
    is estimated from the conversation via conversation_has_decayed_turns().
    """
    flags = context_flags or {}
    conversation = event.conversation or []

    has_kargo = bool(
        event.event
        and event.event.evidence
        and hasattr(event.event.evidence, "kargo_context")
        and event.event.evidence.kargo_context
    )
    has_github = bool(
        event.event
        and event.event.evidence
        and (
            getattr(event.event.evidence, "github_context", None)
            or getattr(event.event.evidence, "github_issue_context", None)
        )
    )
    unread = getattr(event, "unread_notes", 0) or 0

    # Budget computation (sequential active token bucket for refresh tools)
    budget = 5
    refresh_count = 0
    agent_completions = 0
    defer_refills = 0
    for t in conversation:
        if t.actor == "brain" and t.waitingFor in _BUDGETED_REFRESH_TOOLS:
            refresh_count += 1
            budget = max(0, budget - 1)
        elif (
            t.actor not in NON_AGENT_ACTORS
            and t.action in ("execute", "plan")
        ):
            agent_completions += 1
            budget = min(budget + 1, 10)
        elif t.actor == "brain" and t.action == "defer":
            thoughts = t.thoughts or ""
            if INFRA_DEFER_MARKER not in thoughts:
                match = _DEFER_THOUGHTS_RE.match(thoughts)
                if match is None or int(match.group(1)) >= _MIN_REFILL_DEFER_SECONDS:
                    defer_refills += 1
                    budget = min(budget + 1, 10)

    has_pruned = (
        conversation_has_decayed_turns(conversation)
        if has_pruned_or_decayed_turns is None
        else bool(has_pruned_or_decayed_turns)
    )

    return GateContext(
        brain_phase=brain_phase,
        event_source=event.source,
        context_flags=flags,
        conversation=conversation,
        is_defer_wake=is_defer_wake,
        iteration=iteration,
        has_kargo_context=has_kargo,
        has_github_context=has_github,
        unread_notes=unread,
        refresh_budget=budget,
        refresh_count=refresh_count,
        agent_completions=agent_completions,
        defer_refills=defer_refills,
        jarvis_already_waiting=jarvis_already_waiting,
        jarvis_wait_count=jarvis_wait_count,
        has_dispatch_backpressure=flags.get("has_dispatch_backpressure", False),
        has_pruned_or_decayed_turns=has_pruned,
    )
