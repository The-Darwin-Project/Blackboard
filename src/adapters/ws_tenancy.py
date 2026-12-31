# BlackBoard/src/adapters/ws_tenancy.py
# @ai-rules:
# 1. [Constraint]: <= 100L; zero Redis/PG I/O in broadcast filtering and zero mutation of caller message dicts.
# 2. [Pattern]: BoundedEventStampCache (OrderedDict, O(1) LRU, max 2048) + WSClientSession + filter_ws_frame_for_client.
"""Zero-I/O WebSocket tenant frame filtering and bounded event stamp cache."""
from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Mapping
from src.iam.authz_tenancy import TenantStamp, can_view_tenant_item, infer_tenant_stamp, matches_active_scope_filter
from src.iam.binding_match import match_argocd_health_team, normalize_resource_key
_GLOBAL_STAMP = TenantStamp("global", None, "global", None)
_PUBLIC_EVENTLESS_WS_TYPES = frozenset({"cortex_status", "cortex_heartbeat", "skills_reloaded", "pong"})
@dataclass
class WSClientSession:
    """Per-connection WebSocket principal and active ScopeSwitcher state."""
    websocket: Any; principal: Any; active_scope: str | None = None; active_team: str | None = None
    bound_kargo_projects: frozenset[str] = frozenset(); jwt_exp: float | None = None
class BoundedEventStampCache:
    """O(1) bounded LRU cache mapping event_id -> TenantStamp without Redis/PG I/O."""
    def __init__(self, max_entries: int = 2048) -> None: self._max = max(1, int(max_entries)); self._items: OrderedDict[str, TenantStamp] = OrderedDict()
    def __len__(self) -> int: return len(self._items)
    def get(self, event_id: str) -> TenantStamp | None:
        if not event_id or event_id not in self._items: return None
        self._items.move_to_end(event_id); return self._items[event_id]
    def put(self, event_id: str, stamp_or_event: Any) -> TenantStamp | None:
        if not isinstance(event_id, str) or not event_id: return None
        stamp = stamp_or_event if isinstance(stamp_or_event, TenantStamp) else infer_tenant_stamp(stamp_or_event)
        self._items[event_id] = stamp; self._items.move_to_end(event_id)
        while len(self._items) > self._max: self._items.popitem(last=False)
        return stamp
    def put_from_event(self, event: Any) -> None:
        eid = (event.get("id") or event.get("event_id")) if isinstance(event, dict) else (getattr(event, "id", None) or getattr(event, "event_id", None))
        if isinstance(eid, str) and eid: self.put(eid, event)
def extract_event_id_from_frame(message: dict) -> str | None:
    """Extract event_id from top-level frames or nested pulse_batch payloads."""
    if not isinstance(message, dict): return None
    eid = message.get("event_id")
    if isinstance(eid, str) and eid: return eid
    batch = message.get("batch"); beid = batch.get("event_id") if isinstance(batch, dict) else None
    return beid if isinstance(beid, str) and beid else None
def _filter_kargo_stages(session: WSClientSession, message: dict, kargo_project_teams: Mapping[str, str] | None, *, service_teams: Mapping[str, str] | None = None) -> dict:
    stages = message.get("stages")
    if not isinstance(stages, list): return message
    is_pa = getattr(session.principal, "is_platform_admin", False) is True
    if is_pa and session.active_scope in (None, "global"): return {"type": "kargo_stages_update", "stages": list(stages)}
    if session.active_scope == "private": return {"type": "kargo_stages_update", "stages": []}
    filtered: list[Any] = []
    for stage in stages:
        if not isinstance(stage, dict): continue
        proj, svc = normalize_resource_key("kargo_project", str(stage.get("project") or "")), normalize_resource_key("service", str(stage.get("service") or ""))
        if kargo_project_teams is not None or service_teams is not None:
            team = (kargo_project_teams or {}).get(proj) or (service_teams or {}).get(svc)
            stamp = TenantStamp("team", team, f"team:{team}", None) if team else _GLOBAL_STAMP
            if matches_active_scope_filter(session.principal, stamp, scope=session.active_scope, team_id=session.active_team): filtered.append(stage)
        else:
            bound = (proj and proj in session.bound_kargo_projects) or (svc and svc in session.bound_kargo_projects)
            if is_pa or (bound and session.active_scope != "global"): filtered.append(stage)
    return {"type": "kargo_stages_update", "stages": filtered}
def _filter_argocd_health(session: WSClientSession, message: dict, argocd_app_teams: Mapping[str, str] | None, *, service_teams: Mapping[str, str] | None = None, argocd_instance_teams: Mapping[str, str] | None = None) -> dict:
    apps = message.get("applications")
    if not isinstance(apps, list): return message
    is_pa = getattr(session.principal, "is_platform_admin", False) is True
    if is_pa and session.active_scope in (None, "global"): return {"type": "argocd_health_update", "applications": list(apps)}
    if session.active_scope == "private": return {"type": "argocd_health_update", "applications": []}
    if argocd_app_teams is None and service_teams is None and argocd_instance_teams is None: return {"type": "argocd_health_update", "applications": (list(apps) if is_pa else [])}
    a_map, s_map, i_map, filtered = argocd_app_teams or {}, service_teams or {}, argocd_instance_teams or {}, []
    for app in apps:
        if not isinstance(app, dict): continue
        team = match_argocd_health_team(str(app.get("argocd_app") or app.get("name") or ""), str(app.get("service") or ""), app_teams=a_map, service_teams=s_map, instance_teams=i_map)
        stamp = TenantStamp("team", team, f"team:{team}", None) if team else _GLOBAL_STAMP
        if matches_active_scope_filter(session.principal, stamp, scope=session.active_scope, team_id=session.active_team): filtered.append(app)
    return {"type": "argocd_health_update", "applications": filtered}
def filter_ws_frame_for_client(session: WSClientSession, message: dict, stamp_cache: BoundedEventStampCache, *, iam_enabled: bool = True, kargo_project_teams: Mapping[str, str] | None = None, service_teams: Mapping[str, str] | None = None, argocd_app_teams: Mapping[str, str] | None = None, argocd_instance_teams: Mapping[str, str] | None = None) -> dict | None:
    """Filter outbound WS broadcast frame in O(1) without I/O or input mutation."""
    if not iam_enabled: return message
    msg_type = message.get("type")
    if msg_type == "kargo_stages_update": return _filter_kargo_stages(session, message, kargo_project_teams, service_teams=service_teams)
    if msg_type == "argocd_health_update": return _filter_argocd_health(session, message, argocd_app_teams, service_teams=service_teams, argocd_instance_teams=argocd_instance_teams)
    eid = extract_event_id_from_frame(message)
    is_pa_global = getattr(session.principal, "is_platform_admin", False) is True and session.active_scope in (None, "global")
    if eid is None: return message if (msg_type in _PUBLIC_EVENTLESS_WS_TYPES or is_pa_global) else None
    if eid.startswith("nw-sweep-"): return message if can_view_tenant_item(session.principal, _GLOBAL_STAMP) else None
    stamp = stamp_cache.get(eid)
    if stamp is None: return message if is_pa_global else None
    return message if matches_active_scope_filter(session.principal, stamp, scope=session.active_scope, team_id=session.active_team) else None
