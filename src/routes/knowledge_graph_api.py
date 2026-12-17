# BlackBoard/src/routes/knowledge_graph_api.py
# @ai-rules:
# 1. [Constraint]: Router is mounted in main.py when is_auth_enabled() (same as
#    timekeeper.py / shifts.py), AND read endpoints enforce Depends(require_authenticated_if_enabled)
#    for defense-in-depth (401 when unauthenticated, reachable when auth off).
# 2. [Pattern]: Fail-open — returns [] or {} when KG store is unavailable, never 503.
# 3. [Pattern]: Uses get_kg_store() dependency from dependencies.py.
# 4. [Constraint]: list_services + get_service_detail delegate to KGStore methods (no raw SQL here).
"""
Knowledge Graph REST API.

Exposes Postgres-backed KG service entities and relationship data
for the Cortex UI's Knowledge Ring integration.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import require_authenticated_if_enabled
from ..dependencies import get_kg_store
from .tenant_http_helpers import is_tenant_iam_active, _is_break_glass

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge-graph", tags=["knowledge-graph"])


@router.get("/services")
async def list_services(_user=Depends(require_authenticated_if_enabled)):
    """List Service entities from the Knowledge Graph (last 7 days)."""
    store = await get_kg_store()
    if not store:
        return []
    services = await store.list_services()
    return [
        {
            "entity_id": s["entity_id"],
            "properties": s.get("properties") or {},
            "last_seen": str(s.get("last_seen", "")),
            "relationship_count": s.get("relationship_count", 0),
        }
        for s in services
    ]


@router.get("/services/{entity_id}")
async def get_service_detail(entity_id: str, _user=Depends(require_authenticated_if_enabled)):
    """Get a single service with all its relationships."""
    store = await get_kg_store()
    if not store:
        raise HTTPException(404, "Knowledge Graph not available")
    detail = await store.get_service_detail(entity_id)
    if not detail:
        raise HTTPException(404, f"Service '{entity_id}' not found")
    rels = []
    for r in detail.get("relationships", []):
        rels.append({
            "rel_type": r.get("rel_type", ""),
            "entity_type": r.get("entity_type", ""),
            "entity_id": r.get("entity_id", ""),
            "direction": r.get("direction", ""),
            "properties": r.get("properties") or {},
        })
    return {
        "entity_id": detail["entity_id"],
        "properties": detail.get("properties") or {},
        "last_seen": detail.get("last_seen", ""),
        "relationships": rels,
    }


@router.get("/stats")
async def get_stats(_user=Depends(require_authenticated_if_enabled)):
    """Aggregate counts by entity type and relationship type."""
    store = await get_kg_store()
    if not store:
        return {"entities": {}, "relationships": {}, "last_updated": None}
    return await store.get_stats()


@router.get("/graph")
async def get_knowledge_graph(
    days: int = Query(30, ge=1, le=365),
    include_events: bool = True,
    entity_type: Optional[str] = Query(None, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$"),
    _user=Depends(require_authenticated_if_enabled),
):
    from ..memory.topology_assembler import scrub_kg_graph_for_tenant
    store = await get_kg_store()
    if not store:
        return {"entities": [], "relationships": [], "days": days}
        
    is_iam = is_tenant_iam_active()
    is_admin = getattr(_user, "is_platform_admin", False) is True
    is_privileged = is_admin or _is_break_glass(_user)
    iam_degraded = getattr(_user, "iam_degraded", False) is True
    
    if is_iam and iam_degraded and not is_privileged:
        return {"entities": [], "relationships": [], "days": days, "kg_degraded": False}
        
    try:
        import inspect
        from ..memory.knowledge_graph import KnowledgeGraphStore
        if hasattr(store, "get_full_graph_with_status") and (isinstance(store, KnowledgeGraphStore) or inspect.iscoroutinefunction(getattr(type(store), "get_full_graph_with_status", None))):
            graph, pg_degraded = await store.get_full_graph_with_status(days=days, include_events=include_events, entity_types=[entity_type] if entity_type else None)
            kg_degraded = pg_degraded
        else:
            graph = await store.get_full_graph(days=days, include_events=include_events, entity_types=[entity_type] if entity_type else None)
            kg_degraded = getattr(store, "_last_graph_degraded", False) is True
    except ValueError as e:
        raise HTTPException(422, str(e))
        
    if is_iam and not is_privileged:
        graph = scrub_kg_graph_for_tenant(graph, allow_events=False)
        
    return {**graph, "days": days, "kg_degraded": kg_degraded}
