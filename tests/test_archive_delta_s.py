# BlackBoard/tests/test_archive_delta_s.py
# @ai-rules:
# 1. [Pattern]: Delta round cluster S (VMER-2983 C4-N1, NEW-5): relief resumes from a persisted
#    cursor past an unrelievable head, and the no-relievable escalation log is rate-limited.
# 2. [Constraint]: fakeredis + real RELIEF_SCRIPT; module knobs shrunk via monkeypatch; fake clock.
from __future__ import annotations

import logging
from unittest.mock import AsyncMock

import pytest

from tests.archive_dsl import make_lua_redis, seed_event, sut

CLOSED, PENDING, EV = "darwin:event:closed", "darwin:archive:pending", "darwin:event:{}"


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
async def setup(monkeypatch):
    redis, mod = await make_lua_redis(), sut("src.state.archive_relief")
    monkeypatch.setattr(mod, "BATCH", 2)
    monkeypatch.setattr(mod, "MAX_BATCHES", 2)
    return redis, mod, mod.MemoryRelief(redis, clock=Clock())


async def seed_index(redis, head: str, n_head: int = 6) -> list[str]:
    ids = [f"evt-h{i}" for i in range(n_head)] + ["evt-t0", "evt-t1"]
    await redis.zadd(CLOSED, {eid: float(k) for k, eid in enumerate(ids)})
    for eid in ids:
        if eid.startswith("evt-t") or head != "missing":
            await seed_event(redis, eid)
        if eid.startswith("evt-t") or head == "pending":
            await redis.expire(EV.format(eid), 3600)
        if head == "pending" and eid.startswith("evt-h"):
            await redis.zadd(PENDING, {eid: 1.0})
    return ids


@pytest.mark.parametrize("head", ["unarchived", "pending", "missing"])
async def test_forced_relief_reaches_tail_behind_unrelievable_head(setup, head):
    redis, mod, relief = setup
    ids = await seed_index(redis, head)
    total = 0
    for _ in range(4):
        relief._clock.t += mod.FORCED_MIN_INTERVAL_S + 0.1
        total += await relief.relieve_if_needed(forced=True)
    assert total == 2 and not await redis.exists(EV.format("evt-t0"), EV.format("evt-t1"))
    if head != "missing":
        assert await redis.exists(*[EV.format(e) for e in ids[:6]]) == 6


async def test_unforced_relief_cursor_survives_calls(setup, monkeypatch):
    redis, mod, relief = setup
    monkeypatch.setattr(mod, "memory_ratio", AsyncMock(return_value=0.9))
    await seed_index(redis, "unarchived")
    assert await relief.relieve_if_needed() == 0
    assert await relief.relieve_if_needed() == 2


async def test_escalation_log_rate_limited(setup, caplog):
    redis, mod, relief = setup
    await seed_index(redis, "unarchived")
    caplog.set_level(logging.ERROR, logger="darwin.archive.relief")
    for _ in range(3):
        relief._clock.t += mod.FORCED_MIN_INTERVAL_S + 0.1
        await redis.zrem(CLOSED, "evt-t0", "evt-t1")
        await relief.relieve_if_needed(forced=True)
    assert len(caplog.records) == 1
    relief._clock.t += mod.ESCALATION_LOG_INTERVAL_S
    await relief.relieve_if_needed(forced=True)
    assert len(caplog.records) == 2 and "suppressed=2" in caplog.records[-1].getMessage()
