# BlackBoard/src/agents/agent_ws_handler.py
# @ai-rules:
# 1. [Pattern]: Register on connect, unregister on disconnect. Heartbeat ping every 30s;
#    close after 3 consecutive unanswered pings (missed-ping counter, not elapsed wall time).
# 2. [Pattern]: All sidecar messages routed to TaskBridge.put(task_id, msg). Bridge delivers to dispatch coroutine.
# 3. [Constraint]: Must be registered before entering message loop. 10s timeout on register message.
# 4. [Constraint]: This file handles transport only. No LLM logic, no dispatch decisions.
# 5. [Pattern]: Ephemeral agents registering for a closed/missing event are terminated immediately (orphan cleanup).
# 6. [Pattern]: wake_register validates bound event, role, open event, and fail-closed session tenant binding BEFORE
#    sending wake_ack, creating queue, and spawning on_wake. Rejects with wake_rejected on mismatch or RedisError.
"""WebSocket handler for agent sidecar connections (reversed WS direction)."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from contextlib import AsyncExitStack, asynccontextmanager
import hashlib
import inspect
import logging
import re
import time
from typing import Any, Callable, TYPE_CHECKING
import weakref

from fastapi import WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from ..iam.authz_tenancy import infer_tenant_stamp
from ..iam.ports_task_token import TaskTokenClaims, TaskTokenPort
from ..iam.runtime import get_task_token_mode, get_task_token_port, is_tenancy_enforced
from .agent_registry import AgentRegistry
from .agent_session_store import AgentSessionStore
from .dispatch import _dispatch_timeout_s
from .task_bridge import TaskBridge
from .tenant_tail import event_session_tenant_kwargs

if TYPE_CHECKING:
    from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)

_ROUTED_TYPES = frozenset({
    "progress", "result", "error", "busy", "partial_result", "huddle_message",
    "agent_teammate_message", "token_usage",
})
_ALLOWED_PROVIDERS = frozenset({"vertex_gemini", "vertex_claude", "enmaas"})

# 3 consecutive unanswered pings (~90s at the 30s interval). A single delayed
# pong must not trip the watchdog; counting missed ping cycles (not elapsed
# wall time) keeps the close on the 30s grid regardless of RTT.
_PONG_MISS_THRESHOLD = 3

_POD_NAME_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_AGENT_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_WAKE_TASK_ID_RE = re.compile(r"^wake-[A-Za-z0-9_-]{1,64}$")
_RECONNECT_RENEW_INTERVAL_S = 300.0
_RECONNECT_GRACE_TTL_S = 60
_TRANSIENT_STORE_ERRORS = (RedisError, TimeoutError, OSError)
_SUPERSEDED_RECONNECT_DIGESTS: OrderedDict[str, float] = OrderedDict()


def _mark_superseded_reconnect(token: str | None, ttl_s: int) -> None:
    if not isinstance(token, str) or not token or ttl_s <= 0:
        return
    dig = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.monotonic()
    _SUPERSEDED_RECONNECT_DIGESTS.pop(dig, None)
    _SUPERSEDED_RECONNECT_DIGESTS[dig] = now + ttl_s
    while len(_SUPERSEDED_RECONNECT_DIGESTS) > 4096:
        _SUPERSEDED_RECONNECT_DIGESTS.popitem(last=False)


def _is_superseded_reconnect(token: str) -> bool:
    dig = hashlib.sha256(token.encode("utf-8")).hexdigest()
    exp = _SUPERSEDED_RECONNECT_DIGESTS.get(dig)
    if exp is None:
        return False
    if exp < time.monotonic():
        _SUPERSEDED_RECONNECT_DIGESTS.pop(dig, None)
        return False
    return True


_REG_LOCKS: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop,
    weakref.WeakValueDictionary[tuple[str, ...], asyncio.Lock],
] = weakref.WeakKeyDictionary()


def _get_reg_lock(key: tuple[str, ...]) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    bucket = _REG_LOCKS.get(loop)
    if bucket is None:
        bucket = weakref.WeakValueDictionary()
        _REG_LOCKS[loop] = bucket
    lock = bucket.get(key)
    if lock is None:
        lock = asyncio.Lock()
        bucket[key] = lock
    return lock


@asynccontextmanager
async def _acquire_reg_locks(*keys: tuple[str, ...]):
    ordered = sorted(set(keys))
    async with AsyncExitStack() as stack:
        for key in ordered:
            await stack.enter_async_context(_get_reg_lock(key))
        yield


async def _revoke_reconnect(
    port: TaskTokenPort,
    agent_id: str,
    event_id: str,
    *,
    role: str | None = None,
    exclude_token: str | None = None,
    grace_ttl_s: int = 0,
) -> None:
    try:
        if grace_ttl_s > 0:
            await port.revoke_reconnect(
                agent_id, event_id, role=role, exclude_token=exclude_token, grace_ttl_s=grace_ttl_s,  # type: ignore[call-arg]
            )
        elif exclude_token is not None:
            await port.revoke_reconnect(agent_id, event_id, role=role, exclude_token=exclude_token)
        else:
            await port.revoke_reconnect(agent_id, event_id, role=role)
    except TypeError:
        try:
            if exclude_token is not None:
                await port.revoke_reconnect(agent_id, event_id, role=role)
                return
            if agent_id:
                await port.revoke_reconnect(agent_id, event_id)
        except TypeError:
            try:
                if agent_id:
                    await port.revoke_reconnect(agent_id, event_id)
            except Exception as exc:
                logger.warning(
                    "Failed to revoke reconnect for agent=%s event=%s (%s)",
                    agent_id, event_id, type(exc).__name__,
                )
        except Exception as exc:
            logger.warning(
                "Failed to revoke reconnect for agent=%s event=%s (%s)",
                agent_id, event_id, type(exc).__name__,
            )
    except Exception as exc:
        logger.warning(
            "Failed to revoke reconnect for agent=%s event=%s (%s)",
            agent_id, event_id, type(exc).__name__,
        )


async def _heartbeat(
    ws: WebSocket,
    last_pong: list[float],
    missed_pings: list[int],
    agent_id: str,
    interval: int = 30,
) -> None:
    """Send ping every *interval* seconds. Runs as a background task.

    Closes after _PONG_MISS_THRESHOLD consecutive pings with no intervening
    pong. missed_pings is incremented after each successful ping and reset
    to 0 by the pong handler. last_pong is monotonic time of the last pong
    (or connect) -- used only to log elapsed time, not to decide close.
    """
    while True:
        await asyncio.sleep(interval)
        try:
            await ws.send_json({"type": "ping"})
        except Exception:
            logger.warning(
                "Heartbeat ping failed for agent %s; closing socket", agent_id,
            )
            try:
                await ws.close(code=1001, reason="Heartbeat ping failed")
            except Exception:
                pass
            break
        missed_pings[0] += 1
        if missed_pings[0] >= _PONG_MISS_THRESHOLD:
            elapsed = time.monotonic() - last_pong[0]
            logger.warning(
                "Pong deadline exceeded for agent %s: %.1fs since last pong "
                "(%d missed ping cycles)",
                agent_id, elapsed, missed_pings[0],
            )
            try:
                await ws.close(code=1001, reason="Pong deadline exceeded")
            except Exception:
                pass
            break


async def _get_by_id_internal(
    registry: AgentRegistry,
    agent_id: str,
    *,
    include_poisoned: bool = True,
    include_pending: bool = True,
) -> Any:
    get_by_id_fn = getattr(registry, "get_by_id", None)
    if not inspect.iscoroutinefunction(get_by_id_fn):
        return None
    try:
        return await get_by_id_fn(agent_id, include_poisoned=include_poisoned, include_pending=include_pending)
    except TypeError:
        return await get_by_id_fn(agent_id, include_poisoned=include_poisoned)


async def _is_conn_or_pod_poisoned(registry: AgentRegistry, conn: Any) -> bool:
    if conn is None:
        return False
    if getattr(conn, "poisoned", False):
        return True
    bound_eid = getattr(conn, "bound_event_id", None)
    pod_name = getattr(conn, "pod_name", None)
    if bound_eid and pod_name:
        is_pod_fn = getattr(registry, "is_pod_poisoned", None)
        if inspect.iscoroutinefunction(is_pod_fn):
            return bool(await is_pod_fn(bound_eid, pod_name))
    return False


async def _close_quietly(ws: WebSocket, code: int, reason: str) -> None:
    try:
        await ws.close(code=code, reason=reason)
    except Exception:
        pass


async def _validate_register_credentials(
    websocket: WebSocket,
    raw: dict[str, Any],
    candidate_id: str,
    event_id: str | None,
    token_port: TaskTokenPort | None,
    mode: str,
) -> tuple[bool, str | None, str, str]:
    """Validate reg_nonce (non-destructively when supported) or reconnect_token before register."""
    raw_role = raw.get("role")
    claimed_role = raw_role if isinstance(raw_role, str) else ""
    fallback_role = raw_role if isinstance(raw_role, str) else "unknown"
    if token_port is None:
        if mode == "enforce":
            logger.warning("WS register rejected in enforce mode: token_port unavailable for agent=%s", candidate_id)
            await _close_quietly(websocket, 1013, "Credential store unavailable")
            return False, None, "", "none"
        if mode == "audit" and not raw.get("reg_nonce") and not raw.get("reconnect_token"):
            from ..iam.d8_task_token import record_task_token_missing
            record_task_token_missing("ws_register")
        return True, event_id, fallback_role, "none"

    reg_nonce = raw.get("reg_nonce")
    reconnect_token = raw.get("reconnect_token")
    if (reg_nonce is not None and not isinstance(reg_nonce, str)) or (
        reconnect_token is not None and not isinstance(reconnect_token, str)
    ):
        await _close_quietly(websocket, 4003, "Invalid registration credential format")
        return False, None, "", "none"

    if reg_nonce:
        verify_nonce_fn = getattr(token_port, "verify_reg_nonce", None)
        use_verify = callable(verify_nonce_fn) and inspect.iscoroutinefunction(verify_nonce_fn)
        try:
            checked = await (verify_nonce_fn(reg_nonce) if use_verify else token_port.consume_reg_nonce(reg_nonce))
        except _TRANSIENT_STORE_ERRORS as exc:
            logger.warning("WS register nonce check transient error for %s (%s)", candidate_id, type(exc).__name__)
            await _close_quietly(websocket, 1013, "Credential store temporarily unavailable")
            return False, None, "", "none"
        if checked is None:
            logger.warning("WS register rejected (invalid/reused/expired nonce) for agent=%s", candidate_id)
            await _close_quietly(websocket, 4003, "Invalid registration nonce")
            return False, None, "", "none"
        nonce_eid, nonce_role = checked
        if (event_id and nonce_eid != event_id) or nonce_role != claimed_role:
            logger.warning("WS register nonce binding mismatch for agent=%s", candidate_id)
            await _close_quietly(websocket, 4003, "Registration nonce mismatch")
            return False, None, "", "none"
        return True, nonce_eid, nonce_role, ("nonce_pending" if use_verify else "nonce_consumed")

    if reconnect_token:
        try:
            verified = await token_port.verify_reconnect(reconnect_token)
        except _TRANSIENT_STORE_ERRORS as exc:
            logger.warning("WS register reconnect check transient error for %s (%s)", candidate_id, type(exc).__name__)
            await _close_quietly(websocket, 1013, "Credential store temporarily unavailable")
            return False, None, "", "none"
        if verified is None:
            logger.warning("WS register rejected (invalid/expired reconnect_token) for agent=%s", candidate_id)
            await _close_quietly(websocket, 4003, "Invalid reconnect token")
            return False, None, "", "none"
        rec_aid, rec_eid, rec_role = verified
        if rec_aid != candidate_id or (event_id is not None and rec_eid != event_id) or rec_role != claimed_role:
            logger.warning("WS register reconnect_token mismatch for agent=%s", candidate_id)
            await _close_quietly(websocket, 4003, "Reconnect token mismatch")
            return False, None, "", "none"
        return True, rec_eid, rec_role, "reconnect"

    if mode == "enforce":
        logger.warning("WS register missing credential in enforce mode for agent=%s", candidate_id)
        await _close_quietly(websocket, 4003, "Registration credential required")
        return False, None, "", "none"
    if mode == "audit":
        logger.warning("WS register missing credential in audit mode for agent=%s; allowing fallback", candidate_id)
        from ..iam.d8_task_token import record_task_token_missing
        record_task_token_missing("ws_register")
        if callable(getattr(token_port, "record_missing_token", None)):
            try:
                await token_port.record_missing_token("ws_register")
            except Exception:
                pass
    return True, event_id, fallback_role, "none"


async def _restore_reg_nonce_quietly(
    port: TaskTokenPort | None,
    raw_nonce: str | None,
    event_id: str,
    role: str,
    agent_id: str,
) -> None:
    if port is None or not isinstance(raw_nonce, str) or not raw_nonce:
        return
    restore_fn = getattr(port, "restore_reg_nonce", None)
    if callable(restore_fn):
        try:
            await restore_fn(raw_nonce, event_id, role)
        except _TRANSIENT_STORE_ERRORS as exc:
            logger.warning("Failed to restore reg_nonce for %s (%s)", agent_id, type(exc).__name__)


async def _abort_pending_registration(
    websocket: WebSocket,
    registry: AgentRegistry,
    token_port: TaskTokenPort | None,
    agent_id: str,
    event_id: str,
    role: str,
    *,
    raw_nonce: str | None = None,
    revoke_new_rec: bool = False,
    exclude_token: str | None = None,
    close_code: int | None = None,
    close_reason: str = "",
) -> None:
    await registry.unregister(agent_id, ws=websocket)
    if revoke_new_rec and token_port is not None:
        await _revoke_reconnect(token_port, agent_id, event_id, role=role, exclude_token=exclude_token)
    await _restore_reg_nonce_quietly(token_port, raw_nonce, event_id, role, agent_id)
    if close_code is not None:
        await _close_quietly(websocket, close_code, close_reason)


async def _complete_registration(
    websocket: WebSocket,
    registry: AgentRegistry,
    eff_token_port: TaskTokenPort | None,
    raw: dict[str, Any],
    agent_id: str,
    event_id: str | None,
    reg_role: str,
    auth_kind: str,
    mode: str,
    evicted: list[tuple[str, str]],
    reg_lock_keys: list[tuple[str, ...]],
) -> bool:
    raw_nonce = raw.get("reg_nonce")
    nonce_str = raw_nonce if isinstance(raw_nonce, str) and raw_nonce else None
    async with _acquire_reg_locks(*reg_lock_keys):
        if inspect.iscoroutinefunction(getattr(registry, "get_by_id", None)):
            conn = await _get_by_id_internal(registry, agent_id, include_poisoned=True, include_pending=True)
            if not conn or conn.ws is not websocket:
                logger.info("Registration superseded for agent %s before ack; aborting without revoking newcomer", agent_id)
                return False

        nonce_consumed_ok = auth_kind == "nonce_consumed"
        ack_payload: dict[str, Any] = {"type": "register_ack", "agent_id": agent_id}
        new_rec: str | None = None
        if eff_token_port is not None:
            try:
                new_rec = await eff_token_port.mint_reconnect(agent_id, event_id or "", reg_role)
                ack_payload["reconnect_token"] = new_rec
            except Exception as exc:
                if mode == "enforce":
                    await _abort_pending_registration(
                        websocket, registry, eff_token_port, agent_id, event_id or "", reg_role,
                        raw_nonce=nonce_str if nonce_consumed_ok else None,
                        close_code=1013, close_reason="Credential store temporarily unavailable",
                    )
                    return False
                logger.warning("Failed to mint reconnect_token for %s (%s)", agent_id, type(exc).__name__)

        if auth_kind == "nonce_pending" and eff_token_port is not None and nonce_str is not None:
            try:
                consumed = await eff_token_port.consume_reg_nonce(nonce_str)
            except _TRANSIENT_STORE_ERRORS as exc:
                logger.warning("WS register nonce consume transient error for %s (%s)", agent_id, type(exc).__name__)
                if mode == "enforce":
                    await _abort_pending_registration(
                        websocket, registry, eff_token_port, agent_id, event_id or "", reg_role,
                        revoke_new_rec=(new_rec is not None),
                        close_code=1013, close_reason="Credential store temporarily unavailable",
                    )
                    return False
                consumed = (event_id or "", reg_role)
            else:
                if consumed is not None:
                    nonce_consumed_ok = True
            if consumed is None:
                logger.warning("WS register nonce raced/consumed concurrently for agent=%s", agent_id)
                await _abort_pending_registration(
                    websocket, registry, eff_token_port, agent_id, event_id or "", reg_role,
                    revoke_new_rec=(new_rec is not None),
                    close_code=4003, close_reason="Invalid registration nonce",
                )
                return False

        try:
            await websocket.send_json(ack_payload)
        except Exception:
            raw_rec = raw.get("reconnect_token")
            presented_tok = raw_rec if auth_kind == "reconnect" and isinstance(raw_rec, str) and raw_rec else None
            await _abort_pending_registration(
                websocket, registry, eff_token_port, agent_id, event_id or "", reg_role,
                raw_nonce=nonce_str if nonce_consumed_ok else None,
                revoke_new_rec=(new_rec is not None),
                exclude_token=presented_tok,
            )
            raise

        activate_fn = getattr(registry, "activate", None)
        if inspect.iscoroutinefunction(activate_fn):
            act_evicted = await activate_fn(agent_id, ws=websocket)
            if act_evicted is None:
                existing = await _get_by_id_internal(registry, agent_id, include_poisoned=True, include_pending=True)
                is_poisoned = await _is_conn_or_pod_poisoned(registry, existing)
                logger.info(
                    "Registration %s before activate for agent %s; aborting",
                    "poisoned" if is_poisoned else "superseded", agent_id,
                )
                if eff_token_port is not None:
                    if is_poisoned or (
                        new_rec is not None and (not existing or getattr(existing, "ws", None) is websocket)
                    ):
                        await _revoke_reconnect(eff_token_port, agent_id, event_id or "", role=reg_role)
                await registry.unregister(agent_id, ws=websocket)
                await _close_quietly(
                    websocket,
                    4003,
                    "Poisoned sidecar rejected" if is_poisoned else "Registration superseded",
                )
                return False
            if isinstance(act_evicted, list):
                evicted = [*(evicted if isinstance(evicted, list) else []), *act_evicted]

        if eff_token_port is not None:
            if auth_kind in ("nonce_pending", "nonce_consumed") and event_id:
                await _revoke_reconnect(eff_token_port, "", event_id, role=reg_role, exclude_token=new_rec)
            elif auth_kind == "reconnect" and new_rec is not None:
                _mark_superseded_reconnect(raw.get("reconnect_token"), _RECONNECT_GRACE_TTL_S)
                await _revoke_reconnect(
                    eff_token_port, agent_id, event_id or "",
                    role=reg_role, exclude_token=new_rec, grace_ttl_s=_RECONNECT_GRACE_TTL_S,
                )
            if isinstance(evicted, list):
                for ev_aid, ev_eid in evicted:
                    if auth_kind == "reconnect" and ev_aid == agent_id:
                        continue
                    await _revoke_reconnect(
                        eff_token_port, ev_aid, ev_eid,
                        exclude_token=new_rec if ev_aid == agent_id else None,
                    )
        return True


async def _handle_wake_register(
    websocket: WebSocket,
    registry: AgentRegistry,
    bridge: TaskBridge,
    blackboard: "BlackboardState | None",
    on_wake: Callable | None,
    session_store: AgentSessionStore | None,
    eff_token_port: TaskTokenPort | None,
    agent_id: str,
    data: dict[str, Any],
) -> None:
    wake_task_id = data.get("task_id")
    conn = await _get_by_id_internal(registry, agent_id, include_poisoned=True, include_pending=True)
    if not conn or getattr(conn, "poisoned", False) or (
        getattr(conn, "bound_event_id", None)
        and getattr(conn, "pod_name", None)
        and await registry.is_pod_poisoned(conn.bound_event_id, conn.pod_name)
    ):
        logger.info("wake_register ignored for poisoned agent %s", agent_id)
        return
    if not isinstance(wake_task_id, str) or not wake_task_id:
        logger.warning("wake_register missing valid task_id from %s", agent_id)
        return

    raw_event_id = data.get("event_id", "")
    wake_event_id = raw_event_id.strip() if isinstance(raw_event_id, str) else ""
    wake_role = data.get("role", "")

    async def _reject_wake(reason: str) -> None:
        logger.warning(
            "wake_register rejected: task=%s event=%s agent=%s reason=%s",
            wake_task_id, wake_event_id, agent_id, reason,
        )
        await websocket.send_json({
            "type": "wake_rejected",
            "task_id": wake_task_id,
            "reason": reason,
        })

    if not _WAKE_TASK_ID_RE.fullmatch(wake_task_id):
        await _reject_wake("Invalid task_id format")
        return
    if on_wake is None:
        await _reject_wake("Wake handler unavailable")
        return
    if bridge.get_queue(wake_task_id) is not None:
        await _reject_wake("Duplicate task_id")
        return
    if getattr(conn, "busy", False):
        await _reject_wake("Agent busy")
        return
    if not wake_event_id:
        await _reject_wake("Missing event_id")
        return
    if (conn.ephemeral or is_tenancy_enforced()) and not conn.bound_event_id:
        await _reject_wake("Unbound connection cannot wake event")
        return
    if conn.bound_event_id and conn.bound_event_id != wake_event_id:
        await _reject_wake(f"Event mismatch: bound={conn.bound_event_id} requested={wake_event_id}")
        return
    if not isinstance(wake_role, str) or not wake_role or (conn.role and wake_role != conn.role):
        await _reject_wake(f"Role mismatch: bound={conn.role} requested={wake_role}")
        return

    event = None
    if blackboard is not None:
        try:
            event = await blackboard.get_event(wake_event_id)
        except _TRANSIENT_STORE_ERRORS as exc:
            await _reject_wake(f"Event lookup failed ({type(exc).__name__})")
            return
        if not event or event.status.value == "closed":
            status_label = event.status.value if event else "missing"
            await _reject_wake(f"Event {wake_event_id} is {status_label}")
            return

    if session_store is not None:
        session_kw = event_session_tenant_kwargs(event)
        try:
            await session_store.get(wake_event_id, wake_role, **session_kw)
        except _TRANSIENT_STORE_ERRORS as exc:
            await _reject_wake(f"Session tenant check failed ({type(exc).__name__})")
            return

    reserve_fn = getattr(bridge, "reserve_queue", None)
    if callable(reserve_fn):
        if reserve_fn(wake_task_id) is None:
            await _reject_wake("Duplicate task_id")
            return
    else:
        bridge.create_queue(wake_task_id)

    committed = False
    minted_here = False
    claimed = False
    try:
        wake_ack: dict[str, Any] = {"type": "wake_ack", "task_id": wake_task_id}
        if eff_token_port is not None:
            if event is not None:
                stamp = infer_tenant_stamp(event)
                w_scope, w_team, w_email = stamp.workspace_scope, stamp.team_id, stamp.created_by_email
            else:
                w_scope, w_team, w_email = "global", None, None
            wake_claims = TaskTokenClaims(
                task_id=wake_task_id,
                event_id=wake_event_id,
                role=wake_role,
                workspace_scope=w_scope,
                team_id=w_team,
                created_by_email=w_email,
                expires_at=time.time() + _dispatch_timeout_s() + 15,
            )
            try:
                wake_ack["task_token"] = await eff_token_port.mint(wake_claims)
                minted_here = True
            except FileExistsError:
                bridge.delete_queue(wake_task_id)
                committed = True
                await _reject_wake("Duplicate task_id")
                return
            except Exception as exc:
                if get_task_token_mode() == "enforce":
                    bridge.delete_queue(wake_task_id)
                    committed = True
                    await _reject_wake(f"Task token mint failed ({type(exc).__name__})")
                    return
                logger.warning("wake_register failed to mint task_token for task=%s (%s)", wake_task_id, type(exc).__name__)

        claimed = await registry.mark_busy_if_idle(
            agent_id, wake_event_id, wake_task_id, role=wake_role, ws=websocket,
        )
        if not claimed:
            if eff_token_port is not None and minted_here:
                try:
                    await eff_token_port.revoke(wake_task_id)
                except Exception as exc:
                    logger.warning(
                        "wake_register failed to revoke task_token after lost race for task=%s (%s)",
                        wake_task_id, type(exc).__name__,
                    )
            bridge.delete_queue(wake_task_id)
            committed = True
            await _reject_wake("Agent busy")
            return

        await websocket.send_json(wake_ack)
        t = asyncio.create_task(on_wake(data, agent_id))
        committed = True
    except BaseException:
        if not committed:
            if claimed:
                try:
                    await registry.mark_idle(agent_id, task_id=wake_task_id)
                except Exception as exc:
                    logger.warning("wake_register rollback mark_idle failed for task=%s (%s)", wake_task_id, type(exc).__name__)
            if eff_token_port is not None and minted_here:
                try:
                    await eff_token_port.revoke(wake_task_id)
                except Exception as exc:
                    logger.warning("wake_register rollback revoke failed for task=%s (%s)", wake_task_id, type(exc).__name__)
            bridge.delete_queue(wake_task_id)
        raise

    def _wake_done(fut: asyncio.Future[Any]) -> None:
        if not fut.cancelled() and fut.exception():
            logger.exception("Wake handler failed", exc_info=fut.exception())

    t.add_done_callback(_wake_done)
    logger.info("Wake registered: task=%s event=%s agent=%s", wake_task_id, wake_event_id, agent_id)


async def agent_websocket_handler(
    websocket: WebSocket,
    registry: AgentRegistry,
    bridge: TaskBridge,
    blackboard: "BlackboardState | None" = None,
    on_wake: Callable | None = None,
    session_store: AgentSessionStore | None = None,
    token_port: TaskTokenPort | None = None,
) -> None:
    """Handle a single agent sidecar WebSocket lifecycle."""
    if session_store is None and blackboard is not None:
        session_store = AgentSessionStore(getattr(blackboard, "redis", None))
    eff_token_port = token_port if token_port is not None else get_task_token_port()
    accept_fn = getattr(websocket, "accept", None)
    if callable(accept_fn):
        await accept_fn()
    agent_id: str | None = None
    heartbeat_task: asyncio.Task | None = None

    try:
        try:
            raw = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
        except asyncio.TimeoutError:
            logger.warning("Agent registration timed out")
            await websocket.close(code=1008, reason="Register timeout")
            return
        if not isinstance(raw, dict) or raw.get("type") != "register" or raw.get("agent_id") in (None, ""):
            await websocket.close(code=1008, reason="Expected register message")
            return

        candidate_id = raw["agent_id"]
        if not isinstance(candidate_id, str) or not _AGENT_ID_RE.fullmatch(candidate_id) or ".." in candidate_id:
            await _close_quietly(websocket, 4003, "Invalid agent_id")
            return
        raw_ephemeral = raw.get("ephemeral", False)
        if not isinstance(raw_ephemeral, bool):
            await _close_quietly(websocket, 4003, "Invalid ephemeral flag")
            return
        is_ephemeral = raw_ephemeral
        raw_cli = raw.get("cli", "")
        raw_model = raw.get("model", "")
        raw_caps = raw.get("capabilities", [])
        if (
            not isinstance(raw_cli, str)
            or not isinstance(raw_model, str)
            or not isinstance(raw_caps, list)
            or not all(isinstance(c, str) for c in raw_caps)
        ):
            await _close_quietly(websocket, 4003, "Invalid cli, model, or capabilities")
            return
        raw_event_id = raw.get("event_id")
        event_id = raw_event_id if isinstance(raw_event_id, str) else None
        raw_provider = raw.get("provider")
        provider = raw_provider if isinstance(raw_provider, str) and raw_provider in _ALLOWED_PROVIDERS else ""
        raw_pod = raw.get("pod_name")
        pod_name = raw_pod.strip() if isinstance(raw_pod, str) and _POD_NAME_RE.fullmatch(raw_pod.strip()) else ""
        if isinstance(raw_pod, str) and raw_pod.strip() and not pod_name:
            logger.warning("Agent %s supplied invalid pod_name %r; ignoring", candidate_id, raw_pod[:80])

        mode = get_task_token_mode()
        raw_nonce = raw.get("reg_nonce")
        nonce_str = raw_nonce if isinstance(raw_nonce, str) and raw_nonce else None
        nonce_lock_keys = (("nonce", hashlib.sha256(nonce_str.encode("utf-8")).hexdigest()),) if nonce_str else ()
        async with _acquire_reg_locks(*nonce_lock_keys):
            cred_ok, event_id, reg_role, auth_kind = await _validate_register_credentials(
                websocket, raw, candidate_id, event_id, eff_token_port, mode,
            )
            if not cred_ok:
                return

            reg_lock_keys: list[tuple[str, ...]] = [("agent", candidate_id)]
            if event_id:
                reg_lock_keys.append(("event_role", event_id, reg_role))

            async with _acquire_reg_locks(*reg_lock_keys):
                if auth_kind == "reconnect" and eff_token_port is not None and isinstance(raw.get("reconnect_token"), str):
                    try:
                        reverified = await eff_token_port.verify_reconnect(raw["reconnect_token"])
                    except _TRANSIENT_STORE_ERRORS as exc:
                        logger.warning("WS register reconnect re-check transient error for %s (%s)", candidate_id, type(exc).__name__)
                        await _close_quietly(websocket, 1013, "Credential store temporarily unavailable")
                        return
                    if reverified is not None and _is_superseded_reconnect(raw["reconnect_token"]):
                        live_peer = await _get_by_id_internal(
                            registry, candidate_id, include_poisoned=True, include_pending=True,
                        )
                        if (
                            live_peer is not None
                            and getattr(live_peer, "ready", False)
                            and getattr(live_peer, "ws", None) is not websocket
                        ):
                            reverified = None
                    if reverified is None:
                        logger.warning("WS register rejected (rotated/expired reconnect_token) for agent=%s", candidate_id)
                        await _close_quietly(websocket, 4003, "Invalid reconnect token")
                        return

                if raw.get("poisoned") is True or (event_id and pod_name and await registry.is_pod_poisoned(event_id, pod_name)):
                    if eff_token_port is not None and auth_kind != "none":
                        await _revoke_reconnect(eff_token_port, candidate_id, event_id or "", role=reg_role)
                    try:
                        await websocket.send_json({"type": "terminate", "event_id": event_id or "", "reason": "Poisoned pod"})
                        await websocket.close(code=1008, reason="Poisoned pod or orphaned connection")
                    except Exception:
                        pass
                    return

                try:
                    evicted = await registry.register(
                        candidate_id, reg_role, websocket,
                        raw_caps, raw_cli, raw_model,
                        ephemeral=is_ephemeral,
                        event_id=event_id,
                        provider=provider,
                        pod_name=pod_name,
                        pending=True,
                    )
                except TypeError as exc:
                    if "pending" not in str(exc):
                        raise
                    evicted = await registry.register(
                        candidate_id, reg_role, websocket,
                        raw_caps, raw_cli, raw_model,
                        ephemeral=is_ephemeral,
                        event_id=event_id,
                        provider=provider,
                        pod_name=pod_name,
                    )
                if evicted is None:
                    existing = await _get_by_id_internal(
                        registry, candidate_id, include_poisoned=True, include_pending=True,
                    )
                    if await _is_conn_or_pod_poisoned(registry, existing):
                        if eff_token_port is not None:
                            await _revoke_reconnect(eff_token_port, candidate_id, event_id or "", role=reg_role)
                        await _close_quietly(websocket, 4003, "Poisoned sidecar rejected")
                    else:
                        await _close_quietly(websocket, 4003, "Agent ID already bound to different event or role")
                    return
                if eff_token_port is not None and isinstance(evicted, list):
                    raw_rec = raw.get("reconnect_token")
                    presented_tok = raw_rec if auth_kind == "reconnect" and isinstance(raw_rec, str) and raw_rec else None
                    for ev_aid, ev_eid in evicted:
                        if auth_kind == "reconnect" and ev_aid == candidate_id:
                            continue
                        await _revoke_reconnect(
                            eff_token_port, ev_aid, ev_eid,
                            exclude_token=presented_tok if ev_aid == candidate_id else None,
                        )
                agent_id = candidate_id

            last_pong = [time.monotonic()]
            missed_pings = [0]
            last_rec_renew: float | None = None

            if is_ephemeral and event_id and blackboard and not event_id.startswith("nw-sweep-"):
                try:
                    event = await blackboard.get_event(event_id)
                except _TRANSIENT_STORE_ERRORS as exc:
                    logger.warning("WS register event lookup transient error for %s (%s)", agent_id, type(exc).__name__)
                    await _abort_pending_registration(
                        websocket, registry, eff_token_port, agent_id, event_id, reg_role,
                        raw_nonce=nonce_str if auth_kind == "nonce_consumed" else None,
                        close_code=1013, close_reason="Event store temporarily unavailable",
                    )
                    return
                if not event or event.status.value == "closed":
                    logger.info(
                        "Terminating orphan ephemeral agent %s: event %s is %s",
                        agent_id, event_id, event.status.value if event else "missing",
                    )
                    await _abort_pending_registration(
                        websocket, registry, eff_token_port, agent_id, event_id, reg_role,
                        raw_nonce=nonce_str if auth_kind == "nonce_consumed" else None,
                        revoke_new_rec=(eff_token_port is not None and auth_kind != "none"),
                    )
                    try:
                        await websocket.send_json({"type": "terminate", "event_id": event_id, "reason": "Event closed"})
                        await websocket.close(code=1000, reason=f"Event {event_id} no longer active")
                    except Exception:
                        pass
                    return

            if not await _complete_registration(
                websocket, registry, eff_token_port, raw,
                agent_id, event_id, reg_role, auth_kind, mode, evicted, reg_lock_keys,
            ):
                return

        heartbeat_task = asyncio.create_task(_heartbeat(websocket, last_pong, missed_pings, agent_id))

        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue
            msg_type = data.get("type", "")
            if msg_type in _ROUTED_TYPES:
                tid = data.get("task_id")
                is_poisoned_frame = data.get("poisoned") is True
                has_tid = isinstance(tid, str) and bool(tid)
                if has_tid or is_poisoned_frame:
                    conn = await _get_by_id_internal(registry, agent_id, include_poisoned=True, include_pending=True)
                    if not conn or conn.ws is not websocket:
                        logger.warning(
                            "Dropping routed %s frame from stale/unregistered socket for agent=%s task=%s",
                            msg_type, agent_id, tid,
                        )
                        continue
                    owned_ids = getattr(conn, "owned_task_ids", ())
                    owns_task = has_tid and (
                        conn.current_task_id == tid
                        or (isinstance(owned_ids, (set, frozenset, list, tuple)) and tid in owned_ids)
                    )
                    if not owns_task and not is_poisoned_frame:
                        logger.warning(
                            "Dropping foreign %s frame from agent=%s task=%s (current_task_id=%s)",
                            msg_type, agent_id, tid, conn.current_task_id,
                        )
                        continue
                    if is_poisoned_frame and agent_id:
                        pre_bound_eid = getattr(conn, "bound_event_id", None) or ""
                        siblings: list[Any] = []
                        if eff_token_port is not None and pre_bound_eid:
                            get_ephs_fn = getattr(registry, "get_ephemerals", None)
                            if inspect.iscoroutinefunction(get_ephs_fn):
                                siblings = await get_ephs_fn(pre_bound_eid)
                        conn = await registry.mark_agent_poisoned(agent_id) or conn
                        if eff_token_port is not None:
                            conn_eid = getattr(conn, "bound_event_id", None) or ""
                            await _revoke_reconnect(
                                eff_token_port, agent_id, event_id or conn_eid, role=getattr(conn, "role", None),
                            )
                            if conn_eid:
                                for sib in siblings:
                                    sib_aid = getattr(sib, "agent_id", "")
                                    if sib_aid and sib_aid != agent_id:
                                        await _revoke_reconnect(
                                            eff_token_port, sib_aid, conn_eid, role=getattr(sib, "role", None),
                                        )
                                await _revoke_reconnect(eff_token_port, "", conn_eid)
                    if owns_task:
                        bridge.put(tid, data)
                        if msg_type == "result" and eff_token_port is not None:
                            try:
                                await eff_token_port.revoke(tid)
                            except Exception as exc:
                                logger.warning("Failed to revoke task_token on result for task=%s (%s)", tid, type(exc).__name__)
                    if is_poisoned_frame and conn and not getattr(conn, "ephemeral", False):
                        close_code = 4003 if eff_token_port is not None else 1011
                        close_reason = (
                            "Poisoned sidecar rejected"
                            if eff_token_port is not None
                            else "Poisoned result frame from non-ephemeral sidecar"
                        )
                        try:
                            await websocket.send_json({"type": "terminate", "event_id": ""})
                            await websocket.close(code=close_code, reason=close_reason)
                        except Exception:
                            pass
                        break
            elif msg_type == "pong":
                logger.debug("Heartbeat pong from %s", agent_id)
                now_mono = time.monotonic()
                last_pong[0] = now_mono
                missed_pings[0] = 0
                if eff_token_port is not None and agent_id and (
                    last_rec_renew is None or (now_mono - last_rec_renew) >= _RECONNECT_RENEW_INTERVAL_S
                ):
                    try:
                        await eff_token_port.renew_reconnect(agent_id, event_id or "")
                        last_rec_renew = now_mono
                    except Exception as exc:
                        logger.warning("Failed to renew reconnect_token on pong for %s (%s)", agent_id, type(exc).__name__)
            elif msg_type == "wake_register":
                await _handle_wake_register(
                    websocket, registry, bridge, blackboard, on_wake,
                    session_store, eff_token_port, agent_id, data,
                )
            else:
                logger.warning("Unknown message type '%s' from %s", msg_type, agent_id)

    except WebSocketDisconnect:
        logger.info("Agent %s disconnected", agent_id or "unknown")
    except Exception:
        logger.exception("Agent WS error (agent=%s)", agent_id or "unknown")
    finally:
        if heartbeat_task:
            heartbeat_task.cancel()
        if agent_id:
            await registry.unregister(agent_id, ws=websocket)
