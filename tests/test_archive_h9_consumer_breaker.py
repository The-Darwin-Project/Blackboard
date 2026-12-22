# BlackBoard/tests/test_archive_h9_consumer_breaker.py
# @ai-rules:
# 1. [Pattern]: H9 gaps 3+6 -- consumer/item resilience branches left uncovered by fixpass_worker
#    (deep-memory probe/failure, skip paths, batch claim, stuck requeue, OOM empty tail, outage
#    classifiers, pool close) and the ArchiveBreaker state machine end-to-end.
# 2. [Constraint]: Reuses FakeAsyncpgPool/_pool from test_archive_fixpass_worker (no duplication);
#    time is driven by monkeypatching archive_breaker.time.monotonic.
# 3. [Gotcha]: Never drain an EMPTY queue with real blmove (block_s=0 may block on fakeredis).
from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock

import pytest
import redis.exceptions as rx

from tests.archive_dsl import FakeColdRepo, make_lua_redis, seed_event, sut
from tests.test_archive_fixpass_worker import FakeAsyncpgPool, _pool, _use

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")  # asyncio_mode=auto (pytest.ini)

EV = "darwin:event:{}"
QUEUE, PENDING, INFLIGHT = "darwin:archive:queue", "darwin:archive:pending", "darwin:archive:inflight"
DEEP = "darwin:archive:deep_retry"
OOM = rx.OutOfMemoryError("OOM command not allowed when used memory > 'maxmemory'.")


@pytest.fixture
async def redis():
    return await make_lua_redis()


def _consumer(redis, *, archivist=None, repo=None, **kw):
    archivist = archivist or MagicMock(archive_event=AsyncMock(return_value=True))
    backoff = sut("src.state.archive_backoff").Backoff(rng=lambda lo, hi: hi)
    return sut("src.state.archive_consumer").ArchiveQueueConsumer(
        redis=redis, event_repo=repo or FakeColdRepo(), report_writer=AsyncMock(),
        archivist=archivist, block_s=0, backoff=backoff, **kw)


async def _enqueue(redis, eid: str, **kw) -> None:
    await seed_event(redis, eid, **kw)
    await redis.zadd(PENDING, {eid: time.time()})
    await redis.lpush(QUEUE, eid)


class TestDeepMemoryBranches:
    """Given a confirmed PG upsert, When deep memory is probed/fails, Then the warm TTL still lands."""

    async def test_has_archived_probe_skips_llm_archive(self, redis):
        archivist = MagicMock(has_archived=AsyncMock(return_value=True),
                              archive_event=AsyncMock(return_value=True))
        await _enqueue(redis, "evt-h9dm0001", doc_version=1)
        assert await _consumer(redis, archivist=archivist).drain_once() == 1
        archivist.has_archived.assert_awaited_once_with("evt-h9dm0001")
        archivist.archive_event.assert_not_awaited()
        assert await redis.zscore(DEEP, "evt-h9dm0001") is None

    @pytest.mark.parametrize("deep", [AsyncMock(return_value=False),
                                      AsyncMock(side_effect=RuntimeError("qdrant down"))],
                             ids=["returns-false", "raises"])
    async def test_deep_failure_schedules_retry_but_sets_ttl(self, redis, deep):
        archivist = MagicMock(spec=["archive_event"], archive_event=deep)
        await _enqueue(redis, "evt-h9dm0002", doc_version=1)
        assert await _consumer(redis, archivist=archivist).drain_once() == 1
        assert await redis.zscore(DEEP, "evt-h9dm0002") > time.time()
        assert await redis.ttl(EV.format("evt-h9dm0002")) > 0
        assert await redis.llen(INFLIGHT) == 0


class TestSkipAndClaimBranches:
    @pytest.mark.parametrize("seed", ["open", "missing"])
    async def test_non_closed_or_missing_doc_is_skipped_and_leaves_inflight(self, redis, seed):
        repo = FakeColdRepo()
        if seed == "open":
            await seed_event(redis, "evt-h9sk0001", status="active")
        await redis.lpush(QUEUE, "evt-h9sk0001")
        assert await _consumer(redis, repo=repo).drain_once() == 0
        assert repo.upserts == [] and await redis.llen(INFLIGHT) == 0
        assert await redis.llen(QUEUE) == 0

    async def test_batch_claims_up_to_batch_ids(self, redis):
        for i in range(4):
            await _enqueue(redis, f"evt-h9bt000{i}", doc_version=1)
        consumer = _consumer(redis, batch=3)
        assert await consumer.drain_once() == 3
        assert await redis.lrange(QUEUE, 0, -1) == ["evt-h9bt0003"]

    async def test_stuck_requeue_sets_recover_and_next_drain_archives(self, redis):
        repo = FakeColdRepo()
        repo.upsert_event = AsyncMock(side_effect=[ValueError("bad row"), True])
        await _enqueue(redis, "evt-h9st0001", doc_version=1)
        consumer = _consumer(redis, repo=repo)
        real_handle = consumer.ledger.handle
        consumer.ledger.handle = AsyncMock(return_value=False)  # requeue could not leave inflight
        assert await consumer.drain_once() == 0
        assert consumer._recover is True
        assert await redis.lrange(INFLIGHT, 0, -1) == ["evt-h9st0001"]
        consumer.ledger.handle = real_handle
        assert await consumer.drain_once() == 1
        assert consumer._recover is False and await redis.llen(INFLIGHT) == 0
        assert await redis.ttl(EV.format("evt-h9st0001")) > 0

    async def test_oom_with_empty_lists_claims_nothing_but_forces_relief(self, redis):
        redis.blmove = AsyncMock(side_effect=OOM)
        relief = MagicMock(relieve_if_needed=AsyncMock(return_value=0))
        consumer = _consumer(redis, relief=relief)
        assert await consumer.drain_once() == 0
        relief.relieve_if_needed.assert_awaited_once_with(forced=True)
        assert consumer.oom is True and consumer._recover is True


class TestOutageClassifiers:
    def test_missing_schema_self_cycle_is_bounded(self):
        exc = RuntimeError("loop")
        exc.__cause__ = exc
        assert sut("src.state.archive_outage").is_missing_schema(exc) is False

    def test_is_saturated_tolerates_broken_pool(self):
        assert sut("src.state.archive_outage").is_saturated(object()) is False


class TestPoolLifecycle:
    async def test_close_terminates_when_graceful_close_fails(self):
        fake = MagicMock(close=AsyncMock(side_effect=OSError("socket")), terminate=MagicMock())
        pool = _pool(fake)
        await pool.close()
        fake.terminate.assert_called_once_with()
        assert pool._pool is None
        await pool.close()  # idempotent no-op once detached
        fake.close.assert_awaited_once()

    async def test_create_pool_failure_trips_then_half_open_probe_recovers(self, monkeypatch):
        clock = [1000.0]
        monkeypatch.setattr(sut("src.state.archive_breaker").time, "monotonic", lambda: clock[0])
        fake = FakeAsyncpgPool()
        create = AsyncMock(side_effect=[ConnectionRefusedError("refused"), fake])
        monkeypatch.setattr(sut("src.state.archive_pool").asyncpg, "create_pool", create)
        pool = sut("src.state.archive_pool").ArchiveDatabasePool(dsn="postgresql://u@h/db",
                                                                 breaker_reset_s=15.0)
        await _use(pool)
        assert pool.breaker_state == "open" and pool.last_error == "ConnectionRefusedError"
        await _use(pool)
        assert create.await_count == 1, "open breaker must not touch PG"
        clock[0] += 16
        assert pool.breaker_state == "half_open"
        await _use(pool)
        assert pool.breaker_state == "closed" and fake.released == 1 and create.await_count == 2


class TestBreakerStateMachine:
    """Given ArchiveBreaker, When failures/successes arrive over time, Then states follow the spec."""

    @pytest.fixture
    def clock(self, monkeypatch):
        now = [500.0]
        monkeypatch.setattr(sut("src.state.archive_breaker").time, "monotonic", lambda: now[0])
        return now

    def _open(self, clock):
        brk = sut("src.state.archive_breaker").ArchiveBreaker(reset_s=10.0, soft_threshold=3)
        assert brk.state == "closed" and brk.admit() is False
        brk.failure(ConnectionRefusedError("refused"))
        assert brk.state == "open" and brk.last_error == "ConnectionRefusedError"
        return brk

    def test_full_cycle_closed_open_half_open_closed(self, clock):
        unavailable = sut("src.state.archive_models").ArchiveUnavailableError
        brk = self._open(clock)
        with pytest.raises(unavailable, match="open"):
            brk.admit()
        clock[0] += 10
        assert brk.state == "half_open" and brk.admit() is True and brk.probing is True
        with pytest.raises(unavailable, match="half_open"):
            brk.admit()  # exactly one probe in flight
        brk.success()
        assert (brk.state, brk.probing, brk.last_error) == ("closed", False, None)
        assert brk.admit() is False

    def test_failed_probe_reopens_with_fresh_window(self, clock):
        brk = self._open(clock)
        clock[0] += 12
        assert brk.admit() is True
        brk.failure(OSError("still down"))
        assert brk.state == "open" and brk.probing is False and brk.last_error == "OSError"
        clock[0] += 9
        assert brk.state == "open", "window restarts at the failed probe"
        clock[0] += 1
        assert brk.state == "half_open"

    def test_soft_failure_in_half_open_trips_immediately(self, clock):
        brk = self._open(clock)
        clock[0] += 10
        brk.admit()
        brk.failure(TimeoutError())
        assert brk.state == "open" and brk.last_error == "TimeoutError"

    def test_released_probe_admits_next_probe(self, clock):
        brk = self._open(clock)
        clock[0] += 10
        assert brk.admit() is True
        brk.release_probe()
        assert brk.state == "half_open" and brk.admit() is True

    def test_exhausted_failure_in_half_open_only_frees_probe(self, clock):
        brk = self._open(clock)
        clock[0] += 10
        brk.admit()
        brk.failure(TimeoutError(), exhausted=True)
        assert brk.state == "half_open" and brk.probing is False and brk.admit() is True

    def test_soft_failures_trip_only_at_threshold_while_closed(self, clock):
        brk = sut("src.state.archive_breaker").ArchiveBreaker(reset_s=10.0, soft_threshold=3)
        for _ in range(2):
            brk.failure(TimeoutError())
        assert brk.state == "closed"
        brk.failure(TimeoutError())
        assert brk.state == "open"
        clock[0] += 10
        brk.admit()
        brk.success()
        brk.failure(TimeoutError())
        assert brk.state == "closed", "success resets the soft streak"
