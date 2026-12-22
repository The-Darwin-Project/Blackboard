# BlackBoard/tests/test_archive_h9_ledger_relief.py
# @ai-rules:
# 1. [Pattern]: H9 gaps 2+4 -- FailureLedger (attempts, DLQ quarantine, TTL of quarantined docs,
#    reset on success, OOM-safe buffers) and MemoryRelief's DESTRUCTIVE path (what may be unlinked).
# 2. [Constraint]: Lua runs on LuaCompatFakeRedis (tests/archive_dsl); INFO memory is stubbed.
# 3. [Gotcha]: Relief invariants: never unlink pending, TTL -1 (unarchived) or quarantined docs.
from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock

import pytest
import redis.exceptions as rx

from tests.archive_dsl import FakeColdRepo, make_lua_redis, seed_event, sut

pytestmark = [pytest.mark.asyncio, pytest.mark.filterwarnings("error::RuntimeWarning")]

EV, RPT = "darwin:event:{}", "darwin:report:{}"
QUEUE, PENDING, INFLIGHT = "darwin:archive:queue", "darwin:archive:pending", "darwin:archive:inflight"
DEAD, ATTEMPTS, DEEP = "darwin:archive:dead", "darwin:archive:attempts", "darwin:archive:deep_retry"
CLOSED = "darwin:event:closed"
OOM = rx.OutOfMemoryError("OOM command not allowed when used memory > 'maxmemory'.")


@pytest.fixture
async def redis():
    return await make_lua_redis()


def _ledger(redis):
    return sut("src.state.archive_errors").FailureLedger(redis)


async def _claimed(redis, eid: str) -> None:
    """Worker-side claim: unpend + move to inflight (what CLAIM_SCRIPT + BLMOVE do)."""
    await redis.zrem(PENDING, eid)
    await redis.lrem(QUEUE, 0, eid)
    await redis.lpush(INFLIGHT, eid)


async def _state(redis, eid: str) -> dict:
    return {"attempts": await redis.hget(ATTEMPTS, eid), "dead": await redis.zscore(DEAD, eid),
            "pending": await redis.zscore(PENDING, eid), "queue": await redis.lrange(QUEUE, 0, -1),
            "inflight": await redis.lrange(INFLIGHT, 0, -1), "ttl": await redis.ttl(EV.format(eid))}


class TestFailureLedger:
    async def test_permanent_failures_count_then_quarantine_to_dlq_without_ttl(self, redis):
        errors = sut("src.state.archive_errors")
        await seed_event(redis, "evt-led00001", doc_version=1)
        ledger = _ledger(redis)
        for n in range(1, errors.MAX_ATTEMPTS):
            await _claimed(redis, "evt-led00001")
            assert await ledger.handle("evt-led00001", INFLIGHT, ValueError("bad row")) is True
            st = await _state(redis, "evt-led00001")
            assert st["attempts"] == str(n) and st["queue"] == ["evt-led00001"]
            assert st["inflight"] == [] and st["pending"] is not None and st["dead"] is None
        await _claimed(redis, "evt-led00001")
        assert await ledger.handle("evt-led00001", INFLIGHT, ValueError("bad row")) is True
        st = await _state(redis, "evt-led00001")
        assert st["dead"] is not None and st["attempts"] is None and st["pending"] is None
        assert st["queue"] == [] and st["inflight"] == []
        assert st["ttl"] == -1, "quarantined warm doc is kept (no TTL) for operator replay"

    @pytest.mark.parametrize("exc", [rx.ConnectionError("reset"), rx.TimeoutError("slow"), OOM,
                                     "unavailable"], ids=["conn", "timeout", "oom", "pg-outage"])
    async def test_transient_and_oom_failures_never_consume_attempts(self, redis, exc):
        if exc == "unavailable":
            exc = sut("src.state.archive_models").ArchiveUnavailableError("breaker open")
        ledger = _ledger(redis)
        for _ in range(sut("src.state.archive_errors").MAX_ATTEMPTS + 2):
            await _claimed(redis, "evt-led00002")
            assert await ledger.handle("evt-led00002", INFLIGHT, exc) is True
        st = await _state(redis, "evt-led00002")
        assert st["attempts"] is None and st["dead"] is None and st["queue"] == ["evt-led00002"]

    async def test_success_after_failures_resets_attempts(self, redis):
        await seed_event(redis, "evt-led00003", doc_version=1)
        await redis.zadd(PENDING, {"evt-led00003": time.time()})
        await redis.lpush(QUEUE, "evt-led00003")
        repo = FakeColdRepo()
        repo.upsert_event = AsyncMock(side_effect=[ValueError("x"), ValueError("y"), True])
        consumer = sut("src.state.archive_consumer").ArchiveQueueConsumer(
            redis=redis, event_repo=repo, report_writer=AsyncMock(),
            archivist=MagicMock(archive_event=AsyncMock(return_value=True)), block_s=0)
        assert [await consumer.drain_once() for _ in range(2)] == [0, 0]
        assert await redis.hget(ATTEMPTS, "evt-led00003") == "2"
        assert await consumer.drain_once() == 1
        st = await _state(redis, "evt-led00003")
        assert st["attempts"] is None and st["ttl"] > 0 and st["dead"] is None

    async def test_attempt_counter_loss_quarantines_instead_of_retrying_forever(self, redis):
        await _claimed(redis, "evt-led00004")
        redis.hincrby = AsyncMock(side_effect=rx.ResponseError("WRONGTYPE"))
        assert await _ledger(redis).handle("evt-led00004", INFLIGHT, ValueError("bad")) is True
        assert await redis.zscore(DEAD, "evt-led00004") is not None

    async def test_requeue_failure_reports_stuck_and_keeps_id_in_source(self, redis):
        await _claimed(redis, "evt-led00005")
        redis.lrem = AsyncMock(side_effect=rx.ConnectionError("reset"))
        assert await _ledger(redis).handle("evt-led00005", INFLIGHT, ValueError("x")) is False
        assert await redis.lrange(INFLIGHT, 0, -1) == ["evt-led00005"]

    async def test_quarantine_failure_buffers_tail_lrem_and_flush_replays(self, redis):
        await _claimed(redis, "evt-led00006")
        ledger, real_eval = _ledger(redis), redis.eval
        redis.eval = AsyncMock(side_effect=OOM)
        await ledger.quarantine("evt-led00006", INFLIGHT)
        assert await redis.lrange(INFLIGHT, 0, -1) == ["evt-led00006"]
        redis.eval = real_eval
        assert await ledger.flush() == 1
        assert await redis.lrange(INFLIGHT, 0, -1) == [] and await ledger.flush() == 0

    async def test_deep_retry_buffer_replays_in_order_and_pauses_on_failure(self, redis):
        ledger, real_zadd = _ledger(redis), redis.zadd
        redis.zadd = AsyncMock(side_effect=OOM)
        for eid in ("evt-deep0001", "evt-deep0002"):
            await ledger.schedule_deep_retry(eid, delay_s=60)
        assert await ledger.flush() == 0, "still OOM: nothing replayed, buffer kept"
        redis.zadd = AsyncMock(side_effect=[1, OOM])
        assert await ledger.flush() == 1
        redis.zadd = real_zadd
        assert await ledger.flush() == 1
        members = await redis.zrange(DEEP, 0, -1, withscores=True)
        assert [m for m, _ in members] == ["evt-deep0002"]
        assert members[0][1] > time.time() + 30

    async def test_buffers_are_bounded_oldest_dropped(self, redis, monkeypatch):
        errors = sut("src.state.archive_errors")
        monkeypatch.setattr(errors, "BUFFER_MAX", 3)
        ledger = errors.FailureLedger(redis)
        redis.zadd = AsyncMock(side_effect=OOM)
        for i in range(5):
            await ledger.schedule_deep_retry(f"evt-deepb{i:03d}")
        assert [e for e, _ in ledger._deep] == ["evt-deepb002", "evt-deepb003", "evt-deepb004"]


# ------------------------------------------------------------------------------ MemoryRelief
async def _warm(redis, eid: str, score: float, *, ttl: int | None = 3600, pending=False,
                report_ttl: int | None = 3600) -> None:
    await seed_event(redis, eid, doc_version=1)
    await redis.set(RPT.format(eid), "{}")
    if ttl:
        await redis.expire(EV.format(eid), ttl)
    if report_ttl:
        await redis.expire(RPT.format(eid), report_ttl)
    if pending:
        await redis.zadd(PENDING, {eid: time.time()})
    await redis.zadd(CLOSED, {eid: score})


def _info(*ratios: float):
    return AsyncMock(side_effect=[{"maxmemory": 1000, "used_memory": int(r * 1000)} for r in ratios])


def _relief(redis):
    return sut("src.state.archive_relief").MemoryRelief(redis, clock=lambda: 1000.0)


async def _alive(redis, *eids: str) -> list[str]:
    return [e for e in eids if await redis.exists(EV.format(e))]


class TestMemoryReliefDestructivePath:
    async def test_only_archived_non_pending_ttl_docs_are_unlinked(self, redis):
        await _warm(redis, "evt-rel-arch", 1.0)
        await _warm(redis, "evt-rel-pend", 2.0, pending=True)
        await _warm(redis, "evt-rel-unar", 3.0, ttl=None)
        await _warm(redis, "evt-rel-norp", 4.0, report_ttl=None)
        await seed_event(redis, "evt-rel-dead", doc_version=1)
        await redis.zadd(DEAD, {"evt-rel-dead": 1.0})
        await redis.zadd(CLOSED, {"evt-rel-dead": 5.0})
        redis.info = _info(0.95, 0.95, 0.95)
        assert await _relief(redis).relieve_if_needed() == 2
        assert await _alive(redis, "evt-rel-arch", "evt-rel-pend", "evt-rel-unar", "evt-rel-norp",
                            "evt-rel-dead") == ["evt-rel-pend", "evt-rel-unar", "evt-rel-dead"]
        assert await redis.exists(RPT.format("evt-rel-arch")) == 0
        assert await redis.exists(RPT.format("evt-rel-norp")) == 1, "TTL-less report is never freed"
        assert await redis.exists(RPT.format("evt-rel-pend")) == 1

    @pytest.mark.parametrize("ratio,relieved", [(0.79, 0), (0.80, 1)])
    async def test_unforced_relief_is_gated_on_high_water(self, redis, ratio, relieved):
        await _warm(redis, "evt-rel-gate", 1.0)
        redis.info = _info(ratio, 0.5)
        assert await _relief(redis).relieve_if_needed() == relieved
        assert len(await _alive(redis, "evt-rel-gate")) == 1 - relieved

    async def test_relief_is_oldest_first_and_stops_at_low_water(self, redis, monkeypatch):
        monkeypatch.setattr(sut("src.state.archive_relief"), "BATCH", 2)
        eids = [f"evt-rel-ord{i}" for i in range(6)]
        for i, eid in enumerate(eids):
            await _warm(redis, eid, float(i))
        redis.info = _info(0.90, 0.75, 0.65)
        assert await _relief(redis).relieve_if_needed() == 4
        assert await _alive(redis, *eids) == eids[4:], "newest closes stay warm"

    async def test_info_failure_means_unbounded_and_unforced_is_noop(self, redis):
        await _warm(redis, "evt-rel-info", 1.0)
        redis.info = AsyncMock(side_effect=rx.ConnectionError("reset"))
        assert await _relief(redis).relieve_if_needed() == 0
        assert await _alive(redis, "evt-rel-info") == ["evt-rel-info"]

    async def test_per_id_failure_continues_with_next_id(self, redis):
        await _warm(redis, "evt-rel-bad", 1.0)
        await _warm(redis, "evt-rel-ok", 2.0)
        real_eval = redis.eval

        async def flaky(script, numkeys, *args):
            if "evt-rel-bad" in args:
                raise rx.ResponseError("BUSY")
            return await real_eval(script, numkeys, *args)
        redis.eval = flaky
        assert await _relief(redis).relieve_if_needed(forced=True) == 1
        assert await _alive(redis, "evt-rel-bad", "evt-rel-ok") == ["evt-rel-bad"]
