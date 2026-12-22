# tests/test_knowledge_graph.py
# @ai-rules:
# 1. [Purpose]: Tests for KnowledgeGraphStore adapter (src/memory/knowledge_graph.py).
# 2. [Pattern]: pytest + pytest-asyncio. AsyncMock for asyncpg pool/connection.
# 3. [Constraint]: All KG methods are fail-open — never raise, return None/False/empty on failure.
"""
Tests for KnowledgeGraphStore — the Postgres adjacency table adapter.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
class TestUpsertEntities:
    """T-1, T-2, T-3: upsert_entities behavior."""

    async def test_upsert_creates_rows(self):
        """T-1: Upsert executes INSERT ON CONFLICT for entities and relationships."""
        from src.memory.knowledge_graph import KnowledgeGraphStore

        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True

        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = None
        mock_conn.fetch.return_value = []
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        entities = [
            {"type": "Service", "id": "service:darwin-brain", "properties": {"version": "1.0"}},
            {"type": "Event", "id": "event:evt-abc12345", "properties": {"domain": "complicated"}},
        ]
        relationships = [
            {
                "from_type": "Event",
                "from_id": "event:evt-abc12345",
                "rel_type": "AFFECTED",
                "to_type": "Service",
                "to_id": "service:darwin-brain",
                "evidence": "found it",
                "source_event_id": "evt-1"
            },
        ]

        await store.upsert_entities(entities, relationships)

        assert mock_conn.execute.call_count >= 3  # 2 entities + 1 relationship
        
        rel_call = [c for c in mock_conn.execute.call_args_list if "kg_relationships" in c.args[0]][0]
        sql = rel_call.args[0]
        assert "ON CONFLICT" in sql
        assert "? $7::text" in sql
        assert "|| to_jsonb($7::text)" in sql
        assert "to_jsonb($7::text)" in sql
        assert "evidence = " in sql
        assert "source_event_id =" in sql
        
        ent_call = [c for c in mock_conn.execute.call_args_list if "kg_entities" in c.args[0]][0]
        sql = ent_call.args[0]
        assert "COALESCE(kg_entities.properties, '{}'::jsonb) || $3::jsonb" in sql
        assert "summary = COALESCE(NULLIF($4, ''), kg_entities.summary)" in sql

    async def test_upsert_pydantic_like(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True
        
        class MockEntity:
            def __init__(self, id, type, properties):
                self.id = id
                self.type = type
                self.properties = properties
        
        entities = [MockEntity("e1", "Event", {})]
        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = None
        mock_conn.fetch.return_value = []
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        await store.upsert_entities(entities, [])
        assert mock_conn.execute.call_count >= 1


    async def test_upsert_is_idempotent(self):
        """T-2: Same entity twice — ON CONFLICT UPDATE last_seen."""
        from src.memory.knowledge_graph import KnowledgeGraphStore

        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True

        mock_conn = AsyncMock()
        mock_conn.fetchrow.return_value = None
        mock_conn.fetch.return_value = []
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        entity = {"type": "Service", "id": "service:darwin-brain", "properties": {}}
        await store.upsert_entities([entity, entity], [])

        # Each entity gets one INSERT call (ON CONFLICT handles dedup in DB)
        assert mock_conn.execute.call_count == 2
        for call in mock_conn.execute.call_args_list:
            assert "ON CONFLICT" in call.args[0]

    async def test_connection_failure_is_fail_open(self):
        """T-3: Connection error returns None, logs warning, no exception."""
        from src.memory.knowledge_graph import KnowledgeGraphStore

        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = AsyncMock()
        store._initialized = True

        store._pool.acquire.side_effect = ConnectionError("connection refused")

        entities = [{"type": "Service", "id": "service:test", "properties": {}}]
        result = await store.upsert_entities(entities, [])

        assert result is None


@pytest.mark.asyncio
class TestLazyInit:
    """T-4: No connection on construction."""

    async def test_no_connection_on_construction(self):
        """T-4: Constructing the store does NOT create a pool."""
        from src.memory.knowledge_graph import KnowledgeGraphStore

        store = KnowledgeGraphStore(url="postgresql://test:5432/kg")
        assert store._pool is None
        assert store._initialized is False


@pytest.mark.asyncio
class TestHealthCheck:
    """T-5: health_check returns status."""

    async def test_health_check_returns_true_when_connected(self):
        """T-5: Connected Postgres returns True."""
        from src.memory.knowledge_graph import KnowledgeGraphStore

        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value={"ok": 1})
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        result = await store.health_check()
        assert result is True

    async def test_health_check_returns_false_on_failure(self):
        """T-5b: health_check returns False on error."""
        from src.memory.knowledge_graph import KnowledgeGraphStore

        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = AsyncMock()
        store._initialized = True

        store._pool.acquire.side_effect = Exception("connection lost")

        result = await store.health_check()
        assert result is False

@pytest.mark.asyncio
class TestFullGraph:
    async def test_get_full_graph_fail_open(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = AsyncMock()
        store._initialized = True
        store._pool.acquire.side_effect = Exception("fail")
        
        res = await store.get_full_graph()
        assert res == {"entities": [], "relationships": []}

    def test_schema_ddl(self):
        from src.memory.knowledge_graph import _SCHEMA_DDL
        assert "ALTER TABLE kg_entities ADD COLUMN IF NOT EXISTS summary" in _SCHEMA_DDL
        assert "ADD COLUMN IF NOT EXISTS evidence" in _SCHEMA_DDL
        assert "ADD COLUMN IF NOT EXISTS source_event_id" in _SCHEMA_DDL
        assert "ADD COLUMN IF NOT EXISTS source_event_ids" in _SCHEMA_DDL
        assert "ADD COLUMN IF NOT EXISTS weight" in _SCHEMA_DDL

    @pytest.mark.asyncio
    async def test_resolve_service_id(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        
        mock_conn = AsyncMock()
        mock_conn.fetchrow.side_effect = [None, {"entity_id": "service:foo", "rel_count": 3}]
        mock_conn.fetchval.return_value = 3
        
        res = await store._resolve_service_id(mock_conn, "f%o_o\\bar")
        assert res == "service:foo"
        
        call_args = mock_conn.fetchrow.call_args.args
        assert "ESCAPE '\\'" in call_args[0]
        # Should escape % _ \
        assert "\\%" in call_args[1] or "\\_" in call_args[1] or "\\\\" in call_args[1]

    @pytest.mark.asyncio
    async def test_get_full_graph_logic(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True
        
        mock_conn = AsyncMock()
        
        from datetime import datetime
        mock_conn.fetch.side_effect = [
            [{"id": "e1", "type": "Service", "summary": "sum", "properties": '{"k":"v"}', "last_seen": datetime(2023, 1, 1)}],
            [{"from_id": "e1", "to_id": "e2", "rel_type": "CALLS", "evidence": "text", "source_event_id": "evt1", "source_event_ids": '["evt1"]', "weight": 1, "last_seen": datetime(2023, 1, 1)}]
        ]
        
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        res = await store.get_full_graph(days=30, include_events=False)
        
        # Check invalid entity type rejection
        with pytest.raises(ValueError):
            await store.get_full_graph(entity_types=["DROP TABLE"])

        assert len(res["entities"]) == 1
        assert res["entities"][0]["properties"] == {"k": "v"}  # parsed jsonb
        assert res["entities"][0]["last_seen"] == "2023-01-01T00:00:00"
        
        assert len(res["relationships"]) == 1
        assert res["relationships"][0]["source_event_ids"] == ["evt1"]  # parsed jsonb
        
        ent_call = mock_conn.fetch.call_args_list[0]
        assert "type != 'Event'" in ent_call.args[0] # include_events=False
        assert "make_interval(days => $1)" in ent_call.args[0]


    @pytest.mark.asyncio
    async def test_param_count_validation(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True
        
        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = []
        mock_conn.fetchrow.return_value = {"entity_id": "service:a", "properties": {}, "last_seen": "2023-01-01"}
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        await store.list_services(days=7)
        assert len(mock_conn.fetch.call_args.args) == 2 # SQL, $1
        
    @pytest.mark.asyncio
    async def test_query_related_binds_three_params_and_maps_rows(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True
        
        mock_conn = AsyncMock()
        from datetime import datetime
        mock_conn.fetch.return_value = [
            {"id": "e2", "type": "Service", "summary": "s", "properties": '{"k":"v"}', "last_seen": datetime(2023, 1, 1), "rel_type": "CALLS", "direction": "outbound", "weight": 1}
        ]
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        res = await store.query_related("Event", "event:evt-1", days=14)
        
        sql = mock_conn.fetch.call_args.args[0]
        assert sql.count("make_interval(days => $3)") == 2
        assert mock_conn.fetch.call_args.args[1:] == ("Event", "event:evt-1", 14)
        assert len(res) == 1
        assert res[0]["properties"] == '{"k":"v"}'
        assert res[0]["last_seen"] == datetime(2023, 1, 1)

    @pytest.mark.asyncio
    async def test_query_related_service_resolves_and_fails_open(self):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        store = KnowledgeGraphStore.__new__(KnowledgeGraphStore)
        store._url = "postgresql://test:5432/kg"
        store._pool = MagicMock()
        store._initialized = True
        
        mock_conn = AsyncMock()
        mock_conn.fetch.side_effect = RuntimeError("DB down")
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        store._pool.acquire.return_value = mock_cm

        with patch.object(store, "_resolve_service_id", new_callable=AsyncMock) as mock_resolve:
            mock_resolve.return_value = "service:blackboard-resolved"
            
            res = await store.query_related("Service", "service:Blackboard", days=7)
            
            mock_resolve.assert_called_once_with(mock_conn, "service:Blackboard")
            assert mock_conn.fetch.call_args.args[1:] == ("Service", "service:blackboard-resolved", 7)
            assert res == []

