# BlackBoard/tests/test_vmer_2507_agent_sessions.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD executable specification for s07-durable-agent-sessions (T15, T16, T17, queue force-close, Brain async store).
# 2. [Constraint]: Zero live Redis/LLM calls; uses FakeRedis, real Brain(BlackboardState), and mocked/stubbed agents.
# 3. [Gotcha]: Defer imports of unimplemented `src.agents.agent_session_store` inside test/driver helpers so pytest collection succeeds and RED proves domain/module absence cleanly.
"""4-Layer ATDD executable specifications for s07-durable-agent-sessions (T15, T16, T17)."""
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from redis.exceptions import RedisError

from src.iam.models import PrincipalContext
from src.models import ConversationTurn, EventDocument, EventInput, EventStatus, MessageStatus
from src.state.blackboard import BlackboardState


REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------


def _make_fakeredis_bb() -> tuple[BlackboardState, fakeredis.aioredis.FakeRedis]:
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    return BlackboardState(redis), redis


def _make_store(redis):
    from src.agents.agent_session_store import AgentSessionStore

    return AgentSessionStore(redis)


def _make_brain(bb: BlackboardState, agents: dict | None = None):
    from src.agents.brain import Brain

    brain = Brain(blackboard=bb, agents=agents or {})
    brain._ws_mode = "legacy"
    brain._ephemeral_provisioner = None
    brain._scheduler = None
    return brain


class _RecordingAgent:
    """Stub legacy agent recording received session_id and returning deterministic output."""

    def __init__(self, result: str = "analysis complete", session_id: str | None = "sess-default") -> None:
        self.calls: list[dict] = []
        self.followups: list[dict] = []
        self._result = result
        self._session_id = session_id

    async def process(self, **kwargs):
        self.calls.append(kwargs)
        return self._result, self._session_id

    async def followup(self, event_id: str, session_id: str, message: str):
        self.followups.append({"event_id": event_id, "session_id": session_id, "message": message})
        return f"followup:{session_id}"


# ---------------------------------------------------------------------------
# Layer 2: Domain DSL Helpers
# ---------------------------------------------------------------------------


async def persist_event(
    bb: BlackboardState,
    *,
    eid: str,
    team_id: str | None = "team-alpha",
    workspace_scope: str | None = "team",
    source: str = "chat",
    created_by_email: str | None = "alice@redhat.com",
    workspace_id: str | None | object = ...,
) -> EventDocument:
    """Create and persist an active EventDocument in FakeRedis."""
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
        source=source,  # type: ignore[arg-type]
        status=EventStatus.ACTIVE,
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
    await bb.redis.set(f"{bb.EVENT_PREFIX}{eid}", json.dumps(doc.model_dump()))
    await bb.redis.sadd(bb.EVENT_ACTIVE, eid)
    return doc


async def dispatch_agent_task(
    brain,
    *,
    eid: str,
    agent_name: str = "developer",
    mode: str = "investigate",
    task: str = "investigate failure",
) -> None:
    await brain._run_agent_task(eid, agent_name, brain.agents[agent_name], task, "./event.md", 1, mode=mode)


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (s07, T15, T16, T17)
# ---------------------------------------------------------------------------


class TestAgentSessionStoreContract:
    """s07 unit contract: module budget, Redis hash/TTL/index schema, async CRUD, RedisError distinction."""

    def test_s07_agent_session_store_module_exists_within_100_lines(self) -> None:
        target = REPO_ROOT / "src" / "agents" / "agent_session_store.py"
        assert target.exists(), "Missing src/agents/agent_session_store.py"
        lines = target.read_text().splitlines()
        assert len(lines) <= 100, f"src/agents/agent_session_store.py has {len(lines)} lines (must be <= 100)"
        head = "\n".join(lines[:10])
        assert "@ai-rules:" in head
        assert "agent_session_store.py" in head

    @pytest.mark.asyncio
    async def test_s07_store_put_get_ttl_index_clear_and_clear_event(self) -> None:
        _, redis = _make_fakeredis_bb()
        store = _make_store(redis)

        await store.put(
            "evt-u1",
            "developer",
            "sess-123",
            mode="investigate",
            team_id="team-alpha",
            workspace_scope="team",
        )

        key = "darwin:agent_session:evt-u1:developer"
        idx_key = "darwin:agent_session_idx:evt-u1"

        raw_hash = await redis.hgetall(key)
        assert raw_hash["session_id"] == "sess-123"
        assert raw_hash["mode"] == "investigate"
        assert raw_hash["team_id"] == "team-alpha"
        assert raw_hash["workspace_scope"] == "team"
        assert float(raw_hash["updated_at"]) > 0

        ttl = await redis.ttl(key)
        assert 86300 <= ttl <= 86400

        assert await redis.scard(idx_key) >= 1
        idx_ttl = await redis.ttl(idx_key)
        assert 86300 <= idx_ttl <= 86400

        hit = await store.get("evt-u1", "developer", team_id="team-alpha", workspace_scope="team")
        assert hit is not None
        assert hit.session_id == "sess-123"
        assert hit.mode == "investigate"

        # TTL refreshes on subsequent put
        await redis.expire(key, 60)
        await store.put(
            "evt-u1",
            "developer",
            "sess-456",
            mode="execute",
            team_id="team-alpha",
            workspace_scope="team",
        )
        assert await redis.ttl(key) > 86000
        hit2 = await store.get("evt-u1", "developer", team_id="team-alpha", workspace_scope="team")
        assert hit2 is not None and hit2.session_id == "sess-456" and hit2.mode == "execute"

        # Missing session returns None
        assert await store.get("evt-missing", "developer", team_id="team-alpha", workspace_scope="team") is None

        # clear() deletes single agent session and leaves nothing stale
        await store.clear("evt-u1", "developer")
        assert await redis.exists(key) == 0
        assert await store.get("evt-u1", "developer", team_id="team-alpha", workspace_scope="team") is None

        # clear_event() removes all indexed agent sessions + index for the event
        await store.put("evt-u2", "developer", "sess-d", mode="execute", team_id=None, workspace_scope="global")
        await store.put("evt-u2", "architect", "sess-a", mode="plan", team_id=None, workspace_scope="global")
        await store.clear_event("evt-u2")
        assert await redis.exists("darwin:agent_session:evt-u2:developer") == 0
        assert await redis.exists("darwin:agent_session:evt-u2:architect") == 0
        assert await redis.exists("darwin:agent_session_idx:evt-u2") == 0

    @pytest.mark.asyncio
    async def test_s07_store_get_distinguishes_missing_or_mismatch_from_redis_unavailable(self) -> None:
        _, redis = _make_fakeredis_bb()
        store = _make_store(redis)
        await store.put("evt-u3", "developer", "sess-ok", mode="investigate", team_id="team-a", workspace_scope="team")

        # Missing and mismatch both return None (no exception)
        assert await store.get("evt-none", "developer", team_id="team-a", workspace_scope="team") is None
        assert await store.get("evt-u3", "developer", team_id="team-b", workspace_scope="team") is None

        # Redis failure propagates RedisError so callers can fail-open (dispatch) or fail-closed (wake)
        failing_redis = MagicMock()
        failing_redis.hgetall = AsyncMock(side_effect=RedisError("redis connection lost"))
        down_store = _make_store(failing_redis)
        with pytest.raises(RedisError):
            await down_store.get("evt-u3", "developer", team_id="team-a", workspace_scope="team")


class TestDurableSessionRestartAndTenancy:
    """T15, T16, T17, queue force-close, and Brain in-memory dict removal."""

    @pytest.mark.asyncio
    async def test_t15_active_session_survives_brain_restart_and_resumes(self) -> None:
        """T15: Given an active agent session, when Brain restarts, then next task resumes that session_id."""
        bb, redis = _make_fakeredis_bb()
        await persist_event(bb, eid="evt-t15", team_id="team-alpha", workspace_scope="team")

        agent1 = _RecordingAgent(result="phase 1 done", session_id="sess-persist-1")
        brain1 = _make_brain(bb, agents={"developer": agent1})
        await dispatch_agent_task(brain1, eid="evt-t15", agent_name="developer", mode="investigate")
        assert agent1.calls[0]["session_id"] is None

        # Simulate Brain restart: brand new Brain instance sharing only Redis
        agent2 = _RecordingAgent(result="phase 2 done", session_id="sess-persist-1")
        brain2 = _make_brain(bb, agents={"developer": agent2})
        await dispatch_agent_task(brain2, eid="evt-t15", agent_name="developer", mode="investigate")
        assert agent2.calls[0]["session_id"] == "sess-persist-1"

        # send_to_agent also resumes across Brain restart
        followup_res = await brain2.send_to_agent("evt-t15", "developer", "check status")
        assert followup_res == "followup:sess-persist-1"
        assert agent2.followups[0]["session_id"] == "sess-persist-1"

        # Mode switch clears/skips incompatible session resume (thinking-block safety preserved)
        agent3 = _RecordingAgent(result="exec done", session_id="sess-exec-2")
        brain3 = _make_brain(bb, agents={"developer": agent3})
        await dispatch_agent_task(brain3, eid="evt-t15", agent_name="developer", mode="execute")
        assert agent3.calls[0]["session_id"] is None
        stored = await _make_store(redis).get("evt-t15", "developer", team_id="team-alpha", workspace_scope="team")
        assert stored is not None and stored.session_id == "sess-exec-2" and stored.mode == "execute"

    @pytest.mark.asyncio
    async def test_t16_dispatch_degrades_to_fresh_session_when_redis_unavailable(self) -> None:
        """T16: Given Redis is unavailable, when dispatching, then a fresh session is used and dispatch proceeds."""
        bb, _ = _make_fakeredis_bb()
        evt = await persist_event(bb, eid="evt-t16", team_id="team-alpha", workspace_scope="team")

        # Keep event read/turn writes working via stub blackboard while Redis session ops raise RedisError
        degraded_bb = AsyncMock()
        degraded_bb.get_event = AsyncMock(return_value=evt)
        degraded_bb.get_service = AsyncMock(return_value=None)
        degraded_bb.mark_turn_status = AsyncMock()
        degraded_bb.append_turn = AsyncMock(return_value=2)
        degraded_bb.stamp_event = AsyncMock()
        degraded_bb.record_event = AsyncMock()
        degraded_bb.redis = MagicMock()
        degraded_bb.redis.hgetall = AsyncMock(side_effect=RedisError("redis unavailable"))
        degraded_bb.redis.hset = AsyncMock(side_effect=RedisError("redis unavailable"))
        degraded_bb.redis.expire = AsyncMock(side_effect=RedisError("redis unavailable"))
        degraded_bb.redis.sadd = AsyncMock(side_effect=RedisError("redis unavailable"))
        degraded_bb.redis.delete = AsyncMock(side_effect=RedisError("redis unavailable"))
        degraded_bb.redis.smembers = AsyncMock(side_effect=RedisError("redis unavailable"))
        pipe = MagicMock()
        pipe.hset = MagicMock(return_value=pipe)
        pipe.expire = MagicMock(return_value=pipe)
        pipe.sadd = MagicMock(return_value=pipe)
        pipe.delete = MagicMock(return_value=pipe)
        pipe.srem = MagicMock(return_value=pipe)
        pipe.execute = AsyncMock(side_effect=RedisError("redis unavailable"))
        degraded_bb.redis.pipeline = MagicMock(return_value=pipe)

        agent = _RecordingAgent(result="completed without redis", session_id="sess-fresh")
        brain = _make_brain(degraded_bb, agents={"developer": agent})
        await dispatch_agent_task(brain, eid="evt-t16", agent_name="developer", mode="investigate")

        assert len(agent.calls) == 1
        assert agent.calls[0]["session_id"] is None
        degraded_bb.redis.hgetall.assert_awaited()
        degraded_bb.append_turn.assert_awaited()
        written_turn = degraded_bb.append_turn.call_args.args[1]
        assert written_turn.action == "execute"
        assert "completed without redis" in (written_turn.result or "")

    @pytest.mark.asyncio
    async def test_t17_stale_session_not_reused_when_event_tenant_changes(self) -> None:
        """T17: Given an event whose team_id or workspace_scope changed, stale session is NOT reused."""
        bb, redis = _make_fakeredis_bb()
        store = _make_store(redis)

        # Unit check on team_id and workspace_scope mismatches
        await store.put("evt-t17-unit", "developer", "sess-old", mode="investigate", team_id="team-alpha", workspace_scope="team")
        assert await store.get("evt-t17-unit", "developer", team_id="team-beta", workspace_scope="team") is None
        assert await store.get("evt-t17-unit", "developer", team_id="team-alpha", workspace_scope="private") is None
        assert await store.get("evt-t17-unit", "developer", team_id=None, workspace_scope="global") is None

        # Brain end-to-end check after event re-tenanting
        await persist_event(bb, eid="evt-t17-brain", team_id="team-alpha", workspace_scope="team")
        agent1 = _RecordingAgent(result="first ok", session_id="sess-alpha-only")
        brain1 = _make_brain(bb, agents={"developer": agent1})
        await dispatch_agent_task(brain1, eid="evt-t17-brain", agent_name="developer", mode="investigate")

        # Mutate event's tenant binding in Blackboard
        await persist_event(bb, eid="evt-t17-brain", team_id="team-beta", workspace_scope="team")

        agent2 = _RecordingAgent(result="second ok", session_id="sess-beta-fresh")
        brain2 = _make_brain(bb, agents={"developer": agent2})
        assert await brain2.send_to_agent("evt-t17-brain", "developer", "ping") == "No active session"

        await dispatch_agent_task(brain2, eid="evt-t17-brain", agent_name="developer", mode="investigate")
        assert agent2.calls[0]["session_id"] is None

    @pytest.mark.asyncio
    async def test_s07_queue_force_close_clears_durable_sessions_when_cancel_returns_false(self) -> None:
        """Force-close clears durable Redis sessions even post-Brain-restart when cancel_active_task returns False."""
        from src.routes.queue import CloseRequest, close_event_by_user

        bb, redis = _make_fakeredis_bb()
        await persist_event(bb, eid="evt-fc-1", team_id="team-alpha", workspace_scope="team")
        store = _make_store(redis)
        await store.put("evt-fc-1", "developer", "sess-orphan", mode="investigate", team_id="team-alpha", workspace_scope="team")
        await store.put("evt-fc-1", "architect", "sess-orphan-arch", mode="plan", team_id="team-alpha", workspace_scope="team")

        restarted_brain = _make_brain(bb)
        cancel_spy = AsyncMock(wraps=restarted_brain.cancel_active_task)
        restarted_brain.cancel_active_task = cancel_spy  # type: ignore[method-assign]

        principal = PrincipalContext(resolution="stateless", is_platform_admin=True)
        with (
            patch("src.routes.queue.get_brain", AsyncMock(return_value=restarted_brain)),
            patch("src.auth.is_auth_enabled", return_value=False),
        ):
            resp = await close_event_by_user(
                event_id="evt-fc-1",
                body=CloseRequest(reason="user force-closed"),
                request=None,
                blackboard=bb,
                principal=principal,
            )

        assert resp == {"status": "closed", "event_id": "evt-fc-1"}
        cancel_spy.assert_awaited_once()
        assert await store.get("evt-fc-1", "developer", team_id="team-alpha", workspace_scope="team") is None
        assert await store.get("evt-fc-1", "architect", team_id="team-alpha", workspace_scope="team") is None
        assert await redis.exists("darwin:agent_session_idx:evt-fc-1") == 0

    @pytest.mark.asyncio
    async def test_s07_brain_has_no_in_memory_session_dicts_and_clears_on_error_poison_cancel_close(self) -> None:
        """brain.py removes _agent_sessions/_agent_session_modes, makes _clear_agent_session async, and clears Redis."""
        from src.agents.brain import Brain

        assert inspect.iscoroutinefunction(Brain._clear_agent_session)

        brain_src = (REPO_ROOT / "src" / "agents" / "brain.py").read_text()
        tree = ast.parse(brain_src)
        attr_names = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        assert "_agent_sessions" not in attr_names
        assert "_agent_session_modes" not in attr_names

        bb, redis = _make_fakeredis_bb()
        store = _make_store(redis)
        await persist_event(bb, eid="evt-clr", team_id="team-alpha", workspace_scope="team")
        brain = _make_brain(bb)
        assert not hasattr(brain, "_agent_sessions")
        assert not hasattr(brain, "_agent_session_modes")

        # 1. Poisoned invalid deliverable clears durable session
        await store.put("evt-clr", "developer", "sess-p", mode="execute", team_id="team-alpha", workspace_scope="team")
        from src.agents.pod_poison import DispatchMeta
        with patch.object(brain, "_defer_event_safely", AsyncMock(return_value=True)):
            await brain._handle_poisoned_result("evt-clr", "developer", "Error: poisoned", DispatchMeta(), parallel=True)
        assert await store.get("evt-clr", "developer", team_id="team-alpha", workspace_scope="team") is None

        # 2. Agent error result clears durable session
        await store.put("evt-clr", "developer", "sess-e", mode="investigate", team_id="team-alpha", workspace_scope="team")
        err_agent = _RecordingAgent(result="Error: CLI crashed", session_id="sess-e-new")
        brain.agents = {"developer": err_agent}
        await dispatch_agent_task(brain, eid="evt-clr", agent_name="developer", mode="investigate")
        assert await store.get("evt-clr", "developer", team_id="team-alpha", workspace_scope="team") is None

        # 3. _close_and_broadcast clears event sessions
        await store.put("evt-clr", "developer", "sess-c", mode="investigate", team_id="team-alpha", workspace_scope="team")
        await brain._close_and_broadcast("evt-clr", "done")
        assert await store.get("evt-clr", "developer", team_id="team-alpha", workspace_scope="team") is None

        # 4. cancel_active_task (with live task) clears event sessions
        await persist_event(bb, eid="evt-can", team_id="team-alpha", workspace_scope="team")
        await store.put("evt-can", "developer", "sess-k", mode="investigate", team_id="team-alpha", workspace_scope="team")
        blocker = asyncio.create_task(asyncio.sleep(10))
        brain._active_tasks["evt-can"] = blocker
        cancelled = await brain.cancel_active_task("evt-can", "stop")
        assert cancelled is True
        assert await store.get("evt-can", "developer", team_id="team-alpha", workspace_scope="team") is None

    @pytest.mark.asyncio
    async def test_h6_legacy_event_stores_and_validates_session_using_infer_tenant_stamp(self) -> None:
        """H-6: Legacy interactive event (workspace_scope=None, created_by_email=None) binds session to private:__legacy_unowned__, not global."""
        bb, redis = _make_fakeredis_bb()
        try:
            await persist_event(
                bb,
                eid="evt-h6-legacy",
                source="chat",
                workspace_scope=None,
                team_id=None,
                created_by_email=None,
                workspace_id=None,
            )

            agent1 = _RecordingAgent(result="legacy ok", session_id="sess-legacy-1")
            brain1 = _make_brain(bb, agents={"developer": agent1})
            await dispatch_agent_task(brain1, eid="evt-h6-legacy", agent_name="developer", mode="investigate")

            raw_hash = await redis.hgetall("darwin:agent_session:evt-h6-legacy:developer")
            assert raw_hash.get("session_id") == "sess-legacy-1"
            assert raw_hash.get("workspace_scope") == "private", (
                f"Expected legacy interactive event session workspace_scope='private', got {raw_hash.get('workspace_scope')!r}"
            )
            assert raw_hash.get("team_id", "") == ""

            # Same legacy event resumes across Brain restart
            agent_same = _RecordingAgent(result="legacy resume", session_id="sess-legacy-1")
            brain_same = _make_brain(bb, agents={"developer": agent_same})
            await dispatch_agent_task(brain_same, eid="evt-h6-legacy", agent_name="developer", mode="investigate")
            assert agent_same.calls[0]["session_id"] == "sess-legacy-1"

            # Re-tenanting to explicit global MUST invalidate the private:__legacy_unowned__ session
            await persist_event(
                bb,
                eid="evt-h6-legacy",
                source="chat",
                workspace_scope="global",
                team_id=None,
                created_by_email=None,
                workspace_id="global",
            )
            agent_global = _RecordingAgent(result="global ok", session_id="sess-global-new")
            brain_global = _make_brain(bb, agents={"developer": agent_global})
            assert await brain_global.send_to_agent("evt-h6-legacy", "developer", "ping") == "No active session"
            await dispatch_agent_task(brain_global, eid="evt-h6-legacy", agent_name="developer", mode="investigate")
            assert agent_global.calls[0]["session_id"] is None
        finally:
            await redis.aclose()

    @pytest.mark.asyncio
    async def test_h6_private_event_created_by_email_change_invalidates_session(self) -> None:
        """H-6: Re-tenanting a private event's created_by_email invalidates the prior owner's session."""
        bb, redis = _make_fakeredis_bb()
        try:
            await persist_event(
                bb,
                eid="evt-h6-priv",
                source="chat",
                workspace_scope="private",
                team_id=None,
                created_by_email="alice@redhat.com",
            )
            agent1 = _RecordingAgent(result="alice ok", session_id="sess-alice-1")
            brain1 = _make_brain(bb, agents={"developer": agent1})
            await dispatch_agent_task(brain1, eid="evt-h6-priv", agent_name="developer", mode="investigate")

            # Re-tenant same event to a different private owner
            await persist_event(
                bb,
                eid="evt-h6-priv",
                source="chat",
                workspace_scope="private",
                team_id=None,
                created_by_email="bob@redhat.com",
            )
            agent2 = _RecordingAgent(result="bob ok", session_id="sess-bob-1")
            brain2 = _make_brain(bb, agents={"developer": agent2})
            assert await brain2.send_to_agent("evt-h6-priv", "developer", "ping") == "No active session"
            await dispatch_agent_task(brain2, eid="evt-h6-priv", agent_name="developer", mode="investigate")
            assert agent2.calls[0]["session_id"] is None
        finally:
            await redis.aclose()
