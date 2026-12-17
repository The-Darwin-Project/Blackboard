# tests/test_graph_recall.py
# @ai-rules:
# 1. [Purpose]: Tests for graph_recall.get_graph_context (src/agents/graph_recall.py).
# 2. [Pattern]: pytest + pytest-asyncio. AsyncMock for KnowledgeGraphStore methods.
# 3. [Constraint]: All graph recall paths are fail-open — return None on failure, never raise.
# 4. [Gotcha]: Tests written against planned interface, not implementation. May need
#    import path adjustment once the module is created by the code executor.
"""
Tests for graph_recall.get_graph_context — the KG → SI injection bridge.

Validates the contract: service context in → formatted <prior_knowledge> fence
or None. All failure modes return None (fail-open).
"""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_kg_store_stub(query_result: list | None = None, has_entity_result: bool = True):
    """Create a KnowledgeGraphStore-like stub with controllable query_related."""
    store = MagicMock()
    store.query_related = AsyncMock(return_value=query_result or [])
    store.has_entity = AsyncMock(return_value=has_entity_result)
    return store


def _make_related_entities(count: int = 3) -> list[dict]:
    """Generate N related entity rows matching query_related() output shape."""
    entities = []
    for i in range(count):
        entities.append({
            "entity_type": "Event",
            "entity_id": f"event:evt-{i:08x}",
            "properties": {"domain": "complicated", "summary": f"Event {i} summary"},
            "rel_type": "AFFECTED",
        })
    return entities


@pytest.mark.asyncio
class TestGetGraphContextHappyPath:
    """T-R1: get_graph_context returns formatted fence when graph has data."""

    async def test_returns_prior_knowledge_fence_with_entities(self):
        """T-R1: Output contains <prior_knowledge source="knowledge_graph" and entity data."""
        from src.agents.graph_recall import get_graph_context

        entities = _make_related_entities(3)
        store = _make_kg_store_stub(query_result=entities)

        result = await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
            event_source="aligner",
            domain="complicated",
        )

        assert result is not None
        assert '<prior_knowledge source="knowledge_graph"' in result
        assert "event:evt-00000000" in result
        store.query_related.assert_called_once()
        call_args = store.query_related.call_args
        assert call_args[0][0] == "Service"
        assert "kubevirt-plugin" in call_args[0][1]


@pytest.mark.asyncio
class TestGetGraphContextEmpty:
    """T-R2: get_graph_context returns None when graph returns empty."""

    async def test_returns_none_on_empty_graph(self):
        """T-R2: Empty query_related result → None (triggers Qdrant fallback)."""
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub(query_result=[])

        result = await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
        )

        assert result is None


@pytest.mark.asyncio
class TestGetGraphContextTimeout:
    """T-R3: get_graph_context returns None on timeout."""

    async def test_returns_none_on_timeout(self):
        """T-R3: asyncio.TimeoutError → None, does not raise."""
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub()
        store.query_related = AsyncMock(side_effect=asyncio.TimeoutError())

        result = await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
        )

        assert result is None


@pytest.mark.asyncio
class TestGetGraphContextConnectionFailure:
    """T-R4: get_graph_context returns None on KG connection failure."""

    async def test_returns_none_on_connection_error(self):
        """T-R4: Any exception → None (fail-open)."""
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub()
        store.query_related = AsyncMock(side_effect=ConnectionError("connection refused"))

        result = await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
        )

        assert result is None

    async def test_returns_none_on_generic_exception(self):
        """T-R4b: RuntimeError variant → None."""
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub()
        store.query_related = AsyncMock(side_effect=RuntimeError("pool closed"))

        result = await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
        )

        assert result is None


@pytest.mark.asyncio
class TestGetGraphContextOutputCap:
    """T-R5: Output capped at ~8000 chars (~2000 tokens)."""

    async def test_output_truncated_for_many_entities(self):
        """T-R5: Large graph result is truncated to ~8000 chars."""
        from src.agents.graph_recall import get_graph_context

        entities = _make_related_entities(200)
        store = _make_kg_store_stub(query_result=entities)

        result = await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
        )

        assert result is not None
        assert len(result) <= 9000  # ~8000 + fence overhead


@pytest.mark.asyncio
class TestGetGraphContextServiceSkip:
    """T-R6: Service "general" and "system" are skipped."""

    async def test_general_service_returns_none(self):
        """T-R6a: service="general" → None, no KG query made."""
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub(query_result=_make_related_entities(5))

        result = await get_graph_context(
            kg_store=store,
            service="general",
        )

        assert result is None
        store.query_related.assert_not_called()

    async def test_system_service_returns_none(self):
        """T-R6b: service="system" → None, no KG query made."""
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub(query_result=_make_related_entities(5))

        result = await get_graph_context(
            kg_store=store,
            service="system",
        )

        assert result is None
        store.query_related.assert_not_called()

    async def test_none_kg_store_returns_none(self):
        """Edge case: kg_store=None → None, no crash."""
        from src.agents.graph_recall import get_graph_context

        result = await get_graph_context(
            kg_store=None,
            service="kubevirt-plugin",
        )

        assert result is None
@pytest.mark.asyncio
class TestGetGraphContextRecalledOut:
    """T-R7: get_graph_context populates recalled_out collector."""

    async def test_recalled_out_populated_focal_and_1hop(self):
        from src.agents.graph_recall import get_graph_context

        store = _make_kg_store_stub(query_result=[
            {"entity_type": "Event", "entity_id": "event:evt-1", "properties": {"summary": "A"}, "rel_type": "AFFECTED"},
            {"entity_type": "Fix", "entity_id": "fix:fix-1", "properties": {"description": "B"}, "rel_type": "AFFECTED"},
            {"entity_type": "Service", "entity_id": "service:svc-1", "properties": {"name": "svc-1"}, "rel_type": "DEPENDS_ON"},
            {"entity_type": "Event", "entity_id": "event:evt-1", "properties": {"summary": "A"}, "rel_type": "AFFECTED"},
        ])

        recalled = []
        await get_graph_context(
            kg_store=store,
            service="kubevirt-plugin",
            recalled_out=recalled
        )

        assert ("service:kubevirt-plugin", "service") in recalled
        assert ("event:evt-1", "event") in recalled
        assert ("fix:fix-1", "fix") in recalled
        assert ("service:svc-1", "service") in recalled
        assert recalled.count(("event:evt-1", "event")) == 1

    async def test_pre_slice_offset_truncation(self):
        from src.agents.graph_recall import get_graph_context

        events = [{"entity_type": "Event", "entity_id": f"event:evt-{i}", "properties": {"summary": "A" * 200}, "rel_type": "AFFECTED"} for i in range(30)]
        svcs = [
            {"entity_type": "Service", "entity_id": "service:kubevirt-ui", "properties": {"name": "KubeVirt Console UI", "namespace": "openshift-cnv"}, "rel_type": "DEPENDS_ON"},
            {"entity_type": "Service", "entity_id": "service:spacer", "properties": {"name": "spacer", "namespace": "n" * 1000}, "rel_type": "DEPENDS_ON"},
            {"entity_type": "Service", "entity_id": "service:cutoff", "properties": {"name": "cutoff", "namespace": "ns"}, "rel_type": "DEPENDS_ON"},
        ]
        store = _make_kg_store_stub(query_result=events + svcs)

        recalled = []
        await get_graph_context(
            kg_store=store,
            service="focal",
            recalled_out=recalled
        )

        assert ("service:focal", "service") in recalled
        assert ("service:kubevirt-ui", "service") in recalled
        assert ("service:cutoff", "service") not in recalled

    async def test_recalled_out_stays_empty_on_none_result(self):
        from src.agents.graph_recall import get_graph_context

        recalled = []
        await get_graph_context(kg_store=_make_kg_store_stub(), service="general", recalled_out=recalled)
        assert recalled == []

        recalled = []
        await get_graph_context(kg_store=_make_kg_store_stub(query_result=[]), service="focal", recalled_out=recalled)
        assert recalled == []

        store = _make_kg_store_stub()
        store.query_related = AsyncMock(side_effect=asyncio.TimeoutError())
        recalled = []
        await get_graph_context(kg_store=store, service="focal", recalled_out=recalled)
        assert recalled == []

        store = _make_kg_store_stub()
        store.query_related = AsyncMock(side_effect=ConnectionError())
        recalled = []
        await get_graph_context(kg_store=store, service="focal", recalled_out=recalled)
        assert recalled == []

    async def test_sanitization_recalled_out(self):
        from src.agents.graph_recall import get_graph_context
        dirty_entities = [
            {"entity_type": "Event", "entity_id": 12345, "properties": {}, "rel_type": "AFFECTED"},
            {"entity_type": "Event", "entity_id": "   ", "properties": {}, "rel_type": "AFFECTED"},
            {"entity_type": "Event", "entity_id": "<script>\nbad", "properties": {}, "rel_type": "AFFECTED"},
            {"entity_type": "Event", "entity_id": "<\u200bimg src=x>clean", "properties": {}, "rel_type": "AFFECTED"}
        ]
        store = _make_kg_store_stub(query_result=dirty_entities)
        recalled = []
        await get_graph_context(
            kg_store=store,
            service="focal\n<script>",
            recalled_out=recalled
        )
        assert ("event:12345", "event") in recalled
        assert ("event:bad", "event") in recalled
        assert ("event:clean", "event") in recalled
        assert ("service:focal", "service") in recalled
        for e, _ in recalled:
            assert "\n" not in e
            assert "<" not in e
            assert "script" not in e
            assert "img" not in e
            assert "\u200b" not in e
            assert "   " not in e

    async def test_mid_id_truncation_boundary(self):
        import src.agents.graph_recall as gr
        events = [
            {"entity_type": "Event", "entity_id": "event:fitting", "properties": {"summary": "A" * 50}, "rel_type": "AFFECTED"},
            {"entity_type": "Event", "entity_id": "event:trunc-mid", "properties": {"summary": "B" * 50}, "rel_type": "AFFECTED"}
        ]
        store = _make_kg_store_stub(query_result=events)
        recalled = []
        with patch.object(gr, "_MAX_RESULT_CHARS", 150):
            await gr.get_graph_context(
                kg_store=store,
                service="focal",
                recalled_out=recalled
            )
        assert ("event:fitting", "event") in recalled
        assert ("event:trunc-mid", "event") not in recalled
