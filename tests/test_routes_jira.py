# tests/test_routes_jira.py
# @ai-rules:
# 1. [Pattern]: Tests pure-Redis GET /jira/missions (0 outbound HTTP, tenant-first, 11-row truth table) and hardened POST mutation auth / live ownership / status / conflict / debounce / lock guards.
# 2. [Constraint]: httpx.AsyncClient mocked per test (failing immediately on GET /jira/missions); concrete stub Blackboard subclass defines async get_event_lookup for archive_cold_tier.lookup_event() type inspection.
# 3. [Constraint]: OSS-clean generic keys (PROJ-*, ALPH-*, BETA-*), generic hostnames (jira.example.com), and generic labels (darwin) for all Step 5 tests.
"""Route, truth-table, and security ATDD tests for /jira/missions."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from redis.exceptions import RedisError

from src import auth
from src.auth import UserContext
from src.dependencies import get_blackboard, get_brain
from src.models import EventDocument, EventEvidence, EventInput, EventStatus
from src.routes.jira import (
    approve_mission,
    dismiss_mission,
    reanalyze_mission,
    retry_mission,
    router,
)
from src.state.archive_cold_tier import ABSENT_RESULT, UNAVAILABLE_RESULT, _found
from src.state.blackboard import BlackboardState
from src.utils.jira_context import is_valid_jira_key

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

_ENV = {
    "JIRA_URL": "https://jira.example.com",
    "JIRA_EMAIL": "bot@example.com",
    "JIRA_API_TOKEN": "test-token",
    "HEADHUNTER_JIRA_BOT_ACCOUNT_ID": "bot-acct-123",
    "HEADHUNTER_JIRA_LABEL": "darwin",
}


def _reset_jira_debounces() -> None:
    """Clear operator debounce caches across tests when helper module is present."""
    for mod_path in ("src.routes.headhunter_operator_helpers", "src.routes.jira"):
        try:
            mod = __import__(mod_path, fromlist=["*"])
        except ImportError:
            continue
        for attr in dir(mod):
            if "debounce" in attr.lower() or attr.endswith("_action_ts"):
                obj = getattr(mod, attr, None)
                if isinstance(obj, dict):
                    obj.clear()


@pytest.fixture(autouse=True)
def _clear_debounces_fixture():
    _reset_jira_debounces()
    yield
    _reset_jira_debounces()


def _make_snapshot_item(
    key: str,
    *,
    status: str = "Planning",
    priority: str = "Major",
    labels: list[str] | None = None,
    summary: str = "Test issue",
    wip_blocked: bool = False,
) -> dict:
    proj = key.split("-", 1)[0]
    return {
        "key": key,
        "project_key": proj,
        "summary": summary,
        "status": status,
        "priority": priority,
        "labels": list(labels) if labels is not None else ["darwin"],
        "mission_label": "darwin",
        "issue_url": f"https://jira.example.com/browse/{key}",
        "wip_blocked": wip_blocked,
    }


def _make_snapshot(items: list[dict]) -> dict:
    return {
        "platform": "jira",
        "enabled": True,
        "pending_count": len(items),
        "last_poll_at": 1700000000.0,
        "partial_error": None,
        "breaker": {"state": "closed", "consecutive_failures": 0, "next_retry_at": None, "last_error": None, "platform": "jira"},
        "items": items,
    }


def _make_event_doc(
    event_id: str,
    *,
    issue_key: str,
    status: EventStatus = EventStatus.ACTIVE,
    workspace_scope: str = "global",
    workspace_id: str = "global",
    team_id: str | None = None,
    close_reason: str | None = None,
) -> EventDocument:
    proj = issue_key.split("-", 1)[0]
    return EventDocument(
        id=event_id,
        event_id=event_id,
        source="headhunter",
        subject_type="jira",
        service=proj.lower(),
        status=status,
        workspace_scope=workspace_scope,
        workspace_id=workspace_id,
        team_id=team_id,
        event=EventInput(
            reason=f"Jira mission {issue_key}",
            evidence=EventEvidence(
                display_text=f"Mission {issue_key}",
                source_type="headhunter",
                domain="complicated",
                severity="info",
                jira_context={
                    "issue_key": issue_key,
                    "project_key": proj,
                    "issue_url": f"https://jira.example.com/browse/{issue_key}",
                },
            ),
        ),
        conversation=[],
    ) if close_reason is None else EventDocument(
        id=event_id,
        event_id=event_id,
        source="headhunter",
        subject_type="jira",
        service=proj.lower(),
        status=status,
        workspace_scope=workspace_scope,
        workspace_id=workspace_id,
        team_id=team_id,
        close_reason=close_reason,
        event=EventInput(
            reason=f"Jira mission {issue_key}",
            evidence=EventEvidence(
                display_text=f"Mission {issue_key}",
                source_type="headhunter",
                domain="complicated",
                severity="info",
                jira_context={
                    "issue_key": issue_key,
                    "project_key": proj,
                    "issue_url": f"https://jira.example.com/browse/{issue_key}",
                },
            ),
        ),
        conversation=[],
    )


class _StubJiraBlackboard:
    """Concrete stub Blackboard subclass so archive_cold_tier.lookup_event inspects get_event_lookup on type(bb)."""

    def __init__(
        self,
        *,
        snapshot: dict | None = None,
        states: dict[str, dict | None] | None = None,
        active_events: dict[str, EventDocument] | None = None,
        lookup_map: dict[str, object] | None = None,
    ) -> None:
        self.snapshot = snapshot
        self.states: dict[str, dict | None] = dict(states or {})
        self.active_events: dict[str, EventDocument] = dict(active_events or {})
        self.lookup_map: dict[str, object] = dict(lookup_map or {})
        self.batch_state_calls: list[list[str]] = []
        self.lookup_calls: list[str] = []
        self.dismissed: set[str] = set()
        self.redis = AsyncMock()
        self.redis.get = AsyncMock(return_value=None)
        self.redis.mget = AsyncMock(return_value=[])
        self.redis.set = AsyncMock()
        self.redis.delete = AsyncMock()
        self.redis.exists = AsyncMock(return_value=0)

    async def get_headhunter_snapshot(self, platform: str) -> dict | None:
        return self.snapshot if platform == "jira" else None

    async def get_jira_mission_state(self, issue_key: str) -> dict | None:
        return self.states.get(issue_key)

    async def get_jira_mission_states(self, issue_keys: list[str]) -> dict[str, dict | None]:
        self.batch_state_calls.append(list(issue_keys))
        return {k: self.states.get(k) for k in issue_keys}

    async def set_jira_mission_state(self, issue_key: str, state: dict, ttl_seconds: int = 604800) -> None:
        self.states[issue_key] = dict(state)

    async def clear_jira_mission_state(self, issue_key: str) -> None:
        self.states.pop(issue_key, None)

    async def set_jira_mission_dismissed(self, issue_key: str, ttl_seconds: int = 300) -> None:
        self.dismissed.add(issue_key)

    async def is_jira_mission_dismissed(self, issue_key: str) -> bool:
        return issue_key in self.dismissed

    async def clear_jira_mission_dismissed(self, issue_key: str) -> None:
        self.dismissed.discard(issue_key)

    async def get_active_events_with_status(self) -> dict[str, str]:
        return {
            eid: str(ev.status.value if hasattr(ev.status, "value") else ev.status)
            for eid, ev in self.active_events.items()
            if str(ev.status.value if hasattr(ev.status, "value") else ev.status) != "closed"
        }

    async def get_waiting_approval_events(self) -> list[str]:
        return [
            eid
            for eid, ev in self.active_events.items()
            if str(ev.status.value if hasattr(ev.status, "value") else ev.status) == "waiting_approval"
        ]

    async def get_event(self, event_id: str) -> EventDocument | None:
        return self.active_events.get(event_id)

    async def get_event_lookup(self, event_id: str):
        self.lookup_calls.append(event_id)
        val = self.lookup_map.get(event_id, ABSENT_RESULT)
        if isinstance(val, BaseException):
            raise val
        return val


def _make_fake_hh() -> MagicMock:
    hh = MagicMock()
    hh._poll_lock = asyncio.Lock()
    hh.patch_jira_mission_in_snapshot = AsyncMock(return_value=True)
    hh.dismiss_jira_mission_in_snapshot = AsyncMock(return_value=True)
    hh.record_dismissed = MagicMock()
    hh.clear_dismissed = MagicMock()
    hh.trigger_poll = MagicMock()
    return hh


def _make_mock_bb(*, state: dict | None = None, active_events: dict[str, EventDocument] | None = None) -> MagicMock:
    bb = MagicMock()
    state_box: list[dict | None] = [dict(state) if isinstance(state, dict) else state]

    async def _get_state(_key: str):
        cur = state_box[0]
        return dict(cur) if isinstance(cur, dict) else cur

    async def _set_state(_key: str, new_state: dict, **_kw):
        state_box[0] = dict(new_state) if isinstance(new_state, dict) else new_state

    bb.get_headhunter_snapshot = AsyncMock(return_value=None)
    bb.get_jira_mission_state = AsyncMock(side_effect=_get_state)
    bb.get_jira_mission_states = AsyncMock(return_value={})
    bb.set_jira_mission_state = AsyncMock(side_effect=_set_state)
    bb.clear_jira_mission_state = AsyncMock()
    bb.set_jira_mission_dismissed = AsyncMock()
    bb.is_jira_mission_dismissed = AsyncMock(return_value=False)
    bb.clear_jira_mission_dismissed = AsyncMock()
    ev_map = dict(active_events or {})
    bb.get_active_events_with_status = AsyncMock(
        return_value={
            eid: str(ev.status.value if hasattr(ev.status, "value") else ev.status)
            for eid, ev in ev_map.items()
        }
    )
    bb.get_waiting_approval_events = AsyncMock(
        return_value=[
            eid
            for eid, ev in ev_map.items()
            if str(ev.status.value if hasattr(ev.status, "value") else ev.status) == "waiting_approval"
        ]
    )
    bb.get_event = AsyncMock(side_effect=lambda eid: ev_map.get(eid))
    bb.redis = AsyncMock()
    bb.redis.get = AsyncMock(return_value=None)
    bb.redis.mget = AsyncMock(return_value=[])
    bb.redis.set = AsyncMock()
    bb.redis.delete = AsyncMock()
    return bb


def _make_test_client(mock_bb: object, *, hh: object | None = None) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_blackboard] = lambda: mock_bb
    brain = MagicMock()
    brain.agents = {"_headhunter": hh} if hh is not None else {}
    app.dependency_overrides[get_brain] = lambda: brain
    return TestClient(app)


def _mock_jira_http_client(
    *,
    status_name: str = "Planning",
    status_category: str | None = None,
    labels: list[str] | None = None,
    assignee_id: str | None = "bot-acct-123",
    put_status_code: int = 200,
    put_no_json: bool = False,
    transitions: list[dict] | None = None,
    call_log: list[tuple[str, str]] | None = None,
) -> AsyncMock:
    """Mock httpx.AsyncClient handling live GET/POST/PUT for all 4 Jira mutation endpoints."""
    effective_labels = ["darwin", "other"] if labels is None else labels
    effective_transitions = [{"id": "11", "name": "To Do"}] if transitions is None else transitions

    async def _fake_get(url, **_kwargs):
        if call_log is not None:
            call_log.append(("GET", str(url)))
        resp = MagicMock()
        resp.is_success = True
        resp.status_code = 200
        if str(url).endswith("/transitions"):
            resp.json.return_value = {"transitions": effective_transitions}
        else:
            assignee_obj = {"accountId": assignee_id} if assignee_id is not None else None
            status_obj: dict[str, Any] = {"name": status_name}
            if status_category is not None:
                status_obj["statusCategory"] = {"key": status_category}
            resp.json.return_value = {
                "fields": {
                    "labels": effective_labels,
                    "status": status_obj,
                    "assignee": assignee_obj,
                },
            }
        return resp

    async def _fake_post(url, **_kwargs):
        if call_log is not None:
            call_log.append(("POST", str(url)))
        resp = MagicMock()
        resp.is_success = True
        resp.status_code = 204
        resp.json.side_effect = ValueError("No JSON content")
        return resp

    async def _fake_put(url, **_kwargs):
        if call_log is not None:
            call_log.append(("PUT", str(url)))
        resp = MagicMock()
        resp.is_success = 200 <= put_status_code < 300
        resp.status_code = put_status_code
        if put_no_json or put_status_code == 204:
            resp.json.side_effect = ValueError("No JSON content")
        else:
            resp.json.return_value = {}
        return resp

    client = AsyncMock()
    client.get = AsyncMock(side_effect=_fake_get)
    client.post = AsyncMock(side_effect=_fake_post)
    client.put = AsyncMock(side_effect=_fake_put)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    return client


def _action_status(action: str) -> str:
    return "Planning" if action in ("approve", "reanalyze") else "To Do"


# =============================================================================
# Pure-Redis GET /jira/missions Tests (rewritten from legacy HTTP tests)
# =============================================================================


def test_list_missions_returns_empty_when_not_configured(monkeypatch):
    """When Jira snapshot is absent (or unconfigured), GET /jira/missions returns [] with 0 outbound HTTP calls."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    bb = _StubJiraBlackboard(snapshot=None)
    client = _make_test_client(bb)

    with patch.dict(os.environ, {"JIRA_URL": "", "JIRA_EMAIL": "", "JIRA_API_TOKEN": ""}, clear=True), patch(
        "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
    ):
        resp = client.get("/jira/missions")

    assert resp.status_code == 200
    assert resp.json() == []


def test_list_missions_returns_cached_analysis_from_redis_state(monkeypatch):
    """Cached analysis from Redis mission state is returned with 0 outbound HTTP calls."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    bb = _StubJiraBlackboard(
        snapshot=_make_snapshot([_make_snapshot_item("PROJ-1", status="Planning")]),
        states={"PROJ-1": {"phase": "analyzed", "analysis": "root cause found", "last_comment_id": "10"}},
    )
    client = _make_test_client(bb)

    with patch.dict(os.environ, _ENV, clear=True), patch(
        "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
    ):
        resp = client.get("/jira/missions")

    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["key"] == "PROJ-1"
    assert rows[0]["phase"] == "analyzed"
    assert rows[0]["analysis"] == "root cause found"


def test_list_missions_passes_through_string_analysis(monkeypatch):
    """Plain string analysis in Redis mission state is returned unchanged with 0 HTTP calls."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    bb = _StubJiraBlackboard(
        snapshot=_make_snapshot([_make_snapshot_item("PROJ-2", status="Planning")]),
        states={"PROJ-2": {"phase": "analyzed", "analysis": "already plain text"}},
    )
    client = _make_test_client(bb)

    with patch.dict(os.environ, _ENV, clear=True), patch(
        "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
    ):
        resp = client.get("/jira/missions")

    assert resp.status_code == 200
    assert resp.json()[0]["analysis"] == "already plain text"


def test_list_missions_returns_none_analysis_without_redis_state(monkeypatch):
    """Planning issue with no Redis state reports analysis=None and phase='pending_analysis' with 0 HTTP calls."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    bb = _StubJiraBlackboard(
        snapshot=_make_snapshot([_make_snapshot_item("PROJ-3", status="Planning")]),
        states={},
    )
    client = _make_test_client(bb)

    with patch.dict(os.environ, _ENV, clear=True), patch(
        "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
    ):
        resp = client.get("/jira/missions")

    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["analysis"] is None
    assert rows[0]["phase"] == "pending_analysis"


def test_list_missions_skips_bad_issue_without_failing_whole_request(monkeypatch):
    """Malformed snapshot item (missing 'key') is skipped without aborting valid rows."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    bad_item = {"status": "Planning", "summary": "missing key"}
    good_item = _make_snapshot_item("PROJ-4", status="Planning")
    bb = _StubJiraBlackboard(
        snapshot=_make_snapshot([bad_item, good_item]),
        states={"PROJ-4": {"phase": "analyzed", "analysis": "fine"}},
    )
    client = _make_test_client(bb)

    with patch.dict(os.environ, _ENV, clear=True), patch(
        "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
    ):
        resp = client.get("/jira/missions")

    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["key"] == "PROJ-4"


def test_list_missions_returns_empty_on_non_dict_snapshot(monkeypatch):
    """Non-dict snapshot payload degrades cleanly to [] with 0 outbound HTTP calls."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    bb = _StubJiraBlackboard(snapshot=None)
    bb.get_headhunter_snapshot = AsyncMock(return_value="corrupt")
    client = _make_test_client(bb)

    with patch.dict(os.environ, _ENV, clear=True), patch(
        "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
    ):
        resp = client.get("/jira/missions")

    assert resp.status_code == 200
    assert resp.json() == []


# =============================================================================
# Step 5 ATDD Tests — T-8 (Tenant-First, 11-Row Truth Table, Short-Circuit)
# =============================================================================


class TestStep5T8PureRedisAndTruthTable:
    """Layer 1: T-8 — Pure-Redis GET /jira/missions, tenant-first filtering, 11-row truth table, stalled short-circuit."""

    @pytest.mark.asyncio
    async def test_step5_t8_list_missions_zero_http_and_tenant_filter_before_lookups(self, monkeypatch):
        """Given ALPH-1 (team alpha) and BETA-1 (team beta) in the Jira snapshot
        When an alpha member requests GET /jira/missions
        Then zero Jira HTTP calls occur, only ALPH-1 is returned, and zero state/archive lookups run for BETA-1."""
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(
            auth,
            "_validate_jwt",
            lambda _tok: {"sub": "a@example.com", "email": "a@example.com", "name": "Alpha", "groups": []},
        )

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="a@example.com", display_name="Alpha", full_name="Alpha")
        await repo.complete_onboarding(email="a@example.com", data=OnboardingInput(display_name="Alpha", ai_governance_ack=True))
        await repo.create_team(slug="alpha", name="Alpha", idp_groups=[], actor_email="pa@example.com")
        await repo.create_team(slug="beta", name="Beta", idp_groups=[], actor_email="pa@example.com")
        await repo.upsert_membership(team_slug="alpha", user_email="a@example.com", role="member", source="manual", actor_email="pa@example.com")
        await repo.create_binding(team_slug="alpha", resource_type="jira_project", resource_key="ALPH", actor_email="pa@example.com")
        await repo.create_binding(team_slug="beta", resource_type="jira_project", resource_key="BETA", actor_email="pa@example.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        ev_alpha = _make_event_doc("evt-alpha-1", issue_key="ALPH-1", status=EventStatus.ACTIVE, workspace_scope="team", workspace_id="team:alpha", team_id="alpha")
        ev_beta = _make_event_doc("evt-beta-1", issue_key="BETA-1", status=EventStatus.ACTIVE, workspace_scope="team", workspace_id="team:beta", team_id="beta")
        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot([
                _make_snapshot_item("ALPH-1", status="To Do"),
                _make_snapshot_item("BETA-1", status="To Do"),
            ]),
            states={
                "ALPH-1": {"phase": "event_created", "event_id": "evt-alpha-1"},
                "BETA-1": {"phase": "event_created", "event_id": "evt-beta-1"},
            },
            lookup_map={
                "evt-alpha-1": _found(ev_alpha),
                "evt-beta-1": _found(ev_beta),
            },
        )
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb

        iam_env = {**_ENV, "IAM_ENABLED": "true", "IAM_ENFORCE_ONBOARDING": "true"}
        try:
            with patch.dict(os.environ, iam_env, clear=True), patch(
                "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.get("/jira/missions", headers={"Authorization": "Bearer valid"})
        finally:
            await redis.aclose()
            reset_iam_runtime()

        assert resp.status_code == 200
        rows = resp.json()
        assert [r["key"] for r in rows] == ["ALPH-1"]
        assert rows[0]["event_id"] == "evt-alpha-1"
        assert rows[0]["phase"] == "executing"
        assert bb.batch_state_calls == [["ALPH-1"]]
        assert "evt-beta-1" not in bb.lookup_calls
        assert "evt-alpha-1" in bb.lookup_calls

    def test_step5_t8_list_missions_11_row_truth_table_and_stalled_short_circuit(self, monkeypatch):
        """Given snapshot items covering all 11 (Jira status, Redis phase, event lookup) rows
        When GET /jira/missions is called
        Then each row derives the exact truth-table phase, stalled skips PG16 lookup, and outages hold executing."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        ev_5 = _make_event_doc("evt-proj-5", issue_key="PROJ-5", status=EventStatus.ACTIVE)
        ev_6 = _make_event_doc("evt-proj-6", issue_key="PROJ-6", status=EventStatus.WAITING_APPROVAL)
        ev_7 = _make_event_doc("evt-proj-7", issue_key="PROJ-7", status=EventStatus.ACTIVE)
        ev_9 = _make_event_doc("evt-proj-9", issue_key="PROJ-9", status=EventStatus.CLOSED, close_reason="timeout")

        items = [
            _make_snapshot_item("PROJ-1", status="Planning"),
            _make_snapshot_item("PROJ-2", status="Planning"),
            _make_snapshot_item("PROJ-3", status="Planning"),
            _make_snapshot_item("PROJ-4", status="To Do", wip_blocked=True),
            _make_snapshot_item("PROJ-5", status="To Do"),
            _make_snapshot_item("PROJ-6", status="In Progress"),
            _make_snapshot_item("PROJ-7", status="To Do"),
            _make_snapshot_item("PROJ-8", status="To Do"),
            _make_snapshot_item("PROJ-8B", status="To Do"),
            _make_snapshot_item("PROJ-9", status="To Do"),
            _make_snapshot_item("PROJ-9B", status="To Do"),
            _make_snapshot_item("PROJ-10", status="In Progress"),
            _make_snapshot_item("PROJ-11", status="In Progress"),
        ]
        states = {
            "PROJ-2": {"phase": "reanalyze_requested", "op_nonce": "n1"},
            "PROJ-3": {"phase": "analyzed", "analysis": "cached plan"},
            "PROJ-4": {"phase": "analyzed", "analysis": "ready"},
            "PROJ-6": {"phase": "event_created", "event_id": "evt-proj-6"},
            "PROJ-7": {"phase": "event_created", "event_id": "evt-proj-7"},
            "PROJ-8": {"phase": "event_created", "event_id": "evt-proj-8"},
            "PROJ-8B": {"phase": "event_created", "event_id": "evt-proj-8b"},
            "PROJ-9": {"phase": "event_created", "event_id": "evt-proj-9"},
            "PROJ-9B": {"phase": "event_created", "event_id": "evt-proj-9b"},
            "PROJ-10": {
                "phase": "stalled",
                "event_id": "evt-proj-10",
                "close_reason": "idle_timeout",
                "event_status": "closed",
            },
        }
        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot(items),
            states=states,
            active_events={"evt-proj-5": ev_5, "evt-proj-6": ev_6},
            lookup_map={
                "evt-proj-6": _found(ev_6),
                "evt-proj-7": _found(ev_7),
                "evt-proj-8": UNAVAILABLE_RESULT,
                "evt-proj-8b": RuntimeError("pg down"),
                "evt-proj-9": _found(ev_9),
                "evt-proj-9b": ABSENT_RESULT,
            },
        )
        client = _make_test_client(bb)

        with patch.dict(os.environ, _ENV, clear=True), patch(
            "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
        ):
            resp = client.get("/jira/missions")

        assert resp.status_code == 200
        by_key = {row["key"]: row for row in resp.json()}

        expected_keys = {
            "key", "project_key", "summary", "status", "priority", "labels", "mission_label",
            "phase", "event_id", "event_status", "close_reason", "wip_blocked", "issue_url",
            "analysis", "updated_at",
        }
        assert expected_keys.issubset(by_key["PROJ-1"].keys())

        assert by_key["PROJ-1"]["phase"] == "pending_analysis"
        assert by_key["PROJ-2"]["phase"] == "reanalyze_requested"
        assert by_key["PROJ-3"]["phase"] == "analyzed"
        assert by_key["PROJ-4"]["phase"] == "queued_wip"
        assert by_key["PROJ-4"]["wip_blocked"] is True
        assert by_key["PROJ-5"]["phase"] == "executing"
        assert by_key["PROJ-5"]["event_id"] == "evt-proj-5"
        assert by_key["PROJ-5"]["event_status"] == "active"
        assert by_key["PROJ-6"]["phase"] == "waiting_approval"
        assert by_key["PROJ-6"]["event_id"] == "evt-proj-6"
        assert by_key["PROJ-7"]["phase"] == "executing"
        assert by_key["PROJ-7"]["event_status"] == "active"
        assert by_key["PROJ-8"]["phase"] == "executing"
        assert by_key["PROJ-8"]["event_status"] is None
        assert by_key["PROJ-8B"]["phase"] == "executing"
        assert by_key["PROJ-8B"]["event_status"] is None
        assert by_key["PROJ-9"]["phase"] == "stalled"
        assert by_key["PROJ-9B"]["phase"] == "stalled"
        assert by_key["PROJ-10"]["phase"] == "stalled"
        assert by_key["PROJ-10"]["event_id"] == "evt-proj-10"
        assert by_key["PROJ-10"]["close_reason"] == "idle_timeout"
        assert "evt-proj-10" not in bb.lookup_calls
        assert by_key["PROJ-11"]["phase"] == "stalled"
        assert by_key["PROJ-11"]["close_reason"] == "orphaned_in_progress"
        assert by_key["PROJ-11"]["event_id"] is None

    @pytest.mark.asyncio
    async def test_step5_t8_list_missions_checks_event_visibility_before_exposing_event_fields(self, monkeypatch):
        """Given ALPH-2's Redis state points at a foreign team's event evt-beta-secret
        When an alpha member requests GET /jira/missions
        Then foreign event_id, event_status, and close_reason are not leaked."""
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(
            auth,
            "_validate_jwt",
            lambda _tok: {"sub": "a@example.com", "email": "a@example.com", "name": "Alpha", "groups": []},
        )

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="a@example.com", display_name="Alpha", full_name="Alpha")
        await repo.complete_onboarding(email="a@example.com", data=OnboardingInput(display_name="Alpha", ai_governance_ack=True))
        await repo.create_team(slug="alpha", name="Alpha", idp_groups=[], actor_email="pa@example.com")
        await repo.upsert_membership(team_slug="alpha", user_email="a@example.com", role="member", source="manual", actor_email="pa@example.com")
        await repo.create_binding(team_slug="alpha", resource_type="jira_project", resource_key="ALPH", actor_email="pa@example.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        foreign_evt = _make_event_doc("evt-beta-secret", issue_key="ALPH-2", status=EventStatus.CLOSED, workspace_scope="team", workspace_id="team:beta", team_id="beta", close_reason="secret_reason")
        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot([_make_snapshot_item("ALPH-2", status="To Do")]),
            states={"ALPH-2": {"phase": "event_created", "event_id": "evt-beta-secret"}},
            lookup_map={"evt-beta-secret": _found(foreign_evt)},
        )
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb

        iam_env = {**_ENV, "IAM_ENABLED": "true", "IAM_ENFORCE_ONBOARDING": "true"}
        try:
            with patch.dict(os.environ, iam_env, clear=True), patch(
                "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.get("/jira/missions", headers={"Authorization": "Bearer valid"})
        finally:
            await redis.aclose()
            reset_iam_runtime()

        assert resp.status_code == 200
        rows = resp.json()
        assert len(rows) == 1
        assert rows[0]["phase"] == "queued_wip"
        assert rows[0]["event_id"] is None
        assert rows[0]["event_status"] is None
        assert rows[0]["close_reason"] is None

    @pytest.mark.asyncio
    async def test_h2_list_missions_tenancy_stalled_and_lookup_visibility(self, monkeypatch):
        """Given ALPH-* items under IAM tenancy with matching issue keys:
        stalled foreign event hides event fields; stalled own-team event exposes them;
        event_created + UNAVAILABLE hides event_id while holding executing;
        event_created + ABSENT hides event_id while stalling with event_missing."""
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(
            auth,
            "_validate_jwt",
            lambda _tok: {"sub": "a@example.com", "email": "a@example.com", "name": "Alpha", "groups": []},
        )

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="a@example.com", display_name="Alpha", full_name="Alpha")
        await repo.complete_onboarding(email="a@example.com", data=OnboardingInput(display_name="Alpha", ai_governance_ack=True))
        await repo.create_team(slug="alpha", name="Alpha", idp_groups=[], actor_email="pa@example.com")
        await repo.upsert_membership(team_slug="alpha", user_email="a@example.com", role="member", source="manual", actor_email="pa@example.com")
        await repo.create_binding(team_slug="alpha", resource_type="jira_project", resource_key="ALPH", actor_email="pa@example.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        foreign_stalled = _make_event_doc(
            "evt-beta-stalled", issue_key="ALPH-2", status=EventStatus.CLOSED,
            workspace_scope="team", workspace_id="team:beta", team_id="beta", close_reason="secret_reason",
        )
        own_stalled = _make_event_doc(
            "evt-alpha-stalled", issue_key="ALPH-3", status=EventStatus.CLOSED,
            workspace_scope="team", workspace_id="team:alpha", team_id="alpha", close_reason="idle_timeout",
        )
        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot([
                _make_snapshot_item("ALPH-2", status="To Do"),
                _make_snapshot_item("ALPH-3", status="To Do"),
                _make_snapshot_item("ALPH-4", status="To Do"),
                _make_snapshot_item("ALPH-5", status="To Do"),
            ]),
            states={
                "ALPH-2": {"phase": "stalled", "event_id": "evt-beta-stalled", "event_status": "closed", "close_reason": "secret_reason"},
                "ALPH-3": {"phase": "stalled", "event_id": "evt-alpha-stalled", "event_status": "closed", "close_reason": "idle_timeout"},
                "ALPH-4": {"phase": "event_created", "event_id": "evt-unavail-4"},
                "ALPH-5": {"phase": "event_created", "event_id": "evt-absent-5"},
            },
            lookup_map={
                "evt-beta-stalled": _found(foreign_stalled),
                "evt-alpha-stalled": _found(own_stalled),
                "evt-unavail-4": UNAVAILABLE_RESULT,
                "evt-absent-5": ABSENT_RESULT,
            },
        )
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb

        iam_env = {**_ENV, "IAM_ENABLED": "true", "IAM_ENFORCE_ONBOARDING": "true"}
        try:
            with patch.dict(os.environ, iam_env, clear=True), patch(
                "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.get("/jira/missions", headers={"Authorization": "Bearer valid"})
        finally:
            await redis.aclose()
            reset_iam_runtime()

        assert resp.status_code == 200
        by_key = {r["key"]: r for r in resp.json()}

        assert by_key["ALPH-2"]["phase"] == "stalled"
        assert by_key["ALPH-2"]["event_id"] is None
        assert by_key["ALPH-2"]["event_status"] is None
        assert by_key["ALPH-2"]["close_reason"] is None

        assert by_key["ALPH-3"]["phase"] == "stalled"
        assert by_key["ALPH-3"]["event_id"] == "evt-alpha-stalled"
        assert by_key["ALPH-3"]["event_status"] == "closed"
        assert by_key["ALPH-3"]["close_reason"] == "idle_timeout"

        assert by_key["ALPH-4"]["phase"] == "executing"
        assert by_key["ALPH-4"]["event_id"] is None

        assert by_key["ALPH-5"]["phase"] == "stalled"
        assert by_key["ALPH-5"]["event_id"] is None
        assert by_key["ALPH-5"]["close_reason"] == "event_missing"

    def test_m8_list_missions_truth_table_edge_cases(self, monkeypatch):
        """Truth-table edges: Planning overrides stalled/event_created, waiting_approval overrides stalled,
        and empty event_id resolves with/without a live event."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        ev_wait = _make_event_doc("evt-wait-edge", issue_key="PROJ-E3", status=EventStatus.WAITING_APPROVAL)
        ev_live = _make_event_doc("evt-live-empty", issue_key="PROJ-E5", status=EventStatus.ACTIVE)

        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot([
                _make_snapshot_item("PROJ-E1", status="Planning"),
                _make_snapshot_item("PROJ-E2", status="Planning"),
                _make_snapshot_item("PROJ-E3", status="To Do"),
                _make_snapshot_item("PROJ-E4", status="To Do"),
                _make_snapshot_item("PROJ-E5", status="To Do"),
            ]),
            states={
                "PROJ-E1": {"phase": "stalled", "close_reason": "timeout"},
                "PROJ-E2": {"phase": "event_created", "event_id": "evt-old"},
                "PROJ-E3": {"phase": "stalled", "close_reason": "timeout"},
                "PROJ-E4": {"phase": "event_created", "event_id": ""},
                "PROJ-E5": {"phase": "event_created", "event_id": ""},
            },
            active_events={"evt-wait-edge": ev_wait, "evt-live-empty": ev_live},
        )
        client = _make_test_client(bb)

        with patch.dict(os.environ, _ENV, clear=True), patch(
            "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
        ):
            resp = client.get("/jira/missions")

        assert resp.status_code == 200
        by_key = {r["key"]: r for r in resp.json()}
        assert by_key["PROJ-E1"]["phase"] == "analyzed"
        assert by_key["PROJ-E2"]["phase"] == "analyzed"
        assert by_key["PROJ-E3"]["phase"] == "waiting_approval"
        assert by_key["PROJ-E3"]["event_id"] == "evt-wait-edge"
        assert by_key["PROJ-E4"]["phase"] == "stalled"
        assert by_key["PROJ-E4"]["close_reason"] == "missing_event_id"
        assert by_key["PROJ-E5"]["phase"] == "executing"
        assert by_key["PROJ-E5"]["event_id"] == "evt-live-empty"

    @pytest.mark.asyncio
    async def test_m8_list_missions_hides_foreign_live_event_on_todo(self, monkeypatch):
        """Foreign live active event matching ALPH-6 on To Do is hidden and row derives queued_wip."""
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(
            auth,
            "_validate_jwt",
            lambda _tok: {"sub": "a@example.com", "email": "a@example.com", "name": "Alpha", "groups": []},
        )

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="a@example.com", display_name="Alpha", full_name="Alpha")
        await repo.complete_onboarding(email="a@example.com", data=OnboardingInput(display_name="Alpha", ai_governance_ack=True))
        await repo.create_team(slug="alpha", name="Alpha", idp_groups=[], actor_email="pa@example.com")
        await repo.upsert_membership(team_slug="alpha", user_email="a@example.com", role="member", source="manual", actor_email="pa@example.com")
        await repo.create_binding(team_slug="alpha", resource_type="jira_project", resource_key="ALPH", actor_email="pa@example.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        foreign_live = _make_event_doc(
            "evt-beta-live-6", issue_key="ALPH-6", status=EventStatus.ACTIVE,
            workspace_scope="team", workspace_id="team:beta", team_id="beta",
        )
        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot([_make_snapshot_item("ALPH-6", status="To Do")]),
            states={},
            active_events={"evt-beta-live-6": foreign_live},
        )
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb

        iam_env = {**_ENV, "IAM_ENABLED": "true", "IAM_ENFORCE_ONBOARDING": "true"}
        try:
            with patch.dict(os.environ, iam_env, clear=True), patch(
                "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.get("/jira/missions", headers={"Authorization": "Bearer valid"})
        finally:
            await redis.aclose()
            reset_iam_runtime()

        assert resp.status_code == 200
        rows = resp.json()
        assert len(rows) == 1
        assert rows[0]["phase"] == "queued_wip"
        assert rows[0]["event_id"] is None
        assert rows[0]["event_status"] is None


# =============================================================================
# Step 5 ATDD Tests — T-9 (Hardened Operator Mutations)
# =============================================================================


class TestStep5T9HardenedMutations:
    """Layer 1: T-9 — Flat 409s, assignee-before-transition, zero-comment reanalyze, dismiss, retry, debounce, lock."""

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss", "retry"))
    @pytest.mark.parametrize("via_index", (False, True))
    def test_step5_t9_mutations_return_flat_409_on_active_event(self, monkeypatch, action: str, via_index: bool):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-{100 + (10 if via_index else 0) + ('approve', 'reanalyze', 'dismiss', 'retry').index(action)}"
        ev = _make_event_doc(f"evt-{key.lower()}", issue_key=key, status=EventStatus.WAITING_APPROVAL)
        state = None if via_index else {"phase": "event_created", "event_id": ev.id}
        bb = _make_mock_bb(state=state, active_events={ev.id: ev})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(status_name=_action_status(action), call_log=call_log)

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/{action}")

        assert resp.status_code == 409
        assert resp.json() == {"detail": "active_event_in_progress", "event_id": ev.id}
        assert not [c for c in call_log if c[0] in ("PUT", "POST")]

    @pytest.mark.parametrize(
        ("action", "jira_status", "state", "expected_code", "key"),
        [
            ("approve", "In Progress", None, 409, "PROJ-201"),
            ("reanalyze", "To Do", None, 409, "PROJ-202"),
            ("retry", "Planning", {"phase": "analyzed"}, 409, "PROJ-203"),
            ("retry", "Planning", {"phase": "stalled", "analysis": "cached"}, 200, "PROJ-204"),
        ],
    )
    def test_step5_t9_mutations_return_flat_409_on_wrong_jira_status(
        self, monkeypatch, action: str, jira_status: str, state: dict | None, expected_code: int, key: str,
    ):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state=state)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(status_name=jira_status, call_log=call_log)

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/{action}")

        assert resp.status_code == expected_code
        body = resp.json()
        if expected_code == 409:
            assert body.get("detail") == "invalid_mission_status"
            assert isinstance(body.get("detail"), str)
            assert not [c for c in call_log if c[0] in ("PUT", "POST")]

    @pytest.mark.parametrize("initial_assignee", (None, "other-user-999"))
    def test_step5_t9_approve_assigns_before_transition_handles_204_patches_snapshot_and_wakes(
        self, monkeypatch, initial_assignee: str | None,
    ):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = "PROJ-301" if initial_assignee is None else "PROJ-302"
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "ready"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(
            status_name="Planning",
            assignee_id=initial_assignee,
            put_status_code=204,
            put_no_json=True,
            call_log=call_log,
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/approve")

        assert resp.status_code == 200
        assignee_idx = next(i for i, (m, u) in enumerate(call_log) if m == "PUT" and u.endswith("/assignee"))
        transition_idx = next(i for i, (m, u) in enumerate(call_log) if m == "POST" and u.endswith("/transitions"))
        assert assignee_idx < transition_idx
        hh.patch_jira_mission_in_snapshot.assert_awaited_once()
        hh.trigger_poll.assert_called_once()

    def test_step5_t9_reanalyze_requires_bot_assignee_stamps_nonce_zero_comment_and_wakes(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        # Subcase A: non-bot assignee rejected with flat 409, zero writes, zero comments
        bb_a = _make_mock_bb(state={"phase": "analyzed", "analysis": "prior plan", "last_comment_id": "42"})
        hh_a = _make_fake_hh()
        calls_a: list[tuple[str, str]] = []
        client_a = _make_test_client(bb_a, hh=hh_a)
        with patch.dict(os.environ, _ENV, clear=True), patch(
            "httpx.AsyncClient", return_value=_mock_jira_http_client(status_name="Planning", assignee_id="human-999", call_log=calls_a)
        ):
            r_a = client_a.post("/jira/missions/PROJ-401/reanalyze")
        assert r_a.status_code == 409
        assert isinstance(r_a.json().get("detail"), str)
        bb_a.set_jira_mission_state.assert_not_awaited()
        assert not [c for c in calls_a if c[0] == "POST" and "comment" in c[1]]

        # Subcase B: bot-assigned Planning issue stamps phase + op_nonce, preserves prior analysis, zero Jira comment
        bb_b = _make_mock_bb(state={"phase": "analyzed", "analysis": "prior plan", "last_comment_id": "42"})
        hh_b = _make_fake_hh()
        calls_b: list[tuple[str, str]] = []
        client_b = _make_test_client(bb_b, hh=hh_b)
        with patch.dict(os.environ, _ENV, clear=True), patch(
            "httpx.AsyncClient", return_value=_mock_jira_http_client(status_name="Planning", assignee_id="bot-acct-123", call_log=calls_b)
        ):
            r_b = client_b.post("/jira/missions/PROJ-402/reanalyze")
        assert r_b.status_code == 200
        assert not [c for c in calls_b if c[0] == "POST" and "comment" in c[1]]
        bb_b.set_jira_mission_state.assert_awaited_once()
        stamped_key, stamped_state = bb_b.set_jira_mission_state.await_args.args[:2]
        assert stamped_key == "PROJ-402"
        assert stamped_state["phase"] == "reanalyze_requested"
        assert stamped_state.get("op_nonce")
        assert stamped_state["analysis"] == "prior plan"
        assert stamped_state["last_comment_id"] == "42"
        hh_b.patch_jira_mission_in_snapshot.assert_not_awaited()
        hh_b.trigger_poll.assert_called_once()

    def test_step5_t9_dismiss_removes_label_clears_state_sets_tombstone_and_evicts_snapshot(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="Planning", labels=["darwin", "keep-me"])

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-501/dismiss")

        assert resp.status_code == 200
        put_calls = [c for c in http_client.put.await_args_list]
        assert len(put_calls) == 1
        assert put_calls[0].kwargs["json"]["fields"]["labels"] == ["keep-me"]
        bb.clear_jira_mission_state.assert_awaited_once_with("PROJ-501")
        bb.set_jira_mission_dismissed.assert_awaited_once()
        dismiss_call = bb.set_jira_mission_dismissed.await_args
        assert dismiss_call.args[0] == "PROJ-501"
        ttl_arg = dismiss_call.kwargs.get("ttl_seconds", dismiss_call.args[1] if len(dismiss_call.args) > 1 else None)
        assert ttl_arg == 1800
        hh.dismiss_jira_mission_in_snapshot.assert_awaited_once_with("PROJ-501")

    def test_step5_t9_retry_aligns_assignee_preserves_analysis_strips_stale_fields_clears_tombstones_and_wakes(
        self, monkeypatch,
    ):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        prior_state = {
            "phase": "stalled",
            "analysis": "cached analysis",
            "last_comment_id": "77",
            "event_id": "evt-old",
            "close_reason": "timeout",
            "stalled_at": 1234.0,
            "duplicate_retried": True,
            "plan_failures": 2,
        }
        bb = _make_mock_bb(state=prior_state)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(
            status_name="In Progress",
            assignee_id=None,
            put_status_code=204,
            put_no_json=True,
            call_log=call_log,
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-601/retry")

        assert resp.status_code == 200
        assignee_idx = next(i for i, (m, u) in enumerate(call_log) if m == "PUT" and u.endswith("/assignee"))
        transition_idx = next(i for i, (m, u) in enumerate(call_log) if m == "POST" and u.endswith("/transitions"))
        assert assignee_idx < transition_idx
        assert bb.set_jira_mission_state.await_count == 2
        pre_state = bb.set_jira_mission_state.await_args_list[0].args[1]
        new_state = bb.set_jira_mission_state.await_args_list[1].args[1]
        assert isinstance(pre_state.get("op_nonce"), str) and pre_state["op_nonce"]
        assert new_state["phase"] == "analyzed"
        assert new_state["analysis"] == "cached analysis"
        assert new_state["last_comment_id"] == "77"
        assert new_state["op_nonce"] != pre_state["op_nonce"]
        for stripped in ("event_id", "close_reason", "stalled_at", "duplicate_retried", "plan_failures"):
            assert stripped not in new_state
        bb.clear_jira_mission_dismissed.assert_awaited_once_with("PROJ-601")
        hh.clear_dismissed.assert_called_once_with("jira", "PROJ-601")
        hh.patch_jira_mission_in_snapshot.assert_awaited_once_with("PROJ-601", status="To Do")
        hh.trigger_poll.assert_called_once()

    def test_step5_t9_debounce_returns_202_and_is_bounded_at_1024(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="Planning")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            r1 = client.post("/jira/missions/PROJ-700/approve")
            r2 = client.post("/jira/missions/PROJ-700/approve")

        assert r1.status_code == 200
        assert r2.status_code == 202
        assert r2.json() == {"status": "debounced", "key": "PROJ-700", "debounced": True}

        from src.routes import headhunter_operator_helpers as helpers

        bounded_map: dict[tuple[str, str], float] = {}
        assert hasattr(helpers, "record_bounded_debounce") or hasattr(helpers, "check_and_record_debounce")
        fn = getattr(helpers, "record_bounded_debounce", None) or getattr(helpers, "check_and_record_debounce")
        for i in range(1100):
            fn(bounded_map, ("approve", f"PROJ-{i}"), max_entries=1024)
        assert len(bounded_map) <= 1024

    def test_step5_t9_poll_lock_contention_returns_flat_409_with_retry_after(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed"})
        hh = _make_fake_hh()
        hh._poll_lock = MagicMock()
        hh._poll_lock.acquire = AsyncMock(side_effect=asyncio.TimeoutError())
        hh._poll_lock.release = MagicMock()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="Planning")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-701/reanalyze")

        assert resp.status_code == 409
        assert resp.headers.get("Retry-After") == "5"
        assert isinstance(resp.json().get("detail"), str)

    @pytest.mark.parametrize("put_status", (403, 500))
    def test_step5_t9_assignee_put_failure_aborts_transition(self, monkeypatch, put_status: int):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-71{put_status % 10}"
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "ready"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(
            status_name="Planning",
            assignee_id=None,
            put_status_code=put_status,
            call_log=call_log,
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/approve")

        assert resp.status_code == 502
        assert any(m == "PUT" and u.endswith("/assignee") for m, u in call_log)
        assert not any(m == "POST" and u.endswith("/transitions") for m, u in call_log)
        hh.patch_jira_mission_in_snapshot.assert_not_awaited()
        hh.trigger_poll.assert_not_called()

    def test_step5_t9_retry_without_analysis_clears_state_and_skips_transition_when_todo(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "stalled", "analysis": None, "event_id": "evt-old", "op_nonce": "old-nonce"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(
            status_name="To Do",
            assignee_id="bot-acct-123",
            call_log=call_log,
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-720/retry")

        assert resp.status_code == 200
        bb.clear_jira_mission_state.assert_not_awaited()
        assert bb.set_jira_mission_state.await_count == 2
        pre_state = bb.set_jira_mission_state.await_args_list[0].args[1]
        saved_key, saved_state = bb.set_jira_mission_state.await_args_list[1].args[:2]
        assert saved_key == "PROJ-720"
        assert isinstance(saved_state, dict)
        assert saved_state.get("op_nonce")
        assert pre_state.get("op_nonce") and pre_state["op_nonce"] != "old-nonce"
        assert saved_state["op_nonce"] != "old-nonce"
        assert saved_state["op_nonce"] != pre_state["op_nonce"]
        assert "event_id" not in saved_state
        assert not any(m == "POST" and u.endswith("/transitions") for m, u in call_log)
        hh.trigger_poll.assert_called_once()

    def test_step5_t9_debounce_202_no_writes_and_cross_action_isolation(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(
            status_name="Planning",
            assignee_id="bot-acct-123",
            call_log=call_log,
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            r_approve_1 = client.post("/jira/missions/PROJ-730/approve")
            writes_after_first = len([c for c in call_log if c[0] in ("PUT", "POST")])
            set_calls_before = bb.set_jira_mission_state.await_count
            r_approve_2 = client.post("/jira/missions/PROJ-730/approve")
            writes_after_debounced = len([c for c in call_log if c[0] in ("PUT", "POST")])
            set_calls_after_debounced = bb.set_jira_mission_state.await_count
            r_reanalyze = client.post("/jira/missions/PROJ-730/reanalyze")

        assert r_approve_1.status_code == 200
        assert r_approve_2.status_code == 202
        assert writes_after_debounced == writes_after_first
        assert set_calls_after_debounced == set_calls_before
        assert r_reanalyze.status_code == 200

    def test_step5_t8_closed_mission_reads_close_reason_from_close_turn_evidence(self, monkeypatch):
        """R2-1: _derive_mission_row reads close_reason from close turn .evidence."""
        from src.models import ConversationTurn

        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        closed_ev = _make_event_doc("evt-proj-740", issue_key="PROJ-740", status=EventStatus.CLOSED)
        closed_ev.conversation = [
            ConversationTurn(turn=1, actor="brain", action="triage", evidence=None),
            ConversationTurn(turn=2, actor="brain", action="close", evidence="idle_timeout"),
        ]
        bb = _StubJiraBlackboard(
            snapshot=_make_snapshot([_make_snapshot_item("PROJ-740", status="To Do")]),
            states={"PROJ-740": {"phase": "event_created", "event_id": "evt-proj-740"}},
            lookup_map={"evt-proj-740": _found(closed_ev)},
        )
        client = _make_test_client(bb)

        with patch.dict(os.environ, _ENV, clear=True), patch(
            "httpx.AsyncClient", side_effect=AssertionError("GET /jira/missions must make 0 outbound HTTP calls")
        ):
            resp = client.get("/jira/missions")

        assert resp.status_code == 200
        rows = resp.json()
        assert len(rows) == 1
        assert rows[0]["phase"] == "stalled"
        assert rows[0]["close_reason"] == "idle_timeout"

    @pytest.mark.asyncio
    async def test_step5_t9_cross_tenant_409_omits_foreign_event_id(self, monkeypatch):
        """R5-2: 409 active_event_in_progress omits event_id when caller lacks tenant view access."""
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.onboarding_models import OnboardingInput
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(
            auth,
            "_validate_jwt",
            lambda _tok: {"sub": "a@example.com", "email": "a@example.com", "name": "Alpha", "groups": []},
        )

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="pa@example.com", display_name="PA", full_name="PA", is_platform_admin=True, is_platform_admin_source="bootstrap")
        await repo.upsert_jit_user(email="a@example.com", display_name="Alpha", full_name="Alpha")
        await repo.complete_onboarding(email="a@example.com", data=OnboardingInput(display_name="Alpha", ai_governance_ack=True))
        await repo.create_team(slug="alpha", name="Alpha", idp_groups=[], actor_email="pa@example.com")
        await repo.upsert_membership(team_slug="alpha", user_email="a@example.com", role="maintainer", source="manual", actor_email="pa@example.com")
        await repo.create_binding(team_slug="alpha", resource_type="jira_project", resource_key="ALPH", actor_email="pa@example.com")

        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        foreign_evt = _make_event_doc(
            "evt-beta-private",
            issue_key="ALPH-750",
            status=EventStatus.ACTIVE,
            workspace_scope="team",
            workspace_id="team:beta",
            team_id="beta",
        )
        bb = _make_mock_bb(
            state={"phase": "event_created", "event_id": "evt-beta-private"},
            active_events={"evt-beta-private": foreign_evt},
        )
        hh = _make_fake_hh()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb
        brain = MagicMock()
        brain.agents = {"_headhunter": hh}
        app.dependency_overrides[get_brain] = lambda: brain

        iam_env = {**_ENV, "IAM_ENABLED": "true", "IAM_ENFORCE_ONBOARDING": "true"}
        try:
            with patch.dict(os.environ, iam_env, clear=True), patch(
                "httpx.AsyncClient", return_value=_mock_jira_http_client(status_name="Planning")
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post("/jira/missions/ALPH-750/approve", headers={"Authorization": "Bearer valid"})
        finally:
            await redis.aclose()
            reset_iam_runtime()

        assert resp.status_code == 409
        body = resp.json()
        assert body.get("detail") == "active_event_in_progress"
        assert "event_id" not in body
        assert "evt-beta-private" not in resp.text

    def test_c4_8_retry_does_not_overwrite_concurrent_event_created_state(self, monkeypatch):
        """C4-8: retry_mission re-reads state under post-HTTP lock and must not clobber event_created."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        initial_state = {"phase": "stalled", "analysis": "cached", "op_nonce": "n1"}
        concurrent_state = {"phase": "event_created", "event_id": "evt-race-760", "op_nonce": "n2"}
        bb = _make_mock_bb(state=initial_state)
        bb.get_jira_mission_state = AsyncMock(side_effect=[initial_state, concurrent_state])
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-760/retry")

        assert resp.status_code == 409
        # M2: pre-HTTP op_nonce bump ran once; post-HTTP commit was skipped due to concurrent event_created
        assert bb.set_jira_mission_state.await_count == 1
        assert bb.set_jira_mission_state.await_args.args[1]["phase"] == "stalled"
        bb.clear_jira_mission_state.assert_not_awaited()

    def test_m8_retry_unchanged_nonce_with_new_event_id_returns_409_active_event(self, monkeypatch):
        """M8: new_active_event returns 409 active_event_in_progress even when op_nonce is unchanged."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        initial_state = {"phase": "stalled", "analysis": "cached", "op_nonce": "same-nonce"}
        concurrent_state = {"phase": "event_created", "event_id": "evt-new-762", "op_nonce": "same-nonce"}
        bb = _make_mock_bb(state=initial_state)
        bb.get_jira_mission_state = AsyncMock(side_effect=[initial_state, concurrent_state])
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-762/retry")

        assert resp.status_code == 409
        assert resp.json().get("detail") == "active_event_in_progress"
        # M2: pre-HTTP op_nonce bump ran once; post-HTTP commit was skipped
        assert bb.set_jira_mission_state.await_count == 1
        assert bb.set_jira_mission_state.await_args.args[1]["phase"] == "stalled"
        bb.clear_jira_mission_state.assert_not_awaited()

    def test_m8_debounce_rolls_back_on_redis_or_upstream_error(self, monkeypatch):
        """M8: Failed Redis state write or failed upstream Jira mutation rolls back the debounce slot."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        # Subcase A: Redis error before Jira mutation releases debounce slot
        bb_a = _make_mock_bb(state={"phase": "analyzed", "analysis": "ready"})
        bb_a.set_jira_mission_state = AsyncMock(side_effect=[RedisError("transient redis"), None])
        client_a = _make_test_client(bb_a, hh=_make_fake_hh())
        http_a = _mock_jira_http_client(status_name="Planning", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_a):
            r_err = client_a.post("/jira/missions/PROJ-770/approve")
            r_ok = client_a.post("/jira/missions/PROJ-770/approve")

        assert r_err.status_code == 503
        assert r_ok.status_code == 200

        # Subcase B: Upstream Jira PUT failure releases debounce slot
        bb_b = _make_mock_bb(state={"phase": "analyzed", "analysis": "ready"})
        client_b = _make_test_client(bb_b, hh=_make_fake_hh())
        http_fail = _mock_jira_http_client(status_name="Planning", assignee_id=None, put_status_code=500)
        http_ok = _mock_jira_http_client(status_name="Planning", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", side_effect=[http_fail, http_ok]):
            r_fail = client_b.post("/jira/missions/PROJ-771/approve")
            r_retry = client_b.post("/jira/missions/PROJ-771/approve")

        assert r_fail.status_code == 502
        assert r_retry.status_code == 200

    def test_retry_succeeds_when_stale_event_created_state_unchanged_across_http(self, monkeypatch):
        """retry_mission does not return false 409 when pre- and post-HTTP hold the same stale event_created."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        stale_state = {
            "phase": "event_created",
            "event_id": "evt-stale-761",
            "op_nonce": "n1",
            "analysis": "cached",
            "last_comment_id": "c-761",
        }
        bb = _make_mock_bb(state=stale_state, active_events={})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-761/retry")

        assert resp.status_code == 200
        assert resp.json() == {"status": "retried", "key": "PROJ-761"}
        assert bb.set_jira_mission_state.await_count == 2
        saved_state = bb.set_jira_mission_state.await_args_list[1].args[1]
        assert saved_state["phase"] == "analyzed"
        assert saved_state["analysis"] == "cached"
        assert saved_state["last_comment_id"] == "c-761"
        assert "event_id" not in saved_state

    def test_dismiss_sets_tombstone_before_clearing_state(self, monkeypatch):
        """dismiss_mission calls set_jira_mission_dismissed before clear_jira_mission_state."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        call_order: list[str] = []
        bb = _make_mock_bb(state={"phase": "analyzed"})
        bb.set_jira_mission_dismissed = AsyncMock(side_effect=lambda *_a, **_kw: call_order.append("set_dismissed"))
        bb.clear_jira_mission_state = AsyncMock(side_effect=lambda *_a, **_kw: call_order.append("clear_state"))
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="Planning", labels=["darwin"])

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-502/dismiss")

        assert resp.status_code == 200
        assert call_order == ["set_dismissed", "clear_state"]

    @pytest.mark.parametrize("terminal_status", ("Done", "Closed"))
    def test_retry_rejects_terminal_jira_status_even_when_stalled(self, monkeypatch, terminal_status: str):
        """retry_mission rejects terminal Jira statuses with 409 even when Redis phase is stalled."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "stalled", "analysis": "cached"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name=terminal_status, assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-602/retry")

        assert resp.status_code == 409
        assert resp.json().get("detail") == "invalid_mission_status"
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()
        hh.patch_jira_mission_in_snapshot.assert_not_awaited()
        hh.trigger_poll.assert_not_called()

    def test_retry_returns_409_without_waking_when_cas_returns_false(self, monkeypatch):
        """M2: retry_mission returns 409 without mutating Jira or waking poller when pre-HTTP CAS fails."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "stalled", "analysis": "cached", "op_nonce": "n1"})
        bb.cas_set_jira_mission_state = AsyncMock(return_value=False)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-603/retry")

        assert resp.status_code == 409
        assert resp.json() == {"detail": "mission_state_changed"}
        bb.cas_set_jira_mission_state.assert_awaited_once()
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()
        bb.clear_jira_mission_dismissed.assert_not_awaited()
        hh.patch_jira_mission_in_snapshot.assert_not_awaited()
        hh.trigger_poll.assert_not_called()

    def test_retry_returns_409_on_op_nonce_mismatch_with_unchanged_phase(self, monkeypatch):
        """F7a + M2: retry_mission returns 409 mission_state_changed when post-HTTP op_nonce mismatches bumped pre-HTTP nonce."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        pre_state = {"phase": "stalled", "analysis": "cached", "op_nonce": "n1"}
        post_state = {"phase": "stalled", "analysis": "cached", "op_nonce": "n2"}
        bb = _make_mock_bb(state=pre_state)
        bb.get_jira_mission_state = AsyncMock(side_effect=[dict(pre_state), dict(post_state)])
        bb.cas_set_jira_mission_state = AsyncMock(return_value=True)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-605/retry")

        assert resp.status_code == 409
        assert resp.json().get("detail") == "mission_state_changed"
        bb.set_jira_mission_state.assert_not_awaited()
        # Pre-HTTP CAS succeeded once; post-HTTP CAS was NOT called due to nonce mismatch
        bb.cas_set_jira_mission_state.assert_awaited_once()
        assert bb.cas_set_jira_mission_state.await_args.kwargs.get("clear_dismissed") is False
        bb.clear_jira_mission_dismissed.assert_not_awaited()
        hh.patch_jira_mission_in_snapshot.assert_not_awaited()
        hh.trigger_poll.assert_not_called()

    def test_retry_with_cached_analysis_writes_fresh_op_nonce(self, monkeypatch):
        """F7b + M2: retry_mission with cached analysis bumps op_nonce pre-HTTP and writes a distinct fresh op_nonce post-HTTP."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        prior_state = {
            "phase": "stalled",
            "analysis": "cached plan",
            "op_nonce": "old-nonce",
            "last_comment_id": "c-606",
        }
        bb = _make_mock_bb(state=prior_state)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-606/retry")

        assert resp.status_code == 200
        assert resp.json() == {"status": "retried", "key": "PROJ-606"}
        assert bb.set_jira_mission_state.await_count == 2
        pre_bumped = bb.set_jira_mission_state.await_args_list[0].args[1]
        saved_state = bb.set_jira_mission_state.await_args_list[1].args[1]
        assert isinstance(pre_bumped["op_nonce"], str) and bool(pre_bumped["op_nonce"].strip())
        assert pre_bumped["op_nonce"] != "old-nonce"
        assert saved_state["phase"] == "analyzed"
        assert saved_state["analysis"] == "cached plan"
        assert saved_state["last_comment_id"] == "c-606"
        assert isinstance(saved_state["op_nonce"], str) and bool(saved_state["op_nonce"].strip())
        assert saved_state["op_nonce"] != "old-nonce"
        assert saved_state["op_nonce"] != pre_bumped["op_nonce"]

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss", "retry"))
    def test_m2_pre_http_cas_conflict_returns_409_zero_mutations_and_rolls_back_debounce(
        self, monkeypatch, action: str
    ):
        """M2: Pre-HTTP CAS failure returns 409 mission_state_changed, skips mutating HTTP, and rolls back debounce."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-80{('approve', 'reanalyze', 'dismiss', 'retry').index(action)}"
        state_box: list[dict] = [{"phase": "analyzed", "analysis": "cached", "op_nonce": "n-init"}]
        bb = _make_mock_bb()

        async def _get_st(_k: str):
            return dict(state_box[0])

        cas_outcomes = [False, True, True]

        async def _cas(_k: str, _expected: str | None, new_state: dict, **_kw):
            ok = cas_outcomes.pop(0)
            if ok:
                state_box[0] = dict(new_state)
            return ok

        bb.get_jira_mission_state = AsyncMock(side_effect=_get_st)
        bb.cas_set_jira_mission_state = AsyncMock(side_effect=_cas)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            assignee_id="bot-acct-123",
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            r1 = client.post(f"/jira/missions/{key}/{action}")
            assert r1.status_code == 409
            assert r1.json() == {"detail": "mission_state_changed"}
            http_client.put.assert_not_awaited()
            http_client.post.assert_not_awaited()
            bb.cas_set_jira_mission_state.assert_awaited_once()

            # Debounce was rolled back -> immediate retry proceeds (not 202)
            r2 = client.post(f"/jira/missions/{key}/{action}")
            assert r2.status_code == 200

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss"))
    @pytest.mark.parametrize("initial_phase", ("analyzed", "event_created"))
    def test_f5_pre_http_cas_forbid_phases_and_blocks_http_on_event_created_conflict(
        self, monkeypatch, action: str, initial_phase: str
    ):
        """F5: Pre-HTTP CAS passes forbid_phases=('event_created',) unless phase is already event_created; False blocks HTTP."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-90{('approve', 'reanalyze', 'dismiss').index(action)}"
        bb = _make_mock_bb(state={"phase": initial_phase, "analysis": "cached", "op_nonce": "n-1"})
        cas_kwargs_seen: list[dict[str, Any]] = []

        async def _cas(_k: str, _expected: str | None, _new_state: dict, **kwargs):
            cas_kwargs_seen.append(dict(kwargs))
            return False

        bb.cas_set_jira_mission_state = AsyncMock(side_effect=_cas)
        bb.is_jira_mission_dismissed = AsyncMock(return_value=False)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            assignee_id="bot-acct-123",
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/{action}")

        assert resp.status_code == 409
        assert resp.json() == {"detail": "mission_state_changed"}
        assert len(cas_kwargs_seen) == 1
        expected_forbid = () if initial_phase == "event_created" else ("event_created",)
        assert cas_kwargs_seen[0].get("forbid_phases") == expected_forbid
        assert "ignore_dismissed" in cas_kwargs_seen[0]
        assert cas_kwargs_seen[0]["ignore_dismissed"] is False
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss"))
    async def test_m6_dismissed_tombstone_blocks_mutation_with_real_blackboard_cas(
        self, monkeypatch, action: str
    ):
        """M6: Real BlackboardState CAS rejects approve/reanalyze/dismiss when dismissed tombstone is active."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        key = f"PROJ-91{('approve', 'reanalyze', 'dismiss').index(action)}"
        hh = _make_fake_hh()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb
        brain = MagicMock()
        brain.agents = {"_headhunter": hh}
        app.dependency_overrides[get_brain] = lambda: brain
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            assignee_id="bot-acct-123",
        )
        try:
            await bb.set_jira_mission_state(
                key,
                {"phase": "analyzed", "analysis": "cached plan", "op_nonce": "n-active"},
                ttl_seconds=604800,
            )
            await bb.set_jira_mission_dismissed(key, ttl_seconds=1800)
            with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(f"/jira/missions/{key}/{action}")
            assert resp.status_code == 409
            assert resp.json() == {"detail": "mission_dismissed"}
            http_client.put.assert_not_awaited()
            http_client.post.assert_not_awaited()
            # Mission state must remain intact
            saved = await bb.get_jira_mission_state(key)
            assert saved is not None and saved["op_nonce"] == "n-active"
        finally:
            await fake_redis.aclose()

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss"))
    def test_l15_is_dismissed_redis_error_after_cas_miss_returns_503(self, monkeypatch, action: str):
        """L15: RedisError during is_jira_mission_dismissed check after CAS miss returns 503."""
        from redis.exceptions import RedisError

        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-93{('approve', 'reanalyze', 'dismiss').index(action)}"
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached", "op_nonce": "n-1"})
        bb.cas_set_jira_mission_state = AsyncMock(return_value=False)
        bb.is_jira_mission_dismissed = AsyncMock(side_effect=RedisError("redis blip"))
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            assignee_id="bot-acct-123",
        )
        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/{action}")
        assert resp.status_code == 503
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()

    @pytest.mark.parametrize("initial_phase", ("stalled", "event_created"))
    def test_l15_retry_post_http_cas_forbid_phases(self, monkeypatch, initial_phase: str):
        """L15: retry post-HTTP CAS forbids 'event_created' unless prior phase was already 'event_created'."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        state = {"phase": initial_phase, "analysis": "cached", "op_nonce": "n-0"}
        if initial_phase == "event_created":
            state["event_id"] = "evt-old"
        bb = _make_mock_bb(state=state)
        bb.get_event = AsyncMock(return_value=None)
        bb.get_active_events_with_status = AsyncMock(return_value={})
        cas_calls: list[dict[str, Any]] = []
        current_state = dict(state)

        async def _get_state(_k: str):
            return dict(current_state)

        async def _cas(_k: str, expected_nonce: str | None, new_state: dict, **kwargs):
            cas_calls.append(dict(kwargs))
            if current_state.get("op_nonce") != expected_nonce:
                return False
            current_state.clear()
            current_state.update(new_state)
            return True

        bb.get_jira_mission_state = AsyncMock(side_effect=_get_state)
        bb.cas_set_jira_mission_state = AsyncMock(side_effect=_cas)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name="To Do",
            assignee_id="bot-acct-123",
        )
        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-940/retry")
        assert resp.status_code == 200
        assert len(cas_calls) == 2
        expected_forbid = () if initial_phase == "event_created" else ("event_created",)
        assert cas_calls[0].get("forbid_phases") == expected_forbid
        assert cas_calls[1].get("forbid_phases") == expected_forbid
        assert cas_calls[1].get("ignore_dismissed") is True

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss"))
    def test_l6_cas_false_when_dismissed_returns_409_mission_dismissed_and_rolls_back_debounce(
        self, monkeypatch, action: str
    ):
        """L6: Pre-HTTP CAS miss with dismissed tombstone returns 409 mission_dismissed, rolls back debounce, zero HTTP writes."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-92{('approve', 'reanalyze', 'dismiss').index(action)}"
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached", "op_nonce": "n-1"})
        cas_outcomes = [False, False]
        dismissed_outcomes = [True, False]

        async def _cas(_k: str, _expected: str | None, _new_state: dict, **_kw):
            return cas_outcomes.pop(0)

        async def _is_dismissed(_k: str):
            return dismissed_outcomes.pop(0)

        bb.cas_set_jira_mission_state = AsyncMock(side_effect=_cas)
        bb.is_jira_mission_dismissed = AsyncMock(side_effect=_is_dismissed)
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            assignee_id="bot-acct-123",
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            r1 = client.post(f"/jira/missions/{key}/{action}")
            assert r1.status_code == 409
            assert r1.json() == {"detail": "mission_dismissed"}
            http_client.put.assert_not_awaited()
            http_client.post.assert_not_awaited()

            # Debounce rolled back -> immediate retry hits CAS again (not 202) and non-dismissed returns mission_state_changed
            r2 = client.post(f"/jira/missions/{key}/{action}")
            assert r2.status_code == 409
            assert r2.json() == {"detail": "mission_state_changed"}

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss", "retry"))
    @pytest.mark.parametrize("disabled_val", ("false", "False", "0", "no", "off"))
    def test_l2_mutation_routes_return_503_when_jira_polling_disabled(
        self, monkeypatch, action: str, disabled_val: str
    ):
        """L2/L15: approve, reanalyze, dismiss, and retry return 503 for all falsy HEADHUNTER_JIRA_ENABLED values."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached", "op_nonce": "n-1"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            assignee_id="bot-acct-123",
        )

        with (
            patch.dict(os.environ, {**_ENV, "HEADHUNTER_JIRA_ENABLED": disabled_val}, clear=True),
            patch("httpx.AsyncClient", return_value=http_client),
        ):
            resp = client.post(f"/jira/missions/PROJ-950/{action}")

        assert resp.status_code == 503
        assert "disabled" in resp.json()["detail"].lower()
        http_client.get.assert_not_awaited()
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_m2_retry_preserves_dismissed_tombstone_on_http_failure_and_clears_on_success(
        self, monkeypatch
    ):
        """M2: retry passes ignore_dismissed=True, clear_dismissed=False pre-HTTP and clears tombstone post-HTTP."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        hh = _make_fake_hh()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb
        brain = MagicMock()
        brain.agents = {"_headhunter": hh}
        app.dependency_overrides[get_brain] = lambda: brain

        cas_calls: list[dict[str, Any]] = []
        real_cas = bb.cas_set_jira_mission_state

        async def _spy_cas(issue_key: str, expected_nonce: str | None, new_state: dict, **kwargs):
            cas_calls.append({"key": issue_key, "expected_nonce": expected_nonce, "kwargs": dict(kwargs)})
            return await real_cas(issue_key, expected_nonce, new_state, **kwargs)

        try:
            await bb.set_jira_mission_state(
                "PROJ-810",
                {"phase": "stalled", "analysis": "cached plan", "op_nonce": "n0"},
                ttl_seconds=604800,
            )
            await bb.set_jira_mission_dismissed("PROJ-810", ttl_seconds=1800)

            http_fail = _mock_jira_http_client(
                status_name="In Progress",
                assignee_id=None,
                put_status_code=500,
            )
            http_ok = _mock_jira_http_client(
                status_name="To Do",
                assignee_id="bot-acct-123",
            )
            with (
                patch.object(bb, "cas_set_jira_mission_state", side_effect=_spy_cas),
                patch.dict(os.environ, _ENV, clear=True),
                patch("httpx.AsyncClient", side_effect=[http_fail, http_ok]),
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    r_fail = await client.post("/jira/missions/PROJ-810/retry")
                    assert r_fail.status_code == 502
                    assert await bb.is_jira_mission_dismissed("PROJ-810") is True
                    assert len(cas_calls) == 1
                    assert cas_calls[0]["kwargs"].get("ignore_dismissed") is True
                    assert cas_calls[0]["kwargs"].get("clear_dismissed") is False

                    r_ok = await client.post("/jira/missions/PROJ-810/retry")
                    assert r_ok.status_code == 200
                    assert await bb.is_jira_mission_dismissed("PROJ-810") is False
                    assert len(cas_calls) == 3
                    assert cas_calls[1]["kwargs"].get("ignore_dismissed") is True
                    assert cas_calls[1]["kwargs"].get("clear_dismissed") is False
                    assert cas_calls[2]["kwargs"].get("ignore_dismissed") is True
                    assert cas_calls[2]["kwargs"].get("clear_dismissed") is not False
        finally:
            await fake_redis.aclose()

    def test_low1_retry_rejects_custom_done_status_category_without_http_mutations(self, monkeypatch):
        """LOW #1: Custom status name with statusCategory.key='done' returns 409 invalid_mission_status on retry."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "stalled", "analysis": "cached"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        http_client = _mock_jira_http_client(
            status_name="Shipped",
            status_category="done",
            assignee_id="bot-acct-123",
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-820/retry")

        assert resp.status_code == 409
        assert resp.json().get("detail") == "invalid_mission_status"
        assert resp.json().get("current_status") == "Shipped"
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()
        hh.patch_jira_mission_in_snapshot.assert_not_awaited()
        hh.trigger_poll.assert_not_called()

    @pytest.mark.asyncio
    async def test_retry_succeeds_on_tombstoned_mission_with_real_blackboard_cas(self, monkeypatch):
        """retry_mission with real BlackboardState clears dismissed tombstone atomically via CAS and returns 200."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        bb = BlackboardState(redis=fake_redis)
        prior_state = {
            "phase": "stalled",
            "analysis": "cached plan",
            "op_nonce": "old-nonce",
            "last_comment_id": "c-607",
        }
        hh = _make_fake_hh()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb
        brain = MagicMock()
        brain.agents = {"_headhunter": hh}
        app.dependency_overrides[get_brain] = lambda: brain
        http_client = _mock_jira_http_client(status_name="To Do", assignee_id="bot-acct-123")
        tombstone_seen_in_clear_call: list[bool] = []
        real_clear = bb.clear_jira_mission_dismissed

        async def _spy_clear(issue_key: str) -> None:
            tombstone_seen_in_clear_call.append(await bb.is_jira_mission_dismissed(issue_key))
            await real_clear(issue_key)

        try:
            await bb.set_jira_mission_state("PROJ-607", prior_state, ttl_seconds=604800)
            await bb.set_jira_mission_dismissed("PROJ-607", ttl_seconds=1800)
            with (
                patch.object(bb, "clear_jira_mission_dismissed", side_effect=_spy_clear),
                patch.dict(os.environ, _ENV, clear=True),
                patch("httpx.AsyncClient", return_value=http_client),
            ):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post("/jira/missions/PROJ-607/retry")

            assert resp.status_code == 200
            assert resp.json() == {"status": "retried", "key": "PROJ-607"}
            assert await bb.is_jira_mission_dismissed("PROJ-607") is False
            assert tombstone_seen_in_clear_call in ([], [False])
            saved_state = await bb.get_jira_mission_state("PROJ-607")
            assert saved_state is not None
            assert saved_state["phase"] == "analyzed"
            assert saved_state["analysis"] == "cached plan"
            assert saved_state["last_comment_id"] == "c-607"
            assert isinstance(saved_state["op_nonce"], str) and bool(saved_state["op_nonce"].strip())
            assert saved_state["op_nonce"] != "old-nonce"
            hh.clear_dismissed.assert_called_once_with("jira", "PROJ-607")
            hh.patch_jira_mission_in_snapshot.assert_awaited_once_with("PROJ-607", status="To Do")
            hh.trigger_poll.assert_called_once()
        finally:
            await fake_redis.aclose()

    @pytest.mark.parametrize("action", ("approve", "retry"))
    def test_fetch_live_jira_issue_returns_404_on_mismatched_key(self, monkeypatch, action: str):
        """approve/retry return 404 when Jira response body['key'] mismatches requested key."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached"})
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)

        async def _moved_get(_url, **_kwargs):
            r = MagicMock(is_success=True, status_code=200)
            r.json.return_value = {
                "key": "OTHER-999",
                "fields": {
                    "labels": ["darwin"],
                    "status": {"name": _action_status(action)},
                    "assignee": {"accountId": "bot-acct-123"},
                },
            }
            return r

        http_client = AsyncMock(get=AsyncMock(side_effect=_moved_get), put=AsyncMock(), post=AsyncMock())
        http_client.__aenter__ = AsyncMock(return_value=http_client)
        http_client.__aexit__ = AsyncMock(return_value=False)

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/PROJ-604/{action}")

        assert resp.status_code == 404
        http_client.put.assert_not_awaited()
        http_client.post.assert_not_awaited()
        bb.set_jira_mission_state.assert_not_awaited()


# =============================================================================
# Step 5 ATDD Tests — T-10 (Live Ownership Gate, Null-Safety, 502 Redaction, RBAC)
# =============================================================================


class TestStep5T10OwnershipNullSafetyRedactionAndRbac:
    """Layer 1: T-10 — Live B-1/S-1 label gate, null-safe fields, 502 redaction, bot_id 503, Redis 503, degraded IAM."""

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "dismiss", "retry"))
    def test_step5_t10_all_mutations_enforce_live_label_gate_before_any_write(self, monkeypatch, action: str):
        """Even when the cached snapshot has the mission label, missing live label fails closed with 404 before any write."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        key = f"PROJ-80{('approve', 'reanalyze', 'dismiss', 'retry').index(action)}"
        bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached"})
        bb.get_headhunter_snapshot = AsyncMock(return_value=_make_snapshot([_make_snapshot_item(key, status="Planning")]))
        hh = _make_fake_hh()
        client = _make_test_client(bb, hh=hh)
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(
            status_name=_action_status(action),
            labels=["other-only"],
            call_log=call_log,
        )

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/{key}/{action}")

        assert resp.status_code == 404
        assert not [c for c in call_log if c[0] in ("PUT", "POST")]
        bb.set_jira_mission_state.assert_not_awaited()
        bb.clear_jira_mission_state.assert_not_awaited()
        bb.set_jira_mission_dismissed.assert_not_awaited()
        get_kwargs = http_client.get.await_args_list[0].kwargs
        fields_param = str((get_kwargs.get("params") or {}).get("fields", ""))
        for required_field in ("labels", "status", "assignee"):
            assert required_field in fields_param

    def test_step5_t10_null_safe_jira_fields_do_not_crash(self, monkeypatch):
        """JSON null for labels/status/assignee returns 404/409 cleanly without 500 or AttributeError."""
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed"})
        client = _make_test_client(bb, hh=_make_fake_hh())

        async def _null_all_get(_url, **_kwargs):
            r = MagicMock(is_success=True, status_code=200)
            r.json.return_value = {"fields": {"labels": None, "status": None, "assignee": None}}
            return r

        async def _null_status_get(_url, **_kwargs):
            r = MagicMock(is_success=True, status_code=200)
            r.json.return_value = {"fields": {"labels": ["darwin"], "status": None, "assignee": None}}
            return r

        c1 = AsyncMock(get=AsyncMock(side_effect=_null_all_get))
        c1.__aenter__ = AsyncMock(return_value=c1)
        c1.__aexit__ = AsyncMock(return_value=False)
        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=c1):
            r1 = client.post("/jira/missions/PROJ-850/approve")
        assert r1.status_code == 404

        c2 = AsyncMock(get=AsyncMock(side_effect=_null_status_get))
        c2.__aenter__ = AsyncMock(return_value=c2)
        c2.__aexit__ = AsyncMock(return_value=False)
        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=c2):
            r2 = client.post("/jira/missions/PROJ-851/approve")
        assert r2.status_code == 409

    @pytest.mark.parametrize("upstream_status", (401, 403, 500))
    def test_step5_t10_upstream_jira_errors_return_redacted_502(self, monkeypatch, upstream_status: int):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed"})
        client = _make_test_client(bb, hh=_make_fake_hh())

        bad_resp = MagicMock()
        bad_resp.is_success = False
        bad_resp.status_code = upstream_status
        bad_resp.text = "SECRET_TOKEN_LEAK_XYZ internal stacktrace"
        http_client = AsyncMock(get=AsyncMock(return_value=bad_resp))
        http_client.__aenter__ = AsyncMock(return_value=http_client)
        http_client.__aexit__ = AsyncMock(return_value=False)

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post(f"/jira/missions/PROJ-86{upstream_status % 10}/approve")

        assert resp.status_code == 502
        assert "SECRET_TOKEN_LEAK_XYZ" not in resp.text

    def test_step5_t10_upstream_http_status_error_returns_redacted_502(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state={"phase": "analyzed"})
        client = _make_test_client(bb, hh=_make_fake_hh())

        req = httpx.Request("GET", "https://jira.example.com/rest/api/3/issue/PROJ-869")
        err_resp = httpx.Response(500, request=req, text="SECRET_TOKEN_LEAK_XYZ")
        http_client = AsyncMock(get=AsyncMock(side_effect=httpx.HTTPStatusError("boom", request=req, response=err_resp)))
        http_client.__aenter__ = AsyncMock(return_value=http_client)
        http_client.__aexit__ = AsyncMock(return_value=False)

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-869/approve")

        assert resp.status_code == 502
        assert "SECRET_TOKEN_LEAK_XYZ" not in resp.text

    @pytest.mark.parametrize("action", ("approve", "reanalyze", "retry"))
    def test_step5_t10_missing_bot_account_id_returns_503_on_approve_reanalyze_and_retry(self, monkeypatch, action: str):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        env_no_bot = {**_ENV, "HEADHUNTER_JIRA_BOT_ACCOUNT_ID": ""}
        bb = _make_mock_bb(state={"phase": "analyzed"})
        client = _make_test_client(bb, hh=_make_fake_hh())

        with patch.dict(os.environ, env_no_bot, clear=True), patch("httpx.AsyncClient") as mock_http:
            resp = client.post(f"/jira/missions/PROJ-870/{action}")

        assert resp.status_code == 503
        mock_http.assert_not_called()

    def test_step5_t10_hot_redis_failure_fails_closed_503(self, monkeypatch):
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        bb = _make_mock_bb(state=None)
        bb.get_jira_mission_state = AsyncMock(side_effect=RedisError("redis down"))
        client = _make_test_client(bb, hh=_make_fake_hh())
        call_log: list[tuple[str, str]] = []
        http_client = _mock_jira_http_client(status_name="Planning", call_log=call_log)

        with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient", return_value=http_client):
            resp = client.post("/jira/missions/PROJ-880/approve")

        assert resp.status_code == 503
        assert not [c for c in call_log if c[0] in ("PUT", "POST")]

    @pytest.mark.asyncio
    async def test_step5_t10_degraded_iam_allows_obs_admin_and_rejects_approver_with_503(self, monkeypatch):
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=False, health_snapshot=lambda: {"healthy": False})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        bb = _make_mock_bb(state={"phase": "analyzed"})
        hh = _make_fake_hh()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_blackboard] = lambda: bb
        brain = MagicMock()
        brain.agents = {"_headhunter": hh}
        app.dependency_overrides[get_brain] = lambda: brain

        iam_env = {**_ENV, "IAM_ENABLED": "true", "IAM_ENFORCE_ONBOARDING": "true"}
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                monkeypatch.setattr(
                    auth, "_validate_jwt",
                    lambda _tok: {"sub": "appr@example.com", "email": "appr@example.com", "name": "Appr", "groups": ["approvers"]},
                )
                with patch.dict(os.environ, iam_env, clear=True), patch("httpx.AsyncClient") as mock_http:
                    r_appr = await client.post("/jira/missions/PROJ-900/approve", headers={"Authorization": "Bearer t1"})
                assert r_appr.status_code == 503
                assert r_appr.json()["detail"] == "iam_unavailable"
                mock_http.assert_not_called()

                monkeypatch.setattr(
                    auth, "_validate_jwt",
                    lambda _tok: {"sub": "ops@example.com", "email": "ops@example.com", "name": "Ops", "groups": ["obs-admins"]},
                )
                with patch.dict(os.environ, iam_env, clear=True), patch(
                    "httpx.AsyncClient", return_value=_mock_jira_http_client(status_name="Planning")
                ):
                    r_ops = await client.post("/jira/missions/PROJ-901/approve", headers={"Authorization": "Bearer t2"})
                assert r_ops.status_code == 200
        finally:
            await redis.aclose()
            reset_iam_runtime()


# =============================================================================
# POST Mutation Security Tests (Auth + Jira Key Validation + Audit Logging)
# =============================================================================

_MUTATION_ACTIONS = ("approve", "reanalyze", "dismiss", "retry")


@pytest.mark.parametrize("action", _MUTATION_ACTIONS)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer not-a-valid-jwt"},
    ],
)
def test_mutation_routes_return_401_when_dex_enabled_without_valid_auth(
    monkeypatch, action: str, headers: dict[str, str],
):
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    mock_bb = _make_mock_bb()
    client = _make_test_client(mock_bb)

    with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient") as mock_http:
        resp = client.post(f"/jira/missions/VMER-2464/{action}", headers=headers)

    assert resp.status_code == 401
    mock_bb.clear_jira_mission_state.assert_not_awaited()
    mock_http.assert_not_called()


@pytest.mark.parametrize("action", _MUTATION_ACTIONS)
def test_mutation_routes_return_401_when_trusted_proxy_enabled_without_auth(
    monkeypatch, action: str,
):
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", True)
    mock_bb = _make_mock_bb()
    client = _make_test_client(mock_bb)

    with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient") as mock_http:
        resp = client.post(f"/jira/missions/VMER-2464/{action}")

    assert resp.status_code == 401
    mock_bb.clear_jira_mission_state.assert_not_awaited()
    mock_http.assert_not_called()


@pytest.mark.parametrize("action", _MUTATION_ACTIONS)
def test_mutation_routes_succeed_with_dex_authenticated_user_and_emit_audit_log(
    monkeypatch, caplog, action: str,
):
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))
    monkeypatch.setattr(
        auth,
        "get_user_from_request",
        lambda _req: UserContext(
            user_id="alice",
            display_name="Alice",
            email="alice@example.com",
            roles=["approvers"],
        ),
    )
    mock_bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached"})
    client = _make_test_client(mock_bb, hh=_make_fake_hh())
    mock_http_client = _mock_jira_http_client(
        status_name=_action_status(action),
        assignee_id="bot-acct-123",
    )

    with (
        caplog.at_level(logging.INFO, logger="src.routes.jira"),
        patch.dict(os.environ, _ENV, clear=True),
        patch("httpx.AsyncClient", return_value=mock_http_client),
    ):
        resp = client.post(f"/jira/missions/VMER-2464/{action}")

    assert resp.status_code == 200
    assert resp.json()["key"] == "VMER-2464"
    audit_records = [r.getMessage() for r in caplog.records if "[Audit]" in r.getMessage()]
    assert len(audit_records) == 1
    assert "alice@example.com" in audit_records[0]
    assert "VMER-2464" in audit_records[0]
    assert action in audit_records[0]


@pytest.mark.parametrize("action", _MUTATION_ACTIONS)
def test_mutation_routes_succeed_in_dev_mode_when_auth_disabled(monkeypatch, action: str):
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    mock_bb = _make_mock_bb(state={"phase": "analyzed", "analysis": "cached"})
    client = _make_test_client(mock_bb, hh=_make_fake_hh())
    mock_http_client = _mock_jira_http_client(
        status_name=_action_status(action),
        assignee_id="bot-acct-123",
    )

    with (
        patch.dict(os.environ, _ENV, clear=True),
        patch("httpx.AsyncClient", return_value=mock_http_client),
    ):
        resp = client.post(f"/jira/missions/VMER-2464/{action}")

    assert resp.status_code == 200
    assert resp.json()["key"] == "VMER-2464"


@pytest.mark.parametrize("action", _MUTATION_ACTIONS)
@pytest.mark.parametrize(
    "raw_key",
    [
        "VMER-1%3Fexpand=all",
        "VMER-1%0A",
        "VMER-1%23frag",
        "..%5C..%5Cproject",
        "vmer-1",
    ],
)
def test_mutation_routes_reject_malicious_encoded_keys_via_http(
    monkeypatch, action: str, raw_key: str,
):
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    mock_bb = _make_mock_bb()
    client = _make_test_client(mock_bb)

    with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient") as mock_http:
        resp = client.post(f"/jira/missions/{raw_key}/{action}")

    assert resp.status_code == 400
    mock_bb.clear_jira_mission_state.assert_not_awaited()
    mock_http.assert_not_called()


@pytest.mark.parametrize("action", _MUTATION_ACTIONS)
@pytest.mark.parametrize("raw_key", ["..%2F..%2Fproject", "..%252F..%252Fproject"])
def test_mutation_routes_block_encoded_slash_traversal_via_http(
    monkeypatch, action: str, raw_key: str,
):
    """Encoded slash traversal is blocked before any state mutation (404 at router or 400 in handler)."""
    monkeypatch.setattr(auth, "DEX_ENABLED", False)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    mock_bb = _make_mock_bb()
    client = _make_test_client(mock_bb)

    with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient") as mock_http:
        resp = client.post(f"/jira/missions/{raw_key}/{action}")

    assert resp.status_code in (400, 404)
    mock_bb.clear_jira_mission_state.assert_not_awaited()
    mock_http.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_key",
    ["../../project", "../foo", "VMER-1\n", "VMER-1#frag", "VMER-1?expand=all", "vmer-1"],
)
async def test_mutation_handlers_reject_invalid_keys_directly(bad_key: str):
    mock_bb = _make_mock_bb()
    user = UserContext(user_id="alice", email="alice@example.com")

    with patch.dict(os.environ, _ENV, clear=True), patch("httpx.AsyncClient") as mock_http:
        with pytest.raises(HTTPException) as exc_approve:
            await approve_mission(bad_key, user=user)
        assert exc_approve.value.status_code == 400

        with pytest.raises(HTTPException) as exc_reanalyze:
            await reanalyze_mission(bad_key, blackboard=mock_bb, user=user)
        assert exc_reanalyze.value.status_code == 400

        with pytest.raises(HTTPException) as exc_dismiss:
            await dismiss_mission(bad_key, user=user)
        assert exc_dismiss.value.status_code == 400

        with pytest.raises(HTTPException) as exc_retry:
            await retry_mission(bad_key, blackboard=mock_bb, user=user)
        assert exc_retry.value.status_code == 400

    mock_bb.clear_jira_mission_state.assert_not_awaited()
    mock_http.assert_not_called()


@pytest.mark.parametrize("valid_key", ["VMER-2464", "CNV_1-99"])
def test_is_valid_jira_key_accepts_canonical_keys(valid_key: str):
    assert is_valid_jira_key(valid_key) is True


@pytest.mark.parametrize(
    "invalid_key",
    ["VMER-2464\n", "../etc", "VMER-1?a=b", "VMER-1#frag", "vmer-1", "", None, 123],
)
def test_is_valid_jira_key_rejects_invalid_values(invalid_key):
    assert is_valid_jira_key(invalid_key) is False


@pytest.mark.asyncio
async def test_blackboard_clear_jira_mission_state_rejects_invalid_key():
    bb = BlackboardState.__new__(BlackboardState)
    bb.redis = AsyncMock()

    with pytest.raises(ValueError, match="Invalid Jira issue key format"):
        await bb.clear_jira_mission_state("../etc")

    bb.redis.delete.assert_not_awaited()

    await bb.clear_jira_mission_state("VMER-2464")
    bb.redis.delete.assert_awaited_once_with("darwin:headhunter:jira:VMER-2464")
