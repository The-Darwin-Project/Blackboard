# BlackBoard/tests/test_archive_fixpass_worker.py
# @ai-rules:
# 1. [Pattern]: VMER-2983 Fix Pass A cluster B -- worker/consumer/pool hardening: H2 schema re-ensure + liveness
#    wedge, H3 breaker gate + backoff, H4 OOM-safe boot recovery, H5 CancelledError-safe half-open probe,
#    H6 content-verified stale-reject, M6 soft-vs-hard breaker trips, M8 claim-path recovery, M9 relief caps.
# 2. [Constraint]: Lua runs on LuaCompatFakeRedis (tests/archive_dsl); PG is faked at the asyncpg-pool seam.
# 3. [Gotcha]: Deterministic clocks/rngs are injected -- never sleep for breaker/backoff windows.
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import asyncpg.exceptions as pgx
import pytest
import redis.exceptions as rx

from tests.archive_dsl import (
    FakeColdRepo, make_blackboard, make_event, make_event_dict, make_lua_redis, seed_event, sut,
)

EV = "darwin:event:{}"
QUEUE, PENDING = "darwin:archive:queue", "darwin:archive:pending"
INFLIGHT = "darwin:archive:inflight"
DEAD, ATTEMPTS, CLOSED = "darwin:archive:dead", "darwin:archive:attempts", "darwin:event:closed"


@pytest.fixture
async def redis():
    return await make_lua_redis()


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _backoff():
    return sut("src.state.archive_backoff").Backoff(rng=lambda lo, hi: hi)


def _consumer(redis, repo, **kw):
    archivist = MagicMock(archive_event=AsyncMock(return_value=True))
    kw.setdefault("backoff", _backoff())
    return sut("src.state.archive_consumer").ArchiveQueueConsumer(
        redis=redis, event_repo=repo, report_writer=AsyncMock(), archivist=archivist,
        block_s=0, **kw)


async def _enqueue(redis, eid: str, **kw) -> str:
    raw = await seed_event(redis, eid, **kw)
    await redis.zadd(PENDING, {eid: time.time()})
    await redis.lpush(QUEUE, eid)
    return raw


class FakeAsyncpgPool:
    """asyncpg.Pool stand-in: `acquire_exc` raises at checkout, `hang` blocks checkout forever."""

    def __init__(self, *, size: int = 1, max_size: int = 3, idle: int = 1) -> None:
        self.size, self.max_size, self.idle = size, max_size, idle
        self.acquire_exc: BaseException | None = None
        self.hang = False
        self.released = 0

    async def acquire(self, timeout=None):
        if self.hang:
            await asyncio.Event().wait()
        if self.acquire_exc is not None:
            raise self.acquire_exc
        return object()

    async def release(self, conn) -> None:
        self.released += 1

    def get_size(self) -> int:
        return self.size

    def get_max_size(self) -> int:
        return self.max_size

    def get_idle_size(self) -> int:
        return self.idle


def _pool(fake: FakeAsyncpgPool, *, half_open: bool = False):
    pool = sut("src.state.archive_pool").ArchiveDatabasePool(dsn="postgresql://u@h/db",
                                                             breaker_reset_s=15.0)
    pool._pool = fake
    if half_open:
        pool._breaker.failure(OSError("down"))
        pool._breaker.opened_at = time.monotonic() - 60
        assert pool.breaker_state == "half_open"
    return pool


async def _use(pool, exc: BaseException | None = None) -> None:
    with contextlib.suppress(Exception):
        async with pool.acquire():
            if exc is not None:
                raise exc


class TestH5HalfOpenProbeCancellation:
    """Given half-open, When the single probe is cancelled, Then the probe slot is released."""

    @pytest.mark.parametrize("hang_in", ["checkout", "body"])
    async def test_cancelled_probe_releases_slot_and_next_probe_closes(self, hang_in):
        fake = FakeAsyncpgPool()
        pool = _pool(fake, half_open=True)
        fake.hang = hang_in == "checkout"

        async def _probe():
            async with pool.acquire():
                await asyncio.Event().wait()

        task = asyncio.create_task(_probe())
        await asyncio.sleep(0.01)
        assert pool._breaker.probing is True
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        assert pool._breaker.probing is False, "leaked probing=True wedges half_open forever"
        fake.hang = False
        await _use(pool)
        assert pool.breaker_state == "closed"
        assert fake.released == (2 if hang_in == "body" else 1)


class TestM6BreakerTripPolicy:
    """Given soft vs hard PG failures, Then only outages (or N soft in a row) trip the breaker."""

    async def test_acquire_timeout_on_saturated_pool_never_trips(self):
        fake = FakeAsyncpgPool(size=3, max_size=3, idle=0)
        fake.acquire_exc = TimeoutError()
        pool = _pool(fake)
        for _ in range(6):
            await _use(pool)
        assert pool.breaker_state == "closed"

    async def test_single_statement_timeout_does_not_trip_three_consecutive_do(self):
        pool = _pool(FakeAsyncpgPool())
        await _use(pool, pgx.QueryCanceledError("canceling statement due to statement timeout"))
        assert pool.breaker_state == "closed"
        await _use(pool, pgx.QueryCanceledError("x"))
        await _use(pool, pgx.QueryCanceledError("x"))
        assert pool.breaker_state == "open" and pool.last_error == "QueryCanceledError"

    async def test_success_resets_soft_failure_streak(self):
        pool = _pool(FakeAsyncpgPool())
        for _ in range(2):
            await _use(pool, pgx.QueryCanceledError("x"))
        await _use(pool)
        for _ in range(2):
            await _use(pool, pgx.QueryCanceledError("x"))
        assert pool.breaker_state == "closed"

    @pytest.mark.parametrize("exc", [OSError("refused"),
                                     pgx.InvalidCatalogNameError("darwin_events")])
    async def test_hard_outage_trips_immediately(self, exc):
        fake = FakeAsyncpgPool()
        fake.acquire_exc = exc
        pool = _pool(fake)
        await _use(pool)
        assert pool.breaker_state == "open"

    async def test_unsaturated_acquire_timeouts_trip_after_threshold(self):
        fake = FakeAsyncpgPool(size=1, max_size=3, idle=1)
        fake.acquire_exc = TimeoutError()
        pool = _pool(fake)
        await _use(pool)
        await _use(pool)
        assert pool.breaker_state == "closed"
        await _use(pool)
        assert pool.breaker_state == "open"


class TestH3BreakerGateAndBackoff:
    """Given a PG outage, When the consumer drains, Then it stops claiming and backs off."""

    async def test_open_breaker_skips_claim_and_grows_backoff(self, redis):
        await _enqueue(redis, "evt-bko00001", doc_version=1)
        consumer = _consumer(redis, FakeColdRepo(), pool=SimpleNamespace(breaker_state="open"))
        delays = []
        for _ in range(8):
            assert await consumer.drain_once() == 0
            delays.append(consumer.next_delay_s)
        assert await redis.llen(QUEUE) == 1 and await redis.llen(INFLIGHT) == 0, "no LMOVE"
        assert delays[:4] == [0.5, 1.0, 2.0, 4.0] and delays[-1] == 30.0
        assert consumer.healthy is True, "breaker-open outage backoff is healthy idle"

    async def test_all_transient_batch_backs_off_then_success_resets(self, redis):
        models = sut("src.state.archive_models")
        await _enqueue(redis, "evt-bko00002", doc_version=1)
        repo = FakeColdRepo()
        repo.upsert_event = AsyncMock(side_effect=[models.ArchiveUnavailableError("pg down"), True])
        consumer = _consumer(redis, repo)
        assert await consumer.drain_once() == 0
        assert consumer.next_delay_s == 0.5 and await redis.hget(ATTEMPTS, "evt-bko00002") is None
        assert await consumer.drain_once() == 1
        assert consumer.next_delay_s == 0.0 and consumer.backoff.failures == 0

    def test_backoff_full_jitter_bounds_and_reset(self):
        backoff = sut("src.state.archive_backoff").Backoff(base_s=0.5, cap_s=30.0,
                                                           rng=lambda lo, hi: lo)
        assert all(0.25 <= backoff.next() <= 30.0 for _ in range(50))
        assert backoff.ceiling() == 30.0
        backoff.reset()
        assert backoff.current == 0.0 and backoff.ceiling() == 0.5


class TestH4BootRecovery:
    """Given Redis OOM at boot, When the worker recovers inflight ids, Then it never crash-loops."""

    async def test_oom_at_boot_defers_recovery_into_oom_drain_path(self, redis):
        await seed_event(redis, "evt-oom00001", doc_version=2)
        await redis.lpush(INFLIGHT, "evt-oom00001")
        oom = rx.OutOfMemoryError("OOM command not allowed when used memory > 'maxmemory'.")
        redis.lmove = AsyncMock(side_effect=oom)
        redis.blmove = AsyncMock(side_effect=oom)
        relief = MagicMock(relieve_if_needed=AsyncMock(return_value=0))
        consumer = _consumer(redis, FakeColdRepo(), relief=relief)
        assert await consumer.boot_recover() == 0
        assert consumer._recover is True and consumer.oom is True
        assert await consumer.drain_once() == 1
        assert await redis.llen(INFLIGHT) == 0 and await redis.ttl(EV.format("evt-oom00001")) > 0
        relief.relieve_if_needed.assert_awaited_with(forced=True)
        assert consumer._recover is True, "still owed a full recovery once LMOVE works again"

    async def test_non_oom_boot_error_is_logged_and_retried_later(self, redis):
        await redis.lpush(INFLIGHT, "evt-oom00002")
        real_lmove = redis.lmove
        redis.lmove = AsyncMock(side_effect=rx.ConnectionError("reset"))
        consumer = _consumer(redis, FakeColdRepo())
        assert await consumer.boot_recover() == 0
        assert consumer._recover is True and consumer.oom is False
        redis.lmove = real_lmove
        assert await consumer.recover_inflight() == 1 and consumer._recover is False

    async def test_partial_recovery_failure_keeps_recover_flag(self, redis):
        consumer = _consumer(redis, FakeColdRepo())
        consumer._recover = True
        redis.lmove = AsyncMock(side_effect=["evt-a", rx.ConnectionError("reset")])
        with pytest.raises(rx.ConnectionError):
            await consumer.recover_inflight()
        assert consumer._recover is True


class TestM8ClaimPathRecovery:
    """Given a Redis failure while claiming, When drain_once raises, Then recovery is scheduled."""

    async def test_claim_exception_sets_recover_and_next_drain_requeues(self, redis):
        await redis.lpush(INFLIGHT, "evt-orph0001")
        consumer = _consumer(redis, FakeColdRepo())
        real_blmove = redis.blmove
        redis.blmove = AsyncMock(side_effect=rx.ConnectionError("socket closed"))
        with pytest.raises(rx.ConnectionError):
            await consumer.drain_once()
        assert consumer._recover is True
        redis.blmove = real_blmove
        await consumer.drain_once()
        assert consumer._recover is False and await redis.llen(INFLIGHT) == 0


class StaleRepo(FakeColdRepo):
    """upsert rejects as stale; get_event returns the configured PG copy/status."""

    async def upsert_event(self, event) -> bool:
        self.upserts.append(event)
        return False


IMG = "data:image/png;base64,iVBORw0KGgo="


def _binary_conv(text: str = "see pic") -> list[dict]:
    return [{"turn": 1, "actor": "user", "action": "message", "thoughts": text, "image": IMG,
             "timestamp": 1767225600.0, "attachments": [
                 {"name": "a.png", "mime_type": "image/png", "kind": "image", "size_bytes": 10,
                  "data_url": IMG},
                 {"name": "n.txt", "mime_type": "text/plain", "kind": "text",
                  "text_content": "hi"}]}]


def _pruned(event):
    """The PG copy as the 90d prune leaves it (repo strip transform + cold-load restore)."""
    models = sut("src.state.archive_models")
    stripped = models.strip_archived_binary_payloads(event, pruned_at="2026-04-01T00:00:00+00:00")
    return type(event)(**models.restore_image_refs(stripped))


class TestH6ContentVerifiedStaleReject:
    """Given a stale-reject upsert, When confirming, Then only identical content gets a TTL."""

    async def test_equal_content_confirms_ttl(self, redis):
        await _enqueue(redis, "evt-h6000001", doc_version=4)
        repo = StaleRepo("FOUND", make_event("evt-h6000001", doc_version=4))
        assert await _consumer(redis, repo).drain_once() == 1
        assert await redis.ttl(EV.format("evt-h6000001")) > 0
        assert await redis.zscore(DEAD, "evt-h6000001") is None

    async def test_content_mismatch_quarantines_without_ttl(self, redis, caplog):
        await _enqueue(redis, "evt-h6000002", doc_version=4)
        other = make_event("evt-h6000002", doc_version=4, service="svc-secret-other")
        repo = StaleRepo("FOUND", other)
        with caplog.at_level(logging.WARNING, logger="darwin.archive.consumer"):
            assert await _consumer(redis, repo).drain_once() == 0
        assert await redis.ttl(EV.format("evt-h6000002")) == -1, "mismatch never expires warm"
        assert await redis.zscore(DEAD, "evt-h6000002") is not None
        assert await redis.llen(INFLIGHT) == 0
        assert await redis.zscore(PENDING, "evt-h6000002") is None
        warn = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert any("evt-h6000002" in m for m in warn)
        assert not any("svc-secret-other" in m or "svc-a" in m for m in warn), "event_id only"

    async def test_pg_copy_unavailable_is_transient(self, redis):
        await _enqueue(redis, "evt-h6000003", doc_version=4)
        consumer = _consumer(redis, StaleRepo("UNAVAILABLE"))
        assert await consumer.drain_once() == 0
        assert await redis.hget(ATTEMPTS, "evt-h6000003") is None and consumer.next_delay_s > 0
        assert await redis.ttl(EV.format("evt-h6000003")) == -1

    async def test_pg_copy_absent_after_reject_consumes_attempt(self, redis):
        await _enqueue(redis, "evt-h6000004", doc_version=4)
        assert await _consumer(redis, StaleRepo("ABSENT")).drain_once() == 0
        assert await redis.hget(ATTEMPTS, "evt-h6000004") == "1"
        assert await redis.ttl(EV.format("evt-h6000004")) == -1

    async def test_binary_pruned_pg_copy_confirms_not_quarantines(self, redis):
        await _enqueue(redis, "evt-h6000006", doc_version=4, conversation=_binary_conv())
        repo = StaleRepo("FOUND", _pruned(make_event("evt-h6000006", doc_version=4,
                                                     conversation=_binary_conv())))
        assert await _consumer(redis, repo).drain_once() == 1
        assert await redis.ttl(EV.format("evt-h6000006")) > 0
        assert await redis.zscore(DEAD, "evt-h6000006") is None

    async def test_binary_pruned_pg_copy_with_other_drift_still_quarantines(self, redis):
        await _enqueue(redis, "evt-h6000007", doc_version=4, conversation=_binary_conv())
        drifted = make_event("evt-h6000007", doc_version=4, conversation=_binary_conv("edited"))
        assert await _consumer(redis, StaleRepo("FOUND", _pruned(drifted))).drain_once() == 0
        assert await redis.ttl(EV.format("evt-h6000007")) == -1
        assert await redis.zscore(DEAD, "evt-h6000007") is not None

    def test_prune_normalisation_only_applies_with_pg_pruned_at(self):
        content = sut("src.state.archive_content")
        warm = make_event("evt-h6000008", conversation=_binary_conv())
        pruned = _pruned(warm)
        assert content.canonical_digest(pruned) != content.canonical_digest(warm)
        stamp = pruned.binary_pruned_at
        assert content.canonical_digest(pruned, pruned_at=stamp) == content.canonical_digest(
            warm, pruned_at=stamp)

    def test_canonical_digest_is_order_and_roundtrip_stable(self):
        content = sut("src.state.archive_content")
        ev = make_event("evt-h6000005", doc_version=2)
        assert content.canonical_digest(ev) == content.canonical_digest(ev.model_dump(mode="json"))
        other = make_event("evt-h6000005", service="x")
        assert content.canonical_digest(ev) != content.canonical_digest(other)


class TestH2SchemaReEnsure:
    """Given 42P01/3D000, Then ensure_schema re-runs (bounded) and liveness reflects it."""

    def test_missing_schema_detection_walks_cause_chain(self):
        outage, models = sut("src.state.archive_outage"), sut("src.state.archive_models")
        wrapped = models.ArchiveUnavailableError("acquire failed")
        wrapped.__cause__ = pgx.InvalidCatalogNameError("darwin_events")
        assert outage.is_missing_schema(wrapped)
        assert outage.is_missing_schema(pgx.UndefinedTableError("closed_events"))
        assert not outage.is_missing_schema(OSError("refused"))

    async def test_guard_rate_limits_and_clears_wedge_on_success(self):
        clock = Clock()
        ensure = AsyncMock(side_effect=[pgx.InvalidCatalogNameError("darwin_events"), None])
        guard = sut("src.state.archive_schema_guard").SchemaGuard([ensure], clock=clock)
        assert await guard.maybe_ensure(force=True) is False and guard.wedged is True
        assert await guard.maybe_ensure() is False and ensure.await_count == 1, "rate-limited"
        clock.t += 31
        assert await guard.maybe_ensure() is True
        assert guard.ready and not guard.wedged and ensure.await_count == 2

    async def test_42p01_wedges_consumer_then_re_ensure_resumes_archival(self, redis):
        clock = Clock()
        ensure = AsyncMock(return_value=None)
        guard = sut("src.state.archive_schema_guard").SchemaGuard([ensure], clock=clock)
        assert await guard.maybe_ensure(force=True) is True
        await _enqueue(redis, "evt-h2000001", doc_version=1)
        repo = FakeColdRepo()
        repo.upsert_event = AsyncMock(side_effect=[pgx.UndefinedTableError("closed_events"), True])
        consumer = _consumer(redis, repo, schema_guard=guard)
        assert await consumer.drain_once() == 0
        assert consumer.healthy is False and await redis.hget(ATTEMPTS, "evt-h2000001") is None
        assert await consumer.drain_once() == 0 and await redis.llen(QUEUE) == 1, "wedged: no claim"
        clock.t += 31
        assert await consumer.drain_once() == 1
        assert ensure.await_count == 2 and consumer.healthy is True

    @pytest.mark.parametrize("healthy", [True, False])
    async def test_worker_loop_touches_liveness_only_when_healthy(self, tmp_path, monkeypatch,
                                                                  healthy):
        worker = sut("src.archivist_worker")
        health = tmp_path / "healthy"
        monkeypatch.setattr(worker, "HEALTH_FILE", str(health))
        stop, delay_calls = asyncio.Event(), []

        async def _step():
            stop.set()

        await worker._loop(stop, _step, "consumer", interval_s=0.0,
                           delay_s=lambda: delay_calls.append(1) or 0.0, healthy=lambda: healthy)
        assert health.exists() is healthy and delay_calls == [1]


class TestOOMReliefIgnoresClaimGate:
    """Given OOM while PG is down/schema wedged, When draining, Then Redis-only relief runs."""

    @pytest.mark.parametrize("gate", ["breaker", "schema"])
    async def test_gate_closed_and_oom_still_runs_forced_relief(self, redis, gate):
        await _enqueue(redis, "evt-gor00001", doc_version=1)
        relief = MagicMock(relieve_if_needed=AsyncMock(return_value=3))
        kw = ({"pool": SimpleNamespace(breaker_state="open")} if gate == "breaker" else
              {"schema_guard": SimpleNamespace(maybe_ensure=AsyncMock(return_value=False),
                                               wedged=True)})
        consumer = _consumer(redis, FakeColdRepo(), relief=relief, **kw)
        consumer.oom = True
        assert await consumer.drain_once() == 0
        relief.relieve_if_needed.assert_awaited_once_with(forced=True)
        assert await redis.llen(QUEUE) == 1 and await redis.llen(INFLIGHT) == 0, "claim stays gated"
        await consumer.drain_once()
        assert relief.relieve_if_needed.await_args_list[-1].kwargs == {"forced": False}, \
            "after the forced pass, ratio-gated relief keeps running while gated"

    async def test_breaker_open_oom_relieves_archived_warm_copy_for_real(self, redis):
        await seed_event(redis, "evt-gor00002", doc_version=2)
        await redis.expire(EV.format("evt-gor00002"), 3600)
        await redis.zadd(CLOSED, {"evt-gor00002": 1.0})
        relief = sut("src.state.archive_relief").MemoryRelief(redis, clock=Clock())
        consumer = _consumer(redis, FakeColdRepo(), relief=relief,
                             pool=SimpleNamespace(breaker_state="open"))
        consumer.oom = True
        assert await consumer.drain_once() == 0
        assert await redis.exists(EV.format("evt-gor00002")) == 0, "archived warm copy freed"


class TestM9ForcedReliefCaps:
    """Given OOM-forced relief, When nothing/all is relievable, Then work is capped/throttled."""

    async def _relief(self, redis, n: int, relieved: int):
        relief_mod = sut("src.state.archive_relief")
        await redis.zadd(CLOSED, {f"evt-rlf{i:05d}": float(i) for i in range(n)})
        clock = Clock()
        relief = relief_mod.MemoryRelief(redis, clock=clock)
        relief._relieve_one = AsyncMock(return_value=relieved)
        return relief_mod, relief, clock

    async def test_zero_relievable_short_circuits_and_throttles(self, redis):
        mod, relief, clock = await self._relief(redis, 1000, 0)
        assert await relief.relieve_if_needed(forced=True) == 0
        assert relief._relieve_one.await_count == mod.BATCH, "stop after the first empty batch"
        assert await relief.relieve_if_needed(forced=True) == 0
        assert relief._relieve_one.await_count == mod.BATCH, "throttled"
        clock.t += mod.FORCED_MIN_INTERVAL_S + 0.1
        await relief.relieve_if_needed(forced=True)
        assert relief._relieve_one.await_count == 2 * mod.BATCH

    async def test_forced_relief_is_capped_per_call(self, redis):
        mod, relief, _ = await self._relief(redis, 2000, 1)
        assert await relief.relieve_if_needed(forced=True) == mod.FORCED_MAX_BATCHES * mod.BATCH
        assert mod.FORCED_MAX_BATCHES < mod.MAX_BATCHES

    async def test_unforced_relief_is_noop_without_maxmemory(self, redis):
        _, relief, _ = await self._relief(redis, 10, 1)
        assert await relief.relieve_if_needed() == 0 and relief._relieve_one.await_count == 0


class TestT3SweeperCorruptJsonGuard:
    """VMER-3027 T-3: safe_doc_version and sweeper._reconcile isolate corrupt JSON without aborting."""

    @pytest.mark.parametrize("raw", [
        "{bad",
        "[1, 2]",
        "123",
        '"hello"',
        "null",
        '{"doc_version": true}',
        '{"doc_version": false}',
        '{"doc_version": -1}',
        '{"doc_version": "3"}',
        '{"doc_version": 1.5}',
    ])
    def test_safe_doc_version_rejects_corrupt_non_dict_bool_and_negative(self, raw: str):
        fetch = sut("src.state.archive_sweep_fetch")
        assert fetch.safe_doc_version(raw) is None

    def test_safe_doc_version_handles_deeply_nested_json_recursion_error(self, monkeypatch):
        fetch = sut("src.state.archive_sweep_fetch")
        deep_raw = ('{"a":' * 1150) + "1" + ("}" * 1150)
        # Python <=3.14 _json raises RecursionError (-> None); Python 3.15+ iterative _json parses dict (-> 0).
        assert fetch.safe_doc_version(deep_raw) in (None, 0)
        monkeypatch.setattr(fetch.json, "loads", MagicMock(side_effect=RecursionError("max depth")))
        assert fetch.safe_doc_version('{"doc_version": 1}') is None

    @pytest.mark.parametrize(("raw", "expected"), [
        ('{"id": "evt-1"}', 0),
        ('{"doc_version": null}', 0),
        ('{"doc_version": 0}', 0),
        ('{"doc_version": 3}', 3),
    ])
    def test_safe_doc_version_normalizes_valid_dicts(self, raw: str, expected: int):
        fetch = sut("src.state.archive_sweep_fetch")
        assert fetch.safe_doc_version(raw) == expected

    async def test_reconcile_skips_corrupt_doc_enqueues_quarantine_and_keeps_good_doc(self, redis):
        poison_eid, good_eid = "evt-poison01", "evt-good0001"
        good_raw = json.dumps(make_event_dict(good_eid, doc_version=2))
        await redis.set(EV.format(poison_eid), "{bad_json")
        await redis.set(EV.format(good_eid), good_raw)

        repo = FakeColdRepo("FOUND", make_event(good_eid, doc_version=2), pg_doc_version=2)
        bb = make_blackboard(redis, archivist_worker_external=True)
        sweeper = sut("src.state.archive_sweeper").ArchiveBackfillSweeper(
            redis=redis, event_repo=repo, blackboard=bb,
        )
        stats = {"ttl_set": 0, "enqueued": 0}
        await sweeper._reconcile({poison_eid: "{bad_json", good_eid: good_raw}, stats)

        assert stats == {"ttl_set": 1, "enqueued": 1}
        assert await redis.ttl(EV.format(poison_eid)) == -1
        assert await redis.lrange(QUEUE, 0, -1) == [poison_eid]
        assert await redis.zscore(PENDING, poison_eid) is not None
        assert await redis.ttl(EV.format(good_eid)) > 0


class TestT4DualLoopHeartbeats:
    """VMER-3027 T-4: consumer and sweeper maintain independent heartbeat files and boot marker."""

    def test_worker_exposes_sweeper_health_and_boot_file_defaults(self):
        worker = sut("src.archivist_worker")
        assert worker.SWEEP_HEALTH_FILE == "/tmp/.archivist_sweeper_healthy"
        assert worker.BOOT_FILE == "/tmp/.archivist_boot"

    async def test_loop_custom_health_file_does_not_touch_consumer_health_file(self, tmp_path, monkeypatch):
        worker = sut("src.archivist_worker")
        consumer_health = tmp_path / "consumer_healthy"
        sweeper_health = tmp_path / "sweeper_healthy"
        monkeypatch.setattr(worker, "HEALTH_FILE", str(consumer_health))
        stop = asyncio.Event()

        async def _step():
            stop.set()

        await worker._loop(
            stop, _step, "sweeper", interval_s=0.0,
            healthy=lambda: True, health_file=str(sweeper_health),
        )
        assert sweeper_health.exists() is True
        assert consumer_health.exists() is False

    async def test_loop_none_health_file_uses_dynamic_health_file_lookup(self, tmp_path, monkeypatch):
        worker = sut("src.archivist_worker")
        dyn_health = tmp_path / "dyn_healthy"
        monkeypatch.setattr(worker, "HEALTH_FILE", str(dyn_health))
        stop = asyncio.Event()

        async def _step():
            stop.set()

        await worker._loop(
            stop, _step, "consumer", interval_s=0.0,
            healthy=lambda: True, health_file=None,
        )
        assert dyn_health.exists() is True

    async def test_loop_step_error_skips_touch_and_on_tick_fires_on_error_and_backs_off(self, tmp_path, monkeypatch):
        worker = sut("src.archivist_worker")
        health_f = tmp_path / "consumer_healthy"
        stop = asyncio.Event()
        waits: list[float] = []
        tick_calls = 0
        error_calls = 0

        async def _step():
            raise RuntimeError("boom")

        async def _on_tick():
            nonlocal tick_calls
            tick_calls += 1

        async def _on_error():
            nonlocal error_calls
            error_calls += 1
            raise RuntimeError("on_error failure must be suppressed")

        async def _fake_wait_for(coro, timeout):
            waits.append(timeout)
            coro.close()
            stop.set()

        monkeypatch.setattr(worker.asyncio, "wait_for", _fake_wait_for)
        await worker._loop(
            stop, _step, "consumer", interval_s=0.0,
            healthy=lambda: True, health_file=str(health_f),
            on_tick=_on_tick, on_error=_on_error,
        )
        assert health_f.exists() is False
        assert waits and waits[0] >= 5.0
        assert tick_calls == 0
        assert error_calls == 1

    async def test_loop_sweeper_unhealthy_skips_health_touch_but_runs_on_tick(self, tmp_path):
        worker = sut("src.archivist_worker")
        sweeper_f = tmp_path / "sweeper_healthy"
        stop = asyncio.Event()
        tick_calls = 0

        async def _step():
            stop.set()

        async def _on_tick():
            nonlocal tick_calls
            tick_calls += 1
            raise RuntimeError("on_tick failure must be suppressed")

        await worker._loop(
            stop, _step, "sweeper", interval_s=0.0,
            healthy=lambda: False, health_file=str(sweeper_f),
            on_tick=_on_tick,
        )
        assert sweeper_f.exists() is False
        assert tick_calls == 1

    async def test_worker_main_touches_boot_file_and_reports_initial_consumer(self, tmp_path, monkeypatch):
        worker = sut("src.archivist_worker")
        wiring_mod = sut("src.archivist_wiring")
        selftest_mod = sut("src.state.archive_selftest")
        redis_mod = sut("src.state.redis_client")

        boot_f = tmp_path / "boot"
        health_f = tmp_path / "healthy"
        sweep_f = tmp_path / "sweeper_healthy"
        monkeypatch.setattr(worker, "BOOT_FILE", str(boot_f))
        monkeypatch.setattr(worker, "HEALTH_FILE", str(health_f))
        monkeypatch.setattr(worker, "SWEEP_HEALTH_FILE", str(sweep_f))

        stop_callbacks: list[Any] = []
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "add_signal_handler", lambda _sig, cb: stop_callbacks.append(cb))

        reporter = SimpleNamespace(report=AsyncMock(return_value=True))
        boot_seen_at_drain: list[bool] = []

        async def _drain_once():
            boot_seen_at_drain.append(boot_f.exists())
            for cb in stop_callbacks:
                cb()

        consumer = SimpleNamespace(
            boot_recover=AsyncMock(),
            drain_once=_drain_once,
            next_delay_s=0.0,
            healthy=True,
            status_reporter=reporter,
        )
        sweeper = SimpleNamespace(sweep_once=AsyncMock())
        closed: list[str] = []

        async def _close():
            closed.append("closed")

        async def _fake_build(_redis, closers):
            closers.append(_close)
            return consumer, sweeper

        fake_client = SimpleNamespace(connect=AsyncMock(return_value=object()), close=AsyncMock())
        monkeypatch.setattr(redis_mod, "RedisClient", lambda **_kw: fake_client)
        monkeypatch.setattr(selftest_mod, "redis_selftest", AsyncMock())
        monkeypatch.setattr(wiring_mod, "build", _fake_build)

        await worker.main()
        assert boot_seen_at_drain == [True]
        consumer.boot_recover.assert_awaited_once()
        assert reporter.report.await_args_list[0].args == ("consumer",)
        assert reporter.report.await_args_list[0].kwargs == {"force": True}
        assert closed == ["closed"]
        fake_client.close.assert_awaited_once()
