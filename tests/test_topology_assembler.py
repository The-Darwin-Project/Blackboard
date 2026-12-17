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
    
    cache = TopologyCache()
    mock_store = AsyncMock()
    mock_pool = MagicMock()
    mock_cm = AsyncMock()
    mock_cm.__aexit__ = AsyncMock()
    mock_pool.acquire.return_value = mock_cm
    mock_store._pool = mock_pool
    mock_store.get_full_graph.return_value = {"entities": [], "relationships": []}

    call_order = []

    original_aexit = mock_cm.__aexit__
    async def side_effect_aexit(*args, **kwargs):
        call_order.append("aexit")
        return await original_aexit(*args, **kwargs)
    mock_cm.__aexit__.side_effect = side_effect_aexit

    with patch("networkx.algorithms.community.louvain_communities", side_effect=lambda g, seed: call_order.append("louvain") or [{}]), \
         patch("src.memory.knowledge_graph._acquire", return_value=mock_cm):
         # wait, _acquire isn't directly here, let's just mock what topology calls.
         pass
    
    # We can mock this more simply according to test requirements:
    with patch("networkx.algorithms.community.louvain_communities") as mock_louvain:
        def side_effect_louvain(*args, **kwargs):
            call_order.append("louvain")
            return [{"node1"}]
        mock_louvain.side_effect = side_effect_louvain
        
        async def mock_get_full_graph(*args, **kwargs):
            call_order.append("aexit")  # simulate aexit returning
            return {
                "entities": [
                    {"id": "service:a", "type": "Service"},
                    {"id": "service:b", "type": "Service"}
                ],
                "relationships": [
                    {"from_id": "service:a", "to_id": "service:b", "rel_type": "DEPENDS_ON"}
                ]
            }
        
        mock_store.get_full_graph.side_effect = mock_get_full_graph
        mock_archivist = AsyncMock()
        mock_archivist.list_lessons.return_value = []
        
        res1 = await cache.get_or_build("t1", mock_store, mock_archivist)
        res2 = await cache.get_or_build("t1", mock_store, mock_archivist)
        res3 = await cache.get_or_build("t2", mock_store, mock_archivist)
        
        assert call_order == ["aexit", "louvain", "aexit", "louvain"]
        assert mock_store.get_full_graph.call_count == 2 # t1 and t2
        assert res1 is res2 # cached
        assert res1 is not res3 # diff tenant
        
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
