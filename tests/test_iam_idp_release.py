# BlackBoard/tests/test_iam_idp_release.py
# @ai-rules:
# 1. [Purpose]: Regression tests for IdP release-on-empty-groups and team member auto-pre-provisioning routes.
# 2. [Constraint]: <= 250L; covers InMemoryIAMRepository parity, PG-SQL mock execution, and FastAPI route behavior.
"""Regression specs for IdP lock release when team idp_groups is empty and reconcile filtering."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import pytest

from src.iam.memory_repo import InMemoryIAMRepository
from src.iam.models import IdpManagedError
from src.iam.records import TeamMemberRecord
from src.iam.repository import PostgresIAMRepository

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")
_NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


class _FakeConn:
    """Minimal asyncpg connection mock recording SQL queries and serving scripted responses."""

    def __init__(self, *, team_row: dict[str, Any] | None = None, member_row: dict[str, Any] | None = None, t_groups: Any = None, admin_count: int = 0) -> None:
        self.calls: list[tuple[str, str, tuple[Any, ...]]] = []
        self.team_row = team_row or {"slug": "t1", "name": "T1", "description": "", "idp_groups": [], "created_at": _NOW, "slack_channel_id": None}
        self.member_row = member_row
        self.t_groups = t_groups
        self.admin_count = admin_count

    @asynccontextmanager
    async def transaction(self):
        yield self

    async def execute(self, sql: str, *args: Any) -> str:
        self.calls.append(("execute", sql, args))
        return "OK"

    async def fetchval(self, sql: str, *args: Any) -> Any:
        self.calls.append(("fetchval", sql, args))
        if "COUNT(*)" in sql:
            return self.admin_count
        if "SELECT idp_groups FROM teams" in sql:
            return self.t_groups
        return None

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        self.calls.append(("fetchrow", sql, args))
        if "FROM team_memberships" in sql and "FOR UPDATE" in sql:
            return self.member_row
        if "INSERT INTO team_memberships" in sql:
            return {"team_slug": args[0], "user_email": args[1], "role": args[2], "source": args[3], "granted_by": args[4], "created_at": _NOW}
        if "FROM teams WHERE slug" in sql or "UPDATE teams SET" in sql:
            return {**self.team_row, "idp_groups": args[3] if "UPDATE teams SET" in sql else self.team_row["idp_groups"]}
        return None

    async def fetch(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        self.calls.append(("fetch", sql, args))
        return []


class _FakePool:
    def __init__(self, conn: _FakeConn) -> None:
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn

    def record_success(self) -> None:
        pass


class TestInMemoryIdpRelease:
    @pytest.mark.asyncio
    async def test_orphan_idp_row_releases_to_manual_on_downgrade_and_promotion(self):
        repo = InMemoryIAMRepository()
        for em in ("alice@redhat.com", "bob@redhat.com", "admin@redhat.com"):
            await repo.upsert_jit_user(email=em, display_name=em, full_name=em)
        await repo.create_team(slug="t-empty", name="Empty", idp_groups=[], actor_email="admin@redhat.com")
        repo._store.memberships[("t-empty", "alice@redhat.com")] = TeamMemberRecord("t-empty", "alice@redhat.com", "member", "idp", "idp_sync", _NOW)
        repo._store.memberships[("t-empty", "bob@redhat.com")] = TeamMemberRecord("t-empty", "bob@redhat.com", "member", "idp", "idp_sync", _NOW)

        downgraded = await repo.upsert_membership(team_slug="t-empty", user_email="alice@redhat.com", role="viewer", source="manual", actor_email="admin@redhat.com")
        assert downgraded.role == "viewer" and downgraded.source == "manual"

        promoted = await repo.upsert_membership(team_slug="t-empty", user_email="bob@redhat.com", role="maintainer", source="manual", actor_email="admin@redhat.com")
        assert promoted.role == "maintainer" and promoted.source == "manual"

    @pytest.mark.asyncio
    async def test_active_idp_groups_still_blocks_viewer_downgrade(self):
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="alice@redhat.com", display_name="A", full_name="A")
        await repo.upsert_jit_user(email="admin@redhat.com", display_name="Adm", full_name="Adm")
        await repo.create_team(slug="t-idp", name="IdP", idp_groups=["grp-a"], actor_email="admin@redhat.com")
        await repo.reconcile_idp_memberships("alice@redhat.com", ["t-idp"], [])

        with pytest.raises(IdpManagedError):
            await repo.upsert_membership(team_slug="t-idp", user_email="alice@redhat.com", role="viewer", source="manual", actor_email="admin@redhat.com")

    @pytest.mark.asyncio
    async def test_update_team_none_or_non_empty_preserves_idp_memberships(self):
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="alice@redhat.com", display_name="A", full_name="A")
        await repo.upsert_jit_user(email="admin@redhat.com", display_name="Adm", full_name="Adm")
        await repo.create_team(slug="t-idp", name="IdP", idp_groups=["grp-a"], actor_email="admin@redhat.com")
        await repo.reconcile_idp_memberships("alice@redhat.com", ["t-idp"], [])

        await repo.update_team(slug="t-idp", name="IdP Renamed", idp_groups=None, actor_email="admin@redhat.com")
        await repo.update_team(slug="t-idp", idp_groups=["other-group"], actor_email="admin@redhat.com")
        members = await repo.list_team_members("t-idp")
        assert len(members) == 1 and members[0].user_email == "alice@redhat.com" and members[0].source == "idp"
        audit = await repo.list_audit_log()
        assert any(a.action == "update_team" and a.detail.get("idp_groups") == {"old": ["grp-a"], "new": ["other-group"]} for a in audit)

    @pytest.mark.asyncio
    async def test_reconcile_skips_team_with_empty_idp_groups(self):
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="alice@redhat.com", display_name="A", full_name="A")
        await repo.create_team(slug="t-empty", name="Empty", idp_groups=[], actor_email="system")
        await repo.reconcile_idp_memberships("alice@redhat.com", ["t-empty"], [])
        assert await repo.list_team_members("t-empty") == []


class TestPostgresSqlMockIdpRelease:
    @pytest.mark.asyncio
    async def test_pg_orphan_idp_row_releases_to_manual_on_viewer_and_maintainer(self):
        for target_role in ("viewer", "maintainer"):
            conn = _FakeConn(member_row={"role": "member", "source": "idp"}, t_groups=[])
            repo = PostgresIAMRepository(_FakePool(conn))  # type: ignore[arg-type]
            rec = await repo.upsert_membership(team_slug="t1", user_email="alice@redhat.com", role=target_role, source="manual", actor_email="admin@redhat.com")
            assert rec.role == target_role and rec.source == "manual"
            ins = [args for kind, sql, args in conn.calls if kind == "fetchrow" and "INSERT INTO team_memberships" in sql]
            assert ins and ins[0][3] == "manual"

    @pytest.mark.asyncio
    async def test_pg_non_empty_idp_groups_blocks_viewer_downgrade(self):
        conn = _FakeConn(member_row={"role": "member", "source": "idp"}, t_groups=["grp-a"])
        repo = PostgresIAMRepository(_FakePool(conn))  # type: ignore[arg-type]
        with pytest.raises(IdpManagedError):
            await repo.upsert_membership(team_slug="t1", user_email="alice@redhat.com", role="viewer", source="manual", actor_email="admin@redhat.com")

    @pytest.mark.asyncio
    async def test_pg_update_team_none_or_non_empty_skips_idp_purge(self):
        for groups in (None, ["other-group"]):
            conn = _FakeConn(team_row={"slug": "t1", "name": "T1", "description": "", "idp_groups": ["grp-a"], "created_at": _NOW, "slack_channel_id": None})
            repo = PostgresIAMRepository(_FakePool(conn))  # type: ignore[arg-type]
            await repo.update_team(slug="t1", name="T1-New", idp_groups=groups, actor_email="admin@redhat.com")
            sqls = [sql for _, sql, _ in conn.calls]
            assert not any("DELETE FROM team_memberships" in s or "UPDATE team_memberships" in s for s in sqls)
        audit_args = [args for kind, sql, args in conn.calls if kind == "execute" and "INSERT INTO iam_audit_log" in sql]
        assert audit_args and audit_args[-1][4] == {"idp_groups": {"old": ["grp-a"], "new": ["other-group"]}}

    @pytest.mark.asyncio
    async def test_pg_reconcile_filters_empty_idp_groups_in_sql(self):
        conn = _FakeConn()
        repo = PostgresIAMRepository(_FakePool(conn))  # type: ignore[arg-type]
        await repo.reconcile_idp_memberships("alice@redhat.com", ["t1"], [])
        ins_sqls = [sql for kind, sql, _ in conn.calls if kind == "fetch" and "INSERT INTO team_memberships" in sql]
        assert len(ins_sqls) == 1 and "jsonb_array_length(t.idp_groups) > 0" in ins_sqls[0]


@asynccontextmanager
async def _iam_http_client(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    import fakeredis.aioredis
    from httpx import ASGITransport, AsyncClient
    from src import auth
    from src.iam.cache import RedisAuthzCache
    from src.iam.reconciler import JITIdentityReconciler
    from src.iam.runtime import reset_iam_runtime, set_iam_runtime
    from src.main import app

    monkeypatch.setenv("IAM_ENABLED", "true")
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda _tok: {"sub": "admin@redhat.com", "email": "admin@redhat.com", "name": "Admin", "groups": []})

    repo = InMemoryIAMRepository()
    await repo.upsert_jit_user(email="admin@redhat.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
    await repo.create_team(slug="t-alpha", name="Alpha", idp_groups=[], actor_email="admin@redhat.com")

    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
    gate = MagicMock()
    gate.get_user_group_snapshot = MagicMock(return_value=(frozenset(), frozenset(), True))
    cache = RedisAuthzCache(redis, JITIdentityReconciler(repo, group_provider=gate), pool=pool, ttl_s=60, micro_ttl_s=5.0)
    set_iam_runtime(pool=pool, repo=repo, cache=cache, ocp_group_gate=gate)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, repo, {"Authorization": "Bearer test-jwt"}
    finally:
        reset_iam_runtime()
        await redis.aclose()


class TestTeamMemberAutoPreProvisioning:
    @pytest.mark.asyncio
    async def test_put_member_preprovisions_unknown_user_on_existing_team(self, monkeypatch):
        async with _iam_http_client(monkeypatch) as (client, repo, hdr):
            resp = await client.put("/api/iam/teams/t-alpha/members/newcomer@redhat.com", json={"role": "member"}, headers=hdr)
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["source"] == "manual" and body["role"] == "member" and body["user_email"] == "newcomer@redhat.com"
            user = await repo.fetch_principal("newcomer@redhat.com")
            assert user is not None
            assert user.is_platform_admin is False
            assert user.onboarding_completed_at is None

    @pytest.mark.asyncio
    async def test_put_member_nonexistent_team_returns_404_without_orphan_user(self, monkeypatch):
        async with _iam_http_client(monkeypatch) as (client, repo, hdr):
            resp = await client.put("/api/iam/teams/no-such-team/members/ghost@redhat.com", json={"role": "member"}, headers=hdr)
            assert resp.status_code == 404, resp.text
            assert await repo.fetch_principal("ghost@redhat.com") is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_email", ["@bad", "bad@", "a b@redhat.com"])
    async def test_put_member_invalid_email_returns_400(self, monkeypatch, bad_email):
        async with _iam_http_client(monkeypatch) as (client, _repo, hdr):
            resp = await client.put(f"/api/iam/teams/t-alpha/members/{bad_email}", json={"role": "member"}, headers=hdr)
            assert resp.status_code == 400, resp.text

