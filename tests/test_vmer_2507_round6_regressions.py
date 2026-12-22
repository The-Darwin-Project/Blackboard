# BlackBoard/tests/test_vmer_2507_round6_regressions.py
# @ai-rules:
# 1. [Purpose]: 4-Layer Farley ATDD executable specifications for VMER-2507 Round-6, Round-7, and Round-8 review findings
#    (R6-H2..H4, R6-M1..M5, R6-L2, R6-L4, R7-H1, R7-L2, R8-H1, R8-M2, R8-M3, R8-L1, R8-L2).
# 2. [Constraint]: Zero live Redis, WebSocket, Tekton, or LLM calls; uses FakeRedis, TaskTokenRedisAdapter,
#    AgentRegistry, TaskBridge, and in-memory AsyncMock WebSocket doubles.
# 3. [Gotcha]: Always reset iam_runtime in teardown and never modify production files from test specs.
"""4-Layer ATDD executable specifications for VMER-2507 Round-6 regressions."""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from fastapi import WebSocketDisconnect

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.agent_ws_handler import _handle_wake_register, agent_websocket_handler
from src.agents.brain import Brain, _BrainToolContext
from src.agents.dispatch import RETRYABLE_SENTINEL, _dispatch_timeout_s, consume_wake_task, dispatch_to_agent
from src.agents.handlers_dispatch import (
    _resolve_event_agent_conn,
    handle_message_agent,
    handle_reply_to_agent,
)
from src.agents.task_bridge import ERROR_SENTINEL_TYPE, TaskBridge
from src.iam import runtime as iam_runtime
from src.iam.ports_task_token import TaskTokenClaims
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
    reconnect_token: str | None = None,
) -> dict:
    frame: dict = {
        "type": "register",
        "agent_id": agent_id,
        "role": role,
        "cli": "claude",
        "model": "claude-sonnet-5",
        "ephemeral": ephemeral,
    }
    if event_id is not None:
        frame["event_id"] = event_id
    if pod_name:
        frame["pod_name"] = pod_name
    if reg_nonce is not None:
        frame["reg_nonce"] = reg_nonce
    if reconnect_token is not None:
        frame["reconnect_token"] = reconnect_token
    return frame


def _wake_frame(task_id: str, *, event_id: str, role: str = "developer") -> dict:
    return {
        "type": "wake_register",
        "task_id": task_id,
        "event_id": event_id,
        "role": role,
    }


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


class Round6Driver:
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
            event=EventInput(reason="r6-test", evidence="r6-evidence"),
            queued_at=time.time(),
        )
        await self.bb.redis.set(f"{self.bb.EVENT_PREFIX}{eid}", doc.model_dump_json())
        return doc

    def make_live_ws(self) -> tuple[FakeAgentWS, asyncio.Queue[dict | None], asyncio.Event]:
        in_q: asyncio.Queue[dict | None] = asyncio.Queue()
        ack_ev = asyncio.Event()

        async def _recv():
            item = await in_q.get()
            if item is None:
                raise WebSocketDisconnect()
            return item

        ws = FakeAgentWS()
        ws.receive_json = AsyncMock(side_effect=_recv)

        async def _send(payload: dict) -> None:
            ws.sent.append(dict(payload))
            if payload.get("type") == "register_ack":
                ack_ev.set()

        ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
        return ws, in_q, ack_ev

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

    async def close(self) -> None:
        iam_runtime.reset_iam_runtime()
        await self.redis.aclose()


# ---------------------------------------------------------------------------
# Layer 1: Executable Scenarios (R6-H2..H4, R6-M1..M5, R6-L2, R6-L4)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r6_h2_non_ephemeral_unbound_poison_revokes_empty_event_reconnect_token(monkeypatch) -> None:
    """R6-H2: Non-ephemeral unbound sidecar (event_id=None) running evt-123 emits poisoned=True -> reconnect_token (event_id='') revoked and reconnect rejected 4003."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        init_rec = await drv.adapter.mint_reconnect("dev-r6-h2", "", "developer")
        ws, in_q, ack_ev = drv.make_live_ws()
        await in_q.put(
            _register_frame("dev-r6-h2", role="developer", event_id=None, ephemeral=False, reconnect_token=init_rec),
        )
        ws_task = asyncio.create_task(
            agent_websocket_handler(
                ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        try:
            await asyncio.wait_for(ack_ev.wait(), timeout=2.0)
            ack = next(m for m in ws.sent if m.get("type") == "register_ack")
            rec_tok = ack["reconnect_token"]
            assert await drv.adapter.verify_reconnect(rec_tok) == ("dev-r6-h2", "", "developer")

            drv.bridge.create_queue("task-r6-h2")
            await drv.registry.claim_busy("dev-r6-h2", "evt-123", "task-r6-h2", role="developer")
            await in_q.put({
                "type": "result",
                "task_id": "task-r6-h2",
                "poisoned": True,
                "status": "failed",
                "output": "sidecar poisoned",
            })
            await asyncio.wait_for(ws_task, timeout=2.0)

            assert any(code == 4003 for code, _ in ws.closes), f"Expected 4003 close, got {ws.closes}"
            assert await drv.adapter.verify_reconnect(rec_tok) is None, (
                "Non-ephemeral unbound sidecar reconnect_token (event_id='') was not revoked on poisoned frame"
            )

            # Reconnect attempt with the revoked token must be rejected with 4003
            ws_retry = FakeAgentWS([
                _register_frame("dev-r6-h2", role="developer", event_id=None, ephemeral=False, reconnect_token=rec_tok),
            ])
            await agent_websocket_handler(
                ws_retry, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert any(code == 4003 for code, _ in ws_retry.closes), f"Expected 4003 on reconnect retry, got {ws_retry.closes}"
            assert not any(m.get("type") == "register_ack" for m in ws_retry.sent)
        finally:
            if not ws_task.done():
                await in_q.put(None)
                await ws_task
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_h3_pending_connection_unclaimable_hidden_and_activate_lifecycle(monkeypatch) -> None:
    """R6-H3: pending=True connection cannot be claimed, hidden from get_by_id(include_pending=False), dispatch returns RETRYABLE_SENTINEL; activate() enables and fires callback + handles failure/eviction."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        # Part A: pending=True (ready=False) behavior
        sent_frames: list[dict] = []
        ws_pend = FakeAgentWS()

        async def _send_pend(payload: dict) -> None:
            ws_pend.sent.append(dict(payload))
            if payload.get("type") == "task":
                sent_frames.append(dict(payload))
                drv.bridge.put(payload["task_id"], {"type": "error", "error": "dispatched-to-pending"})

        ws_pend.send_json = AsyncMock(side_effect=_send_pend)  # type: ignore[method-assign]
        await drv.registry.register(
            "dev-pend", "developer", ws_pend, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h3", pod_name="pod-h3", pending=True,
        )

        assert await drv.registry.claim_busy("dev-pend", "evt-h3", "t-pend", role="developer") is False, (
            "claim_busy must refuse pending (ready=False) connection"
        )
        assert await drv.registry.get_by_id("dev-pend", include_pending=False) is None, (
            "get_by_id(include_pending=False) must hide pending connection"
        )
        conn_pend = await drv.registry.get_by_id("dev-pend", include_pending=True)
        assert conn_pend is not None and conn_pend.ready is False and conn_pend.busy is False

        out, sid = await dispatch_to_agent(
            drv.registry, drv.bridge, "developer", "evt-h3", "pending task",
            agent_id="dev-pend", workspace_scope="global",
        )
        assert out == RETRYABLE_SENTINEL, f"Expected RETRYABLE_SENTINEL for pending connection, got {out!r}"
        assert sid is None
        assert sent_frames == [], f"task_frame sent to pending connection: {sent_frames}"

        # Part B: activate() marks ready=True, evicts stale idle pod, and fires _on_ephemeral_registered
        eph_callbacks: list[tuple[str, str]] = []
        drv.registry.set_ephemeral_registered_callback(lambda eid, role="": eph_callbacks.append((eid, role)))

        ws_stale = FakeAgentWS()
        await drv.registry.register(
            "dev-stale-h3", "developer", ws_stale, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h3-act", pod_name="pod-stale",
        )
        eph_callbacks.clear()
        ws_new = FakeAgentWS()
        await drv.registry.register(
            "dev-new-h3", "developer", ws_new, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h3-act", pod_name="pod-new", pending=True,
        )
        assert eph_callbacks == [], "pending register must not fire _on_ephemeral_registered"

        act_evicted = await drv.registry.activate("dev-new-h3", ws=ws_new)  # type: ignore[arg-type]
        assert act_evicted == [("dev-stale-h3", "evt-h3-act")]
        assert eph_callbacks == [("evt-h3-act", "developer")]
        conn_act = await drv.registry.get_by_id("dev-new-h3", include_pending=False)
        assert conn_act is not None and conn_act.ready is True
        assert await drv.registry.claim_busy("dev-new-h3", "evt-h3-act", "t-act", role="developer") is True

        # Part C: activate() failure (poisoned before activate) inside agent_websocket_handler revokes new_rec and rejects cleanly
        await drv.persist_event("evt-h3-fail")
        nonce_fail = await drv.adapter.mint_reg_nonce("evt-h3-fail", "developer")
        ws_fail = FakeAgentWS([
            _register_frame(
                "dev-h3-fail", role="developer", event_id="evt-h3-fail",
                ephemeral=True, pod_name="pod-fail", reg_nonce=nonce_fail,
            ),
        ])
        minted_recs: list[str] = []
        orig_send_fail = ws_fail.send_json

        async def _poison_during_ack(payload: dict) -> None:
            await orig_send_fail(payload)
            if payload.get("type") == "register_ack":
                minted_recs.append(payload["reconnect_token"])
                await drv.registry.mark_agent_poisoned("dev-h3-fail")

        ws_fail.send_json = AsyncMock(side_effect=_poison_during_ack)  # type: ignore[method-assign]
        await agent_websocket_handler(
            ws_fail, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert len(minted_recs) == 1
        assert await drv.adapter.verify_reconnect(minted_recs[0]) is None, (
            "reconnect_token not revoked when activate() returned None after poisoning"
        )
        assert await drv.registry.get_by_id("dev-h3-fail", include_poisoned=True, include_pending=True) is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_h4_handlers_dispatch_locate_ephemeral_squad_via_get_ephemeral() -> None:
    """R6-H4: With real AgentRegistry holding idle or busy squad agents for evt-h4, handle_message_agent and handle_reply_to_agent locate and deliver via get_ephemeral()."""
    drv = Round6Driver()
    try:
        evt_doc = await drv.persist_event("evt-h4")

        # 1. Idle squad agent: handle_message_agent locates via get_ephemeral(evt-h4, "qe")
        ws_qe = FakeAgentWS()
        await drv.registry.register(
            "eph-qe-h4", "qe", ws_qe, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h4", pod_name="pod-squad-h4",
        )
        ctx1, turns1, run_calls1 = drv.make_tool_ctx(event_doc=evt_doc)
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx1, "evt-h4", {"agent_id": "qe", "message": "run suite"}, None)
        assert len(run_calls1) == 1, f"Idle ephemeral squad agent was dropped instead of dispatched: turns={turns1}"
        assert not any("not delivered" in (t.thoughts or "") for t in turns1)

        # 2. Busy squad: dev is busy on evt-h4 (registered first), qe is also bound to evt-h4 (between tasks / current_event_id=None)
        ws_dev = FakeAgentWS()
        await drv.registry.register(
            "eph-dev-h4", "developer", ws_dev, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h4", pod_name="pod-squad-h4",
        )
        await drv.registry.claim_busy("eph-dev-h4", "evt-h4", "t-dev-h4", role="developer")

        # 2a. handle_message_agent while running_agent=="qe" and task running -> delivers proactive_message to ws_qe
        ctx2, turns2, _ = drv.make_tool_ctx(event_doc=evt_doc)
        ctx2.is_task_running.return_value = True
        ctx2.get_active_agent_for_event.return_value = "qe"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx2, "evt-h4", {"agent_id": "qe", "message": "focus on auth"}, None)
        assert any(m.get("type") == "proactive_message" and m.get("content") == "focus on auth" for m in ws_qe.sent), (
            f"handle_message_agent failed to deliver to squad qe via get_ephemeral: qe={ws_qe.sent} dev={ws_dev.sent} turns={turns2}"
        )
        assert ws_dev.sent == [], f"Message misrouted to dev instead of qe: {ws_dev.sent}"

        # 2b. handle_reply_to_agent while running_agent=="qe" and task running -> delivers huddle_reply to ws_qe
        ws_qe.sent.clear()
        ctx3, turns3, _ = drv.make_tool_ctx(event_doc=evt_doc)
        ctx3.is_task_running.return_value = True
        ctx3.get_active_agent_for_event.return_value = "qe"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx3, "evt-h4", {"agent_id": "qe", "message": "approved"}, None)
        assert any(m.get("type") == "huddle_reply" and m.get("content") == "approved" for m in ws_qe.sent), (
            f"handle_reply_to_agent failed to deliver to squad qe via get_ephemeral: qe={ws_qe.sent} dev={ws_dev.sent} turns={turns3}"
        )
        assert ws_dev.sent == [], f"Huddle reply misrouted to dev instead of qe: {ws_dev.sent}"
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("send_exc", [OSError("broken pipe"), TimeoutError("ws send timed out")])
async def test_r6_m1_ws_send_json_oserror_and_timeouterror_return_retryable(monkeypatch, send_exc: Exception) -> None:
    """R6-M1: ws.send_json raising OSError or TimeoutError returns RETRYABLE_SENTINEL, None, revokes token, and marks idle."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        ws = FakeAgentWS()
        ws.send_json = AsyncMock(side_effect=send_exc)  # type: ignore[method-assign]
        await drv.registry.register("dev-m1", "developer", ws, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]

        minted: list[str] = []
        orig_mint = drv.adapter.mint

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted.append(tok)
            return tok

        with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
            out, sid = await dispatch_to_agent(
                drv.registry, drv.bridge, "developer", "evt-m1", "task body", workspace_scope="global",
            )

        assert out == RETRYABLE_SENTINEL
        assert sid is None
        assert len(minted) == 1
        assert await drv.adapter.verify(minted[0]) is None
        conn = await drv.registry.get_by_id("dev-m1")
        assert conn is not None and conn.busy is False and conn.current_task_id is None
        assert drv.bridge._queues == {}
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_m2_poisoned_register_rejection_closes_4003_and_revokes_reconnect(monkeypatch) -> None:
    """R6-M2: Poisoned register() rejection closes 4003 'Poisoned sidecar rejected' and revokes reconnect_token (distinct from cross-binding 4003)."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-m2")
        ws_orig = FakeAgentWS()
        await drv.registry.register(
            "dev-m2", "developer", ws_orig, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id="evt-m2",
        )
        await drv.registry.mark_agent_poisoned("dev-m2")

        rec_tok = await drv.adapter.mint_reconnect("dev-m2", "evt-m2", "developer")
        ws_poison = FakeAgentWS([
            _register_frame("dev-m2", role="developer", event_id="evt-m2", ephemeral=False, reconnect_token=rec_tok),
        ])
        await agent_websocket_handler(
            ws_poison, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )

        assert (4003, "Poisoned sidecar rejected") in ws_poison.closes, (
            f"Expected (4003, 'Poisoned sidecar rejected'), got {ws_poison.closes}"
        )
        assert await drv.adapter.verify_reconnect(rec_tok) is None, (
            "reconnect_token not revoked on poisoned register() rejection"
        )

        # Contrast: healthy agent_id bound to evt-1, second WS tries evt-2 -> cross-binding reason
        await drv.persist_event("evt-m2-other")
        ws_healthy = FakeAgentWS()
        await drv.registry.register(
            "dev-m2-healthy", "developer", ws_healthy, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id="evt-m2",
        )
        nonce_other = await drv.adapter.mint_reg_nonce("evt-m2-other", "developer")
        ws_cross = FakeAgentWS([
            _register_frame(
                "dev-m2-healthy", role="developer", event_id="evt-m2-other",
                ephemeral=False, reg_nonce=nonce_other,
            ),
        ])
        await agent_websocket_handler(
            ws_cross, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert (4003, "Agent ID already bound to different event or role") in ws_cross.closes, (
            f"Expected cross-binding close reason, got {ws_cross.closes}"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_m3_claim_busy_expected_event_id_and_evict_locked_retryable(monkeypatch) -> None:
    """R6-M3: claim_busy(..., expected_event_id='evt-other') returns False (and post-mint race revokes token); _evict_locked(..., retryable=True) propagates retryable=True."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        # 1. Direct claim_busy expected_event_id mismatch
        ws1 = FakeAgentWS()
        await drv.registry.register(
            "dev-m3-direct", "developer", ws1, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-1", pod_name="pod-m3",
        )
        ok = await drv.registry.claim_busy(
            "dev-m3-direct", "evt-other", "t-cross", role="developer", expected_event_id="evt-other",
        )
        assert ok is False
        conn1 = await drv.registry.get_by_id("dev-m3-direct")
        assert conn1 is not None and conn1.busy is False

        # 2. Post-mint dispatch_to_agent race where bound_event_id changes during mint() -> claim_busy refuses & revokes
        ws_race = FakeAgentWS()
        sent_frames: list[dict] = []

        async def _send_race(payload: dict) -> None:
            if payload.get("type") == "task":
                sent_frames.append(dict(payload))
                drv.bridge.put(payload["task_id"], {"type": "error", "error": "should-not-send"})

        ws_race.send_json = AsyncMock(side_effect=_send_race)  # type: ignore[method-assign]
        await drv.registry.register(
            "dev-m3-race", "developer", ws_race, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-B", pod_name="pod-m3-race",
        )
        minted: list[str] = []
        orig_mint = drv.adapter.mint

        async def _raced_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted.append(tok)
            conn_r = await drv.registry.get_by_id("dev-m3-race")
            assert conn_r is not None
            conn_r.bound_event_id = "evt-A"
            return tok

        with patch.object(drv.adapter, "mint", side_effect=_raced_mint):
            out, sid = await dispatch_to_agent(
                drv.registry, drv.bridge, "developer", "evt-B", "race task",
                agent_id="dev-m3-race", workspace_scope="global",
            )
        assert out == RETRYABLE_SENTINEL and sid is None
        assert sent_frames == []
        assert len(minted) == 1
        assert await drv.adapter.verify(minted[0]) is None

        # 3. Direct _evict_locked(..., retryable=True) propagates retryable=True to _notify_task_orphaned
        orphaned: list[tuple[str, bool]] = []

        def _on_orphan(tid: str, *, retryable: bool = False) -> None:
            orphaned.append((tid, retryable))
            drv.bridge.put_error(tid, "evicted", retryable=retryable)

        drv.registry.set_task_orphaned_callback(_on_orphan)
        q_ev = drv.bridge.create_queue("t-ev-r6")
        ws_ev = FakeAgentWS()
        await drv.registry.register("dev-ev-r6", "developer", ws_ev, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]
        await drv.registry.mark_busy("dev-ev-r6", "evt-ev", "t-ev-r6", role="developer")

        evicted: list[tuple[str, str]] = []
        to_close: list = []
        async with drv.registry._lock:
            drv.registry._evict_locked(
                "dev-ev-r6", evicted, to_close, "Evicted %s", "dev-ev-r6", retryable=True,
            )
        assert orphaned == [("t-ev-r6", True)], f"Expected retryable=True orphan callback, got {orphaned}"
        sentinel = await asyncio.wait_for(q_ev.get(), timeout=0.5)
        assert sentinel["type"] == ERROR_SENTINEL_TYPE and sentinel["retryable"] is True
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_m4_claim_busy_rejects_empty_task_id_without_corrupting_state() -> None:
    """R6-M4: claim_busy(..., task_id='', allow_busy=True) returns False without corrupting current_task_id or owned_tasks."""
    drv = Round6Driver()
    try:
        ws = FakeAgentWS()
        await drv.registry.register("dev-m4", "developer", ws, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]
        assert await drv.registry.claim_busy("dev-m4", "evt-1", "t-orig", role="developer") is True

        res = await drv.registry.claim_busy("dev-m4", "evt-1", "", role="developer", allow_busy=True)
        assert res is False, "claim_busy must reject empty task_id even when allow_busy=True"

        conn = await drv.registry.get_by_id("dev-m4")
        assert conn is not None
        assert conn.busy is True
        assert conn.current_task_id == "t-orig", f"current_task_id corrupted to {conn.current_task_id!r}"
        assert conn.owned_task_ids == {"t-orig"}

        # Also verify idle connection rejects empty task_id
        ws_idle = FakeAgentWS()
        await drv.registry.register("dev-m4-idle", "developer", ws_idle, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]
        assert await drv.registry.claim_busy("dev-m4-idle", "evt-1", "", role="developer", allow_busy=False) is False
        conn_idle = await drv.registry.get_by_id("dev-m4-idle")
        assert conn_idle is not None and conn_idle.busy is False and conn_idle.current_task_id is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_m5_wake_register_cancelled_error_rolls_back_queue_token_and_idle(monkeypatch) -> None:
    """R6-M5: _handle_wake_register rolls back bridge queue, task_token, and mark_idle when asyncio.CancelledError fires."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-m5")
        ws = FakeAgentWS()
        await drv.registry.register(
            "dev-m5", "developer", ws, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-m5", pod_name="pod-m5",
        )
        minted_toks: list[str] = []
        orig_mint = drv.adapter.mint

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted_toks.append(tok)
            return tok

        ws.send_json = AsyncMock(side_effect=asyncio.CancelledError())  # type: ignore[method-assign]
        on_wake = AsyncMock()
        with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
            with pytest.raises(asyncio.CancelledError):
                await _handle_wake_register(
                    ws, drv.registry, drv.bridge, drv.bb, on_wake, drv.session_store, drv.adapter,  # type: ignore[arg-type]
                    "dev-m5", _wake_frame("wake-r6-m5", event_id="evt-m5", role="developer"),
                )

        assert drv.bridge.get_queue("wake-r6-m5") is None, "CancelledError leaked reserved wake queue"
        conn = await drv.registry.get_by_id("dev-m5")
        assert conn is not None and conn.busy is False and conn.current_task_id is None, (
            f"CancelledError left agent stuck busy: {conn}"
        )
        assert len(minted_toks) == 1
        assert await drv.adapter.verify(minted_toks[0]) is None, "CancelledError leaked wake task_token"
        on_wake.assert_not_called()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_l2_consume_wake_task_missing_queue_marks_idle_and_revokes_token(monkeypatch) -> None:
    """R6-L2: consume_wake_task with missing bridge queue still calls mark_idle(agent_id, task_id=...) and revokes token."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-l2")
        ws = FakeAgentWS()
        await drv.registry.register(
            "dev-l2", "developer", ws, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-l2", pod_name="pod-l2",
        )
        await drv.registry.claim_busy("dev-l2", "evt-l2", "wake-missing-q", role="developer")
        tok_l2 = await drv.adapter.mint(
            TaskTokenClaims(
                task_id="wake-missing-q",
                event_id="evt-l2",
                role="developer",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ),
        )
        out, sid = await consume_wake_task(
            drv.bridge, drv.registry, "dev-l2", "wake-missing-q", "evt-l2", "developer",
            task_token_port=drv.adapter,
        )
        assert out == "Error: Wake task queue not found" and sid is None
        assert await drv.adapter.verify(tok_l2) is None
        conn_after = await drv.registry.get_by_id("dev-l2")
        assert conn_after is not None and conn_after.busy is False and conn_after.current_task_id is None, (
            f"consume_wake_task with missing queue left agent busy: {conn_after}"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r6_l4_poisoned_ephemeral_pod_revokes_squad_siblings_reconnect_tokens(monkeypatch) -> None:
    """R6-L4: Poisoned ephemeral pod revokes same-event squad siblings' reconnect_tokens on mark_agent_poisoned."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-l4")
        nonce_dev = await drv.adapter.mint_reg_nonce("evt-l4", "developer")
        nonce_qe = await drv.adapter.mint_reg_nonce("evt-l4", "qe")

        ws_dev, q_dev, ack_dev = drv.make_live_ws()
        ws_qe, q_qe, ack_qe = drv.make_live_ws()
        await q_dev.put(
            _register_frame(
                "dev-squad-l4", role="developer", event_id="evt-l4",
                ephemeral=True, pod_name="pod-squad-l4", reg_nonce=nonce_dev,
            ),
        )
        await q_qe.put(
            _register_frame(
                "qe-squad-l4", role="qe", event_id="evt-l4",
                ephemeral=True, pod_name="pod-squad-l4", reg_nonce=nonce_qe,
            ),
        )

        t_dev = asyncio.create_task(
            agent_websocket_handler(
                ws_dev, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        t_qe = asyncio.create_task(
            agent_websocket_handler(
                ws_qe, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        try:
            await asyncio.wait_for(ack_dev.wait(), timeout=2.0)
            await asyncio.wait_for(ack_qe.wait(), timeout=2.0)
            tok_dev = next(m for m in ws_dev.sent if m.get("type") == "register_ack")["reconnect_token"]
            tok_qe = next(m for m in ws_qe.sent if m.get("type") == "register_ack")["reconnect_token"]

            q_task = drv.bridge.create_queue("task-l4-dev")
            await drv.registry.claim_busy("dev-squad-l4", "evt-l4", "task-l4-dev", role="developer")
            await q_dev.put({
                "type": "result",
                "task_id": "task-l4-dev",
                "poisoned": True,
                "status": "failed",
                "output": "pod OOM",
            })
            poisoned_frame = await asyncio.wait_for(q_task.get(), timeout=2.0)
            assert poisoned_frame.get("poisoned") is True

            c_dev = await drv.registry.get_by_id("dev-squad-l4", include_poisoned=True)
            c_qe = await drv.registry.get_by_id("qe-squad-l4", include_poisoned=True)
            assert c_dev is not None and c_dev.poisoned is True
            assert c_qe is not None and c_qe.poisoned is True
            assert await drv.adapter.verify_reconnect(tok_dev) is None
            assert await drv.adapter.verify_reconnect(tok_qe) is None, (
                "Same-pod squad sibling's reconnect_token was not revoked when pod was poisoned"
            )
        finally:
            await q_dev.put(None)
            await q_qe.put(None)
            await asyncio.gather(t_dev, t_qe, return_exceptions=True)
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Layer 1: Round-7 Executable Scenarios (R7-H1, R7-L2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r7_h1_mixed_pool_ephemeral_first_precedence() -> None:
    """R7-H1: With idle local developer AND idle ephemeral developer for evt-ephem (and active qe causing get_by_event fallthrough), _resolve_event_agent_conn, handle_reply_to_agent, and handle_message_agent select ephemeral evt-ephem pod BEFORE local sidecar."""
    drv = Round6Driver()
    try:
        evt_doc = await drv.persist_event("evt-ephem")

        # Active squad qe on evt-ephem registered first so get_by_event("evt-ephem") returns qe (role mismatch fallthrough)
        ws_qe = FakeAgentWS()
        await drv.registry.register(
            "eph-qe-r7", "qe", ws_qe, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-ephem", pod_name="pod-r7-ephem",
        )
        assert await drv.registry.claim_busy("eph-qe-r7", "evt-ephem", "t-qe-r7", role="qe") is True

        # Idle local developer sidecar registered BEFORE idle ephemeral developer pod
        ws_local = FakeAgentWS()
        await drv.registry.register(
            "local-dev-r7", "developer", ws_local, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )

        # Idle ephemeral developer pod bound to evt-ephem
        ws_eph = FakeAgentWS()
        await drv.registry.register(
            "eph-dev-r7", "developer", ws_eph, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-ephem", pod_name="pod-r7-ephem",
        )

        # 1. Direct _resolve_event_agent_conn falls through qe mismatch and selects ephemeral over local
        resolved = await _resolve_event_agent_conn(drv.registry, "evt-ephem", "developer")
        assert resolved is not None and resolved.agent_id == "eph-dev-r7" and resolved.ephemeral is True, (
            f"Expected ephemeral eph-dev-r7 before local sidecar, got {getattr(resolved, 'agent_id', None)!r}"
        )

        # 2. handle_reply_to_agent delivers huddle_reply to ws_eph, NOT ws_local
        ctx_reply, _, _ = drv.make_tool_ctx(event_doc=evt_doc)
        ctx_reply.is_task_running.return_value = True
        ctx_reply.get_active_agent_for_event.return_value = "developer"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx_reply, "evt-ephem", {"agent_id": "developer", "message": "reply ephem"}, None)
        assert any(m.get("type") == "huddle_reply" and m.get("content") == "reply ephem" for m in ws_eph.sent), (
            f"Expected huddle_reply on ephemeral ws_eph, got eph={ws_eph.sent} local={ws_local.sent}"
        )
        assert ws_local.sent == [], f"handle_reply_to_agent misrouted to local sidecar: {ws_local.sent}"

        # 3a. handle_message_agent (active running_agent=="developer") delivers proactive_message to ws_eph, NOT ws_local
        ws_eph.sent.clear()
        ctx_msg_active, _, _ = drv.make_tool_ctx(event_doc=evt_doc)
        ctx_msg_active.is_task_running.return_value = True
        ctx_msg_active.get_active_agent_for_event.return_value = "developer"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx_msg_active, "evt-ephem", {"agent_id": "developer", "message": "msg ephem"}, None)
        assert any(m.get("type") == "proactive_message" and m.get("content") == "msg ephem" for m in ws_eph.sent), (
            f"Expected proactive_message on ephemeral ws_eph, got eph={ws_eph.sent} local={ws_local.sent}"
        )
        assert ws_local.sent == [], f"handle_message_agent misrouted to local sidecar: {ws_local.sent}"

        # 3b. handle_message_agent (idle dispatch branch) checks get_ephemeral BEFORE get_available
        lookup_order: list[str] = []
        orig_get_eph = drv.registry.get_ephemeral
        orig_get_avail = drv.registry.get_available

        async def _spy_eph(eid: str, role: str | None = None):
            lookup_order.append("get_ephemeral")
            return await orig_get_eph(eid, role)

        async def _spy_avail(role: str):
            lookup_order.append("get_available")
            return await orig_get_avail(role)

        ctx_msg_idle, _, run_calls_idle = drv.make_tool_ctx(event_doc=evt_doc)
        with (
            patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
            patch.object(drv.registry, "get_ephemeral", side_effect=_spy_eph),
            patch.object(drv.registry, "get_available", side_effect=_spy_avail),
        ):
            await handle_message_agent(ctx_msg_idle, "evt-ephem", {"agent_id": "developer", "message": "dispatch ephem"}, None)
        assert len(run_calls_idle) == 1
        assert lookup_order and lookup_order[0] == "get_ephemeral", (
            f"Expected get_ephemeral before get_available in idle handle_message_agent, got order={lookup_order}"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r7_h1_cross_event_proactive_message_blocked() -> None:
    """R7-H1: Persistent local sidecar busy on evt-A must NOT receive evt-B's proactive_message; evt-A delivers cleanly."""
    drv = Round6Driver()
    try:
        evt_a = await drv.persist_event("evt-A")
        evt_b = await drv.persist_event("evt-B")

        ws_local = FakeAgentWS()
        await drv.registry.register(
            "local-dev-a", "developer", ws_local, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("local-dev-a", "evt-A", "task-evt-a", role="developer") is True

        # Cross-event evt-B message with no connection for evt-B must be blocked/dropped
        ctx_b, _, run_calls_b = drv.make_tool_ctx(event_doc=evt_b)
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx_b, "evt-B", {"agent_id": "developer", "message": "secret B"}, None)

        assert ws_local.sent == [], (
            f"Cross-event proactive_message for evt-B leaked to local sidecar busy on evt-A: {ws_local.sent}"
        )
        assert run_calls_b == []

        # Same-event evt-A message when current_event_id == 'evt-A' delivers cleanly (both fallback and active paths)
        ctx_a_fallback, _, _ = drv.make_tool_ctx(event_doc=evt_a)
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx_a_fallback, "evt-A", {"agent_id": "developer", "message": "for A fallback"}, None)
        assert any(
            m.get("type") == "proactive_message" and m.get("content") == "for A fallback" and m.get("event_id") == "evt-A"
            for m in ws_local.sent
        ), f"Expected evt-A proactive_message via busy fallback, got {ws_local.sent}"

        ws_local.sent.clear()
        ctx_a_active, _, _ = drv.make_tool_ctx(event_doc=evt_a)
        ctx_a_active.is_task_running.return_value = True
        ctx_a_active.get_active_agent_for_event.return_value = "developer"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx_a_active, "evt-A", {"agent_id": "developer", "message": "for A active"}, None)
        assert any(
            m.get("type") == "proactive_message" and m.get("content") == "for A active" and m.get("event_id") == "evt-A"
            for m in ws_local.sent
        ), f"Expected evt-A proactive_message via active task path, got {ws_local.sent}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r7_l2_wake_register_derives_expires_at_from_dispatch_timeout(monkeypatch) -> None:
    """R7-L2: _handle_wake_register derives task_token expires_at from dispatch._dispatch_timeout_s() + 15, not hardcoded + 3015."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    monkeypatch.setenv("DISPATCH_TIMEOUT_S", "600")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-r7-l2")
        ws = FakeAgentWS()
        await drv.registry.register(
            "dev-r7-l2", "developer", ws, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-r7-l2", pod_name="pod-r7-l2",
        )
        captured_claims: list[TaskTokenClaims] = []
        orig_mint = drv.adapter.mint

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            captured_claims.append(claims)
            return await orig_mint(claims)

        on_wake = AsyncMock()
        now_before = time.time()
        with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
            await _handle_wake_register(
                ws, drv.registry, drv.bridge, drv.bb, on_wake, drv.session_store, drv.adapter,  # type: ignore[arg-type]
                "dev-r7-l2", _wake_frame("wake-r7-l2", event_id="evt-r7-l2", role="developer"),
            )
        now_after = time.time()

        assert len(captured_claims) == 1
        exp = captured_claims[0].expires_at
        assert (now_before + 615 - 2) <= exp <= (now_after + 615 + 2), (
            f"Expected expires_at around now + 615 (DISPATCH_TIMEOUT_S=600 + 15), got delta={exp - now_before:.1f}s"
        )
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Layer 1: Round-8 Executable Scenarios (R8-H1, R8-M2, R8-M3, R8-L1, R8-L2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r8_h1_resolve_event_agent_conn_matches_role_without_idle_fallback() -> None:
    """R8-H1: With two local roles on event_id (architect first, developer second) plus an unrelated idle developer, _resolve_event_agent_conn returns the developer bound to event_id; when none is on event_id, returns None without idle fallback."""
    drv = Round6Driver()
    try:
        evt_doc = await drv.persist_event("evt-r8-h1")
        await drv.persist_event("evt-r8-none")

        ws_arch = FakeAgentWS()
        await drv.registry.register(
            "arch-r8-h1", "architect", ws_arch, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("arch-r8-h1", "evt-r8-h1", "t-arch-r8", role="architect") is True

        ws_dev_active = FakeAgentWS()
        await drv.registry.register(
            "dev-active-r8-h1", "developer", ws_dev_active, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("dev-active-r8-h1", "evt-r8-h1", "t-dev-r8", role="developer") is True

        ws_dev_idle = FakeAgentWS()
        await drv.registry.register(
            "dev-idle-r8-h1", "developer", ws_dev_idle, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )

        # 1. Must resolve dev-active-r8-h1 (not dev-idle-r8-h1) despite architect preceding it in registry
        resolved = await _resolve_event_agent_conn(drv.registry, "evt-r8-h1", "developer")
        assert resolved is not None and resolved.agent_id == "dev-active-r8-h1", (
            f"Expected active local dev-active-r8-h1 on evt-r8-h1, got {getattr(resolved, 'agent_id', None)!r}"
        )

        # 2. handle_reply_to_agent delivers huddle_reply to ws_dev_active, NOT ws_dev_idle
        ctx_reply, _, _ = drv.make_tool_ctx(event_doc=evt_doc)
        ctx_reply.is_task_running.return_value = True
        ctx_reply.get_active_agent_for_event.return_value = "developer"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_reply_to_agent(ctx_reply, "evt-r8-h1", {"agent_id": "developer", "message": "huddle r8"}, None)
        assert any(m.get("type") == "huddle_reply" and m.get("content") == "huddle r8" for m in ws_dev_active.sent), (
            f"Expected huddle_reply on ws_dev_active, got active={ws_dev_active.sent} idle={ws_dev_idle.sent}"
        )
        assert ws_dev_idle.sent == [], f"handle_reply_to_agent leaked to unrelated idle developer: {ws_dev_idle.sent}"

        # 3. When NO developer is on evt-r8-none, _resolve_event_agent_conn must return None (no idle get_available fallback)
        resolved_none = await _resolve_event_agent_conn(drv.registry, "evt-r8-none", "developer")
        assert resolved_none is None, (
            f"Expected None when no developer is active/bound on evt-r8-none, got {getattr(resolved_none, 'agent_id', None)!r}"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r8_h1_handle_message_agent_active_unreachable_writes_undelivered_tool_result() -> None:
    """R8-H1: handle_message_agent active branch writes an undelivered tool_result when active connection is unreachable (ws is None)."""
    drv = Round6Driver()
    try:
        evt_doc = await drv.persist_event("evt-r8-unreach")
        ws_dev = FakeAgentWS()
        await drv.registry.register(
            "dev-unreach-r8", "developer", ws_dev, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("dev-unreach-r8", "evt-r8-unreach", "t-unreach", role="developer") is True
        conn = await drv.registry.get_by_id("dev-unreach-r8")
        assert conn is not None
        conn.ws = None  # Simulate unreachable socket

        ctx, turns, _ = drv.make_tool_ctx(event_doc=evt_doc)
        ctx.is_task_running.return_value = True
        ctx.get_active_agent_for_event.return_value = "developer"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx, "evt-r8-unreach", {"agent_id": "developer", "message": "ping?"}, None)

        assert any(
            t.actor == "brain"
            and t.action == "tool_result"
            and t.waitingFor == "message_agent"
            and "not delivered" in (t.thoughts or "").lower()
            for t in turns
        ), f"Expected undelivered tool_result turn when active conn ws is None, got turns={turns}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r8_m2_handle_message_agent_checks_active_role_before_idle_replica() -> None:
    """R8-M2: handle_message_agent routes to already-busy local connection on (event_id, role) instead of spawning duplicate via idle get_available(role)."""
    drv = Round6Driver()
    try:
        evt_doc = await drv.persist_event("evt-r8-m2")
        evt_other = await drv.persist_event("evt-r8-m2-other")

        ws_busy = FakeAgentWS()
        await drv.registry.register(
            "dev-busy-m2", "developer", ws_busy, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("dev-busy-m2", "evt-r8-m2", "t-busy-m2", role="developer") is True

        ws_idle = FakeAgentWS()
        await drv.registry.register(
            "dev-idle-m2", "developer", ws_idle, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )

        # qe is running_agent on evt-r8-m2, while dev-busy-m2 is already busy on evt-r8-m2
        ctx, _, run_calls = drv.make_tool_ctx(event_doc=evt_doc)
        ctx.is_task_running.return_value = True
        ctx.get_active_agent_for_event.return_value = "qe"
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx, "evt-r8-m2", {"agent_id": "developer", "message": "avoid dup spawn"}, None)

        assert run_calls == [], f"Expected no duplicate run_agent_task spawn when developer already busy on evt-r8-m2, got {run_calls}"
        assert any(
            m.get("type") == "proactive_message" and m.get("content") == "avoid dup spawn" and m.get("event_id") == "evt-r8-m2"
            for m in ws_busy.sent
        ), f"Expected proactive_message on already-busy dev-busy-m2, got busy={ws_busy.sent} idle={ws_idle.sent}"
        assert ws_idle.sent == []

        # Positive control: unrelated evt-r8-m2-other still dispatches via idle dev-idle-m2
        ctx_other, _, run_calls_other = drv.make_tool_ctx(event_doc=evt_other)
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            await handle_message_agent(ctx_other, "evt-r8-m2-other", {"agent_id": "developer", "message": "new event"}, None)
        assert len(run_calls_other) == 1
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r8_m2_dispatch_to_agent_prefers_ephemeral_before_available() -> None:
    """R8-M2: dispatch_to_agent (agent_id=None) probes get_ephemeral(event_id, role) before falling back to get_available(role)."""
    drv = Round6Driver()
    try:
        await drv.persist_event("evt-r8-m2-disp")

        ws_local = FakeAgentWS()
        ws_eph = FakeAgentWS()

        async def _reply_local(payload: dict) -> None:
            ws_local.sent.append(dict(payload))
            if payload.get("type") == "task":
                drv.bridge.put(payload["task_id"], {
                    "type": "result",
                    "task_id": payload["task_id"],
                    "status": "success",
                    "output": "local-wrong",
                })

        async def _reply_eph(payload: dict) -> None:
            ws_eph.sent.append(dict(payload))
            if payload.get("type") == "task":
                drv.bridge.put(payload["task_id"], {
                    "type": "result",
                    "task_id": payload["task_id"],
                    "status": "success",
                    "output": "eph-ok",
                })

        ws_local.send_json = AsyncMock(side_effect=_reply_local)  # type: ignore[method-assign]
        ws_eph.send_json = AsyncMock(side_effect=_reply_eph)  # type: ignore[method-assign]

        await drv.registry.register(
            "local-dev-m2-disp", "developer", ws_local, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        await drv.registry.register(
            "eph-dev-m2-disp", "developer", ws_eph, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-r8-m2-disp", pod_name="pod-r8-m2-disp",
        )

        out, _ = await dispatch_to_agent(
            drv.registry, drv.bridge, "developer", "evt-r8-m2-disp", "ephemeral first", workspace_scope="global",
        )
        assert out == "eph-ok", f"Expected ephemeral dispatch before local get_available, got {out!r}"
        assert any(m.get("type") == "task" for m in ws_eph.sent)
        assert ws_local.sent == [], f"dispatch_to_agent hit local sidecar instead of ephemeral pod: {ws_local.sent}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r8_m3_invalid_dispatch_timeout_s_falls_back_and_clamps(monkeypatch) -> None:
    """R8-M3: Invalid DISPATCH_TIMEOUT_S ('abc', '0', '-5') must not raise ValueError; invalid falls back to 3000 and non-positive clamps >= 1."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-r8-m3")
        ws = FakeAgentWS()
        await drv.registry.register(
            "dev-r8-m3", "developer", ws, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-r8-m3", pod_name="pod-r8-m3",
        )

        # 1. Non-integer DISPATCH_TIMEOUT_S -> falls back to 3000 without ValueError
        monkeypatch.setenv("DISPATCH_TIMEOUT_S", "abc")
        assert _dispatch_timeout_s() == 3000
        captured: list[TaskTokenClaims] = []
        orig_mint = drv.adapter.mint

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            captured.append(claims)
            return await orig_mint(claims)

        with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
            now_b = time.time()
            await _handle_wake_register(
                ws, drv.registry, drv.bridge, drv.bb, AsyncMock(), drv.session_store, drv.adapter,  # type: ignore[arg-type]
                "dev-r8-m3", _wake_frame("wake-r8-m3-abc", event_id="evt-r8-m3", role="developer"),
            )
            now_a = time.time()
        assert (now_b + 3015 - 2) <= captured[-1].expires_at <= (now_a + 3015 + 2)
        await drv.registry.mark_idle("dev-r8-m3", task_id="wake-r8-m3-abc")

        # 2. Zero / negative DISPATCH_TIMEOUT_S -> clamps >= 1 without ValueError
        for idx, raw_val in enumerate(("0", "-5")):
            monkeypatch.setenv("DISPATCH_TIMEOUT_S", raw_val)
            clamped = _dispatch_timeout_s()
            assert clamped >= 1, f"Expected DISPATCH_TIMEOUT_S={raw_val!r} to clamp >= 1, got {clamped}"
            tid = f"wake-r8-m3-clamp-{idx}"
            with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
                now_b = time.time()
                await _handle_wake_register(
                    ws, drv.registry, drv.bridge, drv.bb, AsyncMock(), drv.session_store, drv.adapter,  # type: ignore[arg-type]
                    "dev-r8-m3", _wake_frame(tid, event_id="evt-r8-m3", role="developer"),
                )
            assert captured[-1].expires_at >= now_b + 16 - 2
            await drv.registry.mark_idle("dev-r8-m3", task_id=tid)
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_ephemeral", ["false", 1])
async def test_r8_l1_register_rejects_non_bool_ephemeral_with_4003(monkeypatch, bad_ephemeral) -> None:
    """R8-L1: WS register payload with non-bool ephemeral ('false', 1) must close with 4003."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-r8-l1")
        nonce = await drv.adapter.mint_reg_nonce("evt-r8-l1", "developer")
        frame = _register_frame(
            "dev-r8-l1", role="developer", event_id="evt-r8-l1",
            ephemeral=False, pod_name="pod-r8-l1", reg_nonce=nonce,
        )
        frame["ephemeral"] = bad_ephemeral
        ws = FakeAgentWS([frame])

        await agent_websocket_handler(
            ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )

        assert any(code == 4003 for code, _ in ws.closes), (
            f"Expected 4003 close for non-bool ephemeral={bad_ephemeral!r}, got {ws.closes}"
        )
        assert not any(m.get("type") == "register_ack" for m in ws.sent)
        assert await drv.registry.get_by_id("dev-r8-l1", include_pending=True) is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r8_l2_send_to_agent_role_specific_and_tool_ctx_forwards_parallel(monkeypatch) -> None:
    """R8-L2: Brain.send_to_agent resolves role-specific agent_conn (not arbitrary first get_by_event role) and _BrainToolContext.run_agent_task forwards parallel=parallel."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round6Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-r8-l2")
        await drv.session_store.put(
            "evt-r8-l2", "developer", "sess-dev-l2", mode="message",
            team_id="team-alpha", workspace_scope="team",
        )

        ws_arch = FakeAgentWS()
        ws_eph_dev = FakeAgentWS()

        async def _reply_arch(payload: dict) -> None:
            ws_arch.sent.append(dict(payload))
            if payload.get("type") == "task":
                drv.bridge.put(payload["task_id"], {
                    "type": "result",
                    "task_id": payload["task_id"],
                    "status": "success",
                    "output": "arch-wrong",
                })

        async def _reply_dev(payload: dict) -> None:
            ws_eph_dev.sent.append(dict(payload))
            if payload.get("type") == "task":
                drv.bridge.put(payload["task_id"], {
                    "type": "result",
                    "task_id": payload["task_id"],
                    "status": "success",
                    "output": "dev-ok",
                })

        ws_arch.send_json = AsyncMock(side_effect=_reply_arch)  # type: ignore[method-assign]
        ws_eph_dev.send_json = AsyncMock(side_effect=_reply_dev)  # type: ignore[method-assign]

        # architect busy on evt-r8-l2 registered first; ephemeral developer bound to evt-r8-l2
        await drv.registry.register(
            "arch-r8-l2", "architect", ws_arch, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=False, event_id=None,
        )
        assert await drv.registry.claim_busy("arch-r8-l2", "evt-r8-l2", "t-arch-l2", role="architect") is True
        await drv.registry.register(
            "eph-dev-r8-l2", "developer", ws_eph_dev, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-r8-l2", pod_name="pod-r8-l2",
        )

        brain = Brain(blackboard=drv.bb, agents={})
        brain._ws_mode = "reverse"
        brain._session_store = drv.session_store
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
            out = await brain.send_to_agent("evt-r8-l2", "developer", "follow up developer")

        assert out == "dev-ok", f"Expected send_to_agent to route to role-matching developer, got {out!r}"
        assert any(m.get("type") == "task" for m in ws_eph_dev.sent)
        assert ws_arch.sent == [], f"send_to_agent misrouted developer task to architect: {ws_arch.sent}"

        # Part 2: _BrainToolContext.run_agent_task forwards parallel=parallel to Brain._run_agent_task
        called_ev = asyncio.Event()
        captured_kwargs: dict = {}

        async def _spy_run_agent_task(*args, **kwargs) -> None:
            captured_kwargs.update(kwargs)
            called_ev.set()

        brain._run_agent_task = _spy_run_agent_task  # type: ignore[method-assign]
        ctx = _BrainToolContext(brain)
        await ctx.run_agent_task(
            "evt-r8-l2-par", "developer", None, "msg", "./events/event-evt-r8-l2-par.md",
            1, mode="message", parallel=True, work_style="autonomous",
        )
        await asyncio.wait_for(called_ev.wait(), timeout=2.0)
        assert captured_kwargs.get("parallel") is True, (
            f"Expected _BrainToolContext.run_agent_task to forward parallel=True, got kwargs={captured_kwargs}"
        )
        assert "evt-r8-l2-par" not in brain._active_tasks
    finally:
        await drv.close()
