# BlackBoard/src/routes/jira.py
# @ai-rules:
# 1. [Pattern]: GET /jira/missions is pure-Redis (0 Jira HTTP calls): tenant-filter snapshot FIRST, batch-read mission states, join live/cold events under Semaphore(16) with stalled short-circuit.
# 2. [Constraint]: Returns [] when Jira snapshot is absent or malformed (graceful degradation).
# 3. [Pattern]: POST mutation routes validate live Jira labels/status/assignee via httpx + Basic auth + resolve_ca_bundle() + follow_redirects=False (outside _poll_lock); never call .json() on 204 PUT /assignee.
# 4. [Constraint]: No hardcoded org-specific values -- all from env vars.
# 5. [Pattern]: Redis key format: darwin:headhunter:jira:{issue_key} (shared with headhunter_jira.py via BlackboardState facade).
# 6. [Security]: POST mutation routes enforce assert_onboarded (when onboarding is enforced) BEFORE RBAC/400, OBS_ADMIN_GROUPS-only degraded IAM break-glass, live label ownership (404), flat 409 JSONResponse conflicts, redacted 502 upstream errors, and [Audit] logs.
"""Jira Missions API -- pure-Redis read path and hardened operator mutations."""
from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timezone
import inspect
import logging
import os
import uuid
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, params as fastapi_params
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

from .. import auth
from ..dependencies import get_blackboard
from ..iam.authz_identity import has_stateless_admin, has_stateless_approver, resolve_principal_from_user
from ..iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
from ..iam.authz_tenancy import can_view_tenant_item
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.runtime import is_iam_enabled
from ..state.archive_cold_tier import UNAVAILABLE_RESULT, lookup_event
from ..state.archive_models import ColdLookupStatus
from ..state.blackboard import BlackboardState
from ..utils.jira_context import extract_jira_context, is_valid_jira_key, normalize_jira_key, validate_jira_base_url
from ..utils.tls import resolve_ca_bundle
from .headhunter_operator_helpers import (
    _acquire_hh_poll_lock,
    _busy_lock_response,
    _get_headhunter_or_503,
    _require_headhunter_operator,
    check_and_record_debounce,
    is_debounced,
)
from .tenant_http_helpers import filter_bound_records_for_request, is_tenant_iam_active

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jira", tags=["jira"])

_ACTIVE_EVENT_STATUSES = frozenset({"new", "active", "deferred", "waiting_approval"})
_TERMINAL_JIRA_STATUSES = frozenset(
    {"done", "closed", "resolved", "released", "cancelled", "canceled", "won't do"}
)
_LOOKUP_CONCURRENCY = 16
_JIRA_TIMEOUT_S = 15
_jira_last_action_ts: dict[tuple[str, str], float] = {}


def _actor_label(user: Any) -> str:
    return getattr(user, "email", None) or getattr(user, "label", None) or getattr(user, "display_name", None) or "unknown"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _coerce_updated_at(value: Any) -> str | None:
    if isinstance(value, str):
        return value or None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    return None


def _extract_close_evidence(evt: Any) -> str | None:
    """Return evidence of the latest action='close' turn on an EventDocument, or None."""
    for turn in reversed(getattr(evt, "conversation", None) or []):
        action = turn.get("action") if isinstance(turn, dict) else getattr(turn, "action", None)
        if action == "close":
            ev = turn.get("evidence") if isinstance(turn, dict) else getattr(turn, "evidence", None)
            return ev if isinstance(ev, str) and ev else None
    return None


def _rollback_debounce(action: str, key: str, reserved_ts: float | None) -> None:
    if reserved_ts is not None and _jira_last_action_ts.get((action, key)) == reserved_ts:
        _jira_last_action_ts.pop((action, key), None)


async def _require_jira_mutation_auth(key: str, request: Request) -> Any:
    """Enforce fail-closed auth, onboarding pre-400, degraded break-glass, and single RBAC check."""
    if not is_valid_jira_key(key):
        user = auth.get_user_from_request(request)
        if not auth.is_auth_enabled():
            raise HTTPException(status_code=400, detail="Invalid Jira issue key format")
        if not user or not getattr(user, "email", None):
            raise HTTPException(status_code=401, detail="Authentication required")
        admin_bg = has_stateless_admin(user)
        if is_iam_enabled():
            principal = await resolve_principal_from_user(user)
            if is_onboarding_enforced():
                assert_onboarded(principal, stateless_break_glass=admin_bg)
            elif getattr(principal, "iam_degraded", False) is True and not admin_bg:
                raise HTTPException(status_code=503, detail="iam_unavailable")
        elif not (has_stateless_approver(user) or admin_bg):
            raise HTTPException(status_code=403, detail="Forbidden: Headhunter operator group membership required")
        raise HTTPException(status_code=400, detail="Invalid Jira issue key format")
    return await _require_headhunter_operator(request, "jira_mission_mutate", repo_candidates=_jira_candidates(key))


def _validate_jira_key(key: str) -> str:
    if not is_valid_jira_key(key):
        raise HTTPException(status_code=400, detail="Invalid Jira issue key format")
    return key


def _jira_config() -> tuple[str, dict[str, str]] | None:
    raw_url = os.getenv("JIRA_URL", "").strip()
    email = os.getenv("JIRA_EMAIL", "")
    token = os.getenv("JIRA_API_TOKEN", "")
    if not raw_url or not email or not token:
        return None
    base_url = validate_jira_base_url(raw_url)
    creds = base64.b64encode(f"{email}:{token}".encode()).decode()
    headers = {"Authorization": f"Basic {creds}", "Accept": "application/json", "Content-Type": "application/json"}
    return base_url, headers


def _jira_candidates(row_or_key: Any) -> list[tuple[str, str]]:
    key = row_or_key.get("key", "") if isinstance(row_or_key, dict) else str(row_or_key or "")
    proj = str(key).split("-", 1)[0]
    return [("jira_project", proj), ("service", proj.lower())] if proj else []


def _event_status_str(evt: Any) -> str:
    st = getattr(evt, "status", None)
    return str(st.value if hasattr(st, "value") else st or "").lower()


def _make_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=_JIRA_TIMEOUT_S, verify=resolve_ca_bundle(), follow_redirects=False)


async def _get_headhunter_optional(request: Request | None) -> Any:
    if request is None:
        return None
    try:
        return await _get_headhunter_or_503(request)
    except HTTPException:
        return None


async def _read_mission_state(blackboard: Any, key: str, *, fail_closed: bool) -> dict | None:
    fn = getattr(blackboard, "get_jira_mission_state", None)
    if fn is None:
        return None
    try:
        raw = await fn(key)
    except RedisError:
        if fail_closed:
            raise HTTPException(status_code=503, detail="Blackboard state temporarily unavailable")
        return None
    return raw if isinstance(raw, dict) else None


async def _build_live_event_map(blackboard: Any, *, fail_closed: bool) -> dict[str, Any]:
    event_ids: set[str] = set()
    get_active = getattr(blackboard, "get_active_events_with_status", None)
    if get_active is not None:
        try:
            active_map = await get_active()
            if isinstance(active_map, dict):
                event_ids.update(eid for eid, st in active_map.items() if isinstance(eid, str) and str(st).lower() in _ACTIVE_EVENT_STATUSES)
        except RedisError:
            if fail_closed:
                raise HTTPException(status_code=503, detail="Blackboard state temporarily unavailable")
            logger.warning("Active events scan failed during Jira mission join")
        except Exception as exc:
            logger.warning("Active events scan failed (%s)", type(exc).__name__)
    get_waiting = getattr(blackboard, "get_waiting_approval_events", None)
    if get_waiting is not None:
        try:
            waiting_ids = await get_waiting()
            if isinstance(waiting_ids, (list, tuple, set)):
                event_ids.update(eid for eid in waiting_ids if isinstance(eid, str) and eid)
        except RedisError:
            if fail_closed:
                raise HTTPException(status_code=503, detail="Blackboard state temporarily unavailable")
            logger.warning("Waiting events scan failed during Jira mission join")
        except Exception as exc:
            logger.warning("Waiting events scan failed (%s)", type(exc).__name__)

    live_map: dict[str, Any] = {}
    get_event = getattr(blackboard, "get_event", None)
    if get_event is None or not event_ids:
        return live_map
    sem = asyncio.Semaphore(_LOOKUP_CONCURRENCY)

    async def _fetch_one(eid: str) -> Any:
        async with sem:
            return await get_event(eid)

    results = await asyncio.gather(*(_fetch_one(eid) for eid in sorted(event_ids)), return_exceptions=True)
    for res in results:
        if isinstance(res, RedisError):
            if fail_closed:
                raise HTTPException(status_code=503, detail="Blackboard state temporarily unavailable")
            continue
        if isinstance(res, BaseException) and not isinstance(res, Exception):
            raise res
        if isinstance(res, Exception) or res is None:
            continue
        if _event_status_str(res) not in _ACTIVE_EVENT_STATUSES:
            continue
        is_jira, norm_key = extract_jira_context(res)
        if is_jira and norm_key:
            live_map[norm_key] = res
    return live_map


async def _lookup_event_safe(blackboard: Any, eid: str, sem: asyncio.Semaphore) -> Any:
    async with sem:
        try:
            return await lookup_event(blackboard, eid)
        except Exception as exc:
            logger.warning("Cold lookup unavailable for %s (%s)", eid, type(exc).__name__)
            return UNAVAILABLE_RESULT


def _derive_mission_row(
    item: dict[str, Any],
    state: dict | None,
    live_evt: Any,
    lookup_res: Any,
    caller: Any,
    default_label: str,
) -> dict[str, Any]:
    key = item["key"]
    norm_key = normalize_jira_key(key)
    status_name = str(item.get("status") or "")
    status_lower = status_name.lower()
    state_phase = state.get("phase") if isinstance(state, dict) else None
    analysis = state.get("analysis") if isinstance(state, dict) and isinstance(state.get("analysis"), str) else None
    raw_updated = (
        state.get("updated_at")
        if isinstance(state, dict) and state.get("updated_at") is not None
        else item.get("updated_at")
    )
    updated_at = _coerce_updated_at(raw_updated)

    event_id: str | None = None
    event_status: str | None = None
    close_reason: str | None = None
    tenant_active = is_tenant_iam_active()

    visible_live = live_evt if (live_evt is not None and (not tenant_active or can_view_tenant_item(caller, live_evt))) else None
    live_st = _event_status_str(visible_live) if visible_live is not None else ""

    if status_lower == "planning":
        if state_phase == "reanalyze_requested":
            phase = "reanalyze_requested"
        elif state_phase in ("analyzed", "event_created", "stalled"):
            phase = "analyzed"
        else:
            phase = "pending_analysis"
    elif status_lower in ("to do", "in progress") and visible_live is not None and live_st == "waiting_approval":
        phase = "waiting_approval"
        event_id = getattr(visible_live, "id", None) or getattr(visible_live, "event_id", None)
        event_status = live_st
    elif status_lower in ("to do", "in progress") and state_phase == "stalled":
        phase = "stalled"
        raw_eid = state.get("event_id") if isinstance(state, dict) else None
        raw_es = state.get("event_status") if isinstance(state, dict) else None
        raw_cr = state.get("close_reason") if isinstance(state, dict) else None
        if tenant_active and isinstance(raw_eid, str) and raw_eid:
            if lookup_res is not None and lookup_res.status == ColdLookupStatus.FOUND:
                evt = lookup_res.event
                if evt is not None:
                    _, evt_key = extract_jira_context(evt)
                    if evt_key == norm_key and can_view_tenant_item(caller, evt):
                        event_id = raw_eid
                        event_status = raw_es if isinstance(raw_es, str) and raw_es else None
                        close_reason = raw_cr if isinstance(raw_cr, str) and raw_cr else None
        else:
            event_id = raw_eid if isinstance(raw_eid, str) and raw_eid else None
            event_status = raw_es if isinstance(raw_es, str) and raw_es else None
            close_reason = raw_cr if isinstance(raw_cr, str) and raw_cr else None
    elif status_lower in ("to do", "in progress") and state_phase == "event_created":
        raw_eid = state.get("event_id") if isinstance(state, dict) else None
        if not isinstance(raw_eid, str) or not raw_eid:
            if visible_live is not None and live_st in ("new", "active", "deferred", "waiting_approval"):
                phase = "waiting_approval" if live_st == "waiting_approval" else "executing"
                event_id = getattr(visible_live, "id", None) or getattr(visible_live, "event_id", None)
                event_status = live_st
            else:
                phase = "stalled"
                close_reason = "missing_event_id"
        elif lookup_res is None or lookup_res.status == ColdLookupStatus.UNAVAILABLE:
            phase = "executing"
            event_id = None if tenant_active else raw_eid
            event_status = None
        elif lookup_res.status == ColdLookupStatus.ABSENT:
            phase = "stalled"
            event_id = None if tenant_active else raw_eid
            raw_cr = state.get("close_reason") if isinstance(state, dict) else None
            close_reason = (raw_cr if isinstance(raw_cr, str) and raw_cr else None) or "event_missing"
        else:
            evt = lookup_res.event
            _, evt_key = extract_jira_context(evt)
            can_see = (not tenant_active) or can_view_tenant_item(caller, evt)
            if not can_see or evt_key != norm_key:
                if status_lower == "to do":
                    phase = "queued_wip"
                else:
                    phase = "stalled"
                    close_reason = "orphaned_in_progress"
            else:
                ev_st = _event_status_str(evt)
                event_id = getattr(evt, "id", None) or getattr(evt, "event_id", None) or raw_eid
                event_status = ev_st or None
                if ev_st == "waiting_approval":
                    phase = "waiting_approval"
                elif ev_st in ("new", "active", "deferred"):
                    phase = "executing"
                else:
                    phase = "stalled"
                    close_reason = _extract_close_evidence(evt)
    elif status_lower == "to do":
        if visible_live is not None and live_st in ("new", "active", "deferred"):
            phase = "executing"
            event_id = getattr(visible_live, "id", None) or getattr(visible_live, "event_id", None)
            event_status = live_st
        else:
            phase = "queued_wip"
    elif status_lower == "in progress":
        if visible_live is not None and live_st in ("new", "active", "deferred"):
            phase = "executing"
            event_id = getattr(visible_live, "id", None) or getattr(visible_live, "event_id", None)
            event_status = live_st
        else:
            phase = "stalled"
            close_reason = "orphaned_in_progress"
    else:
        phase = "pending_analysis"

    return {
        "key": key,
        "project_key": item.get("project_key") or key.split("-", 1)[0],
        "summary": str(item.get("summary") or ""),
        "status": status_name,
        "priority": str(item.get("priority") or "Medium"),
        "labels": list(item.get("labels") or []) if isinstance(item.get("labels"), list) else [],
        "mission_label": str(item.get("mission_label") or default_label),
        "phase": phase,
        "event_id": event_id,
        "event_status": event_status,
        "close_reason": close_reason,
        "wip_blocked": bool(item.get("wip_blocked", False)),
        "issue_url": str(item.get("issue_url") or ""),
        "analysis": analysis,
        "updated_at": updated_at,
    }


@router.get("/missions")
async def list_missions(
    request: Request = None,
    blackboard: BlackboardState = Depends(get_blackboard),
    caller: Any = Depends(require_tenant_read),
):
    """List tracked Jira missions from pure Redis snapshot joined with mission state and live/cold events."""
    if isinstance(blackboard, fastapi_params.Depends) or blackboard is None:
        return []
    get_snap = getattr(blackboard, "get_headhunter_snapshot", None)
    if get_snap is None:
        return []
    try:
        snap = await get_snap("jira")
    except Exception as exc:
        logger.warning("Jira snapshot read failed (%s)", type(exc).__name__)
        return []
    if not isinstance(snap, dict):
        return []

    raw_items = [it for it in (snap.get("items") or []) if isinstance(it, dict) and isinstance(it.get("key"), str) and it.get("key")]
    if not raw_items:
        return []

    tenant_active = is_tenant_iam_active()
    if tenant_active:
        if request is None or isinstance(caller, fastapi_params.Depends):
            raise HTTPException(401, "Authentication required")
        filtered_items = await filter_bound_records_for_request(request, caller, raw_items, _jira_candidates)
    else:
        filtered_items = raw_items
    if not filtered_items:
        return []

    filtered_keys = [it["key"] for it in filtered_items]
    states_map: dict[str, dict | None] = {}
    batch_fn = getattr(blackboard, "get_jira_mission_states", None)
    if batch_fn is not None:
        try:
            loaded = await batch_fn(filtered_keys)
            if isinstance(loaded, dict):
                states_map = loaded
        except Exception as exc:
            logger.warning("Jira mission batch state read failed (%s)", type(exc).__name__)

    has_active_status = any(str(it.get("status") or "").lower() in ("to do", "in progress") for it in filtered_items)
    live_map = await _build_live_event_map(blackboard, fail_closed=False) if has_active_status else {}

    to_lookup: list[tuple[str, str]] = []
    for item in filtered_items:
        key = item["key"]
        status_lower = str(item.get("status") or "").lower()
        state = states_map.get(key)
        state_phase = state.get("phase") if isinstance(state, dict) else None
        needs_lookup = status_lower in ("to do", "in progress") and (
            state_phase == "event_created" or (tenant_active and state_phase == "stalled")
        )
        if needs_lookup:
            live_evt = live_map.get(normalize_jira_key(key))
            visible_live = (
                live_evt
                if (live_evt is not None and (not tenant_active or can_view_tenant_item(caller, live_evt)))
                else None
            )
            if visible_live is not None and _event_status_str(visible_live) == "waiting_approval":
                continue
            eid = state.get("event_id")
            if isinstance(eid, str) and eid:
                to_lookup.append((key, eid))

    lookup_by_key: dict[str, Any] = {}
    if to_lookup:
        sem = asyncio.Semaphore(_LOOKUP_CONCURRENCY)
        results = await asyncio.gather(*(_lookup_event_safe(blackboard, eid, sem) for _, eid in to_lookup))
        for (key, _), res in zip(to_lookup, results):
            lookup_by_key[key] = res

    default_label = os.getenv("HEADHUNTER_JIRA_LABEL", "darwin")
    rows: list[dict[str, Any]] = []
    for item in filtered_items:
        key = item["key"]
        state = states_map.get(key)
        state_dict = state if isinstance(state, dict) else None
        live_evt = live_map.get(normalize_jira_key(key))
        rows.append(_derive_mission_row(item, state_dict, live_evt, lookup_by_key.get(key), caller, default_label))
    return rows


async def _jira_http_call(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    key: str,
    label: str,
    not_found_detail: str | None = None,
    **kwargs: Any,
) -> httpx.Response:
    """Execute a Jira HTTP call with redacted 502 error handling and optional 404 passthrough."""
    try:
        resp = await getattr(client, method)(url, headers=headers, **kwargs)
    except httpx.HTTPError as exc:
        logger.warning("Jira %s failed for %s (%s)", label, key, type(exc).__name__)
        raise HTTPException(502, "Upstream Jira request failed")
    if not resp.is_success:
        if not_found_detail is not None and resp.status_code == 404:
            raise HTTPException(404, not_found_detail)
        logger.warning("Jira %s returned %s for %s", label, resp.status_code, key)
        raise HTTPException(502, "Upstream Jira request failed")
    return resp


def _parse_json_or_502(resp: httpx.Response, *, label: str, key: str) -> Any:
    try:
        return resp.json()
    except ValueError as exc:
        logger.warning("Jira %s returned invalid JSON for %s (%s)", label, key, type(exc).__name__)
        raise HTTPException(502, "Upstream Jira request failed")


async def _fetch_live_jira_issue(client: httpx.AsyncClient, base_url: str, headers: dict[str, str], key: str) -> tuple[list[str], str, str, str]:
    """Fetch live labels, status, assignee, and statusCategory.key from Jira; raise 404/502 with redacted detail."""
    resp = await _jira_http_call(
        client,
        "get",
        f"{base_url}/rest/api/3/issue/{key}",
        headers=headers,
        key=key,
        label="live issue check",
        not_found_detail=f"Jira issue {key} not found",
        params={"fields": "labels,status,assignee"},
    )
    payload = _parse_json_or_502(resp, label="live issue check", key=key)
    body = payload if isinstance(payload, dict) else {}
    raw_body_key = body.get("key")
    if isinstance(raw_body_key, str) and raw_body_key.strip():
        if normalize_jira_key(raw_body_key) != normalize_jira_key(key):
            raise HTTPException(404, f"Jira issue {key} key mismatch")
    fields = body.get("fields") if isinstance(body.get("fields"), dict) else {}
    labels = fields.get("labels") if isinstance(fields.get("labels"), list) else []
    status_obj = fields.get("status")
    status_name = str(status_obj.get("name") or "") if isinstance(status_obj, dict) else ""
    status_category_obj = status_obj.get("statusCategory") if isinstance(status_obj, dict) else None
    status_category_key = (
        str(status_category_obj.get("key") or "").strip().lower()
        if isinstance(status_category_obj, dict)
        else ""
    )
    assignee_obj = fields.get("assignee")
    assignee_id = str(assignee_obj.get("accountId") or "") if isinstance(assignee_obj, dict) else ""
    label = os.getenv("HEADHUNTER_JIRA_LABEL", "darwin")
    if label not in labels:
        raise HTTPException(404, f"Jira issue {key} is not tracked by Darwin")
    return labels, status_name, assignee_id, status_category_key


async def _check_active_event_conflict(
    blackboard: Any,
    key: str,
    state: dict | None,
    caller: Any = None,
) -> tuple[bool, str | None]:
    tenant_active = is_tenant_iam_active()
    if isinstance(state, dict):
        eid = state.get("event_id")
        if isinstance(eid, str) and eid and getattr(blackboard, "get_event", None) is not None:
            try:
                evt = await blackboard.get_event(eid)
            except RedisError:
                raise HTTPException(503, "Blackboard state temporarily unavailable")
            if evt is not None and _event_status_str(evt) in _ACTIVE_EVENT_STATUSES:
                visible = (not tenant_active) or can_view_tenant_item(caller, evt)
                found_id = getattr(evt, "id", None) or getattr(evt, "event_id", None) or eid
                return True, (found_id if visible else None)
    live_map = await _build_live_event_map(blackboard, fail_closed=True)
    live_evt = live_map.get(normalize_jira_key(key))
    if live_evt is not None:
        visible = (not tenant_active) or can_view_tenant_item(caller, live_evt)
        found_id = getattr(live_evt, "id", None) or getattr(live_evt, "event_id", None)
        return True, (found_id if visible else None)
    return False, None


async def _assign_and_transition_todo(
    client: httpx.AsyncClient,
    base_url: str,
    headers: dict[str, str],
    key: str,
    bot_account_id: str,
    live_assignee: str,
    live_status: str,
) -> None:
    if live_assignee != bot_account_id:
        await _jira_http_call(
            client,
            "put",
            f"{base_url}/rest/api/3/issue/{key}/assignee",
            headers=headers,
            key=key,
            label="assignee update",
            json={"accountId": bot_account_id},
        )
    if live_status.lower() != "to do":
        tr_resp = await _jira_http_call(
            client,
            "get",
            f"{base_url}/rest/api/3/issue/{key}/transitions",
            headers=headers,
            key=key,
            label="transitions fetch",
        )
        tr_body = _parse_json_or_502(tr_resp, label="transitions fetch", key=key)
        transitions = tr_body.get("transitions", []) if isinstance(tr_body, dict) else []
        dict_transitions = [t for t in transitions if isinstance(t, dict)]
        todo = next((t for t in dict_transitions if str(t.get("name") or "").strip().lower() == "to do"), None)
        if todo is None:
            todo = next((t for t in dict_transitions if "to do" in str(t.get("name") or "").lower()), None)
        if not todo:
            raise HTTPException(404, f"No 'To Do' transition available for {key}")
        todo_id = todo.get("id")
        if not isinstance(todo_id, (str, int)) or isinstance(todo_id, bool) or not str(todo_id).strip():
            logger.warning("Jira 'To Do' transition missing id for %s", key)
            raise HTTPException(502, "Upstream Jira request failed")
        await _jira_http_call(
            client,
            "post",
            f"{base_url}/rest/api/3/issue/{key}/transitions",
            headers=headers,
            key=key,
            label="transition",
            json={"transition": {"id": todo_id}},
        )


def _debounced_response(key: str) -> JSONResponse:
    return JSONResponse(status_code=202, content={"status": "debounced", "key": key, "debounced": True})


def _invalid_status_response(current_status: str, expected: str) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={"detail": "invalid_mission_status", "current_status": current_status, "expected": expected},
    )


def _conflict_event_response(event_id: str | None) -> JSONResponse:
    content: dict[str, Any] = {"detail": "active_event_in_progress"}
    if event_id is not None:
        content["event_id"] = event_id
    return JSONResponse(status_code=409, content=content)


async def _guard_and_check_state(
    action: str,
    key: str,
    blackboard: Any,
    hh: Any,
    live_status: str,
    live_status_category: str = "",
    caller: Any = None,
) -> tuple[dict | None, float | None, JSONResponse | None]:
    acquired, lock = await _acquire_hh_poll_lock(hh)
    if not acquired:
        return None, None, _busy_lock_response()
    reserved_ts: float | None = None
    try:
        if is_debounced(_jira_last_action_ts, (action, key)):
            return None, None, _debounced_response(key)
        state = await _read_mission_state(blackboard, key, fail_closed=True)
        has_conflict, conflict_eid = await _check_active_event_conflict(blackboard, key, state, caller=caller)
        if has_conflict:
            return state, None, _conflict_event_response(conflict_eid)
        if action == "retry":
            norm_status = live_status.strip().lower()
            if live_status_category.strip().lower() == "done" or norm_status in _TERMINAL_JIRA_STATUSES:
                return state, None, _invalid_status_response(live_status, "To Do, In Progress, or stalled")
            is_stalled = isinstance(state, dict) and state.get("phase") == "stalled"
            if norm_status not in ("to do", "in progress") and not is_stalled:
                return state, None, _invalid_status_response(live_status, "To Do, In Progress, or stalled")
        check_and_record_debounce(_jira_last_action_ts, (action, key))
        reserved_ts = _jira_last_action_ts.get((action, key))
        try:
            target_state: dict[str, Any] | None = None
            if action == "reanalyze":
                target_state = {
                    "phase": "reanalyze_requested",
                    "op_nonce": uuid.uuid4().hex,
                    "updated_at": _utc_now_iso(),
                }
                if isinstance(state, dict):
                    if "analysis" in state:
                        target_state["analysis"] = state["analysis"]
                    if "last_comment_id" in state:
                        target_state["last_comment_id"] = state["last_comment_id"]
            elif action in ("approve", "dismiss", "retry"):
                target_state = dict(state) if isinstance(state, dict) else {}
                target_state["op_nonce"] = uuid.uuid4().hex
                target_state["updated_at"] = _utc_now_iso()
            if target_state is not None:
                cas_fn = getattr(blackboard, "cas_set_jira_mission_state", None)
                if inspect.iscoroutinefunction(cas_fn):
                    expected_nonce = state.get("op_nonce") if isinstance(state, dict) else None
                    expected_phase = state.get("phase") if isinstance(state, dict) else None
                    forbid_phases = () if expected_phase == "event_created" else ("event_created",)
                    cas_kwargs: dict[str, Any] = {
                        "forbid_phases": forbid_phases,
                        "ignore_dismissed": False,
                    }
                    if action == "retry":
                        cas_kwargs["ignore_dismissed"] = True
                        cas_kwargs["clear_dismissed"] = False
                    committed = bool(await cas_fn(key, expected_nonce, target_state, **cas_kwargs))
                    if not committed:
                        _rollback_debounce(action, key, reserved_ts)
                        if action in ("approve", "reanalyze", "dismiss"):
                            is_dismissed_fn = getattr(blackboard, "is_jira_mission_dismissed", None)
                            if inspect.iscoroutinefunction(is_dismissed_fn):
                                try:
                                    if await is_dismissed_fn(key):
                                        return state, None, JSONResponse(
                                            status_code=409,
                                            content={"detail": "mission_dismissed"},
                                        )
                                except RedisError:
                                    raise HTTPException(503, "Blackboard state temporarily unavailable")
                        return state, None, JSONResponse(status_code=409, content={"detail": "mission_state_changed"})
                else:
                    await blackboard.set_jira_mission_state(key, target_state)
                return target_state, reserved_ts, None
        except RedisError:
            _rollback_debounce(action, key, reserved_ts)
            raise HTTPException(503, "Blackboard state temporarily unavailable")
        except Exception:
            _rollback_debounce(action, key, reserved_ts)
            raise
        return state, reserved_ts, None
    finally:
        if lock is not None:
            lock.release()


def _resolve_cfg_or_503() -> tuple[str, dict[str, str]]:
    if os.getenv("HEADHUNTER_JIRA_ENABLED", "true").strip().lower() in (
        "false",
        "0",
        "no",
        "off",
    ):
        raise HTTPException(503, "Jira mission polling is disabled")
    try:
        cfg = _jira_config()
    except ValueError:
        raise HTTPException(503, "Invalid Jira configuration")
    if not cfg:
        raise HTTPException(503, "Jira not configured")
    return cfg


@router.post("/missions/{key}/approve")
async def approve_mission(
    key: str,
    request: Request = None,
    blackboard: BlackboardState = Depends(get_blackboard),
    user: Any = Depends(_require_jira_mutation_auth),
):
    """Assign bot (if needed) and transition a tracked Planning Jira issue to 'To Do'."""
    _validate_jira_key(key)
    logger.info("[Audit] Jira mission %s requested for %s by %s", "approve", key, _actor_label(user))
    bot_account_id = os.getenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "").strip()
    if not bot_account_id:
        raise HTTPException(503, "HEADHUNTER_JIRA_BOT_ACCOUNT_ID not configured")
    base_url, headers = _resolve_cfg_or_503()
    async with _make_http_client() as client:
        _, live_status, live_assignee, _ = await _fetch_live_jira_issue(client, base_url, headers, key)
        if live_status.lower() != "planning":
            return _invalid_status_response(live_status, "Planning")
        hh = await _get_headhunter_optional(request)
        _, reserved_ts, early = await _guard_and_check_state("approve", key, blackboard, hh, live_status, caller=user)
        if early is not None:
            return early
        try:
            await _assign_and_transition_todo(client, base_url, headers, key, bot_account_id, live_assignee, live_status)
        except Exception:
            _rollback_debounce("approve", key, reserved_ts)
            raise
    if hh is not None:
        await hh.patch_jira_mission_in_snapshot(key, status="To Do")
        hh.trigger_poll()
    return {"status": "approved", "key": key}


@router.post("/missions/{key}/reanalyze")
async def reanalyze_mission(
    key: str,
    request: Request = None,
    blackboard: BlackboardState = Depends(get_blackboard),
    user: Any = Depends(_require_jira_mutation_auth),
):
    """Stamp reanalyze_requested + op_nonce in Redis (zero Jira self-comment) and wake poller."""
    _validate_jira_key(key)
    logger.info("[Audit] Jira mission %s requested for %s by %s", "reanalyze", key, _actor_label(user))
    bot_account_id = os.getenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "").strip()
    if not bot_account_id:
        raise HTTPException(503, "HEADHUNTER_JIRA_BOT_ACCOUNT_ID not configured")
    base_url, headers = _resolve_cfg_or_503()
    async with _make_http_client() as client:
        _, live_status, live_assignee, _ = await _fetch_live_jira_issue(client, base_url, headers, key)
    if live_status.lower() != "planning":
        return _invalid_status_response(live_status, "Planning")
    if live_assignee != bot_account_id:
        return JSONResponse(status_code=409, content={"detail": "invalid_mission_assignee", "current_assignee": live_assignee, "expected": bot_account_id})
    hh = await _get_headhunter_optional(request)
    _, _, early = await _guard_and_check_state("reanalyze", key, blackboard, hh, live_status, caller=user)
    if early is not None:
        return early
    if hh is not None:
        hh.trigger_poll()
    return {"status": "reanalyze_requested", "key": key}


@router.post("/missions/{key}/dismiss")
async def dismiss_mission(
    key: str,
    request: Request = None,
    blackboard: BlackboardState = Depends(get_blackboard),
    user: Any = Depends(_require_jira_mutation_auth),
):
    """Remove mission label in Jira, clear Redis state, tombstone, and evict from snapshot."""
    _validate_jira_key(key)
    logger.info("[Audit] Jira mission %s requested for %s by %s", "dismiss", key, _actor_label(user))
    base_url, headers = _resolve_cfg_or_503()
    label = os.getenv("HEADHUNTER_JIRA_LABEL", "darwin")
    async with _make_http_client() as client:
        live_labels, live_status, _, _ = await _fetch_live_jira_issue(client, base_url, headers, key)
        hh = await _get_headhunter_optional(request)
        _, reserved_ts, early = await _guard_and_check_state("dismiss", key, blackboard, hh, live_status, caller=user)
        if early is not None:
            return early
        new_labels = [lbl for lbl in live_labels if lbl != label]
        try:
            await _jira_http_call(
                client,
                "put",
                f"{base_url}/rest/api/3/issue/{key}",
                headers=headers,
                key=key,
                label="label update",
                json={"fields": {"labels": new_labels}},
            )
        except Exception:
            _rollback_debounce("dismiss", key, reserved_ts)
            raise
    acquired, lock = await _acquire_hh_poll_lock(hh)
    try:
        if getattr(blackboard, "set_jira_mission_dismissed", None) is not None:
            await blackboard.set_jira_mission_dismissed(key, ttl_seconds=1800)
        await blackboard.clear_jira_mission_state(key)
    finally:
        if acquired and lock is not None:
            lock.release()
    if hh is not None:
        await hh.dismiss_jira_mission_in_snapshot(key)
    return {"status": "dismissed", "key": key}


@router.post("/missions/{key}/retry")
async def retry_mission(
    key: str,
    request: Request = None,
    blackboard: BlackboardState = Depends(get_blackboard),
    user: Any = Depends(_require_jira_mutation_auth),
):
    """Align bot assignee, transition to 'To Do', preserve cached analysis, clear tombstones, and wake poller."""
    _validate_jira_key(key)
    logger.info("[Audit] Jira mission %s requested for %s by %s", "retry", key, _actor_label(user))
    bot_account_id = os.getenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "").strip()
    if not bot_account_id:
        raise HTTPException(503, "HEADHUNTER_JIRA_BOT_ACCOUNT_ID not configured")
    base_url, headers = _resolve_cfg_or_503()
    async with _make_http_client() as client:
        _, live_status, live_assignee, live_status_category = await _fetch_live_jira_issue(client, base_url, headers, key)
        hh = await _get_headhunter_optional(request)
        state, reserved_ts, early = await _guard_and_check_state(
            "retry",
            key,
            blackboard,
            hh,
            live_status,
            live_status_category=live_status_category,
            caller=user,
        )
        if early is not None:
            return early
        try:
            await _assign_and_transition_todo(client, base_url, headers, key, bot_account_id, live_assignee, live_status)
        except Exception:
            _rollback_debounce("retry", key, reserved_ts)
            raise
    acquired, lock = await _acquire_hh_poll_lock(hh)
    try:
        current = await _read_mission_state(blackboard, key, fail_closed=True)
        expected_nonce = state.get("op_nonce") if isinstance(state, dict) else None
        expected_phase = state.get("phase") if isinstance(state, dict) else None
        expected_event_id = state.get("event_id") if isinstance(state, dict) else None
        current_nonce = current.get("op_nonce") if isinstance(current, dict) else None
        current_phase = current.get("phase") if isinstance(current, dict) else None
        current_event_id = current.get("event_id") if isinstance(current, dict) else None
        new_active_event = current_phase == "event_created" and not (
            expected_phase == "event_created" and current_event_id == expected_event_id
        )
        if new_active_event or current_nonce != expected_nonce:
            logger.warning("Skipping retry Redis commit for %s: state changed concurrently (phase=%s)", key, current_phase)
            content: dict[str, Any] = {
                "detail": "active_event_in_progress" if new_active_event else "mission_state_changed",
            }
            if new_active_event and not is_tenant_iam_active():
                if isinstance(current_event_id, str) and current_event_id:
                    content["event_id"] = current_event_id
            return JSONResponse(status_code=409, content=content)
        op_nonce = uuid.uuid4().hex
        if isinstance(state, dict) and state.get("analysis"):
            clean_state: dict[str, Any] = {
                "phase": "analyzed",
                "analysis": state["analysis"],
                "op_nonce": op_nonce,
                "updated_at": _utc_now_iso(),
            }
            if "last_comment_id" in state:
                clean_state["last_comment_id"] = state["last_comment_id"]
        else:
            clean_state = {"op_nonce": op_nonce, "updated_at": _utc_now_iso()}
        cas_fn = getattr(blackboard, "cas_set_jira_mission_state", None)
        if inspect.iscoroutinefunction(cas_fn):
            forbid_phases = () if expected_phase == "event_created" else ("event_created",)
            committed = bool(
                await cas_fn(
                    key,
                    expected_nonce,
                    clean_state,
                    forbid_phases=forbid_phases,
                    ignore_dismissed=True,
                )
            )
            if not committed:
                logger.warning("Skipping retry Redis commit for %s: CAS rejected concurrent update", key)
                return JSONResponse(status_code=409, content={"detail": "mission_state_changed"})
        else:
            await blackboard.set_jira_mission_state(key, clean_state)
        if getattr(blackboard, "clear_jira_mission_dismissed", None) is not None:
            await blackboard.clear_jira_mission_dismissed(key)
    finally:
        if acquired and lock is not None:
            lock.release()
    if hh is not None:
        hh.clear_dismissed("jira", key)
        await hh.patch_jira_mission_in_snapshot(key, status="To Do")
        hh.trigger_poll()
    return {"status": "retried", "key": key}
