# BlackBoard/tests/test_slack_followup_d5.py
# @ai-rules:
# 1. [Pattern]: Fix-pass A H8 regression tests: Slack follow-up stamps obey locked decision D-5
#    (same clamp as chat/WS) in tenancy-ENFORCED mode; non-follow-up Slack intake is unchanged.
# 2. [Pattern]: NEW-3: thread lookups are tri-state; UNAVAILABLE never creates or remaps.
"""H8: Slack follow-ups of global/legacy parents clamp to private:{caller}; no identity -> deny."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.archive_dsl import make_closed_parent, principal

ADMIN = "root@example.com"
OPS = "ops@example.com"
_TEAM_RESOLVER = "src.channels.slack_tenancy.resolve_team_by_slack_channel"


def _channel():
    from src.channels.slack import SlackChannel
    channel = SlackChannel.__new__(SlackChannel)
    bb = MagicMock()
    bb.create_event = AsyncMock(return_value="evt-fud5")
    bb.set_slack_mapping = AsyncMock()
    channel._blackboard, channel._brain, channel._quiet_events = bb, MagicMock(), set()
    channel._get_cached_email = MagicMock(return_value=ADMIN)
    return channel, bb


def _global_parent(event_id: str):
    return make_closed_parent(event_id, owner=OPS, scope="global", source="slack")


async def _followup(parent, p):
    """Drive SlackChannel._create_followup_event with tenancy enforced and principal `p`."""
    channel, bb = _channel()
    with patch("src.channels.slack.is_tenancy_enforced", return_value=True), \
         patch("src.channels.slack.resolve_slack_principal", AsyncMock(return_value=p)), \
         patch("src.channels.slack.spawn_event_namer_task"):
        new_id = await channel._create_followup_event(
            parent, parent.id, "still broken?", "C0FU", "1700000000.1", "U_ROOT", "Root")
    return new_id, bb


class TestH8SlackFollowupD5:
    """Layer 1: Given tenancy enforced, When a Slack user follows up a closed parent, Then D-5."""

    @pytest.mark.asyncio
    async def test_admin_followup_of_global_parent_clamps_to_private_caller(self):
        new_id, bb = await _followup(_global_parent("evt-glob01"), principal(ADMIN, admin=True))
        kw = bb.create_event.await_args.kwargs
        assert new_id == "evt-fud5" and kw["followup_from"] == "evt-glob01"
        assert (kw["workspace_scope"], kw["team_id"]) == ("private", None)
        assert kw["workspace_id"] == f"private:{ADMIN}" and kw["created_by_email"] == ADMIN

    @pytest.mark.asyncio
    async def test_admin_followup_of_legacy_unowned_parent_clamps_to_private_caller(self):
        from src.iam.authz_tenancy import LEGACY_UNOWNED_WORKSPACE_ID
        parent = make_closed_parent("evt-leg01", source="slack")
        parent.workspace_scope, parent.workspace_id = "private", LEGACY_UNOWNED_WORKSPACE_ID
        _, bb = await _followup(parent, principal(ADMIN, admin=True))
        assert bb.create_event.await_args.kwargs["workspace_id"] == f"private:{ADMIN}"

    @pytest.mark.asyncio
    async def test_admin_followup_of_own_private_parent_keeps_own_workspace(self):
        parent = make_closed_parent("evt-own01", owner=ADMIN, scope="private", source="slack")
        _, bb = await _followup(parent, principal(ADMIN, admin=True))
        kw = bb.create_event.await_args.kwargs
        assert (kw["workspace_scope"], kw["workspace_id"]) == ("private", f"private:{ADMIN}")

    @pytest.mark.asyncio
    async def test_member_followup_of_team_parent_keeps_team(self):
        parent = make_closed_parent("evt-team01", owner=OPS, scope="team", team_id="alpha")
        p = principal("mem@example.com", teams=(("alpha", "member"),))
        _, bb = await _followup(parent, p)
        kw = bb.create_event.await_args.kwargs
        got = (kw["workspace_scope"], kw["team_id"], kw["created_by_email"])
        assert got == ("team", "alpha", "mem@example.com")

    @pytest.mark.asyncio
    @pytest.mark.parametrize("email", [None, "", "not-an-email"])
    async def test_unresolved_identity_fails_closed(self, email):
        from src.channels.slack_tenancy import resolve_slack_intake_stamp
        from src.iam.models import IAMForbiddenError, PrincipalContext
        parent = _global_parent("evt-glob02")
        p = PrincipalContext(email=email, is_platform_admin=True)
        with pytest.raises(IAMForbiddenError):
            await resolve_slack_intake_stamp(p, parent_event=parent)
        new_id, bb = await _followup(parent, p)
        assert new_id == "" and bb.create_event.await_count == 0

    @pytest.mark.asyncio
    async def test_non_admin_followup_of_global_parent_denied(self):
        new_id, bb = await _followup(_global_parent("evt-glob03"), principal("dev@example.com"))
        assert new_id == "" and bb.create_event.await_count == 0

    @pytest.mark.asyncio
    async def test_degraded_break_glass_followup_of_global_parent_clamps_to_private(self):
        from src.channels.slack_tenancy import resolve_slack_intake_stamp
        from src.iam.models import IAMForbiddenError, PrincipalContext
        parent = _global_parent("evt-glob04")
        bg = PrincipalContext(email=ADMIN, iam_degraded=True, break_glass_eligible=True)
        stamp = await resolve_slack_intake_stamp(bg, parent_event=parent)
        assert (stamp.workspace_scope, stamp.workspace_id) == ("private", f"private:{ADMIN}")
        no_bg = PrincipalContext(email=ADMIN, iam_degraded=True)
        with pytest.raises(IAMForbiddenError):
            await resolve_slack_intake_stamp(no_bg, parent_event=parent)


class TestH8NonFollowupIntakeUnchanged:
    """Layer 1: Given tenancy enforced, When intake has no parent, Then G-4 stamps are unchanged."""

    @pytest.mark.asyncio
    async def test_dm_intake_private_and_admin_infra_global_unchanged(self):
        from src.channels.slack_tenancy import resolve_slack_intake_stamp
        from src.iam.models import PrincipalContext
        admin = PrincipalContext(email=ADMIN, is_platform_admin=True, default_scope="global")
        with patch(_TEAM_RESOLVER, AsyncMock(return_value=None)):
            dm = await resolve_slack_intake_stamp(admin, channel_id="D123", channel_type="im")
            infra = await resolve_slack_intake_stamp(
                admin, channel_id="C_INFRA", infra_channel="C_INFRA")
            other = await resolve_slack_intake_stamp(
                admin, channel_id="C_OTHER", infra_channel="C_INFRA")
        assert (dm.workspace_scope, dm.workspace_id) == ("private", f"private:{ADMIN}")
        assert (infra.workspace_scope, infra.workspace_id) == ("global", "global")
        assert other.workspace_scope == "private"

    @pytest.mark.asyncio
    async def test_bound_team_channel_intake_unchanged(self):
        from src.channels.slack_tenancy import resolve_slack_intake_stamp
        with patch(_TEAM_RESOLVER, AsyncMock(return_value="alpha")):
            stamp = await resolve_slack_intake_stamp(
                principal(ADMIN, admin=True), channel_id="C01ALPHA1")
        got = (stamp.workspace_scope, stamp.team_id, stamp.workspace_id)
        assert got == ("team", "alpha", "team:alpha")


_LOOKUP = "src.channels.slack.lookup_event"


class TestNew3ThreadLookupTriState:
    """Layer 1: Given a mapped thread, When the archive is UNAVAILABLE, Then notice, no create."""

    async def _ingest(self, path: str, result):
        channel, bb = _channel()
        bb.get_event_by_slack_thread = AsyncMock(return_value="evt-map01")
        bb.append_turn = AsyncMock()
        channel._resolve_display_name = AsyncMock(return_value="Root")
        channel._safe_react, channel._infra_channel = AsyncMock(), ""
        client = MagicMock(chat_postMessage=AsyncMock())
        with patch(_LOOKUP, AsyncMock(return_value=result)), \
             patch("src.channels.slack.is_tenancy_enforced", return_value=False), \
             patch("src.channels.slack.spawn_event_namer_task"):
            if path == "mention":
                await channel._ingest_mention("hi", "U1", "C1", "1.1", "1.2", client=client)
            else:
                await channel._ingest_dm("hi", "U1", "D1", "im", "1.1", "1.2", client=client)
        return bb, client

    @pytest.mark.asyncio
    @pytest.mark.parametrize("path", ["mention", "dm"])
    async def test_unavailable_posts_thread_notice_without_create_or_remap(self, path):
        from src.state.archive_models import UNAVAILABLE_RESULT
        bb, client = await self._ingest(path, UNAVAILABLE_RESULT)
        kw = client.chat_postMessage.await_args.kwargs
        assert kw["thread_ts"] == "1.1" and "unavailable" in kw["text"]
        assert bb.create_event.await_count == bb.set_slack_mapping.await_count == 0
        assert bb.append_turn.await_count == 0

    @pytest.mark.asyncio
    async def test_absent_mention_keeps_legacy_new_event(self):
        from src.state.archive_models import ABSENT_RESULT
        bb, client = await self._ingest("mention", ABSENT_RESULT)
        assert bb.create_event.await_count == 1 and client.chat_postMessage.await_count == 0
        bb.set_slack_mapping.assert_awaited_once_with("C1", "1.1", "evt-fud5")
