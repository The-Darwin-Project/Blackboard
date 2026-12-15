# BlackBoard/tests/test_vmer_2507_registry_eviction.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD tests for s06-eviction-reconnect-storm (T14, eviction close 4001, register_ack, 1008 preservation).
# 2. [Constraint]: Zero live WS sockets or Redis; uses in-process AgentRegistry, TaskBridge, and AsyncMock WebSocket driver.
"""4-Layer ATDD executable specifications for s06-eviction-reconnect-storm (T14 & Brain WS eviction)."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from fastapi import WebSocketDisconnect

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_ws_handler import agent_websocket_handler
from src.agents.task_bridge import TaskBridge
from src.iam import runtime as iam_runtime

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Layer 3: Protocol Driver & Layer 2: DSL
# ---------------------------------------------------------------------------


def _make_ws(frames: list | None = None) -> AsyncMock:
    ws = AsyncMock()
    if frames is not None:
        ws.receive_json = AsyncMock(side_effect=frames)
    return ws


async def _wait_for_register_ack(ws: AsyncMock, *, timeout: float = 1.0) -> dict:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        for call in ws.send_json.await_args_list:
            if call.args and isinstance(call.args[0], dict) and call.args[0].get("type") == "register_ack":
                return call.args[0]
        await asyncio.sleep(0.01)
    raise AssertionError(f"Timed out waiting for register_ack; sent={ws.send_json.await_args_list!r}")


class RegistryEvictionDriver:
    """Protocol driver for AgentRegistry and agent_websocket_handler."""

    def __init__(self) -> None:
        self.registry = AgentRegistry()
        self.bridge = TaskBridge()

    async def register_agent(
        self,
        agent_id: str,
        *,
        role: str = "developer",
        ws: AsyncMock | None = None,
        ephemeral: bool = False,
        event_id: str | None = None,
    ) -> AsyncMock:
        sock = ws or _make_ws()
        await self.registry.register(
            agent_id=agent_id,
            role=role,
            ws=sock,
            capabilities=[],
            cli="claude",
            model="claude-sonnet-5",
            ephemeral=ephemeral,
            event_id=event_id,
        )
        return sock


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (T14 & s06 Brain-side)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t14_late_unregister_with_stale_ws_preserves_newcomer() -> None:
    """T14: When newcomer replaces old ws on same agent_id, unregister(agent_id, ws=old_ws) preserves newcomer."""
    driver = RegistryEvictionDriver()
    old_ws = await driver.register_agent("dev-pod-1", role="developer")
    new_ws = await driver.register_agent("dev-pod-1", role="developer")

    await driver.registry.unregister("dev-pod-1", ws=old_ws)

    conn = await driver.registry.get_by_id("dev-pod-1")
    assert conn is not None, "late unregister of stale old_ws evicted the newcomer"
    assert conn.ws is new_ws

    await driver.registry.unregister("dev-pod-1", ws=new_ws)
    assert await driver.registry.get_by_id("dev-pod-1") is None


@pytest.mark.asyncio
async def test_t14_unregister_without_ws_remains_compatible() -> None:
    """T14 compat: unregister(agent_id) with ws=None (ephemeral_provisioner) still removes the connection."""
    driver = RegistryEvictionDriver()
    await driver.register_agent("ephem-dev-1", role="developer", ephemeral=True, event_id="evt-1")

    await driver.registry.unregister("ephem-dev-1")
    assert await driver.registry.get_by_id("ephem-dev-1") is None


@pytest.mark.asyncio
async def test_t14_ws_handler_late_disconnect_of_replaced_socket_preserves_newcomer() -> None:
    """T14 end-to-end: old connection's finally block must not unregister newcomer on same agent_id."""
    driver = RegistryEvictionDriver()
    old_registered = asyncio.Event()
    release_old = asyncio.Event()
    new_registered = asyncio.Event()
    release_new = asyncio.Event()

    async def old_recv():
        if not old_registered.is_set():
            old_registered.set()
            return {"type": "register", "agent_id": "dev-pod-same", "role": "developer"}
        await release_old.wait()
        raise WebSocketDisconnect()

    async def new_recv():
        if not new_registered.is_set():
            new_registered.set()
            return {"type": "register", "agent_id": "dev-pod-same", "role": "developer"}
        await release_new.wait()
        raise WebSocketDisconnect()

    old_ws = _make_ws()
    old_ws.receive_json = AsyncMock(side_effect=old_recv)
    new_ws = _make_ws()
    new_ws.receive_json = AsyncMock(side_effect=new_recv)

    old_task = asyncio.create_task(agent_websocket_handler(old_ws, driver.registry, driver.bridge))
    await old_registered.wait()
    await asyncio.sleep(0)

    new_task = asyncio.create_task(agent_websocket_handler(new_ws, driver.registry, driver.bridge))
    await new_registered.wait()
    await asyncio.sleep(0)

    # Old connection disconnects AFTER newcomer registered on the same agent_id
    release_old.set()
    await old_task

    conn = await driver.registry.get_by_id("dev-pod-same")
    assert conn is not None, "old connection's finally block unregistered the newcomer"
    assert conn.ws is new_ws

    release_new.set()
    await new_task
    assert await driver.registry.get_by_id("dev-pod-same") is None


@pytest.mark.asyncio
async def test_s06_eviction_closes_stale_non_ephemeral_peer_with_4001() -> None:
    """Evicting a stale non-ephemeral sidecar closes its WS with code=4001, reason='evicted'."""
    driver = RegistryEvictionDriver()
    old_ws = await driver.register_agent("dev-pod-aaa", role="developer", ephemeral=False)
    new_ws = await driver.register_agent("dev-pod-bbb", role="developer", ephemeral=False)

    old_ws.close.assert_awaited_once_with(code=4001, reason="evicted")
    assert await driver.registry.get_by_id("dev-pod-aaa") is None
    new_conn = await driver.registry.get_by_id("dev-pod-bbb")
    assert new_conn is not None and new_conn.ws is new_ws


@pytest.mark.asyncio
async def test_s06_eviction_closes_stale_ephemeral_peer_with_4001() -> None:
    """Evicting a stale ephemeral sidecar for (event_id, role) closes its WS with code=4001, reason='evicted'."""
    driver = RegistryEvictionDriver()
    old_ws = await driver.register_agent("dev-ephem-1", role="developer", ephemeral=True, event_id="evt-42")
    new_ws = await driver.register_agent("dev-ephem-2", role="developer", ephemeral=True, event_id="evt-42")

    old_ws.close.assert_awaited_once_with(code=4001, reason="evicted")
    assert await driver.registry.get_by_id("dev-ephem-1") is None
    new_conn = await driver.registry.get_by_id("dev-ephem-2")
    assert new_conn is not None and new_conn.ws is new_ws


@pytest.mark.asyncio
async def test_s06_ws_handler_sends_register_ack_after_register_succeeds() -> None:
    """agent_ws_handler sends register_ack immediately after register (and orphan check) succeeds."""
    driver = RegistryEvictionDriver()
    ws = _make_ws([
        {"type": "register", "agent_id": "dev-ack-1", "role": "developer"},
        WebSocketDisconnect(),
    ])
    await agent_websocket_handler(ws, driver.registry, driver.bridge)
    ws.send_json.assert_any_await({"type": "register_ack", "agent_id": "dev-ack-1"})

    # Ephemeral with active event also gets register_ack
    bb_active = MagicMock()
    bb_active.get_event = AsyncMock(return_value=SimpleNamespace(status=SimpleNamespace(value="active")))
    ws_active = _make_ws([
        {"type": "register", "agent_id": "dev-ephem-ack", "role": "developer", "ephemeral": True, "event_id": "evt-open"},
        WebSocketDisconnect(),
    ])
    await agent_websocket_handler(ws_active, driver.registry, driver.bridge, blackboard=bb_active)
    ws_active.send_json.assert_any_await({"type": "register_ack", "agent_id": "dev-ephem-ack"})

    # Ephemeral with closed event gets terminate + close 1000, NOT register_ack
    bb_closed = MagicMock()
    bb_closed.get_event = AsyncMock(return_value=SimpleNamespace(status=SimpleNamespace(value="closed")))
    ws_closed = _make_ws([
        {"type": "register", "agent_id": "dev-ephem-closed", "role": "developer", "ephemeral": True, "event_id": "evt-done"},
    ])
    await agent_websocket_handler(ws_closed, driver.registry, driver.bridge, blackboard=bb_closed)
    ws_closed.close.assert_awaited_once_with(code=1000, reason="Event evt-done no longer active")
    sent_types = [c.args[0].get("type") for c in ws_closed.send_json.await_args_list if c.args]
    assert "register_ack" not in sent_types
    assert "terminate" in sent_types


@pytest.mark.asyncio
async def test_s06_ws_handler_preserves_1008_on_invalid_poisoned_or_timeout_register() -> None:
    """Existing code=1008 closes are preserved for malformed, poisoned, and timed-out register handshakes."""
    driver = RegistryEvictionDriver()

    # 1. Invalid register frame
    ws_bad = _make_ws([{"type": "ping"}])
    await agent_websocket_handler(ws_bad, driver.registry, driver.bridge)
    ws_bad.close.assert_awaited_once_with(code=1008, reason="Expected register message")

    # 2. Poisoned register
    ws_poison = _make_ws([{"type": "register", "agent_id": "dev-poison", "role": "developer", "poisoned": True}])
    await agent_websocket_handler(ws_poison, driver.registry, driver.bridge)
    ws_poison.close.assert_awaited_once_with(code=1008, reason="Poisoned pod or orphaned connection")

    # 3. Register timeout
    ws_timeout = _make_ws()

    async def _timeout_wait_for(coro, **_kwargs):
        coro.close()
        raise asyncio.TimeoutError

    with patch("src.agents.agent_ws_handler.asyncio.wait_for", side_effect=_timeout_wait_for):
        await agent_websocket_handler(ws_timeout, driver.registry, driver.bridge)
    ws_timeout.close.assert_awaited_once_with(code=1008, reason="Register timeout")


@pytest.mark.asyncio
async def test_h10_same_agent_id_same_binding_evicts_old_socket_notifies_orphan_and_preserves_newcomer() -> None:
    """H-10: Same agent_id for same (event_id, role, ephemeral) calls _notify_task_orphaned, closes old_ws (4001), preserves newcomer state."""
    driver = RegistryEvictionDriver()
    orphaned_tasks: list[str] = []
    driver.registry.set_task_orphaned_callback(lambda tid: orphaned_tasks.append(tid))

    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    adapter = TaskTokenRedisAdapter(redis)
    try:
        old_registered = asyncio.Event()
        release_old = asyncio.Event()
        new_registered = asyncio.Event()
        release_new = asyncio.Event()

        async def old_recv():
            if not old_registered.is_set():
                old_registered.set()
                return {
                    "type": "register",
                    "agent_id": "dev-h10-same",
                    "role": "developer",
                    "ephemeral": True,
                    "event_id": "evt-10-same",
                }
            await release_old.wait()
            raise WebSocketDisconnect()

        async def new_recv():
            if not new_registered.is_set():
                new_registered.set()
                return {
                    "type": "register",
                    "agent_id": "dev-h10-same",
                    "role": "developer",
                    "ephemeral": True,
                    "event_id": "evt-10-same",
                }
            await release_new.wait()
            raise WebSocketDisconnect()

        old_ws = _make_ws()
        old_ws.receive_json = AsyncMock(side_effect=old_recv)
        new_ws = _make_ws()
        new_ws.receive_json = AsyncMock(side_effect=new_recv)

        old_task = asyncio.create_task(
            agent_websocket_handler(old_ws, driver.registry, driver.bridge, token_port=adapter),
        )
        new_task: asyncio.Task | None = None
        try:
            await old_registered.wait()
            await _wait_for_register_ack(old_ws)

            await driver.registry.mark_busy("dev-h10-same", "evt-10-same", "task-inflight-1", role="developer")

            new_task = asyncio.create_task(
                agent_websocket_handler(new_ws, driver.registry, driver.bridge, token_port=adapter),
            )
            await new_registered.wait()
            new_ack = await _wait_for_register_ack(new_ws)

            assert orphaned_tasks == ["task-inflight-1"]
            old_ws.close.assert_awaited_once_with(code=4001, reason="evicted")

            new_rec_tok = new_ack.get("reconnect_token")
            assert isinstance(new_rec_tok, str) and new_rec_tok

            await driver.registry.mark_busy("dev-h10-same", "evt-10-same", "task-new-2", role="developer")
            release_old.set()
            await old_task

            conn = await driver.registry.get_by_id("dev-h10-same")
            assert conn is not None
            assert conn.ws is new_ws
            assert conn.current_task_id == "task-new-2"
            assert await adapter.verify_reconnect(new_rec_tok) == ("dev-h10-same", "evt-10-same", "developer")
        finally:
            release_old.set()
            release_new.set()
            tasks = [old_task] + ([new_task] if new_task is not None else [])
            await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        await redis.aclose()


@pytest.mark.asyncio
async def test_m9_agent_registry_does_not_import_task_token_port_and_handler_revokes_evicted() -> None:
    """M-9: src/agents/agent_registry.py must NOT import get_task_token_port; handler token_port revokes evicted tokens."""
    registry_src = (REPO_ROOT / "src" / "agents" / "agent_registry.py").read_text()
    tree = ast.parse(registry_src)
    imported_names: set[str] = set()
    imported_modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_modules.add(alias.name)
                imported_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported_modules.add(node.module)
            for alias in node.names:
                imported_names.add(alias.asname or alias.name)

    assert "get_task_token_port" not in imported_names
    assert not any("iam" in mod for mod in imported_modules), (
        f"agent_registry.py must remain pure infrastructure without iam imports, found {imported_modules}"
    )

    # Handler revokes evicted reconnect_token via resolved runtime token_port even when token_port arg is None
    driver = RegistryEvictionDriver()
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    adapter = TaskTokenRedisAdapter(redis)
    iam_runtime.set_task_token_port(adapter)
    try:
        old_registered = asyncio.Event()
        release_old = asyncio.Event()

        async def old_recv():
            if not old_registered.is_set():
                old_registered.set()
                return {
                    "type": "register",
                    "agent_id": "dev-m9-old",
                    "role": "developer",
                    "ephemeral": True,
                    "event_id": "evt-m9",
                }
            await release_old.wait()
            raise WebSocketDisconnect()

        old_ws = _make_ws()
        old_ws.receive_json = AsyncMock(side_effect=old_recv)
        old_task = asyncio.create_task(agent_websocket_handler(old_ws, driver.registry, driver.bridge))
        try:
            await old_registered.wait()
            old_ack = await _wait_for_register_ack(old_ws)
            old_rec = old_ack["reconnect_token"]
            assert await adapter.verify_reconnect(old_rec) is not None

            new_ws = _make_ws([
                {
                    "type": "register",
                    "agent_id": "dev-m9-new",
                    "role": "developer",
                    "ephemeral": True,
                    "event_id": "evt-m9",
                },
                WebSocketDisconnect(),
            ])
            await agent_websocket_handler(new_ws, driver.registry, driver.bridge)

            release_old.set()
            await old_task

            old_ws.close.assert_awaited_once_with(code=4001, reason="evicted")
            assert await adapter.verify_reconnect(old_rec) is None
        finally:
            release_old.set()
            await asyncio.gather(old_task, return_exceptions=True)
    finally:
        iam_runtime.reset_iam_runtime()
        await redis.aclose()
