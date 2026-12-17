# BlackBoard/tests/test_archive_fixpass_reports.py
# @ai-rules:
# 1. [Pattern]: VMER-2983 fix pass A (cluster D) M2 follow-up: the cold REPORT list gets the same
#    tenant prefilter as closed events (shared archive_tenant_sql predicate + memory parity).
# 2. [Constraint]: Real BlackboardState over LuaCompatFakeRedis + in-memory report repo; no PG.
# 3. [Gotcha]: cold report reads need ARCHIVE_READ_ENABLED=true; tenancy toggled by patching
#    is_tenant_iam_active in src.routes.reports.
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from starlette.requests import Request

from tests.archive_dsl import make_blackboard, make_lua_redis, principal

pytestmark = pytest.mark.asyncio
MEMBER = (("alpha", "member"),)


def _report(eid: str, at: float, *, scope=None, team=None, owner=None, ws=None) -> dict:
    return {"event_id": eid, "service": "svc-a", "indexed_at": at, "markdown": "# r",
            "workspace_scope": scope, "team_id": team, "created_by_email": owner,
            "workspace_id": ws}


def _repo():
    from src.state.archive_repo_memory import InMemoryReportArchiveRepository
    return InMemoryReportArchiveRepository()


def _request() -> Request:
    return Request({"type": "http", "headers": [], "query_string": b""})


class TestReportListTenantPrefilter:
    async def test_events_and_reports_share_one_predicate_template(self):
        from src.state.archive_tenant_sql import (
            LIST_CLOSED_SQL, LIST_REPORTS_SQL, tenant_predicate_sql)
        assert tenant_predicate_sql(6) in LIST_CLOSED_SQL
        assert tenant_predicate_sql(5) in LIST_REPORTS_SQL
        assert "team_id = ANY($7::text[])" in LIST_REPORTS_SQL and "LIMIT $4" in LIST_REPORTS_SQL

    async def test_memory_report_repo_prefilter_parity(self):
        from src.state.archive_tenant_filter import build_tenant_filter
        repo = _repo()
        rows = [("r-g", "global", None, None, "global"), ("r-ta", "team", "alpha", None, None),
                ("r-tb", "team", "beta", None, None), ("r-pa", "private", None, "a@x", None),
                ("r-pb", "private", None, "b@x", "private:b@x"),
                ("r-legacy", None, None, None, None)]
        for i, (eid, scope, team, owner, ws) in enumerate(rows):
            await repo.insert_report_if_absent(_report(eid, 10.0 + i, scope=scope, team=team,
                                                       owner=owner, ws=ws))
        mine = build_tenant_filter(principal("a@x", teams=MEMBER), enforced=True)
        got = {r["event_id"] for r in await repo.list_report_meta(limit=50, tenant=mine)}
        assert got == {"r-g", "r-ta", "r-pa", "r-legacy"}
        assert len(await repo.list_report_meta(limit=50)) == 6  # tenant=None -> unfiltered

    async def test_pg_report_repo_pushes_parameterized_tenant_predicate(self):
        from src.state.archive_reports_pg import PgReportArchiveRepository
        from src.state.archive_tenant_filter import build_tenant_filter
        calls: list[tuple] = []

        class _Conn:
            async def fetch(self, sql, *args):
                calls.append((sql, args))
                return []

        class _Acq:
            async def __aenter__(self):
                return _Conn()

            async def __aexit__(self, *exc):
                return False

        repo = PgReportArchiveRepository(SimpleNamespace(acquire=lambda: _Acq()))
        mine = build_tenant_filter(principal("a@x", teams=MEMBER), enforced=True)
        await repo.list_report_meta(limit=7, tenant=mine)
        await repo.list_report_meta(limit=7)
        (sql, args), (_, open_args) = calls
        assert "workspace_id = $8::text" in sql and "a@x" not in sql and "alpha" not in sql
        assert args[3] == 7 and args[4:] == (True, True, ["alpha"], "private:a@x", "a@x")
        assert open_args[4:] == (False, False, [], None, None)


class TestReportRoutesWireTenant:
    async def _seeded_bb(self):
        repo = _repo()
        for i in range(205):  # newer foreign-private reports would starve a Python-only filter
            await repo.insert_report_if_absent(_report(f"r-pb{i}", 2000.0 + i, scope="private",
                                                       owner="b@x", ws="private:b@x"))
        for i in range(2):
            await repo.insert_report_if_absent(_report(f"r-pa{i}", 1000.0 + i, scope="private",
                                                       owner="a@x", ws="private:a@x"))
        bb = make_blackboard(await make_lua_redis(), report_archive_repo=repo)
        return bb, repo

    async def test_list_reports_returns_full_page_for_private_caller(self, monkeypatch):
        import src.routes.reports as reports
        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        monkeypatch.setattr(reports, "is_tenant_iam_active", lambda: True)
        bb, repo = await self._seeded_bb()
        spy = AsyncMock(side_effect=repo.list_report_meta)
        monkeypatch.setattr(repo, "list_report_meta", spy)
        page = await reports.list_reports(_request(), limit=2, offset=0, service=None,
                                          cursor=None, blackboard=bb, caller=principal("a@x"))
        assert [m["event_id"] for m in page["items"]] == ["r-pa1", "r-pa0"]
        assert spy.await_args.kwargs["tenant"].owner_email == "a@x"

    async def test_search_reports_passes_tenant_to_cold_tier(self, monkeypatch):
        import src.routes.reports as reports
        monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")
        monkeypatch.setattr(reports, "is_tenant_iam_active", lambda: True)
        bb, repo = await self._seeded_bb()
        spy = AsyncMock(side_effect=repo.list_report_meta)
        monkeypatch.setattr(repo, "list_report_meta", spy)
        page = await reports.search_reports(
            _request(), cursor=None, limit=2, start_time=None, end_time=None, service=None,
            source=None, domain=None, severity=None, q=None, blackboard=bb,
            caller=principal("a@x"))
        assert [m["event_id"] for m in page["items"]] == ["r-pa1", "r-pa0"]
        assert spy.await_args.kwargs["tenant"].private_workspace_id == "private:a@x"

    async def test_tenancy_inactive_passes_neither_predicate_nor_tenant(self, monkeypatch):
        import src.routes.reports as reports
        monkeypatch.setattr(reports, "is_tenant_iam_active", lambda: False)
        bb = SimpleNamespace(list_reports=AsyncMock(return_value={"items": []}),
                             search_reports=AsyncMock(return_value={"items": []}))
        await reports.list_reports(_request(), limit=5, offset=0, service=None, cursor=None,
                                   blackboard=bb, caller=principal("a@x"))
        assert bb.list_reports.await_args.kwargs == {
            "limit": 5, "offset": 0, "service": None, "cursor": None}
        await reports.search_reports(
            _request(), cursor=None, limit=5, start_time=None, end_time=None, service=None,
            source=None, domain=None, severity=None, q=None, blackboard=bb,
            caller=principal("a@x"))
        assert not {"predicate", "tenant"} & set(bb.search_reports.await_args.kwargs)
