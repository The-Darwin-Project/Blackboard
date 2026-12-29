# BlackBoard/tests/test_vmer_2507_d8_task_token.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD executable spec for s14-brain-verify-d8 (T21, T22, T23, T26, T32, T33, T38, T41, T42, F01, F02).
# 2. [Constraint]: Zero live Redis/PG/cluster calls; uses fakeredis.aioredis, InMemoryIAMRepository, ASGITransport, and AST checks.
# 3. [Gotcha]: Defer imports of unimplemented s14 module (src.iam.d8_task_token) inside drivers/tests so pytest collects cleanly and RED fails on domain/module absence.
"""4-Layer ATDD executable specifications for s14-brain-verify-d8."""
from __future__ import annotations

import ast
import hashlib
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
import yaml
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.exceptions import RedisError

from src import auth
from src.iam import runtime
from src.iam.models import MembershipSource, PrincipalContext, ResolutionMode
from src.models import EventEvidence, TicketNode

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TOKEN_TTL = 3015
_ev = lambda st, dom, sev, txt: EventEvidence(display_text=txt, source_type=st, domain=dom, severity=sev)
_mock_brain = lambda: MagicMock(
    agents={},
    clear_waiting=MagicMock(),
    resume_if_parked=AsyncMock(),
    cancel_active_task=AsyncMock(),
    complete_approval_resume=AsyncMock(),
    enqueue_for_processing=MagicMock(),
    append_and_broadcast=AsyncMock(),
    broadcast=AsyncMock(),
    emergency_stop=AsyncMock(return_value=0),
    list_connected_agents=AsyncMock(return_value=[]),
    next_turn_number=AsyncMock(return_value=2),
    enforce_domain_override=AsyncMock(return_value=True),
)


@pytest.fixture(autouse=True)
def _isolated_auth_and_runtime(monkeypatch: pytest.MonkeyPatch):
    runtime.reset_iam_runtime()
    monkeypatch.setenv("IAM_ENABLED", "true")
    monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
    monkeypatch.delenv("DARWIN_TASK_TOKEN_MODE", raising=False)
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    yield
    runtime.reset_iam_runtime()


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------


def _sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _jwt_headers(monkeypatch: pytest.MonkeyPatch, email: str, *, name: str = "User") -> dict[str, str]:
    claims = {"sub": email, "email": email, "name": name, "preferred_username": name.lower(), "groups": [], "exp": time.time() + 3600}
    reg = getattr(monkeypatch, "_darwin_jwt_reg", None) or {}
    setattr(monkeypatch, "_darwin_jwt_reg", reg)
    tok = f"test-jwt-{len(reg)}"
    reg[tok] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(reg[t]))
    return {"Authorization": f"Bearer {tok}"}


def _imported_modules(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            prefix = "." * node.level
            imports.add(f"{prefix}{mod}")
            for alias in node.names:
                imports.add(f"{prefix}{mod}.{alias.name}" if mod else f"{prefix}{alias.name}")
    return imports


class _FailingTaskTokenPort:
    """Layer 3: TaskTokenPort double simulating RedisError on verify."""

    async def mint(self, claims: Any) -> str: return "unused"
    async def verify(self, token: str) -> Any: raise RedisError("redis unavailable")
    async def renew(self, token: str) -> None: raise RedisError("redis unavailable")
    async def revoke(self, task_id: str) -> None: return None
    async def revoke_event(self, event_id: str) -> None: return None
    async def revoke_event_tasks(self, event_id: str) -> int: return 0
    async def mint_reg_nonce(self, event_id: str, role: str) -> str: return "unused"
    async def consume_reg_nonce(self, nonce: str) -> tuple[str, str] | None: return None
    async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str: return "unused"
    async def verify_reconnect(self, token: str, *, consume_grace: bool = False) -> tuple[str, str, str] | None: return None
    async def renew_reconnect(self, agent_id: str, event_id: str) -> None: return None
    async def revoke_reconnect(self, agent_id: str, event_id: str, role: str | None = None, exclude_token: str | None = None, grace_ttl_s: int = 0) -> None: return None


class _D8SurfaceDriver:
    """Layer 3: Shared InMemoryIAM + fakeredis BlackboardState + TaskTokenRedisAdapter + FastAPI driver."""

    def __init__(self) -> None:
        from src.adapters.task_token_redis import TaskTokenRedisAdapter
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.main import app
        from src.state.blackboard import BlackboardState

        self.test_app = FastAPI()
        for route in app.routes:
            self.test_app.routes.append(route)
        self.repo = InMemoryIAMRepository()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.bb = BlackboardState(self.redis)
        self.token_port = TaskTokenRedisAdapter(self.redis)
        self.pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True, "connected": True})
        self.gate = MagicMock(
            is_healthy=True,
            fetched_groups=frozenset(),
            set_extra_lookup_groups=MagicMock(),
            request_refresh=MagicMock(),
            get_user_group_snapshot=MagicMock(return_value=(frozenset(), frozenset(), True)),
        )
        self.cache = RedisAuthzCache(
            self.redis,
            JITIdentityReconciler(self.repo, group_provider=self.gate),
            pool=self.pool,
            ttl_s=60,
            micro_ttl_s=5.0,
        )

    async def __aenter__(self) -> _D8SurfaceDriver:
        runtime.set_iam_runtime(
            pool=self.pool,
            repo=self.repo,
            cache=self.cache,
            ocp_group_gate=self.gate,
            task_token_port=self.token_port,
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        runtime.reset_iam_runtime()
        await self.redis.aclose()

    def client(self, *, client_addr: tuple[str, int] = ("127.0.0.1", 12345)) -> AsyncClient:
        return AsyncClient(
            transport=ASGITransport(app=self.test_app, client=client_addr),
            base_url="http://test",
        )


@contextmanager
def _mount_d8_app(drv: _D8SurfaceDriver):
    from src import dependencies as deps
    from src.main import app

    brain = _mock_brain()
    orig_bb, orig_br = deps._blackboard, deps._brain
    orig_o, orig_to = dict(app.dependency_overrides), dict(drv.test_app.dependency_overrides)
    deps.set_blackboard(drv.bb)
    deps.set_brain(brain)
    app.dependency_overrides[deps.get_blackboard] = drv.test_app.dependency_overrides[deps.get_blackboard] = lambda: drv.bb
    app.dependency_overrides[deps.get_brain] = drv.test_app.dependency_overrides[deps.get_brain] = lambda: brain
    app.dependency_overrides[deps.get_redis] = drv.test_app.dependency_overrides[deps.get_redis] = lambda: drv.redis
    try:
        yield
    finally:
        deps._blackboard, deps._brain = orig_bb, orig_br
        app.dependency_overrides.clear()
        app.dependency_overrides.update(orig_o)
        drv.test_app.dependency_overrides.clear()
        drv.test_app.dependency_overrides.update(orig_to)


async def _seed_d8_world(drv: _D8SurfaceDriver) -> dict[str, str]:
    from src.iam.onboarding_models import OnboardingInput

    for em, pa in (("pa@example.com", True), ("a-mem@example.com", False), ("b-mem@example.com", False)):
        await drv.repo.upsert_jit_user(
            email=em,
            display_name=em.split("@")[0],
            full_name=em,
            is_platform_admin=pa,
            is_platform_admin_source=("bootstrap" if pa else None),
        )
        await drv.repo.complete_onboarding(email=em, data=OnboardingInput(display_name=em.split("@")[0], ai_governance_ack=True))
    await drv.repo.create_team(slug="alpha", name="Alpha", idp_groups=[], actor_email="pa@example.com")
    await drv.repo.create_team(slug="beta", name="Beta", idp_groups=[], actor_email="pa@example.com")
    await drv.repo.upsert_membership(team_slug="alpha", user_email="a-mem@example.com", role="member", source="manual", actor_email="pa@example.com")
    await drv.repo.upsert_membership(team_slug="beta", user_email="b-mem@example.com", role="member", source="manual", actor_email="pa@example.com")
    await drv.repo.create_binding(team_slug="alpha", resource_type="service", resource_key="alpha-svc", actor_email="pa@example.com")
    await drv.repo.create_binding(team_slug="beta", resource_type="service", resource_key="beta-svc", actor_email="pa@example.com")

    await drv.bb.add_service("alpha-svc")
    await drv.redis.hset("darwin:service:alpha-svc", mapping={"name": "alpha-svc", "status": "healthy"})

    ev_priv = await drv.bb.create_event(
        source="chat", service="general", reason="Private user A chat",
        evidence=_ev("chat", "casual", "info", "Private A"),
        created_by_email="a-mem@example.com", workspace_scope="private", workspace_id="private:a-mem@example.com",
    )
    ev_alpha_auto = await drv.bb.create_event(
        source="headhunter", service="alpha-svc", reason="Alpha automated alert",
        evidence=_ev("headhunter", "disorder", "warning", "Alpha auto"),
        created_by_email=None, workspace_scope="team", team_id="alpha", workspace_id="team:alpha",
    )
    ev_beta = await drv.bb.create_event(
        source="headhunter", service="beta-svc", reason="Beta alert",
        evidence=_ev("headhunter", "disorder", "warning", "Beta"),
        created_by_email=None, workspace_scope="team", team_id="beta", workspace_id="team:beta",
    )
    ev_global_auto = await drv.bb.create_event(
        source="aligner", service="global-svc", reason="Global automated alert",
        evidence=_ev("aligner", "disorder", "info", "Global auto"),
        created_by_email=None, workspace_scope="global", workspace_id="global",
    )
    return {"priv": ev_priv, "alpha": ev_alpha_auto, "beta": ev_beta, "global": ev_global_auto}


# ---------------------------------------------------------------------------
# Layer 2: Domain DSL Helpers
# ---------------------------------------------------------------------------


async def mint_task_token(
    drv: _D8SurfaceDriver,
    *,
    task_id: str,
    event_id: str,
    role: str = "developer",
    workspace_scope: str = "team",
    team_id: str | None = "alpha",
    created_by_email: str | None = None,
) -> str:
    from src.iam.ports_task_token import TaskTokenClaims

    return await drv.token_port.mint(
        TaskTokenClaims(
            task_id=task_id,
            event_id=event_id,
            role=role,
            workspace_scope=workspace_scope,
            team_id=team_id,
            created_by_email=created_by_email,
            expires_at=time.time() + EXPECTED_TOKEN_TTL,
        )
    )


async def set_short_token_ttl(drv: _D8SurfaceDriver, raw_token: str, task_id: str, event_id: str, ttl_s: int = 1234) -> None:
    digest = _sha256(raw_token)
    for key in (
        f"darwin:task_token:{digest}",
        f"darwin:task_token_by_task:{task_id}",
        f"darwin:task_token_by_event:{event_id}",
    ):
        await drv.redis.expire(key, ttl_s)


async def resolve_via_d8_unit(headers: dict[str, str], port: Any, mode: str, *, is_external: bool = False):
    from src.iam.d8_task_token import resolve_task_caller

    return await resolve_task_caller(headers, port, mode, is_external=is_external)


def _extract_missing_total(health_payload: dict[str, Any]) -> int:
    assert "darwin_task_token_missing_total" in health_payload, (
        f"GET /api/iam/health must expose darwin_task_token_missing_total: {health_payload}"
    )
    raw = health_payload["darwin_task_token_missing_total"]
    if isinstance(raw, int):
        return raw
    if isinstance(raw, dict):
        if "total" in raw and isinstance(raw["total"], int):
            return raw["total"]
        return sum(int(v) for v in raw.values())
    raise AssertionError(f"Unexpected darwin_task_token_missing_total shape: {raw!r}")


# ---------------------------------------------------------------------------
# Layer 1: Executable ATDD Specifications
# ---------------------------------------------------------------------------


def test_f01_f02_d8_task_token_purity_line_budget_and_models():
    """F01, F02: src/iam/d8_task_token.py <=100L, header/@ai-rules, pure imports; runtime <=100L; task_token in models."""
    d8_file = REPO_ROOT / "src" / "iam" / "d8_task_token.py"
    assert d8_file.exists(), "Missing src/iam/d8_task_token.py"
    lines = d8_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 100, f"src/iam/d8_task_token.py has {len(lines)} lines (must be <= 100)"
    head = "\n".join(lines[:10])
    assert "@ai-rules:" in head, "src/iam/d8_task_token.py missing @ai-rules: in top 10 lines"
    assert "d8_task_token.py" in head, "src/iam/d8_task_token.py missing relpath header in top 10 lines"

    forbidden = ("fastapi", "starlette", "asyncpg", "redis", "src.dependencies", "src.agents", "src.adapters", "src.channels", "src.routes")
    for mod in _imported_modules(d8_file):
        for bad in forbidden:
            assert mod != bad and not mod.startswith(f"{bad}."), f"Purity violation in d8_task_token.py: imports {mod!r}"

    runtime_lines = (REPO_ROOT / "src" / "iam" / "runtime.py").read_text(encoding="utf-8").splitlines()
    assert len(runtime_lines) <= 100, f"src/iam/runtime.py has {len(runtime_lines)} lines (must be <= 100)"
    assert "task_token" in get_args(MembershipSource), "MembershipSource must include 'task_token'"
    assert "task_token" in get_args(ResolutionMode), "ResolutionMode must include 'task_token'"


@pytest.mark.asyncio
async def test_t21_audit_missing_token_allowed_and_counted_while_off_ignores_and_skips_metric(monkeypatch: pytest.MonkeyPatch):
    """T21: Given audit mode and a tokenless D8 call, when processed, then it succeeds and increments darwin_task_token_missing_total; off skips metric."""
    from src.iam.d8_task_token import get_task_token_missing_counts

    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        pa_headers = _jwt_headers(monkeypatch, "pa@example.com", name="PA")
        with _mount_d8_app(drv):
            async with drv.client() as client:
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
                before_counts = dict(get_task_token_missing_counts())
                before_health = _extract_missing_total((await client.get("/api/iam/health", headers=pa_headers)).json())

                r_doc = await client.get(f"/events/{ids['alpha']}/document")
                r_sidecar = await client.get("/queue/active/sidecar")
                assert r_doc.status_code == 200 and r_sidecar.status_code == 200

                after_counts = get_task_token_missing_counts()
                after_health = _extract_missing_total((await client.get("/api/iam/health", headers=pa_headers)).json())
                assert sum(after_counts.values()) >= sum(before_counts.values()) + 2
                assert after_health >= before_health + 2

                # Kill-switch off mode: ignores header and skips missing-token metric
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "off")
                off_before = dict(get_task_token_missing_counts())
                r_off = await client.get(f"/events/{ids['alpha']}/document")
                assert r_off.status_code == 200
                assert sum(get_task_token_missing_counts().values()) == sum(off_before.values())


@pytest.mark.asyncio
async def test_t22_enforce_missing_token_refused_401(monkeypatch: pytest.MonkeyPatch):
    """T22: Given enforce mode and a tokenless D8 callback, when it arrives, then it is refused with 401."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        res = await resolve_via_d8_unit({}, drv.token_port, "enforce")
        assert res.principal is None and res.claims is None and res.status == "missing_enforce"

        with _mount_d8_app(drv):
            async with drv.client() as client:
                for method, path, kwargs in (
                    ("GET", f"/events/{ids['alpha']}/document", {}),
                    ("POST", f"/events/{ids['alpha']}/tamper", {}),
                    ("GET", f"/queue/{ids['alpha']}/turns", {}),
                    ("POST", f"/queue/{ids['alpha']}/plan-step", {"json": {"step_id": "s1", "status": "completed"}}),
                    ("GET", "/queue/active/sidecar", {}),
                    ("GET", "/api/journal/alpha-svc", {}),
                    ("GET", "/topology/mermaid", {}),
                ):
                    resp = await client.request(method, path, **kwargs)
                    assert resp.status_code == 401, f"Expected 401 in enforce for {method} {path}, got {resp.status_code}"


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["audit", "enforce"])
async def test_t38_present_invalid_or_revoked_token_refused_401_in_audit_and_enforce(
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
):
    """T38: Given audit or enforce mode and a bogus or revoked token, when calling D8, then it is refused (401)."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        revoked_tok = await mint_task_token(drv, task_id="t-rev", event_id=ids["alpha"], team_id="alpha")
        await drv.token_port.revoke("t-rev")

        res_bogus = await resolve_via_d8_unit({"X-Darwin-Task-Token": "bogus-tok"}, drv.token_port, mode)
        res_rev = await resolve_via_d8_unit({"x-darwin-task-token": revoked_tok}, drv.token_port, mode)
        assert res_bogus.status == "invalid" and res_bogus.principal is None
        assert res_rev.status == "invalid" and res_rev.principal is None

        with _mount_d8_app(drv):
            async with drv.client() as client:
                for tok in ("bogus-tok", revoked_tok):
                    r_get = await client.get(f"/events/{ids['alpha']}/document", headers={"X-Darwin-Task-Token": tok})
                    r_post = await client.post(
                        f"/queue/{ids['alpha']}/plan-step",
                        json={"step_id": "s1", "status": "completed"},
                        headers={"X-Darwin-Task-Token": tok},
                    )
                    assert r_get.status_code == 401
                    assert r_post.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["audit", "enforce"])
async def test_t33_external_request_with_task_token_rejected_in_both_modes(
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
):
    """T33: Given an external request carrying X-Darwin-Task-Token, when evaluated at D8, then it is rejected (401/403)."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        valid_tok = await mint_task_token(drv, task_id="t-ext", event_id=ids["alpha"], team_id="alpha")

        res = await resolve_via_d8_unit({"X-Darwin-Task-Token": valid_tok}, drv.token_port, mode, is_external=True)
        assert res.status == "invalid" and res.principal is None and res.claims is None

        with _mount_d8_app(drv):
            async with drv.client() as client_proxy:
                r_fwd = await client_proxy.get(
                    f"/events/{ids['alpha']}/document",
                    headers={"X-Darwin-Task-Token": valid_tok, "X-Forwarded-For": "198.51.100.10"},
                )
                assert r_fwd.status_code in (401, 403)
            async with drv.client(client_addr=("198.51.100.10", 54321)) as client_pub:
                r_pub = await client_pub.get(
                    f"/events/{ids['alpha']}/document",
                    headers={"X-Darwin-Task-Token": valid_tok},
                )
                assert r_pub.status_code in (401, 403)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["audit", "enforce"])
async def test_t23_cross_event_token_returns_uniform_404_without_ttl_renewal(
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
):
    """T23: Given a valid token for event X used on event Y, then uniform 404 is returned in both modes without renewing TTL."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        tok_alpha = await mint_task_token(drv, task_id="t-x", event_id=ids["alpha"], team_id="alpha")
        await set_short_token_ttl(drv, tok_alpha, "t-x", ids["alpha"], ttl_s=1234)

        with _mount_d8_app(drv):
            async with drv.client() as client:
                hdrs = {"X-Darwin-Task-Token": tok_alpha}
                for method, path_tpl, extra in (
                    ("GET", "/events/{eid}/document", {}),
                    ("POST", "/events/{eid}/tamper", {}),
                    ("GET", "/queue/{eid}/turns", {}),
                    ("POST", "/queue/{eid}/plan-step", {"json": {"step_id": "s1", "status": "completed"}}),
                    ("GET", "/queue/{eid}/approval", {}),
                ):
                    r_foreign = await client.request(method, path_tpl.format(eid=ids["beta"]), headers=hdrs, **extra)
                    r_priv = await client.request(method, path_tpl.format(eid=ids["priv"]), headers=hdrs, **extra)
                    r_missing = await client.request(method, path_tpl.format(eid="evt-missing"), headers=hdrs, **extra)
                    assert r_foreign.status_code == 404
                    assert r_priv.status_code == 404
                    assert r_missing.status_code == 404
                    assert r_foreign.json()["detail"].replace(ids["beta"], "evt-missing") == r_missing.json()["detail"]

        ttl_after = await drv.redis.ttl(f"darwin:task_token:{_sha256(tok_alpha)}")
        assert 0 < ttl_after <= 1234, f"Cross-event rejection must NOT renew TTL (got {ttl_after})"


@pytest.mark.asyncio
async def test_t26_off_mode_ignores_header_and_matches_legacy_headerless_d8(monkeypatch: pytest.MonkeyPatch):
    """T26: Given off mode (or old Brain ignoring X-Darwin-Task-Token), headered D8 calls match legacy headerless behavior."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "off")
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        bogus_or_new = {"X-Darwin-Task-Token": "some-future-sidecar-token"}
        res = await resolve_via_d8_unit(bogus_or_new, drv.token_port, "off")
        assert res.principal is None and res.claims is None

        with _mount_d8_app(drv):
            async with drv.client() as client:
                assert (await client.get(f"/events/{ids['alpha']}/document", headers=bogus_or_new)).status_code == 200
                assert (await client.get(f"/events/{ids['priv']}/document", headers=bogus_or_new)).status_code == 404
                assert (await client.get("/queue/active/sidecar", headers=bogus_or_new)).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["audit", "enforce"])
async def test_t32_automated_global_and_team_events_with_email_none_succeed_and_no_global_admin_leak(
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
):
    """T32: Automated global/team events (created_by_email=None) succeed on D8 GET and POST plan-step/tamper without global admin."""
    from src.iam.d8_task_token import is_verified_global_task_token_for_event

    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        tok_global = await mint_task_token(
            drv, task_id="t-glob", event_id=ids["global"], role="", workspace_scope="global", team_id=None, created_by_email=None,
        )
        tok_team = await mint_task_token(
            drv, task_id="t-team", event_id=ids["alpha"], role="developer", workspace_scope="team", team_id="alpha", created_by_email=None,
        )

        res_g = await resolve_via_d8_unit({"X-Darwin-Task-Token": tok_global}, drv.token_port, mode)
        res_t = await resolve_via_d8_unit({"X-Darwin-Task-Token": tok_team}, drv.token_port, mode)
        assert isinstance(res_g.principal, PrincipalContext) and res_g.principal.is_platform_admin is False
        assert isinstance(res_t.principal, PrincipalContext) and res_t.principal.is_platform_admin is False
        assert is_verified_global_task_token_for_event(res_g.claims, ids["global"]) is True
        assert is_verified_global_task_token_for_event(res_g.claims, ids["alpha"]) is False
        assert is_verified_global_task_token_for_event(res_t.claims, ids["alpha"]) is False
        assert is_verified_global_task_token_for_event(None, ids["global"]) is False

        with _mount_d8_app(drv):
            async with drv.client() as client:
                for eid, tok in ((ids["global"], tok_global), (ids["alpha"], tok_team)):
                    h = {"X-Darwin-Task-Token": tok}
                    assert (await client.get(f"/events/{eid}/document", headers=h)).status_code == 200
                    assert (await client.get(f"/queue/{eid}/turns", headers=h)).status_code == 200
                    assert (await client.post(f"/queue/{eid}/plan-step", headers=h, json={"step_id": "s1", "status": "completed"})).status_code == 200
                    assert (await client.post(f"/events/{eid}/tamper", headers=h)).status_code == 200

                # Global token must NOT mutate a team event (404 cross-event)
                assert (
                    await client.post(
                        f"/queue/{ids['alpha']}/plan-step",
                        headers={"X-Darwin-Task-Token": tok_global},
                        json={"step_id": "s1", "status": "completed"},
                    )
                ).status_code == 404


@pytest.mark.asyncio
async def test_t41_redis_error_during_verification_falls_back_in_audit_and_503_in_enforce(
    monkeypatch: pytest.MonkeyPatch,
):
    """T41: Given RedisError during D8 token verify, audit falls back cleanly while enforce returns 503."""
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        failing_port = _FailingTaskTokenPort()
        runtime.set_task_token_port(failing_port)

        res_enf = await resolve_via_d8_unit({"X-Darwin-Task-Token": "any-token"}, failing_port, "enforce")
        assert res_enf.principal is None and res_enf.claims is None and res_enf.status == "redis_unavailable"

        with _mount_d8_app(drv):
            async with drv.client() as client:
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
                r_audit_doc = await client.get(f"/events/{ids['alpha']}/document", headers={"X-Darwin-Task-Token": "any-token"})
                r_audit_sidecar = await client.get("/queue/active/sidecar", headers={"X-Darwin-Task-Token": "any-token"})
                assert r_audit_doc.status_code == 200 and r_audit_sidecar.status_code == 200

                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
                r_enf_doc = await client.get(f"/events/{ids['alpha']}/document", headers={"X-Darwin-Task-Token": "any-token"})
                r_enf_sidecar = await client.get("/queue/active/sidecar", headers={"X-Darwin-Task-Token": "any-token"})
                assert r_enf_doc.status_code == 503 and r_enf_sidecar.status_code == 503


@pytest.mark.asyncio
async def test_t42_non_event_routes_renew_ttl_and_exclude_private_creator_items(monkeypatch: pytest.MonkeyPatch):
    """T42: Valid token on non-{event_id} D8 routes skips TTL renewal (<=1234s, per M-1), guards team_memberships, and excludes private:{email} for team/global."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        await drv.bb.append_journal("general", ids["priv"], "SECRET_PRIVATE_JOURNAL", service="general")
        await drv.bb.append_journal("general", ids["beta"], "TEAM_B_GENERAL_SECRET", service="general")
        await drv.bb.append_journal("general", ids["alpha"], "TEAM_A_GENERAL_OK", service="general")
        await drv.bb.append_journal("alpha-svc", ids["alpha"], "Alpha deployment journal", service="alpha-svc")
        monkeypatch.setattr(
            drv.bb,
            "_get_ticket_nodes",
            AsyncMock(
                return_value=[
                    TicketNode(
                        id="tn-priv", event_id=ids["priv"], service="general", reason="PRIVATE_SECRET_NODE",
                        status="active", workspace_scope="private", workspace_id="private:a-mem@example.com",
                    ),
                    TicketNode(
                        id="tn-alpha", event_id=ids["alpha"], service="alpha-svc", reason="ALPHA_NODE",
                        status="active", workspace_scope="team", team_id="alpha", workspace_id="team:alpha",
                    ),
                ]
            ),
        )

        # Team token carrying created_by_email="a-mem@example.com" -> synthetic email, private items excluded!
        tok_team_with_email = await mint_task_token(
            drv, task_id="t-t42-team", event_id=ids["alpha"], role="developer",
            workspace_scope="team", team_id="alpha", created_by_email="a-mem@example.com",
        )
        # Global token with stray team_id + created_by_email -> team_memberships=() and synthetic email!
        tok_global_stray = await mint_task_token(
            drv, task_id="t-t42-glob", event_id=ids["global"], role="architect",
            workspace_scope="global", team_id="alpha", created_by_email="a-mem@example.com",
        )
        # Private token -> keeps created_by_email
        tok_priv = await mint_task_token(
            drv, task_id="t-t42-priv", event_id=ids["priv"], role="",
            workspace_scope="private", team_id=None, created_by_email="a-mem@example.com",
        )

        res_team = await resolve_via_d8_unit({"X-Darwin-Task-Token": tok_team_with_email}, drv.token_port, "enforce")
        assert res_team.principal is not None
        assert res_team.principal.resolution == "task_token"
        assert res_team.principal.email != "a-mem@example.com"
        assert [(m.team_slug, m.role, m.source) for m in res_team.principal.team_memberships] == [("alpha", "member", "task_token")]

        res_glob = await resolve_via_d8_unit({"X-Darwin-Task-Token": tok_global_stray}, drv.token_port, "enforce")
        assert res_glob.principal is not None
        assert res_glob.principal.email != "a-mem@example.com"
        assert res_glob.principal.team_memberships == ()

        res_priv = await resolve_via_d8_unit({"X-Darwin-Task-Token": tok_priv}, drv.token_port, "enforce")
        assert res_priv.principal is not None
        assert res_priv.principal.email == "a-mem@example.com"
        assert res_priv.principal.team_memberships == ()

        with _mount_d8_app(drv):
            async with drv.client() as client:
                hdrs_team = {"X-Darwin-Task-Token": tok_team_with_email}
                for path in ("/queue/active/sidecar", "/api/journal/", "/api/journal/alpha-svc", "/topology/mermaid", "/topology/service/alpha-svc"):
                    await set_short_token_ttl(drv, tok_team_with_email, "t-t42-team", ids["alpha"], ttl_s=1234)
                    resp = await client.get(path, headers=hdrs_team)
                    assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}: {resp.text}"
                    ttl_now = await drv.redis.ttl(f"darwin:task_token:{_sha256(tok_team_with_email)}")
                    assert 0 < ttl_now <= 1234, f"Non-event D8 route {path} must NOT renew TTL (got {ttl_now})"

                # Private creator items strictly excluded on non-{event_id} D8 routes for team & global tokens
                sidecar_team = {row["id"] for row in (await client.get("/queue/active/sidecar", headers=hdrs_team)).json()}
                assert ids["priv"] not in sidecar_team and ids["beta"] not in sidecar_team and ids["alpha"] in sidecar_team

                sidecar_glob = {row["id"] for row in (await client.get("/queue/active/sidecar", headers={"X-Darwin-Task-Token": tok_global_stray})).json()}
                assert ids["priv"] not in sidecar_glob and ids["alpha"] not in sidecar_glob and ids["global"] in sidecar_glob

                j_all = (await client.get("/api/journal/", headers=hdrs_team)).text
                j_gen = (await client.get("/api/journal/general", headers=hdrs_team)).text
                mermaid = (await client.get("/topology/mermaid", headers=hdrs_team)).text
                assert "SECRET_PRIVATE_JOURNAL" not in j_all and "TEAM_B_GENERAL_SECRET" not in j_all
                assert "SECRET_PRIVATE_JOURNAL" not in j_gen and "TEAM_B_GENERAL_SECRET" not in j_gen and "TEAM_A_GENERAL_OK" in j_gen
                assert ids["priv"] not in mermaid and ids["alpha"] in mermaid

                # Private token can access its own private event item route
                assert (await client.get(f"/events/{ids['priv']}/document", headers={"X-Darwin-Task-Token": tok_priv})).status_code == 200


def test_helm_task_token_mode_and_header_stripping_documented():
    """Helm: values.yaml has iam.taskTokenMode=audit, deployment.yaml sets DARWIN_TASK_TOKEN_MODE, route/ingress document header stripping."""
    values = yaml.safe_load((REPO_ROOT / "helm" / "values.yaml").read_text(encoding="utf-8"))
    assert values.get("iam", {}).get("taskTokenMode") == "audit"

    dep_text = (REPO_ROOT / "helm" / "templates" / "deployment.yaml").read_text(encoding="utf-8")
    assert "DARWIN_TASK_TOKEN_MODE" in dep_text

    route_text = (REPO_ROOT / "helm" / "templates" / "route.yaml").read_text(encoding="utf-8")
    ingress_text = (REPO_ROOT / "helm" / "templates" / "ingress.yaml").read_text(encoding="utf-8")
    assert "X-Darwin-Task-Token" in route_text
    assert "X-Darwin-Task-Token" in ingress_text

    helm_bin = shutil.which("helm")
    if helm_bin:
        proc = subprocess.run(
            [helm_bin, "template", "darwin-brain", "helm/", "-s", "templates/deployment.yaml"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert proc.returncode == 0, proc.stderr
        assert "DARWIN_TASK_TOKEN_MODE" in proc.stdout
        assert 'value: "audit"' in proc.stdout or "value: audit" in proc.stdout


class _RenewSpyOrFailPort:
    """Layer 3: TaskTokenPort wrapper delegating verify() and counting/failing renew()."""

    def __init__(self, inner: Any, *, fail_renew: bool = False) -> None:
        self._inner = inner
        self._fail_renew = fail_renew
        self.renew_calls: int = 0

    async def mint(self, claims: Any) -> str: return await self._inner.mint(claims)
    async def verify(self, token: str) -> Any: return await self._inner.verify(token)

    async def renew(self, token: str) -> None:
        self.renew_calls += 1
        if self._fail_renew:
            raise RedisError("renew failed")
        await self._inner.renew(token)

    async def revoke(self, task_id: str) -> None: await self._inner.revoke(task_id)
    async def revoke_event(self, event_id: str) -> None: await self._inner.revoke_event(event_id)
    async def revoke_event_tasks(self, event_id: str) -> int: return (await self._inner.revoke_event_tasks(event_id)) or 0
    async def mint_reg_nonce(self, event_id: str, role: str) -> str: return await self._inner.mint_reg_nonce(event_id, role)
    async def consume_reg_nonce(self, nonce: str) -> tuple[str, str] | None: return await self._inner.consume_reg_nonce(nonce)
    async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str: return await self._inner.mint_reconnect(agent_id, event_id, role)
    async def verify_reconnect(self, token: str, *, consume_grace: bool = False) -> tuple[str, str, str] | None: return await self._inner.verify_reconnect(token, consume_grace=consume_grace)
    async def renew_reconnect(self, agent_id: str, event_id: str) -> None: return None
    async def revoke_reconnect(self, agent_id: str, event_id: str, role: str | None = None, exclude_token: str | None = None, grace_ttl_s: int = 0) -> None: return None


@pytest.mark.asyncio
async def test_h1_private_task_token_collections_only_see_own_event_never_sibling_private(
    monkeypatch: pytest.MonkeyPatch,
):
    """H-1: Private X-Darwin-Task-Token for evt-A owned by alice@example.com only sees evt-A among private items on D8 collections."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    async with _D8SurfaceDriver() as drv:
        await _seed_d8_world(drv)
        ev_priv_a = await drv.bb.create_event(
            source="chat", service="general", reason="Alice private A",
            evidence=_ev("chat", "casual", "info", "Alice A"),
            created_by_email="alice@example.com", workspace_scope="private", workspace_id="private:alice@example.com",
        )
        ev_priv_b = await drv.bb.create_event(
            source="chat", service="general", reason="Alice sibling private B",
            evidence=_ev("chat", "casual", "info", "Alice B"),
            created_by_email="alice@example.com", workspace_scope="private", workspace_id="private:alice@example.com",
        )
        await drv.bb.append_journal("general", ev_priv_a, "PRIV_A_JOURNAL", service="general")
        await drv.bb.append_journal("general", ev_priv_b, "PRIV_B_JOURNAL", service="general")
        monkeypatch.setattr(
            drv.bb,
            "_get_ticket_nodes",
            AsyncMock(
                return_value=[
                    TicketNode(
                        id="tn-alice-a", event_id=ev_priv_a, service="general", reason="PRIV_A_NODE",
                        status="active", workspace_scope="private", workspace_id="private:alice@example.com",
                        created_by_email="alice@example.com",
                    ),
                    TicketNode(
                        id="tn-alice-b", event_id=ev_priv_b, service="general", reason="PRIV_B_NODE",
                        status="active", workspace_scope="private", workspace_id="private:alice@example.com",
                        created_by_email="alice@example.com",
                    ),
                ]
            ),
        )
        tok_priv_a = await mint_task_token(
            drv, task_id="t-h1-a", event_id=ev_priv_a, role="",
            workspace_scope="private", team_id=None, created_by_email="alice@example.com",
        )
        hdrs = {"X-Darwin-Task-Token": tok_priv_a}

        with _mount_d8_app(drv):
            async with drv.client() as client:
                r_sidecar = await client.get("/queue/active/sidecar", headers=hdrs)
                assert r_sidecar.status_code == 200
                priv_sidecar_ids = {r["id"] for r in r_sidecar.json() if r.get("workspace_scope") == "private"}
                assert priv_sidecar_ids == {ev_priv_a}, f"Expected only {ev_priv_a} among private items, got {priv_sidecar_ids}"

                r_journal = await client.get("/api/journal/", headers=hdrs)
                assert r_journal.status_code == 200
                assert ev_priv_a in r_journal.text and "PRIV_A_JOURNAL" in r_journal.text
                assert ev_priv_b not in r_journal.text and "PRIV_B_JOURNAL" not in r_journal.text

                r_mermaid = await client.get("/topology/mermaid", headers=hdrs)
                assert r_mermaid.status_code == 200
                assert ev_priv_a in r_mermaid.text
                assert ev_priv_b not in r_mermaid.text and "PRIV_B_NODE" not in r_mermaid.text


@pytest.mark.asyncio
async def test_h6_legacy_private_unowned_event_allows_matched_task_token_on_d8_routes(
    monkeypatch: pytest.MonkeyPatch,
):
    """H-6: Legacy chat/slack event (workspace_scope=None, created_by_email=None) allows matched private X-Darwin-Task-Token (200)."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        ev_legacy_chat = await drv.bb.create_event(
            source="chat", service="general", reason="Legacy unowned chat",
            evidence=_ev("chat", "casual", "info", "Legacy chat"),
            created_by_email=None, workspace_scope=None, workspace_id=None,
        )
        ev_legacy_slack = await drv.bb.create_event(
            source="slack", service="general", reason="Legacy unowned slack",
            evidence=_ev("slack", "casual", "info", "Legacy slack"),
            created_by_email=None, workspace_scope=None, workspace_id=None,
        )
        tok_chat = await mint_task_token(
            drv, task_id="t-leg-chat", event_id=ev_legacy_chat, role="",
            workspace_scope="private", team_id=None, created_by_email=None,
        )
        tok_slack = await mint_task_token(
            drv, task_id="t-leg-slack", event_id=ev_legacy_slack, role="",
            workspace_scope="private", team_id=None, created_by_email=None,
        )
        tok_foreign = await mint_task_token(
            drv, task_id="t-leg-foreign", event_id=ids["alpha"], role="developer",
            workspace_scope="team", team_id="alpha", created_by_email=None,
        )

        with _mount_d8_app(drv):
            async with drv.client() as client:
                for eid, tok in ((ev_legacy_chat, tok_chat), (ev_legacy_slack, tok_slack)):
                    h = {"X-Darwin-Task-Token": tok}
                    r_doc = await client.get(f"/events/{eid}/document", headers=h)
                    r_turns = await client.get(f"/queue/{eid}/turns", headers=h)
                    assert r_doc.status_code == 200, f"Expected 200 on /events/{eid}/document, got {r_doc.status_code}"
                    assert r_turns.status_code == 200, f"Expected 200 on /queue/{eid}/turns, got {r_turns.status_code}"

                assert (await client.get(f"/events/{ev_legacy_chat}/document", headers={"X-Darwin-Task-Token": tok_foreign})).status_code == 404


@pytest.mark.asyncio
async def test_m1_m11_non_event_d8_routes_skip_renew_while_event_bound_renew_failure_returns_503(
    monkeypatch: pytest.MonkeyPatch,
):
    """M-1 & M-11: Non-event D8 routes (/queue/active/sidecar, /api/journal/) never call renew(); event-bound renew() RedisError returns 503."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        tok_team = await mint_task_token(
            drv, task_id="t-m1-team", event_id=ids["alpha"], role="developer",
            workspace_scope="team", team_id="alpha", created_by_email=None,
        )
        hdrs = {"X-Darwin-Task-Token": tok_team}

        spy_port = _RenewSpyOrFailPort(drv.token_port, fail_renew=False)
        runtime.set_task_token_port(spy_port)
        await set_short_token_ttl(drv, tok_team, "t-m1-team", ids["alpha"], ttl_s=1234)

        with _mount_d8_app(drv):
            async with drv.client() as client:
                assert (await client.get("/queue/active/sidecar", headers=hdrs)).status_code == 200
                assert (await client.get("/api/journal/", headers=hdrs)).status_code == 200
                assert spy_port.renew_calls == 0, f"Non-event D8 routes must NOT renew token TTL (renew_calls={spy_port.renew_calls})"
                assert await drv.redis.ttl(f"darwin:task_token:{_sha256(tok_team)}") <= 1234

                # M-11: _RenewFailPort succeeds (200) on non-event routes and returns 503 on event-bound route
                fail_port = _RenewSpyOrFailPort(drv.token_port, fail_renew=True)
                runtime.set_task_token_port(fail_port)
                assert (await client.get("/queue/active/sidecar", headers=hdrs)).status_code == 200
                assert (await client.get("/api/journal/", headers=hdrs)).status_code == 200
                assert (await client.get(f"/events/{ids['alpha']}/document", headers=hdrs)).status_code == 503
                assert (await client.get(f"/queue/{ids['alpha']}/turns", headers=hdrs)).status_code == 503


class _MissingTokenPortSpy:
    """Layer 3: TaskTokenPort spy with NO _redis attribute verifying delegation of missing-token methods."""

    def __init__(self, inner: Any = None) -> None:
        self._inner = inner
        self.record_calls: int = 0
        self.recorded_routes: list[str] = []
        self.get_counts_calls: int = 0
        self._mem_counts: dict[str, int] = {}

    async def mint(self, claims: Any) -> str:
        return await self._inner.mint(claims) if self._inner is not None else "unused"

    async def verify(self, token: str) -> Any:
        return await self._inner.verify(token) if self._inner is not None else None

    async def renew(self, token: str) -> None:
        if self._inner is not None:
            await self._inner.renew(token)

    async def revoke(self, task_id: str) -> None:
        if self._inner is not None:
            await self._inner.revoke(task_id)

    async def revoke_event(self, event_id: str) -> None:
        if self._inner is not None:
            await self._inner.revoke_event(event_id)

    async def revoke_event_tasks(self, event_id: str) -> int:
        if self._inner is not None:
            return (await self._inner.revoke_event_tasks(event_id)) or 0
        return 0

    async def mint_reg_nonce(self, event_id: str, role: str) -> str:
        return await self._inner.mint_reg_nonce(event_id, role) if self._inner is not None else "unused"

    async def verify_reg_nonce(self, nonce: str) -> tuple[str, str] | None:
        return await self._inner.verify_reg_nonce(nonce) if self._inner is not None else None

    async def consume_reg_nonce(self, nonce: str) -> tuple[str, str] | None:
        return await self._inner.consume_reg_nonce(nonce) if self._inner is not None else None

    async def restore_reg_nonce(self, nonce: str, event_id: str, role: str) -> None:
        if self._inner is not None:
            await self._inner.restore_reg_nonce(nonce, event_id, role)

    async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str:
        return await self._inner.mint_reconnect(agent_id, event_id, role) if self._inner is not None else "unused"

    async def verify_reconnect(self, token: str, *, consume_grace: bool = False) -> tuple[str, str, str] | None:
        return await self._inner.verify_reconnect(token, consume_grace=consume_grace) if self._inner is not None else None

    async def renew_reconnect(self, agent_id: str, event_id: str) -> None:
        if self._inner is not None:
            await self._inner.renew_reconnect(agent_id, event_id)

    async def revoke_reconnect(
        self,
        agent_id: str,
        event_id: str,
        role: str | None = None,
        exclude_token: str | None = None,
        grace_ttl_s: int = 0,
    ) -> None:
        if self._inner is not None:
            await self._inner.revoke_reconnect(
                agent_id, event_id, role=role, exclude_token=exclude_token, grace_ttl_s=grace_ttl_s,
            )

    async def record_missing_token(self, route: str) -> None:
        self.record_calls += 1
        self.recorded_routes.append(route)
        if self._inner is not None:
            await self._inner.record_missing_token(route)
        else:
            self._mem_counts[route] = self._mem_counts.get(route, 0) + 1

    async def get_missing_token_counts(self) -> dict[str, int]:
        self.get_counts_calls += 1
        if self._inner is not None:
            return await self._inner.get_missing_token_counts()
        return dict(self._mem_counts)


@pytest.mark.asyncio
async def test_m10_iam_health_persists_missing_token_metric_across_reset_or_exposes_uptime(
    monkeypatch: pytest.MonkeyPatch,
):
    """M-10: /api/iam/health exposes uptime and Redis-backed darwin_task_token_missing_total via TaskTokenPort."""
    from src.iam.d8_task_token import reset_task_token_missing_counts

    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        port_spy = _MissingTokenPortSpy(drv.token_port)
        runtime.set_task_token_port(port_spy)
        pa_headers = _jwt_headers(monkeypatch, "pa@example.com", name="PA")
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")

        with _mount_d8_app(drv):
            async with drv.client() as client:
                assert (await client.get(f"/events/{ids['alpha']}/document")).status_code == 200
                assert (await client.get("/queue/active/sidecar")).status_code == 200

                reset_task_token_missing_counts()

                r_health = await client.get("/api/iam/health", headers=pa_headers)
                assert r_health.status_code == 200
                payload = r_health.json()
                uptime = payload.get("uptime_seconds")
                assert isinstance(uptime, (int, float)) and not isinstance(uptime, bool) and uptime >= 0, (
                    f"/api/iam/health must expose numeric uptime_seconds: {payload!r}"
                )
                assert port_spy.record_calls >= 2, (
                    f"D8 audit callbacks must record missing tokens via TaskTokenPort.record_missing_token (calls={port_spy.record_calls})"
                )
                assert port_spy.get_counts_calls >= 1, (
                    f"/api/iam/health must read missing token counts via TaskTokenPort.get_missing_token_counts (calls={port_spy.get_counts_calls})"
                )
                redis_counts = await drv.redis.hgetall("darwin:iam:task_token_missing")
                assert bool(redis_counts), f"darwin:iam:task_token_missing must persist in Redis: {payload!r}"
                assert _extract_missing_total(payload) >= 2, (
                    f"/api/iam/health darwin_task_token_missing_total must survive _MISSING_COUNTS reset: {payload!r}"
                )


def test_r5_m3_d8_and_iam_me_never_reference_redis_internals_and_delegate_via_port() -> None:
    """R5-M3: authz_tenant_deps.py and iam_me.py must NEVER touch ._redis, .hincrby, or .hgetall; must delegate via TaskTokenPort."""
    targets = {
        REPO_ROOT / "src" / "iam" / "authz_tenant_deps.py": "record_missing_token",
        REPO_ROOT / "src" / "routes" / "iam_me.py": "get_missing_token_counts",
    }
    forbidden_attrs = {"_redis", "hincrby", "hgetall"}
    forbidden_substrings = ("._redis", '"_redis"', "'_redis'", ".hincrby", ".hgetall", "darwin:iam:task_token_missing")

    for path, expected_port_method in targets.items():
        source = path.read_text(encoding="utf-8")
        for sub in forbidden_substrings:
            assert sub not in source, f"R5-M3 boundary violation in {path.relative_to(REPO_ROOT)}: found forbidden {sub!r}"

        tree = ast.parse(source, filename=str(path))
        found_attrs: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in forbidden_attrs, (
                    f"R5-M3 AST violation in {path.relative_to(REPO_ROOT)}: attribute .{node.attr} forbidden"
                )
                found_attrs.add(node.attr)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert node.value != "_redis", (
                    f"R5-M3 AST violation in {path.relative_to(REPO_ROOT)}: string literal '_redis' forbidden"
                )
                assert node.value != "darwin:iam:task_token_missing", (
                    f"R5-M3 AST violation in {path.relative_to(REPO_ROOT)}: Redis key literal forbidden outside adapter"
                )

        assert expected_port_method in found_attrs, (
            f"R5-M3 delegation missing in {path.relative_to(REPO_ROOT)}: expected TaskTokenPort.{expected_port_method}() call"
        )


@pytest.mark.asyncio
async def test_r5_m3_d8_audit_and_iam_health_delegate_solely_through_port_without_redis_attr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R5-M3: With a Redis-free TaskTokenPort double, D8 audit records and /api/iam/health reads exclusively through TaskTokenPort."""
    from src.iam.d8_task_token import reset_task_token_missing_counts

    async with _D8SurfaceDriver() as drv:
        ids = await _seed_d8_world(drv)
        mem_port = _MissingTokenPortSpy(inner=None)
        assert not hasattr(mem_port, "_redis")
        runtime.set_task_token_port(mem_port)
        pa_headers = _jwt_headers(monkeypatch, "pa@example.com", name="PA")
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")

        with _mount_d8_app(drv):
            async with drv.client() as client:
                assert (await client.get(f"/events/{ids['alpha']}/document")).status_code == 200
                assert (await client.get("/queue/active/sidecar")).status_code == 200

                assert mem_port.record_calls == 2
                assert await drv.redis.hgetall("darwin:iam:task_token_missing") == {}

                reset_task_token_missing_counts()

                r_health = await client.get("/api/iam/health", headers=pa_headers)
                assert r_health.status_code == 200
                assert mem_port.get_counts_calls == 1
                assert _extract_missing_total(r_health.json()) >= 2
