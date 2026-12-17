# tests/test_brain_recall_pulses.py
"""Tests for Brain recall pulse buffering."""
from __future__ import annotations
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from src.memory.pulse import Pulse
from src.agents.brain import Brain
from src.agents.brain_reflex import ReflexSearcher
def _make_event_stub():
    from types import SimpleNamespace
    evidence = SimpleNamespace(kargo_context=None, github_context=None, display_text="test")
    inner_event = SimpleNamespace(evidence=evidence, reason="reason", workspace_scope="team", team_id="team-a")
    return SimpleNamespace(id="evt-1", source="chat", service="focal", brain_phase="triage", subject_type="service", event=inner_event, conversation=[], status=SimpleNamespace(value="active"))

def _make_brain_stub():
    from src.agents.brain import Brain
    from unittest.mock import MagicMock, AsyncMock
    from types import SimpleNamespace
    b = Brain.__new__(Brain)
    b._recall_pulses_by_event, b._reasoning_by_event, b._recall_lessons = {}, {}, {}
    b._adapter = MagicMock(); b.pulse_port = MagicMock(); b.pulse_port.on_pulse_batch = AsyncMock()
    b._defer_wake_events, b._reflex_fired_for = set(), set()
    b._last_processed, b._cycle_id_for_event, b._waiting_for_agent, b._active_tasks = {}, {}, {}, {}
    b._response_emitted_for, b._jarvis_wait_count, b._jarvis_recovery_rounds = {}, {}, {}
    b._waiting_for_jarvis, b._jarvis_wait_tasks, b._frozen_anchors, b._poison_recycle_count = {}, {}, {}, {}
    b._poison_recycle_until, b._poisoned_pods_seen, b._journal_cache, b._waiting_for_user = {}, {}, {}, {}
    b._empty_output_retries, b._stabilization_waits, b._recall_emitted_by_event = {}, {}, {}
    b.blackboard = MagicMock(); b.blackboard.get_event = AsyncMock(return_value=None); b.blackboard.get_active_events = AsyncMock(return_value=[])
    b.agents = {"_archivist_memory": SimpleNamespace(kg_store=MagicMock())}
    b._skill_loader = MagicMock()
    b._broadcast_targets = []
    b._memory_reflex_enabled = True
    b._check_graph_edges = AsyncMock(return_value=True)
    b._progressive_skills = True
    b._skills_version = "test"
    import asyncio
    b._skills_reload_lock = asyncio.Lock()
    b.blackboard.redis = MagicMock()
    b.blackboard.redis.get = AsyncMock(return_value=None)
    b._extract_context_flags = AsyncMock(return_value={"event_domain": "complicated"})
    b._match_phases = MagicMock(return_value=["dispatch"])
    b._resolve_llm_params = MagicMock(return_value=("none", 0.7, 2048))
    b._build_contents = AsyncMock(return_value=[])
    b._resolve_terminal_prompt = MagicMock(return_value=None)
    b._next_turn_number = AsyncMock(return_value=1)
    b._append_and_broadcast = AsyncMock()
    return b

@pytest.mark.asyncio
class TestAllowedNeuronTypes:
    """pr2-step-1: ALLOWED_NEURON_TYPES updates."""
    async def test_get_graph_recall_buffers_pulses(self):
        brain = _make_brain_stub()
        event = _make_event_stub()
        with patch("src.agents.graph_recall.get_graph_context", new_callable=AsyncMock) as mock_get:
            async def fake_get(*args, **kwargs):
                out = kwargs.get("recalled_out")
                if out is not None:
                    out.append(("service:focal", "service"))
                    out.append(("event:123", "event"))
                return "<prior_knowledge></prior_knowledge>"
            mock_get.side_effect = fake_get
            await brain._get_graph_recall(event)
            pulses = brain._recall_pulses_by_event["evt-1"]
            assert "service:focal" in pulses
            assert "event:123" in pulses
            assert pulses["service:focal"].injected is True
    async def test_format_recall_block_buffers_pulses(self):
        brain = _make_brain_stub()
        event = _make_event_stub()
        brain._recall_lessons["evt-1"] = [
            {"id": "uuid1", "score": 0.36, "payload": {"title": "lesson 1"}},
            {"id": "uuid2", "score": 0.8, "payload": {"topic": "know 1"}}
        ]
        brain._format_recall_block(event)
        pulses = brain._recall_pulses_by_event["evt-1"]
        assert pulses["lesson:uuid1"].score == 0.36
        assert pulses["lesson:uuid1"].injected is True
        assert pulses["knowledge:uuid2"].score == 0.8
    async def test_post_agent_recall_buffers_pulses(self):
        brain = _make_brain_stub()
        event = _make_event_stub()
        turn = SimpleNamespace(actor="not-brain", result="Recommendation: retry the pod rollout after OOM crash", taskForAgent=None)
        event.conversation = [turn]
        archivist = brain.agents["_archivist_memory"]
        archivist.search_lessons = AsyncMock(return_value=[{"id": "uuid3", "score": 0.9, "payload": {"title": "Lesson 3", "pattern": "P3"}}])
        archivist.search_knowledge = AsyncMock(return_value=[{"id": "uuid4", "score": 0.7, "payload": {"topic": "Topic 4", "scope": "convention", "fact": "F4"}}])
        await brain._post_agent_recall(event)
        pulses = brain._recall_pulses_by_event["evt-1"]
        assert "lesson:uuid3" in pulses
        assert "knowledge:uuid4" in pulses
        assert pulses["lesson:uuid3"].score == 0.9
    async def test_simple_namespace_stub_safe(self):
        stub = SimpleNamespace()
        stub._recall_lessons = {"evt-1": [{"id": "1", "score": 0.5, "payload": {"title": "t"}}]}
        Brain._format_recall_block(stub, _make_event_stub())
        # Test agents=None fails open cleanly
        stub.agents = None
        event = _make_event_stub()
        event.conversation = [SimpleNamespace(actor="developer", result="Recommendation: retry the pod rollout after OOM crash", taskForAgent=None)]
        await Brain._post_agent_recall(stub, event)
        # Test archivist-present stub WITHOUT _recall_pulses_by_event reaches _buffer_recall_pulses fail-open
        stub.agents = {"_archivist_memory": SimpleNamespace(
            search_lessons=AsyncMock(return_value=[{"id": "2", "score": 0.9, "payload": {}}]),
            search_knowledge=AsyncMock(return_value=[{"id": "3", "score": 0.8, "payload": {}}])
        )}
        await Brain._post_agent_recall(stub, event)

        with patch("src.agents.graph_recall.get_graph_context", new_callable=AsyncMock) as m:
            async def fake_get(*args, **kwargs):
                out = kwargs.get("recalled_out")
                if out is not None: out.append(("service:stub", "service"))
                return "non-none"
            m.side_effect = fake_get
            stub.agents = {"_archivist_memory": SimpleNamespace(kg_store=MagicMock())}
            await Brain._get_graph_recall(stub, _make_event_stub())
        stub.pulse_port = MagicMock()
        stub.pulse_port.on_pulse_batch = AsyncMock()
        stub.blackboard = MagicMock()
        stub.blackboard.get_event = AsyncMock(return_value=None)
        stub._defer_wake_events = set()
        stub._reasoning_by_event = {}
        await Brain._emit_executive_pulse(stub, "evt-1", [("tool:x", "tool")])
        assert stub.pulse_port.on_pulse_batch.await_count == 1
        assert not hasattr(stub, "_recall_pulses_by_event")
@pytest.mark.asyncio
class TestBrainRecallDraining:
    """T-9b: Draining rules."""
    async def test_deduplication_keeps_max_score(self):
        brain = _make_brain_stub()
        event = _make_event_stub()
        brain._recall_lessons["evt-1"] = [{"id": "1", "score": 0.4, "payload": {"title": "t"}}]
        brain._format_recall_block(event)
        brain._recall_lessons["evt-1"] = [{"id": "1", "score": 0.8, "payload": {"title": "t"}}]
        brain._format_recall_block(event)
        brain._recall_lessons["evt-1"] = [{"id": "1", "score": 0.6, "payload": {"title": "t"}}]
        brain._format_recall_block(event)
        p = brain._recall_pulses_by_event["evt-1"]["lesson:1"]
        assert p.score == 0.8
        assert p.injected is True
    @pytest.mark.filterwarnings("error::RuntimeWarning")
    async def test_reflex_searcher_cancel(self):
        archivist = AsyncMock()
        archivist.search_lessons = AsyncMock(return_value=[{"id": "1", "score": 0.9, "payload": {"title": "L1"}}])
        archivist.search_knowledge = AsyncMock(return_value=[])
        r = ReflexSearcher(archivist, "evt-1")
        r.fire("query")
        res = await r.gather()
        brain = _make_brain_stub()
        brain._recall_lessons["evt-1"] = res
        async def slow_search(*args, **kwargs):
            await asyncio.sleep(1)
            return []
        archivist.search_lessons = AsyncMock(side_effect=slow_search)
        r.fire("query 2")
        task = list(r._pending_tasks)[0]
        r.cancel()
        await asyncio.sleep(0)
        assert task.cancelled()
        assert r.matched_lessons == []
        assert brain._recall_lessons["evt-1"] == [{"id": "1", "score": 0.9, "payload": {"title": "L1"}}]
        try:
            await task
        except asyncio.CancelledError:
            pass
    @pytest.mark.filterwarnings("error::RuntimeWarning")
    async def test_gather_exception_path_cancels_tasks(self):
        archivist = MagicMock()
        r = ReflexSearcher(archivist, "evt-1")
        async def dummy_task(): await asyncio.sleep(1)
        task = asyncio.create_task(dummy_task())
        r._pending_tasks = [task]
        with patch("asyncio.wait", side_effect=RuntimeError("boom")):
            res = await r.gather()
            assert res == []
        assert len(r._pending_tasks) == 0
        await asyncio.sleep(0)
        assert task.cancelled()
        try:
            await task
        except asyncio.CancelledError:
            pass
@pytest.mark.asyncio
class TestBrainRecallCleanup:
    """T-9e: Buffer cleanup on terminal exits."""
    async def test_buffer_cleared_stale(self):
        b = _make_brain_stub()
        b._recall_pulses_by_event = {"evt-1": {"a": 1}, "evt-2": {"b": 2}}
        b.blackboard.get_active_events = AsyncMock(return_value=["evt-1"])
        stale_event = SimpleNamespace(
            id="evt-1", 
            status=SimpleNamespace(value="in_progress"), 
            last_turn=SimpleNamespace(action="waiting_on_user"),
            conversation=[SimpleNamespace(actor="brain", action="triage", waitingFor=None, timestamp=1.0, status=SimpleNamespace(value="evaluated"))],
            source="chat",
            service="focal",
            event=None
        )
        b.blackboard.get_event = AsyncMock(return_value=stale_event)
        b._archive_external = MagicMock(return_value=True)
        b.blackboard.close_event = AsyncMock()
        b.blackboard.mark_turns_evaluated = AsyncMock()
        b.blackboard.append_journal = AsyncMock()
        b._ephemeral_provisioner = None
        b._get_session_store = MagicMock(return_value=MagicMock(clear_event=AsyncMock()))
        await b._cleanup_stale_events()
        assert "evt-1" not in b._recall_pulses_by_event
        assert "evt-2" in b._recall_pulses_by_event
    async def test_process_event_inner_finally(self):
        b = _make_brain_stub()
        b._recall_pulses_by_event["evt-1"] = {"a": 1}
        b.blackboard.get_event = AsyncMock(return_value=None)
        await b._process_event_inner("evt-1")
        assert "evt-1" not in b._recall_pulses_by_event
        b._recall_pulses_by_event["evt-1"] = {"a": 1}
        b.blackboard.get_event = AsyncMock(side_effect=RuntimeError("boom"))
        try:
            await b._process_event_inner("evt-1")
        except RuntimeError:
            pass
        assert "evt-1" not in b._recall_pulses_by_event
    @pytest.mark.filterwarnings("error::RuntimeWarning")
    async def test_process_with_llm_retry_and_cancel_lifecycle(self):
        b = _make_brain_stub()
        event = _make_event_stub()
        b._get_graph_recall = AsyncMock(return_value='recall')
        b._build_system_prompt = AsyncMock(return_value="sys")
        b._adapter = MagicMock()
        b.live_api_adapter = b._adapter  # just in case
        b._emit_thinking_pulse = AsyncMock()
        b._emit_executive_pulse = AsyncMock()
        b._save_llm_cache = AsyncMock()
        b.blackboard.append_turn = AsyncMock()
        b.blackboard.defer_event = AsyncMock()
        b._broadcast = AsyncMock()
        b._next_turn_number = AsyncMock(return_value=1)
        b.agents = {
            "_archivist_memory": MagicMock(
                search_lessons=AsyncMock(return_value=[]),
                search_knowledge=AsyncMock(return_value=[])
            )
        }
        from src.models import EventStatus
        event.status = EventStatus.ACTIVE
        b.blackboard.get_event = AsyncMock(return_value=event)
        b._archive_external = MagicMock()
        b._handle_tool_call = AsyncMock(return_value=True)
        b._execute_function_call = AsyncMock()
        from dataclasses import dataclass
        @dataclass
        class _Chunk:
            text: str | None = None
            function_call: dict | None = None
            raw_parts: list | None = None
            grounding_metadata: dict | None = None
            usage: dict | None = None
            is_thought: bool = False
            done: bool = False
        class MockStream:
            def __init__(self, chunks):
                self._chunks = chunks
                self._yielded = 0
            def __aiter__(self): return self
            async def __anext__(self):
                if self._yielded >= len(self._chunks): raise StopAsyncIteration
                c = self._chunks[self._yielded]
                self._yielded += 1
                return c
            async def aclose(self): pass
        # 1. Empty output steering retry (return True) preserves Turn-0 KG buffer
        with patch("src.agents.brain_reflex.ReflexSearcher.cancel", autospec=True) as mock_cancel:
            b._recall_pulses_by_event["evt-1"] = {"a": 1}
            b._adapter.generate_stream = MagicMock(side_effect=lambda **kw: MockStream([]))
            res = await b._process_with_llm('evt-1', event)
            assert res is True
            assert "evt-1" in b._recall_pulses_by_event
            # 2. Thinking chunks firing ReflexSearcher.fire() -> text-only response (return False)
            # Should cancel ReflexSearcher tasks cleanly.
            mock_cancel.reset_mock()
            b._recall_pulses_by_event["evt-1"] = {"a": 1}
            b._adapter.generate_stream = MagicMock(side_effect=lambda **kw: MockStream([
                _Chunk(text="First long sentence to trigger reflex chunking boundary. ", is_thought=True),
                _Chunk(text="Second long sentence to trigger reflex chunking boundary! ", is_thought=True),
                _Chunk(text="response text only")
            ]))
            res = await b._process_with_llm('evt-1', event)
            assert res is False
            assert "evt-1" not in b._recall_pulses_by_event
            assert mock_cancel.called
            # 3. Tool rejection (return True) preserves buffer
            mock_cancel.reset_mock()
            b._recall_pulses_by_event["evt-1"] = {"a": 1}
            b._adapter.generate_stream = MagicMock(side_effect=lambda **kw: MockStream([
                _Chunk(function_call=SimpleNamespace(name="some_tool", args={}))
            ]))
            b._execute_function_call = AsyncMock(return_value=True)
            res = await b._process_with_llm('evt-1', event)
            assert res is True
            assert "evt-1" in b._recall_pulses_by_event
            assert mock_cancel.called
            # 4. _REFLEX_EXEMPT early return
            mock_cancel.reset_mock()
            b._recall_pulses_by_event["evt-1"] = {"a": 1}
            b._adapter.generate_stream = MagicMock(side_effect=lambda **kw: MockStream([
                _Chunk(function_call=SimpleNamespace(name="classify_event", args={}))
            ]))
            b._execute_function_call = AsyncMock(return_value=False)
            res = await b._process_with_llm('evt-1', event)
            assert res is False
            assert mock_cancel.called
            # 5. Empty-output exhaustion (return False) clears buffer
            b._recall_pulses_by_event["evt-1"] = {"a": 1}
            b._empty_output_retries["evt-1"] = 5 # force exhaustion > 2
            b._adapter.generate_stream = MagicMock(side_effect=lambda **kw: MockStream([]))
            res = await b._process_with_llm('evt-1', event)
            assert res is False
            assert "evt-1" not in b._recall_pulses_by_event
@pytest.mark.asyncio
class TestPrefixBuilderStability:
    """T-9f: SHA-256 stability."""
    async def test_sha256_stability(self):
        from src.agents.prefix_builder import build_global_core_si, canonical_wire_tools, compute_prefix_hashes
        from src.agents.llm.types import BRAIN_TOOL_SCHEMAS
        from src.agents.brain_skill_loader import BrainSkillLoader
        from src.models import ConversationTurn
        from pathlib import Path
        skills_dir = str(Path(__file__).resolve().parent.parent / "src" / "agents" / "brain_skills")
        loader = BrainSkillLoader(skills_dir)
        b = _make_brain_stub()
        b._skill_loader = loader
        b._build_contents = Brain._build_contents.__get__(b, Brain)
        event = _make_event_stub()
        si_before = build_global_core_si(loader)
        wire_before = canonical_wire_tools(BRAIN_TOOL_SCHEMAS)
        with patch("src.agents.brain._resolve_frozen_anchor", new_callable=AsyncMock) as mock_anchor, \
             patch("src.agents.brain._build_event_state_tail_block", new_callable=AsyncMock) as mock_tail:
            mock_anchor.return_value = SimpleNamespace(text="anchor", initial_domains=["complicated"], initial_phases=["triage"], initial_paths=[])
            mock_tail.return_value = "tail"
            content_before = await b._build_contents(event)
        hashes_before = compute_prefix_hashes(wire_before, si_before, content_before[0]["parts"][0]["text"])
        # Run buffering
        async def mock_graph(*args, **kwargs):
            recalled_out = kwargs.get("recalled_out", args[1] if len(args) > 1 else [])
            recalled_out.append(("service:focal", "service"))
            return None
        with patch("src.agents.graph_recall.get_graph_context", new_callable=AsyncMock, side_effect=mock_graph):
            await b._get_graph_recall(event)
        b._format_recall_block(event)
        b.agents["_archivist_memory"] = MagicMock(
            search_lessons=AsyncMock(return_value=[{"id": "2", "score": 0.85, "payload": {"title": "L2", "pattern": "P2"}}]),
            search_knowledge=AsyncMock(return_value=[])
        )
        b._recall_lessons["evt-1"] = [{"id": "1", "score": 0.9, "payload": {"title": "L1", "pattern": "P1"}}]
        event.conversation = [
            ConversationTurn(turn=1, actor="developer", action="result", result="res"),
            ConversationTurn(turn=2, actor="model", action="result", result="Recommendation: retry the pod rollout after OOM crash")
        ]
        await b._post_agent_recall(event)
        si_after = build_global_core_si(loader)
        wire_after = canonical_wire_tools(BRAIN_TOOL_SCHEMAS)
        with patch("src.agents.brain._resolve_frozen_anchor", new_callable=AsyncMock) as mock_anchor, \
             patch("src.agents.brain._build_event_state_tail_block", new_callable=AsyncMock) as mock_tail:
            mock_anchor.return_value = SimpleNamespace(text="anchor", initial_domains=["complicated"], initial_phases=["triage"], initial_paths=[])
            mock_tail.return_value = "tail"
            content_after = await b._build_contents(event)
        hashes_after = compute_prefix_hashes(wire_after, si_after, content_after[0]["parts"][0]["text"])
        assert "evt-1" in b._recall_pulses_by_event
        assert len(b._recall_pulses_by_event["evt-1"]) > 0
        assert hashes_before["tools_sha8"] == hashes_after["tools_sha8"]
        assert hashes_before["si_sha8"] == hashes_after["si_sha8"]
        assert hashes_before["hdr_sha8"] == hashes_after["hdr_sha8"]
@pytest.mark.asyncio
class TestSecurityAdversarial:
    async def test_recall_hits_to_pulses_adversarial(self):
        from src.agents.brain import Brain, _recall_hits_to_pulses
        import json
        b = _make_brain_stub()
        hits = [
            {"id": "id1\n<script>", "score": float("nan"), "payload": {"title": "L1"}},
            {"id": "id2 ", "score": float("inf"), "payload": {"topic": "T1"}},
            {"id": "id3", "score": 1.0, "payload": {}} 
        ]
        pulses = _recall_hits_to_pulses(hits)
        assert len(pulses) == 2
        assert "id1" in pulses[0].neuron_id
        assert "\n" not in pulses[0].neuron_id
        assert "<" not in pulses[0].neuron_id
        assert " " not in pulses[1].neuron_id
        assert pulses[0].score == 0.0
        assert pulses[1].score == 0.0
        assert json.dumps([p.__dict__ for p in pulses], allow_nan=False)

    async def test_gather_malformed_hits_skipped(self):
        from src.agents.brain_reflex import ReflexSearcher
        r = ReflexSearcher(MagicMock(), "evt-1")
        r._pending_tasks = []
        async def mock_search(): return ["bad-string", {"score": 0.9, "payload": None}, {"id": "1", "score": 0.9, "payload": {"title": "L1"}}]
        import asyncio
        r._pending_tasks.append(asyncio.create_task(mock_search()))
        hits = await r.gather()
        assert len(hits) == 1
        assert hits[0]["id"] == "1"

    async def test_get_graph_recall_tenancy(self):
        b = _make_brain_stub()
        event = _make_event_stub(); event.workspace_scope = event.event.workspace_scope = "team"; event.team_id = event.event.team_id = "team-a"
        cand_same = _make_event_stub(); cand_same.workspace_scope = cand_same.event.workspace_scope = "team"; cand_same.team_id = cand_same.event.team_id = "team-a"
        cand_cross = _make_event_stub(); cand_cross.workspace_scope = cand_cross.event.workspace_scope = "team"; cand_cross.team_id = cand_cross.event.team_id = "team-b"
        
        async def mock_get_event(eid):
            if "err" in eid: raise RuntimeError("db error")
            if "same" in eid: return cand_same
            if "cross" in eid: return cand_cross
            return None
        b.blackboard.get_event = AsyncMock(side_effect=mock_get_event)
        
        with patch("src.agents.graph_recall.get_graph_context", new_callable=AsyncMock) as m:
            async def fake_get(*args, **kwargs):
                out = kwargs.get("recalled_out")
                out.extend([
                    ("event:cross", "event"), 
                    ("event:same", "event"), 
                    ("event:same", "event"),
                    ("service:cross", "service"),
                    ("event:missing", "event"),
                    ("fix:cross:restart", "fix"),
                    ("fix:same:restart", "fix"),
                    ("event:err", "event")
                ])
                return "ctx"
            m.side_effect = fake_get
            from src.agents.brain import is_cross_event_visible
            with patch("src.agents.brain.is_tenancy_enforced", return_value=True), patch("src.agents.tenant_tail.is_tenancy_enforced", return_value=True), patch("src.agents.brain.is_cross_event_visible", side_effect=is_cross_event_visible):
                await b._get_graph_recall(event)
        
        pulses = b._recall_pulses_by_event["evt-1"]
        assert "event:same" in pulses
        assert "fix:same:restart" in pulses
        assert "service:cross" in pulses
        assert "event:cross" not in pulses
        assert "event:missing" not in pulses
        assert "fix:cross:restart" not in pulses
        assert "event:err" not in pulses
        
        get_calls = [call.args[0] for call in b.blackboard.get_event.await_args_list]
        assert get_calls.count("same") == 1
        
        b._recall_pulses_by_event.clear()
        b.blackboard.get_event.reset_mock()
        with patch("src.agents.graph_recall.get_graph_context", new_callable=AsyncMock) as m:
            m.side_effect = fake_get
            with patch("src.agents.brain.is_tenancy_enforced", return_value=False), patch("src.agents.tenant_tail.is_tenancy_enforced", return_value=False):
                await b._get_graph_recall(event)
        
        pulses = b._recall_pulses_by_event["evt-1"]
        assert "event:cross" in pulses
        assert b.blackboard.get_event.await_count == 0

    async def test_graph_recall_task_buffer_leak(self):
        b = _make_brain_stub()
        event = _make_event_stub()
        event.status = SimpleNamespace(value="active")
        event.evidence = None
        b.blackboard.get_event = AsyncMock(return_value=event)
        b.agents["_archivist_memory"] = SimpleNamespace(kg_store=MagicMock())
        
        async def slow_graph(*args, **kwargs):
            try:
                import asyncio
                await asyncio.sleep(0.02)
                recalled_out = kwargs.get("recalled_out", args[1] if len(args) > 1 else [])
                recalled_out.append(("service:focal", "service"))
                return "<prior_knowledge/>"
            except asyncio.CancelledError:
                slow_graph.cancelled = True
                raise
        
        slow_graph.cancelled = False
        with patch("src.agents.graph_recall.get_graph_context", new_callable=AsyncMock, side_effect=slow_graph):
            b._extract_context_flags = AsyncMock(side_effect=RuntimeError("extract failed"))
            with pytest.raises(RuntimeError):
                await b._process_with_llm("evt-1", event)
        
        import asyncio
        await asyncio.sleep(0.05)
        assert slow_graph.cancelled is True
        assert "evt-1" not in b._recall_pulses_by_event

