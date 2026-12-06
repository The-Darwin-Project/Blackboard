# BlackBoard/tests/test_iam_onboarding_enforcement.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Section 5.3.4 route inventory (T-9), POST /chat/ 401/403 (T-10), PG16 outage break-glass vs fail-closed intake (T-11), and 0-broadcast-I/O DashboardWSAdapter (T-12).
# 2. [Pattern]: Duck-types FastAPI 0.162.0 effective_route_contexts() with .routes fallback + Mount-skipping + HEAD-filtering; overrides DI AND module singletons in try...finally.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for IAM_ENFORCE_ONBOARDING REST/WS/Slack enforcement perimeter (T-9..T-12)."""
from __future__ import annotations

import logging
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.routing import Mount
from starlette.testclient import TestClient

from src import auth
from src.models import EventDocument, EventEvidence, EventInput, EventStatus

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


# =============================================================================
# Section 5.3.4 Canonical Route Classification Table
# =============================================================================

EXEMPT_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/health"), ("GET", "/info"), ("GET", "/config"), ("GET", "/skills/version"),
    ("GET", "/dex/{path:path}"), ("POST", "/dex/{path:path}"), ("OPTIONS", "/dex/{path:path}"),
    ("WS", "/ws"), ("GET", "/{path:path}"),
    ("GET", "/docs"), ("GET", "/docs/oauth2-redirect"), ("GET", "/openapi.json"), ("GET", "/redoc"), ("GET", "/reports"), ("GET", "/reports/"),
    # 12 M2M Sidecar / Automated / BFF Routes
    ("GET", "/events/{event_id}/document"), ("POST", "/events/{event_id}/tamper"),
    ("GET", "/queue/{event_id}/turns"), ("GET", "/queue/{event_id}/approval"), ("POST", "/queue/{event_id}/plan-step"), ("GET", "/queue/active"),
    ("GET", "/api/journal/"), ("GET", "/api/journal/{service_name}"),
    ("GET", "/topology/service/{service_name}"), ("GET", "/topology/mermaid"), ("WS", "/agent/ws"), ("POST", "/telemetry/"),
    # 7 IAM Bootstrap, Wizard & Admin-Probe Routes
    ("GET", "/auth/me"), ("GET", "/api/iam/me"), ("GET", "/api/iam/teams"), ("GET", "/api/iam/me/requests"),
    ("POST", "/api/iam/onboarding"), ("GET", "/api/iam/inbox/count"), ("GET", "/api/iam/health"),
    # PR 3-Deferred Unauthenticated Ops GETs
    ("GET", "/api/agents"), ("GET", "/api/cognitive-graph"), ("GET", "/api/pulses"),
    ("GET", "/api/cortex/activity"), ("GET", "/api/cortex/status"), ("GET", "/api/cortex/shadow"),
    ("GET", "/api/cortex/shadow/{event_id}"), ("GET", "/api/cortex/handoff-reports"), ("GET", "/api/cortex/proposals"),
    ("GET", "/api/kargo/stages"), ("GET", "/api/notebook"), ("GET", "/api/observations"),
    ("GET", "/api/observations/manage/export"), ("GET", "/api/queue/{event_id}/observations"),
    ("GET", "/events/"), ("GET", "/flow"), ("GET", "/flow/history"), ("GET", "/flow/{event_id}"),
    ("GET", "/incidents/list"), ("GET", "/jira/missions"), ("GET", "/queue/waiting_approval"),
    ("GET", "/queue/closed/list"), ("GET", "/queue/aligner/pending"), ("GET", "/queue/jenkins/pending"),
    ("GET", "/queue/headhunter/pending"), ("GET", "/queue/headhunter/status"), ("GET", "/queue/{event_id}"),
    ("GET", "/queue/{event_id}/report"), ("GET", "/reports/list"), ("GET", "/reports/search"),
    ("GET", "/reports/{event_id}"), ("GET", "/telemetry/llm"), ("GET", "/topology/"),
    ("GET", "/topology/services"), ("GET", "/topology/graph"),
})

ALWAYS_ONBOARDED_ROUTES: frozenset[tuple[str, str]] = frozenset({("PATCH", "/api/iam/me/preferences")})

PRIVILEGE_GATED_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("GET", "/api/iam/audit"), ("POST", "/api/iam/teams"), ("PATCH", "/api/iam/teams/{slug}"), ("DELETE", "/api/iam/teams/{slug}"),
    ("POST", "/api/iam/bindings"), ("PATCH", "/api/iam/bindings/{binding_id}"), ("DELETE", "/api/iam/bindings/{binding_id}"),
    ("GET", "/api/iam/users"), ("PATCH", "/api/iam/users/{email}/platform-admin"), ("POST", "/api/iam/assistance-requests/{request_id}/resolve"),
    ("GET", "/api/iam/inbox"), ("POST", "/api/iam/join-requests/{request_id}/decision"),
    ("GET", "/api/iam/teams/{slug}/members"), ("PUT", "/api/iam/teams/{slug}/members/{email}"), ("DELETE", "/api/iam/teams/{slug}/members/{email}"),
    ("POST", "/api/iam/users/{email}/bust-cache"),
    ("POST", "/queue/admin/rebuild-deep-memory"), ("POST", "/queue/admin/correct-memory"), ("POST", "/queue/admin/lessons"),
    ("PATCH", "/queue/admin/lessons/{lesson_id}/demote"), ("PATCH", "/queue/admin/lessons/{lesson_id}/verify"), ("DELETE", "/queue/admin/lessons/{lesson_id}"),
    ("POST", "/queue/admin/lessons/extract"), ("POST", "/queue/admin/lessons/apply"), ("POST", "/queue/admin/knowledge"),
    ("DELETE", "/queue/admin/knowledge/{knowledge_id}"), ("PATCH", "/queue/admin/knowledge/{knowledge_id}"),
    ("DELETE", "/api/observations/manage/{name}"), ("PATCH", "/api/observations/manage/{name}"), ("POST", "/api/observations/manage/bulk-delete"),
    ("POST", "/queue/headhunter/poll"), ("POST", "/queue/headhunter/breaker/{platform}/reset"), ("POST", "/queue/headhunter/items/{action}"),
})

USER_GATED_ROUTES: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/api/timekeeper"), ("PUT", "/api/timekeeper/{sched_id}"), ("DELETE", "/api/timekeeper/{sched_id}"),
    ("PATCH", "/api/timekeeper/{sched_id}/toggle"), ("POST", "/api/timekeeper/refine"),
    ("PATCH", "/api/notebook/{note_id}"), ("DELETE", "/api/notebook/{note_id}"),
    ("POST", "/api/cortex/proposals/dismiss"), ("POST", "/queue/{event_id}/enforce-casual"),
    ("GET", "/shifts/current"), ("GET", "/shifts/list"), ("GET", "/shifts/{date}/{window}"),
    ("GET", "/api/timekeeper"), ("GET", "/api/timekeeper/{sched_id}"),
    ("GET", "/api/knowledge-graph/services"), ("GET", "/api/knowledge-graph/services/{entity_id}"), ("GET", "/api/knowledge-graph/stats"),
    ("GET", "/queue/admin/memories"), ("GET", "/queue/admin/memories/{event_id}"),
    ("GET", "/queue/admin/lessons"), ("GET", "/queue/admin/lessons/{lesson_id}"),
    ("GET", "/queue/admin/knowledge"), ("GET", "/queue/admin/knowledge/{knowledge_id}"),
    ("POST", "/api/observations/manage/report"), ("POST", "/feedback"),
    ("POST", "/jira/missions/{key}/approve"), ("POST", "/jira/missions/{key}/reanalyze"),
    ("POST", "/jira/missions/{key}/dismiss"), ("POST", "/jira/missions/{key}/retry"),
    ("POST", "/api/iam/join-requests"), ("POST", "/api/iam/assistance-request"), ("GET", "/api/iam/bindings"),
    ("PATCH", "/queue/{event_id}/title"), ("POST", "/queue/{event_id}/approve"),
    ("POST", "/queue/{event_id}/reject"), ("POST", "/queue/{event_id}/decision"), ("POST", "/queue/{event_id}/close"),
    ("POST", "/chat/"),
})

GATED_ROUTES = PRIVILEGE_GATED_ROUTES | USER_GATED_ROUTES


def _walk_routes(target) -> tuple[set[tuple[str, str]], set[str]]:
    """Duck-typed FastAPI 0.162.0 route walker supporting effective_route_contexts() and .routes fallback."""
    discovered: set[tuple[str, str]] = set()
    modes: set[str] = set()
    routes = getattr(target, "routes", target)
    for r in routes:
        if isinstance(r, Mount):
            continue
        if hasattr(r, "effective_route_contexts"):
            modes.add("effective_route_contexts")
            for ctx in r.effective_route_contexts():
                methods = getattr(ctx, "methods", None)
                if methods:
                    filtered = [m for m in sorted(methods) if not (m == "HEAD" and "GET" in methods)]
                    for m in filtered:
                        discovered.add((m, ctx.path))
                else:
                    discovered.add(("WS", ctx.path))
        elif hasattr(r, "routes"):
            modes.add("routes")
            sub_routes, sub_modes = _walk_routes(r.routes)
            discovered |= sub_routes
            modes |= sub_modes
        else:
            methods = getattr(r, "methods", None)
            if methods:
                filtered = [m for m in sorted(methods) if not (m == "HEAD" and "GET" in methods)]
                for m in filtered:
                    discovered.add((m, r.path))
            else:
                discovered.add(("WS", r.path))
    return discovered, modes


def _jwt_auth(monkeypatch, email: str, *, roles: list[str] | None = None, name: str = "User") -> dict[str, str]:
    claims = {
        "sub": email,
        "email": email,
        "name": name,
        "preferred_username": name.lower(),
        "groups": roles or [],
        "exp": time.time() + 3600,
    }
    registry = getattr(monkeypatch, "_darwin_jwt_reg", None)
    if registry is None:
        registry = {}
        setattr(monkeypatch, "_darwin_jwt_reg", registry)
    tok = f"test-jwt-{len(registry)}"
    registry[tok] = dict(claims)
    registry["test-jwt"] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(registry[t]))
    return {"Authorization": f"Bearer {tok}"}


def _build_seeded_mocks(owner_email: str = "member@redhat.com"):
    from src.models import ConversationTurn

    owned_event = EventDocument(
        id="evt-owned",
        event_id="evt-owned",
        source="chat",
        service="blackboard",
        status=EventStatus.WAITING_APPROVAL,
        created_by_email=owner_email,
        event=EventInput(
            reason="Owned test event",
            evidence=EventEvidence(display_text="Owned", source_type="chat", domain="disorder", severity="info"),
        ),
        conversation=[ConversationTurn(turn=1, actor="brain", action="request_approval", thoughts="Plan ready", pendingApproval=True, approval_id="ap-1")],
    )

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(side_effect=lambda eid: owned_event if eid == "evt-owned" else None)
    mock_bb.resolve_approval_decision = AsyncMock(return_value=SimpleNamespace(code="ok", request_turn=owned_event.conversation[0], user_turn=owned_event.conversation[0]))
    mock_bb.create_event = AsyncMock(return_value="evt-new")
    mock_bb.update_note = AsyncMock(return_value=True)
    mock_bb.delete_note = AsyncMock(return_value=True)
    mock_bb.dismiss_proposals = AsyncMock(return_value=1)
    mock_bb.count_user_schedules = AsyncMock(return_value=0)
    mock_bb.delete_observation = AsyncMock(return_value=True)
    mock_bb.list_observations = AsyncMock(return_value={"observations": []})
    for m, val in (("list_schedules", []), ("get_active_events", []), ("get_waiting_approval", []), ("get_closed_events", []), ("get_all_closed_event_ids", []), ("get_recent_journal_entries", []), ("get_journal", [])):
        setattr(mock_bb, m, AsyncMock(return_value=val))
    for m, val in (("get_schedule", None), ("get_service", None)):
        setattr(mock_bb, m, AsyncMock(return_value=val))
    mock_bb.get_active_events_with_status = AsyncMock(return_value={})
    mock_bb.generate_mermaid = AsyncMock(return_value="graph TD")

    mock_brain = MagicMock()
    for m in ("broadcast", "cancel_active_task", "resume_if_parked", "complete_approval_resume", "append_and_broadcast"):
        setattr(mock_brain, m, AsyncMock())
    mock_brain.enforce_domain_override = AsyncMock(return_value="casual")
    mock_brain.emergency_stop = AsyncMock(return_value=0)
    mock_brain.next_turn_number = AsyncMock(return_value=2)
    mock_brain.create_kargo_event = AsyncMock(return_value={"status": "created", "event_id": "evt-kargo"})
    mock_brain.agents = {}

    mock_arch = AsyncMock()
    for m in ("scroll_memories", "scroll_lessons", "scroll_knowledge"):
        setattr(mock_arch, m, AsyncMock(return_value={"items": [], "next_cursor": None}))
    for m in ("get_memory", "get_lesson", "get_knowledge"):
        setattr(mock_arch, m, AsyncMock(return_value=None))
    for m in ("correct_memory", "delete_lesson", "delete_knowledge", "update_knowledge", "store_feedback", "_ensure_initialized"):
        setattr(mock_arch, m, AsyncMock(return_value=True))
    mock_arch.store_lesson = AsyncMock(return_value="l-1")
    mock_arch.verify_lesson = AsyncMock(return_value={"verified": True})
    mock_arch.demote_lesson = AsyncMock(return_value={"demoted": True})
    mock_arch.extract_lessons = AsyncMock(return_value={"lessons": []})
    mock_arch.store_knowledge = AsyncMock(return_value="k-1")
    mock_arch._vector_store = MagicMock(get_points=AsyncMock(return_value=[]))

    return mock_bb, mock_brain, mock_arch


def _request_kwargs(method: str, path: str) -> dict:
    _tk = {"name": "Daily Check", "schedule_type": "one_shot", "fire_at": time.time() + 3600, "instructions": "Check pipeline status across all monitored namespaces"}
    bodies: dict[tuple[str, str], dict] = {
        ("POST", "/queue/{event_id}/plan-step"): {"step_id": "s1", "status": "in_progress"},
        ("POST", "/chat/"): {"message": "hello", "service": "general"},
        ("POST", "/feedback"): {"event_id": "evt-owned", "turn_number": 1, "rating": "positive"},
        ("POST", "/api/observations/manage/report"): {"series_names": ["obs-1"], "context": ""},
        ("POST", "/api/observations/manage/bulk-delete"): {"names": ["obs-1"]},
        ("PATCH", "/api/observations/manage/{name}"): {"new_name": "obs_2"},
        ("POST", "/api/cortex/proposals/dismiss"): {"timestamps": [1700000000.0]},
        ("PATCH", "/api/notebook/{note_id}"): {"content": "updated"},
        ("POST", "/api/timekeeper"): _tk,
        ("PUT", "/api/timekeeper/{sched_id}"): _tk,
        ("POST", "/api/timekeeper/refine"): {"raw_intent": "check pipelines"},
        ("PATCH", "/queue/{event_id}/title"): {"title": "Renamed Event"},
        ("POST", "/queue/{event_id}/decision"): {"option_id": "approve"},
        ("POST", "/queue/{event_id}/approve"): {},
        ("POST", "/queue/{event_id}/reject"): {"reason": "no"},
        ("POST", "/queue/{event_id}/close"): {"reason": "done"},
        ("POST", "/queue/{event_id}/enforce-casual"): {},
        ("POST", "/queue/admin/correct-memory"): {"event_id": "evt-owned", "corrected_root_cause": "rc", "corrected_fix_action": "fix"},
        ("POST", "/queue/admin/lessons"): {"title": "t", "pattern": "p"},
        ("POST", "/queue/admin/lessons/extract"): {"document": "doc text"},
        ("POST", "/queue/admin/lessons/apply"): {"lessons": [], "corrections": []},
        ("POST", "/queue/admin/knowledge"): {"topic": "top", "fact": "fact", "scope": "convention", "source": "s"},
        ("PATCH", "/queue/admin/knowledge/{knowledge_id}"): {"fact": "updated"},
        ("POST", "/queue/headhunter/items/{action}"): {"platform": "gitlab", "item_number": 1, "project_id": "123"},
        ("POST", "/api/iam/teams"): {"slug": "new-team", "name": "New Team", "description": "", "idp_groups": []},
        ("PATCH", "/api/iam/teams/{slug}"): {"name": "Updated Team"},
        ("PUT", "/api/iam/teams/{slug}/members/{email}"): {"role": "member"},
        ("POST", "/api/iam/bindings"): {"team_slug": "t1", "resource_type": "gitlab_repo", "resource_key": "org/repo"},
        ("PATCH", "/api/iam/bindings/{binding_id}"): {"team_slug": "t1"},
        ("PATCH", "/api/iam/users/{email}/platform-admin"): {"is_platform_admin": True},
        ("POST", "/api/iam/join-requests"): {"team_slug": "t1", "requested_role": "member"},
        ("POST", "/api/iam/join-requests/{request_id}/decision"): {"approve": True, "role": "member"},
        ("POST", "/api/iam/assistance-request"): {"message": "help"},
        ("POST", "/api/iam/assistance-requests/{request_id}/resolve"): {"assigned_team_slug": "t1", "role": "member"},
    }
    b = bodies.get((method, path))
    return {"json": b} if b is not None else {}


def _concrete_path(path: str, *, event_id: str = "evt-owned") -> str:
    for k, v in (
        ("{event_id}", event_id), ("{sched_id}", "sched-1"), ("{note_id}", "note-1"), ("{name}", "obs-1"),
        ("{date}", "2026-12-01"), ("{window}", "day"), ("{entity_id}", "ent-1"), ("{lesson_id}", "l-1"),
        ("{knowledge_id}", "k-1"), ("{platform}", "gitlab"), ("{action}", "dismiss"), ("{key}", "VMER-1"),
        ("{slug}", "t1"), ("{email}", "member@redhat.com"), ("{binding_id}", "b-1"), ("{request_id}", "jr-1"), ("{service_name}", "general"),
    ):
        path = path.replace(k, v)
    return path


# =============================================================================
# T-9: Complete Route Inventory & Onboarding Enforcement Perimeter
# =============================================================================


class TestT9RouteInventoryAndEnforcementPerimeter:
    """Layer 1: T-9 — 100% route inventory (>=115 routes), off-mode 0-I/O, IAM_ENABLED=false, 404-first vs 403-first."""

    def test_t9_route_walker_discovers_all_routes_and_supports_routes_fallback(self):
        from src.main import app
        from src.routes import dex_proxy_router, knowledge_graph_router, shifts_router, timekeeper_router

        cond = FastAPI()
        cond.include_router(dex_proxy_router)
        cond.include_router(timekeeper_router)
        cond.include_router(shifts_router)
        cond.include_router(knowledge_graph_router)

        routes_main, modes_main = _walk_routes(app)
        routes_cond, _ = _walk_routes(cond)
        discovered = routes_main | routes_cond
        assert "effective_route_contexts" in modes_main
        assert len(discovered) >= 115

        # Unit assertion exercising the .routes fallback branch on a stub router
        stub_sub = APIRouter()
        @stub_sub.get("/stub-sub")
        def _stub_sub():
            return {}
        stub_parent = SimpleNamespace(routes=[SimpleNamespace(routes=stub_sub.routes)])
        stub_discovered, stub_modes = _walk_routes(stub_parent)
        assert "routes" in stub_modes
        assert ("GET", "/stub-sub") in stub_discovered

        # Every discovered route must appear in Section 5.3.4 tables (GET /{path:path} optional when ui/dist absent)
        classified = EXEMPT_ROUTES | ALWAYS_ONBOARDED_ROUTES | GATED_ROUTES
        assert not (EXEMPT_ROUTES & GATED_ROUTES)
        assert not (EXEMPT_ROUTES & ALWAYS_ONBOARDED_ROUTES)
        assert not (ALWAYS_ONBOARDED_ROUTES & GATED_ROUTES)

        unclassified = discovered - classified
        assert not unclassified, f"Unclassified routes detected: {sorted(unclassified)}"

        missing_required = classified - discovered - {("GET", "/{path:path}")}
        assert not missing_required, f"Expected Section 5.3.4 routes missing from app: {sorted(missing_required)}"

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
        from src.main import app
        from src.routes import chat as chat_routes, dex_proxy_router, knowledge_graph_router, shifts_router, timekeeper_router
        from src.state import redis_client

        # Build test app carrying main routes + conditional routers
        test_app = FastAPI()
        test_app.include_router(dex_proxy_router)
        test_app.include_router(timekeeper_router)
        test_app.include_router(shifts_router)
        test_app.include_router(knowledge_graph_router)
        for r in app.routes:
            test_app.routes.append(r)

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="admin@redhat.com", display_name="Admin", full_name="Admin", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="member@redhat.com", display_name="Member", full_name="Member", is_platform_admin=False)
        await repo.create_team(slug="t1", name="Team 1", actor_email="admin@redhat.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        monkeypatch.setattr(redis_client, "_redis_client", redis)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        reconciler = JITIdentityReconciler(repo)
        cache = RedisAuthzCache(redis, reconciler, pool=pool, ttl_s=60, micro_ttl_s=5.0)
        set_iam_runtime(pool=pool, repo=repo, cache=cache)

        mock_bb, mock_brain, mock_arch = _build_seeded_mocks("member@redhat.com")
        mock_bb.redis = redis
        orig_bb, orig_brain, orig_arch = deps._blackboard, deps._brain, deps._archivist
        deps.set_blackboard(mock_bb)
        deps.set_brain(mock_brain)
        deps.set_archivist(mock_arch)
        test_app.dependency_overrides[deps.get_blackboard] = lambda: mock_bb
        test_app.dependency_overrides[deps.get_brain] = lambda: mock_brain
        test_app.dependency_overrides[deps.get_archivist] = lambda: mock_arch
        test_app.dependency_overrides[deps.get_redis] = lambda: redis
        test_app.dependency_overrides[deps.get_report_client] = lambda: MagicMock()
        monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
        monkeypatch.setattr(dashboard_ws, "spawn_event_namer_task", lambda *a, **kw: None)

        try:
            # --- (a) Off-mode: IAM_ENABLED=true, IAM_ENFORCE_ONBOARDING=false, DEX_ENABLED=true ---
            monkeypatch.setenv("IAM_ENABLED", "true")
            monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
            monkeypatch.setattr(auth, "DEX_ENABLED", True)
            monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
            assert authz_onboarding.is_onboarding_enforced() is False

            with monkeypatch.context() as mp:
                spy_resolve = AsyncMock(side_effect=AssertionError("Off-mode must perform 0 added gate I/O"))
                mp.setattr("src.iam.authz_identity.resolve_principal_from_user", spy_resolve)

                async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                    # Anonymous POST /api/observations/manage/report -> 401
                    anon_rep = await client.post("/api/observations/manage/report", json={"series_names": ["s1"]})
                    assert anon_rep.status_code == 401

                    hdr_member = _jwt_auth(monkeypatch, "member@redhat.com", name="Member")
                    # Scoped 0-I/O checks on require_auth, require_authenticated_if_enabled, require_onboarded_mutation
                    assert (await client.post("/api/observations/manage/report", headers=hdr_member, json={"series_names": ["s1"]})).status_code == 200
                    assert (await client.get("/shifts/current", headers=hdr_member)).status_code == 200
                    assert (await client.post("/api/cortex/proposals/dismiss", headers=hdr_member, json={"timestamps": [1.0]})).status_code == 200
                    assert spy_resolve.await_count == 0

                    # Scoped 0-I/O check on admit_slack_user
                    sc = SlackChannel.__new__(SlackChannel)
                    sc._app = MagicMock()
                    sc._access_gate = None
                    sc._blackboard = mock_bb
                    sc._brain = mock_brain
                    sc._user_email_cache = {"U1": "member@redhat.com"}
                    sc._maintainer_roles = lambda _e: []
                    mock_client = AsyncMock()
                    assert await slack_onboarding.admit_slack_user(sc, mock_client, "U1", "D1") is True
                    assert spy_resolve.await_count == 0

            async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                # ALWAYS_ONBOARDED_ROUTES PATCH /api/iam/me/preferences -> 403 even when off
                hdr_member = _jwt_auth(monkeypatch, "member@redhat.com", name="Member")
                r_pref = await client.patch("/api/iam/me/preferences", headers=hdr_member, json={"default_view": "ops"})
                assert r_pref.status_code == 403
                assert r_pref.json()["detail"] == "onboarding_required"

            # --- (b) IAM_ENABLED=false + IAM_ENFORCE_ONBOARDING=true + DEX_ENABLED=true ---
            monkeypatch.setenv("IAM_ENABLED", "false")
            monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
            assert authz_onboarding.is_onboarding_enforced() is False
            async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                hdr_member = _jwt_auth(monkeypatch, "member@redhat.com", name="Member")
                r_chat_off = await client.post("/chat/", headers=hdr_member, json={"message": "hi"})
                assert r_chat_off.status_code == 200

            # --- (c) Enforced mode: IAM_ENABLED=true + IAM_ENFORCE_ONBOARDING=true + DEX_ENABLED=true ---
            monkeypatch.setenv("IAM_ENABLED", "true")
            monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
            assert authz_onboarding.is_onboarding_enforced() is True
            monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
            monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))

            async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                hdr_member = _jwt_auth(monkeypatch, "member@redhat.com", name="Member")
                hdr_admin = _jwt_auth(monkeypatch, "admin@redhat.com", roles=["obs-admins", "approvers"], name="Admin")

                # Exempt HTTP M2M/BFF & IAM bootstrap/admin-probe routes never return 422/500 or 403 onboarding_required
                for method, path in (
                    ("GET", "/info"), ("GET", "/config"), ("GET", "/skills/version"),
                    ("GET", "/events/{event_id}/document"), ("POST", "/events/{event_id}/tamper"),
                    ("GET", "/queue/{event_id}/turns"), ("GET", "/queue/{event_id}/approval"),
                    ("POST", "/queue/{event_id}/plan-step"), ("GET", "/queue/active"),
                    ("GET", "/api/journal/"), ("GET", "/api/journal/{service_name}"),
                    ("GET", "/topology/service/{service_name}"), ("GET", "/topology/mermaid"), ("POST", "/telemetry/"),
                    ("GET", "/auth/me"), ("GET", "/api/iam/me"), ("GET", "/api/iam/teams"),
                    ("GET", "/api/iam/me/requests"), ("GET", "/api/iam/inbox/count"), ("GET", "/api/iam/health"),
                ):
                    hdr_ex = hdr_admin if path in ("/api/iam/inbox/count", "/api/iam/health") else hdr_member
                    r = await client.request(method, _concrete_path(path), headers=hdr_ex, **_request_kwargs(method, path))
                    payload = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                    detail = payload.get("detail", "") if isinstance(payload, dict) else ""
                    assert r.status_code not in (422, 500), f"Unexpected {r.status_code} on exempt {method} {path}: {r.text}"
                    assert not (r.status_code == 403 and detail == "onboarding_required"), f"Exempt {method} {path} returned onboarding_required"
                teams_resp = await client.get("/api/iam/teams", headers=hdr_member)
                assert teams_resp.status_code == 200
                for t in teams_resp.json():
                    assert t["idp_groups"] == []

                # Exact 5 handler-gated {event_id} routes return 404 BEFORE 403 onboarding_required
                for method, path in (
                    ("PATCH", "/queue/{event_id}/title"),
                    ("POST", "/queue/{event_id}/approve"),
                    ("POST", "/queue/{event_id}/reject"),
                    ("POST", "/queue/{event_id}/decision"),
                    ("POST", "/queue/{event_id}/close"),
                ):
                    resp_404 = await client.request(
                        method, _concrete_path(path, event_id="evt-missing"), headers=hdr_member, **_request_kwargs(method, path)
                    )
                    assert resp_404.status_code == 404, f"Expected 404-first on {method} {path}, got {resp_404.status_code}"

                # Depends()-gated routes return 403 onboarding_required FIRST even on missing IDs
                for method, path in (
                    ("POST", "/queue/{event_id}/enforce-casual"),
                    ("POST", "/jira/missions/{key}/approve"),
                    ("PUT", "/api/timekeeper/{sched_id}"),
                    ("PATCH", "/api/notebook/{note_id}"),
                ):
                    resp_403 = await client.request(
                        method, _concrete_path(path, event_id="evt-missing"), headers=hdr_member, **_request_kwargs(method, path)
                    )
                    assert resp_403.status_code == 403 and resp_403.json()["detail"] == "onboarding_required", (
                        f"Expected 403-first on Depends route {method} {path}, got {resp_403.status_code} {resp_403.text}"
                    )

                # Every USER_GATED_ROUTE returns 403 onboarding_required before onboarding (and exact code/detail on /decision)
                for method, path in sorted(USER_GATED_ROUTES):
                    r = await client.request(method, _concrete_path(path), headers=hdr_member, **_request_kwargs(method, path))
                    assert r.status_code == 403 and r.json()["detail"] == "onboarding_required", (
                        f"Expected 403 onboarding_required on {method} {path}, got {r.status_code} {r.text}"
                    )
                    if path == "/queue/{event_id}/decision":
                        assert r.json() == {"code": "onboarding_required", "detail": "onboarding_required"}

                # Every PRIVILEGE_GATED_ROUTE returns 403 onboarding_required for un-onboarded admin
                for method, path in sorted(PRIVILEGE_GATED_ROUTES):
                    r = await client.request(method, _concrete_path(path), headers=hdr_admin, **_request_kwargs(method, path))
                    assert r.status_code == 403 and r.json()["detail"] == "onboarding_required", (
                        f"Expected 403 onboarding_required on {method} {path}, got {r.status_code} {r.text}"
                    )

                # Onboard both member & admin
                for hdr_u, dn in ((hdr_member, "Member One"), (hdr_admin, "Admin One")):
                    r_onb = await client.post("/api/iam/onboarding", headers=hdr_u, json={
                        "display_name": dn, "ai_governance_ack": True,
                    })
                    assert r_onb.status_code == 200

                # Post-onboarding: named 200 endpoints & zero 422/500/403-onboarding_required across BOTH USER & PRIVILEGE gated routes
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
                        assert r.status_code not in (422, 500), f"Unexpected {r.status_code} after onboarding on {method} {path}: {r.text}"
                        assert not (r.status_code == 403 and detail == "onboarding_required"), (
                            f"Still got 403 onboarding_required after onboarding on {method} {path}"
                        )
        finally:
            test_app.dependency_overrides.clear()
            deps._blackboard, deps._brain, deps._archivist = orig_bb, orig_brain, orig_arch
            await redis.aclose()
            reset_iam_runtime()


# =============================================================================
# T-10: POST /chat/ Anonymous 401 vs Owned 403
# =============================================================================


class TestT10ChatAnonymousAuth:
    """Layer 1: T-10 — POST /chat/ anonymous 401 on event_id=None and missing ID, 403 on owned event."""

    @pytest.mark.asyncio
    async def test_t10_chat_anonymous_returns_401_on_new_or_missing_and_403_on_owned(self, monkeypatch):
        from src import dependencies as deps
        from src.main import app
        from src.routes import chat as chat_routes

        mock_bb, mock_brain, _ = _build_seeded_mocks("owner@redhat.com")
        app.dependency_overrides[deps.get_blackboard] = lambda: mock_bb
        app.dependency_overrides[deps.get_brain] = lambda: mock_brain
        monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_none = await client.post("/chat/", json={"message": "hello"})
                assert r_none.status_code == 401

                r_missing = await client.post("/chat/", json={"message": "hello", "event_id": "evt-nonexistent"})
                assert r_missing.status_code == 401

                r_owned = await client.post("/chat/", json={"message": "hijack", "event_id": "evt-owned"})
                assert r_owned.status_code == 403
        finally:
            app.dependency_overrides.clear()


# =============================================================================
# T-11: PG16 Outage Under Enforcement (Fail-Closed Intake vs Break-Glass)
# =============================================================================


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
        from src.main import app
        from src.routes import chat as chat_routes, dex_proxy_router, knowledge_graph_router, shifts_router, timekeeper_router

        test_app = FastAPI()
        test_app.include_router(dex_proxy_router)
        test_app.include_router(timekeeper_router)
        test_app.include_router(shifts_router)
        test_app.include_router(knowledge_graph_router)
        for r in app.routes:
            test_app.routes.append(r)

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=False, health_snapshot=lambda: {"healthy": False})
        cache = RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0)
        set_iam_runtime(pool=pool, repo=repo, cache=cache)

        mock_bb, mock_brain, mock_arch = _build_seeded_mocks("regular@redhat.com")
        orig_bb, orig_brain, orig_arch = deps._blackboard, deps._brain, deps._archivist
        deps.set_blackboard(mock_bb)
        deps.set_brain(mock_brain)
        deps.set_archivist(mock_arch)
        test_app.dependency_overrides[deps.get_blackboard] = lambda: mock_bb
        test_app.dependency_overrides[deps.get_brain] = lambda: mock_brain
        test_app.dependency_overrides[deps.get_archivist] = lambda: mock_arch
        test_app.dependency_overrides[deps.get_redis] = lambda: redis
        test_app.dependency_overrides[deps.get_report_client] = lambda: MagicMock()
        monkeypatch.setattr(chat_routes, "spawn_event_namer_task", lambda *a, **kw: None)

        try:
            async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
                hdr_reg = _jwt_auth(monkeypatch, "regular@redhat.com", roles=[], name="Regular")
                # Non-break-glass gets 503 iam_unavailable (never 403 onboarding_required)
                r_rep_reg = await client.post("/api/observations/manage/report", headers=hdr_reg, json={"series_names": ["s1"]})
                assert r_rep_reg.status_code == 503 and r_rep_reg.json()["detail"] == "iam_unavailable"
                r_dec_reg = await client.post("/queue/evt-owned/decision", headers=hdr_reg, json={"option_id": "approve"})
                assert r_dec_reg.status_code == 503 and r_dec_reg.json() == {"code": "iam_unavailable", "detail": "iam_unavailable"}
                r_chat_reg = await client.post("/chat/", headers=hdr_reg, json={"message": "hi"})
                assert r_chat_reg.status_code == 503 and r_chat_reg.json()["detail"] == "iam_unavailable"
                r_tk_reg = await client.post("/api/timekeeper", headers=hdr_reg, json=_request_kwargs("POST", "/api/timekeeper")["json"])
                assert r_tk_reg.status_code == 503 and r_tk_reg.json()["detail"] == "iam_unavailable"
                # Degraded reads succeed (200)
                assert (await client.get("/shifts/current", headers=hdr_reg)).status_code == 200
                assert (await client.get("/api/knowledge-graph/stats", headers=hdr_reg)).status_code == 200

                # OBS_ADMIN_GROUPS / APPROVER_GROUPS break-glass: intake /chat/ stays 503, operational endpoints succeed
                hdr_ops = _jwt_auth(monkeypatch, "ops@redhat.com", roles=["obs-admins", "approvers"], name="Ops")
                assert (await client.post("/chat/", headers=hdr_ops, json={"message": "hi"})).status_code == 503
                assert (await client.post("/api/observations/manage/report", headers=hdr_ops, json={"series_names": ["s1"]})).status_code == 200
                assert (await client.post("/feedback", headers=hdr_ops, json=_request_kwargs("POST", "/feedback")["json"])).status_code == 200
                assert (await client.delete("/api/observations/manage/obs-1", headers=hdr_ops)).status_code == 200
                assert (await client.post("/queue/admin/rebuild-deep-memory", headers=hdr_ops)).status_code == 200
                assert (await client.post("/api/iam/users/regular@redhat.com/bust-cache", headers=hdr_ops)).status_code == 200
                assert (await client.patch("/queue/evt-owned/title", headers=hdr_ops, json={"title": "Emergency Title"})).status_code == 200
                assert (await client.post("/queue/evt-owned/approve", headers=hdr_ops, json={})).status_code == 200
                assert (await client.post("/queue/evt-owned/decision", headers=hdr_ops, json={"option_id": "approve"})).status_code == 200
                assert (await client.post("/queue/evt-owned/close", headers=hdr_ops, json={"reason": "done"})).status_code == 200
                with caplog.at_level(logging.INFO):
                    await client.post("/queue/headhunter/poll", headers=hdr_ops)
                assert "[Audit] Allowed Headhunter operator" in caplog.text

            # WS emergency_stop & WS break-glass approve succeed during outage
            ws_adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
            ws_app = FastAPI()
            ws_app.websocket("/ws")(ws_adapter.websocket_handler)
            _jwt_auth(monkeypatch, "ops@redhat.com", roles=["obs-admins", "approvers"], name="Ops")
            with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws:
                _ = ws.receive_json()  # initial kargo_stages_update
                ws.send_json({"type": "emergency_stop"})
                ack = ws.receive_json()
                assert ack["type"] == "emergency_stop_ack"

            # Slack: intake posts :warning: even for maintainer, while _authorize_plan_decision allows maintainer break-glass
            sc = SlackChannel.__new__(SlackChannel)
            sc._app = MagicMock()
            sc._access_gate = MagicMock()
            sc._access_gate.check = MagicMock(return_value=True)
            sc._blackboard = mock_bb
            sc._brain = mock_brain
            sc._user_email_cache = {"U_M": "maint@redhat.com"}
            sc._user_name_cache = {"U_M": ("Maintainer", time.time())}
            sc._maintainer_roles = lambda email: ["obs-admins"] if email == "maint@redhat.com" else []
            sc._dm_context = {}
            sc._quiet_events = set()
            sc._thinking_msg = {}
            mock_slack_client = AsyncMock()
            admitted = await slack_onboarding.admit_slack_user(sc, mock_slack_client, "U_M", "D_M")
            assert admitted is False
            assert mock_slack_client.chat_postMessage.await_count >= 1
            assert ":warning:" in str(mock_slack_client.chat_postMessage.await_args_list[-1])

            decision = await sc._authorize_plan_decision(
                mock_slack_client, event_id="evt-owned", user="U_M", channel="D_M", thread_ts="1.1", verb="approve"
            )
            assert decision is not None
        finally:
            test_app.dependency_overrides.clear()
            deps._blackboard, deps._brain, deps._archivist = orig_bb, orig_brain, orig_arch
            await redis.aclose()
            reset_iam_runtime()


# =============================================================================
# T-12: Zero-Broadcast-I/O DashboardWSAdapter & Socket Promotion
# =============================================================================


class TestT12DashboardWSAdapterOnboarding:
    """Layer 1: T-12 — 0 broadcast I/O, _unonboarded_clients lifecycle, 5 work frames, promotion & cleanup."""

    @pytest.mark.asyncio
    async def test_t12_ws_off_mode_zero_io_and_enforced_unonboarded_lifecycle(self, monkeypatch):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        mock_bb, mock_brain, _ = _build_seeded_mocks("wsuser@redhat.com")
        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="wsuser@redhat.com", display_name="WS", full_name="WS")
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True)
        cache = RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0)
        set_iam_runtime(pool=pool, repo=repo, cache=cache)

        try:
            # 1. Off-mode: 0 IAM I/O on connect
            monkeypatch.setenv("IAM_ENABLED", "true")
            monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")
            _jwt_auth(monkeypatch, "wsuser@redhat.com", name="WS")
            spy_resolver = AsyncMock(side_effect=AssertionError("Off-mode WS connect must not call resolver"))
            adapter_off = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
            adapter_off.set_iam_resolver(spy_resolver)
            app_off = FastAPI()
            app_off.websocket("/ws")(adapter_off.websocket_handler)
            with TestClient(app_off).websocket_connect("/ws?token=test-jwt") as ws:
                init_msg = ws.receive_json()
                assert init_msg["type"] == "kargo_stages_update"
            assert spy_resolver.await_count == 0

            # 2. Enforced mode: un-onboarded socket suppressed from broadcasts, 5 frames gated pre-get_event, then promoted
            monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
            resolve_calls = 0

            async def _counting_resolver(u):
                nonlocal resolve_calls
                resolve_calls += 1
                return await cache.resolve(u)

            adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)
            adapter.set_iam_resolver(_counting_resolver)
            adapter.set_kargo_observer(MagicMock(get_failed_stages=lambda: [{"project": "p1", "stage": "s1"}]))
            ws_app = FastAPI()
            ws_app.websocket("/ws")(adapter.websocket_handler)

            with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws:
                assert len(adapter._unonboarded_clients) == 1
                # Broadcast while un-onboarded performs 0 I/O and sends nothing to suppressed client
                calls_before_bcast = resolve_calls
                await adapter({"type": "turn", "event_id": "evt-owned", "turn": {"turn": 1}})
                assert resolve_calls == calls_before_bcast

                # 5 inbound work frames on UNSEEDED event_id -> onboarding_required BEFORE get_event (1 resolve per frame)
                mock_bb.get_event.reset_mock()
                for frame in (
                    {"type": "chat", "message": "hi"},
                    {"type": "user_message", "event_id": "evt-unseeded", "message": "hi"},
                    {"type": "approve", "event_id": "evt-unseeded"},
                    {"type": "approval_decision", "event_id": "evt-unseeded", "option_id": "opt-1"},
                    {"type": "create_kargo_event", "project": "p1", "stage": "s1"},
                ):
                    before = resolve_calls
                    ws.send_json(frame)
                    err = ws.receive_json()
                    assert err["type"] == "error" and err["kind"] == "onboarding_required"
                    assert resolve_calls == before + 1
                assert mock_bb.get_event.await_count == 0

                # emergency_stop stays exempt (with stateless admin or platform admin)
                _jwt_auth(monkeypatch, "wsuser@redhat.com", roles=["obs-admins", "approvers"], name="WS")
                monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
                monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))
                # Connect a second socket as un-onboarded stateless obs-admin/approver to verify emergency_stop exempt + A11-L1 no-promote
                with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws_admin:
                    assert len(adapter._unonboarded_clients) == 2
                    ws_admin.send_json({"type": "emergency_stop"})
                    assert ws_admin.receive_json()["type"] == "emergency_stop_ack"
                    # Complete onboarding for wsuser -> next valid frame promotes socket & sends kargo_stages_update
                    await repo.complete_onboarding(
                        email="wsuser@redhat.com",
                        data=OnboardingInput(display_name="WS User", ai_governance_ack=True),
                    )
                    await cache.invalidate_user("wsuser@redhat.com")
                    ws.send_json({"type": "chat", "message": "after onboarding"})
                    msgs = [ws.receive_json(), ws.receive_json()]
                    types = {m["type"] for m in msgs}
                    assert "kargo_stages_update" in types
                    assert "event_created" in types or "turn" in types
                    assert len(adapter._unonboarded_clients) == 1

                    # A11-L1: WS break-glass approval_decision on _unonboarded_clients socket during PG16 outage delivers turn without socket promotion
                    pool.is_healthy = False
                    ws_admin.send_json({"type": "approval_decision", "event_id": "evt-owned", "option_id": "approve"})
                    assert ws_admin.receive_json()["type"] == "turn"
                    assert len(adapter._unonboarded_clients) == 1

            # finally cleanup discards all disconnected sockets
            assert len(adapter._clients) == 0
            assert len(adapter._unonboarded_clients) == 0

            # Degraded non-break-glass inbound work frame returns kind="iam_unavailable"
            pool.is_healthy = False
            monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
            _jwt_auth(monkeypatch, "wsdeg@redhat.com", roles=[], name="Deg")
            with TestClient(ws_app).websocket_connect("/ws?token=test-jwt") as ws_deg:
                _ = ws_deg.receive_json()  # allow_degraded_read=True on connect allows initial kargo state
                ws_deg.send_json({"type": "chat", "message": "fail closed"})
                err_deg = ws_deg.receive_json()
                assert err_deg["type"] == "error" and err_deg["kind"] == "iam_unavailable"
        finally:
            await redis.aclose()
            reset_iam_runtime()
