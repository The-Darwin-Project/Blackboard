"""Security and integrity tests for Multi-Option User Approvals (VMER-2501 Round 3)."""
from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from redis.exceptions import WatchError

from src.adapters.dashboard_ws import DashboardWSAdapter
from src.agents.handlers_state import handle_request_user_approval
from src import auth
from src.auth import UserContext, can_approve_event
from src.iam import binding_resolver
from src.iam.models import PrincipalContext, TeamMembershipClaim
from src.models import (
    ApprovalOption,
    ConversationTurn,
    EventDocument,
    EventEvidence,
    EventInput,
    EventStatus,
    PendingApproval,
    WRITE_IN_OPTION_ID,
)
from src.routes.approval_decision import execute_approval_decision
from src.routes.approval_decision_helpers import DecisionRequest
from src.state.blackboard import BlackboardState


@pytest.fixture
def fake_redis():
    return fakeredis.aioredis.FakeRedis(decode_responses=True)


@pytest.fixture
def blackboard(fake_redis):
    return BlackboardState(fake_redis)


@pytest.fixture
def mock_brain():
    brain = AsyncMock()
    brain.complete_approval_resume = AsyncMock()
    brain.clear_waiting = MagicMock()
    brain.resume_if_parked = AsyncMock(return_value=True)
    brain.enqueue_for_processing = MagicMock()
    return brain


def _make_waiting_event(
    event_id: str,
    *,
    approval_id: str = "apv-current",
    options: list[ApprovalOption] | None = None,
    requested_sha: str | None = None,
    created_by_email: str | None = "owner@redhat.com",
    source: str = "chat",
    github_context: dict | None = None,
) -> EventDocument:
    opts = options if options is not None else [
        ApprovalOption(id="o1", label="Approve", effect="approve"),
        ApprovalOption(id="o2", label="Reject", effect="reject"),
    ]
    req_turn = ConversationTurn(
        turn=1,
        actor="brain",
        action="request_approval",
        thoughts="Proceed?",
        pendingApproval=True,
        approval_id=approval_id,
        approval_options=opts,
    )
    return EventDocument(
        id=event_id,
        source=source,
        status=EventStatus.WAITING_APPROVAL,
        service="test-svc",
        created_by_email=created_by_email,
        event=EventInput(
            reason="test",
            evidence=EventEvidence(
                display_text="test",
                source_type="chat",
                domain="complicated",
                severity="info",
                github_context=github_context,
            ),
        ),
        conversation=[req_turn],
        approval_requested_sha=requested_sha,
        pending_approval=PendingApproval(
            approval_id=approval_id,
            summary="Proceed?",
            options=opts,
            requested_sha=requested_sha,
        ),
    )


async def _seed_event(blackboard: BlackboardState, evt: EventDocument) -> None:
    await blackboard.redis.set(f"{blackboard.EVENT_PREFIX}{evt.id}", evt.model_dump_json())
    await blackboard.redis.sadd(blackboard.EVENT_ACTIVE, evt.id)
    if evt.status == EventStatus.WAITING_APPROVAL:
        await blackboard.redis.sadd(blackboard.EVENT_WAITING_APPROVAL, evt.id)


@pytest.mark.asyncio
async def test_stale_approval_id_rejected_in_cas_and_execute(blackboard, mock_brain):
    evt = _make_waiting_event("evt-sec-stale", approval_id="apv-current")
    await _seed_event(blackboard, evt)

    cas_res = await blackboard.resolve_approval_decision(
        "evt-sec-stale",
        approval_id="apv-old",
        effect="approve",
        approved_by="owner@redhat.com",
    )
    assert cas_res.code == "stale_approval"

    user = UserContext(user_id="u1", email="owner@redhat.com", display_name="Owner")
    outcome = await execute_approval_decision(
        blackboard=blackboard,
        brain=mock_brain,
        event_id="evt-sec-stale",
        user=user,
        auth_enabled=False,
        req=DecisionRequest(approval_id="apv-old", option_id="o1"),
    )
    assert outcome.kind == "stale_approval"
    mock_brain.complete_approval_resume.assert_not_awaited()

    persisted = await blackboard.get_event("evt-sec-stale")
    assert persisted.status == EventStatus.WAITING_APPROVAL
    assert persisted.approved_mr_sha is None
    assert persisted.pending_approval.approval_id == "apv-current"


@pytest.mark.asyncio
async def test_unauthorized_user_rejected_and_logged(blackboard, mock_brain, caplog):
    evt = _make_waiting_event("evt-sec-auth", created_by_email="owner@redhat.com", source="chat")
    await _seed_event(blackboard, evt)
    raw_before = await blackboard.redis.get(f"{blackboard.EVENT_PREFIX}evt-sec-auth")

    stranger = UserContext(user_id="u-stranger", email="stranger@redhat.com", display_name="Stranger", roles=[])
    with caplog.at_level(logging.WARNING, logger="src.routes.approval_decision"):
        outcome = await execute_approval_decision(
            blackboard=blackboard,
            brain=mock_brain,
            event_id="evt-sec-auth",
            user=stranger,
            auth_enabled=True,
            req=DecisionRequest(approval_id="apv-current", option_id="o1"),
            source="dashboard",
        )

    assert outcome.kind == "auth_rejected"
    assert any(
        "Forbidden approval decision attempt" in rec.message and "stranger@redhat.com" in rec.message
        for rec in caplog.records
    )
    assert await blackboard.redis.get(f"{blackboard.EVENT_PREFIX}evt-sec-auth") == raw_before
    mock_brain.complete_approval_resume.assert_not_awaited()


@pytest.mark.asyncio
async def test_sha_conflict_in_cas_and_execute_drift(blackboard, mock_brain):
    evt = _make_waiting_event(
        "evt-sec-sha",
        requested_sha="1111111111111111",
        github_context={"pr_number": 42, "repo": "org/repo", "head_sha": "1111111111111111"},
    )
    await _seed_event(blackboard, evt)

    cas_res = await blackboard.resolve_approval_decision(
        "evt-sec-sha",
        approval_id="apv-current",
        effect="approve",
        expected_sha="1111111111111111",
        approved_by="owner@redhat.com",
        approved_mr_id="42",
        approved_mr_sha="2222222222222222",
    )
    assert cas_res.code == "sha_conflict"

    async def fake_resolver(_event):
        return ("42", "2222222222222222")

    user = UserContext(user_id="u1", email="owner@redhat.com", display_name="Owner")
    outcome = await execute_approval_decision(
        blackboard=blackboard,
        brain=mock_brain,
        event_id="evt-sec-sha",
        user=user,
        auth_enabled=False,
        req=DecisionRequest(approval_id="apv-current", option_id="o1", expected_sha="1111111111111111"),
        head_sha_resolver=fake_resolver,
    )
    assert outcome.kind == "sha_drift"
    assert outcome.expected_sha == "1111111111111111"
    assert outcome.actual_sha == "2222222222222222"

    persisted = await blackboard.get_event("evt-sec-sha")
    assert persisted.status == EventStatus.WAITING_APPROVAL
    assert persisted.approved_mr_sha is None


@pytest.mark.asyncio
async def test_watch_error_exhaustion_returns_stale_approval(blackboard, mock_brain):
    evt = _make_waiting_event("evt-sec-watch")
    await _seed_event(blackboard, evt)
    raw_before = await blackboard.redis.get(f"{blackboard.EVENT_PREFIX}evt-sec-watch")

    user = UserContext(user_id="u1", email="owner@redhat.com", display_name="Owner")
    with patch.object(blackboard, "resolve_approval_decision", side_effect=WatchError("CAS exhausted")):
        outcome = await execute_approval_decision(
            blackboard=blackboard,
            brain=mock_brain,
            event_id="evt-sec-watch",
            user=user,
            auth_enabled=False,
            req=DecisionRequest(approval_id="apv-current", option_id="o1"),
        )

    assert outcome.kind == "stale_approval"
    assert await blackboard.redis.get(f"{blackboard.EVENT_PREFIX}evt-sec-watch") == raw_before
    mock_brain.complete_approval_resume.assert_not_awaited()


@pytest.mark.asyncio
async def test_empty_writein_rejected(blackboard, mock_brain):
    evt = _make_waiting_event("evt-sec-writein")
    await _seed_event(blackboard, evt)
    user = UserContext(user_id="u1", email="owner@redhat.com", display_name="Owner")

    outcome = await execute_approval_decision(
        blackboard=blackboard,
        brain=mock_brain,
        event_id="evt-sec-writein",
        user=user,
        auth_enabled=False,
        req=DecisionRequest(approval_id="apv-current", option_id=WRITE_IN_OPTION_ID, message="   ", image=None),
    )
    assert outcome.kind == "invalid_option"
    persisted = await blackboard.get_event("evt-sec-writein")
    assert persisted.status == EventStatus.WAITING_APPROVAL


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "options",
    [
        [ApprovalOption(id="o1", label="Only one", effect="approve").model_dump()],
        [ApprovalOption(id=f"o{i}", label=f"Opt {i}", effect="steer").model_dump() for i in range(6)],
        [
            ApprovalOption(id="dup", label="First", effect="approve").model_dump(),
            ApprovalOption(id="dup", label="Second", effect="reject").model_dump(),
        ],
        [
            ApprovalOption(id=WRITE_IN_OPTION_ID, label="Reserved", effect="steer").model_dump(),
            ApprovalOption(id="o2", label="Reject", effect="reject").model_dump(),
        ],
    ],
)
async def test_request_user_approval_option_validation_bounds(blackboard, options):
    evt = EventDocument(
        id="evt-sec-bounds",
        source="chat",
        status=EventStatus.ACTIVE,
        service="test-svc",
        event=EventInput(
            reason="test",
            evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
        ),
    )
    await _seed_event(blackboard, evt)

    ctx = MagicMock()
    ctx.get_blackboard = MagicMock(return_value=blackboard)
    ctx.append_and_broadcast = AsyncMock()
    ctx.broadcast = AsyncMock()

    res = await handle_request_user_approval(ctx, "evt-sec-bounds", {"plan_summary": "Plan", "options": options}, None)
    assert res is True

    persisted = await blackboard.get_event("evt-sec-bounds")
    assert persisted.status == EventStatus.ACTIVE
    assert persisted.pending_approval is None
    ctx.append_and_broadcast.assert_awaited_once()
    assert ctx.append_and_broadcast.call_args.args[1].action == "tool_result"


@pytest.mark.asyncio
async def test_ws_legacy_approve_and_decision_with_pending_approval(blackboard, mock_brain):
    steer_reject_opts = [
        ApprovalOption(id="steer1", label="Steer", effect="steer"),
        ApprovalOption(id="rej1", label="Reject", effect="reject"),
    ]
    evt = _make_waiting_event("evt-sec-ws1", options=steer_reject_opts)
    await _seed_event(blackboard, evt)

    adapter = DashboardWSAdapter(brain=mock_brain, blackboard=blackboard, auth_enabled=False)
    ws = AsyncMock()
    user = UserContext(user_id="u1", email="owner@redhat.com", display_name="Owner")

    # Legacy approve on steer/reject-only PendingApproval rejects without unparking or sweeping Auto closed
    await adapter._handle_approve(ws, {"event_id": "evt-sec-ws1"}, user)
    ws.send_json.assert_awaited_once()
    err_payload = ws.send_json.await_args.args[0]
    assert err_payload["type"] == "error"
    assert err_payload["kind"] == "invalid_option"

    still_parked = await blackboard.get_event("evt-sec-ws1")
    assert still_parked.status == EventStatus.WAITING_APPROVAL
    assert still_parked.conversation[0].pendingApproval is True
    assert still_parked.conversation[0].approval_resolution is None

    # Decision on the steer option works via _handle_approval_decision
    ws.send_json.reset_mock()
    await adapter._handle_approval_decision(
        ws, {"event_id": "evt-sec-ws1", "approval_id": "apv-current", "option_id": "steer1"}, user
    )
    ws.send_json.assert_awaited_once()
    assert ws.send_json.await_args.args[0]["type"] == "turn"
    steered = await blackboard.get_event("evt-sec-ws1")
    assert steered.status == EventStatus.ACTIVE
    assert steered.conversation[0].approval_resolution.option_id == "steer1"

    # Legacy approve succeeds via CAS when a single approve option exists
    evt2 = _make_waiting_event("evt-sec-ws2")
    await _seed_event(blackboard, evt2)
    ws2 = AsyncMock()
    await adapter._handle_approve(ws2, {"event_id": "evt-sec-ws2"}, user)
    ws2.send_json.assert_awaited_once()
    assert ws2.send_json.await_args.args[0]["type"] == "turn"
    approved = await blackboard.get_event("evt-sec-ws2")
    assert approved.status == EventStatus.ACTIVE
    assert approved.approved_by == "owner@redhat.com"
    assert approved.conversation[0].approval_resolution.option_id == "o1"


# =============================================================================
# Step 3 Security ATDD (T-3, T-4, T-8): Fail-closed pre-park & WS binding propagation
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case_id,category,target_url,github_ctx,gitlab_ctx,live_result",
    [
        (
            "unreachable-target-with-stale-gh-sha",
            "git_merge",
            "https://github.com/org/repo/pull/99",
            {"owner": "org", "repo": "repo", "pr_number": 99, "head_sha": "stale111111111111"},
            None,
            ("99", None),
        ),
        (
            "unreachable-evidence-with-stale-gl-sha",
            "git_merge",
            None,
            None,
            {"project_id": 5, "mr_iid": 12, "head_sha": "stale222222222222"},
            ("12", None),
        ),
        (
            "invalid-ssrf-target-url",
            "git_merge",
            "http://169.254.169.254/org/repo/pull/1",
            None,
            None,
            (None, None),
        ),
        (
            "git-merge-without-target-or-evidence",
            "git_merge",
            None,
            None,
            None,
            (None, None),
        ),
        (
            "operational-with-unreachable-target-url",
            "operational",
            "https://github.com/org/repo/pull/99",
            None,
            None,
            ("99", None),
        ),
    ],
)
async def test_step3_t3_fail_closed_pre_park_refuses_unreachable_or_stale_cached_sha(
    blackboard, case_id, category, target_url, github_ctx, gitlab_ctx, live_result
):
    """T-3/D-2: When category=='git_merge' or target_url is supplied and live HEAD SHA is None,
    handle_request_user_approval fails closed pre-park (returns True with tool_result error,
    never falls back to cached head_sha, never calls park_for_approval)."""
    evt = EventDocument(
        id=f"evt-t3-{case_id}",
        source="chat",
        status=EventStatus.ACTIVE,
        service="test-svc",
        event=EventInput(
            reason="merge check",
            evidence=EventEvidence(
                display_text="merge check",
                source_type="chat",
                domain="complicated",
                severity="info",
                github_context=github_ctx,
                gitlab_context=gitlab_ctx,
            ),
        ),
    )
    await _seed_event(blackboard, evt)
    blackboard.park_for_approval = AsyncMock(wraps=blackboard.park_for_approval)

    ctx = MagicMock()
    ctx.get_blackboard = MagicMock(return_value=blackboard)
    ctx.append_and_broadcast = AsyncMock()
    ctx.broadcast = AsyncMock()

    args = {"plan_summary": "Merge PR", "category": category}
    if target_url is not None:
        args["target_url"] = target_url

    with patch("src.utils.vcs_approval.resolve_live_head_sha", new_callable=AsyncMock) as m_live:
        m_live.return_value = live_result
        res = await handle_request_user_approval(ctx, evt.id, args, None)

    assert res is True
    blackboard.park_for_approval.assert_not_awaited()
    persisted = await blackboard.get_event(evt.id)
    assert persisted.status == EventStatus.ACTIVE
    assert persisted.pending_approval is None
    assert persisted.approval_requested_sha is None
    ctx.append_and_broadcast.assert_awaited_once()
    err_turn = ctx.append_and_broadcast.call_args.args[1]
    assert err_turn.action == "tool_result"
    if case_id == "invalid-ssrf-target-url":
        m_live.assert_not_called()
        assert "Invalid" in (err_turn.thoughts or "")


@pytest.mark.asyncio
async def test_step3_ws_approval_decision_propagates_binding_and_approved_mr(blackboard, mock_brain):
    """T-4: DashboardWSAdapter._handle_approval_decision propagates approval_binding and
    approved_mr_id/approved_mr_sha on WS turn frame and Brain resume turns."""
    sha = "deadbeef12345678"
    target_url = "https://github.com/org/repo/pull/99"
    opts = [
        ApprovalOption(id="o1", label="Merge PR", effect="approve"),
        ApprovalOption(id="o2", label="Reject", effect="reject"),
    ]
    req_turn = ConversationTurn(
        turn=1,
        actor="brain",
        action="request_approval",
        thoughts="Merge PR #99?",
        pendingApproval=True,
        approval_id="apv-ws-bound",
        approval_options=opts,
    )
    evt = EventDocument(
        id="evt-sec-ws-bound",
        source="chat",
        status=EventStatus.WAITING_APPROVAL,
        service="test-svc",
        created_by_email="owner@redhat.com",
        event=EventInput(
            reason="merge chat",
            evidence=EventEvidence(display_text="merge chat", source_type="chat", domain="complicated", severity="info"),
        ),
        conversation=[req_turn],
        approval_requested_sha=sha,
        pending_approval=PendingApproval(
            approval_id="apv-ws-bound",
            summary="Merge PR #99?",
            options=opts,
            requested_sha=sha,
            category="git_merge",
            target_url=target_url,
            target_platform="github",
            target_repo="org/repo",
            target_mr_id="99",
        ),
    )
    await _seed_event(blackboard, evt)

    adapter = DashboardWSAdapter(brain=mock_brain, blackboard=blackboard, auth_enabled=False)
    ws = AsyncMock()
    user = UserContext(user_id="u1", email="owner@redhat.com", display_name="Owner")

    with patch("src.utils.vcs_approval.resolve_live_head_sha", new_callable=AsyncMock) as m_live:
        m_live.return_value = ("99", sha)
        await adapter._handle_approval_decision(
            ws,
            {
                "event_id": "evt-sec-ws-bound",
                "approval_id": "apv-ws-bound",
                "option_id": "o1",
                "expected_sha": sha,
            },
            user,
        )

    ws.send_json.assert_awaited_once()
    ws_frame = ws.send_json.await_args.args[0]
    assert ws_frame["type"] == "turn"
    assert ws_frame["turn"]["approved_mr_id"] == "99"
    assert ws_frame["turn"]["approved_mr_sha"] == sha
    assert ws_frame["turn"]["approval_binding"] == {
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

    mock_brain.complete_approval_resume.assert_awaited_once()
    _, resumed_req_turn, resumed_user_turn = mock_brain.complete_approval_resume.await_args.args
    assert resumed_req_turn.approval_resolution.category == "git_merge"
    assert resumed_req_turn.approval_resolution.approved_mr_id == "99"
    assert resumed_req_turn.approval_resolution.approved_mr_sha == sha
    assert resumed_req_turn.approval_resolution.target_url == target_url
    assert resumed_req_turn.approval_resolution.target_repo == "org/repo"
    assert resumed_user_turn.approval_binding == ws_frame["turn"]["approval_binding"]


# =============================================================================
# Chat git_merge Approval RBAC (Non-IAM & IAM Mode)
# =============================================================================


def _make_chat_approval_event(
    event_id: str,
    *,
    category: str = "git_merge",
    target_platform: str | None = "github",
    target_repo: str | None = "org/repo",
    target_mr_id: str | None = "7",
    target_url: str | None = None,
    requested_sha: str | None = "deadbeef12345678",
    created_by_email: str | None = "alice@redhat.com",
    source: str = "chat",
    workspace_scope: str | None = None,
    team_id: str | None = None,
    workspace_id: str | None = None,
    approval_id: str = "apv-rbac",
) -> EventDocument:
    opts = [
        ApprovalOption(id="o1", label="Approve", effect="approve"),
        ApprovalOption(id="o2", label="Reject", effect="reject"),
    ]
    req_turn = ConversationTurn(
        turn=1,
        actor="brain",
        action="request_approval",
        thoughts="Proceed?",
        pendingApproval=True,
        approval_id=approval_id,
        approval_options=opts,
    )
    return EventDocument(
        id=event_id,
        source=source,
        status=EventStatus.WAITING_APPROVAL,
        service="test-svc",
        created_by_email=created_by_email,
        workspace_scope=workspace_scope,
        team_id=team_id,
        workspace_id=workspace_id,
        event=EventInput(
            reason="approval rbac test",
            evidence=EventEvidence(
                display_text="approval rbac test",
                source_type=source,
                domain="complicated",
                severity="info",
            ),
        ),
        conversation=[req_turn],
        approval_requested_sha=requested_sha,
        pending_approval=PendingApproval(
            approval_id=approval_id,
            summary="Proceed?",
            options=opts,
            requested_sha=requested_sha,
            category=category,
            target_url=target_url,
            target_platform=target_platform,
            target_repo=target_repo,
            target_mr_id=target_mr_id,
        ),
    )


class TestChatMergeApprovalRbac:
    """Layer 1: Non-IAM and IAM RBAC enforcement for chat git_merge vs general approvals."""

    @staticmethod
    def _configure_non_iam(monkeypatch) -> None:
        monkeypatch.setenv("IAM_ENABLED", "false")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"maintainers"}))
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))

    @staticmethod
    def _configure_iam(
        monkeypatch,
        bindings_map: dict[tuple[str, str], str],
        *,
        approver_groups: frozenset[str] = frozenset(),
        obs_admin_groups: frozenset[str] = frozenset(),
    ) -> None:
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", approver_groups)
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", obs_admin_groups)
        monkeypatch.setattr(binding_resolver, "get_cached_bindings", lambda: dict(bindings_map))

        async def _fake_resolve(candidates):
            for rtype, raw in candidates:
                norm = binding_resolver.normalize_resource_key(rtype, raw)
                if (rtype, norm) in bindings_map:
                    return bindings_map[(rtype, norm)]
            return None

        monkeypatch.setattr(binding_resolver, "resolve_bound_team", _fake_resolve)

    @pytest.mark.asyncio
    async def test_non_iam_chat_creator_denied_git_merge_and_execute_rejected(
        self, monkeypatch, blackboard, mock_brain
    ):
        """Given non-IAM auth, chat creator (roles=[]) is denied on git_merge in predicate and execute_approval_decision."""
        self._configure_non_iam(monkeypatch)
        sha = "deadbeef12345678"
        evt = _make_chat_approval_event(
            "evt-noniam-creator-merge",
            category="git_merge",
            target_platform="github",
            target_repo="org/repo",
            target_url="https://github.com/org/repo/pull/7",
            requested_sha=sha,
            created_by_email="alice@redhat.com",
        )
        await _seed_event(blackboard, evt)
        alice = UserContext(user_id="u-alice", email="alice@redhat.com", display_name="Alice", roles=[])

        assert can_approve_event(alice, evt, auth_enabled=True) is False

        outcome = await execute_approval_decision(
            blackboard=blackboard,
            brain=mock_brain,
            event_id=evt.id,
            user=alice,
            auth_enabled=True,
            req=DecisionRequest(approval_id="apv-rbac", option_id="o1", expected_sha=sha),
            head_sha_resolver=AsyncMock(return_value=("7", sha)),
        )
        assert outcome.kind == "auth_rejected"
        persisted = await blackboard.get_event(evt.id)
        assert persisted.status == EventStatus.WAITING_APPROVAL
        mock_brain.complete_approval_resume.assert_not_awaited()

    def test_non_iam_approver_and_obs_admin_allowed_assist_on_private_chat_git_merge(self, monkeypatch):
        """Given non-IAM auth, APPROVER_GROUPS or OBS_ADMIN_GROUPS user assisting on another's private chat git_merge is allowed."""
        self._configure_non_iam(monkeypatch)
        evt = _make_chat_approval_event(
            "evt-noniam-assist-merge",
            category="git_merge",
            target_platform="github",
            target_repo="org/repo",
            created_by_email="alice@redhat.com",
        )
        maintainer = UserContext(user_id="u-bob", email="bob@redhat.com", display_name="Bob", roles=["maintainers"])
        obs_admin = UserContext(user_id="u-carol", email="carol@redhat.com", display_name="Carol", roles=["obs-admins"])

        assert can_approve_event(maintainer, evt, auth_enabled=True) is True
        assert can_approve_event(obs_admin, evt, auth_enabled=True) is True

    def test_non_iam_chat_creator_still_allowed_general_chat_approval(self, monkeypatch):
        """Given non-IAM auth, chat creator (roles=[]) remains allowed for category='general' chat approvals."""
        self._configure_non_iam(monkeypatch)
        evt = _make_chat_approval_event(
            "evt-noniam-general",
            category="general",
            target_platform=None,
            target_repo=None,
            target_mr_id=None,
            target_url=None,
            requested_sha=None,
            created_by_email="alice@redhat.com",
        )
        alice = UserContext(user_id="u-alice", email="alice@redhat.com", display_name="Alice", roles=[])
        stranger = UserContext(user_id="u-stranger", email="stranger@redhat.com", display_name="Stranger", roles=[])

        assert can_approve_event(alice, evt, auth_enabled=True) is True
        assert can_approve_event(stranger, evt, auth_enabled=True) is False

    @pytest.mark.parametrize("role", ["member", "viewer"])
    def test_iam_bound_repo_denies_creator_member_and_viewer(self, monkeypatch, role):
        """Given IAM + repo bound to team-alpha, creator with only member/viewer role is denied on git_merge."""
        self._configure_iam(monkeypatch, {("github_repo", "org/team-repo"): "team-alpha"})
        evt = _make_chat_approval_event(
            f"evt-iam-bound-{role}",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        alice = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-alpha", role),),
        )
        assert can_approve_event(alice, evt, auth_enabled=True) is False

    @pytest.mark.parametrize("role", ["maintainer", "team_admin"])
    def test_iam_bound_repo_allows_team_maintainer_and_admin_private_and_team_chat(self, monkeypatch, role):
        """Given IAM + repo bound to team-alpha, team-alpha maintainer/team_admin is allowed on own private chat and team chat."""
        self._configure_iam(monkeypatch, {("github_repo", "org/team-repo"): "team-alpha"})
        actor = PrincipalContext(
            user_id="u-lead",
            email="lead@redhat.com",
            display_name="Lead",
            team_memberships=(TeamMembershipClaim("team-alpha", role),),
        )
        priv_evt = _make_chat_approval_event(
            f"evt-iam-bound-priv-{role}",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email="lead@redhat.com",
            workspace_scope="private",
            workspace_id="private:lead@redhat.com",
        )
        team_evt = _make_chat_approval_event(
            f"evt-iam-bound-team-{role}",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email="other@redhat.com",
            workspace_scope="team",
            team_id="team-alpha",
            workspace_id="team:team-alpha",
        )
        assert can_approve_event(actor, priv_evt, auth_enabled=True) is True
        assert can_approve_event(actor, team_evt, auth_enabled=True) is True

    def test_iam_bound_repo_denies_unrelated_team_maintainer(self, monkeypatch):
        """Given IAM + repo bound to team-alpha, maintainer on unrelated team-beta is denied even on own private chat."""
        self._configure_iam(monkeypatch, {("github_repo", "org/team-repo"): "team-alpha"})
        beta_maintainer = PrincipalContext(
            user_id="u-beta",
            email="beta@redhat.com",
            display_name="Beta Maintainer",
            team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
        )
        priv_evt = _make_chat_approval_event(
            "evt-iam-cross-team-priv",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email="beta@redhat.com",
            workspace_scope="private",
            workspace_id="private:beta@redhat.com",
        )
        alpha_team_evt = _make_chat_approval_event(
            "evt-iam-cross-team-alpha",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="team",
            team_id="team-alpha",
            workspace_id="team:team-alpha",
        )
        assert can_approve_event(beta_maintainer, priv_evt, auth_enabled=True) is False
        assert can_approve_event(beta_maintainer, alpha_team_evt, auth_enabled=True) is False

    def test_iam_bound_repo_allows_platform_admin_on_other_private_and_global(self, monkeypatch):
        """Given IAM + bound repo, platform_admin is allowed on another user's private chat and global git_merge events."""
        self._configure_iam(monkeypatch, {("github_repo", "org/team-repo"): "team-alpha"})
        platform_admin = PrincipalContext(
            user_id="u-pa",
            email="pa@redhat.com",
            display_name="Platform Admin",
            is_platform_admin=True,
        )
        other_priv_evt = _make_chat_approval_event(
            "evt-iam-bound-pa-priv",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        global_evt = _make_chat_approval_event(
            "evt-iam-bound-pa-global",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            created_by_email=None,
            source="headhunter",
            workspace_scope="global",
            workspace_id="global",
        )
        assert can_approve_event(platform_admin, other_priv_evt, auth_enabled=True) is True
        assert can_approve_event(platform_admin, global_evt, auth_enabled=True) is True

    @pytest.mark.parametrize("role", ["member", "viewer"])
    def test_iam_unbound_repo_denies_private_creator_member_and_viewer(self, monkeypatch, role):
        """Given IAM + unbound repo, private chat creator with only member/viewer (no APPROVER_GROUPS) is denied."""
        self._configure_iam(monkeypatch, {("github_repo", "org/team-repo"): "team-alpha"})
        evt = _make_chat_approval_event(
            f"evt-iam-unbound-{role}",
            category="git_merge",
            target_platform="github",
            target_repo="org/unbound-repo",
            target_url="https://github.com/org/unbound-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        alice = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-alpha", role),),
        )
        assert can_approve_event(alice, evt, auth_enabled=True) is False

    def test_iam_unbound_repo_allows_private_creator_with_maintainer_team_admin_or_approver_groups(
        self, monkeypatch
    ):
        """Given IAM + unbound repo, private chat creator holding maintainer/team_admin on any team or APPROVER_GROUPS is allowed."""
        self._configure_iam(
            monkeypatch,
            {("github_repo", "org/team-repo"): "team-alpha"},
            approver_groups=frozenset({"maintainers"}),
        )
        evt = _make_chat_approval_event(
            "evt-iam-unbound-allowed",
            category="git_merge",
            target_platform="github",
            target_repo="org/unbound-repo",
            target_url="https://github.com/org/unbound-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        maintainer_any_team = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
        )
        admin_any_team = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-beta", "team_admin"),),
        )
        group_approver = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            roles=["maintainers"],
            team_memberships=(),
        )
        assert can_approve_event(maintainer_any_team, evt, auth_enabled=True) is True
        assert can_approve_event(admin_any_team, evt, auth_enabled=True) is True
        assert can_approve_event(group_approver, evt, auth_enabled=True) is True

    def test_iam_unbound_repo_allows_platform_admin_on_other_private_and_global(self, monkeypatch):
        """Given IAM + unbound repo, platform_admin is allowed on another user's private chat and global git_merge events."""
        self._configure_iam(monkeypatch, {})
        platform_admin = PrincipalContext(
            user_id="u-pa",
            email="pa@redhat.com",
            display_name="Platform Admin",
            is_platform_admin=True,
        )
        other_priv_evt = _make_chat_approval_event(
            "evt-iam-unbound-pa-priv",
            category="git_merge",
            target_platform="github",
            target_repo="org/unbound-repo",
            target_url="https://github.com/org/unbound-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        global_evt = _make_chat_approval_event(
            "evt-iam-unbound-pa-global",
            category="git_merge",
            target_platform="github",
            target_repo="org/unbound-repo",
            target_url="https://github.com/org/unbound-repo/pull/7",
            created_by_email=None,
            source="headhunter",
            workspace_scope="global",
            workspace_id="global",
        )
        assert can_approve_event(platform_admin, other_priv_evt, auth_enabled=True) is True
        assert can_approve_event(platform_admin, global_evt, auth_enabled=True) is True

    @pytest.mark.asyncio
    async def test_execute_approval_decision_warms_target_binding_before_can_approve_event(
        self, monkeypatch, blackboard, mock_brain
    ):
        """execute_approval_decision(auth_enabled=True) awaits warm_approval_target_binding (resolve_bound_team) before can_approve_event."""
        import src.routes.approval_decision as approval_decision_mod

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset())
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(binding_resolver, "_CACHE", None)

        sha = "deadbeef12345678"
        evt = _make_chat_approval_event(
            "evt-iam-warm-order",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            requested_sha=sha,
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        await _seed_event(blackboard, evt)

        call_order: list[str] = []
        warmed_bindings: dict[tuple[str, str], str] = {}
        monkeypatch.setattr(binding_resolver, "get_cached_bindings", lambda: dict(warmed_bindings))

        async def _spy_resolve_bound_team(candidates):
            call_order.append("resolve_bound_team")
            warmed_bindings[("github_repo", "org/team-repo")] = "team-alpha"
            return "team-alpha"

        monkeypatch.setattr(binding_resolver, "resolve_bound_team", _spy_resolve_bound_team)

        real_can_approve = approval_decision_mod.can_approve_event

        def _spy_can_approve(user, event, auth_enabled=None):
            call_order.append("can_approve_event")
            return real_can_approve(user, event, auth_enabled)

        monkeypatch.setattr(approval_decision_mod, "can_approve_event", _spy_can_approve)

        alice_member = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-alpha", "member"),),
        )

        outcome = await execute_approval_decision(
            blackboard=blackboard,
            brain=mock_brain,
            event_id=evt.id,
            user=alice_member,
            auth_enabled=True,
            req=DecisionRequest(approval_id="apv-rbac", option_id="o1", expected_sha=sha),
            head_sha_resolver=AsyncMock(return_value=("7", sha)),
        )

        assert call_order == ["resolve_bound_team", "can_approve_event"]
        assert outcome.kind == "auth_rejected"
        mock_brain.complete_approval_resume.assert_not_awaited()

    def test_non_iam_unparked_vcs_chat_creator_denied_and_approvers_allowed(self, monkeypatch):
        """Given non-IAM auth and an unparked ACTIVE VCS-backed chat event, creator (roles=[]) is denied while APPROVER_GROUPS/OBS_ADMIN_GROUPS are allowed; non-VCS chat remains unaffected."""
        self._configure_non_iam(monkeypatch)
        vcs_evt = EventDocument(
            id="evt-noniam-unparked-vcs",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            created_by_email="alice@redhat.com",
            event=EventInput(
                reason="unparked vcs chat",
                evidence=EventEvidence(
                    display_text="unparked vcs chat",
                    source_type="chat",
                    domain="complicated",
                    severity="info",
                    github_context={"owner": "org", "repo": "repo", "pr_number": 5},
                ),
            ),
            pending_approval=None,
        )
        non_vcs_evt = EventDocument(
            id="evt-noniam-unparked-nonvcs",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            created_by_email="alice@redhat.com",
            event=EventInput(
                reason="unparked non-vcs chat",
                evidence=EventEvidence(
                    display_text="unparked non-vcs chat",
                    source_type="chat",
                    domain="complicated",
                    severity="info",
                ),
            ),
            pending_approval=None,
        )
        alice = UserContext(user_id="u-alice", email="alice@redhat.com", display_name="Alice", roles=[])
        maintainer = UserContext(user_id="u-bob", email="bob@redhat.com", display_name="Bob", roles=["maintainers"])
        obs_admin = UserContext(user_id="u-carol", email="carol@redhat.com", display_name="Carol", roles=["obs-admins"])

        assert can_approve_event(alice, non_vcs_evt, auth_enabled=True) is True
        assert can_approve_event(alice, vcs_evt, auth_enabled=True) is False
        assert can_approve_event(maintainer, vcs_evt, auth_enabled=True) is True
        assert can_approve_event(obs_admin, vcs_evt, auth_enabled=True) is True

    @pytest.mark.parametrize("role", ["viewer", "member"])
    def test_iam_unparked_vcs_chat_denies_bound_team_viewer_and_member(self, monkeypatch, role):
        """Given IAM + bound repo and an unparked ACTIVE VCS-backed chat event, creator with viewer/member (is_platform_admin=False) is denied."""
        self._configure_iam(monkeypatch, {("github_repo", "org/repo"): "team-alpha"})
        evt = EventDocument(
            id=f"evt-iam-unparked-vcs-{role}",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
            event=EventInput(
                reason="unparked vcs chat",
                evidence=EventEvidence(
                    display_text="unparked vcs chat",
                    source_type="chat",
                    domain="complicated",
                    severity="info",
                    github_context={"owner": "org", "repo": "repo", "pr_number": 5},
                ),
            ),
            pending_approval=None,
        )
        alice = PrincipalContext(
            user_id="u-alice",
            email="alice@redhat.com",
            display_name="Alice",
            team_memberships=(TeamMembershipClaim("team-alpha", role),),
            is_platform_admin=False,
        )
        assert can_approve_event(alice, evt, auth_enabled=True) is False

    @pytest.mark.parametrize("role", ["maintainer", "team_admin"])
    def test_iam_unparked_vcs_chat_allows_bound_team_maintainer_admin_and_platform_admin(
        self, monkeypatch, role
    ):
        """Given IAM + bound repo and an unparked ACTIVE VCS-backed chat event, bound team maintainer/team_admin and global platform_admin are allowed."""
        self._configure_iam(monkeypatch, {("github_repo", "org/repo"): "team-alpha"})
        evt = EventDocument(
            id=f"evt-iam-unparked-vcs-allow-{role}",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
            event=EventInput(
                reason="unparked vcs chat",
                evidence=EventEvidence(
                    display_text="unparked vcs chat",
                    source_type="chat",
                    domain="complicated",
                    severity="info",
                    github_context={"owner": "org", "repo": "repo", "pr_number": 5},
                ),
            ),
            pending_approval=None,
        )
        lead = PrincipalContext(
            user_id="u-lead",
            email="lead@redhat.com",
            display_name="Lead",
            team_memberships=(TeamMembershipClaim("team-alpha", role),),
        )
        platform_admin = PrincipalContext(
            user_id="u-pa",
            email="pa@redhat.com",
            display_name="Platform Admin",
            is_platform_admin=True,
        )
        assert can_approve_event(lead, evt, auth_enabled=True) is True
        assert can_approve_event(platform_admin, evt, auth_enabled=True) is True

    def test_iam_unbound_team_scoped_git_merge_preserves_degraded_break_glass_and_approver_fallback(
        self, monkeypatch
    ):
        """Given IAM + unbound team-scoped git_merge chat event, iam_degraded=True preserves break_glass_eligible and APPROVER_GROUPS fallback."""
        self._configure_iam(
            monkeypatch,
            {("github_repo", "org/other-repo"): "team-other"},
            approver_groups=frozenset({"maintainers"}),
        )
        evt = _make_chat_approval_event(
            "evt-iam-unbound-team-degraded",
            category="git_merge",
            target_platform="github",
            target_repo="org/unbound-repo",
            target_url="https://github.com/org/unbound-repo/pull/7",
            created_by_email="alice@redhat.com",
            workspace_scope="team",
            team_id="team-alpha",
            workspace_id="team:team-alpha",
        )
        degraded_break_glass = PrincipalContext(
            user_id="u-bg",
            email="bg@redhat.com",
            display_name="Break Glass",
            iam_degraded=True,
            break_glass_eligible=True,
            team_memberships=(),
            roles=[],
        )
        degraded_approver = PrincipalContext(
            user_id="u-app",
            email="app@redhat.com",
            display_name="Approver",
            iam_degraded=True,
            break_glass_eligible=False,
            team_memberships=(),
            roles=["maintainers"],
        )
        non_degraded_stranger = PrincipalContext(
            user_id="u-stranger",
            email="stranger@redhat.com",
            display_name="Stranger",
            iam_degraded=False,
            break_glass_eligible=False,
            team_memberships=(),
            roles=[],
        )
        assert can_approve_event(degraded_break_glass, evt, auth_enabled=True) is True
        assert can_approve_event(degraded_approver, evt, auth_enabled=True) is True
        assert can_approve_event(non_degraded_stranger, evt, auth_enabled=True) is False

    def test_iam_gitlab_numeric_target_repo_with_target_url_resolves_bound_team(self, monkeypatch):
        """H2: Pending approval with target_platform='gitlab', target_repo='12345', and canonical target_url
        resolves bound team for ('gitlab_repo', 'group/repo'): bound team maintainer is ALLOWED,
        unrelated team maintainer on own private/team chat is DENIED."""
        monkeypatch.setenv("GITLAB_HOST", "gitlab.example.com")
        self._configure_iam(monkeypatch, {("gitlab_repo", "group/repo"): "team-alpha"})
        gl_url = "https://gitlab.example.com/group/repo/-/merge_requests/7"
        evt_priv_alpha = _make_chat_approval_event(
            "evt-h2-gl-bound-priv-alpha",
            category="git_merge",
            target_platform="gitlab",
            target_repo="12345",
            target_url=gl_url,
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        evt_priv_beta = _make_chat_approval_event(
            "evt-h2-gl-bound-priv-beta",
            category="git_merge",
            target_platform="gitlab",
            target_repo="12345",
            target_url=gl_url,
            created_by_email="beta@redhat.com",
            workspace_scope="private",
            workspace_id="private:beta@redhat.com",
        )
        evt_team_beta = _make_chat_approval_event(
            "evt-h2-gl-bound-team-beta",
            category="git_merge",
            target_platform="gitlab",
            target_repo="12345",
            target_url=gl_url,
            created_by_email="beta@redhat.com",
            workspace_scope="team",
            team_id="team-beta",
            workspace_id="team:team-beta",
        )
        alpha_maintainer = PrincipalContext(
            user_id="u-alpha",
            email="lead@redhat.com",
            display_name="Alpha Maintainer",
            team_memberships=(TeamMembershipClaim("team-alpha", "maintainer"),),
        )
        beta_maintainer = PrincipalContext(
            user_id="u-beta",
            email="beta@redhat.com",
            display_name="Beta Maintainer",
            team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
        )

        assert can_approve_event(alpha_maintainer, evt_priv_alpha, auth_enabled=True) is True
        assert can_approve_event(beta_maintainer, evt_priv_beta, auth_enabled=True) is False
        assert can_approve_event(beta_maintainer, evt_team_beta, auth_enabled=True) is False

    def test_iam_gitlab_numeric_only_target_repo_without_url_fails_closed(self, monkeypatch):
        """H2: Pending approval with numeric-only target_repo='12345' and target_url=None fails closed
        in IAM mode: unrelated team maintainer on own private/team chat is DENIED, while is_platform_admin=True
        remains ALLOWED."""
        self._configure_iam(monkeypatch, {("gitlab_repo", "group/repo"): "team-alpha"})
        evt_priv_beta = _make_chat_approval_event(
            "evt-h2-gl-num-priv-beta",
            category="git_merge",
            target_platform="gitlab",
            target_repo="12345",
            target_url=None,
            created_by_email="beta@redhat.com",
            workspace_scope="private",
            workspace_id="private:beta@redhat.com",
        )
        evt_team_beta = _make_chat_approval_event(
            "evt-h2-gl-num-team-beta",
            category="git_merge",
            target_platform="gitlab",
            target_repo="12345",
            target_url=None,
            created_by_email="beta@redhat.com",
            workspace_scope="team",
            team_id="team-beta",
            workspace_id="team:team-beta",
        )
        beta_maintainer = PrincipalContext(
            user_id="u-beta",
            email="beta@redhat.com",
            display_name="Beta Maintainer",
            team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
        )
        platform_admin = PrincipalContext(
            user_id="u-pa",
            email="pa@redhat.com",
            display_name="Platform Admin",
            is_platform_admin=True,
        )

        assert can_approve_event(beta_maintainer, evt_priv_beta, auth_enabled=True) is False
        assert can_approve_event(beta_maintainer, evt_team_beta, auth_enabled=True) is False
        assert can_approve_event(platform_admin, evt_priv_beta, auth_enabled=True) is True
        assert can_approve_event(platform_admin, evt_team_beta, auth_enabled=True) is True

    @pytest.mark.parametrize("platform", ["github", "gitlab"])
    def test_pending_approval_evidence_fallback_resolves_iam_binding(self, monkeypatch, platform):
        """Testing-lens (d): When pending_approval has category='git_merge', target_repo=None,
        target_url=None, and event.event.evidence holds a GitHub or GitLab VCS repo,
        _interactive_git_merge_target and can_approve_event resolve IAM repo-binding from evidence."""
        from src.auth import _interactive_git_merge_target

        if platform == "github":
            expected_target = ("github_repo", "org/repo")
            evidence = EventEvidence(
                display_text="gh pr",
                source_type="chat",
                domain="complicated",
                severity="info",
                github_context={"owner": "org", "repo": "repo", "pr_number": 7},
            )
        else:
            expected_target = ("gitlab_repo", "group/repo")
            evidence = EventEvidence(
                display_text="gl mr",
                source_type="chat",
                domain="complicated",
                severity="info",
                gitlab_context={"project_path": "group/repo", "mr_iid": 7},
            )

        self._configure_iam(monkeypatch, {expected_target: "team-alpha"})
        evt = _make_chat_approval_event(
            f"evt-d-ev-fb-{platform}",
            category="git_merge",
            target_platform=None,
            target_repo=None,
            target_url=None,
            created_by_email="beta@redhat.com",
            workspace_scope="private",
            workspace_id="private:beta@redhat.com",
        )
        evt.event = EventInput(reason="merge via evidence", evidence=evidence)

        assert _interactive_git_merge_target(evt) == expected_target

        alpha_maintainer = PrincipalContext(
            user_id="u-alpha",
            email="lead@redhat.com",
            display_name="Alpha Maintainer",
            team_memberships=(TeamMembershipClaim("team-alpha", "maintainer"),),
        )
        beta_maintainer = PrincipalContext(
            user_id="u-beta",
            email="beta@redhat.com",
            display_name="Beta Maintainer",
            team_memberships=(TeamMembershipClaim("team-beta", "maintainer"),),
        )

        assert can_approve_event(alpha_maintainer, evt, auth_enabled=True) is True
        assert can_approve_event(beta_maintainer, evt, auth_enabled=True) is False


# =============================================================================
# H3 & M-a / M-b Security Hardening Tests
# =============================================================================


class TestApprovalHardeningH3MaMb:
    """Layer 1-4 ATDD specs for H3 (denial guidance & startup warning), M-a (cold IAM 503), and M-b (stamp_event CAS)."""

    def test_h3_approval_denial_detail_names_required_role_for_git_merge(self, monkeypatch):
        """H3: approval_denial_detail(event) names required roles for git_merge in IAM and non-IAM modes."""
        from src.auth import approval_denial_detail

        git_merge_evt = _make_chat_approval_event(
            "evt-h3-detail-merge",
            category="git_merge",
            target_platform="github",
            target_repo="org/repo",
            target_url="https://github.com/org/repo/pull/7",
        )
        general_evt = _make_chat_approval_event(
            "evt-h3-detail-general",
            category="general",
            target_platform=None,
            target_repo=None,
            target_mr_id=None,
            target_url=None,
            requested_sha=None,
        )

        monkeypatch.setenv("IAM_ENABLED", "true")
        iam_detail = approval_denial_detail(git_merge_evt)
        iam_lower = iam_detail.lower()
        assert "maintainer" in iam_lower
        assert "team_admin" in iam_lower or "team admin" in iam_lower
        assert "platform_admin" in iam_lower or "platform admin" in iam_lower

        monkeypatch.setenv("IAM_ENABLED", "false")
        non_iam_detail = approval_denial_detail(git_merge_evt)
        assert "APPROVER_GROUPS" in non_iam_detail
        assert "OBS_ADMIN_GROUPS" in non_iam_detail

        general_detail = approval_denial_detail(general_evt)
        assert isinstance(general_detail, str) and general_detail.strip()

    def test_h3_warn_if_non_iam_approver_groups_empty(self, monkeypatch, caplog):
        """H3: warn_if_non_iam_approver_groups_empty logs WARNING only when auth enabled, IAM disabled,
        and both APPROVER_GROUPS and OBS_ADMIN_GROUPS are empty."""
        from src.auth import warn_if_non_iam_approver_groups_empty

        # 1. Auth enabled, IAM disabled, both groups empty -> WARNING logged
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setenv("IAM_ENABLED", "false")
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset())
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            warn_if_non_iam_approver_groups_empty()
        assert any(
            r.levelno == logging.WARNING and ("APPROVER_GROUPS" in r.message or "OBS_ADMIN_GROUPS" in r.message)
            for r in caplog.records
        )

        # 2. IAM enabled -> NO warning
        monkeypatch.setenv("IAM_ENABLED", "true")
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            warn_if_non_iam_approver_groups_empty()
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

        # 3. Non-IAM with APPROVER_GROUPS non-empty -> NO warning
        monkeypatch.setenv("IAM_ENABLED", "false")
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"maintainers"}))
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            warn_if_non_iam_approver_groups_empty()
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

        # 4. Auth disabled -> NO warning
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset())
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            warn_if_non_iam_approver_groups_empty()
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]

    @pytest.mark.asyncio
    async def test_ma_warm_approval_target_binding_returns_false_on_cold_iam_outage(self, monkeypatch):
        """M-a: When is_tenancy_enforced() is True, get_iam_repo() is non-None, and resolve_bound_team
        fails leaving binding_resolver._CACHE is None, warm_approval_target_binding returns False."""
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)

        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        evt = _make_chat_approval_event(
            "evt-ma-cold-outage",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
        )

        warmed = await auth.warm_approval_target_binding(evt)

        assert warmed is False
        assert binding_resolver._CACHE is None

    @pytest.mark.asyncio
    async def test_mb_stamp_event_require_no_pending_atomic_cas_guards(self, blackboard):
        """M-b: stamp_event(..., _require_no_pending=True) succeeds on clean active event and atomically
        returns False inside WATCH/MULTI when pending_approval is not None, event.approved_by is set,
        or a conversation turn already has approved_by or approval_resolution."""
        from src.models import ApprovalResolution

        # 1. Clean active event -> succeeds (True)
        clean_evt = EventDocument(
            id="evt-mb-clean",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            event=EventInput(
                reason="clean",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
        )
        await _seed_event(blackboard, clean_evt)
        ok_clean = await blackboard.stamp_event(
            clean_evt.id,
            approved_by="alice@redhat.com",
            _require_no_pending=True,
        )
        assert ok_clean is True
        persisted_clean = await blackboard.get_event(clean_evt.id)
        assert persisted_clean.approved_by == "alice@redhat.com"

        # 2. event.pending_approval is not None -> False
        pending_evt = _make_waiting_event("evt-mb-pending", created_by_email="alice@redhat.com")
        pending_evt.status = EventStatus.ACTIVE
        await _seed_event(blackboard, pending_evt)
        ok_pending = await blackboard.stamp_event(
            pending_evt.id,
            approved_by="bob@redhat.com",
            _require_no_pending=True,
        )
        assert ok_pending is False
        assert (await blackboard.get_event(pending_evt.id)).approved_by is None

        # 3. event.approved_by already set -> False
        already_evt = EventDocument(
            id="evt-mb-already",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            approved_by="alice@redhat.com",
            event=EventInput(
                reason="already",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
        )
        await _seed_event(blackboard, already_evt)
        ok_already = await blackboard.stamp_event(
            already_evt.id,
            approved_by="bob@redhat.com",
            _require_no_pending=True,
        )
        assert ok_already is False
        assert (await blackboard.get_event(already_evt.id)).approved_by == "alice@redhat.com"

        # 4. conversation turn already has approved_by -> False
        turn_apv_evt = EventDocument(
            id="evt-mb-turn-apv",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            event=EventInput(
                reason="turn apv",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
            conversation=[
                ConversationTurn(
                    turn=1,
                    actor="user",
                    action="approve",
                    approved_by="alice@redhat.com",
                )
            ],
        )
        await _seed_event(blackboard, turn_apv_evt)
        ok_turn_apv = await blackboard.stamp_event(
            turn_apv_evt.id,
            approved_by="bob@redhat.com",
            _require_no_pending=True,
        )
        assert ok_turn_apv is False
        assert (await blackboard.get_event(turn_apv_evt.id)).approved_by is None

        # 5. conversation turn already has approval_resolution -> False
        turn_res_evt = EventDocument(
            id="evt-mb-turn-res",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            event=EventInput(
                reason="turn res",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
            conversation=[
                ConversationTurn(
                    turn=1,
                    actor="brain",
                    action="request_approval",
                    pendingApproval=False,
                    approval_id="apv-prev",
                    approval_resolution=ApprovalResolution(
                        approval_id="apv-prev",
                        outcome="option",
                        option_id="o1",
                        option_label="Approve",
                        effect="approve",
                        resolved_by="alice@redhat.com",
                        resolved_at=1700000000.0,
                        category="operational",
                    ),
                )
            ],
        )
        await _seed_event(blackboard, turn_res_evt)
        ok_turn_res = await blackboard.stamp_event(
            turn_res_evt.id,
            approved_by="bob@redhat.com",
            _require_no_pending=True,
        )
        assert ok_turn_res is False
        assert (await blackboard.get_event(turn_res_evt.id)).approved_by is None

    @pytest.mark.asyncio
    async def test_s3_execute_approval_decision_returns_iam_unavailable_for_approver_groups_cold_outage(
        self, monkeypatch, blackboard, mock_brain
    ):
        """S3: execute_approval_decision returns outcome.kind == 'iam_unavailable' on cold IAM
        binding cache outage for an APPROVER_GROUPS non-admin/non-break-glass caller."""
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"maintainers"}))
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)

        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        sha = "deadbeef12345678"
        evt = _make_chat_approval_event(
            "evt-s3-exec-cold",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            requested_sha=sha,
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        await _seed_event(blackboard, evt)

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

        outcome = await execute_approval_decision(
            blackboard=blackboard,
            brain=mock_brain,
            event_id=evt.id,
            user=alice_approver,
            auth_enabled=True,
            req=DecisionRequest(approval_id="apv-rbac", option_id="o1", expected_sha=sha),
            head_sha_resolver=AsyncMock(return_value=("7", sha)),
        )

        assert outcome.kind == "iam_unavailable"
        mock_brain.complete_approval_resume.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_mb_concurrent_stamp_event_watch_error_only_one_wins(self, blackboard):
        """Testing-lens (b): Racing two stamp_event(..., _require_no_pending=True) calls via
        asyncio.gather with deterministic WatchError contention ensures only 1 of 2 succeeds
        and the loser returns False without overwriting approved_by or approved_mr_sha."""
        import asyncio

        evt = EventDocument(
            id="evt-mb-concurrent",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            event=EventInput(
                reason="concurrent stamp",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
        )
        await _seed_event(blackboard, evt)

        orig_write = blackboard._write_event_in_pipe
        both_watching = asyncio.Event()
        winner_done = asyncio.Event()
        calls = 0

        async def _contended_write(pipe, key, event_doc):
            nonlocal calls
            calls += 1
            idx = calls
            if idx == 1:
                await asyncio.wait_for(both_watching.wait(), timeout=2.0)
                return await orig_write(pipe, key, event_doc)
            if idx == 2:
                both_watching.set()
                await asyncio.wait_for(winner_done.wait(), timeout=2.0)
                return await orig_write(pipe, key, event_doc)
            return await orig_write(pipe, key, event_doc)

        blackboard._write_event_in_pipe = _contended_write

        async def _winner():
            res = await blackboard.stamp_event(
                evt.id,
                approved_by="alice@redhat.com",
                approved_mr_sha="sha-alice",
                _require_no_pending=True,
            )
            winner_done.set()
            return res

        async def _loser():
            return await blackboard.stamp_event(
                evt.id,
                approved_by="bob@redhat.com",
                approved_mr_sha="sha-bob",
                _require_no_pending=True,
            )

        res_a, res_b = await asyncio.gather(_winner(), _loser())
        assert (res_a, res_b) == (True, False)
        persisted = await blackboard.get_event(evt.id)
        assert persisted.approved_by == "alice@redhat.com"
        assert persisted.approved_mr_sha == "sha-alice"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("flag_name", ["is_platform_admin", "break_glass_eligible"])
    async def test_f6_execute_approval_decision_allows_admin_and_break_glass_under_cold_iam_outage(
        self, monkeypatch, blackboard, mock_brain, flag_name
    ):
        """F6: execute_approval_decision succeeds (outcome.kind == 'ok') under cold IAM binding
        cache outage for callers with is_platform_admin=True or break_glass_eligible=True."""
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"maintainers"}))
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset())
        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "_FAIL_UNTIL", 0.0)
        monkeypatch.setattr(binding_resolver, "_FAIL_REPO_ID", 0)

        failing_repo = MagicMock()
        failing_repo.list_bindings = AsyncMock(side_effect=RuntimeError("pg down"))
        failing_repo.list_teams = AsyncMock(side_effect=RuntimeError("pg down"))
        monkeypatch.setattr(binding_resolver, "get_iam_repo", lambda: failing_repo)
        monkeypatch.setattr("src.iam.runtime.get_iam_repo", lambda: failing_repo)

        sha = "deadbeef12345678"
        evt = _make_chat_approval_event(
            f"evt-f6-exec-{flag_name}",
            category="git_merge",
            target_platform="github",
            target_repo="org/team-repo",
            target_url="https://github.com/org/team-repo/pull/7",
            requested_sha=sha,
            created_by_email="alice@redhat.com",
            workspace_scope="private",
            workspace_id="private:alice@redhat.com",
        )
        await _seed_event(blackboard, evt)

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

        outcome = await execute_approval_decision(
            blackboard=blackboard,
            brain=mock_brain,
            event_id=evt.id,
            user=caller,
            auth_enabled=True,
            req=DecisionRequest(approval_id="apv-rbac", option_id="o1", expected_sha=sha),
            head_sha_resolver=AsyncMock(return_value=("7", sha)),
        )

        assert outcome.kind == "ok"
        mock_brain.complete_approval_resume.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_f8_stamp_event_require_no_pending_rejects_concurrent_park_mid_watch(self, blackboard):
        """F8: Competing park_for_approval inside stamp_event's WATCH window triggers WatchError retry
        and _require_no_pending=True returns False while preserving pending_approval and approved_by=None;
        likewise competing stamp_event(..., approved_by=...) inside WATCH rejects the second writer."""
        evt = EventDocument(
            id="evt-f8-mid-watch-park",
            source="chat",
            status=EventStatus.WAITING_APPROVAL,
            service="test-svc",
            pending_approval=None,
            event=EventInput(
                reason="mid-watch park race",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
        )
        await _seed_event(blackboard, evt)

        orig_pipeline = blackboard.redis.pipeline
        injected = False
        watch_errors = 0

        def _wrapping_pipeline_park(*args, **kwargs):
            pipe = orig_pipeline(*args, **kwargs)
            if not injected:
                orig_get = pipe.get
                orig_execute = pipe.execute

                async def _get_then_park(*g_args, **g_kwargs):
                    nonlocal injected
                    data = await orig_get(*g_args, **g_kwargs)
                    if not injected:
                        injected = True
                        await blackboard.park_for_approval(
                            evt.id,
                            approval_requested_sha="deadbeef12345678",
                            pending_approval=PendingApproval(
                                approval_id="apv-f8-race",
                                summary="Confirm merge",
                                options=[ApprovalOption(id="o1", label="Approve", effect="approve")],
                                requested_sha="deadbeef12345678",
                            ),
                        )
                    return data

                async def _execute_counting_watch_error(*e_args, **e_kwargs):
                    nonlocal watch_errors
                    try:
                        return await orig_execute(*e_args, **e_kwargs)
                    except WatchError:
                        watch_errors += 1
                        raise

                pipe.get = _get_then_park
                pipe.execute = _execute_counting_watch_error
            return pipe

        blackboard.redis.pipeline = _wrapping_pipeline_park
        try:
            res = await blackboard.stamp_event(
                evt.id,
                approved_by="alice@redhat.com",
                _require_no_pending=True,
            )
        finally:
            blackboard.redis.pipeline = orig_pipeline

        assert res is False
        assert watch_errors >= 1
        persisted = await blackboard.get_event(evt.id)
        assert persisted.pending_approval is not None
        assert persisted.pending_approval.approval_id == "apv-f8-race"
        assert persisted.approved_by is None

        # Paired check: competing stamp_event(..., approved_by=...) inside WATCH window
        evt2 = EventDocument(
            id="evt-f8-mid-watch-stamp",
            source="chat",
            status=EventStatus.ACTIVE,
            service="test-svc",
            pending_approval=None,
            event=EventInput(
                reason="mid-watch stamp race",
                evidence=EventEvidence(display_text="t", source_type="chat", domain="complicated", severity="info"),
            ),
        )
        await _seed_event(blackboard, evt2)

        injected_stamp = False
        stamp_watch_errors = 0
        competing_res = None

        def _wrapping_pipeline_stamp(*args, **kwargs):
            pipe = orig_pipeline(*args, **kwargs)
            if not injected_stamp:
                orig_get = pipe.get
                orig_execute = pipe.execute

                async def _get_then_stamp(*g_args, **g_kwargs):
                    nonlocal injected_stamp, competing_res
                    data = await orig_get(*g_args, **g_kwargs)
                    if not injected_stamp:
                        injected_stamp = True
                        competing_res = await blackboard.stamp_event(
                            evt2.id,
                            approved_by="bob@redhat.com",
                            _require_no_pending=True,
                        )
                    return data

                async def _execute_counting_watch_error(*e_args, **e_kwargs):
                    nonlocal stamp_watch_errors
                    try:
                        return await orig_execute(*e_args, **e_kwargs)
                    except WatchError:
                        stamp_watch_errors += 1
                        raise

                pipe.get = _get_then_stamp
                pipe.execute = _execute_counting_watch_error
            return pipe

        blackboard.redis.pipeline = _wrapping_pipeline_stamp
        try:
            second_res = await blackboard.stamp_event(
                evt2.id,
                approved_by="alice@redhat.com",
                _require_no_pending=True,
            )
        finally:
            blackboard.redis.pipeline = orig_pipeline

        assert competing_res is True
        assert second_res is False
        assert stamp_watch_errors >= 1
        persisted2 = await blackboard.get_event(evt2.id)
        assert persisted2.approved_by == "bob@redhat.com"
