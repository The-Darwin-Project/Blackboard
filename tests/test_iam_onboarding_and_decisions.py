# BlackBoard/tests/test_iam_onboarding_and_decisions.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for PR 2 onboarding, schema v2, 4-hop display_name, R-1/R-2/T-7, request decisions, and PR #364 carry-forwards (T-1..T-8).
# 2. [Pattern]: Layer 3 drivers wrap Live PG16 asyncpg, InMemoryIAMRepository, RedisAuthzCache, and IamHttpDriver; imports PR 2 modules lazily.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for PR 2 Dual-Surface Onboarding, Schema v2, Decisions, and R-1/R-2 Hardening (T-1..T-8)."""
from __future__ import annotations

import asyncio, os, time
from dataclasses import replace as dc_replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import asyncpg, fakeredis.aioredis, pytest
from httpx import ASGITransport, AsyncClient

from src import auth

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent
IAM_TEST_DB_URL = os.getenv("IAM_TEST_DATABASE_URL", "")


def _require_pg16() -> str:
    url = os.getenv("IAM_TEST_DATABASE_URL", "") or IAM_TEST_DB_URL
    if not url:
        if os.getenv("CI"):
            pytest.fail("IAM_TEST_DATABASE_URL must be set in CI")
        pytest.skip("IAM_TEST_DATABASE_URL not set")
    return url


def _jwt_headers(monkeypatch, email: str, *, name: str = "Ada", groups: list[str] | None = None) -> dict[str, str]:
    claims = {"sub": email, "email": email, "name": name, "preferred_username": name.lower().replace(" ", ""), "groups": groups or [], "exp": time.time() + 3600}
    reg = getattr(monkeypatch, "_darwin_jwt_reg", None)
    if reg is None:
        reg = {}
        setattr(monkeypatch, "_darwin_jwt_reg", reg)
    tok = f"test-jwt-{len(reg)}"
    reg[tok] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(reg[t]))
    return {"Authorization": f"Bearer {tok}"}


class IamHttpDriver:
    """Layer 3: AsyncClient protocol driver over src.main.app with IAM runtime."""

    def __init__(self, *, healthy_pool: bool = True, use_pg_repo: Any = None) -> None:
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        self._reset, self._set_runtime = reset_iam_runtime, set_iam_runtime
        self.repo = use_pg_repo if use_pg_repo is not None else InMemoryIAMRepository()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.pool = SimpleNamespace(is_healthy=healthy_pool, health_snapshot=lambda: {"healthy": self.pool.is_healthy})
        self.gate = MagicMock()
        self.gate.set_extra_lookup_groups, self.gate.request_refresh = MagicMock(), MagicMock()
        self.gate.get_user_group_snapshot = MagicMock(return_value=(frozenset(), frozenset(), True))
        self.reconciler = JITIdentityReconciler(self.repo, group_provider=self.gate)
        self.cache = RedisAuthzCache(self.redis, self.reconciler, pool=self.pool, ttl_s=60, micro_ttl_s=5.0)

    async def __aenter__(self):
        self._set_runtime(pool=self.pool, repo=self.repo, cache=self.cache, ocp_group_gate=self.gate)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self._reset()
        await self.redis.aclose()

    def client(self) -> AsyncClient:
        from src.main import app
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class SpyNotifier:
    """Layer 3: In-memory IamNotifierPort spy recording fan-out calls."""

    def __init__(self) -> None:
        self.join_created: list[tuple[Any, list[str], str]] = []
        self.join_decided: list[Any] = []
        self.assist_created: list[tuple[Any, list[str], str]] = []
        self.assist_resolved: list[Any] = []
        self.closed = False

    async def notify_join_request_created(self, record: Any, recipient_emails: list[str], *, requester_display_name: str = "") -> None:
        self.join_created.append((record, list(recipient_emails), requester_display_name))

    async def notify_join_request_decided(self, record: Any) -> None: self.join_decided.append(record)
    async def notify_assistance_created(self, record: Any, recipient_emails: list[str], *, requester_display_name: str = "") -> None:
        self.assist_created.append((record, list(recipient_emails), requester_display_name))

    async def notify_assistance_resolved(self, record: Any) -> None: self.assist_resolved.append(record)
    async def close(self) -> None: self.closed = True


async def _open_clean_pg():
    from src.iam.pool import IAMDatabasePool
    from src.iam.repository import PostgresIAMRepository

    pool = IAMDatabasePool(dsn=_require_pg16(), acquire_timeout=2.0)
    await pool.connect()
    repo = PostgresIAMRepository(pool)
    await repo.ensure_schema()
    async with pool.acquire() as conn:
        await conn.execute("TRUNCATE TABLE iam_audit_log, argocd_instance_seed_meta, argocd_instances, team_resource_bindings, assistance_requests, team_join_requests, team_memberships, workspaces, teams, users CASCADE")
    return pool, repo


async def _driver_for(backend: str):
    if backend == "pg16":
        pool, repo = await _open_clean_pg()
        return pool, IamHttpDriver(use_pg_repo=repo)
    return None, IamHttpDriver()


class TestT1GraphifyCorpusHeadroom:
    """Layer 1: T-1 — .graphifyignore excludes brain_skills and bounds corpus <= 500 files / < 500k words."""

    def test_t1_graphify_detect_within_budget_and_patterns_intact(self):
        from graphify.detect import detect
        from tests.test_graphify_ci_integration import GRAPHIFYIGNORE_PATH, REQUIRED_GRAPHIFYIGNORE_PATTERNS, _graphifyignore_lines

        assert GRAPHIFYIGNORE_PATH.is_file()
        lines = set(_graphifyignore_lines())
        missing = [p for p in REQUIRED_GRAPHIFYIGNORE_PATTERNS if p not in lines]
        assert not missing, f"Missing required .graphifyignore patterns: {missing}"
        assert "src/agents/brain_skills/**" in lines
        scan = detect(REPO_ROOT)
        assert scan["total_files"] <= 500 and scan["total_words"] < 500_000 and scan.get("warning") is None


class TestT2PR364CarryForwards:
    """Layer 1: T-2 — stale IdP admin revoke with empty OBS_ADMIN_GROUPS, groups=null, and FK 404 masking."""

    @pytest.mark.asyncio
    async def test_t2_reconciler_revokes_stale_idp_admin_when_obs_admin_groups_empty(self, monkeypatch):
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="manual-admin@example.com", display_name="Manual", full_name="Manual", is_platform_admin=True, is_platform_admin_source="manual")
        await repo.upsert_jit_user(email="stale-idp@example.com", display_name="Stale", full_name="Stale", is_platform_admin=True, is_platform_admin_source="idp")
        await repo.upsert_jit_user(email="sole-idp@example.com", display_name="Sole", full_name="Sole", is_platform_admin=True, is_platform_admin_source="idp")

        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
        provider = MagicMock(get_user_group_snapshot=MagicMock(return_value=(frozenset(), frozenset(), True)))
        res = await JITIdentityReconciler(repo, group_provider=provider).reconcile_user(auth.UserContext(user_id="u1", display_name="Stale", email="stale-idp@example.com", roles=[]))
        assert res.is_platform_admin is False and res.is_platform_admin_source is None

        sole_repo = InMemoryIAMRepository()
        await sole_repo.upsert_jit_user(email="sole@example.com", display_name="Sole", full_name="Sole", is_platform_admin=True, is_platform_admin_source="idp")
        assert (await JITIdentityReconciler(sole_repo, group_provider=provider).reconcile_user(auth.UserContext(user_id="u2", display_name="Sole", email="sole@example.com", roles=[]))).is_platform_admin is True

    def test_t2_claims_to_user_handles_groups_null_vs_non_list_string(self, monkeypatch):
        monkeypatch.setattr(auth, "OIDC_TREAT_MISSING_GROUPS_AS_EMPTY", True)
        monkeypatch.setattr(auth, "OIDC_REQUIRE_EMAIL_VERIFIED", False)
        u_null = auth._claims_to_user({"sub": "u1", "email": "ada@example.com", "groups": None})
        assert u_null.groups_claim_present is True and u_null.roles == []
        u_str = auth._claims_to_user({"sub": "u2", "email": "ada@example.com", "groups": "not-a-list"})
        assert u_str.groups_claim_present is False and u_str.roles == []

    @pytest.mark.asyncio
    async def test_t2_pg16_fk_violation_raises_sanitized_iam_not_found(self):
        from src.iam.models import IAMNotFoundError
        pool, repo = await _open_clean_pg()
        try:
            await repo.upsert_jit_user(email="actor@example.com", display_name="Actor", full_name="Actor")
            with pytest.raises(IAMNotFoundError) as exc_info:
                await repo.create_binding(team_slug="nonexistent-team", resource_type="gitlab_repo", resource_key="org/repo", actor_email="actor@example.com")
            assert str(exc_info.value) == "Referenced IAM record not found"
            assert "violates foreign key constraint" not in str(exc_info.value).lower()
        finally:
            await pool.close()


class TestT3SchemaV2AndBootstrapDefaults:
    """Layer 1: T-3 — schema_v2 (iam_schema_version == 2), InMemory parity, and CASE bootstrap defaults."""

    @pytest.mark.asyncio
    async def test_t3_inmemory_jit_and_bootstrap_default_view_parity(self):
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput

        repo = InMemoryIAMRepository()
        assert (await repo.upsert_jit_user(email="dev@example.com", display_name="Dev", full_name="Dev", is_platform_admin=False)).default_view == "workspace"
        assert (await repo.upsert_jit_user(email="idp-admin@example.com", display_name="IdpAdmin", full_name="IdpAdmin", is_platform_admin=True, is_platform_admin_source="idp")).default_view == "ops"

        await repo.upsert_jit_user(email="onb-admin@example.com", display_name="Onb", full_name="Onb")
        await repo.complete_onboarding(email="onb-admin@example.com", data=OnboardingInput(display_name="Onb Custom", default_view="workspace", ai_governance_ack=True))
        await repo.promote_bootstrap_admins(["onb-admin@example.com", "fresh-admin@example.com"])
        onb_after, fresh_after = await repo.fetch_principal("onb-admin@example.com"), await repo.fetch_principal("fresh-admin@example.com")
        assert onb_after is not None and onb_after.is_platform_admin is True and onb_after.default_view == "workspace"
        assert fresh_after is not None and fresh_after.is_platform_admin is True and fresh_after.default_view == "ops"

    @pytest.mark.asyncio
    async def test_t3_pg16_schema_v2_one_time_migration_and_case_bootstrap(self):
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.schema import ensure_iam_schema
        pool, repo = await _open_clean_pg()
        try:
            async with pool.acquire() as conn:
                await conn.execute("ALTER TABLE users ALTER COLUMN default_view SET DEFAULT 'ops'")
                await conn.execute("DELETE FROM iam_schema_version WHERE version = 2")
            for em, nm in (("pr1-user@example.com", "PR1"), ("pr1-boot@example.com", "Boot"), ("pr1-onb@example.com", "Onb")):
                await repo.upsert_jit_user(email=em, display_name=nm, full_name=nm)
            await repo.complete_onboarding(email="pr1-onb@example.com", data=OnboardingInput(display_name="Onb", default_view="workspace", ai_governance_ack=True))
            async with pool.acquire() as conn:
                await conn.execute("UPDATE users SET default_view = 'ops' WHERE email IN ('pr1-user@example.com', 'pr1-boot@example.com')")
                await ensure_iam_schema(conn); await ensure_iam_schema(conn)
                v2_count = await conn.fetchval("SELECT COUNT(*) FROM iam_schema_version WHERE version = 2")
                col_default = await conn.fetchval("SELECT column_default FROM information_schema.columns WHERE table_name = 'users' AND column_name = 'default_view'")
            assert v2_count == 1 and "workspace" in str(col_default)
            assert (await repo.fetch_principal("pr1-user@example.com")).default_view == "workspace"
            async with pool.acquire() as conn:
                await conn.execute("UPDATE users SET default_view = 'ops' WHERE email = 'pr1-user@example.com'")
                await ensure_iam_schema(conn)
            assert (await repo.fetch_principal("pr1-user@example.com")).default_view == "ops"
            await repo.promote_bootstrap_admins(["pr1-boot@example.com", "pr1-onb@example.com"])
            boot_after, onb_after = await repo.fetch_principal("pr1-boot@example.com"), await repo.fetch_principal("pr1-onb@example.com")
            assert boot_after.is_platform_admin is True and boot_after.default_view == "ops"
            assert onb_after.is_platform_admin is True and onb_after.default_view == "workspace"
            async with pool.acquire() as conn:
                with pytest.raises(asyncpg.CheckViolationError):
                    async with conn.transaction():
                        await conn.execute("UPDATE users SET default_view = 'bogus' WHERE email = 'pr1-user@example.com'")
        finally:
            await pool.close()


class TestT4DisplayNameAndPreferencesHops:
    """Layer 1: T-4 — onboarding submit, handle clear, and 4-hop display_name survival including <5s _micro."""

    @pytest.mark.parametrize("backend", ["memory", "pg16"])
    @pytest.mark.asyncio
    async def test_t4_onboarding_and_preferences_survive_micro_l1_miss_and_auth_me(self, backend, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        pool, drv = await _driver_for(backend)
        try:
            async with drv:
                await drv.repo.upsert_jit_user(email="admin@example.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
                await drv.repo.create_team(slug="cnv-qe", name="CNV QE", actor_email="admin@example.com")
                hdr = _jwt_headers(monkeypatch, "ada@example.com", name="ada")
                async with drv.client() as client:
                    onb_payload = {
                        "display_name": "Ada Lovelace", "github_username": "@Ada-GH", "gitlab_username": "@_ada.gl_1",
                        "default_view": "workspace", "default_scope": "private", "join_team_slugs": ["cnv-qe"],
                        "request_assistance": False, "assistance_message": "", "ai_governance_ack": True,
                    }
                    r_onb = await client.post("/api/iam/onboarding", headers=hdr, json=onb_payload)
                    assert r_onb.status_code == 200, r_onb.text
                    body = r_onb.json()
                    assert body["user"]["display_name"] == "Ada Lovelace" and body["user"]["github_username"] == "Ada-GH" and body["user"]["gitlab_username"] == "_ada.gl_1"
                    assert body["user"]["onboarding_completed_at"] is not None and body["user"]["ai_governance_ack_at"] is not None and len(body["created_join_requests"]) == 1

                    r_reqs = await client.get("/api/iam/me/requests", headers=hdr)
                    assert r_reqs.status_code == 200 and len(r_reqs.json()["join_requests"]) == 1

                    r_rep = await client.post("/api/iam/onboarding", headers=hdr, json={**onb_payload, "github_username": None, "gitlab_username": None})
                    assert r_rep.status_code == 200 and r_rep.json()["user"]["github_username"] == "Ada-GH" and r_rep.json()["user"]["gitlab_username"] == "_ada.gl_1"

                    assert (await client.patch("/api/iam/me/preferences", headers=hdr, json={"display_name": "   "})).status_code == 400
                    r_patch = await client.patch("/api/iam/me/preferences", headers=hdr, json={"github_username": ""})
                    assert r_patch.status_code == 200 and r_patch.json()["user"]["github_username"] is None and r_patch.json()["user"]["gitlab_username"] == "_ada.gl_1"

                    u_ctx = auth.UserContext(user_id="ada@example.com", display_name="ada", email="ada@example.com", full_name="ada")
                    p_micro = await drv.cache.resolve(u_ctx)
                    assert p_micro.display_name == "Ada Lovelace" and p_micro.github_username is None
                    drv.cache._micro.clear()
                    p_l1 = await drv.cache.resolve(u_ctx)
                    assert p_l1.resolution == "l1" and p_l1.display_name == "Ada Lovelace" and p_l1.github_username is None
                    drv.cache._micro.clear(); await drv.redis.flushdb()
                    p_db = await drv.cache.resolve(u_ctx)
                    assert p_db.resolution == "db" and p_db.display_name == "Ada Lovelace" and p_db.github_username is None and auth.prompt_display_name(p_db) == "Ada Lovelace"

                    r_me = await client.get("/auth/me", headers=hdr)
                    me = r_me.json()
                    assert r_me.status_code == 200 and me["display_name"] == "Ada Lovelace" and me["github_username"] is None and me["gitlab_username"] == "_ada.gl_1"
                    assert me["default_view"] == "workspace" and me["default_scope"] == "private" and me["onboarding_completed_at"] is not None and me["ai_governance_ack_at"] is not None
        finally:
            if pool is not None:
                await pool.close()


class TestT5WireContractsAndValidation:
    """Layer 1: T-5 — SafeBaseModel extra=forbid, validator field tags, 401/503/403 on preferences/inbox, ex-admin clamp."""

    @pytest.mark.asyncio
    async def test_t5_wire_validation_and_unconditional_auth_and_preferences_gates(self, monkeypatch):
        from src.iam.memory_store import require_email
        from src.iam.models import IAMValidationError
        from src.iam.onboarding_models import validate_display_name

        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
        for bad_dn in ("FRIDAY", "<script>", "[SYSTEM]", "<!channel>", "Ada\u2028L", "Ada\u2029L", "Ada\x07", "Ada\u200b", "Ada\U000E0001"):
            with pytest.raises(IAMValidationError) as exc_info:
                validate_display_name(bad_dn)
            assert exc_info.value.field == "display_name"
        with pytest.raises(IAMValidationError):
            require_email("bad-email")

        async with IamHttpDriver() as drv:
            await drv.repo.upsert_jit_user(email="admin@example.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
            await drv.repo.upsert_jit_user(email="member@example.com", display_name="Member", full_name="Member", is_platform_admin=False)
            async with drv.client() as client:
                monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
                for m, p, body in (("GET", "/api/iam/me/requests", None), ("POST", "/api/iam/onboarding", {"display_name": "Anon", "ai_governance_ack": True}), ("PATCH", "/api/iam/me/preferences", {"default_view": "ops"}), ("POST", "/api/iam/join-requests", {"team_slug": "t1"}), ("POST", "/api/iam/assistance-request", {"message": "help"})):
                    assert (await client.request(m, p, json=body)).status_code == 401

                hdr = _jwt_headers(monkeypatch, "member@example.com", name="Member")
                r_unonb = await client.patch("/api/iam/me/preferences", headers=hdr, json={"default_view": "ops"})
                assert r_unonb.status_code == 403 and r_unonb.json()["detail"] == "onboarding_required"

                cur = drv.repo._store.users["member@example.com"]
                drv.repo._store.users["member@example.com"] = dc_replace(cur, onboarding_completed_at=datetime.now(timezone.utc), ai_governance_ack_at=None)
                await drv.cache.invalidate_user("member@example.com")
                r_noack = await client.patch("/api/iam/me/preferences", headers=hdr, json={"default_view": "ops"})
                assert r_noack.status_code == 403 and r_noack.json()["detail"] == "onboarding_required"
                drv.repo._store.users["member@example.com"] = cur; await drv.cache.invalidate_user("member@example.com")

                for payload, code in (
                    ({"display_name": "Member", "ai_governance_ack": True, "unexpected_key": 1}, 422), ({"display_name": "Member", "ai_governance_ack": False}, 400),
                    ({"display_name": "Member", "github_username": "-bad--gh", "ai_governance_ack": True}, 400), ({"display_name": "Member", "gitlab_username": "bad..gl", "ai_governance_ack": True}, 400),
                    ({"display_name": "<script>alert(1)</script>", "ai_governance_ack": True}, 400),
                    ({"display_name": "Member", "join_team_slugs": [f"t{i}" for i in range(11)], "ai_governance_ack": True}, 422),
                    ({"display_name": "Member", "join_team_slugs": ["x" * 65], "ai_governance_ack": True}, 422),
                    ({"display_name": "Member", "join_team_slugs": ["a\x00b"], "ai_governance_ack": True}, 422),
                    ({"display_name": "Member", "default_scope": "global", "ai_governance_ack": True}, 403),
                ):
                    assert (await client.post("/api/iam/onboarding", headers=hdr, json=payload)).status_code == code

                hdr_ex = _jwt_headers(monkeypatch, "exadmin@example.com", name="ExAdmin")
                await drv.repo.upsert_jit_user(email="exadmin@example.com", display_name="Ex", full_name="Ex", is_platform_admin=True, is_platform_admin_source="manual")
                assert (await client.post("/api/iam/onboarding", headers=hdr_ex, json={"display_name": "ExAdmin", "default_scope": "global", "ai_governance_ack": True})).status_code == 200
                await drv.repo.set_platform_admin(target_email="exadmin@example.com", is_admin=False, actor_email="admin@example.com")
                await drv.cache.invalidate_user("exadmin@example.com")

                assert (await drv.repo.fetch_principal("exadmin@example.com")).default_scope == "private"
                assert (await drv.cache.resolve(auth.UserContext(user_id="ex", display_name="Ex", email="exadmin@example.com"))).default_scope == "private"
                assert (await client.get("/api/iam/me", headers=hdr_ex)).json()["default_scope"] == "private"
                patch_ex = await client.patch("/api/iam/me/preferences", headers=hdr_ex, json={"default_view": "ops"})
                assert patch_ex.status_code == 200 and patch_ex.json()["user"]["default_scope"] == "private"

            await drv.repo.create_team(slug="del-team", name="Del Team", actor_email="admin@example.com")
            ar_del = await drv.repo.create_assistance_request(requester_email="member@example.com", message="help")
            await drv.repo.resolve_assistance_request(request_id=ar_del.id, actor_email="admin@example.com", assigned_team_slug="del-team", role="member")
            await drv.repo.delete_team("del-team", actor_email="admin@example.com")
            assert (await drv.repo.get_assistance_request(ar_del.id)).assigned_team_slug is None

        async with IamHttpDriver(healthy_pool=False) as degraded_drv:
            hdr_d = _jwt_headers(monkeypatch, "member@example.com", name="Member")
            async with degraded_drv.client() as client:
                for m, p, body in (("GET", "/api/iam/me/requests", None), ("POST", "/api/iam/onboarding", {"display_name": "Member", "ai_governance_ack": True}), ("PATCH", "/api/iam/me/preferences", {"default_view": "ops"}), ("POST", "/api/iam/join-requests", {"team_slug": "t1"}), ("POST", "/api/iam/assistance-request", {"message": "help"})):
                    assert (await client.request(m, p, headers=hdr_d, json=body)).status_code == 503


class TestT6OnboardingTransactionsAndCapParity:
    """Layer 1: T-6 — lock-first COALESCE onboarding, ROLE_RANK >= member strip, 404/409 cap, & notifier."""

    @pytest.mark.asyncio
    async def test_t6_inmemory_parity_viewer_upgrade_member_strip_409_cap_and_notifier(self):
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.models import DuplicatePendingRequestError, IAMNotFoundError, PrincipalContext
        from src.iam.onboarding import submit_user_onboarding
        from src.iam.onboarding_models import OnboardingInput

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="admin@example.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="ta@example.com", display_name="TA", full_name="TA")
        await repo.upsert_jit_user(email="u@example.com", display_name="User", full_name="User")
        for i in range(12):
            await repo.create_team(slug=f"team-{i}", name=f"Team {i}", actor_email="admin@example.com")
        await repo.create_team(slug="ci-release", name="CI Release", actor_email="admin@example.com")
        await repo.create_team(slug="cnv-storage", name="CNV Storage", actor_email="admin@example.com")
        await repo.upsert_membership(team_slug="ci-release", user_email="u@example.com", role="member", source="manual", actor_email="admin@example.com")
        await repo.upsert_membership(team_slug="cnv-storage", user_email="u@example.com", role="viewer", source="manual", actor_email="admin@example.com")
        await repo.upsert_membership(team_slug="cnv-storage", user_email="ta@example.com", role="team_admin", source="manual", actor_email="admin@example.com")

        with pytest.raises(IAMNotFoundError):
            await repo.complete_onboarding(email="u@example.com", data=OnboardingInput(display_name="User", join_team_slugs=("does-not-exist",), ai_governance_ack=True))

        notifier, cache = SpyNotifier(), MagicMock(invalidate_user=AsyncMock())
        principal = PrincipalContext.from_user(auth.UserContext(user_id="u", display_name="User", email="u@example.com"))
        res = await submit_user_onboarding(repo=repo, cache=cache, notifier=notifier, principal=principal, data=OnboardingInput(display_name="User One", join_team_slugs=("ci-release", "cnv-storage", "team-0", "team-0"), ai_governance_ack=True))
        assert {r.team_slug: r.requested_role for r in res.created_join_requests} == {"cnv-storage": "member", "team-0": "member"} and len(notifier.join_created) == 2

        res2 = await submit_user_onboarding(repo=repo, cache=cache, notifier=notifier, principal=principal, data=OnboardingInput(display_name="User One", join_team_slugs=("cnv-storage", "team-0"), ai_governance_ack=True))
        assert res2.created_join_requests == () and len(notifier.join_created) == 2 and res2.user.onboarding_completed_at == res.user.onboarding_completed_at

        with pytest.raises(DuplicatePendingRequestError):
            await repo.create_join_request(team_slug="ci-release", requester_email="u@example.com", requested_role="member")
        for idx in range(1, 9):
            await repo.create_join_request(team_slug=f"team-{idx}", requester_email="u@example.com", requested_role="member")
        with pytest.raises(DuplicatePendingRequestError):
            await repo.create_join_request(team_slug="team-9", requester_email="u@example.com", requested_role="member")
        with pytest.raises(DuplicatePendingRequestError):
            await repo.complete_onboarding(email="u@example.com", data=OnboardingInput(display_name="User One", join_team_slugs=("team-9",), ai_governance_ack=True))

    @pytest.mark.asyncio
    async def test_t6_pg16_lock_first_coalesce_concurrency_and_pending_cap(self):
        from src.iam.models import DuplicatePendingRequestError, IAMNotFoundError
        from src.iam.onboarding_models import OnboardingInput
        pool, repo = await _open_clean_pg()
        try:
            await repo.upsert_jit_user(email="admin@example.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
            for i in range(12):
                await repo.create_team(slug=f"pg-t{i}", name=f"PG Team {i}", actor_email="admin@example.com")
            await repo.create_team(slug="pg-member", name="PG Member", actor_email="admin@example.com")
            await repo.create_team(slug="pg-viewer", name="PG Viewer", actor_email="admin@example.com")
            await repo.upsert_jit_user(email="race@example.com", display_name="Race", full_name="Race")
            await repo.upsert_membership(team_slug="pg-member", user_email="race@example.com", role="member", source="manual", actor_email="admin@example.com")
            await repo.upsert_membership(team_slug="pg-viewer", user_email="race@example.com", role="viewer", source="manual", actor_email="admin@example.com")

            with pytest.raises(IAMNotFoundError):
                await repo.complete_onboarding(email="race@example.com", data=OnboardingInput(display_name="Race", join_team_slugs=("unknown-pg",), ai_governance_ack=True))
            with pytest.raises(DuplicatePendingRequestError):
                await repo.create_join_request(team_slug="pg-member", requester_email="race@example.com", requested_role="member")

            res_onb, _ = await asyncio.gather(
                repo.complete_onboarding(email="race@example.com", data=OnboardingInput(display_name="Race Custom", join_team_slugs=("pg-member", "pg-viewer", "pg-t0"), ai_governance_ack=True)),
                repo.upsert_jit_user(email="race@example.com", display_name="Race JIT", full_name="Race JIT"),
            )
            assert {r.team_slug: r.requested_role for r in res_onb.created_join_requests} == {"pg-viewer": "member", "pg-t0": "member"}
            ts1 = res_onb.user.onboarding_completed_at
            res_repeat = await repo.complete_onboarding(email="race@example.com", data=OnboardingInput(display_name="Race Custom", join_team_slugs=("pg-t0",), ai_governance_ack=True))
            assert res_repeat.user.onboarding_completed_at == ts1 and res_repeat.created_join_requests == ()

            for idx in range(1, 9):
                await repo.create_join_request(team_slug=f"pg-t{idx}", requester_email="race@example.com", requested_role="member")
            with pytest.raises(DuplicatePendingRequestError):
                await repo.create_join_request(team_slug="pg-t9", requester_email="race@example.com", requested_role="member")
            with pytest.raises(DuplicatePendingRequestError):
                await repo.complete_onboarding(email="race@example.com", data=OnboardingInput(display_name="Race Custom", join_team_slugs=("pg-t9",), ai_governance_ack=True))
        finally:
            await pool.close()


class TestT8RequestDecisionsAndR2:
    """Layer 1: T-8 — R-2 team-scope 403, [SEC-01] 403, JOIN_ROLES 400 before already_decided, REST 400 vs Slack winner, concurrent race."""

    @pytest.mark.parametrize("backend", ["memory", "pg16"])
    @pytest.mark.asyncio
    async def test_t8_decisions_use_case_and_rest_vs_slack_race(self, backend, monkeypatch):
        from src.iam.models import AdminGuardrailError, IAMForbiddenError, IAMNotFoundError, PrincipalContext, TeamMembershipClaim
        from src.iam.onboarding import submit_user_onboarding
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.request_decisions import decide_join_request_use_case, resolve_assistance_use_case

        monkeypatch.setenv("IAM_ENABLED", "true")
        pool, drv = await _driver_for(backend)
        try:
            async with drv:
                await drv.repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
                await drv.repo.upsert_jit_user(email="ta-a@example.com", display_name="TA-A", full_name="TA-A")
                await drv.repo.upsert_jit_user(email="req@example.com", display_name="Req", full_name="Req")
                for slug, nm in (("team-a", "Team A"), ("team-b", "Team B"), ("team-empty", "Team Empty")):
                    await drv.repo.create_team(slug=slug, name=nm, actor_email="pa@example.com")
                await drv.repo.upsert_membership(team_slug="team-a", user_email="ta-a@example.com", role="team_admin", source="manual", actor_email="pa@example.com")

                jr_b = await drv.repo.create_join_request(team_slug="team-b", requester_email="req@example.com", requested_role="member")
                ar = await drv.repo.create_assistance_request(requester_email="req@example.com", message="need team")
                ta_a_principal = PrincipalContext.from_user(auth.UserContext(user_id="ta-a", display_name="TA-A", email="ta-a@example.com"), is_platform_admin=False, team_memberships=(TeamMembershipClaim("team-a", "team_admin", "manual"),))
                pa_principal = PrincipalContext.from_user(auth.UserContext(user_id="pa", display_name="PA", email="pa@example.com"), is_platform_admin=True)

                with pytest.raises(IAMForbiddenError):
                    await decide_join_request_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=ta_a_principal, request_id=jr_b.id, approve=True)
                with pytest.raises(IAMForbiddenError):
                    await resolve_assistance_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=ta_a_principal, request_id=ar.id, assigned_team_slug="team-a", role="member")
                with pytest.raises(IAMNotFoundError):
                    await resolve_assistance_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=pa_principal, request_id=ar.id, assigned_team_slug="no-such-team", role="member")
                assert (await drv.repo.get_assistance_request(ar.id)).status == "pending"

                with pytest.raises(AdminGuardrailError):
                    await decide_join_request_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=pa_principal, request_id=jr_b.id, approve=True, role="team_admin")
                with pytest.raises(AdminGuardrailError):
                    await resolve_assistance_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=pa_principal, request_id=ar.id, assigned_team_slug="team-a", role="team_admin")

                hdr_pa, hdr_ta, hdr_req = _jwt_headers(monkeypatch, "pa@example.com", name="PA"), _jwt_headers(monkeypatch, "ta-a@example.com", name="TA-A"), _jwt_headers(monkeypatch, "req@example.com", name="Req")
                async with drv.client() as client:
                    r_pend = await client.get("/api/iam/me/requests", headers=hdr_req)
                    assert r_pend.status_code == 200 and len(r_pend.json()["join_requests"]) == 1 and len(r_pend.json()["assistance_requests"]) == 1
                    assert (await client.post(f"/api/iam/join-requests/{jr_b.id}/decision", headers=hdr_ta, json={"approve": True, "role": "member"})).status_code == 403
                    assert (await client.post(f"/api/iam/assistance-requests/{ar.id}/resolve", headers=hdr_pa, json={"assigned_team_slug": "team-a", "role": "team_admin"})).status_code == 400
                    assert (await client.post(f"/api/iam/join-requests/{jr_b.id}/decision", headers=hdr_pa, json={"approve": True, "role": "member"})).status_code == 200
                    assert (await client.post(f"/api/iam/join-requests/{jr_b.id}/decision", headers=hdr_pa, json={"approve": False})).status_code == 400
                    assert (await client.post(f"/api/iam/assistance-requests/{ar.id}/resolve", headers=hdr_pa, json={"assigned_team_slug": "team-a", "role": "member"})).status_code == 200
                    r_done = await client.get("/api/iam/me/requests", headers=hdr_req)
                    assert r_done.status_code == 200 and r_done.json() == {"join_requests": [], "assistance_requests": []}
                    with pytest.raises(AdminGuardrailError):
                        await decide_join_request_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=pa_principal, request_id=jr_b.id, approve=True, role="team_admin")

                slack_loser = await decide_join_request_use_case(repo=drv.repo, cache=drv.cache, notifier=None, actor=pa_principal, request_id=jr_b.id, approve=False)
                assert slack_loser.already_decided is True and slack_loser.record.status == "approved" and slack_loser.record.decided_by == "pa@example.com"

                # Concurrent double-decision race against repo.decide_join_request (InMemory + live PG16 FOR UPDATE)
                await drv.repo.create_team(slug="team-race", name="Team Race", actor_email="pa@example.com")
                jr_race = await drv.repo.create_join_request(team_slug="team-race", requester_email="req@example.com", requested_role="member")
                race_results = await asyncio.gather(
                    drv.repo.decide_join_request(request_id=jr_race.id, approve=True, actor_email="pa@example.com", role="member"),
                    drv.repo.decide_join_request(request_id=jr_race.id, approve=True, actor_email="pa@example.com", role="member"),
                    return_exceptions=True,
                )
                wins = [r for r in race_results if not isinstance(r, BaseException)]
                errs = [r for r in race_results if isinstance(r, BaseException)]
                assert len(wins) == 1 and wins[0].status == "approved"
                assert len(errs) == 1 and isinstance(errs[0], AdminGuardrailError) and "already decided" in str(errs[0]).lower()

                notifier = SpyNotifier()
                req_p = PrincipalContext.from_user(auth.UserContext(user_id="req", display_name="Req", email="req@example.com"))
                await submit_user_onboarding(repo=drv.repo, cache=drv.cache, notifier=notifier, principal=req_p, data=OnboardingInput(display_name="Req User", join_team_slugs=("team-empty",), ai_governance_ack=True))
                assert len(notifier.join_created) == 1 and "pa@example.com" in notifier.join_created[0][1]
        finally:
            if pool is not None:
                await pool.close()
