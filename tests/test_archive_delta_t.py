# BlackBoard/tests/test_archive_delta_t.py
# @ai-rules:
# 1. [Pattern]: VMER-2983 delta T: NEW-2 bulk 57014, NEW-4 class lookup port, D-7 btrim.
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from src.state import archive_cold_tier as ct
from src.state.archive_breaker import ArchiveBreaker, bulk_read_scope, in_bulk_read
from src.state.archive_repo_memory import InMemoryEventArchiveRepository as Ev
from src.state.archive_repo_memory import InMemoryReportArchiveRepository as Rp
from tests.archive_dsl import make_blackboard, make_lua_redis, principal

pytestmark = pytest.mark.asyncio


class _PgError(Exception):
    sqlstate = ""


@pytest.mark.parametrize("code,bulk,state", [
    ("57014", 1, "closed"), ("57014", 0, "open"), ("57P01", 1, "open")])
async def test_new2_breaker(code, bulk, state):
    from contextlib import nullcontext
    from src.state.archive_pool import ArchiveDatabasePool
    br, pool = ArchiveBreaker(), ArchiveDatabasePool(dsn="postgresql://u@h/d")
    pool._checkout = AsyncMock(return_value=(NS(release=AsyncMock()), 0))
    exc = type("E", (_PgError,), {"sqlstate": code})
    for _ in range(3):
        with bulk_read_scope() if bulk else nullcontext():
            br.failure(exc())
            with pytest.raises(Exception):
                async with pool.acquire():
                    raise exc()
    assert (br.state, pool.breaker_state, in_bulk_read()) == (state, state, False)


async def test_new2_scopes(monkeypatch):
    from src.routes.queue import _closed_rows
    monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
    seen = []

    class E(Ev):
        async def list_closed_summaries(self, **kw):
            seen.append(in_bulk_read())
            return await super().list_closed_summaries(**kw)

        async def get_event(self, eid):
            seen.append(in_bulk_read())
            return await super().get_event(eid)

    class R(Rp):
        async def list_report_meta(self, **kw):
            seen.append(in_bulk_read())
            return await super().list_report_meta(**kw)

    bb = make_blackboard(await make_lua_redis(), event_archive_repo=E(), report_archive_repo=R())
    await _closed_rows(bb, 10)
    await bb.list_reports(limit=5)
    await bb.get_event_lookup("evt-cold1")
    assert seen == [True, True, False]


async def test_new4(monkeypatch):
    monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
    repo = Ev()
    repo.available = False
    bb = make_blackboard(await make_lua_redis(), event_archive_repo=repo)
    bb.get_event = AsyncMock(return_value=None)
    assert (await ct.lookup_event(bb, "evt-a")).status.name == "UNAVAILABLE"
    duck = NS(get_event=AsyncMock(return_value=None))
    assert (await ct.lookup_event(duck, "evt-a")).status.name == "ABSENT"


async def test_d7():
    from src.state.archive_tenant_filter import build_tenant_filter, matches_tenant_filter
    from src.state.archive_tenant_sql import LIST_CLOSED_SQL, LIST_REPORTS_SQL
    assert LIST_CLOSED_SQL.count(r"\v\x1c\x1d\x1e\x1f'") == 2 == LIST_REPORTS_SQL.count(r"\x1f'")
    mine = build_tenant_filter(principal("a@x"), enforced=True)
    doc = {"workspace_scope": "private", "created_by_email": "\x1cA@x\x1f", "workspace_id": "w"}
    assert matches_tenant_filter(mine, doc)
