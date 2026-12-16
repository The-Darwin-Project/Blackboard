# tests/test_cognitive_graph_topology.py
import pytest
from unittest.mock import AsyncMock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

class TestCognitiveGraphRoutes:
    def test_topology_auth_off(self):
        from src.main import app

        mock_archivist = AsyncMock()
        mock_archivist.list_lessons = AsyncMock(return_value=[])
        mock_archivist.list_memories = AsyncMock(return_value=[])
        mock_archivist.list_knowledge = AsyncMock(return_value=[])

        with patch("src.auth.is_auth_enabled", return_value=False), \
             patch("src.dependencies.get_kg_store") as mock_get_store, \
             patch("src.dependencies.get_archivist", return_value=mock_archivist), \
             patch("src.dependencies.get_pulse_tracker", return_value=None):
            
            client = TestClient(app)
            res = client.get("/api/cognitive-graph/topology")
            
            assert res.status_code == 200
            data = res.json()
            assert data["kg_degraded"] is True

    def test_topology_auth_on(self):
        from src.main import app
        
        mock_store = AsyncMock()
        mock_store.get_full_graph = AsyncMock(return_value={"entities": [], "relationships": []})

        mock_archivist = AsyncMock()
        mock_archivist.list_lessons = AsyncMock(return_value=[])
        mock_archivist.list_memories = AsyncMock(return_value=[])
        mock_archivist.list_knowledge = AsyncMock(return_value=[])
        
        class MockUser:
            email = "u1@test.com"
            roles = []
            team_memberships = []
            is_platform_admin = False
            iam_degraded = False
            break_glass_eligible = False

        with patch("src.auth.is_auth_enabled", return_value=True), \
             patch("src.dependencies.get_kg_store", return_value=mock_store), \
             patch("src.dependencies.get_archivist", return_value=mock_archivist), \
             patch("src.dependencies.get_pulse_tracker", return_value=None), \
             patch("src.auth.is_tenant_iam_active", return_value=True, create=True), \
             patch("src.auth.filter_items_for_request", create=True) as mock_filter, \
             patch("src.auth.require_authenticated_if_enabled", return_value=MockUser()):
            
            from src.auth import require_authenticated_if_enabled
            app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser()
            
            mock_filter.return_value = []
            client = TestClient(app)
            res = client.get("/api/cognitive-graph/topology")
            
            assert res.status_code == 200
            data = res.json()
            assert data["kg_degraded"] is False
            
            # Now test fail-open when store is None
            with patch("src.dependencies.get_kg_store", return_value=None):
                res2 = client.get("/api/cognitive-graph/topology")
                assert res2.status_code == 200
                assert res2.json()["kg_degraded"] is True
                
            app.dependency_overrides.clear()

    def test_graph_endpoint(self):
        from src.routes.knowledge_graph_api import router as kg_router
        
        app = FastAPI()
        app.include_router(kg_router, prefix="/api/knowledge-graph")
        
        mock_store = AsyncMock()
        mock_store.get_full_graph = AsyncMock(return_value={"entities": [], "relationships": []})

        class MockUser:
            email = "u1@test.com"
            roles = []
            team_memberships = []
            is_platform_admin = False
            iam_degraded = False
            break_glass_eligible = False

        with patch("src.dependencies.get_kg_store", return_value=mock_store), \
             patch("src.auth.is_auth_enabled", return_value=True), \
             patch("src.auth.require_authenticated_if_enabled", return_value=MockUser()):
             
            from src.auth import require_authenticated_if_enabled
            app.dependency_overrides[require_authenticated_if_enabled] = lambda: MockUser()
            
            client = TestClient(app)
            res = client.get("/api/knowledge-graph/graph?days=30&include_events=true")
            assert res.status_code == 200
            data = res.json()
            assert data == {"entities": [], "relationships": [], "days": 30}

            # Test fail open
            with patch("src.dependencies.get_kg_store", return_value=None):
                res2 = client.get("/api/knowledge-graph/graph?days=30")
                assert res2.status_code == 200
                assert res2.json() == {"entities": [], "relationships": [], "days": 30}
            
            app.dependency_overrides.clear()
