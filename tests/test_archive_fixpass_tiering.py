# BlackBoard/tests/test_archive_fixpass_tiering.py
# @ai-rules:
# 1. [Pattern]: VMER-2983 fix pass A (cluster D) acceptance: M1 tri-state follow-up refusal,
#    M2 cold-list tenant prefilter (SQL + memory parity), M3 batched journal stamps,
#    M6 event-id validation.
# 2. [Constraint]: Real BlackboardState over LuaCompatFakeRedis + in-memory archive repo; no PG.
# 3. [Gotcha]: cold reads need ARCHIVE_READ_ENABLED=true; tenancy toggled by patching
#    is_tenancy_enforced where looked up (src.iam.runtime / tenant_http_helpers / queue).
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from src import auth
from tests.archive_dsl import make_blackboard, make_event, make_lua_redis, principal, seed_event

pytestmark = pytest.mark.asyncio


@pytest.fixture
def cold_on(monkeypatch):
    monkeypatch.setenv("ARCHIVE_READ_ENABLED", "true")


def _mem_repo(*, available: bool = True):
    from src.state.archive_repo_memory import InMemoryEventArchiveRepository
    repo = InMemoryEventArchiveRepository()
    repo.available = available
    return repo


async def _bb(repo=None):
    return make_blackboard(await make_lua_redis(), event_archive_repo=repo)


async def _asgi(bb, method: str, url: str, **kw):
    with patch("src.main.lifespan") as lifespan:
        lifespan.return_value.__aenter__ = AsyncMock()
        lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app
        orig_bb, orig_brain = dependencies._blackboard, dependencies._brain
        dependencies._blackboard, dependencies._brain = bb, None
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                return await client.request(method, url, **kw)
        finally:
            dependencies._blackboard, dependencies._brain = orig_bb, orig_brain


# ------------------------------------------------------------------- M1: tri-state lookup
class TestM1ArchiveUnavailableRefusesFollowup:
    async def test_lookup_is_unavailable_and_get_event_still_collapses_to_none(self, cold_on):
        from src.state.archive_models import ColdLookupStatus
        bb = await _bb(_mem_repo(available=False))
        assert (await bb.get_event_lookup("evt-archived1")).status == ColdLookupStatus.UNAVAILABLE
        assert await bb.get_event("evt-archived1") is None
        assert not bb.__dict__.get("_archive_neg_cache")  # UNAVAILABLE never neg-cached

    async def test_chat_reply_to_archived_parent_during_outage_is_503_no_new_event(self, cold_on):
        bb = await _bb(_mem_repo(available=False))
        body = {"message": "any update?", "event_id": "evt-archived1"}
        with patch.object(bb, "create_event", AsyncMock(return_value="evt-orphan")) as create:
            resp = await _asgi(bb, "POST", "/chat/", json=body)
        assert resp.status_code == 503
        assert resp.json()["detail"] == "archive_unavailable"
        create.assert_not_awaited()

    async def test_chat_reply_to_absent_id_still_falls_back_to_new_event(self, cold_on):
        bb = await _bb(_mem_repo(available=True))
        with patch.object(bb, "create_event", AsyncMock(return_value="evt-new0001")) as create:
            body = {"message": "hello", "event_id": "evt-missing1"}
            resp = await _asgi(bb, "POST", "/chat/", json=body)
        assert resp.status_code == 200, resp.text
        assert resp.json()["event_id"] == "evt-new0001"
        create.assert_awaited_once()

    async def test_ws_reply_during_outage_errors_archive_unavailable_no_new_event(self, cold_on):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        bb = await _bb(_mem_repo(available=False))
        brain = MagicMock(clear_waiting=MagicMock(), resume_if_parked=AsyncMock(return_value=False),
                          enqueue_for_processing=MagicMock())
        adapter = DashboardWSAdapter(brain=brain, blackboard=bb, auth_enabled=False)
        ws = AsyncMock()
        user = auth.UserContext(user_id="u1", display_name="dev@example.com",
                                email="dev@example.com")
        msg = {"event_id": "evt-archived1", "message": "hi"}
        with patch.object(bb, "create_event", AsyncMock()) as create, \
                patch.object(bb, "append_turn", AsyncMock()) as append:
            await adapter._handle_user_message(ws, msg, user)
        create.assert_not_awaited()
        append.assert_not_awaited()
        frames = [c.args[0] for c in ws.send_json.await_args_list if c.args]
        assert frames and frames[-1]["type"] == "error"
        assert frames[-1]["kind"] == "archive_unavailable"

    async def test_get_queue_event_is_503_on_outage_and_404_when_absent(self, cold_on):
        down = await _asgi(await _bb(_mem_repo(available=False)), "GET", "/queue/evt-archived1")
        assert down.status_code == 503 and down.json()["detail"] == "archive_unavailable"
        absent = await _asgi(await _bb(_mem_repo(available=True)), "GET", "/queue/evt-archived1")
        assert absent.status_code == 404


# ------------------------------------------------------------------- M6: id validation
class TestM6EventIdValidation:
    @pytest.mark.parametrize("bad", ["bad id", "a" * 65, "evt-1\nx", "../etc", ""])
    async def test_invalid_id_is_absent_without_cold_query(self, cold_on, bad):
        from src.state.archive_models import ColdLookupStatus
        from tests.archive_dsl import FakeColdRepo
        repo = FakeColdRepo("UNAVAILABLE")
        bb = await _bb(repo)
        assert (await bb.get_event_lookup(bad)).status == ColdLookupStatus.ABSENT
        assert repo.calls == 0

    async def test_valid_id_reaches_cold_tier(self, cold_on):
        from tests.archive_dsl import FakeColdRepo
        repo = FakeColdRepo("ABSENT")
        bb = await _bb(repo)
        assert await bb.get_event("evt-ok_1-A") is None
        assert repo.calls == 1

    async def test_tenant_stamps_never_send_invalid_ids_to_cold_tier(self, cold_on):
        repo = _mem_repo()
        bb = await _bb(repo)
        with patch.object(repo, "get_tenant_stamps", AsyncMock(return_value={})) as cold:
            assert await bb.get_tenant_stamps(["bad id", "x" * 65]) == {}
            cold.assert_not_awaited()
            await bb.get_tenant_stamps(["bad id", "evt-ok1"])
        cold.assert_awaited_once_with(["evt-ok1"])

    async def test_chat_event_id_over_64_chars_is_422(self):
        bb = AsyncMock()
        resp = await _asgi(bb, "POST", "/chat/", json={"message": "hi", "event_id": "e" * 65})
        assert resp.status_code == 422
        bb.get_event.assert_not_called()
        bb.create_event.assert_not_called()


# ------------------------------------------------------------------- M2: cold list prefilter
def _closed(eid: str, closed_at: float, *, scope=None, team=None, owner=None, ws=None):
    return make_event(eid, closed_at=closed_at, workspace_scope=scope, team_id=team,
                      created_by_email=owner, workspace_id=ws, doc_version=1)


async def _seed_scopes(repo):
    rows = [("evt-g", "global", None, None, "global"),
            ("evt-ta", "team", "alpha", None, "team:alpha"),
            ("evt-tb", "team", "beta", None, "team:beta"),
            ("evt-pa", "private", None, "a@x", "private:a@x"),
            ("evt-pb", "private", None, "b@x", "private:b@x"),
            ("evt-legacy", None, None, None, None)]
    for i, (eid, scope, team, owner, ws) in enumerate(rows):
        await repo.upsert_event(_closed(eid, 100.0 + i, scope=scope, team=team, owner=owner, ws=ws))


class TestM2ColdListTenantPrefilter:
    async def test_build_tenant_filter_cases(self):
        from src.state.archive_tenant_filter import ArchiveTenantFilter, build_tenant_filter
        member = principal("A@X ", teams=(("alpha", "member"),))
        assert build_tenant_filter(member, enforced=False) is None
        assert build_tenant_filter(principal("root@x", admin=True), enforced=True) is None
        glass = SimpleNamespace(email="z@x", iam_degraded=True, break_glass_eligible=True)
        assert build_tenant_filter(glass, enforced=True) is None
        assert build_tenant_filter(member, enforced=True) == ArchiveTenantFilter(
            True, ("alpha",), "private:a@x", "a@x")
        assert build_tenant_filter(member, enforced=True, scope="team", team_id="alpha") == \
            ArchiveTenantFilter(False, ("alpha",))
        assert build_tenant_filter(member, enforced=True, scope="private") == \
            ArchiveTenantFilter(False, (), "private:a@x", "a@x")

    async def test_memory_repo_prefilter_parity(self):
        from src.state.archive_tenant_filter import build_tenant_filter
        repo = _mem_repo()
        await _seed_scopes(repo)
        member = principal("a@x", teams=(("alpha", "member"),))
        mine = build_tenant_filter(member, enforced=True)
        rows = await repo.list_closed_summaries(limit=50, tenant=mine)
        assert {r["id"] for r in rows} == {"evt-g", "evt-ta", "evt-pa", "evt-legacy"}
        team = build_tenant_filter(member, enforced=True, scope="team", team_id="beta")
        team_rows = await repo.list_closed_summaries(tenant=team)
        assert {r["id"] for r in team_rows} == {"evt-tb", "evt-legacy"}
        assert len(await repo.list_closed_summaries(limit=50)) == 6  # tenant=None -> unfiltered

    async def test_pg_repo_pushes_parameterized_tenant_predicate(self):
        from src.state.archive_repo_pg import PgEventArchiveRepository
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

        repo = PgEventArchiveRepository(SimpleNamespace(acquire=lambda: _Acq()))
        member = principal("a@x", teams=(("alpha", "member"),))
        await repo.list_closed_summaries(limit=7, tenant=build_tenant_filter(member, enforced=True))
        await repo.list_closed_summaries(limit=7)
        (sql, args), (_, open_args) = calls
        assert "workspace_scope = 'team' AND team_id = ANY($8::text[])" in sql
        assert "workspace_id = $9::text" in sql and "$10::text" in sql
        assert "a@x" not in sql and "alpha" not in sql
        assert args[4] == 7 and args[5:] == (True, True, ["alpha"], "private:a@x", "a@x")
        assert open_args[5:] == (False, False, [], None, None)

    async def test_closed_list_returns_full_page_for_private_caller(self, cold_on, monkeypatch):
        """205 newer foreign-private rows must not starve the caller's own rows (short page)."""
        import src.routes.queue as queue
        import src.routes.tenant_http_helpers as helpers
        monkeypatch.setattr(helpers, "is_tenancy_enforced", lambda: True)
        monkeypatch.setattr(queue, "is_tenant_iam_active", lambda: True)
        repo = _mem_repo()
        for i in range(205):
            await repo.upsert_event(_closed(f"evt-pb{i}", 2000.0 + i, scope="private", owner="b@x",
                                            ws="private:b@x"))
        for i in range(2):
            await repo.upsert_event(_closed(f"evt-pa{i}", 1000.0 + i, scope="private", owner="a@x",
                                            ws="private:a@x"))
        bb = await _bb(repo)
        spy = AsyncMock(side_effect=repo.list_closed_summaries)
        request = Request({"type": "http", "headers": [], "query_string": b""})
        with patch.object(repo, "list_closed_summaries", spy):
            rows = await queue.list_closed_events(request, limit=2, blackboard=bb,
                                                  caller=principal("a@x"))
        assert [r["id"] for r in rows] == ["evt-pa1", "evt-pa0"]
        assert spy.await_args.kwargs["tenant"].owner_email == "a@x"


# ------------------------------------------------------------------- M3: batched journal
async def _journal_bb(monkeypatch):
    import src.iam.runtime as runtime
    monkeypatch.setattr(runtime, "is_tenancy_enforced", lambda: True)
    bb = await _bb()
    for eid, scope, team, owner, ws in [("evt-jg", "global", None, None, "global"),
                                        ("evt-jt", "team", "alpha", None, "team:alpha"),
                                        ("evt-jp", "private", None, "b@x", "private:b@x")]:
        await seed_event(bb.redis, eid, status="active", workspace_scope=scope, team_id=team,
                         created_by_email=owner, workspace_id=ws)
    for svc, eids in (("svc-a", ("evt-jg", "evt-jp")), ("svc-b", ("evt-jt", "evt-jzz"))):
        for eid in eids:
            line = f"[2026-01-01 00:00] [{eid}] note {eid}"
            await bb.redis.rpush(f"{bb.JOURNAL_PREFIX}{svc}", line)
    return bb


class TestM3BatchedJournalStamps:
    async def test_get_journal_uses_one_batched_stamp_call(self, monkeypatch):
        bb = await _journal_bb(monkeypatch)
        caller = principal("a@x", teams=(("alpha", "member"),))
        spy = AsyncMock(side_effect=bb.get_tenant_stamps)
        no_reads = AsyncMock(side_effect=AssertionError("per-entry read"))
        with patch.object(bb, "get_tenant_stamps", spy), patch.object(bb, "get_event", no_reads):
            out = await bb.get_journal("svc-a", include_private_general=True, caller=caller)
        assert out == ["[2026-01-01 00:00] [evt-jg] note evt-jg"]
        spy.assert_awaited_once()
        assert sorted(spy.await_args.args[0]) == ["evt-jg", "evt-jp"]

    async def test_recent_journal_uses_one_batched_stamp_call_across_services(self, monkeypatch):
        bb = await _journal_bb(monkeypatch)
        caller = principal("a@x", teams=(("alpha", "member"),))
        spy = AsyncMock(side_effect=bb.get_tenant_stamps)
        no_reads = AsyncMock(side_effect=AssertionError("per-entry read"))
        with patch.object(bb, "get_tenant_stamps", spy), patch.object(bb, "get_event", no_reads):
            out = await bb.get_recent_journal_entries(include_private_general=True, caller=caller)
        assert sorted(out) == ["[svc-a] [2026-01-01 00:00] [evt-jg] note evt-jg",
                               "[svc-b] [2026-01-01 00:00] [evt-jt] note evt-jt"]
        spy.assert_awaited_once()

    async def test_no_prefetch_io_without_caller_or_viewer(self, monkeypatch):
        bb = await _journal_bb(monkeypatch)
        with patch.object(bb, "get_tenant_stamps", AsyncMock()) as stamps:
            out = await bb.get_journal("svc-b", include_private_general=True)
        stamps.assert_not_awaited()
        assert len(out) == 2
