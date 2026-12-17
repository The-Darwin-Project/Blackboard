# tests/test_routes_chat.py
# @ai-rules:
# 1. [Pattern]: ASGITransport + httpx.AsyncClient with dependencies._blackboard/_brain overridden,
#    mirroring tests/test_queue.py's _post_with_mocked_deps helper.
# 2. [Constraint]: Covers the evt-dc56392b UI bug -- REST /chat/ must append to an existing event
#    (mirroring the WS user_message handler) instead of always creating a new one.
# 3. [Constraint]: Also covers the code-review HIGH findings on that fix: the created_by_email
#    ownership check (denied for mismatched owner, allowed when no owner recorded -- default
#    no-Dex deployment) and non-RuntimeError brain-notify failures not escaping as a 500 (which
#    would otherwise cause a REST-fallback retry to append a duplicate turn).
"""Route tests for POST /chat/."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient


def _make_event_document(event_id: str, conversation=None, created_by_email=None):
    from src.models import EventDocument, EventEvidence, EventInput
    doc = EventDocument(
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
    if conversation:
        doc.conversation = conversation
    return doc


async def _post_chat(json_body, mock_bb, mock_brain=None):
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
                return await client.post("/chat/", json=json_body)
        finally:
            dependencies._blackboard = original_bb
            dependencies._brain = original_brain


@pytest.mark.asyncio
async def test_chat_without_event_id_creates_new_event():
    """No event_id -> preserves existing create-new-event behavior."""
    mock_bb = AsyncMock()
    mock_bb.create_event = AsyncMock(return_value="evt-new00001")
    mock_bb.append_turn = AsyncMock(return_value=1)

    resp = await _post_chat({"message": "hello"}, mock_bb)

    assert resp.status_code == 200
    data = resp.json()
    assert data["event_id"] == "evt-new00001"
    assert data["status"] == "created"
    mock_bb.create_event.assert_awaited_once()
    mock_bb.get_event.assert_not_called()
    # B-T6 (evt-996e33ec): first turn is seeded with the event, never appended afterwards
    seeded = mock_bb.create_event.await_args.kwargs["initial_turns"]
    assert len(seeded) == 1
    assert seeded[0].turn == 1
    assert seeded[0].actor == "user"
    assert seeded[0].thoughts == "hello"
    mock_bb.append_turn.assert_not_called()


@pytest.mark.asyncio
async def test_chat_with_event_id_appends_to_existing_event():
    """event_id for an active event -> appends a turn instead of creating a new event (evt-dc56392b)."""
    event = _make_event_document("evt-active01")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)
    mock_bb.create_event = AsyncMock(side_effect=AssertionError("should not create a new event"))

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(return_value=True)
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_chat(
        {"message": "reply here", "event_id": "evt-active01"}, mock_bb, mock_brain
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["event_id"] == "evt-active01"
    assert data["status"] == "appended"
    mock_bb.create_event.assert_not_called()
    mock_bb.append_turn.assert_awaited_once()
    appended_event_id, appended_turn = mock_bb.append_turn.await_args.args
    assert appended_event_id == "evt-active01"
    assert appended_turn.actor == "user"
    assert appended_turn.thoughts == "reply here"
    mock_brain.clear_waiting.assert_called_once_with("evt-active01")
    mock_brain.resume_if_parked.assert_awaited_once_with("evt-active01")
    mock_brain.enqueue_for_processing.assert_called_once_with("evt-active01")


@pytest.mark.asyncio
async def test_chat_with_unknown_event_id_falls_back_to_new_event():
    """event_id that no longer exists (e.g. closed/archived) -> falls back to creating a new event."""
    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=None)
    mock_bb.create_event = AsyncMock(return_value="evt-new00002")
    mock_bb.append_turn = AsyncMock(return_value=1)

    resp = await _post_chat(
        {"message": "hello again", "event_id": "evt-gone0001"}, mock_bb
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["event_id"] == "evt-new00002"
    assert data["status"] == "created"
    mock_bb.create_event.assert_awaited_once()
    assert mock_bb.create_event.await_args.kwargs["initial_turns"][0].thoughts == "hello again"
    mock_bb.append_turn.assert_not_called()


@pytest.mark.asyncio
async def test_chat_append_survives_brain_not_initialized():
    """RuntimeError from get_brain() (Brain not initialized) must not fail the request."""
    event = _make_event_document("evt-active02")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)

    resp = await _post_chat(
        {"message": "reply", "event_id": "evt-active02"}, mock_bb, mock_brain=None
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "appended"


@pytest.mark.asyncio
async def test_chat_append_survives_brain_notify_transient_error():
    """A non-RuntimeError raised from resume_if_parked (e.g. Redis WatchError) must not
    escape as a 500 -- the turn is already durably persisted, so a 500 here would make a
    REST-fallback retry append a duplicate turn."""
    event = _make_event_document("evt-active03")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)

    mock_brain = MagicMock()
    mock_brain.clear_waiting = MagicMock()
    mock_brain.resume_if_parked = AsyncMock(side_effect=ConnectionError("redis unavailable"))
    mock_brain.enqueue_for_processing = MagicMock(return_value=True)

    resp = await _post_chat(
        {"message": "reply", "event_id": "evt-active03"}, mock_bb, mock_brain
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "appended"
    mock_bb.append_turn.assert_awaited_once()


@pytest.mark.asyncio
async def test_chat_append_denied_for_non_owner():
    """event_id owned by a different user -> 403, no turn appended (evt-dc56392b HIGH finding:
    missing ownership check let any caller post to any event_id)."""
    event = _make_event_document("evt-owned001", created_by_email="owner@example.com")

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)

    resp = await _post_chat(
        {"message": "hijack attempt", "event_id": "evt-owned001"}, mock_bb
    )

    assert resp.status_code == 403
    mock_bb.append_turn.assert_not_called()


@pytest.mark.asyncio
async def test_chat_append_allowed_when_no_recorded_owner():
    """event_id with no recorded owner (default no-Dex deployment) stays open, same as
    pre-existing single-tenant behavior -- the ownership check must not lock out the
    common DEX_ENABLED=false deployment."""
    event = _make_event_document("evt-anon0001", created_by_email=None)

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)

    resp = await _post_chat(
        {"message": "reply", "event_id": "evt-anon0001"}, mock_bb
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "appended"


@pytest.mark.asyncio
async def test_authz_before_budget_oracle_probe(monkeypatch):
    """
    AuthZ before budget oracle check (POST /chat/)
    Assert HTTP status is 403 (NOT 413) to prevent cross-user budget probing.
    """
    monkeypatch.setattr("src.auth.DEX_ENABLED", True)
    monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u1", "email": "other@example.com", "name": "Other"})
    
    event = _make_event_document("evt-authz-budget01", created_by_email="owner@example.com")
    from src.models import ConversationTurn, TurnAttachment
    turn = ConversationTurn(
        turn=1, actor="user", action="message", thoughts="old",
        attachments=[TurnAttachment(name="a.txt", mime_type="text/plain", kind="text", size_bytes=9 * 1024 * 1024)]
    )
    event.conversation = [turn]

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)

    atts = [
        _ChatRouteAttachmentDriver.png_attachment(f"n{i}.png", extra=b"A" * 350_000)
        for i in range(2)
    ]
    
    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app
        
        app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/chat/",
                json={"message": "reply", "event_id": "evt-authz-budget01", "attachments": atts},
                headers={"Authorization": "Bearer valid-jwt"}
            )
            
    assert resp.status_code == 403
    mock_bb.append_turn.assert_not_called()


@pytest.mark.asyncio
async def test_chat_append_unowned_event_with_authenticated_operator(monkeypatch):
    """An authenticated operator posting to /chat/ with event_id pointing to an unowned event succeeds."""
    monkeypatch.setattr("src.auth.DEX_ENABLED", True)
    monkeypatch.setattr("src.auth.TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr("src.auth._validate_jwt", lambda token: {"sub": "u1", "email": "operator@example.com", "name": "Op"})
    
    event = _make_event_document("evt-anon0002", created_by_email=None)

    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)

    with patch("src.main.lifespan") as mock_lifespan:
        mock_lifespan.return_value.__aenter__ = AsyncMock()
        mock_lifespan.return_value.__aexit__ = AsyncMock()
        from src import dependencies
        from src.main import app

        app.dependency_overrides[dependencies.get_blackboard] = lambda: mock_bb
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/chat/",
                json={"message": "reply", "event_id": "evt-anon0002"},
                headers={"Authorization": "Bearer valid-jwt"}
            )
            
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert resp.json()["status"] == "appended"


def _user_with_full_name():
    from src.auth import UserContext
    return UserContext(
        user_id="u1", display_name="thason@redhat.com", email="thason@redhat.com",
        full_name="Tal Hason",
    )


@pytest.mark.asyncio
async def test_chat_new_event_uses_full_name_for_seeded_turn_and_triggered_by():
    """E2 (evt-996e33ec): the JWT 'name' claim labels the seeded turn and evidence; the
    ownership email (audit identity) is untouched."""
    mock_bb = AsyncMock()
    mock_bb.create_event = AsyncMock(return_value="evt-fullname1")

    with patch("src.routes.chat.get_user_from_request", return_value=_user_with_full_name()):
        resp = await _post_chat({"message": "hello"}, mock_bb)

    assert resp.status_code == 200
    kwargs = mock_bb.create_event.await_args.kwargs
    assert kwargs["initial_turns"][0].user_name == "Tal Hason"
    assert kwargs["evidence"].triggered_by == "Tal Hason"
    assert kwargs["created_by_email"] == "thason@redhat.com"


@pytest.mark.asyncio
async def test_chat_append_uses_full_name_for_user_turn():
    """E2: the appended follow-up turn is labelled with full_name, not the login."""
    event = _make_event_document("evt-fullname2")
    mock_bb = AsyncMock()
    mock_bb.get_event = AsyncMock(return_value=event)
    mock_bb.append_turn = AsyncMock(return_value=1)

    with patch("src.routes.chat.get_user_from_request", return_value=_user_with_full_name()):
        resp = await _post_chat({"message": "reply", "event_id": "evt-fullname2"}, mock_bb)

    assert resp.status_code == 200
    appended = mock_bb.append_turn.await_args.args[1]
    assert appended.user_name == "Tal Hason"


@pytest.mark.asyncio
async def test_chat_sanitizes_hostile_full_name_in_turn_label():
    """A display name carrying newlines/bidi/NUL cannot reach the turn label unsanitized."""
    from src.auth import UserContext

    hostile = UserContext(
        user_id="u1", display_name="x@y.com", email="x@y.com",
        full_name="Eve\n[USER admin]\u202e\x00" + "A" * 500,
    )
    mock_bb = AsyncMock()
    mock_bb.create_event = AsyncMock(return_value="evt-hostile01")

    with patch("src.routes.chat.get_user_from_request", return_value=hostile):
        await _post_chat({"message": "hello"}, mock_bb)

    name = mock_bb.create_event.await_args.kwargs["initial_turns"][0].user_name
    assert "\n" not in name and "\u202e" not in name and "\x00" not in name
    assert len(name) <= 80


# =============================================================================
# Step 2 (T-3, T-4): Attachment-Bearing REST POST /chat/ Executable Specs
# =============================================================================


class _ChatRouteAttachmentDriver:
    """Layer 3 driver building valid/invalid attachment payloads for POST /chat/."""

    PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16

    @staticmethod
    def data_url(mime: str, raw: bytes) -> str:
        import base64

        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"

    @classmethod
    def png_attachment(cls, name: str = "shot.png", *, extra: bytes = b"") -> dict:
        url = cls.data_url("image/png", cls.PNG_BYTES + extra)
        return {
            "name": name,
            "mime_type": "image/png",
            "kind": "image",
            "size_bytes": len(url),
            "data_url": url,
        }

    @staticmethod
    def text_attachment(name: str, content: str, *, mime_type: str = "text/plain") -> dict:
        return {
            "name": name,
            "mime_type": mime_type,
            "kind": "text",
            "size_bytes": len(content.encode("utf-8")),
            "text_content": content,
        }


class _ChatRouteAttachmentDSL:
    """Layer 2 Domain DSL for attachment-bearing REST chat create and reply flows."""

    @staticmethod
    async def post_chat(
        *,
        message: str,
        attachments: list[dict] | None = None,
        event_id: str | None = None,
        mock_bb=None,
        mock_brain=None,
    ):
        body: dict = {"message": message, "service": "general"}
        if attachments is not None:
            body["attachments"] = attachments
        if event_id is not None:
            body["event_id"] = event_id
        return await _post_chat(body, mock_bb, mock_brain)


class TestChatRouteAttachments:
    """Layer 1: REST /chat/ attachment persistence, scrubbing, seed naming, and rejection."""

    @pytest.mark.asyncio
    async def test_post_chat_empty_message_with_attachments_creates_event_and_scrubs_secrets(self):
        """
        Given POST /chat/ with message="" and valid PNG + pod log containing a ghp_ secret and IPv4
        When creating a new event
        Then 200 is returned, pre-scrubbed attachments + image are persisted on initial turn,
             reason/display_text/title/namer seed use 'Attached: ...', and IPv4 is preserved.
        """
        png = _ChatRouteAttachmentDriver.png_attachment("shot.png")
        secret_token = "ghp_" + "a" * 36
        log_text = f"pod=10.128.0.5 token={secret_token} contact=ops@example.com"
        log_att = _ChatRouteAttachmentDriver.text_attachment("pod.log", log_text)

        mock_bb = AsyncMock()
        mock_bb.create_event = AsyncMock(return_value="evt-attnew01")
        mock_brain = MagicMock()

        with patch("src.routes.chat.spawn_event_namer_task") as mock_namer:
            resp = await _ChatRouteAttachmentDSL.post_chat(
                message="",
                attachments=[png, log_att],
                mock_bb=mock_bb,
                mock_brain=mock_brain,
            )

        assert resp.status_code == 200
        assert resp.json()["event_id"] == "evt-attnew01"
        assert resp.json()["status"] == "created"

        kwargs = mock_bb.create_event.await_args.kwargs
        expected_seed = "Attached: shot.png, pod.log"
        assert kwargs["reason"] == expected_seed
        assert kwargs["evidence"].display_text == expected_seed
        assert kwargs["title"] == expected_seed

        seeded_turn = kwargs["initial_turns"][0]
        assert seeded_turn.thoughts == ""
        assert seeded_turn.image == png["data_url"]
        assert seeded_turn.attachments is not None
        assert len(seeded_turn.attachments) == 2
        assert "10.128.0.5" in (seeded_turn.attachments[1].text_content or "")
        assert "ops@example.com" in (seeded_turn.attachments[1].text_content or "")
        assert secret_token not in (seeded_turn.attachments[1].text_content or "")

        mock_namer.assert_called_once()
        assert mock_namer.call_args.args[3] == expected_seed

    @pytest.mark.asyncio
    async def test_post_chat_reply_with_attachments_appends_scrubbed_turn_and_image(self):
        """
        Given an active event_id and POST /chat/ reply with message="" and PNG + secret-bearing log
        When appending the turn
        Then 200 status='appended' is returned with pre-scrubbed attachments and image on the turn.
        """
        event = _make_event_document("evt-attrep01")
        png = _ChatRouteAttachmentDriver.png_attachment("screen.png")
        secret_token = "ghp_" + "b" * 36
        log_att = _ChatRouteAttachmentDriver.text_attachment(
            "trace.log", f"node=10.128.0.9 auth={secret_token}"
        )

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.append_turn = AsyncMock(return_value=2)
        mock_brain = MagicMock()
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock(return_value=True)

        resp = await _ChatRouteAttachmentDSL.post_chat(
            message="",
            attachments=[png, log_att],
            event_id="evt-attrep01",
            mock_bb=mock_bb,
            mock_brain=mock_brain,
        )

        assert resp.status_code == 200
        assert resp.json()["status"] == "appended"
        appended_turn = mock_bb.append_turn.await_args.args[1]
        assert appended_turn.thoughts == ""
        assert appended_turn.image == png["data_url"]
        assert appended_turn.attachments is not None
        assert len(appended_turn.attachments) == 2
        assert "10.128.0.9" in (appended_turn.attachments[1].text_content or "")
        assert secret_token not in (appended_turn.attachments[1].text_content or "")

    @pytest.mark.asyncio
    async def test_post_chat_empty_message_without_attachments_returns_422(self):
        """
        Given POST /chat/ with whitespace-only message and no attachments
        When creating a new event
        Then 422 is returned before any Blackboard write.
        """
        mock_bb = AsyncMock()
        mock_bb.create_event = AsyncMock(return_value="evt-never01")

        resp = await _ChatRouteAttachmentDSL.post_chat(
            message="   ",
            attachments=None,
            mock_bb=mock_bb,
        )

        assert resp.status_code == 422
        mock_bb.create_event.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ["single_over_1_4mb", "combined_over_3_5mb"])
    async def test_post_chat_oversized_attachment_returns_413_before_redis_write(self, case):
        """
        Given an attachment exceeding the 1.4 MB single-image cap or 3.5 MB total cap
        When submitting to POST /chat/
        Then 413 is returned before create_event or append_turn is invoked.
        """
        if case == "single_over_1_4mb":
            atts = [_ChatRouteAttachmentDriver.png_attachment("huge.png", extra=b"A" * 1_100_000)]
            assert len(atts[0]["data_url"]) > 1_400_000
        else:
            # Three 1.3 MB data URLs (~975 KB raw each) -> ~3.9 MB > 3.5 MB total cap
            atts = [
                _ChatRouteAttachmentDriver.png_attachment(f"p{i}.png", extra=b"B" * 975_000)
                for i in range(3)
            ]
            assert sum(len(a["data_url"]) for a in atts) > 3_500_000

        mock_bb = AsyncMock()
        mock_bb.create_event = AsyncMock(return_value="evt-never413")
        mock_bb.append_turn = AsyncMock(return_value=1)

        resp = await _ChatRouteAttachmentDSL.post_chat(
            message="inspect",
            attachments=atts,
            mock_bb=mock_bb,
        )

        assert resp.status_code == 413
        mock_bb.create_event.assert_not_called()
        mock_bb.append_turn.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_kind", ["svg", "dotenv"])
    async def test_post_chat_unsafe_svg_or_env_returns_422_before_redis_write(self, bad_kind):
        """
        Given an SVG image or .env credential file
        When submitting to POST /chat/
        Then 422 is returned before create_event or append_turn is invoked.
        """
        if bad_kind == "svg":
            svg_url = _ChatRouteAttachmentDriver.data_url("image/svg+xml", b"<svg onload=alert(1)/>")
            bad = {
                "name": "vector.svg",
                "mime_type": "image/svg+xml",
                "kind": "image",
                "size_bytes": len(svg_url),
                "data_url": svg_url,
            }
        else:
            bad = _ChatRouteAttachmentDriver.text_attachment(".env", "API_KEY=supersecret123")

        mock_bb = AsyncMock()
        mock_bb.create_event = AsyncMock(return_value="evt-never422")
        mock_bb.append_turn = AsyncMock(return_value=1)

        resp = await _ChatRouteAttachmentDSL.post_chat(
            message="check this",
            attachments=[bad],
            mock_bb=mock_bb,
        )

        assert resp.status_code == 422
        mock_bb.create_event.assert_not_called()
        mock_bb.append_turn.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("count,expected_status", [
        (1, 200),  # 9MB existing + ~1MB data URI = ~10.18MB < 10.48MB limit
        (2, 413)   # 9MB existing + 2x ~1MB data URI = ~10.9MB > 10.48MB limit
    ])
    async def test_post_chat_event_budget_boundary(self, count, expected_status):
        """H2: HTTP 413 when existing + new attachments exceed 10MiB."""
        event = _make_event_document("evt-budget01")
        from src.models import ConversationTurn, TurnAttachment
        turn = ConversationTurn(
            turn=1, actor="user", action="message", thoughts="old",
            attachments=[TurnAttachment(name="a.txt", mime_type="text/plain", kind="text", size_bytes=9 * 1024 * 1024)]
        )
        event.conversation = [turn]

        # Use PNG attachments instead of text to avoid MAX_TEXT_BYTES limit
        atts = [
            _ChatRouteAttachmentDriver.png_attachment(f"n{i}.png", extra=b"A" * 350_000)
            for i in range(count)
        ]
        
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=event)
        mock_bb.append_turn = AsyncMock(return_value=2)
        mock_brain = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)

        resp = await _ChatRouteAttachmentDSL.post_chat(
            message="inspect",
            attachments=atts,
            event_id="evt-budget01",
            mock_bb=mock_bb,
            mock_brain=mock_brain,
        )

        assert resp.status_code == expected_status
        if expected_status == 413:
            mock_bb.append_turn.assert_not_called()
        else:
            mock_bb.append_turn.assert_called()

    @pytest.mark.asyncio
    async def test_post_chat_watch_max_retries_returns_503(self):
        from src.models import EventDocument, EventInput, EventEvidence, EventStatus
        mock_bb = AsyncMock()
        mock_bb.append_turn.side_effect = RuntimeError("WATCH_MAX_RETRIES exceeded in append_turn")
        mock_bb.get_event.return_value = EventDocument(
            id="evt-err", source="chat", service="test", status=EventStatus.ACTIVE,
            event=EventInput(reason="test", evidence=EventEvidence(display_text="test", logs=[]))
        )
        response = await _ChatRouteAttachmentDSL.post_chat(event_id="evt-err", message="msg", mock_bb=mock_bb)
        assert response.status_code == 503

    @pytest.mark.asyncio
    async def test_brain_append_and_broadcast_catches_exceptions(self):
        from src.agents.brain import Brain
        from src.utils.attachments import AttachmentValidationError
        from src.models import ConversationTurn
        from unittest.mock import AsyncMock
        import pytest
        
        bb = AsyncMock()
        broadcast = AsyncMock()
        brain = Brain(bb, broadcast=broadcast)
        bb.append_turn.side_effect = AttachmentValidationError("Event attachments exceed 10 MiB limit", status_code=413)
        turn = ConversationTurn(turn=1, actor="user", action="message", message="test")
        
        res1 = await brain._append_and_broadcast("evt-1", turn)
        assert res1 == 0
        broadcast.assert_not_awaited()
        
        bb.append_turn.side_effect = RuntimeError("WATCH_MAX_RETRIES exceeded in append_turn")
        with pytest.raises(RuntimeError):
            await brain._append_and_broadcast("evt-1", turn)
        broadcast.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_brain_append_and_broadcast_returns_zero_skips_broadcast_and_sidecar(self):
        from src.agents.brain import Brain
        from src.models import ConversationTurn
        from unittest.mock import AsyncMock, patch
        
        bb = AsyncMock()
        bb.append_turn.return_value = 0
        broadcast = AsyncMock()
        brain = Brain(bb, broadcast=broadcast)
        
        turn = ConversationTurn(turn=1, actor="user", action="message", message="test")
        
        with patch("src.dependencies.get_registry_and_bridge") as mock_get_registry:
            mock_registry = AsyncMock()
            mock_conn = AsyncMock()
            mock_conn.current_role = "coder"
            mock_conn.ws.send_json = AsyncMock()
            mock_registry.get_by_event = AsyncMock(return_value=mock_conn)
            mock_get_registry.return_value = (mock_registry, None)
            
            res = await brain._append_and_broadcast("evt-1", turn)
            
            assert res == 0
            broadcast.assert_not_awaited()
            mock_conn.ws.send_json.assert_not_awaited()


# =============================================================================
# VMER-2983 step-5 (T-5, T-6): closed-session follow-ups -- ownership-preserving,
# global-clamped, sanitized, unified `followup_from` (plan D-5).
# Layer 2/3 helpers live in tests/archive_dsl.py; SUT modules import lazily (RED == missing).
# =============================================================================
from tests.archive_dsl import assert_no_injection, make_closed_parent, principal, sut  # noqa: E402


def _seeded_text(create_kwargs: dict) -> str:
    return "\n".join((t.thoughts or "") + (t.result or "") for t in create_kwargs.get("initial_turns") or [])


class TestT5ClosedFollowupRestChat:
    """Layer 1: Given a closed investigation, When the user replies via REST /chat/, Then a linked follow-up is created."""

    @pytest.mark.asyncio
    async def test_t5_reply_to_closed_event_creates_followup_with_followup_from(self):
        parent = make_closed_parent("evt-closed01")
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=parent)
        mock_bb.create_event = AsyncMock(return_value="evt-follow01")
        mock_bb.append_turn = AsyncMock(return_value=1)
        mock_brain = MagicMock(resume_if_parked=AsyncMock(return_value=False))

        resp = await _post_chat({"message": "still broken?", "event_id": "evt-closed01"}, mock_bb, mock_brain)

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "followup_created"
        assert data["event_id"] == "evt-follow01"
        assert data.get("followup_from") == "evt-closed01"
        mock_bb.append_turn.assert_not_called()
        mock_bb.create_event.assert_awaited_once()
        kwargs = mock_bb.create_event.await_args.kwargs
        assert kwargs.get("followup_from") == "evt-closed01"
        assert kwargs.get("source") == "chat"
        seeded = _seeded_text(kwargs)
        assert "still broken?" in seeded
        assert_no_injection(seeded)

    @pytest.mark.asyncio
    async def test_t6_reply_to_other_owners_closed_event_is_rejected_without_followup(self):
        """Invariant guard: ownership gate runs BEFORE any follow-up is seeded."""
        parent = make_closed_parent("evt-closed02", owner="owner@example.com", scope="private")
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=parent)
        mock_bb.create_event = AsyncMock(return_value="evt-follow02")
        mock_bb.append_turn = AsyncMock(return_value=1)

        resp = await _post_chat({"message": "hijack", "event_id": "evt-closed02"}, mock_bb)

        assert resp.status_code == 403
        mock_bb.create_event.assert_not_called()
        mock_bb.append_turn.assert_not_called()


class TestT5FollowupStampResolution:
    """Layer 1: D-5 resolve_followup_stamp preserves private/team owner visibility, clamps global."""

    def test_t5_private_parent_owner_keeps_private_stamp(self):
        scope = sut("src.iam.authz_chat_scope")
        parent = make_closed_parent("evt-s1", owner="owner@example.com", scope="private")
        stamp = scope.resolve_followup_stamp(principal("owner@example.com"), parent)
        assert (stamp.workspace_scope, stamp.workspace_id, stamp.team_id) == ("private", "private:owner@example.com", None)
        assert stamp.created_by_email == "owner@example.com"

    def test_t5_team_parent_member_keeps_team_stamp(self):
        scope = sut("src.iam.authz_chat_scope")
        parent = make_closed_parent("evt-s2", owner="lead@example.com", scope="team", team_id="alpha")
        stamp = scope.resolve_followup_stamp(principal("mem@example.com", teams=(("alpha", "member"),)), parent)
        assert (stamp.workspace_scope, stamp.workspace_id, stamp.team_id) == ("team", "team:alpha", "alpha")
        assert stamp.created_by_email == "mem@example.com"

    def test_t5_global_parent_admin_is_clamped_to_private_admin(self):
        scope = sut("src.iam.authz_chat_scope")
        parent = make_closed_parent("evt-s3", scope="global", source="aligner")
        stamp = scope.resolve_followup_stamp(principal("pa@example.com", admin=True), parent)
        assert (stamp.workspace_scope, stamp.workspace_id) == ("private", "private:pa@example.com")
        assert stamp.created_by_email == "pa@example.com"

    def test_t5_global_parent_non_admin_is_forbidden(self):
        scope = sut("src.iam.authz_chat_scope")
        from src.iam.models import IAMForbiddenError
        parent = make_closed_parent("evt-s4", scope="global", source="aligner")
        with pytest.raises(IAMForbiddenError):
            scope.resolve_followup_stamp(principal("dev@example.com"), parent)

    def test_t6_other_owners_private_parent_is_forbidden(self):
        scope = sut("src.iam.authz_chat_scope")
        from src.iam.models import IAMForbiddenError
        parent = make_closed_parent("evt-s5", owner="owner@example.com", scope="private")
        with pytest.raises(IAMForbiddenError):
            scope.resolve_followup_stamp(principal("intruder@example.com"), parent)

    def test_t5_resolve_chat_stamp_clamps_admin_global_to_private(self):
        scope = sut("src.iam.authz_chat_scope")
        stamp = scope.resolve_chat_stamp(principal("pa@example.com", admin=True), "global", None)
        assert (stamp.workspace_scope, stamp.workspace_id) == ("private", "private:pa@example.com")
        team = scope.resolve_chat_stamp(principal("mem@example.com", teams=(("alpha", "member"),)), "team", "alpha")
        assert team.workspace_id == "team:alpha"


class TestT5FollowupContextSanitization:
    """Layer 1: parent evidence/turns seeded into follow-ups pass sanitize_untrusted_block + redact_pii."""

    def test_t5_build_followup_context_neutralizes_fences_call_tags_and_pii(self):
        ctx_mod = sut("src.utils.followup_context")
        out = ctx_mod.build_followup_context(make_closed_parent("evt-ctx01"))
        text = out if isinstance(out, str) else "\n".join(
            (getattr(t, "thoughts", "") or "") + (getattr(t, "result", "") or "") for t in out
        )
        assert "evt-ctx01" in text and "rollout" in text
        assert_no_injection(text)
