# BlackBoard/tests/test_iam_onboarding_enforcement.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Section 5.3.4 route inventory (T-9), POST /chat/ 401/403 (T-10), PG16 outage break-glass vs fail-closed intake (T-11), and 0-broadcast-I/O DashboardWSAdapter (T-12).
# 2. [Pattern]: Duck-types FastAPI 0.162.0 effective_route_contexts() with .routes fallback + Mount-skipping + HEAD-filtering; overrides DI on BOTH app and test_app in try...finally.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for IAM_ENFORCE_ONBOARDING REST/WS/Slack enforcement perimeter (T-9..T-12)."""
from __future__ import annotations

import asyncio, logging, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis, pytest
from fastapi import APIRouter, FastAPI, WebSocketDisconnect
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount
from starlette.testclient import TestClient

from src import auth
from src.models import EventDocument, EventEvidence, EventInput, EventStatus

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

EXEMPT_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/health"), ("GET", "/health/archive"), ("GET", "/info"), ("GET", "/config"), ("GET", "/skills/version"), ("GET", "/dex/{path:path}"), ("POST", "/dex/{path:path}"), ("OPTIONS", "/dex/{path:path}"),
    ("WS", "/ws"), ("GET", "/{path:path}"), ("GET", "/docs"), ("GET", "/docs/oauth2-redirect"), ("GET", "/openapi.json"), ("GET", "/redoc"), ("GET", "/reports"), ("GET", "/reports/"),
    ("GET", "/events/{event_id}/document"), ("POST", "/events/{event_id}/tamper"), ("GET", "/queue/{event_id}/turns"), ("GET", "/queue/{event_id}/approval"),
    ("POST", "/queue/{event_id}/plan-step"), ("GET", "/queue/active"), ("GET", "/queue/active/sidecar"), ("GET", "/api/journal/"), ("GET", "/api/journal/{service_name}"),
    ("GET", "/topology/service/{service_name:path}"), ("GET", "/topology/mermaid"), ("WS", "/agent/ws"), ("POST", "/telemetry/"),
    ("GET", "/auth/me"), ("GET", "/api/iam/me"), ("GET", "/api/iam/teams"), ("GET", "/api/iam/me/requests"), ("POST", "/api/iam/onboarding"), ("GET", "/api/iam/inbox/count"), ("GET", "/api/iam/health"),
    ("GET", "/api/notebook"), ("GET", "/api/observations"),
})
ALWAYS_ONBOARDED_ROUTES: frozenset[tuple[str, str]] = frozenset({("PATCH", "/api/iam/me/preferences")})
PRIVILEGE_GATED_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/api/iam/audit"), ("POST", "/api/iam/teams"), ("PATCH", "/api/iam/teams/{slug}"), ("DELETE", "/api/iam/teams/{slug}"),
    ("POST", "/api/iam/bindings"), ("PATCH", "/api/iam/bindings/{binding_id}"), ("DELETE", "/api/iam/bindings/{binding_id}"),
    ("GET", "/api/iam/users"), ("PATCH", "/api/iam/users/{email}/platform-admin"), ("POST", "/api/iam/assistance-requests/{request_id}/resolve"),
    ("GET", "/api/iam/inbox"), ("POST", "/api/iam/join-requests/{request_id}/decision"), ("GET", "/api/iam/teams/{slug}/members"),
    ("PUT", "/api/iam/teams/{slug}/members/{email}"), ("DELETE", "/api/iam/teams/{slug}/members/{email}"), ("POST", "/api/iam/users/{email}/bust-cache"),
    ("POST", "/queue/admin/rebuild-deep-memory"), ("POST", "/queue/admin/correct-memory"), ("POST", "/queue/admin/lessons"),
    ("PATCH", "/queue/admin/lessons/{lesson_id}/demote"), ("PATCH", "/queue/admin/lessons/{lesson_id}/verify"), ("DELETE", "/queue/admin/lessons/{lesson_id}"),
    ("POST", "/queue/admin/lessons/extract"), ("POST", "/queue/admin/lessons/apply"), ("POST", "/queue/admin/knowledge"),
    ("DELETE", "/queue/admin/knowledge/{knowledge_id}"), ("PATCH", "/queue/admin/knowledge/{knowledge_id}"), ("DELETE", "/api/observations/manage/{name}"),
    ("PATCH", "/api/observations/manage/{name}"), ("POST", "/api/observations/manage/bulk-delete"),
    ("POST", "/queue/headhunter/poll"), ("POST", "/queue/headhunter/breaker/{platform}/reset"), ("POST", "/queue/headhunter/items/{action}"),
    ("PATCH", "/api/notebook/{note_id}"), ("DELETE", "/api/notebook/{note_id}"), ("POST", "/api/cortex/proposals/dismiss"),
    ("GET", "/api/admin/argocd-instances"), ("POST", "/api/admin/argocd-instances"), ("PATCH", "/api/admin/argocd-instances/{slug}"),
    ("DELETE", "/api/admin/argocd-instances/{slug}"), ("POST", "/api/admin/argocd-instances/{slug}/test"),
})
USER_GATED_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/api/timekeeper"), ("PUT", "/api/timekeeper/{sched_id}"), ("DELETE", "/api/timekeeper/{sched_id}"), ("PATCH", "/api/timekeeper/{sched_id}/toggle"),
    ("POST", "/api/timekeeper/refine"),
    ("POST", "/queue/{event_id}/enforce-casual"), ("GET", "/shifts/current"), ("GET", "/shifts/list"), ("GET", "/shifts/{date}/{window}"),
    ("GET", "/api/timekeeper"), ("GET", "/api/timekeeper/{sched_id}"), ("GET", "/api/knowledge-graph/services"), ("GET", "/api/knowledge-graph/services/{entity_id}"),
    ("GET", "/api/knowledge-graph/stats"), ("GET", "/api/knowledge-graph/graph"), ("GET", "/queue/admin/memories"), ("GET", "/queue/admin/memories/{event_id}"), ("GET", "/queue/admin/lessons"),
    ("GET", "/queue/admin/lessons/{lesson_id}"), ("GET", "/queue/admin/knowledge"), ("GET", "/queue/admin/knowledge/{knowledge_id}"),
    ("POST", "/api/observations/manage/report"), ("POST", "/feedback"), ("POST", "/jira/missions/{key}/approve"), ("POST", "/jira/missions/{key}/reanalyze"),
    ("POST", "/jira/missions/{key}/dismiss"), ("POST", "/jira/missions/{key}/retry"), ("POST", "/api/iam/join-requests"), ("POST", "/api/iam/assistance-request"),
    ("GET", "/api/iam/bindings"), ("PATCH", "/queue/{event_id}/title"), ("POST", "/queue/{event_id}/approve"), ("POST", "/queue/{event_id}/reject"),
    ("POST", "/queue/{event_id}/decision"), ("POST", "/queue/{event_id}/close"), ("POST", "/chat/"),
    ("GET", "/incidents/list"), ("GET", "/api/observations/manage/export"), ("GET", "/api/cognitive-graph"), ("GET", "/api/cognitive-graph/topology"), ("GET", "/api/pulses"),
    ("GET", "/api/cortex/activity"), ("GET", "/api/cortex/status"), ("GET", "/api/cortex/shadow"), ("GET", "/api/cortex/shadow/{event_id}"),
    ("GET", "/api/cortex/handoff-reports"), ("GET", "/api/cortex/proposals"), ("GET", "/events/"), ("GET", "/queue/waiting_approval"),
    ("GET", "/queue/closed/list"), ("GET", "/queue/aligner/pending"), ("GET", "/queue/jenkins/pending"), ("GET", "/queue/headhunter/pending"),
    ("GET", "/queue/headhunter/status"), ("GET", "/queue/{event_id}"), ("GET", "/queue/{event_id}/report"), ("GET", "/reports/list"),
    ("GET", "/reports/search"), ("GET", "/reports/{event_id}"), ("GET", "/jira/missions"), ("GET", "/api/kargo/stages"),
    ("GET", "/api/agents"), ("GET", "/api/queue/{event_id}/observations"), ("GET", "/flow"), ("GET", "/flow/history"), ("GET", "/flow/redis"),
    ("GET", "/flow/{event_id}"), ("GET", "/telemetry/llm"), ("GET", "/telemetry/tokens"), ("GET", "/topology/"), ("GET", "/topology/services"), ("GET", "/topology/graph"),
})
GATED_ROUTES = PRIVILEGE_GATED_ROUTES | USER_GATED_ROUTES


def _walk_routes(target) -> tuple[set[tuple[str, str]], set[str]]:
    discovered: set[tuple[str, str]] = set()
    modes: set[str] = set()
    for r in getattr(target, "routes", target):
        if isinstance(r, Mount): continue
        if hasattr(r, "effective_route_contexts"):
            modes.add("effective_route_contexts")
            for ctx in r.effective_route_contexts():
                ms = getattr(ctx, "methods", None)
                if ms: discovered.update((m, ctx.path) for m in sorted(ms) if not (m == "HEAD" and "GET" in ms))
                else: discovered.add(("WS", ctx.path))
        elif hasattr(r, "routes"):
            modes.add("routes"); sr, sm = _walk_routes(r.routes); discovered |= sr; modes |= sm
        else:
            ms = getattr(r, "methods", None)
            if ms: discovered.update((m, r.path) for m in sorted(ms) if not (m == "HEAD" and "GET" in ms))
            else: discovered.add(("WS", r.path))
    return discovered, modes


def _jwt_auth(monkeypatch, email: str, *, roles: list[str] | None = None, name: str = "User") -> dict[str, str]:
    claims = {"sub": email, "email": email, "name": name, "preferred_username": name.lower(), "groups": roles or [], "exp": time.time() + 3600}
    reg = getattr(monkeypatch, "_darwin_jwt_reg", None)
    if reg is None:
        reg = {}; setattr(monkeypatch, "_darwin_jwt_reg", reg)
    tok = f"test-jwt-{len(reg)}"
    reg[tok], reg["test-jwt"] = dict(claims), dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(reg[t]))
    return {"Authorization": f"Bearer {tok}"}


def _build_seeded_mocks(owner_email: str = "member@example.com"):
    from src.models import ConversationTurn, GraphResponse, TopologySnapshot

    owned_event = EventDocument(
        id="evt-owned", event_id="evt-owned", source="chat", service="blackboard", status=EventStatus.WAITING_APPROVAL, created_by_email=owner_email,
        event=EventInput(reason="Owned test event", evidence=EventEvidence(display_text="Owned", source_type="chat", domain="disorder", severity="info")),
        conversation=[ConversationTurn(turn=1, actor="brain", action="request_approval", thoughts="Plan ready", pendingApproval=True, approval_id="ap-1")],
    )
    global_event = EventDocument(
        id="evt-global", event_id="evt-global", source="aligner", service="blackboard", workspace_scope="global", workspace_id="global", status=EventStatus.WAITING_APPROVAL,
        event=EventInput(reason="Global ops", evidence=EventEvidence(display_text="Global", source_type="aligner", domain="disorder", severity="info")),
        conversation=[ConversationTurn(turn=1, actor="brain", action="request_approval", thoughts="Plan ready", pendingApproval=True, approval_id="ap-g")],
    )
    mock_bb = AsyncMock()
    mock_bb.cold_events_enabled = MagicMock(return_value=False)
    mock_bb.get_event = AsyncMock(side_effect=lambda eid: owned_event if eid == "evt-owned" else (global_event if eid == "evt-global" else None))
    mock_bb.resolve_approval_decision = AsyncMock(return_value=SimpleNamespace(code="ok", request_turn=owned_event.conversation[0], user_turn=owned_event.conversation[0]))
    for m, val in (
        ("create_event", "evt-new"), ("update_note", True), ("delete_note", True), ("dismiss_proposals", 1), ("count_user_schedules", 0),
        ("delete_observation", True), ("list_observations", {"observations": []}), ("list_schedules", []), ("get_active_events", []),
        ("get_waiting_approval", []), ("get_waiting_approval_events", ["evt-global", "evt-owned"]), ("get_closed_events", []), ("get_all_closed_event_ids", []),
        ("get_recently_closed_event_ids", []), ("get_recent_journal_entries", []), ("get_journal", []), ("get_schedule", None),
        ("get_service", None), ("get_active_events_with_status", {}), ("generate_mermaid", "graph TD"),
        ("list_reports", {"items": [], "next_cursor": None, "has_more": False}), ("search_reports", {"reports": [], "next_cursor": None, "has_more": False}), ("get_report", None),
        ("get_events_in_range", []), ("get_events_for_service", []), ("get_shadow_event_ids", []), ("get_shadow_interventions", []),
        ("get_handoff_reports", []), ("get_proposals", []), ("get_flow_metrics", {"queue_depth": 0, "active_events": 0}),
        ("get_latest_flow_snapshot", None), ("get_flow_history", []), ("get_hourly_token_usage", {}), ("get_headhunter_snapshot", []), ("get_notes", []),
        ("get_topology", TopologySnapshot()), ("get_all_services", {}), ("get_services", []), ("get_graph_data", GraphResponse()),
    ):
        setattr(mock_bb, m, AsyncMock(return_value=val))
    mock_brain = MagicMock()
    for m in ("broadcast", "cancel_active_task", "resume_if_parked", "complete_approval_resume", "append_and_broadcast"):
        setattr(mock_brain, m, AsyncMock())
    for m, val in (("enforce_domain_override", "casual"), ("emergency_stop", 0), ("next_turn_number", 2), ("create_kargo_event", {"status": "created", "event_id": "evt-kargo"})):
        setattr(mock_brain, m, AsyncMock(return_value=val))
    mock_brain.agents = {}
    mock_brain.skill_loader = None
    mock_brain.get_staleness_guard_metrics = MagicMock(return_value=[])
    mock_brain.get_active_subscription_count = MagicMock(return_value=0)
    mock_arch = AsyncMock()
    for m in ("scroll_memories", "scroll_lessons", "scroll_knowledge"): setattr(mock_arch, m, AsyncMock(return_value={"items": [], "next_cursor": None}))
    for m in ("list_lessons", "list_memories", "list_knowledge"): setattr(mock_arch, m, AsyncMock(return_value=[]))
    for m in ("get_memory", "get_lesson", "get_knowledge"): setattr(mock_arch, m, AsyncMock(return_value=None))
    for m in ("correct_memory", "delete_lesson", "delete_knowledge", "update_knowledge", "store_feedback", "_ensure_initialized"): setattr(mock_arch, m, AsyncMock(return_value=True))
    for m, val in (("store_lesson", "l-1"), ("verify_lesson", {"verified": True}), ("demote_lesson", {"demoted": True}), ("extract_lessons", {"lessons": []}), ("store_knowledge", "k-1")):
        setattr(mock_arch, m, AsyncMock(return_value=val))
    mock_arch._vector_store = MagicMock(get_points=AsyncMock(return_value=[]))
    return mock_bb, mock_brain, mock_arch


def _build_test_app():
    from src.main import app
    from src.routes import dex_proxy_router, knowledge_graph_router, shifts_router, timekeeper_router

    test_app = FastAPI()
    for rtr in (dex_proxy_router, timekeeper_router, shifts_router, knowledge_graph_router): test_app.include_router(rtr)
    for r in app.routes: test_app.routes.append(r)
    return app, test_app


def _request_kwargs(method: str, path: str) -> dict:
    _tk = {"name": "Daily Check", "schedule_type": "one_shot", "fire_at": time.time() + 3600, "instructions": "Check pipeline status across all monitored namespaces"}
    bodies: dict[tuple[str, str], dict] = {
        ("POST", "/queue/{event_id}/plan-step"): {"step_id": "s1", "status": "in_progress"}, ("POST", "/chat/"): {"message": "hello", "service": "general"},
        ("POST", "/feedback"): {"event_id": "evt-owned", "turn_number": 1, "rating": "positive"}, ("POST", "/api/observations/manage/report"): {"series_names": ["obs-1"], "context": ""},
        ("POST", "/api/observations/manage/bulk-delete"): {"names": ["obs-1"]}, ("PATCH", "/api/observations/manage/{name}"): {"new_name": "obs_2"},
        ("POST", "/api/cortex/proposals/dismiss"): {"timestamps": [1700000000.0]}, ("PATCH", "/api/notebook/{note_id}"): {"content": "updated"},
        ("POST", "/api/timekeeper"): _tk, ("PUT", "/api/timekeeper/{sched_id}"): _tk, ("POST", "/api/timekeeper/refine"): {"raw_intent": "check pipelines"},
        ("PATCH", "/queue/{event_id}/title"): {"title": "Renamed Event"}, ("POST", "/queue/{event_id}/decision"): {"option_id": "approve"},
        ("POST", "/queue/{event_id}/approve"): {}, ("POST", "/queue/{event_id}/reject"): {"reason": "no"}, ("POST", "/queue/{event_id}/close"): {"reason": "done"},
        ("POST", "/queue/{event_id}/enforce-casual"): {}, ("POST", "/queue/admin/correct-memory"): {"event_id": "evt-owned", "corrected_root_cause": "rc", "corrected_fix_action": "fix"},
        ("POST", "/queue/admin/lessons"): {"title": "t", "pattern": "p"}, ("POST", "/queue/admin/lessons/extract"): {"document": "doc text"},
        ("POST", "/queue/admin/lessons/apply"): {"lessons": [], "corrections": []}, ("POST", "/queue/admin/knowledge"): {"topic": "top", "fact": "fact", "scope": "convention", "source": "s"},
        ("PATCH", "/queue/admin/knowledge/{knowledge_id}"): {"fact": "updated"}, ("POST", "/queue/headhunter/items/{action}"): {"platform": "gitlab", "item_number": 1, "project_id": "123"},
        ("POST", "/api/iam/teams"): {"slug": "new-team", "name": "New Team", "description": "", "idp_groups": []}, ("PATCH", "/api/iam/teams/{slug}"): {"name": "Updated Team"},
        ("PUT", "/api/iam/teams/{slug}/members/{email}"): {"role": "member"}, ("POST", "/api/iam/bindings"): {"team_slug": "t1", "resource_type": "gitlab_repo", "resource_key": "org/repo"},
        ("PATCH", "/api/iam/bindings/{binding_id}"): {"team_slug": "t1"}, ("PATCH", "/api/iam/users/{email}/platform-admin"): {"is_platform_admin": True},
        ("POST", "/api/iam/join-requests"): {"team_slug": "t1", "requested_role": "member"}, ("POST", "/api/iam/join-requests/{request_id}/decision"): {"approve": True, "role": "member"},
        ("POST", "/api/iam/assistance-request"): {"message": "help"}, ("POST", "/api/iam/assistance-requests/{request_id}/resolve"): {"assigned_team_slug": "t1", "role": "member"},
        ("POST", "/api/admin/argocd-instances"): {"slug": "t1", "display_name": "Test ArgoCD", "server_url": "https://argocd.example.com", "secret_name": "argocd-creds"},
        ("PATCH", "/api/admin/argocd-instances/{slug}"): {"display_name": "Updated ArgoCD", "enabled": True},
    }
    b = bodies.get((method, path))
    return {"json": b} if b is not None else {}


def _concrete_path(path: str, *, event_id: str = "evt-owned") -> str:
    for k, v in (("{event_id}", event_id), ("{sched_id}", "sched-1"), ("{note_id}", "note-1"), ("{name}", "obs-1"), ("{date}", "2026-12-01"), ("{window}", "day"), ("{entity_id}", "ent-1"), ("{lesson_id}", "l-1"), ("{knowledge_id}", "k-1"), ("{platform}", "gitlab"), ("{action}", "dismiss"), ("{key}", "VMER-1"), ("{slug}", "t1"), ("{email}", "member@example.com"), ("{binding_id}", "b-1"), ("{request_id}", "jr-1"), ("{service_name:path}", "general"), ("{service_name}", "general")):
        path = path.replace(k, v)
    return path


class TestT9RouteInventoryAndEnforcementPerimeter:
    """Layer 1: T-9 — 100% route inventory (>=115 routes), off-mode 0-I/O, IAM_ENABLED=false, 404-first vs 403-first, PATCH /title."""

    def test_t9_route_walker_discovers_all_routes_and_supports_routes_fallback(self):
        from src.main import app
        from src.routes import dex_proxy_router, knowledge_graph_router, shifts_router, timekeeper_router

        cond = FastAPI()
        for rtr in (dex_proxy_router, timekeeper_router, shifts_router, knowledge_graph_router): cond.include_router(rtr)
        routes_main, modes_main = _walk_routes(app)
        routes_cond, _ = _walk_routes(cond)
        discovered = routes_main | routes_cond
        assert "effective_route_contexts" in modes_main and len(discovered) >= 115

        stub_sub = APIRouter()
        @stub_sub.get("/stub-sub")
        def _stub_sub(): return {}
        stub_discovered, stub_modes = _walk_routes(SimpleNamespace(routes=[SimpleNamespace(routes=stub_sub.routes)]))
        assert "routes" in stub_modes and ("GET", "/stub-sub") in stub_discovered

        classified = EXEMPT_ROUTES | ALWAYS_ONBOARDED_ROUTES | GATED_ROUTES
        assert not (EXEMPT_ROUTES & GATED_ROUTES) and not (EXEMPT_ROUTES & ALWAYS_ONBOARDED_ROUTES) and not (ALWAYS_ONBOARDED_ROUTES & GATED_ROUTES)
        assert not (discovered - classified), f"Unclassified routes: {sorted(discovered - classified)}"
        assert not (classified - discovered - {("GET", "/{path:path}")}), f"Missing routes: {sorted(classified - discovered - {('GET', '/{path:path}')})}"

    @pytest.mark.asyncio
    async def test_t9_off_mode_iam_disabled_and_enforced_mode_matrix(self, monkeypatch):
        from src import dependencies as deps
        from src.adapters import dashboard_ws
        from src.channels import slack_onboarding
        from src.channels.slack import SlackChannel
        from src.iam import authz_onboarding
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime
        from src.routes import chat as chat_routes
        from src.state import redis_client

        app, test_app = _build_test_app()
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="admin@example.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="member@example.com", display_name="Member", full_name="Member", is_platform_admin=False)
        await repo.create_team(slug="t1", name="Team 1", actor_email="admin@example.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr(redis_client, "_redis_client", redis)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        mock_bb, mock_brain, mock_arch = _build_seeded_mocks("member@example.com")
        mock_bb.redis = redis
        mock_pt = MagicMock(get_heat=AsyncMock(return_value={}), get_batches=AsyncMock(return_value=[]))
        orig_bb, orig_brain, orig_arch, orig_pt = deps._blackboard, deps._brain, deps._archivist, deps._pulse_tracker
        orig_app_overrides = dict(app.dependency_overrides)
        deps.set_blackboard(mock_bb); deps.set_brain(mock_brain); deps.set_archivist(mock_arch)
        monkeypatch.setattr(deps, "_pulse_tracker", mock_pt)
        from src.observers.argocd_models import ArgoCDInstanceConfig

        _stub_inst = ArgoCDInstanceConfig(
            slug="t1", display_name="Test ArgoCD", server_url="https://argocd.example.com", secret_name="argocd-creds",
        )
        mock_argocd_store = AsyncMock()
        mock_argocd_store.list_instances = AsyncMock(return_value=[_stub_inst])
        mock_argocd_store.get_instance = AsyncMock(return_value=_stub_inst)
        mock_argocd_store.create_instance = AsyncMock(return_value=_stub_inst)
        mock_argocd_store.update_instance = AsyncMock(return_value=_stub_inst)
        mock_argocd_store.delete_instance = AsyncMock(return_value=None)
        mock_argocd_store.record_test_audit = AsyncMock(return_value=None)
        mock_argocd_mgr = AsyncMock()
        mock_argocd_mgr.reload = AsyncMock(return_value=None)
        mock_argocd_mgr.test_instance = AsyncMock(return_value={
            "ok": True, "latency_ms": 1.0, "server_version": "v2.13.0",
            "app_count": 0, "auth_mode": "bearer", "error": None,
        })
        mock_argocd_mgr.get_runtime_statuses = MagicMock(return_value={})
        overrides = {
            deps.get_blackboard: lambda: mock_bb, deps.get_brain: lambda: mock_brain, deps.get_archivist: lambda: mock_arch,
            deps.get_redis: lambda: redis, deps.get_report_client: lambda: MagicMock(),
            deps.get_argocd_store: lambda: mock_argocd_store, deps.get_argocd_manager: lambda: mock_argocd_mgr,
        }
        for target in (app, test_app): target.dependency_overrides.update(overrides)
        monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
        monkeypatch.setattr(dashboard_ws, "spawn_event_namer_task", lambda *a, **kw: None)
        for k, v in (
            ("JIRA_URL", "https://jira.example.com"),
            ("JIRA_EMAIL", "bot@example.com"),
            ("JIRA_API_TOKEN", "test-token"),
            ("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "bot-acct-123"),
            ("HEADHUNTER_JIRA_LABEL", "darwin"),
        ):
            monkeypatch.setenv(k, v)

        async def _fake_jira_get(url, **_kw):
            r = MagicMock(is_success=True, status_code=200)
            if str(url).endswith("/transitions"):
                r.json.return_value = {"transitions": [{"id": "11", "name": "To Do"}]}
            else:
                r.json.return_value = {
                    "fields": {
                        "labels": ["darwin"],
                        "status": {"name": "Planning"},
                        "assignee": {"accountId": "bot-acct-123"},
                    }
                }
            return r

        fake_jira_ok = MagicMock(is_success=True, status_code=204)
        fake_jira_ok.json.side_effect = ValueError("No JSON content")
        fake_jira_client = AsyncMock()
        fake_jira_client.get = AsyncMock(side_effect=_fake_jira_get)
        fake_jira_client.post = AsyncMock(return_value=fake_jira_ok)
        fake_jira_client.put = AsyncMock(return_value=fake_jira_ok)
        fake_jira_client.__aenter__ = AsyncMock(return_value=fake_jira_client)
        fake_jira_client.__aexit__ = AsyncMock(return_value=False)
        monkeypatch.setattr("src.routes.jira.httpx.AsyncClient", lambda **_kw: fake_jira_client)
        _raise_report = lambda: (_ for _ in ()).throw(AssertionError("get_report_client called before auth"))

        try:
            monkeypatch.setenv("IAM_ENABLED", "false"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
            monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
            assert authz_onboarding.is_onboarding_enforced() is False

            with monkeypatch.context() as mp:
                spy_resolve = AsyncMock(side_effect=AssertionError("IAM_ENABLED=false off-mode must perform 0 IAM resolution I/O"))
                mp.setattr("src.iam.authz_identity.resolve_principal_from_user", spy_resolve)
                async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                    app.dependency_overrides[deps.get_report_client] = test_app.dependency_overrides[deps.get_report_client] = _raise_report
                    assert (await client.post("/api/observations/manage/report", json={"series_names": ["s1"]})).status_code == 401
                    app.dependency_overrides[deps.get_report_client] = test_app.dependency_overrides[deps.get_report_client] = lambda: MagicMock()

                    hdr_member = _jwt_auth(monkeypatch, "member@example.com", name="Member")
                    assert (await client.post("/api/observations/manage/report", headers=hdr_member, json={"series_names": ["s1"]})).status_code == 200
                    assert (await client.get("/shifts/current", headers=hdr_member)).status_code == 200
                    assert (await client.post("/chat/", headers=hdr_member, json={"message": "hi"})).status_code == 200
                    assert spy_resolve.await_count == 0

                    sc = SlackChannel.__new__(SlackChannel)
                    sc._app, sc._access_gate, sc._blackboard, sc._brain = MagicMock(), None, mock_bb, mock_brain
                    sc._user_email_cache, sc._maintainer_roles = {"U1": "member@example.com"}, (lambda _e: [])
                    assert await slack_onboarding.admit_slack_user(sc, AsyncMock(), "U1", "D1") is True and spy_resolve.await_count == 0

            monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
            assert authz_onboarding.is_onboarding_enforced() is False
            from src.iam import authz_identity
            resolve_calls_unenforced = 0
            orig_resolve = authz_identity.resolve_principal_from_user

            async def _counting_resolve(u):
                nonlocal resolve_calls_unenforced
                resolve_calls_unenforced += 1
                return await orig_resolve(u)

            with monkeypatch.context() as mp:
                mp.setattr(authz_identity, "resolve_principal_from_user", _counting_resolve)
                async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                    hdr_member = _jwt_auth(monkeypatch, "member@example.com", name="Member")
                    assert (await client.post("/api/observations/manage/report", headers=hdr_member, json={"series_names": ["s1"]})).status_code == 200 and (await client.get("/shifts/current", headers=hdr_member)).status_code == 200
                    assert (await client.get("/queue/waiting_approval", headers=hdr_member)).status_code == 200 and (await client.post("/api/cortex/proposals/dismiss", headers=hdr_member, json={"timestamps": [1.0]})).status_code == 403 and resolve_calls_unenforced >= 3
                    r_pref = await client.patch("/api/iam/me/preferences", headers=hdr_member, json={"default_view": "ops"})
                    assert r_pref.status_code == 403 and r_pref.json()["detail"] == "onboarding_required"

            monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
            assert authz_onboarding.is_onboarding_enforced() is True
            monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"})); monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))

            async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                hdr_member = _jwt_auth(monkeypatch, "member@example.com", name="Member")
                hdr_admin = _jwt_auth(monkeypatch, "admin@example.com", roles=["obs-admins", "approvers"], name="Admin")

                app.dependency_overrides[deps.get_report_client] = test_app.dependency_overrides[deps.get_report_client] = _raise_report
                r_rep_403 = await client.post("/api/observations/manage/report", headers=hdr_member, json={"series_names": ["s1"]})
                assert r_rep_403.status_code == 403 and r_rep_403.json()["detail"] == "onboarding_required"
                app.dependency_overrides[deps.get_report_client] = test_app.dependency_overrides[deps.get_report_client] = lambda: MagicMock()

                for method, path in (
                    ("GET", "/info"), ("GET", "/config"), ("GET", "/skills/version"), ("GET", "/events/{event_id}/document"), ("POST", "/events/{event_id}/tamper"),
                    ("GET", "/queue/{event_id}/turns"), ("GET", "/queue/{event_id}/approval"), ("POST", "/queue/{event_id}/plan-step"), ("GET", "/queue/active"), ("GET", "/queue/active/sidecar"),
                    ("GET", "/api/journal/"), ("GET", "/api/journal/{service_name}"), ("GET", "/topology/service/{service_name:path}"), ("GET", "/topology/mermaid"),
                    ("POST", "/telemetry/"), ("GET", "/auth/me"), ("GET", "/api/iam/me"), ("GET", "/api/iam/teams"), ("GET", "/api/iam/me/requests"), ("GET", "/api/iam/inbox/count"), ("GET", "/api/iam/health"),
                ):
                    r = await client.request(method, _concrete_path(path), headers=(hdr_admin if path in ("/api/iam/inbox/count", "/api/iam/health") else hdr_member), **_request_kwargs(method, path))
                    payload = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                    detail = payload.get("detail", "") if isinstance(payload, dict) else ""
                    assert r.status_code not in (422, 500) and not (r.status_code == 403 and detail == "onboarding_required"), f"{method} {path}: {r.status_code} {r.text}"
                teams_resp = await client.get("/api/iam/teams", headers=hdr_member)
                assert teams_resp.status_code == 200 and all(t["idp_groups"] == [] for t in teams_resp.json())

                for method, path in (("PATCH", "/queue/{event_id}/title"), ("POST", "/queue/{event_id}/approve"), ("POST", "/queue/{event_id}/reject"), ("POST", "/queue/{event_id}/decision"), ("POST", "/queue/{event_id}/close")):
                    assert (await client.request(method, _concrete_path(path, event_id="evt-missing"), headers=hdr_member, **_request_kwargs(method, path))).status_code == 404

                for method, path in (("POST", "/queue/{event_id}/enforce-casual"), ("POST", "/jira/missions/{key}/approve"), ("PUT", "/api/timekeeper/{sched_id}")):
                    r403 = await client.request(method, _concrete_path(path, event_id="evt-missing"), headers=hdr_member, **_request_kwargs(method, path))
                    assert r403.status_code == 403 and r403.json()["detail"] == "onboarding_required"
                # assert_onboarded runs strictly before invalid-{key} 400 and operator RBAC / breaker reset
                r_bad_key = await client.post("/jira/missions/invalid-key/approve", headers=hdr_member)
                assert r_bad_key.status_code == 403 and r_bad_key.json()["detail"] == "onboarding_required"
                r_jira_brk = await client.post("/queue/headhunter/breaker/jira/reset", headers=hdr_admin)
                assert r_jira_brk.status_code == 403 and r_jira_brk.json()["detail"] == "onboarding_required"
                r_nb_admin = await client.patch(_concrete_path("/api/notebook/{note_id}"), headers=hdr_admin, **_request_kwargs("PATCH", "/api/notebook/{note_id}"))
                assert r_nb_admin.status_code == 403 and r_nb_admin.json()["detail"] == "onboarding_required"

                for method, path in sorted(USER_GATED_ROUTES):
                    r = await client.request(method, _concrete_path(path), headers=hdr_member, **_request_kwargs(method, path))
                    assert r.status_code == 403 and r.json()["detail"] == "onboarding_required", f"{method} {path}: {r.status_code} {r.text}"
                    if path == "/queue/{event_id}/decision": assert r.json() == {"code": "onboarding_required", "detail": "onboarding_required"}

                for method, path in sorted(PRIVILEGE_GATED_ROUTES):
                    r = await client.request(method, _concrete_path(path), headers=hdr_admin, **_request_kwargs(method, path))
                    assert r.status_code == 403 and r.json()["detail"] == "onboarding_required", f"{method} {path}: {r.status_code} {r.text}"

                for hdr_u, dn in ((hdr_member, "Member One"), (hdr_admin, "Admin One")):
                    assert (await client.post("/api/iam/onboarding", headers=hdr_u, json={"display_name": dn, "ai_governance_ack": True})).status_code == 200

                assert (await client.get("/api/iam/me", headers=hdr_member)).status_code == 200
                assert (await client.patch("/api/iam/me/preferences", headers=hdr_member, json={"default_view": "workspace"})).status_code == 200
                assert (await client.post("/chat/", headers=hdr_member, json={"message": "hello"})).status_code == 200
                assert (await client.patch("/queue/evt-owned/title", headers=hdr_member, json={"title": "Renamed"})).status_code == 200
                assert (await client.post("/queue/evt-owned/close", headers=hdr_member, json={"reason": "done"})).status_code == 200

                for routes_set, hdr_u in ((USER_GATED_ROUTES, hdr_member), (PRIVILEGE_GATED_ROUTES, hdr_admin)):
                    for method, path in sorted(routes_set):
                        r = await client.request(method, _concrete_path(path), headers=hdr_u, **_request_kwargs(method, path))
                        payload = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                        detail = payload.get("detail", "") if isinstance(payload, dict) else ""
                        assert r.status_code not in (422, 500) and not (r.status_code == 403 and detail == "onboarding_required"), f"{method} {path}: {r.status_code} {r.text}"
        finally:
            test_app.dependency_overrides.clear(); app.dependency_overrides.clear(); app.dependency_overrides.update(orig_app_overrides)
            deps._blackboard, deps._brain, deps._archivist, deps._pulse_tracker = orig_bb, orig_brain, orig_arch, orig_pt
            await redis.aclose(); reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_m6_patch_queue_title_auth_closed_outage_and_admin(self, monkeypatch):
        from src import dependencies as deps
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime
        from src.main import app

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="manual")
        await repo.complete_onboarding(email="pa@example.com", data=OnboardingInput(display_name="PA", ai_governance_ack=True))
        await repo.upsert_jit_user(email="other@example.com", display_name="Other", full_name="Other")
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        mock_bb, mock_brain, _ = _build_seeded_mocks("owner@example.com")
        closed_ev = EventDocument(id="evt-closed", event_id="evt-closed", source="chat", service="blackboard", status=EventStatus.CLOSED, created_by_email="owner@example.com",
                                  event=EventInput(reason="Done", evidence=EventEvidence(display_text="Done", source_type="chat", domain="disorder", severity="info")))
        orig_get_ev = mock_bb.get_event
        async def _get_ev(eid): return closed_ev if eid == "evt-closed" else await orig_get_ev(eid)
        mock_bb.get_event = AsyncMock(side_effect=_get_ev)
        orig_app_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_blackboard], app.dependency_overrides[deps.get_brain] = (lambda: mock_bb), (lambda: mock_brain)
        monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset()); monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset()); monkeypatch.setenv("IAM_ENABLED", "true")

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
                assert (await client.patch("/queue/evt-owned/title", json={"title": "Anon"})).status_code == 401
                hdr_other = _jwt_auth(monkeypatch, "other@example.com", roles=[], name="Other")
                assert (await client.patch("/queue/evt-closed/title", headers=hdr_other, json={"title": "Closed"})).status_code == 404
                pool.is_healthy = False
                r_503 = await client.patch("/queue/evt-owned/title", headers=hdr_other, json={"title": "Outage"})
                assert r_503.status_code == 503 and r_503.json()["detail"] == "iam_unavailable"
                pool.is_healthy = True
                hdr_pa = _jwt_auth(monkeypatch, "pa@example.com", roles=[], name="PA")
                assert (await client.patch("/queue/evt-closed/title", headers=hdr_pa, json={"title": "Closed"})).status_code == 409
                for enf in ("false", "true"):
                    monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", enf)
                    r_ok = await client.patch("/queue/evt-owned/title", headers=hdr_pa, json={"title": f"PA-{enf}"})
                    assert r_ok.status_code == 200 and r_ok.json()["title"] == f"PA-{enf}"
        finally:
            app.dependency_overrides.clear(); app.dependency_overrides.update(orig_app_overrides); await redis.aclose(); reset_iam_runtime()


class TestT10ChatAnonymousAuth:
    """Layer 1: T-10 — POST /chat/ anonymous 401 on event_id=None and missing ID, 403 on owned event."""

    @pytest.mark.asyncio
    async def test_t10_chat_anonymous_returns_401_on_new_or_missing_and_403_on_owned(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app
        from src.routes import chat as chat_routes

        mock_bb, mock_brain, _ = _build_seeded_mocks("owner@example.com")
        orig_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[deps.get_blackboard], app.dependency_overrides[deps.get_brain] = (lambda: mock_bb), (lambda: mock_brain)
        monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
        monkeypatch.setattr(auth, "DEX_ENABLED", True); monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                assert (await client.post("/chat/", json={"message": "hello"})).status_code == 401
                assert (await client.post("/chat/", json={"message": "hello", "event_id": "evt-nonexistent"})).status_code == 401
                assert (await client.post("/chat/", json={"message": "hijack", "event_id": "evt-owned"})).status_code == 403
        finally:
            app.dependency_overrides.clear(); app.dependency_overrides.update(orig_overrides)


class TestT11Pg16OutageBreakGlassVsFailClosedIntake:
    """Layer 1: T-11 — 0 spurious 403 onboarding_required, 503 on intake/non-break-glass, 200 on Web/WS/Slack break-glass."""

    @pytest.mark.asyncio
    async def test_t11_outage_fail_closed_intake_vs_break_glass(self, monkeypatch, caplog):
        from src import dependencies as deps
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.channels import slack_onboarding
        from src.channels.slack import SlackChannel
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime
        from src.routes import chat as chat_routes

        app, test_app = _build_test_app()
        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"})); monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=False, health_snapshot=lambda: {"healthy": False})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        mock_bb, mock_brain, mock_arch = _build_seeded_mocks("regular@example.com")
        mock_pt = MagicMock(get_heat=AsyncMock(return_value={}), get_batches=AsyncMock(return_value=[]))
        orig_bb, orig_brain, orig_arch, orig_pt = deps._blackboard, deps._brain, deps._archivist, deps._pulse_tracker
        orig_app_overrides = dict(app.dependency_overrides)
        deps.set_blackboard(mock_bb); deps.set_brain(mock_brain); deps.set_archivist(mock_arch)
        monkeypatch.setattr(deps, "_pulse_tracker", mock_pt)
        overrides = {deps.get_blackboard: lambda: mock_bb, deps.get_brain: lambda: mock_brain, deps.get_archivist: lambda: mock_arch, deps.get_redis: lambda: redis, deps.get_report_client: lambda: MagicMock()}
        for target in (app, test_app): target.dependency_overrides.update(overrides)
        monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)

        try:
            async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                hdr_reg = _jwt_auth(monkeypatch, "regular@example.com", roles=[], name="Regular")
                for m, p, kw in (("POST", "/api/observations/manage/report", {"json": {"series_names": ["s1"]}}), ("POST", "/chat/", {"json": {"message": "hi"}}), ("POST", "/api/timekeeper", {"json": _request_kwargs("POST", "/api/timekeeper")["json"]})):
                    r = await client.request(m, p, headers=hdr_reg, **kw)
                    assert r.status_code == 503 and r.json()["detail"] == "iam_unavailable"
                r_dec_reg = await client.post("/queue/evt-owned/decision", headers=hdr_reg, json={"option_id": "approve"})
                assert r_dec_reg.status_code == 503 and r_dec_reg.json() == {"code": "iam_unavailable", "detail": "iam_unavailable"}
                for d7_path in ("/shifts/current", "/api/knowledge-graph/stats", "/api/notebook", "/api/observations", "/api/observations/manage/export", "/api/cognitive-graph", "/api/cortex/activity", "/api/cortex/status", "/topology/", "/topology/services"):
                    r_d7 = await client.get(d7_path, headers=hdr_reg); assert r_d7.status_code == 200, f"D7 degraded read failed on {d7_path}: {r_d7.status_code} {r_d7.text}"
                for tenant_path in ("/queue/waiting_approval", "/reports/list", "/topology/graph"):
                    r_ten = await client.get(tenant_path, headers=hdr_reg); assert r_ten.status_code == 503 and r_ten.json()["detail"] == "iam_unavailable", f"Expected 503 iam_unavailable on {tenant_path}, got {r_ten.status_code}"

                hdr_ops = _jwt_auth(monkeypatch, "ops@example.com", roles=["obs-admins", "approvers"], name="Ops")
                assert (await client.post("/chat/", headers=hdr_ops, json={"message": "hi"})).status_code == 503
                for tenant_path in ("/queue/waiting_approval", "/reports/list", "/topology/graph"):
                    r_bg = await client.get(tenant_path, headers=hdr_ops); assert r_bg.status_code == 200, f"OBS_ADMIN_GROUPS break-glass failed on {tenant_path}: {r_bg.status_code}"
                for m, p, body in (("POST", "/api/observations/manage/report", {"series_names": ["s1"]}), ("POST", "/feedback", _request_kwargs("POST", "/feedback")["json"]), ("DELETE", "/api/observations/manage/obs-1", None), ("POST", "/queue/admin/rebuild-deep-memory", None), ("POST", "/api/iam/users/regular@example.com/bust-cache", None), ("PATCH", "/queue/evt-owned/title", {"title": "Emergency Title"}), ("POST", "/queue/evt-owned/approve", {}), ("POST", "/queue/evt-owned/decision", {"option_id": "approve"}), ("POST", "/queue/evt-owned/close", {"reason": "done"})):
                    assert (await client.request(m, p, headers=hdr_ops, json=body)).status_code == 200
                with caplog.at_level(logging.INFO): await client.post("/queue/headhunter/poll", headers=hdr_ops)
                assert "[Audit] Allowed Headhunter operator" in caplog.text

            ws_adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
            ws_app = FastAPI(); ws_app.websocket("/ws")(ws_adapter.websocket_handler)
            _jwt_auth(monkeypatch, "ops@example.com", roles=["obs-admins", "approvers"], name="Ops")
            with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws:
                _ = ws.receive_json(); ws.send_json({"type": "emergency_stop"}); assert ws.receive_json()["type"] == "emergency_stop_ack"

            sc = SlackChannel.__new__(SlackChannel)
            sc._app, sc._blackboard, sc._brain = MagicMock(), mock_bb, mock_brain
            sc._access_gate = MagicMock(check=MagicMock(return_value=True))
            sc._user_email_cache, sc._user_name_cache = {"U_M": "maint@example.com"}, {"U_M": ("Maintainer", time.time())}
            sc._maintainer_roles = lambda email: ["obs-admins"] if email == "maint@example.com" else []
            sc._dm_context, sc._quiet_events, sc._thinking_msg = {}, set(), {}
            mock_slack_client = AsyncMock()
            assert await slack_onboarding.admit_slack_user(sc, mock_slack_client, "U_M", "D_M") is False
            assert ":warning:" in str(mock_slack_client.chat_postMessage.await_args_list[-1])
            assert await sc._authorize_plan_decision(mock_slack_client, event_id="evt-global", user="U_M", channel="D_M", thread_ts="1.1", verb="approve") is not None
            assert await sc._authorize_plan_decision(mock_slack_client, event_id="evt-owned", user="U_M", channel="D_M", thread_ts="1.1", verb="approve") is None
        finally:
            test_app.dependency_overrides.clear(); app.dependency_overrides.clear(); app.dependency_overrides.update(orig_app_overrides)
            deps._blackboard, deps._brain, deps._archivist, deps._pulse_tracker = orig_bb, orig_brain, orig_arch, orig_pt
            await redis.aclose(); reset_iam_runtime()


class TestT12DashboardWSAdapterOnboarding:
    """Layer 1: T-12 — 0 broadcast I/O, _unonboarded_clients lifecycle, 5 work frames, promotion, degraded recovery."""

    @pytest.mark.asyncio
    async def test_t12_ws_off_mode_zero_io_and_enforced_unonboarded_lifecycle(self, monkeypatch):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        mock_bb, mock_brain, _ = _build_seeded_mocks("wsuser@example.com")
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="wsuser@example.com", display_name="WS", full_name="WS")
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True)
        cache = RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0)
        set_iam_runtime(pool=pool, repo=repo, cache=cache)

        try:
            monkeypatch.setenv("IAM_ENABLED", "false"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
            _jwt_auth(monkeypatch, "wsuser@example.com", name="WS")
            spy_resolver = AsyncMock(side_effect=AssertionError("IAM_ENABLED=false WS connect must perform 0 IAM resolution I/O"))
            adapter_off = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
            adapter_off.set_iam_resolver(spy_resolver)
            app_off = FastAPI(); app_off.websocket("/ws")(adapter_off.websocket_handler)
            with TestClient(app_off).websocket_connect("/ws?token=test-jwt") as ws:
                assert ws.receive_json()["type"] == "kargo_stages_update"
            assert spy_resolver.await_count == 0

            monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
            unenforced_calls = 0
            async def _counting_unenforced(u): nonlocal unenforced_calls; unenforced_calls += 1; return await cache.resolve(u)
            adapter_unenforced = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True); adapter_unenforced.set_iam_resolver(_counting_unenforced)
            app_unenforced = FastAPI(); app_unenforced.websocket("/ws")(adapter_unenforced.websocket_handler)
            with TestClient(app_unenforced).websocket_connect("/ws?token=test-jwt") as ws:
                assert ws.receive_json()["type"] == "kargo_stages_update" and len(adapter_unenforced._unonboarded_clients) == 0
            assert unenforced_calls >= 1

            monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
            resolve_calls = 0
            async def _counting_resolver(u):
                nonlocal resolve_calls; resolve_calls += 1; return await cache.resolve(u)

            adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
            adapter.set_iam_resolver(_counting_resolver)
            adapter.set_kargo_observer(MagicMock(get_failed_stages=lambda: [{"project": "p1", "stage": "s1"}]))
            ws_app = FastAPI(); ws_app.websocket("/ws")(adapter.websocket_handler)

            with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws:
                assert len(adapter._unonboarded_clients) == 1
                calls_before_bcast = resolve_calls
                await adapter({"type": "turn", "event_id": "evt-owned", "turn": {"turn": 1}})
                assert resolve_calls == calls_before_bcast

                mock_bb.get_event.reset_mock()
                for frame in ({"type": "chat", "message": "hi"}, {"type": "user_message", "event_id": "evt-unseeded", "message": "hi"}, {"type": "approve", "event_id": "evt-unseeded"}, {"type": "approval_decision", "event_id": "evt-unseeded", "option_id": "opt-1"}, {"type": "create_kargo_event", "project": "p1", "stage": "s1"}):
                    before = resolve_calls
                    ws.send_json(frame)
                    err = ws.receive_json()
                    assert err["type"] == "error" and err["kind"] == "onboarding_required" and resolve_calls == before + 1
                assert mock_bb.get_event.await_count == 0

                _jwt_auth(monkeypatch, "wsuser@example.com", roles=["obs-admins", "approvers"], name="WS")
                monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"})); monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))
                with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws_admin:
                    assert len(adapter._unonboarded_clients) == 2
                    ws_admin.send_json({"type": "emergency_stop"}); assert ws_admin.receive_json()["type"] == "emergency_stop_ack"
                    await repo.complete_onboarding(email="wsuser@example.com", data=OnboardingInput(display_name="WS User", ai_governance_ack=True))
                    await cache.invalidate_user("wsuser@example.com")
                    ws.send_json({"type": "chat", "message": "after onboarding"})
                    types = {ws.receive_json()["type"], ws.receive_json()["type"]}
                    assert "kargo_stages_update" in types and ("event_created" in types or "turn" in types) and len(adapter._unonboarded_clients) == 1

                    pool.is_healthy = False
                    ws_admin.send_json({"type": "approval_decision", "event_id": "evt-owned", "option_id": "approve"})
                    assert ws_admin.receive_json()["type"] == "turn" and len(adapter._unonboarded_clients) == 1

            assert len(adapter._clients) == 0 and len(adapter._unonboarded_clients) == 0

            pool.is_healthy = False; monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
            _jwt_auth(monkeypatch, "wsdeg@example.com", roles=[], name="Deg")
            with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws_deg:
                _ = ws_deg.receive_json(); ws_deg.send_json({"type": "chat", "message": "fail closed"})
                err_deg = ws_deg.receive_json()
                assert err_deg["type"] == "error" and err_deg["kind"] == "iam_unavailable"
        finally:
            await redis.aclose(); reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_m1_m5_ws_degraded_connect_recovery_demotion_and_reverify(self, monkeypatch):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true"); monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        mock_bb, mock_brain, _ = _build_seeded_mocks("wsonb@example.com")
        repo = InMemoryIAMRepository()
        for em in ("wsdeg@example.com", "wsonb@example.com", "wserr@example.com"):
            await repo.upsert_jit_user(email=em, display_name=em, full_name=em)
        await repo.complete_onboarding(email="wsonb@example.com", data=OnboardingInput(display_name="Onb", ai_governance_ack=True))

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=False)
        cache = RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0)
        set_iam_runtime(pool=pool, repo=repo, cache=cache)

        resolve_calls, fail_resolve = 0, False
        async def _counting_resolver(u):
            nonlocal resolve_calls; resolve_calls += 1; return await cache.resolve(u)

        adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
        adapter.set_iam_resolver(_counting_resolver)
        orig_resolve_live = adapter._resolve_live_user
        async def _guarded_resolve_live(u):
            if fail_resolve and getattr(u, "email", "") == "wserr@example.com": raise RuntimeError("boom")
            return await orig_resolve_live(u)
        monkeypatch.setattr(adapter, "_resolve_live_user", _guarded_resolve_live)

        def _make_ws(email: str):
            tok = _jwt_auth(monkeypatch, email, roles=[], name=email.split("@")[0])["Authorization"].split(" ", 1)[1]
            ws, q = AsyncMock(), asyncio.Queue()
            ws.headers, ws.query_params = {}, {"token": tok}
            async def _recv():
                v = await q.get()
                if isinstance(v, BaseException): raise v
                return v
            ws.receive_json = _recv
            return ws, q

        try:
            ws_deg, q_deg = _make_ws("wsdeg@example.com"); ws_onb, q_onb = _make_ws("wsonb@example.com"); ws_err, q_err = _make_ws("wserr@example.com")
            tasks = [asyncio.create_task(adapter.websocket_handler(w)) for w in (ws_deg, ws_onb, ws_err)]
            for _ in range(50):
                if len(adapter._degraded_clients) == 3: break
                await asyncio.sleep(0.01)

            assert {ws_deg, ws_onb, ws_err}.issubset(set(adapter._degraded_clients)) and not (adapter._unonboarded_clients & {ws_deg, ws_onb, ws_err})
            assert any(c.args[0].get("type") == "kargo_stages_update" for c in ws_deg.send_json.await_args_list)

            await adapter({"type": "turn", "event_id": "evt-global", "turn": {"turn": 1}})
            assert ws_deg.send_text.await_count == 1 and ws_onb.send_text.await_count == 1
            await adapter({"type": "turn", "event_id": "evt-uncached", "turn": {"turn": 1}})
            assert ws_deg.send_text.await_count == 1 and ws_onb.send_text.await_count == 1

            pool.is_healthy, fail_resolve = True, True
            for w in (ws_deg, ws_onb, ws_err): w.send_text.reset_mock()
            before = resolve_calls
            await adapter({"type": "turn", "event_id": "evt-global", "turn": {"turn": 2}})
            assert resolve_calls == before and len(adapter._degraded_clients) == 0 and {ws_deg, ws_onb, ws_err}.issubset(adapter._unonboarded_clients)
            assert ws_deg.send_text.await_count == 0 and ws_onb.send_text.await_count == 0

            if adapter._bg_tasks: await asyncio.gather(*list(adapter._bg_tasks))
            assert ws_deg in adapter._unonboarded_clients and ws_err in adapter._unonboarded_clients and ws_onb not in adapter._unonboarded_clients

            await adapter({"type": "turn", "event_id": "evt-global", "turn": {"turn": 3}})
            assert ws_deg.send_text.await_count == 0 and ws_err.send_text.await_count == 0 and ws_onb.send_text.await_count == 1

            for q in (q_deg, q_onb, q_err): q.put_nowait(WebSocketDisconnect())
            await asyncio.gather(*tasks)
        finally:
            await redis.aclose(); reset_iam_runtime()
