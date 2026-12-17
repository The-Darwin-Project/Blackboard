# BlackBoard/tests/test_archive_worker_and_sweeper.py
# @ai-rules:
# 1. [Pattern]: Plan step-4 (VMER-2983) 4-layer ATDD -- T-1/T-2/T-7 worker side + L1: allow-oom Lua (CAS/claim/
#    quarantine/relief), error taxonomy, bounded Redis pool, bool archive_event, consumer drain, backfill sweeper.
# 2. [Constraint]: Lua runs on LuaCompatFakeRedis (header stripped + sha1hex injected -- harness only); assert side
#    effects, never script return codes.
# 3. [Gotcha]: Import isolation is proven in a fresh subprocess; in-process sys.modules is polluted by other tests.
from __future__ import annotations

import json
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.archive_dsl import (
    REPO_ROOT, FakeColdRepo, make_blackboard, make_event, make_lua_redis, seed_event, sha1_of, sut,
)

EV, RPT = "darwin:event:{}", "darwin:report:{}"
QUEUE, PENDING, INFLIGHT = "darwin:archive:queue", "darwin:archive:pending", "darwin:archive:inflight"
DEAD, ATTEMPTS, CLOSED = "darwin:archive:dead", "darwin:archive:attempts", "darwin:event:closed"
WEEK = 7 * 86400


@pytest.fixture
async def redis():
    return await make_lua_redis()


class TestArchiveLuaScripts:
    """Given the archive Lua library, When scripts run, Then fail-closed TTL/claim/quarantine/relief side effects hold."""

    def test_all_scripts_carry_centralized_allow_oom_header(self):
        lua = sut("src.state.archive_lua")
        assert lua.ALLOW_OOM_HEADER == "#!lua flags=allow-oom\n"
        for name in ("CAS_TTL_SCRIPT", "CLAIM_SCRIPT", "QUARANTINE_SCRIPT", "RELIEF_SCRIPT"):
            assert getattr(lua, name).startswith(lua.ALLOW_OOM_HEADER), name

    async def _cas(self, redis, event_id: str, expected_sha: str):
        lua = sut("src.state.archive_lua")
        keys = [EV.format(event_id), RPT.format(event_id), INFLIGHT, ATTEMPTS]
        await redis.eval(lua.CAS_TTL_SCRIPT, 4, *keys, expected_sha, WEEK, event_id)

    async def test_cas_hit_sets_ttls_lrems_and_clears_attempts(self, redis):
        raw = await seed_event(redis, "evt-cas00001", doc_version=2)
        await redis.set(RPT.format("evt-cas00001"), "# report")
        await redis.lpush(INFLIGHT, "evt-cas00001")
        await redis.hset(ATTEMPTS, "evt-cas00001", 2)
        await self._cas(redis, "evt-cas00001", sha1_of(raw))
        assert 0 < await redis.ttl(EV.format("evt-cas00001")) <= WEEK
        assert 0 < await redis.ttl(RPT.format("evt-cas00001")) <= WEEK
        assert await redis.lrange(INFLIGHT, 0, -1) == []
        assert await redis.hget(ATTEMPTS, "evt-cas00001") is None

    async def test_cas_miss_only_lrems_and_keeps_no_ttl(self, redis):
        await seed_event(redis, "evt-cas00002")
        await redis.lpush(INFLIGHT, "evt-cas00002")
        await redis.hset(ATTEMPTS, "evt-cas00002", 1)
        await self._cas(redis, "evt-cas00002", "0" * 40)
        assert await redis.ttl(EV.format("evt-cas00002")) == -1
        assert await redis.lrange(INFLIGHT, 0, -1) == []
        assert await redis.hget(ATTEMPTS, "evt-cas00002") == "1"

    async def test_cas_nil_key_only_lrems(self, redis):
        await redis.lpush(INFLIGHT, "evt-cas00003")
        await self._cas(redis, "evt-cas00003", "0" * 40)
        assert await redis.lrange(INFLIGHT, 0, -1) == []
        assert await redis.exists(EV.format("evt-cas00003")) == 0

    async def test_quarantine_moves_to_dead_zset_and_unpends(self, redis):
        lua = sut("src.state.archive_lua")
        now = time.time()
        await redis.zadd(PENDING, {"evt-q0000001": now - 5})
        await redis.lpush(INFLIGHT, "evt-q0000001")
        await redis.hset(ATTEMPTS, "evt-q0000001", 5)
        await redis.eval(lua.QUARANTINE_SCRIPT, 4, ATTEMPTS, DEAD, PENDING, INFLIGHT, "evt-q0000001", now)
        assert await redis.zscore(DEAD, "evt-q0000001") is not None
        assert await redis.zscore(PENDING, "evt-q0000001") is None
        assert await redis.lrange(INFLIGHT, 0, -1) == []

    async def test_relief_expires_only_ttl_bearing_non_pending_events(self, redis):
        lua = sut("src.state.archive_lua")
        for eid in ("evt-rel00001", "evt-rel00002", "evt-rel00003"):
            await seed_event(redis, eid)
        await redis.expire(EV.format("evt-rel00001"), WEEK)  # archived warm copy -> relievable
        await redis.expire(EV.format("evt-rel00002"), WEEK)
        await redis.zadd(PENDING, {"evt-rel00002": time.time()})  # pending -> untouched
        for eid in ("evt-rel00001", "evt-rel00002", "evt-rel00003"):  # 003 has no TTL -> untouched
            await redis.eval(lua.RELIEF_SCRIPT, 3, EV.format(eid), RPT.format(eid), PENDING, eid)
        ttl1 = await redis.ttl(EV.format("evt-rel00001"))
        assert ttl1 == -2 or 0 < ttl1 <= 60
        assert await redis.ttl(EV.format("evt-rel00002")) > 60
        assert await redis.ttl(EV.format("evt-rel00003")) == -1


class TestArchiveErrorsAndRedisPool:
    """Given Redis pressure, When errors/pools are classified, Then transient vs OOM is typed and pool is bounded."""

    def test_error_taxonomy_classifies_transient_and_oom(self):
        import redis.exceptions as rx
        errs = sut("src.state.archive_errors")
        assert errs.is_transient(rx.ConnectionError("No connection available."))
        assert errs.is_transient(rx.TimeoutError("Timeout reading from socket"))
        assert errs.is_oom(rx.OutOfMemoryError("OOM command not allowed when used memory > 'maxmemory'."))
        assert not errs.is_oom(rx.ConnectionError("x")) and not errs.is_transient(ValueError("x"))

    async def test_redis_client_uses_blocking_pool_with_max_connections(self):
        from redis.asyncio import BlockingConnectionPool
        from src.state.redis_client import RedisClient
        client = RedisClient(host="localhost", port=6379, max_connections=16)
        with patch.object(RedisClient, "ping", AsyncMock(return_value=True)):
            await client.connect()
        pool = client._client.connection_pool
        assert isinstance(pool, BlockingConnectionPool) and pool.max_connections == 16
        await client.close()

    async def test_vector_store_get_points_can_skip_payload_and_vector(self):
        from src.memory.vector_store import VectorStore
        resp = MagicMock(json=MagicMock(return_value={"result": [{"id": "p1"}]}), raise_for_status=MagicMock())
        http = MagicMock(post=AsyncMock(return_value=resp))
        vs = VectorStore("http://qdrant:6333")
        with patch.object(VectorStore, "_get_client", AsyncMock(return_value=http)):
            await vs.get_points("darwin_events", ["p1"], with_payload=False, with_vector=False)
        body = http.post.await_args.kwargs["json"]
        assert body["with_payload"] is False and body["with_vector"] is False


def _archivist(upsert_side_effect=None):
    from src.agents.archivist import Archivist
    a = Archivist()
    a._initialized = True
    a._vector_store = MagicMock(upsert=AsyncMock(side_effect=upsert_side_effect))
    a._embed = AsyncMock(return_value=[0.1, 0.2])
    a._extract_and_store_graph = AsyncMock()
    resp = SimpleNamespace(usage=None, text="", function_call=SimpleNamespace(args={"symptom": "s"}))
    a._get_claude_adapter = AsyncMock(return_value=MagicMock(generate=AsyncMock(return_value=resp)))
    return a


class TestArchivistBoolContract:
    """Given the worker needs ack semantics, When archive_event runs, Then it returns bool and stamps closed_at."""

    async def test_success_returns_true_and_payload_uses_event_closed_at(self):
        a = _archivist()
        ev = make_event("evt-arc00001", closed_at=1_700_000_000.5)
        with patch("src.agents.llm.record_token_usage"):
            assert await a.archive_event(ev) is True
        assert a._vector_store.upsert.await_args.kwargs["payload"]["closed_at"] == 1_700_000_000.5

    async def test_upsert_failure_returns_false(self):
        a = _archivist(upsert_side_effect=RuntimeError("qdrant down"))
        with patch("src.agents.llm.record_token_usage"):
            assert await a.archive_event(make_event("evt-arc00002", closed_at=1.0)) is False

    async def test_uninitialized_or_no_adapters_returns_false(self):
        a = _archivist()
        a._ensure_initialized = AsyncMock(return_value=False)
        a._initialized = False
        assert await a.archive_event(make_event("evt-arc00003")) is False
        b = _archivist()
        b._get_claude_adapter = AsyncMock(return_value=None)
        b._get_adapter = AsyncMock(return_value=None)
        assert await b.archive_event(make_event("evt-arc00004")) is False

    async def test_enforced_private_skip_is_acked_true_without_upsert(self):
        a = _archivist()
        ev = make_event("evt-arc00005", workspace_scope="private", created_by_email="a@x.io")
        with patch("src.agents.archivist.is_tenancy_enforced", return_value=True):
            assert await a.archive_event(ev) is True
        a._vector_store.upsert.assert_not_awaited()


class TestArchivistImportIsolation:
    """Given the standalone worker, When imported in a fresh interpreter, Then Brain is never loaded."""

    def test_worker_and_archive_modules_do_not_import_brain(self):
        mods = ["src.archivist_worker", "src.agents.archivist", "src.state.archive_consumer",
                "src.state.archive_sweeper", "src.state.archive_lua", "src.state.archive_relief"]
        code = ("import importlib, sys\n"
                f"for m in {mods!r}: importlib.import_module(m)\n"
                "assert 'src.agents.brain' not in sys.modules, 'brain imported'\n")
        proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr[-1500:]


class TestArchiveQueueConsumer:
    """Given a queued closed event, When the worker drains, Then PG commit precedes the CAS 7d TTL (fail-closed)."""

    async def _setup(self, redis, repo):
        raw = await seed_event(redis, "evt-con00001", doc_version=4)
        await redis.zadd(PENDING, {"evt-con00001": time.time()})
        await redis.lpush(QUEUE, "evt-con00001")
        archivist = MagicMock(archive_event=AsyncMock(return_value=True))
        mod = sut("src.state.archive_consumer")
        consumer = mod.ArchiveQueueConsumer(redis=redis, event_repo=repo, report_writer=AsyncMock(), archivist=archivist)
        return raw, consumer, archivist

    async def test_drain_upserts_pg_then_sets_warm_ttl_and_unpends(self, redis):
        repo = FakeColdRepo("ABSENT")
        _, consumer, archivist = await self._setup(redis, repo)
        await consumer.drain_once()
        assert [e.id for e in repo.upserts] == ["evt-con00001"]
        assert await redis.zscore(PENDING, "evt-con00001") is None
        assert await redis.llen(QUEUE) == 0 and await redis.llen(INFLIGHT) == 0
        assert 0 < await redis.ttl(EV.format("evt-con00001")) <= WEEK
        archivist.archive_event.assert_awaited()

    async def test_concurrent_brain_write_during_upsert_keeps_no_ttl(self, redis):
        repo = FakeColdRepo("ABSENT")
        _, consumer, _ = await self._setup(redis, repo)

        async def _racing_upsert(event):
            repo.upserts.append(event)
            await redis.set(EV.format(event.id), json.dumps({**json.loads(event.model_dump_json()), "doc_version": 5}))
            return True

        repo.upsert_event = _racing_upsert
        await consumer.drain_once()
        assert len(repo.upserts) == 1
        assert await redis.ttl(EV.format("evt-con00001")) == -1, "CAS miss must not expire a newer doc"


class TestArchiveBackfillSweeper:
    """Given closed events with no warm TTL (L1), When the sweeper ticks, Then PG-current docs get TTL, stale ones enqueue."""

    async def _sweep(self, redis, repo, *, pending: bool = False):
        await seed_event(redis, "evt-swp00001", doc_version=3)
        await redis.zadd(CLOSED, {"evt-swp00001": time.time() - 3600})
        if pending:
            await redis.zadd(PENDING, {"evt-swp00001": time.time()})
        mod = sut("src.state.archive_sweeper")
        bb = make_blackboard(redis, archivist_worker_external=True)
        sweeper = mod.ArchiveBackfillSweeper(redis=redis, event_repo=repo, blackboard=bb)
        await sweeper.sweep_once()

    async def test_pg_current_doc_version_applies_cas_ttl_without_reenqueue(self, redis):
        await self._sweep(redis, FakeColdRepo("FOUND", make_event("evt-swp00001", doc_version=3), pg_doc_version=3))
        assert 0 < await redis.ttl(EV.format("evt-swp00001")) <= WEEK
        assert await redis.llen(QUEUE) == 0 and await redis.zscore(PENDING, "evt-swp00001") is None

    @pytest.mark.parametrize("repo_status,pg_version", [("ABSENT", None), ("FOUND", 2)])
    async def test_pg_absent_or_older_enqueues_via_coalesce(self, redis, repo_status, pg_version):
        ev = make_event("evt-swp00001", doc_version=pg_version or 0) if repo_status == "FOUND" else None
        await self._sweep(redis, FakeColdRepo(repo_status, ev, pg_doc_version=pg_version))
        assert await redis.lrange(QUEUE, 0, -1) == ["evt-swp00001"]
        assert await redis.zscore(PENDING, "evt-swp00001") is not None
        assert await redis.ttl(EV.format("evt-swp00001")) == -1

    async def test_already_pending_is_skipped(self, redis):
        await self._sweep(redis, FakeColdRepo("ABSENT"), pending=True)
        assert await redis.llen(QUEUE) == 0
        assert await redis.ttl(EV.format("evt-swp00001")) == -1
