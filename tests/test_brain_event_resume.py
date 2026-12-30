# BlackBoard/tests/test_brain_event_resume.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD executable specification for brain-event-level-resume (T-1..T-9, T-11).
# 2. [Constraint]: Zero live Redis/WS/Tekton/Slack/LLM calls; uses FakeRedis, AsyncMock/MagicMock, and subprocess helm template.
# 3. [Gotcha]: Always clean up monkeypatch/iam_runtime/signal handlers in teardown so no global state leaks across tests.
"""4-Layer ATDD executable specifications for Brain event-level resume across restarts."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import signal
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
import yaml
from redis.exceptions import RedisError

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.brain import (
    Brain,
    _NON_IDEMPOTENT_TOOLS,
    _build_event_state_tail_block,
    _find_unanswered_user_park,
)
from src.agents.context_parts import turn_to_parts
from src.agents.dispatch import RETRYABLE_SENTINEL, consume_wake_task, dispatch_to_agent
from src.agents.handlers_integration import jenkins_retrigger_cooldown_key
from src.agents.handlers_state import handle_wait_for_agent
from src.agents.llm.claude_client import ClaudeAdapter
from src.agents.llm_error_classifier import TRANSIENT_ERROR_TAG
from src.agents.pod_poison import DispatchMeta
from src.agents.task_bridge import TaskBridge
from src.channels.slack import SlackChannel, _INTERNAL_TURNS
from src.iam import runtime as iam_runtime
from src.iam.ports_task_token import TaskTokenClaims, TaskTokenPort
from src.models import (
    ConversationTurn,
    EventDocument,
    EventEvidence,
    EventInput,
    EventStatus,
    MessageStatus,
)
from src.state.blackboard import BlackboardState

REPO_ROOT = Path(__file__).resolve().parent.parent

EXPECTED_NON_IDEMPOTENT_TOOLS = frozenset({
    "select_agent",
    "ask_agent_for_state",
    "defer_event",
    "report_incident",
    "comment_jira_issue",
    "transition_jira_issue",
    "attach_jira_file",
    "notify_user_slack",
    "retrigger_jenkins_build",
    "request_user_approval",
    "message_agent",
    "reply_to_agent",
    "post_sticky_note",
    "close_event",
})


def _expected_resume_prompt(next_attempt: int, max_resumes: int) -> str:
    return (
        f"Brain restarted while this event was active (resume {next_attempt}/{max_resumes}). "
        "Inspect current event history, linked PR/Jira/Slack state, and any pending agent work "
        "BEFORE acting. Do NOT blindly retry mutating actions (comments, attachments, transitions, "
        "notifications, rebuilds, closes, or agent dispatches) that may have already executed "
        "before the restart."
    )


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------


def _make_event(
    eid: str,
    *,
    source: str = "headhunter",
    status: EventStatus = EventStatus.ACTIVE,
    service: str = "darwin-svc",
    turns: list[ConversationTurn] | None = None,
    queued_at: float | None = None,
    processing_started_at: float | None = None,
    last_dispatched_at: float | None = None,
    unread_notes: int = 0,
) -> EventDocument:
    now = time.time()
    evidence = EventEvidence(
        display_text="Test evidence",
        source_type=source,
        severity="info",
    )
    default_turns = [
        ConversationTurn(
            turn=1,
            actor="headhunter" if source == "headhunter" else "user",
            action="investigate" if source == "headhunter" else "message",
            thoughts="Initial work",
            timestamp=now - 60,
            status=MessageStatus.EVALUATED,
        ),
        ConversationTurn(
            turn=2,
            actor="brain",
            action="triage",
            thoughts="Triaged event",
            timestamp=now - 30,
            status=MessageStatus.EVALUATED,
        ),
    ]
    ev = EventDocument(
        id=eid,
        source=source,  # type: ignore[arg-type]
        status=status,
        service=service,
        event=EventInput(reason=f"reason for {eid}", evidence=evidence),
        conversation=default_turns if turns is None else turns,
        queued_at=now - 120 if queued_at is None else queued_at,
        unread_notes=unread_notes,
    )
    if processing_started_at is not None:
        ev.processing_started_at = processing_started_at  # type: ignore[attr-defined]
    if last_dispatched_at is not None:
        ev.last_dispatched_at = last_dispatched_at  # type: ignore[attr-defined]
    return ev


class BrainLifecycleDriver:
    """Protocol driver bridging FakeRedis, BlackboardState, SessionStore, TokenAdapter, and Brain."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.bb = BlackboardState(self.redis)
        self.session_store = AgentSessionStore(self.redis)
        self.tok_adapter = TaskTokenRedisAdapter(self.redis)
        self.call_order: list[str] = []
        self.broadcasts: list[dict] = []
        self.hh_feedback_calls: list[str] = []
        self.mock_hh = MagicMock()
        self.mock_hh.process_event_feedback = AsyncMock(side_effect=self._record_hh_feedback)

    async def _record_hh_feedback(self, eid: str) -> None:
        self.hh_feedback_calls.append(eid)

    async def seed_event(
        self,
        event: EventDocument,
        *,
        in_active_set: bool = True,
        with_session: bool = False,
        with_tokens: bool = False,
    ) -> tuple[str | None, str | None]:
        await self.redis.set(f"{self.bb.EVENT_PREFIX}{event.id}", json.dumps(event.model_dump()))
        if in_active_set:
            await self.redis.sadd(self.bb.EVENT_ACTIVE, event.id)
        if with_session:
            await self.session_store.put(event.id, "developer", f"sess-{event.id}", mode="implement")
        task_tok = rec_tok = None
        if with_tokens:
            claims = TaskTokenClaims(
                task_id=f"task-{event.id}",
                event_id=event.id,
                role="developer",
                workspace_scope="global",
                team_id=None,
                created_by_email=None,
                expires_at=time.time() + 3600,
            )
            task_tok = await self.tok_adapter.mint(claims)
            rec_tok = await self.tok_adapter.mint_reconnect("dev-pod-1", event.id, "developer")
        return task_tok, rec_tok

    def make_brain(self, *, install_token_port: bool = True) -> Brain:
        if install_token_port:
            iam_runtime.set_task_token_port(self.tok_adapter)
        brain = Brain(blackboard=self.bb, agents={"_headhunter": self.mock_hh})

        async def _capture_broadcast(msg: dict) -> None:
            self.broadcasts.append(dict(msg))

        brain._broadcast = AsyncMock(side_effect=_capture_broadcast)  # type: ignore[method-assign]
        return brain

    def spy_write_before_requeue(self) -> None:
        orig_append = self.bb.append_turn
        orig_pipeline = self.redis.pipeline

        async def _spy_append(eid: str, turn: ConversationTurn):
            if turn.actor == "system" and turn.action == "restart_resume":
                self.call_order.append(f"append_turn:{eid}")
            return await orig_append(eid, turn)

        def _spy_pipeline(*args, **kwargs):
            pipe = orig_pipeline(*args, **kwargs)
            orig_lpush = pipe.lpush

            def _spy_lpush(key, *values):
                if key == self.bb.EVENT_QUEUE:
                    for v in values:
                        self.call_order.append(f"requeue:{v}")
                return orig_lpush(key, *values)

            pipe.lpush = _spy_lpush
            return pipe

        self.bb.append_turn = _spy_append  # type: ignore[method-assign]
        self.redis.pipeline = _spy_pipeline  # type: ignore[method-assign]

    async def queue_items(self) -> list[str]:
        return list(await self.redis.lrange(self.bb.EVENT_QUEUE, 0, -1))

    async def close(self) -> None:
        iam_runtime.reset_iam_runtime()
        await self.redis.aclose()


class TaskTokenDriver:
    """Protocol driver for TaskTokenRedisAdapter revocation contracts."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.adapter = TaskTokenRedisAdapter(self.redis)

    async def mint_pair(self, eid: str, *, task_id: str = "t-1", agent_id: str = "dev-1") -> tuple[str, str]:
        claims = TaskTokenClaims(
            task_id=task_id,
            event_id=eid,
            role="developer",
            workspace_scope="global",
            team_id=None,
            created_by_email=None,
            expires_at=time.time() + 3600,
        )
        task_tok = await self.adapter.mint(claims)
        rec_tok = await self.adapter.mint_reconnect(agent_id, eid, "developer")
        return task_tok, rec_tok

    async def close(self) -> None:
        await self.redis.aclose()


class HelmTemplateDriver:
    """Protocol driver rendering templates/deployment.yaml via helm template subprocess."""

    def render_deployment_env(self, set_args: list[str] | None = None) -> dict[str, str]:
        cmd = [
            "helm",
            "template",
            "test-release",
            "helm",
            "-s",
            "templates/deployment.yaml",
        ]
        for item in set_args or []:
            cmd.extend(["--set", item])
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"helm template failed:\n{proc.stderr}"
        docs = [d for d in yaml.safe_load_all(proc.stdout) if isinstance(d, dict)]
        deploy = next((d for d in docs if d.get("kind") == "Deployment"), None)
        assert deploy is not None, "Deployment manifest not rendered"
        containers = deploy["spec"]["template"]["spec"]["containers"]
        brain_c = containers[0]
        return {
            entry["name"]: str(entry["value"])
            for entry in brain_c.get("env", [])
            if "value" in entry
        }

    def render_deployment_pod_spec(self, release: str = "darwin") -> dict[str, Any]:
        cmd = ["helm", "template", release, "helm"]
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"helm template failed:\n{proc.stderr}"
        docs = [d for d in yaml.safe_load_all(proc.stdout) if isinstance(d, dict)]
        deploy = next((d for d in docs if d.get("kind") == "Deployment"), None)
        assert deploy is not None, "Deployment manifest not rendered"
        return deploy["spec"]["template"]["spec"]


# ---------------------------------------------------------------------------
# Layer 2: Domain DSL Helpers
# ---------------------------------------------------------------------------


def _make_resume_turn(turn_num: int = 3, *, attempt: int = 1, max_resumes: int = 2, ts: float | None = None) -> ConversationTurn:
    return ConversationTurn(
        turn=turn_num,
        actor="system",
        action="restart_resume",
        thoughts=_expected_resume_prompt(attempt, max_resumes),
        timestamp=time.time() if ts is None else ts,
        status=MessageStatus.EVALUATED,
    )


def _configure_resume_env(monkeypatch, *, enabled: str | None = "true", max_resumes: str = "2", max_age: str = "3600") -> None:
    if enabled is None:
        monkeypatch.delenv("BRAIN_RESUME_ON_RESTART", raising=False)
    else:
        monkeypatch.setenv("BRAIN_RESUME_ON_RESTART", enabled)
    monkeypatch.setenv("BRAIN_MAX_RESTART_RESUMES", max_resumes)
    monkeypatch.setenv("BRAIN_RESUME_MAX_AGE_SEC", max_age)


def _make_minimal_slack_channel(redis: Any = None, *, ttl: Any = 1209600) -> SlackChannel:
    """Create a bare SlackChannel.__new__() test double matching existing Slack tests."""
    sc = SlackChannel.__new__(SlackChannel)
    sc._app = MagicMock()
    sc._app.client = AsyncMock()
    sc._access_gate = None
    sc._blackboard = MagicMock()
    sc._blackboard.redis = redis
    sc._blackboard.SLACK_MAPPING_TTL = ttl
    sc._blackboard.get_event = AsyncMock(return_value=None)
    sc._blackboard.delete_slack_mapping = AsyncMock()
    sc._thinking_msg = {}
    sc._quiet_events = set()
    sc._dm_context = {}
    sc._progress_ts = {}
    sc._progress_last_phrase = {}
    sc._progress_failed = set()
    sc._progress_locks = {}
    sc._progress_enabled = False
    sc._ensure_dm_context = AsyncMock(return_value=False)  # type: ignore[method-assign]
    sc._handle_legacy_turn = AsyncMock()  # type: ignore[method-assign]
    sc._handle_legacy_thinking = AsyncMock()  # type: ignore[method-assign]
    sc._cleanup_progress_bubble = AsyncMock()  # type: ignore[method-assign]
    sc._post_to_thread = AsyncMock()  # type: ignore[method-assign]
    sc._safe_react = AsyncMock()  # type: ignore[method-assign]
    return sc


def _make_contents_brain() -> SimpleNamespace:
    bb = AsyncMock()
    bb.get_service.return_value = None
    bb.get_active_events.return_value = []
    bb.get_event.return_value = None
    bb.get_recent_closed_for_service.return_value = []
    return SimpleNamespace(
        blackboard=bb,
        _get_journal_cached=AsyncMock(return_value=[]),
        _skill_loader=None,
        _turn_to_parts=Brain._turn_to_parts,
        _compress_contents=Brain._compress_contents,
        _extract_model_parts=Brain._extract_model_parts,
        _build_function_response=Brain._build_function_response,
        _estimate_msg_tokens=Brain._estimate_msg_tokens,
        _close_unanswered_fc=Brain._close_unanswered_fc,
    )


def _base_context_flags(event: EventDocument) -> dict[str, Any]:
    return {
        "turn_count": len(event.conversation),
        "source": event.source,
        "service": event.service,
        "is_waiting": False,
        "has_agent_result": False,
        "last_is_user": False,
        "has_related": False,
        "has_recent_closed": False,
        "has_graph_edges": False,
        "has_aligner_turns": False,
        "brain_has_classified": False,
        "event_domain": "complicated",
        "domain_confidence": "default",
        "has_slack_participant": False,
        "is_intermediate": False,
        "has_pending_huddle": False,
    }


def _assert_claude_alternation_and_tool_pairing(messages: list[dict]) -> None:
    """Verify Anthropic wire constraints: valid role alternation and every tool_use paired with tool_result."""
    assert messages, "Claude messages must be non-empty"
    for i in range(1, len(messages)):
        assert messages[i]["role"] != messages[i - 1]["role"], (
            f"Consecutive Claude role {messages[i]['role']!r} at index {i}: {messages}"
        )
    pending: list[str] = []
    for msg in messages:
        blocks = msg["content"] if isinstance(msg["content"], list) else []
        if msg["role"] == "assistant":
            for b in blocks:
                if b.get("type") == "tool_use":
                    pending.append(b["id"])
        else:
            seen_results = [b["tool_use_id"] for b in blocks if b.get("type") == "tool_result"]
            for pid in pending:
                assert pid in seen_results, f"Missing tool_result for tool_use {pid} in {msg}"
            pending.clear()
    assert not pending, f"Unanswered tool_use blocks remain: {pending}"


# ---------------------------------------------------------------------------
# T-1: Eligible active event resumes cleanly
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t1_eligible_active_event_resumes_with_checkpoint_before_requeue(monkeypatch) -> None:
    """T-1: Given an eligible active event, Brain appends D-2 checkpoint BEFORE requeue, keeps session & ws_reconnect."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-t1", source="headhunter")
        task_tok, rec_tok = await drv.seed_event(ev, with_session=True, with_tokens=True)
        drv.spy_write_before_requeue()
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        # Checkpoint appended strictly before requeue
        assert drv.call_order == ["append_turn:evt-t1", "requeue:evt-t1"]

        persisted = await drv.bb.get_event("evt-t1")
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        resume_turns = [t for t in persisted.conversation if t.actor == "system" and t.action == "restart_resume"]
        assert len(resume_turns) == 1
        assert resume_turns[0].thoughts == _expected_resume_prompt(1, 2)

        # Event is queued, NOT stale-closed, Headhunter feedback NOT invoked
        assert await drv.queue_items() == ["evt-t1"]
        assert drv.hh_feedback_calls == []
        assert not any(b.get("type") == "event_closed" for b in drv.broadcasts)

        # Agent session preserved
        sess = await drv.session_store.get("evt-t1", "developer")
        assert sess is not None and sess.session_id == "sess-evt-t1"

        # Per-task token revoked while ws_reconnect survives (D-1)
        assert task_tok is not None and rec_tok is not None
        assert await drv.tok_adapter.verify(task_tok) is None
        assert await drv.tok_adapter.verify_reconnect(rec_tok) is not None
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# T-2: Poison-pill cap enforcement
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t2_poison_pill_event_at_max_resumes_closes_stale(monkeypatch) -> None:
    """T-2: Given an event already resumed max_resumes times, Brain stale-closes it with session & full token wipe."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev = _make_event(
            "evt-t2",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 200),
                ConversationTurn(turn=2, actor="brain", action="triage", thoughts="triaged", timestamp=now - 150),
                _make_resume_turn(3, attempt=1, max_resumes=2, ts=now - 100),
                _make_resume_turn(4, attempt=2, max_resumes=2, ts=now - 50),
            ],
        )
        task_tok, rec_tok = await drv.seed_event(ev, with_session=True, with_tokens=True)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert await drv.queue_items() == []
        persisted = await drv.bb.get_event("evt-t2")
        assert persisted is not None
        assert persisted.status == EventStatus.CLOSED
        assert await drv.session_store.get("evt-t2", "developer") is None
        assert task_tok is not None and rec_tok is not None
        assert await drv.tok_adapter.verify(task_tok) is None
        assert await drv.tok_adapter.verify_reconnect(rec_tok) is None
        assert drv.hh_feedback_calls == ["evt-t2"]
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# T-3: Checkpoint write failure aborts requeue and falls through to stale-close
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("failure_mode", ["exception", "zero", "bool_true"])
async def test_t3_append_turn_failure_aborts_requeue_and_stale_closes(monkeypatch, failure_mode: str) -> None:
    """T-3: If append_turn raises, returns 0, or returns bool True, Brain never requeues and stale-closes instead."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-t3", source="headhunter")
        await drv.seed_event(ev, with_session=True, with_tokens=True)
        brain = drv.make_brain()

        if failure_mode == "exception":
            drv.bb.append_turn = AsyncMock(side_effect=RuntimeError("WATCH_MAX_RETRIES exceeded"))  # type: ignore[method-assign]
        elif failure_mode == "zero":
            drv.bb.append_turn = AsyncMock(return_value=0)  # type: ignore[method-assign]
        else:
            drv.bb.append_turn = AsyncMock(return_value=True)  # type: ignore[method-assign]

        await brain._cleanup_stale_events()

        assert await drv.queue_items() == [], f"Event must NOT be requeued when append_turn returns {failure_mode}"
        persisted = await drv.bb.get_event("evt-t3")
        assert persisted is not None and persisted.status == EventStatus.CLOSED
        assert await drv.session_store.get("evt-t3", "developer") is None
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# T-4: Token split (revoke_event_tasks vs revoke_event)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t4_token_revoke_event_tasks_preserves_reconnect_while_revoke_event_clears_both() -> None:
    """T-4: revoke_event_tasks revokes per-task credentials only; revoke_event revokes task + ws_reconnect."""
    assert "revoke_event_tasks" in TaskTokenPort.__dict__, "TaskTokenPort must declare revoke_event_tasks(event_id)"
    drv = TaskTokenDriver()
    try:
        t_tok_1, r_tok_1 = await drv.mint_pair("evt-tok-1", task_id="tid-1", agent_id="dev-1")
        t_tok_2, r_tok_2 = await drv.mint_pair("evt-tok-2", task_id="tid-2", agent_id="dev-2")

        assert hasattr(drv.adapter, "revoke_event_tasks"), "TaskTokenRedisAdapter missing revoke_event_tasks"
        await drv.adapter.revoke_event_tasks("evt-tok-1")

        # evt-tok-1 per-task keys cleared; ws_reconnect preserved
        assert await drv.adapter.verify(t_tok_1) is None
        assert await drv.redis.exists("darwin:task_token_by_task:tid-1") == 0
        assert await drv.redis.exists("darwin:task_token_by_event:evt-tok-1") == 0
        assert await drv.adapter.verify_reconnect(r_tok_1) is not None

        # Full revoke_event clears both task token AND ws_reconnect
        await drv.adapter.revoke_event("evt-tok-2")
        assert await drv.adapter.verify(t_tok_2) is None
        assert await drv.adapter.verify_reconnect(r_tok_2) is None

        # Unrelated evt-tok-1 reconnect still intact
        assert await drv.adapter.verify_reconnect(r_tok_1) is not None
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# T-5: Ineligible matrix + D-3 non-JARVIS waitingFor="jarvis" resume
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t5_ineligible_matrix_and_non_jarvis_waiting_for_jarvis(monkeypatch) -> None:
    """T-5: Evict zombie CLOSED, stale-close expired/bad-ts/jarvis/error-loop/thought-loop, resume waitingFor=jarvis."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()

        # 1. Expired event where a prior restart_resume turn has a fresh ts (must check last NON-resume turn!)
        ev_expired = _make_event(
            "evt-expired",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="old", timestamp=now - 7200),
                _make_resume_turn(2, attempt=1, max_resumes=2, ts=now - 10),
            ],
            queued_at=now - 7200,
        )
        await drv.seed_event(ev_expired)

        # 2. Invalid bool/NaN turn timestamps falling back to invalid/old event timestamp -> stale-close
        ev_bad_ts_stale = _make_event(
            "evt-bad-ts-stale",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="bad", timestamp=now - 10),
                ConversationTurn(turn=2, actor="brain", action="triage", thoughts="bad", timestamp=now - 5),
            ],
            queued_at=now - 7200,
        )
        ev_bad_ts_stale.conversation[-1].timestamp = True  # type: ignore[assignment]
        ev_bad_ts_stale.conversation[0].timestamp = math.nan
        # Persist via raw JSON? JSON rejects NaN in strict mode; patch get_event to return live object
        await drv.seed_event(ev_bad_ts_stale)

        # 3. Invalid bool/NaN turn timestamps falling back to fresh event queued_at -> RESUME
        ev_bad_ts_fresh = _make_event(
            "evt-bad-ts-fresh",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="ok", timestamp=now - 10),
            ],
            queued_at=now - 30,
        )
        ev_bad_ts_fresh.conversation[-1].timestamp = False  # type: ignore[assignment]
        await drv.seed_event(ev_bad_ts_fresh)

        # 4. JARVIS meta-event (non-hold_watch) -> stale-close
        ev_jarvis = _make_event("evt-jarvis", source="jarvis")
        await drv.seed_event(ev_jarvis)

        # 5. Trailing 3x brain.error split across a prior restart_resume -> stale-close
        ev_err_loop = _make_event(
            "evt-err-loop",
            turns=[
                ConversationTurn(turn=1, actor="brain", action="error", thoughts="e1", timestamp=now - 60),
                ConversationTurn(turn=2, actor="brain", action="error", thoughts="e2", timestamp=now - 50),
                _make_resume_turn(3, attempt=1, max_resumes=2, ts=now - 40),
                ConversationTurn(turn=4, actor="brain", action="error", thoughts="e3", timestamp=now - 30),
            ],
        )
        await drv.seed_event(ev_err_loop)

        # 6. Trailing 2x brain.thoughts split across a prior restart_resume -> stale-close
        ev_thought_loop = _make_event(
            "evt-thought-loop",
            turns=[
                ConversationTurn(turn=1, actor="brain", action="thoughts", thoughts="t1", timestamp=now - 60),
                _make_resume_turn(2, attempt=1, max_resumes=2, ts=now - 40),
                ConversationTurn(turn=3, actor="brain", action="thoughts", thoughts="t2", timestamp=now - 30),
            ],
        )
        await drv.seed_event(ev_thought_loop)

        # 7. Zombie CLOSED event lingering in EVENT_ACTIVE -> SREM evicted, no requeue/close
        ev_zombie = _make_event("evt-zombie", status=EventStatus.CLOSED)
        await drv.seed_event(ev_zombie, in_active_set=True)

        # 8. D-3: Non-JARVIS work event parked on waitingFor="jarvis" -> RESUME
        ev_wait_jarvis = _make_event(
            "evt-wait-jarvis",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="pr", timestamp=now - 40),
                ConversationTurn(turn=2, actor="brain", action="defer", thoughts="checking", waitingFor="jarvis", timestamp=now - 20),
            ],
        )
        await drv.seed_event(ev_wait_jarvis)

        orig_get_event = drv.bb.get_event

        async def _patched_get_event(eid: str):
            if eid == "evt-bad-ts-stale":
                return ev_bad_ts_stale
            if eid == "evt-bad-ts-fresh":
                return ev_bad_ts_fresh
            return await orig_get_event(eid)

        drv.bb.get_event = _patched_get_event  # type: ignore[method-assign]
        orig_close = drv.bb.close_event
        closed_eids: list[str] = []

        async def _spy_close(eid: str, *args, **kwargs):
            closed_eids.append(eid)
            return await orig_close(eid, *args, **kwargs)

        drv.bb.close_event = _spy_close  # type: ignore[method-assign]

        brain = drv.make_brain()
        await brain._cleanup_stale_events()

        queued = set(await drv.queue_items())
        assert "evt-wait-jarvis" in queued, "D-3: non-JARVIS event parked on waitingFor=jarvis must resume"
        assert "evt-bad-ts-fresh" in queued, "Invalid turn ts with fresh queued_at fallback must resume"

        for must_close in ("evt-expired", "evt-bad-ts-stale", "evt-jarvis", "evt-err-loop", "evt-thought-loop"):
            assert must_close not in queued, f"{must_close} must NOT be resumed/queued"
            assert must_close in closed_eids, f"{must_close} must be stale-closed"

        # Zombie CLOSED evicted via SREM without calling close_event or requeue
        assert "evt-zombie" not in queued
        assert "evt-zombie" not in closed_eids
        assert not await drv.redis.sismember(drv.bb.EVENT_ACTIVE, "evt-zombie")
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# T-6: Shutdown ordering, _shutting_down guards, signal chaining, startup order
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t6_shutdown_stops_scheduler_before_cancelling_active_and_parallel_tasks() -> None:
    """T-6: stop_event_loop sets _shutting_down, stops flow/watcher/scheduler BEFORE cancelling active+parallel tasks."""
    drv = BrainLifecycleDriver()
    try:
        brain = drv.make_brain()
        order: list[str] = []

        async def _stop_flow():
            order.append("stop_flow")

        async def _stop_watcher():
            order.append("stop_watcher")

        async def _stop_scheduler():
            order.append("stop_scheduler")

        brain._flow_collector = SimpleNamespace(stop=_stop_flow)
        brain._state_watcher = SimpleNamespace(stop=_stop_watcher)
        brain._scheduler = SimpleNamespace(stop=_stop_scheduler)

        async def _in_flight(label: str):
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                order.append(f"cancelled:{label}")
                raise

        t_active = asyncio.create_task(_in_flight("active"))
        t_parallel = asyncio.create_task(_in_flight("parallel"))
        await asyncio.sleep(0)

        brain._active_tasks["evt-a"] = t_active
        assert hasattr(brain, "_parallel_tasks"), "Brain must track _parallel_tasks"
        brain._parallel_tasks.add(t_parallel)

        await brain.stop_event_loop()

        assert getattr(brain, "_shutting_down", False) is True
        assert brain._running is False
        assert t_active.cancelled()
        assert t_parallel.cancelled()
        assert order.index("stop_scheduler") < order.index("cancelled:active")
        assert order.index("stop_scheduler") < order.index("cancelled:parallel")
        assert order.index("stop_flow") < order.index("cancelled:active")
        assert order.index("stop_watcher") < order.index("cancelled:active")
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t6_shutdown_idle_and_uncooperative_timeout_and_pre_start_abort(caplog) -> None:
    """T-6: Idle stop_event_loop does not raise ValueError; uncooperative task times out; pre-start SIGTERM aborts start."""
    drv = BrainLifecycleDriver()
    try:
        brain = drv.make_brain()
        assert hasattr(brain, "mark_shutting_down"), "Brain must expose mark_shutting_down()"

        # Idle stop_event_loop (0 in-flight tasks)
        await brain.stop_event_loop()
        assert brain._shutting_down is True

        # Pre-start SIGTERM prevents start_event_loop from flipping _running = True
        brain2 = drv.make_brain()
        brain2.mark_shutting_down()
        assert brain2._shutting_down is True
        assert brain2._running is False
        await brain2.start_event_loop()
        assert brain2._running is False

        # Uncooperative task times out cleanly without hanging
        brain3 = drv.make_brain()
        release = asyncio.Event()

        async def _stubborn():
            try:
                await release.wait()
            except asyncio.CancelledError:
                await release.wait()

        stubborn = asyncio.create_task(_stubborn())
        await asyncio.sleep(0)
        brain3._active_tasks["evt-stubborn"] = stubborn

        real_wait = asyncio.wait
        captured_timeouts: list[Any] = []

        async def _fast_wait(fs, *, timeout=None, **kwargs):
            captured_timeouts.append(timeout)
            return await real_wait(fs, timeout=0.05, **kwargs)

        caplog.clear()
        with (
            caplog.at_level(logging.WARNING, logger="src.agents.brain"),
            patch("src.agents.brain.asyncio.wait", side_effect=_fast_wait),
        ):
            await asyncio.wait_for(brain3.stop_event_loop(), timeout=2.0)

        assert captured_timeouts == [10.0], f"Expected asyncio.wait timeout=10.0, got {captured_timeouts}"
        assert any(
            "Shutdown timed out with" in rec.message and "in-flight task(s) still running" in rec.message
            for rec in caplog.records
        ), f"Expected shutdown timeout warning log, got: {[r.message for r in caplog.records]}"

        release.set()
        await asyncio.gather(stubborn, return_exceptions=True)
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario",
    ["os_error", "poisoned", "retryable", "unexpected_exc"],
)
async def test_t6_shutdown_guard_suppresses_run_agent_task_side_effects(scenario: str) -> None:
    """T-6: After mark_shutting_down(), _run_agent_task emits zero error turns, session clears, or retryable defers."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event(f"evt-sd-{scenario}")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        assert hasattr(brain, "mark_shutting_down"), "Brain must expose mark_shutting_down()"
        brain._ws_mode = "reverse"
        brain._clear_agent_session = AsyncMock()  # type: ignore[method-assign]
        brain._defer_event_safely = AsyncMock()  # type: ignore[method-assign]
        brain._handle_poisoned_result = AsyncMock()  # type: ignore[method-assign]
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]

        async def _fake_dispatch(*args, meta_out=None, **kwargs):
            brain.mark_shutting_down()
            if scenario == "os_error":
                raise OSError("ws closed on SIGTERM")
            if scenario == "poisoned":
                if meta_out is not None:
                    meta_out.poisoned = True
                return "Error: poisoned", None
            if scenario == "retryable":
                return RETRYABLE_SENTINEL, None
            raise RuntimeError("boom during shutdown")

        registry = AgentRegistry()
        bridge = TaskBridge()
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.brain.dispatch_to_agent", side_effect=_fake_dispatch),
        ):
            await brain._run_agent_task(ev.id, "developer", MagicMock(), "work", "", 1, mode="implement")

        if scenario == "poisoned":
            brain._clear_agent_session.assert_awaited_once()
        else:
            brain._clear_agent_session.assert_not_awaited()
        brain._defer_event_safely.assert_not_awaited()
        brain._handle_poisoned_result.assert_not_awaited()
        brain._append_and_broadcast.assert_not_awaited()

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert not any(t.actor == "developer" for t in persisted.conversation)
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["pre_reg", "post_consume_poisoned", "unexpected_exc"])
async def test_t6_shutdown_guard_suppresses_handle_wake_task_side_effects(scenario: str) -> None:
    """T-6: After mark_shutting_down(), handle_wake_task skips registration/poisoned/error side effects."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event(f"evt-wake-sd-{scenario}")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        assert hasattr(brain, "mark_shutting_down"), "Brain must expose mark_shutting_down()"
        brain._handle_poisoned_result = AsyncMock()  # type: ignore[method-assign]
        brain._clear_agent_session = AsyncMock()  # type: ignore[method-assign]
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]

        registry = AgentRegistry()
        bridge = TaskBridge()
        data = {"event_id": ev.id, "role": "developer", "task_id": "wake-t6", "mode": "implement"}

        async def _fake_consume(*args, meta_out=None, **kwargs):
            brain.mark_shutting_down()
            if scenario == "post_consume_poisoned":
                if meta_out is not None:
                    meta_out.poisoned = True
                return "Error: poisoned", None
            raise RuntimeError("wake error on shutdown")

        if scenario == "pre_reg":
            brain.mark_shutting_down()

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.dispatch.consume_wake_task", side_effect=_fake_consume) as mock_consume,
        ):
            await brain.handle_wake_task(data, "dev-pod-1")

        if scenario == "pre_reg":
            assert ev.id not in brain._active_tasks
            mock_consume.assert_not_awaited()
        brain._handle_poisoned_result.assert_not_awaited()
        if scenario == "post_consume_poisoned":
            brain._clear_agent_session.assert_awaited_once()
        else:
            brain._clear_agent_session.assert_not_awaited()
        brain._append_and_broadcast.assert_not_awaited()

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert not any(t.actor == "developer" for t in persisted.conversation)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t6_run_agent_task_executes_normally_when_running_false_not_shutting_down() -> None:
    """T-6: Regression guard — _running=False without _shutting_down=True must still run _run_agent_task."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-normal-run")
        await drv.seed_event(ev)
        brain = drv.make_brain()
        brain._ws_mode = "reverse"
        assert brain._running is False
        assert getattr(brain, "_shutting_down", False) is False
        appended: list[ConversationTurn] = []

        async def _record_append(eid: str, turn: ConversationTurn, **kwargs):
            appended.append(turn)
            return len(appended)

        brain._append_and_broadcast = AsyncMock(side_effect=_record_append)  # type: ignore[method-assign]
        brain._requeue_for_followup = AsyncMock()  # type: ignore[method-assign]

        registry = AgentRegistry()
        bridge = TaskBridge()
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.brain.dispatch_to_agent", new=AsyncMock(return_value=("all good", "sess-ok"))),
        ):
            await brain._run_agent_task(ev.id, "developer", MagicMock(), "work", "", 1, mode="implement")

        assert any(t.actor == "developer" for t in appended)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t6_startup_order_wires_channels_observers_before_event_loop_and_restores_signals(monkeypatch) -> None:
    """T-6: main.lifespan wires IAM/Slack/Headhunter/observers before start_event_loop and restores signal handlers."""
    from src import main as main_mod

    drv = BrainLifecycleDriver()
    order: list[str] = []
    orig_sigterm = signal.getsignal(signal.SIGTERM)
    orig_sigint = signal.getsignal(signal.SIGINT)
    registered: dict[int, Any] = {}
    orig_signal_fn = signal.signal

    def _spy_signal(sig, handler):
        if sig in (signal.SIGTERM, signal.SIGINT):
            registered[sig] = handler
        return orig_signal_fn(sig, handler)

    monkeypatch.setenv("AGENT_WS_MODE", "reverse")
    monkeypatch.setenv("TEKTON_EVENTLISTENER_URL", "")
    monkeypatch.setenv("HEADHUNTER_ENABLED", "true")
    monkeypatch.setenv("GITLAB_HOST", "gitlab.example.com")
    monkeypatch.setenv("HEADHUNTER_GITHUB_ENABLED", "false")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-test")
    monkeypatch.setenv("SLACK_ACCESS_ENABLED", "false")
    monkeypatch.setenv("KG_POSTGRES_URL", "")
    monkeypatch.setenv("JIRA_URL", "")
    monkeypatch.setenv("PULSE_TRACKING_ENABLED", "false")
    monkeypatch.setenv("NIGHTWATCHER_ENABLED", "false")
    monkeypatch.setenv("JENKINS_OBSERVER_ENABLED", "true")

    fake_redis_client = MagicMock()
    fake_redis_client.connect = AsyncMock(return_value=drv.redis)
    fake_redis_client.disconnect = AsyncMock()
    fake_aligner = MagicMock(stop=AsyncMock())
    fake_agent = MagicMock(close=AsyncMock(), connect=AsyncMock())
    fake_slack = MagicMock(start=AsyncMock(side_effect=lambda: order.append("slack_start")), stop=AsyncMock(), broadcast_handler=AsyncMock())
    fake_hh = MagicMock(start=AsyncMock(), stop=AsyncMock())

    def _fake_start_hh(*args, **kwargs):
        order.append("headhunter_start")
        return fake_hh, asyncio.create_task(asyncio.sleep(0))

    fake_jenkins = MagicMock(start=AsyncMock(side_effect=lambda: order.append("jenkins_start")), stop=AsyncMock(), set_wip_counter=MagicMock())

    async def _record_loop(*_args, **_kwargs):
        order.append("brain_start_event_loop_ran")

    real_create_task = asyncio.create_task

    def _spy_create_task(coro, *args, **kwargs):
        coro_name = getattr(getattr(coro, "cr_code", None), "co_name", "")
        if coro_name in ("_record_loop", "start_event_loop"):
            order.append("brain_start_event_loop")
        return real_create_task(coro, *args, **kwargs)

    try:
        with ExitStack() as stack:
            stack.enter_context(patch.object(main_mod, "RedisClient", return_value=fake_redis_client))
            stack.enter_context(patch.object(main_mod, "close_redis", AsyncMock()))
            stack.enter_context(patch.object(main_mod, "init_iam_lifespan", AsyncMock(side_effect=lambda *a, **k: order.append("iam_init"))))
            stack.enter_context(patch.object(main_mod, "shutdown_iam_lifespan", AsyncMock()))
            stack.enter_context(patch.object(main_mod, "set_blackboard"))
            stack.enter_context(patch.object(main_mod, "set_archivist"))
            stack.enter_context(patch.object(main_mod, "set_agents"))
            stack.enter_context(patch.object(main_mod, "set_brain"))
            stack.enter_context(patch.object(main_mod, "set_registry_and_bridge"))
            stack.enter_context(patch.object(main_mod, "KARGO_OBSERVER_ENABLED", False))
            stack.enter_context(patch.object(main_mod, "ARGOCD_OBSERVER_ENABLED", False))
            stack.enter_context(patch.object(main_mod, "TIMEKEEPER_ENABLED", False))
            stack.enter_context(patch.object(main_mod, "DEX_ENABLED", False))
            stack.enter_context(patch("src.agents.brain.Brain.start_event_loop", new=_record_loop))
            stack.enter_context(patch("src.agents.brain.Brain.stop_event_loop", AsyncMock()))
            stack.enter_context(patch("src.agents.brain.Brain._warmup_embedding", AsyncMock()))
            stack.enter_context(patch("src.agents.aligner.Aligner", return_value=fake_aligner))
            stack.enter_context(patch("src.agents.archivist.Archivist"))
            stack.enter_context(patch("src.agents.architect.Architect", return_value=fake_agent))
            stack.enter_context(patch("src.agents.sysadmin.SysAdmin", return_value=fake_agent))
            stack.enter_context(patch("src.agents.developer.Developer", return_value=fake_agent))
            stack.enter_context(patch("src.adapters.dashboard_ws.DashboardWSAdapter"))
            stack.enter_context(patch("src.adapters.spawn_health.KubernetesSpawnHealthAdapter"))
            stack.enter_context(patch("src.channels.slack.SlackChannel", return_value=fake_slack))
            stack.enter_context(patch("src.agents.headhunter.start_headhunter_task", side_effect=_fake_start_hh))
            stack.enter_context(patch("src.agents.jenkins_observer.JenkinsObserver", return_value=fake_jenkins))
            stack.enter_context(patch("asyncio.create_task", side_effect=_spy_create_task))
            stack.enter_context(patch("signal.signal", side_effect=_spy_signal))

            async with main_mod.lifespan(main_mod.app):
                await asyncio.sleep(0)
                assert "iam_init" in order
                assert "slack_start" in order
                assert "headhunter_start" in order
                assert "jenkins_start" in order
                assert "brain_start_event_loop" in order
                loop_idx = order.index("brain_start_event_loop")
                assert order.index("iam_init") < loop_idx
                assert order.index("slack_start") < loop_idx
                assert order.index("headhunter_start") < loop_idx
                assert order.index("jenkins_start") < loop_idx
                # Chained handler handles SIG_DFL safely without raising
                assert signal.SIGTERM in registered
                with (
                    patch("signal.getsignal", return_value=signal.SIG_DFL),
                    patch("signal.raise_signal"),
                ):
                    registered[signal.SIGTERM](signal.SIGTERM, None)
                assert main_mod.app.state.brain._shutting_down is True

        # Signal handlers restored on exit
        assert signal.getsignal(signal.SIGTERM) == orig_sigterm
        assert signal.getsignal(signal.SIGINT) == orig_sigint
    finally:
        orig_signal_fn(signal.SIGTERM, orig_sigterm)
        orig_signal_fn(signal.SIGINT, orig_sigint)
        iam_runtime.reset_iam_runtime()
        await drv.close()


@pytest.mark.asyncio
async def test_t6_signal_handlers_restored_on_startup_exception(monkeypatch) -> None:
    """T-6: Exception after signal.signal registration inside `if redis:` restores prev_handlers in lifespan finally."""
    from src import main as main_mod

    drv = BrainLifecycleDriver()
    orig_sigterm = signal.getsignal(signal.SIGTERM)
    orig_sigint = signal.getsignal(signal.SIGINT)
    monkeypatch.setenv("AGENT_WS_MODE", "reverse")
    monkeypatch.setenv("KG_POSTGRES_URL", "")
    monkeypatch.setenv("JIRA_URL", "")
    monkeypatch.setenv("PULSE_TRACKING_ENABLED", "false")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "")
    monkeypatch.setenv("SLACK_APP_TOKEN", "")
    monkeypatch.setenv("HEADHUNTER_ENABLED", "false")

    fake_redis_client = MagicMock(connect=AsyncMock(return_value=drv.redis), disconnect=AsyncMock())
    fake_agent = MagicMock(close=AsyncMock(), connect=AsyncMock())
    try:
        with ExitStack() as stack:
            stack.enter_context(patch.object(main_mod, "RedisClient", return_value=fake_redis_client))
            stack.enter_context(patch.object(main_mod, "close_redis", AsyncMock()))
            stack.enter_context(patch.object(main_mod, "init_iam_lifespan", AsyncMock(side_effect=RuntimeError("IAM boom"))))
            stack.enter_context(patch.object(main_mod, "shutdown_iam_lifespan", AsyncMock()))
            stack.enter_context(patch.object(main_mod, "set_blackboard"))
            stack.enter_context(patch.object(main_mod, "set_archivist"))
            stack.enter_context(patch.object(main_mod, "set_agents"))
            stack.enter_context(patch.object(main_mod, "set_brain"))
            stack.enter_context(patch.object(main_mod, "set_registry_and_bridge"))
            stack.enter_context(patch.object(main_mod, "DEX_ENABLED", False))
            stack.enter_context(patch("src.agents.aligner.Aligner", return_value=MagicMock(stop=AsyncMock())))
            stack.enter_context(patch("src.agents.archivist.Archivist"))
            stack.enter_context(patch("src.agents.architect.Architect", return_value=fake_agent))
            stack.enter_context(patch("src.agents.sysadmin.SysAdmin", return_value=fake_agent))
            stack.enter_context(patch("src.agents.developer.Developer", return_value=fake_agent))
            stack.enter_context(patch("src.adapters.dashboard_ws.DashboardWSAdapter"))
            stack.enter_context(patch("src.adapters.spawn_health.KubernetesSpawnHealthAdapter"))

            with pytest.raises(RuntimeError, match="IAM boom"):
                async with main_mod.lifespan(main_mod.app):
                    pass

        assert signal.getsignal(signal.SIGTERM) == orig_sigterm
        assert signal.getsignal(signal.SIGINT) == orig_sigint
    finally:
        signal.signal(signal.SIGTERM, orig_sigterm)
        signal.signal(signal.SIGINT, orig_sigint)
        iam_runtime.reset_iam_runtime()
        await drv.close()


# ---------------------------------------------------------------------------
# T-7: Prompt rendering, sticky-note dedup, 5 NON_AGENT_ACTORS sites & Slack
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t7_sticky_note_dedup_unaffected_by_restart_resume() -> None:
    """T-7: system.restart_resume does NOT suppress system.notification sticky-note delivery."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event(
            "evt-t7-sticky",
            unread_notes=2,
            turns=[
                ConversationTurn(turn=1, actor="user", action="message", thoughts="help"),
                _make_resume_turn(2, attempt=1, max_resumes=2),
            ],
        )
        await drv.seed_event(ev)
        brain = drv.make_brain()
        brain._adapter = MagicMock()
        brain._progressive_skills = False
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]
        brain._build_contents = AsyncMock(side_effect=RuntimeError("stop-after-notif"))  # type: ignore[method-assign]

        try:
            await brain._process_with_llm(ev.id, ev, iteration=0)
        except RuntimeError:
            pass

        notif_calls = [
            call.args[1]
            for call in brain._append_and_broadcast.await_args_list
            if len(call.args) >= 2 and call.args[1].actor == "system" and call.args[1].action == "notification"
        ]
        assert len(notif_calls) == 1
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t7_all_five_non_agent_actor_sites_exclude_system_and_jarvis() -> None:
    """T-7: All 5 NON_AGENT_ACTORS sites exclude both 'system' and 'jarvis' turns."""
    drv = BrainLifecycleDriver()
    try:
        brain = drv.make_brain()
        turns = [
            ConversationTurn(turn=1, actor="user", action="message", thoughts="start", timestamp=time.time() - 120),
            ConversationTurn(turn=2, actor="jarvis", action="message", thoughts="x" * 80, result="y" * 80, timestamp=time.time() - 60),
            _make_resume_turn(3, attempt=1, max_resumes=2, ts=time.time() - 30),
            ConversationTurn(turn=4, actor="brain", action="defer", thoughts="waiting: hold", timestamp=time.time() - 10),
        ]
        ev = _make_event("evt-t7-actors", turns=turns)

        # Site 1: _determine_thinking_params_legacy
        thinking_level, _temp = brain._determine_thinking_params_legacy(ev)
        assert thinking_level == "low"
        # Specifically verify has_agent_result branch isn't tripped (last_is_user=False -> ("low", 0.4), NOT ("low", 0.3))
        assert _temp == 0.4, "system/jarvis must NOT trigger has_agent_result=True (expected temp 0.4)"

        # Site 2: _extract_context_flags
        flags = await brain._extract_context_flags(ev, is_intermediate=True, skip_kg=True)
        assert flags["has_agent_result"] is False

        # Site 3: _enrich_graph_from_agent
        kg_store = AsyncMock()
        brain.agents["_archivist_memory"] = SimpleNamespace(kg_store=kg_store)
        await brain._enrich_graph_from_agent(ev)
        kg_store.assert_not_called()

        # Site 4: _post_agent_recall
        recall_res = await brain._post_agent_recall(ev)
        assert recall_res is None

        # Site 5: defer wakeup in _build_event_state_tail_block
        ctx_cache = {
            "is_defer_wakeup": True,
            "consecutive_defers": 1,
            "event_domain": "complicated",
            "domain_confidence": "default",
        }
        tail = await _build_event_state_tail_block(brain, ev, context_cache=ctx_cache, contents=[])
        assert "Time elapsed since last system response" not in tail
        assert "Time elapsed since last jarvis response" not in tail
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t7_context_parts_renders_system_role_user() -> None:
    """T-7: context_parts.turn_to_parts renders [SYSTEM]: {raw} and [SYSTEM] (empty) and _build_contents assigns role='user'."""
    parts = turn_to_parts(_make_resume_turn(2, attempt=1, max_resumes=2))
    assert parts[0]["text"] == f"[SYSTEM]: {_expected_resume_prompt(1, 2)}"

    empty_parts = turn_to_parts(
        ConversationTurn(turn=3, actor="system", action="restart_resume", thoughts="")
    )
    assert empty_parts[0]["text"] == "[SYSTEM]"

    ev = _make_event(
        "evt-t7-role",
        turns=[
            ConversationTurn(turn=1, actor="user", action="message", thoughts="start"),
            _make_resume_turn(2, attempt=1, max_resumes=2),
        ],
    )
    brain = _make_contents_brain()
    contents = await Brain._build_contents(brain, ev, context_cache=_base_context_flags(ev), terminal_prompt="Continue.")
    system_msgs = [
        m for m in contents
        if any(f"[SYSTEM]: {_expected_resume_prompt(1, 2)}" in p.get("text", "") for p in m.get("parts", []) if isinstance(p, dict))
    ]
    assert system_msgs, f"Expected [SYSTEM] message in contents: {contents}"
    assert all(m["role"] == "user" for m in system_msgs)


@pytest.mark.asyncio
async def test_t7_slack_internal_turns_and_redis_quiet_persistence_and_cache_guards() -> None:
    """T-7: Slack silences restart_resume, persists quiet-mode in Redis, rejects AsyncMock, and never poisons cache."""
    assert ("system", "restart_resume") in _INTERNAL_TURNS

    # Real FakeRedis round-trip across two SlackChannel.__new__() instances (no _quiet_cache attr initially)
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    try:
        sc1 = _make_minimal_slack_channel(redis=redis, ttl=1209600)
        sc2 = _make_minimal_slack_channel(redis=redis, ttl=1209600)

        await sc1._mark_quiet_event("evt-q1")
        assert await redis.get("darwin:slack:quiet:evt-q1") == "1"

        # New instance after restart discovers quiet flag from Redis
        assert await sc2._is_quiet_event("evt-q1") is True
        await sc2.broadcast_handler({"type": "turn", "event_id": "evt-q1", "turn": {"action": "route"}})
        sc2._handle_legacy_turn.assert_not_awaited()

        # Clear removes both L1 caches and Redis key
        await sc2._clear_quiet_event("evt-q1")
        assert await redis.get("darwin:slack:quiet:evt-q1") is None
        assert "evt-q1" not in sc2._quiet_events

        # Direct _quiet_events.add wins immediately; direct .discard wins when Redis does not hold "1"
        sc2._quiet_events.add("evt-direct")
        assert await sc2._is_quiet_event("evt-direct") is True
        sc2._quiet_events.discard("evt-direct")
        assert await sc2._is_quiet_event("evt-direct") is False

        # Negative-only cache avoids repeat Redis GETs for non-quiet event
        spy_redis = MagicMock()
        spy_redis.get = AsyncMock(return_value=None)
        spy_redis.set = AsyncMock()
        spy_redis.delete = AsyncMock()
        sc_neg = _make_minimal_slack_channel(redis=spy_redis, ttl=MagicMock())
        assert await sc_neg._is_quiet_event("evt-miss") is False
        assert await sc_neg._is_quiet_event("evt-miss") is False
        assert spy_redis.get.await_count == 1

        # MagicMock TTL falls back safely to 86400
        await sc_neg._mark_quiet_event("evt-ttl")
        _, set_kwargs = spy_redis.set.await_args
        assert set_kwargs.get("ex") == 86400

        # Truthy AsyncMock redis.get() must be rejected by strict raw in (b"1", "1")
        mock_redis = MagicMock()
        mock_redis.get = AsyncMock(return_value=AsyncMock())
        sc_mock = _make_minimal_slack_channel(redis=mock_redis)
        assert await sc_mock._is_quiet_event("evt-mock-truthy") is False

        # Transient Redis error does NOT poison _quiet_cache[eid] = False
        flaky_redis = MagicMock()
        flaky_redis.get = AsyncMock(side_effect=[RuntimeError("blip"), b"1"])
        sc_flaky = _make_minimal_slack_channel(redis=flaky_redis)
        assert await sc_flaky._is_quiet_event("evt-flaky") is False
        assert await sc_flaky._is_quiet_event("evt-flaky") is True

        # redis is None does NOT poison _quiet_cache
        sc_none = _make_minimal_slack_channel(redis=None)
        assert await sc_none._is_quiet_event("evt-none") is False
        sc_none._blackboard.redis = redis
        await redis.set("darwin:slack:quiet:evt-none", "1", ex=60)
        assert await sc_none._is_quiet_event("evt-none") is True

        # DM broadcasts skip Redis GET entirely
        dm_redis = MagicMock()
        dm_redis.get = AsyncMock(return_value="1")
        sc_dm = _make_minimal_slack_channel(redis=dm_redis)
        assert await sc_dm._is_quiet_event("evt-dm", is_dm=True) is False
        dm_redis.get.assert_not_awaited()
    finally:
        await redis.aclose()


# ---------------------------------------------------------------------------
# T-8: Interrupted batch & single tool call wire replay + 12 _NON_IDEMPOTENT_TOOLS
# ---------------------------------------------------------------------------


def test_t8_non_idempotent_tools_contains_all_twelve_locked_tools() -> None:
    """T-8 (D-2 / L6): _NON_IDEMPOTENT_TOOLS contains all 12 locked tools plus post_sticky_note."""
    missing = EXPECTED_NON_IDEMPOTENT_TOOLS - _NON_IDEMPOTENT_TOOLS
    assert not missing, f"Missing non-idempotent tools: {sorted(missing)}"
    assert "post_sticky_note" in _NON_IDEMPOTENT_TOOLS
    assert _NON_IDEMPOTENT_TOOLS == EXPECTED_NON_IDEMPOTENT_TOOLS


@pytest.mark.asyncio
async def test_t8_interrupted_batch_fc_replay_emits_non_idempotent_caution_and_valid_wire_messages(monkeypatch) -> None:
    """T-8: Batch FC replay (batch_size=2) with expanded non-idempotent tools emits caution and valid Gemini/Claude wire format."""
    monkeypatch.setattr("src.agents.brain._THOUGHT_SIG_V2", True)
    batch_response_parts = [
        {"functionCall": {"name": "report_incident", "args": {"title": "Outage"}}},
        {"functionCall": {"name": "retrigger_jenkins_build", "args": {"job": "build-1"}}},
    ]
    ev = _make_event(
        "evt-t8-batch",
        turns=[
            ConversationTurn(turn=1, actor="user", action="message", thoughts="handle incident"),
            ConversationTurn(
                turn=2,
                actor="brain",
                action="tool_result",
                waitingFor="report_incident",
                thoughts="reporting",
                result="incident opened",
                response_parts=batch_response_parts,
                batch_size=2,
                batch_index=0,
            ),
            # batch_index=1 (retrigger_jenkins_build) missing due to crash before restart_resume
            _make_resume_turn(3, attempt=1, max_resumes=2),
        ],
    )
    brain = _make_contents_brain()
    contents = await Brain._build_contents(brain, ev, context_cache=_base_context_flags(ev), terminal_prompt="Resume.")

    # Verify non-idempotent caution on batch-replayed retrigger_jenkins_build (NOT "execution interrupted")
    fr_results = [
        p["functionResponse"]
        for msg in contents
        for p in msg.get("parts", [])
        if isinstance(p, dict) and "functionResponse" in p
    ]
    jenkins_fr = next((fr for fr in fr_results if fr.get("name") == "retrigger_jenkins_build"), None)
    assert jenkins_fr is not None, f"Missing synthetic FR for retrigger_jenkins_build: {fr_results}"
    result_text = str(jenkins_fr.get("response", {}).get("result", ""))
    assert "execution interrupted" not in result_text.lower()
    assert "do not blindly re-issue" in result_text.lower()

    # Verify Claude adapter wire alternation & tool pairing
    claude_msgs = ClaudeAdapter._convert_contents(contents)
    _assert_claude_alternation_and_tool_pairing(claude_msgs)


@pytest.mark.asyncio
async def test_t8_interrupted_single_fc_replay_with_resume_produces_valid_wire_format(monkeypatch) -> None:
    """T-8: Single unanswered tool call + restart_resume stays valid across Gemini and Claude wire converters."""
    monkeypatch.setattr("src.agents.brain._THOUGHT_SIG_V2", True)
    ev = _make_event(
        "evt-t8-single",
        turns=[
            ConversationTurn(turn=1, actor="user", action="message", thoughts="notify slack"),
            ConversationTurn(
                turn=2,
                actor="brain",
                action="tool_result",
                waitingFor="notify_user_slack",
                response_parts=[{"functionCall": {"name": "notify_user_slack", "args": {"text": "hi"}}}],
            ),
            _make_resume_turn(3, attempt=1, max_resumes=2),
        ],
    )
    brain = _make_contents_brain()
    contents = await Brain._build_contents(brain, ev, context_cache=_base_context_flags(ev), terminal_prompt="Resume.")
    claude_msgs = ClaudeAdapter._convert_contents(contents)
    _assert_claude_alternation_and_tool_pairing(claude_msgs)


# ---------------------------------------------------------------------------
# T-9: Legacy regression (BRAIN_RESUME_ON_RESTART unset / false)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("flag_value", [None, "false"])
async def test_t9_legacy_stale_close_when_resume_disabled(monkeypatch, flag_value: str | None) -> None:
    """T-9: Default unset or false BRAIN_RESUME_ON_RESTART preserves legacy stale-close contract."""
    _configure_resume_env(monkeypatch, enabled=flag_value)
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-t9-legacy", source="headhunter")
        task_tok, rec_tok = await drv.seed_event(ev, with_session=True, with_tokens=True)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert await drv.queue_items() == []
        persisted = await drv.bb.get_event("evt-t9-legacy")
        assert persisted is not None and persisted.status == EventStatus.CLOSED
        assert await drv.session_store.get("evt-t9-legacy", "developer") is None
        assert task_tok is not None and rec_tok is not None
        assert await drv.tok_adapter.verify(task_tok) is None
        assert await drv.tok_adapter.verify_reconnect(rec_tok) is None
        assert drv.hh_feedback_calls == ["evt-t9-legacy"]
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# T-11: Helm template rendering for restart-resume env vars
# ---------------------------------------------------------------------------


def test_t11_helm_renders_default_and_overridden_resume_env_vars() -> None:
    """T-11: Helm renders defaults (true/2/3600), explicit false, and custom cap/age overrides."""
    helm = HelmTemplateDriver()

    defaults = helm.render_deployment_env()
    assert defaults.get("BRAIN_RESUME_ON_RESTART") == "true"
    assert defaults.get("BRAIN_MAX_RESTART_RESUMES") == "2"
    assert defaults.get("BRAIN_RESUME_MAX_AGE_SEC") == "3600"

    disabled = helm.render_deployment_env(["brain.resumeOnRestart=false"])
    assert disabled.get("BRAIN_RESUME_ON_RESTART") == "false"

    custom = helm.render_deployment_env([
        "brain.resumeOnRestart=true",
        "brain.maxRestartResumes=4",
        "brain.resumeMaxAgeSec=7200",
    ])
    assert custom.get("BRAIN_RESUME_ON_RESTART") == "true"
    assert custom.get("BRAIN_MAX_RESTART_RESUMES") == "4"
    assert custom.get("BRAIN_RESUME_MAX_AGE_SEC") == "7200"


# ---------------------------------------------------------------------------
# Code-Review Fix Specifications (F1-F6, C1-1..C1-6, _quiet_cache cap)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t6_shutdown_guard_persists_genuine_success_in_run_agent_task() -> None:
    """F1/C1-1: Genuine successful agent result after mark_shutting_down() persists turn + session without defer/enqueue."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-sd-success")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        brain._ws_mode = "reverse"
        brain._scheduler = SimpleNamespace(enqueue=MagicMock())
        brain._defer_event_safely = AsyncMock()  # type: ignore[method-assign]
        brain._clear_agent_session = AsyncMock()  # type: ignore[method-assign]
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]

        orig_append_turn = drv.bb.append_turn
        append_calls: list[ConversationTurn] = []

        async def _spy_append_turn(eid: str, turn: ConversationTurn):
            append_calls.append(turn)
            return await orig_append_turn(eid, turn)

        drv.bb.append_turn = _spy_append_turn  # type: ignore[method-assign]

        async def _fake_dispatch(*args, meta_out=None, **kwargs):
            brain.mark_shutting_down()
            return "genuine agent deliverable", "sess-sd-ok"

        registry = AgentRegistry()
        bridge = TaskBridge()
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.brain.dispatch_to_agent", side_effect=_fake_dispatch),
        ):
            await brain._run_agent_task(ev.id, "developer", MagicMock(), "work", "", 1, mode="implement")

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        dev_turns = [t for t in persisted.conversation if t.actor == "developer" and t.action != "error"]
        assert dev_turns, "Expected genuine successful developer turn to be persisted via blackboard.append_turn"
        assert "genuine agent deliverable" in (dev_turns[-1].result or dev_turns[-1].thoughts or "")
        assert any(t.actor == "developer" for t in append_calls)

        sess = await drv.session_store.get(ev.id, "developer")
        assert sess is not None and sess.session_id == "sess-sd-ok"

        brain._defer_event_safely.assert_not_awaited()
        brain._scheduler.enqueue.assert_not_called()
        brain._append_and_broadcast.assert_not_awaited()
        brain._clear_agent_session.assert_not_awaited()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t6_shutdown_guard_suppresses_real_put_error_disconnect_in_run_agent_task() -> None:
    """F1/C1-2: 'Error: Agent disconnected' via real TaskBridge.put_error after shutdown is suppressed."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-sd-put-err")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        brain._ws_mode = "reverse"
        brain._scheduler = SimpleNamespace(enqueue=MagicMock())
        brain._defer_event_safely = AsyncMock()  # type: ignore[method-assign]
        brain._clear_agent_session = AsyncMock()  # type: ignore[method-assign]
        brain._handle_poisoned_result = AsyncMock()  # type: ignore[method-assign]
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]

        registry = AgentRegistry()
        bridge = TaskBridge()
        fake_ws = MagicMock()

        async def _send_and_disconnect(frame: dict) -> None:
            brain.mark_shutting_down()
            bridge.put_error(frame["task_id"], "Agent disconnected")

        fake_ws.send_json = AsyncMock(side_effect=_send_and_disconnect)
        await registry.register(
            agent_id="dev-sd-1",
            role="developer",
            ws=fake_ws,
            capabilities=["implement"],
            cli="claude",
            model="claude-sonnet-4",
            ephemeral=False,
        )

        with patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)):
            await brain._run_agent_task(ev.id, "developer", MagicMock(), "work", "", 1, mode="implement")

        fake_ws.send_json.assert_awaited_once()
        brain._clear_agent_session.assert_not_awaited()
        brain._defer_event_safely.assert_not_awaited()
        brain._handle_poisoned_result.assert_not_awaited()
        brain._append_and_broadcast.assert_not_awaited()
        brain._scheduler.enqueue.assert_not_called()

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert not any(t.actor == "developer" for t in persisted.conversation)
        sess = await drv.session_store.get(ev.id, "developer")
        assert sess is not None and sess.session_id == f"sess-{ev.id}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t6_shutdown_guard_persists_genuine_success_in_handle_wake_task() -> None:
    """F1/C1-1: Genuine successful wake result after mark_shutting_down() persists turn + session without enqueue."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-wake-sd-success")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        brain._scheduler = SimpleNamespace(enqueue=MagicMock())
        brain._clear_agent_session = AsyncMock()  # type: ignore[method-assign]
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]

        async def _fake_consume(*args, meta_out=None, **kwargs):
            brain.mark_shutting_down()
            return "genuine wake deliverable", "sess-wake-ok"

        registry = AgentRegistry()
        bridge = TaskBridge()
        data = {"event_id": ev.id, "role": "developer", "task_id": "wake-ok", "mode": "implement"}
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.dispatch.consume_wake_task", side_effect=_fake_consume),
        ):
            await brain.handle_wake_task(data, "dev-pod-1")

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        dev_turns = [t for t in persisted.conversation if t.actor == "developer" and t.action != "error"]
        assert dev_turns, "Expected genuine wake developer turn to be persisted via blackboard.append_turn"
        assert "genuine wake deliverable" in (dev_turns[-1].result or dev_turns[-1].thoughts or "")

        sess = await drv.session_store.get(ev.id, "developer")
        assert sess is not None and sess.session_id == "sess-wake-ok"

        brain._scheduler.enqueue.assert_not_called()
        brain._append_and_broadcast.assert_not_awaited()
        brain._clear_agent_session.assert_not_awaited()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t6_shutdown_guard_suppresses_real_put_error_disconnect_in_handle_wake_task() -> None:
    """F1/C1-2: Wake path 'Error: Agent disconnected' via real TaskBridge.put_error after shutdown is suppressed."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-wake-sd-put-err")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        brain._scheduler = SimpleNamespace(enqueue=MagicMock())
        brain._clear_agent_session = AsyncMock()  # type: ignore[method-assign]
        brain._handle_poisoned_result = AsyncMock()  # type: ignore[method-assign]
        brain._append_and_broadcast = AsyncMock()  # type: ignore[method-assign]

        registry = AgentRegistry()
        bridge = TaskBridge()
        task_id = "wake-err-1"
        bridge.create_queue(task_id)

        async def _inject_disconnect() -> None:
            await asyncio.sleep(0)
            brain.mark_shutting_down()
            bridge.put_error(task_id, "Agent disconnected")

        injector = asyncio.create_task(_inject_disconnect())
        data = {"event_id": ev.id, "role": "developer", "task_id": task_id, "mode": "implement"}
        with patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)):
            await brain.handle_wake_task(data, "dev-pod-1")
        await injector

        brain._clear_agent_session.assert_not_awaited()
        brain._handle_poisoned_result.assert_not_awaited()
        brain._append_and_broadcast.assert_not_awaited()
        brain._scheduler.enqueue.assert_not_called()

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert not any(t.actor == "developer" for t in persisted.conversation)
        sess = await drv.session_store.get(ev.id, "developer")
        assert sess is not None and sess.session_id == f"sess-{ev.id}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_f2_intake_guard_blocks_process_event_when_shutting_down() -> None:
    """F2: After mark_shutting_down(), process_event makes no LLM call and keeps status NEW."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-intake-pe", status=EventStatus.NEW)
        await drv.seed_event(ev, in_active_set=False)
        brain = drv.make_brain()
        brain._adapter = MagicMock()
        brain._adapter.generate_stream = MagicMock(side_effect=AssertionError("LLM must not be called"))
        brain._process_with_llm = AsyncMock(side_effect=AssertionError("LLM path must not be entered"))  # type: ignore[method-assign]

        brain.mark_shutting_down()
        await brain.process_event(ev.id)

        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert persisted.status == EventStatus.NEW
        brain._process_with_llm.assert_not_awaited()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_f2_intake_guard_blocks_run_agent_task_and_stops_scheduler_running() -> None:
    """F2: After mark_shutting_down(), _run_agent_task skips dispatch/provisioning and scheduler._running is False."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-intake-agent")
        await drv.seed_event(ev)
        brain = drv.make_brain()
        brain._ws_mode = "reverse"
        scheduler = SimpleNamespace(_running=True, stop=AsyncMock())
        brain._scheduler = scheduler
        provisioner = MagicMock()
        provisioner.ensure_agent = AsyncMock()
        provisioner.trigger_spawn = AsyncMock()
        brain._ephemeral_provisioner = provisioner

        brain.mark_shutting_down()
        assert brain._shutting_down is True
        assert brain._running is False

        registry = AgentRegistry()
        bridge = TaskBridge()
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(registry, bridge)),
            patch("src.agents.brain.dispatch_to_agent", new=AsyncMock()) as mock_dispatch,
        ):
            await brain._run_agent_task(ev.id, "developer", MagicMock(), "work", "", 1, mode="implement")

        mock_dispatch.assert_not_awaited()
        provisioner.ensure_agent.assert_not_awaited()
        provisioner.trigger_spawn.assert_not_awaited()
        assert scheduler._running is False
    finally:
        await drv.close()


def test_f4_context_parts_narrows_system_prefix_to_restart_resume_only() -> None:
    """F4: Only (actor='system', action='restart_resume') renders [SYSTEM]; other system turns stay [AGENT system] with no double prefix."""
    resume_parts = turn_to_parts(
        ConversationTurn(turn=1, actor="system", action="restart_resume", thoughts="Resume now")
    )
    assert resume_parts[0]["text"] == "[SYSTEM]: Resume now"

    prefixed_resume = turn_to_parts(
        ConversationTurn(turn=2, actor="system", action="restart_resume", thoughts="[SYSTEM] already prefixed")
    )
    assert not prefixed_resume[0]["text"].startswith("[SYSTEM]: [SYSTEM]"), (
        f"Unexpected double [SYSTEM] prefix: {prefixed_resume[0]['text']!r}"
    )
    assert prefixed_resume[0]["text"].startswith("[SYSTEM]")

    spoofed = turn_to_parts(
        ConversationTurn(turn=3, actor="system", action="plan_step", thoughts="spoofed role")
    )
    assert spoofed[0]["text"] == "[AGENT system]: spoofed role"

    notif = turn_to_parts(
        ConversationTurn(turn=4, actor="system", action="notification", thoughts="[SYSTEM] evt-123 entered deferred state")
    )
    assert notif[0]["text"] == "[AGENT system]: [SYSTEM] evt-123 entered deferred state"


def _enter_minimal_lifespan_stack(stack: ExitStack, main_mod: Any, fake_redis_client: Any) -> None:
    fake_agent = MagicMock(close=AsyncMock(), connect=AsyncMock())
    stack.enter_context(patch.object(main_mod, "RedisClient", return_value=fake_redis_client))
    stack.enter_context(patch.object(main_mod, "close_redis", AsyncMock()))
    stack.enter_context(patch.object(main_mod, "init_iam_lifespan", AsyncMock()))
    stack.enter_context(patch.object(main_mod, "shutdown_iam_lifespan", AsyncMock()))
    stack.enter_context(patch.object(main_mod, "set_blackboard"))
    stack.enter_context(patch.object(main_mod, "set_archivist"))
    stack.enter_context(patch.object(main_mod, "set_agents"))
    stack.enter_context(patch.object(main_mod, "set_brain"))
    stack.enter_context(patch.object(main_mod, "set_registry_and_bridge"))
    stack.enter_context(patch.object(main_mod, "KARGO_OBSERVER_ENABLED", False))
    stack.enter_context(patch.object(main_mod, "ARGOCD_OBSERVER_ENABLED", False))
    stack.enter_context(patch.object(main_mod, "TIMEKEEPER_ENABLED", False))
    stack.enter_context(patch.object(main_mod, "DEX_ENABLED", False))
    stack.enter_context(patch("src.agents.brain.Brain.start_event_loop", AsyncMock()))
    stack.enter_context(patch("src.agents.brain.Brain.stop_event_loop", AsyncMock()))
    stack.enter_context(patch("src.agents.brain.Brain._warmup_embedding", AsyncMock()))
    stack.enter_context(patch("src.agents.aligner.Aligner", return_value=MagicMock(stop=AsyncMock())))
    stack.enter_context(patch("src.agents.archivist.Archivist"))
    stack.enter_context(patch("src.agents.architect.Architect", return_value=fake_agent))
    stack.enter_context(patch("src.agents.sysadmin.SysAdmin", return_value=fake_agent))
    stack.enter_context(patch("src.agents.developer.Developer", return_value=fake_agent))
    stack.enter_context(patch("src.adapters.dashboard_ws.DashboardWSAdapter"))
    stack.enter_context(patch("src.adapters.spawn_health.KubernetesSpawnHealthAdapter"))


@pytest.mark.asyncio
async def test_c1_3_signal_hook_chains_previous_callable_handler(monkeypatch) -> None:
    """C1-3: Registered shutdown hook calls mark_shutting_down() and chains to previous callable handler."""
    from src import main as main_mod

    drv = BrainLifecycleDriver()
    orig_sigterm = signal.getsignal(signal.SIGTERM)
    orig_sigint = signal.getsignal(signal.SIGINT)
    orig_signal_fn = signal.signal
    prev_calls: list[tuple[int, Any]] = []

    def _spy_prev(sig: int, frame: Any) -> None:
        prev_calls.append((sig, frame))

    registered: dict[int, Any] = {}

    def _spy_signal(sig, handler):
        if sig in (signal.SIGTERM, signal.SIGINT):
            registered[sig] = handler
        return orig_signal_fn(sig, handler)

    monkeypatch.setenv("AGENT_WS_MODE", "reverse")
    monkeypatch.setenv("HEADHUNTER_ENABLED", "false")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "")
    monkeypatch.setenv("SLACK_APP_TOKEN", "")
    monkeypatch.setenv("KG_POSTGRES_URL", "")
    monkeypatch.setenv("JIRA_URL", "")
    monkeypatch.setenv("PULSE_TRACKING_ENABLED", "false")
    fake_redis_client = MagicMock(connect=AsyncMock(return_value=drv.redis), disconnect=AsyncMock())
    try:
        orig_signal_fn(signal.SIGTERM, _spy_prev)
        with ExitStack() as stack:
            _enter_minimal_lifespan_stack(stack, main_mod, fake_redis_client)
            stack.enter_context(patch("signal.signal", side_effect=_spy_signal))
            async with main_mod.lifespan(main_mod.app):
                assert signal.SIGTERM in registered
                fake_frame = object()
                registered[signal.SIGTERM](signal.SIGTERM, fake_frame)
                assert main_mod.app.state.brain._shutting_down is True
                assert prev_calls == [(signal.SIGTERM, fake_frame)]
    finally:
        orig_signal_fn(signal.SIGTERM, orig_sigterm)
        orig_signal_fn(signal.SIGINT, orig_sigint)
        iam_runtime.reset_iam_runtime()
        await drv.close()


@pytest.mark.asyncio
async def test_c1_3_signal_hook_restores_sig_dfl_and_calls_raise_signal(monkeypatch) -> None:
    """C1-3 / R1-5: When previous handler is SIG_DFL, hook restores SIG_DFL and calls signal.raise_signal(sig)."""
    from src import main as main_mod

    drv = BrainLifecycleDriver()
    orig_sigterm = signal.getsignal(signal.SIGTERM)
    orig_sigint = signal.getsignal(signal.SIGINT)
    orig_signal_fn = signal.signal
    registered: dict[int, Any] = {}

    def _spy_signal(sig, handler):
        if sig in (signal.SIGTERM, signal.SIGINT):
            registered[sig] = handler
        return orig_signal_fn(sig, handler)

    monkeypatch.setenv("AGENT_WS_MODE", "reverse")
    monkeypatch.setenv("HEADHUNTER_ENABLED", "false")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "")
    monkeypatch.setenv("SLACK_APP_TOKEN", "")
    monkeypatch.setenv("KG_POSTGRES_URL", "")
    monkeypatch.setenv("JIRA_URL", "")
    monkeypatch.setenv("PULSE_TRACKING_ENABLED", "false")
    fake_redis_client = MagicMock(connect=AsyncMock(return_value=drv.redis), disconnect=AsyncMock())
    try:
        with ExitStack() as stack:
            _enter_minimal_lifespan_stack(stack, main_mod, fake_redis_client)
            stack.enter_context(patch("signal.getsignal", return_value=signal.SIG_DFL))
            stack.enter_context(patch("signal.signal", side_effect=_spy_signal))
            async with main_mod.lifespan(main_mod.app):
                assert signal.SIGTERM in registered
                with (
                    patch("signal.signal") as mock_set_signal,
                    patch("signal.raise_signal") as mock_raise,
                ):
                    registered[signal.SIGTERM](signal.SIGTERM, None)
                assert main_mod.app.state.brain._shutting_down is True
                mock_set_signal.assert_called_once_with(signal.SIGTERM, signal.SIG_DFL)
                mock_raise.assert_called_once_with(signal.SIGTERM)
    finally:
        orig_signal_fn(signal.SIGTERM, orig_sigterm)
        orig_signal_fn(signal.SIGINT, orig_sigint)
        iam_runtime.reset_iam_runtime()
        await drv.close()


@pytest.mark.asyncio
async def test_c1_4_resume_journal_non_private_private_and_journal_error(monkeypatch) -> None:
    """C1-4: Non-private resume writes journal entry, private-tenancy skips journal, and journal errors stay non-fatal."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        ev_pub = _make_event("evt-j-pub", source="headhunter", service="svc-pub")
        ev_priv = _make_event("evt-j-priv", source="chat", service="svc-priv")
        ev_priv.workspace_scope = "private"  # type: ignore[attr-defined]
        ev_priv.workspace_id = "private:alice@example.com"  # type: ignore[attr-defined]
        ev_priv.created_by_email = "alice@example.com"  # type: ignore[attr-defined]
        ev_err = _make_event("evt-j-err", source="headhunter", service="svc-err")

        await drv.seed_event(ev_pub)
        await drv.seed_event(ev_priv)
        await drv.seed_event(ev_err)

        journal_entries: list[tuple[Any, ...]] = []

        async def _spy_journal(*args, **kwargs):
            if args and args[0] == "svc-err":
                raise RuntimeError("journal unavailable")
            journal_entries.append(args)

        drv.bb.append_journal = AsyncMock(side_effect=_spy_journal)  # type: ignore[method-assign]
        brain = drv.make_brain()

        with patch("src.agents.brain.is_tenancy_enforced", return_value=True):
            await brain._cleanup_stale_events()

        assert ("svc-pub", "[evt-j-pub] Resumed after Brain restart (1/2)") in journal_entries
        assert not any("evt-j-priv" in str(entry) for entry in journal_entries)

        queued = set(await drv.queue_items())
        assert {"evt-j-pub", "evt-j-priv", "evt-j-err"}.issubset(queued)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_c1_5_cleanup_stale_events_aborts_on_shutdown_and_skips_finally_requeue(monkeypatch) -> None:
    """C1-5: Shutdown during _cleanup_stale_events skips subsequent eids and skips finally unread-exempt requeue."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev_unread = _make_event(
            "evt-sd-unread",
            source="chat",
            turns=[
                ConversationTurn(turn=1, actor="brain", action="wait", waitingFor="user", thoughts="hi", timestamp=now - 30, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=2, actor="user", action="message", thoughts="reply", timestamp=now - 10, status=MessageStatus.SENT),
            ],
        )
        ev_trigger = _make_event("evt-sd-trigger", source="headhunter")
        ev_after = _make_event("evt-sd-after", source="headhunter")
        await drv.seed_event(ev_unread)
        await drv.seed_event(ev_trigger)
        await drv.seed_event(ev_after)

        brain = drv.make_brain()
        drv.bb.get_active_events = AsyncMock(return_value=["evt-sd-unread", "evt-sd-trigger", "evt-sd-after"])  # type: ignore[method-assign]
        orig_get_event = drv.bb.get_event
        calls = 0

        async def _get_event_with_sigterm(eid: str):
            nonlocal calls
            calls += 1
            # First loop is migration (3 calls); second loop is stale cleanup
            if eid == "evt-sd-trigger" and calls > 3:
                brain.mark_shutting_down()
            return await orig_get_event(eid)

        drv.bb.get_event = _get_event_with_sigterm  # type: ignore[method-assign]

        await brain._cleanup_stale_events()

        queued = set(await drv.queue_items())
        assert "evt-sd-unread" not in queued, "finally unread-exempt requeue must be skipped during shutdown"
        assert "evt-sd-after" not in queued
        persisted_after = await drv.bb.get_event("evt-sd-after")
        assert persisted_after is not None and persisted_after.status == EventStatus.ACTIVE
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_c1_6_brain_tool_context_registers_parallel_task_and_discards_on_done_and_stop() -> None:
    """C1-6: _BrainToolContext.run_agent_task(parallel=True) tracks task in _parallel_tasks, discards on done, cancels on stop."""
    drv = BrainLifecycleDriver()
    try:
        brain = drv.make_brain()
        release = asyncio.Event()

        async def _slow_run(*args, **kwargs):
            await release.wait()

        brain._run_agent_task = _slow_run  # type: ignore[method-assign]
        await brain._tool_ctx.run_agent_task(
            "evt-par-1", "developer", MagicMock(), "task", "", 1, parallel=True,
        )
        assert len(brain._parallel_tasks) == 1
        par_task = next(iter(brain._parallel_tasks))
        assert "evt-par-1" not in brain._active_tasks

        # Quick completion discards task automatically via done-callback
        release.set()
        await asyncio.wait_for(par_task, timeout=1.0)
        await asyncio.sleep(0)
        assert par_task not in brain._parallel_tasks

        # Pending parallel task is cancelled by stop_event_loop and discarded
        hang = asyncio.Event()

        async def _hang_run(*args, **kwargs):
            await hang.wait()

        brain._run_agent_task = _hang_run  # type: ignore[method-assign]
        await brain._tool_ctx.run_agent_task(
            "evt-par-2", "developer", MagicMock(), "task", "", 2, parallel=True,
        )
        assert len(brain._parallel_tasks) == 1
        hung_task = next(iter(brain._parallel_tasks))
        await asyncio.sleep(0)
        await brain.stop_event_loop()
        assert hung_task.cancelled()
        assert hung_task not in brain._parallel_tasks
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_f5_resume_revoke_event_tasks_error_and_missing_method_warn_and_continue(monkeypatch, caplog) -> None:
    """F5: revoke_event_tasks runtime error OR missing method logs warning (no silent getattr skip) and resumes."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")

    class _RaisingPort:
        async def revoke_event_tasks(self, event_id: str) -> int:
            raise RuntimeError("redis revoke boom")

    class _MissingMethodPort:
        pass

    for label, port in (("raising", _RaisingPort()), ("missing", _MissingMethodPort())):
        drv = BrainLifecycleDriver()
        try:
            ev = _make_event(f"evt-f5-{label}", source="headhunter")
            await drv.seed_event(ev)
            brain = drv.make_brain(install_token_port=False)
            iam_runtime.set_task_token_port(port)  # type: ignore[arg-type]

            caplog.clear()
            with caplog.at_level(logging.WARNING, logger="src.agents.brain"):
                await brain._cleanup_stale_events()

            assert any(
                "Failed to revoke task tokens on resume" in rec.message and ev.id in rec.message
                for rec in caplog.records
            ), f"Expected warning log for {label} token port, got: {[r.message for r in caplog.records]}"
            assert await drv.queue_items() == [ev.id]
            persisted = await drv.bb.get_event(ev.id)
            assert persisted is not None
            assert any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
        finally:
            await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("resume_flag", ["true", "false"])
async def test_f6_cleanup_stale_events_skips_live_active_task(monkeypatch, resume_flag: str) -> None:
    """F6: _cleanup_stale_events skips any eid with a live (not done) task in _active_tasks in both branches."""
    _configure_resume_env(monkeypatch, enabled=resume_flag, max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event(f"evt-live-{resume_flag}", source="headhunter")
        await drv.seed_event(ev, with_session=True, with_tokens=True)
        drv.tok_adapter.revoke_event_tasks = AsyncMock(return_value=1)  # type: ignore[method-assign]
        drv.tok_adapter.revoke_event = AsyncMock()  # type: ignore[method-assign]
        brain = drv.make_brain()

        live_task = asyncio.create_task(asyncio.sleep(60))
        brain._active_tasks[ev.id] = live_task
        try:
            await brain._cleanup_stale_events()
        finally:
            live_task.cancel()
            await asyncio.gather(live_task, return_exceptions=True)

        assert await drv.queue_items() == [], f"Live task event must not be requeued (resume={resume_flag})"
        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None and persisted.status == EventStatus.ACTIVE
        assert not any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
        drv.tok_adapter.revoke_event_tasks.assert_not_awaited()
        drv.tok_adapter.revoke_event.assert_not_awaited()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_slack_quiet_cache_capped_at_4096() -> None:
    """LOW (R1-7/C4-8): _quiet_cache clears when exceeding 4096 entries during negative caching."""
    mock_redis = MagicMock()
    mock_redis.get = AsyncMock(return_value=None)
    sc = _make_minimal_slack_channel(redis=mock_redis)
    sc._quiet_cache = {f"evt-old-{i}": False for i in range(4096)}

    assert await sc._is_quiet_event("evt-new-4097") is False
    assert len(sc._quiet_cache) <= 4096
    assert sc._quiet_cache.get("evt-new-4097") is False


# ---------------------------------------------------------------------------
# Round 2 PR #420 Review Fix Specifications (T2, T3, T5, H1, H2, H3, M1, M2, M5, M7, L6)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t2_resume_count_one_with_max_two_resumes_and_appends_2_of_2(monkeypatch) -> None:
    """T2: With BRAIN_MAX_RESTART_RESUMES='2', resume_count==1 resumes and appends 'resume 2/2'."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev = _make_event(
            "evt-t2-second",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 120),
                ConversationTurn(turn=2, actor="brain", action="triage", thoughts="triaged", timestamp=now - 90),
                _make_resume_turn(3, attempt=1, max_resumes=2, ts=now - 45),
            ],
        )
        await drv.seed_event(ev, with_session=True, with_tokens=True)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert await drv.queue_items() == ["evt-t2-second"]
        persisted = await drv.bb.get_event("evt-t2-second")
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        resume_turns = [t for t in persisted.conversation if t.actor == "system" and t.action == "restart_resume"]
        assert len(resume_turns) == 2
        assert "resume 2/2" in (resume_turns[-1].thoughts or "")
        assert drv.hh_feedback_calls == []
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t3_scan_enforces_error_backoff_with_interleaved_restart_resume() -> None:
    """T3: _scan_active_for_reconcile keeps trailing-error exponential backoff across interleaved restart_resume."""
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev = _make_event(
            "evt-t3-backoff",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 120, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=2, actor="brain", action="error", thoughts="boom 1", timestamp=now - 90, status=MessageStatus.EVALUATED),
                _make_resume_turn(3, attempt=1, max_resumes=2, ts=now - 60),
                ConversationTurn(turn=4, actor="brain", action="error", thoughts="boom 2", timestamp=now - 30, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=5, actor="headhunter", action="comment", thoughts="new", timestamp=now - 10, status=MessageStatus.DELIVERED),
            ],
        )
        # Put resume between the two brain.error turns at the tail
        ev.conversation.pop()  # remove trailing delivered turn so errors stay trailing
        await drv.seed_event(ev)
        brain = drv.make_brain()
        brain._last_error_retry[ev.id] = now - 10.0  # < 60.0s backoff for 2 trailing errors

        to_enqueue = await brain._scan_active_for_reconcile()
        assert to_enqueue == []
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t3_scan_triggers_jarvis_transient_handoff_with_interleaved_restart_resume() -> None:
    """T3: 3 trailing transient brain.error turns with interleaved restart_resume trigger JARVIS handoff."""
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev = _make_event(
            "evt-t3-transient",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 150, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=2, actor="brain", action="error", thoughts=f"{TRANSIENT_ERROR_TAG}: 503 unavailable", timestamp=now - 120, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=3, actor="brain", action="error", thoughts=f"{TRANSIENT_ERROR_TAG}: 503 unavailable", timestamp=now - 90, status=MessageStatus.EVALUATED),
                _make_resume_turn(4, attempt=1, max_resumes=2, ts=now - 60),
                ConversationTurn(turn=5, actor="brain", action="error", thoughts=f"{TRANSIENT_ERROR_TAG}: 503 unavailable", timestamp=now - 30, status=MessageStatus.EVALUATED),
            ],
        )
        await drv.seed_event(ev)
        brain = drv.make_brain()
        brain._handoff_transient_error_to_jarvis = AsyncMock(return_value=True)  # type: ignore[method-assign]
        brain._escalate_to_human = AsyncMock()  # type: ignore[method-assign]

        to_enqueue = await brain._scan_active_for_reconcile()
        assert to_enqueue == []
        brain._handoff_transient_error_to_jarvis.assert_awaited_once()
        brain._escalate_to_human.assert_not_awaited()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t3_scan_triggers_thinking_loop_guard_with_interleaved_restart_resume() -> None:
    """T3: 2 trailing brain.thoughts turns with interleaved restart_resume trip the thinking loop guard."""
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev = _make_event(
            "evt-t3-thoughts",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 200, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=2, actor="brain", action="thoughts", thoughts="pondering 1", timestamp=now - 150, status=MessageStatus.EVALUATED),
                _make_resume_turn(3, attempt=1, max_resumes=2, ts=now - 120),
                ConversationTurn(turn=4, actor="brain", action="thoughts", thoughts="pondering 2", timestamp=now - 90, status=MessageStatus.EVALUATED),
            ],
        )
        await drv.seed_event(ev)
        brain = drv.make_brain()
        brain._last_processed[ev.id] = now - 120.0  # > 60s and < 1800s

        to_enqueue = await brain._scan_active_for_reconcile()
        assert to_enqueue == []
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t5_resumed_event_popped_from_queue_executes_process_event(monkeypatch) -> None:
    """T5: A resumed event popped from Redis queue runs process_event cleanly."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-t5-dequeue", source="headhunter")
        await drv.seed_event(ev, with_session=True)
        brain = drv.make_brain()
        brain._adapter = MagicMock()
        brain._process_with_llm = AsyncMock(return_value=False)  # type: ignore[method-assign]

        await brain._cleanup_stale_events()
        popped = await drv.bb.dequeue_event()
        assert popped == "evt-t5-dequeue"

        await brain.process_event(popped)
        brain._process_with_llm.assert_awaited_once()
        persisted = await drv.bb.get_event("evt-t5-dequeue")
        assert persisted is not None
        assert any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t5_requeue_failure_after_append_turn_recovered_by_scan(monkeypatch) -> None:
    """T5: If _requeue_atomic fails after append_turn, event stays ACTIVE with SENT resume turn and scan enqueues it."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-t5-requeue-fail", source="headhunter")
        await drv.seed_event(ev)
        brain = drv.make_brain()

        orig_pipeline = drv.redis.pipeline
        orig_lpush = drv.redis.lpush

        def _failing_pipeline(*args, **kwargs):
            pipe = orig_pipeline(*args, **kwargs)
            orig_pipe_lpush = pipe.lpush
            orig_execute = pipe.execute
            saw_queue_push = False

            def _spy_pipe_lpush(key, *values):
                nonlocal saw_queue_push
                if key == drv.bb.EVENT_QUEUE:
                    saw_queue_push = True
                return orig_pipe_lpush(key, *values)

            async def _maybe_fail_execute(*e_args, **e_kwargs):
                if saw_queue_push:
                    raise RedisError("simulated LPUSH failure")
                return await orig_execute(*e_args, **e_kwargs)

            pipe.lpush = _spy_pipe_lpush
            pipe.execute = _maybe_fail_execute
            return pipe

        drv.redis.pipeline = _failing_pipeline  # type: ignore[method-assign]
        drv.redis.lpush = AsyncMock(side_effect=RedisError("simulated fallback LPUSH failure"))  # type: ignore[method-assign]

        await brain._cleanup_stale_events()

        # Restore Redis so inspection works cleanly
        drv.redis.pipeline = orig_pipeline  # type: ignore[method-assign]
        drv.redis.lpush = orig_lpush  # type: ignore[method-assign]

        assert await drv.queue_items() == []
        persisted = await drv.bb.get_event("evt-t5-requeue-fail")
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        resume_turns = [t for t in persisted.conversation if t.actor == "system" and t.action == "restart_resume"]
        assert len(resume_turns) == 1
        assert resume_turns[0].status == MessageStatus.SENT

        to_enqueue = await brain._scan_active_for_reconcile()
        assert to_enqueue == ["evt-t5-requeue-fail"]
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_h1_startup_resume_lists_unreturned_routed_agents_and_omits_returned(monkeypatch) -> None:
    """H1: Resume notice lists dead pre-restart dispatches only when routed agent has not returned."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev_dead = _make_event(
            "evt-h1-dead",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 60),
                ConversationTurn(turn=2, actor="brain", action="route", selectedAgents=["developer", "qe"], thoughts="dispatch", timestamp=now - 30),
                ConversationTurn(turn=3, actor="qe", action="execute", result="qe done", timestamp=now - 15),
            ],
        )
        ev_done = _make_event(
            "evt-h1-done",
            source="headhunter",
            turns=[
                ConversationTurn(turn=1, actor="headhunter", action="investigate", thoughts="init", timestamp=now - 60),
                ConversationTurn(turn=2, actor="brain", action="route", taskForAgent={"agent": "developer"}, thoughts="dispatch", timestamp=now - 30),
                ConversationTurn(turn=3, actor="developer", action="execute", result="dev done", timestamp=now - 15),
            ],
        )
        await drv.seed_event(ev_dead)
        await drv.seed_event(ev_done)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        dead_doc = await drv.bb.get_event("evt-h1-dead")
        done_doc = await drv.bb.get_event("evt-h1-done")
        assert dead_doc is not None and done_doc is not None

        dead_resume = [t for t in dead_doc.conversation if t.actor == "system" and t.action == "restart_resume"][-1]
        assert "Pre-restart dispatch(es) no longer running: developer" in (dead_resume.thoughts or "")
        assert "qe" not in (dead_resume.thoughts or "").split("no longer running:", 1)[1]

        done_resume = [t for t in done_doc.conversation if t.actor == "system" and t.action == "restart_resume"][-1]
        assert "Pre-restart dispatch(es) no longer running:" not in (done_resume.thoughts or "")
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_h1_handle_wait_for_agent_reports_unreturned_vs_delivered() -> None:
    """H1: handle_wait_for_agent distinguishes dead unreturned dispatches from completed agents."""
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev_dead = _make_event(
            "evt-h1-wait-dead",
            turns=[
                ConversationTurn(turn=1, actor="brain", action="route", selectedAgents=["developer"], thoughts="go", timestamp=now - 30),
            ],
        )
        ev_done = _make_event(
            "evt-h1-wait-done",
            turns=[
                ConversationTurn(turn=1, actor="brain", action="route", selectedAgents=["developer"], thoughts="go", timestamp=now - 30),
                ConversationTurn(turn=2, actor="developer", action="execute", result="done", timestamp=now - 10),
            ],
        )
        await drv.seed_event(ev_dead)
        await drv.seed_event(ev_done)

        recorded: dict[str, list[ConversationTurn]] = {"evt-h1-wait-dead": [], "evt-h1-wait-done": []}

        def _make_ctx() -> MagicMock:
            ctx = MagicMock()
            ctx.get_active_agent_for_event.return_value = None
            ctx.get_blackboard.return_value = drv.bb

            async def _rec(eid: str, turn: ConversationTurn) -> None:
                recorded[eid].append(turn)

            ctx.append_and_broadcast = AsyncMock(side_effect=_rec)
            return ctx

        ctx = _make_ctx()
        assert await handle_wait_for_agent(ctx, "evt-h1-wait-dead", {}, None) is False
        assert await handle_wait_for_agent(ctx, "evt-h1-wait-done", {}, None) is False

        assert "did NOT deliver results" in (recorded["evt-h1-wait-dead"][0].thoughts or "")
        assert "developer" in (recorded["evt-h1-wait-dead"][0].thoughts or "")
        assert "already delivered results above" in (recorded["evt-h1-wait-done"][0].thoughts or "")
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("end_mode", ["disconnect", "cancel"])
async def test_h2_dispatch_to_agent_salvages_callback_on_disconnect_and_cancel(end_mode: str) -> None:
    """H2: dispatch_to_agent populates meta_out.salvaged_callback on non-retryable disconnect and CancelledError."""
    registry = AgentRegistry()
    bridge = TaskBridge()
    fake_ws = MagicMock()
    sent_task_id: list[str] = []

    async def _send_json(frame: dict) -> None:
        sent_task_id.append(frame["task_id"])

    fake_ws.send_json = AsyncMock(side_effect=_send_json)
    await registry.register(
        agent_id="dev-h2",
        role="developer",
        ws=fake_ws,
        capabilities=["implement"],
        cli="claude",
        model="claude-sonnet-4",
        ephemeral=False,
    )
    meta = DispatchMeta()
    task = asyncio.create_task(
        dispatch_to_agent(
            registry=registry,
            bridge=bridge,
            event_id="evt-h2-d",
            role="developer",
            task="work",
            event_md_path="",
            meta_out=meta,
        )
    )
    for _ in range(20):
        if sent_task_id:
            break
        await asyncio.sleep(0)
    assert sent_task_id
    tid = sent_task_id[0]
    bridge.put(tid, {"type": "partial_result", "content": "saved deliverable via callback"})
    await asyncio.sleep(0.01)

    if end_mode == "disconnect":
        bridge.put_error(tid, "Agent disconnected")
        res, _sid = await task
        assert res.startswith("Error:")
        assert meta.salvaged_callback == "saved deliverable via callback"
    else:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert meta.salvaged_callback == "saved deliverable via callback"


@pytest.mark.asyncio
@pytest.mark.parametrize("end_mode", ["disconnect", "cancel"])
async def test_h2_consume_wake_task_salvages_callback_on_disconnect_and_cancel(end_mode: str) -> None:
    """H2: consume_wake_task populates meta_out.salvaged_callback on non-retryable disconnect and CancelledError."""
    registry = AgentRegistry()
    bridge = TaskBridge()
    task_id = f"wake-h2-{end_mode}"
    bridge.create_queue(task_id)
    meta = DispatchMeta()

    task = asyncio.create_task(
        consume_wake_task(
            bridge=bridge,
            registry=registry,
            agent_id="dev-wake-h2",
            task_id=task_id,
            event_id="evt-h2-w",
            role="developer",
            meta_out=meta,
        )
    )
    await asyncio.sleep(0)
    bridge.put(task_id, {"type": "partial_result", "content": "saved wake deliverable"})
    await asyncio.sleep(0.01)

    if end_mode == "disconnect":
        bridge.put_error(task_id, "Agent disconnected")
        res, _sid = await task
        assert res.startswith("Error:")
        assert meta.salvaged_callback == "saved wake deliverable"
    else:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert meta.salvaged_callback == "saved wake deliverable"


@pytest.mark.asyncio
@pytest.mark.parametrize("end_mode", ["disconnect", "cancel"])
async def test_h2_run_agent_task_and_handle_wake_task_persist_salvaged_callback_on_shutdown(end_mode: str) -> None:
    """H2: _run_agent_task and handle_wake_task persist meta.salvaged_callback on shutdown disconnect & cancel."""
    drv = BrainLifecycleDriver()
    try:
        # 1. _run_agent_task
        ev1 = _make_event(f"evt-h2-run-{end_mode}")
        await drv.seed_event(ev1)
        brain1 = drv.make_brain()
        brain1._ws_mode = "reverse"

        async def _fake_dispatch(*args, meta_out=None, **kwargs):
            brain1.mark_shutting_down()
            if meta_out is not None:
                meta_out.salvaged_callback = "salvaged run deliverable"
            if end_mode == "cancel":
                raise asyncio.CancelledError()
            return "Error: Agent disconnected", None

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(AgentRegistry(), TaskBridge())),
            patch("src.agents.brain.dispatch_to_agent", side_effect=_fake_dispatch),
        ):
            if end_mode == "cancel":
                with pytest.raises(asyncio.CancelledError):
                    await brain1._run_agent_task(ev1.id, "developer", MagicMock(), "work", "", 1, mode="implement")
            else:
                await brain1._run_agent_task(ev1.id, "developer", MagicMock(), "work", "", 1, mode="implement")

        doc1 = await drv.bb.get_event(ev1.id)
        assert doc1 is not None
        assert any(
            t.actor == "developer" and t.action == "execute" and "salvaged run deliverable" in (t.result or "")
            for t in doc1.conversation
        )

        # 2. handle_wake_task
        ev2 = _make_event(f"evt-h2-wake-{end_mode}")
        await drv.seed_event(ev2)
        brain2 = drv.make_brain()

        async def _fake_consume(*args, meta_out=None, **kwargs):
            brain2.mark_shutting_down()
            if meta_out is not None:
                meta_out.salvaged_callback = "salvaged wake deliverable"
            if end_mode == "cancel":
                raise asyncio.CancelledError()
            return "Error: Agent disconnected", None

        data = {"event_id": ev2.id, "role": "developer", "task_id": f"wake-sal-{end_mode}", "mode": "implement"}
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(AgentRegistry(), TaskBridge())),
            patch("src.agents.dispatch.consume_wake_task", side_effect=_fake_consume),
        ):
            if end_mode == "cancel":
                with pytest.raises(asyncio.CancelledError):
                    await brain2.handle_wake_task(data, "dev-pod-1")
            else:
                await brain2.handle_wake_task(data, "dev-pod-1")

        doc2 = await drv.bb.get_event(ev2.id)
        assert doc2 is not None
        assert any(
            t.actor == "developer" and t.action == "execute" and "salvaged wake deliverable" in (t.result or "")
            for t in doc2.conversation
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_h3_persist_agent_result_on_shutdown_all_variants() -> None:
    """H3: _persist_agent_result_on_shutdown handles question, agent_busy, cancel, short message, and plan+jenkins_retrigger."""
    drv = BrainLifecycleDriver()
    try:
        brain = drv.make_brain()
        brain._scheduler = SimpleNamespace(enqueue=MagicMock())

        # 1. question
        ev_q = _make_event("evt-h3-q")
        await drv.seed_event(ev_q)
        q_payload = json.dumps({"type": "question", "message": "Which branch?", "requestingAgent": "architect"})
        assert await brain._persist_agent_result_on_shutdown(ev_q.id, "developer", q_payload, "sess-q", ev_q, "implement") is True
        doc_q = await drv.bb.get_event(ev_q.id)
        assert doc_q is not None
        q_turn = doc_q.conversation[-1]
        assert q_turn.action == "question"
        assert q_turn.thoughts == "Which branch?"
        assert q_turn.requestingAgent == "architect"
        assert (await drv.session_store.get(ev_q.id, "developer")).session_id == "sess-q"

        # 2. agent_busy (is_wake=False persists; is_wake=True skips)
        ev_b = _make_event("evt-h3-busy")
        await drv.seed_event(ev_b)
        b_payload = json.dumps({"type": "agent_busy", "message": "busy right now"})
        assert await brain._persist_agent_result_on_shutdown(ev_b.id, "developer", b_payload, "sess-b", ev_b, "implement", is_wake=False) is True
        doc_b = await drv.bb.get_event(ev_b.id)
        assert doc_b is not None and doc_b.conversation[-1].action == "busy"
        assert doc_b.conversation[-1].thoughts == "busy right now"

        ev_bw = _make_event("evt-h3-busy-wake")
        await drv.seed_event(ev_bw)
        assert await brain._persist_agent_result_on_shutdown(ev_bw.id, "developer", b_payload, "sess-bw", ev_bw, "implement", is_wake=True) is False
        doc_bw = await drv.bb.get_event(ev_bw.id)
        assert doc_bw is not None and not any(t.actor == "developer" for t in doc_bw.conversation)

        # 3. Cancelled by Brain -> action="cancel", NO session saved
        ev_c = _make_event("evt-h3-cancel")
        await drv.seed_event(ev_c)
        assert await brain._persist_agent_result_on_shutdown(ev_c.id, "developer", "Cancelled by Brain", "sess-c", ev_c, "implement") is True
        doc_c = await drv.bb.get_event(ev_c.id)
        assert doc_c is not None and doc_c.conversation[-1].action == "cancel"
        assert await drv.session_store.get(ev_c.id, "developer") is None

        # 4. Short mode="message" reply -> no turn persisted, session still saved
        ev_m = _make_event("evt-h3-short-msg")
        await drv.seed_event(ev_m)
        assert await brain._persist_agent_result_on_shutdown(ev_m.id, "developer", "ok thanks", "sess-m", ev_m, "message") is False
        doc_m = await drv.bb.get_event(ev_m.id)
        assert doc_m is not None and not any(t.actor == "developer" for t in doc_m.conversation)
        assert (await drv.session_store.get(ev_m.id, "developer")).session_id == "sess-m"

        # 5. YAML frontmatter plan + jenkins_retrigger -> action="plan", cooldown SET, no broadcast/enqueue
        ev_p = _make_event("evt-h3-plan")
        await drv.seed_event(ev_p)
        plan_md = (
            "---\n"
            "reasoning: Fix flake then retrigger\n"
            "steps:\n"
            "  - id: s1\n"
            "    agent: developer\n"
            "    summary: Check build\n"
            "jenkins_retrigger:\n"
            "  build_number: 42\n"
            "  wrapper_job: wrap-job\n"
            "---\n"
            "Plan body here."
        )
        assert await brain._persist_agent_result_on_shutdown(ev_p.id, "developer", plan_md, "sess-p", ev_p, "implement") is True
        doc_p = await drv.bb.get_event(ev_p.id)
        assert doc_p is not None
        p_turn = doc_p.conversation[-1]
        assert p_turn.action == "plan"
        assert isinstance(p_turn.taskForAgent, dict)
        assert p_turn.taskForAgent.get("reasoning") == "Fix flake then retrigger"
        assert p_turn.taskForAgent.get("steps") == [{"id": "s1", "agent": "developer", "summary": "Check build"}]
        assert await drv.redis.get(jenkins_retrigger_cooldown_key("wrap-job")) == ev_p.id
        assert drv.broadcasts == []
        brain._scheduler.enqueue.assert_not_called()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_m1_wait_for_user_followed_by_aligner_confirm_stays_parked(monkeypatch) -> None:
    """M1: Event with brain.wait(waitingFor='user') followed by aligner.confirm stays parked."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        ev = _make_event(
            "evt-m1-parked",
            source="chat",
            turns=[
                ConversationTurn(turn=1, actor="user", action="message", thoughts="question", timestamp=now - 120, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=2, actor="brain", action="wait", waitingFor="user", thoughts="waiting", timestamp=now - 90, status=MessageStatus.EVALUATED),
                ConversationTurn(turn=3, actor="aligner", action="confirm", thoughts="confirmed", timestamp=now - 60, status=MessageStatus.EVALUATED),
            ],
        )
        await drv.seed_event(ev)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert ev.id in brain._waiting_for_user
        assert await drv.queue_items() == []
        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        assert not any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Round 3 PR #420 Review Fix Specifications (P3, P5)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_p3_wait_for_user_followed_by_headhunter_evidence_resumes(monkeypatch) -> None:
    """P3: brain.wait(waitingFor='user') followed by headhunter.evidence is NOT parked and resumes on restart."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="user", action="message", thoughts="check PR", timestamp=now - 120, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=2, actor="brain", action="wait", waitingFor="user", thoughts="waiting", timestamp=now - 90, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=3, actor="headhunter", action="evidence", thoughts="new CI evidence", timestamp=now - 60, status=MessageStatus.EVALUATED),
        ]
        assert _find_unanswered_user_park(turns) is None

        ev = _make_event("evt-p3-hh-evidence", source="headhunter", turns=turns)
        await drv.seed_event(ev)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert ev.id not in brain._waiting_for_user
        assert await drv.queue_items() == [ev.id]
        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        assert any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
    finally:
        await drv.close()


def test_p3_find_unanswered_user_park_respects_allow_headhunter_evidence_false() -> None:
    """P3: allow_headhunter_evidence=False keeps the park turn on headhunter.evidence (WAITING_APPROVAL boundary)."""
    now = time.time()
    wait_turn = ConversationTurn(
        turn=2, actor="brain", action="wait", waitingFor="user", thoughts="approve?", timestamp=now - 90, status=MessageStatus.EVALUATED,
    )
    turns = [
        ConversationTurn(turn=1, actor="user", action="message", thoughts="deploy", timestamp=now - 120, status=MessageStatus.EVALUATED),
        wait_turn,
        ConversationTurn(turn=3, actor="headhunter", action="evidence", thoughts="new evidence", timestamp=now - 60, status=MessageStatus.EVALUATED),
    ]
    assert _find_unanswered_user_park(turns, allow_headhunter_evidence=False) is wait_turn
    assert _find_unanswered_user_park(turns, allow_headhunter_evidence=True) is None


@pytest.mark.asyncio
async def test_p3_wait_for_user_followed_by_developer_execute_resumes(monkeypatch) -> None:
    """P3: brain.wait(waitingFor='user') followed by developer.execute is NOT parked and resumes on restart."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="user", action="message", thoughts="fix bug", timestamp=now - 120, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=2, actor="brain", action="wait", waitingFor="user", thoughts="waiting", timestamp=now - 90, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=3, actor="developer", action="execute", result="patch applied", timestamp=now - 60, status=MessageStatus.EVALUATED),
        ]
        assert _find_unanswered_user_park(turns) is None

        ev = _make_event("evt-p3-dev-execute", source="chat", turns=turns)
        await drv.seed_event(ev)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert ev.id not in brain._waiting_for_user
        assert await drv.queue_items() == [ev.id]
        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        assert any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_p3_t4m_wait_for_user_followed_by_evaluated_user_message_not_parked(monkeypatch) -> None:
    """P3 (T4m): brain.wait(waitingFor='user') followed by evaluated user.message is NOT parked and resumes."""
    _configure_resume_env(monkeypatch, enabled="true", max_resumes="2", max_age="3600")
    drv = BrainLifecycleDriver()
    try:
        now = time.time()
        turns = [
            ConversationTurn(turn=1, actor="user", action="message", thoughts="first question", timestamp=now - 120, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=2, actor="brain", action="wait", waitingFor="user", thoughts="waiting", timestamp=now - 90, status=MessageStatus.EVALUATED),
            ConversationTurn(turn=3, actor="user", action="message", thoughts="answered already", timestamp=now - 60, status=MessageStatus.EVALUATED),
        ]
        assert _find_unanswered_user_park(turns) is None

        ev = _make_event("evt-p3-user-eval", source="chat", turns=turns)
        await drv.seed_event(ev)
        brain = drv.make_brain()

        await brain._cleanup_stale_events()

        assert ev.id not in brain._waiting_for_user
        assert await drv.queue_items() == [ev.id]
        persisted = await drv.bb.get_event(ev.id)
        assert persisted is not None
        assert persisted.status == EventStatus.ACTIVE
        assert any(t.actor == "system" and t.action == "restart_resume" for t in persisted.conversation)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_m2_mark_shutting_down_stops_triggers_and_scan_returns_empty() -> None:
    """M2: mark_shutting_down() sets _running=False on triggers and _scan_active_for_reconcile returns []."""
    drv = BrainLifecycleDriver()
    try:
        ev = _make_event("evt-m2-scan", source="headhunter")
        await drv.seed_event(ev)
        brain = drv.make_brain()
        t1 = SimpleNamespace(_running=True)
        t2 = SimpleNamespace(_running=True)
        brain._scheduler = SimpleNamespace(_running=True, _triggers=[t1, t2])

        brain.mark_shutting_down()
        assert brain._scheduler._running is False
        assert t1._running is False
        assert t2._running is False
        assert await brain._scan_active_for_reconcile() == []
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_m5_signal_handlers_restored_on_non_iam_startup_failure(monkeypatch) -> None:
    """M5: Signal handlers are restored when a non-IAM startup component (SlackChannel.start) raises."""
    from src import main as main_mod

    drv = BrainLifecycleDriver()
    orig_sigterm = signal.getsignal(signal.SIGTERM)
    orig_sigint = signal.getsignal(signal.SIGINT)
    monkeypatch.setenv("AGENT_WS_MODE", "reverse")
    monkeypatch.setenv("HEADHUNTER_ENABLED", "false")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-test")
    monkeypatch.setenv("SLACK_ACCESS_ENABLED", "false")
    monkeypatch.setenv("KG_POSTGRES_URL", "")
    monkeypatch.setenv("JIRA_URL", "")
    monkeypatch.setenv("PULSE_TRACKING_ENABLED", "false")
    monkeypatch.setenv("NIGHTWATCHER_ENABLED", "false")
    monkeypatch.setenv("JENKINS_OBSERVER_ENABLED", "false")

    fake_redis_client = MagicMock(connect=AsyncMock(return_value=drv.redis), disconnect=AsyncMock())
    fake_slack = MagicMock(start=AsyncMock(side_effect=RuntimeError("Slack boom")), stop=AsyncMock(), broadcast_handler=AsyncMock())
    try:
        with ExitStack() as stack:
            _enter_minimal_lifespan_stack(stack, main_mod, fake_redis_client)
            stack.enter_context(patch("src.channels.slack.SlackChannel", return_value=fake_slack))
            with pytest.raises(RuntimeError, match="Slack boom"):
                async with main_mod.lifespan(main_mod.app):
                    pass

        assert signal.getsignal(signal.SIGTERM) == orig_sigterm
        assert signal.getsignal(signal.SIGINT) == orig_sigint
    finally:
        signal.signal(signal.SIGTERM, orig_sigterm)
        signal.signal(signal.SIGINT, orig_sigint)
        iam_runtime.reset_iam_runtime()
        await drv.close()


def test_m7_helm_renders_termination_grace_period_75() -> None:
    """M7 / P5: helm renders terminationGracePeriodSeconds: 75 and Dockerfile sets graceful shutdown 25s (5+25+15+10=55 < 75)."""
    helm = HelmTemplateDriver()
    pod_spec = helm.render_deployment_pod_spec(release="darwin")
    assert pod_spec.get("terminationGracePeriodSeconds") == 75
    dockerfile_text = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert '"--timeout-graceful-shutdown", "25"' in dockerfile_text


@pytest.mark.asyncio
async def test_m7_stop_event_loop_bounds_hanging_scheduler_stop(caplog) -> None:
    """M7: stop_event_loop bounds hanging scheduler.stop() with timeout=15.0 and continues cleanup."""
    drv = BrainLifecycleDriver()
    try:
        brain = drv.make_brain()
        hang = asyncio.Event()

        async def _hang_stop() -> None:
            await hang.wait()

        brain._scheduler = SimpleNamespace(stop=_hang_stop, _running=True, _triggers=[])
        captured_wait_for_timeouts: list[Any] = []
        real_wait_for = asyncio.wait_for

        async def _fast_wait_for(aw, timeout=None):
            captured_wait_for_timeouts.append(timeout)
            return await real_wait_for(aw, timeout=0.05)

        caplog.clear()
        with (
            caplog.at_level(logging.WARNING, logger="src.agents.brain"),
            patch("src.agents.brain.asyncio.wait_for", side_effect=_fast_wait_for),
        ):
            await brain.stop_event_loop()

        assert captured_wait_for_timeouts == [15.0]
        assert any("Scheduler stop timed out after 15.0s" in rec.message for rec in caplog.records)
        hang.set()
    finally:
        await drv.close()
