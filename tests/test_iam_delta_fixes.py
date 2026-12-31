# tests/test_iam_delta_fixes.py
# @ai-rules:
# 1. [Purpose]: Delta verification tests for F1-F21 security, reliability, Helm, and parity fixes.
# 2. [Pattern]: Unit tests run always; PG16 integration tests skip cleanly unless IAM_TEST_DATABASE_URL / IAM_TEST_DB_URL is set.
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import asyncpg
import fakeredis.aioredis
import jwt
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import rsa

import src.auth as auth
import src.iam.runtime as runtime
from fastapi import HTTPException
from src.adapters.dashboard_ws import _is_jwt_expired
from src.auth import UserContext, _claims_to_user, _validate_jwt
from src.iam.bootstrap import parse_bootstrap_teams, run_iam_bootstrap
from src.iam.cache import RedisAuthzCache
from src.iam.cache_pubsub import AuthzCacheSubscriber
from src.iam.lifespan import shutdown_iam_lifespan
from src.iam.memory_repo import InMemoryIAMRepository
from src.iam.models import (
    IAMDatabaseUnavailableError, IAMError, IAMInternalError, IAMNotFoundError, IAMValidationError, IdpManagedError,
)
from src.iam.pool import IAMDatabasePool
from src.iam.reconciler import JITIdentityReconciler
from src.iam.repository import PostgresIAMRepository
from src.routes.iam_schemas import raise_iam_http
from src.slack_gate import SlackAccessGate

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent
IAM_TEST_DB_URL = os.getenv("IAM_TEST_DATABASE_URL") or os.getenv("IAM_TEST_DB_URL", "")


@pytest.fixture(autouse=True)
def _clean_runtime():
    runtime.reset_iam_runtime()
    yield
    runtime.reset_iam_runtime()


# ---------------------------------------------------------------------------
# F1: groups_claim_present & sole-platform-admin auto-revocation guard
# ---------------------------------------------------------------------------


def test_f1_claims_to_user_tracks_groups_claim_presence():
    with_groups = _claims_to_user({"sub": "u1", "email": "u1@redhat.com", "groups": ["eng"], "exp": 9999999999})
    assert with_groups.groups_claim_present is True
    assert with_groups.roles == ["eng"]

    empty_groups = _claims_to_user({"sub": "u1", "email": "u1@redhat.com", "groups": [], "exp": 9999999999})
    assert empty_groups.groups_claim_present is True
    assert empty_groups.roles == []

    missing_groups = _claims_to_user({"sub": "u1", "email": "u1@redhat.com", "exp": 9999999999})
    assert missing_groups.groups_claim_present is False
    assert missing_groups.roles == []

    non_list_groups = _claims_to_user({"sub": "u1", "email": "u1@redhat.com", "groups": "eng", "exp": 9999999999})
    assert non_list_groups.groups_claim_present is False
    assert non_list_groups.roles == []


@pytest.mark.asyncio
async def test_f1_reconciler_skips_revocation_without_groups_claim_and_protects_sole_admin(monkeypatch):
    monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
    repo = InMemoryIAMRepository()
    await repo.create_team(slug="t1", name="Team 1", idp_groups=["grp-1"], actor_email="system")
    reconciler = JITIdentityReconciler(repo, group_provider=None)

    # Grant admin + team via JWT with groups claim
    p1 = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="sole@redhat.com", roles=["obs-admins", "grp-1"], jwt_exp=time.time() + 300, groups_claim_present=True)
    )
    assert p1.is_platform_admin is True
    assert any(m.team_slug == "t1" for m in p1.team_memberships)

    # Missing groups claim -> must NOT revoke admin or team
    p2 = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="sole@redhat.com", roles=[], jwt_exp=time.time() + 300, groups_claim_present=False)
    )
    assert p2.is_platform_admin is True
    assert any(m.team_slug == "t1" for m in p2.team_memberships)

    # Present empty groups claim on SOLE platform admin -> team revoked, sole admin preserved + audited
    p3 = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="sole@redhat.com", roles=[], jwt_exp=time.time() + 300, groups_claim_present=True)
    )
    assert p3.is_platform_admin is True
    assert not any(m.team_slug == "t1" for m in p3.team_memberships)
    logs = await repo.list_audit_log()
    assert any(a.action == "idp_admin_revoke_skipped_sole_admin" and a.target_id == "sole@redhat.com" for a in logs)


# ---------------------------------------------------------------------------
# F2 + F4 + F6 + F17: SQLSTATE pool trip, sliding window, close terminate, shutdown
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_f2_repository_sqlstate_classification():
    def _repo_raising(exc):
        pool = MagicMock()
        pool.mark_unhealthy = MagicMock()
        pool.record_success = MagicMock()
        pool.record_timeout = MagicMock()

        @asynccontextmanager
        async def _acq():
            conn = AsyncMock()
            conn.fetchval = AsyncMock(side_effect=exc)
            yield conn

        pool.acquire = _acq
        return PostgresIAMRepository(pool), pool

    class _FakeSqlstateError(asyncpg.PostgresError):
        def __init__(self, msg: str, sqlstate: str):
            super().__init__(msg)
            self.sqlstate = sqlstate

    # Unhealthy SQLSTATEs (including schema-drift 3F000, 42703, 42883) -> trips mark_unhealthy + IAMDatabaseUnavailableError
    for exc in (
        _FakeSqlstateError("conn lost", "08006"),
        asyncpg.TooManyConnectionsError("53300"),
        asyncpg.InvalidPasswordError("28P01"),
        asyncpg.UndefinedTableError("42P01"),
        _FakeSqlstateError("invalid schema", "3F000"),
        _FakeSqlstateError("undefined column", "42703"),
        _FakeSqlstateError("undefined function", "42883"),
    ):
        repo, pool = _repo_raising(exc)
        with pytest.raises(IAMDatabaseUnavailableError):
            await repo.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
        pool.mark_unhealthy.assert_called_once_with(type(exc).__name__)

    # 23502 NotNullViolationError -> IAMValidationError WITHOUT tripping pool
    repo_nn, pool_nn = _repo_raising(asyncpg.NotNullViolationError("null value"))
    with pytest.raises(IAMValidationError):
        await repo_nn.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
    pool_nn.mark_unhealthy.assert_not_called()

    # Unlisted PostgresError (42501, 55P03) -> IAMInternalError -> HTTP 500 without leaking raw asyncpg text
    for raw_exc in (
        asyncpg.InsufficientPrivilegeError("SELECT secret_table denied"),
        _FakeSqlstateError("lock_not_available on internal_table", "55P03"),
    ):
        repo_priv, pool_priv = _repo_raising(raw_exc)
        with pytest.raises(IAMInternalError) as exc_info:
            await repo_priv.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
        pool_priv.mark_unhealthy.assert_not_called()
        assert "secret_table" not in str(exc_info.value) and "internal_table" not in str(exc_info.value)
        with pytest.raises(HTTPException) as http_exc:
            raise_iam_http(exc_info.value)
        assert http_exc.value.status_code == 500
        assert http_exc.value.detail == "iam_internal_error"

    # UniqueViolationError -> generic IAMError without leaking raw asyncpg text
    repo_uv, _ = _repo_raising(asyncpg.UniqueViolationError("Key (slug)=(secret-slug) already exists"))
    with pytest.raises(IAMError) as uv_exc:
        await repo_uv.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
    assert "secret-slug" not in str(uv_exc.value)
    with pytest.raises(HTTPException) as uv_http:
        raise_iam_http(uv_exc.value)
    assert uv_http.value.status_code == 409
    assert "secret-slug" not in uv_http.value.detail

    # QueryCanceledError (57014) -> record_timeout() without immediate mark_unhealthy; 2 consecutive trip TimeoutError
    repo_qc, pool_qc = _repo_raising(asyncpg.QueryCanceledError("canceling statement due to statement timeout"))
    with pytest.raises(IAMDatabaseUnavailableError):
        await repo_qc.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
    pool_qc.record_timeout.assert_called_once()
    pool_qc.mark_unhealthy.assert_not_called()

    real_pool = IAMDatabasePool(dsn="postgresql://u:p@localhost/db")
    fake_pg = MagicMock()
    conn = AsyncMock()
    conn.fetchval = AsyncMock(side_effect=asyncpg.QueryCanceledError("statement timeout"))
    fake_pg.acquire = AsyncMock(return_value=conn)
    fake_pg.release = AsyncMock()
    real_pool._pool = fake_pg
    real_pool.mark_healthy()
    real_repo = PostgresIAMRepository(real_pool)

    with pytest.raises(IAMDatabaseUnavailableError):
        await real_repo.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
    assert real_pool.is_healthy is True

    with pytest.raises(IAMDatabaseUnavailableError):
        await real_repo.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
    assert real_pool.is_healthy is False
    assert real_pool.last_error == "TimeoutError"


@pytest.mark.asyncio
async def test_f4_f17_pool_sliding_window_close_terminate_and_shutdown_finally():
    pool = IAMDatabasePool(dsn="postgresql://u:p@localhost/db")
    pool.mark_healthy()

    # Interleaved timeout -> success -> timeout -> success -> timeout within 10s window trips unhealthy
    pool.record_timeout()
    assert pool.is_healthy is True
    pool.record_success()
    assert pool.is_healthy is True
    pool.record_timeout()
    assert pool.is_healthy is True
    pool.record_success()
    assert pool.is_healthy is True
    pool.record_timeout()
    assert pool.is_healthy is False
    assert pool.last_error == "TimeoutError"

    # pool.close() timeout invokes pool.terminate()
    fake_pg = MagicMock()
    fake_pg.close = AsyncMock(side_effect=asyncio.TimeoutError("stuck"))
    fake_pg.terminate = MagicMock()
    pool._pool = fake_pg
    await pool.close()
    fake_pg.terminate.assert_called_once()

    # shutdown_iam_lifespan resets runtime even when cache.stop() raises
    mock_cache = MagicMock()
    mock_cache.stop = AsyncMock(side_effect=RuntimeError("cache boom"))
    mock_pool = MagicMock()
    mock_pool.close = AsyncMock()
    mock_gate = MagicMock()
    mock_gate.set_on_groups_changed = MagicMock()
    mock_gate.stop = AsyncMock()
    runtime.set_iam_runtime(pool=mock_pool, repo=MagicMock(), cache=mock_cache, ocp_group_gate=mock_gate, reconnect_task=None)

    await shutdown_iam_lifespan(slack_access_gate=None)
    mock_pool.close.assert_awaited_once()
    mock_gate.stop.assert_awaited_once()
    assert runtime.get_iam_cache() is None
    assert runtime.get_iam_pool() is None
    assert runtime.get_ocp_group_gate() is None


# ---------------------------------------------------------------------------
# F3 / H4 / F21: Helm OIDC_REQUIRE_EMAIL_VERIFIED auto-resolution & email_domain normalization
# ---------------------------------------------------------------------------


def _helm_render(*sets: str) -> subprocess.CompletedProcess:
    cmd = ["helm", "template", "darwin", "helm"]
    for s in sets:
        cmd.extend(["--set", s])
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30)


def _brain_env(stdout: str) -> dict[str, str]:
    docs = [d for d in yaml.safe_load_all(stdout) if isinstance(d, dict)]
    dep = next(d for d in docs if d.get("kind") == "Deployment" and d["metadata"]["name"] == "darwin-brain")
    env_list = dep["spec"]["template"]["spec"]["containers"][0]["env"]
    return {e["name"]: str(e.get("value", "")) for e in env_list if "value" in e}


def test_f3_h4_helm_require_verified_email_matrix():
    # 1. Default (dex.enabled=false, iam.requireVerifiedEmail=null) -> "true"
    r_default = _helm_render()
    assert r_default.returncode == 0, r_default.stderr
    assert _brain_env(r_default.stdout)["OIDC_REQUIRE_EMAIL_VERIFIED"] == "true"

    # 2. Single openshift connector with dex.enabled=true -> auto "false"
    r_ocp = _helm_render(
        "dex.enabled=true",
        "route.host=darwin.example.com",
        "dex.connectors[0].type=openshift",
        "dex.connectors[0].id=openshift",
    )
    assert r_ocp.returncode == 0, r_ocp.stderr
    assert _brain_env(r_ocp.stdout)["OIDC_REQUIRE_EMAIL_VERIFIED"] == "false"

    # 3. Single github connector with dex.enabled=true -> auto "true"
    r_gh = _helm_render(
        "dex.enabled=true",
        "route.host=darwin.example.com",
        "dex.connectors[0].type=github",
        "dex.connectors[0].id=github",
    )
    assert r_gh.returncode == 0, r_gh.stderr
    assert _brain_env(r_gh.stdout)["OIDC_REQUIRE_EMAIL_VERIFIED"] == "true"

    # 4. Multi-connector with null -> auto "true"
    r_multi = _helm_render(
        "dex.enabled=true",
        "route.host=darwin.example.com",
        "dex.connectors[0].type=openshift",
        "dex.connectors[1].type=github",
    )
    assert r_multi.returncode == 0, r_multi.stderr
    assert _brain_env(r_multi.stdout)["OIDC_REQUIRE_EMAIL_VERIFIED"] == "true"

    # 5. Fail when iam.enabled=true + requireVerifiedEmail=false on non-single-openshift (github / multi / dex disabled)
    for extra in (
        ("dex.enabled=true", "route.host=darwin.example.com", "dex.connectors[0].type=github", "iam.requireVerifiedEmail=false"),
        ("dex.enabled=true", "route.host=darwin.example.com", "dex.connectors[0].type=openshift", "dex.connectors[1].type=github", "iam.requireVerifiedEmail=false"),
        ("dex.enabled=false", "iam.requireVerifiedEmail=false"),
    ):
        r_fail = _helm_render(*extra)
        assert r_fail.returncode != 0
        assert "iam.requireVerifiedEmail=true is required" in r_fail.stderr

    # 6. Allowed when iam.enabled=false or iam.allowUnverifiedEmail=true
    r_iam_off = _helm_render("iam.enabled=false", "iam.requireVerifiedEmail=false")
    assert r_iam_off.returncode == 0, r_iam_off.stderr
    assert _brain_env(r_iam_off.stdout)["OIDC_REQUIRE_EMAIL_VERIFIED"] == "false"

    r_override = _helm_render(
        "dex.enabled=true",
        "route.host=darwin.example.com",
        "dex.connectors[0].type=github",
        "iam.requireVerifiedEmail=false",
        "iam.allowUnverifiedEmail=true",
    )
    assert r_override.returncode == 0, r_override.stderr
    assert _brain_env(r_override.stdout)["OIDC_REQUIRE_EMAIL_VERIFIED"] == "false"


def test_f21_f16_slack_gate_domain_normalization_and_bootstrap_per_item_skip():
    sg = SlackAccessGate([], set(), email_domain="  @RedHat.COM  ", slack_access_enabled=False)
    assert sg._email_domain == "redhat.com"

    parsed = parse_bootstrap_teams(json.dumps([
        {"slug": "good-1", "name": "Good 1", "idp_groups": ["grp-a"]},
        {"slug": "bad-groups", "idp_groups": 123},
        {"slug": "good-2", "idp_groups": ["grp-b"]},
    ]))
    assert parsed == [("good-1", "Good 1", ("grp-a",)), ("good-2", "good-2", ("grp-b",))]


# ---------------------------------------------------------------------------
# F5: Pub/Sub listener backoff reset on subscribe() + user/global callbacks
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_f5_pubsub_resets_backoff_on_subscribe_and_delivers_callbacks():
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    user_events: list[str] = []
    global_events: list[int] = []
    sub = AuthzCacheSubscriber(fake_redis, user_events.append, lambda: global_events.append(1))

    attempt = 0
    attempt3_subscribed = asyncio.Event()
    orig_pubsub = fake_redis.pubsub

    class _WrappedPubSub:
        def __init__(self, attempt_num: int):
            self._attempt = attempt_num
            self._inner = orig_pubsub()
            self._get_calls = 0

        async def subscribe(self, channel):
            if self._attempt == 1:
                raise OSError("transient subscribe failure")
            await self._inner.subscribe(channel)
            if self._attempt == 3:
                attempt3_subscribed.set()

        async def get_message(self, **kw):
            self._get_calls += 1
            if self._attempt == 2 and self._get_calls == 1:
                raise OSError("transient get_message failure after subscribe")
            return await self._inner.get_message(**kw)

        async def aclose(self):
            await self._inner.aclose()

    def _new_pubsub():
        nonlocal attempt
        attempt += 1
        return _WrappedPubSub(attempt)

    sleep_delays: list[float] = []
    orig_sleep = asyncio.sleep

    async def _fast_sleep(d):
        sleep_delays.append(d)
        await orig_sleep(0)

    with patch.object(fake_redis, "pubsub", side_effect=_new_pubsub), \
         patch("src.iam.cache_pubsub.asyncio.sleep", side_effect=_fast_sleep):
        await sub.start()
        await asyncio.wait_for(attempt3_subscribed.wait(), timeout=2.0)
        await fake_redis.publish("darwin:iam:v1:invalidate", json.dumps({"type": "user", "email": "alice@redhat.com"}))
        await fake_redis.publish("darwin:iam:v1:invalidate", json.dumps({"type": "global"}))
        for _ in range(40):
            if user_events and global_events:
                break
            await orig_sleep(0.01)
        await sub.stop()

    assert sleep_delays == [1.0, 1.0]
    assert user_events == ["alice@redhat.com"]
    assert global_events == [1]


def test_f5_requirements_pins_redis_below_8_2_0():
    req_lines = [
        ln.strip()
        for ln in (REPO_ROOT / "requirements.txt").read_text().splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert "redis[hiredis]>=5.2.0,<8.2.0" in req_lines


# ---------------------------------------------------------------------------
# F8 + F12 + F13: JWT require exp, >= expiry boundary, micro-cache metadata preservation
# ---------------------------------------------------------------------------


def test_f8_f12_jwt_requires_exp_and_ws_boundary_check(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    adapter = MagicMock(loaded=True)
    adapter.get_signing_key.return_value = public_key

    monkeypatch.setattr(auth, "_oidc_adapter", adapter)
    monkeypatch.setattr(auth, "DEX_ISSUER_URL", "https://dex.example.com")
    monkeypatch.setattr(auth, "DEX_CLIENT_ID", "darwin-dashboard")

    tok_no_exp = jwt.encode(
        {"sub": "u1", "email": "u1@redhat.com", "iss": "https://dex.example.com", "aud": "darwin-dashboard"},
        private_key,
        algorithm="RS256",
        headers={"kid": "k1"},
    )
    with pytest.raises(jwt.MissingRequiredClaimError):
        _validate_jwt(tok_no_exp)

    # _is_jwt_expired boundary: >= now, ignores bool & None
    now = 1_700_000_000.0
    with patch("src.adapters.dashboard_ws.time.time", return_value=now):
        assert _is_jwt_expired(UserContext(jwt_exp=now)) is True
        assert _is_jwt_expired(UserContext(jwt_exp=now - 1)) is True
        assert _is_jwt_expired(UserContext(jwt_exp=now + 1)) is False
        assert _is_jwt_expired(UserContext(jwt_exp=None)) is False
        assert _is_jwt_expired(MagicMock(jwt_exp=True)) is False
        assert _is_jwt_expired(MagicMock(jwt_exp=False)) is False


@pytest.mark.asyncio
async def test_f13_micro_cache_hit_preserves_caller_jwt_exp_and_groups_claim_present():
    fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    repo = InMemoryIAMRepository()
    await repo.upsert_jit_user(email="dev@redhat.com")
    reconciler = JITIdentityReconciler(repo, group_provider=None)
    cache = RedisAuthzCache(fake_redis, reconciler, micro_ttl_s=30.0)

    u1 = UserContext(user_id="u1", email="dev@redhat.com", roles=["team-a"], jwt_exp=1111.0, groups_claim_present=True)
    p1 = await cache.resolve(u1)
    assert p1.jwt_exp == 1111.0 and p1.groups_claim_present is True

    # Subsequent caller with refreshed jwt_exp and groups_claim_present=False hits micro-cache
    u2 = UserContext(user_id="u1", email="dev@redhat.com", roles=[], jwt_exp=2222.0, groups_claim_present=False)
    p2 = await cache.resolve(u2)
    assert p2.resolution == "l1"
    assert p2.jwt_exp == 2222.0
    assert p2.groups_claim_present is False


# ---------------------------------------------------------------------------
# F11 (InMemory) + F1 / F7 / F11 / F14 (Real PG16 integration)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_f11_memory_decide_join_request_validates_membership_guardrails():
    repo = InMemoryIAMRepository()
    await repo.upsert_jit_user(email="admin@redhat.com", is_platform_admin=True, is_platform_admin_source="manual")
    await repo.upsert_jit_user(email="u1@redhat.com")
    await repo.create_team(slug="t1", name="Team 1", actor_email="admin@redhat.com")
    jr = await repo.create_join_request(team_slug="t1", requester_email="u1@redhat.com", requested_role="viewer")
    # Simulate user gaining IdP membership while viewer request is pending
    await repo.upsert_membership(team_slug="t1", user_email="u1@redhat.com", role="viewer", source="idp", actor_email="system")
    with pytest.raises(IdpManagedError):
        await repo.decide_join_request(request_id=jr.id, approve=True, actor_email="admin@redhat.com")
    pending = await repo.list_join_requests(status="pending")
    assert [r.id for r in pending] == [jr.id]
    assert repo._store.join_requests[jr.id].status == "pending"


@pytest.mark.asyncio
async def test_bootstrap_skips_invalid_team_and_seeds_siblings_and_admins(caplog):
    repo = InMemoryIAMRepository()
    orig_ensure_team = repo.ensure_team

    async def _ensure_team_guarded(*, slug: str, name: str, idp_groups=()):
        if slug == "bad-team":
            raise IAMValidationError("invalid team slug")
        if slug == "missing-team":
            raise IAMNotFoundError("team not found")
        return await orig_ensure_team(slug=slug, name=name, idp_groups=idp_groups)

    repo.ensure_team = _ensure_team_guarded  # type: ignore[method-assign]
    teams_json = json.dumps([
        {"slug": "bad-team", "name": "Bad", "idp_groups": ["g-bad"]},
        {"slug": "missing-team", "name": "Missing", "idp_groups": ["g-missing"]},
        {"slug": "good-team", "name": "Good", "idp_groups": ["g-good"]},
    ])
    with caplog.at_level("ERROR", logger="darwin.iam.bootstrap"):
        extra = await run_iam_bootstrap(repo, bootstrap_teams_env=teams_json, bootstrap_admins_env="admin@redhat.com")

    assert "Skipping invalid bootstrap team bad-team" in caplog.text
    assert "Skipping invalid bootstrap team missing-team" in caplog.text
    assert await repo.get_team("bad-team") is None
    assert await repo.get_team("missing-team") is None
    assert await repo.get_team("good-team") is not None
    admin = await repo.fetch_principal("admin@redhat.com")
    assert admin is not None and admin.is_platform_admin is True
    assert "g-good" in extra

    # IAMDatabaseUnavailableError still propagates
    async def _ensure_team_db_down(*, slug: str, name: str, idp_groups=()):
        raise IAMDatabaseUnavailableError("pg down")

    repo.ensure_team = _ensure_team_db_down  # type: ignore[method-assign]
    with pytest.raises(IAMDatabaseUnavailableError):
        await run_iam_bootstrap(repo, bootstrap_teams_env=teams_json, bootstrap_admins_env="")


@pytest.mark.asyncio
async def test_oidc_treat_missing_groups_as_empty_revokes_idp_grants(monkeypatch):
    monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
    monkeypatch.setattr(auth, "OIDC_TREAT_MISSING_GROUPS_AS_EMPTY", True)

    omitted_claims = {"sub": "u1", "email": "dev@redhat.com", "exp": time.time() + 300}
    user = _claims_to_user(omitted_claims)
    assert user.groups_claim_present is True
    assert user.roles == []

    # Non-list groups claim remains groups_claim_present=False even when flag is True
    bad_claims = {"sub": "u1", "email": "dev@redhat.com", "groups": "obs-admins", "exp": time.time() + 300}
    assert _claims_to_user(bad_claims).groups_claim_present is False

    repo = InMemoryIAMRepository()
    await repo.upsert_jit_user(email="other@redhat.com", is_platform_admin=True, is_platform_admin_source="manual")
    await repo.create_team(slug="t1", name="Team 1", idp_groups=["grp-1"], actor_email="other@redhat.com")
    reconciler = JITIdentityReconciler(repo, group_provider=None)

    granted = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="dev@redhat.com", roles=["obs-admins", "grp-1"], jwt_exp=time.time() + 300, groups_claim_present=True)
    )
    assert granted.is_platform_admin is True
    assert any(m.team_slug == "t1" for m in granted.team_memberships)

    revoked = await reconciler.reconcile_user(user)
    assert revoked.is_platform_admin is False
    assert not any(m.team_slug == "t1" for m in revoked.team_memberships)


@pytest.mark.skipif(not IAM_TEST_DB_URL, reason="IAM_TEST_DATABASE_URL / IAM_TEST_DB_URL not set")
@pytest.mark.asyncio
async def test_f1_f7_f11_f14_pg16_integration():
    pool = IAMDatabasePool(dsn=IAM_TEST_DB_URL, acquire_timeout=2.0)
    await pool.connect(mark_healthy=True)
    repo = PostgresIAMRepository(pool)
    try:
        await repo.ensure_schema()
        async with pool.acquire() as conn:
            await conn.execute(
                "TRUNCATE TABLE iam_audit_log, argocd_instance_seed_meta, argocd_instances, "
                "team_resource_bindings, assistance_requests, "
                "team_join_requests, team_memberships, workspaces, teams, users CASCADE"
            )

        # F1 sole-admin guard in PG16
        sole = await repo.upsert_jit_user(email="sole@redhat.com", is_platform_admin=True, is_platform_admin_source="idp")
        assert sole.is_platform_admin is True
        kept = await repo.upsert_jit_user(email="sole@redhat.com", is_platform_admin=False, is_platform_admin_source="idp")
        assert kept.is_platform_admin is True
        logs = await repo.list_audit_log()
        assert any(a.action == "idp_admin_revoke_skipped_sole_admin" and a.target_id == "sole@redhat.com" for a in logs)

        # F14: force=True overrides idp source and records {"force": True}
        await repo.upsert_jit_user(email="actor@redhat.com", is_platform_admin=True, is_platform_admin_source="manual")
        demoted = await repo.set_platform_admin(target_email="sole@redhat.com", is_admin=False, actor_email="actor@redhat.com", force=True)
        assert demoted.is_platform_admin is False
        logs = await repo.list_audit_log()
        assert any(a.action == "set_platform_admin" and a.detail == {"is_platform_admin": False, "force": True} for a in logs)

        # F7 / M2: ensure_team preserves PATCH edits
        await repo.ensure_team(slug="t-pg", name="Orig", idp_groups=["grp-a"])
        await repo.update_team(slug="t-pg", name="Edited", idp_groups=["grp-b"], actor_email="actor@redhat.com")
        kept_team = await repo.ensure_team(slug="t-pg", name="Orig", idp_groups=["grp-a"])
        assert kept_team.name == "Edited" and kept_team.idp_groups == ("grp-b",)

        # F11 / M8: decide_join_request preserves higher role & enforces guardrails
        await repo.upsert_jit_user(email="member@redhat.com")
        jr = await repo.create_join_request(team_slug="t-pg", requester_email="member@redhat.com", requested_role="viewer")
        await repo.upsert_membership(team_slug="t-pg", user_email="member@redhat.com", role="maintainer", source="manual", actor_email="actor@redhat.com")
        await repo.decide_join_request(request_id=jr.id, approve=True, actor_email="actor@redhat.com")
        members = {m.user_email: m for m in await repo.list_team_members("t-pg")}
        assert members["member@redhat.com"].role == "maintainer"
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_m5_pubsub_real_pool_auto_close_and_finally_closes_before_backoff():
    """M-5: Real-pool AuthzCacheSubscriber passes auto_close_connection_pool=True and closes pubsub/client before backoff sleep."""
    from types import SimpleNamespace

    import redis.asyncio as aioredis

    events: list[str] = []
    captured_redis_kwargs: list[dict] = []

    class _DummyRealRedis:
        connection_pool = SimpleNamespace(
            connection_class=object,
            connection_kwargs={"host": "127.0.0.1", "port": 6379},
        )

    class _FakeOwnedPubSub:
        async def subscribe(self, _channel):
            events.append("subscribe_err")
            raise OSError("transient subscribe failure")

        async def aclose(self):
            events.append("pubsub.aclose")

    class _FakeOwnedClient:
        def pubsub(self):
            return _FakeOwnedPubSub()

        async def aclose(self):
            events.append("client.aclose")

    def _fake_redis(**kw):
        captured_redis_kwargs.append(kw)
        return _FakeOwnedClient()

    sub = AuthzCacheSubscriber(_DummyRealRedis(), lambda _e: None, lambda: None)

    async def _fake_sleep(_delay):
        events.append("sleep")
        sub._stopped = True

    with patch.object(aioredis, "ConnectionPool", return_value=MagicMock()), \
         patch.object(aioredis, "Redis", side_effect=_fake_redis), \
         patch("src.iam.cache_pubsub.asyncio.sleep", side_effect=_fake_sleep):
        await sub._listen_loop()

    assert captured_redis_kwargs and captured_redis_kwargs[0].get("auto_close_connection_pool") is True, (
        f"Owned aioredis.Redis must pass auto_close_connection_pool=True, got {captured_redis_kwargs}"
    )
    assert "pubsub.aclose" in events and "client.aclose" in events and "sleep" in events
    assert events.index("pubsub.aclose") < events.index("sleep"), f"pubsub.aclose must run before sleep: {events}"
    assert events.index("client.aclose") < events.index("sleep"), f"client.aclose must run before sleep: {events}"
