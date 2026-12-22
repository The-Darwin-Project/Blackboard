# BlackBoard/tests/test_vmer_2507_wake_validation.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD executable specification for s08-wake-validation (T18, T19, T34, main.py session_store wiring).
# 2. [Constraint]: Zero live WS/Redis/LLM calls; uses FakeRedis, BlackboardState, AgentSessionStore, AgentRegistry, TaskBridge, and AsyncMock WebSocket driver.
"""4-Layer ATDD executable specifications for s08-wake-validation (T18, T19, T34)."""
from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from fastapi import WebSocketDisconnect
from redis.exceptions import RedisError

from src import auth
from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.agent_ws_handler import agent_websocket_handler
from src.agents.task_bridge import TaskBridge
from src.iam.ports_task_token import TaskTokenClaims
from src.models import ConversationTurn, EventDocument, EventInput, EventStatus, MessageStatus
from src.state.blackboard import BlackboardState

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


# ---------------------------------------------------------------------------
# Layer 3: Protocol Driver & Layer 2: Domain DSL
# ---------------------------------------------------------------------------


class WakeValidationDriver:
    """Protocol driver for agent_websocket_handler wake validation scenarios."""

    def __init__(self, *, with_blackboard: bool = True) -> None:
        self.registry = AgentRegistry()
        self.bridge = TaskBridge()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.bb: BlackboardState | None = BlackboardState(self.redis) if with_blackboard else None
        self.session_store: AgentSessionStore | None = AgentSessionStore(self.redis) if with_blackboard else None
        self.wake_calls: list[tuple[dict, str]] = []

    async def persist_event(
        self,
        eid: str,
        *,
        status: EventStatus = EventStatus.ACTIVE,
        team_id: str | None = "team-alpha",
        workspace_scope: str | None = "team",
        created_by_email: str | None = "alice@redhat.com",
        workspace_id: str | None | object = ...,
    ) -> EventDocument:
        assert self.bb is not None
        if workspace_id is ...:
            ws_id: str | None = (
                f"team:{team_id}"
                if workspace_scope == "team" and team_id
                else (
                    f"private:{created_by_email}"
                    if workspace_scope == "private" and created_by_email
                    else ("global" if workspace_scope == "global" else None)
                )
            )
        else:
            ws_id = workspace_id  # type: ignore[assignment]
        doc = EventDocument(
            id=eid,
            source="chat",
            status=status,
            service="darwin-svc",
            team_id=team_id,
            workspace_scope=workspace_scope,  # type: ignore[arg-type]
            workspace_id=ws_id,
            created_by_email=created_by_email,
            event=EventInput(reason=f"reason {eid}", evidence="evidence"),
            conversation=[
                ConversationTurn(turn=1, actor="user", action="message", thoughts="help", status=MessageStatus.EVALUATED),
            ],
            queued_at=time.time(),
        )
        await self.bb.redis.set(f"{self.bb.EVENT_PREFIX}{eid}", json.dumps(doc.model_dump()))
        if status == EventStatus.ACTIVE:
            await self.bb.redis.sadd(self.bb.EVENT_ACTIVE, eid)
        else:
            await self.bb.redis.srem(self.bb.EVENT_ACTIVE, eid)
        return doc

    async def run_ws_session(
        self,
        frames: list[dict],
        *,
        blackboard: BlackboardState | None | object = ...,
        session_store: AgentSessionStore | None | object = ...,
        on_wake_hook=None,
    ) -> list[dict]:
        sent: list[dict] = []
        ws = AsyncMock()
        ws.receive_json = AsyncMock(side_effect=[*frames, WebSocketDisconnect()])
        ws.send_json = AsyncMock(side_effect=lambda payload: sent.append(dict(payload)))

        async def _on_wake(data: dict, aid: str) -> None:
            if on_wake_hook is not None:
                on_wake_hook(data, aid)
            self.wake_calls.append((dict(data), aid))

        bb_arg = self.bb if blackboard is ... else blackboard
        ss_arg = self.session_store if session_store is ... else session_store
        await agent_websocket_handler(
            ws,
            self.registry,
            self.bridge,
            blackboard=bb_arg,  # type: ignore[arg-type]
            on_wake=_on_wake,
            session_store=ss_arg,  # type: ignore[call-arg]
        )
        await asyncio.sleep(0)
        return sent

    async def close(self) -> None:
        await self.redis.aclose()


def _register_frame(
    agent_id: str = "dev-pod-1",
    *,
    role: str = "developer",
    event_id: str | None = "evt-x",
    ephemeral: bool = True,
    reg_nonce: str | None = None,
) -> dict:
    frame: dict = {
        "type": "register",
        "agent_id": agent_id,
        "role": role,
        "ephemeral": ephemeral,
        "event_id": event_id,
        "cli": "claude",
        "model": "claude-sonnet-5",
    }
    if reg_nonce is not None:
        frame["reg_nonce"] = reg_nonce
    return frame


def _wake_frame(
    task_id: str = "wake-1",
    *,
    event_id: str = "evt-x",
    role: str = "developer",
    mode: str = "implement",
) -> dict:
    return {
        "type": "wake_register",
        "task_id": task_id,
        "event_id": event_id,
        "role": role,
        "mode": mode,
    }


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (T18, T19, T34, s08)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t18_wake_cross_event_rejected_without_spawn() -> None:
    """T18 (wakeCrossEvent): Sidecar bound to event X requesting wake for event Y is rejected."""
    drv = WakeValidationDriver()
    try:
        await drv.persist_event("evt-x")
        await drv.persist_event("evt-y")
        sent = await drv.run_ws_session([
            _register_frame("dev-x", role="developer", event_id="evt-x", ephemeral=True),
            _wake_frame("wake-cross-1", event_id="evt-y", role="developer"),
        ])

        rejected = [m for m in sent if m.get("type") == "wake_rejected"]
        acks = [m for m in sent if m.get("type") == "wake_ack"]
        assert len(rejected) == 1
        assert rejected[0].get("task_id") == "wake-cross-1"
        assert rejected[0].get("reason")
        assert acks == []
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-cross-1") is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t18_wake_unbound_ephemeral_and_enforced_non_ephemeral_rejected(monkeypatch) -> None:
    """T18: Unbound ephemeral sidecar (or unbound sidecar when tenancy enforced) cannot wake an event."""
    drv = WakeValidationDriver()
    try:
        await drv.persist_event("evt-y")

        # 1. Ephemeral sidecar registered with event_id=None
        sent_eph = await drv.run_ws_session([
            _register_frame("dev-unbound-eph", role="developer", event_id=None, ephemeral=True),
            _wake_frame("wake-unbound-eph", event_id="evt-y", role="developer"),
        ])
        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-unbound-eph" for m in sent_eph)
        assert not any(m.get("type") == "wake_ack" for m in sent_eph)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-unbound-eph") is None

        # 2. Non-ephemeral sidecar with bound_event_id=None while is_tenancy_enforced() is True
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        sent_enf = await drv.run_ws_session([
            _register_frame("dev-unbound-enf", role="developer", event_id=None, ephemeral=False),
            _wake_frame("wake-unbound-enf", event_id="evt-y", role="developer"),
        ])
        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-unbound-enf" for m in sent_enf)
        assert not any(m.get("type") == "wake_ack" for m in sent_enf)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-unbound-enf") is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t18_wake_role_mismatch_rejected() -> None:
    """T18: Sidecar registered as developer requesting wake as sysadmin is rejected."""
    drv = WakeValidationDriver()
    try:
        await drv.persist_event("evt-x")
        sent = await drv.run_ws_session([
            _register_frame("dev-role-1", role="developer", event_id="evt-x", ephemeral=True),
            _wake_frame("wake-role-bad", event_id="evt-x", role="sysadmin"),
        ])

        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-role-bad" for m in sent)
        assert not any(m.get("type") == "wake_ack" for m in sent)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-role-bad") is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t18_wake_missing_or_closed_event_rejected() -> None:
    """T18: Wake targeting a missing or closed event is rejected before ack or spawn."""
    drv = WakeValidationDriver()
    try:
        assert drv.bb is not None

        async def _run_wake_after_mutation(agent_id: str, eid: str, task_id: str, mutate_bb) -> list[dict]:
            sent: list[dict] = []
            ws = AsyncMock()
            step = 0

            async def _recv() -> dict:
                nonlocal step
                step += 1
                if step == 1:
                    return _register_frame(agent_id, role="developer", event_id=eid, ephemeral=False)
                if step == 2:
                    await mutate_bb()
                    return _wake_frame(task_id, event_id=eid, role="developer")
                raise WebSocketDisconnect()

            async def _on_wake(data: dict, aid: str) -> None:
                drv.wake_calls.append((dict(data), aid))

            ws.receive_json = AsyncMock(side_effect=_recv)
            ws.send_json = AsyncMock(side_effect=lambda payload: sent.append(dict(payload)))
            await agent_websocket_handler(
                ws,
                drv.registry,
                drv.bridge,
                blackboard=drv.bb,
                on_wake=_on_wake,
                session_store=drv.session_store,
            )
            await asyncio.sleep(0)
            return sent

        # Case A: event active at register, then removed/expired before wake_register arrives
        await drv.persist_event("evt-missing", status=EventStatus.ACTIVE)

        async def _expire_missing() -> None:
            assert drv.bb is not None
            await drv.bb.redis.delete(f"{drv.bb.EVENT_PREFIX}evt-missing")
            await drv.bb.redis.srem(drv.bb.EVENT_ACTIVE, "evt-missing")

        sent_missing = await _run_wake_after_mutation("dev-miss", "evt-missing", "wake-missing", _expire_missing)
        assert any(m.get("type") == "register_ack" for m in sent_missing)
        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-missing" for m in sent_missing)
        assert not any(m.get("type") == "wake_ack" for m in sent_missing)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-missing") is None

        # Case B: event active at register, then closed before wake_register arrives
        await drv.persist_event("evt-closed", status=EventStatus.ACTIVE)

        async def _close_evt() -> None:
            await drv.persist_event("evt-closed", status=EventStatus.CLOSED)

        sent_closed = await _run_wake_after_mutation("dev-closed", "evt-closed", "wake-closed", _close_evt)
        assert any(m.get("type") == "register_ack" for m in sent_closed)
        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-closed" for m in sent_closed)
        assert not any(m.get("type") == "wake_ack" for m in sent_closed)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-closed") is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t19_wake_same_event_validates_tenant_before_ack_and_spawns() -> None:
    """T19 (wakeSameEvent): Matching event, role, open event, and tenant session -> wake_ack after checks, then spawn."""
    drv = WakeValidationDriver()
    try:
        assert drv.bb is not None and drv.session_store is not None
        await drv.persist_event("evt-open", team_id="team-alpha", workspace_scope="team")
        await drv.session_store.put(
            "evt-open",
            "developer",
            "sess-alpha-1",
            mode="implement",
            team_id="team-alpha",
            workspace_scope="team",
        )

        order: list[str] = []
        orig_get_event = drv.bb.get_event
        orig_store_get = drv.session_store.get

        async def _spy_get_event(eid: str):
            order.append(f"get_event:{eid}")
            return await orig_get_event(eid)

        async def _spy_store_get(eid: str, agent: str, *, team_id=None, workspace_scope="global"):
            order.append(f"session_get:{eid}:{agent}:{team_id}:{workspace_scope}")
            return await orig_store_get(eid, agent, team_id=team_id, workspace_scope=workspace_scope)

        drv.bb.get_event = _spy_get_event  # type: ignore[method-assign]
        drv.session_store.get = _spy_store_get  # type: ignore[method-assign]

        sent: list[dict] = []
        ws = AsyncMock()
        ws.receive_json = AsyncMock(
            side_effect=[
                _register_frame("dev-open", role="developer", event_id="evt-open", ephemeral=True),
                _wake_frame("wake-ok-1", event_id="evt-open", role="developer"),
                WebSocketDisconnect(),
            ]
        )

        async def _spy_send(payload: dict) -> None:
            sent.append(dict(payload))
            if payload.get("type") == "wake_ack":
                order.append("wake_ack")

        ws.send_json = AsyncMock(side_effect=_spy_send)

        async def _on_wake(data: dict, aid: str) -> None:
            order.append("on_wake")
            drv.wake_calls.append((dict(data), aid))

        await agent_websocket_handler(
            ws,
            drv.registry,
            drv.bridge,
            blackboard=drv.bb,
            on_wake=_on_wake,
            session_store=drv.session_store,  # type: ignore[call-arg]
        )
        await asyncio.sleep(0)

        acks = [m for m in sent if m.get("type") == "wake_ack"]
        assert len(acks) == 1
        assert acks[0]["task_id"] == "wake-ok-1"
        assert not any(m.get("type") == "wake_rejected" for m in sent)
        assert len(drv.wake_calls) == 1
        assert drv.wake_calls[0][0]["task_id"] == "wake-ok-1"
        assert drv.bridge.get_queue("wake-ok-1") is not None

        # Sync event + session tenant checks must execute BEFORE wake_ack, and wake_ack BEFORE on_wake
        assert "session_get:evt-open:developer:team-alpha:team" in order
        assert "wake_ack" in order
        assert "on_wake" in order
        assert order.index("session_get:evt-open:developer:team-alpha:team") < order.index("wake_ack")
        assert order.index("wake_ack") < order.index("on_wake")
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t34_wake_redis_error_during_session_lookup_fails_closed() -> None:
    """T34 (wakeRedisDownFailClosed): RedisError during session_store.get fails closed with wake_rejected."""
    drv = WakeValidationDriver()
    try:
        assert drv.session_store is not None
        await drv.persist_event("evt-redis-err", team_id="team-alpha", workspace_scope="team")
        drv.session_store.get = AsyncMock(side_effect=RedisError("redis connection lost"))  # type: ignore[method-assign]

        sent = await drv.run_ws_session([
            _register_frame("dev-rerr", role="developer", event_id="evt-redis-err", ephemeral=True),
            _wake_frame("wake-redis-err", event_id="evt-redis-err", role="developer"),
        ])

        rejected = [m for m in sent if m.get("type") == "wake_rejected"]
        assert len(rejected) == 1
        assert rejected[0].get("task_id") == "wake-redis-err"
        assert not any(m.get("type") == "wake_ack" for m in sent)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-redis-err") is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_t19_main_agent_ws_endpoint_wires_session_store_and_handler_fallback() -> None:
    """s08 wiring: main.agent_ws_endpoint passes AgentSessionStore(_blackboard.redis); handler falls back when session_store=None."""
    from src import dependencies as deps
    from src import main as main_mod

    drv = WakeValidationDriver()
    orig_bb = deps._blackboard
    orig_reg = getattr(main_mod.app.state, "agent_registry", None)
    orig_bridge = getattr(main_mod.app.state, "task_bridge", None)
    orig_brain = getattr(main_mod.app.state, "brain", None)
    try:
        # 1. Verify src/main.py agent_ws_endpoint passes session_store=AgentSessionStore(_blackboard.redis)
        deps._blackboard = drv.bb
        main_mod.app.state.agent_registry = drv.registry
        main_mod.app.state.task_bridge = drv.bridge
        main_mod.app.state.brain = SimpleNamespace(handle_wake_task=AsyncMock())

        ws_stub = AsyncMock()
        with patch.object(main_mod, "agent_websocket_handler", new=AsyncMock()) as mock_handler:
            await main_mod.agent_ws_endpoint(ws_stub)

        mock_handler.assert_awaited_once()
        kw = mock_handler.await_args.kwargs
        assert "session_store" in kw, "agent_ws_endpoint must pass session_store into agent_websocket_handler"
        assert isinstance(kw["session_store"], AgentSessionStore)
        assert kw["session_store"]._redis is drv.bb.redis  # type: ignore[union-attr]

        # 2. Verify fallback: blackboard provided without session_store still constructs AgentSessionStore(bb.redis)
        await drv.persist_event("evt-fallback", team_id="team-alpha", workspace_scope="team")
        drv.bb.redis.hgetall = AsyncMock(side_effect=RedisError("fallback redis down"))  # type: ignore[method-assign]
        sent_fallback = await drv.run_ws_session(
            [
                _register_frame("dev-fb", role="developer", event_id="evt-fallback", ephemeral=True),
                _wake_frame("wake-fb", event_id="evt-fallback", role="developer"),
            ],
            blackboard=drv.bb,
            session_store=None,
        )
        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-fb" for m in sent_fallback)
        assert drv.wake_calls == []

        # 3. Verify unit-test compatibility: blackboard=None and session_store=None skips lookup
        sent_unit = await drv.run_ws_session(
            [
                _register_frame("dev-unit", role="developer", event_id="evt-u", ephemeral=False),
                _wake_frame("wake-unit", event_id="evt-u", role="developer"),
            ],
            blackboard=None,
            session_store=None,
        )
        assert any(m.get("type") == "wake_ack" and m.get("task_id") == "wake-unit" for m in sent_unit)
        assert len(drv.wake_calls) == 1
    finally:
        deps._blackboard = orig_bb
        main_mod.app.state.agent_registry = orig_reg
        main_mod.app.state.task_bridge = orig_bridge
        main_mod.app.state.brain = orig_brain
        await drv.close()


@pytest.mark.asyncio
async def test_h6_wake_validates_legacy_event_with_infer_tenant_stamp_and_invalidates_on_owner_change() -> None:
    """H-6: wake_register validates legacy event via infer_tenant_stamp (private:__legacy_unowned__) and invalidates private session on created_by_email change."""
    from src.agents.brain import Brain

    drv = WakeValidationDriver()
    try:
        assert drv.bb is not None and drv.session_store is not None

        # 1. Legacy interactive event (workspace_scope=None, created_by_email=None) -> infer_tenant_stamp gives private:__legacy_unowned__
        await drv.persist_event(
            "evt-h6-legacy-wake",
            team_id=None,
            workspace_scope=None,
            created_by_email=None,
            workspace_id=None,
        )
        captured_kwargs: list[dict] = []
        orig_get = drv.session_store.get

        async def _spy_get(eid: str, agent: str, *args, **kwargs):
            captured_kwargs.append(dict(kwargs))
            return await orig_get(eid, agent, *args, **kwargs)

        drv.session_store.get = _spy_get  # type: ignore[method-assign]
        sent_leg = await drv.run_ws_session([
            _register_frame("dev-h6-leg", role="developer", event_id="evt-h6-legacy-wake", ephemeral=True),
            _wake_frame("wake-h6-leg", event_id="evt-h6-legacy-wake", role="developer"),
        ])
        assert any(m.get("type") == "wake_ack" and m.get("task_id") == "wake-h6-leg" for m in sent_leg)
        assert len(captured_kwargs) == 1
        assert captured_kwargs[0].get("workspace_scope") == "private", (
            f"Expected legacy event wake_register to query session_store with workspace_scope='private', got {captured_kwargs[0]!r}"
        )
        assert captured_kwargs[0].get("team_id") is None

        # 2. Private event re-tenanted to a different created_by_email invalidates prior owner's session
        drv.session_store.get = orig_get  # type: ignore[method-assign]
        await drv.persist_event(
            "evt-h6-owner-wake",
            team_id=None,
            workspace_scope="private",
            created_by_email="alice@redhat.com",
        )

        class _StubAgent:
            async def process(self, **_kwargs):
                return "alice ok", "sess-alice-wake"

        brain = Brain(blackboard=drv.bb, agents={"developer": _StubAgent()})
        brain._ws_mode = "legacy"
        brain._ephemeral_provisioner = None
        brain._scheduler = None
        await brain._run_agent_task("evt-h6-owner-wake", "developer", brain.agents["developer"], "check", "./event.md", 1, mode="investigate")

        # Re-tenant event to Bob
        await drv.persist_event(
            "evt-h6-owner-wake",
            team_id=None,
            workspace_scope="private",
            created_by_email="bob@redhat.com",
        )
        returned_sessions: list[object] = []

        async def _capture_get(eid: str, agent: str, *args, **kwargs):
            res = await orig_get(eid, agent, *args, **kwargs)
            returned_sessions.append(res)
            return res

        drv.session_store.get = _capture_get  # type: ignore[method-assign]
        await drv.run_ws_session([
            _register_frame("dev-h6-owner", role="developer", event_id="evt-h6-owner-wake", ephemeral=True),
            _wake_frame("wake-h6-owner", event_id="evt-h6-owner-wake", role="developer"),
        ])
        assert returned_sessions == [None], (
            f"Expected Alice's private session to be invalidated after created_by_email changed to Bob, got {returned_sessions!r}"
        )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_h9_wake_register_while_busy_returns_wake_rejected_without_disturbing_active_task() -> None:
    """H-9: wake_register while conn.busy is True returns wake_rejected and preserves active task state."""
    drv = WakeValidationDriver()
    try:
        await drv.persist_event("evt-h9-busy")
        active_q = drv.bridge.create_queue("task-active-h9")

        sent: list[dict] = []
        step = {"n": 0}
        ws = AsyncMock()

        async def _recv():
            step["n"] += 1
            if step["n"] == 1:
                return _register_frame("dev-h9-busy", role="developer", event_id="evt-h9-busy", ephemeral=True)
            if step["n"] == 2:
                await drv.registry.mark_busy("dev-h9-busy", "evt-h9-busy", "task-active-h9", role="developer")
                return _wake_frame("wake-while-busy", event_id="evt-h9-busy", role="developer")
            raise WebSocketDisconnect()

        async def _send(payload: dict) -> None:
            sent.append(dict(payload))

        ws.receive_json = AsyncMock(side_effect=_recv)
        ws.send_json = AsyncMock(side_effect=_send)

        async def _on_wake(d: dict, a: str) -> None:
            drv.wake_calls.append((dict(d), a))

        await agent_websocket_handler(
            ws,
            drv.registry,
            drv.bridge,
            blackboard=drv.bb,
            on_wake=_on_wake,
            session_store=drv.session_store,  # type: ignore[arg-type]
        )
        await asyncio.sleep(0)

        # Wait: check before disconnect cleanup cleared registry? We can inspect sent frames + queue + add mid-flight check,
        # OR check inside _send on wake_rejected! Let's assert wake_rejected & active queue & no wake_ack / wake_calls.
        rejected = [m for m in sent if m.get("type") == "wake_rejected"]
        assert len(rejected) == 1, f"Expected wake_rejected while busy, got sent={sent!r}"
        assert rejected[0].get("task_id") == "wake-while-busy"
        assert not any(m.get("type") == "wake_ack" for m in sent)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-while-busy") is None
        assert drv.bridge.get_queue("task-active-h9") is active_q
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_h9_wake_register_while_busy_preserves_conn_current_task_id_in_registry() -> None:
    """H-9: wake_register while conn.busy is True does not overwrite conn.current_task_id in AgentRegistry."""
    drv = WakeValidationDriver()
    try:
        await drv.persist_event("evt-h9-reg")
        drv.bridge.create_queue("task-active-h9-2")

        sent: list[dict] = []
        observed_conn_during_wake: list[tuple[bool, str | None]] = []
        step = {"n": 0}
        ws = AsyncMock()

        async def _recv():
            step["n"] += 1
            if step["n"] == 1:
                return _register_frame("dev-h9-reg", role="developer", event_id="evt-h9-reg", ephemeral=True)
            if step["n"] == 2:
                await drv.registry.mark_busy("dev-h9-reg", "evt-h9-reg", "task-active-h9-2", role="developer")
                return _wake_frame("wake-while-busy-2", event_id="evt-h9-reg", role="developer")
            conn = await drv.registry.get_by_id("dev-h9-reg")
            assert conn is not None
            observed_conn_during_wake.append((conn.busy, conn.current_task_id))
            raise WebSocketDisconnect()

        ws.receive_json = AsyncMock(side_effect=_recv)
        ws.send_json = AsyncMock(side_effect=lambda payload: sent.append(dict(payload)))

        async def _on_wake(d: dict, a: str) -> None:
            drv.wake_calls.append((dict(d), a))

        await agent_websocket_handler(
            ws,
            drv.registry,
            drv.bridge,
            blackboard=drv.bb,
            on_wake=_on_wake,
            session_store=drv.session_store,  # type: ignore[arg-type]
        )
        await asyncio.sleep(0)

        assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-while-busy-2" for m in sent)
        assert observed_conn_during_wake == [(True, "task-active-h9-2")]
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_m4_wake_register_rejects_invalid_task_id_format_and_collision() -> None:
    """M-4: Client-supplied wake_task_id failing ^wake-[A-Za-z0-9_-]{1,64}$ or colliding with existing task is rejected."""
    drv = WakeValidationDriver()
    try:
        await drv.persist_event("evt-m4")

        # 1. Invalid wake_task_id formats -> wake_rejected, no wake_ack, no queue
        invalid_ids = [
            "bad-prefix-1",
            "wake-",
            "wake-" + ("a" * 65),
            "wake-bad/slash",
            "wake-bad space",
        ]
        for idx, bad_id in enumerate(invalid_ids):
            sent = await drv.run_ws_session([
                _register_frame(f"dev-m4-{idx}", role="developer", event_id="evt-m4", ephemeral=True),
                _wake_frame(bad_id, event_id="evt-m4", role="developer"),
            ])
            rejected = [m for m in sent if m.get("type") == "wake_rejected"]
            assert len(rejected) == 1, f"Expected wake_rejected for invalid wake_task_id={bad_id!r}, got {sent!r}"
            assert rejected[0].get("task_id") == bad_id
            assert not any(m.get("type") == "wake_ack" for m in sent)
            assert drv.wake_calls == []
            assert drv.bridge.get_queue(bad_id) is None

        # 2. Collision with existing task queue -> wake_rejected, existing queue preserved
        existing_q = drv.bridge.create_queue("wake-collide-1")
        sent_col = await drv.run_ws_session([
            _register_frame("dev-m4-col", role="developer", event_id="evt-m4", ephemeral=True),
            _wake_frame("wake-collide-1", event_id="evt-m4", role="developer"),
        ])
        rejected_col = [m for m in sent_col if m.get("type") == "wake_rejected"]
        assert len(rejected_col) == 1, f"Expected wake_rejected on colliding task_id, got {sent_col!r}"
        assert rejected_col[0].get("task_id") == "wake-collide-1"
        assert not any(m.get("type") == "wake_ack" for m in sent_col)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-collide-1") is existing_q
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("suspend_in", ["get_event", "session_store.get"])
async def test_r3_h3_wake_register_race_with_mark_busy_uses_mark_busy_if_idle_and_revokes_wake_token(
    monkeypatch, suspend_in: str,
) -> None:
    """R3-H3: wake_register suspended in get_event/session_store.get while T1 claims idle agent uses mark_busy_if_idle, revokes minted wake token, sends wake_rejected, skips queue, and preserves T1."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = WakeValidationDriver()
    adapter = TaskTokenRedisAdapter(drv.redis)
    try:
        assert drv.bb is not None and drv.session_store is not None
        assert hasattr(drv.registry, "mark_busy_if_idle"), (
            "AgentRegistry must expose atomic mark_busy_if_idle()"
        )
        await drv.persist_event("evt-r3-h3", team_id="team-alpha", workspace_scope="team")
        await drv.session_store.put(
            "evt-r3-h3", "developer", "sess-r3-h3", mode="implement",
            team_id="team-alpha", workspace_scope="team",
        )
        reg_nonce = await adapter.mint_reg_nonce("evt-r3-h3", "developer")

        orig_get_event = drv.bb.get_event
        orig_store_get = drv.session_store.get
        orig_mint = adapter.mint
        minted_tokens: list[str] = []
        race_fired = False

        async def _claim_for_t1() -> None:
            nonlocal race_fired
            if not race_fired:
                race_fired = True
                await drv.registry.mark_busy("dev-r3-h3", "evt-r3-h3", "task-t1-claim", role="developer")

        async def _raced_get_event(eid: str):
            res = await orig_get_event(eid)
            if suspend_in == "get_event" and step >= 2:
                await _claim_for_t1()
            return res

        async def _raced_store_get(eid: str, agent: str, **kwargs):
            res = await orig_store_get(eid, agent, **kwargs)
            if suspend_in == "session_store.get":
                await _claim_for_t1()
            return res

        async def _spy_mint(claims: TaskTokenClaims) -> str:
            tok = await orig_mint(claims)
            minted_tokens.append(tok)
            return tok

        drv.bb.get_event = _raced_get_event  # type: ignore[method-assign]
        drv.session_store.get = _raced_store_get  # type: ignore[method-assign]
        adapter.mint = _spy_mint  # type: ignore[method-assign]

        sent: list[dict] = []
        observed_conn_after_wake: list[tuple[bool, str | None]] = []
        step = 0
        ws = AsyncMock()

        async def _recv():
            nonlocal step
            step += 1
            if step == 1:
                return _register_frame("dev-r3-h3", role="developer", event_id="evt-r3-h3", ephemeral=True, reg_nonce=reg_nonce)
            if step == 2:
                return _wake_frame("wake-r3-h3", event_id="evt-r3-h3", role="developer")
            conn = await drv.registry.get_by_id("dev-r3-h3")
            assert conn is not None
            observed_conn_after_wake.append((conn.busy, conn.current_task_id))
            raise WebSocketDisconnect()

        ws.receive_json = AsyncMock(side_effect=_recv)
        ws.send_json = AsyncMock(side_effect=lambda payload: sent.append(dict(payload)))

        async def _on_wake(d: dict, a: str) -> None:
            drv.wake_calls.append((dict(d), a))

        await agent_websocket_handler(
            ws,
            drv.registry,
            drv.bridge,
            blackboard=drv.bb,
            on_wake=_on_wake,
            session_store=drv.session_store,
            token_port=adapter,
        )
        await asyncio.sleep(0)

        rejected = [m for m in sent if m.get("type") == "wake_rejected"]
        assert len(rejected) == 1, f"Expected wake_rejected on concurrent T1 claim ({suspend_in}), got sent={sent!r}"
        assert rejected[0].get("task_id") == "wake-r3-h3"
        assert not any(m.get("type") == "wake_ack" for m in sent)
        assert drv.wake_calls == []
        assert drv.bridge.get_queue("wake-r3-h3") is None
        assert observed_conn_after_wake == [(True, "task-t1-claim")], (
            f"T1's current_task_id was overwritten: {observed_conn_after_wake!r}"
        )
        for tok in minted_tokens:
            assert await adapter.verify(tok) is None, (
                "Newly minted wake task_token was not revoked when mark_busy_if_idle lost race"
            )
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r4_l1_mark_busy_if_idle_rejects_stale_ws_and_poisoned_conn() -> None:
    """R4-L1: registry.mark_busy_if_idle(..., ws=stale_ws) returns False when conn.ws is not stale_ws or conn is poisoned."""
    drv = WakeValidationDriver()
    try:
        # 1. Stale ws guard: conn.ws != stale_ws -> False; matching live_ws -> True
        live_ws = AsyncMock()
        stale_ws = AsyncMock()
        await drv.registry.register(
            "dev-r4-l1-ws", "developer", live_ws, [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-r4-l1",
        )
        assert await drv.registry.mark_busy_if_idle(  # type: ignore[call-arg]
            "dev-r4-l1-ws", "evt-r4-l1", "task-stale", role="developer", ws=stale_ws,
        ) is False
        conn = await drv.registry.get_by_id("dev-r4-l1-ws")
        assert conn is not None and conn.busy is False and conn.current_task_id is None

        assert await drv.registry.mark_busy_if_idle(  # type: ignore[call-arg]
            "dev-r4-l1-ws", "evt-r4-l1", "task-live", role="developer", ws=live_ws,
        ) is True
        assert conn.busy is True and conn.current_task_id == "task-live"

        # 2. Directly poisoned connection -> False
        ws_p1 = AsyncMock()
        await drv.registry.register(
            "dev-r4-l1-p1", "developer", ws_p1, [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-r4-l1-p", pod_name="pod-p1",
        )
        await drv.registry.mark_agent_poisoned("dev-r4-l1-p1")
        assert await drv.registry.mark_busy_if_idle(  # type: ignore[call-arg]
            "dev-r4-l1-p1", "evt-r4-l1-p", "task-p1", role="developer", ws=ws_p1,
        ) is False
        conn_p1 = await drv.registry.get_by_id("dev-r4-l1-p1", include_poisoned=True)
        assert conn_p1 is not None and conn_p1.busy is False and conn_p1.current_task_id is None

        # 3. Pod-level poisoned sibling (_is_conn_poisoned) -> False
        ws_arch = AsyncMock()
        ws_sib = AsyncMock()
        await drv.registry.register(
            "arch-r4-l1", "architect", ws_arch, [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-r4-l1-sib", pod_name="pod-sib",
        )
        await drv.registry.register(
            "dev-r4-l1-sib", "developer", ws_sib, [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-r4-l1-sib", pod_name="pod-sib",
        )
        await drv.registry.mark_agent_poisoned("arch-r4-l1")
        assert await drv.registry.mark_busy_if_idle(  # type: ignore[call-arg]
            "dev-r4-l1-sib", "evt-r4-l1-sib", "task-sib", role="developer", ws=ws_sib,
        ) is False
        conn_sib = await drv.registry.get_by_id("dev-r4-l1-sib", include_poisoned=True)
        assert conn_sib is not None and conn_sib.busy is False and conn_sib.current_task_id is None
    finally:
        await drv.close()
