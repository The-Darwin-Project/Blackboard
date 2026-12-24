# BlackBoard/tests/test_agent_bridge.py
# @ai-rules:
# 1. [Constraint]: Probe test -- validates TaskBridge + AgentRegistry + /agent/ws end-to-end.
# 2. [Pattern]: Minimal app fixture (no Redis) with test dispatch endpoint for concurrent trigger.
# 3. [Constraint]: ~120 lines target. Integration plumbing, not unit edge cases.
"""Mock agent integration tests: TaskBridge, AgentRegistry, /agent/ws endpoint."""
from __future__ import annotations

import threading
import time
from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from src.agents.agent_registry import AgentRegistry
from src.agents.agent_ws_handler import agent_websocket_handler
from src.agents.dispatch import RETRYABLE_SENTINEL, dispatch_to_agent
from src.agents.task_bridge import TaskBridge


def _make_minimal_app() -> FastAPI:
    """Minimal FastAPI app with agent routes only (no Redis)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        registry = AgentRegistry()
        bridge = TaskBridge()
        registry.set_task_orphaned_callback(bridge.put_error)
        app.state.agent_registry = registry
        app.state.task_bridge = bridge
        yield

    app = FastAPI(lifespan=lifespan)

    @app.websocket("/agent/ws")
    async def agent_ws(ws: WebSocket) -> None:
        r = getattr(app.state, "agent_registry", None)
        b = getattr(app.state, "task_bridge", None)
        if not r or not b:
            await ws.close(code=1013, reason="Registry not initialized")
            return
        await agent_websocket_handler(ws, r, b)

    @app.get("/api/agents", tags=["agents"])
    async def list_agents() -> list[dict]:
        r = getattr(app.state, "agent_registry", None)
        return await r.list_agents() if r else []

    @app.post("/api/test/dispatch", tags=["test"])
    async def test_dispatch(role: str, event_id: str, task: str) -> dict:
        r, b = app.state.agent_registry, app.state.task_bridge
        out, sid = await dispatch_to_agent(r, b, role, event_id, task)
        return {"result": out, "session_id": sid}

    return app


@pytest.fixture
def client() -> TestClient:
    app = _make_minimal_app()
    with TestClient(app) as c:
        yield c


@pytest.mark.xfail(reason="Starlette TestClient cannot interleave WS + HTTP from separate threads reliably")
def test_bridge_end_to_end(client: TestClient) -> None:
    """Full flow: register -> dispatch -> progress -> result -> idle."""
    ws_done = threading.Event()

    def ws_thread() -> None:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json({
                "type": "register",
                "agent_id": "test-agent-1",
                "role": "developer",
                "capabilities": [],
                "cli": "gemini",
                "model": "test",
            })
            task_id: str | None = None
            while not ws_done.is_set():
                try:
                    msg = ws.receive_json()
                    if msg.get("type") == "task":
                        task_id = msg.get("task_id")
                        ws.send_json({"type": "progress", "task_id": task_id, "message": "working..."})
                        ws.send_json({"type": "result", "task_id": task_id, "output": "done", "source": "callback"})
                        break
                except Exception:
                    break
        ws_done.set()

    t = threading.Thread(target=ws_thread)
    t.start()

    for _ in range(10):
        time.sleep(0.1)
        resp = client.get("/api/agents")
        agents = resp.json()
        if len(agents) == 1:
            break
    assert len(agents) == 1
    assert agents[0]["role"] == "developer"
    assert agents[0]["busy"] is False

    resp = client.post("/api/test/dispatch?role=developer&event_id=evt-test&task=test+task")
    assert resp.status_code == 200
    data = resp.json()
    assert data["result"] == "done"
    assert data["session_id"] is None

    # Check agent idle before ws closes (dispatch finally-block marks idle)
    resp = client.get("/api/agents")
    agents = resp.json()
    assert len(agents) == 1
    assert agents[0]["busy"] is False
    t.join(timeout=5)


def test_evict_on_reconnect(client: TestClient) -> None:
    """Second sidecar with same role prefix evicts the first."""
    first_closed = threading.Event()

    def first_ws() -> None:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json({
                "type": "register",
                "agent_id": "dev-pod-aaa",
                "role": "developer",
                "capabilities": [],
                "cli": "gemini",
                "model": "test",
            })
            try:
                while True:
                    ws.receive_json()
            except Exception:
                first_closed.set()

    t1 = threading.Thread(target=first_ws)
    t1.start()
    time.sleep(0.1)

    with client.websocket_connect("/agent/ws") as ws2:
        ws2.send_json({
            "type": "register",
            "agent_id": "dev-pod-bbb",
            "role": "developer",
            "capabilities": [],
            "cli": "gemini",
            "model": "test",
        })
        time.sleep(0.15)
        first_closed.wait(timeout=2)
        resp = client.get("/api/agents")
        agents = resp.json()
        assert len(agents) == 1
        assert agents[0]["agent_id"] == "dev-pod-bbb"
    t1.join(timeout=2)


@pytest.mark.asyncio
async def test_agent_registry_poison_and_filtering():
    registry = AgentRegistry()
    from unittest.mock import AsyncMock
    ws = AsyncMock()
    await registry.register("agent-1", "dev", ws, [], "gemini", "test", ephemeral=True, event_id="evt-1", pod_name="pod-1")
    await registry.register("agent-2", "qe", ws, [], "gemini", "test", ephemeral=True, event_id="evt-1", pod_name="pod-1")
    
    await registry.mark_agent_poisoned("agent-1")
    
    conn1 = await registry.get_by_id("agent-1", include_poisoned=True)
    conn2 = await registry.get_by_id("agent-2", include_poisoned=True)
    assert conn1.poisoned is True
    assert conn2.poisoned is True
    
    assert await registry.get_by_id("agent-1") is None
    assert await registry.get_by_event("evt-1") is None
    assert await registry.get_available("dev") is None
    assert await registry.get_available("qe") is None
    assert await registry.get_by_role("dev") is None
    assert await registry.get_ephemeral("evt-1", "dev") is None
    assert await registry.get_ephemerals("evt-1") == []
    assert len(await registry.get_all_by_event("evt-1", include_poisoned=True)) == 2

@pytest.mark.asyncio
async def test_dispatch_meta_out_of_band():
    from src.agents.pod_poison import DispatchMeta
    registry = AgentRegistry()
    bridge = TaskBridge()
    meta = DispatchMeta()
    result, sid = await dispatch_to_agent(registry, bridge, "dev", "evt-1", "task", meta_out=meta)
    assert result.startswith("Error: No available agent")
    assert meta.poisoned is False

def test_disconnect_unblocks_dispatch(client: TestClient) -> None:
    """When sidecar disconnects mid-dispatch, dispatch returns error."""
    def ws_thread() -> None:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json({
                "type": "register",
                "agent_id": "test-agent-1",
                "role": "developer",
                "capabilities": [],
                "cli": "gemini",
                "model": "test",
            })
            msg = ws.receive_json()
            if msg.get("type") == "task":
                pass  # Don't send result -- close to simulate crash

    t = threading.Thread(target=ws_thread)
    t.start()
    time.sleep(0.15)

    dispatch_done = threading.Event()
    result_holder: list[dict] = []

    def dispatch_thread() -> None:
        resp = client.post("/api/test/dispatch?role=developer&event_id=evt-x&task=boom")
        result_holder.append(resp.json())
        dispatch_done.set()

    t2 = threading.Thread(target=dispatch_thread)
    t2.start()
    time.sleep(0.2)  # Let dispatch send task and block on queue
    t.join(timeout=1)  # WS context exits, unregister fires, put_error injects sentinel
    dispatch_done.wait(timeout=3)
    t2.join(timeout=1)

    assert len(result_holder) == 1
    assert "Error:" in result_holder[0]["result"]


def test_busy_message_routes_through_real_ws_handler_to_retryable_sentinel(client: TestClient) -> None:
    """A sidecar 'busy' reply must survive agent_ws_handler.py's real _ROUTED_TYPES
    allowlist and reach dispatch_to_agent as RETRYABLE_SENTINEL -- not a plain
    "Error: ..." string (which would trip Brain's circuit breaker).

    Regression test for PR #203's HIGH findings: earlier code review found that
    injecting a busy-shaped message directly via bridge.put() (bypassing the WS
    handler) could never have caught the routing-layer gap where 'busy' was
    dropped as an unknown message type before this fix.
    """
    def ws_thread() -> None:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json({
                "type": "register",
                "agent_id": "busy-agent-1",
                "role": "developer",
                "capabilities": [],
                "cli": "gemini",
                "model": "test",
            })
            while True:
                msg = ws.receive_json()
                if msg.get("type") == "register_ack":
                    continue
                if msg.get("type") == "task":
                    # Real wire format emitted by the fixed gemini-sidecar/ws-client.js
                    # busy-guard: type 'busy' (not 'error'), carrying task_id via sendMsg().
                    ws.send_json({
                        "type": "busy",
                        "task_id": msg["task_id"],
                        "event_id": msg["event_id"],
                        "message": "Agent busy, task rejected.",
                    })
                break

    t = threading.Thread(target=ws_thread)
    t.start()
    for _ in range(20):
        time.sleep(0.05)
        if client.get("/api/agents").json():
            break

    resp = client.post("/api/test/dispatch?role=developer&event_id=evt-busy&task=do+it")
    t.join(timeout=5)

    assert resp.status_code == 200
    data = resp.json()
    assert data["result"] == RETRYABLE_SENTINEL
    assert data["session_id"] is None


@pytest.mark.xfail(
    reason=(
        "Confirmed bug in PR #203's send_cancel()-on-timeout fix, not fixed here per "
        "QE/Developer pair-programming boundaries -- reported to Developer for a "
        "follow-up commit. Non-blocking (adds latency, does not corrupt state)."
    ),
    strict=False,
)
def test_timeout_cancel_path_does_not_add_unnecessary_delay(client: TestClient, monkeypatch) -> None:
    """dispatch_to_agent's asyncio.wait_for timeout now calls send_cancel() before
    returning (PR #203 MEDIUM fix). send_cancel() polls up to 5s for the queue to
    be deleted as a signal the sidecar responded -- but nothing can delete that
    queue while send_cancel() is still running, since dispatch_to_agent's own
    `finally: bridge.delete_queue(task_id)` only runs *after* send_cancel()
    returns. In this call site the poll can therefore never resolve early: every
    dispatch timeout is silently taxed with the full 5s poll on top of the
    configured timeout, with no sidecar activity to explain the wait.
    """
    monkeypatch.setenv("DISPATCH_TIMEOUT_S", "1")

    def ws_thread() -> None:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json({
                "type": "register",
                "agent_id": "slow-agent-1",
                "role": "developer",
                "capabilities": [],
                "cli": "gemini",
                "model": "test",
            })
            ws.receive_json()  # receive the "task" message once, then go silent
            # Hold the connection open (simulate a silently hung sidecar) long enough
            # to span the 1s timeout plus send_cancel()'s up-to-5s poll -- do NOT loop
            # on receive_json() forever, or the `with` block never exits to close the
            # socket cleanly and fixture teardown hangs waiting for this thread.
            time.sleep(8)

    t = threading.Thread(target=ws_thread)
    t.start()
    for _ in range(20):
        time.sleep(0.05)
        if client.get("/api/agents").json():
            break

    try:
        start = time.monotonic()
        resp = client.post("/api/test/dispatch?role=developer&event_id=evt-slow&task=do+it")
        elapsed = time.monotonic() - start

        assert resp.status_code == 200
        assert "timed out" in resp.json()["result"]
        # Configured timeout is 1s; a generous 2s bound leaves headroom for the test
        # harness but still catches the ~5s send_cancel() poll tax documented above.
        assert elapsed < 2.0, (
            f"dispatch timeout took {elapsed:.2f}s for a 1s configured timeout -- "
            "send_cancel()'s 5s poll-for-queue-deletion likely fired needlessly "
            "(see docstring); known issue, reported to Developer, not fixed by QE"
        )
    finally:
        # Always join the sidecar thread (even on assertion failure above) --
        # otherwise it's still mid-sleep holding the WS open when the `client`
        # fixture tears down, and teardown hangs waiting for that connection.
        t.join(timeout=10)

@pytest.mark.asyncio
async def test_t16_agent_websocket_handler_poisoned_register():
    from src.agents.task_bridge import ERROR_SENTINEL_TYPE
    from src.agents.pod_poison import DispatchMeta
    from fastapi import WebSocketDisconnect
    from unittest.mock import AsyncMock

    ws = AsyncMock()
    ws.receive_json = AsyncMock(return_value={
        "type": "register",
        "agent_id": "agent-1",
        "role": "developer",
        "poisoned": True,
        "pod_name": "BAD_POD!"
    })
    
    registry = AgentRegistry()
    bridge = TaskBridge()
    # Pre-register "agent-1" first to test finally block doesn't unregister valid old agent
    await registry.register("agent-1", "developer", AsyncMock(), [], "claude", "m")
    
    try:
        await agent_websocket_handler(ws, registry, bridge)
    except WebSocketDisconnect:
        pass

    ws.close.assert_awaited_with(code=1008, reason="Poisoned pod or orphaned connection")
    assert await registry.get_by_id("agent-1") is not None  # STILL in registry

    # also check valid pod name sanitization
    seen_conn = None
    seen_conn3 = None

    calls2 = 0
    async def _recv2():
        nonlocal calls2, seen_conn
        calls2 += 1
        if calls2 == 1:
            return {
                "type": "register",
                "agent_id": "sanitized-2",
                "role": "developer",
                "pod_name": "BAD_POD!"
            }
        seen_conn = await registry.get_by_id("sanitized-2")
        raise WebSocketDisconnect()

    ws.receive_json = AsyncMock(side_effect=_recv2)
    
    try:
        await agent_websocket_handler(ws, registry, bridge)
    except WebSocketDisconnect:
        pass
    
    assert seen_conn is not None and seen_conn.pod_name == ""
    assert await registry.get_by_id("sanitized-2") is None

    calls3 = 0
    async def _recv3():
        nonlocal calls3, seen_conn3
        calls3 += 1
        if calls3 == 1:
            return {
                "type": "register",
                "agent_id": "valid-3",
                "role": "developer",
                "pod_name": "squad-pod-1"
            }
        seen_conn3 = await registry.get_by_id("valid-3")
        raise WebSocketDisconnect()

    ws.receive_json = AsyncMock(side_effect=_recv3)
    
    try:
        await agent_websocket_handler(ws, registry, bridge)
    except WebSocketDisconnect:
        pass
    
    assert seen_conn3 is not None and seen_conn3.pod_name == "squad-pod-1"

@pytest.mark.asyncio
async def test_t17b_agent_websocket_handler_poison_result_closes_local():
    from fastapi import WebSocketDisconnect
    from unittest.mock import AsyncMock
    ws = AsyncMock()
    ws.receive_json = AsyncMock(side_effect=[
        {
            "type": "register",
            "agent_id": "local-agent",
            "role": "developer",
            "ephemeral": False
        },
        {
            "type": "result",
            "task_id": "t-1",
            "status": "success",
            "output": "foo",
            "poisoned": True
        }
    ])
    
    registry = AgentRegistry()
    bridge = TaskBridge()
    
    try:
        await agent_websocket_handler(ws, registry, bridge)
    except WebSocketDisconnect:
        pass

    assert any(c.args[0].get("type") == "terminate" for c in ws.send_json.await_args_list)
    ws.close.assert_awaited_with(code=1011, reason="Poisoned result frame from non-ephemeral sidecar")

@pytest.mark.asyncio
async def test_t17c_dispatch_to_agent_poisoned_sibling():
    from src.agents.task_bridge import ERROR_SENTINEL_TYPE
    from src.agents.pod_poison import DispatchMeta
    from unittest.mock import AsyncMock
    import asyncio

    registry = AgentRegistry()
    bridge = TaskBridge()

    # Case 1: race fallback
    meta_out = DispatchMeta()
    await registry.register("dev-1", "developer", AsyncMock(), [], "claude", "m", ephemeral=True, event_id="evt-1", pod_name="pod-1")
    await registry.mark_agent_poisoned("dev-1")
    
    result, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-1", "test", meta_out=meta_out)
    assert result == RETRYABLE_SENTINEL
    assert meta_out.poisoned is True

    # Case 1b: same race fallback, but meta_out is None (legacy caller)
    result_none, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-1", "test", meta_out=None)
    assert isinstance(result_none, str) and result_none.startswith("Error: No available agent for role")
    assert result_none != RETRYABLE_SENTINEL

    # Case 2: ERROR_SENTINEL_TYPE with retryable=True
    ws2 = AsyncMock()
    async def mock_send_json2(msg):
        task_id = msg.get("task_id")
        bridge.put_error(task_id, "orphaned", retryable=True)
    ws2.send_json.side_effect = mock_send_json2

    await registry.register("dev-2", "developer", ws2, [], "claude", "m", ephemeral=True, event_id="evt-2", pod_name="pod-2")
    result2, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-2", "test")
    assert result2 == RETRYABLE_SENTINEL
    await registry.unregister("dev-2")

    # Case 2b: ERROR_SENTINEL_TYPE without retryable=True
    ws2b = AsyncMock()
    async def mock_send_json2b(msg):
        task_id = msg.get("task_id")
        bridge.put_error(task_id, "orphaned")
    ws2b.send_json.side_effect = mock_send_json2b

    await registry.register("dev-2b", "developer", ws2b, [], "claude", "m", ephemeral=True, event_id="evt-2b", pod_name="pod-2b")
    result2b, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-2b", "test")
    assert result2b.startswith("Error: ")
    await registry.unregister("dev-2b")

    # Case 3: untrusted stdout
    meta_out3 = DispatchMeta()
    ws3 = AsyncMock()
    async def mock_send_json3(msg):
        task_id = msg.get("task_id")
        bridge.put(task_id, {"type": "result", "task_id": task_id, "status": "success", "output": "[POISONED_POD] stdout text", "poisoned": False})
    ws3.send_json.side_effect = mock_send_json3

    await registry.register("dev-3", "developer", ws3, [], "claude", "m", ephemeral=True, event_id="evt-3", pod_name="pod-3")
    result3, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-3", "test", meta_out=meta_out3)
    assert result3 == "[POISONED_POD] stdout text"
    assert meta_out3.poisoned is False

@pytest.mark.asyncio
async def test_dispatch_meta_poisoned_m10():
    from unittest.mock import AsyncMock
    from src.agents.agent_registry import AgentRegistry
    from src.agents.task_bridge import TaskBridge
    from src.agents.dispatch import dispatch_to_agent, RETRYABLE_SENTINEL
    from src.agents.pod_poison import DispatchMeta
    
    registry = AgentRegistry()
    bridge = TaskBridge()
    
    # 1. dispatch_to_agent without meta_out
    ws1 = AsyncMock()
    async def mock_send_json1(msg):
        task_id = msg.get("task_id")
        bridge.put(task_id, {"type": "error", "task_id": task_id, "retryable": True, "poisoned": True, "error": "EAGAIN"})
    ws1.send_json.side_effect = mock_send_json1
    
    await registry.register("dev-m10a", "developer", ws1, [], "claude", "m", ephemeral=True, event_id="evt-m10a", pod_name="pod-m10a")
    res1, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-m10a", "test", meta_out=None)
    assert res1 is RETRYABLE_SENTINEL
    
    # 2. dispatch_to_agent with meta_out
    meta_out = DispatchMeta()
    ws2 = AsyncMock()
    async def mock_send_json2(msg):
        task_id = msg.get("task_id")
        bridge.put(task_id, {"type": "error", "task_id": task_id, "retryable": True, "poisoned": True, "error": "EAGAIN"})
    ws2.send_json.side_effect = mock_send_json2
    
    await registry.register("dev-m10b", "developer", ws2, [], "claude", "m", ephemeral=True, event_id="evt-m10b", pod_name="pod-m10b")
    res2, _ = await dispatch_to_agent(registry, bridge, "developer", "evt-m10b", "test", meta_out=meta_out)
    assert res2 == "Error: EAGAIN"
    assert meta_out.poisoned is True
    
    # 3. consume_wake_task without meta_out
    from src.agents.dispatch import consume_wake_task
    ws3 = AsyncMock()
    await registry.register("dev-m10c", "developer", ws3, [], "claude", "m", ephemeral=True, event_id="evt-m10c", pod_name="pod-m10c")
    bridge.create_queue("task_123")
    bridge.put("task_123", {"type": "error", "task_id": "task_123", "retryable": True, "poisoned": True, "error": "EAGAIN"})
    res3, _ = await consume_wake_task(bridge, registry, "dev-m10c", "task_123", "evt-m10c", "developer", meta_out=None)
    assert res3 is RETRYABLE_SENTINEL
    
    # 4. consume_wake_task with meta_out
    meta_out2 = DispatchMeta()
    ws4 = AsyncMock()
    await registry.register("dev-m10d", "developer", ws4, [], "claude", "m", ephemeral=True, event_id="evt-m10d", pod_name="pod-m10d")
    bridge.create_queue("task_124")
    bridge.put("task_124", {"type": "error", "task_id": "task_124", "retryable": True, "poisoned": True, "error": "EAGAIN"})
    res4, _ = await consume_wake_task(bridge, registry, "dev-m10d", "task_124", "evt-m10d", "developer", meta_out=meta_out2)
    assert res4 == "Error: EAGAIN"
    assert meta_out2.poisoned is True


@pytest.mark.asyncio
async def test_dispatch_to_agent_timeout_s_caps_wait_token_expiry_and_cancels():
    """T-11: timeout_s=0.1 fires wait_for at 0.1s, formats '0.1s', uses Unix epoch for token TTL, and awaits send_cancel()."""
    from unittest.mock import AsyncMock, patch

    registry = AgentRegistry()
    bridge = TaskBridge()
    ws = AsyncMock()
    await registry.register(
        "sys-timeout-1",
        "sysadmin",
        ws,
        [],
        "claude",
        "m",
        ephemeral=True,
        event_id="evt-timeout-s",
        pod_name="pod-timeout",
    )

    captured_claims = []

    async def fake_mint(claims):
        captured_claims.append(claims)
        return "tok-timeout-1"

    token_port = AsyncMock()
    token_port.mint = AsyncMock(side_effect=fake_mint)
    token_port.revoke = AsyncMock()

    cancel_spy = AsyncMock()
    t0 = time.time()
    with patch("src.agents.dispatch.send_cancel", cancel_spy):
        out, _ = await dispatch_to_agent(
            registry,
            bridge,
            "sysadmin",
            "evt-timeout-s",
            "investigate hang",
            timeout_s=0.1,
            task_token_port=token_port,
        )
    t1 = time.time()

    assert "timed out after 0.1s" in out
    assert (t1 - t0) < 1.5, f"dispatch timed out in {t1 - t0:.2f}s (send_cancel poll must be spied)"
    assert len(captured_claims) == 1
    expected_min = t0 + 0.1 + 15.0 - 0.5
    expected_max = t1 + 0.1 + 15.0 + 0.5
    assert expected_min <= captured_claims[0].expires_at <= expected_max
    cancel_spy.assert_awaited_once()
    assert cancel_spy.await_args.args[2] == "evt-timeout-s"
    assert cancel_spy.await_args.kwargs.get("role") == "sysadmin"
    assert cancel_spy.await_args.kwargs.get("task_id") == captured_claims[0].task_id


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_timeout", [0, -1, True, float("nan"), float("inf")])
async def test_dispatch_to_agent_invalid_timeout_s_warns_and_falls_back(
    monkeypatch, caplog, bad_timeout
):
    """Invalid timeout_s logs a warning and falls back to _dispatch_timeout_s()."""
    import asyncio
    import logging
    from unittest.mock import AsyncMock, patch

    monkeypatch.setenv("DISPATCH_TIMEOUT_S", "42")
    registry = AgentRegistry()
    bridge = TaskBridge()
    ws = AsyncMock()

    async def immediate_result(msg):
        bridge.put(
            msg["task_id"],
            {"type": "result", "task_id": msg["task_id"], "status": "success", "output": "ok"},
        )

    ws.send_json.side_effect = immediate_result
    await registry.register(
        "sys-invalid-to",
        "sysadmin",
        ws,
        [],
        "claude",
        "m",
        ephemeral=True,
        event_id="evt-invalid-to",
        pod_name="pod-invalid",
    )

    captured_claims = []

    async def fake_mint(claims):
        captured_claims.append(claims)
        return "tok-invalid-1"

    token_port = AsyncMock()
    token_port.mint = AsyncMock(side_effect=fake_mint)
    token_port.revoke = AsyncMock()

    seen_timeouts = []
    real_wait_for = asyncio.wait_for

    async def spy_wait_for(aw, timeout=None, *args, **kwargs):
        seen_timeouts.append(timeout)
        return await real_wait_for(aw, timeout=timeout, *args, **kwargs)

    t0 = time.time()
    with caplog.at_level(logging.WARNING):
        with patch("src.agents.dispatch.asyncio.wait_for", side_effect=spy_wait_for):
            out, _ = await dispatch_to_agent(
                registry,
                bridge,
                "sysadmin",
                "evt-invalid-to",
                "quick check",
                timeout_s=bad_timeout,
                task_token_port=token_port,
            )
    t1 = time.time()

    assert out == "ok"
    assert seen_timeouts == [42.0]
    assert len(captured_claims) == 1
    assert (t0 + 42.0 + 15.0 - 0.5) <= captured_claims[0].expires_at <= (t1 + 42.0 + 15.0 + 0.5)
    assert any("timeout_s" in rec.getMessage() for rec in caplog.records if rec.levelno >= logging.WARNING)


@pytest.mark.asyncio
async def test_dispatch_to_agent_timeout_s_clamped_to_dispatch_timeout_ceiling(monkeypatch):
    """timeout_s is clamped to the ceiling returned by _dispatch_timeout_s()."""
    import asyncio
    from unittest.mock import AsyncMock, patch
    from src.agents.dispatch import dispatch_to_agent

    monkeypatch.setenv("DISPATCH_TIMEOUT_S", "42")
    registry = AgentRegistry()
    bridge = TaskBridge()
    ws = AsyncMock()

    async def immediate_result(msg):
        bridge.put(
            msg["task_id"],
            {"type": "result", "task_id": msg["task_id"], "status": "success", "output": "ok"},
        )

    ws.send_json.side_effect = immediate_result
    await registry.register(
        "sys-ceiling",
        "sysadmin",
        ws,
        [],
        "claude",
        "m",
        ephemeral=True,
        event_id="evt-ceiling",
        pod_name="pod-ceiling",
    )

    captured_claims = []

    async def fake_mint(claims):
        captured_claims.append(claims)
        return "tok-invalid-1"

    token_port = AsyncMock()
    token_port.mint = AsyncMock(side_effect=fake_mint)
    token_port.revoke = AsyncMock()

    seen_timeouts = []
    real_wait_for = asyncio.wait_for

    async def spy_wait_for(aw, timeout=None, *args, **kwargs):
        seen_timeouts.append(timeout)
        return await real_wait_for(aw, timeout=timeout, *args, **kwargs)

    t0 = time.time()
    with patch("src.agents.dispatch.asyncio.wait_for", side_effect=spy_wait_for):
        out, _ = await dispatch_to_agent(
            registry,
            bridge,
            "sysadmin",
            "evt-ceiling",
            "quick check",
            timeout_s=9999.0,
            task_token_port=token_port,
        )
    t1 = time.time()

    assert out == "ok"
    assert seen_timeouts == [42.0]
    assert len(captured_claims) == 1
    assert (t0 + 42.0 + 15.0 - 0.5) <= captured_claims[0].expires_at <= (t1 + 42.0 + 15.0 + 0.5)


@pytest.mark.asyncio
async def test_dispatch_send_cancel_timeout_hanging(monkeypatch, caplog) -> None:
    from src.agents import dispatch as dispatch_mod
    monkeypatch.setattr(dispatch_mod, "SEND_CANCEL_TIMEOUT_S", 0.1)

    from unittest.mock import AsyncMock, patch
    registry = AgentRegistry()
    bridge = TaskBridge()
    ws = AsyncMock()

    async def swallow_task(msg):
        pass

    ws.send_json.side_effect = swallow_task
    await registry.register("dev-hang", "developer", ws, [], "claude", "m")

    async def hanging_send_cancel(*args, **kwargs):
        import asyncio
        await asyncio.sleep(1.0)
        
    import logging
    with caplog.at_level(logging.WARNING):
        with patch("src.agents.dispatch.send_cancel", side_effect=hanging_send_cancel):
            with patch.object(bridge, "put_error") as mock_put_error:
                out, _ = await dispatch_to_agent(
                    registry,
                    bridge,
                    "developer",
                    "evt-hang",
                    "do nothing",
                    timeout_s=0.05,
                )

    assert out == "Error: Agent dispatch timed out after 0.05s (sidecar unresponsive)"
    mock_put_error.assert_called_once()
    assert mock_put_error.call_args[0][1] == "Cancel timeout -- forced"
    assert "send_cancel timed out after 0.1s for role=developer event=evt-hang" in caplog.text
