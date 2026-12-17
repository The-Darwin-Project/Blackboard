# BlackBoard/tests/test_archive_h9_followup_stamp.py
# @ai-rules:
# 1. [Pattern]: H9 gap 1 -- REST + WS follow-ups of a CLOSED parent must persist the D-5 clamped
#    stamp on the NEW event (asserted on the stored Redis doc, not on the HTTP/WS reply).
# 2. [Constraint]: Real BlackboardState over LuaCompatFakeRedis; IAM toggled by patching the
#    names where chat.py / dashboard_ws.py look them up. Event-namer spawn is stubbed (no LLM).
# 3. [Gotcha]: Mutation-proven: dropping `**tenant_kw` in either creator leaves workspace_scope None.
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from starlette.requests import Request

from tests.archive_dsl import make_blackboard, make_lua_redis, principal, seed_event

pytestmark = [pytest.mark.asyncio, pytest.mark.filterwarnings("error::RuntimeWarning")]

PARENTS = {
    "global": dict(workspace_scope="global", workspace_id="global", created_by_email=None),
    "team": dict(workspace_scope="team", team_id="alpha", workspace_id="team:alpha",
                 created_by_email="lead@example.com"),
}
# (parent kind, caller, expected stamp on the follow-up)
CASES = [
    ("global", principal("pa@example.com", admin=True),
     ("private", None, "private:pa@example.com", "pa@example.com")),
    ("team", principal("mem@example.com", teams=(("alpha", "member"),)),
     ("team", "alpha", "team:alpha", "mem@example.com")),
]


async def _bb_with_parent(kind: str):
    bb = make_blackboard(await make_lua_redis())
    await seed_event(bb.redis, "evt-h9par001", closed_at=1000.0, doc_version=3, **PARENTS[kind])
    return bb


async def _rest_followup(bb, caller) -> str:
    import src.routes.chat as chat
    req = chat.ChatEventRequest(message="still broken?", event_id="evt-h9par001")
    http = Request({"type": "http", "headers": [], "query_string": b""})
    user = SimpleNamespace(email=caller.email, user_id="u1", display_name=caller.email)
    with patch.object(chat, "get_user_from_request", return_value=user), \
            patch.object(chat.auth, "is_auth_enabled", return_value=True), \
            patch.object(chat, "is_iam_enabled", return_value=True), \
            patch.object(chat, "is_onboarding_enforced", return_value=False), \
            patch.object(chat, "resolve_principal_from_user", AsyncMock(return_value=caller)), \
            patch.object(chat, "spawn_event_namer_task", MagicMock()):
        resp = await chat.create_chat_event(request=req, http_request=http, blackboard=bb)
    assert resp.status == "followup_created" and resp.followup_from == "evt-h9par001"
    return resp.event_id


async def _ws_followup(bb, caller) -> str:
    import src.adapters.dashboard_ws as dws
    brain = MagicMock(clear_waiting=MagicMock(), resume_if_parked=AsyncMock(return_value=False),
                      enqueue_for_processing=MagicMock())
    adapter = dws.DashboardWSAdapter(brain=brain, blackboard=bb, auth_enabled=True)
    ws = AsyncMock()
    with patch.object(dws, "is_iam_enabled", return_value=True), \
            patch.object(dws, "spawn_event_namer_task", MagicMock()):
        await adapter._handle_user_message(ws, {"event_id": "evt-h9par001", "message": "again"}, caller)
    frames = [c.args[0] for c in ws.send_json.await_args_list if c.args]
    created = [f for f in frames if f.get("type") == "event_created"]
    assert created, frames
    assert created[-1]["followup_from"] == "evt-h9par001"
    return created[-1]["event_id"]


@pytest.mark.parametrize("create", [_rest_followup, _ws_followup], ids=["rest", "ws"])
@pytest.mark.parametrize("kind,caller,expected", CASES, ids=["global-admin", "team-member"])
async def test_followup_persists_clamped_stamp_on_new_event(create, kind, caller, expected):
    """Given a closed parent, When the caller replies, Then the NEW stored event carries the D-5 stamp."""
    bb = await _bb_with_parent(kind)
    new_id = await create(bb, caller)
    assert new_id != "evt-h9par001"
    stored = await bb.get_event_hot(new_id)
    assert stored is not None and stored.followup_from == "evt-h9par001"
    got = (stored.workspace_scope, stored.team_id, stored.workspace_id, stored.created_by_email)
    assert got == expected
    parent = await bb.get_event_hot("evt-h9par001")
    assert parent.workspace_scope == PARENTS[kind]["workspace_scope"], "parent never re-stamped"
    assert len(parent.conversation) == 0, "closed parent never appended"
