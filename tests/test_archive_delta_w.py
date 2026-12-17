# BlackBoard/tests/test_archive_delta_w.py
# @ai-rules:
# 1. [Pattern]: VMER-2983 delta W: D-2 raw_sha1, D-4 corrupt copy, C4-N2 transient/backoff, C4-N5 cap.
# 2. [Constraint]: Lua runs on LuaCompatFakeRedis (tests/archive_dsl); PG faked at the pool seam.
from __future__ import annotations

import contextlib
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import redis.exceptions as rx

from tests.archive_dsl import (FakeColdRepo, make_blackboard, make_event, make_lua_redis, seed_event,
                               sha1_of, sut)

pytestmark = pytest.mark.asyncio
EID, EV, QUEUE = "evt-dw000001", "darwin:event:evt-dw000001", "darwin:archive:queue"
DEAD, DEEP = "darwin:archive:dead", "darwin:archive:deep_retry"


@pytest.fixture
async def redis():
    return await make_lua_redis()


async def _repo(sha_kind, raw):
    repo = sut("src.state.archive_repo_memory").InMemoryEventArchiveRepository()
    sha = {"same": sha1_of(raw), "bogus": "0" * 40, None: None}[sha_kind]
    await repo.upsert_event(make_event(EID, doc_version=3), raw_sha1=sha)
    return repo


@pytest.mark.parametrize("sha_kind,svc,ttl", [
    ("same", "svc-a", True), ("bogus", "svc-a", False), (None, "svc-b", False), (None, "svc-a", True)])
async def test_l1_requires_raw_or_content_match(redis, sha_kind, svc, ttl):
    raw = await seed_event(redis, EID, doc_version=3, service=svc)
    await redis.zadd("darwin:event:closed", {EID: time.time() - 60})
    mod = sut("src.state.archive_sweeper")
    sweeper = mod.ArchiveBackfillSweeper(redis=redis, event_repo=await _repo(sha_kind, raw),
                                         blackboard=make_blackboard(redis, archivist_worker_external=True))
    await sweeper._backfill()
    assert (await redis.ttl(EV) > 0) is ttl
    assert (await redis.lrange(QUEUE, 0, -1) == []) is ttl


@pytest.mark.parametrize("sha_kind,dead", [("same", False), ("bogus", True)])
async def test_stale_reject_uses_raw_sha1(redis, sha_kind, dead):
    raw = await seed_event(redis, EID, doc_version=3)
    await redis.zadd("darwin:archive:pending", {EID: time.time()})
    await redis.lpush(QUEUE, EID)
    consumer = sut("src.state.archive_consumer").ArchiveQueueConsumer(
        redis=redis, event_repo=await _repo(sha_kind, raw), report_writer=AsyncMock(),
        archivist=MagicMock(archive_event=AsyncMock(return_value=True)), block_s=0)
    await consumer.drain_once()
    assert (await redis.zscore(DEAD, EID) is not None) is dead
    assert (await redis.ttl(EV) == -1) is dead


class _Pool:
    def __init__(self, doc=None, exc=None):
        self.doc, self.exc = doc, exc

    @contextlib.asynccontextmanager
    async def acquire(self):
        if self.exc:
            raise self.exc
        yield SimpleNamespace(fetchval=AsyncMock(return_value=self.doc))


async def test_corrupt_copy_is_non_transient_outage_unavailable():
    repo_mod, m = sut("src.state.archive_repo_pg"), sut("src.state.archive_models")
    with pytest.raises(m.ArchiveCorruptError) as err:
        await repo_mod.PgEventArchiveRepository(_Pool({"id": EID, "status": 7})).get_event(EID)
    assert not sut("src.state.archive_errors").is_transient(err.value)
    res = await repo_mod.PgEventArchiveRepository(_Pool(exc=OSError())).get_event(EID)
    assert res.status == m.ColdLookupStatus.UNAVAILABLE


@pytest.mark.parametrize("state,ok", [("08006", 1), ("53100", 1), ("57P01", 1), ("57014", 1),
                                      ("25006", 1), ("40001", 1), ("40P01", 1), ("23505", 0)])
async def test_transient_sqlstates(state, ok):
    exc = SimpleNamespace(sqlstate=state)
    assert sut("src.state.archive_outage").is_archive_unavailable(exc) is bool(ok)


async def test_backoff_kept_without_archived(redis):
    item = sut("src.state.archive_item")
    for eid in ("evt-dw000002", "evt-dw000003"):
        await redis.lpush(QUEUE, eid)
    backoff = sut("src.state.archive_backoff").Backoff(rng=lambda lo, hi: hi)
    consumer = sut("src.state.archive_consumer").ArchiveQueueConsumer(
        redis=redis, event_repo=FakeColdRepo(), report_writer=AsyncMock(), archivist=MagicMock(),
        block_s=0, backoff=backoff)
    consumer.items.process = AsyncMock(side_effect=[item.ItemResult(item.SKIPPED),
                                                    item.ItemResult(item.TRANSIENT)])
    first = backoff.next()
    await consumer.drain_once()
    assert backoff.current > first


async def test_counter_loss_requeues(redis):
    await redis.lpush("darwin:archive:inflight", EID)
    redis.hincrby = AsyncMock(side_effect=rx.ConnectionError("reset"))
    assert await sut("src.state.archive_errors").FailureLedger(redis).handle(
        EID, "darwin:archive:inflight", ValueError("bad"))
    assert await redis.zscore(DEAD, EID) is None and await redis.lrange(QUEUE, 0, -1) == [EID]


async def test_deep_retry_cap_dead_letters(redis, monkeypatch):
    deep = sut("src.state.archive_deep_retry")
    monkeypatch.setattr(deep, "MAX_DEEP_ATTEMPTS", 2)
    repo = FakeColdRepo()
    repo.get_event = AsyncMock(side_effect=sut("src.state.archive_models").ArchiveCorruptError())
    await redis.zadd(DEEP, {EID: 0})
    rebuilder = sut("src.state.archive_rebuild").ArchiveRebuilder(
        redis=redis, event_repo=repo, archivist=MagicMock())
    assert await rebuilder.drain_deep_retry() == 0 and await redis.zscore(DEEP, EID) > time.time()
    assert await deep.reschedule_or_dead(redis, EID) is True
    assert await redis.zscore(DEAD, EID) and await redis.zscore(DEEP, EID) is None
    assert await redis.hget(deep.DEEP_ATTEMPTS, EID) is None
