# BlackBoard/src/memory/topology_assembler.py
# @ai-rules:
# 1. [Constraint]: Strict hexagonal architecture. NO imports from src.agents.*!
from __future__ import annotations
import asyncio
import json
import logging
import re
import time
from collections import OrderedDict
from typing import Any, Callable, Awaitable

import networkx as nx

logger = logging.getLogger(__name__)

def _is_flat(item: dict) -> bool:
    return "payload" not in item

def _get_payload(item: dict) -> dict:
    return item.get("payload", {}) if not _is_flat(item) else item

def _normalize_service(name: str | None) -> str:
    if not name:
        return "global"
    name = name.lower()
    if name.startswith("service:"):
        name = name[8:]
    if name in ("general", "system", "unknown", "none", "null", "true", "false", "test", "info", "warn", "error", "data", "node", "event", ""):
        return "global"
    return f"service:{name}"

def scrub_kg_graph_for_tenant(
    kg_graph: dict[str, Any],
    *,
    visible_event_ids: set[str] | None = None,
    allow_events: bool = True
) -> dict[str, Any]:
    if visible_event_ids is None:
        visible_event_ids = set()

    out_ents = []
    for ent in kg_graph.get("entities", []):
        etype = (ent.get("entity_type") or ent.get("type", "")).lower()
        eid = str(ent.get("entity_id") or ent.get("id", ""))
        
        is_evt = etype in ("event", "fix") or eid.lower().startswith(("event:", "fix:"))
        
        raw_eid = eid
        if raw_eid.lower().startswith("event:"):
            raw_eid = raw_eid[6:]
        elif raw_eid.lower().startswith("fix:"):
            raw_eid = raw_eid[4:].split(":", 1)[0]
            
        if is_evt:
            if not allow_events or raw_eid not in visible_event_ids:
                continue
            out_ents.append(ent)
            continue
            
        new_ent = dict(ent)
        new_ent["summary"] = ""
        props = new_ent.get("properties", {})
        _SAFE_ENTITY_PROP_KEYS = frozenset({"name", "version", "type", "tier", "component", "kind"})
        if isinstance(props, dict):
            new_props = {k: v for k, v in props.items() if isinstance(k, str) and k.lower() in _SAFE_ENTITY_PROP_KEYS}
            new_ent["properties"] = new_props
        else:
            new_ent["properties"] = {}
        out_ents.append(new_ent)
        
    out_rels = []
    for rel in kg_graph.get("relationships", []):
        from_t = str(rel.get("from_entity_type") or rel.get("from_type") or "").lower()
        to_t = str(rel.get("to_entity_type") or rel.get("to_type") or "").lower()
        from_id = str(rel.get("from_entity_id") or rel.get("from_id") or "")
        to_id = str(rel.get("to_entity_id") or rel.get("to_id") or "")
        
        from_is_evt = from_t in ("event", "fix") or from_id.lower().startswith(("event:", "fix:"))
        to_is_evt = to_t in ("event", "fix") or to_id.lower().startswith(("event:", "fix:"))
        
        if not allow_events and (from_is_evt or to_is_evt):
            continue
            
        if from_is_evt:
            raw_fid = from_id[6:] if from_id.lower().startswith("event:") else from_id[4:].split(":", 1)[0] if from_id.lower().startswith("fix:") else from_id
            if raw_fid not in visible_event_ids:
                continue
        if to_is_evt:
            raw_tid = to_id[6:] if to_id.lower().startswith("event:") else to_id[4:].split(":", 1)[0] if to_id.lower().startswith("fix:") else to_id
            if raw_tid not in visible_event_ids:
                continue
                
        new_rel = dict(rel)
        seid = new_rel.get("source_event_id")
        orig_sids = new_rel.get("source_event_ids") or []
        
        if allow_events:
            new_sids = [e for e in orig_sids if e in visible_event_ids]
        else:
            new_sids = []
            
        new_rel["source_event_ids"] = new_sids
        new_rel["weight"] = float(len(new_sids)) if (allow_events and new_sids) else 1.0
        
        if not allow_events or not seid or seid not in visible_event_ids or any(e not in visible_event_ids for e in orig_sids):
            new_rel["evidence"] = ""
            new_rel["source_event_id"] = ""
            
        out_rels.append(new_rel)
        
    return {"entities": out_ents, "relationships": out_rels}

def _ingest_kg(G: nx.MultiDiGraph, graph_data: dict[str, Any]):
    entities = graph_data.get("entities", [])[:2000]
    for ent in entities:
        eid = str(ent.get("entity_id") or ent.get("id", ""))
        etype = ent.get("entity_type") or ent.get("type") or "Node"
        if etype == "Service":
            eid = _normalize_service(eid)
        if eid:
            props = ent.get("properties", {})
            if isinstance(props, str):
                try: props = json.loads(props)
                except: props = {}
            if not isinstance(props, dict):
                props = {}
            G.add_node(eid, type=etype, props=props, store_origin="postgres")
            
    relationships = graph_data.get("relationships", [])[:5000]
    for rel in relationships:
        from_id = str(rel.get("from_entity_id") or rel.get("from_id") or "")
        to_id = str(rel.get("to_entity_id") or rel.get("to_id") or "")
        from_type = rel.get("from_entity_type") or rel.get("from_type") or "Node"
        to_type = rel.get("to_entity_type") or rel.get("to_type") or "Node"
        
        if from_type == "Service": from_id = _normalize_service(from_id)
        if to_type == "Service": to_id = _normalize_service(to_id)
        
        if from_id and to_id:
            if from_id not in G: G.add_node(from_id, type=from_type, props={}, store_origin="postgres")
            if to_id not in G: G.add_node(to_id, type=to_type, props={}, store_origin="postgres")
            rel_type = rel.get("rel_type")
            if not any(d.get("rel_type") == rel_type for d in (G.get_edge_data(from_id, to_id) or {}).values()):
                G.add_edge(from_id, to_id, rel_type=rel_type, weight=rel.get("weight", 1.0), evidence=rel.get("evidence", ""), source_event_id=rel.get("source_event_id", ""), store_origin="postgres")

def _ingest_memories(G: nx.MultiDiGraph, memories: list, include_events: bool):
    for mem in memories[:600]:
        if not isinstance(mem, dict): continue
        payload = _get_payload(mem)
        evt_id = payload.get("event_id")
        mem_id = mem.get("id")
        if include_events:
            canonical = f"event:{evt_id}" if evt_id else f"memory:{mem_id}"
            alias = f"memory:{mem_id}"
            if canonical not in G:
                G.add_node(canonical, type="Event", props=payload, store_origin="qdrant", qdrant_alias=alias)
            else:
                G.nodes[canonical]["qdrant_alias"] = alias
            svc = payload.get("service")
            if isinstance(svc, str) and svc:
                norm_svc = _normalize_service(svc)
                if norm_svc not in G:
                    G.add_node(norm_svc, type="Service", props={}, store_origin="qdrant")
                if not any(d.get("rel_type") == "AFFECTED" for d in (G.get_edge_data(canonical, norm_svc) or {}).values()):
                    G.add_edge(canonical, norm_svc, rel_type="AFFECTED", store_origin="qdrant")

def _ingest_knowledge(G: nx.MultiDiGraph, knowledge: list, service_re: re.Pattern):
    for k in knowledge[:600]:
        if not isinstance(k, dict): continue
        payload = _get_payload(k)
        if payload.get("scope") == "relationship":
            src = payload.get("source")
            tgt = payload.get("target")
            svcs = []
            if isinstance(src, str) and isinstance(tgt, str) and src and tgt:
                svcs = [src, tgt]
            else:
                text = " ".join([x for x in [payload.get("topic", ""), payload.get("fact", ""), payload.get("service", "")] if isinstance(x, str) and x])
                matches = set(m.group(1).lower() for m in service_re.finditer(text))
                if len(matches) >= 2:
                    svcs = sorted(matches)[:2]
            
            if len(svcs) >= 2:
                src_norm = _normalize_service(svcs[0])
                tgt_norm = _normalize_service(svcs[1])
                if src_norm not in G: G.add_node(src_norm, type="Service", props={}, store_origin="qdrant")
                if tgt_norm not in G: G.add_node(tgt_norm, type="Service", props={}, store_origin="qdrant")
                if not any(d.get("rel_type") == "KNOWLEDGE_REL" for d in (G.get_edge_data(src_norm, tgt_norm) or {}).values()):
                    G.add_edge(src_norm, tgt_norm, rel_type="KNOWLEDGE_REL", store_origin="qdrant")
            else:
                if "global" not in G: G.add_node("global", type="Service", props={}, store_origin="qdrant")
                nid = f"knowledge:{k.get('id', '')}"
                G.add_node(nid, type="Knowledge", props=payload, store_origin="qdrant")
                if not any(d.get("rel_type") == "KNOWLEDGE_REL" for d in (G.get_edge_data(nid, "global") or {}).values()):
                    G.add_edge(nid, "global", rel_type="KNOWLEDGE_REL", store_origin="qdrant")

def _bridge_co_occurrence(G: nx.MultiDiGraph):
    for node in list(G.nodes):
        if G.nodes[node].get("type") == "Event":
            svcs = set()
            for nbr in set(G.predecessors(node)) | set(G.successors(node)):
                if G.nodes[nbr].get("type") == "Service" and nbr != "global":
                    svcs.add(nbr)
                elif G.nodes[nbr].get("type") == "Fix":
                    for fnbr in set(G.predecessors(nbr)) | set(G.successors(nbr)):
                        if G.nodes[fnbr].get("type") == "Service" and fnbr != "global":
                            svcs.add(fnbr)
                elif G.nodes[nbr].get("type") == "Event":
                    for enbr in set(G.predecessors(nbr)) | set(G.successors(nbr)):
                        if G.nodes[enbr].get("type") == "Service" and enbr != "global":
                            svcs.add(enbr)
            svcs = sorted(svcs)
            for i in range(len(svcs)):
                for j in range(i+1, len(svcs)):
                    if not any(d.get("rel_type") == "CO_OCCURRENCE" for d in (G.get_edge_data(svcs[i], svcs[j]) or {}).values()):
                        G.add_edge(svcs[i], svcs[j], rel_type="CO_OCCURRENCE", store_origin="inferred")

def _ingest_lessons(G: nx.MultiDiGraph, lessons: list, service_re: re.Pattern):
    for les in lessons[:600]:
        if not isinstance(les, dict): continue
        payload = _get_payload(les)
        les_id = f"lesson:{les.get('id')}"
        if les_id not in G:
            G.add_node(les_id, type="Lesson", props=payload, store_origin="qdrant")
        
        anchors = set()
        text_to_search = " ".join([x for x in [
            payload.get("title", ""),
            payload.get("pattern", ""),
            payload.get("anti_pattern", ""),
            payload.get("fix_action", ""),
            " ".join([k for k in (payload.get("keywords") if isinstance(payload.get("keywords"), list) else []) if isinstance(k, str)])
        ] if isinstance(x, str) and x])
        
        matches = service_re.finditer(text_to_search)
        for m in matches:
            anchors.add(_normalize_service(m.group(1)))
        
        related = payload.get("related_lesson_ids")
        ev_refs = payload.get("event_references")
        kws = payload.get("keywords")
        related = related if isinstance(related, list) else []
        ev_refs = ev_refs if isinstance(ev_refs, list) else []
        kws = kws if isinstance(kws, list) else []
        for ch in related + ev_refs + kws:
            if isinstance(ch, str) and ch:
                if ch.startswith("event:"):
                    if ch in G: anchors.add(ch)
                elif f"event:{ch}" in G:
                    anchors.add(f"event:{ch}")
                elif ch.startswith("lesson:"):
                    if ch in G:
                        for nbr in set(G.predecessors(ch)) | set(G.successors(ch)):
                            if G.nodes[nbr].get("type") == "Service" and nbr != "global":
                                anchors.add(nbr)
                elif f"lesson:{ch}" in G:
                    for nbr in set(G.predecessors(f"lesson:{ch}")) | set(G.successors(f"lesson:{ch}")):
                        if G.nodes[nbr].get("type") == "Service" and nbr != "global":
                            anchors.add(nbr)

        if not anchors:
            anchors.add("global")

        for anc in anchors:
            if anc not in G:
                G.add_node(anc, type="Service", props={}, store_origin="inferred")
            if not any(d.get("rel_type") == "LESSON_REF" for d in (G.get_edge_data(les_id, anc) or {}).values()):
                G.add_edge(les_id, anc, rel_type="LESSON_REF", store_origin="qdrant")

MAX_NAMED_COMMUNITIES = 12
MIN_NON_SERVICE_COMMUNITY_SIZE = 4

def _cluster_communities(G: nx.MultiDiGraph) -> list[set[str]]:
    U = nx.Graph()
    for u, v in G.edges():
        if u != "global" and v != "global" and u != v:
            U.add_edge(u, v)
    communities = []
    if U.number_of_nodes() > 0:
        communities = nx.algorithms.community.louvain_communities(U, seed=42)

    meaningful: list[tuple[int, int, set[str]]] = []
    for c in communities:
        c_set = {n for n in c if n != "global" and n in G.nodes}
        if not c_set:
            continue
        svc_count = sum(
            1 for n in c_set if G.nodes[n].get("type") == "Service"
        )
        if svc_count >= 1 or len(c_set) >= MIN_NON_SERVICE_COMMUNITY_SIZE:
            meaningful.append((len(c_set), svc_count, c_set))

    meaningful.sort(key=lambda item: (-item[0], -item[1], min(item[2])))
    com_list = [c_set for _, _, c_set in meaningful[:MAX_NAMED_COMMUNITIES]]

    assigned: set[str] = set()
    for i, c_set in enumerate(com_list):
        for node in c_set:
            G.nodes[node]["community"] = f"C{i}"
            G.nodes[node]["community_id"] = str(i)
            assigned.add(node)

    for node in G.nodes:
        if node not in assigned or node == "global" or G.degree(node) == 0:
            G.nodes[node]["community"] = "global"
            G.nodes[node]["community_id"] = "global"

    return com_list

def _community_label(G: nx.MultiDiGraph, index: int, c: set[str]) -> tuple[str, list[str]]:
    cid = f"C{index}"
    services = [
        n for n in c
        if n != "global" and n in G.nodes and G.nodes[n].get("type") == "Service"
    ]
    services.sort(key=lambda n: (-G.degree(n), n))
    top_names: list[str] = []
    for svc in services:
        display = svc[8:] if svc.lower().startswith("service:") else svc
        display = display.strip()
        if display and display not in top_names:
            top_names.append(display)
        if len(top_names) >= 2:
            break
    if not top_names:
        return cid, services
    return f"{cid} · {', '.join(top_names)}", services

def _serialize_topology(G: nx.MultiDiGraph, heat: dict, kg_degraded: bool, days: int, com_list: list) -> dict[str, Any]:
    nodes_out = []
    for n in G.nodes:
        d = dict(G.nodes[n])
        d["id"] = n
        d["heat"] = heat.get(n, 0)
        d["degree"] = G.degree(n)
        props = d.pop("props", {})
        d["properties"] = props
        d["label"] = d.get("label") or props.get("title") or props.get("name") or str(n)
        nodes_out.append(d)
        
    edges_out = []
    for u, v, d in G.edges(data=True):
        d_copy = dict(d)
        rel_type = d_copy.pop("type", None) or d_copy.get("rel_type") or "RELATED_TO"
        edges_out.append({
            "id": f"{u}--{rel_type}--{v}", 
            "source": u, 
            "target": v, 
            "rel_type": rel_type,
            "weight": d_copy.get("weight", 1.0),
            "evidence": d_copy.get("evidence", ""),
            "source_event_id": d_copy.get("source_event_id", ""),
            "store_origin": d_copy.get("store_origin", "")
        })
        
    com_out = []
    for i, c in enumerate(com_list):
        label, services = _community_label(G, i, c)
        com_out.append({"id": f"C{i}", "label": label, "node_count": len(c), "services": services, "is_global": False})
    
    com_out.append({"id": "global", "label": "Global / Cross-Service", "node_count": len([n for n in G.nodes if G.nodes[n].get("community_id") == "global"]), "services": ["global"], "is_global": True})

    return {
        "nodes": nodes_out,
        "edges": edges_out,
        "communities": com_out,
        "stats": {
            "node_count": len(nodes_out),
            "edge_count": len(edges_out),
            "community_count": len(com_out),
            "kg_degraded": kg_degraded,
            "cache_hit": False
        },
        "kg_degraded": kg_degraded,
        "days": days,
        "generated_at": time.time()
    }

def build_topology(
    graph_data: dict[str, Any],
    memories: list[dict[str, Any]],
    knowledge: list[dict[str, Any]],
    lessons: list[dict[str, Any]],
    *,
    heat: dict[str, int] | None = None,
    kg_degraded: bool = False,
    days: int = 30,
    include_events: bool = True
) -> dict[str, Any]:
    heat = heat or {}
    G = nx.MultiDiGraph()
    
    _ingest_kg(G, graph_data)
    _ingest_memories(G, memories, include_events)
    
    stopwords = {"service", "system", "general", "unknown", "none", "null", "true", "false", "test", "info", "warn", "error", "data", "node", "event"}
    svc_names = set(n.replace("service:", "") for n in G.nodes if G.nodes[n].get("type") == "Service" and n != "global")
    svc_names = {s for s in svc_names if len(s) >= 4 and s.lower() not in stopwords}
    if svc_names:
        service_re = re.compile(r'\b(' + '|'.join(map(re.escape, svc_names)) + r')\b', re.IGNORECASE)
    else:
        service_re = re.compile(r'(?!)')
        
    _ingest_knowledge(G, knowledge, service_re)
    _bridge_co_occurrence(G)
    _ingest_lessons(G, lessons, service_re)
    
    if not include_events:
        nodes_to_remove = [n for n in G.nodes if G.nodes[n].get("type") in ("Event", "Fix")]
        G.remove_nodes_from(nodes_to_remove)
        
    com_list = _cluster_communities(G)
    return _serialize_topology(G, heat, kg_degraded, days, com_list)

class TopologyCache:
    def __init__(self):
        self._registry_lock = asyncio.Lock()
        self._locks = {}
        self._cache = OrderedDict()
        self._maxsize = 128
        self._build_sem = asyncio.Semaphore(4)
        
    async def get_or_build(
        self,
        cache_key: Any,
        kg_store=None,
        archivist=None,
        *,
        loader: Callable[[], Awaitable[dict]] | None = None,
        cache_degraded: bool = False,
        days: int = 30,
        include_events: bool = True,
        heat: dict[str, int] | None = None,
        kg_data: dict[str, Any] | None = None,
        memories: list[dict[str, Any]] | None = None,
        knowledge: list[dict[str, Any]] | None = None,
        lessons: list[dict[str, Any]] | None = None,
        kg_degraded: bool | None = None
    ) -> dict[str, Any]:
        
        async with self._registry_lock:
            # prune expired >= 30s
            now = time.time()
            keys_to_del = [k for k, v in self._cache.items() if now - v["ts"] >= 30]
            for k in keys_to_del:
                del self._cache[k]
                
            if len(self._locks) > 256:
                stale_locks = [k for k, l in self._locks.items() if k not in self._cache and not l.locked() and not getattr(l, "_waiters", None)]
                for k in stale_locks:
                    del self._locks[k]

            if cache_key not in self._locks:
                self._locks[cache_key] = asyncio.Lock()
            lock = self._locks[cache_key]
            
        async with lock:
            cached = self._cache.get(cache_key)
            if cached and time.time() - cached["ts"] < 30:
                self._cache.move_to_end(cache_key)
                if not getattr(cached["data"], "get", lambda x: False)("kg_degraded") or cache_degraded:
                    return {**cached["data"], "stats": {**cached["data"].get("stats", {}), "cache_hit": True}}
                    
            async with self._build_sem:
                if loader:
                    data = await loader()
                else:
                    if kg_data is None:
                        if kg_store:
                            try:
                                kg_data, fetched_degraded = await kg_store.get_full_graph_with_status(days=days, include_events=include_events)
                                if kg_degraded is None: kg_degraded = fetched_degraded
                            except Exception as e:
                                logger.warning("KG fetch error: %s", e)
                                kg_data = {"entities": [], "relationships": []}
                                if kg_degraded is None: kg_degraded = True
                        else:
                            kg_data = {"entities": [], "relationships": []}
                            if kg_degraded is None: kg_degraded = True
                        
                    if memories is None and archivist:
                        memories = await archivist.list_memories(limit=600)
                    if knowledge is None and archivist:
                        knowledge = await archivist.list_knowledge(limit=600) if hasattr(archivist, "list_knowledge") else []
                    if lessons is None and archivist:
                        lessons = await archivist.list_lessons(limit=600)
                    
                    await asyncio.sleep(0)
                
                    data = await asyncio.to_thread(
                        build_topology,
                        kg_data,
                        memories or [],
                        knowledge or [],
                        lessons or [],
                        heat=heat,
                        kg_degraded=bool(kg_degraded),
                        days=days,
                        include_events=include_events
                    )
                
            if not data.get("kg_degraded") or cache_degraded:
                self._cache[cache_key] = {"ts": time.time(), "data": data}
                if len(self._cache) > self._maxsize:
                    self._cache.popitem(last=False)
                    
            return {**data, "stats": {**data.get("stats", {}), "cache_hit": False}}
