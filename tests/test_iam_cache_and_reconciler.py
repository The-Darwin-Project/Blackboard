# BlackBoard/tests/test_iam_cache_and_reconciler.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for T-6c, L11 (SlackAccessGate scope-leak), T-8 (stampede, L10 pre-revoke, shield cancel, real Lua, Security Invariant #1), T-9b, T-9c, T-9d.
# 2. [Pattern]: Uses fakeredis.aioredis (with lupa Lua) and barrier-instrumented InMemoryIAMRepository; imports SUT lazily inside drivers/tests.
"""ATDD specs for RedisAuthzCache, JITIdentityReconciler, SlackAccessGate, and bootstrap recovery."""
from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from redis.exceptions import RedisError

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


class BarrierReconcilerDriver:
    """Layer 3: Wraps JITIdentityReconciler + counting/barrier hooks around InMemoryIAMRepository."""

    def __init__(self, repo, group_provider=None) -> None:
        from src.iam.reconciler import JITIdentityReconciler

        self.repo = repo
        self.reconciler = JITIdentityReconciler(repo, group_provider=group_provider)
        self.call_count = 0
        self.enter_event: asyncio.Event | None = None
        self.release_event: asyncio.Event | None = None
        self.fail_exc: Exception | None = None

    async def reconcile_user(self, user):
        self.call_count += 1
        if self.enter_event is not None:
            self.enter_event.set()
        if self.release_event is not None:
            await self.release_event.wait()
        if self.fail_exc is not None:
            raise self.fail_exc
        return await self.reconciler.reconcile_user(user)


class FakePool:
    """Layer 3: Lightweight pool stub for health_snapshot / is_healthy tests."""

    def __init__(self, *, healthy: bool = True) -> None:
        self.is_healthy = healthy
        self.connected = healthy

    def mark_healthy(self) -> None:
        self.is_healthy = True

    def mark_unhealthy(self) -> None:
        self.is_healthy = False

    def health_snapshot(self) -> dict:
        return {"healthy": self.is_healthy}


class TestSlackGateAndReconcilerPartialErrors:
    """Layer 1: T-6c (partial K8s error -> 0 revocations) & L11 (extra_lookup_groups check() deny)."""

    @pytest.mark.asyncio
    async def test_t6c_partial_k8s_error_causes_zero_revocations(self):
        from src.auth import UserContext
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="alice@redhat.com", display_name="Alice", full_name="Alice")
        await repo.upsert_jit_user(
            email="admin@redhat.com", display_name="Admin", full_name="Admin",
            is_platform_admin=True, is_platform_admin_source="bootstrap",
        )
        await repo.create_team(
            slug="multi-grp", name="Multi Group", description="",
            idp_groups=["grp-ok", "grp-failed"], actor_email="admin@redhat.com",
        )
        await repo.reconcile_idp_memberships("alice@redhat.com", ["multi-grp"], [])

        # Provider fetched only grp-ok (grp-failed errored out -> omitted from fetched_groups)
        provider = MagicMock()
        provider.get_user_group_snapshot = MagicMock(
            return_value=(frozenset(), frozenset({"grp-ok"}), True)
        )

        reconciler = JITIdentityReconciler(repo, group_provider=provider)
        principal = await reconciler.reconcile_user(
            UserContext(user_id="u1", display_name="Alice", email="alice@redhat.com", roles=[])
        )
        assert any(m.team_slug == "multi-grp" for m in principal.team_memberships), (
            "Partial K8s group failure must NOT revoke team membership"
        )

    @pytest.mark.asyncio
    async def test_l11_slack_access_gate_denies_extra_lookup_only_users(self):
        from src.slack_gate import SlackAccessGate

        gate = SlackAccessGate(
            group_names=["darwin-users"],
            maintainer_emails=set(),
            email_domain="redhat.com",
            sync_interval=300,
        )
        gate.set_extra_lookup_groups(["ci-release-team"])

        mock_api = MagicMock()

        def _get_group(group_arg, version, plural, name, _request_timeout=None):
            if name == "darwin-users":
                return {"users": ["allowed_user@redhat.com"]}
            if name == "ci-release-team":
                return {"users": ["extra_only@redhat.com"]}
            return {"users": []}

        mock_api.get_cluster_custom_object = MagicMock(side_effect=_get_group)
        gate._k8s_api = mock_api

        await gate._sync()

        assert gate.is_healthy is True
        assert "darwin-users" in gate.fetched_groups
        assert "ci-release-team" in gate.fetched_groups
        assert gate.check("allowed_user@redhat.com") is True
        assert gate.check("extra_only@redhat.com") is False, (
            "L11 scope leak: extra_lookup_groups member must NOT bypass SlackAccessGate.check()"
        )
        user_groups, fetched, healthy = gate.get_user_group_snapshot("extra_only@redhat.com")
        assert healthy is True
        assert "ci-release-team" in {g.lower() for g in user_groups}
        assert "ci-release-team" in {g.lower() for g in fetched}


class TestRedisAuthzCacheStampedeAndResilience:
    """Layer 1: T-8, T-9b, T-9c, T-9d, Security Invariant #1."""

    @pytest.mark.asyncio
    async def test_t8_eight_way_stampede_coalesces_to_single_repo_call(self):
        from src.auth import UserContext
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        driver = BarrierReconcilerDriver(repo)
        cache = RedisAuthzCache(redis, driver, pool=FakePool(healthy=True), ttl_s=60, micro_ttl_s=5.0)
        user = UserContext(user_id="u1", display_name="Alice", email="alice@redhat.com", roles=[])

        try:
            results = await asyncio.gather(*[cache.resolve(user) for _ in range(8)])
            assert driver.call_count == 1
            assert all(r.email == "alice@redhat.com" for r in results)
            assert results[0].resolution in ("db", "l1")
        finally:
            await redis.aclose()

    @pytest.mark.asyncio
    async def test_t8_l10_pre_revoke_leader_blocked_from_refilling_micro_and_lua_l1(self):
        """Given an in-flight miss started before admin revocation
        When admin revokes and calls invalidate_user() while leader is paused
        Then leader does NOT refill micro-cache or Redis L1, and next resolve() sees fresh state."""
        from src.auth import UserContext
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="alice@redhat.com", display_name="Alice", full_name="Alice")
        await repo.upsert_jit_user(
            email="admin@redhat.com", display_name="Admin", full_name="Admin",
            is_platform_admin=True, is_platform_admin_source="bootstrap",
        )
        await repo.create_team(slug="team-a", name="Team A", description="", idp_groups=[], actor_email="admin@redhat.com")
        await repo.upsert_membership(
            team_slug="team-a", user_email="alice@redhat.com",
            role="maintainer", source="manual", actor_email="admin@redhat.com",
        )

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        driver = BarrierReconcilerDriver(repo)
        driver.enter_event = asyncio.Event()
        driver.release_event = asyncio.Event()
        cache = RedisAuthzCache(redis, driver, pool=FakePool(healthy=True), ttl_s=60, micro_ttl_s=5.0)
        user = UserContext(user_id="u1", display_name="Alice", email="alice@redhat.com", roles=[])

        try:
            leader = asyncio.create_task(cache.resolve(user))
            await driver.enter_event.wait()

            # Admin removes membership and invalidates while leader is still paused
            await repo.remove_membership(team_slug="team-a", user_email="alice@redhat.com", actor_email="admin@redhat.com")
            await cache.invalidate_user("alice@redhat.com")

            # Let stale leader finish
            driver.release_event.set()
            await leader

            # Stop pausing on next resolve; must NOT read stale micro-cache or stale Redis L1
            driver.enter_event = None
            driver.release_event = None
            fresh = await cache.resolve(user)
            assert not any(m.team_slug == "team-a" for m in fresh.team_memberships), (
                "Stale pre-revoke leader leaked revoked membership into micro-cache or Redis L1"
            )
        finally:
            await redis.aclose()

    @pytest.mark.asyncio
    async def test_t8_lead_cancellation_shield_zero_runtime_warnings(self):
        from src.auth import UserContext
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        driver = BarrierReconcilerDriver(repo)
        driver.enter_event = asyncio.Event()
        driver.release_event = asyncio.Event()
        cache = RedisAuthzCache(redis, driver, pool=FakePool(healthy=True), ttl_s=60, micro_ttl_s=5.0)
        user = UserContext(user_id="u1", display_name="Alice", email="alice@redhat.com", roles=[])

        try:
            t1 = asyncio.create_task(cache.resolve(user))
            t2 = asyncio.create_task(cache.resolve(user))
            await driver.enter_event.wait()

            t1.cancel()
            with pytest.raises(asyncio.CancelledError):
                await t1

            driver.release_event.set()
            res2 = await t2
            assert res2.email == "alice@redhat.com"
        finally:
            await redis.aclose()

    @pytest.mark.asyncio
    async def test_t9b_unhealthy_pool_skips_repo_and_never_caches_degraded_invariant_1(self):
        """T-9b + Security Invariant #1: unhealthy pool -> 0 repo calls -> degraded in memory only, never cached."""
        from src.auth import UserContext
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        driver = BarrierReconcilerDriver(repo)
        pool = FakePool(healthy=False)
        cache = RedisAuthzCache(redis, driver, pool=pool, ttl_s=60, micro_ttl_s=5.0)
        user = UserContext(user_id="u1", display_name="Alice", email="alice@redhat.com", roles=["ci-release"])

        try:
            degraded = await cache.resolve(user)
            assert driver.call_count == 0
            assert degraded.resolution == "degraded"
            assert degraded.iam_degraded is True

            # Verify nothing degraded was cached in Redis or micro-cache when pool recovers
            pool.mark_healthy()
            recovered = await cache.resolve(user)
            assert driver.call_count == 1
            assert recovered.resolution == "db"
            assert recovered.iam_degraded is False
        finally:
            await redis.aclose()

    @pytest.mark.asyncio
    async def test_t9c_redis_error_and_stalled_redis_degrade_to_db_within_timeout(self):
        from src.auth import UserContext
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository

        repo = InMemoryIAMRepository()
        driver = BarrierReconcilerDriver(repo)
        pool = FakePool(healthy=True)
        user = UserContext(user_id="u1", display_name="Alice", email="alice@redhat.com", roles=[])

        # 1. RedisError -> miss -> DB fallback
        broken_redis = MagicMock()
        broken_redis.mget = AsyncMock(side_effect=RedisError("connection reset"))
        broken_redis.get = AsyncMock(side_effect=RedisError("connection reset"))
        cache_err = RedisAuthzCache(broken_redis, driver, pool=pool, l1_timeout_s=0.2)
        res_err = await cache_err.resolve(user)
        assert res_err.resolution == "db"
        assert driver.call_count == 1

        # 2. Stalled Redis -> bounded by l1_timeout_s (<= 1.0s) -> DB fallback
        async def _stall(*args, **kwargs):
            await asyncio.sleep(5.0)
            return []

        stalled_redis = MagicMock()
        stalled_redis.mget = AsyncMock(side_effect=_stall)
        stalled_redis.get = AsyncMock(side_effect=_stall)
        cache_stall = RedisAuthzCache(stalled_redis, driver, pool=pool, l1_timeout_s=0.15)
        user2 = UserContext(user_id="u2", display_name="Bob", email="bob@redhat.com", roles=[])

        t0 = time.monotonic()
        res_stall = await cache_stall.resolve(user2)
        elapsed = time.monotonic() - t0
        assert elapsed < 1.0, f"Stalled Redis blocked for {elapsed:.2f}s (expected <= 1.0s)"
        assert res_stall.resolution == "db"

    @pytest.mark.asyncio
    async def test_t9d_pg_boot_outage_recovers_via_on_iam_healthy(self, monkeypatch):
        from src.auth import UserContext
        from src.iam.bootstrap import on_iam_healthy
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository

        monkeypatch.setenv("IAM_BOOTSTRAP_TEAMS", "ci-release:CI Release:ci-release-team")
        monkeypatch.setenv("IAM_BOOTSTRAP_ADMINS", "admin@redhat.com")

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = FakePool(healthy=False)
        driver = BarrierReconcilerDriver(repo)
        cache = RedisAuthzCache(redis, driver, pool=pool, ttl_s=60, micro_ttl_s=5.0)

        gate = MagicMock()
        gate.set_extra_lookup_groups = MagicMock()
        gate.request_refresh = MagicMock()

        try:
            # During boot PG outage: resolve returns degraded
            admin_user = UserContext(user_id="u1", display_name="Admin", email="admin@redhat.com", roles=[])
            res_down = await cache.resolve(admin_user)
            assert res_down.resolution == "degraded"

            # PG recovers -> on_iam_healthy runs DDL + bootstrap + group sync + invalidate_global
            await on_iam_healthy(pool, repo, cache=cache, ocp_group_gate=gate)
            assert pool.is_healthy is True
            gate.set_extra_lookup_groups.assert_called()
            gate.request_refresh.assert_called()

            res_up = await cache.resolve(admin_user)
            assert res_up.resolution == "db"
            assert res_up.is_platform_admin is True
            assert res_up.is_platform_admin_source == "bootstrap"
        finally:
            await redis.aclose()
