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
        mock_store.get_full_graph = AsyncMock(return_value={
            "entities": [{"id": "event:evt-1", "type": "Event", "properties": {"summary": "s"}}, {"id": "service:A", "type": "Service", "properties": {"summary": "s"}}], 
            "relationships": [{"from_id": "event:evt-1", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev", "source_event_id": "evt-1", "source_event_ids": ["evt-1"]}]
        })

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
        mock_store.get_full_graph = AsyncMock(return_value={
            "entities": [
                {"id": "event:evt-1", "type": "Event", "properties": {"summary": "s", "description": "d"}},
                {"id": "service:A", "type": "Service", "properties": {"summary": "s", "description": "d"}}
            ], 
            "relationships": [{"from_id": "event:evt-1", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev", "source_event_id": "evt-1", "source_event_ids": ["evt-1"]}]
        })

        mock_archivist = AsyncMock()
        mock_archivist.list_lessons = AsyncMock(return_value=[])
        mock_archivist.list_memories = AsyncMock(return_value=[])
        mock_archivist.list_knowledge = AsyncMock(return_value=[])
        
        with patch("src.routes.cognitive_graph.is_auth_enabled", return_value=True), \
             patch("src.routes.cognitive_graph.get_kg_store", new=AsyncMock(return_value=mock_store)), \
             patch("src.routes.cognitive_graph.get_archivist", new=AsyncMock(return_value=mock_archivist)), \
             patch("src.routes.cognitive_graph.get_pulse_tracker", new=AsyncMock(return_value=None)), \
             patch("src.routes.cognitive_graph.is_tenant_iam_active", return_value=True):
            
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
                
                # 2. Non-admin - PG properties scrubbed, but Event properties intact if visible
                _topo_cache._cache.clear()
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, team_memberships=[type("M", (), {"team_slug": "team1"})()])
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                data_non_admin = res.json()
                assert not any(e.get("evidence") == "ev" for e in data_non_admin.get("edges", []))
                for e in data_non_admin.get("edges", []):
                    assert "source_event_id" not in e
                    assert "source_event_ids" not in e
                for n in data_non_admin.get("nodes", []):
                    if n["id"] == "service:A":
                        assert not n.get("properties", {}).get("description")
                        assert not n.get("properties", {}).get("summary")

                # 3. Non-admin other team (caching isolation)
                _topo_cache._cache.clear()
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, team_memberships=[type("M", (), {"team_slug": "team2"})()])
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                assert mock_store.get_full_graph.call_count == 3
                
                # 4. iam_degraded non-admin -> kg_degraded True
                _topo_cache._cache.clear()
                app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, iam_degraded=True)
                res = client.get("/api/cognitive-graph/topology")
                assert res.status_code == 200
                assert res.json().get("stats", {}).get("kg_degraded") is True
                
                # 5. store None -> 200 kg_degraded True
                _topo_cache._cache.clear()
                with patch("src.routes.cognitive_graph.get_kg_store", new=AsyncMock(return_value=None)):
                    app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser(is_admin=False, team_memberships=[type("M", (), {"team_slug": "team3"})()])
                    res2 = client.get("/api/cognitive-graph/topology?days=7")
                    assert res2.status_code == 200
                    assert res2.json().get("stats", {}).get("kg_degraded") is True
            finally:
                app.dependency_overrides.clear()

    def test_graph_endpoint(self):
        from src.routes.knowledge_graph_api import router as kg_router
        
        app = FastAPI()
        app.include_router(kg_router)
        
        mock_store = AsyncMock()
        mock_store.get_full_graph = AsyncMock(return_value={
            "entities": [{"id": "event:evt-1", "type": "Event", "properties": {"summary": "s", "description": "d"}}, {"id": "service:A", "type": "Service", "properties": {"summary": "s", "description": "d"}}], 
            "relationships": [{"from_id": "event:evt-1", "to_id": "service:A", "rel_type": "AFFECTED", "evidence": "ev", "source_event_id": "evt-1", "source_event_ids": ["evt-1"]}]
        })

        with patch("src.routes.knowledge_graph_api.get_kg_store", new=AsyncMock(return_value=mock_store)), \
             patch("src.routes.knowledge_graph_api.is_tenant_iam_active", return_value=True), \
             patch("src.routes.knowledge_graph_api.is_auth_enabled", return_value=True):
             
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
                mock_store.get_full_graph.assert_called_with(days=14, include_events=False, entity_types=["Service"])
                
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
                assert res.json() == {"entities": [], "relationships": [], "days": 30}

                # 5b. store=None fail open
                with patch("src.routes.knowledge_graph_api.get_kg_store", new=AsyncMock(return_value=None)):
                    res2 = client.get("/api/knowledge-graph/graph?days=30")
                    assert res2.status_code == 200
                    assert res2.json() == {"entities": [], "relationships": [], "days": 30}
            finally:
                app.dependency_overrides.clear()
