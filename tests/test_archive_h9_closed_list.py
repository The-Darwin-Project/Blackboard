# BlackBoard/tests/test_archive_h9_closed_list.py
# @ai-rules:
# 1. [Pattern]: H9 gap 5 -- /closed/list `_closed_rows` hot+cold merge: dedup by id, closed_at-desc
#    order, limit, tenant filter on BOTH tiers, hot fallback on repo outage / cold reads off.
#    Plus cold_lookup edge branches (repo raise -> UNAVAILABLE uncached, dict payload, empty journal).
# 2. [Constraint]: Real BlackboardState over LuaCompatFakeRedis + InMemoryEventArchiveRepository;
#    route function called directly (Layer 4), Request built from an empty ASGI scope.
# 3. [Gotcha]: hot ids come from zrevrangebyscore(now-24h..now) -> hot scores must be recent epochs.
from __future__ import annotations

import json
import time
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.requests import Request

from tests.archive_dsl import make_blackboard, make_event, make_event_dict, make_lua_redis, principal, sut

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")  # asyncio_mode=auto (pytest.ini)

CLOSED = "darwin:event:closed"
SCOPES = {"global": dict(workspace_scope="global", workspace_id="global"),
          "a": dict(workspace_scope="private", created_by_email="a@x", workspace_id="private:a@x"),
          "b": dict(workspace_scope="private", created_by_email="b@x", workspace_id="private:b@x")}


@pytest.fixture
def cold_on(monkeypatch):
    monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")


@pytest.fixture
def tenancy(monkeypatch):
    import src.routes.queue as queue
    import src.routes.tenant_http_helpers as helpers
    monkeypatch.setattr(helpers, "is_tenancy_enforced", lambda: True)
    monkeypatch.setattr(queue, "is_tenant_iam_active", lambda: True)


class ClosedWorld:
    """DSL: closed events placed in the hot tier (Redis), the cold tier (repo), or both."""

    def __init__(self, redis, repo) -> None:
        self.redis, self.repo, self.now = redis, repo, time.time()

    async def hot(self, eid: str, age_s: float, scope: str = "global") -> None:
        closed_at = self.now - age_s
        doc = make_event_dict(eid, closed_at=closed_at, doc_version=1, **SCOPES[scope])
        await self.redis.set(f"darwin:event:{eid}", json.dumps(doc))
        await self.redis.zadd(CLOSED, {eid: closed_at})

    async def cold(self, eid: str, age_s: float, scope: str = "global") -> None:
        await self.repo.upsert_event(make_event(eid, closed_at=self.now - age_s, doc_version=1,
                                                **SCOPES[scope]))

    async def both(self, eid: str, age_s: float, scope: str = "global") -> None:
        await self.hot(eid, age_s, scope)
        await self.cold(eid, age_s, scope)


async def _world():
    from src.state.archive_repo_memory import InMemoryEventArchiveRepository
    repo = InMemoryEventArchiveRepository()
    redis = await make_lua_redis()
    return ClosedWorld(redis, repo), make_blackboard(redis, event_archive_repo=repo)


async def _list(bb, *, limit: int = 50, caller=None) -> list[str]:
    queue = sut("src.routes.queue")
    request = Request({"type": "http", "headers": [], "query_string": b""})
    rows = await queue.list_closed_events(request, limit=limit, blackboard=bb,
                                          caller=caller or principal("admin@x", admin=True))
    return [r["id"] for r in rows]


async def _mixed(world) -> None:
    await world.hot("evt-h1", 10)
    await world.cold("evt-c2", 50)
    await world.both("evt-d1", 100)
    await world.hot("evt-h2", 300)
    await world.cold("evt-c1", 90_000)        # archived + expired from hot: cold only
    await world.hot("evt-hold", 100_000)      # outside the 24h hot window, never archived


class TestClosedListMerge:
    """Given closes split across tiers, When /closed/list runs, Then one merged newest-first page."""

    async def test_hot_and_cold_merge_dedups_and_orders_newest_first(self, cold_on):
        world, bb = await _world()
        await _mixed(world)
        assert await _list(bb) == ["evt-h1", "evt-c2", "evt-d1", "evt-h2", "evt-c1"]

    async def test_cold_copy_wins_for_ids_present_in_both_tiers(self, cold_on):
        world, bb = await _world()
        await world.both("evt-d1", 100)
        await world.hot("evt-h1", 50)
        bb.get_event_hot = AsyncMock(wraps=bb.get_event_hot)
        assert await _list(bb) == ["evt-h1", "evt-d1"]
        assert [c.args[0] for c in bb.get_event_hot.await_args_list] == ["evt-h1"]

    @pytest.mark.parametrize("limit,expected", [(1, ["evt-h1"]),
                                                (3, ["evt-h1", "evt-c2", "evt-d1"])])
    async def test_limit_truncates_merged_page(self, cold_on, limit, expected):
        world, bb = await _world()
        await _mixed(world)
        assert await _list(bb, limit=limit) == expected

    async def test_tenant_filter_applies_to_both_tiers(self, cold_on, tenancy):
        world, bb = await _world()
        await world.hot("evt-hg", 10, "global")
        await world.hot("evt-ha", 20, "a")
        await world.hot("evt-hb", 30, "b")
        await world.cold("evt-cg", 40, "global")
        await world.cold("evt-ca", 50, "a")
        await world.cold("evt-cb", 60, "b")
        assert await _list(bb, caller=principal("a@x")) == ["evt-hg", "evt-ha", "evt-cg", "evt-ca"]
        assert await _list(bb, caller=principal("b@x")) == ["evt-hg", "evt-hb", "evt-cg", "evt-cb"]

    async def test_repo_outage_falls_back_to_hot_scan(self, cold_on):
        world, bb = await _world()
        await _mixed(world)
        world.repo.available = False
        assert await _list(bb) == ["evt-h1", "evt-d1", "evt-h2"]

    async def test_cold_reads_disabled_lists_hot_only(self, monkeypatch):
        monkeypatch.delenv("ARCHIVE_READ_ENABLED", raising=False)
        world, bb = await _world()
        await _mixed(world)
        world.repo.list_closed_summaries = AsyncMock(side_effect=AssertionError("cold read"))
        assert await _list(bb) == ["evt-h1", "evt-d1", "evt-h2"]


class TestColdLookupEdges:
    async def test_repo_exception_is_unavailable_and_never_negative_cached(self, cold_on):
        models = sut("src.state.archive_models")
        repo = MagicMock(get_event=AsyncMock(side_effect=OSError("pg reset")))
        bb = make_blackboard(await make_lua_redis(), event_archive_repo=repo)
        for _ in range(2):
            res = await bb.get_event_lookup("evt-cl0001")
            assert res.status == models.ColdLookupStatus.UNAVAILABLE and res.event is None
        assert repo.get_event.await_count == 2, "outage must not poison the ABSENT cache"

    async def test_found_dict_payload_is_coerced_to_event_document(self, cold_on):
        models = sut("src.state.archive_models")
        payload = make_event_dict("evt-cl0002", closed_at=1.0, doc_version=3)
        repo = MagicMock(get_event=AsyncMock(
            return_value=models.ColdLookupResult(models.ColdLookupStatus.FOUND, payload)))
        bb = make_blackboard(await make_lua_redis(), event_archive_repo=repo)
        res = await bb.get_event_lookup("evt-cl0002")
        assert type(res.event).__name__ == "EventDocument" and res.event.id == "evt-cl0002"

    async def test_journal_prefetch_without_event_tags_skips_stamp_query(self):
        cold_tier = sut("src.state.archive_cold_tier")
        bb = make_blackboard(await make_lua_redis())
        bb.get_tenant_stamps = AsyncMock(side_effect=AssertionError("no ids -> no query"))
        assert await cold_tier.prefetch_journal_stamps(bb, ["plain entry", "another"]) == {}
