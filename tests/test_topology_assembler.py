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
