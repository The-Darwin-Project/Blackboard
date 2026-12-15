# BlackBoard/tests/test_vmer_2507_round9_regressions.py
# @ai-rules:
# 1. [Purpose]: 4-Layer Farley ATDD executable specifications for VMER-2507 Round-9..Round-12 findings
#    (R9-H2, R9-M3, R9-L2, R9-L3, R10-M1..M3, R10-L1, R10-L3, R11-M1, R11-M2, R11-L1, R12-M2, R12-L1).
# 2. [Constraint]: Zero live Redis, WebSocket, Tekton, or LLM calls; uses FakeRedis, TaskTokenRedisAdapter,
#    AgentRegistry, TaskBridge, and in-memory AsyncMock WebSocket doubles.
# 3. [Gotcha]: Always reset iam_runtime in teardown and never modify production files from test specs.
"""4-Layer ATDD executable specifications for VMER-2507 Round-9 regressions."""
from __future__ import annotations

import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from fastapi import WebSocketDisconnect
from redis.exceptions import RedisError

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.agent_ws_handler import agent_websocket_handler
from src.agents.brain import Brain, MAX_AGENT_ERROR_STREAK, _ROLE_MODEL_MAP
from src.agents.dispatch import RETRYABLE_SENTINEL, dispatch_to_agent, send_cancel
from src.agents.ephemeral_provisioner import INFRA_SENTINEL
from src.agents.handlers_dispatch import handle_message_agent, handle_reply_to_agent
from src.agents.pod_poison import MAX_POISON_RECYCLES
from src.agents.task_bridge import TaskBridge
from src.iam import runtime as iam_runtime
from src.models import EventDocument, EventInput, EventStatus
from src.state.blackboard import BlackboardState

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers & Layer 2: DSL Helpers
# ---------------------------------------------------------------------------


def _register_frame(
    agent_id: str,
    *,
    role: str = "developer",
    event_id: str | None = None,
    ephemeral: bool = False,
    pod_name: str = "",
    reg_nonce: str | None = None,
) -> dict:
    frame: dict = {
        "type": "register",
        "agent_id": agent_id,
        "role": role,
        "cli": "claude",
        "model": "claude-sonnet-5",
        "capabilities": ["code"],
        "ephemeral": ephemeral,
    }
    if event_id is not None:
        frame["event_id"] = event_id
    if pod_name:
        frame["pod_name"] = pod_name
    if reg_nonce is not None:
        frame["reg_nonce"] = reg_nonce
    return frame


class FakeAgentWS:
    """In-memory WebSocket double capturing sent frames and close codes/reasons."""

    def __init__(self, recv_frames: list | None = None) -> None:
        self.sent: list[dict] = []
        self.closes: list[tuple[int, str]] = []
        self._recv_frames = list(recv_frames) if recv_frames is not None else []
        self.receive_json = AsyncMock(side_effect=[*self._recv_frames, WebSocketDisconnect()])

    async def send_json(self, payload: dict) -> None:
        self.sent.append(dict(payload))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closes.append((code, reason))


class Round9Driver:
    """Protocol driver bridging FakeRedis, TaskTokenRedisAdapter, Registry, Bridge, and WS."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.adapter = TaskTokenRedisAdapter(self.redis)
        self.bb = BlackboardState(self.redis)
        self.session_store = AgentSessionStore(self.redis)
        self.registry = AgentRegistry()
        self.bridge = TaskBridge()

    def install_runtime_port(self, port=None) -> None:
        iam_runtime.set_task_token_port(self.adapter if port is None else port)

    async def persist_event(
        self,
        eid: str,
        *,
        status: EventStatus = EventStatus.ACTIVE,
        source: str = "chat",
        workspace_scope: str = "team",
        team_id: str | None = "team-alpha",
        created_by_email: str | None = "alice@redhat.com",
    ) -> EventDocument:
        ws_id = (
            f"team:{team_id}"
            if workspace_scope == "team" and team_id
            else (f"private:{created_by_email}" if workspace_scope == "private" and created_by_email else "global")
        )
        doc = EventDocument(
            id=eid,
            source=source,  # type: ignore[arg-type]
            service="darwin-blackboard",
            status=status,
            workspace_scope=workspace_scope,  # type: ignore[arg-type]
            workspace_id=ws_id,
            team_id=team_id,
            created_by_email=created_by_email,
            event=EventInput(reason="r9-test", evidence="r9-evidence"),
            queued_at=time.time(),
        )
        await self.bb.redis.set(f"{self.bb.EVENT_PREFIX}{eid}", doc.model_dump_json())
        return doc

    def make_tool_ctx(self, *, event_doc: EventDocument | None = None) -> tuple[MagicMock, list, list]:
        recorded_turns: list = []
        run_agent_task_calls: list[dict] = []
        ctx = MagicMock()
        ctx.ephemeral_only_roles = frozenset()
        ctx.is_task_running.return_value = False
        ctx.get_active_agent_for_event.return_value = None
        ctx.get_ws_mode.return_value = "reverse"
        ctx.get_agent_instance.return_value = None
        ctx.emit_pulse = AsyncMock()
        ctx.next_turn_number = AsyncMock(return_value=1)
        bb = MagicMock()
        bb.get_event = AsyncMock(return_value=event_doc)
        ctx.get_blackboard.return_value = bb

        async def _append(_eid: str, turn) -> None:
            recorded_turns.append(turn)

        async def _run_task(*args, **kwargs) -> None:
            run_agent_task_calls.append({"args": args, "kwargs": kwargs})

        ctx.append_and_broadcast = AsyncMock(side_effect=_append)
        ctx.run_agent_task = AsyncMock(side_effect=_run_task)
        return ctx, recorded_turns, run_agent_task_calls

    def make_brain(self, event_doc: EventDocument) -> Brain:
        bb = MagicMock()
        bb.get_event = AsyncMock(return_value=event_doc)
        bb.append_turn = AsyncMock(return_value=1)
        bb.mark_turn_status = AsyncMock()
        bb.stamp_event = AsyncMock()
        bb.get_active_events = AsyncMock(return_value=[])
        bb.get_recent_closed_for_service = AsyncMock(return_value=[])
        bb.generate_mermaid = AsyncMock(return_value="")
        brain = Brain(blackboard=bb, agents={})
        brain._ws_mode = "reverse"
        brain._dispatch_semaphore = None
        brain._ephemeral_provisioner = None
        brain._broadcast = AsyncMock()
        brain._broadcast_turn = AsyncMock()
        brain._broadcast_status_update = AsyncMock()
        brain._append_and_broadcast = AsyncMock(return_value=1)
        brain._emit_executive_pulse = AsyncMock()
        brain._defer_event_safely = AsyncMock()
        brain._close_and_broadcast = AsyncMock()
        brain._clear_agent_session = AsyncMock()
        brain._is_event_closed = AsyncMock(return_value=False)
        brain._next_turn_number = AsyncMock(return_value=2)
        brain.write_event_to_volume = AsyncMock()
        brain._session_store = self.session_store
        return brain

    async def close(self) -> None:
        iam_runtime.reset_iam_runtime()
        await self.redis.aclose()


# ---------------------------------------------------------------------------
# Layer 1: Round-9 Executable Scenarios (R9-H2, R9-M3, R9-L2, R9-L3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case_name,dispatch_outcome",
    [
        ("error_result", ("Error: sidecar crashed", None)),
        ("question", (json.dumps({"type": "question", "message": "clarify?"}), None)),
        ("agent_busy", (json.dumps({"type": "agent_busy", "message": "busy"}), None)),
        ("empty_result", ("", None)),
        ("exception", RuntimeError("boom")),
    ],
)
async def test_r9_h2a_parallel_terminal_and_exception_paths_preserve_primary_task_state(
    case_name: str,
    dispatch_outcome: tuple | Exception,
) -> None:
    """R9-H2(a): Brain._run_agent_task(..., parallel=True) hitting _write_terminal_turn/_finalize_agent_turn or except Exception MUST NOT release or clear primary _active_tasks / _active_agent_for_event."""
    drv = Round9Driver()
    try:
        eid = f"evt-r9-h2a-{case_name}"
        evt_doc = await drv.persist_event(eid, source="aligner")
        brain = drv.make_brain(evt_doc)

        primary_task = MagicMock(done=MagicMock(return_value=False))
        brain._active_tasks[eid] = primary_task
        brain._active_agent_for_event[eid] = "architect"

        dispatch_mock = (
            AsyncMock(side_effect=dispatch_outcome)
            if isinstance(dispatch_outcome, Exception)
            else AsyncMock(return_value=dispatch_outcome)
        )

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", dispatch_mock),
            patch.object(brain, "_release_task_state", wraps=brain._release_task_state) as release_spy,
        ):
            await brain._run_agent_task(
                eid, "developer", None, "parallel task", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )

        release_spy.assert_not_called()
        assert brain._active_tasks.get(eid) is primary_task, (
            f"[{case_name}] parallel=True wiped primary _active_tasks[{eid!r}]"
        )
        assert brain._active_agent_for_event.get(eid) == "architect", (
            f"[{case_name}] parallel=True wiped primary _active_agent_for_event[{eid!r}]"
        )

        # Positive control (R10-L3): parallel=False DOES call _release_task_state
        eid_seq = f"{eid}-seq"
        evt_seq = await drv.persist_event(eid_seq, source="aligner")
        brain_seq = drv.make_brain(evt_seq)
        brain_seq._active_tasks[eid_seq] = MagicMock(done=MagicMock(return_value=False))
        brain_seq._active_agent_for_event[eid_seq] = "developer"
        seq_mock = (
            AsyncMock(side_effect=dispatch_outcome)
            if isinstance(dispatch_outcome, Exception)
            else AsyncMock(return_value=dispatch_outcome)
        )
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", seq_mock),
            patch.object(brain_seq, "_release_task_state", wraps=brain_seq._release_task_state) as seq_release_spy,
        ):
            await brain_seq._run_agent_task(
                eid_seq, "developer", None, "seq task", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=False,
            )
        assert seq_release_spy.call_count >= 1, f"[{case_name}] parallel=False failed to release task state"
        assert eid_seq not in brain_seq._active_tasks
        assert eid_seq not in brain_seq._active_agent_for_event
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r9_h2b_reply_to_agent_delivers_huddle_reply_to_parallel_role() -> None:
    """R9-H2(b): handle_reply_to_agent delivers huddle_reply directly to active parallel developer even when primary architect holds _active_agent_for_event; idle control still redirects to handle_message_agent."""
    drv = Round9Driver()
    try:
        eid = "evt-r9-h2b"
        evt_doc = await drv.persist_event(eid)

        ws_arch = FakeAgentWS()
        await drv.registry.register(
            "arch-r9-h2b", "architect", ws_arch, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("arch-r9-h2b", eid, "t-arch-h2b", role="architect") is True

        ws_dev = FakeAgentWS()
        await drv.registry.register(
            "dev-r9-h2b", "developer", ws_dev, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("dev-r9-h2b", eid, "t-dev-h2b", role="developer") is True

        # Active primary architect + parallel active developer -> huddle_reply goes to developer
        ctx, _, run_calls = drv.make_tool_ctx(event_doc=evt_doc)
        ctx.is_task_running.return_value = True
        ctx.get_active_agent_for_event.return_value = "architect"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx, eid, {"agent_id": "developer", "message": "hi"}, None)

        assert any(
            m.get("type") == "huddle_reply" and m.get("task_id") == "t-dev-h2b" and m.get("content") == "hi"
            for m in ws_dev.sent
        ), f"Expected huddle_reply to parallel developer, got dev={ws_dev.sent} arch={ws_arch.sent}"
        assert not any(m.get("type") == "proactive_message" for m in ws_dev.sent), (
            f"handle_reply_to_agent redirected parallel huddle to proactive_message: {ws_dev.sent}"
        )
        assert ws_arch.sent == []
        assert run_calls == []

        # Control (R11-L1): mark dev-r9-h2b idle explicitly before asserting is_task_running == False redirects cleanly
        await drv.registry.mark_idle("dev-r9-h2b", task_id="t-dev-h2b")
        ws_dev.sent.clear()
        ctx_idle, _, idle_run_calls = drv.make_tool_ctx(event_doc=evt_doc)
        ctx_idle.is_task_running.return_value = False
        ctx_idle.get_active_agent_for_event.return_value = None
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx_idle, eid, {"agent_id": "developer", "message": "idle redirect"}, None)
        assert len(idle_run_calls) == 1
        assert not any(m.get("type") == "huddle_reply" for m in ws_dev.sent)
        assert not any(m.get("type") == "proactive_message" for m in ws_dev.sent)

        # Control (R10-L3): when is_task_running == True (primary architect) and target role (qe) is idle, redirect to message_agent
        ws_qe_idle = FakeAgentWS()
        await drv.registry.register(
            "qe-r9-h2b-idle", "qe", ws_qe_idle, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        ctx_qe, _, qe_run_calls = drv.make_tool_ctx(event_doc=evt_doc)
        ctx_qe.is_task_running.return_value = True
        ctx_qe.get_active_agent_for_event.return_value = "architect"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx_qe, eid, {"agent_id": "qe", "message": "idle qe redirect"}, None)
        assert len(qe_run_calls) == 1
        assert ws_qe_idle.sent == []
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r9_h2c_send_cancel_and_timeout_target_matching_role_only() -> None:
    """R9-H2(c): send_cancel(registry, bridge, event_id, role='developer') and dispatch_to_agent timeout cancel ONLY developer's connection/task, leaving primary architect untouched."""
    drv = Round9Driver()
    try:
        # 1. Direct send_cancel(..., role="developer")
        eid = "evt-r9-h2c"
        ws_arch = FakeAgentWS()
        await drv.registry.register(
            "arch-r9-h2c", "architect", ws_arch, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("arch-r9-h2c", eid, "t-arch-c", role="architect") is True

        ws_dev = FakeAgentWS()

        async def _send_dev(payload: dict) -> None:
            ws_dev.sent.append(dict(payload))
            if payload.get("type") == "cancel":
                drv.bridge.delete_queue(payload["task_id"])

        ws_dev.send_json = AsyncMock(side_effect=_send_dev)  # type: ignore[method-assign]
        await drv.registry.register(
            "dev-r9-h2c", "developer", ws_dev, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("dev-r9-h2c", eid, "t-dev-c", role="developer") is True
        drv.bridge.create_queue("t-dev-c")

        await send_cancel(drv.registry, drv.bridge, eid, role="developer")  # type: ignore[call-arg]
        assert ws_dev.sent == [{"type": "cancel", "task_id": "t-dev-c"}]
        assert ws_arch.sent == [], f"send_cancel(role='developer') cancelled primary architect: {ws_arch.sent}"

        # 2. dispatch_to_agent timeout path cancels ONLY developer, not primary architect
        eid_to = "evt-r9-h2c-timeout"
        ws_arch_to = FakeAgentWS()
        await drv.registry.register(
            "arch-r9-to", "architect", ws_arch_to, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("arch-r9-to", eid_to, "t-arch-to", role="architect") is True

        ws_dev_to = FakeAgentWS()

        async def _send_dev_to(payload: dict) -> None:
            ws_dev_to.sent.append(dict(payload))
            if payload.get("type") == "cancel":
                drv.bridge.delete_queue(payload["task_id"])

        ws_dev_to.send_json = AsyncMock(side_effect=_send_dev_to)  # type: ignore[method-assign]
        await drv.registry.register(
            "dev-r9-to", "developer", ws_dev_to, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )

        with patch("src.agents.dispatch._dispatch_timeout_s", return_value=0.05):
            out, _ = await dispatch_to_agent(
                drv.registry, drv.bridge, "developer", eid_to, "timeout check", workspace_scope="global",
            )

        assert "timed out" in out
        assert any(m.get("type") == "cancel" for m in ws_dev_to.sent), (
            f"Expected cancel on developer after timeout, got dev={ws_dev_to.sent}"
        )
        assert ws_arch_to.sent == [], f"dispatch_to_agent timeout cancelled primary architect: {ws_arch_to.sent}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r9_m3a_dispatch_to_agent_does_not_fallback_to_local_when_ephemeral_busy() -> None:
    """R9-M3(a): dispatch_to_agent(agent_id=None) with a busy ephemeral pod bound to event_id MUST NOT fall back to idle local get_available(role)."""
    drv = Round9Driver()
    try:
        eid = "evt-r9-m3a"
        await drv.persist_event(eid)

        ws_local = FakeAgentWS()

        async def _reply_local(payload: dict) -> None:
            ws_local.sent.append(dict(payload))
            if payload.get("type") == "task":
                drv.bridge.put(payload["task_id"], {
                    "type": "result",
                    "task_id": payload["task_id"],
                    "status": "success",
                    "output": "local-wrong",
                })

        ws_local.send_json = AsyncMock(side_effect=_reply_local)  # type: ignore[method-assign]
        await drv.registry.register(
            "local-dev-m3a", "developer", ws_local, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )

        ws_eph = FakeAgentWS()
        await drv.registry.register(
            "eph-dev-m3a", "developer", ws_eph, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id=eid, pod_name="pod-r9-m3a",
        )
        assert await drv.registry.claim_busy("eph-dev-m3a", eid, "t-eph-busy", role="developer") is True

        out, sid = await dispatch_to_agent(
            drv.registry, drv.bridge, "developer", eid, "must not hit local", workspace_scope="global",
        )

        assert ws_local.sent == [], (
            f"dispatch_to_agent fell back to idle local sidecar while ephemeral pod was busy: {ws_local.sent}"
        )
        assert out == RETRYABLE_SENTINEL, (
            f"Expected RETRYABLE_SENTINEL when bound ephemeral is busy, got {out!r}"
        )
        assert sid is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r9_m3b_aligner_reuses_existing_idle_ephemeral_with_role_model() -> None:
    """R9-M3(b): Brain._run_agent_task on an aligner event with an existing idle non-poisoned ephemeral pod routes via ephemeral mode with _ROLE_MODEL_MAP[agent_name] even when a local sidecar is idle."""
    drv = Round9Driver()
    try:
        eid = "evt-r9-m3b-align"
        evt_doc = await drv.persist_event(eid, source="aligner")
        brain = drv.make_brain(evt_doc)

        ws_local = FakeAgentWS()
        await drv.registry.register(
            "local-dev-m3b", "developer", ws_local, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        ws_eph = FakeAgentWS()
        await drv.registry.register(
            "eph-dev-m3b", "developer", ws_eph, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id=eid, pod_name="pod-r9-m3b",
        )
        eph_conn = await drv.registry.get_ephemeral(eid, "developer")
        assert eph_conn is not None

        provisioner = MagicMock()
        provisioner.ensure_agent = AsyncMock(return_value=eph_conn)
        provisioner.record_dispatch_success = MagicMock()
        brain._ephemeral_provisioner = provisioner

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(return_value=("ok", None))) as mock_dispatch,
        ):
            await brain._run_agent_task(
                eid, "developer", None, "follow up", "./events/e.md",
                routing_turn_num=1, mode="message",
            )

        assert mock_dispatch.await_count == 1
        call_kw = mock_dispatch.call_args.kwargs
        assert call_kw["agent_id"] == "eph-dev-m3b", f"Expected ephemeral agent_id override, got {call_kw['agent_id']!r}"
        assert call_kw["model"] == _ROLE_MODEL_MAP["developer"], (
            f"Expected model={_ROLE_MODEL_MAP['developer']!r} for existing ephemeral pod, got {call_kw['model']!r}"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r9_l2_handle_message_agent_no_registry_emits_undelivered_tool_result() -> None:
    """R9-L2: handle_message_agent non-active branch emits an undelivered tool_result turn when get_registry_and_bridge() returns (None, None)."""
    drv = Round9Driver()
    try:
        eid = "evt-r9-l2"
        evt_doc = await drv.persist_event(eid)
        ctx, turns, _ = drv.make_tool_ctx(event_doc=evt_doc)

        with patch("src.dependencies.get_registry_and_bridge", return_value=(None, None)):
            await handle_message_agent(ctx, eid, {"agent_id": "developer", "message": "hello?"}, None)

        assert any(
            t.actor == "brain"
            and t.action == "tool_result"
            and t.waitingFor == "message_agent"
            and "not delivered" in (t.thoughts or "").lower()
            for t in turns
        ), f"Expected undelivered tool_result turn when registry is None, got turns={turns}"
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_fields,expected_field",
    [
        ({"cli": 123}, "cli"),
        ({"capabilities": "shell"}, "capabilities"),
        ({"capabilities": [123]}, "capabilities"),
        ({"model": 123}, "model"),
    ],
)
async def test_r9_l3_register_rejects_invalid_fields_with_4003(
    monkeypatch,
    bad_fields: dict,
    expected_field: str,
) -> None:
    """R9-L3 / R10-L1: WS register payload with non-str cli, non-str model, or non-list/non-str capabilities closes with 4003 and descriptive reason."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round9Driver()
    drv.install_runtime_port()
    try:
        eid = "evt-r9-l3"
        await drv.persist_event(eid)
        nonce = await drv.adapter.mint_reg_nonce(eid, "developer")
        frame = _register_frame(
            "dev-r9-l3", role="developer", event_id=eid,
            ephemeral=True, pod_name="pod-r9-l3", reg_nonce=nonce,
        )
        frame.update(bad_fields)
        ws = FakeAgentWS([frame])

        await agent_websocket_handler(
            ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )

        assert any(
            code == 4003 and bool(reason) and "invalid" in reason.lower() and expected_field in reason.lower()
            for code, reason in ws.closes
        ), (
            f"Expected 4003 close mentioning 'invalid' and {expected_field!r} for {bad_fields!r}, got {ws.closes}"
        )
        assert not any(m.get("type") == "register_ack" for m in ws.sent)
        assert await drv.registry.get_by_id("dev-r9-l3", include_pending=True) is None
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Layer 1: Round-10 Executable Scenarios (R10-M2, R10-M3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("ephemeral_mode", [True, False])
async def test_r10_m2_reply_to_agent_delivers_huddle_when_primary_finished_and_parallel_active(
    ephemeral_mode: bool,
) -> None:
    """R10-M2 / R11-M1: When primary finished (is_task_running=False) while parallel developer (ephemeral or local persistent) is busy on event_id, handle_reply_to_agent delivers huddle_reply directly instead of redirecting to proactive_message."""
    drv = Round9Driver()
    try:
        eid = f"evt-r10-m2-{ephemeral_mode}"
        evt_doc = await drv.persist_event(eid)

        ws_dev = FakeAgentWS()
        await drv.registry.register(
            f"dev-r10-m2-{ephemeral_mode}", "developer", ws_dev, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=ephemeral_mode,
            event_id=eid if ephemeral_mode else None,
            pod_name="pod-r10-m2" if ephemeral_mode else "",
        )
        assert await drv.registry.claim_busy(f"dev-r10-m2-{ephemeral_mode}", eid, "t-par-m2", role="developer") is True

        ctx, _, run_calls = drv.make_tool_ctx(event_doc=evt_doc)
        ctx.is_task_running.return_value = False
        ctx.get_active_agent_for_event.return_value = None
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx, eid, {"agent_id": "developer", "message": "huddle after primary"}, None)

        assert any(
            m.get("type") == "huddle_reply"
            and m.get("task_id") == "t-par-m2"
            and m.get("content") == "huddle after primary"
            for m in ws_dev.sent
        ), f"Expected huddle_reply on active parallel developer (ephemeral={ephemeral_mode}) after primary finished, got {ws_dev.sent}"
        assert not any(m.get("type") == "proactive_message" for m in ws_dev.sent)
        assert run_calls == []
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r10_m3_parallel_retryable_and_error_do_not_mutate_shared_event_lifecycle() -> None:
    """R10-M3: parallel=True RETRYABLE_SENTINEL, error, and non-error paths must not defer, close, or mutate shared _agent_error_streak[event_id]."""
    drv = Round9Driver()
    try:
        eid = "evt-r10-m3"
        evt_doc = await drv.persist_event(eid, source="aligner")

        # 1. parallel=True RETRYABLE_SENTINEL must NOT call execute_tool_locked(event_id, "defer_event", ...)
        brain_retry = drv.make_brain(evt_doc)
        brain_retry.execute_tool_locked = AsyncMock()  # type: ignore[method-assign]
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(return_value=(RETRYABLE_SENTINEL, None))),
        ):
            await brain_retry._run_agent_task(
                eid, "developer", None, "par retry", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )
        brain_retry.execute_tool_locked.assert_not_awaited()

        # 2. parallel=True error at MAX_AGENT_ERROR_STREAK - 1 must NOT mutate streak, defer, or close event
        brain_err = drv.make_brain(evt_doc)
        brain_err.execute_tool_locked = AsyncMock()  # type: ignore[method-assign]
        brain_err._agent_error_streak[eid] = MAX_AGENT_ERROR_STREAK - 1
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(return_value=("Error: subagent failed", None))),
        ):
            await brain_err._run_agent_task(
                eid, "developer", None, "par error", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )
        assert brain_err._agent_error_streak.get(eid) == MAX_AGENT_ERROR_STREAK - 1, (
            f"parallel=True mutated primary _agent_error_streak: {brain_err._agent_error_streak}"
        )
        brain_err._defer_event_safely.assert_not_awaited()  # type: ignore[attr-defined]
        brain_err.execute_tool_locked.assert_not_awaited()
        brain_err._close_and_broadcast.assert_not_awaited()  # type: ignore[attr-defined]

        # 3. parallel=True non-error result must NOT pop existing primary _agent_error_streak[event_id]
        brain_ok = drv.make_brain(evt_doc)
        brain_ok._agent_error_streak[eid] = 1
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(return_value=("ok", None))),
        ):
            await brain_ok._run_agent_task(
                eid, "developer", None, "par ok", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )
        assert brain_ok._agent_error_streak.get(eid) == 1, (
            f"parallel=True non-error popped primary _agent_error_streak: {brain_ok._agent_error_streak}"
        )
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Layer 1: Round-11 Executable Scenarios (R11-M2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r11_m2_parallel_token_store_poison_and_provisioner_paths_do_not_mutate_shared_event() -> None:
    """R11-M2: parallel=True token-store exceptions, _handle_poisoned_result, poison cooldown, ephemeral-only unavailable, and provisioner INFRA_SENTINEL/circuit-breaker paths must NOT mutate _agent_error_streak or defer/terminate/close shared event_id."""
    drv = Round9Driver()
    try:
        # 1. dispatch_to_agent raising (RedisError, TimeoutError, OSError) must not mutate streak or defer
        for exc_idx, exc in enumerate((RedisError("redis down"), TimeoutError("tok timeout"), OSError("io"))):
            eid = f"evt-r11-m2-tok-{exc_idx}"
            evt_doc = await drv.persist_event(eid, source="aligner")
            brain = drv.make_brain(evt_doc)
            brain._agent_error_streak[eid] = 1
            with (
                patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
                patch("src.agents.brain.dispatch_to_agent", AsyncMock(side_effect=exc)),
            ):
                await brain._run_agent_task(
                    eid, "developer", None, "par tok", "./events/e.md",
                    routing_turn_num=1, mode="message", parallel=True,
                )
            assert brain._agent_error_streak.get(eid) == 1, (
                f"[{type(exc).__name__}] parallel=True mutated _agent_error_streak: {brain._agent_error_streak}"
            )
            brain._defer_event_safely.assert_not_awaited()  # type: ignore[attr-defined]
            brain._close_and_broadcast.assert_not_awaited()  # type: ignore[attr-defined]

        # 2. _handle_poisoned_result(..., parallel=True) for strike <= MAX_POISON_RECYCLES and strike > MAX_POISON_RECYCLES
        for over_cap in (False, True):
            eid_p = f"evt-r11-m2-poison-{over_cap}"
            evt_p = await drv.persist_event(eid_p, source="chat")
            brain_p = drv.make_brain(evt_p)
            prov_p = MagicMock()
            prov_p.ensure_agent = AsyncMock(return_value=MagicMock(agent_id="eph-p"))
            prov_p.record_dispatch_success = MagicMock()
            prov_p.terminate_agent = AsyncMock(return_value=True)
            brain_p._ephemeral_provisioner = prov_p
            if over_cap:
                brain_p._poison_recycle_count = {eid_p: MAX_POISON_RECYCLES}

            async def _poison_dispatch(**kwargs):
                meta_out = kwargs["meta_out"]
                meta_out.poisoned = True
                meta_out.pod_name = "pod-r11-p"
                meta_out.agent_id = "eph-p"
                return RETRYABLE_SENTINEL, None

            with (
                patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
                patch("src.agents.brain.dispatch_to_agent", side_effect=_poison_dispatch),
            ):
                await brain_p._run_agent_task(
                    eid_p, "developer", None, "par poison", "./events/e.md",
                    routing_turn_num=1, mode="message", parallel=True,
                )
            prov_p.terminate_agent.assert_not_awaited()
            brain_p._defer_event_safely.assert_not_awaited()  # type: ignore[attr-defined]
            brain_p._close_and_broadcast.assert_not_awaited()  # type: ignore[attr-defined]

        # 3. Pre-dispatch poison-cooldown backoff must not defer shared event_id
        eid_cd = "evt-r11-m2-cooldown"
        evt_cd = await drv.persist_event(eid_cd, source="aligner")
        brain_cd = drv.make_brain(evt_cd)
        brain_cd._poison_recycle_until = {eid_cd: 10**12}
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await brain_cd._run_agent_task(
                eid_cd, "developer", None, "par cooldown", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )
        brain_cd._defer_event_safely.assert_not_awaited()  # type: ignore[attr-defined]

        # 4. Ephemeral-only unavailable (provisioner=None) must not defer shared event_id
        eid_eo = "evt-r11-m2-ephem-only"
        evt_eo = await drv.persist_event(eid_eo, source="chat")
        brain_eo = drv.make_brain(evt_eo)
        brain_eo._ephemeral_provisioner = None
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await brain_eo._run_agent_task(
                eid_eo, "code_reviewer", None, "par reviewer", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )
        brain_eo._defer_event_safely.assert_not_awaited()  # type: ignore[attr-defined]

        # 5. Provisioner INFRA_SENTINEL & circuit-breaker deferrals (incl. R12-L1 ephemeral_is_overflow=True) must not defer shared event_id
        for case_tag, evt_source, role_name, prov_ret in (
            ("infra", "chat", "code_reviewer", INFRA_SENTINEL),
            ("cb-ephem-only", "chat", "code_reviewer", None),
            ("cb-no-local", "chat", "developer", None),
            ("cb-overflow", "aligner", "developer", None),
        ):
            eid_pr = f"evt-r11-m2-{case_tag}"
            evt_pr = await drv.persist_event(eid_pr, source=evt_source)
            brain_pr = drv.make_brain(evt_pr)
            prov_pr = MagicMock()
            prov_pr.ensure_agent = AsyncMock(return_value=prov_ret)
            prov_pr.record_dispatch_circuit_break = MagicMock()
            prov_pr.record_dispatch_infra_fail = MagicMock()
            brain_pr._ephemeral_provisioner = prov_pr
            with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
                await brain_pr._run_agent_task(
                    eid_pr, role_name, None, "par prov", "./events/e.md",
                    routing_turn_num=1, mode="message", parallel=True,
                )
            brain_pr._defer_event_safely.assert_not_awaited()  # type: ignore[attr-defined]

        # 6. Positive control (R12-L1): parallel=False on overflow still writes dispatcher:acknowledge, calls ensure_agent, and defers cleanly
        eid_seq = "evt-r12-l1-seq-overflow"
        evt_seq = await drv.persist_event(eid_seq, source="aligner")
        brain_seq = drv.make_brain(evt_seq)
        seq_turns: list = []

        async def _rec_seq_turn(_eid: str, turn) -> int:
            seq_turns.append(turn)
            return len(seq_turns)

        brain_seq._append_and_broadcast = AsyncMock(side_effect=_rec_seq_turn)
        prov_seq = MagicMock()
        prov_seq.ensure_agent = AsyncMock(return_value=None)
        prov_seq.record_dispatch_circuit_break = MagicMock()
        brain_seq._ephemeral_provisioner = prov_seq
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await brain_seq._run_agent_task(
                eid_seq, "developer", None, "seq overflow", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=False,
            )
        assert any(t.actor == "dispatcher" and t.action == "acknowledge" for t in seq_turns), (
            f"Expected dispatcher:acknowledge turn on parallel=False overflow, got {seq_turns}"
        )
        prov_seq.ensure_agent.assert_awaited_once()
        brain_seq._defer_event_safely.assert_awaited_once()  # type: ignore[attr-defined]
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Layer 1: Round-12 Executable Scenarios (R12-M2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r12_m2_parallel_ephemeral_reuses_existing_without_acknowledge_or_ensure_agent() -> None:
    """R12-M2: Brain._run_agent_task(..., parallel=True) on user-facing/ephemeral-eligible events MUST NOT write dispatcher:acknowledge or call provisioner.ensure_agent(), and reuses an already-bound ephemeral pod with _ROLE_MODEL_MAP."""
    drv = Round9Driver()
    try:
        # 1. Existing bound ephemeral pod on user-facing chat event -> reused cleanly without acknowledge or ensure_agent
        eid = "evt-r12-m2-reuse"
        evt_doc = await drv.persist_event(eid, source="chat")
        brain = drv.make_brain(evt_doc)
        recorded_turns: list = []

        async def _rec_turn(_eid: str, turn) -> int:
            recorded_turns.append(turn)
            return len(recorded_turns)

        brain._append_and_broadcast = AsyncMock(side_effect=_rec_turn)

        ws_eph = FakeAgentWS()
        await drv.registry.register(
            "eph-dev-r12", "developer", ws_eph, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id=eid, pod_name="pod-r12-m2",
        )
        prov = MagicMock()
        prov.ensure_agent = AsyncMock(return_value=MagicMock(agent_id="eph-dev-r12"))
        prov.terminate_agent = AsyncMock()
        prov.record_dispatch_success = MagicMock()
        brain._ephemeral_provisioner = prov

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(return_value=("ok", None))) as mock_dispatch,
        ):
            await brain._run_agent_task(
                eid, "developer", None, "par chat reuse", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )

        assert not any(t.actor == "dispatcher" and t.action == "acknowledge" for t in recorded_turns), (
            f"parallel=True must not write dispatcher:acknowledge turn: {recorded_turns}"
        )
        prov.ensure_agent.assert_not_awaited()
        assert mock_dispatch.await_count == 1
        call_kw = mock_dispatch.call_args.kwargs
        assert call_kw["agent_id"] == "eph-dev-r12", (
            f"Expected reuse of existing bound ephemeral pod eph-dev-r12, got {call_kw['agent_id']!r}"
        )
        assert call_kw["model"] == _ROLE_MODEL_MAP["developer"], (
            f"Expected model={_ROLE_MODEL_MAP['developer']!r}, got {call_kw['model']!r}"
        )

        # 2. User-facing event with NO bound ephemeral pod -> parallel=True must NOT call ensure_agent or write acknowledge
        eid_none = "evt-r12-m2-nopod"
        evt_none = await drv.persist_event(eid_none, source="chat")
        brain_none = drv.make_brain(evt_none)
        turns_none: list = []

        async def _rec_none(_eid: str, turn) -> int:
            turns_none.append(turn)
            return len(turns_none)

        brain_none._append_and_broadcast = AsyncMock(side_effect=_rec_none)
        prov_none = MagicMock()
        prov_none.ensure_agent = AsyncMock(return_value=None)
        prov_none.record_dispatch_circuit_break = MagicMock()
        prov_none.record_dispatch_sidecar_fallback = MagicMock()
        brain_none._ephemeral_provisioner = prov_none

        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch("src.agents.brain.dispatch_to_agent", AsyncMock(return_value=("ok", None))),
        ):
            await brain_none._run_agent_task(
                eid_none, "developer", None, "par chat nopod", "./events/e.md",
                routing_turn_num=1, mode="message", parallel=True,
            )

        assert not any(t.actor == "dispatcher" and t.action == "acknowledge" for t in turns_none), (
            f"parallel=True without bound pod must not write dispatcher:acknowledge turn: {turns_none}"
        )
        prov_none.ensure_agent.assert_not_awaited()
    finally:
        await drv.close()
