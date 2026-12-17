# BlackBoard/tests/test_archive_fixpass_sweeper.py
# @ai-rules:
# 1. [Pattern]: Fix-pass A cluster C regressions (VMER-2983 review H7/M10/M15) for the archive
#    backfill sweeper: cheap-first GET filtering, byte-budgeted GET chunks, persisted trim cursor
#    past an alive-old head, and (score, member) keyset continuation across identical scores.
# 2. [Constraint]: fakeredis via tests.archive_dsl.make_lua_redis (decode_responses=True); GETs are
#    observed by wrapping the client's pipeline() factory -- assert side effects, not internals.
from __future__ import annotations

import time

import pytest

from tests.archive_dsl import FakeColdRepo, make_blackboard, make_lua_redis, seed_event, sut

CLOSED, PENDING, DEAD = "darwin:event:closed", "darwin:archive:pending", "darwin:archive:dead"
QUEUE, EV = "darwin:archive:queue", "darwin:event:{}"
OLD = time.time() - 8 * 86400


@pytest.fixture
async def redis():
    return await make_lua_redis()


def spy_pipeline_gets(redis) -> list[str]:
    gets: list[str] = []
    orig = redis.pipeline

    def factory(*args, **kwargs):
        pipe = orig(*args, **kwargs)
        real_get = pipe.get

        def get(name, *a, **kw):
            gets.append(name)
            return real_get(name, *a, **kw)

        pipe.get = get
        return pipe

    redis.pipeline = factory
    return gets


def sweeper(redis, repo, **kw):
    mod = sut("src.state.archive_sweeper")
    bb = make_blackboard(redis, archivist_worker_external=True)
    return mod.ArchiveBackfillSweeper(redis=redis, event_repo=repo, blackboard=bb, **kw)


class PgRepo:
    """get_doc_versions over a fixed PG id set; optionally fails like a PG outage."""

    def __init__(self, present: set[str] | None = None, fail: bool = False) -> None:
        self.present, self.fail, self.calls = present or set(), fail, 0

    async def get_doc_versions(self, ids: list[str]) -> dict[str, int]:
        self.calls += 1
        if self.fail:
            raise ConnectionError("pg down")
        return {i: 1 for i in ids if i in self.present}


class TestCheapFirstBackfill:
    """H7: Given closed ids, When backfill runs, Then GET is issued only for real candidates."""

    async def test_no_get_for_ttl_pending_dead_or_missing_ids(self, redis):
        now = time.time()
        for eid in ("evt-ttl", "evt-pend", "evt-dead", "evt-cand"):
            await seed_event(redis, eid)
        await redis.expire(EV.format("evt-ttl"), 3600)
        await redis.zadd(PENDING, {"evt-pend": now})
        await redis.zadd(DEAD, {"evt-dead": now})
        ids = ("evt-ttl", "evt-pend", "evt-dead", "evt-cand", "evt-gone")
        await redis.zadd(CLOSED, {eid: now - 60 for eid in ids})
        gets = spy_pipeline_gets(redis)
        await sweeper(redis, FakeColdRepo("ABSENT")).sweep_once()
        assert gets == [EV.format("evt-cand")]
        assert await redis.lrange(QUEUE, 0, -1) == ["evt-cand"]

    async def test_fetch_docs_chunks_by_byte_budget(self, redis):
        fetch = sut("src.state.archive_sweep_fetch")
        for eid in ("evt-a", "evt-b", "evt-c"):
            await redis.set(EV.format(eid), "x" * 100)
        cands = [("evt-a", 100), ("evt-b", 100), ("evt-c", 100)]
        chunks = [sorted(c) async for c in fetch.fetch_docs(redis, cands, "darwin:event:", 200)]
        assert chunks == [["evt-a", "evt-b"], ["evt-c"]]
        big = [chunk async for chunk in fetch.fetch_docs(redis, cands[:1], "darwin:event:", 10)]
        assert [list(c) for c in big] == [["evt-a"]], "an oversized doc still gets its own chunk"


class TestTieScoreKeyset:
    """M15: Given > batch ids sharing one score, When batches page, Then every id is processed."""

    async def test_tie_score_run_fully_enqueued_across_ticks(self, redis):
        ids = [f"evt-tie{i:02d}" for i in range(8)]
        for eid in ids:
            await seed_event(redis, eid)
        await redis.zadd(CLOSED, {eid: 1000.0 for eid in ids})
        sw = sweeper(redis, FakeColdRepo("ABSENT"), batch=3, max_batches=1)
        for _ in range(3):
            await sw.sweep_once()
        assert sorted(await redis.lrange(QUEUE, 0, -1)) == ids

    async def test_tie_score_run_fully_enqueued_in_one_tick(self, redis):
        ids = [f"evt-tie{i:02d}" for i in range(7)]
        for eid in ids:
            await seed_event(redis, eid)
        await redis.zadd(CLOSED, {eid: 1000.0 for eid in ids})
        await sweeper(redis, FakeColdRepo("ABSENT"), batch=2).sweep_once()
        assert sorted(await redis.lrange(QUEUE, 0, -1)) == ids

    async def test_cursor_resumes_when_cursor_member_removed(self, redis):
        scan = sut("src.state.archive_sweep_scan")
        await redis.zadd(CLOSED, {m: 5.0 for m in "abcdef"})
        cur = scan.ZsetKeysetCursor(redis, CLOSED, "t")
        page = await cur.next_page(2)
        assert [m for m, _ in page] == ["a", "b"]
        await cur.advance(page, 2)
        await redis.zrem(CLOSED, "b")
        page = await cur.next_page(2)
        assert [m for m, _ in page] == ["c", "d"]
        await cur.advance(page, 2)
        await redis.zadd(CLOSED, {"d": 9.0})  # re-scored cursor member
        assert [m for m, _ in await cur.next_page(2)] == ["e", "f"]


class TestTrimCursor:
    """M10: Given an alive-old head, When trim ticks, Then the cursor advances to missing ids."""

    async def _seed(self, redis):
        alive = ["evt-alive1", "evt-alive2", "evt-alive3", "evt-alive4"]
        for eid in alive:
            await seed_event(redis, eid)
        members = {eid: OLD + k for k, eid in enumerate(alive + ["evt-miss1", "evt-miss2"])}
        await redis.zadd(CLOSED, members)
        return alive

    async def test_trim_advances_past_alive_head_and_wraps(self, redis):
        trim = sut("src.state.archive_sweep_trim")
        alive = await self._seed(redis)
        repo = PgRepo({"evt-miss1", "evt-miss2"})
        counts = [await trim.trim_index(redis, repo, CLOSED, "darwin:event:", batch=2,
                                        max_batches=1) for _ in range(3)]
        assert counts == [0, 0, 2]
        assert [m for m in await redis.zrange(CLOSED, 0, -1)] == alive
        cursor_key = "darwin:archive:sweep_cursor:trim:" + CLOSED
        assert await redis.exists(cursor_key)
        assert await trim.trim_index(redis, repo, CLOSED, "darwin:event:", batch=2,
                                     max_batches=1) == 0
        assert not await redis.exists(cursor_key), "exhausted scan wraps back to the head"

    async def test_pg_outage_does_not_advance_cursor(self, redis):
        trim = sut("src.state.archive_sweep_trim")
        await redis.zadd(CLOSED, {"evt-miss1": OLD, "evt-miss2": OLD + 1})
        with pytest.raises(ConnectionError):
            await trim.trim_index(redis, PgRepo(fail=True), CLOSED, "darwin:event:", batch=2,
                                  max_batches=1)
        assert await trim.trim_index(redis, PgRepo({"evt-miss1"}), CLOSED, "darwin:event:",
                                     batch=2, max_batches=1) == 2

    async def test_sweeper_trim_reaches_missing_ids_behind_alive_head(self, redis):
        await self._seed(redis)
        sw = sweeper(redis, PgRepo({"evt-miss1", "evt-miss2"}), batch=2, max_batches=1)
        for _ in range(3):
            await sw._trim()
        assert await redis.zscore(CLOSED, "evt-miss1") is None
        assert await redis.zscore(CLOSED, "evt-miss2") is None
