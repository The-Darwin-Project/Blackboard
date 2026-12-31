# BlackBoard/tests/test_iam_schema_and_pg_integration.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for T-4, T-5, T-6 (InMemory parity always-run + live PG16 asyncpg when IAM_TEST_DATABASE_URL set).
# 2. [Pattern]: Layer 3 drivers wrap InMemoryIAMRepository & PostgresIAMRepository; imports SUT lazily inside fixtures/drivers so pytest collects cleanly in RED phase.
"""ATDD specs for IAM models, schema DDL, InMemory parity, and PG16 integration (T-4, T-5, T-6)."""
from __future__ import annotations

import asyncio
import os
import uuid

import pytest

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

IAM_TEST_DB_URL = os.getenv("IAM_TEST_DATABASE_URL", "")


class InMemoryIAMDriver:
    """Layer 3: In-memory IAM repository & bootstrap driver."""

    def create_repo(self):
        from src.iam.memory_repo import InMemoryIAMRepository
        return InMemoryIAMRepository()


class PostgresIAMDriver:
    """Layer 3: Real PG16 asyncpg pool + PostgresIAMRepository driver."""

    async def open_clean(self):
        from src.iam.pool import IAMDatabasePool
        from src.iam.repository import PostgresIAMRepository

        pool = IAMDatabasePool(dsn=IAM_TEST_DB_URL, acquire_timeout=2.0)
        await pool.connect()
        repo = PostgresIAMRepository(pool)
        await repo.ensure_schema()
        async with pool.acquire() as conn:
            await conn.execute(
                "TRUNCATE TABLE iam_audit_log, argocd_instance_seed_meta, argocd_instances, "
                "team_resource_bindings, assistance_requests, "
                "team_join_requests, team_memberships, workspaces, teams, users CASCADE"
            )
        return pool, repo


class IAMRepositoryDSL:
    """Layer 2: Domain operations across repository ports."""

    def __init__(self, repo) -> None:
        self.repo = repo

    async def seed_user(self, email: str, *, display_name: str = "User", is_platform_admin: bool = False, admin_source: str | None = None):
        await self.repo.upsert_jit_user(
            email=email,
            display_name=display_name,
            full_name=display_name,
            is_platform_admin=is_platform_admin,
            is_platform_admin_source=admin_source,
        )
        await self.repo.ensure_private_workspace(email)

    async def seed_team(self, slug: str, name: str, *, idp_groups: list[str] | None = None, actor: str = "system"):
        return await self.repo.create_team(
            slug=slug,
            name=name,
            description="",
            idp_groups=idp_groups or [],
            actor_email=actor,
        )


# =============================================================================
# Always-run Unit & Parity Tests (InMemoryIAMRepository + Models + Bootstrap)
# =============================================================================


class TestIAMModelsAndPrincipalContext:
    """Layer 1: PrincipalContext defaults, email normalization, and role helpers."""

    def test_principal_context_defaults_and_role_helpers(self):
        from src.auth import UserContext
        from src.iam.models import PrincipalContext, TeamMembershipClaim, normalize_email

        assert normalize_email("  Alice@RedHat.COM ") == "alice@redhat.com"
        assert normalize_email("") is None
        assert normalize_email(None) is None

        user = UserContext(user_id="u1", display_name="alice", email="Alice@RedHat.COM", roles=["dev"])
        principal = PrincipalContext.from_user(
            user,
            resolution="l1",
            team_memberships=(
                TeamMembershipClaim(team_slug="cnv-qe", role="maintainer", source="idp"),
                TeamMembershipClaim(team_slug="viewer-only", role="viewer", source="manual"),
            ),
        )
        assert principal.email == "Alice@RedHat.COM"
        assert principal.resolution == "l1"
        assert principal.iam_degraded is False
        assert principal.break_glass_eligible is False
        assert principal.is_platform_admin is False
        assert principal.has_team_role("cnv-qe", "viewer") is True
        assert principal.has_team_role("cnv-qe", "member") is True
        assert principal.has_team_role("cnv-qe", "maintainer") is True
        assert principal.has_team_role("cnv-qe", "team_admin") is False
        assert principal.has_team_role("viewer-only", "member") is False
        assert principal.managed_team_slugs() == []

        admin_principal = PrincipalContext.from_user(
            user,
            team_memberships=(TeamMembershipClaim(team_slug="ci-release", role="team_admin", source="manual"),),
        )
        assert admin_principal.managed_team_slugs() == ["ci-release"]


class TestInMemoryIAMParity:
    """Layer 1: T-4 / T-5 / T-6 parity against InMemoryIAMRepository."""

    @pytest.mark.asyncio
    async def test_t4_bootstrap_promotes_unclaimed_admins_and_preserves_manual_demotion(self):
        from src.iam.bootstrap import run_iam_bootstrap

        repo = InMemoryIAMDriver().create_repo()
        dsl = IAMRepositoryDSL(repo)
        # User already manually demoted in UI -> source='manual', is_platform_admin=False
        await dsl.seed_user("demoted@redhat.com", is_platform_admin=False, admin_source="manual")
        # User logged in previously without admin source -> source=None
        await dsl.seed_user("late@redhat.com", is_platform_admin=False, admin_source=None)

        await run_iam_bootstrap(
            repo,
            bootstrap_teams_env="ci-release:CI Release:ci-release-team",
            bootstrap_admins_env="demoted@redhat.com,late@redhat.com,brandnew@redhat.com",
        )

        demoted = await repo.fetch_principal("demoted@redhat.com")
        assert demoted is not None and demoted.is_platform_admin is False

        late = await repo.fetch_principal("late@redhat.com")
        assert late is not None and late.is_platform_admin is True
        assert late.is_platform_admin_source == "bootstrap"

        brandnew = await repo.fetch_principal("brandnew@redhat.com")
        assert brandnew is not None and brandnew.is_platform_admin is True
        assert brandnew.is_platform_admin_source == "bootstrap"

    @pytest.mark.asyncio
    async def test_t5_resource_binding_collision_and_pending_request_cap(self):
        from src.iam.models import DuplicatePendingRequestError, ResourceAlreadyBoundError

        repo = InMemoryIAMDriver().create_repo()
        dsl = IAMRepositoryDSL(repo)
        await dsl.seed_user("requester@redhat.com")
        await dsl.seed_user("admin@redhat.com", is_platform_admin=True, admin_source="bootstrap")
        await dsl.seed_team("ci-release", "CI Release")
        await dsl.seed_team("cnv-qe", "CNV QE")

        await repo.create_binding(
            team_slug="ci-release",
            resource_type="gitlab_repo",
            resource_key="openshift-virtualization/release-app",
            actor_email="admin@redhat.com",
        )
        with pytest.raises(ResourceAlreadyBoundError):
            await repo.create_binding(
                team_slug="cnv-qe",
                resource_type="gitlab_repo",
                resource_key="openshift-virtualization/release-app",
                actor_email="admin@redhat.com",
            )

        await repo.create_assistance_request(requester_email="requester@redhat.com", message="Need onboarding")
        with pytest.raises(DuplicatePendingRequestError):
            await repo.create_assistance_request(requester_email="requester@redhat.com", message="Second spam")

        await repo.create_join_request(
            team_slug="ci-release",
            requester_email="requester@redhat.com",
            requested_role="member",
            message="Please add me",
        )
        with pytest.raises(DuplicatePendingRequestError):
            await repo.create_join_request(
                team_slug="ci-release",
                requester_email="requester@redhat.com",
                requested_role="member",
                message="Duplicate",
            )

    @pytest.mark.asyncio
    async def test_t6_sql_d2_non_downgrade_idp_promotion_and_guardrails(self):
        from src.iam.models import AdminGuardrailError, IdpManagedError

        repo = InMemoryIAMDriver().create_repo()
        dsl = IAMRepositoryDSL(repo)
        await dsl.seed_user("alice@redhat.com")
        await dsl.seed_user("admin@redhat.com", is_platform_admin=True, admin_source="bootstrap")
        await dsl.seed_team("ci-release", "CI Release", idp_groups=["ci-release-team"])

        # Promote Alice manually to maintainer first
        await repo.upsert_membership(
            team_slug="ci-release",
            user_email="alice@redhat.com",
            role="maintainer",
            source="manual",
            actor_email="admin@redhat.com",
        )
        # Reconcile IdP membership -> ON CONFLICT DO NOTHING must preserve maintainer & manual
        await repo.reconcile_idp_memberships("alice@redhat.com", ["ci-release"], [])
        p_alice = await repo.fetch_principal("alice@redhat.com")
        claim = next(m for m in p_alice.team_memberships if m.team_slug == "ci-release")
        assert claim.role == "maintainer"
        assert claim.source == "manual"

        # Seed Bob via IdP ('member', source='idp')
        await dsl.seed_user("bob@redhat.com")
        await repo.reconcile_idp_memberships("bob@redhat.com", ["ci-release"], [])
        # Promote Bob to team_admin -> MUST keep source='idp'
        await repo.upsert_membership(
            team_slug="ci-release",
            user_email="bob@redhat.com",
            role="team_admin",
            source="manual",
            actor_email="admin@redhat.com",
        )
        p_bob = await repo.fetch_principal("bob@redhat.com")
        bob_claim = next(m for m in p_bob.team_memberships if m.team_slug == "ci-release")
        assert bob_claim.role == "team_admin"
        assert bob_claim.source == "idp"

        # Downgrading idp row to viewer or deleting idp row raises IdpManagedError (409)
        with pytest.raises(IdpManagedError):
            await repo.upsert_membership(
                team_slug="ci-release",
                user_email="bob@redhat.com",
                role="viewer",
                source="manual",
                actor_email="admin@redhat.com",
            )
        with pytest.raises(IdpManagedError):
            await repo.remove_membership(
                team_slug="ci-release",
                user_email="bob@redhat.com",
                actor_email="admin@redhat.com",
            )

        # C6-L6: Reconcile revocation must NOT silently delete sole team_admin
        await repo.reconcile_idp_memberships("bob@redhat.com", [], ["ci-release"])
        p_bob_after = await repo.fetch_principal("bob@redhat.com")
        assert any(m.team_slug == "ci-release" and m.role == "team_admin" for m in p_bob_after.team_memberships)

        # Sole platform_admin self-demote / last-admin guardrails
        with pytest.raises(AdminGuardrailError):
            await repo.set_platform_admin(
                target_email="admin@redhat.com",
                is_admin=False,
                actor_email="admin@redhat.com",
            )

    @pytest.mark.asyncio
    async def test_t6_clearing_idp_groups_reconciles_and_allows_orphan_removal(self):
        from src.iam.models import IdpManagedError
        from src.iam.memory_store import now_utc
        from src.iam.records import TeamMemberRecord

        repo = InMemoryIAMDriver().create_repo()
        dsl = IAMRepositoryDSL(repo)
        for em in ("alice@redhat.com", "bob@redhat.com", "carol@redhat.com", "dave@redhat.com", "orphan@redhat.com"):
            await dsl.seed_user(em)
        await dsl.seed_user("admin@redhat.com", is_platform_admin=True, admin_source="bootstrap")
        await dsl.seed_team("ci-release", "CI Release", idp_groups=["ci-release-team"])

        for em in ("alice@redhat.com", "bob@redhat.com", "carol@redhat.com"):
            await repo.reconcile_idp_memberships(em, ["ci-release"], [])
        await repo.upsert_membership(team_slug="ci-release", user_email="bob@redhat.com", role="maintainer", source="manual", actor_email="admin@redhat.com")
        await repo.upsert_membership(team_slug="ci-release", user_email="carol@redhat.com", role="team_admin", source="manual", actor_email="admin@redhat.com")
        await repo.upsert_membership(team_slug="ci-release", user_email="dave@redhat.com", role="member", source="manual", actor_email="admin@redhat.com")

        # While idp_groups is non-empty, IdP member cannot be manually removed
        with pytest.raises(IdpManagedError):
            await repo.remove_membership(team_slug="ci-release", user_email="alice@redhat.com", actor_email="admin@redhat.com")

        # Clearing idp_groups=[] promotes maintainer/team_admin -> manual and removes unpromoted member
        updated = await repo.update_team(slug="ci-release", idp_groups=[], actor_email="admin@redhat.com")
        assert updated.idp_groups == ()
        members = {m.user_email: m for m in await repo.list_team_members("ci-release")}
        assert "alice@redhat.com" not in members
        assert members["bob@redhat.com"].role == "maintainer" and members["bob@redhat.com"].source == "manual"
        assert members["carol@redhat.com"].role == "team_admin" and members["carol@redhat.com"].source == "manual"
        assert members["dave@redhat.com"].role == "member" and members["dave@redhat.com"].source == "manual"
        assert any(a.action == "idp_groups_cleared_reconcile" and a.target_id == "ci-release" for a in await repo.list_audit_log(limit=10))

        # Pre-existing orphaned source='idp' row on a team with idp_groups=() can be removed
        repo._store.memberships[("ci-release", "orphan@redhat.com")] = TeamMemberRecord("ci-release", "orphan@redhat.com", "member", "idp", "idp_sync", now_utc())
        await repo.remove_membership(team_slug="ci-release", user_email="orphan@redhat.com", actor_email="admin@redhat.com")
        assert all(m.user_email != "orphan@redhat.com" for m in await repo.list_team_members("ci-release"))

    @pytest.mark.asyncio
    async def test_t6_pg_repo_teams_clearing_idp_groups_and_orphan_removal_sql(self):
        from contextlib import asynccontextmanager
        from datetime import datetime, timezone
        from unittest.mock import AsyncMock, MagicMock
        from src.iam.repo_teams import remove_membership, update_team

        executed: list[tuple[str, tuple]] = []
        conn = AsyncMock()
        conn.transaction = MagicMock(return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock()))
        async def _execute(sql, *args): executed.append((sql, args)); return "DELETE 1"
        conn.execute = _execute
        async def _fetchrow(sql, *args):
            if "FROM teams" in sql: return {"slug": "t1", "name": "T1", "description": "", "idp_groups": ["g1"], "slack_channel_id": None, "created_at": datetime.now(timezone.utc)}
            if "UPDATE teams" in sql: return {"slug": "t1", "name": "T1", "description": "", "idp_groups": [], "slack_channel_id": None, "created_at": datetime.now(timezone.utc)}
            return {"role": "member", "source": "idp"}
        async def _fetch(sql, *args):
            executed.append((sql, args))
            return [{"user_email": "bob@redhat.com"}] if "UPDATE team_memberships" in sql else [{"user_email": "alice@redhat.com"}]
        async def _fetchval(sql, *args):
            return "[]" if "SELECT idp_groups" in sql else 1
        conn.fetchrow, conn.fetch, conn.fetchval = _fetchrow, _fetch, _fetchval
        @asynccontextmanager
        async def _acq(): yield conn
        pool = MagicMock(acquire=_acq)

        rec = await update_team(pool, slug="t1", idp_groups=[], actor_email="admin@redhat.com")
        assert rec.idp_groups == ()
        assert any("UPDATE team_memberships SET source = 'manual'" in s for s, _ in executed)
        assert any("DELETE FROM team_memberships" in s for s, _ in executed)
        await remove_membership(pool, team_slug="t1", user_email="orphan@redhat.com", actor_email="admin@redhat.com")
        assert any("DELETE FROM team_memberships WHERE team_slug = $1 AND user_email = $2" in s for s, _ in executed)


# =============================================================================
# Live PostgreSQL 16 Integration Tests (Skipped ONLY if IAM_TEST_DATABASE_URL unset)
# =============================================================================


@pytest.mark.skipif(not IAM_TEST_DB_URL, reason="IAM_TEST_DATABASE_URL not set")
class TestPostgres16IAMIntegration:
    """Layer 1: T-4, T-5, T-6 against real PostgreSQL 16 asyncpg."""

    @pytest.mark.asyncio
    async def test_t4_concurrent_ddl_and_late_bootstrap_on_pg16(self):
        from src.iam.bootstrap import run_iam_bootstrap
        from src.iam.schema import ensure_iam_schema

        pool, repo = await PostgresIAMDriver().open_clean()
        try:
            async def _run_ddl():
                async with pool.acquire() as conn:
                    await ensure_iam_schema(conn)

            await asyncio.gather(*[_run_ddl() for _ in range(5)])

            await repo.upsert_jit_user(
                email="late-pg@redhat.com",
                display_name="Late",
                full_name="Late",
                is_platform_admin=False,
                is_platform_admin_source=None,
            )
            await repo.upsert_jit_user(
                email="demoted-pg@redhat.com",
                display_name="Demoted",
                full_name="Demoted",
                is_platform_admin=False,
                is_platform_admin_source="manual",
            )

            await run_iam_bootstrap(
                repo,
                pool=pool,
                bootstrap_teams_env="ci-release:CI Release:ci-release-team",
                bootstrap_admins_env="late-pg@redhat.com,demoted-pg@redhat.com",
            )

            late = await repo.fetch_principal("late-pg@redhat.com")
            demoted = await repo.fetch_principal("demoted-pg@redhat.com")
            assert late is not None and late.is_platform_admin is True
            assert late.is_platform_admin_source == "bootstrap"
            assert demoted is not None and demoted.is_platform_admin is False
        finally:
            await pool.close()

    @pytest.mark.asyncio
    async def test_t5_pg16_unique_binding_and_pending_request_constraints(self):
        from src.iam.models import DuplicatePendingRequestError, ResourceAlreadyBoundError

        pool, repo = await PostgresIAMDriver().open_clean()
        try:
            await repo.upsert_jit_user(email="u1@redhat.com", display_name="U1", full_name="U1")
            await repo.upsert_jit_user(
                email="admin@redhat.com", display_name="Admin", full_name="Admin",
                is_platform_admin=True, is_platform_admin_source="bootstrap",
            )
            await repo.create_team(slug="ci-release", name="CI", description="", idp_groups=[], actor_email="admin@redhat.com")
            await repo.create_team(slug="cnv-qe", name="QE", description="", idp_groups=[], actor_email="admin@redhat.com")

            await repo.create_binding(
                team_slug="ci-release",
                resource_type="gitlab_repo",
                resource_key="openshift-virtualization/release-app",
                actor_email="admin@redhat.com",
            )
            with pytest.raises(ResourceAlreadyBoundError):
                await repo.create_binding(
                    team_slug="cnv-qe",
                    resource_type="gitlab_repo",
                    resource_key="openshift-virtualization/release-app",
                    actor_email="admin@redhat.com",
                )

            await repo.create_assistance_request(requester_email="u1@redhat.com", message="help")
            with pytest.raises(DuplicatePendingRequestError):
                await repo.create_assistance_request(requester_email="u1@redhat.com", message="help again")
        finally:
            await pool.close()

    @pytest.mark.asyncio
    async def test_t6_pg16_sql_d2_idp_promotion_and_sole_team_admin_guard(self):
        from src.iam.models import IdpManagedError

        pool, repo = await PostgresIAMDriver().open_clean()
        try:
            await repo.upsert_jit_user(email="bob@redhat.com", display_name="Bob", full_name="Bob")
            await repo.upsert_jit_user(
                email="admin@redhat.com", display_name="Admin", full_name="Admin",
                is_platform_admin=True, is_platform_admin_source="bootstrap",
            )
            await repo.create_team(
                slug="ci-release", name="CI", description="",
                idp_groups=["g1", "g2"], actor_email="admin@redhat.com",
            )
            await repo.reconcile_idp_memberships("bob@redhat.com", ["ci-release"], [])
            await repo.upsert_membership(
                team_slug="ci-release", user_email="bob@redhat.com",
                role="team_admin", source="manual", actor_email="admin@redhat.com",
            )
            p = await repo.fetch_principal("bob@redhat.com")
            claim = next(m for m in p.team_memberships if m.team_slug == "ci-release")
            assert claim.role == "team_admin" and claim.source == "idp"

            with pytest.raises(IdpManagedError):
                await repo.remove_membership(team_slug="ci-release", user_email="bob@redhat.com", actor_email="admin@redhat.com")

            # C6-L6: sole team_admin preserved even when team in revocable_team_slugs
            await repo.reconcile_idp_memberships("bob@redhat.com", [], ["ci-release"])
            p_after = await repo.fetch_principal("bob@redhat.com")
            assert any(m.team_slug == "ci-release" and m.role == "team_admin" for m in p_after.team_memberships)
        finally:
            await pool.close()

    @pytest.mark.asyncio
    async def test_t6_pg16_clearing_idp_groups_reconciles_and_allows_orphan_removal(self):
        pool, repo = await PostgresIAMDriver().open_clean()
        try:
            for em in ("alice@redhat.com", "bob@redhat.com", "carol@redhat.com", "orphan@redhat.com"):
                await repo.upsert_jit_user(email=em, display_name=em, full_name=em)
            await repo.upsert_jit_user(email="admin@redhat.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
            await repo.create_team(slug="ci-release", name="CI", description="", idp_groups=["g1"], actor_email="admin@redhat.com")
            for em in ("alice@redhat.com", "bob@redhat.com", "carol@redhat.com"):
                await repo.reconcile_idp_memberships(em, ["ci-release"], [])
            await repo.upsert_membership(team_slug="ci-release", user_email="bob@redhat.com", role="maintainer", source="manual", actor_email="admin@redhat.com")
            await repo.upsert_membership(team_slug="ci-release", user_email="carol@redhat.com", role="team_admin", source="manual", actor_email="admin@redhat.com")

            updated = await repo.update_team(slug="ci-release", idp_groups=[], actor_email="admin@redhat.com")
            assert updated.idp_groups == ()
            members = {m.user_email: m for m in await repo.list_team_members("ci-release")}
            assert "alice@redhat.com" not in members
            assert members["bob@redhat.com"].source == "manual" and members["carol@redhat.com"].source == "manual"

            async with pool.acquire() as conn:
                await conn.execute("INSERT INTO team_memberships (team_slug, user_email, role, source, granted_by) VALUES ('ci-release', 'orphan@redhat.com', 'member', 'idp', 'idp_sync')")
            await repo.remove_membership(team_slug="ci-release", user_email="orphan@redhat.com", actor_email="admin@redhat.com")
            assert all(m.user_email != "orphan@redhat.com" for m in await repo.list_team_members("ci-release"))
        finally:
            await pool.close()
