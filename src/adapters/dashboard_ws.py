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
# 11. [Pattern]: WS error envelope schema: {"type": "error", "kind": "auth_rejected"|"iam_unavailable"|"onboarding_required"|"rate_limited"|"invalid_payload"|"invalid_option"|"invalid_image"|"image_too_large"|"payload_too_large"|"stale_approval"|"not_waiting"|"sha_drift"|"sha_unresolvable"|"closed"|"archive_unavailable"|"error", "event_id": str, "message": str}.
# 12. [Pattern]: user_message on a CLOSED event never appends (D-5): after the mutate gate, _create_ws_followup seeds a
#     linked follow-up (followup_from, sanitized context) and replies {"type": "event_created", "followup_from": parent}.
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
    resolve_approval_identity, warm_approval_target_binding,
)
from ..iam import binding_resolver as _binding_resolver
from ..iam.authz_identity import has_stateless_admin, has_stateless_approver, resolve_principal_from_user
from ..iam.authz_onboarding import classify_onboarding, is_onboarding_enforced
from ..iam.authz_chat_scope import resolve_chat_stamp, resolve_followup_stamp
from ..iam.authz_tenancy import TEAM_SLUG_RE, can_mutate_tenant_item, can_view_tenant_item
from ..iam.models import IAMForbiddenError, PrincipalContext
from ..iam.runtime import get_iam_pool, is_iam_enabled
from .ws_tenancy import BoundedEventStampCache, WSClientSession, extract_event_id_from_frame, filter_ws_frame_for_client
from ..agents.event_namer import spawn_event_namer_task
from ..models import ConversationTurn, EventEvidence, EventStatus, TurnAttachment
from ..state.archive_cold_tier import lookup_event
from ..state.archive_models import ColdLookupStatus
from ..utils.attachments import (
    AttachmentValidationError,
    synthesize_attachment_seed_text,
    validate_image_attachment,
    validate_turn_attachments,
)
from ..utils.attachment_limits import enforce_event_attachment_budget
from ..utils.followup_creation import create_followup_event
from ..utils.prompt_sanitize import fallback_title
from ..utils.vcs_approval import check_approval_sha_drift, is_already_resolved_non_waiting, resolve_live_head_sha
from ..utils.vcs_target import build_approval_binding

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

def _cache_gen() -> tuple[int, int]:
    fn = getattr(_binding_resolver, "current_cache_gen", None) or getattr(_binding_resolver, "_current_gen", None)
    return fn() if callable(fn) else (0, 0)


def _split_bindings(bindings: dict[tuple[str, str], str]) -> tuple[dict[str, str], dict[str, str], dict[str, str], dict[str, str]]:
    return (
        {k: v for (rt, k), v in bindings.items() if rt == "argocd_app"},
        {k: v for (rt, k), v in bindings.items() if rt == "kargo_project"},
        {k: v for (rt, k), v in bindings.items() if rt == "service"},
        {k: v for (rt, k), v in bindings.items() if rt == "argocd_instance"},
    )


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
        self._stamp_cache, self._stamp_cache_warmed = BoundedEventStampCache(max_entries=2048), False
        self._sessions: dict[WebSocket, WSClientSession] = {}; self._session_meta: dict[WebSocket, dict[str, Any]] = {}
        self._hydrating_eids: set[str] = set(); self._refreshing_ws: set[WebSocket] = set()
        self._reverify_cooldowns: dict[WebSocket, float] = {}
        self._argocd_app_teams: dict[str, str] = {}; self._kargo_project_teams: dict[str, str] = {}; self._service_teams: dict[str, str] = {}; self._argocd_instance_teams: dict[str, str] = {}
        reg = getattr(blackboard, "register_stamp_listener", None)
        if callable(reg) and not inspect.iscoroutinefunction(reg): reg(self._stamp_cache.put_from_event)
    def _on_bg_task_done(self, task: asyncio.Task[Any]) -> None:
        self._bg_tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()) is not None: logger.warning("WS background task failed: %s", exc)
    def _spawn_bg(self, coro) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro); self._bg_tasks.add(task); task.add_done_callback(self._on_bg_task_done); return task
    async def stop(self) -> None:
        """Cancel any pending background WS tasks on shutdown."""
        tasks = list(self._bg_tasks)
        for t in tasks: t.cancel()
        if tasks: await asyncio.gather(*tasks, return_exceptions=True)
        self._bg_tasks.clear()
    @staticmethod
    async def _close_ws(ws: WebSocket, code: int = 4001) -> None:
        try: await ws.close(code=code)
        except Exception: pass
    @staticmethod
    async def _ws_err(ws: WebSocket, kind: str, event_id: str, message: str) -> None:
        await ws.send_json({"type": "error", "kind": kind, "event_id": event_id, "message": message})
    def _drop_ws_state(self, ws: WebSocket) -> None:
        for s in (self._clients, self._unonboarded_clients, self._refreshing_ws): s.discard(ws)
        for m in (self._degraded_clients, self._sessions, self._session_meta, self._reverify_cooldowns): m.pop(ws, None)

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

    @staticmethod
    def _parse_ws_scope(websocket: WebSocket) -> tuple[str | None, str | None]:
        q = getattr(websocket, "query_params", {}) or {}
        raw_scope = (q.get("scope") or "").strip().lower() or None
        scope = raw_scope if raw_scope in ("private", "team", "global") else None
        raw_team = (q.get("team_id") or "").strip() or None
        return scope, (raw_team if scope == "team" and raw_team else None)
    def _current_binding_maps(self) -> tuple[dict[str, str] | None, dict[str, str] | None, dict[str, str] | None, dict[str, str] | None]:
        snap = getattr(_binding_resolver, "_CACHE", None)
        if snap is not None: return _split_bindings(snap.bindings)
        get_cached = getattr(_binding_resolver, "get_cached_bindings", None)
        if callable(get_cached) and (cached := get_cached()): return _split_bindings(cached)
        if self._argocd_app_teams or self._kargo_project_teams or self._service_teams or self._argocd_instance_teams: return self._argocd_app_teams, self._kargo_project_teams, self._service_teams, self._argocd_instance_teams
        return None, None, None, None
    async def _refresh_kargo_bindings(self, session: WSClientSession | None = None) -> tuple[dict[str, str] | None, dict[str, str] | None]:
        if not (is_iam_enabled() and self._auth_enabled): return {}, {}
        snap = await _binding_resolver._load_snapshot()
        if snap is not None: self._argocd_app_teams, self._kargo_project_teams, self._service_teams, self._argocd_instance_teams = _split_bindings(snap.bindings)
        elif not (self._argocd_app_teams or self._kargo_project_teams or self._service_teams or self._argocd_instance_teams): return None, None
        kargo_teams, svc_teams = self._kargo_project_teams, self._service_teams
        if session is not None:
            p, is_pa = session.principal, getattr(session.principal, "is_platform_admin", False) is True
            session.bound_kargo_projects = frozenset(k for m in (kargo_teams, svc_teams) for k, slug in m.items() if is_pa or (hasattr(p, "has_team_role") and p.has_team_role(slug, "viewer")))
        return kargo_teams, svc_teams
    def _apply_verified_user(self, ws: WebSocket, live_user: Any) -> WSClientSession | None:
        session, meta = self._sessions.get(ws), self._session_meta.get(ws)
        if session is not None: session.principal, session.jwt_exp = live_user, getattr(live_user, "jwt_exp", session.jwt_exp)
        if meta is not None: meta["gen"], meta["resolved_at"] = _cache_gen(), time.monotonic()
        return session

    async def _warm_stamp_cache(self) -> None:
        if self._stamp_cache_warmed: return
        get_active, get_waiting, get_event = (getattr(self._blackboard, n, None) for n in ("get_active_events", "get_waiting_approval_events", "get_event"))
        if not callable(get_event) or (not callable(get_active) and not callable(get_waiting)):
            self._stamp_cache_warmed = True; return
        try:
            all_eids: list[str] = []
            for getter in (get_active, get_waiting):
                if callable(getter):
                    res = getter()
                    eids = await res if inspect.isawaitable(res) else res
                    if isinstance(eids, (list, tuple, set)): all_eids.extend(e for e in eids if isinstance(e, str) and e)
            for eid in dict.fromkeys(all_eids):
                if self._stamp_cache.get(eid) is None:
                    ev_res = get_event(eid)
                    if (ev := await ev_res if inspect.isawaitable(ev_res) else ev_res) is not None: self._stamp_cache.put_from_event(ev)
            self._stamp_cache_warmed = True
        except Exception as exc: logger.warning("WS stamp cache warm-up failed: %s", exc)

    async def _hydrate_stamp(self, eid: str) -> None:
        try:
            if callable(get_event := getattr(self._blackboard, "get_event", None)):
                res = get_event(eid)
                if (ev := await res if inspect.isawaitable(res) else res) is not None: self._stamp_cache.put_from_event(ev)
        except Exception as exc: logger.warning("WS stamp hydration failed for %s: %s", eid, exc)
        finally: self._hydrating_eids.discard(eid)

    async def _refresh_session(self, ws: WebSocket) -> None:
        meta = self._session_meta.get(ws)
        try:
            session = self._sessions.get(ws)
            if meta is None or session is None or ws not in self._clients or (raw_user := meta.get("raw_user")) is None: return
            live_user = await self._resolve_live_user(raw_user)
            if ws not in self._clients or ws not in self._sessions: return
            if _is_jwt_expired(live_user) or not getattr(live_user, "email", None): await self._close_ws(ws, 4001); self._drop_ws_state(ws); return
            if getattr(live_user, "iam_degraded", False) is not True: await self._refresh_kargo_bindings(self._apply_verified_user(ws, live_user))
        except Exception as exc: logger.warning("WS session refresh failed: %s", exc)
        finally:
            if meta is not None and ws in self._session_meta: meta["resolved_at"] = time.monotonic()
            self._refreshing_ws.discard(ws)

    async def __call__(self, message: dict) -> None:
        """BroadcastPort implementation -- fan out to all onboarded UI clients (zero I/O)."""
        if not self._clients: return
        if self._degraded_clients and getattr(get_iam_pool(), "is_healthy", False) is True:
            now, enforced = time.monotonic(), is_onboarding_enforced()
            due = {ws: u for ws, u in list(self._degraded_clients.items()) if now - self._reverify_cooldowns.get(ws, -999.0) >= 5.0}
            if due:
                for ws in due: self._reverify_cooldowns[ws] = now; self._degraded_clients.pop(ws, None)
                if enforced: self._unonboarded_clients.update(due.keys())
                self._spawn_bg(self._reverify_recovered_clients(due))
        iam_active, msg_type = bool(is_iam_enabled() and self._auth_enabled), message.get("type")
        is_bound_frame = msg_type in ("kargo_stages_update", "argocd_health_update")
        argocd_teams, kargo_teams, svc_teams, argocd_inst_teams = self._current_binding_maps() if (iam_active and is_bound_frame) else (None, None, None, None)
        if iam_active and not is_bound_frame:
            eid = extract_event_id_from_frame(message)
            if eid and not eid.startswith("nw-sweep-") and self._stamp_cache.get(eid) is None and eid not in self._hydrating_eids and len(self._hydrating_eids) < 64:
                self._hydrating_eids.add(eid); self._spawn_bg(self._hydrate_stamp(eid))
        default_json: str | None = None
        bound_json_cache: dict[tuple[Any, ...], str] = {}
        disconnected: set[WebSocket] = set()
        now_wall, now_mono, cur_gen = time.time(), time.monotonic(), (_cache_gen() if iam_active else (0, 0))
        for client in tuple(self._clients):
            session = self._sessions.get(client)
            if iam_active and session is not None and session.jwt_exp is not None and now_wall >= session.jwt_exp:
                disconnected.add(client); self._spawn_bg(self._close_ws(client, 4001)); continue
            if client in self._unonboarded_clients: continue
            if not iam_active:
                if default_json is None: default_json = json.dumps(message)
                payload_json = default_json
            else:
                if session is None: continue
                if (meta := self._session_meta.get(client)) is not None and client not in self._refreshing_ws and (cur_gen != meta["gen"] or (now_mono - meta["resolved_at"]) >= 60.0):
                    self._refreshing_ws.add(client); self._spawn_bg(self._refresh_session(client))
                if (filtered := filter_ws_frame_for_client(session, message, self._stamp_cache, iam_enabled=True, kargo_project_teams=kargo_teams, service_teams=svc_teams, argocd_app_teams=argocd_teams, argocd_instance_teams=argocd_inst_teams)) is None: continue
                if filtered is message:
                    if default_json is None: default_json = json.dumps(message)
                    payload_json = default_json
                else:
                    items = filtered.get("stages") if msg_type == "kargo_stages_update" else filtered.get("applications", ())
                    if (payload_json := bound_json_cache.get(cache_key := (msg_type, *(id(s) for s in (items or ()))))) is None:
                        payload_json = bound_json_cache[cache_key] = json.dumps(filtered)
            try: await client.send_text(payload_json)
            except Exception: disconnected.add(client)
        for dc in disconnected: self._drop_ws_state(dc)
    async def _reverify_recovered_clients(self, recovered: dict[WebSocket, Any]) -> None:
        """Re-verify degraded-connect WS clients after PG16 recovery and re-promote onboarded ones."""
        enforced = is_onboarding_enforced()
        for ws, u in recovered.items():
            if ws not in self._clients: continue
            if _is_jwt_expired(u): await self._close_ws(ws, 4001); self._drop_ws_state(ws); continue
            try: live_user = await self._resolve_live_user(u)
            except Exception as exc:
                logger.warning("WS degraded recovery re-verify failed: %s", exc)
                if ws in self._clients: self._degraded_clients[ws], self._reverify_cooldowns[ws] = u, time.monotonic()
                continue
            if ws not in self._clients: continue
            if _is_jwt_expired(live_user) or not getattr(live_user, "email", None): await self._close_ws(ws, 4001); self._drop_ws_state(ws); continue
            if getattr(live_user, "iam_degraded", False) is True: self._degraded_clients[ws], self._reverify_cooldowns[ws] = u, time.monotonic(); continue
            session, was_unonboarded = self._apply_verified_user(ws, live_user), (ws in self._unonboarded_clients)
            if not enforced or classify_onboarding(live_user, stateless_break_glass=False) == "allow":
                await self._refresh_kargo_bindings(session)
                if ws not in self._clients: continue
                self._unonboarded_clients.discard(ws)
                if enforced or was_unonboarded: await self._send_initial_kargo_state(ws)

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

        is_unonboarded = is_degraded_connect = False
        iam_active = bool(self._auth_enabled and is_iam_enabled())
        if iam_active:
            principal = live_user = await self._resolve_live_user(user)
            if is_onboarding_enforced():
                is_unonboarded = classify_onboarding(live_user, allow_degraded_read=True) != "allow"
                if not is_unonboarded and classify_onboarding(live_user, stateless_break_glass=False) != "allow": is_degraded_connect = True
            elif getattr(live_user, "iam_degraded", False) is True:
                is_degraded_connect = True
        else:
            bg = has_stateless_admin(user)
            principal = PrincipalContext.from_user(user, resolution="stateless", is_platform_admin=(not self._auth_enabled or bg), break_glass_eligible=bg)
        scope, team = self._parse_ws_scope(websocket)
        session = WSClientSession(websocket=websocket, principal=principal, active_scope=scope, active_team=team, jwt_exp=getattr(user, "jwt_exp", None))

        try:
            self._sessions[websocket] = session
            self._session_meta[websocket] = {"gen": _cache_gen(), "resolved_at": time.monotonic(), "raw_user": user}
            if iam_active: await self._warm_stamp_cache(); await self._refresh_kargo_bindings(session)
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
                elif msg_type == "set_scope":
                    await self._handle_set_scope(websocket, data, user)
                elif msg_type == "subscribe":
                    await self._handle_subscribe(websocket, data, user)

        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.error("WebSocket error: %s", e)
        finally:
            self._drop_ws_state(websocket)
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
            live_user = await (self._require_live_ws_email(ws, user, event_id=event_id, auth_msg=auth_msg) if require_email else self._resolve_live_user(user))
            if live_user is not None and ws in self._sessions: self._sessions[ws].principal = live_user
            return live_user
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
        if ws in self._sessions:
            self._sessions[ws].principal = live_user
        if classify_onboarding(live_user, stateless_break_glass=False) == "allow":
            self._degraded_clients.pop(ws, None)
        if ws in self._unonboarded_clients and classify_onboarding(live_user, stateless_break_glass=False) == "allow":
            await self._refresh_kargo_bindings(self._sessions.get(ws))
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
        stamp = None
        if self._auth_enabled and is_iam_enabled():
            if getattr(user, "iam_degraded", False) is True: await self._ws_err(ws, "iam_unavailable", "", "IAM service temporarily unavailable"); return
            session, raw_scope, raw_team = self._sessions.get(ws), data.get("scope"), data.get("team_id")
            explicit_scope = raw_scope.strip().lower() if isinstance(raw_scope, str) and raw_scope.strip() else None
            req_scope = explicit_scope or (session.active_scope if session else None)
            req_team = raw_team if isinstance(raw_team, str) and raw_team.strip() else (session.active_team if session else None)
            try: stamp = resolve_chat_stamp(user, req_scope, req_team)
            except IAMForbiddenError as exc: await self._ws_err(ws, "auth_rejected", "", str(exc)); return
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
        create_kwargs: dict[str, Any] = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id} if stamp is not None else {}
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
            created_by_email=(stamp.created_by_email or user.email) if stamp is not None else user.email,
            initial_turns=[user_turn],
            title=fallback,
            title_source="fallback",
            **create_kwargs,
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

    async def _create_ws_followup(self, ws: WebSocket, parent: Any, message: str, user, atts: list[TurnAttachment], image: str | None) -> None:
        """D-5: a reply to a CLOSED event seeds a linked follow-up (caller already passed the mutate gate)."""
        try:
            new_id, reason = await create_followup_event(
                blackboard=self._blackboard, parent=parent, message=message, user=user,
                iam_active=(self._auth_enabled and is_iam_enabled()),
                display_name=prompt_display_name(user), atts=atts, image=image,
                brain=self._brain, spawn_namer=spawn_event_namer_task,
                resolve_stamp=resolve_followup_stamp,
            )
        except IAMForbiddenError:
            logger.warning("[Audit] Denied WS follow-up: event_id=%s caller_email=%s", parent.id, user.email)
            await self._ws_err(ws, "auth_rejected", parent.id, "Not authorized to follow up on this event")
            return
        logger.info("[Audit] WS follow-up created: event_id=%s followup_from=%s caller_email=%s", new_id, parent.id, user.email)
        await ws.send_json({"type": "event_created", "event_id": new_id, "followup_from": parent.id, "service": parent.service, "reason": reason})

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
        if self._auth_enabled and is_iam_enabled():
            if getattr(user, "iam_degraded", False) is True: await self._ws_err(ws, "iam_unavailable", event_id, "IAM service temporarily unavailable"); return
            cached_stamp = self._stamp_cache.get(event_id)
            if cached_stamp is not None and not can_mutate_tenant_item(user, cached_stamp, min_team_role="member"):
                logger.warning("[Audit] Denied WS append (cached stamp): event_id=%s caller_email=%s workspace_id=%s", event_id, user.email, cached_stamp.workspace_id)
                await self._ws_err(ws, "auth_rejected", event_id, "Not authorized to post to this event"); return
        lookup = await lookup_event(self._blackboard, event_id)
        if lookup.status == ColdLookupStatus.UNAVAILABLE:  # M1: never orphan-create during PG outage
            await self._ws_err(ws, "archive_unavailable", event_id, "Event archive temporarily unavailable"); return
        event = lookup.event
        if not event:
            await self._ws_err(ws, "not_found", event_id, f"Event {event_id} not found"); return
        if self._auth_enabled and is_iam_enabled():
            if getattr(user, "iam_degraded", False) is True: await self._ws_err(ws, "iam_unavailable", event_id, "IAM service temporarily unavailable"); return
            allowed = can_mutate_tenant_item(user, event, min_team_role="member")
        else:
            allowed = can_append_message(event.created_by_email, user.email, auth_enabled=self._auth_enabled)
        if not allowed:
            logger.warning(
                "[Audit] Denied WS append: event_id=%s caller_email=%s owner_email=%s",
                event_id, user.email, event.created_by_email,
            )
            await ws.send_json({
                "type": "error", "kind": "auth_rejected",
                "event_id": event_id, "message": "Not authorized to post to this event",
            })
            return
        if event.status == EventStatus.CLOSED:
            await self._create_ws_followup(ws, event, message, user, scrubbed_atts, first_image); return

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
        lookup = await lookup_event(self._blackboard, event_id)
        if lookup.status == ColdLookupStatus.UNAVAILABLE:  # M1: never orphan-create during PG outage
            await self._ws_err(ws, "archive_unavailable", event_id, "Event archive temporarily unavailable"); return
        event = lookup.event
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
                if outcome.kind == "iam_unavailable":
                    kind = "iam_unavailable"
                elif outcome.kind in ("unauthenticated", "forbidden"):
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

        if self._auth_enabled:
            warm_ok = await warm_approval_target_binding(event)
            if not warm_ok and not (getattr(live_user, "is_platform_admin", False) or getattr(live_user, "break_glass_eligible", False)):
                await ws.send_json({
                    "type": "error",
                    "kind": "iam_unavailable",
                    "event_id": event_id,
                    "message": "IAM binding lookup unavailable",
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

        if is_already_resolved_non_waiting(event):
            await ws.send_json({
                "type": "error",
                "kind": "not_waiting",
                "event_id": event_id,
                "message": f"Event {event_id} is not waiting for approval",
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

        apv_cat = "git_merge" if mr_sha else None
        stamp_res = self._blackboard.stamp_event(
            event_id,
            _expected_requested_sha=fresh_req_sha,
            _require_no_pending=True,
            approved_by=clean_by,
            approved_mr_id=mr_id,
            approved_mr_sha=mr_sha,
            approval_requested_sha=None,
            approved_category=apv_cat,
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

        fresh_event.approved_category = apv_cat
        binding = build_approval_binding(fresh_event, live_sha=mr_sha, live_mr_id=mr_id)
        turn = ConversationTurn(
            turn=len(fresh_event.conversation) + 1,
            actor="user",
            action="approve",
            thoughts=thought_msg,
            user_name=clean_name,
            approved_by=clean_by,
            approved_mr_id=mr_id,
            approved_mr_sha=mr_sha,
            approval_binding=binding,
        )
        try:
            await self._blackboard.append_turn(event_id, turn)
        except RuntimeError as exc:
            logger.warning("WS approve append_turn failed on %s (stamp committed): %s", event_id, exc)
            self._brain.clear_waiting(event_id)
            await self._brain.resume_if_parked(event_id)
            self._brain.enqueue_for_processing(event_id)
            await ws.send_json({"type": "error", "kind": "error", "event_id": event_id, "message": "Approval recorded, but turn log hit a concurrent update; processing resumed."})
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

    async def _handle_set_scope(self, ws: WebSocket, data: dict, user=None) -> None:
        raw_scope, raw_team = (data.get("scope") or "").strip().lower() or None, (data.get("team_id") or "").strip() or None
        if raw_scope not in ("private", "team", "global"): await self._ws_err(ws, "invalid_payload", "", f"Invalid scope: {raw_scope}"); return
        if raw_scope == "team" and not raw_team: await self._ws_err(ws, "invalid_payload", "", "team_id required for team scope"); return
        live_user = user
        if self._auth_enabled and is_iam_enabled():
            if (live_user := await self._check_ws_onboarded(ws, user, require_email=True)) is None: return
            if getattr(live_user, "iam_degraded", False) is True: await self._ws_err(ws, "iam_unavailable", "", "IAM service temporarily unavailable"); return
            if raw_scope == "team":
                is_pa = getattr(live_user, "is_platform_admin", False) is True
                if not (raw_team and TEAM_SLUG_RE.fullmatch(raw_team) and (is_pa or (hasattr(live_user, "has_team_role") and live_user.has_team_role(raw_team, "viewer")))):
                    await self._ws_err(ws, "auth_rejected", "", f"Not authorized for team: {raw_team}"); return
        if (session := self._sessions.get(ws)) is not None:
            session.principal, session.active_scope, session.active_team = live_user, raw_scope, (raw_team if raw_scope == "team" else None)
            if raw_scope == "team" and self._auth_enabled and is_iam_enabled(): await self._refresh_kargo_bindings(session)

    async def _handle_subscribe(self, ws: WebSocket, data: dict, user=None) -> None:
        if not (event_id := data.get("event_id", "")): return
        live_user = user
        if self._auth_enabled and (live_user := await self._check_ws_onboarded(ws, user, event_id=event_id)) is None: return
        if not (event := await self._blackboard.get_event(event_id)): await self._ws_err(ws, "not_found", event_id, f"Event {event_id} not found"); return
        if self._auth_enabled and is_iam_enabled():
            if getattr(live_user, "iam_degraded", False) is True: await self._ws_err(ws, "iam_unavailable", event_id, "IAM service temporarily unavailable"); return
            if not can_view_tenant_item(live_user, event): await self._ws_err(ws, "auth_rejected", event_id, "Not authorized to view this event"); return
        await ws.send_json({"type": "subscribed", "event_id": event_id})

    async def _handle_create_kargo_event(self, ws: WebSocket, data: dict, user=None) -> None:
        live_user = user
        if self._auth_enabled and (live_user := await self._check_ws_onboarded(ws, user, require_email=True, auth_msg="Authentication required")) is None: return
        project, stage, directive = data.get("project", ""), data.get("stage", ""), data.get("directive", "")
        if not project or not stage: await ws.send_json({"type": "kargo_event_result", "status": "error", "detail": "Missing project or stage"}); return
        if self._auth_enabled and is_iam_enabled():
            if getattr(live_user, "iam_degraded", False) is True: await self._ws_err(ws, "iam_unavailable", "", "IAM service temporarily unavailable"); return
            auto_stamp = await _binding_resolver.resolve_automated_stamp([("kargo_project", project), ("service", f"{stage}@{project}")])
            if not can_mutate_tenant_item(live_user, auto_stamp, min_team_role="member"):
                await ws.send_json({"type": "kargo_event_result", "status": "forbidden", "detail": "Insufficient permissions for Kargo project"}); return
        try:
            kwargs: dict[str, Any] = {"directive": directive}
            if live_user is not None:
                try:
                    sig = inspect.signature(self._brain.create_kargo_event)
                    if "user" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()): kwargs["user"] = live_user
                except (TypeError, ValueError): pass
            await ws.send_json({"type": "kargo_event_result", **await self._brain.create_kargo_event(project, stage, **kwargs)})
        except Exception as e:
            logger.error("create_kargo_event WS handler error: %s", e)
            await ws.send_json({"type": "kargo_event_result", "status": "error", "detail": str(e)})

    async def _send_initial_kargo_state(self, ws: WebSocket) -> None:
        """Send current Kargo failed stages snapshot on new WS connection."""
        stages = self._kargo_observer.get_failed_stages() if self._kargo_observer else []
        frame: dict[str, Any] = {"type": "kargo_stages_update", "stages": stages}
        if is_iam_enabled() and self._auth_enabled and (session := self._sessions.get(ws)) is not None:
            kargo_teams, svc_teams = await self._refresh_kargo_bindings(session)
            filtered = filter_ws_frame_for_client(session, frame, self._stamp_cache, iam_enabled=True, kargo_project_teams=kargo_teams, service_teams=svc_teams)
            if filtered is not None: frame = filtered
        try: await ws.send_json(frame)
        except Exception as e: logger.error("Failed to send initial kargo state: %s", e)
