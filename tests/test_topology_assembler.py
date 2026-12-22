# tests/test_topology_assembler.py
import pytest
import sys
import subprocess
from unittest.mock import AsyncMock, patch, MagicMock

def test_topology_assembler_imports_no_agents():
    code = (
        "import sys\n"
        "import src.memory.topology_assembler\n"
        "agents_imported = [m for m in sys.modules if m.startswith('src.agents')]\n"
        "if agents_imported:\n"
        "    print(agents_imported)\n"
        "    sys.exit(1)\n"
        "sys.exit(0)\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, f"Imported agents: {result.stdout}"

@pytest.mark.asyncio
async def test_topology_cache_and_aexit_order():
    from src.memory.topology_assembler import TopologyCache
    from src.memory.knowledge_graph import KnowledgeGraphStore
    
    cache = TopologyCache()
    store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
    store._url = "postgresql://test:5432/kg"
    store._pool = MagicMock()
    store._initialized = True
    
    mock_conn = AsyncMock()
    from datetime import datetime
    mock_conn.fetch.return_value = [
        {"id": "service:a", "type": "Service", "properties": "{}", "last_seen": datetime(2023, 1, 1)},
        {"id": "service:b", "type": "Service", "properties": "{}", "last_seen": datetime(2023, 1, 1)},
        {"from_id": "service:a", "to_id": "service:b", "rel_type": "DEPENDS_ON", "source_event_ids": "[]", "weight": 1, "last_seen": datetime(2023, 1, 1), "direction": "outbound"}
    ]
    mock_cm = AsyncMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
    store._pool.acquire.return_value = mock_cm

    call_order = []

    original_aexit = mock_cm.__aexit__
    async def side_effect_aexit(*args, **kwargs):
        call_order.append("aexit")
        if original_aexit:
            pass # We don't have a real one since it's an AsyncMock
        return False
    mock_cm.__aexit__.side_effect = side_effect_aexit

    with patch("networkx.algorithms.community.louvain_communities") as mock_louvain:
        def side_effect_louvain(*args, **kwargs):
            call_order.append("louvain")
            return [{"service:a"}]
        mock_louvain.side_effect = side_effect_louvain
        
        mock_archivist = AsyncMock()
        mock_archivist.list_lessons.return_value = []
        mock_archivist.get_memory.return_value = None
        
        res1 = await cache.get_or_build("t1", store, mock_archivist)
        res2 = await cache.get_or_build("t1", store, mock_archivist)
        res3 = await cache.get_or_build("t2", store, mock_archivist)
        
        assert call_order == ["aexit", "louvain", "aexit", "louvain"]
        
        assert res1["stats"]["cache_hit"] is False
        assert res2["stats"]["cache_hit"] is True
        assert res1["nodes"] == res2["nodes"]
        assert res1 is not res2

        
        # Test 8 Logic
        from src.memory.topology_assembler import build_topology
        
        graph_data = {
            "entities": [
                {"id": "event:evt-1", "type": "Event"},
                {"id": "event:evt-2", "type": "Event"},
                {"id": "service:darwin-brain", "type": "Service"},
                {"id": "service:other", "type": "Service"},
                {"id": "general", "type": "Service"}
            ],
            "relationships": [
                {"from_id": "event:evt-1", "to_id": "service:darwin-brain", "rel_type": "AFFECTED"},
                {"from_id": "event:evt-2", "to_id": "service:other", "rel_type": "APPLIED_TO"},
                {"from_id": "event:evt-2", "to_id": "event:evt-1", "rel_type": "RESOLVED_BY"}
            ]
        }
        
        memories = [
            {"id": "uuid5", "payload": {"event_id": "evt-1"}, "metadata": {}}
        ]
        
        knowledge = [
            {"scope": "relationship", "source": "service1", "target": "service2"}
        ]
        
        lessons = [
            {
                "id": "les-1",
                "title": "T1",
                "pattern": "some test",
                "anti_pattern": "test",
                "fix_action": "test",
                "keywords": ["test"],
                "event_references": ["evt-1"],
                "related_lesson_ids": ["les-2"]
            },
            {
                "id": "les-2",
                "title": "A lesson about other", # word-boundary token match
                "event_references": [],
                "related_lesson_ids": []
            }
        ]
        
        topo = build_topology(graph_data, memories, knowledge, lessons)
        nodes = {n["id"]: n for n in topo["nodes"]}
        edges = {(e["source"], e["target"]) for e in topo["edges"]}
        assert "event:evt-1" in nodes
        assert nodes["event:evt-1"].get("qdrant_alias") == "memory:uuid5"
        assert "service:darwin-brain" in nodes
        assert "global" in nodes
        
        # 2-hop co-occurrence edge
        assert ("service:other", "service:darwin-brain") in edges or ("service:darwin-brain", "service:other") in edges
        
        # C0 is not global
        c0_nodes = [n["id"] for n in topo["nodes"] if n.get("community") == "C0"]
        assert "global" not in c0_nodes


@pytest.mark.asyncio
async def test_topology_assembler_scrubbing_and_direction():
    from src.memory.topology_assembler import scrub_kg_graph_for_tenant, build_topology
    
    graph_data = {
        "entities": [
            {"id": "service:A", "type": "Service", "properties": "not-a-dict"},
            {"id": "service:B", "type": "Service", "properties": ["list"]}
        ],
        "relationships": []
    }
    
    scrubbed = scrub_kg_graph_for_tenant(graph_data)
    for ent in scrubbed["entities"]:
        assert ent["properties"] == {}
        
    memories = [
        123,
        ["list"]
    ]
    knowledge = [
        123,
        ["invalid"]
    ]
    lessons = [
        123,
        ["invalid"]
    ]
    
    # Should not crash
    topo = build_topology(scrubbed, memories, knowledge, lessons)
    assert topo is not None
    
    # Check deterministic CO_OCCURRENCE
    # Event to multiple Services generates CO_OCCURRENCE between the Services.
    g_data = {
        "entities": [
            {"id": "event:E", "type": "Event"},
            {"id": "service:a", "type": "Service"},
            {"id": "service:b", "type": "Service"}
        ],
        "relationships": [
            {"from_id": "event:E", "to_id": "service:a", "rel_type": "AFFECTED"},
            {"from_id": "event:E", "to_id": "service:b", "rel_type": "AFFECTED"}
        ]
    }
    topo2 = build_topology(g_data, [], [], [])
    edges = [(e["source"], e["target"]) for e in topo2["edges"] if e.get("rel_type") == "CO_OCCURRENCE"]
    assert len(edges) == 1
    # lexicographical sorting: a < b, so source should be service:a
    assert edges[0] == ("service:a", "service:b")

def test_topology_global_only_orphan_regression():
    """T-8 global-only orphan regression: les-orphan stays global, malformed keywords do not crash."""
    from src.memory.topology_assembler import build_topology
    
    graph_data = {"entities": [], "relationships": []}
    lessons = [
        {"id": "les-orphan", "payload": {"title": "L1", "keywords": "not-a-list"}}
    ]
    
    topo = build_topology(graph_data, [], [], lessons)
    
    nodes = topo.get("nodes", [])
    orphan_node = next((n for n in nodes if n["id"] == "lesson:les-orphan"), None)
    assert orphan_node is not None
    assert orphan_node.get("community") == "global"
    
    communities = topo.get("communities", [])
    assert any(c["id"] == "global" for c in communities)
    
    # We do NOT assert that `c.get("neurons", [])` exists because communities don't have a neurons list.


def test_micro_event_fix_pairs_collapse_to_global_and_label_services():
    from src.memory.topology_assembler import build_topology, MAX_NAMED_COMMUNITIES

    entities = [
        {"id": "service:darwin-brain", "type": "Service"},
        {"id": "service:redis", "type": "Service"},
    ]
    relationships = [
        {"from_id": "service:darwin-brain", "to_id": "service:redis", "rel_type": "DEPENDS_ON"},
    ]
    # Give darwin-brain higher degree than redis.
    for i in range(6):
        eid = f"event:hub-{i}"
        entities.append({"id": eid, "type": "Event"})
        relationships.append({"from_id": eid, "to_id": "service:darwin-brain", "rel_type": "AFFECTED"})

    # 60 disconnected 2-node (event, fix) micro-components -> must collapse into global.
    for i in range(60):
        eid = f"event:evt-{i}"
        fid = f"fix:evt-{i}"
        entities.extend([
            {"id": eid, "type": "Event"},
            {"id": fid, "type": "Fix"},
        ])
        relationships.append({"from_id": eid, "to_id": fid, "rel_type": "RESOLVED_BY"})

    # 1 connected 4-node non-service component -> must stay as named community with fallback label.
    for i in range(4):
        entities.append({"id": f"event:quad-{i}", "type": "Event"})
    for i in range(3):
        relationships.append({"from_id": f"event:quad-{i}", "to_id": f"event:quad-{i+1}", "rel_type": "RELATED_TO"})

    # 1 connected 3-node non-service component -> must collapse into global (< 4 nodes, no Service).
    for i in range(3):
        entities.append({"id": f"event:tri-{i}", "type": "Event"})
    relationships.extend([
        {"from_id": "event:tri-0", "to_id": "event:tri-1", "rel_type": "RELATED_TO"},
        {"from_id": "event:tri-1", "to_id": "event:tri-2", "rel_type": "RELATED_TO"},
    ])

    topo = build_topology({"entities": entities, "relationships": relationships}, [], [], [])
    communities = topo["communities"]
    com_by_id = {c["id"]: c for c in communities}
    nodes_by_id = {n["id"]: n for n in topo["nodes"]}

    assert len(communities) <= MAX_NAMED_COMMUNITIES + 1
    assert set(com_by_id.keys()) == {"C0", "C1", "global"}

    c0 = com_by_id["C0"]
    assert c0["is_global"] is False
    assert c0["label"] == "C0 · darwin-brain, redis"
    assert c0["services"] == ["service:darwin-brain", "service:redis"]
    assert nodes_by_id["service:darwin-brain"]["community"] == "C0"

    c1 = com_by_id["C1"]
    assert c1["is_global"] is False
    assert c1["label"] == "C1"
    assert c1["node_count"] == 4

    gl = com_by_id["global"]
    assert gl["is_global"] is True
    assert gl["label"] == "Global / Cross-Service"
    assert gl["node_count"] == 60 * 2 + 3
    assert nodes_by_id["event:evt-0"]["community"] == "global"
    assert nodes_by_id["fix:evt-0"]["community_id"] == "global"
    assert nodes_by_id["event:tri-0"]["community"] == "global"


def test_max_named_communities_capped_at_12_and_tail_folded_to_global():
    from src.memory.topology_assembler import build_topology, MAX_NAMED_COMMUNITIES

    entities = []
    relationships = []
    # 16 disjoint service communities with strictly increasing sizes.
    for i in range(16):
        svc = f"service:svc-{i:02d}"
        entities.append({"id": svc, "type": "Service"})
        for j in range(i + 1):
            eid = f"event:s{i}-e{j}"
            entities.append({"id": eid, "type": "Event"})
            relationships.append({"from_id": eid, "to_id": svc, "rel_type": "AFFECTED"})

    # Add 50 micro 2-node (event, fix) pairs.
    for i in range(50):
        entities.extend([
            {"id": f"event:m-{i}", "type": "Event"},
            {"id": f"fix:m-{i}", "type": "Fix"},
        ])
        relationships.append({"from_id": f"event:m-{i}", "to_id": f"fix:m-{i}", "rel_type": "RESOLVED_BY"})

    topo = build_topology({"entities": entities, "relationships": relationships}, [], [], [])
    communities = topo["communities"]
    com_by_id = {c["id"]: c for c in communities}
    nodes_by_id = {n["id"]: n for n in topo["nodes"]}

    assert len(communities) == MAX_NAMED_COMMUNITIES + 1
    assert topo["stats"]["community_count"] == 13
    assert com_by_id["C0"]["label"] == "C0 · svc-15"
    assert com_by_id["C11"]["label"] == "C11 · svc-04"
    assert com_by_id["global"]["is_global"] is True
    assert com_by_id["global"]["label"] == "Global / Cross-Service"

    # Tail 4 service communities (svc-00..svc-03) + 50 micro pairs folded to global.
    for tail_idx in range(4):
        assert nodes_by_id[f"service:svc-{tail_idx:02d}"]["community"] == "global"
        assert nodes_by_id[f"service:svc-{tail_idx:02d}"]["community_id"] == "global"
    assert nodes_by_id["event:m-0"]["community"] == "global"
    assert nodes_by_id["fix:m-49"]["community_id"] == "global"
    expected_global_nodes = sum(i + 2 for i in range(4)) + 50 * 2
    assert com_by_id["global"]["node_count"] == expected_global_nodes


def test_build_topology_include_events_false_drops_events_and_fixes():
    from src.memory.topology_assembler import build_topology

    graph_data = {
        "entities": [
            {"id": "event:evt-1", "type": "Event"},
            {"id": "fix:evt-1:restart", "type": "Fix"},
            {"id": "event:evt-orphan", "type": "Event"},
            {"id": "fix:evt-orphan", "type": "Fix"},
            {"id": "service:alpha", "type": "Service"},
            {"id": "service:beta", "type": "Service"},
        ],
        "relationships": [
            {"from_id": "event:evt-1", "to_id": "fix:evt-1:restart", "rel_type": "RESOLVED_BY"},
            {"from_id": "fix:evt-1:restart", "to_id": "service:alpha", "rel_type": "APPLIED_TO"},
            {"from_id": "event:evt-1", "to_id": "service:beta", "rel_type": "AFFECTED"},
            {"from_id": "event:evt-orphan", "to_id": "fix:evt-orphan", "rel_type": "RESOLVED_BY"},
        ],
    }
    memories = [
        {"id": "mem-1", "payload": {"event_id": "evt-mem-1", "service": "gamma"}},
    ]

    topo = build_topology(graph_data, memories, [], [], include_events=False)
    nodes = topo["nodes"]
    global_com = next(c for c in topo["communities"] if c["id"] == "global")

    assert all(n.get("type") not in ("Event", "Fix") for n in nodes)
    assert all(not n["id"].startswith(("event:", "fix:", "memory:")) for n in nodes)
    assert topo["stats"]["node_count"] == len(nodes)
    assert global_com["node_count"] == sum(1 for n in nodes if n.get("community") == "global")

    co_occ = [
        (e["source"], e["target"])
        for e in topo["edges"]
        if e.get("rel_type") == "CO_OCCURRENCE"
    ]
    assert co_occ == [("service:alpha", "service:beta")]


def test_cluster_communities_tie_break_order():
    import networkx as nx
    from src.memory.topology_assembler import _cluster_communities

    G = nx.MultiDiGraph()

    def _add_cluster(nodes_with_types):
        ids = [nid for nid, _ in nodes_with_types]
        for nid, ntype in nodes_with_types:
            G.add_node(nid, type=ntype)
        for i in range(len(ids) - 1):
            G.add_edge(ids[i], ids[i + 1], rel_type="RELATED_TO")
        return set(ids)

    # All 4 clusters have equal size (4); vary service_count and min(id).
    c_zero_svc = _add_cluster([
        ("event:m-0", "Event"), ("event:m-1", "Event"),
        ("event:m-2", "Event"), ("event:m-3", "Event"),
    ])
    c_one_svc = _add_cluster([
        ("event:z-0", "Event"), ("event:z-1", "Event"),
        ("event:z-2", "Event"), ("service:svc-a", "Service"),
    ])
    c_two_svc_b = _add_cluster([
        ("event:b-0", "Event"), ("event:b-1", "Event"),
        ("service:svc-b1", "Service"), ("service:svc-b2", "Service"),
    ])
    c_two_svc_a = _add_cluster([
        ("event:a-0", "Event"), ("event:a-1", "Event"),
        ("service:svc-c1", "Service"), ("service:svc-c2", "Service"),
    ])

    with patch(
        "networkx.algorithms.community.louvain_communities",
        return_value=[c_zero_svc, c_one_svc, c_two_svc_b, c_two_svc_a],
    ):
        com_list = _cluster_communities(G)

    assert com_list == [c_two_svc_a, c_two_svc_b, c_one_svc, c_zero_svc]
    assert G.nodes["event:a-0"]["community"] == "C0"
    assert G.nodes["event:b-0"]["community"] == "C1"
    assert G.nodes["event:z-0"]["community"] == "C2"
    assert G.nodes["event:m-0"]["community"] == "C3"
