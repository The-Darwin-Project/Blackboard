# tests/test_iam_codereview_fixes.py
# @ai-rules:
# 1. [Constraint]: Pytest test file ensuring CR-01 through CR-16 bugfixes hold.
import pytest
import asyncio
import time
from fastapi import HTTPException, Request
from dataclasses import dataclass
from unittest.mock import MagicMock, patch, AsyncMock

from src.auth import _validate_raw_email
import src.auth as auth
import src.iam.runtime as runtime

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


@pytest.fixture(autouse=True)
def _clean_iam_runtime():
    runtime.reset_iam_runtime()
    yield
    runtime.reset_iam_runtime()

def test_cr12_validate_raw_email():
    assert _validate_raw_email("  Dev@RedHat.com  ") == "Dev@RedHat.com"
    assert _validate_raw_email("Dev@RedHat.com\x00") is None

@pytest.mark.asyncio
async def test_cr01_schemas():
    from src.routes.iam_schemas import MembershipUpsertRequest
    with pytest.raises(Exception):
        MembershipUpsertRequest(role="viewer", source="idp")  # extra forbid

@pytest.mark.asyncio
async def test_cr06_authz_privilege():
    from src.iam.authz_privilege import require_any_admin, require_platform_admin_if_enabled
    from src.iam.models import PrincipalContext
    
    req = MagicMock(spec=Request)
    
    class MockUser:
        def __init__(self, email, roles):
            self.email = email
            self.roles = roles
    
    # 1) require_any_admin
    # Rollback mode (auth on, IAM off)
    with patch("src.auth.is_auth_enabled", return_value=True), \
         patch("src.iam.runtime.is_iam_enabled", return_value=False), \
         patch("src.iam.authz_privilege.is_effective_iam_active", return_value=False), \
         patch("src.iam.authz_privilege.resolve_principal", return_value=PrincipalContext(email="test@r.com", is_platform_admin=False)):
        
        # Authenticated non-admin -> 403
        with pytest.raises(HTTPException) as exc:
            await require_any_admin(req)
        assert exc.value.status_code == 403
        
    with patch("src.auth.is_auth_enabled", return_value=True), \
         patch("src.iam.runtime.is_iam_enabled", return_value=False), \
         patch("src.iam.authz_privilege.is_effective_iam_active", return_value=False), \
         patch("src.iam.authz_privilege.resolve_principal", return_value=PrincipalContext(email="admin@r.com", is_platform_admin=True)), \
         patch("src.iam.authz_privilege.has_stateless_admin", return_value=True):
        
        # OBS_ADMIN_GROUPS -> allowed
        p = await require_any_admin(req)
        assert getattr(p, "is_platform_admin", False) is True
        
    # Auth off -> allowed
    with patch("src.auth.is_auth_enabled", return_value=False), \
         patch("src.iam.runtime.is_iam_enabled", return_value=False), \
         patch("src.iam.authz_privilege.is_effective_iam_active", return_value=False), \
         patch("src.iam.authz_privilege.resolve_principal", return_value=PrincipalContext(email="test@r.com", is_platform_admin=False)):
        p = await require_any_admin(req)
        assert p.email == "test@r.com"

    # 2) require_platform_admin_if_enabled
    # Stateless admin without hitting PG
    with patch("src.auth.get_user_from_request", return_value=MockUser("a@r.com", ["OBS_ADMIN_GROUPS"])), \
         patch("src.auth.is_auth_enabled", return_value=True), \
         patch("src.iam.authz_privilege.has_stateless_admin", return_value=True), \
         patch("src.iam.authz_privilege.resolve_principal_from_user") as mock_resolve:
        p = await require_platform_admin_if_enabled(req)
        assert p.is_platform_admin is True
        mock_resolve.assert_not_called()
        
    # Degraded -> 503
    with patch("src.auth.get_user_from_request", return_value=MockUser("u@r.com", [])), \
         patch("src.auth.is_auth_enabled", return_value=True), \
         patch("src.iam.authz_privilege.has_stateless_admin", return_value=False), \
         patch("src.iam.authz_privilege.resolve_principal_from_user", return_value=PrincipalContext(email="u@r.com", iam_degraded=True)):
        with pytest.raises(HTTPException) as exc:
            await require_platform_admin_if_enabled(req)
        assert exc.value.status_code == 503
        
    # Missing email -> 401
    with patch("src.auth.get_user_from_request", return_value=MockUser(None, [])), \
         patch("src.auth.is_auth_enabled", return_value=True):
        with pytest.raises(HTTPException) as exc:
            await require_platform_admin_if_enabled(req)
        assert exc.value.status_code == 401

@pytest.mark.asyncio
async def test_cr07_memory_repo():
    from src.iam.memory_repo import InMemoryIAMRepository
    repo = InMemoryIAMRepository()

    u1 = await repo.upsert_jit_user(email="test1@test.com", is_platform_admin=True, is_platform_admin_source="idp")
    assert u1.is_platform_admin is True
    logs = await repo.list_audit_log()
    assert any(log.action == "idp_admin_change" and log.detail == {"is_platform_admin": True} for log in logs)

    # Sole platform admin cannot be auto-revoked by IdP sync
    kept = await repo.upsert_jit_user(email="test1@test.com", is_platform_admin=False, is_platform_admin_source="idp")
    assert kept.is_platform_admin is True
    logs = await repo.list_audit_log()
    assert any(log.action == "idp_admin_revoke_skipped_sole_admin" and log.target_id == "test1@test.com" for log in logs)

    # Seed a 2nd admin so IdP revocation can proceed when non-sole
    await repo.upsert_jit_user(email="second@test.com", is_platform_admin=True, is_platform_admin_source="manual")
    await repo.upsert_jit_user(email="test1@test.com", is_platform_admin=False, is_platform_admin_source="idp")
    logs = await repo.list_audit_log()
    assert any(log.action == "idp_admin_change" and log.detail == {"is_platform_admin": False} for log in logs)

    await repo.promote_bootstrap_admins(["test2@test.com"])
    logs = await repo.list_audit_log()
    assert not any(log.action == "idp_admin_change" and log.target_id == "test2@test.com" for log in logs)

@pytest.mark.asyncio
async def test_cr13_slack_gate():
    from src.slack_gate import SlackAccessGate
    gate = SlackAccessGate(group_names=["g"], maintainer_emails=set(), slack_access_enabled=True)
    
    async def mock_init():
        await asyncio.sleep(0.1)
        raise Exception("Timeout simulated")
        
    gate._initial_sync = mock_init
    
    # ensure start continues and does not crash or cancel the shield itself mid-flight externally
    # except wait_for will time out or exception will be caught.
    # The shield prevents cancellation from propagating inward if it was timed out.
    await gate.start()
    assert gate._task is not None
    await gate.stop()
    assert gate._task is None

@pytest.mark.asyncio
async def test_cr16_dashboard_ws():
    from src.adapters.dashboard_ws import DashboardWSAdapter
    from src.iam.models import PrincipalContext
    @dataclass
    class MockUser:
        email: str
        jwt_exp: float
        roles: list
        
    adapter = DashboardWSAdapter(None, None, auth_enabled=True)
    
    async def mock_resolver(u):
        if u.email == "fail":
            raise Exception("degraded")
        return PrincipalContext(email=u.email, is_platform_admin=False)
        
    adapter.set_iam_resolver(mock_resolver)
    
    # Expired -> fail-closed anonymous PrincipalContext without hitting IAM resolver
    u1 = MockUser("fail", time.time() - 100, ["admin"])
    res1 = await adapter._resolve_live_user(u1)
    assert res1.email is None
    assert res1.roles == []
    assert res1.is_platform_admin is False
    assert getattr(res1, "iam_degraded", False) is False

    # Valid JWT when resolver fails -> iam_degraded=True
    u_valid_fail = MockUser("fail", time.time() + 100, ["admin"])
    res2 = await adapter._resolve_live_user(u_valid_fail)
    assert getattr(res2, "iam_degraded", False) is True

    async def mock_resolver2(u):
        return u
    adapter.set_iam_resolver(mock_resolver2)

    res3 = await adapter._resolve_live_user(MockUser("test2", time.time() - 100, ["admin"]))
    assert res3.roles == []
    assert res3.email is None
    assert res3.is_platform_admin is False

    res4 = await adapter._resolve_live_user(MockUser("test3", time.time() + 100, ["admin"]))
    assert res4.roles == ["admin"]

@pytest.mark.asyncio
async def test_delete_team():
    from src.routes.iam_teams import delete_team
    from src.iam.models import PrincipalContext
    from unittest.mock import AsyncMock
    
    repo_mock = AsyncMock()
    repo_mock.delete_team.return_value = None
    
    with patch("src.routes.iam_teams.active_repo_or_503", return_value=repo_mock), \
         patch("src.routes.iam_teams._sync_group_lookup", new_callable=AsyncMock) as sync_mock:
         
        principal = PrincipalContext(email="admin@test.com", is_platform_admin=True)
        resp = await delete_team("my-team", principal)
        
        assert resp == {"status": "deleted", "deleted": "my-team"}
        repo_mock.delete_team.assert_called_once_with("my-team", "admin@test.com")
        sync_mock.assert_called_once_with(repo_mock)

@pytest.mark.asyncio
async def test_lifespan_clean_boot_runs_on_iam_healthy_synchronously():
    from src.iam.lifespan import init_iam_lifespan, shutdown_iam_lifespan
    with patch("src.iam.lifespan.is_iam_enabled", return_value=True), \
         patch("src.auth.is_auth_enabled", return_value=True), \
         patch("src.iam.lifespan.is_ocp_group_sync_enabled", return_value=True), \
         patch("src.iam.cache.RedisAuthzCache.start", new_callable=AsyncMock), \
         patch("src.iam.lifespan.on_iam_healthy", new_callable=AsyncMock) as mock_on_healthy:
        
        gate = MagicMock()
        gate.set_on_groups_changed = MagicMock()
        gate.stop = AsyncMock()
        
        with patch("src.iam.lifespan.IAMDatabasePool") as mock_pool_cls:
            mock_pool = mock_pool_cls.return_value
            mock_pool.connect = AsyncMock()
            mock_pool.close = AsyncMock()
            mock_pool.connected = True
            mock_pool.is_healthy = False
            
            task = await init_iam_lifespan(redis=MagicMock(), access_gate=gate)
            gate.set_on_groups_changed.assert_called_once()
            mock_on_healthy.assert_called_once()
            
            await shutdown_iam_lifespan(slack_access_gate=None)
            gate.set_on_groups_changed.assert_called_with(None)

@pytest.mark.asyncio
async def test_ws_emergency_stop_strips_expired_jwt_roles():
    from src.adapters.dashboard_ws import DashboardWSAdapter
    from dataclasses import dataclass
    
    @dataclass
    class MockUser:
        email: str
        jwt_exp: float
        roles: list

    adapter = DashboardWSAdapter(AsyncMock(), None, auth_enabled=True)
    ws = AsyncMock()
    
    with patch("src.adapters.dashboard_ws.has_stateless_admin", side_effect=lambda u: "OBS_ADMIN_GROUPS" in getattr(u, "roles", [])):
        user_expired = MockUser("fail", time.time() - 100, ["OBS_ADMIN_GROUPS"])
        await adapter._handle_emergency_stop(ws, user=user_expired)
        ws.send_json.assert_called_with({"type": "error", "kind": "auth_rejected", "event_id": "", "message": "Forbidden: Admin privileges required for emergency stop"})
        
        user_valid = MockUser("pass", time.time() + 100, ["OBS_ADMIN_GROUPS"])
        adapter._brain.emergency_stop = AsyncMock(return_value=1)
        await adapter._handle_emergency_stop(ws, user=user_valid)
        ws.send_json.assert_called_with({"type": "emergency_stop_ack", "cancelled": 1})

def test_helm_fail_fast_when_iam_enabled_without_postgres():
    import subprocess
    res = subprocess.run(
        ["helm", "template", "darwin", "helm", "--set", "iam.enabled=true", "--set", "postgres.enabled=false", "--set", "knowledgeGraph.enabled=false"],
        capture_output=True, text=True
    )
    assert res.returncode != 0
    assert "iam.enabled=true requires postgres.enabled=true" in res.stderr

@pytest.mark.asyncio
async def test_slack_gate_post_sync_callback_and_snapshot_max_age():
    from src.slack_gate import SlackAccessGate
    gate = SlackAccessGate(["g"], set(), sync_interval=300)
    cb = MagicMock()
    gate.set_on_groups_changed(cb)
    
    with patch.object(gate, "_init_k8s_client"), \
         patch.object(gate, "_fetch_groups_detail", return_value=({"g": {"u@r.com"}}, {"u@r.com": {"g"}}, frozenset({"g"}))):
        await gate._sync()
    
    cb.assert_called_once()
    assert gate._last_sync_mono is not None
    
    _, _, fresh = gate.get_user_group_snapshot("u@r.com")
    assert fresh is True
    
    gate._last_sync_mono = time.monotonic() - 1000
    _, _, fresh = gate.get_user_group_snapshot("u@r.com")
    assert fresh is False

@pytest.mark.asyncio
async def test_oidc_refresh_loop_uses_fetch_lock():
    from src.adapters.oidc_adapter import OIDCKeyAdapter
    adapter = OIDCKeyAdapter("http://test")
    adapter._fetch_keys = AsyncMock()
    
    async def mock_sleep(delay):
        if adapter._fetch_keys.call_count == 0:
            return
        raise asyncio.CancelledError()
        
    with patch("asyncio.sleep", side_effect=mock_sleep):
        with pytest.raises(asyncio.CancelledError):
            await adapter._refresh_loop()
    
    adapter._fetch_keys.assert_called_once()

def test_probe_auth_headers():
    from scripts.probe_knowledge_embeddings import _build_auth_headers
    with patch.dict("os.environ", {"DARWIN_BEARER_TOKEN": "token"}):
        h = _build_auth_headers()
        assert h == {"Authorization": "Bearer token"}
    with patch.dict("os.environ", {"DARWIN_USER_EMAIL": "e", "DARWIN_BFF_TOKEN": "b", "DARWIN_BEARER_TOKEN": ""}):
        h = _build_auth_headers()
        assert h == {"X-Forwarded-Email": "e", "X-BFF-Token": "b"}


@pytest.mark.asyncio
async def test_h1_principal_context_preserves_jwt_exp_and_ws_fail_closed(monkeypatch):
    from src.adapters.dashboard_ws import DashboardWSAdapter
    from src.auth import UserContext
    from src.iam.models import PrincipalContext

    u = UserContext(user_id="u1", display_name="Admin", email="admin@example.com", roles=["obs-admins"], jwt_exp=12345.5)
    pc = PrincipalContext.from_user(u)
    assert pc.jwt_exp == 12345.5

    monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
    expired = UserContext(
        user_id="u1", display_name="Admin", email="admin@example.com",
        roles=["obs-admins"], jwt_exp=time.time() - 30,
    )
    brain = MagicMock()
    brain.emergency_stop = AsyncMock(return_value=1)
    brain.create_kargo_event = AsyncMock(return_value={"status": "ok"})
    bb = MagicMock()
    bb.create_event = AsyncMock(return_value="evt-1")
    bb.get_event = AsyncMock(return_value=MagicMock(created_by_email="admin@example.com", pending_approval=None))
    bb.append_turn = AsyncMock()

    adapter = DashboardWSAdapter(brain, bb, auth_enabled=True)
    iam_resolver = AsyncMock(return_value=PrincipalContext.from_user(expired, is_platform_admin=True))
    adapter.set_iam_resolver(iam_resolver)
    ws = AsyncMock()

    live = await adapter._resolve_live_user(expired)
    assert live.email is None and live.is_platform_admin is False and live.iam_degraded is False
    iam_resolver.assert_not_awaited()

    await adapter._handle_emergency_stop(ws, user=expired)
    brain.emergency_stop.assert_not_awaited()
    assert ws.send_json.await_args.args[0]["kind"] == "auth_rejected"

    ws.send_json.reset_mock()
    await adapter._handle_approve(ws, {"event_id": "evt-1"}, expired)
    bb.append_turn.assert_not_awaited()
    assert ws.send_json.await_args.args[0]["kind"] == "auth_rejected"

    ws.send_json.reset_mock()
    await adapter._handle_chat(ws, {"message": "hello"}, expired)
    bb.create_event.assert_not_awaited()
    assert ws.send_json.await_args.args[0]["kind"] == "auth_rejected"

    ws.send_json.reset_mock()
    await adapter._handle_user_message(ws, {"event_id": "evt-1", "message": "hi"}, expired)
    bb.append_turn.assert_not_awaited()
    assert ws.send_json.await_args.args[0] == {
        "type": "error", "kind": "auth_rejected", "event_id": "evt-1", "message": "Authentication expired or unavailable",
    }

    ws.send_json.reset_mock()
    await adapter._handle_create_kargo_event(ws, {"project": "p", "stage": "s"}, expired)
    brain.create_kargo_event.assert_not_awaited()
    assert ws.send_json.await_args.args[0]["kind"] == "auth_rejected"
    iam_resolver.assert_not_awaited()


@pytest.mark.asyncio
async def test_h2_pool_timeouts_postgres_error_bootstrap_json_and_auth_only(monkeypatch):
    import asyncpg
    from contextlib import asynccontextmanager
    from src.iam.authz_identity import require_authenticated_if_enabled
    from src.iam.bootstrap import on_iam_healthy, parse_bootstrap_admins, parse_bootstrap_teams
    from src.iam.memory_repo import InMemoryIAMRepository
    from src.iam.models import IAMDatabaseUnavailableError
    from src.iam.pool import IAMDatabasePool
    from src.iam.repository import PostgresIAMRepository

    # 1. Pool consecutive timeouts threshold=2 + record_success reset
    pool = IAMDatabasePool(dsn="postgresql://u:p@localhost/db")
    fake_pg = MagicMock()
    fake_pg.acquire = AsyncMock(side_effect=TimeoutError("acquire timeout"))
    fake_pg.release = AsyncMock()
    pool._pool = fake_pg
    pool.mark_healthy()

    with pytest.raises(IAMDatabaseUnavailableError):
        async with pool.acquire():
            pass
    assert pool.is_healthy is True  # 1st timeout does not trip

    pool.record_success()
    with pytest.raises(IAMDatabaseUnavailableError):
        async with pool.acquire():
            pass
    assert pool.is_healthy is True  # reset by success

    with pytest.raises(IAMDatabaseUnavailableError):
        async with pool.acquire():
            pass
    assert pool.is_healthy is False
    assert pool.last_error == "TimeoutError"

    # 2. PostgresIAMRepository._run catches asyncpg.PostgresError and trips mark_unhealthy
    for exc_cls in (asyncpg.InvalidPasswordError, asyncpg.UndefinedTableError):
        pg_pool = MagicMock()
        pg_pool.mark_unhealthy = MagicMock()
        @asynccontextmanager
        async def _bad_acq(_exc=exc_cls):
            conn = AsyncMock()
            conn.fetchval = AsyncMock(side_effect=_exc("boom"))
            yield conn
        pg_pool.acquire = _bad_acq
        repo = PostgresIAMRepository(pg_pool)
        with pytest.raises(IAMDatabaseUnavailableError):
            await repo.count_pending_inbox(is_platform_admin=True, managed_team_slugs=())
        pg_pool.mark_unhealthy.assert_called_once_with(exc_cls.__name__)

    # 3. Malformed IAM_BOOTSTRAP_* JSON does not block on_iam_healthy -> mark_healthy
    assert parse_bootstrap_teams("[{bad json") == []
    assert parse_bootstrap_teams('[{"slug": "s1", "idp_groups": 123}]') == []
    assert parse_bootstrap_admins("[bad json") == []
    monkeypatch.setenv("IAM_BOOTSTRAP_TEAMS", "[{bad json")
    monkeypatch.setenv("IAM_BOOTSTRAP_ADMINS", "[bad json")
    boot_pool = IAMDatabasePool(dsn="postgresql://u:p@localhost/db")
    boot_conn = AsyncMock()
    boot_conn.transaction = MagicMock(return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock()))
    boot_pool._pool = MagicMock()
    boot_pool._pool.acquire = AsyncMock(return_value=boot_conn)
    boot_pool._pool.release = AsyncMock()
    assert boot_pool.is_healthy is False
    await on_iam_healthy(boot_pool, InMemoryIAMRepository())
    assert boot_pool.is_healthy is True

    # 4. require_authenticated_if_enabled is authN-only when IAM_ENABLED=false, and resolves principal without onboarding block when IAM_ENABLED=true
    from src.iam.models import PrincipalContext

    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setenv("IAM_ENABLED", "false")
    req = MagicMock(spec=Request)
    user_ctx = auth.UserContext(user_id="u1", email="u1@example.com")
    with patch("src.auth.get_user_from_request", return_value=user_ctx), \
         patch("src.iam.authz_identity.resolve_principal_from_user") as mock_res:
        p = await require_authenticated_if_enabled(req)
        assert p.email == "u1@example.com"
        assert p.resolution == "stateless"
        mock_res.assert_not_called()

    monkeypatch.setenv("IAM_ENABLED", "true")
    monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
    resolved_p = PrincipalContext.from_user(user_ctx, resolution="postgres", onboarding_completed_at=None)
    with patch("src.auth.get_user_from_request", return_value=user_ctx), \
         patch("src.iam.authz_identity.resolve_principal_from_user", new=AsyncMock(return_value=resolved_p)) as mock_res:
        p = await require_authenticated_if_enabled(req)
        mock_res.assert_awaited_once_with(user_ctx)
        assert p is resolved_p
        assert p.email == "u1@example.com"
        assert p.onboarding_completed_at is None


@pytest.mark.asyncio
async def test_h3_force_admin_override_and_jwt_only_idp_revocation(monkeypatch):
    from contextlib import asynccontextmanager
    from datetime import datetime, timezone
    from src.auth import UserContext
    from src.iam.memory_repo import InMemoryIAMRepository
    from src.iam.models import AdminGuardrailError, IdpManagedError
    from src.iam.reconciler import JITIdentityReconciler
    from src.iam.repository import PostgresIAMRepository

    # 1. InMemory force=True overrides idp_managed while keeping self-demote & last-admin guardrails
    mem = InMemoryIAMRepository()
    await mem.upsert_jit_user(email="idp@example.com", is_platform_admin=True, is_platform_admin_source="idp")
    await mem.upsert_jit_user(email="actor@example.com", is_platform_admin=True, is_platform_admin_source="manual")
    with pytest.raises(IdpManagedError):
        await mem.set_platform_admin(target_email="idp@example.com", is_admin=False, actor_email="actor@example.com", force=False)
    demoted = await mem.set_platform_admin(target_email="idp@example.com", is_admin=False, actor_email="actor@example.com", force=True)
    assert demoted.is_platform_admin is False
    assert demoted.is_platform_admin_source == "manual"
    with pytest.raises(AdminGuardrailError):
        await mem.set_platform_admin(target_email="actor@example.com", is_admin=False, actor_email="actor@example.com", force=True)
    with pytest.raises(AdminGuardrailError):
        await mem.set_platform_admin(target_email="actor@example.com", is_admin=False, actor_email="other@example.com", force=True)

    # 2. Postgres set_platform_admin forwards force=True
    pg_conn = AsyncMock()
    pg_conn.transaction = MagicMock(return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock()))
    pg_conn.fetchrow = AsyncMock(side_effect=[
        {"email": "idp@example.com", "is_platform_admin": True, "is_platform_admin_source": "idp"},
        {"email": "idp@example.com", "display_name": "idp", "full_name": "idp", "is_platform_admin": False,
         "is_platform_admin_source": "manual", "onboarding_completed_at": None, "ai_governance_ack_at": None,
         "github_username": None, "gitlab_username": None, "default_view": "ops", "default_scope": "private",
         "last_seen_at": datetime.now(timezone.utc), "created_at": datetime.now(timezone.utc)},
    ])
    pg_conn.fetchval = AsyncMock(return_value=2)
    pg_conn.fetch = AsyncMock(return_value=[])
    @asynccontextmanager
    async def _pg_acq():
        yield pg_conn
    pg_pool = MagicMock()
    pg_pool.acquire = _pg_acq
    pg_repo = PostgresIAMRepository(pg_pool)
    pg_res = await pg_repo.set_platform_admin(target_email="idp@example.com", is_admin=False, actor_email="actor@example.com", force=True)
    assert pg_res.is_platform_admin is False

    # 3. JITIdentityReconciler with group_provider=None revokes IdP grants for JWT users (jwt_exp!=None), not BFF (jwt_exp=None)
    monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
    rec_repo = InMemoryIAMRepository()
    await rec_repo.upsert_jit_user(email="admin@example.com", is_platform_admin=True, is_platform_admin_source="manual")
    await rec_repo.create_team(slug="ci-release", name="CI Release", idp_groups=["ci-release-team"], actor_email="admin@example.com")
    reconciler = JITIdentityReconciler(rec_repo, group_provider=None)

    granted = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="dev@example.com", roles=["obs-admins", "ci-release-team"], jwt_exp=time.time() + 300)
    )
    assert granted.is_platform_admin is True
    assert any(m.team_slug == "ci-release" for m in granted.team_memberships)

    # BFF / trusted-proxy (jwt_exp=None) with empty roles must NOT strip IdP grants
    bff_kept = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="dev@example.com", roles=[], source="trusted_proxy", jwt_exp=None)
    )
    assert bff_kept.is_platform_admin is True
    assert any(m.team_slug == "ci-release" for m in bff_kept.team_memberships)

    # JWT user WITHOUT groups claim (groups_claim_present=False) must NOT revoke IdP grants
    no_claim_kept = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="dev@example.com", roles=[], source="dashboard", jwt_exp=time.time() + 300, groups_claim_present=False)
    )
    assert no_claim_kept.is_platform_admin is True
    assert any(m.team_slug == "ci-release" for m in no_claim_kept.team_memberships)

    # JWT user with explicit empty groups claim (groups_claim_present=True) DOES revoke IdP grants
    revoked = await reconciler.reconcile_user(
        UserContext(user_id="u1", email="dev@example.com", roles=[], source="dashboard", jwt_exp=time.time() + 300, groups_claim_present=True)
    )
    assert revoked.is_platform_admin is False
    assert not any(m.team_slug == "ci-release" for m in revoked.team_memberships)


def test_h4_m4_helm_multi_connector_and_external_pg_secret_guards():
    import subprocess

    base = ["helm", "template", "darwin", "helm"]
    r_bad_dex = subprocess.run(
        base + [
            "--set", "dex.enabled=true",
            "--set", "route.host=darwin.example.com",
            "--set", "dex.connectors[0].id=c1",
            "--set", "dex.connectors[1].id=c2",
            "--set", "iam.requireVerifiedEmail=false",
        ],
        capture_output=True, text=True,
    )
    assert r_bad_dex.returncode != 0
    assert "iam.requireVerifiedEmail=true is required unless using single-connector OpenShift Dex" in r_bad_dex.stderr

    r_ok_dex = subprocess.run(
        base + [
            "--set", "dex.enabled=true",
            "--set", "route.host=darwin.example.com",
            "--set", "dex.connectors[0].id=c1",
            "--set", "dex.connectors[1].id=c2",
            "--set", "iam.requireVerifiedEmail=true",
        ],
        capture_output=True, text=True,
    )
    assert r_ok_dex.returncode == 0, r_ok_dex.stderr

    r_bad_ext = subprocess.run(
        base + [
            "--set", "iam.enabled=true",
            "--set", "postgres.host=ext-pg",
            "--set", "postgres.enabled=false",
            "--set", "knowledgeGraph.enabled=false",
        ],
        capture_output=True, text=True,
    )
    assert r_bad_ext.returncode != 0
    assert "iam.enabled=true with external postgres.host requires" in r_bad_ext.stderr

    r_ok_ext = subprocess.run(
        base + [
            "--set", "iam.enabled=true",
            "--set", "postgres.host=ext-pg",
            "--set", "postgres.enabled=false",
            "--set", "knowledgeGraph.enabled=false",
            "--set", "postgres.existingSecret=ext-pg-secret",
        ],
        capture_output=True, text=True,
    )
    assert r_ok_ext.returncode == 0, r_ok_ext.stderr


@pytest.mark.asyncio
async def test_m1_m2_m8_slack_domain_ensure_team_and_memory_parity(monkeypatch):
    from contextlib import asynccontextmanager
    from datetime import datetime, timezone
    from src.iam.lifespan import init_iam_lifespan, shutdown_iam_lifespan
    from src.iam.memory_repo import InMemoryIAMRepository
    from src.iam.repository import PostgresIAMRepository
    from src.slack_gate import SlackAccessGate

    # M1a: IAM-only SlackAccessGate receives SLACK_ACCESS_EMAIL_DOMAIN
    monkeypatch.setenv("SLACK_ACCESS_EMAIL_DOMAIN", "redhat.com")
    with patch("src.iam.lifespan.is_iam_enabled", return_value=True), \
         patch("src.auth.is_auth_enabled", return_value=True), \
         patch("src.iam.lifespan.is_ocp_group_sync_enabled", return_value=True), \
         patch("src.iam.cache.RedisAuthzCache.start", new_callable=AsyncMock), \
         patch("src.slack_gate.SlackAccessGate.start", new_callable=AsyncMock), \
         patch("src.slack_gate.SlackAccessGate.stop", new_callable=AsyncMock), \
         patch("src.iam.lifespan.IAMDatabasePool") as mock_pool_cls:
        mock_pool = mock_pool_cls.return_value
        mock_pool.connect = AsyncMock()
        mock_pool.close = AsyncMock()
        mock_pool.connected = False
        await init_iam_lifespan(redis=MagicMock(), access_gate=None)
        gate = runtime.get_ocp_group_gate()
        assert gate is not None and gate._email_domain == "redhat.com"
        await shutdown_iam_lifespan(slack_access_gate=None)

    # M1b: unmapped @-less group is excluded from fetched_groups
    sg = SlackAccessGate([], set(), email_domain="", slack_access_enabled=False)
    sg._k8s_api = MagicMock()
    sg._k8s_api.get_cluster_custom_object = MagicMock(
        side_effect=lambda _g, _v, _p, name, _request_timeout=None: (
            {"users": ["alice"]} if name == "g-unmapped" else {"users": ["bob@example.com"]}
        )
    )
    _, _, fetched = sg._fetch_groups_detail(["g-unmapped", "g-mapped"])
    assert "g-mapped" in fetched
    assert "g-unmapped" not in fetched

    # M2: ensure_team preserves prior PATCH edits in InMemory and uses ON CONFLICT DO NOTHING in Postgres
    mem = InMemoryIAMRepository()
    await mem.ensure_team(slug="t1", name="Team One", idp_groups=["grp-a"])
    await mem.update_team(slug="t1", name="Team One Edited", idp_groups=["grp-b"], actor_email="admin@example.com")
    kept = await mem.ensure_team(slug="t1", name="Team One", idp_groups=["grp-a"])
    assert kept.name == "Team One Edited" and kept.idp_groups == ("grp-b",)

    seen_sql: list[str] = []
    pg_conn = AsyncMock()
    pg_conn.transaction = MagicMock(return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock()))
    async def _fetchrow(sql, *args):
        seen_sql.append(sql)
        if "INSERT INTO teams" in sql:
            return None
        return {"slug": "t1", "name": "Edited", "description": "", "idp_groups": ["grp-b"], "created_at": datetime.now(timezone.utc)}
    pg_conn.fetchrow = _fetchrow
    @asynccontextmanager
    async def _pg_acq():
        yield pg_conn
    pg_pool = MagicMock()
    pg_pool.acquire = _pg_acq
    pg_repo = PostgresIAMRepository(pg_pool)
    pg_team = await pg_repo.ensure_team(slug="t1", name="Orig", idp_groups=["grp-a"])
    assert pg_team.name == "Edited" and pg_team.idp_groups == ("grp-b",)
    assert any("ON CONFLICT (slug) DO NOTHING" in s for s in seen_sql)

    # M8: InMemory audit actions & decide_join_request preserves higher existing role
    await mem.upsert_jit_user(email="u@example.com")
    await mem.reconcile_idp_memberships("u@example.com", ["t1"], [])
    await mem.reconcile_idp_memberships("u@example.com", [], ["t1"])
    actions = [a.action for a in await mem.list_audit_log()]
    assert "idp_membership_grant" in actions and "idp_membership_revoke" in actions

    jr = await mem.create_join_request(team_slug="t1", requester_email="u@example.com", requested_role="viewer")
    await mem.upsert_membership(team_slug="t1", user_email="u@example.com", role="maintainer", source="manual", actor_email="admin@example.com")
    await mem.decide_join_request(request_id=jr.id, approve=True, actor_email="admin@example.com")
    members = {m.user_email: m for m in await mem.list_team_members("t1")}
    assert members["u@example.com"].role == "maintainer"
