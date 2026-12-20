# BlackBoard/tests/test_vmer_3021_structural_refactors.py
# @ai-rules:
# 1. [Pattern]: Farley 4-layer ATDD specs for VMER-3021 (T-1..T-8): Layer 1 Given/When/Then test intent,
#    Layer 2 Vmer3021Dsl domain helpers, Layer 3 FakeRedis/InMemory/ASGI/WS/subprocess drivers, Layer 4 lazy sut().
# 2. [Constraint]: Import unimplemented VMER-3021 modules lazily via sut() inside tests/DSL -- NEVER at top level --
#    so pytest collects every test cleanly and proves RED domain failures before production edits.
# 3. [Gotcha]: Never hardcode home paths or file:// URLs; derive REPO_ROOT from Path(__file__).resolve().parent.parent.
"""4-layer ATDD executable specification for VMER-3021 archive structural refactors (T-1..T-8)."""
from __future__ import annotations

import ast
import asyncio
import json
import subprocess
import sys
import time
import tokenize
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request
from starlette.routing import Mount

from src import auth
from src.models import EventDocument
from tests.archive_dsl import (
    make_blackboard,
    make_event,
    make_event_dict,
    make_lua_redis,
    principal,
    sut,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _walk_route_paths(target) -> list[str]:
    paths: list[str] = []
    for r in getattr(target, "routes", target):
        if isinstance(r, Mount):
            continue
        if hasattr(r, "effective_route_contexts"):
            for ctx in r.effective_route_contexts():
                paths.append(ctx.path)
        elif hasattr(r, "routes"):
            paths.extend(_walk_route_paths(r.routes))
        else:
            path = getattr(r, "path", "")
            if path:
                paths.append(path)
    return paths

EXPECTED_REDIS_HEALTH_KEYS = frozenset({
    "collected_at",
    "used_memory",
    "maxmemory",
    "memory_ratio",
    "memory_pressure",
    "mem_fragmentation_ratio",
    "blocked_clients",
    "rejected_connections",
    "rdb_last_bgsave_status",
    "archive_queue",
    "archive_inflight",
    "archive_pending",
    "archive_dead",
    "archive_deep_retry",
    "worker_status",
})

EXPECTED_NEW_MODULES = (
    "src/state/archive_keys.py",
    "src/state/archive_cold_cache.py",
    "src/state/archive_journal_prefetch.py",
    "src/state/archive_rebuild_cursor.py",
    "src/archivist_loops.py",
    "src/state/archive_binary.py",
    "src/utils/followup_creation.py",
    "src/state/archive_ledger_buffer.py",
    "src/state/archive_repo_pg_helpers.py",
    "src/state/archive_status_codec.py",
)


class _SpyPool:
    """Layer 3: captures SQL args passed to PgEventArchiveRepository.upsert_event."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def acquire(self):
        pool = self

        class _Ctx:
            async def __aenter__(self_inner):
                class _Conn:
                    async def fetchval(self_c, sql, *args):
                        pool.calls.append((sql, args))
                        return "ok"
                return _Conn()

            async def __aexit__(self_inner, *exc):
                return False

        return _Ctx()


class _FakeArchivist:
    """Layer 3: records archived event ids and optionally fails specific ids."""

    def __init__(self, *, fail_ids: set[str] | None = None, on_archive=None) -> None:
        self.fail_ids = fail_ids or set()
        self.on_archive = on_archive
        self.archived: list[str] = []

    async def archive_event(self, event) -> bool:
        self.archived.append(event.id)
        if self.on_archive is not None:
            await self.on_archive(event)
        return event.id not in self.fail_ids


class Vmer3021Dsl:
    """Layer 2: reusable domain operations over Layer 3 test doubles."""

    @staticmethod
    async def make_env(*, available: bool = True, external: bool = True):
        repo_mod = sut("src.state.archive_repo_memory")
        redis = await make_lua_redis()
        repo = repo_mod.InMemoryEventArchiveRepository()
        repo.available = available
        bb = make_blackboard(redis, archivist_worker_external=external, event_archive_repo=repo)
        return redis, repo, bb

    @staticmethod
    async def seed_closed_cold(repo, event_id: str, closed_at: float, **extra) -> EventDocument:
        ev = make_event(event_id, closed_at=closed_at, doc_version=1, **extra)
        await repo.upsert_event(ev)
        return ev

    @staticmethod
    async def seed_closed_hot(redis, event_id: str, closed_at: float, **extra) -> dict:
        doc = make_event_dict(event_id, closed_at=closed_at, doc_version=1, **extra)
        await redis.set(f"darwin:event:{event_id}", json.dumps(doc))
        await redis.zadd("darwin:event:closed", {event_id: closed_at})
        return doc

    @staticmethod
    async def asgi_request(bb, method: str, url: str, *, flow_collector=None, **kw):
        from src import dependencies
        from src.main import app

        orig_bb, orig_brain = dependencies._blackboard, dependencies._brain
        orig_fc = getattr(dependencies, "_flow_collector", None)
        with patch("src.main.lifespan") as lifespan:
            lifespan.return_value.__aenter__ = AsyncMock()
            lifespan.return_value.__aexit__ = AsyncMock()
            dependencies._blackboard, dependencies._brain = bb, None
            if hasattr(dependencies, "_flow_collector") or flow_collector is not None:
                dependencies._flow_collector = flow_collector
            try:
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    return await c.request(method, url, **kw)
            finally:
                dependencies._blackboard, dependencies._brain = orig_bb, orig_brain
                if hasattr(dependencies, "_flow_collector"):
                    dependencies._flow_collector = orig_fc

    @staticmethod
    def assert_no_cramming(rel_path: str) -> None:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        semicolons = [
            tok.start[0]
            for tok in tokenize.generate_tokens(StringIO(text).readline)
            if tok.type == tokenize.OP and tok.string == ";"
        ]
        assert not semicolons, f"{rel_path} contains semicolon cramming on lines {semicolons}"
        tree = ast.parse(text, filename=rel_path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
                raise AssertionError(f"{rel_path}:{node.lineno} assigns lambda (E731)")
            if isinstance(node, (ast.If, ast.For, ast.While, ast.With)):
                for stmt in node.body:
                    if stmt.lineno == node.lineno:
                        raise AssertionError(f"{rel_path}:{node.lineno} single-line compound statement (E701)")


dsl = Vmer3021Dsl()


# --------------------------------------------------------------------------- T-1: Keyspace & Uninit
class TestT1KeyspaceAndUninitState:
    """Given uninitialized or freshly constructed state stores, When key names and cold-tier
    lookups run, Then canonical keys resolve cleanly without initialization side-effects."""

    def test_archive_keys_and_lua_single_source_of_truth(self):
        keys = sut("src.state.archive_keys")
        lua = sut("src.state.archive_lua")
        deep = sut("src.state.archive_deep_retry")
        from src.state.blackboard import BlackboardState as BB

        assert keys.ARCHIVE_QUEUE == "darwin:archive:queue"
        assert keys.ARCHIVE_PENDING == "darwin:archive:pending"
        assert keys.ARCHIVE_INFLIGHT == "darwin:archive:inflight"
        assert keys.ARCHIVE_DEAD == "darwin:archive:dead"
        assert keys.ARCHIVE_ATTEMPTS == "darwin:archive:attempts"
        assert keys.ARCHIVE_DEEP_RETRY == "darwin:archive:deep_retry"
        assert keys.ARCHIVE_REBUILD_FLAG == "darwin:archive:rebuild"
        assert keys.ARCHIVE_REBUILD_CURSOR == "darwin:archive:rebuild_cursor"
        assert keys.DEEP_ATTEMPTS == "darwin:archive:deep_attempts"
        assert keys.WORKER_STATUS_KEY == "darwin:archive:worker_status"
        assert keys.OBS_NAMES_SUFFIX == ":obs:_names"
        assert len(keys.ARCHIVE_GAUGE_KEYS) == 5
        assert {name for name, _, _ in keys.ARCHIVE_GAUGE_KEYS} == {
            "archive_queue", "archive_inflight", "archive_pending", "archive_dead", "archive_deep_retry",
        }
        assert deep.DEEP_ATTEMPTS == keys.DEEP_ATTEMPTS
        assert hasattr(lua, "LUA_COALESCE_ARCHIVE")
        assert lua.LUA_COALESCE_ARCHIVE.startswith(lua.ALLOW_OOM_HEADER)
        assert not hasattr(BB, "PROPOSALS_MAX")
        for attr in ("ARCHIVE_QUEUE", "ARCHIVE_PENDING", "ARCHIVE_INFLIGHT", "ARCHIVE_DEAD",
                     "ARCHIVE_ATTEMPTS", "ARCHIVE_DEEP_RETRY", "ARCHIVE_REBUILD_FLAG", "OBS_NAMES_SUFFIX"):
            assert getattr(BB, attr) == getattr(keys, attr)

    @pytest.mark.asyncio
    async def test_uninitialized_blackboard_cold_lookup_has_no_init_side_effects(self, monkeypatch):
        from src.state.archive_models import ColdLookupStatus
        from src.state.blackboard import BlackboardState as BB

        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        bb = BB.__new__(BB)
        bb.redis = await make_lua_redis()
        assert bb.archive_worker_external is False
        assert bb.cold_events_enabled() is False
        assert (await bb.get_event_lookup("evt-uninit1")).status == ColdLookupStatus.ABSENT


# --------------------------------------------------------------------------- T-2: Public Facade
class TestT2PublicFacadeAndPortMethods:
    """Given route handlers and background workers calling archive operations, When they enqueue,
    fetch observation keys, list closed items, or request rebuilds, Then only public port
    operations are invoked with identical outcomes."""

    @pytest.mark.asyncio
    async def test_archive_worker_external_is_strict_bool(self):
        redis = await make_lua_redis()
        assert make_blackboard(redis, archivist_worker_external=False).archive_worker_external is False
        assert make_blackboard(redis, archivist_worker_external=True).archive_worker_external is True
        bb = make_blackboard(redis)
        bb._archivist_worker_external = MagicMock()
        assert bb.archive_worker_external is False

    @pytest.mark.asyncio
    async def test_cold_events_enabled_and_enqueue_archive_public_facade(self, monkeypatch):
        from src.state.blackboard import BlackboardState as BB

        redis, _, bb = await dsl.make_env(external=True)
        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        assert bb.cold_events_enabled() is True
        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "false")
        assert bb.cold_events_enabled() is False

        await bb.enqueue_archive("evt-enq1")
        assert await redis.zscore(BB.ARCHIVE_PENDING, "evt-enq1") is not None
        assert "evt-enq1" in await redis.lrange(BB.ARCHIVE_QUEUE, 0, -1)

        bare = BB.__new__(BB)
        bare.redis = redis
        await bare.enqueue_archive("evt-noop1")

    @pytest.mark.asyncio
    async def test_obs_keys_for_event_validates_id_and_preserves_alias(self):
        from src.state.blackboard import BlackboardState as BB

        redis, _, bb = await dsl.make_env()
        bb.redis = MagicMock(smembers=AsyncMock(return_value={"obs-a"}))
        assert await bb.obs_keys_for_event("../bad:key") == {}
        assert await bb.obs_keys_for_event("bad id") == {}
        bb.redis.smembers.assert_not_awaited()
        assert await bb.obs_keys_for_event("evt-valid1") == {
            "obs-a": f"{bb.OBS_KEY_PREFIX}evt-valid1{bb.OBS_KEY_INFIX}obs-a",
        }
        assert bb._obs_keys_for_event.__func__ is BB.obs_keys_for_event

    @pytest.mark.asyncio
    async def test_list_closed_summaries_uses_bulk_read_scope(self, monkeypatch):
        from src.state.archive_breaker import in_bulk_read

        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        _, repo, bb = await dsl.make_env()
        seen_bulk: list[bool] = []
        orig = repo.list_closed_summaries

        async def _spy(**kw):
            seen_bulk.append(in_bulk_read())
            return await orig(**kw)

        repo.list_closed_summaries = _spy
        await dsl.seed_closed_cold(repo, "evt-blk1", time.time() - 5)
        rows = await bb.list_closed_summaries(limit=10)
        assert [r["id"] for r in rows] == ["evt-blk1"]
        assert seen_bulk == [True]

    @pytest.mark.asyncio
    async def test_request_deep_memory_rebuild_sets_flag_and_preserves_cursor(self):
        keys = sut("src.state.archive_keys")
        redis, _, bb = await dsl.make_env()
        active_cursor = json.dumps([1234.5, "evt-cur1"])
        await redis.set(keys.ARCHIVE_REBUILD_CURSOR, active_cursor)
        await bb.request_deep_memory_rebuild()
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) is not None
        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) == active_cursor


# --------------------------------------------------------------------------- T-3: Rebuild Loop
class TestT3DedicatedRebuildLoopAndCursor:
    """Given an interrupted, gracefully stopped, or temporarily unavailable deep-memory rebuild,
    When another request arrives, an item fails archival, or the dedicated rebuild loop resumes,
    Then it backs off, pauses cleanly on shutdown, queues failed items, keeps checkpoints, never
    touches consumer/sweeper health files, and never delays sweeper maintenance."""

    @pytest.mark.asyncio
    async def test_cursor_persisted_per_page_and_cleared_at_eof(self, monkeypatch):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        monkeypatch.setattr(rebuild_mod, "PAGE", 2)
        redis, repo, _ = await dsl.make_env()
        for i in range(3):
            await dsl.seed_closed_cold(repo, f"evt-rb{i}", 1000.0 + i)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        cursors_seen: list[str | None] = []

        async def _observe(_ev):
            cursors_seen.append(await redis.get(keys.ARCHIVE_REBUILD_CURSOR))

        arch = _FakeArchivist(on_archive=_observe)
        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=arch, pace_s=0.0)
        count = await rebuilder.rebuild_if_requested()
        assert count == 3
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) is None
        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) is None
        assert any(c is not None for c in cursors_seen)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_cursor", [
        "not-json", "[123]", '["NaN", "bad id"]', '["inf", "evt-1"]',
        '[NaN, "evt-1"]', '[Infinity, "evt-1"]', '[true, "evt-1"]',
        "[1.0, " + " " * 250 + '"evt-1"]'
    ])
    async def test_corrupt_cursor_logs_warning_and_resets_to_none(self, caplog, bad_cursor):
        cursor_mod = sut("src.state.archive_rebuild_cursor")
        with caplog.at_level("WARNING"):
            loaded = cursor_mod.parse_cursor(bad_cursor)
        assert loaded is None
        assert caplog.records

    @pytest.mark.asyncio
    async def test_unavailable_pauses_without_advancing_and_backs_off(self):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        cursor_mod = sut("src.state.archive_rebuild_cursor")
        from src.state.archive_models import UNAVAILABLE_RESULT, ArchiveUnavailableError

        redis, repo, _ = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-u1", 500.0)
        await dsl.seed_closed_cold(repo, "evt-u2", 400.0)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        initial_cursor = json.dumps([900.0, "evt-start"])
        await redis.set(keys.ARCHIVE_REBUILD_CURSOR, initial_cursor)

        orig_get = repo.get_event

        async def _flaky(eid):
            if eid == "evt-u1":
                return UNAVAILABLE_RESULT
            return await orig_get(eid)

        repo.get_event = _flaky
        arch = _FakeArchivist()
        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=arch, pace_s=0.0)
        
        delays = []
        for _ in range(6):
            await rebuilder.rebuild_if_requested()
            delays.append(rebuilder.next_delay_s)
        assert delays == [30.0, 60.0, 120.0, 240.0, 300.0, 300.0]

        assert await redis.zrange(keys.ARCHIVE_DEEP_RETRY, 0, -1) == []
        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) == initial_cursor
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) == "1"
        assert "evt-u2" not in arch.archived

        repo.get_event = orig_get
        await rebuilder.rebuild_if_requested()
        assert rebuilder.next_delay_s == 0.0

    @pytest.mark.asyncio
    async def test_rebuild_resets_delay_even_if_stopped(self):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        redis, repo, _ = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-ok", 500.0)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        initial_cursor = json.dumps([900.0, "evt-start"])
        await redis.set(keys.ARCHIVE_REBUILD_CURSOR, initial_cursor)

        arch = _FakeArchivist()
        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=arch, pace_s=0.0)
        rebuilder.next_delay_s = 30.0

        stop_evt = asyncio.Event()
        orig = repo.list_closed_summaries
        call_count = 0
        async def _mock_list(*a, **kw):
            nonlocal call_count
            res = await orig(*a, **kw)
            call_count += 1
            if call_count >= 2:
                stop_evt.set()
            return res
        repo.list_closed_summaries = _mock_list

        await rebuilder.rebuild_if_requested(stop=stop_evt)
        assert rebuilder.next_delay_s == 0.0
        
        # Restore for outage test:
        await redis.set(keys.ARCHIVE_REBUILD_CURSOR, initial_cursor)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")

        # list_closed_summaries outage also leaves flag and cursor intact
        from src.state.archive_models import ArchiveUnavailableError
        async def _down(**_kw):
            raise ArchiveUnavailableError("pg down")

        repo.list_closed_summaries = _down
        await rebuilder.rebuild_if_requested()
        assert await redis.zrange(keys.ARCHIVE_DEEP_RETRY, 0, -1) == []
        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) == initial_cursor
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) == "1"

    @pytest.mark.asyncio
    async def test_cooperative_sigterm_stop_preserves_cursor_and_flag(self, monkeypatch):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        monkeypatch.setattr(rebuild_mod, "PAGE", 1)
        redis, repo, _ = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-s1", 500.0)
        await dsl.seed_closed_cold(repo, "evt-s2", 400.0)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        stop = asyncio.Event()

        async def _stop_on_first(_ev):
            stop.set()

        arch = _FakeArchivist(on_archive=_stop_on_first)
        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=arch, pace_s=5.0)
        await asyncio.wait_for(rebuilder.rebuild_if_requested(stop=stop), timeout=1.0)
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) == "1"
        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) is not None
        assert len(arch.archived) == 1

    @pytest.mark.asyncio
    async def test_per_item_failure_and_corrupt_enqueue_deep_retry_absent_skipped(self):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        from src.state.archive_models import ABSENT_RESULT, ArchiveCorruptError

        redis, repo, _ = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-ok", 500.0)
        await dsl.seed_closed_cold(repo, "evt-fail", 400.0)
        await dsl.seed_closed_cold(repo, "evt-corrupt", 300.0)
        await dsl.seed_closed_cold(repo, "evt-absent", 200.0)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        orig_get = repo.get_event

        async def _get(eid):
            if eid == "evt-corrupt":
                raise ArchiveCorruptError("corrupt")
            if eid == "evt-absent":
                return ABSENT_RESULT
            return await orig_get(eid)

        repo.get_event = _get
        arch = _FakeArchivist(fail_ids={"evt-fail"})
        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=arch, pace_s=0.0)
        archived = await rebuilder.rebuild_if_requested()
        assert archived == 1
        assert await redis.zscore(keys.ARCHIVE_DEEP_RETRY, "evt-fail") is not None
        assert await redis.zscore(keys.ARCHIVE_DEEP_RETRY, "evt-corrupt") is not None
        assert await redis.zscore(keys.ARCHIVE_DEEP_RETRY, "evt-absent") is None
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) is None
        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) is None

    @pytest.mark.asyncio
    async def test_rebuild_loop_never_touches_health_files_and_worker_wrapper_honors_monkeypatch(
        self, tmp_path, monkeypatch,
    ):
        loops = sut("src.archivist_loops")
        worker = sut("src.archivist_worker")
        sweeper_mod = sut("src.state.archive_sweeper")
        health = tmp_path / "healthy"
        sweep_health = tmp_path / "sweep_healthy"
        monkeypatch.setattr(worker, "HEALTH_FILE", str(health))
        monkeypatch.setattr(worker, "SWEEP_HEALTH_FILE", str(sweep_health))

        stop = asyncio.Event()

        async def _step():
            stop.set()

        await loops.run_loop(stop, _step, "rebuild", interval_s=0.0, health_file=str(tmp_path / "rebuild_health"), touch_liveness=False)
        assert not (tmp_path / "rebuild_health").exists()
        assert not health.exists() and not sweep_health.exists()

        stop2 = asyncio.Event()

        async def _step2():
            stop2.set()

        await worker._loop(stop2, _step2, "consumer", interval_s=0.0, healthy=lambda: True)
        assert health.exists()

        redis, repo, bb = await dsl.make_env()
        rebuilder = MagicMock(drain_deep_retry=AsyncMock(return_value=0),
                              rebuild_if_requested=AsyncMock(return_value=0))
        sweeper = sweeper_mod.ArchiveBackfillSweeper(
            redis=redis, event_repo=repo, blackboard=bb, rebuilder=rebuilder)
        stats = await sweeper.sweep_once()
        assert "rebuild" not in stats
        rebuilder.rebuild_if_requested.assert_not_awaited()

        import inspect
        from src import archivist_wiring
        assert list(inspect.signature(archivist_wiring.build).parameters) == ["redis", "closers"]
        assert "tuple" in str(inspect.signature(archivist_wiring.build).return_annotation).lower()

    @pytest.mark.asyncio
    async def test_t6_r1_archivist_failure_with_stop_leaves_state_intact(self, monkeypatch):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        monkeypatch.setattr(rebuild_mod, "PAGE", 2)
        redis, repo, _ = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-r1", 500.0)
        await dsl.seed_closed_cold(repo, "evt-r2", 400.0)
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        initial_cursor = json.dumps([900.0, "evt-start"])
        await redis.set(keys.ARCHIVE_REBUILD_CURSOR, initial_cursor)

        stop = asyncio.Event()

        class _FailAndStopArchivist:
            async def archive_event(self, event) -> bool:
                if event.id == "evt-r1":
                    stop.set()
                return False

        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=_FailAndStopArchivist(), pace_s=0.0)
        await rebuilder.rebuild_if_requested(stop=stop)

        assert await redis.get(keys.ARCHIVE_REBUILD_CURSOR) == initial_cursor
        assert await redis.get(keys.ARCHIVE_REBUILD_FLAG) == "1"
        assert await redis.zrange(keys.ARCHIVE_DEEP_RETRY, 0, -1) == []

    @pytest.mark.asyncio
    async def test_m2_checkpoint_cursor_and_run_rebuild_page_failures(self, monkeypatch, caplog):
        cursor_mod = sut("src.state.archive_rebuild_cursor")
        redis = MagicMock()
        redis.set = AsyncMock(side_effect=RuntimeError("redis set boom"))
        with caplog.at_level("WARNING"):
            assert await cursor_mod.checkpoint_cursor(redis, 100.0, "evt-1") is False
        assert any("rebuild cursor checkpoint failed" in r.message for r in caplog.records)

        caplog.clear()
        monkeypatch.setattr(cursor_mod, "safe_cold_get", AsyncMock(side_effect=RuntimeError("boom")))
        
        summaries = [{"id": "evt-1", "closed_score": 100.0}]
        
        with caplog.at_level("WARNING"):
            _, _, incomplete = await cursor_mod.run_rebuild_page(
                redis, MagicMock(), MagicMock(), ["evt-1"], asyncio.Semaphore(1), None
            )
            assert incomplete is True
        assert any("rebuild task failed" in r.message for r in caplog.records)

    @pytest.mark.asyncio
    async def test_l8_rebuild_clears_deep_retry_if_already_in_cold_repo(self):
        keys = sut("src.state.archive_keys")
        rebuild_mod = sut("src.state.archive_rebuild")
        redis, repo, _ = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-lr1", 500.0)
        await redis.zadd(keys.ARCHIVE_DEEP_RETRY, {"evt-lr1": 1.0})
        await redis.set(keys.ARCHIVE_REBUILD_FLAG, "1")
        initial_cursor = json.dumps([900.0, "evt-start"])
        await redis.set(keys.ARCHIVE_REBUILD_CURSOR, initial_cursor)

        arch = _FakeArchivist()
        rebuilder = rebuild_mod.ArchiveRebuilder(redis=redis, event_repo=repo, archivist=arch, pace_s=0.0)
        await rebuilder.rebuild_if_requested()

        assert await redis.zscore(keys.ARCHIVE_DEEP_RETRY, "evt-lr1") is None


# --------------------------------------------------------------------------- T-4: Lossless Raw Doc
class TestLedgerReplayBuffer:
    def test_buffer_maintains_maxlen_latest_entries(self):
        buf_mod = sut("src.state.archive_ledger_buffer")
        keys = sut("src.state.archive_keys")
        buf = buf_mod.LedgerReplayBuffer(maxlen=2)
        buf.buffer_deep("e1", 1.0)
        buf.buffer_deep("e2", 2.0)
        buf.buffer_deep("e3", 3.0)
        assert [e[0] for e in buf.deep] == ["e2", "e3"]

        buf.buffer_lrem(keys.ARCHIVE_QUEUE, "e1")
        buf.buffer_lrem(keys.ARCHIVE_QUEUE, "e2")
        buf.buffer_lrem(keys.ARCHIVE_QUEUE, "e3")
        assert [e[1] for e in buf.lrem] == ["e2", "e3"]

    @pytest.mark.asyncio
    async def test_flush_replays_in_order_and_returns_done_count(self):
        buf_mod = sut("src.state.archive_ledger_buffer")
        keys = sut("src.state.archive_keys")
        redis = await make_lua_redis()
        buf = buf_mod.LedgerReplayBuffer(maxlen=2)
        buf.buffer_deep("evt-1", 100.0)
        buf.buffer_lrem(keys.ARCHIVE_QUEUE, "evt-2")

        await redis.lpush(keys.ARCHIVE_QUEUE, "evt-2")
        done = await buf.flush(redis)
        assert done == 2
        assert await redis.zscore(keys.ARCHIVE_DEEP_RETRY, "evt-1") == 100.0
        assert await redis.lrange(keys.ARCHIVE_QUEUE, 0, -1) == []
        assert len(buf.deep) == 0
        assert len(buf.lrem) == 0

    @pytest.mark.asyncio
    @pytest.mark.asyncio
    async def test_flush_stops_on_exception_and_keeps_remaining(self):
        buf_mod = sut("src.state.archive_ledger_buffer")
        keys = sut("src.state.archive_keys")
        buf = buf_mod.LedgerReplayBuffer(maxlen=2)
        buf.buffer_deep("evt-1", 100.0)
        buf.buffer_lrem(keys.ARCHIVE_QUEUE, "evt-2")

        from unittest.mock import AsyncMock
        redis = MagicMock()
        redis.zadd = AsyncMock(side_effect=RuntimeError("boom"))
        redis.lrem = AsyncMock()

        done = await buf.flush(redis)
        assert done == 0
        assert buf.deep[0][0] == "evt-1"
        assert buf.lrem[0][1] == "evt-2"

        redis.zadd.side_effect = None
        redis.lrem.side_effect = RuntimeError("boom")
        done2 = await buf.flush(redis)
        assert done2 == 1
        assert len(buf.deep) == 0
        assert buf.lrem[0][1] == "evt-2"


class TestT4LosslessRawDocRoundTrip:
    """Given corrupt, version-skewed, spoofed, and legacy-repo archived events, When ingestion
    validates, stores, and recalls them, Then corrupt payloads fail, unknown fields survive
    safely, metadata derives from the validated model, and legacy repos remain compatible."""

    def test_decode_event_doc_raises_archive_corrupt_error_on_invalid_structure(self):
        pg_helpers = sut("src.state.archive_repo_pg_helpers")
        models = sut("src.state.archive_models")
        with pytest.raises(models.ArchiveCorruptError):
            pg_helpers.decode_event_doc("evt-bad", {"conversation": 123})

    def test_dedup_turn_images_handles_multiple_attachments(self):
        binary = sut("src.state.archive_binary")
        turn = {
            "image": "data:image/png;base64,match",
            "attachments": [
                {"kind": "image", "data_url": "data:image/png;base64,other"},
                {"kind": "image", "data_url": "data:image/png;base64,match"}
            ]
        }
        doc = {"conversation": [turn]}
        out = binary.dedup_turn_images(doc)
        assert out["conversation"][0]["image"] is None
        assert out["conversation"][0]["image_ref"] == "att:1"

    def test_restore_image_refs_does_not_mutate_input(self):
        binary = sut("src.state.archive_binary")
        turn = {
            "image_ref": "att:0",
            "attachments": [{"kind": "image", "data_url": "data:image/png;base64,match"}]
        }
        doc = {"conversation": [turn]}
        restored = binary.restore_image_refs(doc)
        assert "image" in restored["conversation"][0]
        assert restored["conversation"][0]["image"] == "data:image/png;base64,match"
        assert "image_ref" not in restored["conversation"][0]
        assert "image_ref" in doc["conversation"][0]
        assert "image" not in doc["conversation"][0]

    def test_raw_sha1_accepts_bytes_and_surrogates(self):
        raw_mod = sut("src.state.archive_raw_sha1")
        assert raw_mod.raw_sha1(b"hello") == raw_mod.raw_sha1("hello")
        res = raw_mod.raw_sha1("abc\ud800")
        assert isinstance(res, str)
        assert len(res) == 40

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_score, bad_id", [
        (float("nan"), "evt-1"),
        (float("inf"), "evt-1"),
        (True, "evt-1"),
        (100.0, "bad id"),
    ])
    async def test_checkpoint_cursor_refuses_invalid_values(self, bad_score, bad_id):
        keys = sut("src.state.archive_keys")
        cursor_mod = sut("src.state.archive_rebuild_cursor")
        redis = await make_lua_redis()
        await cursor_mod.checkpoint_cursor(redis, bad_score, bad_id)
        assert await redis.exists(keys.ARCHIVE_REBUILD_CURSOR) == 0

    @pytest.mark.asyncio
    async def test_archive_item_processor_handles_oversized_bytes(self):
        item_mod = sut("src.state.archive_item")
        redis = await make_lua_redis()
        ledger = MagicMock(handle=AsyncMock(return_value=True), quarantine=AsyncMock(), schedule_deep_retry=AsyncMock())
        proc = item_mod.ArchiveItemProcessor(
            redis=redis, event_repo=MagicMock(), report_writer=AsyncMock(), archivist=AsyncMock(), ledger=ledger)
        oversize_payload = ("a" * (item_mod.MAX_RAW_BYTES + 10)).encode("utf-8")
        await redis.set("darwin:event:evt-big-bytes", oversize_payload)
        res = await proc.process("evt-big-bytes", "darwin:archive:inflight", oom=False)
        assert res.outcome == item_mod.FAILED
        assert isinstance(ledger.handle.call_args.args[2], ValueError)

    @pytest.mark.asyncio
    async def test_event_document_stays_strict_and_item_enforces_utf8_bytes_and_json_errors(self, monkeypatch):
        item_mod = sut("src.state.archive_item")
        assert EventDocument.model_config.get("extra", "ignore") == "ignore"
        assert item_mod.MAX_RAW_BYTES == 16 * 1024 * 1024

        redis, repo, _ = await dsl.make_env()
        ledger = MagicMock(handle=AsyncMock(return_value=True), quarantine=AsyncMock(), schedule_deep_retry=AsyncMock())
        proc = item_mod.ArchiveItemProcessor(
            redis=redis, event_repo=repo, report_writer=AsyncMock(), archivist=AsyncMock(), ledger=ledger)

        monkeypatch.setattr(item_mod, "MAX_RAW_BYTES", 200)
        await redis.set("darwin:event:evt-mb", "é" * 101)  # 101 chars <= 200, 202 UTF-8 bytes > 200
        res_big = await proc.process("evt-mb", "darwin:archive:inflight", oom=False)
        assert res_big.outcome == item_mod.FAILED
        assert isinstance(ledger.handle.call_args.args[2], ValueError)

        for eid, bad in (("evt-badj", "{broken"), ("evt-arr", "[]"), ("evt-num", "123")):
            await redis.set(f"darwin:event:{eid}", bad)
            res = await proc.process(eid, "darwin:archive:inflight", oom=False)
            assert res.outcome == item_mod.FAILED
            assert isinstance(ledger.handle.call_args.args[2], ValueError)

        with patch("src.state.archive_item.json.loads", side_effect=RecursionError("deep")):
            await redis.set("darwin:event:evt-rec", "{}")
            res_rec = await proc.process("evt-rec", "darwin:archive:inflight", oom=False)
        assert res_rec.outcome == item_mod.FAILED
        assert isinstance(ledger.handle.call_args.args[2], ValueError)

    @pytest.mark.asyncio
    async def test_unknown_top_and_nested_fields_preserved_and_spoof_defended(self):
        binary = sut("src.state.archive_binary")
        repo_mem = sut("src.state.archive_repo_memory").InMemoryEventArchiveRepository()
        pg_pool = _SpyPool()
        repo_pg = sut("src.state.archive_repo_pg").PgEventArchiveRepository(pg_pool)

        raw_doc = make_event_dict("evt-real1", status="closed", doc_version=5, service="real-svc",
                                  workspace_scope="private", workspace_id="private:a@x",
                                  created_by_email="a@x", future_top="keep-me")
        raw_doc["conversation"] = [
            {"turn": 1, "actor": "user", "action": "message", "thoughts": "hi",
             "future_turn": {"nested": 42},
             "attachments": ["not-a-dict", None, {"kind": "text", "future_att": "yes"}]},
            "non-dict-turn",
        ]
        # Resilient dedup_turn_images
        deduped = binary.dedup_turn_images(raw_doc)
        assert deduped["future_top"] == "keep-me"
        assert deduped["conversation"][0]["future_turn"] == {"nested": 42}
        assert deduped["conversation"][0]["attachments"][2]["future_att"] == "yes"

        # Validated event carries authoritative metadata; raw_doc attempts spoofing.
        valid_ev = make_event("evt-real1", status="closed", doc_version=5, service="real-svc",
                              workspace_scope="private", workspace_id="private:a@x",
                              created_by_email="a@x")
        spoof_raw = dict(raw_doc, id="evt-spoof", doc_version=999, service="spoof-svc",
                         workspace_scope="global", workspace_id="global")

        assert await repo_mem.upsert_event(valid_ev, raw_sha1="sha", raw_doc=spoof_raw) is True
        assert "evt-real1" in repo_mem._docs and "evt-spoof" not in repo_mem._docs
        assert repo_mem._docs["evt-real1"]["future_top"] == "keep-me"
        assert repo_mem._docs["evt-real1"]["conversation"][0]["future_turn"] == {"nested": 42}
        assert await repo_mem.get_doc_version("evt-real1") == 5
        stamps = await repo_mem.get_tenant_stamps(["evt-real1"])
        assert stamps["evt-real1"]["workspace_scope"] == "private"
        assert stamps["evt-real1"]["service"] == "real-svc"
        summaries = await repo_mem.list_closed_summaries(limit=10)
        assert summaries[0]["id"] == "evt-real1" and summaries[0]["service"] == "real-svc"

        assert await repo_pg.upsert_event(valid_ev, raw_sha1="sha", raw_doc=spoof_raw) is True
        _, pg_args = pg_pool.calls[-1]
        assert pg_args[0] == "evt-real1"
        assert pg_args[2] == "real-svc"
        assert pg_args[4] == "private"
        assert pg_args[10] == 5
        assert pg_args[14]["future_top"] == "keep-me"
        assert pg_args[14]["conversation"][0]["future_turn"] == {"nested": 42}

    @pytest.mark.asyncio
    async def test_upsert_with_raw_sha1_supports_legacy_one_arg_repo(self):
        raw_mod = sut("src.state.archive_raw_sha1")
        ev = make_event("evt-leg1", doc_version=1)

        class _StaleRepo:
            def __init__(self):
                self.seen = []

            async def upsert_event(self, event):
                self.seen.append(event.id)
                return True

        repo = _StaleRepo()
        assert await raw_mod.upsert_with_raw_sha1(repo, ev, "abc", raw_doc={"id": "evt-leg1", "x": 1}) is True
        assert repo.seen == ["evt-leg1"]

    def test_c1_sanitize_archive_payload(self):
        mod = sut("src.state.archive_sanitize")
        func = mod.sanitize_archive_payload
        import math
        raw = {"a": float("nan"), "b": [float("inf"), float("-inf"), 1.5, True]}
        sanitized = func(raw)
        assert sanitized == {"a": None, "b": [None, None, 1.5, True]}
        assert math.isnan(raw["a"])
        assert raw["b"][0] == float("inf")


# --------------------------------------------------------------------------- T-5: PG Plan Mode
class TestT5PoolForceCustomPlan:
    """Given repeated filtered cold summary queries, When the archive database pool initializes
    connections, Then server settings instruct custom plan selection while preserving existing
    read-only and timeout protections."""

    def test_pool_server_settings_include_force_custom_plan(self):
        cfg = sut("src.state.archive_pool_config")
        pool_mod = sut("src.state.archive_pool")
        assert cfg.PLAN_CACHE_MODE == "force_custom_plan"
        ro = pool_mod.ArchiveDatabasePool(read_only=True)
        rw = pool_mod.ArchiveDatabasePool(read_only=False)
        assert ro._settings["plan_cache_mode"] == "force_custom_plan"
        assert ro._settings["default_transaction_read_only"] == "on"
        assert "statement_timeout" in ro._settings
        assert rw._settings["plan_cache_mode"] == "force_custom_plan"
        assert "statement_timeout" in rw._settings


# --------------------------------------------------------------------------- T-6: Closed & Flow Redis
class TestT6ClosedListShapeAndFlowRedis:
    """Given closed events across cold and warm tiers and cached health telemetry, When listing
    closed events and querying health telemetry, Then all tiers share one canonical summary shape
    honoring the 24h cutoff, unauthorized callers are rejected, and authorized callers receive
    exact cached metrics with zero live Redis I/O."""

    @pytest.mark.asyncio
    async def test_closed_list_emits_canonical_build_summary_json_across_all_tiers(self, monkeypatch):
        models = sut("src.state.archive_models")
        queue = sut("src.routes.queue")
        now = time.time()

        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        redis, repo, bb = await dsl.make_env()
        await dsl.seed_closed_cold(repo, "evt-c1", now - 200, followup_from="evt-p1",
                                   binary_pruned_at="2026-01-01T00:00:00Z")
        await dsl.seed_closed_hot(redis, "evt-h1", now - 10, followup_from="evt-p0",
                                  binary_pruned_at="2026-01-02T00:00:00Z")
        await dsl.seed_closed_hot(redis, "evt-hold", now - 100_000)

        request = Request({"type": "http", "headers": [], "query_string": b""})
        admin = principal("admin@x", admin=True)
        merged = await queue.list_closed_events(request, limit=10, blackboard=bb, caller=admin)
        assert [r["id"] for r in merged] == ["evt-h1", "evt-c1"]
        expected_keys = set(models.build_summary_json(make_event("evt-x")).keys()) | {"closed_score"}
        for row in merged:
            assert set(row.keys()) == expected_keys
            assert row["followup_from"] is not None
            assert row["binary_pruned_at"] is not None
            assert row["closed_score"] == float(row["closed_at"])

        # Hot fallback parity
        repo.available = False
        fb = await queue.list_closed_events(request, limit=10, blackboard=bb, caller=admin)
        assert [r["id"] for r in fb] == ["evt-h1"]
        assert set(fb[0].keys()) == expected_keys
        assert fb[0]["closed_score"] == float(fb[0]["closed_at"])

    @pytest.mark.asyncio
    async def test_list_closed_tenant_filtering_and_pagination_parity(self, monkeypatch):
        from src.state.archive_tenant_filter import ArchiveTenantFilter
        queue = sut("src.routes.queue")
        now = time.time()
        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        redis, repo, bb = await dsl.make_env()

        # R2-1 verification: use repo._meta / list_closed_summaries with tenant
        c1 = make_event_dict("evt-c1", status="closed", closed_at=now - 200, workspace_id="ws1")
        c2 = make_event_dict("evt-c2", status="closed", closed_at=None, workspace_id="ws1")
        repo._meta["evt-c1"] = c1
        repo._docs["evt-c1"] = c1
        repo._meta["evt-c2"] = c2
        repo._docs["evt-c2"] = c2

        await dsl.seed_closed_hot(redis, "evt-h1", now - 10, workspace_id="ws2")
        await dsl.seed_closed_hot(redis, "evt-h2", now - 300, workspace_id="ws1")

        caller = principal("user@ws1", admin=False)
        tenant = ArchiveTenantFilter(allow_global=False, team_ids=(), private_workspace_id="ws1", owner_email="user@ws1")

        # Mock list_closed_summaries to return our custom R2-1 sorting shape exactly as PG would
        orig_list = bb.list_closed_summaries
        async def mock_list(limit=50, before_score=None, before_id=None, tenant=None):
            # simulate DB doing proper keyset and scoring
            return [
                {"id": "evt-c2", "closed_at": None, "closed_score": now - 50, "workspace_id": "ws1"},
                {"id": "evt-c1", "closed_at": now - 200, "closed_score": now - 200, "workspace_id": "ws1"}
            ]
        bb.list_closed_summaries = mock_list

        merged = await queue._closed_rows(bb, 10, tenant=tenant)
        assert [r["id"] for r in merged] == ["evt-h1", "evt-c2", "evt-c1", "evt-h2"]
        
        # Test keyset pagination on memory repo natively
        repo._meta["evt-c2"]["closed_at"] = now - 50  # Give it a real float for keyset_rows native path
        native_pg1 = await repo.list_closed_summaries(limit=1, tenant=tenant)
        assert native_pg1[0]["id"] == "evt-c2"
        native_pg2 = await repo.list_closed_summaries(limit=10, before_score=native_pg1[0]["closed_score"], before_id="evt-c2", tenant=tenant)
        assert [r["id"] for r in native_pg2] == ["evt-c1"]

    def test_parse_worker_status_refuses_oversized_string(self):
        fc_mod = sut("src.observers.flow_collector")
        oversized = '{"status": "' + "a" * 1024 + '"}'
        assert fc_mod.parse_worker_status(oversized) is None

    @pytest.mark.asyncio
    async def test_collect_redis_health_times_out_on_hang(self, monkeypatch):
        fc_mod = sut("src.observers.flow_collector")
        monkeypatch.setattr(fc_mod, "REDIS_HEALTH_TIMEOUT_S", 0.02, raising=False)
        redis = await make_lua_redis()

        orig_pipeline = redis.pipeline
        def _pipe(*a, **kw):
            p = orig_pipeline(*a, **kw)
            async def _hang(*aa, **kww):
                await asyncio.sleep(0.1)
                return []
            p.execute = _hang
            return p
        monkeypatch.setattr(redis, "pipeline", _pipe)

        with pytest.raises(TimeoutError):
            await fc_mod.collect_redis_health(redis)

    @pytest.mark.asyncio
    async def test_flow_redis_route_order_auth_and_zero_io_cache(self, monkeypatch):
        from src.main import app
        from src.observers import flow_collector as fc_mod

        paths = _walk_route_paths(app)
        assert "/flow/redis" in paths and "/flow/{event_id}" in paths
        assert paths.index("/flow/redis") < paths.index("/flow/{event_id}")

        default_h = fc_mod.default_redis_health()
        assert set(default_h.keys()) == EXPECTED_REDIS_HEALTH_KEYS
        assert default_h["collected_at"] is None
        assert default_h["memory_ratio"] == -1.0
        assert default_h["memory_pressure"] is False
        assert default_h["rdb_last_bgsave_status"] == "unknown"
        assert default_h["worker_status"] is None

        # Unauthenticated caller rejected when auth enabled
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        _, _, bb = await dsl.make_env()
        class _FailRedis:
            def __getattr__(self, item):
                raise AssertionError("zero Redis I/O allowed")
        bb.redis = _FailRedis()
        anon = await dsl.asgi_request(bb, "GET", "/flow/redis")
        assert anon.status_code in (401, 403)

        # Authenticated caller gets exact cached health (zero Redis I/O)
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        cached = {**default_h, "collected_at": 1700000000.0, "archive_queue": 7}
        fake_fc = SimpleNamespace(redis_health=cached)
        resp = await dsl.asgi_request(bb, "GET", "/flow/redis", flow_collector=fake_fc)
        assert resp.status_code == 200
        assert resp.json() == cached

        # Uninitialized collector returns 15-key default_redis_health()
        resp_empty = await dsl.asgi_request(bb, "GET", "/flow/redis", flow_collector=None)
        assert resp_empty.status_code == 200
        assert resp_empty.json() == default_h

    @pytest.mark.asyncio
    async def test_f1_flow_collector_redis_health_timeout_warning(self, monkeypatch, caplog):
        fc_mod = sut("src.observers.flow_collector")
        monkeypatch.setattr(fc_mod, "collect_redis_health", AsyncMock(side_effect=TimeoutError("timeout")))
        
        bb = MagicMock()
        fc = fc_mod.FlowCollector(MagicMock(), bb)
        with caplog.at_level("WARNING"):
            await fc._collect_redis_health()
        assert any("timed out" in r.message.lower() for r in caplog.records)


# --------------------------------------------------------------------------- T-7: Shared Follow-Up
class TestT7SharedFollowupCreation:
    """Given closed parent events across HTTP and WS channels, When users post follow-ups or lack
    permission, Then both channels reuse transport-agnostic followup_creation while preserving
    namer monkeypatching and sanitized WS IAM denials."""

    def test_followup_creation_is_transport_agnostic(self):
        rel = "src/utils/followup_creation.py"
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(text, filename=rel)
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
        assert not any(m == "fastapi" or m.startswith("fastapi.") for m in imports)
        assert "get_brain" not in text
        for caller_rel in ("src/routes/chat.py", "src/adapters/dashboard_ws.py"):
            caller_text = (REPO_ROOT / caller_rel).read_text(encoding="utf-8")
            assert "followup_creation" in caller_text, f"{caller_rel} must delegate to followup_creation"
            assert "spawn_event_namer_task" in caller_text, f"{caller_rel} must preserve namer patch site"

    @pytest.mark.asyncio
    async def test_spawn_namer_failure_still_creates_followup(self):
        followup_creation = sut("src.utils.followup_creation")
        bb = MagicMock()
        bb.create_event = AsyncMock(return_value="evt-new")
        spawn_namer = MagicMock(side_effect=RuntimeError("boom"))

        new_id, reason = await followup_creation.create_followup_event(
            blackboard=bb,
            parent=make_event("evt-old"),
            message="hello",
            user=principal("user@x"),
            iam_active=False,
            spawn_namer=spawn_namer,
        )
        assert new_id == "evt-new"
        assert reason.startswith("Follow-up on evt-old")

    @pytest.mark.asyncio
    async def test_ws_followup_catches_iam_forbidden_with_sanitized_auth_rejected(self, monkeypatch):
        from src.adapters import dashboard_ws as ws_mod
        from src.iam.authz_tenancy import IAMForbiddenError

        _, _, bb = await dsl.make_env()
        adapter = ws_mod.DashboardWSAdapter(brain=MagicMock(), blackboard=bb, auth_enabled=True)
        ws = AsyncMock()
        user = auth.UserContext(user_id="u1", display_name="u1", email="u1@x")
        parent = make_event("evt-p1", status="closed", workspace_scope="private",
                            created_by_email="other@x", workspace_id="private:other@x")
        monkeypatch.setattr(ws_mod, "is_iam_enabled", lambda: True)
        monkeypatch.setattr(ws_mod, "resolve_followup_stamp",
                            MagicMock(side_effect=IAMForbiddenError("secret internal detail")))
        await adapter._create_ws_followup(ws, parent, "hi", user, [], None)
        frames = [c.args[0] for c in ws.send_json.await_args_list if c.args]
        assert frames and frames[-1]["type"] == "error"
        assert frames[-1]["kind"] == "auth_rejected"
        assert "Not authorized to follow up on this event" in frames[-1]["message"]
        assert "secret internal detail" not in json.dumps(frames[-1])


# --------------------------------------------------------------------------- T-8: Stamps & Purity
class TestT8TenantStampsColdImportAndNoCramming:
    """Given refactored and split archive modules under strict modularity and pure-import
    boundaries, When static structure and cold-import checks run, Then stamps are unified,
    new modules exist, worker loads zero src.agents.*, and cramming is absent."""

    def test_unified_tenant_and_report_stamp_fields(self):
        models = sut("src.state.archive_models")
        assert models.TENANT_STAMP_FIELDS == (
            "workspace_scope", "team_id", "workspace_id", "created_by_email", "source", "service",
        )
        assert models.REPORT_STAMP_FIELDS == models.TENANT_STAMP_FIELDS[:4]
        for rel in ("src/state/archive_repo_pg.py", "src/state/archive_repo_memory.py",
                    "src/state/archive_reports_pg.py"):
            assert "_STAMP_COLS =" not in (REPO_ROOT / rel).read_text(encoding="utf-8")

    def test_all_ten_new_modules_exist_and_no_cramming(self):
        for rel in EXPECTED_NEW_MODULES:
            assert (REPO_ROOT / rel).exists(), f"Missing {rel}"
        for rel in ("src/state/archive_errors.py", "src/state/archive_repo_pg.py",
                    "src/state/archive_worker_status.py"):
            dsl.assert_no_cramming(rel)

    def test_archivist_worker_cold_import_loads_zero_agents(self):
        code = (
            "import sys, src.archivist_worker\n"
            "bad = [m for m in sys.modules if m.startswith('src.agents')]\n"
            "assert not bad, bad\n"
        )
        proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT),
                              capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, proc.stderr[-1000:]

    def test_l1_archivist_worker_parse_interval(self, monkeypatch):
        worker = sut("src.archivist_worker")
        default = 30.0
        env_name = "TEST_REBUILD_INT_S"
        for bad in ("bad", "0", "-5", "nan", "inf"):
            monkeypatch.setenv(env_name, bad)
            assert worker._parse_interval(env_name, default) == default
        monkeypatch.setenv(env_name, "12.5")
        assert worker._parse_interval(env_name, default) == 12.5
