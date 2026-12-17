# BlackBoard/src/routes/chat.py
# @ai-rules:
# 1. [Pattern]: Append-to-existing-event ownership check uses auth.can_append_message
#    (pure boolean predicate). Owned events require exact email match. Unowned/automated
#    events (created_by_email=None) allow any authenticated caller when auth is enabled,
#    or anyone when auth is disabled (dev/local).
# 2. [Pattern]: Brain-notification failures around the append-to-existing
#    path are caught broadly (Exception, not just RuntimeError) and logged
#    as non-fatal -- same fire-and-forget convention as queue.py's
#    persist_report/archive_event. The turn is already durably persisted by
#    append_turn before this block runs, so letting a transient error (e.g.
#    Redis WatchError/ConnectionError from resume_if_parked) escape to the
#    outer except-Exception-500 would make a REST-fallback client retry and
#    append a second duplicate turn (no idempotency key exists here).
# 3. [Pattern]: Structured [Audit] logs emitted at call site, not inside auth.py.
# 4. [Pattern]: Replies to a CLOSED event never append (D-5): after the same mutate gate, a linked
#    follow-up is created (followup_from, sanitized seed context via utils.followup_context, stamp via
#    iam.authz_chat_scope.resolve_followup_stamp -- non-admin follow-up of a global parent -> 403).
# 5. [Gotcha]: event_id lookup is tri-state (state.archive_cold_tier.lookup_event): cold-archive
#    UNAVAILABLE -> 503 archive_unavailable and NO new event (never orphan a reply during an outage).
"""
Chat endpoint - creates events for Brain processing.

The chat endpoint now creates events in the conversation queue.
The Brain processes them asynchronously via the event loop.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import auth
from ..auth import (
    can_append_message, get_user_from_request,
    prompt_display_name,
)
from ..agents.event_namer import spawn_event_namer_task
from ..dependencies import get_blackboard, get_brain
from ..iam.authz_identity import has_stateless_admin, resolve_principal_from_user
from ..iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from ..iam.authz_chat_scope import resolve_chat_stamp, resolve_followup_stamp
from ..iam.authz_tenancy import can_mutate_tenant_item
from ..iam.authz_tenant_deps import extract_requested_scope
from ..iam.models import IAMForbiddenError
from ..iam.runtime import is_iam_enabled
from ..models import ConversationTurn, EventEvidence, EventStatus, TurnAttachment
from ..state.archive_cold_tier import lookup_event
from ..state.archive_models import ColdLookupStatus
from ..state.blackboard import BlackboardState
from ..utils.attachment_limits import enforce_event_attachment_budget
from ..utils.attachments import (
    AttachmentValidationError,
    synthesize_attachment_seed_text,
    validate_turn_attachments,
)
from ..utils.followup_context import build_followup_turns
from ..utils.prompt_sanitize import fallback_title

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatEventRequest(BaseModel):
    """Request to create a chat event, or reply to an existing one."""
    message: str = Field("", description="User message or request")
    service: str = Field("general", description="Target service (or 'general')")
    event_id: str | None = Field(
        None, max_length=64,
        description="If set, append to this event instead of creating a new one",
    )
    image: str | None = Field(None, description="Optional legacy base64 image data URI")
    attachments: list[TurnAttachment] | None = Field(
        None, description="Optional multimodal/text turn attachments"
    )


class ChatEventResponse(BaseModel):
    """Response with event ID for tracking."""
    event_id: str
    status: str = "created"
    followup_from: str | None = None


async def _create_followup(blackboard, parent, request: ChatEventRequest, user, iam_active: bool, atts, image) -> ChatEventResponse:
    """Seed a linked follow-up of a CLOSED parent (caller already passed the mutate gate)."""
    stamp = None
    if iam_active:
        try: stamp = resolve_followup_stamp(user, parent)
        except IAMForbiddenError as exc:
            logger.warning("[Audit] Denied chat follow-up: event_id=%s caller_email=%s", parent.id, getattr(user, "email", None))
            raise HTTPException(status_code=403, detail="Not authorized to follow up on this event") from exc
    text = request.message if request.message.strip() else (synthesize_attachment_seed_text(atts) or "Attached: image")
    user_turn = ConversationTurn(
        turn=2, actor="user", action="message", thoughts=request.message,
        image=image, attachments=atts or None, user_name=prompt_display_name(user),
    )
    tenant_kw = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id} if stamp is not None else {}
    new_id = await blackboard.create_event(
        source="chat",
        service=parent.service,
        reason=f"Follow-up on {parent.id}: {text[:200]}",
        evidence=EventEvidence(
            display_text=f"Follow-up on [{parent.id}]: {text}", source_type="chat",
            triggered_by=prompt_display_name(user) or "dashboard", domain="disorder", severity="info",
        ),
        created_by_email=(stamp.created_by_email if stamp is not None else None) or user.email,
        initial_turns=build_followup_turns(parent, user_turn),
        followup_from=parent.id,
        title=fallback_title(text),
        title_source="fallback",
        **tenant_kw,
    )
    try:
        spawn_event_namer_task(blackboard, await get_brain(), new_id, text, "chat")
    except Exception as e:
        logger.warning("Failed to spawn event namer task for %s: %s", new_id, e)
    logger.info("[Audit] Chat follow-up created: event_id=%s followup_from=%s caller_email=%s", new_id, parent.id, user.email)
    return ChatEventResponse(event_id=new_id, status="followup_created", followup_from=parent.id)


@router.post("/", response_model=ChatEventResponse)
async def create_chat_event(
    request: ChatEventRequest,
    http_request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
) -> ChatEventResponse:
    """
    Create a new event from a user chat message, or -- when ``event_id`` is
    provided and still active -- append the message to that event instead.

    This mirrors the WebSocket ``user_message`` handler so the REST fallback
    (used when the dashboard's WebSocket is disconnected) does not silently
    spawn a duplicate event for a message meant to reply to the one the user
    already has open.

    The Brain will process this event asynchronously.
    Poll GET /queue/{event_id} to track conversation progress.
    """
    user = get_user_from_request(http_request)
    auth_enabled = auth.is_auth_enabled()
    iam_active = auth_enabled and is_iam_enabled()
    try:
        try:
            scrubbed_atts, first_image = validate_turn_attachments(
                request.attachments, legacy_image=request.image
            )
        except AttachmentValidationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc))
        if not request.message.strip() and not scrubbed_atts and not first_image:
            raise HTTPException(status_code=422, detail="Message or attachment required")

        if request.event_id:
            lookup = await lookup_event(blackboard, request.event_id)
            if lookup.status == ColdLookupStatus.UNAVAILABLE:
                logger.warning("Chat event_id %r: archive unavailable; refusing", request.event_id)
                raise HTTPException(status_code=503, detail="archive_unavailable")
            existing = lookup.event
            if existing:
                if iam_active:
                    if not user.email:
                        logger.warning("[Audit] Denied chat append: event_id=%s caller_email=%s owner_email=%s", request.event_id, user.email, existing.created_by_email)
                        raise HTTPException(status_code=403, detail="Not authorized to post to this event")
                    principal = await resolve_principal_from_user(user)
                    if getattr(principal, "iam_degraded", False) and not has_stateless_admin(user): raise HTTPException(status_code=503, detail="iam_unavailable")
                    if is_onboarding_enforced(): assert_onboarded(principal)
                    if not can_mutate_tenant_item(principal, existing, min_team_role="member"):
                        logger.warning("[Audit] Denied chat append: event_id=%s caller_email=%s owner_email=%s", request.event_id, principal.email, existing.created_by_email)
                        raise HTTPException(status_code=403, detail="Not authorized to post to this event")
                    user = principal
                else:
                    if not can_append_message(existing.created_by_email, user.email, auth_enabled=auth_enabled):
                        logger.warning("[Audit] Denied chat append: event_id=%s caller_email=%s owner_email=%s", request.event_id, user.email, existing.created_by_email)
                        raise HTTPException(status_code=403, detail="Not authorized to post to this event")
                    if auth_enabled and not user.email: raise HTTPException(status_code=401, detail="Authentication required")
                if existing.status == EventStatus.CLOSED:
                    return await _create_followup(blackboard, existing, request, user, iam_active, scrubbed_atts, first_image)

                try:
                    enforce_event_attachment_budget(existing.conversation, scrubbed_atts, legacy_image=first_image)
                except AttachmentValidationError as exc:
                    raise HTTPException(status_code=exc.status_code, detail=str(exc))
                logger.info(
                    "[Audit] Allowed chat append: event_id=%s caller_email=%s owner_email=%s",
                    request.event_id, user.email, existing.created_by_email,
                )
                turn = ConversationTurn(
                    turn=len(existing.conversation) + 1,
                    actor="user",
                    action="message",
                    thoughts=request.message,
                    image=first_image,
                    attachments=scrubbed_atts or None,
                    user_name=prompt_display_name(user),
                )
                try:
                    await blackboard.append_turn(request.event_id, turn)
                except AttachmentValidationError as exc:
                    raise HTTPException(status_code=exc.status_code, detail=str(exc))
                except RuntimeError as exc:
                    raise HTTPException(status_code=503, detail="Concurrent update conflict; please retry.") from exc
                try:
                    brain = await get_brain()
                    brain.clear_waiting(request.event_id)
                    await brain.resume_if_parked(request.event_id)
                    brain.enqueue_for_processing(request.event_id)
                except Exception as e:
                    logger.warning(
                        "Brain notification failed for %s (non-fatal): %s",
                        request.event_id, e,
                    )
                logger.info("Chat message appended to existing event: %s", request.event_id)
                return ChatEventResponse(event_id=request.event_id, status="appended")
            logger.warning(
                "Chat event_id %s not found; creating a new event instead", request.event_id
            )

        if auth_enabled and not user.email:
            raise HTTPException(status_code=401, detail="Authentication required")
        stamp = None
        if iam_active:
            user = await resolve_principal_from_user(user)
            if getattr(user, "iam_degraded", False): raise HTTPException(status_code=503, detail="iam_unavailable")
            if is_onboarding_enforced(): assert_onboarded(user)
            req_scope, req_team = extract_requested_scope(http_request)
            try: stamp = resolve_chat_stamp(user, req_scope, req_team)
            except IAMForbiddenError as exc: raise HTTPException(status_code=403, detail=str(exc)) from exc

        display_label = (
            user.label.split("@")[0]
            if getattr(user, "label", None) and user.label != "anonymous"
            else "dashboard"
        )
        # Seed the first user turn WITH the event so the Brain can never pop a blank
        # chat event (evt-996e33ec). Mirrors the WS create path.
        user_turn = ConversationTurn(
            turn=1,
            actor="user",
            action="message",
            thoughts=request.message,
            image=first_image,
            attachments=scrubbed_atts or None,
            user_name=prompt_display_name(user),
        )
        seed_text = (
            request.message
            if request.message.strip()
            else (synthesize_attachment_seed_text(scrubbed_atts) or "Attached: image")
        )
        fallback = fallback_title(seed_text)
        create_kwargs = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id} if stamp is not None else {}
        event_id = await blackboard.create_event(
            source="chat",
            service=request.service,
            reason=seed_text,
            evidence=EventEvidence(
                display_text=seed_text,
                source_type="chat",
                triggered_by=prompt_display_name(user) or display_label,
                domain="disorder",
                severity="info",
            ),
            created_by_email=(stamp.created_by_email or user.email) if stamp is not None else user.email,
            initial_turns=[user_turn],
            title=fallback,
            title_source="fallback",
            **create_kwargs,
        )
        try:
            brain = await get_brain()
            spawn_event_namer_task(blackboard, brain, event_id, seed_text, "chat")
        except Exception as e:
            logger.warning("Failed to spawn event namer task for %s: %s", event_id, e)
        logger.info(f"Chat event created: {event_id} for service {request.service}")
        return ChatEventResponse(event_id=event_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create chat event: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create event: {e}")
