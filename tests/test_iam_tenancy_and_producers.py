# BlackBoard/tests/test_iam_tenancy_and_producers.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for PR 3 IAM schema_v3, authz_tenancy, binding_resolver, 18 event producers, G-3 legacy inference, and unenforced onboarding mode (T-1..T-5).
# 2. [Pattern]: Layer 3 drivers wrap Live PG16 asyncpg, InMemoryIAMRepository, fakeredis BlackboardState, and FastAPI AsyncClient; imports PR 3 modules lazily inside tests.
# 3. [Constraint]: <= 380L; pytestmark enforces zero RuntimeWarnings; never touch production files; keep PG16 skip gated strictly on unset IAM_TEST_DATABASE_URL.
"""ATDD specs for PR 3 Tenancy Domain, Schema v3, Binding Cache, 18 Producers & G-3 Inference (T-1..T-5)."""
from __future__ import annotations
import asyncio, os, time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock
import asyncpg, fakeredis.aioredis, pytest
from fastapi import FastAPI, WebSocketDisconnect
from httpx import ASGITransport, AsyncClient
from slack_sdk.web.async_slack_response import AsyncSlackResponse
from src import auth
from src.models import EventDocument, EventEvidence, EventInput, ReportMeta, ScheduleCreateRequest, ScheduledEvent, TicketNode

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")
IAM_TEST_DB_URL = os.getenv("IAM_TEST_DATABASE_URL", "")
_ev_in = lambda r, t, st="chat", dom="casual": EventInput(reason=r, evidence=EventEvidence(display_text=t, source_type=st, domain=dom, severity="info"))
_mock_brain = lambda: MagicMock(agents={}, clear_waiting=MagicMock(), resume_if_parked=AsyncMock(), enqueue_for_processing=MagicMock(), append_and_broadcast=AsyncMock(), broadcast=AsyncMock())

def _require_pg16() -> str:
    url = os.getenv("IAM_TEST_DATABASE_URL", "") or IAM_TEST_DB_URL
    if not url:
        if os.getenv("CI"): pytest.fail("IAM_TEST_DATABASE_URL must be set in CI")
        pytest.skip("IAM_TEST_DATABASE_URL not set")
    return url

def _jwt_headers(monkeypatch, email: str, *, name: str = "User", groups: list[str] | None = None) -> dict[str, str]:
    claims = {"sub": email, "email": email, "name": name, "preferred_username": name.lower(), "groups": groups or [], "exp": time.time() + 3600}
    reg = getattr(monkeypatch, "_darwin_jwt_reg", None) or {}
    setattr(monkeypatch, "_darwin_jwt_reg", reg)
    tok = f"test-jwt-{len(reg)}"; reg[tok] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False); monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(reg[t]))
    return {"Authorization": f"Bearer {tok}"}

class _IamTenancyDriver:
    """Layer 3: AsyncClient + IAM runtime + fakeredis BlackboardState protocol driver."""
    def __init__(self, *, use_pg_repo: Any = None, healthy_pool: bool = True) -> None:
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime
        from src.main import app
        from src.routes import dex_proxy_router, knowledge_graph_router, shifts_router, timekeeper_router
        from src.state.blackboard import BlackboardState
        self._reset, self._set_runtime, self.test_app = reset_iam_runtime, set_iam_runtime, FastAPI()
        for rtr in (dex_proxy_router, timekeeper_router, shifts_router, knowledge_graph_router): self.test_app.include_router(rtr)
        for r in app.routes: self.test_app.routes.append(r)
        self.repo = use_pg_repo if use_pg_repo is not None else InMemoryIAMRepository()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True); self.bb = BlackboardState(self.redis)
        self.pool = SimpleNamespace(is_healthy=healthy_pool, health_snapshot=lambda: {"healthy": self.pool.is_healthy})
        self.gate = MagicMock(set_extra_lookup_groups=MagicMock(), request_refresh=MagicMock(), get_user_group_snapshot=MagicMock(return_value=(frozenset(), frozenset(), True)))
        self.cache = RedisAuthzCache(self.redis, JITIdentityReconciler(self.repo, group_provider=self.gate), pool=self.pool, ttl_s=60, micro_ttl_s=5.0)
    async def __aenter__(self): self._set_runtime(pool=self.pool, repo=self.repo, cache=self.cache, ocp_group_gate=self.gate); return self
    async def __aexit__(self, *_): self._reset(); await self.redis.aclose()
    def client(self) -> AsyncClient: return AsyncClient(transport=ASGITransport(app=self.test_app), base_url="http://test")

@contextmanager
def _override_app(drv: _IamTenancyDriver, *, brain: Any = None, slack: Any = None):
    from src import dependencies as deps
    from src.main import app
    orig_o, orig_to = dict(app.dependency_overrides), dict(drv.test_app.dependency_overrides)
    orig_s, orig_ts = getattr(app.state, "slack", None), getattr(drv.test_app.state, "slack", None)
    app.dependency_overrides[deps.get_blackboard] = drv.test_app.dependency_overrides[deps.get_blackboard] = lambda: drv.bb
    if brain is not None: app.dependency_overrides[deps.get_brain] = drv.test_app.dependency_overrides[deps.get_brain] = lambda: brain
    if slack is not None: app.state.slack = drv.test_app.state.slack = slack
    try: yield
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(orig_o); drv.test_app.dependency_overrides.clear(); drv.test_app.dependency_overrides.update(orig_to)
        app.state.slack, drv.test_app.state.slack = orig_s, orig_ts

def _make_slack_channel(bb: Any, brain: Any):
    from src.channels.slack import SlackChannel
    sc = SlackChannel.__new__(SlackChannel)
    sc._app, sc._access_gate, sc._blackboard, sc._brain = MagicMock(), None, bb, brain
    sc._user_email_cache, sc._user_name_cache = {"U_MEM": "alpha-member@example.com"}, {"U_MEM": ("AlphaMem", time.time())}
    sc._maintainer_roles, sc._dm_context, sc._quiet_events, sc._thinking_msg, sc._infra_channel = (lambda _e: []), {}, set(), {}, "C00INFRA1"
    return sc

async def _seed_tenancy_users(repo: Any) -> None:
    await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
    for em, dn in (("ta@example.com", "TA"), ("alpha-member@example.com", "Alpha Member"), ("alpha-viewer@example.com", "Alpha Viewer"), ("beta-member@example.com", "Beta Member")):
        await repo.upsert_jit_user(email=em, display_name=dn, full_name=dn)
    await repo.create_team(slug="alpha", name="Alpha", description="Alpha team", idp_groups=["g-alpha"], actor_email="pa@example.com")
    await repo.create_team(slug="beta", name="Beta", description="Beta team", idp_groups=["g-beta"], actor_email="pa@example.com")
    for slug, em, role in (("alpha", "ta@example.com", "team_admin"), ("alpha", "alpha-member@example.com", "member"), ("alpha", "alpha-viewer@example.com", "viewer"), ("beta", "beta-member@example.com", "member")):
        await repo.upsert_membership(team_slug=slug, user_email=em, role=role, source="manual", actor_email="pa@example.com")

async def _onboard_all(repo: Any, *emails: str) -> None:
    from src.iam.onboarding_models import OnboardingInput
    for em in emails: await repo.complete_onboarding(email=em, data=OnboardingInput(display_name=em.split("@")[0], ai_governance_ack=True))

class TestT1SchemaV3BindingResolverAndChannelConfig:
    """Layer 1: T-1 — Version-gated schema_v3, team_admin Slack channel CRUD, CR-01/03/12, & live BindingResolver."""
    @pytest.mark.asyncio
    async def test_t1_pg16_schema_v3_and_unique_team_slack_channel(self):
        from src.iam.models import ResourceAlreadyBoundError
        from src.iam.pool import IAMDatabasePool
        from src.iam.repository import PostgresIAMRepository
        from src.iam.schema import ensure_iam_schema
        from src.iam.schema_v3 import apply_schema_v3
        from src.iam.schema_v4 import apply_schema_v4
        dsn = _require_pg16(); conn = await asyncpg.connect(dsn)
        try:
            await conn.execute("DROP TABLE IF EXISTS iam_audit_log, argocd_instance_seed_meta, argocd_instances, team_resource_bindings, assistance_requests, team_join_requests, team_memberships, workspaces, teams, users, iam_schema_version CASCADE")
            await ensure_iam_schema(conn)
            assert await conn.fetchval("SELECT MAX(version) FROM iam_schema_version") == 4 and await apply_schema_v3(conn) is False and await apply_schema_v4(conn) is False
            assert await conn.fetchval("SELECT column_name FROM information_schema.columns WHERE table_name='teams' AND column_name='slack_channel_id'") == "slack_channel_id"
            assert await conn.fetchval("SELECT indexname FROM pg_indexes WHERE tablename='teams' AND indexname='uq_teams_slack_channel_id'") == "uq_teams_slack_channel_id"
        finally: await conn.close()
        pool = IAMDatabasePool(dsn=dsn, acquire_timeout=2.0); await pool.connect()
        try:
            pg_repo = PostgresIAMRepository(pool)
            await pg_repo.create_team(slug="t-one", name="T1", actor_email="pa@example.com"); await pg_repo.create_team(slug="t-two", name="T2", actor_email="pa@example.com")
            assert (await pg_repo.update_team(slug="t-one", slack_channel_id="C01ALPHA1", actor_email="pa@example.com")).slack_channel_id == "C01ALPHA1"
            assert (await pg_repo.create_binding(team_slug="t-one", resource_type="argocd_instance", resource_key="p02", actor_email="pa@example.com")).resource_type == "argocd_instance"
            with pytest.raises(ResourceAlreadyBoundError): await pg_repo.update_team(slug="t-two", slack_channel_id="C01ALPHA1", actor_email="pa@example.com")
        finally: await pool.close()

    @pytest.mark.asyncio
    async def test_t1_team_admin_channel_patch_guardrails_and_binding_cache_invalidation(self, monkeypatch):
        from src.iam.authz_tenancy import TEAM_SLUG_RE, canonical_workspace_id, infer_tenant_stamp
        from src.iam.binding_resolver import invalidate_binding_cache, normalize_resource_key, resolve_automated_stamp, resolve_team_by_slack_channel, resolve_team_slack_channel
        from src.routes.iam_schemas import TeamCreateRequest
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true"); monkeypatch.setenv("SLACK_INFRA_CHANNEL", "C00INFRA1")
        assert normalize_resource_key("github_repo", "https://github.com/Org/Repo.git") == "org/repo"
        assert normalize_resource_key("jira_project", " VMER ") == "vmer" and normalize_resource_key("argocd_app", "prod/payments-api") == "prod/payments-api"
        assert canonical_workspace_id("team", team_id="sre_core") == "team:sre_core" and TEAM_SLUG_RE.match("sre_core") and TeamCreateRequest(slug="sre_core", name="SRE Core").slug == "sre_core"  # CR-03
        assert infer_tenant_stamp({"source": "slack", "triggered_by": "Alex Example"}).workspace_id == "private:__legacy_unowned__"  # CR-03
        assert normalize_resource_key("gitlab_repo", "https://gitlab.example/group/alpha-gl/-/merge_requests/9") == "group/alpha-gl"  # CR-12
        async with _IamTenancyDriver() as drv:
            await _seed_tenancy_users(drv.repo); await _onboard_all(drv.repo, "pa@example.com", "ta@example.com", "alpha-member@example.com")
            _resp = lambda m: AsyncSlackResponse(client=None, http_verb="POST", api_url="", req_args={}, data={"ok": True, "channel": {"id": "C01ALPHA1", "is_member": m}}, headers={}, status_code=200)
            ok_resp = _resp(True); assert isinstance(ok_resp, dict) is False  # CR-01 real AsyncSlackResponse
            uid_box, mem_calls = ["U_NONE"], []
            async def _conv_members(**kw): mem_calls.append(kw); return {"members": ["U_OTHER"], "response_metadata": {"next_cursor": "p2"}} if not kw.get("cursor") else {"members": ["U_TA"]}
            mock_slack_client = SimpleNamespace(conversations_info=AsyncMock(return_value=ok_resp), users_lookupByEmail=AsyncMock(side_effect=lambda **_kw: {"user": {"id": uid_box[0]}}), conversations_members=AsyncMock(side_effect=_conv_members))
            with _override_app(drv, slack=SimpleNamespace(_app=SimpleNamespace(client=mock_slack_client))):
                async with drv.client() as client:
                    hdr_ta, hdr_pa, hdr_mem = _jwt_headers(monkeypatch, "ta@example.com", name="TA"), _jwt_headers(monkeypatch, "pa@example.com", name="PA"), _jwt_headers(monkeypatch, "alpha-member@example.com", name="Mem")
                    for h, body, code in ((hdr_mem, {"slack_channel_id": "C01ALPHA1"}, 403), (hdr_ta, {"name": "Hijack"}, 403), (hdr_ta, {"idp_groups": ["evil"]}, 403), (hdr_ta, {"slack_channel_id": "C00INFRA1"}, 400), (hdr_ta, {"slack_channel_id": "D01PRIVATE"}, 422), (hdr_ta, {"slack_channel_id": "C01ALPHA1"}, 403)):
                        assert (await client.patch("/api/iam/teams/alpha", headers=h, json=body)).status_code == code
                    mock_slack_client.conversations_info.return_value = _resp(False)
                    assert (await client.patch("/api/iam/teams/alpha", headers=hdr_ta, json={"slack_channel_id": "C01ALPHA1"})).status_code in (400, 422)
                    mock_slack_client.conversations_info.return_value = ok_resp; uid_box[0] = "U_TA"; mem_calls.clear()
                    r_ok = await client.patch("/api/iam/teams/alpha", headers=hdr_ta, json={"slack_channel_id": "C01ALPHA1", "description": "Updated"})
                    assert r_ok.status_code == 200 and r_ok.json()["slack_channel_id"] == "C01ALPHA1" and [(c.get("limit"), c.get("cursor")) for c in mem_calls] == [(1000, None), (1000, "p2")]
                    assert await resolve_team_by_slack_channel("C01ALPHA1") == "alpha" and await resolve_team_slack_channel("alpha") == "C01ALPHA1"
                    assert (await client.patch("/api/iam/teams/beta", headers=hdr_pa, json={"slack_channel_id": "C01ALPHA1"})).status_code == 409
                    assert any(a.target_id == "alpha" and "C01ALPHA1" in str(a.detail) for a in await drv.repo.list_audit_log(limit=20))
                    invalidate_binding_cache()
                    assert (await resolve_automated_stamp([("github_repo", "https://github.com/org/svc-x.git")])).workspace_scope == "global"
                    r_b = await client.post("/api/iam/bindings", headers=hdr_pa, json={"team_slug": "alpha", "resource_type": "github_repo", "resource_key": "org/svc-x"})
                    assert r_b.status_code == 201; bid = r_b.json()["id"]
                    assert (await resolve_automated_stamp([("github_repo", "https://github.com/ORG/svc-x.git")])).team_id == "alpha"
                    assert (await client.patch(f"/api/iam/bindings/{bid}", headers=hdr_pa, json={"team_slug": "beta"})).status_code == 200
                    assert (await resolve_automated_stamp([("github_repo", "org/svc-x")])).team_id == "beta"
                    assert (await client.delete(f"/api/iam/bindings/{bid}", headers=hdr_pa)).status_code == 200
                    assert (await resolve_automated_stamp([("github_repo", "org/svc-x")])).workspace_scope == "global"
                    assert (await client.post("/api/iam/bindings", headers=hdr_pa, json={"team_slug": "alpha", "resource_type": "gitlab_repo", "resource_key": "group/alpha-gl"})).status_code == 201
                    assert (await client.post("/api/iam/bindings", headers=hdr_pa, json={"team_slug": "alpha", "resource_type": "github_repo", "resource_key": "org/alpha-repo"})).status_code == 201
                    assert (await client.post("/api/iam/bindings", headers=hdr_pa, json={"team_slug": "beta", "resource_type": "github_repo", "resource_key": "https://github.com/org/alpha-repo.git"})).status_code == 409  # CR-12
                    assert (await resolve_automated_stamp([("gitlab_repo", "https://gitlab.example/group/alpha-gl/-/merge_requests/9")])).team_id == "alpha"
                    invalidate_binding_cache(); drv.pool.is_healthy = False  # CR-12 LKG survives PG flap
                    assert (await resolve_automated_stamp([("gitlab_repo", "https://gitlab.example/group/alpha-gl/-/merge_requests/9")])).team_id == "alpha"

class TestT2InteractiveScopingAndClamping:
    """Layer 1: T-2 — Interactive scope validation, non-admin global clamping, CR-07 ScheduleCreateRequest, & Slack channel-first."""
    @pytest.mark.asyncio
    async def test_t2_interactive_scope_domain_clamping_and_surfaces(self, monkeypatch):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.iam.authz_tenancy import resolve_interactive_scope
        from src.iam.models import IAMForbiddenError
        from src.observers.timekeeper import TimeKeeperObserver
        from src.routes import chat as chat_routes
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        sched = ScheduleCreateRequest(name="Sched 1", schedule_type="one_shot", fire_at=time.time() + 3600, instructions="Check alpha service health across all monitored pods", workspace_scope="team", team_id="beta").to_scheduled_event("u@x.com")
        assert sched.workspace_scope is None and sched.team_id is None  # CR-07
        async with _IamTenancyDriver() as drv:
            await _seed_tenancy_users(drv.repo); await _onboard_all(drv.repo, "pa@example.com", "alpha-member@example.com", "alpha-viewer@example.com")
            await drv.repo.update_team(slug="alpha", slack_channel_id="C01ALPHA1", actor_email="pa@example.com")
            p_mem, p_pa = await drv.repo.fetch_principal("alpha-member@example.com"), await drv.repo.fetch_principal("pa@example.com")
            assert resolve_interactive_scope(p_mem, requested_scope="global").workspace_id == "private:alpha-member@example.com"
            assert resolve_interactive_scope(p_mem, requested_scope="team", requested_team="alpha").workspace_id == "team:alpha" and resolve_interactive_scope(p_pa, requested_scope="global").workspace_id == "global"
            with pytest.raises(IAMForbiddenError): resolve_interactive_scope(p_mem, requested_scope="team", requested_team="beta")
            mock_brain = _mock_brain(); monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
            with _override_app(drv, brain=mock_brain):
                async with drv.client() as client:
                    hdr_mem = _jwt_headers(monkeypatch, "alpha-member@example.com", name="AlphaMem")
                    r_team = await client.post("/chat/", headers={**hdr_mem, "X-Darwin-Scope": "team", "X-Darwin-Team": "alpha"}, json={"message": "team issue"})
                    assert r_team.status_code == 200 and (await drv.bb.get_event(r_team.json()["event_id"])).team_id == "alpha"
                    assert (await client.post("/chat/", headers={**hdr_mem, "X-Darwin-Scope": "team", "X-Darwin-Team": "beta"}, json={"message": "x"})).status_code == 403
                    r_clamp = await client.post("/chat/", headers={**hdr_mem, "X-Darwin-Scope": "global"}, json={"message": "clamped"})
                    assert (await drv.bb.get_event(r_clamp.json()["event_id"])).workspace_scope == "private"
                    r_tk = await client.post("/api/timekeeper", headers={**hdr_mem, "X-Darwin-Scope": "team", "X-Darwin-Team": "alpha"}, json={"name": "Alpha Check", "schedule_type": "one_shot", "fire_at": time.time() + 3600, "instructions": "Check alpha service health across all monitored pods"})
                    assert r_tk.status_code == 201 and (tk_s := await drv.bb.get_schedule(r_tk.json()["id"])).team_id == "alpha"
                    await TimeKeeperObserver(drv.bb, interval=999)._fire(tk_s)
                    assert any(e and e.source == "timekeeper" and e.team_id == "alpha" for e in [await drv.bb.get_event(eid) for eid in await drv.bb.get_active_events()])
                ws_ad = DashboardWSAdapter(brain=mock_brain, blackboard=drv.bb, auth_enabled=True)
                ws, in_q, out_q = AsyncMock(), asyncio.Queue(), asyncio.Queue()
                ws.headers, ws.query_params = {}, {"token": _jwt_headers(monkeypatch, "alpha-member@example.com", name="AlphaMem")["Authorization"].split(" ", 1)[1], "scope": "team", "team_id": "alpha"}
                ws.send_json = AsyncMock(side_effect=lambda d: out_q.put_nowait(d))
                async def _ws_recv():
                    v = await in_q.get()
                    if isinstance(v, BaseException): raise v
                    return v
                ws.receive_json = _ws_recv
                ws_task = asyncio.create_task(ws_ad.websocket_handler(ws))
                try:
                    assert (await out_q.get())["type"] == "kargo_stages_update"
                    in_q.put_nowait({"type": "chat", "message": "ws team chat", "scope": "team", "team_id": "alpha"})
                    ack = await out_q.get()
                finally:
                    in_q.put_nowait(WebSocketDisconnect()); await ws_task
                assert ack["type"] == "event_created" and (await drv.bb.get_event(ack["event_id"])).team_id == "alpha"
                sc, mc = _make_slack_channel(drv.bb, mock_brain), AsyncMock(chat_postMessage=AsyncMock(return_value={"ts": "100.1", "channel": "C01ALPHA1"}))
                await sc._ingest_dm("dm private", "U_MEM", "D_MEM", "im", "1.1", "1.1", client=mc)
                assert (await drv.bb.get_event(await drv.bb.get_event_by_slack_thread("D_MEM", "1.1"))).workspace_scope == "private"
                await sc._ingest_mention("alpha incident", "U_MEM", "C01ALPHA1", "2.1", "2.1", client=mc)
                assert (await drv.bb.get_event(await drv.bb.get_event_by_slack_thread("C01ALPHA1", "2.1"))).team_id == "alpha"

    @pytest.mark.asyncio
    async def test_t2_global_browse_scope_decoupled_from_chat_creation(self, monkeypatch):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.iam.onboarding_models import PreferencesInput
        from src.routes import chat as chat_routes
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        async with _IamTenancyDriver() as drv:
            await _seed_tenancy_users(drv.repo); await _onboard_all(drv.repo, "pa@example.com", "alpha-member@example.com")
            await drv.repo.update_preferences(email="pa@example.com", data=PreferencesInput(default_scope="global"))
            await drv.repo.upsert_membership(team_slug="alpha", user_email="pa@example.com", role="team_admin", source="manual", actor_email="pa@example.com")
            mock_brain = _mock_brain(); monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
            with _override_app(drv, brain=mock_brain):
                async with drv.client() as client:
                    hdr_pa, hdr_mem = _jwt_headers(monkeypatch, "pa@example.com", name="PA"), _jwt_headers(monkeypatch, "alpha-member@example.com", name="Mem")
                    r_rest = await client.post("/chat/", headers={**hdr_pa, "X-Darwin-Scope": "global"}, json={"message": "pa global browse chat"})
                    assert r_rest.status_code == 200; eid_rest = r_rest.json()["event_id"]
                    ev_rest = await drv.bb.get_event(eid_rest)
                    assert ev_rest.workspace_scope == "private" and ev_rest.workspace_id == "private:pa@example.com"
                    r_hdrless = await client.post("/chat/", headers=hdr_pa, json={"message": "pa headerless default global"})
                    assert r_hdrless.status_code == 200 and (await drv.bb.get_event(r_hdrless.json()["event_id"])).workspace_id == "private:pa@example.com"
                    assert eid_rest in {r["id"] for r in (await client.get("/queue/active", headers={**hdr_pa, "X-Darwin-Scope": "private"})).json()}
                    assert eid_rest in {r["id"] for r in (await client.get("/queue/active", headers={**hdr_pa, "X-Darwin-Scope": "global"})).json()}
                    assert eid_rest not in {r["id"] for r in (await client.get("/queue/active", headers={**hdr_mem, "X-Darwin-Scope": "global"})).json()}
                    r_team = await client.post("/chat/", headers={**hdr_pa, "X-Darwin-Scope": "team", "X-Darwin-Team": "alpha"}, json={"message": "pa team chat"})
                    assert r_team.status_code == 200 and (await drv.bb.get_event(r_team.json()["event_id"])).workspace_id == "team:alpha"
                ws_ad, pa_tok = DashboardWSAdapter(brain=mock_brain, blackboard=drv.bb, auth_enabled=True), _jwt_headers(monkeypatch, "pa@example.com", name="PA")["Authorization"].split(" ", 1)[1]
                for qp, msgs in (({"token": pa_tok, "scope": "global"}, [{"type": "chat", "message": "ws global browse"}, {"type": "chat", "scope": "global", "message": "ws explicit global"}]), ({"token": pa_tok}, [{"type": "chat", "message": "ws no scope"}])):
                    ws, in_q, out_q = AsyncMock(), asyncio.Queue(), asyncio.Queue()
                    ws.headers, ws.query_params, ws.send_json = {}, qp, AsyncMock(side_effect=lambda d: out_q.put_nowait(d))
                    async def _ws_recv(q=in_q):
                        v = await q.get()
                        if isinstance(v, BaseException): raise v
                        return v
                    ws.receive_json = _ws_recv; ws_task = asyncio.create_task(ws_ad.websocket_handler(ws))
                    try:
                        assert (await out_q.get())["type"] == "kargo_stages_update"
                        for m in msgs:
                            in_q.put_nowait(m); ev_ws = await drv.bb.get_event((await out_q.get())["event_id"])
                            assert ev_ws.workspace_scope == "private" and ev_ws.workspace_id == "private:pa@example.com"
                    finally:
                        in_q.put_nowait(WebSocketDisconnect()); await ws_task

class TestT3All18ProducersAndOffModeZeroIO:
    """Layer 1: T-3 — All 18 create_event sites, CR-02 Brain.create_kargo_event, ReportMeta/TicketNode, & off-mode 0-I/O."""
    @pytest.mark.asyncio
    async def test_t3_all_18_producers_stamp_canonical_workspace_and_off_mode_has_zero_io(self, monkeypatch):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.adapters.live_api_adapter import LiveAPIAdapter
        from src.agents.aligner import Aligner
        from src.agents.brain import Brain
        from src.agents.headhunter_github import GitHubPlatform
        from src.agents.headhunter_gitlab import GitLabPlatform
        from src.agents.headhunter_jira import HeadhunterJira
        from src.agents.jenkins_observer import JenkinsObserver
        from src.observers.timekeeper import TimeKeeperObserver
        from src.routes import chat as chat_routes
        async with _IamTenancyDriver() as drv:
            await _seed_tenancy_users(drv.repo); await _onboard_all(drv.repo, "pa@example.com", "alpha-member@example.com")
            for rt, rk in (("argocd_app", "alpha-svc"), ("kargo_project", "proj-alpha"), ("ci_job", "alpha-ci"), ("github_repo", "org/alpha-repo"), ("gitlab_repo", "group/alpha-gl"), ("jira_project", "ALPH")):
                await drv.repo.create_binding(team_slug="alpha", resource_type=rt, resource_key=rk, actor_email="pa@example.com")
            monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true"); monkeypatch.setattr(auth, "DEX_ENABLED", True)
            mock_brain, created_calls, orig_create = _mock_brain(), [], drv.bb.create_event
            async def _spy_create(*args, **kwargs):
                eid = await orig_create(*args, **kwargs); ev = await drv.bb.get_event(eid)
                created_calls.append({"id": eid, "source": ev.source, "scope": ev.workspace_scope, "team_id": ev.team_id}); return eid
            monkeypatch.setattr(drv.bb, "create_event", _spy_create); monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
            await orig_create(source="chat", service="general", reason="SECRET_PRIVATE_REASON", evidence=_ev_in("SECRET_PRIVATE_REASON", "SECRET_PRIVATE_TEXT").evidence, created_by_email="alpha-member@example.com", workspace_scope="private", workspace_id="private:alpha-member@example.com")
            with _override_app(drv, brain=mock_brain):
                async with drv.client() as client:
                    assert (await client.post("/chat/", headers=_jwt_headers(monkeypatch, "alpha-member@example.com", name="AlphaMem"), json={"message": "site 1"})).status_code == 200
            await DashboardWSAdapter(brain=mock_brain, blackboard=drv.bb, auth_enabled=True)._handle_chat(AsyncMock(), {"message": "site 2"}, auth.UserContext(user_id="alpha-member@example.com", email="alpha-member@example.com", source="dashboard"))
            sc, mc = _make_slack_channel(drv.bb, mock_brain), AsyncMock(chat_postMessage=AsyncMock(return_value={"ts": "10.1", "channel": "D_MEM"}))
            await sc._ingest_slash("site 4", "U_MEM", "C_UNKNOWN", client=mc); await sc._ingest_mention("site 5", "U_MEM", "C_UNKNOWN", "11.1", "11.1", client=mc)
            await sc._ingest_dm("site 6", "U_MEM", "D_MEM2", "im", "12.1", "12.1", client=mc); await sc._ingest_modal("site 7", "U_MEM", client=mc)
            await sc._create_followup_event(await drv.bb.get_event(created_calls[-1]["id"]), created_calls[-1]["id"], "site 3", "D_MEM", "10.1", "U_MEM", "AlphaMem")
            await TimeKeeperObserver(drv.bb, interval=999)._fire(ScheduledEvent(id="sched-t3", name="TK", schedule_type="one_shot", instructions="run", created_by="alpha-member@example.com", workspace_scope="team", team_id="alpha", workspace_id="team:alpha", created_by_email="alpha-member@example.com"))
            live = LiveAPIAdapter.__new__(LiveAPIAdapter); live._blackboard, live._brain, live._session, live._active_meta_event_id, live._meta_event_parked_set = drv.bb, mock_brain, None, None, frozenset()
            await live._trigger_system_review(from_tool=True)
            jarvis_ev = await drv.bb.get_event(created_calls[-1]["id"])
            assert jarvis_ev.workspace_scope == "global" and "SECRET_PRIVATE_REASON" not in jarvis_ev.event.evidence.display_text
            al = Aligner(blackboard=drv.bb, brain=mock_brain); al._check_escalation_gate = AsyncMock(return_value=False)
            await al._trigger_event("alpha-svc", "degraded", "argocd down", subject_type="argocd_app", argocd_app="alpha-svc")
            await al.trigger_kargo_event(project="proj-alpha", stage="prod", promotion="p1", freight="f1", phase="Errored", message="fail", failed_step="test", service="alpha-svc")
            jo = JenkinsObserver(blackboard=drv.bb, brain=mock_brain); jo._triage_and_build_evidence = AsyncMock(return_value=EventEvidence(display_text="ci fail", source_type="aligner", domain="disorder", severity="warning"))
            await jo._process_grouped_signals([("alpha-ci", {"job_name": "alpha-ci", "service": "alpha-svc", "result": "FAILURE"})])
            gh = GitHubPlatform.__new__(GitHubPlatform)
            gh.blackboard, gh._active_label, gh._trigger_label, gh._done_label, gh._queued_label, gh._issue_skill_urls = drv.bb, "a", "t", "d", "q", {}
            gh._add_labels, gh._remove_label, gh._post_comment, gh._acknowledge, gh._commit_feedback = AsyncMock(return_value=False), AsyncMock(), AsyncMock(return_value=True), AsyncMock(), AsyncMock()
            gh._resolve_maintainer, gh._clean_plan, gh._base_github_context = (lambda: {}), (lambda p: p or "plan"), (lambda w, c: {"owner": w["owner"], "repo": w["repo"], "pr_number": w["number"]})
            await gh.create_event({"owner": "org", "repo": "alpha-repo", "number": 1}, "plan", {"action": "review_requested"})
            await gh.create_issue_event({"owner": "org", "repo": "alpha-repo", "issue_number": 2, "issue_title": "Bug", "labels": []}, "plan")
            await gh._notify_feedback_cap({"owner": "org", "repo": "alpha-repo", "number": 3, "title": "PR"}, 5, 5)
            await gh.create_review_feedback_event({"owner": "org", "repo": "alpha-repo", "number": 4, "review_feedback": [], "_cursor": {}}, "plan", {})
            gl = GitLabPlatform.__new__(GitLabPlatform); gl.blackboard, gl._resolve_service, gl.remove_from_snapshot_cache = drv.bb, AsyncMock(return_value="alpha-svc"), MagicMock()
            await gl.create_event({"id": 1, "path_with_namespace": "group/alpha-gl"}, {"iid": 9, "title": "MR", "author": {"username": "u"}, "web_url": "https://gl/1"}, {"id": 9, "action_name": "assigned", "target_url": "https://gl/1"}, "plan", {"pipeline_status": "failed"})
            hj = HeadhunterJira.__new__(HeadhunterJira); hj.blackboard, hj._jira_url = drv.bb, "https://jira.example.com"
            await hj._create_jira_event({"key": "ALPH-42", "fields": {"summary": "Issue", "status": {"name": "Planning"}, "priority": {"name": "High"}, "components": [], "labels": []}}, "plan", "")
            assert len(created_calls) == 18 and all(c["scope"] == "team" and c["team_id"] == "alpha" for c in created_calls[9:])
            eid_alpha = created_calls[-1]["id"]; await drv.bb.close_event(eid_alpha, "done", close_reason="resolved"); await drv.bb.persist_report(eid_alpha)
            assert (await drv.bb.get_report(eid_alpha))["team_id"] == "alpha" and TicketNode(id="t-1", event_id=eid_alpha, service="alpha-svc", reason="r", status="active", workspace_scope="team", team_id="alpha", workspace_id="team:alpha").team_id == "alpha"
            p_mem = await drv.repo.fetch_principal("alpha-member@example.com")  # CR-02 real Brain.create_kargo_event -> real Aligner
            kargo_obs = SimpleNamespace(get_stage_status=AsyncMock(return_value={"project": "proj-alpha", "stage": "prod", "promotion": "p2", "freight": "f2", "phase": "Errored", "message": "fail2", "failed_step": "test"}))
            res_cr02 = await Brain.create_kargo_event(SimpleNamespace(agents={"_kargo_observer": kargo_obs, "_aligner": al}, blackboard=drv.bb), "proj-alpha", "prod", user=p_mem)
            assert res_cr02["status"] == "created" and created_calls[-1]["team_id"] == "alpha"
            res_dedup = await Brain.create_kargo_event(SimpleNamespace(agents={"_kargo_observer": kargo_obs, "_aligner": al}, blackboard=drv.bb), "proj-alpha", "prod", user=p_mem)
            assert res_dedup["status"] == "skipped"  # M6 dedup/cooldown enforced
            monkeypatch.setenv("IAM_ENABLED", "false")
            list_b_spy = AsyncMock(side_effect=AssertionError("IAM_ENABLED=false must perform 0 IAM repo calls")); monkeypatch.setattr(drv.repo, "list_bindings", list_b_spy)
            await al._trigger_event("alpha-svc", "degraded", "off mode", subject_type="argocd_app", argocd_app="alpha-svc")
            assert list_b_spy.await_count == 0

class TestT4LegacyUnstampedRecordInference:
    """Layer 1: T-4 — G-3 4-case deterministic inference on pre-PR-3 unstamped Redis records."""
    @pytest.mark.asyncio
    async def test_t4_g3_four_case_legacy_inference_end_to_end(self, monkeypatch):
        from src.iam.authz_tenancy import infer_tenant_stamp
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true"); monkeypatch.setattr(auth, "DEX_ENABLED", True)
        ev_team = EventDocument(id="evt-leg-team", source="headhunter", service="s", team_id="alpha", event=_ev_in("team", "t", "headhunter", "disorder"))
        ev_priv = EventDocument(id="evt-leg-priv", source="chat", service="general", created_by_email="alpha-member@example.com", event=_ev_in("priv", "p"))
        ev_unowned = EventDocument(id="evt-leg-unowned", source="slack", service="general", created_by_email=None, event=_ev_in("unowned", "u", "slack"))
        ev_auto = EventDocument(id="evt-leg-auto", source="aligner", service="s", event=_ev_in("auto", "a", "aligner", "disorder"))
        assert infer_tenant_stamp(ev_team).workspace_id == "team:alpha" and infer_tenant_stamp(ev_priv).workspace_id == "private:alpha-member@example.com"
        assert infer_tenant_stamp(ev_unowned).workspace_id == "private:__legacy_unowned__" and infer_tenant_stamp(ev_auto).workspace_id == "global"
        assert infer_tenant_stamp(ReportMeta(event_id="r-1", service="s", reason="r", closed_at=1.0)).workspace_scope == "global"
        assert infer_tenant_stamp(ScheduledEvent(id="s-1", name="n", schedule_type="one_shot", instructions="i", created_by="alpha-member@example.com")).workspace_scope == "global"
        async with _IamTenancyDriver() as drv:
            await _seed_tenancy_users(drv.repo); await _onboard_all(drv.repo, "pa@example.com", "alpha-member@example.com", "beta-member@example.com")
            for ev in (ev_team, ev_priv, ev_unowned, ev_auto): await drv.redis.set(f"{drv.bb.EVENT_PREFIX}{ev.id}", ev.model_dump_json()); await drv.redis.sadd(drv.bb.EVENT_ACTIVE, ev.id)
            with _override_app(drv):
                async with drv.client() as client:
                    h_a, h_b, h_pa = _jwt_headers(monkeypatch, "alpha-member@example.com"), _jwt_headers(monkeypatch, "beta-member@example.com"), _jwt_headers(monkeypatch, "pa@example.com")
                    for eid, hdr, code in (("evt-leg-team", h_a, 200), ("evt-leg-team", h_b, 404), ("evt-leg-priv", h_a, 200), ("evt-leg-priv", h_b, 404), ("evt-leg-unowned", h_a, 404), ("evt-leg-unowned", h_pa, 200), ("evt-leg-auto", h_b, 200)):
                        assert (await client.get(f"/queue/{eid}", headers=hdr)).status_code == code

class TestT5UnenforcedOnboardingStillEnforcesTenancy:
    """Layer 1: T-5 — IAM_ENABLED=true + IAM_ENFORCE_ONBOARDING=false resolves PrincipalContext and enforces tenant RBAC."""
    @pytest.mark.asyncio
    async def test_t5_unenforced_onboarding_enforces_team_roles_without_403_onboarding_required(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
        async with _IamTenancyDriver() as drv:
            await _seed_tenancy_users(drv.repo)  # deliberately NOT onboarded
            ev_id = await drv.bb.create_event(source="chat", service="alpha-svc", reason="alpha chat", evidence=_ev_in("alpha chat", "chat").evidence, created_by_email="alpha-member@example.com", workspace_scope="team", team_id="alpha", workspace_id="team:alpha")
            with _override_app(drv, brain=_mock_brain()):
                async with drv.client() as client:
                    h_view, h_mem, h_beta = _jwt_headers(monkeypatch, "alpha-viewer@example.com"), _jwt_headers(monkeypatch, "alpha-member@example.com"), _jwt_headers(monkeypatch, "beta-member@example.com")
                    assert (await client.get(f"/queue/{ev_id}", headers=h_view)).status_code == 200
                    assert (await client.patch(f"/queue/{ev_id}/title", headers=h_view, json={"title": "No"})).status_code == 403
                    assert (await client.patch(f"/queue/{ev_id}/title", headers=h_mem, json={"title": "Yes"})).status_code == 200
                    assert (await client.get(f"/queue/{ev_id}", headers=h_beta)).status_code == 404

@pytest.mark.asyncio
async def test_step2_headhunter_jira_new_compat_title_and_context():
    from src.agents.headhunter_jira import HeadhunterJira
    hj = HeadhunterJira.__new__(HeadhunterJira); hj.blackboard = MagicMock(create_event=AsyncMock(return_value="evt-1")); hj._jira_url = "https://jira.example.com/"
    await hj.create_jira_event({"key": "ALPH-42", "fields": {"summary": "Issue", "status": {"name": "Planning"}, "priority": None, "components": [], "labels": []}}, "plan", "")
    kw = hj.blackboard.create_event.call_args.kwargs
    assert kw["title"] == "ALPH-42: Issue" and kw["title_source"] == "fallback" and kw["evidence"].jira_context["project_key"] == "ALPH"
