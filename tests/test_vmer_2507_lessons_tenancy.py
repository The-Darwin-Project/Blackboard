# tests/test_vmer_2507_lessons_tenancy.py
# @ai-rules:
# 1. [Purpose]: 4-layer Farley ATDD specs for VMER-2507 s04-lessons-tenancy (T08, T09, T10).
# 2. [Pattern]: Layer 2/3 drivers wrap FakeQdrantStore, FakeRedis BlackboardState, InMemoryIAMRepository, FastAPI AsyncClient, and LiveAPIAdapter.
# 3. [Constraint]: Zero live Redis/Qdrant/LLM calls; pytestmark enforces zero RuntimeWarnings; never touch production files.
"""4-Layer ATDD specs for VMER-2507 s04-lessons-tenancy (T08, T09, T10)."""
from __future__ import annotations

import copy
import time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src import auth
from src.agents.archivist import Archivist, LESSONS_COLLECTION
from src.iam.models import PrincipalContext, TeamMembershipClaim
from src.models import EventEvidence

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

_ev = lambda st, dom, sev, txt: EventEvidence(display_text=txt, source_type=st, domain=dom, severity=sev)


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------


class _FakeQdrantStore:
    """In-memory Qdrant VectorStore double supporting lessons search/upsert/scroll/get_points."""

    def __init__(self) -> None:
        self.points: dict[str, dict[str, dict[str, Any]]] = {LESSONS_COLLECTION: {}}
        self.search_calls: list[dict[str, Any]] = []
        self.upsert_calls: list[dict[str, Any]] = []
        self.scroll_calls: list[dict[str, Any]] = []
        self._next_search_candidates: list[dict[str, Any]] | None = None

    def seed_lesson(self, point_id: str, payload: dict[str, Any], vector: list[float] | None = None) -> None:
        self.points.setdefault(LESSONS_COLLECTION, {})[point_id] = {
            "id": point_id,
            "vector": vector or [0.1] * 8,
            "payload": copy.deepcopy(payload),
        }

    def set_next_search_candidates(self, candidates: list[dict[str, Any]] | None) -> None:
        self._next_search_candidates = candidates

    async def upsert(self, collection: str, point_id: str, vector: list[float], payload: dict[str, Any]) -> None:
        stored = copy.deepcopy(payload)
        self.upsert_calls.append({"collection": collection, "point_id": point_id, "payload": stored})
        self.points.setdefault(collection, {})[point_id] = {
            "id": point_id,
            "vector": list(vector),
            "payload": stored,
        }

    async def search(
        self,
        collection: str,
        vector: list[float],
        limit: int = 5,
        *,
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        self.search_calls.append({"collection": collection, "limit": limit, "filter": filter})
        if self._next_search_candidates is not None:
            cands = copy.deepcopy(self._next_search_candidates)
            self._next_search_candidates = None
            return cands[:limit]
        col = self.points.get(collection, {})
        return [
            {"id": pid, "score": 0.8, "payload": copy.deepcopy(rec["payload"])}
            for pid, rec in list(col.items())[:limit]
        ]

    async def scroll(
        self,
        collection: str,
        limit: int = 100,
        offset: str | None = None,
        *,
        filter: dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        self.scroll_calls.append({"collection": collection, "limit": limit, "offset": offset, "filter": filter})
        col = self.points.get(collection, {})
        items = [{"id": pid, "payload": copy.deepcopy(rec["payload"])} for pid, rec in col.items()]
        start = int(offset) if offset is not None else 0
        page = items[start : start + limit]
        next_offset = str(start + limit) if start + limit < len(items) else None
        return page, next_offset

    async def get_points(self, collection: str, point_ids: list[str]) -> list[dict[str, Any]]:
        col = self.points.get(collection, {})
        return [
            {"id": pid, "payload": copy.deepcopy(col[pid]["payload"])}
            for pid in point_ids
            if pid in col
        ]


def _make_archivist(store: _FakeQdrantStore) -> Archivist:
    """Construct an Archivist wired to _FakeQdrantStore without live Vertex/Qdrant."""
    archivist = Archivist.__new__(Archivist)
    archivist._initialized = True
    archivist._knowledge_ready = False
    archivist.pulse_port = None
    archivist._vector_store = store
    archivist._embed = AsyncMock(return_value=[0.1] * 8)
    archivist.extract_lessons = AsyncMock(return_value={"lessons": [], "corrections": []})
    archivist.correct_memory = AsyncMock(return_value=True)
    return archivist


def _jwt_headers(monkeypatch, email: str, *, name: str = "User", groups: list[str] | None = None) -> dict[str, str]:
    claims = {"sub": email, "email": email, "name": name, "preferred_username": name.lower(), "groups": groups or [], "exp": time.time() + 3600}
    reg = getattr(monkeypatch, "_darwin_jwt_reg", None) or {}
    setattr(monkeypatch, "_darwin_jwt_reg", reg)
    tok = f"test-jwt-{len(reg)}"
    reg[tok] = dict(claims)
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda t: dict(reg[t]))
    return {"Authorization": f"Bearer {tok}"}


class _TenancyDriver:
    """Layer 3: Shared InMemoryIAM + FakeRedis BlackboardState + FakeQdrant Archivist + FastAPI AsyncClient."""

    def __init__(self) -> None:
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime
        from src.routes.queue import router as queue_router
        from src.state.blackboard import BlackboardState

        self._reset = reset_iam_runtime
        self._set_runtime = set_iam_runtime
        self.test_app = FastAPI()
        self.test_app.include_router(queue_router)
        self.repo = InMemoryIAMRepository()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.bb = BlackboardState(self.redis)
        self.pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        self.gate = MagicMock(
            set_extra_lookup_groups=MagicMock(),
            request_refresh=MagicMock(),
            get_user_group_snapshot=MagicMock(return_value=(frozenset(), frozenset(), True)),
        )
        self.cache = RedisAuthzCache(self.redis, JITIdentityReconciler(self.repo, group_provider=self.gate), pool=self.pool, ttl_s=60, micro_ttl_s=5.0)
        self.qdrant = _FakeQdrantStore()
        self.archivist = _make_archivist(self.qdrant)

    async def __aenter__(self) -> _TenancyDriver:
        self._set_runtime(pool=self.pool, repo=self.repo, cache=self.cache, ocp_group_gate=self.gate)
        return self

    async def __aexit__(self, *_) -> None:
        self._reset()
        await self.redis.aclose()

    def client(self) -> AsyncClient:
        return AsyncClient(transport=ASGITransport(app=self.test_app), base_url="http://test")


@contextmanager
def _mount_queue_app(drv: _TenancyDriver):
    from src import dependencies as deps

    orig_bb, orig_ar = deps._blackboard, deps._archivist
    orig_overrides = dict(drv.test_app.dependency_overrides)
    deps.set_blackboard(drv.bb)
    deps.set_archivist(drv.archivist)
    drv.test_app.dependency_overrides[deps.get_blackboard] = lambda: drv.bb
    drv.test_app.dependency_overrides[deps.get_archivist] = lambda: drv.archivist
    try:
        yield
    finally:
        deps._blackboard, deps._archivist = orig_bb, orig_ar
        drv.test_app.dependency_overrides.clear()
        drv.test_app.dependency_overrides.update(orig_overrides)


# ---------------------------------------------------------------------------
# Layer 2: Domain DSL Helpers
# ---------------------------------------------------------------------------


async def seed_lessons_world(drv: _TenancyDriver) -> dict[str, str]:
    """Seed platform_admin, alpha member, beta member, teams, and tenant-stamped events."""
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
    await drv.repo.create_team(slug="alpha", name="Alpha", idp_groups=["g-alpha"], actor_email="pa@example.com")
    await drv.repo.create_team(slug="beta", name="Beta", idp_groups=["g-beta"], actor_email="pa@example.com")
    await drv.repo.upsert_membership(team_slug="alpha", user_email="a-mem@example.com", role="member", source="manual", actor_email="pa@example.com")
    await drv.repo.upsert_membership(team_slug="beta", user_email="b-mem@example.com", role="member", source="manual", actor_email="pa@example.com")

    ev_alpha_1 = await drv.bb.create_event(
        source="headhunter",
        service="alpha-svc",
        reason="Alpha deploy alert 1",
        evidence=_ev("headhunter", "disorder", "warning", "Alpha 1"),
        workspace_scope="team",
        team_id="alpha",
        workspace_id="team:alpha",
    )
    ev_alpha_2 = await drv.bb.create_event(
        source="headhunter",
        service="alpha-svc",
        reason="Alpha deploy alert 2",
        evidence=_ev("headhunter", "disorder", "warning", "Alpha 2"),
        workspace_scope="team",
        team_id="alpha",
        workspace_id="team:alpha",
    )
    ev_beta_1 = await drv.bb.create_event(
        source="headhunter",
        service="beta-svc",
        reason="Beta deploy alert",
        evidence=_ev("headhunter", "disorder", "warning", "Beta"),
        workspace_scope="team",
        team_id="beta",
        workspace_id="team:beta",
    )
    ev_global_1 = await drv.bb.create_event(
        source="aligner",
        service="global-svc",
        reason="Global fleet alert",
        evidence=_ev("aligner", "disorder", "info", "Global"),
        workspace_scope="global",
        workspace_id="global",
    )
    return {
        "alpha_1": ev_alpha_1,
        "alpha_2": ev_alpha_2,
        "beta_1": ev_beta_1,
        "global_1": ev_global_1,
    }


def seed_cross_team_lessons(store: _FakeQdrantStore) -> dict[str, str]:
    """Populate FakeQdrantStore with legacy untagged, team-alpha, and team-beta lessons."""
    store.seed_lesson(
        "lesson-legacy",
        {
            "lesson_id": "lesson-legacy",
            "title": "Legacy Shared Runbook",
            "pattern": "Restart stuck worker pods",
            "anti_pattern": "",
            "fix_action": "",
            "keywords": ["pod"],
            "event_references": [],
            "channel": "external",
            "verification_count": 2,
        },
    )
    store.seed_lesson(
        "lesson-alpha",
        {
            "lesson_id": "lesson-alpha",
            "title": "Alpha Rollout Check",
            "pattern": "Verify alpha webhook cert before deploy",
            "anti_pattern": "",
            "fix_action": "",
            "keywords": ["alpha"],
            "event_references": ["evt-a1"],
            "channel": "external",
            "verification_count": 1,
            "source_team_id": "alpha",
        },
    )
    store.seed_lesson(
        "lesson-beta",
        {
            "lesson_id": "lesson-beta",
            "title": "Beta Queue Backpressure",
            "pattern": "Throttle beta sync batches",
            "anti_pattern": "",
            "fix_action": "",
            "keywords": ["beta"],
            "event_references": ["evt-b1"],
            "channel": "external",
            "verification_count": 1,
            "source_team_id": "beta",
        },
    )
    return {"legacy": "lesson-legacy", "alpha": "lesson-alpha", "beta": "lesson-beta"}


async def search_lessons_as(archivist: Archivist, query: str = "deploy check") -> list[dict]:
    """DSL op (searchLessonsAs): search darwin_lessons without tenant read filters."""
    return await archivist.search_lessons(query, limit=10)


async def list_lessons_as(client: AsyncClient, headers: dict[str, str]):
    """DSL op (listLessonsAs): GET /queue/admin/lessons as the given caller."""
    return await client.get("/queue/admin/lessons", headers=headers)


async def extract_lessons_as(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    event_ids: list[str],
    document: str = "Postmortem notes for deploy failure.",
):
    """DSL op (extractForeign): POST /queue/admin/lessons/extract for given event_ids."""
    return await client.post(
        "/queue/admin/lessons/extract",
        headers=headers,
        json={"document": document, "event_ids": event_ids},
    )


# ---------------------------------------------------------------------------
# Layer 1: Executable Scenarios (T08, T09, T10)
# ---------------------------------------------------------------------------


class TestT08LessonsProvenanceAndGlobalSearch:
    """Layer 1: T08 — Global darwin_lessons search + source_team_id provenance stamping & dedup merge."""

    @pytest.mark.asyncio
    async def test_t08_given_lessons_from_alpha_beta_and_legacy_when_searching_then_all_returned_unfiltered(self):
        store = _FakeQdrantStore()
        seed_cross_team_lessons(store)
        archivist = _make_archivist(store)

        results = await search_lessons_as(archivist, "rollout check")

        assert {r["id"] for r in results} == {"lesson-legacy", "lesson-alpha", "lesson-beta"}
        assert store.search_calls[-1]["filter"] is None

    @pytest.mark.asyncio
    async def test_t08_given_store_lesson_with_source_team_id_then_payload_persists_and_dedup_preserves_or_backfills(self):
        store = _FakeQdrantStore()
        archivist = _make_archivist(store)

        lid_alpha = await archivist.store_lesson(
            title="Alpha Timeout Rule",
            pattern="Set 30s timeout on webhook",
            event_references=["evt-a1"],
            source_team_id="alpha",
        )
        assert lid_alpha is not None
        assert store.points[LESSONS_COLLECTION][lid_alpha]["payload"]["source_team_id"] == "alpha"

        lid_none = await archivist.store_lesson(
            title="Global Retry Rule",
            pattern="Use exponential backoff",
            event_references=[],
            source_team_id=None,
        )
        assert lid_none is not None
        assert store.points[LESSONS_COLLECTION][lid_none]["payload"].get("source_team_id") is None

        # Dedup merge onto existing lesson that already has source_team_id="alpha" preserves "alpha".
        store.set_next_search_candidates([
            {
                "id": lid_alpha,
                "score": 0.95,
                "payload": copy.deepcopy(store.points[LESSONS_COLLECTION][lid_alpha]["payload"]),
            }
        ])
        merged_preserve = await archivist.store_lesson(
            title="Alpha Timeout Rule",
            pattern="Set 30s timeout on webhook",
            event_references=["evt-b1"],
            source_team_id="beta",
        )
        assert merged_preserve == lid_alpha
        assert store.points[LESSONS_COLLECTION][lid_alpha]["payload"]["source_team_id"] == "alpha"

        # Dedup merge onto legacy untagged lesson (no source_team_id) backfills incoming "beta".
        store.seed_lesson(
            "lesson-legacy-merge",
            {
                "lesson_id": "lesson-legacy-merge",
                "title": "Legacy Merge Target",
                "pattern": "Drain node before reboot",
                "anti_pattern": "",
                "fix_action": "",
                "keywords": ["drain"],
                "event_references": ["evt-old"],
                "channel": "external",
                "verification_count": 1,
            },
        )
        store.set_next_search_candidates([
            {
                "id": "lesson-legacy-merge",
                "score": 0.96,
                "payload": copy.deepcopy(store.points[LESSONS_COLLECTION]["lesson-legacy-merge"]["payload"]),
            }
        ])
        merged_backfill = await archivist.store_lesson(
            title="Legacy Merge Target",
            pattern="Drain node before reboot",
            event_references=["evt-b2"],
            source_team_id="beta",
        )
        assert merged_backfill == "lesson-legacy-merge"
        assert store.points[LESSONS_COLLECTION]["lesson-legacy-merge"]["payload"]["source_team_id"] == "beta"

    @pytest.mark.asyncio
    async def test_t08_given_rest_create_and_apply_when_referencing_events_then_source_team_id_resolved_only_for_single_team(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        async with _TenancyDriver() as drv:
            eids = await seed_lessons_world(drv)
            h_pa = _jwt_headers(monkeypatch, "pa@example.com", name="PA")
            h_beta = _jwt_headers(monkeypatch, "b-mem@example.com", name="Beta")
            with _mount_queue_app(drv):
                async with drv.client() as client:
                    # Non-admin remains blocked by platform_admin gate.
                    r_forb = await client.post(
                        "/queue/admin/lessons",
                        headers=h_beta,
                        json={"title": "Denied", "pattern": "No access"},
                    )
                    assert r_forb.status_code == 403

                    # Single-team refs -> source_team_id="alpha"
                    r_single = await client.post(
                        "/queue/admin/lessons",
                        headers=h_pa,
                        json={
                            "title": "Single Team Alpha",
                            "pattern": "Check alpha ingress",
                            "event_references": [eids["alpha_1"], eids["alpha_2"]],
                        },
                    )
                    assert r_single.status_code == 200
                    lid_single = r_single.json()["lesson_id"]
                    assert drv.qdrant.points[LESSONS_COLLECTION][lid_single]["payload"]["source_team_id"] == "alpha"

                    # Multi-team refs -> source_team_id=None
                    r_multi = await client.post(
                        "/queue/admin/lessons",
                        headers=h_pa,
                        json={
                            "title": "Cross Team Pattern",
                            "pattern": "Check shared Redis",
                            "event_references": [eids["alpha_1"], eids["beta_1"]],
                        },
                    )
                    assert r_multi.status_code == 200
                    lid_multi = r_multi.json()["lesson_id"]
                    assert drv.qdrant.points[LESSONS_COLLECTION][lid_multi]["payload"].get("source_team_id") is None

                    # Global event ref -> source_team_id=None
                    r_global = await client.post(
                        "/queue/admin/lessons",
                        headers=h_pa,
                        json={
                            "title": "Global Fleet Pattern",
                            "pattern": "Check fleet health",
                            "event_references": [eids["global_1"]],
                        },
                    )
                    assert r_global.status_code == 200
                    lid_global = r_global.json()["lesson_id"]
                    assert drv.qdrant.points[LESSONS_COLLECTION][lid_global]["payload"].get("source_team_id") is None

                    # POST /queue/admin/lessons/apply resolves per-lesson source_team_id independently
                    before_upserts = len(drv.qdrant.upsert_calls)
                    r_apply = await client.post(
                        "/queue/admin/lessons/apply",
                        headers=h_pa,
                        json={
                            "lessons": [
                                {
                                    "title": "Apply Single Beta",
                                    "pattern": "Flush beta cache",
                                    "event_references": [eids["beta_1"]],
                                },
                                {
                                    "title": "Apply Mixed Teams",
                                    "pattern": "Shared LB drain",
                                    "event_references": [eids["alpha_1"], eids["beta_1"]],
                                },
                                {
                                    "title": "Apply No Refs",
                                    "pattern": "Generic convention",
                                    "event_references": [],
                                },
                            ],
                            "corrections": [],
                        },
                    )
                    assert r_apply.status_code == 200
                    assert r_apply.json()["stored_lessons"] == 3
                    new_upserts = drv.qdrant.upsert_calls[before_upserts:]
                    assert len(new_upserts) == 3
                    assert new_upserts[0]["payload"]["source_team_id"] == "beta"
                    assert new_upserts[1]["payload"].get("source_team_id") is None
                    assert new_upserts[2]["payload"].get("source_team_id") is None

    @pytest.mark.asyncio
    async def test_t08_given_session_report_when_processed_then_store_lesson_stamps_single_team_or_none(self):
        from src.adapters.live_api_adapter import LiveAPIAdapter

        async with _TenancyDriver() as drv:
            eids = await seed_lessons_world(drv)
            drv.archivist.extract_lessons = AsyncMock(
                return_value={
                    "lessons": [
                        {
                            "title": "Session Alpha Pattern",
                            "pattern": "Alpha pod OOM on burst",
                            "event_references": [eids["alpha_1"], eids["alpha_2"]],
                        },
                        {
                            "title": "Session Cross-Team Pattern",
                            "pattern": "Shared registry latency",
                            "event_references": [eids["alpha_1"], eids["beta_1"]],
                        },
                        {
                            "title": "Session Untied Pattern",
                            "pattern": "General prompt hygiene",
                            "event_references": [],
                        },
                    ],
                    "corrections": [],
                }
            )
            adapter = LiveAPIAdapter(drv.bb, drv.archivist, MagicMock(), AsyncMock(), None)

            await adapter._process_session_report("Session observation report body")

            assert len(drv.qdrant.upsert_calls) == 3
            assert drv.qdrant.upsert_calls[0]["payload"]["channel"] == "experience"
            assert drv.qdrant.upsert_calls[0]["payload"]["source_team_id"] == "alpha"
            assert drv.qdrant.upsert_calls[1]["payload"]["channel"] == "experience"
            assert drv.qdrant.upsert_calls[1]["payload"].get("source_team_id") is None
            assert drv.qdrant.upsert_calls[2]["payload"]["channel"] == "experience"
            assert drv.qdrant.upsert_calls[2]["payload"].get("source_team_id") is None


class TestT09AdminLessonsGlobalVisibility:
    """Layer 1: T09 — GET /queue/admin/lessons stays globally visible across teams and legacy rows."""

    @pytest.mark.asyncio
    async def test_t09_given_team_b_user_when_listing_admin_lessons_then_legacy_team_a_and_team_b_all_visible(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        async with _TenancyDriver() as drv:
            await seed_lessons_world(drv)
            seed_cross_team_lessons(drv.qdrant)
            h_beta = _jwt_headers(monkeypatch, "b-mem@example.com", name="Beta")
            with _mount_queue_app(drv):
                async with drv.client() as client:
                    r_default = await list_lessons_as(client, h_beta)
                    assert r_default.status_code == 200
                    ids_default = {item["id"] for item in r_default.json()["items"]}
                    assert ids_default == {"lesson-legacy", "lesson-alpha", "lesson-beta"}

                    r_scoped = await list_lessons_as(
                        client,
                        {**h_beta, "X-Darwin-Scope": "team", "X-Darwin-Team": "beta"},
                    )
                    assert r_scoped.status_code == 200
                    ids_scoped = {item["id"] for item in r_scoped.json()["items"]}
                    assert ids_scoped == {"lesson-legacy", "lesson-alpha", "lesson-beta"}

                    r_single = await client.get("/queue/admin/lessons/lesson-alpha", headers=h_beta)
                    assert r_single.status_code == 200


class TestT10ExtractLessonsAuthAndUniform404:
    """Layer 1: T10 — POST /queue/admin/lessons/extract keeps 403 for non-admin and returns 404 on missing/unreadable eid."""

    @pytest.mark.asyncio
    async def test_t10_given_non_admin_and_platform_admin_extracting_missing_or_unreadable_eid_then_403_and_404(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        async with _TenancyDriver() as drv:
            eids = await seed_lessons_world(drv)
            h_pa = _jwt_headers(monkeypatch, "pa@example.com", name="PA")
            h_beta = _jwt_headers(monkeypatch, "b-mem@example.com", name="Beta")
            drv.archivist.extract_lessons = AsyncMock(return_value={"lessons": [], "corrections": []})

            with _mount_queue_app(drv):
                async with drv.client() as client:
                    # Unauthenticated -> 401
                    r_unauth = await extract_lessons_as(client, {}, event_ids=[eids["alpha_1"]])
                    assert r_unauth.status_code == 401

                    # Non-admin -> 403
                    r_non_admin = await extract_lessons_as(client, h_beta, event_ids=[eids["alpha_1"]])
                    assert r_non_admin.status_code == 403

                    # platform_admin with missing event_id -> 404 (never silent skip)
                    r_missing = await extract_lessons_as(client, h_pa, event_ids=["evt-missing-999"])
                    assert r_missing.status_code == 404
                    drv.archivist.extract_lessons.assert_not_awaited()

                    # platform_admin with [valid, missing] -> 404 before extraction
                    r_mixed = await extract_lessons_as(client, h_pa, event_ids=[eids["alpha_1"], "evt-missing-999"])
                    assert r_mixed.status_code == 404
                    drv.archivist.extract_lessons.assert_not_awaited()

                    # platform_admin with valid event_id -> 200 with event_reports populated
                    r_ok = await extract_lessons_as(client, h_pa, event_ids=[eids["alpha_1"]])
                    assert r_ok.status_code == 200
                    drv.archivist.extract_lessons.assert_awaited_once()
                    call_kw = drv.archivist.extract_lessons.await_args.kwargs
                    assert eids["alpha_1"] in (call_kw.get("event_reports") or {})

                    # Unreadable foreign event_id guarded by assert_can_view_item_or_404 -> 404
                    from src.iam.authz_privilege import require_platform_admin_if_enabled

                    drv.archivist.extract_lessons.reset_mock()
                    beta_principal = PrincipalContext(
                        user_id="b-mem@example.com",
                        email="b-mem@example.com",
                        is_platform_admin=False,
                        resolution="db",
                        team_memberships=(TeamMembershipClaim(team_slug="beta", role="member", source="manual"),),
                    )
                    drv.test_app.dependency_overrides[require_platform_admin_if_enabled] = lambda: beta_principal
                    try:
                        r_foreign = await extract_lessons_as(client, h_beta, event_ids=[eids["alpha_1"]])
                        assert r_foreign.status_code == 404
                        drv.archivist.extract_lessons.assert_not_awaited()
                    finally:
                        drv.test_app.dependency_overrides.pop(require_platform_admin_if_enabled, None)
