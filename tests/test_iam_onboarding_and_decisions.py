# BlackBoard/tests/test_iam_onboarding_and_decisions.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for PR 2 onboarding, schema v2, 4-hop display_name, R-1/R-2/T-7, request decisions, and PR #364 carry-forwards (T-1..T-8).
# 2. [Pattern]: Layer 3 drivers wrap Live PG16 asyncpg, InMemoryIAMRepository, RedisAuthzCache, and IamHttpDriver; imports PR 2 modules lazily inside tests so pytest collects cleanly in RED phase.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for PR 2 Dual-Surface Onboarding, Schema v2, Decisions, and R-1/R-2 Hardening (T-1..T-8)."""
from __future__ import annotations

import asyncio
import dataclasses
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from httpx import ASGITransport, AsyncClient

from src import auth

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent
IAM_TEST_DB_URL = os.getenv("IAM_TEST_DATABASE_URL", "")


def _jwt_headers(monkeypatch, email: str, *, name: str = "Ada", groups: list[str] | None = None) -> dict[str, str]:
    claims = {
        "sub": email,
        "email": email,
        "name": name,
        "preferred_username": name.lower().replace(" ", ""),
        "groups": groups or [],
        "exp": time.time() + 3600,
    }
    registry = getattr(monkeypatch, "_darwin_jwt_reg", None)
    if registry is None:
        registry = {}
        setattr(monkeypatch, "_darwin_jwt_reg", registry)
    tok = f"test-jwt-{len(registry)}"
    registry[tok] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(registry[t]))
    return {"Authorization": f"Bearer {tok}"}


class IamHttpDriver:
    """Layer 3: AsyncClient protocol driver over src.main.app with IAM runtime."""

    def __init__(self, *, healthy_pool: bool = True, use_pg_repo: Any = None) -> None:
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        self._reset = reset_iam_runtime
        self._set_runtime = set_iam_runtime
        self.repo = use_pg_repo if use_pg_repo is not None else InMemoryIAMRepository()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.pool = SimpleNamespace(
            is_healthy=healthy_pool,
            health_snapshot=lambda: {"healthy": self.pool.is_healthy},
        )
        self.gate = MagicMock()
        self.gate.set_extra_lookup_groups = MagicMock()
        self.gate.request_refresh = MagicMock()
        self.gate.get_user_group_snapshot = MagicMock(return_value=(frozenset(), frozenset(), True))
        self.reconciler = JITIdentityReconciler(self.repo, group_provider=self.gate)
        self.cache = RedisAuthzCache(
            self.redis, self.reconciler, pool=self.pool, ttl_s=60, micro_ttl_s=5.0
        )

    async def __aenter__(self):
        self._set_runtime(
            pool=self.pool,
            repo=self.repo,
            cache=self.cache,
            ocp_group_gate=self.gate,
        )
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

    async def notify_join_request_decided(self, record: Any) -> None:
        self.join_decided.append(record)

    async def notify_assistance_created(self, record: Any, recipient_emails: list[str], *, requester_display_name: str = "") -> None:
        self.assist_created.append((record, list(recipient_emails), requester_display_name))

    async def notify_assistance_resolved(self, record: Any) -> None:
        self.assist_resolved.append(record)

    async def close(self) -> None:
        self.closed = True


async def _open_clean_pg():
    from src.iam.pool import IAMDatabasePool
    from src.iam.repository import PostgresIAMRepository

    pool = IAMDatabasePool(dsn=IAM_TEST_DB_URL, acquire_timeout=2.0)
    await pool.connect()
    repo = PostgresIAMRepository(pool)
    await repo.ensure_schema()
    async with pool.acquire() as conn:
        await conn.execute(
            "TRUNCATE TABLE iam_audit_log, team_resource_bindings, assistance_requests, "
            "team_join_requests, team_memberships, workspaces, teams, users CASCADE"
        )
    return pool, repo


# =============================================================================
# T-1: Graphify Corpus Headroom & .graphifyignore Patterns
# =============================================================================


class TestT1GraphifyCorpusHeadroom:
    """Layer 1: T-1 — .graphifyignore excludes brain_skills and bounds corpus <= 500 files / < 500k words."""

    def test_t1_graphify_detect_within_budget_and_patterns_intact(self):
        from graphify.detect import detect
        from tests.test_graphify_ci_integration import (
            GRAPHIFYIGNORE_PATH,
            REQUIRED_GRAPHIFYIGNORE_PATTERNS,
            _graphifyignore_lines,
        )

        assert GRAPHIFYIGNORE_PATH.is_file()
        lines = set(_graphifyignore_lines())
        missing = [p for p in REQUIRED_GRAPHIFYIGNORE_PATTERNS if p not in lines]
        assert not missing, f"Missing required .graphifyignore patterns: {missing}"
        assert "src/agents/brain_skills/**" in lines, (
            "PR 2 T-1 requires src/agents/brain_skills/** in .graphifyignore for corpus headroom"
        )

        scan = detect(REPO_ROOT)
        assert scan["total_files"] <= 500, f"Corpus files exceeded 500: {scan['total_files']}"
        assert scan["total_words"] < 500_000, f"Corpus words exceeded 500k: {scan['total_words']}"
        assert scan.get("warning") is None, f"Unexpected graphify detect warning: {scan.get('warning')}"


# =============================================================================
# T-2: PR #364 Carry-Forward Fixes (Reconciler, Claims, FK Sanitization)
# =============================================================================


class TestT2PR364CarryForwards:
    """Layer 1: T-2 — stale IdP admin revoke with empty OBS_ADMIN_GROUPS, groups=null, and FK 404 masking."""

    @pytest.mark.asyncio
    async def test_t2_reconciler_revokes_stale_idp_admin_when_obs_admin_groups_empty(self, monkeypatch):
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(
            email="manual-admin@redhat.com",
            display_name="Manual",
            full_name="Manual",
            is_platform_admin=True,
            is_platform_admin_source="manual",
        )
        await repo.upsert_jit_user(
            email="stale-idp@redhat.com",
            display_name="Stale",
            full_name="Stale",
            is_platform_admin=True,
            is_platform_admin_source="idp",
        )
        await repo.upsert_jit_user(
            email="sole-idp@redhat.com",
            display_name="Sole",
            full_name="Sole",
            is_platform_admin=True,
            is_platform_admin_source="idp",
        )

        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
        provider = MagicMock()
        provider.get_user_group_snapshot = MagicMock(return_value=(frozenset(), frozenset(), True))
        reconciler = JITIdentityReconciler(repo, group_provider=provider)

        res = await reconciler.reconcile_user(
            auth.UserContext(user_id="u1", display_name="Stale", email="stale-idp@redhat.com", roles=[])
        )
        assert res.is_platform_admin is False
        assert res.is_platform_admin_source is None

        # Sole admin preservation check on an isolated repo with only 1 idp admin
        sole_repo = InMemoryIAMRepository()
        await sole_repo.upsert_jit_user(
            email="sole@redhat.com",
            display_name="Sole",
            full_name="Sole",
            is_platform_admin=True,
            is_platform_admin_source="idp",
        )
        sole_reconciler = JITIdentityReconciler(sole_repo, group_provider=provider)
        sole_res = await sole_reconciler.reconcile_user(
            auth.UserContext(user_id="u2", display_name="Sole", email="sole@redhat.com", roles=[])
        )
        assert sole_res.is_platform_admin is True

    def test_t2_claims_to_user_handles_groups_null_vs_non_list_string(self, monkeypatch):
        monkeypatch.setattr(auth, "OIDC_TREAT_MISSING_GROUPS_AS_EMPTY", True)
        monkeypatch.setattr(auth, "OIDC_REQUIRE_EMAIL_VERIFIED", False)

        u_null = auth._claims_to_user({"sub": "u1", "email": "ada@redhat.com", "groups": None})
        assert u_null.groups_claim_present is True
        assert u_null.roles == []

        u_str = auth._claims_to_user({"sub": "u2", "email": "ada@redhat.com", "groups": "not-a-list"})
        assert u_str.groups_claim_present is False
        assert u_str.roles == []

    @pytest.mark.skipif(not IAM_TEST_DB_URL, reason="IAM_TEST_DATABASE_URL not set")
    @pytest.mark.asyncio
    async def test_t2_pg16_fk_violation_raises_sanitized_iam_not_found(self):
        from src.iam.models import IAMNotFoundError

        pool, repo = await _open_clean_pg()
        try:
            await repo.upsert_jit_user(email="actor@redhat.com", display_name="Actor", full_name="Actor")
            with pytest.raises(IAMNotFoundError) as exc_info:
                await repo.create_binding(
                    team_slug="nonexistent-team",
                    resource_type="gitlab_repo",
                    resource_key="org/repo",
                    actor_email="actor@redhat.com",
                )
            assert str(exc_info.value) == "Referenced IAM record not found"
            assert "violates foreign key constraint" not in str(exc_info.value).lower()
        finally:
            await pool.close()


# =============================================================================
# T-3: Version-Gated Schema v2 & Bootstrap CASE Default View
# =============================================================================


class TestT3SchemaV2AndBootstrapDefaults:
    """Layer 1: T-3 — schema_v2 (iam_schema_version == 2), InMemory parity, and CASE bootstrap defaults."""

    @pytest.mark.asyncio
    async def test_t3_inmemory_jit_and_bootstrap_default_view_parity(self):
        from src.iam.memory_repo import InMemoryIAMRepository

        repo = InMemoryIAMRepository()
        member = await repo.upsert_jit_user(
            email="dev@redhat.com", display_name="Dev", full_name="Dev", is_platform_admin=False
        )
        assert member.default_view == "workspace"

        jit_admin = await repo.upsert_jit_user(
            email="idp-admin@redhat.com",
            display_name="IdpAdmin",
            full_name="IdpAdmin",
            is_platform_admin=True,
            is_platform_admin_source="idp",
        )
        assert jit_admin.default_view == "ops"

        # Already-onboarded NULL-source user who chose 'workspace' keeps 'workspace' after bootstrap promotion
        from src.iam.onboarding_models import OnboardingInput

        await repo.upsert_jit_user(email="onb-admin@redhat.com", display_name="Onb", full_name="Onb")
        await repo.complete_onboarding(
            email="onb-admin@redhat.com",
            data=OnboardingInput(display_name="Onb Custom", default_view="workspace", ai_governance_ack=True),
        )
        await repo.promote_bootstrap_admins(["onb-admin@redhat.com", "fresh-admin@redhat.com"])

        onb_after = await repo.fetch_principal("onb-admin@redhat.com")
        fresh_after = await repo.fetch_principal("fresh-admin@redhat.com")
        assert onb_after is not None and onb_after.is_platform_admin is True
        assert onb_after.default_view == "workspace"
        assert fresh_after is not None and fresh_after.is_platform_admin is True
        assert fresh_after.default_view == "ops"

    @pytest.mark.skipif(not IAM_TEST_DB_URL, reason="IAM_TEST_DATABASE_URL not set")
    @pytest.mark.asyncio
    async def test_t3_pg16_schema_v2_one_time_migration_and_case_bootstrap(self):
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.schema import ensure_iam_schema

        pool, repo = await _open_clean_pg()
        try:
            # Simulate PR 1 DB before v2 migration
            async with pool.acquire() as conn:
                await conn.execute("ALTER TABLE users ALTER COLUMN default_view SET DEFAULT 'ops'")
                await conn.execute("DELETE FROM iam_schema_version WHERE version = 2")

            await repo.upsert_jit_user(email="pr1-user@redhat.com", display_name="PR1", full_name="PR1")
            await repo.upsert_jit_user(email="pr1-boot@redhat.com", display_name="Boot", full_name="Boot")
            await repo.upsert_jit_user(email="pr1-onb@redhat.com", display_name="Onb", full_name="Onb")
            await repo.complete_onboarding(
                email="pr1-onb@redhat.com",
                data=OnboardingInput(display_name="Onb", default_view="workspace", ai_governance_ack=True),
            )
            async with pool.acquire() as conn:
                await conn.execute(
                    "UPDATE users SET default_view = 'ops' WHERE email IN ('pr1-user@redhat.com', 'pr1-boot@redhat.com')"
                )

            # Run ensure_iam_schema twice -> version=2 runs ALTER+UPDATE once
            async with pool.acquire() as conn:
                await ensure_iam_schema(conn)
                await ensure_iam_schema(conn)
                v2_count = await conn.fetchval("SELECT COUNT(*) FROM iam_schema_version WHERE version = 2")
                col_default = await conn.fetchval(
                    "SELECT column_default FROM information_schema.columns "
                    "WHERE table_name = 'users' AND column_name = 'default_view'"
                )
            assert v2_count == 1
            assert "workspace" in str(col_default)

            u_migrated = await repo.fetch_principal("pr1-user@redhat.com")
            assert u_migrated is not None and u_migrated.default_view == "workspace"

            # Second ensure_iam_schema after manual admin override to 'ops' must NOT overwrite on repeat run
            async with pool.acquire() as conn:
                await conn.execute("UPDATE users SET default_view = 'ops' WHERE email = 'pr1-user@redhat.com'")
                await ensure_iam_schema(conn)
            u_kept = await repo.fetch_principal("pr1-user@redhat.com")
            assert u_kept is not None and u_kept.default_view == "ops"

            await repo.promote_bootstrap_admins(["pr1-boot@redhat.com", "pr1-onb@redhat.com"])
            boot_after = await repo.fetch_principal("pr1-boot@redhat.com")
            onb_after = await repo.fetch_principal("pr1-onb@redhat.com")
            assert boot_after is not None and boot_after.is_platform_admin is True and boot_after.default_view == "ops"
            assert onb_after is not None and onb_after.is_platform_admin is True and onb_after.default_view == "workspace"
        finally:
            await pool.close()


# =============================================================================
# T-4: 4-Hop display_name Persistence, @-Strip & Handle Clear
# =============================================================================


class TestT4DisplayNameAndPreferencesHops:
    """Layer 1: T-4 — onboarding submit, handle clear, and 4-hop display_name survival including <5s _micro."""

    @pytest.mark.asyncio
    async def test_t4_onboarding_and_preferences_survive_micro_l1_miss_and_auth_me(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        async with IamHttpDriver() as drv:
            await drv.repo.upsert_jit_user(
                email="admin@redhat.com", display_name="Admin", full_name="Admin",
                is_platform_admin=True, is_platform_admin_source="bootstrap",
            )
            await drv.repo.create_team(slug="cnv-qe", name="CNV QE", actor_email="admin@redhat.com")

            hdr = _jwt_headers(monkeypatch, "ada@redhat.com", name="ada")
            async with drv.client() as client:
                r_onb = await client.post(
                    "/api/iam/onboarding",
                    headers=hdr,
                    json={
                        "display_name": "Ada Lovelace",
                        "github_username": "@Ada-GH",
                        "gitlab_username": "@_ada.gl_1",
                        "default_view": "workspace",
                        "default_scope": "private",
                        "join_team_slugs": ["cnv-qe"],
                        "request_assistance": False,
                        "assistance_message": "",
                        "ai_governance_ack": True,
                    },
                )
                assert r_onb.status_code == 200, r_onb.text
                body = r_onb.json()
                assert body["user"]["display_name"] == "Ada Lovelace"
                assert body["user"]["github_username"] == "Ada-GH"
                assert body["user"]["gitlab_username"] == "_ada.gl_1"
                assert body["user"]["onboarding_completed_at"] is not None
                assert body["user"]["ai_governance_ack_at"] is not None
                assert len(body["created_join_requests"]) == 1

                r_patch = await client.patch(
                    "/api/iam/me/preferences",
                    headers=hdr,
                    json={"github_username": ""},
                )
                assert r_patch.status_code == 200, r_patch.text
                assert r_patch.json()["user"]["github_username"] is None
                assert r_patch.json()["user"]["gitlab_username"] == "_ada.gl_1"

                # Hop 1: < 5s _micro hit with incoming JWT display_name='ada'
                u_ctx = auth.UserContext(user_id="ada@redhat.com", display_name="ada", email="ada@redhat.com", full_name="ada")
                p_micro = await drv.cache.resolve(u_ctx)
                assert p_micro.display_name == "Ada Lovelace"
                assert p_micro.github_username is None

                # Hop 2: L1 hit (clear _micro only)
                drv.cache._micro.clear()
                p_l1 = await drv.cache.resolve(u_ctx)
                assert p_l1.resolution == "l1"
                assert p_l1.display_name == "Ada Lovelace"
                assert p_l1.github_username is None

                # Hop 3: L1 miss -> reconciler JIT upsert with name="ada"
                drv.cache._micro.clear()
                await drv.redis.flushdb()
                p_db = await drv.cache.resolve(u_ctx)
                assert p_db.resolution == "db"
                assert p_db.display_name == "Ada Lovelace"
                assert p_db.github_username is None

                # Hop 4: GET /auth/me
                r_me = await client.get("/auth/me", headers=hdr)
                assert r_me.status_code == 200
                me = r_me.json()
                assert me["display_name"] == "Ada Lovelace"
                assert me["github_username"] is None
                assert me["gitlab_username"] == "_ada.gl_1"
                assert me["default_view"] == "workspace"
                assert me["default_scope"] == "private"
                assert me["onboarding_completed_at"] is not None
                assert me["ai_governance_ack_at"] is not None


# =============================================================================
# T-5: Wire/DTO Contracts, SafeBaseModel extra="forbid", 403/401/503 & Clamping
# =============================================================================


class TestT5WireContractsAndValidation:
    """Layer 1: T-5 — SafeBaseModel extra=forbid, validator field tags, 401/503/403 on preferences/inbox, ex-admin clamp."""

    @pytest.mark.asyncio
    async def test_t5_wire_validation_and_unconditional_auth_and_preferences_gates(self, monkeypatch):
        from src.iam.models import IAMValidationError
        from src.iam.onboarding_models import validate_display_name

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")

        # Domain validator unit checks for Cc/Cf/Zl/Zp, tag chars, and < > [ ]
        for bad_dn in ("<script>", "[SYSTEM]", "<!channel>", "Ada\u2028L", "Ada\u2029L", "Ada\x07", "Ada\u200b", "Ada\U000E0001"):
            with pytest.raises(IAMValidationError) as exc_info:
                validate_display_name(bad_dn)
            assert exc_info.value.field == "display_name"

        async with IamHttpDriver() as drv:
            await drv.repo.upsert_jit_user(
                email="admin@redhat.com", display_name="Admin", full_name="Admin",
                is_platform_admin=True, is_platform_admin_source="bootstrap",
            )
            await drv.repo.upsert_jit_user(
                email="member@redhat.com", display_name="Member", full_name="Member",
                is_platform_admin=False,
            )

            async with drv.client() as client:
                # Anonymous -> 401 across iam_onboarding.py & iam_inbox.py even when enforcement is off
                monkeypatch.setattr(auth, "DEX_ENABLED", True)
                monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
                assert (await client.get("/api/iam/me/requests")).status_code == 401
                assert (await client.post("/api/iam/onboarding", json={
                    "display_name": "Anon", "ai_governance_ack": True,
                })).status_code == 401
                assert (await client.patch("/api/iam/me/preferences", json={"default_view": "ops"})).status_code == 401
                assert (await client.post("/api/iam/join-requests", json={"team_slug": "t1"})).status_code == 401
                assert (await client.post("/api/iam/assistance-request", json={"message": "help"})).status_code == 401

                hdr = _jwt_headers(monkeypatch, "member@redhat.com", name="Member")

                # Un-onboarded PATCH /api/iam/me/preferences -> 403 onboarding_required even when enforcement is off
                r_unonb = await client.patch("/api/iam/me/preferences", headers=hdr, json={"default_view": "ops"})
                assert r_unonb.status_code == 403
                assert r_unonb.json()["detail"] == "onboarding_required"

                # Missing ai_governance_ack_at even if onboarding_completed_at is somehow set -> 403 onboarding_required
                from dataclasses import replace as dc_replace
                cur = drv.repo._store.users["member@redhat.com"]
                drv.repo._store.users["member@redhat.com"] = dc_replace(
                    cur, onboarding_completed_at=datetime.now(timezone.utc), ai_governance_ack_at=None,
                )
                await drv.cache.invalidate_user("member@redhat.com")
                r_noack = await client.patch("/api/iam/me/preferences", headers=hdr, json={"default_view": "ops"})
                assert r_noack.status_code == 403
                assert r_noack.json()["detail"] == "onboarding_required"

                # Reset user back to un-onboarded and test invalid onboarding payloads
                drv.repo._store.users["member@redhat.com"] = cur
                await drv.cache.invalidate_user("member@redhat.com")

                # extra="forbid" -> 422
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "Member", "ai_governance_ack": True, "unexpected_key": 1,
                })).status_code == 422

                # ai_governance_ack=False -> 400
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "Member", "ai_governance_ack": False,
                })).status_code == 400

                # Invalid GitHub / GitLab -> 400
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "Member", "github_username": "-bad--gh", "ai_governance_ack": True,
                })).status_code == 400
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "Member", "gitlab_username": "bad..gl", "ai_governance_ack": True,
                })).status_code == 400

                # Forbidden display_name chars -> 400
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "<script>alert(1)</script>", "ai_governance_ack": True,
                })).status_code == 400

                # >10 join_team_slugs -> 422
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "Member", "join_team_slugs": [f"t{i}" for i in range(11)], "ai_governance_ack": True,
                })).status_code == 422

                # Non-admin default_scope="global" -> 403
                assert (await client.post("/api/iam/onboarding", headers=hdr, json={
                    "display_name": "Member", "default_scope": "global", "ai_governance_ack": True,
                })).status_code == 403

                # Ex-admin default_scope='global' clamped to 'private' on /me and update_preferences
                hdr_ex = _jwt_headers(monkeypatch, "exadmin@redhat.com", name="ExAdmin")
                await drv.repo.upsert_jit_user(
                    email="exadmin@redhat.com", display_name="Ex", full_name="Ex",
                    is_platform_admin=True, is_platform_admin_source="manual",
                )
                assert (await client.post("/api/iam/onboarding", headers=hdr_ex, json={
                    "display_name": "ExAdmin", "default_scope": "global", "ai_governance_ack": True,
                })).status_code == 200
                await drv.repo.set_platform_admin(target_email="exadmin@redhat.com", is_admin=False, actor_email="admin@redhat.com")
                await drv.cache.invalidate_user("exadmin@redhat.com")

                me_ex = (await client.get("/api/iam/me", headers=hdr_ex)).json()
                assert me_ex["default_scope"] == "private"
                patch_ex = await client.patch("/api/iam/me/preferences", headers=hdr_ex, json={"default_view": "ops"})
                assert patch_ex.status_code == 200
                assert patch_ex.json()["user"]["default_scope"] == "private"

        # Degraded PG outage -> 503 on iam_onboarding.py & iam_inbox.py
        async with IamHttpDriver(healthy_pool=False) as degraded_drv:
            hdr_d = _jwt_headers(monkeypatch, "member@redhat.com", name="Member")
            async with degraded_drv.client() as client:
                assert (await client.get("/api/iam/me/requests", headers=hdr_d)).status_code == 503
                assert (await client.post("/api/iam/onboarding", headers=hdr_d, json={
                    "display_name": "Member", "ai_governance_ack": True,
                })).status_code == 503
                assert (await client.patch("/api/iam/me/preferences", headers=hdr_d, json={
                    "default_view": "ops",
                })).status_code == 503
                assert (await client.post("/api/iam/join-requests", headers=hdr_d, json={
                    "team_slug": "t1",
                })).status_code == 503
                assert (await client.post("/api/iam/assistance-request", headers=hdr_d, json={
                    "message": "help",
                })).status_code == 503


# =============================================================================
# T-6: PG16 + InMemory Parity for complete_onboarding & Join Request Cap
# =============================================================================


class TestT6OnboardingTransactionsAndCapParity:
    """Layer 1: T-6 — lock-first COALESCE onboarding, ROLE_RANK >= member strip, 404/409 cap, & notifier."""

    @pytest.mark.asyncio
    async def test_t6_inmemory_parity_viewer_upgrade_member_strip_409_cap_and_notifier(self):
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.models import DuplicatePendingRequestError, IAMNotFoundError, PrincipalContext
        from src.iam.onboarding import submit_user_onboarding
        from src.iam.onboarding_models import OnboardingInput

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="admin@redhat.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="ta@redhat.com", display_name="TA", full_name="TA")
        await repo.upsert_jit_user(email="u@redhat.com", display_name="User", full_name="User")

        for i in range(12):
            await repo.create_team(slug=f"team-{i}", name=f"Team {i}", actor_email="admin@redhat.com")
        await repo.create_team(slug="ci-release", name="CI Release", actor_email="admin@redhat.com")
        await repo.create_team(slug="cnv-storage", name="CNV Storage", actor_email="admin@redhat.com")

        await repo.upsert_membership(team_slug="ci-release", user_email="u@redhat.com", role="member", source="manual", actor_email="admin@redhat.com")
        await repo.upsert_membership(team_slug="cnv-storage", user_email="u@redhat.com", role="viewer", source="manual", actor_email="admin@redhat.com")
        await repo.upsert_membership(team_slug="cnv-storage", user_email="ta@redhat.com", role="team_admin", source="manual", actor_email="admin@redhat.com")

        # Unknown slug -> 404
        with pytest.raises(IAMNotFoundError):
            await repo.complete_onboarding(
                email="u@redhat.com",
                data=OnboardingInput(display_name="User", join_team_slugs=("does-not-exist",), ai_governance_ack=True),
            )

        notifier = SpyNotifier()
        cache = MagicMock()
        cache.invalidate_user = AsyncMock()
        principal = PrincipalContext.from_user(auth.UserContext(user_id="u", display_name="User", email="u@redhat.com"))

        # ci-release (member) is stripped, cnv-storage (viewer) creates a "member" upgrade request
        res = await submit_user_onboarding(
            repo=repo,
            cache=cache,
            notifier=notifier,
            principal=principal,
            data=OnboardingInput(
                display_name="User One",
                join_team_slugs=("ci-release", "cnv-storage", "team-0", "team-0"),
                ai_governance_ack=True,
            ),
        )
        created_slugs = {r.team_slug: r.requested_role for r in res.created_join_requests}
        assert created_slugs == {"cnv-storage": "member", "team-0": "member"}
        assert len(notifier.join_created) == 2

        # Repeat submit does not re-notify or overwrite onboarding_completed_at
        res2 = await submit_user_onboarding(
            repo=repo,
            cache=cache,
            notifier=notifier,
            principal=principal,
            data=OnboardingInput(
                display_name="User One",
                join_team_slugs=("cnv-storage", "team-0"),
                ai_governance_ack=True,
            ),
        )
        assert res2.created_join_requests == ()
        assert len(notifier.join_created) == 2
        assert res2.user.onboarding_completed_at == res.user.onboarding_completed_at

        # Fill up to 10 pending requests, then 11th raises DuplicatePendingRequestError on BOTH complete_onboarding & create_join_request
        for idx in range(1, 9):
            await repo.create_join_request(team_slug=f"team-{idx}", requester_email="u@redhat.com", requested_role="member")

        with pytest.raises(DuplicatePendingRequestError):
            await repo.create_join_request(team_slug="team-9", requester_email="u@redhat.com", requested_role="member")
        with pytest.raises(DuplicatePendingRequestError):
            await repo.complete_onboarding(
                email="u@redhat.com",
                data=OnboardingInput(display_name="User One", join_team_slugs=("team-9",), ai_governance_ack=True),
            )

    @pytest.mark.skipif(not IAM_TEST_DB_URL, reason="IAM_TEST_DATABASE_URL not set")
    @pytest.mark.asyncio
    async def test_t6_pg16_lock_first_coalesce_concurrency_and_pending_cap(self):
        from src.iam.models import DuplicatePendingRequestError, IAMNotFoundError
        from src.iam.onboarding_models import OnboardingInput

        pool, repo = await _open_clean_pg()
        try:
            await repo.upsert_jit_user(email="admin@redhat.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
            for i in range(12):
                await repo.create_team(slug=f"pg-t{i}", name=f"PG Team {i}", actor_email="admin@redhat.com")
            await repo.create_team(slug="pg-member", name="PG Member", actor_email="admin@redhat.com")
            await repo.create_team(slug="pg-viewer", name="PG Viewer", actor_email="admin@redhat.com")
            await repo.upsert_jit_user(email="race@redhat.com", display_name="Race", full_name="Race")
            await repo.upsert_membership(team_slug="pg-member", user_email="race@redhat.com", role="member", source="manual", actor_email="admin@redhat.com")
            await repo.upsert_membership(team_slug="pg-viewer", user_email="race@redhat.com", role="viewer", source="manual", actor_email="admin@redhat.com")

            # Unknown slug -> 404
            with pytest.raises(IAMNotFoundError):
                await repo.complete_onboarding(
                    email="race@redhat.com",
                    data=OnboardingInput(display_name="Race", join_team_slugs=("unknown-pg",), ai_governance_ack=True),
                )

            # Concurrent upsert_jit_user vs complete_onboarding must not deadlock
            res_onb, _ = await asyncio.gather(
                repo.complete_onboarding(
                    email="race@redhat.com",
                    data=OnboardingInput(
                        display_name="Race Custom",
                        join_team_slugs=("pg-member", "pg-viewer", "pg-t0"),
                        ai_governance_ack=True,
                    ),
                ),
                repo.upsert_jit_user(email="race@redhat.com", display_name="Race JIT", full_name="Race JIT"),
            )
            assert {r.team_slug: r.requested_role for r in res_onb.created_join_requests} == {
                "pg-viewer": "member",
                "pg-t0": "member",
            }
            ts1 = res_onb.user.onboarding_completed_at
            res_repeat = await repo.complete_onboarding(
                email="race@redhat.com",
                data=OnboardingInput(display_name="Race Custom", join_team_slugs=("pg-t0",), ai_governance_ack=True),
            )
            assert res_repeat.user.onboarding_completed_at == ts1
            assert res_repeat.created_join_requests == ()

            for idx in range(1, 9):
                await repo.create_join_request(team_slug=f"pg-t{idx}", requester_email="race@redhat.com", requested_role="member")

            with pytest.raises(DuplicatePendingRequestError):
                await repo.create_join_request(team_slug="pg-t9", requester_email="race@redhat.com", requested_role="member")
            with pytest.raises(DuplicatePendingRequestError):
                await repo.complete_onboarding(
                    email="race@redhat.com",
                    data=OnboardingInput(display_name="Race Custom", join_team_slugs=("pg-t9",), ai_governance_ack=True),
                )
        finally:
            await pool.close()


# =============================================================================
# T-7: R-1 Surface Isolation, _micro / _inflight Rebind & Slack-First Upgrade
# =============================================================================


class TestT7MultiSurfaceR1AndCacheCoalescing:
    """Layer 1: T-7 — 4-case R-1 isolation, healthy/degraded _inflight rebind, Slack-first L1 upgrade & G-3/G-4."""

    @pytest.mark.asyncio
    async def test_t7_r1_micro_inflight_and_slack_first_idp_admin_upgrade(self, monkeypatch):
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.models import IAMDatabaseUnavailableError
        from src.iam.reconciler import JITIdentityReconciler

        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True)
        reconciler = JITIdentityReconciler(repo)
        cache = RedisAuthzCache(redis, reconciler, pool=pool, ttl_s=60, micro_ttl_s=5.0)

        try:
            # Case (a): non-admin Web -> Slack with obs-admins role must NOT grant admin or break-glass
            web_user = auth.UserContext(user_id="w1", display_name="User A", email="a@redhat.com", source="dashboard", roles=[])
            slack_user_spoof = auth.UserContext(user_id="S1", display_name="User A", email="a@redhat.com", source="slack", roles=["obs-admins"])
            p_a_web = await cache.resolve(web_user)
            assert p_a_web.is_platform_admin is False
            p_a_slack = await cache.resolve(slack_user_spoof)
            assert p_a_slack.is_platform_admin is False
            assert p_a_slack.break_glass_eligible is False
            assert p_a_slack.source == "slack"

            # Case (b1): Web IdP admin -> Slack within 5s (_micro) -> Web within 5s (_micro)
            web_admin = auth.UserContext(
                user_id="wa1", display_name="Admin B", email="b@redhat.com",
                source="dashboard", roles=["obs-admins"], full_name="Admin B",
                jwt_exp=time.time() + 3600, groups_claim_present=True,
            )
            slack_admin = auth.UserContext(
                user_id="SA1", display_name="Slack B", email="b@redhat.com",
                source="slack", roles=["obs-admins"], full_name="Slack B",
            )
            p_b_web = await cache.resolve(web_admin)
            assert p_b_web.is_platform_admin is True
            assert p_b_web.break_glass_eligible is True

            p_b_slack = await cache.resolve(slack_admin)
            assert p_b_slack.is_platform_admin is True
            assert p_b_slack.source == "slack"
            assert p_b_slack.user_id == "SA1"
            assert p_b_slack.break_glass_eligible is False

            p_b_web2 = await cache.resolve(web_admin)
            assert p_b_web2.source == "dashboard"
            assert p_b_web2.break_glass_eligible is True

            # Case (b2): Concurrent cold-miss _inflight follower rebind (healthy + mid-flight degraded)
            cache._micro.clear()
            await redis.flushdb()
            entered = asyncio.Event()
            release = asyncio.Event()

            class _SlowReconciler:
                async def reconcile_user(self, u):
                    entered.set()
                    await release.wait()
                    return await reconciler.reconcile_user(u)

            slow_cache = RedisAuthzCache(redis, _SlowReconciler(), pool=pool, ttl_s=60, micro_ttl_s=5.0)
            t_leader = asyncio.create_task(slow_cache.resolve(web_admin))
            await entered.wait()
            t_follower = asyncio.create_task(slow_cache.resolve(slack_admin))
            await asyncio.sleep(0)
            release.set()
            r_leader, r_follower = await asyncio.gather(t_leader, t_follower)
            assert r_leader.source == "dashboard" and r_leader.break_glass_eligible is True
            assert r_follower.source == "slack" and r_follower.user_id == "SA1" and r_follower.break_glass_eligible is False

            # Mid-flight degraded follower rebind [SEC-R10-01] / A-L1
            entered2 = asyncio.Event()
            release2 = asyncio.Event()

            class _FailingReconciler:
                async def reconcile_user(self, u):
                    entered2.set()
                    await release2.wait()
                    raise IAMDatabaseUnavailableError("PG timeout")

            fail_cache = RedisAuthzCache(redis, _FailingReconciler(), pool=pool, ttl_s=60, micro_ttl_s=5.0)
            # Clear L1 so miss occurs
            await redis.flushdb()
            tf_leader = asyncio.create_task(fail_cache.resolve(web_admin))
            await entered2.wait()
            tf_follower = asyncio.create_task(fail_cache.resolve(slack_admin))
            await asyncio.sleep(0)
            release2.set()
            deg_leader, deg_follower = await asyncio.gather(tf_leader, tf_follower)
            assert deg_leader.iam_degraded is True and deg_leader.break_glass_eligible is True
            assert deg_follower.iam_degraded is True
            assert deg_follower.source == "slack"
            assert deg_follower.user_id == "SA1"
            assert deg_follower.break_glass_eligible is False

            # Case (c): Fresh Slack-only maintainer on cold DB miss -> NOT platform admin
            p_c = await cache.resolve(
                auth.UserContext(user_id="SC1", display_name="Slack C", email="c@redhat.com", source="slack", roles=["obs-admins"])
            )
            assert p_c.is_platform_admin is False
            assert p_c.break_glass_eligible is False

            # Case (d): Slack-first new IdP admin promotes immediately on Web; manually demoted stays cached
            slack_first = auth.UserContext(user_id="SD1", display_name="D", email="d@redhat.com", source="slack", roles=["obs-admins"])
            web_second = auth.UserContext(
                user_id="wd1", display_name="D", email="d@redhat.com", source="dashboard",
                roles=["obs-admins"], jwt_exp=time.time() + 3600, groups_claim_present=True,
            )
            p_d_slack = await cache.resolve(slack_first)
            assert p_d_slack.is_platform_admin is False and p_d_slack.is_platform_admin_source is None
            p_d_web = await cache.resolve(web_second)
            assert p_d_web.is_platform_admin is True

            # Manually demoted admin must remain non-admin across L1 hits
            await repo.upsert_jit_user(
                email="demoted@redhat.com", display_name="Dem", full_name="Dem",
                is_platform_admin=False, is_platform_admin_source="manual",
            )
            from dataclasses import replace as dc_replace
            repo._store.users["demoted@redhat.com"] = dc_replace(
                repo._store.users["demoted@redhat.com"], is_platform_admin=False, is_platform_admin_source="manual"
            )
            dem_slack = auth.UserContext(user_id="SD2", display_name="Dem", email="demoted@redhat.com", source="slack", roles=[])
            dem_web = auth.UserContext(
                user_id="wd2", display_name="Dem", email="demoted@redhat.com", source="dashboard",
                roles=["obs-admins"], jwt_exp=time.time() + 3600, groups_claim_present=True,
            )
            p_dem_1 = await cache.resolve(dem_slack)
            assert p_dem_1.is_platform_admin is False
            assert p_dem_1.is_platform_admin_source == "manual"
            p_dem_2 = await cache.resolve(dem_web)
            assert p_dem_2.is_platform_admin is False

            # G-3 & G-4: cache_pubsub.py <= 97L and dataclasses.fields(UserContext) per-surface coverage
            cache_pubsub_lines = (REPO_ROOT / "src" / "iam" / "cache_pubsub.py").read_text().splitlines()
            assert len(cache_pubsub_lines) <= 97, f"cache_pubsub.py has {len(cache_pubsub_lines)} lines (G-3 <= 97L)"

            from src.iam.cache_pubsub import rebind_principal

            rebound = rebind_principal(p_b_web, slack_admin, "b@redhat.com", res="l1")
            user_ctx_fields = {f.name for f in dataclasses.fields(auth.UserContext)}
            for fname in user_ctx_fields:
                assert hasattr(rebound, fname)
            assert rebound.source == "slack"
            assert rebound.user_id == "SA1"
            assert rebound.full_name == "Slack B"
            assert rebound.roles == ["obs-admins"]
        finally:
            await redis.aclose()


# =============================================================================
# T-8: Request Decisions Use-Case, R-2, [SEC-01], JOIN_ROLES & Race Winner
# =============================================================================


class TestT8RequestDecisionsAndR2:
    """Layer 1: T-8 — R-2 team-scope 403, [SEC-01] 403, JOIN_ROLES 400 before already_decided, REST 400 vs Slack winner."""

    @pytest.mark.asyncio
    async def test_t8_decisions_use_case_and_rest_vs_slack_race(self, monkeypatch):
        from src.iam.models import AdminGuardrailError, IAMForbiddenError, IAMNotFoundError, PrincipalContext, TeamMembershipClaim
        from src.iam.request_decisions import decide_join_request_use_case, resolve_assistance_use_case

        monkeypatch.setenv("IAM_ENABLED", "true")
        async with IamHttpDriver() as drv:
            await drv.repo.upsert_jit_user(email="pa@redhat.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
            await drv.repo.upsert_jit_user(email="ta-a@redhat.com", display_name="TA-A", full_name="TA-A")
            await drv.repo.upsert_jit_user(email="req@redhat.com", display_name="Req", full_name="Req")
            await drv.repo.create_team(slug="team-a", name="Team A", actor_email="pa@redhat.com")
            await drv.repo.create_team(slug="team-b", name="Team B", actor_email="pa@redhat.com")
            await drv.repo.create_team(slug="team-empty", name="Team Empty", actor_email="pa@redhat.com")
            await drv.repo.upsert_membership(team_slug="team-a", user_email="ta-a@redhat.com", role="team_admin", source="manual", actor_email="pa@redhat.com")

            jr_b = await drv.repo.create_join_request(team_slug="team-b", requester_email="req@redhat.com", requested_role="member")
            ar = await drv.repo.create_assistance_request(requester_email="req@redhat.com", message="need team")

            ta_a_principal = PrincipalContext.from_user(
                auth.UserContext(user_id="ta-a", display_name="TA-A", email="ta-a@redhat.com"),
                is_platform_admin=False,
                team_memberships=(TeamMembershipClaim("team-a", "team_admin", "manual"),),
            )
            pa_principal = PrincipalContext.from_user(
                auth.UserContext(user_id="pa", display_name="PA", email="pa@redhat.com"),
                is_platform_admin=True,
            )

            # R-2: Team A team_admin cannot decide Team B join request -> IAMForbiddenError (403)
            with pytest.raises(IAMForbiddenError):
                await decide_join_request_use_case(
                    repo=drv.repo, cache=drv.cache, notifier=None,
                    actor=ta_a_principal, request_id=jr_b.id, approve=True,
                )

            # [SEC-01]: team_admin cannot resolve assistance request -> IAMForbiddenError (403)
            with pytest.raises(IAMForbiddenError):
                await resolve_assistance_use_case(
                    repo=drv.repo, cache=drv.cache, notifier=None,
                    actor=ta_a_principal, request_id=ar.id, assigned_team_slug="team-a", role="member",
                )

            # Invalid team on resolve_assistance leaves status == 'pending'
            with pytest.raises(IAMNotFoundError):
                await resolve_assistance_use_case(
                    repo=drv.repo, cache=drv.cache, notifier=None,
                    actor=pa_principal, request_id=ar.id, assigned_team_slug="no-such-team", role="member",
                )
            ar_still_pending = await drv.repo.get_assistance_request(ar.id)
            assert ar_still_pending is not None and ar_still_pending.status == "pending"

            # JOIN_ROLES ceiling (role="team_admin") raises AdminGuardrailError BEFORE already_decided
            with pytest.raises(AdminGuardrailError):
                await decide_join_request_use_case(
                    repo=drv.repo, cache=drv.cache, notifier=None,
                    actor=pa_principal, request_id=jr_b.id, approve=True, role="team_admin",
                )
            with pytest.raises(AdminGuardrailError):
                await resolve_assistance_use_case(
                    repo=drv.repo, cache=drv.cache, notifier=None,
                    actor=pa_principal, request_id=ar.id, assigned_team_slug="team-a", role="team_admin",
                )

            # Commit via Web REST, then test REST 400 vs Slack re-fetched DecisionOutcome(already_decided=True)
            hdr_pa = _jwt_headers(monkeypatch, "pa@redhat.com", name="PA")
            hdr_ta = _jwt_headers(monkeypatch, "ta-a@redhat.com", name="TA-A")
            async with drv.client() as client:
                # REST R-2 -> 403
                assert (await client.post(
                    f"/api/iam/join-requests/{jr_b.id}/decision",
                    headers=hdr_ta,
                    json={"approve": True, "role": "member"},
                )).status_code == 403
                # REST JOIN_ROLES ceiling -> 400
                assert (await client.post(
                    f"/api/iam/assistance-requests/{ar.id}/resolve",
                    headers=hdr_pa,
                    json={"assigned_team_slug": "team-a", "role": "team_admin"},
                )).status_code == 400

                # REST winner commits
                r_win = await client.post(
                    f"/api/iam/join-requests/{jr_b.id}/decision",
                    headers=hdr_pa,
                    json={"approve": True, "role": "member"},
                )
                assert r_win.status_code == 200

                # REST loser -> 400 Bad Request
                r_lose = await client.post(
                    f"/api/iam/join-requests/{jr_b.id}/decision",
                    headers=hdr_pa,
                    json={"approve": False},
                )
                assert r_lose.status_code == 400

                # Even on already-decided record, role="team_admin" still raises 400 AdminGuardrailError first
                with pytest.raises(AdminGuardrailError):
                    await decide_join_request_use_case(
                        repo=drv.repo, cache=drv.cache, notifier=None,
                        actor=pa_principal, request_id=jr_b.id, approve=True, role="team_admin",
                    )

            # Slack loser re-fetches winner record with already_decided=True
            slack_loser = await decide_join_request_use_case(
                repo=drv.repo, cache=drv.cache, notifier=None,
                actor=pa_principal, request_id=jr_b.id, approve=False,
            )
            assert slack_loser.already_decided is True
            assert slack_loser.record.status == "approved"
            assert slack_loser.record.decided_by == "pa@redhat.com"

            # 0-team_admin team falls back to notifying all platform_admins
            from src.iam.onboarding import submit_user_onboarding
            from src.iam.onboarding_models import OnboardingInput

            notifier = SpyNotifier()
            req_p = PrincipalContext.from_user(auth.UserContext(user_id="req", display_name="Req", email="req@redhat.com"))
            await submit_user_onboarding(
                repo=drv.repo,
                cache=drv.cache,
                notifier=notifier,
                principal=req_p,
                data=OnboardingInput(display_name="Req User", join_team_slugs=("team-empty",), ai_governance_ack=True),
            )
            assert len(notifier.join_created) == 1
            assert "pa@redhat.com" in notifier.join_created[0][1]
