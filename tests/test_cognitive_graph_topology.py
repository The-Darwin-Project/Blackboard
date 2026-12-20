import pytest
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.routes.cognitive_graph import _topo_cache

class MockUser:
    def __init__(self, is_admin=False, iam_degraded=False, team_memberships=None):
        self.email = "u1@test.com"
        self.roles = []
        self.team_memberships = team_memberships or []
        self.is_platform_admin = is_admin
        self.iam_degraded = iam_degraded
        self.break_glass_eligible = False

class TestCognitiveGraphRoutes:
    def test_topology_auth_off(self):
        from src.main import app

        mock_archivist = AsyncMock()
        mock_archivist.list_lessons = AsyncMock(return_value=[])
        mock_archivist.list_memories = AsyncMock(return_value=[])
        mock_archivist.list_knowledge = AsyncMock(return_value=[])

        mock_store = AsyncMock()
        mock_store.get_full_graph_with_status = AsyncMock(return_value=({
            "entities": [{"id": "event:evt-1", "type": "Event", "properties": {"summary": "s"}}, {"id": "service:A", "type": "Service", "properties": {"summary": "s"}}], 
            "relationships": [{"from_id": "event:evt-1", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev", "source_event_id": "evt-1", "source_event_ids": ["evt-1"]}]
        }, False))

        with patch("src.routes.cognitive_graph.is_auth_enabled", return_value=False), \
             patch("src.routes.cognitive_graph.get_kg_store", new=AsyncMock(return_value=mock_store)) as mock_get_store, \
             patch("src.routes.cognitive_graph.get_archivist", new=AsyncMock(return_value=mock_archivist)), \
             patch("src.routes.cognitive_graph.get_pulse_tracker", new=AsyncMock(return_value=None)):
            
            client = TestClient(app)
            res = client.get("/api/cognitive-graph/topology")
            
            assert res.status_code == 200
            data = res.json()
            assert "communities" in data
            assert data.get("stats", {}).get("kg_degraded") is True
            mock_get_store.assert_not_called()

    def test_topology_auth_on(self):
        from src.main import app
        _topo_cache._cache.clear()
        
        mock_store = AsyncMock()
        mock_store.get_full_graph_with_status = AsyncMock(return_value=({
            "entities": [
                {"id": "event:evt-1", "type": "Event", "properties": {"summary": "s", "description": "d"}},
                {"id": "event:evt-2", "type": "Event", "properties": {"summary": "s2", "description": "d2"}},
                {"id": "service:A", "type": "Service", "properties": {"summary": "s", "description": "d"}}
            ], 
            "relationships": [
                {"from_id": "event:evt-1", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev", "source_event_id": "evt-1", "source_event_ids": ["evt-1"]},
                {"from_id": "event:evt-2", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev2", "source_event_id": "evt-2"}
            ]
        }, False))

        mock_archivist = AsyncMock()
        mock_archivist.list_lessons = AsyncMock(return_value=[
            {"id": "les1", "payload": {"title": "L1", "source_team_id": "team1"}},
            {"id": "les2", "payload": {"title": "L2", "source_team_id": "team2"}},
        ])
        mock_archivist.list_memories = AsyncMock(return_value=[
            {"id": "mem1", "payload": {"event_id": "evt-1", "team_id": "team1"}},
            {"id": "mem2", "payload": {"event_id": "evt-2", "team_id": "team2"}},
        ])
        mock_archivist.list_knowledge = AsyncMock(return_value=[])
        
        with patch("src.routes.cognitive_graph.is_auth_enabled", return_value=True), \
             patch("src.routes.cognitive_graph.get_kg_store", new=AsyncMock(return_value=mock_store)), \
             patch("src.routes.cognitive_graph.get_archivist", new=AsyncMock(return_value=mock_archivist)), \
             patch("src.routes.cognitive_graph.get_pulse_tracker", new=AsyncMock(return_value=None)), \
             patch("src.routes.cognitive_graph.is_tenant_iam_active", return_value=True), \
             patch("src.routes.tenant_http_helpers.is_tenant_iam_active", return_value=True):
            
            from src.routes.cognitive_graph import require_authenticated_if_enabled
            
            try:
                # 1. Platform Admin - sees full PG data
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=True)
                client = TestClient(app)
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                data_admin = res.json()
                assert any(e.get("evidence") == "ev" for e in data_admin.get("edges", []))
                assert any(n["id"] == "event:evt-1" for n in data_admin.get("nodes", []))
                assert any(n["id"] == "event:evt-2" for n in data_admin.get("nodes", []))
                
                # 2. Non-admin - PG properties scrubbed, but Event properties intact if visible (A14)
                _topo_cache._cache.clear()
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, team_memberships=[type("M", (), {"team_slug": "team1", "role": "member"})()])
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                data_non_admin = res.json()
                
                nodes1 = data_non_admin.get("nodes", [])
                assert any(n["id"] == "event:evt-1" for n in nodes1)
                assert not any(n["id"] == "event:evt-2" for n in nodes1)
                
                # evt-1 is visible, so evidence is kept
                assert any(e.get("evidence") == "ev" for e in data_non_admin.get("edges", []))
                assert not any(e.get("evidence") == "ev2" for e in data_non_admin.get("edges", []))

                assert any(n["id"] == "lesson:les1" for n in nodes1) # A4
                assert not any(n["id"] == "lesson:les2" for n in nodes1) # A4

                for n in data_non_admin.get("nodes", []):
                    if n["id"] == "service:A":
                        assert not n.get("properties", {}).get("description")
                        assert not n.get("properties", {}).get("summary")

                # 3. Non-admin other team (caching isolation)
                _topo_cache._cache.clear()
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, team_memberships=[type("M", (), {"team_slug": "team2", "role": "member"})()])
                res = client.get("/api/cognitive-graph/topology", )
                assert res.status_code == 200
                data2 = res.json()
                nodes2 = data2.get("nodes", [])
                assert not any(n["id"] == "event:evt-1" for n in nodes2)
                assert any(n["id"] == "event:evt-2" for n in nodes2)
                
                cache_keys = list(_topo_cache._cache.keys())
                assert cache_keys[0][2] == 30 # days
                assert mock_store.get_full_graph_with_status.call_count == 3
                
                # 4. iam_degraded non-admin -> kg_degraded True
                _topo_cache._cache.clear()
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, iam_degraded=True)
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                assert res.json().get("stats", {}).get("kg_degraded") is True
                
                # 5. store None -> 200 kg_degraded True
                _topo_cache._cache.clear()
                with patch("src.routes.cognitive_graph.get_kg_store", new=AsyncMock(return_value=None)):
                    app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, team_memberships=[type("M", (), {"team_slug": "team3", "role": "member"})()])
                    res2 = client.get("/api/cognitive-graph/topology?days=7")
                    assert res2.status_code == 200
                    assert res2.json().get("stats", {}).get("kg_degraded") is True
                
                # 6. break_glass_eligible=True bypassing (A11)
                _topo_cache._cache.clear()
                u_bg = MockUser(is_admin=False, iam_degraded=True, team_memberships=[])
                u_bg.break_glass_eligible = True
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: u_bg
                res3 = client.get("/api/cognitive-graph/topology")
                assert res3.status_code == 200
                data_bg = res3.json()
                assert any(n["id"] == "event:evt-1" for n in data_bg.get("nodes", []))
                assert any(n["id"] == "event:evt-2" for n in data_bg.get("nodes", []))
                assert not data_bg.get("stats", {}).get("kg_degraded")
            finally:
                app.dependency_overrides.clear()

    def test_topology_collapses_micro_pairs_and_labels_communities(self):
        from src.main import app
        _topo_cache._cache.clear()

        entities = [{"id": "service:alpha", "type": "Service", "properties": {}}]
        relationships = []
        for i in range(4):
            eid = f"event:alpha-{i}"
            entities.append({"id": eid, "type": "Event", "properties": {}})
            relationships.append({"from_id": eid, "to_id": "service:alpha", "rel_type": "AFFECTED", "source_event_id": f"alpha-{i}"})
        for i in range(55):
            entities.extend([
                {"id": f"event:micro-{i}", "type": "Event", "properties": {}},
                {"id": f"fix:micro-{i}", "type": "Fix", "properties": {}},
            ])
            relationships.append({"from_id": f"event:micro-{i}", "to_id": f"fix:micro-{i}", "rel_type": "RESOLVED_BY", "source_event_id": f"micro-{i}"})

        mock_store = AsyncMock()
        mock_store.get_full_graph_with_status = AsyncMock(return_value=({"entities": entities, "relationships": relationships}, False))

        mock_archivist = AsyncMock()
        mock_archivist.list_lessons = AsyncMock(return_value=[])
        mock_archivist.list_memories = AsyncMock(return_value=[])
        mock_archivist.list_knowledge = AsyncMock(return_value=[])

        with patch("src.routes.cognitive_graph.is_auth_enabled", return_value=True), \
             patch("src.routes.cognitive_graph.get_kg_store", new=AsyncMock(return_value=mock_store)), \
             patch("src.routes.cognitive_graph.get_archivist", new=AsyncMock(return_value=mock_archivist)), \
             patch("src.routes.cognitive_graph.get_pulse_tracker", new=AsyncMock(return_value=None)), \
             patch("src.routes.cognitive_graph.is_tenant_iam_active", return_value=True), \
             patch("src.routes.tenant_http_helpers.is_tenant_iam_active", return_value=True):
            from src.routes.cognitive_graph import require_authenticated_if_enabled
            try:
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=True)
                client = TestClient(app)
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                data = res.json()
                communities = data["communities"]
                com_by_id = {c["id"]: c for c in communities}
                assert len(communities) <= 13
                assert com_by_id["C0"]["label"] == "C0 · alpha"
                assert com_by_id["global"]["is_global"] is True
                assert com_by_id["global"]["label"] == "Global / Cross-Service"
                assert com_by_id["global"]["node_count"] == 110
            finally:
                app.dependency_overrides.clear()

    def test_graph_endpoint(self):
        from src.routes.knowledge_graph_api import router as kg_router
        
        app = FastAPI()
        app.include_router(kg_router)
        
        mock_store = AsyncMock()
        mock_store.get_full_graph_with_status = AsyncMock(return_value=({
            "entities": [{"id": "event:evt-1", "type": "Event", "properties": {"summary": "s", "description": "d"}}, {"id": "service:A", "type": "Service", "properties": {"summary": "s", "description": "d"}}], 
            "relationships": [{"from_id": "event:evt-1", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev", "source_event_id": "evt-1", "source_event_ids": ["evt-1"]}]
        }, False))

        with patch("src.routes.knowledge_graph_api.get_kg_store", new=AsyncMock(return_value=mock_store)), \
             patch("src.routes.knowledge_graph_api.is_tenant_iam_active", return_value=True), \
             patch("src.routes.tenant_http_helpers.is_tenant_iam_active", return_value=True):
             
            from src.routes.knowledge_graph_api import require_authenticated_if_enabled
            
            try:
                # 1. Admin
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=True)
                client = TestClient(app)
                
                res = client.get("/api/knowledge-graph/graph?days=30&include_events=true")
                assert res.status_code == 200
                data_admin = res.json()
                assert any(n["id"] == "event:evt-1" for n in data_admin.get("entities", []))
                assert any(e.get("evidence") == "ev" for e in data_admin.get("relationships", []))

                # 2. Specific args
                res = client.get("/api/knowledge-graph/graph?days=14&include_events=false&entity_type=Service")
                assert res.status_code == 200
                mock_store.get_full_graph_with_status.assert_called_with(days=14, include_events=False, entity_types=["Service"])
                
                # 3. Bad entity_type returns 422
                res = client.get("/api/knowledge-graph/graph?entity_type=bad-type")
                assert res.status_code == 422

                # 4. Non-admin normal
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False)
                res = client.get("/api/knowledge-graph/graph?days=30")
                assert res.status_code == 200
                data_non_admin = res.json()
                assert not any(n["id"] == "event:evt-1" for n in data_non_admin.get("entities", []))
                assert not any(e.get("evidence") == "ev" for e in data_non_admin.get("relationships", []))
                for n in data_non_admin.get("entities", []):
                    if n["id"] == "service:A":
                        assert not n.get("properties", {}).get("description")
                        assert not n.get("properties", {}).get("summary")

                # 5. iam_degraded non-admin -> empty
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, iam_degraded=True)
                res = client.get("/api/knowledge-graph/graph?days=30")
                assert res.status_code == 200
                assert res.json() == {"entities": [], "relationships": [], "days": 30, "kg_degraded": False}

                # 5b. store=None fail open
                with patch("src.routes.knowledge_graph_api.get_kg_store", new=AsyncMock(return_value=None)):
                    res2 = client.get("/api/knowledge-graph/graph?days=30")
                    assert res2.status_code == 200
                    assert res2.json() == {"entities": [], "relationships": [], "days": 30}
            finally:
                app.dependency_overrides.clear()
