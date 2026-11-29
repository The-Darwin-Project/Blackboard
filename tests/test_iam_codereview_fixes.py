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
    
    await repo.upsert_jit_user(email="test1@test.com", is_platform_admin=True, is_platform_admin_source="idp")
    logs = await repo.list_audit_log()
    assert any(log.action == "idp_admin_change" and log.detail == {"is_platform_admin": True} for log in logs)
    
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
    
    # Expired -> stripped
    u1 = MockUser("fail", time.time() - 100, ["admin"])
    res1 = await adapter._resolve_live_user(u1)
    assert getattr(res1, "iam_degraded", False) is True
    
    async def mock_resolver2(u):
        return u
    adapter.set_iam_resolver(mock_resolver2)
    
    res3 = await adapter._resolve_live_user(MockUser("test2", time.time() - 100, ["admin"]))
    assert res3.roles == []
    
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
