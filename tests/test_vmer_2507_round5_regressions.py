# BlackBoard/tests/test_vmer_2507_round5_regressions.py
# @ai-rules:
# 1. [Purpose]: 4-Layer Farley ATDD executable specifications for VMER-2507 Round-5 review findings
#    (R5-H1..R5-H6, R5-M1, R5-M2, R5-M4, R5-L3, R5-L4, R5-L6).
# 2. [Constraint]: Zero live Redis, WebSocket, Tekton, or LLM calls; uses FakeRedis, TaskTokenRedisAdapter,
#    AgentRegistry, TaskBridge, and in-memory AsyncMock WebSocket doubles.
# 3. [Gotcha]: Always reset iam_runtime in teardown and never modify production files from test specs.
"""4-Layer ATDD executable specifications for VMER-2507 Round-5 regressions."""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from fastapi import WebSocketDisconnect
from redis.exceptions import RedisError

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.agent_ws_handler import _revoke_reconnect, agent_websocket_handler
from src.agents.dispatch import RETRYABLE_SENTINEL, dispatch_to_agent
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


class Round5Driver:
    """Protocol driver bridging FakeRedis, TaskTokenRedisAdapter, Registry, Bridge, and WS."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.adapter = TaskTokenRedisAdapter(self.redis)
        self.bb = BlackboardState(self.redis)
        self.session_store = AgentSessionStore(self.redis)
        self.registry = AgentRegistry()
        self.bridge = TaskBridge()
        self.wake_calls: list[tuple[dict, str]] = []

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
            event=EventInput(reason="r5-test", evidence="r5-evidence"),
            queued_at=time.time(),
        )
        await self.bb.redis.set(f"{self.bb.EVENT_PREFIX}{eid}", doc.model_dump_json())
        return doc

    def make_live_ws(self, *, fail_fast_bridge: bool = True) -> tuple[FakeAgentWS, asyncio.Queue[dict | None], list[dict]]:
        in_q: asyncio.Queue[dict | None] = asyncio.Queue()
        sent_tasks: list[dict] = []

        async def _recv():
            item = await in_q.get()
            if item is None:
                raise WebSocketDisconnect()
            return item

        ws = FakeAgentWS()
        ws.receive_json = AsyncMock(side_effect=_recv)

        async def _send(payload: dict) -> None:
            ws.sent.append(dict(payload))
            if payload.get("type") == "task":
                sent_tasks.append(dict(payload))
                if fail_fast_bridge:
                    self.bridge.put(payload["task_id"], {"type": "error", "error": "unexpected-task-send"})

        ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
        return ws, in_q, sent_tasks

    async def close(self) -> None:
        iam_runtime.reset_iam_runtime()
        await self.redis.aclose()


# ---------------------------------------------------------------------------
# Layer 1: Executable Scenarios (R5-H1..R5-H6, R5-M1, R5-M2, R5-M4, R5-L3/4/6)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r5_h1_registry_excludes_ephemeral_and_event_bound_and_dispatch_refuses_cross_event(
    monkeypatch,
) -> None:
    """R5-H1: get_available/get_by_role exclude ephemeral/event-bound pods; cross-event dispatch refuses with RETRYABLE_SENTINEL and revokes token."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        ws_eph = AsyncMock()
        ws_bound = AsyncMock()
        ws_local = AsyncMock()

        await drv.registry.register(
            "dev-eph-A", "developer", ws_eph, [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-A", pod_name="pod-eph-a",
        )
        await drv.registry.register(
            "dev-bound-A", "developer", ws_bound, [], "claude", "claude-sonnet-5",
            ephemeral=False, event_id="evt-A",
        )

        # Idle ephemeral / event-bound pods must NOT be selected by generic role lookup
        assert await drv.registry.get_available("developer") is None
        assert await drv.registry.get_by_role("developer") is None

        # Register local non-ephemeral unbound sidecar -> must be selected
        await drv.registry.register(
            "dev-local-1", "developer", ws_local, [], "claude", "claude-sonnet-5",
            ephemeral=False, event_id=None,
        )
        avail = await drv.registry.get_available("developer")
        by_role = await drv.registry.get_by_role("developer")
        assert avail is not None and avail.agent_id == "dev-local-1"
        assert by_role is not None and by_role.agent_id == "dev-local-1"

        # Cross-event dispatch_to_agent(..., agent_id="dev-eph-A", event_id="evt-B") must refuse
        sent_task_frames: list[dict] = []

        async def _send_eph(payload: dict) -> None:
            if payload.get("type") == "task":
                sent_task_frames.append(dict(payload))
                drv.bridge.put(payload["task_id"], {"type": "error", "error": "cross-event-sent"})

        ws_eph.send_json = AsyncMock(side_effect=_send_eph)

        minted_tokens: list[str] = []
        orig_mint = drv.adapter.mint

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted_tokens.append(tok)
            return tok

        with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
            out, sid = await dispatch_to_agent(
                drv.registry, drv.bridge, "developer", "evt-B", "cross event task",
                agent_id="dev-eph-A", workspace_scope="global",
            )

        assert out == RETRYABLE_SENTINEL
        assert sid is None
        assert sent_task_frames == [], f"Cross-event task sent to bound pod: {sent_task_frames}"
        assert minted_tokens == [], f"Early cross-event refusal must not mint a token: {minted_tokens}"
        conn = await drv.registry.get_by_id("dev-eph-A")
        assert conn is not None and conn.busy is False
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_h2_l6_task_stack_lifo_non_lifo_and_three_task_restoration() -> None:
    """R5-H2 & R5-L6(b,c): Non-LIFO, reverse-LIFO (E0!=E1, R0=None vs R1='developer'), and 3-task mid-flight completion restore exact (task, event, role)."""
    drv = Round5Driver()
    try:
        ws = FakeAgentWS()
        await drv.registry.register("dev-stack", "architect", ws, [], "claude", "claude-sonnet-5")

        # 1. Non-LIFO: T0 + T1, T0 finishes first -> T1 stays active with (E1, R1), T0 dropped from owned_task_ids
        await drv.registry.mark_busy("dev-stack", "E0", "T0", role="architect")
        await drv.registry.mark_busy("dev-stack", "E1", "T1", role="developer")
        await drv.registry.mark_idle("dev-stack", task_id="T0")
        conn = await drv.registry.get_by_id("dev-stack")
        assert conn is not None
        assert conn.busy is True
        assert conn.current_task_id == "T1"
        assert conn.current_event_id == "E1"
        assert conn.current_role == "developer"
        assert "T0" not in conn.owned_task_ids
        assert conn.owned_task_ids == {"T1"}

        # Clear remaining T1
        await drv.registry.mark_idle("dev-stack", task_id="T1")
        assert conn.busy is False and conn.current_task_id is None

        # 2. Reverse LIFO: T0(E0, role=None) then T1(E1 != E0, role="developer"), T1 finishes first -> atomically restores (T0, E0, None)
        await drv.registry.mark_busy("dev-stack", "E0", "T0", role=None)
        await drv.registry.mark_busy("dev-stack", "E1", "T1", role="developer")
        await drv.registry.mark_idle("dev-stack", task_id="T1")
        assert conn.busy is True
        assert conn.current_task_id == "T0"
        assert conn.current_event_id == "E0", f"Expected E0 restored, got {conn.current_event_id!r}"
        assert conn.current_role is None, f"Expected role None restored, got {conn.current_role!r}"
        assert conn.owned_task_ids == {"T0"}
        await drv.registry.mark_idle("dev-stack", task_id="T0")

        # 3. 3-task stack T0 -> T1 -> T2: T1 completes mid-flight -> T2 untouched; T2 completes -> T0 restored; T0 completes -> idle
        await drv.registry.mark_busy("dev-stack", "E0", "T0", role="architect")
        await drv.registry.mark_busy("dev-stack", "E1", "T1", role="developer")
        await drv.registry.mark_busy("dev-stack", "E2", "T2", role="qe")

        await drv.registry.mark_idle("dev-stack", task_id="T1")
        assert conn.busy is True
        assert conn.current_task_id == "T2"
        assert conn.current_event_id == "E2"
        assert conn.current_role == "qe"
        assert conn.owned_task_ids == {"T0", "T2"}

        await drv.registry.mark_idle("dev-stack", task_id="T2")
        assert conn.busy is True
        assert conn.current_task_id == "T0"
        assert conn.current_event_id == "E0"
        assert conn.current_role == "architect"
        assert conn.owned_task_ids == {"T0"}

        await drv.registry.mark_idle("dev-stack", task_id="T0")
        assert conn.busy is False
        assert conn.current_task_id is None
        assert conn.current_event_id is None
        assert conn.current_role is None
        assert conn.owned_task_ids == set()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_h2_l6_late_t0_frame_dropped_and_dispatch_finally_toctou_does_not_rewedge_t0(
    monkeypatch,
) -> None:
    """R5-H2 & R5-L6(b,c): Late T0 frame dropped after T0 mark_idle while T1 runs; dispatch finally TOCTOU never re-wedges finished T0."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-r5-h2")
        in_q: asyncio.Queue[dict | None] = asyncio.Queue()
        await in_q.put(_register_frame("dev-r5-h2", role="developer", ephemeral=False))
        ack_ev = asyncio.Event()
        t1_sent_ev = asyncio.Event()
        t1_ids: list[str] = []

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
            elif payload.get("type") == "task":
                t1_ids.append(payload["task_id"])
                t1_sent_ev.set()

        ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
        ws_task = asyncio.create_task(
            agent_websocket_handler(
                ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        try:
            await asyncio.wait_for(ack_ev.wait(), timeout=2.0)

            # T0 starts on dev-r5-h2
            q_t0 = drv.bridge.create_queue("task-t0")
            await drv.registry.mark_busy("dev-r5-h2", "evt-r5-h2", "task-t0", role="developer")

            # T1 dispatches via override mode="message"
            t1_task = asyncio.create_task(
                dispatch_to_agent(
                    drv.registry, drv.bridge, "developer", "evt-r5-h2", "override msg",
                    agent_id="dev-r5-h2", mode="message", workspace_scope="team", team_id="team-alpha",
                ),
            )
            await asyncio.wait_for(t1_sent_ev.wait(), timeout=2.0)
            t1_id = t1_ids[0]

            # T0 completes BEFORE T1 finishes
            await drv.registry.mark_idle("dev-r5-h2", task_id="task-t0")
            conn = await drv.registry.get_by_id("dev-r5-h2")
            assert conn is not None and conn.current_task_id == t1_id

            # Late T0 frame on WS must be dropped while T1 stays running
            await in_q.put({"type": "progress", "task_id": "task-t0", "message": "late-t0"})
            await asyncio.sleep(0.05)
            assert q_t0.empty(), "Late T0 frame was routed after T0 mark_idle"

            # Finish T1 -> agent must become completely idle (not restored to finished T0)
            await in_q.put({"type": "result", "task_id": t1_id, "status": "success", "output": "t1-done"})
            out, _ = await asyncio.wait_for(t1_task, timeout=2.0)
            assert out == "t1-done"
            assert conn.busy is False
            assert conn.current_task_id is None

            # Sub-case 2: Concurrent mark_idle(T0) winning _lock right before dispatch_to_agent finally restore
            await drv.registry.mark_busy("dev-r5-h2", "evt-r5-h2", "task-t0-race", role="developer")
            t1_ids.clear()
            t1_sent_ev.clear()
            orig_mark_idle = drv.registry.mark_idle
            t0_race_finished = False

            async def _spy_mark_idle(aid: str, task_id: str | None = None) -> None:
                nonlocal t0_race_finished
                if aid == "dev-r5-h2" and t1_ids and task_id == t1_ids[0] and not t0_race_finished:
                    t0_race_finished = True
                    await orig_mark_idle("dev-r5-h2", task_id="task-t0-race")
                await orig_mark_idle(aid, task_id=task_id)

            with patch.object(drv.registry, "mark_idle", side_effect=_spy_mark_idle):
                t1_race_task = asyncio.create_task(
                    dispatch_to_agent(
                        drv.registry, drv.bridge, "developer", "evt-r5-h2", "override race",
                        agent_id="dev-r5-h2", mode="message", workspace_scope="team", team_id="team-alpha",
                    ),
                )
                await asyncio.wait_for(t1_sent_ev.wait(), timeout=2.0)
                await in_q.put({"type": "result", "task_id": t1_ids[0], "status": "success", "output": "t1-race-done"})
                out_race, _ = await asyncio.wait_for(t1_race_task, timeout=2.0)
                assert out_race == "t1-race-done"

            assert t0_race_finished is True, "Spy did not intercept dispatch_to_agent finally mark_idle(t1)"

            conn_after = await drv.registry.get_by_id("dev-r5-h2")
            assert conn_after is not None
            assert conn_after.busy is False, f"dispatch_to_agent finally re-wedged finished T0: {conn_after}"
            assert conn_after.current_task_id is None
            assert conn_after.owned_task_ids == set()
        finally:
            await in_q.put(None)
            await ws_task
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_h3_l6_evict_and_unregister_notify_all_owned_tasks() -> None:
    """R5-H3 & R5-L6(a): Both _evict_locked and unregister notify _notify_task_orphaned for ALL tasks in owned_task_ids."""
    drv = Round5Driver()
    try:
        orphaned: list[tuple[str, bool]] = []

        def _on_orphan(task_id: str, *, retryable: bool = False) -> None:
            orphaned.append((task_id, retryable))
            drv.bridge.put_error(task_id, "orphaned", retryable=retryable)

        drv.registry.set_task_orphaned_callback(_on_orphan)

        # 1. _evict_locked (replacement socket on same agent_id)
        q0 = drv.bridge.create_queue("task-ev-0")
        q1 = drv.bridge.create_queue("task-ev-1")
        ws_old = AsyncMock()
        ws_new = AsyncMock()
        await drv.registry.register("dev-evict", "developer", ws_old, [], "claude", "claude-sonnet-5")
        await drv.registry.mark_busy("dev-evict", "evt-1", "task-ev-0", role="developer")
        await drv.registry.mark_busy("dev-evict", "evt-1", "task-ev-1", role="developer")
        await drv.registry.mark_agent_poisoned("dev-evict")

        # Note: register on poisoned existing is tested in R5-H5; here test non-poisoned eviction AND/OR unregister
        # Reset poisoned for eviction path if R5-H5 blocks poisoned overwrite, so _evict_locked runs cleanly:
        conn = await drv.registry.get_by_id("dev-evict", include_poisoned=True)
        assert conn is not None
        conn.poisoned = False

        await drv.registry.register("dev-evict", "developer", ws_new, [], "claude", "claude-sonnet-5")

        evict_ids = {tid for tid, _ in orphaned}
        assert evict_ids == {"task-ev-0", "task-ev-1"}, f"_evict_locked missed owned tasks: {orphaned}"
        assert (await asyncio.wait_for(q0.get(), timeout=0.5))["type"] == ERROR_SENTINEL_TYPE
        assert (await asyncio.wait_for(q1.get(), timeout=0.5))["type"] == ERROR_SENTINEL_TYPE

        # 2. unregister with multiple owned tasks
        orphaned.clear()
        q2 = drv.bridge.create_queue("task-unreg-0")
        q3 = drv.bridge.create_queue("task-unreg-1")
        ws_u = AsyncMock()
        await drv.registry.register("dev-unreg", "developer", ws_u, [], "claude", "claude-sonnet-5")
        await drv.registry.mark_busy("dev-unreg", "evt-2", "task-unreg-0", role="developer")
        await drv.registry.mark_busy("dev-unreg", "evt-2", "task-unreg-1", role="developer")
        await drv.registry.unregister("dev-unreg", ws=ws_u, retryable=True)

        assert set(orphaned) == {("task-unreg-0", True), ("task-unreg-1", True)}, (
            f"unregister missed owned tasks or retryable flag: {orphaned}"
        )
        m2 = await asyncio.wait_for(q2.get(), timeout=0.5)
        m3 = await asyncio.wait_for(q3.get(), timeout=0.5)
        assert m2["type"] == ERROR_SENTINEL_TYPE and m2["retryable"] is True
        assert m3["type"] == ERROR_SENTINEL_TYPE and m3["retryable"] is True
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_h4_concurrent_wake_register_duplicate_task_id_audit_and_no_port(monkeypatch) -> None:
    """R5-H4: Duplicate wake_task_id in audit mode (FileExistsError from mint) or token_port=None rejects loser, preserves winner queue & token."""
    from src.agents import agent_ws_handler as ws_mod

    # Part A: audit mode with cross-worker / concurrent FileExistsError from mint()
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        await drv.persist_event("evt-h4-a1")
        await drv.persist_event("evt-h4-a2")
        ws1 = FakeAgentWS()
        ws2 = FakeAgentWS()
        await drv.registry.register(
            "dev-h4-1", "developer", ws1, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h4-a1", pod_name="pod-1",
        )
        await drv.registry.register(
            "dev-h4-2", "developer", ws2, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h4-a2", pod_name="pod-2",
        )

        # 1. Pre-minted token in Redis (cross-worker duplicate task_id) -> mint raises FileExistsError in audit mode
        pre_claims = TaskTokenClaims(
            task_id="wake-h4-dup-cross",
            event_id="evt-h4-a1",
            role="developer",
            workspace_scope="team",
            team_id="team-alpha",
            created_by_email="alice@redhat.com",
            expires_at=time.time() + 3015,
        )
        winner_tok = await drv.adapter.mint(pre_claims)
        on_wake_calls: list[tuple[dict, str]] = []

        async def _on_wake(d: dict, aid: str) -> None:
            on_wake_calls.append((dict(d), aid))

        await ws_mod._handle_wake_register(
            ws2, drv.registry, drv.bridge, drv.bb, _on_wake, drv.session_store, drv.adapter,  # type: ignore[arg-type]
            "dev-h4-2", _wake_frame("wake-h4-dup-cross", event_id="evt-h4-a2", role="developer"),
        )
        assert any(
            m.get("type") == "wake_rejected" and "Duplicate task_id" in m.get("reason", "")
            for m in ws2.sent
        ), f"Expected wake_rejected('Duplicate task_id') on FileExistsError in audit mode, got {ws2.sent}"
        assert not any(m.get("type") == "wake_ack" for m in ws2.sent)
        assert on_wake_calls == []
        assert await drv.adapter.verify(winner_tok) is not None, "Loser revoked winner's task_token!"

        # 2. Two concurrent _handle_wake_register calls in audit mode pausing at session_store.get
        barrier_count = 0
        both_entered = asyncio.Event()
        orig_sess_get = drv.session_store.get

        async def _barrier_sess_get(eid: str, role: str, **kw):
            nonlocal barrier_count
            barrier_count += 1
            if barrier_count >= 2:
                both_entered.set()
            await asyncio.wait_for(both_entered.wait(), timeout=1.0)
            return await orig_sess_get(eid, role, **kw)

        ws1.sent.clear()
        ws2.sent.clear()
        on_wake_calls.clear()
        with patch.object(drv.session_store, "get", side_effect=_barrier_sess_get):
            await asyncio.gather(
                ws_mod._handle_wake_register(
                    ws1, drv.registry, drv.bridge, drv.bb, _on_wake, drv.session_store, drv.adapter,  # type: ignore[arg-type]
                    "dev-h4-1", _wake_frame("wake-h4-race-audit", event_id="evt-h4-a1", role="developer"),
                ),
                ws_mod._handle_wake_register(
                    ws2, drv.registry, drv.bridge, drv.bb, _on_wake, drv.session_store, drv.adapter,  # type: ignore[arg-type]
                    "dev-h4-2", _wake_frame("wake-h4-race-audit", event_id="evt-h4-a2", role="developer"),
                ),
            )
        await asyncio.sleep(0)

        all_sent = ws1.sent + ws2.sent
        acks = [m for m in all_sent if m.get("type") == "wake_ack"]
        rejects = [m for m in all_sent if m.get("type") == "wake_rejected"]
        assert len(acks) == 1, f"Expected exactly 1 wake_ack, got {all_sent}"
        assert len(rejects) == 1 and "Duplicate task_id" in rejects[0].get("reason", ""), f"Expected 1 Duplicate reject, got {all_sent}"
        assert len(on_wake_calls) == 1
        assert await drv.adapter.verify(acks[0]["task_token"]) is not None, "Winner's task_token was revoked by loser"
        assert drv.bridge.get_queue("wake-h4-race-audit") is not None

        # Part B: token_port is None -> atomic queue reservation rejects concurrent duplicate
        iam_runtime.set_task_token_port(None)
        ws3 = FakeAgentWS()
        ws4 = FakeAgentWS()
        await drv.registry.register(
            "dev-h4-3", "developer", ws3, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h4-a1", pod_name="pod-3",
        )
        await drv.registry.register(
            "dev-h4-4", "developer", ws4, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-h4-a2", pod_name="pod-4",
        )

        none_barrier_count = 0
        none_both_entered = asyncio.Event()
        orig_get_event = drv.bb.get_event

        async def _barrier_get_event(eid: str):
            nonlocal none_barrier_count
            none_barrier_count += 1
            if none_barrier_count >= 2:
                none_both_entered.set()
            await asyncio.wait_for(none_both_entered.wait(), timeout=1.0)
            return await orig_get_event(eid)

        on_wake_calls.clear()
        with patch.object(drv.bb, "get_event", side_effect=_barrier_get_event):
            await asyncio.gather(
                ws_mod._handle_wake_register(
                    ws3, drv.registry, drv.bridge, drv.bb, _on_wake, drv.session_store, None,  # type: ignore[arg-type]
                    "dev-h4-3", _wake_frame("wake-h4-none-dup", event_id="evt-h4-a1", role="developer"),
                ),
                ws_mod._handle_wake_register(
                    ws4, drv.registry, drv.bridge, drv.bb, _on_wake, drv.session_store, None,  # type: ignore[arg-type]
                    "dev-h4-4", _wake_frame("wake-h4-none-dup", event_id="evt-h4-a2", role="developer"),
                ),
            )
        await asyncio.sleep(0)

        none_sent = ws3.sent + ws4.sent
        assert len([m for m in none_sent if m.get("type") == "wake_ack"]) == 1, f"Expected 1 wake_ack, got {none_sent}"
        none_rej = [m for m in none_sent if m.get("type") == "wake_rejected"]
        assert len(none_rej) == 1 and "Duplicate task_id" in none_rej[0].get("reason", ""), f"Expected Duplicate reject, got {none_sent}"
        assert len(on_wake_calls) == 1
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_h5_register_rejects_poisoned_overwrite_and_ws_closes_4003_revoking_reconnect(
    monkeypatch,
) -> None:
    """R5-H5 & R5-L4: register() rejects overwriting poisoned connection; non-ephemeral poisoned=True frame revokes reconnect_token & closes 4003 even when task_id==''."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        # 1. AgentRegistry.register() rejects overwriting existing poisoned connection
        ws1 = AsyncMock()
        ws2 = AsyncMock()
        await drv.registry.register("dev-poison-reg", "developer", ws1, [], "claude", "claude-sonnet-5")
        await drv.registry.mark_agent_poisoned("dev-poison-reg")

        res = await drv.registry.register("dev-poison-reg", "developer", ws2, [], "claude", "claude-sonnet-5")
        assert res is None, f"register() must reject overwriting poisoned connection, got {res!r}"
        existing = await drv.registry.get_by_id("dev-poison-reg", include_poisoned=True)
        assert existing is not None and existing.ws is ws1 and existing.poisoned is True

        # 2. Non-ephemeral poisoned=True with task_id == "" -> revokes reconnect_token & closes 4003
        await drv.persist_event("evt-h5-empty")
        nonce1 = await drv.adapter.mint_reg_nonce("evt-h5-empty", "developer")
        ws_empty = FakeAgentWS([
            _register_frame("dev-h5-empty", role="developer", event_id="evt-h5-empty", ephemeral=False, reg_nonce=nonce1),
            {"type": "error", "task_id": "", "poisoned": True, "error": "fatal sidecar poison"},
        ])
        await agent_websocket_handler(
            ws_empty, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        ack1 = next(m for m in ws_empty.sent if m.get("type") == "register_ack")
        rec1 = ack1["reconnect_token"]
        assert any(code == 4003 for code, _ in ws_empty.closes), (
            f"Expected close code 4003 on non-ephemeral poisoned frame with empty task_id, got {ws_empty.closes}"
        )
        assert await drv.adapter.verify_reconnect(rec1) is None, "reconnect_token not revoked on poisoned frame (empty task_id)"

        # 3. Non-ephemeral poisoned=True with active task_id -> revokes reconnect_token & closes 4003 (not 1011)
        await drv.persist_event("evt-h5-tid")
        nonce2 = await drv.adapter.mint_reg_nonce("evt-h5-tid", "developer")
        in_q: asyncio.Queue[dict | None] = asyncio.Queue()
        await in_q.put(
            _register_frame("dev-h5-tid", role="developer", event_id="evt-h5-tid", ephemeral=False, reg_nonce=nonce2),
        )
        ack_ev = asyncio.Event()

        async def _recv():
            item = await in_q.get()
            if item is None:
                raise WebSocketDisconnect()
            return item

        ws_tid = FakeAgentWS()
        ws_tid.receive_json = AsyncMock(side_effect=_recv)

        async def _send(payload: dict) -> None:
            ws_tid.sent.append(dict(payload))
            if payload.get("type") == "register_ack":
                ack_ev.set()

        ws_tid.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
        ws_task = asyncio.create_task(
            agent_websocket_handler(
                ws_tid, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        try:
            await asyncio.wait_for(ack_ev.wait(), timeout=2.0)
            rec2 = next(m for m in ws_tid.sent if m.get("type") == "register_ack")["reconnect_token"]
            q_p = drv.bridge.create_queue("task-p1")
            await drv.registry.mark_busy("dev-h5-tid", "evt-h5-tid", "task-p1", role="developer")
            await in_q.put({"type": "result", "task_id": "task-p1", "poisoned": True, "status": "failed", "output": "bad"})
            await asyncio.wait_for(ws_task, timeout=2.0)

            assert any(code == 4003 for code, _ in ws_tid.closes), (
                f"Expected close code 4003 (not 1011) on poisoned frame, got {ws_tid.closes}"
            )
            assert not any(code == 1011 for code, _ in ws_tid.closes)
            assert await drv.adapter.verify_reconnect(rec2) is None, "reconnect_token not revoked on poisoned frame"
            routed = await asyncio.wait_for(q_p.get(), timeout=0.5)
            assert routed["poisoned"] is True
        finally:
            if not ws_task.done():
                await in_q.put(None)
                await ws_task
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("race_kind", ["disconnect", "rotate", "poison"])
async def test_r5_h6_message_override_race_during_mint_rejects_cleanly(monkeypatch, race_kind: str) -> None:
    """R5-H6: dispatch_to_agent(..., mode='message') paused in mint() when socket disconnects/rotates/poisons returns RETRYABLE_SENTINEL, does not send, and revokes token."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        sent_orig: list[dict] = []
        sent_new: list[dict] = []
        ws_orig = FakeAgentWS()
        ws_new = FakeAgentWS()

        async def _send_orig(payload: dict) -> None:
            ws_orig.sent.append(dict(payload))
            if payload.get("type") == "task":
                sent_orig.append(dict(payload))
                drv.bridge.put(payload["task_id"], {"type": "error", "error": "stale-ws-send"})

        async def _send_new(payload: dict) -> None:
            ws_new.sent.append(dict(payload))
            if payload.get("type") == "task":
                sent_new.append(dict(payload))
                drv.bridge.put(payload["task_id"], {"type": "error", "error": "new-ws-send"})

        ws_orig.send_json = AsyncMock(side_effect=_send_orig)  # type: ignore[method-assign]
        ws_new.send_json = AsyncMock(side_effect=_send_new)  # type: ignore[method-assign]

        await drv.registry.register("dev-h6", "developer", ws_orig, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]
        await drv.registry.mark_busy("dev-h6", "evt-h6", "T0", role="developer")

        orig_mint = drv.adapter.mint
        minted_tokens: list[str] = []

        async def _raced_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted_tokens.append(tok)
            if race_kind == "disconnect":
                await drv.registry.unregister("dev-h6", ws=ws_orig)  # type: ignore[arg-type]
            elif race_kind == "rotate":
                await drv.registry.register("dev-h6", "developer", ws_new, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]
            elif race_kind == "poison":
                await drv.registry.mark_agent_poisoned("dev-h6")
            return tok

        with patch.object(drv.adapter, "mint", side_effect=_raced_mint):
            out, sid = await dispatch_to_agent(
                drv.registry, drv.bridge, "developer", "evt-h6", "msg override",
                agent_id="dev-h6", mode="message", workspace_scope="global",
            )

        assert out == RETRYABLE_SENTINEL, f"Expected RETRYABLE_SENTINEL on {race_kind}, got {out!r}"
        assert sid is None
        assert sent_orig == [], f"Sent task_frame on stale ws during {race_kind}: {sent_orig}"
        assert sent_new == [], f"Sent task_frame on rotated ws during {race_kind}: {sent_new}"
        assert len(minted_tokens) == 1
        assert await drv.adapter.verify(minted_tokens[0]) is None, "Minted token not revoked after override race"

        if race_kind == "rotate":
            conn_new = await drv.registry.get_by_id("dev-h6")
            assert conn_new is not None and conn_new.ws is ws_new and conn_new.busy is False
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("send_exc", [WebSocketDisconnect(), RuntimeError("WebSocket is not connected")])
async def test_r5_m1_ws_send_json_failure_returns_retryable_and_cleans_state(monkeypatch, send_exc: Exception) -> None:
    """R5-M1: ws.send_json raising WebSocketDisconnect/RuntimeError returns RETRYABLE_SENTINEL, cleans mark_idle + token, and does not crash send_to_agent."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        ws = FakeAgentWS()
        ws.send_json = AsyncMock(side_effect=send_exc)  # type: ignore[method-assign]
        await drv.registry.register("dev-m1", "developer", ws, [], "claude", "claude-sonnet-5")  # type: ignore[arg-type]

        minted_tokens: list[str] = []
        orig_mint = drv.adapter.mint

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted_tokens.append(tok)
            return tok

        with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
            out, sid = await dispatch_to_agent(
                drv.registry, drv.bridge, "developer", "evt-m1", "task body",
                workspace_scope="global",
            )

        assert out == RETRYABLE_SENTINEL
        assert sid is None
        conn = await drv.registry.get_by_id("dev-m1")
        assert conn is not None and conn.busy is False and conn.current_task_id is None
        assert drv.bridge._queues == {}
        assert len(minted_tokens) == 1
        assert await drv.adapter.verify(minted_tokens[0]) is None

        # Verify Brain.send_to_agent also handles this cleanly without uncaught exception
        from src.agents.brain import Brain
        from src.agents.agent_session_store import AgentSession

        brain = object.__new__(Brain)
        brain._ws_mode = "reverse"
        brain.blackboard = drv.bb
        evt_doc = await drv.persist_event("evt-m1")
        await drv.registry.mark_busy("dev-m1", "evt-m1", "t-existing", role="developer")
        await drv.registry.mark_idle("dev-m1", task_id="t-existing")
        # Bind current_event_id via registry stub for get_by_event
        brain._get_session_store = lambda: SimpleNamespace(  # type: ignore[method-assign]
            get=AsyncMock(return_value=AgentSession(session_id="sess-m1", mode="implement")),
        )
        with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)), \
             patch.object(drv.registry, "get_by_event", AsyncMock(return_value=conn)), \
             patch.object(drv.bb, "get_event", AsyncMock(return_value=evt_doc)):
            send_res = await brain.send_to_agent("evt-m1", "developer", "hello")
        assert send_res == RETRYABLE_SENTINEL
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_m2_ephemeral_not_exposed_before_get_event_consume_nonce_and_ack(monkeypatch) -> None:
    """R5-M2: _on_ephemeral_registered and get_ephemeral do not expose newcomer before get_event(), consume_reg_nonce(), and send_json(register_ack) complete; pre-ack failure keeps healthy prior pod."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        # Part A: Ordering & visibility check during pre-ack awaits
        await drv.persist_event("evt-m2-ok")
        nonce = await drv.adapter.mint_reg_nonce("evt-m2-ok", "developer")

        timeline: list[str] = []
        exposed_during: dict[str, bool] = {}

        def _on_eph_reg(eid: str, role: str = "") -> None:
            timeline.append("on_ephemeral_registered")

        drv.registry.set_ephemeral_registered_callback(_on_eph_reg)

        orig_get_event = drv.bb.get_event
        orig_consume = drv.adapter.consume_reg_nonce

        async def _spy_get_event(eid: str):
            timeline.append("get_event")
            exposed_during["get_event_eph"] = (await drv.registry.get_ephemeral(eid, "developer")) is not None
            exposed_during["get_event_cb"] = "on_ephemeral_registered" in timeline
            return await orig_get_event(eid)

        async def _spy_consume(n: str):
            timeline.append("consume_reg_nonce")
            exposed_during["consume_eph"] = (await drv.registry.get_ephemeral("evt-m2-ok", "developer")) is not None
            exposed_during["consume_cb"] = "on_ephemeral_registered" in timeline
            return await orig_consume(n)

        ws = FakeAgentWS()
        ws.receive_json = AsyncMock(side_effect=[
            _register_frame("dev-m2-new", role="developer", event_id="evt-m2-ok", ephemeral=True, pod_name="pod-m2", reg_nonce=nonce),
            WebSocketDisconnect(),
        ])

        async def _spy_send(payload: dict) -> None:
            ws.sent.append(dict(payload))
            if payload.get("type") == "register_ack":
                exposed_during["during_ack_eph"] = (await drv.registry.get_ephemeral("evt-m2-ok", "developer")) is not None
                exposed_during["during_ack_cb"] = "on_ephemeral_registered" in timeline
                timeline.append("send_register_ack")

        ws.send_json = AsyncMock(side_effect=_spy_send)  # type: ignore[method-assign]

        with patch.object(drv.bb, "get_event", side_effect=_spy_get_event), \
             patch.object(drv.adapter, "consume_reg_nonce", side_effect=_spy_consume):
            await agent_websocket_handler(
                ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )

        assert exposed_during.get("get_event_eph") is False, f"Exposed via get_ephemeral during get_event: {exposed_during}"
        assert exposed_during.get("get_event_cb") is False, f"Callback fired during get_event: {timeline}"
        assert exposed_during.get("consume_eph") is False, f"Exposed via get_ephemeral during consume_reg_nonce: {exposed_during}"
        assert exposed_during.get("consume_cb") is False, f"Callback fired during consume_reg_nonce: {timeline}"
        assert exposed_during.get("during_ack_eph") is False, f"Exposed via get_ephemeral before send_json(ack) completed: {exposed_during}"
        assert exposed_during.get("during_ack_cb") is False, f"Callback fired before send_json(ack) completed: {timeline}"
        assert "on_ephemeral_registered" in timeline
        assert timeline.index("send_register_ack") < timeline.index("on_ephemeral_registered")

        # Part B: Pre-ack failure does NOT orphan healthy prior pod
        await drv.persist_event("evt-m2-fail")
        prior_ws = FakeAgentWS()
        await drv.registry.register(
            "dev-m2-prior", "developer", prior_ws, [], "claude", "claude-sonnet-5",  # type: ignore[arg-type]
            ephemeral=True, event_id="evt-m2-fail", pod_name="pod-prior",
        )
        cb_calls: list[str] = []
        drv.registry.set_ephemeral_registered_callback(lambda eid, role="": cb_calls.append(eid))

        nonce_bad = await drv.adapter.mint_reg_nonce("evt-m2-fail", "developer")
        ws_fail = FakeAgentWS([
            _register_frame("dev-m2-bad", role="developer", event_id="evt-m2-fail", ephemeral=True, pod_name="pod-bad", reg_nonce=nonce_bad),
        ])
        with patch.object(drv.bb, "get_event", AsyncMock(side_effect=RedisError("store down"))):
            await agent_websocket_handler(
                ws_fail, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )

        assert prior_ws.closes == [], f"Healthy prior pod was closed on failed newcomer get_event: {prior_ws.closes}"
        live = await drv.registry.get_ephemeral("evt-m2-fail", "developer")
        assert live is not None and live.agent_id == "dev-m2-prior", f"Healthy prior pod lost: {live}"
        assert cb_calls == [], f"_on_ephemeral_registered fired on failed newcomer: {cb_calls}"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_m4_evict_locked_does_not_hold_lock_across_slow_ws_close() -> None:
    """R5-M4: Slow old.ws.close() during eviction must not block concurrent registry.get_by_id or mark_busy."""
    drv = Round5Driver()
    try:
        close_started = asyncio.Event()
        release_close = asyncio.Event()

        ws_old = AsyncMock()

        async def _slow_close(code: int = 1000, reason: str = "") -> None:
            close_started.set()
            await release_close.wait()

        ws_old.close = AsyncMock(side_effect=_slow_close)
        ws_new = AsyncMock()
        ws_other = AsyncMock()

        await drv.registry.register("dev-m4", "developer", ws_old, [], "claude", "claude-sonnet-5")
        await drv.registry.register("dev-other", "qe", ws_other, [], "claude", "claude-sonnet-5")

        reg_task = asyncio.create_task(
            drv.registry.register("dev-m4", "developer", ws_new, [], "claude", "claude-sonnet-5"),
        )
        await asyncio.wait_for(close_started.wait(), timeout=1.0)

        try:
            other = await asyncio.wait_for(drv.registry.get_by_id("dev-other"), timeout=0.5)
            assert other is not None and other.agent_id == "dev-other"
            await asyncio.wait_for(drv.registry.mark_busy("dev-other", "evt-other", "t-other"), timeout=0.5)
            assert other.busy is True
        finally:
            release_close.set()
            await asyncio.wait_for(reg_task, timeout=1.0)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r5_l3_l4_revoke_reconnect_typeerror_fallback_and_orphan_close_revokes_reconnect(
    monkeypatch,
) -> None:
    """R5-L3 & R5-L4: _revoke_reconnect still revokes when custom TaskTokenPort raises TypeError on exclude_token; orphan WS close revokes reconnect_token."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = Round5Driver()
    drv.install_runtime_port()
    try:
        # R5-L3 (a): Custom port accepting (agent_id, event_id, role=None) without exclude_token
        calls_role: list[tuple[str, str, str | None]] = []

        class _PortNoExclude:
            async def revoke_reconnect(self, agent_id: str, event_id: str, role: str | None = None) -> None:
                calls_role.append((agent_id, event_id, role))

        await _revoke_reconnect(
            _PortNoExclude(), "dev-l3", "evt-l3", role="developer", exclude_token="tok-new",  # type: ignore[arg-type]
        )
        assert calls_role == [("dev-l3", "evt-l3", "developer")], (
            f"_revoke_reconnect skipped revocation on TypeError for exclude_token: {calls_role}"
        )

        # R5-L3 (b): Legacy port accepting only (agent_id, event_id)
        calls_min: list[tuple[str, str]] = []

        class _PortMinimal:
            async def revoke_reconnect(self, agent_id: str, event_id: str) -> None:
                calls_min.append((agent_id, event_id))

        await _revoke_reconnect(
            _PortMinimal(), "dev-l3-min", "evt-l3-min", role="developer", exclude_token="tok-new",  # type: ignore[arg-type]
        )
        assert calls_min == [("dev-l3-min", "evt-l3-min")], (
            f"_revoke_reconnect skipped minimal fallback on TypeError for exclude_token: {calls_min}"
        )

        # R5-L4: Orphaned WS close (event closed/missing at L632-637) revokes reconnect_token
        await drv.persist_event("evt-l4", status=EventStatus.CLOSED)
        rec_tok = await drv.adapter.mint_reconnect("dev-l4", "evt-l4", "developer")
        ws_orphan = FakeAgentWS([
            _register_frame(
                "dev-l4", role="developer", event_id="evt-l4",
                ephemeral=True, pod_name="pod-l4", reconnect_token=rec_tok,
            ),
        ])
        await agent_websocket_handler(
            ws_orphan, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(m.get("type") == "terminate" for m in ws_orphan.sent)
        assert any(code == 1000 for code, _ in ws_orphan.closes)
        assert await drv.adapter.verify_reconnect(rec_tok) is None, (
            "Orphaned WS close (L632-637) failed to revoke reconnect_token"
        )
    finally:
        await drv.close()
