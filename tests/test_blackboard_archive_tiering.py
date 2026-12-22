# BlackBoard/tests/test_blackboard_archive_tiering.py
# @ai-rules:
# 1. [Pattern]: Plan step-3 (VMER-2983) 4-layer ATDD -- T-1/T-2/T-7 Blackboard side: _write_event_in_pipe
#    (plain SET, doc_version, register_script coalesce), :obs:_names index, get_event cold fallback, hot/stamps.
# 2. [Constraint]: Real BlackboardState on LuaCompatFakeRedis (archive_dsl); never mock Redis semantics.
# 3. [Gotcha]: Cold fallback cases pin ARCHIVE_READ_ENABLED=true; wiring may gate the repo, the Blackboard must not cache UNAVAILABLE.
from __future__ import annotations

import json
import time

import pytest

from src.models import ConversationTurn
from tests.archive_dsl import FakeColdRepo, create_closed_event, make_blackboard, make_event, make_lua_redis, sut

QUEUE, PENDING = "darwin:archive:queue", "darwin:archive:pending"


def _turn(text: str = "hi") -> ConversationTurn:
    return ConversationTurn(turn=0, actor="user", action="message", thoughts=text)


async def _doc_version(redis, event_id: str) -> int:
    return json.loads(await redis.get(f"darwin:event:{event_id}"))["doc_version"]


@pytest.fixture
async def redis():
    return await make_lua_redis()


def _ext(redis):
    """Layer 2: Blackboard with ARCHIVIST_WORKER_EXTERNAL=true (built in-test so a missing kwarg FAILS, not ERRORS)."""
    return make_blackboard(redis, archivist_worker_external=True)


@pytest.fixture(autouse=True)
def _archive_read_enabled(monkeypatch):
    monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")


class TestCloseEnqueuesArchiveWork:
    """Given ARCHIVIST_WORKER_EXTERNAL=true, When an event closes, Then it is coalesced onto the archive queue."""

    async def test_close_event_populates_pending_zset_and_queue(self, redis):
        bb_ext = _ext(redis)
        before = time.time()
        event_id = await create_closed_event(bb_ext)
        score = await redis.zscore(PENDING, event_id)
        assert score is not None and before - 1 <= score <= time.time() + 1
        assert await redis.lrange(QUEUE, 0, -1) == [event_id]

    async def test_class_exposes_archive_key_constants(self, redis):
        bb_ext = _ext(redis)
        assert bb_ext.ARCHIVE_QUEUE == QUEUE and bb_ext.ARCHIVE_PENDING == PENDING
        for name in ("ARCHIVE_INFLIGHT", "ARCHIVE_DEAD", "ARCHIVE_ATTEMPTS", "ARCHIVE_DEEP_RETRY", "ARCHIVE_REBUILD_FLAG"):
            assert getattr(bb_ext, name).startswith("darwin:archive:"), name
        assert bb_ext.OBS_NAMES_SUFFIX == ":obs:_names"

    async def test_worker_not_external_never_enqueues(self, redis):
        bb = make_blackboard(redis)
        assert bb._archivist_worker_external is False
        await create_closed_event(bb)
        assert await redis.llen(QUEUE) == 0 and await redis.zcard(PENDING) == 0

    async def test_script_flush_before_close_raises_no_noscript_and_enqueues(self, redis):
        bb_ext = _ext(redis)
        event_id = await bb_ext.create_event(source="chat", service="svc-a", reason="flush", evidence="e")
        await redis.script_flush()
        await bb_ext.close_event(event_id, summary="done")
        assert await redis.zscore(PENDING, event_id) is not None
        assert event_id in await redis.lrange(QUEUE, 0, -1)


class TestWriteEventInPipe:
    """Given any event writer, When it persists, Then plain SET clears TTL and doc_version is monotonic."""

    async def test_doc_version_strictly_increases_create_append_close(self, redis):
        bb_ext = _ext(redis)
        event_id = await bb_ext.create_event(source="chat", service="svc-a", reason="v", evidence="e")
        v_create = await _doc_version(redis, event_id)
        await bb_ext.append_turn(event_id, _turn())
        v_append = await _doc_version(redis, event_id)
        await bb_ext.close_event(event_id, summary="done")
        v_close = await _doc_version(redis, event_id)
        assert v_create < v_append < v_close

    async def test_mutating_warm_closed_event_resets_ttl_to_no_ttl(self, redis):
        bb_ext = _ext(redis)
        event_id = await create_closed_event(bb_ext)
        v_closed = await _doc_version(redis, event_id)
        await redis.expire(f"darwin:event:{event_id}", 7 * 86400)
        await bb_ext.append_turn(event_id, _turn("late reply"))
        assert await redis.ttl(f"darwin:event:{event_id}") == -1
        assert await _doc_version(redis, event_id) == v_closed + 1

    async def test_coalesce_keeps_single_queue_entry_and_original_enqueue_score(self, redis):
        bb_ext = _ext(redis)
        event_id = await create_closed_event(bb_ext)
        first = await redis.zscore(PENDING, event_id)
        await bb_ext.append_turn(event_id, _turn("second write"))
        assert await redis.lrange(QUEUE, 0, -1) == [event_id]
        assert await redis.zscore(PENDING, event_id) == first

    async def test_mutation_after_claim_reenqueues(self, redis):
        bb_ext = _ext(redis)
        event_id = await create_closed_event(bb_ext)
        await redis.zrem(PENDING, event_id)  # worker claim-time ZREM pending
        await redis.lrem(QUEUE, 1, event_id)
        await bb_ext.append_turn(event_id, _turn("post-claim"))
        assert await redis.zscore(PENDING, event_id) is not None
        assert await redis.lrange(QUEUE, 0, -1) == [event_id]


class TestObservationNamesIndex:
    """Given event-scoped observations, When recorded, Then :obs:_names indexes them (no scan_iter on hot path)."""

    async def test_record_observation_maintains_names_set_with_30d_ttl(self, redis):
        bb_ext = _ext(redis)
        event_id = await bb_ext.create_event(source="chat", service="svc-a", reason="obs", evidence="e")
        await bb_ext.record_observation(event_id, "latency_ms", 12.0, "ms")
        key = f"darwin:event:{event_id}:obs:_names"
        assert await redis.smembers(key) == {"latency_ms"}
        ttl = await redis.ttl(key)
        assert 29 * 86400 < ttl <= 30 * 86400

    async def test_obs_keys_use_names_index_without_scan_and_fall_back_for_legacy(self, redis, monkeypatch):
        bb_ext = _ext(redis)
        event_id = await bb_ext.create_event(source="chat", service="svc-a", reason="obs", evidence="e")
        await bb_ext.record_observation(event_id, "cpu", 0.5, "ratio")
        legacy_id = "evt-legacy01"
        await redis.zadd(f"darwin:event:{legacy_id}:obs:mem", {"m": 1.0})

        real_scan = redis.scan_iter

        def _no_scan_for_indexed(*args, **kwargs):
            if event_id in str(kwargs.get("match", args[0] if args else "")):
                raise AssertionError("scan_iter used despite :obs:_names index")
            return real_scan(*args, **kwargs)

        monkeypatch.setattr(redis, "scan_iter", _no_scan_for_indexed)
        keys = await bb_ext._obs_keys_for_event(event_id)
        assert keys == {"cpu": f"darwin:event:{event_id}:obs:cpu"}
        legacy = await bb_ext._obs_keys_for_event(legacy_id)
        assert legacy == {"mem": f"darwin:event:{legacy_id}:obs:mem"}


class TestColdReadFallback:
    """Given an evicted warm key, When get_event runs, Then PG cold tier serves it with 3-state negative caching."""

    async def test_found_in_cold_tier_returns_event_without_repopulating_redis(self, redis):
        ev = make_event("evt-cold0001")
        repo = FakeColdRepo("FOUND", ev)
        bb = make_blackboard(redis, event_archive_repo=repo)
        got = await bb.get_event("evt-cold0001")
        assert got is not None and got.id == "evt-cold0001"
        assert await redis.exists("darwin:event:evt-cold0001") == 0
        assert repo.calls == 1

    async def test_unavailable_is_never_negatively_cached(self, redis):
        repo = FakeColdRepo("UNAVAILABLE")
        bb = make_blackboard(redis, event_archive_repo=repo)
        assert await bb.get_event("evt-down0001") is None
        assert await bb.get_event("evt-down0001") is None
        assert repo.calls == 2

    async def test_absent_is_negatively_cached(self, redis):
        repo = FakeColdRepo("ABSENT")
        bb = make_blackboard(redis, event_archive_repo=repo)
        assert await bb.get_event("evt-gone0001") is None
        assert await bb.get_event("evt-gone0001") is None
        assert repo.calls == 1

    async def test_get_event_hot_never_touches_cold_tier(self, redis):
        repo = FakeColdRepo("FOUND", make_event("evt-hot00001"))
        bb = make_blackboard(redis, event_archive_repo=repo)
        assert await bb.get_event_hot("evt-hot00001") is None
        assert repo.calls == 0

    async def test_negative_miss_cache_evicts_lru(self):
        cache_mod = sut("src.state.archive_cold_cache")
        cache = cache_mod.NegativeMissCache(max_size=2)
        cache.put("e1")
        cache.put("e2")
        cache.put("e3")
        assert cache.hit("e1") is False
        assert cache.hit("e2") is True
        assert cache.hit("e3") is True

        cache2 = cache_mod.NegativeMissCache(max_size=2)
        cache2.put("e1")
        cache2.put("e2")
        cache2.hit("e1")
        cache2.put("e3")
        assert cache2.hit("e1") is True
        assert cache2.hit("e2") is False
        assert cache2.hit("e3") is True

    async def test_negative_miss_cache_ttl_expiry(self, monkeypatch):
        import time
        cache_mod = sut("src.state.archive_cold_cache")
        now = [100.0]
        monkeypatch.setattr(time, "monotonic", lambda: now[0])
        cache = cache_mod.NegativeMissCache(max_size=2, ttl_seconds=10.0)
        
        cache.put("e1")
        assert cache.hit("e1") is True
        
        now[0] = 115.0
        assert cache.hit("e1") is False

    async def test_get_tenant_stamps_batches_warm_events(self, redis):
        bb = make_blackboard(redis)
        event_id = await bb.create_event(source="chat", service="svc-a", reason="s", evidence="e",
                                         created_by_email="a@x.io", workspace_scope="private")
        stamps = await bb.get_tenant_stamps([event_id])
        stamp = stamps[event_id]
        scope = stamp["workspace_scope"] if isinstance(stamp, dict) else stamp.workspace_scope
        assert scope == "private"
