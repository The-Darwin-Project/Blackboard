# BlackBoard/src/adapters/dashboard_ws.py
# @ai-rules:
# 1. [Pattern]: Implements BroadcastPort via __call__ -- Brain calls await adapter(message).
# 2. [Constraint]: JWT auth uses auth.get_user_from_websocket (pure crypto, no network).
# 3. [Pattern]: connected_clients set managed here. broadcast fans out, removes disconnected.
# 4. [Constraint]: Brain and Blackboard injected via constructor. No app.state access.
# 5. [Pattern]: KargoObserver injected post-init via set_kargo_observer(). Null-guarded for KARGO_OBSERVER_ENABLED=false.
# 6. [Pattern]: Initial kargo_stages_update sent on every new WS connection. create_kargo_event delegates to Brain.
# 7. [Pattern]: _handle_chat passes user.email as created_by_email for multi-tenant event ownership, and seeds the first user turn via create_event(initial_turns=...) -- never a follow-up append_turn (evt-996e33ec).
# 8. [Pattern]: ArgoCDObserver injected post-init via set_argocd_observer(), same shape as Kargo. No UI
#    consumer sends argocd_health_update yet (v1 dead wire) -- no _send_initial_argocd_state needed.
# 9. [Pattern]: websocket_handler accepts() FIRST, then validates auth and closes with 4001 if rejected.
#    ASGI close() before accept() is treated as a rejected handshake -> browser gets HTTP 403 / code 1006, never 4001.
# 10. [Pattern]: _handle_user_message uses auth.can_append_message for ownership checks. Structured [Audit]
#     logs emitted at call site, not inside auth.py.
# 11. [Pattern]: WS error envelope schema: {"type": "error", "kind": "auth_rejected"|"iam_unavailable"|"onboarding_required"|"rate_limited"|"invalid_payload"|"invalid_option"|"invalid_image"|"image_too_large"|"stale_approval"|"not_waiting"|"sha_drift"|"sha_unresolvable"|"closed"|"error", "event_id": str, "message": str}.
"""Dashboard WebSocket adapter -- manages UI client connections and broadcast."""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time
from typing import TYPE_CHECKING, Any

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from ..auth import (
    can_append_message, can_approve_event, get_user_from_websocket, prompt_display_name,
    resolve_approval_identity,
)
from ..iam.authz_identity import has_stateless_admin, has_stateless_approver, resolve_principal_from_user
from ..iam.authz_onboarding import classify_onboarding, is_onboarding_enforced
from ..iam.models import PrincipalContext
from ..iam.runtime import get_iam_pool, is_iam_enabled
from ..agents.event_namer import spawn_event_namer_task
from ..models import ConversationTurn, EventEvidence, TurnAttachment
from ..utils.attachments import (
    AttachmentValidationError,
    synthesize_attachment_seed_text,
    validate_image_attachment,
    validate_turn_attachments,
)
from ..utils.attachment_limits import enforce_event_attachment_budget
from ..utils.prompt_sanitize import fallback_title
from ..utils.vcs_approval import check_approval_sha_drift, resolve_live_head_sha

if TYPE_CHECKING:
    from ..agents.brain import Brain
    from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)

def _is_jwt_expired(user) -> bool:
    if user is None:
        return False
    jwt_exp = getattr(user, "jwt_exp", None)
    return isinstance(jwt_exp, (int, float)) and not isinstance(jwt_exp, bool) and time.time() >= float(jwt_exp)


def _expired_principal(user) -> PrincipalContext:
    return PrincipalContext(
        user_id="anonymous",
        display_name=None,
        email=None,
        source=getattr(user, "source", "dashboard"),
        roles=[],
        jwt_exp=getattr(user, "jwt_exp", None),
        resolution="stateless",
        is_platform_admin=False,
    )


def _strip_expired_roles(user):
    if _is_jwt_expired(user):
        return _expired_principal(user)
    return user


def _parse_ws_attachments(raw_atts: Any, image: str | None) -> tuple[list[TurnAttachment], str | None]:
    if raw_atts is not None and not isinstance(raw_atts, list):
        raise AttachmentValidationError("attachments must be a list", status_code=422)
    parsed_atts = [TurnAttachment.model_validate(item) for item in (raw_atts or [])]
    return validate_turn_attachments(parsed_atts, legacy_image=image)


class DashboardWSAdapter:
    """Dashboard WebSocket adapter.

    Manages UI client connections, handles incoming messages (chat, user_message,
    approve, emergency_stop), and implements BroadcastPort for outgoing messages.
    """

    def __init__(self, brain: Brain, blackboard: BlackboardState, auth_enabled: bool) -> None:
        self._brain = brain
        self._blackboard = blackboard
        self._auth_enabled = auth_enabled
        self._clients: set[WebSocket] = set()
        self._unonboarded_clients: set[WebSocket] = set()
        self._degraded_clients: dict[WebSocket, Any] = {}
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._kargo_observer = None
        self._argocd_observer = None
        self._iam_resolver = None

    def set_iam_resolver(self, resolver) -> None:
        """Inject async IAM principal resolver post-init."""
        self._iam_resolver = resolver

    async def _resolve_live_user(self, user):
        """Re-resolve principal for live WS mutations; degrades safely without dropping socket."""
        if not self._auth_enabled:
            return user
        if _is_jwt_expired(user):
            logger.warning("WS JWT expired during session; rejecting privileged action")
            return _expired_principal(user)
        if self._iam_resolver is None:
            if is_iam_enabled():
                try:
                    return await resolve_principal_from_user(user)
                except Exception as exc:
                    logger.warning("WS IAM re-resolution degraded: %s", exc)
                    return PrincipalContext.from_user(
                        user, resolution="degraded", iam_degraded=True, break_glass_eligible=has_stateless_admin(user),
                    )
            return user
        try:
            return await self._iam_resolver(user)
        except Exception as exc:
            logger.warning("WS IAM re-resolution degraded: %s", exc)
            return PrincipalContext.from_user(
                user, resolution="degraded", iam_degraded=True, break_glass_eligible=has_stateless_admin(user),
            )

    def set_kargo_observer(self, observer) -> None:
        """Inject KargoObserver after initialization (observer starts after adapter)."""
        self._kargo_observer = observer

    def set_argocd_observer(self, observer) -> None:
        """Inject ArgoCDObserver after initialization (observer starts after adapter)."""
        self._argocd_observer = observer

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def __call__(self, message: dict) -> None:
        """BroadcastPort implementation -- fan out to all onboarded UI clients (zero I/O)."""
        if not self._clients:
            return
        if self._degraded_clients and is_onboarding_enforced() and getattr(get_iam_pool(), "is_healthy", False) is True:
            recovered = dict(self._degraded_clients)
            self._degraded_clients.clear()
            self._unonboarded_clients.update(recovered.keys())
            task = asyncio.create_task(self._reverify_recovered_clients(recovered))
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
        data = json.dumps(message)
        disconnected: set[WebSocket] = set()
        for client in tuple(self._clients):
            if client in self._unonboarded_clients:
                continue
            try:
                await client.send_text(data)
            except Exception:
                disconnected.add(client)
        self._clients.difference_update(disconnected)
        self._unonboarded_clients.difference_update(disconnected)
        for dc in disconnected:
            self._degraded_clients.pop(dc, None)

    async def _reverify_recovered_clients(self, recovered: dict[WebSocket, Any]) -> None:
        """Re-verify degraded-connect WS clients after PG16 recovery and re-promote onboarded ones."""
        for ws, u in recovered.items():
            if ws not in self._clients or ws not in self._unonboarded_clients:
                continue
            try:
                live_user = await self._resolve_live_user(u)
            except Exception as exc:
                logger.warning("WS degraded recovery re-verify failed: %s", exc)
                continue
            if classify_onboarding(live_user, stateless_break_glass=False) == "allow":
                self._unonboarded_clients.discard(ws)

    async def websocket_handler(self, websocket: WebSocket) -> None:
        """Handle a single Dashboard WebSocket lifecycle.

        Accept the connection FIRST so that close(4001) transmits a real
        WS Close Frame -- ASGI close() before accept() is treated as a
        rejected handshake (browser gets HTTP 403 / code 1006, never 4001).
        """
        await websocket.accept()

        try:
            user = get_user_from_websocket(websocket)
        except Exception as e:
            logger.error("WebSocket user extraction failed: %s", e)
            await websocket.close(code=1011)
            return

        if self._auth_enabled and user.user_id == "anonymous":
            logger.warning("[Audit] WS auth rejected: anonymous user")
            try:
                await websocket.close(code=4001)
            except (WebSocketDisconnect, RuntimeError):
                pass
            return

        is_unonboarded = False
        is_degraded_connect = False
        if is_onboarding_enforced():
            live_user = await self._resolve_live_user(user)
            is_unonboarded = classify_onboarding(live_user, allow_degraded_read=True) != "allow"
            if not is_unonboarded and classify_onboarding(live_user, stateless_break_glass=False) != "allow":
                is_degraded_connect = True

        try:
            if is_unonboarded:
                self._unonboarded_clients.add(websocket)
            elif is_degraded_connect:
                self._degraded_clients[websocket] = user
            self._clients.add(websocket)
            logger.info("UI WebSocket connected (%d clients) user=%s", len(self._clients), user.label)

            if not is_unonboarded:
                await self._send_initial_kargo_state(websocket)

            while True:
                data = await websocket.receive_json()
                msg_type = data.get("type")

                if msg_type == "chat":
                    await self._handle_chat(websocket, data, user)
                elif msg_type == "user_message":
                    await self._handle_user_message(websocket, data, user)
                elif msg_type == "approve":
                    await self._handle_approve(websocket, data, user)
                elif msg_type == "approval_decision":
                    await self._handle_approval_decision(websocket, data, user)
                elif msg_type == "emergency_stop":
                    await self._handle_emergency_stop(websocket, user)
                elif msg_type == "create_kargo_event":
                    await self._handle_create_kargo_event(websocket, data, user)

        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.error("WebSocket error: %s", e)
        finally:
            self._clients.discard(websocket)
            self._unonboarded_clients.discard(websocket)
            self._degraded_clients.pop(websocket, None)
            logger.info("UI WebSocket disconnected (%d clients)", len(self._clients))

    async def _check_ws_onboarded(
        self,
        ws: WebSocket,
        user,
        *,
        event_id: str = "",
        stateless_break_glass: bool = False,
        require_email: bool = False,
        auth_msg: str = "Authentication expired or unavailable",
    ):
        """Resolve live WS user once, enforce email/onboarding gate, and promote socket when allowed."""
        if not self._auth_enabled:
            return user
        if not is_onboarding_enforced():
            if require_email:
                return await self._require_live_ws_email(ws, user, event_id=event_id, auth_msg=auth_msg)
            return await self._resolve_live_user(user)
        live_user = await self._resolve_live_user(user)
        outcome = classify_onboarding(live_user, stateless_break_glass=stateless_break_glass)
        if outcome != "allow":
            if outcome == "onboarding_required":
                self._unonboarded_clients.add(ws)
                self._degraded_clients.pop(ws, None)
            kind = "auth_rejected" if outcome == "unauthenticated" else outcome
            msg = (
                "Onboarding required"
                if outcome == "onboarding_required"
                else ("IAM service temporarily unavailable" if outcome == "iam_unavailable" else auth_msg)
            )
            await ws.send_json({"type": "error", "kind": kind, "event_id": event_id, "message": msg})
            return None
        if classify_onboarding(live_user, stateless_break_glass=False) == "allow":
            self._degraded_clients.pop(ws, None)
        if ws in self._unonboarded_clients and classify_onboarding(live_user, stateless_break_glass=False) == "allow":
            self._unonboarded_clients.discard(ws)
            await self._send_initial_kargo_state(ws)
        return live_user

    async def _require_live_ws_email(
        self, ws: WebSocket, user, *, event_id: str = "", auth_msg: str = "Authentication expired or unavailable",
    ):
        """Verify live WS caller still holds a valid, unexpired email; send structured error and return None if not."""
        if not self._auth_enabled:
            return user
        live_user = await self._resolve_live_user(user)
        if not getattr(live_user, "email", None):
            kind = "iam_unavailable" if getattr(live_user, "iam_degraded", False) is True else "auth_rejected"
            await ws.send_json({"type": "error", "kind": kind, "event_id": event_id, "message": auth_msg})
            return None
        return live_user

    async def _handle_chat(self, ws: WebSocket, data: dict, user) -> None:
        if self._auth_enabled:
            user = await self._check_ws_onboarded(ws, user, require_email=True)
            if user is None:
                return
        raw_msg = data.get("message")
        message = raw_msg if isinstance(raw_msg, str) else str(raw_msg or "")
        service = data.get("service", "general")
        display_label = (
            user.label.split("@")[0]
            if getattr(user, "label", None) and user.label != "anonymous"
            else user.source
        )
        raw_atts = data.get("attachments")
        image = data.get("image")
        if image is not None and not isinstance(image, str):
            await ws.send_json({"type": "error", "kind": "invalid_payload", "event_id": "", "message": "image must be a string"})
            return
        if raw_atts is not None and not isinstance(raw_atts, list):
            await ws.send_json({"type": "error", "kind": "invalid_payload", "event_id": "", "message": "attachments must be a list"})
            return
        scrubbed_atts: list[TurnAttachment] = []
        first_image: str | None = None
        image_rejected = False
        legacy_err_msg = "Image too large (max 1MB). Image was not attached."
        if not raw_atts and message.strip() and (raw_atts is None or isinstance(raw_atts, list)):
            err = validate_image_attachment(image) if image else None
            if err:
                image_rejected = True
                if err != "image_too_large":
                    legacy_err_msg = err
            else:
                first_image = image or None
        else:
            try:
                scrubbed_atts, first_image = _parse_ws_attachments(raw_atts, image)
            except (AttachmentValidationError, ValidationError) as exc:
                await ws.send_json({
                    "type": "error", "kind": "invalid_payload",
                    "event_id": "", "message": str(exc),
                })
                return
            if not message.strip() and not scrubbed_atts and not first_image:
                await ws.send_json({
                    "type": "error", "kind": "invalid_payload",
                    "event_id": "", "message": "Message or attachment required",
                })
                return

        try:
            enforce_event_attachment_budget([], scrubbed_atts, legacy_image=first_image)
        except AttachmentValidationError as exc:
            await ws.send_json({
                "type": "error", "kind": "payload_too_large",
                "event_id": "", "message": str(exc),
            })
            return

        seed_text = (
            message
            if message.strip()
            else (synthesize_attachment_seed_text(scrubbed_atts) or "Attached: image")
        )
        # Seed the first user turn WITH the event (create_event persists it before LPUSH)
        # so the Brain can never pop a blank chat event (evt-996e33ec).
        user_turn = ConversationTurn(
            turn=1,
            actor="user",
            action="message",
            thoughts=message,
            image=first_image,
            attachments=scrubbed_atts or None,
            user_name=prompt_display_name(user),
        )
        fallback = fallback_title(seed_text)
        event_id = await self._blackboard.create_event(
            source="chat",
            service=service,
            reason=seed_text,
            evidence=EventEvidence(
                display_text=seed_text,
                source_type="chat",
                triggered_by=prompt_display_name(user) or display_label,
                domain="disorder",
                severity="info",
            ),
            created_by_email=user.email,
            initial_turns=[user_turn],
            title=fallback,
            title_source="fallback",
        )
        try:
            spawn_event_namer_task(self._blackboard, self._brain, event_id, seed_text, "chat")
        except Exception as e:
            logger.warning("Failed to spawn event namer task for %s: %s", event_id, e)
        if image_rejected:
            await ws.send_json({
                "type": "error", "kind": "invalid_payload",
                "event_id": event_id, "message": legacy_err_msg,
            })
        await ws.send_json({
            "type": "event_created",
            "event_id": event_id,
            "service": service,
            "reason": seed_text,
        })
        logger.info("WS chat event created: %s", event_id)

    async def _handle_user_message(self, ws: WebSocket, data: dict, user) -> None:
        event_id = data.get("event_id", "")
        if self._auth_enabled:
            user = await self._check_ws_onboarded(ws, user, event_id=event_id, require_email=True)
            if user is None:
                return
        raw_msg = data.get("message", "")
        message = raw_msg if isinstance(raw_msg, str) else str(raw_msg or "")
        raw_atts = data.get("attachments")
        image = data.get("image")
        if image is not None and not isinstance(image, str):
            await ws.send_json({"type": "error", "kind": "invalid_payload", "event_id": event_id, "message": "image must be a string"})
            return
        if raw_atts is not None and not isinstance(raw_atts, list):
            await ws.send_json({"type": "error", "kind": "invalid_payload", "event_id": event_id, "message": "attachments must be a list"})
            return
        scrubbed_atts: list[TurnAttachment] = []
        first_image: str | None = None
        if raw_atts is not None and raw_atts != []:
            try:
                scrubbed_atts, first_image = _parse_ws_attachments(raw_atts, image)
            except (AttachmentValidationError, ValidationError) as exc:
                await ws.send_json({
                    "type": "error", "kind": "invalid_payload",
                    "event_id": event_id, "message": str(exc),
                })
                return
        elif image:
            err = validate_image_attachment(image)
            if err:
                await ws.send_json({
                    "type": "error", "kind": "invalid_payload",
                    "event_id": event_id,
                    "message": "Image too large (max 1MB). Image was not attached." if err == "image_too_large" else err,
                })
                image = None
            else:
                first_image = image
        if not event_id or (not message.strip() and not scrubbed_atts and not first_image):
            return
        event = await self._blackboard.get_event(event_id)
        if not event:
            await ws.send_json({
                "type": "error", "kind": "not_found",
                "event_id": event_id, "message": f"Event {event_id} not found",
            })
            return
        if not can_append_message(event.created_by_email, user.email, auth_enabled=self._auth_enabled):
            logger.warning(
                "[Audit] Denied WS append: event_id=%s caller_email=%s owner_email=%s",
                event_id, user.email, event.created_by_email,
            )
            await ws.send_json({
                "type": "error", "kind": "auth_rejected",
                "event_id": event_id, "message": "Not authorized to post to this event",
            })
            return
        
        try:
            enforce_event_attachment_budget(event.conversation, scrubbed_atts, legacy_image=first_image)
        except AttachmentValidationError as exc:
            await ws.send_json({
                "type": "error", "kind": "payload_too_large",
                "event_id": event_id, "message": str(exc),
            })
            return
        
        logger.info(
            "[Audit] Allowed WS append: event_id=%s caller_email=%s owner_email=%s",
            event_id, user.email, event.created_by_email,
        )
        turn = ConversationTurn(
            turn=len(event.conversation) + 1,
            actor="user",
            action="message",
            thoughts=message,
            image=first_image,
            attachments=scrubbed_atts or None,
            user_name=prompt_display_name(user),
        )
        try:
            await self._blackboard.append_turn(event_id, turn)
        except AttachmentValidationError as exc:
            await ws.send_json({"type": "error", "kind": "payload_too_large", "event_id": event_id, "message": str(exc)})
            return
        except RuntimeError as exc:
            logger.warning("WS user_message append_turn failed on %s: %s", event_id, exc)
            await ws.send_json({"type": "error", "kind": "error", "event_id": event_id, "message": "Concurrent update conflict; please retry."})
            return
        self._brain.clear_waiting(event_id)
        await self._brain.resume_if_parked(event_id)
        self._brain.enqueue_for_processing(event_id)
        await ws.send_json({
            "type": "turn",
            "event_id": event_id,
            "turn": turn.model_dump(),
        })
        logger.info("WS user message added to event: %s", event_id)

    async def _handle_approve(self, ws: WebSocket, data: dict, user) -> None:
        event_id = data.get("event_id", "")
        if not event_id:
            return
        live_user = await self._check_ws_onboarded(
            ws, user, event_id=event_id, stateless_break_glass=has_stateless_approver(user),
        )
        if live_user is None:
            return
        event = await self._blackboard.get_event(event_id)
        if not event:
            return

        raw_expected = data.get("expected_sha")
        expected_sha = raw_expected if isinstance(raw_expected, str) else None
        if getattr(event, "pending_approval", None) is not None:
            from ..routes.approval_decision import execute_approval_decision
            from ..routes.approval_decision_helpers import DecisionRequest

            outcome = await execute_approval_decision(
                blackboard=self._blackboard,
                brain=self._brain,
                event_id=event_id,
                user=live_user,
                auth_enabled=self._auth_enabled,
                req=DecisionRequest(expected_sha=expected_sha),
                legacy_mode="approve",
                source="dashboard",
                head_sha_resolver=resolve_live_head_sha,
            )
            if outcome.kind != "ok":
                if outcome.kind in ("unauthenticated", "forbidden"):
                    kind = "iam_unavailable" if getattr(live_user, "iam_degraded", False) is True else "auth_rejected"
                elif outcome.kind == "auth_rejected" and getattr(live_user, "iam_degraded", False) is True:
                    kind = "iam_unavailable"
                else:
                    kind = outcome.kind
                payload: dict = {
                    "type": "error",
                    "kind": kind,
                    "event_id": event_id,
                    "message": outcome.message,
                }
                if outcome.expected_sha is not None:
                    payload["approval_requested_sha"] = outcome.expected_sha
                if outcome.actual_sha is not None:
                    payload["live_sha"] = outcome.actual_sha
                await ws.send_json(payload)
                return
            if (ws not in self._clients or ws in self._unonboarded_clients) and outcome.turn is not None:
                await ws.send_json({
                    "type": "turn",
                    "event_id": event_id,
                    "turn": outcome.turn.model_dump(),
                })
            return

        if not can_approve_event(live_user, event, auth_enabled=self._auth_enabled):
            err_kind = "iam_unavailable" if getattr(live_user, "iam_degraded", False) is True else "auth_rejected"
            logger.warning(
                "WS approval rejected for event %s by user %s (roles=%s, kind=%s)",
                event_id, getattr(live_user, "email", live_user.label), getattr(live_user, "roles", []), err_kind,
            )
            await ws.send_json({
                "type": "error",
                "kind": err_kind,
                "event_id": event_id,
                "message": "IAM service temporarily unavailable" if err_kind == "iam_unavailable" else "Forbidden: User not authorized to approve this event",
            })
            return

        try:
            mr_id, mr_sha = await resolve_live_head_sha(event)
        except Exception as exc:
            logger.warning("WS _handle_approve: resolve_live_head_sha failed for %s (%s)", event_id, type(exc).__name__)
            mr_id, mr_sha = None, None
        fresh_event = await self._blackboard.get_event(event_id)
        if not fresh_event:
            return
        raw_expected = data.get("expected_sha")
        expected_sha = raw_expected if isinstance(raw_expected, str) else None
        drift = check_approval_sha_drift(fresh_event, mr_sha, expected_sha=expected_sha)
        if not drift.allowed:
            await ws.send_json({
                "type": "error",
                "kind": drift.code,
                "event_id": event_id,
                "approval_requested_sha": drift.approval_requested_sha,
                "live_sha": drift.live_sha,
                "message": drift.detail,
            })
            return

        clean_by, clean_name = resolve_approval_identity(
            getattr(live_user, "email", None), getattr(live_user, "label", None)
        )
        raw_fresh_req = getattr(fresh_event, "approval_requested_sha", None)
        fresh_req_sha = raw_fresh_req if isinstance(raw_fresh_req, str) else None

        stamp_res = self._blackboard.stamp_event(
            event_id,
            _expected_requested_sha=fresh_req_sha,
            approved_by=clean_by,
            approved_mr_id=mr_id,
            approved_mr_sha=mr_sha,
            approval_requested_sha=None,
        )
        stamped = await stamp_res if inspect.isawaitable(stamp_res) else stamp_res
        if stamped is False:
            await ws.send_json({
                "type": "error",
                "kind": "closed",
                "event_id": event_id,
                "approval_requested_sha": fresh_req_sha,
                "live_sha": mr_sha,
                "message": "Event state changed concurrently; please refresh and retry.",
            })
            return

        thought_msg = "User approved the plan."
        if mr_id and mr_sha:
            thought_msg = f"User approved plan for MR/PR !{mr_id} at HEAD {mr_sha[:8]}."

        turn = ConversationTurn(
            turn=len(fresh_event.conversation) + 1,
            actor="user",
            action="approve",
            thoughts=thought_msg,
            user_name=clean_name,
            approved_by=clean_by,
            approved_mr_id=mr_id,
            approved_mr_sha=mr_sha,
        )
        try:
            await self._blackboard.append_turn(event_id, turn)
        except AttachmentValidationError as exc:
            await ws.send_json({"type": "error", "kind": "payload_too_large", "event_id": event_id, "message": str(exc)})
            return
        except RuntimeError as exc:
            logger.warning("WS user_message append_turn failed on %s: %s", event_id, exc)
            await ws.send_json({"type": "error", "kind": "error", "event_id": event_id, "message": "Concurrent update conflict; please retry."})
            return
        self._brain.clear_waiting(event_id)
        await self._brain.resume_if_parked(event_id)
        self._brain.enqueue_for_processing(event_id)
        await ws.send_json({
            "type": "turn",
            "event_id": event_id,
            "turn": turn.model_dump(),
        })
        logger.info("WS approval for event: %s by %s (mr_id=%s, sha=%s)", event_id, live_user.label, mr_id, mr_sha)

    async def _handle_approval_decision(self, ws: WebSocket, data: dict, user) -> None:
        event_id = data.get("event_id", "")
        if not event_id:
            return
        from pydantic import ValidationError
        from ..routes.approval_decision import execute_approval_decision
        from ..routes.approval_decision_helpers import DecisionRequest

        try:
            live_user = await self._check_ws_onboarded(
                ws, user, event_id=event_id, stateless_break_glass=has_stateless_approver(user),
            )
            if live_user is None:
                return
            req = DecisionRequest(
                approval_id=data.get("approval_id"),
                option_id=str(data.get("option_id") or ""),
                message=data.get("message"),
                write_in_text=data.get("write_in_text"),
                image=data.get("image"),
                reject_reason=data.get("reject_reason"),
                expected_sha=data.get("expected_sha"),
            )
            outcome = await execute_approval_decision(
                blackboard=self._blackboard,
                brain=self._brain,
                event_id=event_id,
                user=live_user,
                auth_enabled=self._auth_enabled,
                req=req,
                source="dashboard",
                head_sha_resolver=None,
            )
            if outcome.kind != "ok":
                kind = outcome.kind
                if kind in ("unauthenticated", "forbidden", "auth_rejected"):
                    kind = "iam_unavailable" if getattr(live_user, "iam_degraded", False) is True else "auth_rejected"
                payload = {
                    "type": "error",
                    "kind": kind,
                    "event_id": event_id,
                    "message": outcome.message,
                }
                if outcome.expected_sha is not None:
                    payload["approval_requested_sha"] = outcome.expected_sha
                if outcome.actual_sha is not None:
                    payload["live_sha"] = outcome.actual_sha
                if kind == "sha_drift":
                    if req.option_id:
                        payload["option_id"] = req.option_id
                    if req.approval_id:
                        payload["approval_id"] = req.approval_id
                await ws.send_json(payload)
                return
            if (ws not in self._clients or ws in self._unonboarded_clients) and outcome.turn is not None:
                await ws.send_json({
                    "type": "turn",
                    "event_id": event_id,
                    "turn": outcome.turn.model_dump(),
                })
        except ValidationError as exc:
            logger.warning("WS approval_decision validation error on %s: %s", event_id, exc)
            await ws.send_json({
                "type": "error",
                "kind": "invalid_option",
                "event_id": event_id,
                "message": "Invalid approval decision payload",
            })
        except Exception as exc:
            logger.exception("WS approval_decision failed on %s: %s", event_id, exc)
            await ws.send_json({
                "type": "error",
                "kind": "internal_error",
                "event_id": event_id,
                "message": "Internal error processing approval decision",
            })

    async def _handle_emergency_stop(self, ws: WebSocket, user=None) -> None:
        if self._auth_enabled:
            if _is_jwt_expired(user):
                logger.warning("WS JWT expired during session; rejecting emergency_stop")
                await ws.send_json({
                    "type": "error",
                    "kind": "auth_rejected",
                    "event_id": "",
                    "message": "Forbidden: Admin privileges required for emergency stop",
                })
                return
            if not has_stateless_admin(user):
                live_user = await self._resolve_live_user(user)
                if getattr(live_user, "is_platform_admin", False) is not True and not has_stateless_admin(live_user):
                    kind = "iam_unavailable" if getattr(live_user, "iam_degraded", False) is True else "auth_rejected"
                    await ws.send_json({
                        "type": "error",
                        "kind": kind,
                        "event_id": "",
                        "message": "IAM service temporarily unavailable" if kind == "iam_unavailable" else "Forbidden: Admin privileges required for emergency stop",
                    })
                    return
        cancelled = await self._brain.emergency_stop()
        await ws.send_json({
            "type": "emergency_stop_ack",
            "cancelled": cancelled,
        })
        logger.critical("WS emergency stop: %d tasks cancelled", cancelled)

    async def _handle_create_kargo_event(self, ws: WebSocket, data: dict, user=None) -> None:
        if self._auth_enabled and await self._check_ws_onboarded(ws, user, require_email=True, auth_msg="Authentication required") is None:
            return
        project = data.get("project", "")
        stage = data.get("stage", "")
        directive = data.get("directive", "")
        if not project or not stage:
            await ws.send_json({"type": "kargo_event_result", "status": "error", "detail": "Missing project or stage"})
            return
        try:
            result = await self._brain.create_kargo_event(project, stage, directive=directive)
            await ws.send_json({"type": "kargo_event_result", **result})
        except Exception as e:
            logger.error("create_kargo_event WS handler error: %s", e)
            await ws.send_json({"type": "kargo_event_result", "status": "error", "detail": str(e)})

    async def _send_initial_kargo_state(self, ws: WebSocket) -> None:
        """Send current Kargo failed stages snapshot on new WS connection."""
        stages = self._kargo_observer.get_failed_stages() if self._kargo_observer else []
        try:
            await ws.send_json({"type": "kargo_stages_update", "stages": stages})
        except Exception as e:
            logger.error("Failed to send initial kargo state: %s", e)
