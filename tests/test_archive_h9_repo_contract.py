# BlackBoard/tests/test_archive_h9_repo_contract.py
# @ai-rules:
# 1. [Pattern]: H9 gap 7 -- ONE EventArchiveRepository contract run against both adapters
#    (InMemoryEventArchiveRepository, PgEventArchiveRepository): CAS/doc_version, tri-state get_event,
#    get_doc_versions, get_tenant_stamps, keyset paging + query, tenant prefilter parity, 90d prune.
# 2. [Constraint]: PG leg reuses test_archive_repository.LIVE_PG_URL (skips without it), unique random ids
#    + a unique service per test, and DELETEs its rows on teardown. The PG OUTAGE leg needs no live PG
#    (refused DSN 127.0.0.1:1).
# 3. [Gotcha]: PG prune is global (not service-scoped): assert on OUR rows; PG n >= ours.
from __future__ import annotations

import time
import uuid

import pytest

from tests.archive_dsl import make_event, principal, sut
from tests.test_archive_fixpass_worker import _binary_conv
from tests.test_archive_repository import LIVE_PG_URL

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")  # asyncio_mode=auto (pytest.ini)

SCOPES = {"g": ("global", None, None, "global"), "ta": ("team", "alpha", None, "team:alpha"),
          "tb": ("team", "beta", None, "team:beta"), "pa": ("private", None, "a@x", "private:a@x"),
          "pb": ("private", None, "b@x", "private:b@x"), "legacy": (None, None, None, None)}


class RepoUnderTest:
    """DSL over one adapter: tracks created ids and a per-test service so PG rows never collide."""

    def __init__(self, kind: str, repo) -> None:
        self.kind, self.repo, self.ids = kind, repo, []
        self.svc, self.tag = f"svc-h9-{uuid.uuid4().hex[:10]}", uuid.uuid4().hex[:8]

    def eid(self, name: str) -> str:
        eid = f"evt-h9{self.tag}-{name}"
        self.ids.append(eid)
        return eid

    async def put(self, name: str, *, version: int = 1, closed_at: float = 1_000_000.0,
                  scope: str = "g", **kw) -> bool:
        ws_scope, team, owner, ws = SCOPES[scope]
        return await self.repo.upsert_event(make_event(
            self.eid(name), doc_version=version, closed_at=closed_at, service=self.svc,
            workspace_scope=ws_scope, team_id=team, created_by_email=owner, workspace_id=ws, **kw))

    async def page(self, **kw) -> list[str]:
        return [r["id"] for r in await self.repo.list_closed_summaries(service=self.svc, **kw)]


async def _pg_repo(dsn: str):
    pool = sut("src.state.archive_pool").ArchiveDatabasePool(dsn=dsn, read_only=False)
    return sut("src.state.archive_repo_pg").PgEventArchiveRepository(pool)


@pytest.fixture(params=["memory", "pg"])
async def rut(request):
    if request.param == "memory":
        yield RepoUnderTest("memory", sut("src.state.archive_repo_memory").InMemoryEventArchiveRepository())
        return
    if not LIVE_PG_URL:
        pytest.skip("live PG archive tests need ARCHIVE_TEST_DATABASE_URL/IAM_TEST_DATABASE_URL")
    repo = await _pg_repo(LIVE_PG_URL)
    await repo.ensure_schema()
    world = RepoUnderTest("pg", repo)
    try:
        yield world
    finally:
        async with repo._pool.acquire() as conn:
            await conn.execute("DELETE FROM closed_events WHERE event_id = ANY($1::text[])", world.ids)
        await repo._pool.close()


class TestUpsertAndReads:
    async def test_upsert_is_doc_version_cas(self, rut):
        assert await rut.put("cas", version=1) is True
        assert await rut.put("cas", version=1) is False, "equal version is a stale reject"
        assert await rut.put("cas", version=0) is False
        assert await rut.put("cas", version=2, title="v2") is True
        eid = rut.ids[0]
        assert await rut.repo.get_doc_version(eid) == 2
        res = await rut.repo.get_event(eid)
        assert res.event.doc_version == 2 and res.event.title == "v2"

    async def test_get_event_found_and_absent(self, rut):
        models = sut("src.state.archive_models")
        await rut.put("found", version=3, closed_at=1234.5)
        found = await rut.repo.get_event(rut.ids[0])
        assert found.status == models.ColdLookupStatus.FOUND
        assert (found.event.id, found.event.doc_version, found.event.closed_at) == (rut.ids[0], 3, 1234.5)
        absent = await rut.repo.get_event(rut.eid("missing"))
        assert absent.status == models.ColdLookupStatus.ABSENT and absent.event is None

    async def test_get_doc_versions_omits_missing_ids(self, rut):
        await rut.put("one", version=4)
        await rut.put("two", version=7)
        one, two, ghost = rut.ids[0], rut.ids[1], rut.eid("ghost")
        assert await rut.repo.get_doc_versions([one, two, ghost]) == {one: 4, two: 7}
        assert await rut.repo.get_doc_versions([]) == {}

    async def test_get_tenant_stamps_returns_six_stamp_columns(self, rut):
        await rut.put("stamp", scope="ta", source="slack")
        await rut.put("legacy", scope="legacy")
        stamp, legacy = rut.ids[0], rut.ids[1]
        got = await rut.repo.get_tenant_stamps([stamp, legacy, rut.eid("ghost")])
        assert got[stamp] == {"workspace_scope": "team", "team_id": "alpha", "workspace_id": "team:alpha",
                              "created_by_email": None, "source": "slack", "service": rut.svc}
        assert got[legacy]["workspace_scope"] is None and set(got) == {stamp, legacy}


class TestListClosedSummaries:
    async def test_keyset_paging_is_newest_first_without_gaps_or_dups(self, rut):
        for name, score in [("a", 5000.0), ("b", 4000.0), ("c", 4000.0), ("d", 3000.0), ("e", 2000.0)]:
            await rut.put(name, closed_at=score)
        expected = [rut.eid(n) for n in ("a", "c", "b", "d", "e")]  # tie on 4000 -> id DESC
        seen, cursor = [], {}
        for _ in range(3):
            rows = await rut.repo.list_closed_summaries(service=rut.svc, limit=2, **cursor)
            seen += [r["id"] for r in rows]
            if rows:
                cursor = {"before_score": rows[-1]["closed_score"], "before_id": rows[-1]["id"]}
        assert seen == expected
        assert await rut.page(limit=2, **cursor) == []

    async def test_query_filters_case_insensitively(self, rut):
        await rut.put("hit", title="Rollout NEEDLE stalled")
        await rut.put("miss", title="unrelated")
        assert await rut.page(query="needle") == [rut.ids[0]]

    @pytest.mark.parametrize("who,scope,team,expected", [
        ("admin", None, None, {"g", "ta", "tb", "pa", "pb", "legacy"}),
        ("a", None, None, {"g", "ta", "pa", "legacy"}),
        ("b", None, None, {"g", "pb", "legacy"}),
        ("a", "team", "beta", {"tb", "legacy"}),
        ("a", "private", None, {"pa", "legacy"}),
        ("a", "global", None, {"g", "legacy"}),
        ("a", "bogus", None, {"legacy"}),
    ])
    async def test_tenant_prefilter_parity(self, rut, who, scope, team, expected):
        build = sut("src.state.archive_tenant_filter").build_tenant_filter
        for i, name in enumerate(SCOPES):
            await rut.put(name, closed_at=1000.0 + i, scope=name)
        caller = {"admin": principal("root@x", admin=True),
                  "a": principal("a@x", teams=(("alpha", "member"),)), "b": principal("b@x")}[who]
        tenant = build(caller, enforced=True, scope=scope, team_id=team)
        names = {i.rsplit("-", 1)[1] for i in await rut.page(limit=50, tenant=tenant)}
        assert names == expected


class TestPruneBinaryPayloads:
    async def test_prunes_only_old_binary_rows_once(self, rut):
        models = sut("src.state.archive_models")
        await rut.put("old", closed_at=time.time() - 100 * 86400, conversation=_binary_conv())
        await rut.put("new", closed_at=time.time() - 3600, conversation=_binary_conv())
        await rut.put("text", closed_at=time.time() - 100 * 86400)
        old, new, _ = rut.ids[:3]
        n = await rut.repo.prune_binary_payloads(older_than_s=90 * 86400, limit=1000)
        assert n == 1 if rut.kind == "memory" else n >= 1
        pruned = (await rut.repo.get_event(old)).event.model_dump()
        assert pruned["binary_pruned_at"] and not models.has_binary_payloads(pruned)
        assert [a["name"] for a in pruned["conversation"][0]["attachments"]] == ["a.png", "n.txt"]
        assert models.has_binary_payloads((await rut.repo.get_event(new)).event)
        summary = {r["id"]: r for r in await rut.repo.list_closed_summaries(service=rut.svc)}
        assert summary[old]["binary_pruned_at"] and summary[new]["binary_pruned_at"] is None
        await rut.repo.prune_binary_payloads(older_than_s=90 * 86400, limit=1000)
        again = (await rut.repo.get_event(old)).event
        assert again.binary_pruned_at == pruned["binary_pruned_at"], "already-pruned rows are skipped"


@pytest.fixture(params=["memory", "pg"])
async def down_repo(request):
    if request.param == "memory":
        repo = sut("src.state.archive_repo_memory").InMemoryEventArchiveRepository()
        repo.available = False
        yield repo
        return
    repo = await _pg_repo("postgresql://h9:h9@127.0.0.1:1/none")
    yield repo
    await repo._pool.close()


class TestOutageContract:
    async def test_reads_are_unavailable_never_absent_and_writes_raise(self, down_repo):
        models = sut("src.state.archive_models")
        res = await down_repo.get_event("evt-h9down01")
        assert res.status == models.ColdLookupStatus.UNAVAILABLE and res.event is None
        for call in (lambda: down_repo.upsert_event(make_event("evt-h9down01", doc_version=1)),
                     lambda: down_repo.get_doc_versions(["evt-h9down01"]),
                     lambda: down_repo.get_tenant_stamps(["evt-h9down01"]),
                     lambda: down_repo.list_closed_summaries(limit=5),
                     lambda: down_repo.prune_binary_payloads(older_than_s=1.0)):
            with pytest.raises(models.ArchiveUnavailableError):
                await call()
