# BlackBoard/src/routes/cognitive_graph.py
# @ai-rules:
# 1. [Constraint]: Read-only endpoints EXCEPT proposal dismiss (operator lifecycle action).
# 2. [Pattern]: Returns 503 when PulseTracker or Archivist unavailable (feature flag off).
# 3. [Pattern]: /api/cognitive-graph merges Qdrant neurons with Redis heat counters. Cold-start
#    sample is limit=600 per collection (budget-raised, not "heat-ranked" -- Qdrant scroll has
#    no order_by). The Cortex ring's per-type LRU budget (CortexGraph.tsx) matches this 600.
#    JARVIS's own _load_neuron_labels sample stays at 500 (out of scope for this endpoint).
# 4. [Pattern]: /api/pulses filters by event_id or since timestamp.
# 5. [Pattern]: /api/cortex/shadow endpoints read shadow intervention logs from Redis LIST keys.
# 6. [Pattern]: /api/cortex/status reads live_adapter from app.state for UI hydration on mount.
# 7. [Pattern]: /api/cortex/handoff-reports and /api/cortex/proposals read from Redis LIST keys
#    (darwin:cortex:handoff_reports, darwin:cortex:proposals). JSON-parsed, tolerant of bad entries.
"""
Cognitive Graph REST API.

Provides endpoints for the Cortex UI to load the neural topology
(Qdrant neurons + heat counters) and query pulse history.
"""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import Optional

from ..auth import UserContext, is_auth_enabled, require_authenticated_if_enabled

from ..dependencies import get_archivist, get_blackboard, get_brain, get_kg_store, get_pulse_tracker
from ..iam.authz_privilege import require_platform_admin_if_enabled
from ..iam.authz_tenant_deps import require_tenant_read, extract_requested_scope
from ..memory.topology_assembler import TopologyCache, build_topology
from ..iam.models import PrincipalContext
from .tenant_http_helpers import assert_can_view_item_or_403, filter_items_for_request, is_tenant_iam_active, _is_break_glass, authorized_team_slugs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["cognitive-graph"])


@router.get("/cognitive-graph")
async def get_cognitive_graph(
    request: Request,
    _user=Depends(require_authenticated_if_enabled),
):
    """Load all neurons (lessons + memories) with heat counters for initial graph render."""
    try:
        archivist = await get_archivist()
    except RuntimeError:
        raise HTTPException(503, "Archivist not available")

    pulse_tracker = await get_pulse_tracker()
    heat = await pulse_tracker.get_heat() if pulse_tracker else {}

    executive_heat = {k: v for k, v in heat.items() if k.startswith(("tool:", "phase:", "agent:", "domain:", "thinking:"))}


    lessons = await archivist.list_lessons(limit=600)
    memories = await archivist.list_memories(limit=600)
    if is_tenant_iam_active():
        if getattr(_user, "iam_degraded", False) and not (getattr(_user, "is_platform_admin", False) is True or getattr(_user, "break_glass_eligible", False) is True):
            memories = []
        else:
            memories = [p for p in memories if filter_items_for_request(request, _user, [p.get("payload") or {}])]
    knowledge = await archivist.list_knowledge(limit=600) if hasattr(archivist, "list_knowledge") else []

    neurons = []
    for p in lessons:
        nid = f"lesson:{p.get('id', '')}"
        payload = p.get("payload", {})
        title = payload.get("title", "")
        channel = payload.get("channel", "")
        label = f"{title} [{channel}]" if title and channel else title
        neurons.append({
            "id": nid,
            "type": "lesson",
            "label": label,
            "payload": payload,
            "heat": heat.get(nid, 0),
        })
    for p in memories:
        nid = f"memory:{p.get('id', '')}"
        payload = p.get("payload", {})
        symptom = payload.get("symptom", "")
        service = payload.get("service", "")
        label = f"{service}: {symptom}" if service and symptom else symptom
        neurons.append({
            "id": nid,
            "type": "memory",
            "label": label,
            "payload": payload,
            "heat": heat.get(nid, 0),
        })
    for p in knowledge:
        nid = f"knowledge:{p.get('id', '')}"
        payload = p.get("payload", {})
        topic = payload.get("topic", "")
        scope = payload.get("scope", "")
        label = f"{topic} [{scope}]" if topic and scope else topic
        neurons.append({
            "id": nid,
            "type": "knowledge",
            "label": label,
            "payload": payload,
            "heat": heat.get(nid, 0),
        })

    try:
        brain = await get_brain()
        if brain and brain.skill_loader:
            skill_nodes = brain.skill_loader.list_skills_for_graph()
            for s in skill_nodes:
                nid = s["id"]
                neurons.append({
                    "id": nid,
                    "type": "skill",
                    "payload": {
                        "label": s["label"],
                        "phase_folder": s["phase_folder"],
                        "tag_type": s["tag_type"],
                    },
                    "heat": heat.get(nid, 0),
                })
    except Exception:
        logger.warning("Failed to load skill neurons for graph", exc_info=True)

    return {"neurons": neurons, "total": len(neurons), "executive_heat": executive_heat}


async def _filter_pulse_batches(request: Request, caller: object, batches: list) -> list:
    try: bb = await get_blackboard()
    except RuntimeError:
        if is_tenant_iam_active(): raise HTTPException(503, "Blackboard not available")
        return batches
    ev_cache: dict[str, object] = {}; visible = []
    for b in batches:
        bid = b.get("event_id") if isinstance(b, dict) else getattr(b, "event_id", None)
        if not bid:
            if filter_items_for_request(request, caller, [b]): visible.append(b)
            continue
        if bid not in ev_cache: ev_cache[bid] = await bb.get_event(bid)
        if (ev := ev_cache[bid]) is not None and filter_items_for_request(request, caller, [ev]): visible.append(b)
    return visible



_topo_cache = TopologyCache()

@router.get("/cognitive-graph/topology")
async def get_cognitive_graph_topology(
    request: Request,
    days: int = Query(30, ge=1, le=365),
    include_events: bool = True,
    _user=Depends(require_authenticated_if_enabled),
):
    from ..memory.topology_assembler import scrub_kg_graph_for_tenant
    
    is_iam = is_tenant_iam_active()
    auth_enabled = is_auth_enabled()
    has_email = bool(getattr(_user, "email", None))
    is_admin = getattr(_user, "is_platform_admin", False) is True
    break_glass = getattr(_user, "break_glass_eligible", False) is True
    iam_degraded = getattr(_user, "iam_degraded", False) is True
    is_privileged = is_admin or _is_break_glass(_user)

    if is_iam:
        scope, team_id = extract_requested_scope(request)
        scope = scope if scope in ("private", "team", "global") else ""
        auth_slugs = authorized_team_slugs(_user)
        safe_team_id = team_id if (auth_slugs is None or team_id in auth_slugs) else ""
        team_slugs = tuple(sorted(getattr(m, "team_slug", str(m)) for m in (getattr(_user, "team_memberships", ()) or ())))
        tenant_key = (getattr(_user, "email", "") or "", scope, safe_team_id, team_slugs, is_admin, iam_degraded, break_glass)
    else:
        tenant_key = "public"

    auth_scope = "authenticated" if (auth_enabled and has_email) else "public"
    cache_key = (auth_scope, tenant_key, days, include_events)

    try:
        archivist = await get_archivist()
    except RuntimeError:
        raise HTTPException(503, "Archivist not available")

    async def _load():
        pulse_tracker = await get_pulse_tracker()
        heat = await pulse_tracker.get_heat() if pulse_tracker else {}

        lessons = await archivist.list_lessons(limit=600)
        memories = await archivist.list_memories(limit=600)
        knowledge = await archivist.list_knowledge(limit=600) if hasattr(archivist, "list_knowledge") else []

        if is_iam and not is_privileged:
            if iam_degraded:
                memories = []
                lessons = []
                knowledge = []
            else:
                memories = [p for p in memories if filter_items_for_request(request, _user, [p.get("payload") or {}])]
                lessons = [
                    p for p in lessons
                    if not (p.get("payload") or {}).get("source_team_id")
                    or (auth_slugs is None or (p.get("payload") or {}).get("source_team_id") in auth_slugs)
                ]

        kg_degraded = False
        kg_graph = None

        if auth_enabled and has_email and not (is_iam and iam_degraded and not is_privileged):
            try:
                store = await get_kg_store()
                import inspect
                from ..memory.knowledge_graph import KnowledgeGraphStore
                if store:
                    if hasattr(store, "get_full_graph_with_status") and (isinstance(store, KnowledgeGraphStore) or inspect.iscoroutinefunction(getattr(type(store), "get_full_graph_with_status", None))):
                        kg_graph, pg_degraded = await store.get_full_graph_with_status(days=days, include_events=include_events)
                        if pg_degraded:
                            kg_degraded = True
                    else:
                        kg_graph = await store.get_full_graph(days=days, include_events=include_events)
                        if getattr(store, "_last_graph_degraded", False) is True:
                            kg_degraded = True
                else:
                    kg_degraded = True
            except Exception:
                kg_degraded = True
        else:
            kg_degraded = True

        if kg_graph and is_iam and not is_privileged:
            visible_event_ids = set()
            for mem in memories:
                p = mem.get("payload", {})
                eid = p.get("event_id")
                if eid: visible_event_ids.add(str(eid))
            kg_graph = scrub_kg_graph_for_tenant(kg_graph, visible_event_ids=visible_event_ids, allow_events=True)

        import asyncio
        return await asyncio.to_thread(
            build_topology,
            kg_graph or {"entities": [], "relationships": []},
            memories,
            knowledge,
            lessons,
            heat=heat,
            kg_degraded=kg_degraded,
            days=days,
            include_events=include_events
        )

    return await _topo_cache.get_or_build(cache_key, loader=_load, cache_degraded=not auth_enabled)

@router.get("/pulses")
async def get_pulses(
    request: Request,
    event_id: Optional[str] = Query(None, description="Filter by event ID"),
    since: Optional[float] = Query(None, description="Unix timestamp -- return pulses after this time"),
    limit: int = Query(200, ge=1, le=1000),
    caller: PrincipalContext = Depends(require_tenant_read),
):
    """Query pulse log history, optionally filtered by event or time window."""
    if event_id and is_tenant_iam_active():
        try: bb = await get_blackboard(); assert_can_view_item_or_403(caller, await bb.get_event(event_id), not_found_detail=f"Event {event_id} not found")
        except RuntimeError: raise HTTPException(503, "Blackboard not available")

    pulse_tracker = await get_pulse_tracker()
    if not pulse_tracker:
        raise HTTPException(503, "PulseTracker not enabled (PULSE_TRACKING_ENABLED=false)")

    since_id = None
    if since:
        since_ms = int(since * 1000)
        since_id = f"{since_ms}-0"

    batches = await pulse_tracker.get_batches(
        event_id=event_id,
        since=since_id,
        count=limit,
    )
    if not event_id and is_tenant_iam_active() and batches: batches = await _filter_pulse_batches(request, caller, batches)
    return {"batches": batches, "count": len(batches)}


@router.get("/cortex/activity")
async def get_cortex_activity(
    request: Request,
    event_id: Optional[str] = Query(None, description="Filter by event ID"),
    limit: int = Query(50, ge=1, le=500),
    _user=Depends(require_authenticated_if_enabled),
):
    """Return recent pulse batches for UI backfill on mount/reconnect."""
    if is_tenant_iam_active():
        if getattr(_user, "iam_degraded", False) and not (getattr(_user, "is_platform_admin", False) is True or getattr(_user, "break_glass_eligible", False) is True):
            return {"batches": [], "count": 0}
        if event_id:
            try: bb = await get_blackboard(); assert_can_view_item_or_403(_user, await bb.get_event(event_id), not_found_detail=f"Event {event_id} not found")
            except RuntimeError: raise HTTPException(503, "Blackboard not available")

    pulse_tracker = await get_pulse_tracker()
    if not pulse_tracker:
        raise HTTPException(503, "PulseTracker not enabled (PULSE_TRACKING_ENABLED=false)")

    batches = await pulse_tracker.get_batches(
        event_id=event_id,
        count=limit,
        latest=True,
    )
    if not event_id and is_tenant_iam_active() and batches: batches = await _filter_pulse_batches(request, _user, batches)
    return {"batches": batches, "count": len(batches)}


@router.get("/cortex/status")
async def get_cortex_status(
    request: Request,
    _user=Depends(require_authenticated_if_enabled),
):
    """Return current JARVIS session state so UI can hydrate on mount."""
    live_adapter = getattr(request.app.state, "live_adapter", None)
    if not live_adapter:
        return {"status": "disabled", "model": None, "shadow": None, "last_pulse_time": None}
    return {
        "status": "watching" if live_adapter._session else "disconnected",
        "model": live_adapter._model,
        "shadow": live_adapter._shadow,
        "last_pulse_time": live_adapter._last_pulse_time or None,
    }


# =============================================================================
# Cortex Shadow Endpoints (System 2 shadow mode interventions)
# =============================================================================


@router.get("/cortex/shadow")
async def get_all_shadow_interventions(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    caller: PrincipalContext = Depends(require_tenant_read),
):
    """Return recent shadow interventions across events visible to caller."""
    try:
        blackboard = await get_blackboard()
    except RuntimeError:
        raise HTTPException(503, "Blackboard not available")

    event_ids = await blackboard.get_shadow_event_ids()
    all_entries: list[dict] = []
    for eid in event_ids:
        if is_tenant_iam_active():
            ev = await blackboard.get_event(eid)
            if ev is None or not filter_items_for_request(request, caller, [ev]): continue
        entries = await blackboard.get_shadow_interventions(eid, limit)
        all_entries.extend(entries)

    all_entries.sort(key=lambda e: e.get("timestamp", 0), reverse=True)
    return {"interventions": all_entries[:limit], "count": len(all_entries[:limit])}


@router.get("/cortex/shadow/{event_id}")
async def get_event_shadow_interventions(
    event_id: str,
    limit: int = Query(50, ge=1, le=500),
    caller: PrincipalContext = Depends(require_tenant_read),
):
    """Return shadow interventions for a specific event (404-then-403)."""
    try:
        blackboard = await get_blackboard()
    except RuntimeError:
        raise HTTPException(503, "Blackboard not available")
    if is_tenant_iam_active():
        assert_can_view_item_or_403(caller, await blackboard.get_event(event_id), not_found_detail=f"Event {event_id} not found")

    entries = await blackboard.get_shadow_interventions(event_id, limit)
    return {"interventions": entries, "count": len(entries)}


# =============================================================================
# JARVIS Memory Endpoints (handoff reports + proposals)
# =============================================================================

async def _filter_cortex_records(request: Request, caller: PrincipalContext, records: list[dict], blackboard) -> list[dict]:
    if not is_tenant_iam_active() or not records: return records
    ev_cache: dict[str, object] = {}; out: list[dict] = []
    for rec in records:
        eid = rec.get("event_id") if isinstance(rec, dict) else None
        target: object = rec
        if isinstance(eid, str) and eid:
            if eid not in ev_cache: ev_cache[eid] = await blackboard.get_event(eid)
            if ev_cache[eid] is not None: target = ev_cache[eid]
        if filter_items_for_request(request, caller, [target]): out.append(rec)
    return out


@router.get("/cortex/handoff-reports")
async def get_handoff_reports(
    request: Request,
    limit: int = 100,
    caller: PrincipalContext = Depends(require_tenant_read),
):
    """Return accumulated JARVIS session handoff reports from Redis."""
    try:
        blackboard = await get_blackboard()
    except RuntimeError:
        raise HTTPException(503, "Blackboard not available")

    reports = await blackboard.get_handoff_reports(limit)
    reports = await _filter_cortex_records(request, caller, reports, blackboard)
    return {"reports": reports, "count": len(reports)}


@router.get("/cortex/proposals")
async def get_proposals(
    request: Request,
    limit: int = 100,
    include_dismissed: bool = False,
    caller: PrincipalContext = Depends(require_tenant_read),
):
    """Return JARVIS enhancement proposals from Redis."""
    try:
        blackboard = await get_blackboard()
    except RuntimeError:
        raise HTTPException(503, "Blackboard not available")

    proposals = await blackboard.get_proposals(limit, include_dismissed)
    proposals = await _filter_cortex_records(request, caller, proposals, blackboard)
    return {"proposals": proposals, "count": len(proposals)}


class DismissRequest(BaseModel):
    timestamps: list[float] = Field(..., min_length=1)
    reason: str | None = None


@router.post("/cortex/proposals/dismiss")
async def dismiss_proposals(body: DismissRequest, user: UserContext = Depends(require_platform_admin_if_enabled)):
    """Mark proposals as dismissed by timestamp.

    Dismissed proposals are filtered from GET by default (use ?include_dismissed=true to see them).
    """
    from ..dependencies import get_blackboard
    try:
        blackboard = await get_blackboard()
    except RuntimeError:
        raise HTTPException(503, "Blackboard not available")
    count = await blackboard.dismiss_proposals(body.timestamps)
    logger.info("Proposals dismissed by %s: %d proposals", user.email, count)
    return {"dismissed": count}
