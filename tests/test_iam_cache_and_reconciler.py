# BlackBoard/tests/test_iam_cache_and_reconciler.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for T-6c, L11 (SlackAccessGate scope-leak), T-8 (stampede, L10 pre-revoke, shield cancel, real Lua, Security Invariant #1), T-9b, T-9c, T-9d.
# 2. [Pattern]: Uses fakeredis.aioredis (with lupa Lua) and barrier-instrumented InMemoryIAMRepository; imports SUT lazily inside drivers/tests.
"""ATDD specs for RedisAuthzCache, JITIdentityReconciler, SlackAccessGate, and bootstrap recovery."""
from __future__ import annotations

import asyncio
import dataclasses
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from redis.exceptions import RedisError

from src import auth

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")
REPO_ROOT = Path(__file__).resolve().parent.parent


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


class TestT7MultiSurfaceR1AndCacheCoalescing:
    """Layer 1: T-7 — 4-case R-1 isolation, healthy/degraded/upgrade _inflight rebind, C6-8 kube:admin & G-3/G-4."""

    @pytest.mark.asyncio
    async def test_t7_r1_micro_inflight_and_slack_first_idp_admin_upgrade(self, monkeypatch):
        from src.iam.cache import RedisAuthzCache
        from src.iam.cache_pubsub import rebind_principal
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.models import IAMDatabaseUnavailableError
        from src.iam.reconciler import JITIdentityReconciler

        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = FakePool(healthy=True)
        reconciler = JITIdentityReconciler(repo)
        cache = RedisAuthzCache(redis, reconciler, pool=pool, ttl_s=60, micro_ttl_s=5.0)

        try:
            # C6-8: non-@ identity (kube:admin) resolves stateless email=None even when pool unhealthy
            kube_u = auth.UserContext(user_id="kube:admin", display_name="kube:admin", email="kube:admin", source="dashboard", roles=[])
            for p_kube in (await reconciler.reconcile_user(kube_u), await cache.resolve(kube_u)):
                assert p_kube.resolution == "stateless" and p_kube.email is None and p_kube.iam_degraded is False
            pool.mark_unhealthy()
            p_kube_down = await cache.resolve(kube_u)
            assert p_kube_down.resolution == "stateless" and p_kube_down.email is None and p_kube_down.iam_degraded is False
            pool.mark_healthy()

            # Case (a): non-admin Web -> Slack with obs-admins role must NOT grant admin or break-glass
            p_a_web = await cache.resolve(auth.UserContext(user_id="w1", display_name="User A", email="a@redhat.com", source="dashboard", roles=[]))
            p_a_slack = await cache.resolve(auth.UserContext(user_id="S1", display_name="User A", email="a@redhat.com", source="slack", roles=["obs-admins"]))
            assert p_a_web.is_platform_admin is False
            assert p_a_slack.is_platform_admin is False and p_a_slack.break_glass_eligible is False and p_a_slack.source == "slack"

            # Case (b1): Web IdP admin -> Slack within 5s (_micro) -> Web within 5s (_micro)
            web_admin = auth.UserContext(user_id="wa1", display_name="Admin B", email="b@redhat.com", source="dashboard", roles=["obs-admins"], full_name="Admin B", jwt_exp=time.time() + 3600, groups_claim_present=True)
            slack_admin = auth.UserContext(user_id="SA1", display_name="Slack B", email="b@redhat.com", source="slack", roles=["obs-admins"], full_name="Slack B")
            p_b_web = await cache.resolve(web_admin)
            assert p_b_web.is_platform_admin is True and p_b_web.break_glass_eligible is True
            p_b_slack = await cache.resolve(slack_admin)
            assert p_b_slack.is_platform_admin is True and p_b_slack.source == "slack" and p_b_slack.user_id == "SA1" and p_b_slack.break_glass_eligible is False
            p_b_web2 = await cache.resolve(web_admin)
            assert p_b_web2.source == "dashboard" and p_b_web2.break_glass_eligible is True

            # Case (b2): Concurrent cold-miss _inflight follower rebind (healthy + mid-flight degraded + C6-6 IdP upgrade)
            cache._micro.clear()
            await redis.flushdb()
            driver = BarrierReconcilerDriver(repo)
            driver.enter_event, driver.release_event = asyncio.Event(), asyncio.Event()
            slow_cache = RedisAuthzCache(redis, driver, pool=pool, ttl_s=60, micro_ttl_s=5.0)
            t_leader = asyncio.create_task(slow_cache.resolve(web_admin))
            await driver.enter_event.wait()
            t_follower = asyncio.create_task(slow_cache.resolve(slack_admin))
            await asyncio.sleep(0)
            driver.release_event.set()
            r_leader, r_follower = await asyncio.gather(t_leader, t_follower)
            assert r_leader.source == "dashboard" and r_leader.break_glass_eligible is True
            assert r_follower.source == "slack" and r_follower.user_id == "SA1" and r_follower.break_glass_eligible is False

            # C6-6: _inflight follower running _needs_idp_upgrade (Slack leader + Web IdP admin follower)
            await redis.flushdb()
            driver.enter_event, driver.release_event = asyncio.Event(), asyncio.Event()
            upg_slack = auth.UserContext(user_id="SU1", display_name="Upg", email="upg@redhat.com", source="slack", roles=["obs-admins"])
            upg_web = auth.UserContext(user_id="wu1", display_name="Upg", email="upg@redhat.com", source="dashboard", roles=["obs-admins"], jwt_exp=time.time() + 3600, groups_claim_present=True)
            tu_leader = asyncio.create_task(slow_cache.resolve(upg_slack))
            await driver.enter_event.wait()
            tu_follower = asyncio.create_task(slow_cache.resolve(upg_web))
            await asyncio.sleep(0)
            driver.release_event.set()
            ru_leader, ru_follower = await asyncio.gather(tu_leader, tu_follower)
            assert ru_leader.is_platform_admin is False
            assert ru_follower.is_platform_admin is True and ru_follower.default_view == "ops"

            # Mid-flight degraded follower rebind [SEC-R10-01] / A-L1
            await redis.flushdb()
            fail_drv = BarrierReconcilerDriver(repo)
            fail_drv.enter_event, fail_drv.release_event, fail_drv.fail_exc = asyncio.Event(), asyncio.Event(), IAMDatabaseUnavailableError("PG timeout")
            fail_cache = RedisAuthzCache(redis, fail_drv, pool=pool, ttl_s=60, micro_ttl_s=5.0)
            tf_leader = asyncio.create_task(fail_cache.resolve(web_admin))
            await fail_drv.enter_event.wait()
            tf_follower = asyncio.create_task(fail_cache.resolve(slack_admin))
            await asyncio.sleep(0)
            fail_drv.release_event.set()
            deg_leader, deg_follower = await asyncio.gather(tf_leader, tf_follower)
            assert deg_leader.iam_degraded is True and deg_leader.break_glass_eligible is True
            assert deg_follower.iam_degraded is True and deg_follower.source == "slack" and deg_follower.user_id == "SA1" and deg_follower.break_glass_eligible is False

            # Case (c): Fresh Slack-only maintainer on cold DB miss -> NOT platform admin
            p_c = await cache.resolve(auth.UserContext(user_id="SC1", display_name="Slack C", email="c@redhat.com", source="slack", roles=["obs-admins"]))
            assert p_c.is_platform_admin is False and p_c.break_glass_eligible is False

            # Case (d): Slack-first new IdP admin promotes immediately on Web; manually demoted stays cached
            p_d_slack = await cache.resolve(auth.UserContext(user_id="SD1", display_name="D", email="d@redhat.com", source="slack", roles=["obs-admins"]))
            assert p_d_slack.is_platform_admin is False and p_d_slack.is_platform_admin_source is None
            p_d_web = await cache.resolve(auth.UserContext(user_id="wd1", display_name="D", email="d@redhat.com", source="dashboard", roles=["obs-admins"], jwt_exp=time.time() + 3600, groups_claim_present=True))
            assert p_d_web.is_platform_admin is True

            await repo.upsert_jit_user(email="demoted@redhat.com", display_name="Dem", full_name="Dem", is_platform_admin=False, is_platform_admin_source="manual")
            repo._store.users["demoted@redhat.com"] = dataclasses.replace(repo._store.users["demoted@redhat.com"], is_platform_admin=False, is_platform_admin_source="manual")
            p_dem_1 = await cache.resolve(auth.UserContext(user_id="SD2", display_name="Dem", email="demoted@redhat.com", source="slack", roles=[]))
            assert p_dem_1.is_platform_admin is False and p_dem_1.is_platform_admin_source == "manual"
            p_dem_2 = await cache.resolve(auth.UserContext(user_id="wd2", display_name="Dem", email="demoted@redhat.com", source="dashboard", roles=["obs-admins"], jwt_exp=time.time() + 3600, groups_claim_present=True))
            assert p_dem_2.is_platform_admin is False

            # G-3 & G-4: cache_pubsub.py <= 97L and distinct follower UserContext across all dataclasses.fields
            assert len((REPO_ROOT / "src" / "iam" / "cache_pubsub.py").read_text().splitlines()) <= 97
            follower = auth.UserContext(
                user_id="SA1", display_name="Slack B", email="B@redhat.com",
                source="slack", roles=["obs-admins", "extra"], full_name="Slack B Full",
                jwt_exp=9999999999.0, groups_claim_present=False,
            )
            assert all(getattr(follower, f.name) != getattr(p_b_web, f.name) for f in dataclasses.fields(auth.UserContext))
            rebound = rebind_principal(p_b_web, follower, "b@redhat.com", res="l1")
            for f in dataclasses.fields(auth.UserContext):
                expected = p_b_web.display_name if f.name == "display_name" else getattr(follower, f.name)
                assert getattr(rebound, f.name) == expected
        finally:
            await redis.aclose()
