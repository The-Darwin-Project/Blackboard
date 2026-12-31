# BlackBoard/tests/test_queue.py
# @ai-rules:
# 1. [Gotcha]: Patch lifespan like test_health.py so app import does not require live Redis.
# 2. [Pattern]: ASGITransport + httpx.AsyncClient for in-process GET/POST tests.
# 3. [Constraint]: GET /queue/headhunter/pending is pure-Redis (zero outbound httpx calls);
#    tests patch httpx.AsyncClient to raise AssertionError and provide Redis snapshots via mock_bb.get_headhunter_snapshot.
# 4. [Pattern]: Queue active/closed tests mock blackboard.get_active_events + get_event to verify response shape.
# 5. [Pattern]: /headhunter/pending merges Redis snapshots (get_headhunter_snapshot) with active and
#    waiting_approval Blackboard headhunter events (get_active_events_with_status + get_waiting_approval_events + get_event).
# 6. [Pattern]: Per-item get_event() fetch uses asyncio.gather(return_exceptions=True) (#233
#    review, HIGH fix) -- isolation/None-race/no-context/mixed-source/sort tests set
#    get_active_events_with_status() to a multi-id dict and use an AsyncMock side_effect
#    keyed by event_id on get_event() to control each id's outcome independently.
"""Route-level tests for queue API."""
from __future__ import annotations

import asyncio
import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from tests.test_headhunter import _make_todo


def _forbid_http_client(*args, **kwargs):
    raise AssertionError("HTTP call forbidden in pure-Redis /pending")


def _make_snapshot(
    platform: str,
    *,
    enabled: bool = True,
    items: list | None = None,
    last_poll_at: float | None = 1_700_000_000.0,
    partial_error: str | None = None,
    breaker_state: str = "closed",
    consecutive_failures: int = 0,
    next_retry_at: float | None = None,
    last_error: str | None = None,
):
    from src.agents.headhunter_models import (
        PlatformBreakerStatus,
        PlatformQueueItem,
        PlatformSnapshot,
    )

    norm_items: list[PlatformQueueItem] = []
    for item in items or []:
        if isinstance(item, PlatformQueueItem):
            norm_items.append(item)
        else:
            norm_items.append(PlatformQueueItem(**item))
    queued_count = sum(1 for i in norm_items if i.status == "queued")
    return PlatformSnapshot(
        platform=platform,
        enabled=enabled,
        pending_count=len(norm_items),
        queued_count=queued_count,
        last_poll_at=last_poll_at,
        partial_error=partial_error,
        breaker=PlatformBreakerStatus(
            state=breaker_state,
            consecutive_failures=consecutive_failures,
            next_retry_at=next_retry_at,
            last_error=last_error,
        ),
        items=norm_items,
    )


@pytest.mark.asyncio
async def test_headhunter_pending_filters_merged_and_closed_mrs():
    """Pure-Redis /pending reads GitLab PlatformSnapshot with zero HTTP calls and excludes merged/closed items."""
    gl_snap = _make_snapshot(
        "gitlab",
        items=[
            {
                "platform": "gitlab",
                "item_kind": "mr",
                "item_id": 1,
                "project_ref": "group/repo",
                "title": "Open MR",
                "author": "alice",
                "url": "https://gitlab.example.com/group/repo/-/merge_requests/1",
                "ci_status": "success",
                "status": "pending",
                "enqueued_at": "2026-09-01T00:00:00Z",
                "raw": {"todo_id": 101, "action": "review_requested"},
            },
            {
                "platform": "gitlab",
                "item_kind": "mr",
                "item_id": 2,
                "project_ref": "group/repo",
                "title": "Merged MR",
                "author": "alice",
                "url": "https://gitlab.example.com/group/repo/-/merge_requests/2",
                "status": "merged",
                "enqueued_at": "2026-09-01T00:01:00Z",
                "raw": {"todo_id": 102, "action": "review_requested", "mr_state": "merged"},
            },
            {
                "platform": "gitlab",
                "item_kind": "mr",
                "item_id": 3,
                "project_ref": "group/repo",
                "title": "Closed MR",
                "author": "alice",
                "url": "https://gitlab.example.com/group/repo/-/merge_requests/3",
                "status": "closed",
                "enqueued_at": "2026-09-01T00:02:00Z",
                "raw": {"todo_id": 103, "action": "review_requested", "mr_state": "closed"},
            },
            {
                "platform": "gitlab",
                "item_kind": "mr",
                "item_id": 4,
                "project_ref": "group/repo",
                "title": "Queued MR",
                "author": "bob",
                "url": "https://gitlab.example.com/group/repo/-/merge_requests/4",
                "status": "queued",
                "queue_position": 1,
                "enqueued_at": "2026-09-01T00:03:00Z",
                "raw": {"todo_id": 104, "action": "review_requested"},
            },
        ],
    )

    mock_bb = AsyncMock()
    mock_bb.get_headhunter_snapshot = AsyncMock(
        side_effect=lambda platform: gl_snap if platform == "gitlab" else None
    )
    mock_bb.get_active_events_with_status = AsyncMock(return_value={})
    mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        with patch.dict(
            os.environ,
            {"HEADHUNTER_ENABLED": "true", "GITLAB_HOST": "gitlab.example.com"},
            clear=False,
        ):
            with patch("httpx.AsyncClient", side_effect=_forbid_http_client):
                from src import dependencies
                from src.main import app

                original_bb = dependencies._blackboard
                dependencies._blackboard = mock_bb
                try:
                    transport = ASGITransport(app=app)
                    async with AsyncClient(transport=transport, base_url="http://test") as client:
                        resp = await client.get("/queue/headhunter/pending")
                finally:
                    dependencies._blackboard = original_bb

    assert resp.status_code == 200
    data = resp.json()
    mr_iids = {t["mr_iid"] for t in data}
    assert mr_iids == {1, 4}


def _make_event_document(event_id: str, created_by_email: str | None = None):
    """Build a minimal EventDocument-like MagicMock for queue route tests."""
    from src.models import EventDocument, EventEvidence, EventInput
    return EventDocument(
        id=event_id,
        source="chat",
        service="general",
        event=EventInput(
            reason="test",
            evidence=EventEvidence(
                display_text="test",
                source_type="chat",
                domain="disorder",
                severity="info",
            ),
        ),
        created_by_email=created_by_email,
    )


@pytest.mark.asyncio
async def test_queue_active_includes_created_by_email():
    """GET /queue/active returns created_by_email for each event."""
    evt_with_email = _make_event_document("evt-test0001", created_by_email="dev@redhat.com")
    evt_without_email = _make_event_document("evt-test0002", created_by_email=None)

    mock_bb = AsyncMock()
    mock_bb.get_active_events = AsyncMock(return_value=["evt-test0001", "evt-test0002"])

    async def fake_get_event(eid):
        return {"evt-test0001": evt_with_email, "evt-test0002": evt_without_email}.get(eid)

    mock_bb.get_event = AsyncMock(side_effect=fake_get_event)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        original_bb = dependencies._blackboard
        dependencies._blackboard = mock_bb
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.get("/queue/active")
        finally:
            dependencies._blackboard = original_bb

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2

    by_id = {e["id"]: e for e in data}
    assert by_id["evt-test0001"]["created_by_email"] == "dev@redhat.com"
    assert by_id["evt-test0002"]["created_by_email"] is None


async def _post_with_mocked_deps(path: str, mock_bb, mock_brain, json_body=None):
    """POST to `path` with dependencies.get_blackboard/get_brain overridden."""
    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        original_bb = dependencies._blackboard
        original_brain = dependencies._brain
        dependencies._blackboard = mock_bb
        dependencies._brain = mock_brain
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                return await client.post(path, json=json_body or {})
        finally:
            dependencies._blackboard = original_bb
            dependencies._brain = original_brain


@pytest.mark.asyncio
async def test_approve_event_enqueues_for_processing():
    """POST /queue/{id}/approve calls brain.enqueue_for_processing (evt-4eeff00c Fix 1)."""
    event = _make_event_document("evt-appr0001")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps("/queue/evt-appr0001/approve", mock_bb, mock_brain)

    assert resp.status_code == 200
    mock_bb.append_turn.assert_awaited_once()
    mock_brain.clear_waiting.assert_called_once_with("evt-appr0001")
    mock_brain.resume_if_parked.assert_awaited_once_with("evt-appr0001")
    mock_brain.enqueue_for_processing.assert_called_once_with("evt-appr0001")


@pytest.mark.asyncio
async def test_reject_event_enqueues_for_processing():
    """POST /queue/{id}/reject calls brain.enqueue_for_processing (evt-4eeff00c Fix 1)."""
    event = _make_event_document("evt-rej00001")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps(
        "/queue/evt-rej00001/reject", mock_bb, mock_brain, json_body={"reason": "not now"},
    )

    assert resp.status_code == 200
    mock_bb.append_turn.assert_awaited_once()
    mock_brain.clear_waiting.assert_called_once_with("evt-rej00001")
    mock_brain.resume_if_parked.assert_awaited_once_with("evt-rej00001")
    mock_brain.enqueue_for_processing.assert_called_once_with("evt-rej00001")


@pytest.mark.asyncio
async def test_approve_event_returns_503_on_append_turn_runtime_error():
    event = _make_event_document("evt-appr-err")
    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(side_effect=RuntimeError("redis down"))

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps("/queue/evt-appr-err/approve", mock_bb, mock_brain)

    assert resp.status_code == 503
    mock_brain.clear_waiting.assert_called_once_with("evt-appr-err")
    mock_brain.resume_if_parked.assert_awaited_once_with("evt-appr-err")
    mock_brain.enqueue_for_processing.assert_called_once_with("evt-appr-err")


@pytest.mark.asyncio
async def test_reject_event_returns_503_on_append_turn_runtime_error():
    event = _make_event_document("evt-rej-err")
    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(side_effect=RuntimeError("redis down"))

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps(
        "/queue/evt-rej-err/reject", mock_bb, mock_brain, json_body={"reason": "no"}
    )

    assert resp.status_code == 503
    assert "retry" in resp.text.lower() or "not recorded" in resp.text.lower()
    mock_brain.clear_waiting.assert_not_called()
    mock_brain.resume_if_parked.assert_not_awaited()
    mock_brain.enqueue_for_processing.assert_not_called()


@pytest.mark.asyncio
async def test_update_plan_step_returns_503_on_append_turn_runtime_error():
    event = _make_event_document("evt-plan-err")
    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    
    mock_brain = MagicMock()
    mock_brain.next_turn_number = AsyncMock(return_value=1)
    mock_brain.append_and_broadcast = AsyncMock(side_effect=RuntimeError("redis down"))
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)
    
    resp = await _post_with_mocked_deps(
        "/queue/evt-plan-err/plan-step", mock_bb, mock_brain, json_body={"step_id": "1", "status": "red_locked"}
    )
    assert resp.status_code == 503


@pytest.mark.asyncio
async def test_approve_event_404_skips_enqueue():
    """Unknown event_id returns 404 and never reaches brain.enqueue_for_processing."""
    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=None)

    mock_brain = MagicMock()
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps("/queue/evt-missing/approve", mock_bb, mock_brain)

    assert resp.status_code == 404
    mock_brain.enqueue_for_processing.assert_not_called()


@pytest.mark.asyncio
async def test_approve_enqueues_when_not_parked():
    """enqueue_for_processing fires even when resume_if_parked returns False (active, not waiting_approval)."""
    event = _make_event_document("evt-notparked")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=False)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps("/queue/evt-notparked/approve", mock_bb, mock_brain)

    assert resp.status_code == 200
    mock_brain.resume_if_parked.assert_awaited_once_with("evt-notparked")
    mock_brain.enqueue_for_processing.assert_called_once_with("evt-notparked")


@pytest.mark.asyncio
async def test_reject_enqueues_when_not_parked():
    """enqueue_for_processing fires even when resume_if_parked returns False (active, not waiting_approval)."""
    event = _make_event_document("evt-notparked2")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=False)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_with_mocked_deps(
        "/queue/evt-notparked2/reject", mock_bb, mock_brain, json_body={"reason": "nope"},
    )

    assert resp.status_code == 200
    mock_brain.resume_if_parked.assert_awaited_once_with("evt-notparked2")
    mock_brain.enqueue_for_processing.assert_called_once_with("evt-notparked2")


def _make_headhunter_event(
    event_id: str,
    *,
    github_context: dict | None = None,
    github_issue_context: dict | None = None,
):
    """Build a headhunter-sourced EventDocument with GitHub PR or Issue evidence (#233)."""
    from src.models import EventDocument, EventEvidence, EventInput
    return EventDocument(
        id=event_id,
        source="headhunter",
        service="github",
        event=EventInput(
            reason="test",
            evidence=EventEvidence(
                display_text="test",
                source_type="headhunter",
                domain="complicated",
                severity="info",
                github_context=github_context,
                github_issue_context=github_issue_context,
            ),
        ),
    )


async def _get_headhunter_pending(mock_bb):
    """GET /queue/headhunter/pending purely from Redis (zero outbound httpx calls)."""
    if not isinstance(getattr(mock_bb, "get_headhunter_snapshot", None), AsyncMock):
        mock_bb.get_headhunter_snapshot = AsyncMock(return_value=None)
    if not isinstance(getattr(mock_bb, "get_waiting_approval_events", None), AsyncMock):
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        with patch.dict(
            os.environ,
            {"HEADHUNTER_ENABLED": "true", "GITLAB_HOST": "gitlab.example.com"},
            clear=False,
        ):
            with patch("httpx.AsyncClient", side_effect=_forbid_http_client):
                from src import dependencies
                from src.main import app

                original_bb = dependencies._blackboard
                dependencies._blackboard = mock_bb
                try:
                    transport = ASGITransport(app=app)
                    async with AsyncClient(transport=transport, base_url="http://test") as client:
                        return await client.get("/queue/headhunter/pending")
                finally:
                    dependencies._blackboard = original_bb


@pytest.mark.asyncio
async def test_headhunter_pending_includes_active_github_pr_event():
    """Active headhunter event with github_context (PR) surfaces with action='active' (#233)."""
    event = _make_headhunter_event(
        "evt-pr000001",
        github_context={
            "owner": "The-Darwin-Project",
            "repo": "Blackboard",
            "pr_number": 233,
            "pr_title": "Fix pending widget",
            "author": "octocat",
            "pr_url": "https://github.com/The-Darwin-Project/Blackboard/pull/233",
        },
    )

    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-pr000001": "active"})
    mock_bb.get_event = AsyncMock(return_value=event)

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    data = resp.json()
    active_items = [item for item in data if item.get("action") == "active"]
    assert len(active_items) == 1
    item = active_items[0]
    assert item["platform"] == "github"
    assert item["pr_number"] == 233
    assert item["project_path"] == "The-Darwin-Project/Blackboard"
    assert item["target_url"] == "https://github.com/The-Darwin-Project/Blackboard/pull/233"


@pytest.mark.asyncio
async def test_headhunter_pending_includes_active_github_issue_event():
    """Active headhunter event with github_issue_context (Issue) surfaces with action='active' (#233)."""
    event = _make_headhunter_event(
        "evt-issue0001",
        github_issue_context={
            "owner": "The-Darwin-Project",
            "repo": "Blackboard",
            "issue_number": 233,
            "title": "Headhunter pending widget drops active GitHub work",
            "author": "octocat",
            "html_url": "https://github.com/The-Darwin-Project/Blackboard/issues/233",
            "created_at": "2026-09-01T00:00:00Z",
        },
    )

    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-issue0001": "active"})
    mock_bb.get_event = AsyncMock(return_value=event)

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    data = resp.json()
    active_items = [item for item in data if item.get("action") == "active"]
    assert len(active_items) == 1
    item = active_items[0]
    assert item["platform"] == "github"
    assert item["issue_number"] == 233
    assert "pr_number" not in item
    assert item["issue_title"] == "Headhunter pending widget drops active GitHub work"
    assert item["project_path"] == "The-Darwin-Project/Blackboard"
    assert item["target_url"] == "https://github.com/The-Darwin-Project/Blackboard/issues/233"


@pytest.mark.asyncio
async def test_headhunter_pending_omits_closed_github_event():
    """An event no longer in the active set (closed) does not appear in /headhunter/pending (#233)."""
    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(return_value={})
    mock_bb.get_event = AsyncMock(side_effect=AssertionError("get_event should not be called with no active events"))

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    data = resp.json()
    assert all(item.get("action") != "active" for item in data)
    assert data == []


@pytest.mark.asyncio
async def test_headhunter_pending_isolates_get_event_failure_per_item():
    """One malformed/broken active-event record must not drop other active GitHub items
    (#233 review, HIGH). get_event() raises for one id, succeeds for another in the same
    status_map -- asyncio.gather(return_exceptions=True) must isolate the failure."""
    good_event = _make_headhunter_event(
        "evt-good0001",
        github_context={
            "owner": "The-Darwin-Project",
            "repo": "Blackboard",
            "pr_number": 233,
            "pr_title": "Surviving PR",
            "author": "octocat",
            "pr_url": "https://github.com/The-Darwin-Project/Blackboard/pull/233",
        },
    )

    async def fake_get_event(eid):
        if eid == "evt-broken01":
            raise ValueError("boom: malformed evidence")
        return good_event

    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(
        return_value={"evt-broken01": "active", "evt-good0001": "active"}
    )
    mock_bb.get_event = AsyncMock(side_effect=fake_get_event)

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    data = resp.json()
    active_items = [item for item in data if item.get("action") == "active"]
    assert len(active_items) == 1
    assert active_items[0]["pr_number"] == 233
    assert active_items[0]["pr_title"] == "Surviving PR"


@pytest.mark.asyncio
async def test_headhunter_pending_filters_non_headhunter_active_events():
    """A non-headhunter active event alongside a headhunter one: only the headhunter one
    surfaces -- proves the source filter discriminates rather than just never encountering
    a non-headhunter event (#233 review, MEDIUM test-coverage gap #1)."""
    hh_event = _make_headhunter_event(
        "evt-hh000001",
        github_context={
            "owner": "The-Darwin-Project",
            "repo": "Blackboard",
            "pr_number": 233,
            "pr_title": "Active PR",
            "author": "octocat",
            "pr_url": "https://github.com/The-Darwin-Project/Blackboard/pull/233",
        },
    )
    chat_event = _make_event_document("evt-chat00001")

    events_by_id = {"evt-hh000001": hh_event, "evt-chat00001": chat_event}

    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(
        return_value={"evt-hh000001": "active", "evt-chat00001": "active"}
    )
    mock_bb.get_event = AsyncMock(side_effect=lambda eid: events_by_id[eid])

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["pr_number"] == 233


@pytest.mark.asyncio
async def test_headhunter_pending_skips_headhunter_event_without_github_context():
    """A headhunter active event with neither github_context nor github_issue_context set
    is silently skipped, not appended as a malformed row (#233 review, MEDIUM test-coverage
    gap #2)."""
    event = _make_headhunter_event("evt-nogh00001")  # both contexts default to None

    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-nogh00001": "active"})
    mock_bb.get_event = AsyncMock(return_value=event)

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_headhunter_pending_handles_get_event_none_delete_race():
    """get_event() returning None for an id still present in status_map (event deleted
    between the two Blackboard reads) must not crash the endpoint (#233 review, MEDIUM
    test-coverage gap #3 -- exercises the `if not event` guard)."""
    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-deleted0001": "active"})
    mock_bb.get_event = AsyncMock(return_value=None)

    resp = await _get_headhunter_pending(mock_bb)

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_headhunter_pending_sorts_all_platforms_by_created_at():
    """Pure-Redis /pending interleaves GitLab snapshot items, GitHub snapshot items, and
    Blackboard-active GitHub events chronologically by created_at (#233)."""
    gl_snap = _make_snapshot(
        "gitlab",
        items=[
            {
                "platform": "gitlab",
                "item_kind": "mr",
                "item_id": 1,
                "project_ref": "group/repo",
                "title": "GitLab MR",
                "author": "gl-author",
                "url": "https://gitlab.example.com/group/repo/-/merge_requests/1",
                "status": "pending",
                "enqueued_at": "2026-01-01T00:00:00Z",
                "raw": {"todo_id": 1, "action": "review_requested"},
            }
        ],
    )
    gh_snap = _make_snapshot(
        "github",
        items=[
            {
                "platform": "github",
                "item_kind": "pr",
                "item_id": 99,
                "project_ref": "The-Darwin-Project/Blackboard",
                "title": "Queued PR",
                "author": "queued-author",
                "url": "https://github.com/The-Darwin-Project/Blackboard/pull/99",
                "status": "queued",
                "queue_position": 1,
                "enqueued_at": "2026-01-03T00:00:00Z",
            }
        ],
    )

    active_event = _make_headhunter_event(
        "evt-sort0001",
        github_context={
            "owner": "The-Darwin-Project",
            "repo": "Blackboard",
            "pr_number": 233,
            "pr_title": "Active PR",
            "author": "active-author",
            "pr_url": "https://github.com/The-Darwin-Project/Blackboard/pull/233",
            "created_at": "2026-01-02T00:00:00Z",
        },
    )
    mock_bb = AsyncMock()
    mock_bb.get_headhunter_snapshot = AsyncMock(
        side_effect=lambda platform: {"gitlab": gl_snap, "github": gh_snap}.get(platform)
    )
    mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-sort0001": "active"})
    mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])
    mock_bb.get_event = AsyncMock(return_value=active_event)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        with patch.dict(
            os.environ,
            {
                "HEADHUNTER_ENABLED": "true",
                "HEADHUNTER_GITHUB_ENABLED": "true",
                "GITLAB_HOST": "gitlab.example.com",
            },
            clear=False,
        ):
            with patch("httpx.AsyncClient", side_effect=_forbid_http_client):
                from src import dependencies
                from src.main import app

                original_bb = dependencies._blackboard
                dependencies._blackboard = mock_bb
                try:
                    transport = ASGITransport(app=app)
                    async with AsyncClient(transport=transport, base_url="http://test") as client:
                        resp = await client.get("/queue/headhunter/pending")
                finally:
                    dependencies._blackboard = original_bb

    assert resp.status_code == 200
    data = resp.json()
    assert [item["platform"] for item in data] == ["gitlab", "github", "github"]
    assert [item.get("action") for item in data] == ["review_requested", "active", "queued"]
    assert data[1]["pr_title"] == "Active PR"
    assert data[2]["pr_title"] == "Queued PR"


# =============================================================================
# Regression tests for issue #230: /headhunter/pending exposes queued GitHub Issues
# =============================================================================


async def _get_pending_with_github_snapshot(gh_snap):
    """GET /queue/headhunter/pending with GitHub snapshot fixture and zero HTTP calls."""
    mock_bb = AsyncMock()
    mock_bb.get_headhunter_snapshot = AsyncMock(
        side_effect=lambda platform: gh_snap if platform == "github" else None
    )
    mock_bb.get_active_events_with_status = AsyncMock(return_value={})
    mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        with patch.dict(
            os.environ,
            {"HEADHUNTER_ENABLED": "true", "HEADHUNTER_GITHUB_ENABLED": "true"},
            clear=False,
        ):
            with patch("httpx.AsyncClient", side_effect=_forbid_http_client):
                from src import dependencies
                from src.main import app

                original_bb = dependencies._blackboard
                dependencies._blackboard = mock_bb
                try:
                    transport = ASGITransport(app=app)
                    async with AsyncClient(transport=transport, base_url="http://test") as client:
                        return await client.get("/queue/headhunter/pending")
                finally:
                    dependencies._blackboard = original_bb


@pytest.mark.asyncio
async def test_headhunter_pending_includes_queued_github_issues():
    """Queued GitHub Issues from Redis snapshot must appear alongside queued PRs, using
    issue-specific field names (issue_number/issue_title)."""
    gh_snap = _make_snapshot(
        "github",
        items=[
            {
                "platform": "github",
                "item_kind": "issue",
                "item_id": 9,
                "project_ref": "o/r",
                "title": "Needs triage",
                "author": "alice",
                "url": "https://github.com/o/r/issues/9",
                "status": "queued",
                "queue_position": 1,
                "enqueued_at": "2026-07-01T00:00:00Z",
            }
        ],
    )

    resp = await _get_pending_with_github_snapshot(gh_snap)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    item = data[0]
    assert item["platform"] == "github"
    assert item["issue_number"] == 9
    assert item["issue_title"] == "Needs triage"
    assert item["project_path"] == "o/r"
    assert item["queue_position"] == 1
    assert item["action"] == "queued"


@pytest.mark.asyncio
async def test_headhunter_pending_merges_and_sorts_queued_prs_and_issues():
    """Queued PRs and queued Issues both surface from Redis snapshot, globally sorted by
    created_at, with independent 1-based queue_position numbering."""
    gh_snap = _make_snapshot(
        "github",
        items=[
            {
                "platform": "github",
                "item_kind": "pr",
                "item_id": 5,
                "project_ref": "o/r",
                "title": "PR fix",
                "author": "bob",
                "url": "https://github.com/o/r/pull/5",
                "status": "queued",
                "queue_position": 1,
                "enqueued_at": "2026-07-02T00:00:00Z",
            },
            {
                "platform": "github",
                "item_kind": "issue",
                "item_id": 9,
                "project_ref": "o/r",
                "title": "Issue triage",
                "author": "alice",
                "url": "https://github.com/o/r/issues/9",
                "status": "queued",
                "queue_position": 1,
                "enqueued_at": "2026-07-01T00:00:00Z",
            },
        ],
    )

    resp = await _get_pending_with_github_snapshot(gh_snap)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert data[0]["issue_number"] == 9
    assert data[1]["pr_number"] == 5
    assert data[0]["queue_position"] == 1
    assert data[1]["queue_position"] == 1

@pytest.mark.asyncio
async def test_approve_event_ignores_ownership(monkeypatch):
    """approve_event enforces RBAC under VMER-1949: unprivileged non-owner is rejected (403), maintainer or owner succeeds (200)."""
    monkeypatch.setattr("src.auth.DEX_ENABLED", True)
    # APPROVER_GROUPS fails closed (empty) by default; opt in explicitly for the
    # maintainer-override assertion below, same as a real operator would via env var.
    monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))

    event = _make_event_document("evt-appr0002")
    event.created_by_email = "owner@example.com"

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock()
    mock_bb.stamp_event = AsyncMock()

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
        app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain

        from httpx import ASGITransport, AsyncClient
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Unprivileged stranger (roles=[]) -> 403 Forbidden
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u1", "email": "other@example.com", "name": "Op", "groups": []})
            resp_forbidden = await client.post(
                "/queue/evt-appr0002/approve",
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_forbidden.status_code == 403

            # 2. Maintainer (roles=["maintainers"]) -> 200 OK
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u1", "email": "other@example.com", "name": "Op", "groups": ["maintainers"]})
            resp_maintainer = await client.post(
                "/queue/evt-appr0002/approve",
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_maintainer.status_code == 200

            # 3. Owner (roles=[]) -> 200 OK
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u2", "email": "owner@example.com", "name": "Owner", "groups": []})
            resp_owner = await client.post(
                "/queue/evt-appr0002/approve",
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_owner.status_code == 200

        app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_reject_event_enforces_same_rbac_as_approve(monkeypatch):
    """reject_event is gated by the same can_approve_event() check as approve_event (code
    review finding: rejecting a plan is the same state transition approval requires
    authorization for, so an unauthorized caller must not be able to reject someone else's
    pending plan either). Unprivileged non-owner -> 403; owner or maintainer -> 200, and a
    successful reject clears any prior approval stamp."""
    monkeypatch.setattr("src.auth.DEX_ENABLED", True)
    monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))

    event = _make_event_document("evt-rej0002")
    event.created_by_email = "owner@example.com"
    event.approved_by = "owner@example.com"
    event.approved_mr_id = "42"
    event.approved_mr_sha = "stale-sha"

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock()
    mock_bb.stamp_event = AsyncMock()

    mock_brain = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
        app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain

        from httpx import ASGITransport, AsyncClient
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Unprivileged stranger (no groups, not the owner) -> 403 Forbidden
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u1", "email": "other@example.com", "name": "Op", "groups": []})
            resp_forbidden = await client.post(
                "/queue/evt-rej0002/reject",
                json={"reason": "no"},
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_forbidden.status_code == 403
            mock_bb.stamp_event.assert_not_awaited()

            # 2. Owner -> 200 OK, and the prior approval stamp is cleared
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u2", "email": "owner@example.com", "name": "Owner", "groups": []})
            resp_owner = await client.post(
                "/queue/evt-rej0002/reject",
                json={"reason": "no"},
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_owner.status_code == 200
            mock_bb.stamp_event.assert_awaited_with(
                "evt-rej0002",
                approved_by=None,
                approved_mr_id=None,
                approved_mr_sha=None,
                approval_requested_sha=None,
                approved_category=None,
            )

        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_reject_event_warms_approval_target_binding_before_can_approve_event(monkeypatch):
    """POST /queue/{id}/reject with auth_enabled=True awaits warm_approval_target_binding(event) before calling can_approve_event."""
    from src.iam import binding_resolver
    from src.iam.models import PrincipalContext, TeamMembershipClaim
    from src.models import ApprovalOption, ConversationTurn, EventStatus, PendingApproval
    import src.routes.queue as queue_mod

    monkeypatch.setenv("IAM_ENABLED", "true")
    monkeypatch.setattr("src.auth.DEX_ENABLED", True)
    monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset())
    monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
    monkeypatch.setattr(
        "src.auth._validate_jwt",
        lambda _token: {"sub": "u-alice", "email": "alice@redhat.com", "name": "Alice", "groups": []},
    )
    monkeypatch.setattr(binding_resolver, "_CACHE", None)
    monkeypatch.setattr("src.routes.queue.is_onboarding_enforced", lambda: False)

    alice_beta_maintainer = PrincipalContext(
        user_id="u-alice",
        email="alice@redhat.com",
        display_name="Alice",
        team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
    )
    monkeypatch.setattr("src.routes.queue.resolve_principal_from_user", AsyncMock(return_value=alice_beta_maintainer))

    warmed_bindings: dict[tuple[str, str], str] = {}
    monkeypatch.setattr(binding_resolver, "get_cached_bindings", lambda: dict(warmed_bindings))

    async def _fake_resolve_bound_team(candidates):
        warmed_bindings[("github_repo", "org/team-repo")] = "team-alpha"
        return "team-alpha"

    monkeypatch.setattr(binding_resolver, "resolve_bound_team", _fake_resolve_bound_team)

    call_order: list[str] = []
    real_warm = queue_mod.warm_approval_target_binding
    real_can_approve = queue_mod.can_approve_event

    async def _spy_warm(ev):
        call_order.append("warm_approval_target_binding")
        return await real_warm(ev)

    def _spy_can_approve(u, ev, auth_enabled=None):
        call_order.append("can_approve_event")
        return real_can_approve(u, ev, auth_enabled=auth_enabled)

    monkeypatch.setattr(queue_mod, "warm_approval_target_binding", _spy_warm)
    monkeypatch.setattr(queue_mod, "can_approve_event", _spy_can_approve)

    opts = [
        ApprovalOption(id="o1", label="Merge", effect="approve"),
        ApprovalOption(id="o2", label="Reject", effect="reject"),
    ]
    event = _make_event_document("evt-rej-warm-order", created_by_email="alice@redhat.com")
    event.status = EventStatus.WAITING_APPROVAL
    event.workspace_scope = "private"
    event.workspace_id = "private:alice@redhat.com"
    event.pending_approval = PendingApproval(
        approval_id="apv-rej-warm",
        summary="Merge PR #7?",
        options=opts,
        requested_sha="deadbeef12345678",
        category="git_merge",
        target_platform="github",
        target_repo="org/team-repo",
        target_mr_id="7",
        target_url="https://github.com/org/team-repo/pull/7",
    )
    event.conversation = [
        ConversationTurn(
            turn=1,
            actor="brain",
            action="request_approval",
            pendingApproval=True,
            approval_id="apv-rej-warm",
            approval_options=opts,
        )
    ]

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock()
    mock_bb.stamp_event = AsyncMock()

    mock_brain = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
        app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/queue/evt-rej-warm-order/reject",
                    json={"reason": "no"},
                    headers={"Authorization": "Bearer valid-jwt"},
                )
        finally:
            app.dependency_overrides.clear()

    assert call_order == ["warm_approval_target_binding", "can_approve_event"]
    assert resp.status_code == 403

@pytest.mark.asyncio
async def test_close_event_by_user_enforces_ownership_and_admin(monkeypatch):
    """close_event_by_user enforces ownership/admin: non-owner gets 403; owner or OBS_ADMIN_GROUPS gets 200."""
    monkeypatch.setattr("src.auth.DEX_ENABLED", True)
    monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
    monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset())

    event = _make_event_document("evt-close0002")
    event.created_by_email = "owner@example.com"

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock()

    mock_brain = MagicMock()
    mock_brain.cancel_active_task = AsyncMock()
    mock_brain.cancel_subscription = MagicMock()
    mock_brain.clear_cycle_id = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.cleanup_jarvis_event_state = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
        app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain

        from httpx import ASGITransport, AsyncClient
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Non-owner without admin group -> 403
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u1", "email": "other@example.com", "name": "Op", "groups": []})
            resp_forbidden = await client.post(
                "/queue/evt-close0002/close",
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_forbidden.status_code == 403

            # 2. Event owner -> 200
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u2", "email": "owner@example.com", "name": "Owner", "groups": []})
            resp_owner = await client.post(
                "/queue/evt-close0002/close",
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_owner.status_code == 200

            # 3. OBS_ADMIN_GROUPS member -> 200
            monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u3", "email": "admin@example.com", "name": "Admin", "groups": ["obs-admins"]})
            resp_admin = await client.post(
                "/queue/evt-close0002/close",
                headers={"Authorization": "Bearer valid-jwt"}
            )
            assert resp_admin.status_code == 200

        app.dependency_overrides.clear()


# =============================================================================
# 4-Layer Farley ATDD Executable Specification: Scenario T-4
# Plan Step Status Transitions (red_locked, green_verified) & Test Evidence
# =============================================================================
class PlanStepProtocolDriver:
    """Layer 3: Protocol driver adapting FastAPI in-process HTTP requests."""

    def __init__(self, app, mock_bb, mock_brain):
        self.app = app
        self.mock_bb = mock_bb
        self.mock_brain = mock_brain
        self.broadcasted_turns: list[tuple[str, Any]] = []

        async def _append_and_broadcast(event_id: str, turn: Any):
            self.broadcasted_turns.append((event_id, turn))
        self.mock_brain.append_and_broadcast = AsyncMock(side_effect=_append_and_broadcast)

    async def post_plan_step(self, event_id: str, payload: dict) -> tuple[int, dict]:
        from src import dependencies
        self.app.dependency_overrides[dependencies.get_blackboard] = lambda: self.mock_bb
        self.app.dependency_overrides[dependencies.get_brain] = lambda: self.mock_brain
        orig_brain = dependencies._brain
        dependencies._brain = self.mock_brain

        try:
            transport = ASGITransport(app=self.app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.post(f"/queue/{event_id}/plan-step", json=payload)
                return resp.status_code, resp.json() if resp.is_success else {}
        finally:
            dependencies._brain = orig_brain
            self.app.dependency_overrides.clear()


class PlanStepDSL:
    """Layer 2: Domain DSL operations for Farley plan-step verification."""

    def __init__(self, driver: PlanStepProtocolDriver):
        self.driver = driver
        self.last_status_code: int | None = None
        self.last_response: dict | None = None

    def given_active_event_with_red_lock(self, event_id: str, red_locked_at: float | None = None):
        event = _make_event_document(event_id)
        if red_locked_at is not None:
            mock_event = MagicMock(wraps=event)
            mock_event.red_locked_at = red_locked_at
            event = mock_event
        self.driver.mock_bb.get_event = AsyncMock(return_value=event)
        self.driver.mock_brain.next_turn_number = AsyncMock(return_value=5)

    async def when_agent_updates_plan_step(
        self,
        event_id: str,
        step_id: str,
        status: str,
        role: str,
        notes: str = "",
        test_evidence: dict | None = None,
    ):
        payload: dict[str, Any] = {
            "step_id": step_id,
            "status": status,
            "role": role,
            "notes": notes,
        }
        if test_evidence is not None:
            payload["test_evidence"] = test_evidence

        code, resp = await self.driver.post_plan_step(event_id, payload)
        self.last_status_code = code
        self.last_response = resp

    def then_request_succeeded(self):
        assert self.last_status_code == 200, f"Expected 200, got {self.last_status_code}"
        assert self.last_response.get("ok") is True

    def then_broadcast_turn_contains_test_evidence(self, expected_status: str, expected_evidence: dict):
        assert len(self.driver.broadcasted_turns) > 0, "No turn broadcasted"
        _, turn = self.driver.broadcasted_turns[-1]
        task_for_agent = turn.taskForAgent or {}
        assert task_for_agent.get("status") == expected_status, (
            f"Expected status {expected_status!r}, got {task_for_agent.get('status')!r}"
        )
        assert "test_evidence" in task_for_agent, (
            f"Expected 'test_evidence' in turn.taskForAgent, got keys: {list(task_for_agent.keys())}"
        )
        assert task_for_agent["test_evidence"] == expected_evidence

    def then_event_stamped_with_red_locked_at(self, event_id: str):
        stamps = [
            call.kwargs for call in self.driver.mock_bb.stamp_event.await_args_list
            if (call.args and call.args[0] == event_id) or call.kwargs.get("event_id") == event_id
        ]
        assert any("red_locked_at" in s for s in stamps), (
            f"Expected stamp_event to record 'red_locked_at' on {event_id}, calls: {self.driver.mock_bb.stamp_event.await_args_list}"
        )

    def then_event_stamped_with_atdd_cycle_sec(self, event_id: str):
        stamps = [
            call.kwargs for call in self.driver.mock_bb.stamp_event.await_args_list
            if (call.args and call.args[0] == event_id) or call.kwargs.get("event_id") == event_id
        ]
        assert any("atdd_cycle_sec" in s for s in stamps), (
            f"Expected stamp_event to record 'atdd_cycle_sec' on {event_id}, calls: {self.driver.mock_bb.stamp_event.await_args_list}"
        )


class TestPlanStepFarleyATDDScenarioT4:
    """Layer 1: Domain Scenarios for Scenario T-4."""

    @pytest.mark.asyncio
    async def test_red_locked_status_records_evidence_and_stamp(self):
        """
        Scenario: QE agent locks failing test specification with status='red_locked' and test_evidence.
        Given an active event
        When QE posts status='red_locked' with test runner failure evidence
        Then status code is 200, turn includes test_evidence, and red_locked_at is stamped.
        """
        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src.main import app

            mock_bb = AsyncMock()
            mock_brain = MagicMock()
            driver = PlanStepProtocolDriver(app, mock_bb, mock_brain)
            dsl = PlanStepDSL(driver)

            dsl.given_active_event_with_red_lock("evt-atdd-01")
            test_evidence = {"runner": "pytest", "exit_code": 1, "failed_assertion": "assert False"}

            await dsl.when_agent_updates_plan_step(
                event_id="evt-atdd-01",
                step_id="step-1",
                status="red_locked",
                role="qe",
                notes="Authoring Farley ATDD red test specification",
                test_evidence=test_evidence,
            )

            dsl.then_request_succeeded()
            dsl.then_broadcast_turn_contains_test_evidence("red_locked", test_evidence)
            dsl.then_event_stamped_with_red_locked_at("evt-atdd-01")

    @pytest.mark.asyncio
    async def test_green_verified_status_computes_cycle_time(self):
        """
        Scenario: Developer agent completes implementation with status='green_verified'.
        Given an active event with red_locked_at stamped
        When Developer posts status='green_verified' with passing evidence
        Then status code is 200, turn includes test_evidence, and atdd_cycle_sec is recorded.
        """
        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src.main import app

            mock_bb = AsyncMock()
            mock_brain = MagicMock()
            driver = PlanStepProtocolDriver(app, mock_bb, mock_brain)
            dsl = PlanStepDSL(driver)

            import time
            dsl.given_active_event_with_red_lock("evt-atdd-02", red_locked_at=time.time() - 45.0)
            passing_evidence = {"runner": "pytest", "exit_code": 0, "passed_tests": 12}

            await dsl.when_agent_updates_plan_step(
                event_id="evt-atdd-02",
                step_id="step-1",
                status="green_verified",
                role="developer",
                notes="Implementation complete; all tests passing",
                test_evidence=passing_evidence,
            )

            dsl.then_request_succeeded()
            dsl.then_broadcast_turn_contains_test_evidence("green_verified", passing_evidence)
            dsl.then_event_stamped_with_atdd_cycle_sec("evt-atdd-02")


# =========================================================================
# Batch 1 ATDD (Step 6 / T-10) — Migrated to Pure-Redis Snapshots (Slice 2C)
# =========================================================================


async def _get_headhunter_pending_redis(
    *,
    env: dict[str, str],
    mock_bb: AsyncMock,
    gitlab_snapshot: object = None,
    github_snapshot: object = None,
    gitlab_snapshot_exc: Exception | None = None,
    github_snapshot_exc: Exception | None = None,
):
    """Layer 3 Protocol Driver for pure-Redis GET /queue/headhunter/pending (zero HTTP)."""
    async def _get_snap(platform: str):
        if platform == "gitlab":
            if gitlab_snapshot_exc is not None:
                raise gitlab_snapshot_exc
            return gitlab_snapshot
        if platform == "github":
            if github_snapshot_exc is not None:
                raise github_snapshot_exc
            return github_snapshot
        return None

    mock_bb.get_headhunter_snapshot = AsyncMock(side_effect=_get_snap)
    if not isinstance(getattr(mock_bb, "get_waiting_approval_events", None), AsyncMock):
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        with patch.dict(os.environ, env, clear=False):
            with patch("httpx.AsyncClient", side_effect=_forbid_http_client):
                from src import dependencies
                from src.main import app

                original_bb = dependencies._blackboard
                dependencies._blackboard = mock_bb
                try:
                    transport = ASGITransport(app=app)
                    async with AsyncClient(transport=transport, base_url="http://test") as client:
                        return await client.get("/queue/headhunter/pending")
                finally:
                    dependencies._blackboard = original_bb


def _github_pending_fixtures():
    gh_snap = _make_snapshot(
        "github",
        items=[
            {
                "platform": "github",
                "item_kind": "pr",
                "item_id": 77,
                "project_ref": "The-Darwin-Project/BlackBoard",
                "title": "Queued PR",
                "author": "octocat",
                "url": "https://github.com/The-Darwin-Project/BlackBoard/pull/77",
                "status": "queued",
                "queue_position": 1,
                "enqueued_at": "2026-09-01T00:00:00Z",
            }
        ],
    )
    issue_event = _make_headhunter_event(
        "evt-issue-t10",
        github_issue_context={
            "owner": "The-Darwin-Project",
            "repo": "BlackBoard",
            "issue_number": 233,
            "title": "Active issue title",
            "author": "octocat",
            "html_url": "https://github.com/The-Darwin-Project/BlackBoard/issues/233",
            "created_at": "2026-09-01T00:01:00Z",
        },
    )
    mock_bb = AsyncMock()
    mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-issue-t10": "active"})
    mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])
    mock_bb.get_event = AsyncMock(return_value=issue_event)
    return mock_bb, gh_snap


class TestATDDT10QueuePendingDecoupling:
    """Layer 1-4 ATDD scenarios for T-10 migrated to pure-Redis snapshots."""

    @pytest.mark.asyncio
    async def test_t10a_gitlab_host_unset_still_returns_github_queued_and_active_items(self):
        """Given GITLAB_HOST="" and GitHub Redis snapshot + active issue event
        When GET /queue/headhunter/pending is called
        Then HTTP 200 returns GitHub queued PRs and active Issues with zero outbound HTTP."""
        mock_bb, gh_snap = _github_pending_fixtures()
        resp = await _get_headhunter_pending_redis(
            env={"GITLAB_HOST": "", "HEADHUNTER_ENABLED": "true", "HEADHUNTER_GITHUB_ENABLED": "true"},
            mock_bb=mock_bb,
            github_snapshot=gh_snap,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert any(i.get("pr_number") == 77 and i.get("action") == "queued" for i in data)
        issues = [i for i in data if i.get("issue_number") == 233]
        assert len(issues) == 1
        assert issues[0]["issue_title"] == "Active issue title"
        assert "pr_number" not in issues[0]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("failure_mode", ["none_snap", "partial_error", "redis_exc"])
    async def test_t10b_gitlab_snapshot_failures_skip_gitlab_and_return_github_items(self, failure_mode):
        """Given GitLab snapshot is missing, reports partial_error, or fails Redis lookup
        When GET /queue/headhunter/pending is called
        Then GitLab is isolated and GitHub queued & active items still appear with zero HTTP calls."""
        mock_bb, gh_snap = _github_pending_fixtures()
        kwargs: dict = {
            "env": {
                "GITLAB_HOST": "gitlab.example.com",
                "HEADHUNTER_ENABLED": "true",
                "HEADHUNTER_GITHUB_ENABLED": "true",
            },
            "mock_bb": mock_bb,
            "github_snapshot": gh_snap,
        }
        if failure_mode == "partial_error":
            kwargs["gitlab_snapshot"] = _make_snapshot(
                "gitlab", partial_error="HTTP 500", breaker_state="open", items=[]
            )
        elif failure_mode == "redis_exc":
            kwargs["gitlab_snapshot_exc"] = RuntimeError("redis timeout")

        resp = await _get_headhunter_pending_redis(**kwargs)
        assert resp.status_code == 200
        data = resp.json()
        assert any(i.get("pr_number") == 77 for i in data), f"GitHub queued PR hidden on {failure_mode}"
        assert any(i.get("issue_number") == 233 for i in data), f"GitHub active Issue hidden on {failure_mode}"

    @pytest.mark.asyncio
    async def test_t10c_headhunter_enabled_false_with_github_enabled_true_returns_github_items(self):
        """Given HEADHUNTER_ENABLED=false and HEADHUNTER_GITHUB_ENABLED=true
        When GET /queue/headhunter/pending is called
        Then GitLab snapshot is skipped (zero HTTP calls) and GitHub items are returned."""
        mock_bb, gh_snap = _github_pending_fixtures()
        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 11,
                    "project_ref": "org/repo",
                    "title": "Hidden GL MR",
                    "status": "pending",
                }
            ],
        )
        resp = await _get_headhunter_pending_redis(
            env={
                "GITLAB_HOST": "gitlab.example.com",
                "HEADHUNTER_ENABLED": "false",
                "HEADHUNTER_GITHUB_ENABLED": "true",
            },
            mock_bb=mock_bb,
            gitlab_snapshot=gl_snap,
            github_snapshot=gh_snap,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert not any(i.get("platform") == "gitlab" for i in data)
        assert any(i.get("pr_number") == 77 for i in data)
        assert any(i.get("issue_number") == 233 for i in data)

    @pytest.mark.asyncio
    async def test_t10d_pure_redis_pending_makes_zero_httpx_calls_even_with_gitlab_host(self):
        """Given GITLAB_HOST and HEADHUNTER_ENABLED=true
        When GET /queue/headhunter/pending runs
        Then zero outbound httpx.AsyncClient calls are made."""
        mock_bb = AsyncMock()
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 5,
                    "project_ref": "org/repo",
                    "title": "Snapshot MR",
                    "url": "https://gitlab.example.com/org/repo/-/merge_requests/5",
                    "status": "pending",
                    "enqueued_at": "2026-09-01T00:00:00Z",
                    "raw": {"todo_id": 55, "action": "assigned"},
                }
            ],
        )
        resp = await _get_headhunter_pending_redis(
            env={
                "GITLAB_HOST": "https://gitlab.example.com/",
                "HEADHUNTER_ENABLED": "true",
                "HEADHUNTER_GITHUB_ENABLED": "false",
            },
            mock_bb=mock_bb,
            gitlab_snapshot=gl_snap,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["mr_iid"] == 5

    @pytest.mark.asyncio
    async def test_t10e_both_flags_false_returns_empty_list(self):
        """Given HEADHUNTER_ENABLED=false and HEADHUNTER_GITHUB_ENABLED=false
        When GET /queue/headhunter/pending is called
        Then HTTP 200 returns [] with zero outbound HTTP calls."""
        mock_bb, gh_snap = _github_pending_fixtures()
        resp = await _get_headhunter_pending_redis(
            env={
                "GITLAB_HOST": "gitlab.example.com",
                "HEADHUNTER_ENABLED": "false",
                "HEADHUNTER_GITHUB_ENABLED": "false",
            },
            mock_bb=mock_bb,
            github_snapshot=gh_snap,
        )
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_t10f_malformed_dict_snapshot_and_missing_fields_do_not_crash_endpoint(self):
        """Malformed snapshot shapes, non-dict elements, non-numeric item_id, and None fields must not raise 500."""
        mock_bb = AsyncMock()
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})

        for bad_snap in ({"unexpected": "shape"}, {"items": "not-a-list"}):
            resp1 = await _get_headhunter_pending_redis(
                env={
                    "GITLAB_HOST": "gitlab.example.com",
                    "HEADHUNTER_ENABLED": "true",
                    "HEADHUNTER_GITHUB_ENABLED": "false",
                },
                mock_bb=mock_bb,
                gitlab_snapshot=bad_snap,
            )
            assert resp1.status_code == 200
            assert resp1.json() == []

        mixed_dict_snap = {
            "platform": "gitlab",
            "enabled": True,
            "items": [
                "not-a-dict",
                None,
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": "abc",
                    "project_ref": None,
                    "title": None,
                    "author": None,
                    "url": None,
                    "ci_status": None,
                    "status": None,
                    "enqueued_at": None,
                    "raw": None,
                },
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 9,
                    "project_ref": "org/repo",
                    "title": "Valid",
                    "url": "https://gitlab.example.com/org/repo/-/merge_requests/9",
                    "status": "pending",
                    "enqueued_at": "2026-09-01T00:00:00Z",
                    "raw": {"todo_id": 2, "action": "assigned"},
                },
            ],
        }
        resp2 = await _get_headhunter_pending_redis(
            env={
                "GITLAB_HOST": "gitlab.example.com",
                "HEADHUNTER_ENABLED": "true",
                "HEADHUNTER_GITHUB_ENABLED": "false",
            },
            mock_bb=mock_bb,
            gitlab_snapshot=mixed_dict_snap,
        )
        assert resp2.status_code == 200
        rows = resp2.json()
        assert any(r.get("mr_iid") == 9 and r.get("todo_id") == 2 for r in rows)
        assert all(isinstance(r, dict) and isinstance(r.get("created_at"), str) for r in rows)


# =========================================================================
# Slice 2C ATDD (Step 8 / T-13): Pure-Redis /pending, /status & /active SHA
# =========================================================================


class HeadhunterQueueProtocolDriver:
    """Layer 3 Protocol Driver for /queue/headhunter/* and /queue/active."""

    def __init__(self, mock_bb: AsyncMock, mock_hh: Any = None):
        self.mock_bb = mock_bb
        self.mock_hh = mock_hh

    async def request(
        self,
        method: str,
        path: str,
        *,
        env: dict[str, str] | None = None,
        json_body: dict | None = None,
        headers: dict[str, str] | None = None,
        forbid_http: bool = True,
    ):
        mock_brain = MagicMock()
        mock_brain.agents = {"_headhunter": self.mock_hh} if self.mock_hh is not None else {}

        env_vars = {
            "HEADHUNTER_ENABLED": "true",
            "HEADHUNTER_GITHUB_ENABLED": "true",
            "GITLAB_HOST": "gitlab.example.com",
        }
        if env:
            env_vars.update(env)

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            with patch.dict(os.environ, env_vars, clear=False):
                ctx_http = (
                    patch("httpx.AsyncClient", side_effect=_forbid_http_client)
                    if forbid_http
                    else patch("httpx.AsyncClient")
                )
                with ctx_http:
                    from src import dependencies
                    from src.main import app

                    orig_bb = dependencies._blackboard
                    orig_brain = dependencies._brain
                    dependencies._blackboard = self.mock_bb
                    dependencies._brain = mock_brain
                    app.dependency_overrides[dependencies.get_blackboard] = lambda: self.mock_bb
                    app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
                    try:
                        transport = ASGITransport(app=app)
                        async with AsyncClient(transport=transport, base_url="http://test") as client:
                            return await client.request(
                                method, path, json=json_body, headers=headers or {}
                            )
                    finally:
                        app.dependency_overrides.clear()
                        dependencies._blackboard = orig_bb
                        dependencies._brain = orig_brain


class TestATDDT13PureRedisPendingAndStatus:
    """Layer 1-4 ATDD scenarios for T-13 (pure-Redis /pending, /status, /active SHA)."""

    @pytest.mark.asyncio
    async def test_t13a_pending_merges_snapshots_active_and_waiting_without_duplicating_parked_gitlab_mr(self):
        """Given GitLab snapshot (parked MR !42 + queued MR !99), GitHub snapshot (PR #77),
        active Issue #233, and waiting_approval GitLab MR !42
        When GET /queue/headhunter/pending is called
        Then HTTP 200 returns list[dict] with zero outbound HTTP calls, additive status/check_status fields,
        and MR !42 appears ONCE without duplication."""
        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 42,
                    "project_ref": "group/repo",
                    "title": "Parked MR 42",
                    "author": "alice",
                    "url": "https://gitlab.example.com/group/repo/-/merge_requests/42",
                    "ci_status": "success",
                    "status": "pending",
                    "enqueued_at": "2026-09-01T00:00:00Z",
                    "raw": {"todo_id": 420, "action": "review_requested", "project_id": 100},
                },
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 99,
                    "project_ref": "group/repo",
                    "title": "Queued MR 99",
                    "author": "bob",
                    "url": "https://gitlab.example.com/group/repo/-/merge_requests/99",
                    "ci_status": "failed",
                    "status": "queued",
                    "queue_position": 1,
                    "enqueued_at": "2026-09-01T00:02:00Z",
                    "raw": {"todo_id": 421, "action": "assigned", "project_id": 100},
                },
            ],
        )
        gh_snap = _make_snapshot(
            "github",
            items=[
                {
                    "platform": "github",
                    "item_kind": "pr",
                    "item_id": 77,
                    "project_ref": "The-Darwin-Project/BlackBoard",
                    "title": "Queued PR 77",
                    "author": "octocat",
                    "url": "https://github.com/The-Darwin-Project/BlackBoard/pull/77",
                    "ci_status": "success",
                    "status": "queued",
                    "queue_position": 1,
                    "enqueued_at": "2026-09-01T00:01:00Z",
                }
            ],
        )

        from src.models import EventDocument, EventEvidence, EventInput, EventStatus

        parked_gl = EventDocument(
            id="evt-gl-wait42",
            source="headhunter",
            service="repo",
            status=EventStatus.WAITING_APPROVAL,
            event=EventInput(
                reason="parked",
                evidence=EventEvidence(
                    display_text="GitLab MR !42",
                    source_type="headhunter",
                    domain="complicated",
                    severity="info",
                    gitlab_context={
                        "todo_id": 420,
                        "project_id": 100,
                        "project_path": "group/repo",
                        "mr_iid": 42,
                        "mr_title": "Parked MR 42",
                        "author": "alice",
                        "pipeline_status": "success",
                        "target_url": "https://gitlab.example.com/group/repo/-/merge_requests/42",
                        "created_at": "2026-09-01T00:00:00Z",
                    },
                ),
            ),
        )
        active_issue = _make_headhunter_event(
            "evt-gh-issue233",
            github_issue_context={
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "issue_number": 233,
                "title": "Active issue",
                "author": "octocat",
                "html_url": "https://github.com/The-Darwin-Project/BlackBoard/issues/233",
                "created_at": "2026-09-01T00:03:00Z",
            },
        )

        events_by_id = {"evt-gl-wait42": parked_gl, "evt-gh-issue233": active_issue}
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: {"gitlab": gl_snap, "github": gh_snap}.get(p)
        )
        mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-gh-issue233": "active"})
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=["evt-gl-wait42"])
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: events_by_id.get(eid))

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        resp = await driver.request("GET", "/queue/headhunter/pending")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

        mr42_rows = [r for r in data if r.get("platform") == "gitlab" and r.get("mr_iid") == 42]
        assert len(mr42_rows) == 1, f"Parked GitLab MR !42 duplicated or missing: {mr42_rows}"
        assert (mr42_rows[0].get("status") == "waiting_approval") or (
            mr42_rows[0].get("action") == "waiting_approval"
        )

        mr99_rows = [r for r in data if r.get("platform") == "gitlab" and r.get("mr_iid") == 99]
        assert len(mr99_rows) == 1
        assert mr99_rows[0]["queue_position"] == 1
        assert mr99_rows[0]["pipeline_status"] == "failed"

        pr77_rows = [r for r in data if r.get("platform") == "github" and r.get("pr_number") == 77]
        assert len(pr77_rows) == 1
        assert pr77_rows[0]["check_status"] == "success"
        assert pr77_rows[0]["queue_position"] == 1
        assert pr77_rows[0]["status"] == "queued"

        assert any(r.get("issue_number") == 233 for r in data)

    @pytest.mark.asyncio
    async def test_t13b_cold_start_expired_snapshot_returns_active_and_waiting_and_null_last_poll_at(self):
        """Given expired/missing Redis snapshots (get_headhunter_snapshot returns None)
        When GET /queue/headhunter/pending and GET /queue/headhunter/status are called
        Then /pending returns active + waiting_approval Blackboard events and /status reports last_poll_at: null."""
        from src.models import EventDocument, EventEvidence, EventInput, EventStatus

        waiting_pr = EventDocument(
            id="evt-wait-pr",
            source="headhunter",
            service="BlackBoard",
            status=EventStatus.WAITING_APPROVAL,
            event=EventInput(
                reason="wait",
                evidence=EventEvidence(
                    display_text="PR 88",
                    source_type="headhunter",
                    domain="complicated",
                    severity="info",
                    github_context={
                        "owner": "The-Darwin-Project",
                        "repo": "BlackBoard",
                        "pr_number": 88,
                        "pr_title": "Waiting PR",
                        "author": "octocat",
                        "pr_url": "https://github.com/The-Darwin-Project/BlackBoard/pull/88",
                        "created_at": "2026-09-01T00:00:00Z",
                    },
                ),
            ),
        )
        active_pr = _make_headhunter_event(
            "evt-act-pr",
            github_context={
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "pr_number": 89,
                "pr_title": "Active PR",
                "author": "octocat",
                "pr_url": "https://github.com/The-Darwin-Project/BlackBoard/pull/89",
                "created_at": "2026-09-01T00:01:00Z",
            },
        )
        events = {"evt-wait-pr": waiting_pr, "evt-act-pr": active_pr}
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(return_value=None)
        mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-act-pr": "active"})
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=["evt-wait-pr"])
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: events.get(eid))

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        pending_resp = await driver.request("GET", "/queue/headhunter/pending")
        assert pending_resp.status_code == 200
        pending = pending_resp.json()
        assert {r.get("pr_number") for r in pending} == {88, 89}

        status_resp = await driver.request("GET", "/queue/headhunter/status")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["platforms"]["gitlab"]["last_poll_at"] is None
        assert status_body["platforms"]["github"]["last_poll_at"] is None

    @pytest.mark.asyncio
    async def test_t13c_status_redacts_secrets_and_caps_error_strings(self):
        """Given snapshots with token/PEM secrets and >200-char errors
        When GET /queue/headhunter/status is called
        Then secrets are redacted via redact_pii and errors are capped <= 200 chars."""
        long_gl_err = "HTTP 500 PRIVATE-TOKEN: glpat-secret1234567890abcd " + ("x" * 300)
        long_gh_err = "Bearer ghp_secretToken9876543210xyz -----BEGIN RSA PRIVATE KEY----- MIIB " + ("y" * 300)
        gl_snap = _make_snapshot(
            "gitlab",
            enabled=True,
            partial_error=long_gl_err,
            breaker_state="open",
            consecutive_failures=3,
            next_retry_at=1_700_000_300.0,
            last_error=long_gl_err,
        )
        gh_snap = _make_snapshot(
            "github",
            enabled=True,
            partial_error=long_gh_err,
            breaker_state="half_open",
            consecutive_failures=3,
            next_retry_at=1_700_000_900.0,
            last_error=long_gh_err,
        )
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: {"gitlab": gl_snap, "github": gh_snap}.get(p)
        )

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        resp = await driver.request("GET", "/queue/headhunter/status")
        assert resp.status_code == 200
        raw_text = resp.text
        assert "glpat-secret1234567890abcd" not in raw_text
        assert "ghp_secretToken9876543210xyz" not in raw_text
        assert "BEGIN RSA PRIVATE KEY" not in raw_text

        body = resp.json()
        for plat in ("gitlab", "github"):
            pdata = body["platforms"][plat]
            for key in ("enabled", "pending_count", "queued_count", "last_poll_at", "partial_error", "breaker"):
                assert key in pdata
            assert len(pdata["partial_error"] or "") <= 200
            brk = pdata["breaker"]
            for bkey in ("state", "consecutive_failures", "next_retry_at", "last_error"):
                assert bkey in brk
            assert len(brk["last_error"] or "") <= 200

    @pytest.mark.asyncio
    async def test_t13d_queue_active_includes_approval_requested_sha(self):
        """Given active events with and without approval_requested_sha
        When GET /queue/active is called
        Then each row includes approval_requested_sha (SHA string or None)."""
        evt_sha = _make_event_document("evt-sha-01")
        evt_sha.approval_requested_sha = "deadbeef1234567890abcdef1234567890abcdef"
        evt_none = _make_event_document("evt-sha-02")

        mock_bb = AsyncMock()
        mock_bb.get_active_events = AsyncMock(return_value=["evt-sha-01", "evt-sha-02"])
        mock_bb.get_event = AsyncMock(
            side_effect=lambda eid: {"evt-sha-01": evt_sha, "evt-sha-02": evt_none}.get(eid)
        )

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        resp = await driver.request("GET", "/queue/active")
        assert resp.status_code == 200
        by_id = {row["id"]: row for row in resp.json()}
        assert by_id["evt-sha-01"]["approval_requested_sha"] == "deadbeef1234567890abcdef1234567890abcdef"
        assert "approval_requested_sha" in by_id["evt-sha-02"]
        assert by_id["evt-sha-02"]["approval_requested_sha"] is None

    @pytest.mark.asyncio
    async def test_t13e_waiting_approval_includes_approval_requested_sha_and_pending_filters_closed_events(self):
        """Given waiting_approval events with/without approval_requested_sha and a CLOSED headhunter event
        When GET /queue/waiting_approval and GET /queue/headhunter/pending are called
        Then /waiting_approval exposes approval_requested_sha and /pending excludes CLOSED events."""
        from src.models import EventStatus

        evt_wait = _make_headhunter_event(
            "evt-wait-sha-1",
            github_context={
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "pr_number": 501,
                "pr_title": "Waiting PR",
                "author": "octocat",
                "pr_url": "https://github.com/The-Darwin-Project/BlackBoard/pull/501",
            },
        )
        evt_wait.status = EventStatus.WAITING_APPROVAL
        evt_wait.approval_requested_sha = "cafebabe1234567890abcdef1234567890abcdef"

        evt_wait_none = _make_event_document("evt-wait-sha-2")
        evt_wait_none.status = EventStatus.WAITING_APPROVAL

        evt_closed = _make_headhunter_event(
            "evt-closed-hh",
            github_context={
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "pr_number": 502,
                "pr_title": "Closed PR",
                "author": "octocat",
                "pr_url": "https://github.com/The-Darwin-Project/BlackBoard/pull/502",
            },
        )
        evt_closed.status = EventStatus.CLOSED

        by_id_map = {
            "evt-wait-sha-1": evt_wait,
            "evt-wait-sha-2": evt_wait_none,
            "evt-closed-hh": evt_closed,
        }
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(return_value=None)
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=["evt-wait-sha-1", "evt-wait-sha-2"])
        mock_bb.get_active_events_with_status = AsyncMock(return_value={"evt-closed-hh": "active"})
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: by_id_map.get(eid))

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        wait_resp = await driver.request("GET", "/queue/waiting_approval")
        assert wait_resp.status_code == 200
        wait_by_id = {row["id"]: row for row in wait_resp.json()}
        assert wait_by_id["evt-wait-sha-1"]["approval_requested_sha"] == "cafebabe1234567890abcdef1234567890abcdef"
        assert "approval_requested_sha" in wait_by_id["evt-wait-sha-2"]
        assert wait_by_id["evt-wait-sha-2"]["approval_requested_sha"] is None

        pend_resp = await driver.request("GET", "/queue/headhunter/pending")
        assert pend_resp.status_code == 200
        pr_nums = {r.get("pr_number") for r in pend_resp.json()}
        assert 501 in pr_nums
        assert 502 not in pr_nums

    @pytest.mark.asyncio
    async def test_t13f_pending_dedups_waiting_approval_project_id_only_via_snapshot_link(self):
        """M7: Given a waiting_approval GitLab event with project_id=100 (no project_path),
        a GitLab snapshot row linking 100 <-> 'group/repo', and a duplicate project_path-only
        snapshot row for MR !42
        When GET /queue/headhunter/pending is called
        Then parked MR !42 appears ONCE without duplication."""
        from src.models import EventDocument, EventEvidence, EventInput, EventStatus

        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 42,
                    "project_ref": "group/repo",
                    "title": "Linked MR 42",
                    "author": "alice",
                    "url": "https://gitlab.example.com/group/repo/-/merge_requests/42",
                    "status": "pending",
                    "enqueued_at": "2026-09-01T00:00:00Z",
                    "raw": {"todo_id": 420, "action": "review_requested", "project_id": 100},
                },
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 42,
                    "project_ref": "group/repo",
                    "title": "Path-only duplicate MR 42",
                    "author": "alice",
                    "url": "https://gitlab.example.com/group/repo/-/merge_requests/42",
                    "status": "queued",
                    "queue_position": 1,
                    "enqueued_at": "2026-09-01T00:01:00Z",
                    "raw": {"todo_id": 421, "action": "assigned"},
                },
            ],
        )

        parked_pid_only = EventDocument(
            id="evt-gl-pidonly-42",
            source="headhunter",
            service="repo",
            status=EventStatus.WAITING_APPROVAL,
            event=EventInput(
                reason="parked",
                evidence=EventEvidence(
                    display_text="GitLab MR !42",
                    source_type="headhunter",
                    domain="complicated",
                    severity="info",
                    gitlab_context={
                        "todo_id": 420,
                        "project_id": 100,
                        "project_path": "",
                        "mr_iid": 42,
                        "mr_title": "Linked MR 42",
                        "author": "alice",
                        "pipeline_status": "success",
                        "target_url": "https://gitlab.example.com/group/repo/-/merge_requests/42",
                        "created_at": "2026-09-01T00:00:00Z",
                    },
                ),
            ),
        )

        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: gl_snap if p == "gitlab" else None
        )
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=["evt-gl-pidonly-42"])
        mock_bb.get_event = AsyncMock(return_value=parked_pid_only)

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        resp = await driver.request("GET", "/queue/headhunter/pending")
        assert resp.status_code == 200
        mr42_rows = [r for r in resp.json() if r.get("platform") == "gitlab" and r.get("mr_iid") == 42]
        assert len(mr42_rows) == 1, f"Expected single deduplicated row for MR !42, got {mr42_rows}"
        assert mr42_rows[0]["status"] == "waiting_approval"


# =========================================================================
# Slice 2C ATDD (Step 8 / T-14): Operator Controls & Dynamic Case-Insensitive RBAC
# =========================================================================


def _make_fake_headhunter(mock_bb=None):
    """Construct a real Headhunter instance with mocked VCS network/LLM calls so tests
    exercise real trigger_poll, reset_breaker, operate_item, _with_poll_lock,
    _persist_platform_snapshot, and request_promote boundaries."""
    from src.agents.headhunter import Headhunter

    bb = mock_bb if mock_bb is not None else AsyncMock()
    hh = Headhunter(bb, gitlab_enabled=False)
    hh.analyze_and_plan = AsyncMock(side_effect=AssertionError("analyze_and_plan forbidden on HTTP route"))
    hh._gitlab.dismiss_todo = AsyncMock(return_value=True)
    hh._gitlab.mark_todo_done = AsyncMock(return_value=True)
    hh._gitlab._dismiss_todos_best_effort = AsyncMock(return_value=None)
    hh._github._manager = MagicMock()
    hh._github._manager.get_installation_for_repo = MagicMock(return_value="12345")
    hh._github._add_labels = AsyncMock(return_value=True)
    hh._github._remove_label = AsyncMock(return_value=True)
    hh.request_promote = MagicMock(wraps=hh.request_promote)
    return hh


def _reset_operator_debounces() -> None:
    """Explicitly clear route-level Headhunter operator debounce timestamps (M6)."""
    from src.routes import queue as queue_routes

    queue_routes._hh_last_poll_ts = None
    queue_routes._hh_last_breaker_reset_ts.clear()
    queue_routes._hh_last_item_action_ts.clear()


class TestATDDT14OperatorControlsAndRBAC:
    """Layer 1-4 ATDD scenarios for T-14 (operator controls + RBAC + non-blocking lock)."""

    @pytest.fixture(autouse=True)
    def _clear_debounces(self):
        _reset_operator_debounces()
        yield
        _reset_operator_debounces()

    @pytest.mark.asyncio
    async def test_t14a_operator_endpoints_permitted_when_auth_disabled(self, monkeypatch):
        """Given DEX_ENABLED=false and TRUSTED_PROXY_ENABLED=false
        When operator POSTs to /queue/headhunter/poll
        Then dev/local mode permits the call with HTTP 202."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        hh = _make_fake_headhunter()
        mock_bb = AsyncMock()
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)
        resp = await driver.request("POST", "/queue/headhunter/poll")
        assert resp.status_code == 202
        assert resp.json() == {"triggered": True, "debounced": False}
        assert hh._poll_wake_signal.is_set()

    @pytest.mark.asyncio
    async def test_t14b_operator_rbac_enforces_401_403_mixed_case_and_audit_logs(self, monkeypatch, caplog):
        """Given DEX_ENABLED=true
        When unauthenticated, unauthorized, empty-union, and mixed-case OBS_ADMIN_GROUPS/APPROVER_GROUPS callers hit operator controls
        Then 401/403 fail closed, mixed-case groups match case-insensitively, and BOTH allowed/denied are audit-logged."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        hh = _make_fake_headhunter()
        mock_bb = AsyncMock()
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        with caplog.at_level("INFO"):
            # 1. Unauthenticated -> 401 + audit log
            r401 = await driver.request("POST", "/queue/headhunter/poll")
            assert r401.status_code == 401

            # 2. Empty union -> 403 fail-closed
            monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
            monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset())
            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "u1", "email": "alice@example.com", "name": "Alice", "groups": ["admins"]},
            )
            r403_empty = await driver.request(
                "POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-1"}
            )
            assert r403_empty.status_code == 403

            # 3. Non-matching group -> 403
            monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset({"Darwin-Admins"}))
            monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"Maintainers"}))
            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "u2", "email": "bob@example.com", "name": "Bob", "groups": ["viewers"]},
            )
            r403_role = await driver.request(
                "POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-2"}
            )
            assert r403_role.status_code == 403

            # 4. Mixed-case match on OBS_ADMIN_GROUPS -> 202 allowed
            _reset_operator_debounces()
            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "u3", "email": "admin@example.com", "name": "Admin", "groups": ["darwin-admins"]},
            )
            r_admin = await driver.request(
                "POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-3"}
            )
            assert r_admin.status_code == 202
            assert r_admin.json() == {"triggered": True, "debounced": False}

            # 5. Mixed-case match on APPROVER_GROUPS -> 202 allowed
            _reset_operator_debounces()
            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "u4", "email": "approver@example.com", "name": "Appr", "groups": ["MAINTAINERS"]},
            )
            r_appr = await driver.request(
                "POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-4"}
            )
            assert r_appr.status_code == 202
            assert r_appr.json() == {"triggered": True, "debounced": False}

        logs_joined = "\n".join(rec.getMessage() for rec in caplog.records)
        assert "Denied Headhunter operator poll: unauthenticated" in logs_joined
        assert "Denied Headhunter operator poll for alice@example.com" in logs_joined
        assert "Denied Headhunter operator poll for bob@example.com" in logs_joined
        assert "Allowed Headhunter operator poll for admin@example.com" in logs_joined
        assert "Allowed Headhunter operator poll for approver@example.com" in logs_joined

    @pytest.mark.asyncio
    async def test_t14c_poll_busy_lock_409_wake_and_10s_debounce_with_cooldown_expiry(self, monkeypatch):
        """Given Headhunter with _poll_lock and _poll_wake_signal
        When _poll_lock is busy -> 409 Retry-After: 5;
        When unlocked -> initial POST returns 202 and sets _poll_wake_signal;
        When repeated within 10s -> 202 debounced=True without re-setting _poll_wake_signal;
        When >10s elapses -> 202 triggered=True again."""
        import time as _time

        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        hh = _make_fake_headhunter()
        mock_bb = AsyncMock()
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        # 1. Busy _poll_lock -> 409 Conflict with Retry-After: 5
        await hh._poll_lock.acquire()
        orig_wait_for = asyncio.wait_for

        async def _fast_wait_for(aw, timeout=None):
            return await orig_wait_for(aw, timeout=0.01)

        try:
            with patch("src.routes.queue.asyncio.wait_for", side_effect=_fast_wait_for):
                r_busy = await driver.request("POST", "/queue/headhunter/poll")
        finally:
            hh._poll_lock.release()
        assert r_busy.status_code == 409
        assert r_busy.headers.get("Retry-After") == "5"
        assert not hh._poll_wake_signal.is_set()

        # 2. Local isolated monotonic clock for cooldown hit & expiry
        orig_monotonic = _time.monotonic
        offset = [0.0]
        monkeypatch.setattr(_time, "monotonic", lambda: orig_monotonic() + offset[0])

        r_ok = await driver.request("POST", "/queue/headhunter/poll")
        assert r_ok.status_code == 202
        assert r_ok.json() == {"triggered": True, "debounced": False}
        assert hh._poll_wake_signal.is_set()

        # 3. Immediate repeat within 10s -> debounced (wake signal stays clear)
        hh._poll_wake_signal.clear()
        r_debounced = await driver.request("POST", "/queue/headhunter/poll")
        assert r_debounced.status_code == 202
        assert r_debounced.json() == {"triggered": False, "debounced": True}
        assert not hh._poll_wake_signal.is_set()

        # 4. After 10.5s cooldown expiry -> wakes again
        offset[0] += 10.5
        r_after = await driver.request("POST", "/queue/headhunter/poll")
        assert r_after.status_code == 202
        assert r_after.json() == {"triggered": True, "debounced": False}
        assert hh._poll_wake_signal.is_set()

    @pytest.mark.asyncio
    async def test_t14d_breaker_reset_validates_platform_resets_wakes_and_per_platform_cooldown(self, monkeypatch):
        """Given open GitLab and GitHub breakers
        When POST /queue/headhunter/breaker/{platform}/reset is called
        Then invalid platform -> 422, valid -> 200 closed + wakes poll, and repeat -> 202 debounced=True."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        hh = _make_fake_headhunter()
        hh._breakers["gitlab"].state = "open"
        hh._breakers["gitlab"].consecutive_failures = 3
        hh._breakers["github"].state = "open"
        hh._breakers["github"].consecutive_failures = 3

        mock_bb = AsyncMock()
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        r_bad = await driver.request("POST", "/queue/headhunter/breaker/bitbucket/reset")
        assert r_bad.status_code == 422

        r_gl = await driver.request("POST", "/queue/headhunter/breaker/gitlab/reset")
        assert r_gl.status_code == 200
        assert r_gl.json() == {"reset": True, "debounced": False, "platform": "gitlab", "state": "closed"}
        assert hh._breakers["gitlab"].state == "closed"
        assert hh._breakers["gitlab"].consecutive_failures == 0
        assert hh._poll_wake_signal.is_set()

        # Immediate repeat for gitlab -> 202 debounced; github remains unaffected and succeeds with 200
        hh._poll_wake_signal.clear()
        r_gl_rep = await driver.request("POST", "/queue/headhunter/breaker/gitlab/reset")
        assert r_gl_rep.status_code == 202
        assert r_gl_rep.json() == {"reset": False, "debounced": True, "platform": "gitlab"}
        assert not hh._poll_wake_signal.is_set()

        r_gh = await driver.request("POST", "/queue/headhunter/breaker/github/reset")
        assert r_gh.status_code == 200
        assert r_gh.json() == {"reset": True, "debounced": False, "platform": "github", "state": "closed"}
        assert hh._breakers["github"].state == "closed"
        assert hh._poll_wake_signal.is_set()

    @pytest.mark.asyncio
    async def test_t14e_items_action_rejects_ssrf_url_fields_non_queued_and_busy_lock(self, monkeypatch):
        """Given POST /queue/headhunter/items/{action}
        When dot-segments / SSRF characters, non-queued PR on installed repo, or busy _poll_lock are sent
        Then 422, 404/409 membership rejection, zero arbitrary URL fields, and 409 Retry-After: 5 are enforced."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        hh = _make_fake_headhunter()
        gh_snap = _make_snapshot(
            "github",
            items=[
                {
                    "platform": "github",
                    "item_kind": "pr",
                    "item_id": 77,
                    "project_ref": "The-Darwin-Project/BlackBoard",
                    "status": "queued",
                    "queue_position": 1,
                }
            ],
        )
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: gh_snap if p == "github" else None
        )
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        # 1. SSRF / dot-segment / disallowed char inputs -> 422
        bad_payloads = [
            {"platform": "github", "owner": "..", "repo": "BlackBoard", "item_number": 77},
            {"platform": "github", "owner": ".", "repo": "BlackBoard", "item_number": 77},
            {"platform": "github", "owner": "org", "repo": "repo?x=1", "item_number": 77},
            {"platform": "github", "owner": "org", "repo": "repo#frag", "item_number": 77},
            {"platform": "github", "owner": "org@evil", "repo": "repo", "item_number": 77},
            {"platform": "github", "owner": "org", "repo": "bad repo", "item_number": 77},
            {"platform": "gitlab", "project_id": "../secret", "item_number": 42},
        ]
        for payload in bad_payloads:
            r_bad = await driver.request("POST", "/queue/headhunter/items/promote", json_body=payload)
            assert r_bad.status_code == 422, f"Expected 422 for {payload}, got {r_bad.status_code}"

        # 2. Arbitrary URL fields absent from request schema (and rejected if extra=forbid)
        from src.routes import queue as queue_routes

        req_models = [
            obj for obj in vars(queue_routes).values()
            if isinstance(obj, type) and hasattr(obj, "model_fields") and "item_number" in obj.model_fields
        ]
        assert req_models, "Expected Pydantic request model for /queue/headhunter/items/{action}"
        for m in req_models:
            assert not ({"url", "target_url", "html_url", "api_url"} & set(m.model_fields.keys()))

        # 3. Non-queued PR on an installed repo -> 404 or 409 (exact queue/pending membership)
        r_non_q = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 999,
            },
        )
        assert r_non_q.status_code in (404, 409)

        # 4. Busy _poll_lock -> 409 Conflict with Retry-After: 5
        await hh._poll_lock.acquire()
        orig_wait_for = asyncio.wait_for

        async def _fast_wait_for(aw, timeout=None):
            return await orig_wait_for(aw, timeout=0.01)

        try:
            with patch("src.routes.queue.asyncio.wait_for", side_effect=_fast_wait_for):
                r_busy = await driver.request(
                    "POST",
                    "/queue/headhunter/items/promote",
                    json_body={
                        "platform": "github",
                        "owner": "The-Darwin-Project",
                        "repo": "BlackBoard",
                        "item_number": 77,
                    },
                )
        finally:
            hh._poll_lock.release()
        assert r_busy.status_code == 409
        assert r_busy.headers.get("Retry-After") == "5"

    @pytest.mark.asyncio
    async def test_t14f_promote_202_async_no_llm_and_dismiss_requeue_platform_mutations(self, monkeypatch):
        """Given queued GitLab MR, GitHub PR, and GitHub Issue in snapshots
        When promote, dismiss, and requeue are called
        Then promote returns 202 async without analyze_and_plan, and dismiss/requeue execute exact
        ordered mutations across all 7 platform/item branches."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 42,
                    "project_ref": "group/repo",
                    "status": "queued",
                    "queue_position": 1,
                    "raw": {"todo_id": 420, "_sibling_todo_ids": [420, 425], "project_id": 100},
                }
            ],
        )
        gh_snap = _make_snapshot(
            "github",
            items=[
                {
                    "platform": "github",
                    "item_kind": "pr",
                    "item_id": 77,
                    "project_ref": "The-Darwin-Project/BlackBoard",
                    "status": "queued",
                    "queue_position": 1,
                    "raw": {"installation_id": "12345"},
                },
                {
                    "platform": "github",
                    "item_kind": "issue",
                    "item_id": 88,
                    "project_ref": "The-Darwin-Project/BlackBoard",
                    "status": "queued",
                    "queue_position": 1,
                    "raw": {"installation_id": "12345"},
                },
            ],
        )

        gl_dismiss_order: list[str] = []
        gh_requeue_order: list[tuple[str, object]] = []

        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: {"gitlab": gl_snap, "github": gh_snap}.get(p)
        )
        mock_bb.get_gitlab_queue_entry = AsyncMock(return_value={"project_id": 100, "mr_iid": 42})

        async def _remove_gl_queue(pid, iid):
            gl_dismiss_order.append(f"remove_gitlab_queue:{pid}:{iid}")
            return True

        mock_bb.remove_gitlab_queue = AsyncMock(side_effect=_remove_gl_queue)
        mock_bb.enqueue_gitlab_mr = AsyncMock(return_value=True)
        mock_bb.promote_gitlab_queue = AsyncMock(return_value=True)
        mock_bb.delete_gitlab_mr_sha = AsyncMock(return_value=True)
        mock_bb.delete_github_pr_sha = AsyncMock(return_value=True)
        mock_bb.clear_github_issue_processed = AsyncMock(return_value=True)

        hh = _make_fake_headhunter(mock_bb)

        async def _dismiss_todo(tids):
            gl_dismiss_order.append(f"dismiss_todo:{tids}")
            return True

        hh._gitlab.dismiss_todo = AsyncMock(side_effect=_dismiss_todo)

        async def _gh_add_labels(inst_id, owner, repo, num, labels):
            gh_requeue_order.append(("add_labels", list(labels)))
            return True

        async def _gh_remove_label(inst_id, owner, repo, num, label):
            gh_requeue_order.append(("remove_label", label))
            return True

        hh._github._add_labels = AsyncMock(side_effect=_gh_add_labels)
        hh._github._remove_label = AsyncMock(side_effect=_gh_remove_label)

        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        # 1a. promote GitLab MR -> 202 async, promote_gitlab_queue + request_promote + wake
        _reset_operator_debounces()
        r_gl_prom = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_gl_prom.status_code == 202
        mock_bb.promote_gitlab_queue.assert_awaited_once_with(100, 42)
        hh.request_promote.assert_called_with("gitlab", project_id=100, item_number=42)
        assert ("gitlab", "mr", 100, 42) in hh._promoted_keys
        hh.analyze_and_plan.assert_not_awaited()
        assert hh._poll_wake_signal.is_set()

        # 1b. promote GitHub PR -> 202 async, NEVER calls analyze_and_plan, wakes poll
        _reset_operator_debounces()
        hh._poll_wake_signal.clear()
        hh.request_promote.reset_mock()
        r_prom = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 77,
                "is_issue": False,
            },
        )
        assert r_prom.status_code == 202
        hh.request_promote.assert_called_once_with(
            "github", owner="The-Darwin-Project", repo="BlackBoard", item_number=77, is_issue=False
        )
        assert ("github", "pr", "the-darwin-project/blackboard", 77) in hh._promoted_keys
        hh.analyze_and_plan.assert_not_awaited()
        assert hh._poll_wake_signal.is_set()

        # 2. dismiss GitLab MR -> real dismiss_work_item -> dismiss_todo BEFORE remove_gitlab_queue
        _reset_operator_debounces()
        r_gl_dis = await driver.request(
            "POST",
            "/queue/headhunter/items/dismiss",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_gl_dis.status_code == 200
        assert r_gl_dis.json()["status"] == "dismissed"
        assert gl_dismiss_order == [
            "dismiss_todo:[420, 425]",
            "remove_gitlab_queue:100:42",
        ]

        # 3. dismiss GitHub PR -> real dismiss_work_item -> removes darwin-queued and darwin-review without darwin-active
        _reset_operator_debounces()
        hh._github._remove_label.reset_mock()
        r_gh_dis = await driver.request(
            "POST",
            "/queue/headhunter/items/dismiss",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 77,
                "is_issue": False,
            },
        )
        assert r_gh_dis.status_code == 200
        assert r_gh_dis.json()["status"] == "dismissed"
        removed_pr_labels = [c.args[-1] for c in hh._github._remove_label.await_args_list]
        assert removed_pr_labels == ["darwin-queued", "darwin-review"]
        assert "darwin-active" not in removed_pr_labels

        # 4. dismiss GitHub Issue -> real dismiss_work_item -> removes darwin-queued and darwin-work
        _reset_operator_debounces()
        hh._github._remove_label.reset_mock()
        r_ghi_dis = await driver.request(
            "POST",
            "/queue/headhunter/items/dismiss",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 88,
                "is_issue": True,
            },
        )
        assert r_ghi_dis.status_code == 200
        assert r_ghi_dis.json()["status"] == "dismissed"
        removed_issue_labels = [c.args[-1] for c in hh._github._remove_label.await_args_list]
        assert removed_issue_labels == ["darwin-queued", "darwin-work"]

        # 5. requeue GitLab MR -> real requeue_work_item + enqueue_gitlab_mr + delete_gitlab_mr_sha + wakes poll
        _reset_operator_debounces()
        hh._poll_wake_signal.clear()
        r_gl_req = await driver.request(
            "POST",
            "/queue/headhunter/items/requeue",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_gl_req.status_code == 200
        assert r_gl_req.json()["status"] == "requeued"
        mock_bb.enqueue_gitlab_mr.assert_awaited_once()
        enq_args = mock_bb.enqueue_gitlab_mr.await_args.args
        assert enq_args[0] == 100 and enq_args[1] == 42 and isinstance(enq_args[2], dict)
        mock_bb.delete_gitlab_mr_sha.assert_awaited_once_with(100, 42)
        assert hh._poll_wake_signal.is_set()

        # 6. requeue GitHub PR -> add darwin-queued BEFORE remove darwin-done & darwin-review + delete_github_pr_sha
        _reset_operator_debounces()
        hh._poll_wake_signal.clear()
        gh_requeue_order.clear()
        r_gh_req = await driver.request(
            "POST",
            "/queue/headhunter/items/requeue",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 77,
                "is_issue": False,
            },
        )
        assert r_gh_req.status_code == 200
        assert r_gh_req.json()["status"] == "requeued"
        assert gh_requeue_order == [
            ("add_labels", ["darwin-queued"]),
            ("remove_label", "darwin-done"),
            ("remove_label", "darwin-review"),
        ]
        mock_bb.delete_github_pr_sha.assert_awaited_once_with("The-Darwin-Project", "BlackBoard", 77)
        assert hh._poll_wake_signal.is_set()

        # 7. requeue GitHub Issue -> _add_labels([work, queued]) + clear_github_issue_processed + wakes poll
        _reset_operator_debounces()
        hh._poll_wake_signal.clear()
        gh_requeue_order.clear()
        r_ghi_req = await driver.request(
            "POST",
            "/queue/headhunter/items/requeue",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 88,
                "is_issue": True,
            },
        )
        assert r_ghi_req.status_code == 200
        assert r_ghi_req.json()["status"] == "requeued"
        assert ("add_labels", ["darwin-work", "darwin-queued"]) in gh_requeue_order
        mock_bb.clear_github_issue_processed.assert_awaited_once_with("The-Darwin-Project", "BlackBoard", 88)
        assert hh._poll_wake_signal.is_set()

    @pytest.mark.asyncio
    async def test_t14g_trusted_proxy_spoofed_email_rejected_401_and_rbac_on_reset_and_items(self, monkeypatch, caplog):
        """Given TRUSTED_PROXY_ENABLED=true & DEX_ENABLED=false with spoofed X-Forwarded-Email
        When caller hits /poll, /breaker/{platform}/reset, or /items/{action}
        Then REST fails closed with 401; and under DEX_ENABLED=true 401/403 audit-log across reset & items."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", True)

        mock_bb = AsyncMock()
        hh = _make_fake_headhunter(mock_bb)
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        spoof_headers = {"X-Forwarded-Email": "admin@example.com"}
        for method, path, body in (
            ("POST", "/queue/headhunter/poll", None),
            ("POST", "/queue/headhunter/breaker/gitlab/reset", None),
            ("POST", "/queue/headhunter/items/promote", {"platform": "gitlab", "project_id": 100, "item_number": 42}),
        ):
            r = await driver.request(method, path, json_body=body, headers=spoof_headers)
            assert r.status_code == 401, f"Expected 401 for {path} with spoofed proxy header, got {r.status_code}"

        # DEX_ENABLED=true enforces 401/403 and emits audit logs on breaker reset and items/{action}
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset({"ops-admins"}))
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))

        with caplog.at_level("INFO"):
            assert (await driver.request("POST", "/queue/headhunter/breaker/github/reset")).status_code == 401
            assert (
                await driver.request(
                    "POST",
                    "/queue/headhunter/items/dismiss",
                    json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
                )
            ).status_code == 401

            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "u1", "email": "unpriv@example.com", "name": "U", "groups": ["guest"]},
            )
            assert (
                await driver.request(
                    "POST",
                    "/queue/headhunter/breaker/github/reset",
                    headers={"Authorization": "Bearer jwt-unpriv"},
                )
            ).status_code == 403
            assert (
                await driver.request(
                    "POST",
                    "/queue/headhunter/items/dismiss",
                    json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
                    headers={"Authorization": "Bearer jwt-unpriv"},
                )
            ).status_code == 403

        logs_joined = "\n".join(rec.getMessage() for rec in caplog.records)
        assert "Denied Headhunter operator breaker_reset:github: unauthenticated" in logs_joined
        assert "Denied Headhunter operator item_dismiss:gitlab:42: unauthenticated" in logs_joined
        assert "Denied Headhunter operator breaker_reset:github for unpriv@example.com" in logs_joined
        assert "Denied Headhunter operator item_dismiss:gitlab:42 for unpriv@example.com" in logs_joined

    @pytest.mark.asyncio
    async def test_t14h_items_action_extra_forbid_numeric_pid_closed_404_and_error_mappings(self, monkeypatch):
        """Verify extra='forbid' rejects project_path with 422, numeric string project_id works,
        merged/closed snapshot items (status='merged' OR status='pending' with raw.mr_state='merged') 404,
        RedisError -> 503, upstream label/todo failures -> 502, and enqueue_gitlab_mr=False -> 409."""
        from redis.exceptions import RedisError

        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 42,
                    "project_ref": "group/repo",
                    "status": "pending",
                    "raw": {"todo_id": 420, "project_id": 100},
                },
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 43,
                    "project_ref": "group/repo",
                    "status": "merged",
                    "raw": {"todo_id": 421, "project_id": 100, "mr_state": "merged"},
                },
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 44,
                    "project_ref": "group/repo",
                    "status": "pending",
                    "raw": {"todo_id": 422, "project_id": 100, "mr_state": "merged"},
                },
            ],
        )
        gh_snap = _make_snapshot(
            "github",
            items=[
                {
                    "platform": "github",
                    "item_kind": "pr",
                    "item_id": 77,
                    "project_ref": "The-Darwin-Project/BlackBoard",
                    "status": "queued",
                    "queue_position": 1,
                },
            ],
        )
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: {"gitlab": gl_snap, "github": gh_snap}.get(p)
        )
        mock_bb.promote_gitlab_queue = AsyncMock(return_value=True)
        mock_bb.enqueue_gitlab_mr = AsyncMock(return_value=False)

        hh = _make_fake_headhunter(mock_bb)
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        # 1. extra='forbid' rejects unknown field `project_path` with 422
        r_extra = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={
                "platform": "gitlab",
                "project_id": 100,
                "item_number": 42,
                "project_path": "group/repo",
            },
        )
        assert r_extra.status_code == 422

        # 2. numeric string project_id="100" accepted
        _reset_operator_debounces()
        r_str_pid = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={"platform": "gitlab", "project_id": "100", "item_number": 42},
        )
        assert r_str_pid.status_code == 202

        # 3. merged/closed snapshot item rejected with 404 (both status='merged' AND status='pending' with mr_state='merged')
        r_merged = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 43},
        )
        assert r_merged.status_code == 404

        r_mr_merged_pending = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 44},
        )
        assert r_mr_merged_pending.status_code == 404

        # 4. GitLab requeue when enqueue_gitlab_mr returns False (and not already queued) -> 409
        mock_bb.get_gitlab_queue_entry = AsyncMock(return_value=None)
        r_cap = await driver.request(
            "POST",
            "/queue/headhunter/items/requeue",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_cap.status_code == 409

        # 5. GitLab dismiss_todo returns False -> 502
        _reset_operator_debounces()
        hh._gitlab.dismiss_todo = AsyncMock(return_value=False)
        r_gl_502 = await driver.request(
            "POST",
            "/queue/headhunter/items/dismiss",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_gl_502.status_code == 502

        # 6. GitHub label fail on dismiss -> 502
        _reset_operator_debounces()
        hh._github._remove_label = AsyncMock(return_value=False)
        r_gh_502 = await driver.request(
            "POST",
            "/queue/headhunter/items/dismiss",
            json_body={
                "platform": "github",
                "owner": "The-Darwin-Project",
                "repo": "BlackBoard",
                "item_number": 77,
            },
        )
        assert r_gh_502.status_code == 502

        # 7. RedisError on snapshot lookup -> 503 (never 404)
        mock_bb.get_headhunter_snapshot = AsyncMock(side_effect=RedisError("redis down"))
        r_503 = await driver.request(
            "POST",
            "/queue/headhunter/items/promote",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_503.status_code == 503

    @pytest.mark.asyncio
    async def test_t14i_immediate_state_consistency_after_breaker_reset_and_item_dismiss(self, monkeypatch):
        """Verify POST /breaker/{platform}/reset immediately shows state=='closed' in GET /status,
        and POST /items/dismiss immediately removes the item from GET /pending."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        from src.agents.headhunter_models import PlatformQueueItem

        persisted_snaps: dict[str, dict] = {}

        mock_bb = AsyncMock()
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=[])
        mock_bb.remove_gitlab_queue = AsyncMock(return_value=True)

        async def _save_snap(plat, payload, ttl_seconds=900):
            persisted_snaps[plat] = payload

        async def _get_snap(plat):
            return persisted_snaps.get(plat)

        mock_bb.save_headhunter_snapshot = AsyncMock(side_effect=_save_snap)
        mock_bb.get_headhunter_snapshot = AsyncMock(side_effect=_get_snap)

        hh = _make_fake_headhunter(mock_bb)
        hh._breakers["gitlab"].state = "open"
        hh._breakers["gitlab"].consecutive_failures = 3
        hh._gitlab._last_snapshot_items = [
            PlatformQueueItem(
                platform="gitlab",
                item_kind="mr",
                item_id=42,
                project_ref="group/repo",
                title="Dismissable MR",
                author="alice",
                url="https://gitlab.example.com/group/repo/-/merge_requests/42",
                status="queued",
                queue_position=1,
                enqueued_at="2026-09-01T00:00:00Z",
                raw={"todo_id": 420, "project_id": 100, "action": "assigned"},
            )
        ]
        await hh._persist_platform_snapshot("gitlab")

        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        # 1. Breaker reset -> immediate GET /status shows closed
        r_reset = await driver.request("POST", "/queue/headhunter/breaker/gitlab/reset")
        assert r_reset.status_code == 200
        assert r_reset.json() == {"reset": True, "debounced": False, "platform": "gitlab", "state": "closed"}
        r_status = await driver.request("GET", "/queue/headhunter/status")
        assert r_status.status_code == 200
        assert r_status.json()["platforms"]["gitlab"]["breaker"]["state"] == "closed"

        # 2. Item dismiss -> immediate GET /pending omits MR 42
        r_pend_before = await driver.request("GET", "/queue/headhunter/pending")
        assert any(row.get("mr_iid") == 42 for row in r_pend_before.json())

        r_dis = await driver.request(
            "POST",
            "/queue/headhunter/items/dismiss",
            json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
        )
        assert r_dis.status_code == 200
        assert r_dis.json()["status"] == "dismissed"

        r_pend_after = await driver.request("GET", "/queue/headhunter/pending")
        assert r_pend_after.status_code == 200
        assert not any(row.get("mr_iid") == 42 for row in r_pend_after.json())

    @pytest.mark.asyncio
    async def test_t14j_m1_snapshot_save_redis_error_on_dismiss_requeue_succeeds_and_records_debounce(
        self, monkeypatch, caplog
    ):
        """M1: When save_headhunter_snapshot raises RedisError during POST /items/dismiss or /requeue,
        endpoint still succeeds (200), logs non-fatal failure, AND records debounce so immediate
        repeat returns 200 debounced=True."""
        from redis.exceptions import RedisError

        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        gl_snap = _make_snapshot(
            "gitlab",
            items=[
                {
                    "platform": "gitlab",
                    "item_kind": "mr",
                    "item_id": 42,
                    "project_ref": "group/repo",
                    "status": "queued",
                    "queue_position": 1,
                    "raw": {"todo_id": 420, "project_id": 100},
                }
            ],
        )
        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(
            side_effect=lambda p: gl_snap if p == "gitlab" else None
        )
        mock_bb.remove_gitlab_queue = AsyncMock(return_value=True)
        mock_bb.get_gitlab_queue_entry = AsyncMock(return_value={"project_id": 100, "mr_iid": 42})
        mock_bb.enqueue_gitlab_mr = AsyncMock(return_value=True)
        mock_bb.delete_gitlab_mr_sha = AsyncMock(return_value=True)
        mock_bb.save_headhunter_snapshot = AsyncMock(side_effect=RedisError("redis snapshot write timeout"))

        hh = _make_fake_headhunter(mock_bb)
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        with caplog.at_level("DEBUG"):
            # 1. dismiss succeeds (200) despite save_headhunter_snapshot RedisError, and records debounce
            r_dis = await driver.request(
                "POST",
                "/queue/headhunter/items/dismiss",
                json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
            )
            assert r_dis.status_code == 200
            assert r_dis.json()["status"] == "dismissed"

            r_dis_rep = await driver.request(
                "POST",
                "/queue/headhunter/items/dismiss",
                json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
            )
            assert r_dis_rep.status_code == 200
            assert r_dis_rep.json()["debounced"] is True

            # 2. requeue succeeds (200) despite save_headhunter_snapshot RedisError, and records debounce
            r_req = await driver.request(
                "POST",
                "/queue/headhunter/items/requeue",
                json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
            )
            assert r_req.status_code == 200
            assert r_req.json()["status"] == "requeued"

            r_req_rep = await driver.request(
                "POST",
                "/queue/headhunter/items/requeue",
                json_body={"platform": "gitlab", "project_id": 100, "item_number": 42},
            )
            assert r_req_rep.status_code == 200
            assert r_req_rep.json()["debounced"] is True

        warnings = "\n".join(r.getMessage() for r in caplog.records)
        assert "non-fatal" in warnings.lower()

    @pytest.mark.asyncio
    async def test_step5_require_headhunter_operator_rejects_approver_on_iam_degraded(self, monkeypatch):
        """Given IAM_ENABLED=true, IAM_ENFORCE_ONBOARDING=true, and PG16 unhealthy
        When APPROVER_GROUPS-only vs OBS_ADMIN_GROUPS callers invoke operator controls
        Then APPROVER_GROUPS is rejected with 503 iam_unavailable while OBS_ADMIN_GROUPS succeeds."""
        from types import SimpleNamespace
        import fakeredis.aioredis
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"approvers"}))

        repo = InMemoryIAMRepository()
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=False, health_snapshot=lambda: {"healthy": False})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        hh = _make_fake_headhunter()
        hh.reset_breaker = AsyncMock()
        driver = HeadhunterQueueProtocolDriver(AsyncMock(), mock_hh=hh)
        try:
            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "appr@example.com", "email": "appr@example.com", "name": "Appr", "groups": ["approvers"]},
            )
            r_poll = await driver.request("POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-a"})
            assert r_poll.status_code == 503 and r_poll.json()["detail"] == "iam_unavailable"
            r_brk = await driver.request("POST", "/queue/headhunter/breaker/jira/reset", headers={"Authorization": "Bearer jwt-a"})
            assert r_brk.status_code == 503 and r_brk.json()["detail"] == "iam_unavailable"

            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "ops@example.com", "email": "ops@example.com", "name": "Ops", "groups": ["obs-admins"]},
            )
            r_ops_poll = await driver.request("POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-o"})
            assert r_ops_poll.status_code == 202
            r_ops_brk = await driver.request("POST", "/queue/headhunter/breaker/jira/reset", headers={"Authorization": "Bearer jwt-o"})
            assert r_ops_brk.status_code == 200
        finally:
            await redis.aclose()
            reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_step5_require_headhunter_operator_runs_assert_onboarded_before_rbac(self, monkeypatch):
        """Given an un-onboarded caller without operator groups
        When they invoke POST /queue/headhunter/poll under IAM_ENFORCE_ONBOARDING=true
        Then onboarding_required 403 is raised strictly before operator RBAC 403."""
        from types import SimpleNamespace
        import fakeredis.aioredis
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"approvers"}))

        repo = InMemoryIAMRepository()
        await repo.upsert_jit_user(email="newbie@example.com", display_name="Newbie", full_name="Newbie")
        redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        pool = SimpleNamespace(is_healthy=True, health_snapshot=lambda: {"healthy": True})
        set_iam_runtime(pool=pool, repo=repo, cache=RedisAuthzCache(redis, JITIdentityReconciler(repo), pool=pool, ttl_s=60, micro_ttl_s=5.0))

        driver = HeadhunterQueueProtocolDriver(AsyncMock(), mock_hh=_make_fake_headhunter())
        try:
            monkeypatch.setattr(
                "src.auth._validate_jwt",
                lambda _t: {"sub": "newbie@example.com", "email": "newbie@example.com", "name": "Newbie", "groups": []},
            )
            resp = await driver.request("POST", "/queue/headhunter/poll", headers={"Authorization": "Bearer jwt-n"})
            assert resp.status_code == 403
            assert resp.json()["detail"] == "onboarding_required"
        finally:
            await redis.aclose()
            reset_iam_runtime()


# =============================================================================
# Step 2 (T-6): Sidecar Binary Stripping (/queue/{id}/turns & blackboard_update) & Helm Body Limit
# =============================================================================


class _SidecarPayloadDriver:
    """Layer 3 driver building ConversationTurn fixtures with image/PDF/text attachments."""

    PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    PDF_BYTES = b"%PDF-1.7\n%payload\n"

    @staticmethod
    def data_url(mime: str, raw: bytes) -> str:
        import base64

        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"

    @classmethod
    def make_media_turn(cls, turn_num: int = 1):
        from src.models import ConversationTurn, TurnAttachment

        png_url = cls.data_url("image/png", cls.PNG_BYTES)
        pdf_url = cls.data_url("application/pdf", cls.PDF_BYTES)
        atts = [
            TurnAttachment(
                name="shot.png",
                mime_type="image/png",
                kind="image",
                size_bytes=len(png_url),
                data_url=png_url,
            ),
            TurnAttachment(
                name="runbook.pdf",
                mime_type="application/pdf",
                kind="pdf",
                size_bytes=len(pdf_url),
                data_url=pdf_url,
            ),
            TurnAttachment(
                name="pod.log",
                mime_type="text/plain",
                kind="text",
                size_bytes=18,
                text_content="pod=10.128.0.5 ok\n",
            ),
        ]
        turn = ConversationTurn(
            turn=turn_num,
            actor="user",
            action="message",
            thoughts="check media",
            image=png_url,
            attachments=atts,
        )
        return turn, png_url, pdf_url


class TestSidecarBinaryStrippingAndHelmLimits:
    """Layer 1: Sidecar turn feeds & Brain blackboard_update strip binary base64 without mutating persisted state."""

    @pytest.mark.asyncio
    async def test_get_event_turns_strips_binary_payloads_without_mutating_redis_doc(self):
        """
        Given an EventDocument whose ConversationTurn has legacy image + PNG, PDF, and text attachments
        When a sidecar fetches GET /queue/{event_id}/turns
        Then binary image and binary attachments[].data_url are None, metadata & text_content are preserved,
             and the in-memory persisted EventDocument remains unmutated.
        """
        event = _make_event_document("evt-turns-strip-01")
        turn, png_url, pdf_url = _SidecarPayloadDriver.make_media_turn(1)
        event.conversation = [turn]

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            original_bb = dependencies._blackboard
            dependencies._blackboard = mock_bb
            try:
                transport = ASGITransport(app=app)
                async with AsyncClient(transport=transport, base_url="http://test") as client:
                    resp = await client.get("/queue/evt-turns-strip-01/turns")
            finally:
                dependencies._blackboard = original_bb

        assert resp.status_code == 200
        turns = resp.json()["turns"]
        assert len(turns) == 1
        t0 = turns[0]
        assert t0["image"] is None
        assert len(t0["attachments"]) == 3

        img_att, pdf_att, txt_att = t0["attachments"]
        assert img_att["name"] == "shot.png"
        assert img_att["mime_type"] == "image/png"
        assert img_att["kind"] == "image"
        assert img_att["size_bytes"] == len(png_url)
        assert img_att["data_url"] is None

        assert pdf_att["name"] == "runbook.pdf"
        assert pdf_att["mime_type"] == "application/pdf"
        assert pdf_att["kind"] == "pdf"
        assert pdf_att["size_bytes"] == len(pdf_url)
        assert pdf_att["data_url"] is None

        assert txt_att["name"] == "pod.log"
        assert txt_att["kind"] == "text"
        assert txt_att["text_content"] == "pod=10.128.0.5 ok\n"

        # Persisted EventDocument must NOT be mutated
        assert event.conversation[0].image == png_url
        assert event.conversation[0].attachments[0].data_url == png_url
        assert event.conversation[0].attachments[1].data_url == pdf_url

    @pytest.mark.asyncio
    @pytest.mark.parametrize("path_mode", ["single_append", "batch_append"])
    async def test_brain_blackboard_update_strips_binary_payloads_for_sidecar_ws(self, path_mode):
        """
        Given Brain broadcasting a turn with image/PDF/text attachments over /agent/ws
        When _append_and_broadcast or _append_turns_and_broadcast pushes blackboard_update
        Then sidecar WS receives stripped binary fields (image=None, data_url=None) with text_content intact,
             while UI broadcast retains full media and the ConversationTurn model stays unmutated.
        """
        from src.agents.brain import Brain

        turn, png_url, pdf_url = _SidecarPayloadDriver.make_media_turn(2)
        mock_bb = AsyncMock()
        mock_bb.append_turn = AsyncMock(return_value=2)
        if path_mode == "batch_append":
            mock_bb.append_turns = AsyncMock(return_value=[2])
        else:
            mock_bb.append_turns = None

        ui_broadcast = AsyncMock()
        brain = Brain(blackboard=mock_bb, broadcast=ui_broadcast)

        agent_ws = AsyncMock()
        agent_conn = SimpleNamespace(current_role="developer", ws=agent_ws)
        mock_registry = AsyncMock()
        mock_registry.get_by_event = AsyncMock(return_value=agent_conn)

        with patch("src.dependencies.get_registry_and_bridge", return_value=(mock_registry, None)):
            if path_mode == "batch_append":
                ok = await brain._append_turns_and_broadcast("evt-wsstrip01", [turn])
                assert ok is True
            else:
                assigned = await brain._append_and_broadcast("evt-wsstrip01", turn)
                assert assigned == 2

        agent_ws.send_json.assert_awaited_once()
        pushed = agent_ws.send_json.await_args.args[0]
        assert pushed["type"] == "blackboard_update"
        pushed_turn = pushed["turn"]
        assert pushed_turn["image"] is None
        assert pushed_turn["attachments"][0]["data_url"] is None
        assert pushed_turn["attachments"][0]["name"] == "shot.png"
        assert pushed_turn["attachments"][1]["data_url"] is None
        assert pushed_turn["attachments"][1]["name"] == "runbook.pdf"
        assert pushed_turn["attachments"][2]["text_content"] == "pod=10.128.0.5 ok\n"

        # UI broadcast keeps full media, and original turn object is unmutated
        ui_turn = ui_broadcast.await_args.args[0]["turn"]
        assert ui_turn["image"] == png_url
        assert turn.image == png_url
        assert turn.attachments[0].data_url == png_url
        assert turn.attachments[1].data_url == pdf_url

    def test_helm_values_sets_nginx_proxy_body_size_10m(self):
        """
        Given Blackboard Helm chart values.yaml
        When inspecting ingress.annotations
        Then nginx.ingress.kubernetes.io/proxy-body-size is set to '10m'.
        """
        from pathlib import Path
        import yaml

        values_path = Path(__file__).resolve().parents[1] / "helm" / "values.yaml"
        values = yaml.safe_load(values_path.read_text(encoding="utf-8"))
        annotations = values["ingress"]["annotations"]
        assert annotations.get("nginx.ingress.kubernetes.io/proxy-body-size") == "10m"



# =============================================================================
# VMER-2983 step-5 (T-6): closed investigations reject sidecar / cross-event mutations.
# =============================================================================
from tests.archive_dsl import make_closed_parent  # noqa: E402


class TestT6ClosedSessionMutationGuard:
    """Layer 1: Given a closed investigation, When a sidecar/brain tool tries to mutate it, Then it is rejected."""

    @pytest.mark.asyncio
    async def test_t6_plan_step_on_closed_event_returns_409_without_append(self):
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=make_closed_parent("evt-planclosed"))
        mock_bb.append_turn = AsyncMock(return_value=1)
        mock_bb.stamp_event = AsyncMock(return_value=True)
        mock_brain = MagicMock()
        mock_brain.next_turn_number = AsyncMock(return_value=4)
        mock_brain.append_and_broadcast = AsyncMock(return_value=4)

        resp = await _post_with_mocked_deps(
            "/queue/evt-planclosed/plan-step", mock_bb, mock_brain,
            json_body={"step_id": "1", "status": "red_locked", "role": "developer"},
        )

        assert resp.status_code == 409
        mock_brain.append_and_broadcast.assert_not_awaited()
        mock_bb.append_turn.assert_not_awaited()
        mock_bb.stamp_event.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_t6_post_sticky_note_to_closed_event_is_rejected(self):
        from src.agents.handlers_cross_event import handle_post_sticky_note
        bb = MagicMock()
        bb.get_event = AsyncMock(return_value=make_closed_parent("evt-stickyclosed"))
        bb.update_event_sticky_notes = AsyncMock()
        appended: list = []
        ctx = MagicMock()
        ctx.get_blackboard = MagicMock(return_value=bb)
        ctx.next_turn_number = AsyncMock(return_value=7)
        ctx.append_and_broadcast = AsyncMock(side_effect=lambda eid, turn: appended.append(turn))

        with patch("src.agents.handlers_cross_event.is_tenancy_enforced", return_value=False):
            handled = await handle_post_sticky_note(
                ctx, "evt-caller01", {"event_id": "evt-stickyclosed", "content": "fyi"}, None,
            )

        assert handled is True
        bb.update_event_sticky_notes.assert_not_awaited()
        assert appended and "closed" in (appended[-1].thoughts or "").lower()


# =============================================================================
# Step 3 ATDD (T-4, T-5, T-8): Queue REST approval_category, pending_approval,
# approved_mr_* and decision approval_binding propagation.
# =============================================================================


class TestStep3ApprovalQueueRoutes:
    """Layer 1-4 ATDD scenarios for Step 3 queue REST approval payloads."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("category", ["git_merge", "operational", None])
    async def test_step3_get_approval_includes_approval_category(self, category):
        """T-4/T-5/T-8: GET /queue/{event_id}/approval returns approval_category matching event.approved_category."""
        evt = _make_event_document("evt-q-cat")
        evt.approved_by = "maintainer@redhat.com"
        evt.approved_mr_id = "99" if category == "git_merge" else None
        evt.approved_mr_sha = "deadbeef12345678" if category == "git_merge" else None
        evt.approved_category = category

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=evt)

        driver = HeadhunterQueueProtocolDriver(mock_bb)
        resp = await driver.request("GET", "/queue/evt-q-cat/approval")
        assert resp.status_code == 200
        body = resp.json()
        assert "approval_category" in body
        assert body["approval_category"] == category

    @pytest.mark.asyncio
    async def test_step3_queue_active_and_waiting_approval_expose_pending_approval_and_approved_mr(self):
        """T-4: GET /queue/active and GET /queue/waiting_approval expose pending_approval and approved_mr_*."""
        from src.models import ApprovalOption, EventStatus, PendingApproval

        target_url = "https://github.com/org/repo/pull/99"
        sha = "deadbeef12345678"
        opts = [ApprovalOption(id="o1", label="Merge", effect="approve")]

        evt_active = _make_event_document("evt-q-act-bound")
        evt_active.status = EventStatus.ACTIVE
        evt_active.approved_by = "maintainer@redhat.com"
        evt_active.approved_mr_id = "99"
        evt_active.approved_mr_sha = sha
        evt_active.approved_category = "git_merge"

        evt_wait = _make_event_document("evt-q-wait-bound")
        evt_wait.status = EventStatus.WAITING_APPROVAL
        evt_wait.approval_requested_sha = sha
        evt_wait.pending_approval = PendingApproval(
            approval_id="apv-q-1",
            summary="Merge PR #99",
            options=opts,
            requested_sha=sha,
            category="git_merge",
            target_url=target_url,
            target_platform="github",
            target_repo="org/repo",
            target_mr_id="99",
        )

        by_id = {"evt-q-act-bound": evt_active, "evt-q-wait-bound": evt_wait}
        mock_bb = AsyncMock()
        mock_bb.get_active_events = AsyncMock(return_value=["evt-q-act-bound"])
        mock_bb.get_waiting_approval_events = AsyncMock(return_value=["evt-q-wait-bound"])
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: by_id.get(eid))

        driver = HeadhunterQueueProtocolDriver(mock_bb)

        act_resp = await driver.request("GET", "/queue/active")
        assert act_resp.status_code == 200
        act_row = act_resp.json()[0]
        assert act_row["approved_mr_id"] == "99"
        assert act_row["approved_mr_sha"] == sha
        assert "pending_approval" in act_row
        assert act_row["pending_approval"] is None

        wait_resp = await driver.request("GET", "/queue/waiting_approval")
        assert wait_resp.status_code == 200
        wait_row = wait_resp.json()[0]
        assert wait_row["approved_mr_id"] is None
        assert wait_row["approved_mr_sha"] is None
        assert wait_row["pending_approval"] is not None
        assert wait_row["pending_approval"]["category"] == "git_merge"
        assert wait_row["pending_approval"]["target_url"] == target_url
        assert wait_row["pending_approval"]["target_repo"] == "org/repo"
        assert wait_row["pending_approval"]["target_mr_id"] == "99"
        assert wait_row["pending_approval"]["requested_sha"] == sha

    @pytest.mark.asyncio
    async def test_step3_queue_active_sidecar_gates_approval_fields_by_d8_caller(self):
        """Given an active event with approval metadata
        When GET /queue/active/sidecar is called headerless (resolve_d8_caller -> None)
        Then rows keep approval_requested_sha and omit pending_approval, approved_mr_id, and approved_mr_sha;
        When called as an authenticated PrincipalContext
        Then rows include pending_approval, approved_mr_id, and approved_mr_sha."""
        from src.iam.models import PrincipalContext
        from src.models import ApprovalOption, EventStatus, PendingApproval

        target_url = "https://github.com/org/repo/pull/99"
        sha = "deadbeef12345678"
        opts = [ApprovalOption(id="o1", label="Merge", effect="approve")]

        evt = _make_event_document("evt-q-sidecar", created_by_email="maintainer@redhat.com")
        evt.workspace_scope = "global"
        evt.workspace_id = "global"
        evt.status = EventStatus.ACTIVE
        evt.approval_requested_sha = sha
        evt.approved_by = "maintainer@redhat.com"
        evt.approved_mr_id = "99"
        evt.approved_mr_sha = sha
        evt.approved_category = "git_merge"
        evt.pending_approval = PendingApproval(
            approval_id="apv-q-sidecar",
            summary="Merge PR #99",
            options=opts,
            requested_sha=sha,
            category="git_merge",
            target_url=target_url,
            target_platform="github",
            target_repo="org/repo",
            target_mr_id="99",
        )

        mock_bb = AsyncMock()
        mock_bb.get_active_events = AsyncMock(return_value=["evt-q-sidecar"])
        mock_bb.get_event = AsyncMock(return_value=evt)
        driver = HeadhunterQueueProtocolDriver(mock_bb)

        with patch("src.routes.queue.resolve_d8_caller", AsyncMock(return_value=None)):
            anon_resp = await driver.request("GET", "/queue/active/sidecar")
        assert anon_resp.status_code == 200
        anon_rows = anon_resp.json()
        assert len(anon_rows) == 1
        anon_row = anon_rows[0]
        assert anon_row["approval_requested_sha"] == sha
        assert "pending_approval" not in anon_row
        assert "approved_mr_id" not in anon_row
        assert "approved_mr_sha" not in anon_row

        principal = PrincipalContext(
            user_id="maintainer",
            email="maintainer@redhat.com",
            is_platform_admin=True,
            default_scope="global",
        )
        with patch("src.routes.queue.resolve_d8_caller", AsyncMock(return_value=principal)):
            auth_resp = await driver.request("GET", "/queue/active/sidecar")
        assert auth_resp.status_code == 200
        auth_rows = auth_resp.json()
        assert len(auth_rows) == 1
        auth_row = auth_rows[0]
        assert auth_row["approval_requested_sha"] == sha
        assert auth_row["approved_mr_id"] == "99"
        assert auth_row["approved_mr_sha"] == sha
        assert auth_row["pending_approval"] is not None
        assert auth_row["pending_approval"]["category"] == "git_merge"
        assert auth_row["pending_approval"]["target_mr_id"] == "99"

    @pytest.mark.asyncio
    async def test_step3_post_decision_returns_approved_mr_and_approval_binding(self):
        """T-4: POST /queue/{event_id}/decision propagates approved_mr_id, approved_mr_sha, and approval_binding."""
        import fakeredis.aioredis
        from src.models import ApprovalOption, ConversationTurn, EventStatus, PendingApproval
        from src.state.blackboard import BlackboardState

        bb = BlackboardState(fakeredis.aioredis.FakeRedis(decode_responses=True))
        target_url = "https://github.com/org/repo/pull/99"
        sha = "deadbeef12345678"
        opts = [ApprovalOption(id="o1", label="Merge", effect="approve")]

        evt = _make_event_document("evt-q-dec-bound")
        evt.status = EventStatus.WAITING_APPROVAL
        evt.approval_requested_sha = sha
        evt.pending_approval = PendingApproval(
            approval_id="apv-q-dec",
            summary="Merge PR #99",
            options=opts,
            requested_sha=sha,
            category="git_merge",
            target_url=target_url,
            target_platform="github",
            target_repo="org/repo",
            target_mr_id="99",
        )
        evt.conversation = [
            ConversationTurn(
                turn=1,
                actor="brain",
                action="request_approval",
                pendingApproval=True,
                approval_id="apv-q-dec",
                approval_options=opts,
            )
        ]
        await bb.redis.set(f"{bb.EVENT_PREFIX}{evt.id}", evt.model_dump_json())
        await bb.redis.sadd(bb.EVENT_ACTIVE, evt.id)
        await bb.redis.sadd(bb.EVENT_WAITING_APPROVAL, evt.id)

        mock_brain = AsyncMock()
        mock_brain.complete_approval_resume = AsyncMock()

        with patch("src.utils.vcs_approval.resolve_live_head_sha", new_callable=AsyncMock) as m_live:
            m_live.return_value = ("99", sha)
            resp = await _post_with_mocked_deps(
                "/queue/evt-q-dec-bound/decision",
                bb,
                mock_brain,
                json_body={"approval_id": "apv-q-dec", "option_id": "o1", "expected_sha": sha},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["code"] == "ok"
        assert body["approved_mr_id"] == "99"
        assert body["approved_mr_sha"] == sha
        assert body["approval_binding"] == {
            "category": "git_merge",
            "binding_status": "bound",
            "vcs": {
                "platform": "github",
                "repo": "org/repo",
                "mr_id": "99",
                "target_url": target_url,
                "sha": sha,
            },
        }


class TestLegacyQueueApprovalCategoryRegressions:
    """Red-First ATDD regressions for C7-1, C6-1, C2-1, C2-2 in legacy queue approve/reject routes."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("approved_by", ["alice@redhat.com", None])
    async def test_legacy_reject_clears_approved_category_even_when_only_category_set(self, approved_by):
        """C7-1/C6-1: Legacy POST /queue/{id}/reject (pending_approval=None) on an event with
        approved_category='operational' (even when approved_by is already None) stamps approved_category=None."""
        event = _make_event_document("evt-leg-rej-cat")
        event.pending_approval = None
        event.approved_by = approved_by
        event.approved_mr_id = None
        event.approved_mr_sha = None
        event.approval_requested_sha = None
        event.approved_category = "operational"

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.stamp_event = AsyncMock(return_value=True)
        mock_bb.append_turn = AsyncMock(return_value=1)

        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        resp = await _post_with_mocked_deps(
            "/queue/evt-leg-rej-cat/reject",
            mock_bb,
            mock_brain,
            json_body={"reason": "superseded"},
        )

        assert resp.status_code == 200
        mock_bb.stamp_event.assert_awaited_once_with(
            "evt-leg-rej-cat",
            approved_by=None,
            approved_mr_id=None,
            approved_mr_sha=None,
            approval_requested_sha=None,
            approved_category=None,
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "live_result,expected_category",
        [
            (("42", "deadbeef12345678"), "git_merge"),
            ((None, None), None),
        ],
    )
    async def test_legacy_approve_stamps_approved_category_and_clears_stale_operational(
        self, live_result, expected_category
    ):
        """C2-1/C2-2: Legacy POST /queue/{id}/approve (pending_approval=None) on an event with stale
        approved_category='operational' stamps approved_category='git_merge' when live mr_sha is resolved
        and approved_category=None when live mr_sha is None."""
        from src.models import EventStatus

        event = _make_event_document("evt-leg-app-cat")
        event.status = EventStatus.WAITING_APPROVAL
        event.pending_approval = None
        event.approved_category = "operational"
        if live_result[1] is not None:
            event.event.evidence.github_context = {"owner": "org", "repo": "repo", "pr_number": 42}

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.stamp_event = AsyncMock(return_value=True)
        mock_bb.append_turn = AsyncMock(return_value=1)

        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        with patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=live_result)):
            resp = await _post_with_mocked_deps("/queue/evt-leg-app-cat/approve", mock_bb, mock_brain)

        assert resp.status_code == 200
        mock_bb.stamp_event.assert_awaited_once()
        stamp_kwargs = mock_bb.stamp_event.call_args.kwargs
        assert "approved_category" in stamp_kwargs
        assert stamp_kwargs["approved_category"] == expected_category

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ["legacy_stamped_active", "resolved_turn_active"])
    async def test_repeat_approve_on_active_already_resolved_event_rejected_with_409(self, case):
        """Given an ACTIVE event with pending_approval=None that was already resolved
        (either via approved_by/approved_category or a resolved request_approval turn)
        When POST /queue/{id}/approve is called
        Then it returns HTTP 409 with code='not_waiting' and never calls stamp_event or append_turn."""
        from src.models import ApprovalResolution, ConversationTurn, EventStatus

        event = _make_event_document(f"evt-rep-app-{case}")
        event.status = EventStatus.ACTIVE
        event.pending_approval = None
        if case == "legacy_stamped_active":
            event.approved_by = "alice@redhat.com"
            event.approved_category = "operational"
        else:
            event.conversation = [
                ConversationTurn(
                    turn=1,
                    actor="brain",
                    action="request_approval",
                    pendingApproval=False,
                    approval_id="apv-prev",
                    approval_resolution=ApprovalResolution(
                        approval_id="apv-prev",
                        outcome="option",
                        option_id="opt_approve",
                        option_label="Approve",
                        effect="approve",
                        resolved_by="alice@redhat.com",
                        resolved_at=1700000000.0,
                        category="operational",
                    ),
                )
            ]

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.stamp_event = AsyncMock(return_value=True)
        mock_bb.append_turn = AsyncMock(return_value=1)

        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        with patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=(None, None))):
            resp = await _post_with_mocked_deps(f"/queue/{event.id}/approve", mock_bb, mock_brain)

        assert resp.status_code == 409
        assert resp.json()["code"] == "not_waiting"
        mock_bb.stamp_event.assert_not_awaited()
        mock_bb.append_turn.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ["legacy_stamped_active", "resolved_turn_active"])
    async def test_ws_repeat_approve_on_active_already_resolved_event_rejected(self, case):
        """Given an ACTIVE event with pending_approval=None that was already resolved
        When DashboardWSAdapter._handle_approve runs
        Then it sends {type:'error', kind:'not_waiting', event_id} and never calls stamp_event or append_turn."""
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.models import ApprovalResolution, ConversationTurn, EventStatus

        event = _make_event_document(f"evt-ws-rep-{case}")
        event.status = EventStatus.ACTIVE
        event.pending_approval = None
        if case == "legacy_stamped_active":
            event.approved_by = "alice@redhat.com"
            event.approved_category = "operational"
        else:
            event.conversation = [
                ConversationTurn(
                    turn=1,
                    actor="brain",
                    action="request_approval",
                    pendingApproval=False,
                    approval_id="apv-prev",
                    approval_resolution=ApprovalResolution(
                        approval_id="apv-prev",
                        outcome="option",
                        option_id="opt_approve",
                        option_label="Approve",
                        effect="approve",
                        resolved_by="alice@redhat.com",
                        resolved_at=1700000000.0,
                        category="operational",
                    ),
                )
            ]

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.stamp_event = AsyncMock(return_value=True)
        mock_bb.append_turn = AsyncMock(return_value=1)

        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=False)
        ws = AsyncMock()
        user = MagicMock(email="alice@redhat.com", label="Alice", roles=[])

        with patch("src.adapters.dashboard_ws.resolve_live_head_sha", AsyncMock(return_value=(None, None))):
            await adapter._handle_approve(ws, {"event_id": event.id}, user)

        ws.send_json.assert_awaited_once()
        sent = ws.send_json.call_args.args[0]
        assert sent["type"] == "error"
        assert sent["kind"] == "not_waiting"
        assert sent["event_id"] == event.id
        mock_bb.stamp_event.assert_not_awaited()
        mock_bb.append_turn.assert_not_awaited()


class TestQueueApprovalHardeningH3MaMb:
    """Red-First ATDD scenarios for H3 (403 role guidance), M-a (503 iam_unavailable), and M-b (legacy _require_no_pending)."""

    @staticmethod
    def _make_git_merge_event(event_id: str, *, workspace_scope: str = "private") -> object:
        from src.models import ApprovalOption, ConversationTurn, EventStatus, PendingApproval

        opts = [
            ApprovalOption(id="o1", label="Merge", effect="approve"),
            ApprovalOption(id="o2", label="Reject", effect="reject"),
        ]
        ev = _make_event_document(event_id, created_by_email="alice@redhat.com")
        ev.status = EventStatus.WAITING_APPROVAL
        ev.workspace_scope = workspace_scope
        ev.workspace_id = "private:alice@redhat.com" if workspace_scope == "private" else "global"
        ev.pending_approval = PendingApproval(
            approval_id=f"apv-{event_id}",
            summary="Merge PR #7?",
            options=opts,
            requested_sha="deadbeef12345678",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_mr_id="7",
            target_url="https://github.com/org/team-repo/pull/7",
        )
        ev.conversation = [
            ConversationTurn(
                turn=1,
                actor="brain",
                action="request_approval",
                pendingApproval=True,
                approval_id=f"apv-{event_id}",
                approval_options=opts,
            )
        ]
        return ev

    @pytest.mark.asyncio
    @pytest.mark.parametrize("endpoint", ["approve", "reject"])
    @pytest.mark.parametrize("iam_enabled", [False, True])
    async def test_h3_queue_git_merge_403_detail_names_required_role(
        self, monkeypatch, endpoint, iam_enabled
    ):
        """H3: POST /queue/{id}/approve and /reject return 403 detail naming the required role on git_merge denials."""
        from src.iam import binding_resolver
        from src.iam.models import PrincipalContext, TeamMembershipClaim

        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr(
            "src.auth._validate_jwt",
            lambda _t: {"sub": "u-alice", "email": "alice@redhat.com", "name": "Alice", "groups": []},
        )
        monkeypatch.setattr("src.routes.queue.is_onboarding_enforced", lambda: False)

        if iam_enabled:
            monkeypatch.setenv("IAM_ENABLED", "true")
            monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset())
            monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
            alice_member = PrincipalContext(
                user_id="u-alice",
                email="alice@redhat.com",
                display_name="Alice",
                team_memberships=(TeamMembershipClaim("team-alpha", "member"),),
            )
            monkeypatch.setattr("src.routes.queue.resolve_principal_from_user", AsyncMock(return_value=alice_member))
            bindings = {("github_repo", "org/team-repo"): "team-alpha"}
            monkeypatch.setattr(binding_resolver, "get_cached_bindings", lambda: dict(bindings))
            monkeypatch.setattr(binding_resolver, "resolve_bound_team", AsyncMock(return_value="team-alpha"))
        else:
            monkeypatch.setenv("IAM_ENABLED", "false")
            monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))
            monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))

        event = self._make_git_merge_event(f"evt-h3-q-{endpoint}-{iam_enabled}")
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_brain = MagicMock()

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
            app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
            try:
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post(
                        f"/queue/{event.id}/{endpoint}",
                        json={"reason": "no"} if endpoint == "reject" else {},
                        headers={"Authorization": "Bearer valid-jwt"},
                    )
            finally:
                app.dependency_overrides.clear()

        assert resp.status_code == 403
        detail = resp.json()["detail"]
        if iam_enabled:
            low = detail.lower()
            assert "maintainer" in low
            assert "team_admin" in low or "team admin" in low
            assert "platform_admin" in low or "platform admin" in low
        else:
            assert "APPROVER_GROUPS" in detail
            assert "OBS_ADMIN_GROUPS" in detail

    @pytest.mark.asyncio
    @pytest.mark.parametrize("endpoint", ["approve", "reject"])
    async def test_ma_queue_cold_iam_binding_outage_returns_503_for_non_admin(self, monkeypatch, endpoint):
        """M-a: When is_tenancy_enforced() is True, get_iam_repo() is non-None, and resolve_bound_team
        fails leaving binding_resolver._CACHE is None, POST /queue/{id}/approve and /reject return 503 iam_unavailable
        for a non-admin caller instead of falling back to unbound private rules."""
        import fakeredis.aioredis
        from src.iam import binding_resolver
        from src.iam.models import PrincipalContext, TeamMembershipClaim
        from src.state.blackboard import BlackboardState

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset())
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(
            "src.auth._validate_jwt",
            lambda _t: {"sub": "u-alice", "email": "alice@redhat.com", "name": "Alice", "groups": []},
        )
        monkeypatch.setattr("src.routes.queue.is_onboarding_enforced", lambda: False)

        alice_other_team_maintainer = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
            is_platform_admin=False,
            iam_degraded=False,
        )
        monkeypatch.setattr(
            "src.routes.queue.resolve_principal_from_user",
            AsyncMock(return_value=alice_other_team_maintainer),
        )

        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)
        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        event = self._make_git_merge_event(f"evt-ma-q-{endpoint}", workspace_scope="private")
        bb = BlackboardState(fakeredis.aioredis.FakeRedis(decode_responses=True))
        await bb.redis.set(f"{bb.EVENT_PREFIX}{event.id}", event.model_dump_json())
        await bb.redis.sadd(bb.EVENT_ACTIVE, event.id)
        await bb.redis.sadd(bb.EVENT_WAITING_APPROVAL, event.id)
        bb.stamp_event = AsyncMock(wraps=bb.stamp_event)
        bb.resolve_approval_decision = AsyncMock(wraps=bb.resolve_approval_decision)

        mock_brain = MagicMock()
        mock_brain.complete_approval_resume = AsyncMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            app.dependency_overrides[dependencies.get_blackboard] = lambda: bb
            app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
            try:
                with (
                    patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                    patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                ):
                    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                        resp = await client.post(
                            f"/queue/{event.id}/{endpoint}",
                            json={"reason": "no"} if endpoint == "reject" else {},
                            headers={"Authorization": "Bearer valid-jwt"},
                        )
            finally:
                app.dependency_overrides.clear()

        assert resp.status_code == 503
        assert resp.json()["detail"] == "iam_unavailable"
        bb.stamp_event.assert_not_awaited()
        bb.resolve_approval_decision.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_mb_legacy_approve_passes_require_no_pending_to_stamp_event(self):
        """M-b: Legacy POST /queue/{id}/approve passes _require_no_pending=True to blackboard.stamp_event."""
        from src.models import EventStatus

        event = _make_event_document("evt-mb-legacy-flag")
        event.status = EventStatus.WAITING_APPROVAL
        event.pending_approval = None

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.stamp_event = AsyncMock(return_value=True)
        mock_bb.append_turn = AsyncMock(return_value=1)

        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        with patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=(None, None))):
            resp = await _post_with_mocked_deps("/queue/evt-mb-legacy-flag/approve", mock_bb, mock_brain)

        assert resp.status_code == 200
        mock_bb.stamp_event.assert_awaited_once()
        assert mock_bb.stamp_event.call_args.kwargs.get("_require_no_pending") is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize("endpoint", ["approve", "reject", "decision"])
    async def test_s3_queue_cold_iam_binding_outage_returns_503_for_approver_groups_caller(
        self, monkeypatch, endpoint
    ):
        """S3: Cold IAM binding cache + APPROVER_GROUPS caller (is_platform_admin=False, break_glass_eligible=False)
        MUST receive 503 iam_unavailable on POST /queue/{id}/approve, /reject, and /decision."""
        import fakeredis.aioredis
        from src.iam import binding_resolver
        from src.iam.models import PrincipalContext
        from src.state.blackboard import BlackboardState

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(
            "src.auth._validate_jwt",
            lambda _t: {"sub": "u-alice", "email": "alice@redhat.com", "name": "Alice", "groups": ["maintainers"]},
        )
        monkeypatch.setattr("src.routes.queue.is_onboarding_enforced", lambda: False)

        alice_approver = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            roles=["maintainers"],
            team_memberships=(),
            is_platform_admin=False,
            iam_degraded=False,
            break_glass_eligible=False,
        )
        monkeypatch.setattr(
            "src.routes.queue.resolve_principal_from_user",
            AsyncMock(return_value=alice_approver),
        )

        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)
        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        event = self._make_git_merge_event(f"evt-s3-q-{endpoint}", workspace_scope="private")
        bb = BlackboardState(fakeredis.aioredis.FakeRedis(decode_responses=True))
        await bb.redis.set(f"{bb.EVENT_PREFIX}{event.id}", event.model_dump_json())
        await bb.redis.sadd(bb.EVENT_ACTIVE, event.id)
        await bb.redis.sadd(bb.EVENT_WAITING_APPROVAL, event.id)
        bb.stamp_event = AsyncMock(wraps=bb.stamp_event)
        bb.resolve_approval_decision = AsyncMock(wraps=bb.resolve_approval_decision)

        mock_brain = MagicMock()
        mock_brain.complete_approval_resume = AsyncMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        if endpoint == "reject":
            payload = {"reason": "no"}
        elif endpoint == "decision":
            payload = {"approval_id": f"apv-{event.id}", "option_id": "o1", "expected_sha": "deadbeef12345678"}
        else:
            payload = {}

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            app.dependency_overrides[dependencies.get_blackboard] = lambda: bb
            app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
            try:
                with (
                    patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                    patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                ):
                    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                        resp = await client.post(
                            f"/queue/{event.id}/{endpoint}",
                            json=payload,
                            headers={"Authorization": "Bearer valid-jwt"},
                        )
            finally:
                app.dependency_overrides.clear()

        assert resp.status_code == 503
        body = resp.json()
        assert body.get("detail") == "iam_unavailable" or body.get("code") == "iam_unavailable"
        bb.stamp_event.assert_not_awaited()
        bb.resolve_approval_decision.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("endpoint", ["approve", "reject"])
    async def test_f1_legacy_queue_cold_iam_binding_outage_returns_503_for_approver_groups_caller(
        self, monkeypatch, endpoint
    ):
        """F1: Legacy POST /queue/{id}/approve and /reject (pending_approval=None, status=ACTIVE,
        conversation=[]) with cold IAM binding cache outage MUST return 503 iam_unavailable for an
        APPROVER_GROUPS caller (is_platform_admin=False, break_glass_eligible=False) without mutating Redis."""
        import fakeredis.aioredis
        from src.iam import binding_resolver
        from src.iam.models import PrincipalContext
        from src.models import EventStatus
        from src.state.blackboard import BlackboardState

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(
            "src.auth._validate_jwt",
            lambda _t: {"sub": "u-alice", "email": "alice@redhat.com", "name": "Alice", "groups": ["maintainers"]},
        )
        monkeypatch.setattr("src.routes.queue.is_onboarding_enforced", lambda: False)

        alice_approver = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            roles=["maintainers"],
            team_memberships=(),
            is_platform_admin=False,
            iam_degraded=False,
            break_glass_eligible=False,
        )
        monkeypatch.setattr(
            "src.routes.queue.resolve_principal_from_user",
            AsyncMock(return_value=alice_approver),
        )

        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)
        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        event = _make_event_document(f"evt-f1-legacy-{endpoint}", created_by_email="alice@redhat.com")
        event.pending_approval = None
        event.status = EventStatus.ACTIVE
        event.conversation = []
        event.source = "chat"
        event.workspace_scope = "private"
        event.workspace_id = "private:alice@redhat.com"
        event.event.evidence.github_context = {
            "owner": "org",
            "repo": "team-repo",
            "pr_number": 7,
            "pr_url": "https://github.com/org/team-repo/pull/7",
        }

        bb = BlackboardState(fakeredis.aioredis.FakeRedis(decode_responses=True))
        await bb.redis.set(f"{bb.EVENT_PREFIX}{event.id}", event.model_dump_json())
        await bb.redis.sadd(bb.EVENT_ACTIVE, event.id)
        bb.append_turn = AsyncMock(wraps=bb.append_turn)
        bb.stamp_event = AsyncMock(wraps=bb.stamp_event)

        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            app.dependency_overrides[dependencies.get_blackboard] = lambda: bb
            app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
            try:
                with (
                    patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                    patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                ):
                    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                        resp = await client.post(
                            f"/queue/{event.id}/{endpoint}",
                            json={"reason": "no"} if endpoint == "reject" else {},
                            headers={"Authorization": "Bearer valid-jwt"},
                        )
            finally:
                app.dependency_overrides.clear()

        assert resp.status_code == 503
        assert resp.json() == {"detail": "iam_unavailable"}
        bb.stamp_event.assert_not_awaited()
        bb.append_turn.assert_not_awaited()
        persisted = await bb.get_event(event.id)
        assert persisted is not None
        assert persisted.approved_by is None
        assert len(persisted.conversation) == 0

    @pytest.mark.asyncio
    @pytest.mark.parametrize("flag_name", ["is_platform_admin", "break_glass_eligible"])
    @pytest.mark.parametrize("endpoint", ["approve", "reject", "decision"])
    async def test_f6_queue_cold_iam_binding_outage_allows_admin_and_break_glass(
        self, monkeypatch, flag_name, endpoint
    ):
        """F6: Platform admin (is_platform_admin=True) and break-glass eligible (break_glass_eligible=True)
        callers are NOT blocked with 503/iam_unavailable under cold IAM binding cache outage."""
        import fakeredis.aioredis
        from src.iam import binding_resolver
        from src.iam.models import PrincipalContext
        from src.models import EventStatus
        from src.state.blackboard import BlackboardState

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr("src.auth.DEX_ENABLED", True)
        monkeypatch.setattr("src.auth.APPROVER_GROUPS", frozenset({"maintainers"}))
        monkeypatch.setattr("src.auth.OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(
            "src.auth._validate_jwt",
            lambda _t: {"sub": "u-alice", "email": "alice@redhat.com", "name": "Alice", "groups": ["maintainers"]},
        )
        monkeypatch.setattr("src.routes.queue.is_onboarding_enforced", lambda: False)

        caller = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            roles=["maintainers"],
            team_memberships=(),
            is_platform_admin=(flag_name == "is_platform_admin"),
            iam_degraded=False,
            break_glass_eligible=(flag_name == "break_glass_eligible"),
        )
        monkeypatch.setattr(
            "src.routes.queue.resolve_principal_from_user",
            AsyncMock(return_value=caller),
        )

        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)
        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        if endpoint == "decision":
            event = self._make_git_merge_event(f"evt-f6-q-{flag_name}-{endpoint}", workspace_scope="private")
            payload = {"approval_id": f"apv-{event.id}", "option_id": "o1", "expected_sha": "deadbeef12345678"}
        else:
            event = _make_event_document(f"evt-f6-q-{flag_name}-{endpoint}", created_by_email="alice@redhat.com")
            event.pending_approval = None
            event.status = EventStatus.ACTIVE
            event.conversation = []
            event.source = "chat"
            event.workspace_scope = "private"
            event.workspace_id = "private:alice@redhat.com"
            event.event.evidence.github_context = {
                "owner": "org",
                "repo": "team-repo",
                "pr_number": 7,
                "pr_url": "https://github.com/org/team-repo/pull/7",
            }
            payload = {"reason": "no"} if endpoint == "reject" else {}

        bb = BlackboardState(fakeredis.aioredis.FakeRedis(decode_responses=True))
        await bb.redis.set(f"{bb.EVENT_PREFIX}{event.id}", event.model_dump_json())
        await bb.redis.sadd(bb.EVENT_ACTIVE, event.id)
        if event.status == EventStatus.WAITING_APPROVAL:
            await bb.redis.sadd(bb.EVENT_WAITING_APPROVAL, event.id)

        mock_brain = MagicMock()
        mock_brain.complete_approval_resume = AsyncMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)
        monkeypatch.setattr("src.routes.queue.get_brain", AsyncMock(return_value=mock_brain))

        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            app.dependency_overrides[dependencies.get_blackboard] = lambda: bb
            app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
            try:
                with (
                    patch("src.utils.vcs_approval.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                    patch("src.routes.queue.resolve_live_head_sha", AsyncMock(return_value=("7", "deadbeef12345678"))),
                ):
                    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                        resp = await client.post(
                            f"/queue/{event.id}/{endpoint}",
                            json=payload,
                            headers={"Authorization": "Bearer valid-jwt"},
                        )
            finally:
                app.dependency_overrides.clear()

        assert resp.status_code == 200


class TestStep4JiraCloseSignalAndHeadhunterRoutes:
    """T-6 / T-11: async close signal on POST /queue/{id}/close and Jira platform parity."""

    @pytest.mark.asyncio
    async def test_step4_close_event_by_user_signals_headhunter_close_async(self, monkeypatch):
        """Given an active source='headhunter' Jira event
        When POST /queue/{id}/close completes
        Then brain._headhunter_close_signal is set non-blockingly without any Jira HTTP call."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)

        from src.models import EventDocument, EventEvidence, EventInput, EventStatus

        event = EventDocument(
            id="evt-step4-close-hh",
            source="headhunter",
            service="proj",
            subject_type="jira",
            status=EventStatus.ACTIVE,
            event=EventInput(
                reason="jira mission",
                evidence=EventEvidence(
                    display_text="Jira mission: PROJ-123",
                    source_type="headhunter",
                    severity="info",
                    jira_context={"issue_key": "PROJ-123", "project_key": "PROJ"},
                ),
            ),
        )

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.close_event = AsyncMock()
        mock_bb.delete_slack_mapping = AsyncMock()
        mock_bb.persist_report = AsyncMock()
        mock_bb.append_journal = AsyncMock()
        mock_bb.redis = None

        close_signal = asyncio.Event()
        mock_brain = MagicMock()
        mock_brain._headhunter_close_signal = close_signal
        mock_brain.agents = {}
        mock_brain.cancel_active_task = AsyncMock(return_value=False)
        mock_brain.cancel_subscription = MagicMock()
        mock_brain.clear_cycle_id = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.cleanup_jarvis_event_state = MagicMock()
        monkeypatch.setattr("src.routes.queue.get_brain", AsyncMock(return_value=mock_brain))
        monkeypatch.setattr("src.routes.queue.get_blackboard", AsyncMock(return_value=mock_bb))

        def _forbid_http(*_args, **_kwargs):
            raise AssertionError("Outbound HTTP forbidden inside POST /queue/{id}/close")

        with (
            patch("src.main.lifespan") as mock_lifespan,
            patch("httpx.AsyncClient", side_effect=_forbid_http),
        ):
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
            app.dependency_overrides[dependencies.get_brain] = lambda: mock_brain
            try:
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    resp = await client.post("/queue/evt-step4-close-hh/close", json={"reason": "operator stop"})
            finally:
                app.dependency_overrides.clear()

        assert resp.status_code == 200
        assert close_signal.is_set(), "Expected brain._headhunter_close_signal to be set on headhunter close"

    @pytest.mark.asyncio
    async def test_step4_headhunter_status_and_breaker_reset_accept_jira(self, monkeypatch):
        """Given Headhunter coordinator
        When GET /queue/headhunter/status and POST /queue/headhunter/breaker/jira/reset are called
        Then both accept 'jira' cleanly without 422 and reset the Jira circuit breaker."""
        monkeypatch.setattr("src.auth.DEX_ENABLED", False)
        monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
        _reset_operator_debounces()

        hh = _make_fake_headhunter()
        if "jira" in hh._breakers:
            hh._breakers["jira"].state = "open"
            hh._breakers["jira"].consecutive_failures = 3

        mock_bb = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(return_value=None)
        driver = HeadhunterQueueProtocolDriver(mock_bb, mock_hh=hh)

        r_status = await driver.request("GET", "/queue/headhunter/status")
        assert r_status.status_code == 200
        platforms = r_status.json()["platforms"]
        assert "jira" in platforms, f"Expected 'jira' in /queue/headhunter/status platforms, got {list(platforms)}"

        r_reset = await driver.request("POST", "/queue/headhunter/breaker/jira/reset")
        assert r_reset.status_code == 200, f"Expected 200 for jira breaker reset, got {r_reset.status_code}: {r_reset.text}"
        assert r_reset.json() == {"reset": True, "debounced": False, "platform": "jira", "state": "closed"}
        assert "jira" in hh._breakers
        assert hh._breakers["jira"].state == "closed"
        assert hh._breakers["jira"].consecutive_failures == 0
        assert hh._poll_wake_signal.is_set()
        _reset_operator_debounces()
