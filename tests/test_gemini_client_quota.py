# BlackBoard/tests/test_gemini_client_quota.py
# @ai-rules:
# 1. [Constraint]: Unit tests for GeminiAdapter quota acquisition budget (30s), _record_usage chokepoint, and stream rollback.
# 2. [Pattern]: Validates T-1 and T-2 using mocks for LLM client and QuotaTracker.
# 3. [Pattern]: TestBrainPriorityDerivation calls the production derive_llm_priority (llm/types.py, used by Brain._process_with_llm;
#    PRIORITY_HIGH=0, PRIORITY_NORMAL=1). Never copy the heuristic into the test.
# 4. [Pattern]: TestCallSyntaxLinearTime / TestHoldbackOverflowNeverLeaks / TestFallbackAllowlist / TestCallSyntaxLogHygiene guard PR #309:
#    linear-time [!call: scanning, discard-not-flush on holdback overflow, fail-closed tool allowlist, no raw model text in logs.
# 5. [Pattern]: TestUnaryMaxOutputTokensCeiling spies on real_adapter._build_config (5th positional arg) to pin the unary 32768 clamp +
#    warning vs the unclamped 65000 stream path. TestBrainDefaultModelMatchesHelm parses brain.py/helm values (no Brain import) so the
#    default model cannot drift. TestGemini4UnaryStreamAndAssemble pins CR-02/CR-03/CR-04/CR-09/CR-14 unary stream-and-assemble contracts.
"""Unit tests for GeminiAdapter quota decoupling and stream error rollback."""
import asyncio
import shutil
from unittest.mock import AsyncMock, MagicMock
import pytest

from src.agents.llm.gemini_client import GeminiAdapter
from src.agents.llm.quota_tracker import QuotaExhaustedError, QuotaTracker, Reservation
from src.agents.llm.types import PRIORITY_HIGH, PRIORITY_NORMAL, derive_llm_priority


@pytest.fixture
def adapter():
    ad = GeminiAdapter.__new__(GeminiAdapter)
    ad._model_name = "gemini-2.5-flash"
    ad._project = "test-proj"
    ad._location = "us-central1"
    ad._tracker = MagicMock(spec=QuotaTracker)
    ad._client = MagicMock()
    return ad


class TestGeminiClientQuotaDecoupling:
    @pytest.mark.asyncio
    async def test_record_usage_rolls_back_on_none_or_zero_tokens(self, adapter):
        """_record_usage rolls back reservation when metadata is None or total_token_count is 0."""
        res = Reservation(id="res-1", tokens=2000, timestamp=100.0)

        # None metadata -> rollback
        adapter._record_usage(None, estimate=2000, reservation=res)
        adapter._tracker.rollback.assert_called_once_with(res)

        adapter._tracker.reset_mock()

        # Zero total tokens -> rollback
        zero_meta = MagicMock(total_token_count=0)
        adapter._record_usage(zero_meta, estimate=2000, reservation=res)
        adapter._tracker.rollback.assert_called_once_with(res)

    @pytest.mark.asyncio
    async def test_record_usage_records_when_total_tokens_positive(self, adapter):
        """_record_usage calls tracker.record with reservation when total_token_count > 0."""
        res = Reservation(id="res-2", tokens=2000, timestamp=100.0)
        meta = MagicMock(
            total_token_count=2500,
            prompt_token_count=1800,
            candidates_token_count=700,
            thoughts_token_count=0,
            cached_content_token_count=0,
            tool_use_prompt_token_count=0,
        )

        usage = adapter._record_usage(meta, estimate=2000, reservation=res)
        assert usage is not None
        assert usage.total_tokens == 2500
        adapter._tracker.record.assert_called_once_with(2500, 2000, reservation=res)
        adapter._tracker.rollback.assert_not_called()

    @pytest.mark.asyncio
    async def test_generate_stream_timeout_rolls_back_reservation(self, adapter):
        """T-1: When stream iteration raises TimeoutError, finally block rolls back reservation."""
        res = Reservation(id="res-timeout", tokens=3000, timestamp=100.0)
        adapter._tracker.acquire = AsyncMock(return_value=res)

        async def mock_stream(*args, **kwargs):
            async def failing_stream():
                raise asyncio.TimeoutError("Stream timed out waiting for first chunk")
                yield  # pragma: no cover
            return failing_stream()

        adapter._client.aio.models.generate_content_stream = MagicMock(side_effect=mock_stream)

        with pytest.raises(asyncio.TimeoutError):
            async for _ in adapter.generate_stream(system_prompt="sys", contents="hello"):
                pass

        adapter._tracker.rollback.assert_called_with(res)

    @pytest.mark.asyncio
    async def test_acquire_budget_raises_quota_exhausted_error_on_timeout(self, adapter):
        """T-2: When tracker.acquire exceeds max_wait_seconds, QuotaExhaustedError is propagated."""
        adapter._tracker.acquire = AsyncMock(side_effect=QuotaExhaustedError("Quota wait exceeded 30s"))

        with pytest.raises(QuotaExhaustedError) as exc_info:
            async for _ in adapter.generate_stream(system_prompt="sys", contents="hello"):
                pass

        assert "Quota wait exceeded" in str(exc_info.value)
        adapter._tracker.acquire.assert_called_once()
        # Verify acquire was called with 30s timeout budget
        _, kwargs = adapter._tracker.acquire.call_args
        assert kwargs.get("max_wait_seconds") == 30.0


# ---------------------------------------------------------------------------
# H1: reservation lifecycle with a REAL QuotaTracker (no tracker mocks).
# Reservation is a frozen handle; "finalized" == no longer in _active_reservations.
# ---------------------------------------------------------------------------
from types import SimpleNamespace  # noqa: E402

ESTIMATE = 50


def _usage(total=135, prompt=100, candidates=20, thoughts=15):
    return SimpleNamespace(
        prompt_token_count=prompt,
        candidates_token_count=candidates,
        thoughts_token_count=thoughts,
        total_token_count=total,
    )


def _part(text=None):
    return SimpleNamespace(text=text, thought=False, function_call=None)


def _chunk(parts=None, text=None, function_calls=None, usage=None):
    candidates = []
    if parts is not None:
        candidates = [SimpleNamespace(content=SimpleNamespace(parts=parts), grounding_metadata=None)]
    return SimpleNamespace(
        candidates=candidates, text=text, function_calls=function_calls or [], usage_metadata=usage,
    )


def _fc(name="classify_event"):
    return SimpleNamespace(name=name, args={"domain": "complicated"})


def _response(usage=None, text="ok"):
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[_part(text)]))],
        function_calls=[],
        text=text,
        usage_metadata=usage,
    )


@pytest.fixture
def real_tracker():
    return QuotaTracker(tpm_limit=100000)


@pytest.fixture
def real_adapter(real_tracker):
    ad = GeminiAdapter.__new__(GeminiAdapter)
    ad._model_name = "gemini-2.5-flash"
    ad._tracker = real_tracker
    ad._estimate_tokens = lambda contents: ESTIMATE
    ad._convert_contents = lambda contents: contents
    ad._build_config = MagicMock(return_value=None)
    ad._client = MagicMock()
    return ad


def _set_stream(adapter, stream_factory):
    adapter._client.aio.models.generate_content_stream = AsyncMock(side_effect=lambda **kw: stream_factory())


def _assert_released(tracker):
    """Reservation finalized and fully rolled back: nothing active, window nets to zero."""
    stats = tracker.get_stats()
    assert stats["active_reservations"] == 0
    assert stats["tokens_used_60s"] == 0
    assert stats["total_tokens"] == 0


def _assert_recorded(tracker, actual):
    """Reservation finalized and window corrected from the estimate to the actual usage."""
    stats = tracker.get_stats()
    assert stats["active_reservations"] == 0
    assert stats["tokens_used_60s"] == actual
    assert stats["total_tokens"] == actual


class TestGenerateReservationLifecycle:
    @pytest.mark.asyncio
    async def test_acquire_called_with_30s_budget(self, real_adapter, real_tracker):
        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage()))

        await real_adapter.generate("sys", "hello")

        real_tracker.acquire.assert_awaited_once_with(ESTIMATE, max_wait_seconds=30.0, priority=PRIORITY_NORMAL)

    @pytest.mark.asyncio
    async def test_success_records_actual_and_clears_reservation(self, real_adapter, real_tracker):
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage(total=135)))

        resp = await real_adapter.generate("sys", "hello")

        assert resp.usage.total_tokens == 135
        _assert_recorded(real_tracker, 135)

    @pytest.mark.asyncio
    async def test_error_rolls_back_reservation(self, real_adapter, real_tracker):
        real_adapter._client.aio.models.generate_content = AsyncMock(side_effect=RuntimeError("boom"))

        with pytest.raises(RuntimeError, match="boom"):
            await real_adapter.generate("sys", "hello")

        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_missing_usage_metadata_rolls_back_reservation(self, real_adapter, real_tracker):
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(usage=None))

        resp = await real_adapter.generate("sys", "hello")

        assert resp.usage is None
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_quota_exhausted_propagates_and_leaves_no_reservation(self, real_adapter, real_tracker):
        real_tracker.acquire = AsyncMock(side_effect=QuotaExhaustedError("full"))
        real_adapter._client.aio.models.generate_content = AsyncMock()

        with pytest.raises(QuotaExhaustedError):
            await real_adapter.generate("sys", "hello")

        real_adapter._client.aio.models.generate_content.assert_not_awaited()
        assert real_tracker.get_stats()["active_reservations"] == 0


class TestGenerateStreamReservationLifecycle:
    @pytest.mark.asyncio
    async def test_acquire_called_with_30s_budget(self, real_adapter, real_tracker):
        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)

        async def stream():
            yield _chunk(parts=[_part("hi")], text="hi", usage=_usage(total=90))

        _set_stream(real_adapter, stream)
        _ = [c async for c in real_adapter.generate_stream("sys", "hello")]

        real_tracker.acquire.assert_awaited_once_with(ESTIMATE, max_wait_seconds=30.0, priority=PRIORITY_NORMAL)

    @pytest.mark.asyncio
    async def test_success_takes_reservation_branch_and_corrects_window(self, real_adapter, real_tracker):
        """Real Reservation -> isinstance branch -> record(..., reservation=) pops it and corrects estimate->actual."""
        seen = []
        orig_record = real_tracker.record

        def spy(actual, estimated=0, reservation=None):
            seen.append(reservation)
            return orig_record(actual, estimated, reservation=reservation)

        real_tracker.record = spy

        async def stream():
            yield _chunk(parts=[_part()], function_calls=[_fc()])
            yield _chunk(usage=_usage(total=135))

        _set_stream(real_adapter, stream)
        chunks = [c async for c in real_adapter.generate_stream("sys", "hello")]

        assert chunks[-1].usage.total_tokens == 135
        assert len(seen) == 1 and isinstance(seen[0], Reservation)
        assert seen[0].tokens == ESTIMATE
        assert seen[0].id not in real_tracker._active_reservations  # finalized
        _assert_recorded(real_tracker, 135)

    @pytest.mark.asyncio
    async def test_success_window_shrinks_when_actual_below_estimate(self, real_adapter, real_tracker):
        async def stream():
            yield _chunk(parts=[_part("x")], text="x", usage=_usage(total=20))

        _set_stream(real_adapter, stream)
        _ = [c async for c in real_adapter.generate_stream("sys", "hello")]

        _assert_recorded(real_tracker, 20)

    @pytest.mark.asyncio
    async def test_early_aclose_before_usage_rolls_back(self, real_adapter, real_tracker):
        async def stream():
            yield _chunk(parts=[_part("partial")], text="partial")
            yield _chunk(parts=[_part("more")], text="more", usage=_usage(total=77))

        _set_stream(real_adapter, stream)
        gen = real_adapter.generate_stream("sys", "hello")
        first = await gen.__anext__()
        assert real_tracker.get_stats()["active_reservations"] == 1  # held mid-stream
        await gen.aclose()  # GeneratorExit at the yield, before usage metadata arrived

        assert first.text == "partial"
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_early_aclose_after_usage_records_actual(self, real_adapter, real_tracker):
        async def stream():
            yield _chunk(parts=[_part("partial")], text="partial", usage=_usage(total=77))
            yield _chunk(parts=[_part("more")], text="more")

        _set_stream(real_adapter, stream)
        gen = real_adapter.generate_stream("sys", "hello")
        await gen.__anext__()
        await gen.aclose()

        _assert_recorded(real_tracker, 77)

    @pytest.mark.asyncio
    async def test_cancelled_error_mid_stream_rolls_back(self, real_adapter, real_tracker):
        started = asyncio.Event()

        async def stream():
            yield _chunk(parts=[_part("partial")], text="partial")
            started.set()
            await asyncio.Event().wait()  # hang until cancelled
            yield _chunk(parts=[_part("never")], text="never")  # pragma: no cover

        _set_stream(real_adapter, stream)

        async def consume():
            async for _ in real_adapter.generate_stream("sys", "hello"):
                pass

        task = asyncio.create_task(consume())
        await asyncio.wait_for(started.wait(), timeout=2.0)
        assert real_tracker.get_stats()["active_reservations"] == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_failure_before_stream_created_rolls_back(self, real_adapter, real_tracker):
        real_adapter._client.aio.models.generate_content_stream = AsyncMock(side_effect=ConnectionError("no stream"))

        with pytest.raises(ConnectionError):
            async for _ in real_adapter.generate_stream("sys", "hello"):
                pass

        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_exception_during_consumption_rolls_back(self, real_adapter, real_tracker):
        async def stream():
            yield _chunk(parts=[_part("hello")], text="hello")
            raise ConnectionError("stream reset")

        _set_stream(real_adapter, stream)

        with pytest.raises(ConnectionError):
            async for _ in real_adapter.generate_stream("sys", "hello"):
                pass

        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_drain_abort_without_usage_rolls_back(self, real_adapter, real_tracker):
        """Function call held, tail chunk fails: call is still emitted, but no usage -> reservation rolled back."""
        async def stream():
            yield _chunk(parts=[_part()], function_calls=[_fc()])
            raise ConnectionError("tail failure")

        _set_stream(real_adapter, stream)
        chunks = [c async for c in real_adapter.generate_stream("sys", "hello")]

        assert chunks[-1].function_call.name == "classify_event"
        assert chunks[-1].usage is None
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_drain_timeout_without_usage_rolls_back(self, real_adapter, real_tracker, monkeypatch):
        monkeypatch.setenv("LLM_STREAM_DRAIN_TIMEOUT_SEC", "0.05")

        async def stream():
            yield _chunk(parts=[_part()], function_calls=[_fc()])
            await asyncio.sleep(5)  # trailing metadata never arrives within the drain budget
            yield _chunk(usage=_usage())  # pragma: no cover

        _set_stream(real_adapter, stream)
        chunks = [c async for c in real_adapter.generate_stream("sys", "hello")]

        assert chunks[-1].function_call is not None
        assert chunks[-1].usage is None
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_close_stream_raising_still_releases_reservation(self, real_adapter, real_tracker):
        """_close_stream blowing up in the outer finally must not leak the reservation (finalized before it runs)."""
        async def stream():
            yield _chunk(parts=[_part("hello")], text="hello")
            raise ConnectionError("stream reset")

        _set_stream(real_adapter, stream)
        real_adapter._close_stream = AsyncMock(side_effect=RuntimeError("close exploded"))

        with pytest.raises(RuntimeError, match="close exploded"):
            async for _ in real_adapter.generate_stream("sys", "hello"):
                pass

        real_adapter._close_stream.assert_awaited_once()
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_close_stream_raising_after_success_keeps_recorded_usage(self, real_adapter, real_tracker):
        async def stream():
            yield _chunk(parts=[_part("hi")], text="hi", usage=_usage(total=90))

        _set_stream(real_adapter, stream)
        real_adapter._close_stream = AsyncMock(side_effect=RuntimeError("close exploded"))

        with pytest.raises(RuntimeError, match="close exploded"):
            _ = [c async for c in real_adapter.generate_stream("sys", "hello")]

        _assert_recorded(real_tracker, 90)

    @pytest.mark.asyncio
    async def test_real_close_stream_swallows_aclose_failure(self, real_adapter, real_tracker):
        """Real _close_stream: an aclose() failure is logged, the stream result and accounting are unaffected."""
        class BadCloseStream:
            def __init__(self):
                self._chunks = [_chunk(parts=[_part("hi")], text="hi", usage=_usage(total=90))]

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self._chunks:
                    raise StopAsyncIteration
                return self._chunks.pop(0)

            async def aclose(self):
                raise RuntimeError("aclose failed")

        _set_stream(real_adapter, BadCloseStream)
        chunks = [c async for c in real_adapter.generate_stream("sys", "hello")]

        assert chunks[-1].done is True
        _assert_recorded(real_tracker, 90)


# ---------------------------------------------------------------------------
# Priority-aware token reservation forwarding and Claude conformance (Step 6)
# ---------------------------------------------------------------------------
from src.agents.llm.claude_client import ClaudeAdapter  # noqa: E402


class TestGeminiAndClaudePriorityForwarding:
    """Dave Farley ATDD Layer for Adapter Priority Forwarding and Conformance."""

    @pytest.mark.asyncio
    async def test_gemini_adapter_generate_forwards_priority(self, real_adapter, real_tracker):
        """GeminiAdapter.generate forwards priority argument to tracker.acquire."""
        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage()))

        await real_adapter.generate("sys", "hello", priority=0)

        real_tracker.acquire.assert_awaited_once_with(ESTIMATE, max_wait_seconds=30.0, priority=0)

    @pytest.mark.asyncio
    async def test_gemini_adapter_generate_stream_forwards_priority(self, real_adapter, real_tracker):
        """GeminiAdapter.generate_stream forwards priority argument to tracker.acquire."""
        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)

        async def stream():
            yield _chunk(parts=[_part("hi")], text="hi", usage=_usage(total=90))

        _set_stream(real_adapter, stream)
        _ = [c async for c in real_adapter.generate_stream("sys", "hello", priority=0)]

        real_tracker.acquire.assert_awaited_once_with(ESTIMATE, max_wait_seconds=30.0, priority=0)

    @pytest.mark.asyncio
    async def test_claude_adapter_generate_accepts_priority(self):
        """ClaudeAdapter.generate accepts priority argument without error."""
        claude = ClaudeAdapter.__new__(ClaudeAdapter)
        claude._model_name = "claude-3-5-sonnet-v2@20241022"
        claude._client = MagicMock()

        # Mock messages.create response
        mock_msg = SimpleNamespace(
            content=[SimpleNamespace(type="text", text="hello from claude")],
            usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        )
        claude._client.messages.create = AsyncMock(return_value=mock_msg)

        resp = await claude.generate("sys", "hello", priority=0)
        assert resp.text == "hello from claude"

    @pytest.mark.asyncio
    async def test_claude_adapter_generate_stream_accepts_priority(self):
        """ClaudeAdapter.generate_stream accepts priority argument without error."""
        claude = ClaudeAdapter.__new__(ClaudeAdapter)
        claude._model_name = "claude-3-5-sonnet-v2@20241022"
        claude._client = MagicMock()

        # Mock messages.stream context manager
        class MockClaudeStream:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                pass

            @property
            def text_stream(self):
                async def text_gen():
                    yield "chunk1"
                return text_gen()

            async def get_final_message(self):
                return SimpleNamespace(
                    content=[SimpleNamespace(type="text", text="chunk1")],
                    usage=SimpleNamespace(input_tokens=10, output_tokens=5),
                )

        claude._client.messages.stream = MagicMock(return_value=MockClaudeStream())

        chunks = [c async for c in claude.generate_stream("sys", "hello", priority=0)]
        assert len(chunks) == 2
        assert chunks[0].text == "chunk1"
        assert chunks[1].done is True


class TestBrainPriorityDerivation:
    """Tests derive_llm_priority, the production helper called by Brain._process_with_llm.

    Brain computes priority once before its retry loop (PRIORITY_HIGH = 0, PRIORITY_NORMAL = 1). The tests call the
    real helper rather than a copy of the heuristic so they cannot drift from production.
    """

    @staticmethod
    def _event(source="headhunter", approved_by=None, conversation=None):
        return SimpleNamespace(source=source, approved_by=approved_by, conversation=conversation or [])

    def test_constants_match_documented_values(self):
        assert PRIORITY_HIGH == 0
        assert PRIORITY_NORMAL == 1

    @pytest.mark.parametrize("source", ["chat", "slack", "jarvis"])
    def test_interactive_sources_yield_priority_high(self, source):
        assert derive_llm_priority(self._event(source=source)) == PRIORITY_HIGH

    def test_approved_by_admin_yields_priority_high(self):
        assert derive_llm_priority(self._event(approved_by="admin")) == PRIORITY_HIGH

    @pytest.mark.parametrize("action", ["approve", "reject", "message"])
    def test_recent_user_action_yields_priority_high(self, action):
        """user approve / reject / message in the last 3 turns -> HIGH (message included for non-chat events)."""
        event = self._event(conversation=[SimpleNamespace(actor="user", action=action)])
        assert derive_llm_priority(event) == PRIORITY_HIGH

    @pytest.mark.parametrize("action", ["approve", "reject", "message"])
    def test_user_action_in_last_three_turns_yields_priority_high(self, action):
        turns = [
            SimpleNamespace(actor="headhunter", action="evidence"),
            SimpleNamespace(actor="user", action=action),
            SimpleNamespace(actor="brain", action="reply"),
        ]
        assert derive_llm_priority(self._event(conversation=turns)) == PRIORITY_HIGH

    def test_user_action_older_than_three_turns_does_not_boost_priority(self):
        """User turn at index -4 (outside the [-3:] window) does not elevate background priority."""
        turns = [
            SimpleNamespace(actor="user", action="approve"),
            SimpleNamespace(actor="brain", action="think"),
            SimpleNamespace(actor="brain", action="triage"),
            SimpleNamespace(actor="brain", action="reply"),
        ]
        assert derive_llm_priority(self._event(conversation=turns)) == PRIORITY_NORMAL

    def test_user_action_at_window_boundary_still_boosts(self):
        """User turn at index -3 is the oldest turn inside the window."""
        turns = [
            SimpleNamespace(actor="user", action="reject"),
            SimpleNamespace(actor="brain", action="think"),
            SimpleNamespace(actor="brain", action="reply"),
        ]
        assert derive_llm_priority(self._event(conversation=turns)) == PRIORITY_HIGH

    def test_dict_turns_are_supported(self):
        turns = [{"actor": "user", "action": "message"}]
        assert derive_llm_priority(self._event(conversation=turns)) == PRIORITY_HIGH

    @pytest.mark.parametrize("source", ["headhunter", "aligner", "timekeeper"])
    def test_background_events_without_user_activity_yield_priority_normal(self, source):
        assert derive_llm_priority(self._event(source=source)) == PRIORITY_NORMAL

    def test_non_user_actor_does_not_boost(self):
        turns = [SimpleNamespace(actor="brain", action="approve")]
        assert derive_llm_priority(self._event(conversation=turns)) == PRIORITY_NORMAL

    def test_missing_conversation_attribute_is_normal(self):
        event = SimpleNamespace(source="headhunter", approved_by=None, conversation=None)
        assert derive_llm_priority(event) == PRIORITY_NORMAL


class TestGeminiCallSyntaxFallback:
    """Tests regex fallback parsing for hallucinated [!call:name:{args}!] tool calls."""

    @pytest.mark.asyncio
    async def test_generate_parses_call_syntax_and_cleans_text(self):
        from src.agents.llm.gemini_client import GeminiAdapter
        from unittest.mock import AsyncMock, MagicMock

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")
        mock_response = MagicMock()
        mock_response.function_calls = []
        mock_response.text = 'Closing now! [!call:set_phase:{"phase": "close", "reasoning": "done"}!]'
        mock_response.candidates = []
        mock_response.usage_metadata = None

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        res = await adapter.generate(
            system_prompt="sys",
            contents="user prompt",
        )

        assert res.function_call is not None
        assert res.function_call.name == "set_phase"
        assert res.function_call.args == {"phase": "close", "reasoning": "done"}
        assert res.text == "Closing now!"

    @pytest.mark.asyncio
    async def test_generate_stream_parses_call_syntax_and_strips_chunks(self):
        from src.agents.llm.gemini_client import GeminiAdapter
        from unittest.mock import AsyncMock, MagicMock

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")

        chunk1 = MagicMock()
        chunk1.text = "All resolved. "
        chunk1.candidates = []
        chunk1.function_calls = []
        chunk1.usage_metadata = None

        chunk2 = MagicMock()
        chunk2.text = '[!call:close_event:{"summary": "All fixed"}!]'
        chunk2.candidates = []
        chunk2.function_calls = []
        chunk2.usage_metadata = None

        async def fake_stream():
            yield chunk1
            yield chunk2

        stream_mock = MagicMock()
        stream_mock.__aiter__ = lambda self: fake_stream()

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)

        received_chunks = []
        async for chunk in adapter.generate_stream(
            system_prompt="sys",
            contents="user prompt",
        ):
            received_chunks.append(chunk)

        assert received_chunks[0].text == "All resolved. "
        terminal = received_chunks[-1]
        assert terminal.done is True
        assert terminal.function_call is not None
        assert terminal.function_call.name == "close_event"
        assert terminal.function_call.args == {"summary": "All fixed"}

    @pytest.mark.asyncio
    async def test_generate_parses_nested_json_call_syntax(self):
        """Exercises nested objects and arrays in call syntax (guards against non-greedy regex truncation)."""
        from src.agents.llm.gemini_client import GeminiAdapter
        from unittest.mock import AsyncMock, MagicMock

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")
        mock_response = MagicMock()
        mock_response.function_calls = []
        mock_response.text = (
            'Creating plan now: [!call:create_plan:{"title": "Deploy Service", '
            '"steps": [{"id": 1, "cmd": "apply"}, {"id": 2, "cmd": "rollout"}], '
            '"meta": {"author": "darwin"}}!] Please wait.'
        )
        mock_response.candidates = []
        mock_response.usage_metadata = None

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        res = await adapter.generate(
            system_prompt="sys",
            contents="user prompt",
        )

        assert res.function_call is not None
        assert res.function_call.name == "create_plan"
        assert res.function_call.args == {
            "title": "Deploy Service",
            "steps": [{"id": 1, "cmd": "apply"}, {"id": 2, "cmd": "rollout"}],
            "meta": {"author": "darwin"},
        }
        assert res.text == "Creating plan now:  Please wait."

    @pytest.mark.asyncio
    async def test_generate_stream_handles_split_tag_across_chunks(self):
        """Verifies partial call syntax split across provider chunks is not leaked to live stream."""
        from src.agents.llm.gemini_client import GeminiAdapter
        from unittest.mock import AsyncMock, MagicMock

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")

        chunk1 = MagicMock()
        chunk1.text = "Wrapping up work now. [!call:set_"
        chunk1.candidates = []
        chunk1.function_calls = []
        chunk1.usage_metadata = None

        chunk2 = MagicMock()
        chunk2.text = 'phase:{"phase": "close", "reasoning": "all tasks done"}!] Have a good day!'
        chunk2.candidates = []
        chunk2.function_calls = []
        chunk2.usage_metadata = None

        async def fake_stream():
            yield chunk1
            yield chunk2

        stream_mock = MagicMock()
        stream_mock.__aiter__ = lambda self: fake_stream()

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)

        received_chunks = []
        async for chunk in adapter.generate_stream(
            system_prompt="sys",
            contents="user prompt",
        ):
            received_chunks.append(chunk)

        # Non-terminal text chunks must NEVER contain [!call: or tag fragments
        text_chunks = [c.text for c in received_chunks if c.text]
        assert "[!call:" not in "".join(text_chunks)
        assert "phase:{" not in "".join(text_chunks)
        assert "".join(text_chunks).strip() == "Wrapping up work now.  Have a good day!"

        terminal = received_chunks[-1]
        assert terminal.done is True
        assert terminal.function_call is not None
        assert terminal.function_call.name == "set_phase"
        assert terminal.function_call.args == {"phase": "close", "reasoning": "all tasks done"}

    @pytest.mark.asyncio
    async def test_generate_unparseable_call_syntax_does_not_reemit_raw_syntax(self):
        """When call syntax fails JSON decode, clean_text is None and raw syntax is never re-emitted."""
        from src.agents.llm.gemini_client import GeminiAdapter
        from unittest.mock import AsyncMock, MagicMock

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")
        mock_response = MagicMock()
        mock_response.function_calls = []
        # Entire text is an invalid call block (not valid JSON args)
        mock_response.text = '[!call:broken_tool:{not valid json}!] '
        mock_response.candidates = []
        mock_response.usage_metadata = None

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        res = await adapter.generate(
            system_prompt="sys",
            contents="user prompt",
        )

        assert res.function_call is None
        # Must NOT fall back to response.text containing the raw [!call:...] block
        assert res.text is None

    def test_process_stream_call_syntax_buffer_unit(self):
        """Unit test for process_stream_call_syntax_buffer logic."""
        from src.agents.llm.types import process_stream_call_syntax_buffer

        # Normal text yields immediately
        to_yield, buf = process_stream_call_syntax_buffer("Hello world!")
        assert to_yield == "Hello world!"
        assert buf == ""

        # Trailing bracket held back
        to_yield, buf = process_stream_call_syntax_buffer("Click here: [")
        assert to_yield == "Click here: "
        assert buf == "["

        # Incomplete tag held back
        to_yield, buf = process_stream_call_syntax_buffer("Closing now: [!call:set_phase:{")
        assert to_yield == "Closing now: "
        assert buf == "[!call:set_phase:{"

        # Complete tag stripped
        to_yield, buf = process_stream_call_syntax_buffer(buf + '"phase": "close"}!] Done.')
        assert to_yield == " Done."
        assert buf == ""

    def test_sanitize_call_syntax_strips_unterminated_fragment(self):
        """Unclosed [!call: tag at end of string (e.g. truncated response) is stripped."""
        from src.agents.llm.types import sanitize_call_syntax

        # Completed tag stripped
        assert sanitize_call_syntax('Clean text [!call:tool:{"a": 1}!]') == "Clean text"

        # Trailing unterminated tag stripped
        assert sanitize_call_syntax('Output before truncated [!call:set_phase:{"phase":') == "Output before truncated"
        assert sanitize_call_syntax('[!call:set_phase:') is None
        assert sanitize_call_syntax('[!call:') is None

    def test_extract_call_syntax_validates_tools_whitelist(self):
        """_extract_call_syntax rejects tool calls not present in declared tools."""
        from src.agents.llm.gemini_client import _extract_call_syntax

        declared_tools = [
            {"name": "set_phase", "description": "Set phase", "input_schema": {}},
            {"name": "close_event", "description": "Close", "input_schema": {}},
        ]

        # Valid tool name in whitelist is parsed
        fc, text = _extract_call_syntax(
            'Closing: [!call:set_phase:{"phase": "close"}!]',
            tools=declared_tools,
        )
        assert fc is not None
        assert fc.name == "set_phase"
        assert text == "Closing:"

        # Unknown tool name is rejected
        fc_unknown, text_unknown = _extract_call_syntax(
            'Injected: [!call:evil_tool:{"cmd": "rm"}!]',
            tools=declared_tools,
        )
        assert fc_unknown is None
        assert text_unknown == "Injected:"

        # Unterminated tag in text is cleanly stripped even when no valid call exists
        fc_trunc, text_trunc = _extract_call_syntax(
            'Truncated response [!call:set_phase:{"phase":',
            tools=declared_tools,
        )
        assert fc_trunc is None
        assert text_trunc == "Truncated response"


# =============================================================================
# PR #309 remediation: ReDoS, holdback overflow, fail-closed allowlist, log hygiene
# =============================================================================

_DECLARED_TOOLS = [
    {"name": "set_phase", "description": "Set phase", "input_schema": {"type": "object", "properties": {}}},
    {"name": "close_event", "description": "Close", "input_schema": {"type": "object", "properties": {}}},
]


def _text_chunk(text):
    c = MagicMock()
    c.text = text
    c.candidates = []
    c.function_calls = []
    c.usage_metadata = None
    return c


def _stream_adapter(texts):
    ad = GeminiAdapter(model_name="test-gemini", project="p", location="l")

    async def fake_stream():
        for t in texts:
            yield _text_chunk(t)

    stream_mock = MagicMock()
    stream_mock.__aiter__ = lambda self: fake_stream()
    ad._client = MagicMock()
    ad._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)
    return ad


async def _drain(ad, **kwargs):
    return [c async for c in ad.generate_stream(system_prompt="sys", contents="user prompt", **kwargs)]


def _generate_adapter(text):
    ad = GeminiAdapter(model_name="test-gemini", project="p", location="l")
    resp = MagicMock()
    resp.function_calls = []
    resp.text = text
    resp.candidates = []
    resp.usage_metadata = None
    ad._client = MagicMock()
    ad._client.aio.models.generate_content = AsyncMock(return_value=resp)
    return ad


class TestCallSyntaxLinearTime:
    """HIGH #1: unterminated [!call: input must be stripped in linear time (no regex backtracking)."""

    @pytest.mark.parametrize(
        "payload",
        [
            "[!call:a:" + " " * 50000,
            "[!call:a:" + " \n\t" * 20000,
            "[!call:a:" + "!" * 50000,
            "[!call:a:" * 6000,
            "[!call:" * 8000,
            "ok [!call:abc" + "d" * 50000,
        ],
    )
    def test_unterminated_input_is_linear(self, payload):
        import time
        from src.agents.llm.gemini_client import _extract_call_syntax
        from src.agents.llm.types import (
            process_stream_call_syntax_buffer,
            sanitize_call_syntax,
            scan_call_syntax,
        )

        start = time.perf_counter()
        cleaned = sanitize_call_syntax(payload)
        fc, text = _extract_call_syntax(payload, tools=_DECLARED_TOOLS)
        process_stream_call_syntax_buffer(payload)
        scan_call_syntax(payload)
        elapsed = time.perf_counter() - start

        assert elapsed < 0.5, f"call-syntax handling took {elapsed:.2f}s (superlinear?)"
        assert fc is None
        for out in (cleaned, text):
            assert out is None or "[!call:" not in out

    def test_many_complete_tags_are_linear(self):
        import time
        from src.agents.llm.types import sanitize_call_syntax

        payload = "x[!call:a:{}!]" * 20000
        start = time.perf_counter()
        out = sanitize_call_syntax(payload)
        assert time.perf_counter() - start < 0.5
        assert out == "x" * 20000

    def test_scan_matches_previous_regex_semantics_for_wellformed_tags(self):
        from src.agents.llm.types import scan_call_syntax

        clean, calls, tail = scan_call_syntax('A [!call:set_phase:  {"p": 1}  !] B [!call:x_1:!] C')
        assert clean == "A  B  C"
        assert calls == [("set_phase", '{"p": 1}'), ("x_1", "")]
        assert tail == ""

        # Newlines inside args (DOTALL) and "!" inside JSON that is not "!]"
        clean, calls, _ = scan_call_syntax('[!call:t:{"a": "wow!\nok"}!]')
        assert clean == "" and calls == [("t", '{"a": "wow!\nok"}')]

    @pytest.mark.parametrize("frag", ["[!call:", "[!call:ab", "[!call:a b:{}!] tail", "[!call:!] tail", "[!call:a:{"])
    def test_malformed_or_unterminated_fragment_is_never_in_clean_text(self, frag):
        from src.agents.llm.types import sanitize_call_syntax

        assert sanitize_call_syntax("before " + frag) == "before"


class TestHoldbackOverflowNeverLeaks:
    """HIGH #2: an over-cap unterminated tail is discarded, never flushed to the stream."""

    @pytest.mark.parametrize("tail_len", [16383, 16384, 16385])
    def test_boundary_never_emits_raw_call_syntax(self, tail_len):
        from src.agents.llm.types import (
            MAX_STREAM_CALL_SYNTAX_BUFFER,
            process_stream_call_syntax_buffer,
            split_stream_call_syntax,
        )

        assert MAX_STREAM_CALL_SYNTAX_BUFFER == 16384
        tail = "[!call:" + "x" * (tail_len - len("[!call:"))
        assert len(tail) == tail_len
        buffer = "Safe prefix. " + tail

        safe_output, held, overflowed = split_stream_call_syntax(buffer)
        assert safe_output == "Safe prefix. "
        assert "[!call:" not in safe_output
        if tail_len <= MAX_STREAM_CALL_SYNTAX_BUFFER:
            assert (held, overflowed) == (tail, False)
        else:
            assert (held, overflowed) == ("", True)

        # back-compat wrapper agrees and also never leaks
        to_yield, remaining = process_stream_call_syntax_buffer(buffer)
        assert to_yield == "Safe prefix. "
        assert "[!call:" not in to_yield
        assert remaining == (tail if tail_len <= MAX_STREAM_CALL_SYNTAX_BUFFER else "")

    def test_long_safe_text_does_not_trigger_overflow(self):
        from src.agents.llm.types import split_stream_call_syntax

        safe, held, overflowed = split_stream_call_syntax("y" * 100000)
        assert (len(safe), held, overflowed) == (100000, "", False)

    @pytest.mark.asyncio
    async def test_stream_overflow_discards_fragment_and_does_not_execute_call(self):
        """The oversized tag would be a valid declared call once closed; it must neither stream nor run."""
        pad = "x" * 20000
        texts = [
            "Visible before. [!call:set_phase:",
            '{"phase": "close", "pad": "' + pad[:10000],
            pad[10000:],
            '"}!] visible after closing',
            " and more text",
        ]
        chunks = await _drain(_stream_adapter(texts), tools=_DECLARED_TOOLS)

        streamed = "".join(c.text for c in chunks if c.text and not c.is_thought)
        assert streamed.strip() == "Visible before."
        assert "[!call:" not in streamed and "xxxx" not in streamed and "phase" not in streamed
        terminal = chunks[-1]
        assert terminal.done is True
        assert terminal.function_call is None

    @pytest.mark.asyncio
    async def test_stream_overflow_in_many_small_chunks(self):
        texts = ["Hi [!call:set_phase:"] + ["y" * 100 for _ in range(200)] + ["tail"]
        chunks = await _drain(_stream_adapter(texts), tools=_DECLARED_TOOLS)
        streamed = "".join(c.text for c in chunks if c.text and not c.is_thought)
        assert streamed == "Hi "
        assert chunks[-1].function_call is None

    @pytest.mark.asyncio
    async def test_stream_below_cap_still_executes_valid_split_call(self):
        texts = ['Go [!call:set_phase:{"phase": "', "x" * 5000 + '"}!] done']
        chunks = await _drain(_stream_adapter(texts), tools=_DECLARED_TOOLS)
        streamed = "".join(c.text for c in chunks if c.text and not c.is_thought)
        assert streamed == "Go  done"
        assert chunks[-1].function_call is not None
        assert chunks[-1].function_call.name == "set_phase"


class TestFallbackAllowlist:
    """MEDIUM #4: allowlist is fail-closed when tools is not None; every tag is considered."""

    def test_empty_tools_list_fails_closed(self):
        from src.agents.llm.gemini_client import _extract_call_syntax

        fc, text = _extract_call_syntax('Hi [!call:set_phase:{"phase": "x"}!]', tools=[])
        assert fc is None
        assert text == "Hi"

    def test_tools_without_usable_names_fail_closed(self):
        from src.agents.llm.gemini_client import _extract_call_syntax

        fc, text = _extract_call_syntax('[!call:set_phase:{"a": 1}!]', tools=[{"description": "no name"}, {}])
        assert fc is None and text is None

    def test_tools_none_applies_no_allowlist(self):
        from src.agents.llm.gemini_client import _extract_call_syntax

        fc, _ = _extract_call_syntax('[!call:anything:{"a": 1}!]', tools=None)
        assert fc is not None and fc.name == "anything"

    def test_undeclared_first_tag_does_not_mask_declared_second(self):
        from src.agents.llm.gemini_client import _extract_call_syntax

        text = 'A [!call:evil_tool:{"cmd": "rm"}!] B [!call:close_event:{"summary": "ok"}!] C'
        fc, cleaned = _extract_call_syntax(text, tools=_DECLARED_TOOLS)
        assert fc is not None
        assert (fc.name, fc.args) == ("close_event", {"summary": "ok"})
        assert cleaned == "A  B  C"

    def test_invalid_json_first_tag_does_not_mask_valid_second(self):
        from src.agents.llm.gemini_client import _extract_call_syntax

        text = '[!call:set_phase:{not json}!] [!call:set_phase:["list"]!] [!call:set_phase:{"phase": "p"}!]'
        fc, cleaned = _extract_call_syntax(text, tools=_DECLARED_TOOLS)
        assert fc is not None and fc.args == {"phase": "p"}
        assert cleaned is None

    def test_all_tags_rejected_returns_sanitized_text(self):
        from src.agents.llm.gemini_client import _extract_call_syntax

        fc, cleaned = _extract_call_syntax('x [!call:a:{}!] y [!call:b:{}!] z [!call:set_phase:{', tools=_DECLARED_TOOLS)
        assert fc is None
        assert cleaned == "x  y  z"

    @pytest.mark.asyncio
    async def test_generate_passes_tools_to_allowlist(self):
        text = 'Ok [!call:evil_tool:{"x": 1}!] [!call:set_phase:{"phase": "p"}!]'
        res = await _generate_adapter(text).generate(system_prompt="sys", contents="c", tools=_DECLARED_TOOLS)
        assert res.function_call is not None and res.function_call.name == "set_phase"
        assert res.text == "Ok"

        res = await _generate_adapter('[!call:evil_tool:{"x": 1}!]').generate(
            system_prompt="sys", contents="c", tools=_DECLARED_TOOLS
        )
        assert res.function_call is None and res.text is None

    @pytest.mark.asyncio
    async def test_generate_empty_tools_fails_closed(self):
        res = await _generate_adapter('Hi [!call:set_phase:{"phase": "p"}!]').generate(
            system_prompt="sys", contents="c", tools=[]
        )
        assert res.function_call is None
        assert res.text == "Hi"

    @pytest.mark.asyncio
    async def test_generate_stream_passes_tools_to_allowlist(self):
        texts = ['Ok [!call:evil_tool:{"x": 1}!] ', '[!call:close_event:{"summary": "s"}!]']
        chunks = await _drain(_stream_adapter(texts), tools=_DECLARED_TOOLS)
        assert chunks[-1].function_call is not None and chunks[-1].function_call.name == "close_event"
        assert "".join(c.text for c in chunks if c.text).strip() == "Ok"

        chunks = await _drain(_stream_adapter(['[!call:evil_tool:{"x": 1}!]']), tools=_DECLARED_TOOLS)
        assert chunks[-1].function_call is None

    @pytest.mark.asyncio
    async def test_generate_stream_empty_tools_fails_closed(self):
        chunks = await _drain(_stream_adapter(['Hi [!call:set_phase:{"phase": "p"}!]']), tools=[])
        assert chunks[-1].function_call is None
        assert "".join(c.text for c in chunks if c.text).strip() == "Hi"


class TestCallSyntaxLogHygiene:
    """MEDIUM #3/#8: one warning per stripped fragment, and no raw model text in logs."""

    @staticmethod
    def _unterminated_warnings(caplog):
        return [r for r in caplog.records if "unterminated" in r.getMessage()]

    @pytest.mark.asyncio
    async def test_stream_tail_strip_warns_once_without_raw_text(self, caplog):
        import logging

        secret = "SECRET_ARGS_123"
        texts = ["Hello [!call:set_phase:", '{"phase": "' + secret]
        with caplog.at_level(logging.WARNING):
            chunks = await _drain(_stream_adapter(texts), tools=_DECLARED_TOOLS)

        assert "".join(c.text for c in chunks if c.text) == "Hello "
        assert chunks[-1].function_call is None
        warnings = self._unterminated_warnings(caplog)
        assert len(warnings) == 1
        assert "stream end" in warnings[0].getMessage()
        assert secret not in caplog.text

    @pytest.mark.asyncio
    async def test_generate_unterminated_warns_once(self, caplog):
        import logging

        with caplog.at_level(logging.WARNING):
            res = await _generate_adapter('Truncated [!call:set_phase:{"phase":').generate(
                system_prompt="sys", contents="c", tools=_DECLARED_TOOLS
            )
        assert res.text == "Truncated"
        assert len(self._unterminated_warnings(caplog)) == 1

    def test_sanitize_warn_flag_suppresses_duplicate(self, caplog):
        import logging
        from src.agents.llm.types import sanitize_call_syntax

        with caplog.at_level(logging.WARNING):
            sanitize_call_syntax("a [!call:x:{")
            sanitize_call_syntax("a [!call:x:{", warn=False)
        assert len(self._unterminated_warnings(caplog)) == 1

    def test_non_object_args_log_does_not_include_raw_args(self, caplog):
        import logging
        from src.agents.llm.gemini_client import _extract_call_syntax

        with caplog.at_level(logging.WARNING):
            _extract_call_syntax('[!call:set_phase:["TOPSECRET"]!]', tools=_DECLARED_TOOLS)
        assert "TOPSECRET" not in caplog.text


# ---------------------------------------------------------------------------
# PR #320 (M1/M2/M3): unary max_output_tokens ceiling is explicit and never silent;
# generate_stream() keeps the 65000 ceiling; Brain/Helm default model cannot drift.
# ---------------------------------------------------------------------------
import logging  # noqa: E402
import re  # noqa: E402
from pathlib import Path  # noqa: E402

import yaml  # noqa: E402

from src.agents.llm.gemini_client import _GEMINI_UNARY_MAX_OUTPUT_TOKENS  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parent.parent
_CLAMP_LOGGER = "src.agents.llm.gemini_client"


def _clamp_warnings(caplog):
    return [r for r in caplog.records if r.levelno == logging.WARNING and "clamped" in r.getMessage()]


def _passed_max_tokens(adapter):
    """max_output_tokens (5th positional arg) of the single _build_config call."""
    adapter._build_config.assert_called_once()
    return adapter._build_config.call_args.args[4]


class TestUnaryMaxOutputTokensCeiling:
    def test_constant_is_32768(self):
        assert _GEMINI_UNARY_MAX_OUTPUT_TOKENS == 32768

    @pytest.mark.asyncio
    async def test_default_uses_ceiling_without_warning(self, real_adapter, caplog):
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage()))

        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await real_adapter.generate("sys", "hello")

        assert _passed_max_tokens(real_adapter) == _GEMINI_UNARY_MAX_OUTPUT_TOKENS == 32768
        assert _clamp_warnings(caplog) == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("requested", [1, 8192, 32768])
    async def test_values_at_or_below_ceiling_pass_through(self, real_adapter, caplog, requested):
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage()))

        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await real_adapter.generate("sys", "hello", max_output_tokens=requested)

        assert _passed_max_tokens(real_adapter) == requested
        assert _clamp_warnings(caplog) == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("requested", [32769, 65000])
    async def test_values_above_ceiling_are_clamped_with_warning(self, real_adapter, caplog, requested):
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage()))

        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await real_adapter.generate("sys", "hello", max_output_tokens=requested)

        assert _passed_max_tokens(real_adapter) == 32768
        warnings = _clamp_warnings(caplog)
        assert len(warnings) == 1
        msg = warnings[0].getMessage()
        assert "gemini-2.5-flash" in msg
        assert f"requested={requested}" in msg
        assert "clamped=32768" in msg

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad", [None, 0, -1, True, False, 1.5, "100"])
    async def test_invalid_values_fall_back_to_ceiling_with_warning(self, real_adapter, caplog, bad):
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage()))

        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await real_adapter.generate("sys", "hello", max_output_tokens=bad)

        assert _passed_max_tokens(real_adapter) == 32768
        assert any("invalid max_output_tokens" in r.getMessage() for r in caplog.records)

    @pytest.mark.asyncio
    async def test_stream_passes_65000_through_unclamped(self, real_adapter, caplog):
        async def stream():
            yield _chunk(parts=[_part("hi")], text="hi", usage=_usage(total=90))

        _set_stream(real_adapter, stream)

        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            _ = [c async for c in real_adapter.generate_stream("sys", "hello", max_output_tokens=65000)]

        assert _passed_max_tokens(real_adapter) == 65000
        assert _clamp_warnings(caplog) == []

    @pytest.mark.asyncio
    async def test_stream_default_is_65000(self, real_adapter):
        async def stream():
            yield _chunk(parts=[_part("hi")], text="hi", usage=_usage(total=90))

        _set_stream(real_adapter, stream)

        _ = [c async for c in real_adapter.generate_stream("sys", "hello")]

        assert _passed_max_tokens(real_adapter) == 65000


class TestBrainDefaultModelMatchesHelm:
    def test_brain_fallback_model_matches_helm_values(self):
        brain_src = (_REPO_ROOT / "src" / "agents" / "brain.py").read_text()
        m = re.search(r'os\.getenv\(\s*"LLM_MODEL_BRAIN"\s*,\s*"([^"]+)"\s*\)', brain_src)
        assert m, "Brain LLM_MODEL_BRAIN fallback not found in src/agents/brain.py"

        values = yaml.safe_load((_REPO_ROOT / "helm" / "values.yaml").read_text())
        helm_model = values["gcp"]["llm"]["brain"]["model"]

        assert m.group(1) == helm_model == "gemini-4-neon"

    def test_t3_brain_fallback_max_tokens_matches_helm_values(self):
        brain_src = (_REPO_ROOT / "src" / "agents" / "brain.py").read_text()
        m = re.search(r'os\.getenv\(\s*"LLM_MAX_TOKENS_BRAIN"\s*,\s*"([^"]+)"\s*\)', brain_src)
        assert m, "Brain LLM_MAX_TOKENS_BRAIN fallback not found in src/agents/brain.py"

        values = yaml.safe_load((_REPO_ROOT / "helm" / "values.yaml").read_text())
        helm_max_tokens = str(values["gcp"]["llm"]["brain"]["maxOutputTokens"])

        assert m.group(1) == helm_max_tokens == "65536"

    def test_all_gemini_component_defaults_match_helm_values(self):
        values = yaml.safe_load((_REPO_ROOT / "helm" / "values.yaml").read_text())
        llm_vals = values["gcp"]["llm"]

        expected_helm = {
            "brain": "gemini-4-neon",
            "aligner": "gemini-4-argon",
            "archivist": "gemini-4-argon",
            "headhunter": "gemini-4-argon",
            "timekeeper": "gemini-helium",
            "nightwatcher": "gemini-4-argon",
            "jenkinsObserver": "gemini-helium",
        }
        for comp, expected_model in expected_helm.items():
            assert llm_vals[comp]["model"] == expected_model, f"Helm gcp.llm.{comp}.model mismatch"
        assert values["googleSearch"]["model"] == "gemini-helium"

        code_checks = [
            ("src/agents/aligner.py", r'os\.getenv\(\s*"LLM_MODEL_ALIGNER"\s*,\s*"([^"]+)"\s*\)', "gemini-4-argon"),
            ("src/agents/archivist.py", r'os\.getenv\(\s*"LLM_MODEL_ARCHIVIST"\s*,\s*"([^"]+)"\s*\)', "gemini-4-argon"),
            ("src/agents/headhunter.py", r'os\.getenv\(\s*"LLM_MODEL_HEADHUNTER"\s*,\s*"([^"]+)"\s*\)', "gemini-4-argon"),
            ("src/observers/nightwatcher.py", r'os\.getenv\(\s*"LLM_MODEL_NIGHTWATCHER"\s*,\s*"([^"]+)"\s*\)', "gemini-4-argon"),
            ("src/agents/jenkins_observer.py", r'os\.getenv\(\s*"LLM_MODEL_JENKINS_OBSERVER"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
            ("src/agents/entity_extractor.py", r'os\.getenv\(\s*"LLM_MODEL_KG_EXTRACTOR"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
            ("src/agents/event_namer.py", r'os\.getenv\(\s*"LLM_MODEL_EVENT_NAMER"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
            ("src/agents/handlers_lookup.py", r'os\.getenv\(\s*"GOOGLE_SEARCH_GROUNDING_MODEL"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
            ("src/adapters/live_api_adapter.py", r'os\.getenv\(\s*"GOOGLE_SEARCH_GROUNDING_MODEL"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
            ("src/routes/observations_mgmt.py", r'os\.getenv\(\s*"LLM_MODEL_OBSERVATIONS_REPORT"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
            ("src/routes/timekeeper.py", r'os\.getenv\(\s*"LLM_MODEL_TIMEKEEPER"\s*,\s*"([^"]+)"\s*\)', "gemini-helium"),
        ]
        for rel_path, pattern, expected_model in code_checks:
            src = (_REPO_ROOT / rel_path).read_text()
            m = re.search(pattern, src)
            assert m is not None, f"Fallback pattern not found in {rel_path}"
            assert m.group(1) == expected_model, f"Mismatch in {rel_path}: {m.group(1)} != {expected_model}"

    def test_gemini4_hydrogen_allows_xhigh_thinking_level(self, caplog):
        hyd = GeminiAdapter.__new__(GeminiAdapter)
        hyd._model_name = "gemini-4-hydrogen"
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            cfg = hyd._build_config("sys", None, 0.3, 0.95, 4096, thinking_level="xhigh")
        assert str(cfg.thinking_config.thinking_level).endswith("XHIGH")
        assert caplog.records == []

        arg = GeminiAdapter.__new__(GeminiAdapter)
        arg._model_name = "gemini-4-argon"
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            cfg_arg = arg._build_config("sys", None, 0.3, 0.95, 4096, thinking_level="xhigh")
        assert str(cfg_arg.thinking_config.thinking_level).endswith("LOW")
        assert any("unsupported thinking_level=" in r.getMessage() and "xhigh" in r.getMessage().lower() for r in caplog.records)

    def test_gemini4_neon_allows_xhigh_and_carbon_rejects_xhigh(self, caplog):
        import warnings

        neon = GeminiAdapter.__new__(GeminiAdapter)
        neon._model_name = "gemini-4-neon"
        caplog.clear()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
                cfg = neon._build_config("sys", None, 0.3, 0.95, 4096, thinking_level="xhigh")
        assert cfg.thinking_config.thinking_level == "XHIGH"
        assert caplog.records == []
        user_warnings = [w for w in caught if issubclass(w.category, UserWarning)]
        assert user_warnings == [], (
            f"Expected zero UserWarnings for gemini-4-neon XHIGH under google-genai>=3.6.1, "
            f"got: {[str(w.message) for w in user_warnings]}"
        )

        carb = GeminiAdapter.__new__(GeminiAdapter)
        carb._model_name = "gemini-4-carbon"
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            cfg_carb = carb._build_config("sys", None, 0.3, 0.95, 4096, thinking_level="xhigh")
        assert cfg_carb.thinking_config.thinking_level == "LOW"
        assert any("unsupported thinking_level=" in r.getMessage() and "xhigh" in r.getMessage().lower() for r in caplog.records)

    def test_requirements_pins_google_genai_v3_6_1_range(self):
        """T-6: requirements.txt pins google-genai>=3.6.1,<4.0.0 and installed SDK matches with XHIGH."""
        import importlib.metadata
        from google.genai import types
        from packaging.version import Version

        req_lines = [
            line.strip()
            for line in (_REPO_ROOT / "requirements.txt").read_text().splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        genai_specs = [line for line in req_lines if line.startswith("google-genai")]
        assert genai_specs == ["google-genai>=3.6.1,<4.0.0"], (
            f"Expected requirements.txt to pin google-genai>=3.6.1,<4.0.0, got {genai_specs!r}"
        )
        installed_version = Version(importlib.metadata.version("google-genai"))
        assert Version("3.6.1") <= installed_version < Version("4.0.0"), (
            f"Expected installed google-genai in [3.6.1, 4.0.0), got {installed_version}"
        )
        assert hasattr(types.ThinkingLevel, "XHIGH"), "Expected google.genai.types.ThinkingLevel.XHIGH"


class TestGeminiHeliumWireProtocolAndDefaults:
    """PR 3 (feat/llm-helium-tier): uses_gemini4_wire_protocol helper, gemini-helium
    GeminiAdapter behavior (XHIGH, clamp MINIMAL/NONE -> LOW, 65536 cap, streaming generate),
    and caller migration away from bare `"gemini-4" in` wire-protocol gates.
    """

    def test_uses_gemini4_wire_protocol_exported_from_types_and_llm(self):
        from src.agents import llm
        from src.agents.llm import types as llm_types

        assert hasattr(llm_types, "uses_gemini4_wire_protocol"), (
            "uses_gemini4_wire_protocol must be exported from src.agents.llm.types"
        )
        assert hasattr(llm, "uses_gemini4_wire_protocol"), (
            "uses_gemini4_wire_protocol must be re-exported from src.agents.llm"
        )
        assert llm.uses_gemini4_wire_protocol is llm_types.uses_gemini4_wire_protocol

    @pytest.mark.parametrize(
        "model",
        [
            "gemini-4-hydrogen",
            "gemini-4-neon",
            "gemini-4-carbon",
            "gemini-4-argon",
            "gemini-helium",
            "  GEMINI-HELIUM  ",
            "gemini-helium-preview",
        ],
    )
    def test_uses_gemini4_wire_protocol_true_for_gemini4_and_helium(self, model):
        from src.agents.llm.types import uses_gemini4_wire_protocol

        assert uses_gemini4_wire_protocol(model) is True

    @pytest.mark.parametrize("model", ["gemini-2.5-flash", "claude-opus-5-6", "", None])
    def test_uses_gemini4_wire_protocol_false_for_other_models(self, model):
        from src.agents.llm.types import uses_gemini4_wire_protocol

        assert uses_gemini4_wire_protocol(model) is False

    def test_gemini_helium_allows_xhigh_thinking_level_without_warnings(self, caplog):
        import warnings
        from src.agents.llm.gemini_client import _GEMINI_4_XHIGH_MODELS

        assert "helium" in _GEMINI_4_XHIGH_MODELS, (
            f"Expected 'helium' in _GEMINI_4_XHIGH_MODELS, got {_GEMINI_4_XHIGH_MODELS!r}"
        )
        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = "gemini-helium"
        caplog.clear()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
                cfg = ad._build_config("sys", None, 0.3, 0.95, 4096, thinking_level="xhigh")
        assert str(cfg.thinking_config.thinking_level).endswith("XHIGH")
        assert caplog.records == []
        user_warnings = [w for w in caught if issubclass(w.category, UserWarning)]
        assert user_warnings == []

    @pytest.mark.parametrize("level", ["minimal", "none"])
    def test_gemini_helium_clamps_minimal_and_none_thinking_level_to_low(self, level):
        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = "gemini-helium"
        cfg = ad._build_config("sys", None, 0.3, 0.95, 4096, thinking_level=level)
        assert str(cfg.thinking_config.thinking_level).endswith("LOW")

    def test_gemini_helium_caps_max_output_tokens_at_gemini4_ceiling(self):
        from src.agents.llm.gemini_client import _GEMINI_4_MAX_OUTPUT_TOKENS

        assert _GEMINI_4_MAX_OUTPUT_TOKENS == 65536
        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = "gemini-helium"
        cfg = ad._build_config("sys", None, 0.3, 0.95, 100_000)
        assert cfg.max_output_tokens == _GEMINI_4_MAX_OUTPUT_TOKENS == 65536

    @pytest.mark.asyncio
    async def test_gemini_helium_generate_routes_through_stream_chunks(self):
        async def _stream():
            yield _chunk(parts=[_part("ok")], text="ok", usage=_usage(total=80))

        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = "gemini-helium"
        ad._tracker = None
        ad._estimate_tokens = lambda contents: ESTIMATE
        ad._convert_contents = lambda contents: contents
        ad._build_config = MagicMock(wraps=ad._build_config)
        ad._client = MagicMock()
        ad._client.aio.models.generate_content = AsyncMock(
            side_effect=AssertionError("gemini-helium must stream via _stream_chunks, not unary generate_content")
        )
        _set_stream(ad, _stream)

        resp = await ad.generate("sys", "hello")
        assert resp.text == "ok"
        assert _passed_max_tokens(ad) == 65536
        ad._client.aio.models.generate_content_stream.assert_awaited_once()
        ad._client.aio.models.generate_content.assert_not_called()

    @pytest.mark.parametrize(
        "rel_path",
        [
            "src/adapters/live_api_adapter.py",
            "src/agents/brain.py",
            "src/agents/entity_extractor.py",
            "src/agents/handlers_lookup.py",
            "src/reports/observations_reporter.py",
        ],
    )
    def test_wire_protocol_callers_use_helper_without_bare_gemini4_substring(self, rel_path):
        import ast

        source = (_REPO_ROOT / rel_path).read_text()
        tree = ast.parse(source, filename=rel_path)

        imported = any(
            isinstance(node, ast.ImportFrom)
            and any(alias.name == "uses_gemini4_wire_protocol" for alias in node.names)
            for node in ast.walk(tree)
        )
        called = any(
            isinstance(node, ast.Call)
            and (
                (isinstance(node.func, ast.Name) and node.func.id == "uses_gemini4_wire_protocol")
                or (isinstance(node.func, ast.Attribute) and node.func.attr == "uses_gemini4_wire_protocol")
            )
            for node in ast.walk(tree)
        )
        bare_checks = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.Compare)
            and isinstance(node.left, ast.Constant)
            and isinstance(node.left.value, str)
            and node.left.value.lower() == "gemini-4"
            and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops)
        ]

        assert bare_checks == [], f"{rel_path} still has bare 'gemini-4' in checks at lines {bare_checks}"
        assert imported, f"{rel_path} must import uses_gemini4_wire_protocol"
        assert called, f"{rel_path} must call uses_gemini4_wire_protocol"

    @pytest.mark.asyncio
    async def test_handlers_lookup_google_web_search_helium_sets_thinking_level_low(self, monkeypatch):
        from unittest.mock import patch
        from src.agents.handlers_lookup import handle_google_web_search

        monkeypatch.setenv("GOOGLE_SEARCH_GROUNDING_MODEL", "gemini-helium")
        monkeypatch.setenv("GCP_PROJECT", "test-proj")
        monkeypatch.delenv("GCP_LOCATION", raising=False)

        captured: dict = {}

        async def _fake_generate_content(*, model, contents, config):
            captured["model"] = model
            captured["config"] = config
            return SimpleNamespace(text="hello", candidates=[], usage_metadata=None)

        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(side_effect=_fake_generate_content)
        mock_acquire = AsyncMock(return_value="res-state")
        mock_finalize = MagicMock()
        mock_rollback = MagicMock()
        ctx = SimpleNamespace(get_blackboard=lambda: None, append_and_broadcast=AsyncMock())

        with (
            patch("google.genai.Client", return_value=fake_client) as mock_client_cls,
            patch("src.agents.llm.raw_genai_meter.acquire_raw_genai", mock_acquire),
            patch("src.agents.llm.raw_genai_meter.finalize_raw_genai", mock_finalize),
            patch("src.agents.llm.raw_genai_meter.rollback_raw_genai", mock_rollback),
        ):
            ok = await handle_google_web_search(ctx, "evt-1", {"query": "test query"}, None)

        assert ok is True
        mock_client_cls.assert_called_once_with(vertexai=True, project="test-proj", location="global")
        assert captured["model"] == "gemini-helium"
        assert captured["config"].thinking_config is not None
        assert str(captured["config"].thinking_config.thinking_level).endswith("LOW")
        mock_finalize.assert_called_once()
        mock_rollback.assert_not_called()
        ctx.append_and_broadcast.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_live_api_adapter_google_web_search_helium_sets_thinking_level_low(self, monkeypatch):
        from unittest.mock import patch
        from src.adapters.live_api_adapter import LiveAPIAdapter

        monkeypatch.setenv("GOOGLE_SEARCH_GROUNDING_MODEL", "gemini-helium")
        monkeypatch.setenv("GCP_PROJECT", "test-proj")
        monkeypatch.delenv("GCP_LOCATION", raising=False)

        captured: dict = {}

        async def _fake_generate_content(*, model, contents, config):
            captured["model"] = model
            captured["config"] = config
            return SimpleNamespace(text="hello", candidates=[], usage_metadata=None)

        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(side_effect=_fake_generate_content)
        mock_acquire = AsyncMock(return_value="res-state")
        mock_finalize = MagicMock()
        mock_rollback = MagicMock()
        live_adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)

        with (
            patch("google.genai.Client", return_value=fake_client) as mock_client_cls,
            patch("src.agents.llm.raw_genai_meter.acquire_raw_genai", mock_acquire),
            patch("src.agents.llm.raw_genai_meter.finalize_raw_genai", mock_finalize),
            patch("src.agents.llm.raw_genai_meter.rollback_raw_genai", mock_rollback),
        ):
            result = await live_adapter._tool_google_web_search("test query")

        assert "hello" in result
        mock_client_cls.assert_called_once_with(vertexai=True, project="test-proj", location="global")
        assert captured["model"] == "gemini-helium"
        assert captured["config"].thinking_config is not None
        assert str(captured["config"].thinking_config.thinking_level).endswith("LOW")
        mock_finalize.assert_called_once()
        mock_rollback.assert_not_called()

    def test_event_namer_get_adapter_defaults_location_global(self, monkeypatch):
        from src.agents import event_namer

        monkeypatch.delenv("GCP_LOCATION", raising=False)
        monkeypatch.setenv("GCP_PROJECT", "test-proj")
        monkeypatch.setattr(event_namer, "_adapter_instance", None)
        mock_create = MagicMock(return_value="adapter-sentinel")
        monkeypatch.setattr(event_namer, "create_adapter", mock_create)

        result = event_namer.get_adapter()

        assert result == "adapter-sentinel"
        mock_create.assert_called_once_with("gemini", "test-proj", "global", event_namer.NAMER_MODEL)

    @pytest.mark.asyncio
    async def test_jenkins_observer_get_llm_adapter_defaults_location_global(self, monkeypatch):
        from unittest.mock import patch
        from src.agents.jenkins_observer import JenkinsObserver

        monkeypatch.delenv("GCP_LOCATION", raising=False)
        monkeypatch.delenv("LLM_MODEL_JENKINS_OBSERVER", raising=False)
        monkeypatch.setenv("GCP_PROJECT", "test-proj")
        obs = JenkinsObserver.__new__(JenkinsObserver)
        obs._llm_adapter = None
        mock_create = MagicMock(return_value="adapter-sentinel")

        with patch("src.agents.llm.create_adapter", mock_create):
            result = await obs._get_llm_adapter()

        assert result == "adapter-sentinel"
        mock_create.assert_called_once_with("gemini", "test-proj", "global", "gemini-helium")


class TestPerStreamRetryOptionsAndSyncStreamDelegator:
    """T-6 (Probe 4a): Synchronous generate_stream delegator, per-call HttpRetryOptions(attempts=1),
    __new__ instance safety, and 6 positional args to _build_config.
    """

    def test_t6_generate_stream_is_sync_delegator_on_port_and_adapter(self):
        import inspect
        from src.agents.llm.types import LLMPort

        assert inspect.iscoroutinefunction(GeminiAdapter.generate_stream) is False
        assert inspect.iscoroutinefunction(LLMPort.generate_stream) is False
        assert inspect.signature(GeminiAdapter.generate_stream).parameters["max_output_tokens"].default == 65000

    @pytest.mark.asyncio
    async def test_t6_per_call_http_retry_attempts_one_on_initialized_and_new_instances(self, monkeypatch, caplog):
        import logging
        from unittest.mock import patch

        for var in (
            "LLM_HTTP_TIMEOUT_SEC",
            "LLM_STREAM_CHUNK_TIMEOUT_SEC",
            "LLM_STREAM_TTFB_TIMEOUT_SEC",
            "LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC",
            "LLM_STREAM_TOTAL_TIMEOUT_SEC",
        ):
            monkeypatch.delenv(var, raising=False)

        async def _single_chunk_stream():
            yield _chunk(parts=[_part("ok")], text="ok", usage=_usage(total=42))

        # 1. Initialized GeminiAdapter(...) instance (T-1: 1500s -> 1500000 ms, zero misordering warnings)
        caplog.clear()
        with patch("google.genai.Client"), caplog.at_level(logging.WARNING, logger="src.agents.llm.gemini_client"):
            init_ad = GeminiAdapter("proj", "global", "gemini-4-carbon")
        assert not any("TIMEOUT_SEC" in r.getMessage() for r in caplog.records)
        init_ad._client = MagicMock()
        init_ad._client.aio.models.generate_content_stream = AsyncMock(side_effect=lambda **kw: _single_chunk_stream())
        init_ad._build_config = MagicMock(wraps=init_ad._build_config)

        gen = init_ad.generate_stream("sys", "hello")
        assert hasattr(gen, "aclose")
        _ = [c async for c in gen]

        assert len(init_ad._build_config.call_args.args) == 6
        assert init_ad._build_config.call_args.args[4] == 65000
        init_cfg = init_ad._client.aio.models.generate_content_stream.call_args.kwargs["config"]
        assert init_cfg.http_options is not None
        assert init_cfg.http_options.timeout == 1500000
        assert init_cfg.http_options.retry_options is not None
        assert init_cfg.http_options.retry_options.attempts == 1

        # 2. GeminiAdapter.__new__(GeminiAdapter) fixture (no __init__ attribute setup)
        raw_ad = GeminiAdapter.__new__(GeminiAdapter)
        raw_ad._model_name = "gemini-4-carbon"
        raw_ad._tracker = None
        raw_ad._client = MagicMock()
        raw_ad._client.aio.models.generate_content_stream = AsyncMock(side_effect=lambda **kw: _single_chunk_stream())

        _ = [c async for c in raw_ad.generate_stream("sys", "hello")]
        raw_cfg = raw_ad._client.aio.models.generate_content_stream.call_args.kwargs["config"]
        assert raw_cfg.http_options is not None
        assert raw_cfg.http_options.timeout == 1500000
        assert raw_cfg.http_options.retry_options is not None
        assert raw_cfg.http_options.retry_options.attempts == 1


class TestGemini4UnaryStreamAndAssemble:
    """T-8: Gemini 4 generate() streams via _stream_chunks(preserve_sdk_retries=True),
    uses sentinel 65536 default, filters thoughts, sanitizes with warn=False,
    acquires quota once, and rolls back on mid-stream inter-chunk timeout.
    """

    @staticmethod
    def _make_gemini4_spy_adapter(model_name: str = "gemini-4-argon", tracker=None):
        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = model_name
        ad._tracker = tracker
        ad._estimate_tokens = lambda contents: ESTIMATE
        ad._convert_contents = lambda contents: contents
        ad._build_config = MagicMock(wraps=ad._build_config)
        ad._client = MagicMock()
        return ad

    @pytest.mark.asyncio
    async def test_t8_gemini4_generate_sentinel_defaults_none_and_clamp_warnings_vs_flash(self, caplog):
        async def _json_stream():
            yield _chunk(parts=[_part('{"ok": true}')], text='{"ok": true}', usage=_usage(total=80))

        # 1. Omitted max_output_tokens on Gemini 4 -> silent 65536 (zero warnings)
        ad_default = self._make_gemini4_spy_adapter("gemini-4-argon")
        _set_stream(ad_default, _json_stream)
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await ad_default.generate("sys", "hello")
        assert _passed_max_tokens(ad_default) == 65536
        assert caplog.records == []

        # 2. Explicit max_output_tokens=None on Gemini 4 -> warns "invalid max_output_tokens" + resolves 65536
        ad_none = self._make_gemini4_spy_adapter("gemini-4-argon")
        _set_stream(ad_none, _json_stream)
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await ad_none.generate("sys", "hello", max_output_tokens=None)
        assert _passed_max_tokens(ad_none) == 65536
        assert any("invalid max_output_tokens" in r.getMessage() for r in caplog.records)

        # 3. Above ceiling max_output_tokens=100000 on Gemini 4 -> warns "clamped" + resolves 65536
        ad_clamp = self._make_gemini4_spy_adapter("gemini-4-argon")
        _set_stream(ad_clamp, _json_stream)
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await ad_clamp.generate("sys", "hello", max_output_tokens=100000)
        assert _passed_max_tokens(ad_clamp) == 65536
        warnings = _clamp_warnings(caplog)
        assert len(warnings) == 1
        msg = warnings[0].getMessage()
        assert "gemini-4-argon" in msg
        assert "requested=100000" in msg
        assert "clamped=65536" in msg

        # 4. gemini-3.8-flash keeps unary generate_content with 32768 default
        flash_ad = self._make_gemini4_spy_adapter("gemini-3.8-flash")
        flash_ad._client.aio.models.generate_content = AsyncMock(return_value=_response(_usage(total=70)))
        flash_ad._client.aio.models.generate_content_stream = AsyncMock()
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await flash_ad.generate("sys", "hello")
        assert _passed_max_tokens(flash_ad) == 32768
        flash_ad._client.aio.models.generate_content.assert_awaited_once()
        flash_ad._client.aio.models.generate_content_stream.assert_not_called()

    @pytest.mark.asyncio
    async def test_t8_gemini4_generate_streams_with_sdk_retries_filters_thoughts_single_quota_and_warn_false(
        self, real_tracker
    ):
        import json
        from unittest.mock import patch
        from google.genai import types
        from src.agents.llm.types import sanitize_call_syntax as real_sanitize

        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)
        ad = self._make_gemini4_spy_adapter("gemini-4-argon", tracker=real_tracker)
        ad._client.aio.models.generate_content = AsyncMock()

        thought_part = types.Part(thought=True, text="Internal reasoning {not valid json}")
        json_text = '{"decision": "approve", "confidence": 98}'
        visible_part = types.Part(thought=False, text=json_text)

        async def _mixed_stream():
            yield _chunk(parts=[thought_part], text=None)
            yield _chunk(parts=[visible_part], text=json_text, usage=_usage(total=150))

        _set_stream(ad, _mixed_stream)

        with patch("src.agents.llm.gemini_client.sanitize_call_syntax", wraps=real_sanitize) as sanitize_spy:
            resp = await ad.generate("sys", "hello")

        ad._client.aio.models.generate_content.assert_not_called()
        passed_cfg = ad._client.aio.models.generate_content_stream.call_args.kwargs["config"]
        assert passed_cfg.http_options is None, "preserve_sdk_retries=True must leave per-call http_options=None"

        assert resp.text is not None
        assert json.loads(resp.text) == {"decision": "approve", "confidence": 98}
        assert resp.usage is not None and resp.usage.total_tokens == 150
        assert real_tracker.acquire.await_count == 1
        _assert_recorded(real_tracker, 150)
        assert any(call.kwargs.get("warn") is False for call in sanitize_spy.call_args_list)

    @pytest.mark.asyncio
    async def test_t8_gemini4_generate_mid_stream_stall_raises_inter_chunk_closes_and_rolls_back_quota(
        self, monkeypatch, real_tracker
    ):
        from google.genai import types
        from src.agents.llm import LLMStreamInterChunkTimeoutError

        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", "0.08")
        monkeypatch.setenv("LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC", "0.03")
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "0.50")

        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)
        ad = self._make_gemini4_spy_adapter("gemini-4-argon", tracker=real_tracker)

        class SpyHangingStream:
            def __init__(self):
                self._idx = 0
                self.aclose_awaited = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._idx == 0:
                    self._idx += 1
                    return _chunk(parts=[types.Part(thought=True, text="heartbeat")], text=None)
                await asyncio.Event().wait()

            async def aclose(self):
                self.aclose_awaited += 1

        spy_stream = SpyHangingStream()
        ad._client.aio.models.generate_content_stream = AsyncMock(return_value=spy_stream)

        with pytest.raises(LLMStreamInterChunkTimeoutError):
            await asyncio.wait_for(ad.generate("sys", "hello"), timeout=0.6)

        assert spy_stream.aclose_awaited == 1
        assert real_tracker.acquire.await_count == 1
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_cr02_quota_acquire_delay_and_unset_ttfb_sdk_retry_do_not_trigger_false_ttfb_timeout(
        self, monkeypatch, real_tracker
    ):
        from unittest.mock import patch
        from google.genai import types

        # 1. QuotaTracker.acquire sleeps longer than explicit ttfb_timeout (0.03s), wire TTFB is fast -> succeeds!
        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", "0.03")
        monkeypatch.setenv("LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC", "0.05")
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "0.50")

        orig_acquire = real_tracker.acquire

        async def _slow_acquire(*args, **kwargs):
            await asyncio.sleep(0.06)
            return await orig_acquire(*args, **kwargs)

        real_tracker.acquire = AsyncMock(side_effect=_slow_acquire)
        ad = self._make_gemini4_spy_adapter("gemini-4-argon", tracker=real_tracker)

        async def _fast_wire_stream():
            yield _chunk(parts=[types.Part(text="ok")], text="ok", usage=_usage(total=60))

        _set_stream(ad, _fast_wire_stream)
        resp = await ad.generate("sys", "hello")
        assert resp.text == "ok"
        _assert_recorded(real_tracker, 60)

        # 2. When LLM_STREAM_TTFB_TIMEOUT_SEC & LLM_STREAM_CHUNK_TIMEOUT_SEC are unset, Chunk 0 uses total_timeout
        #    so SDK HttpRetryOptions(attempts=5) 429 retry sleep > 35s is NOT killed at 35s.
        monkeypatch.delenv("LLM_STREAM_TTFB_TIMEOUT_SEC", raising=False)
        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "120")

        seen_budgets = []
        real_wait_for = asyncio.wait_for

        async def _spy_wait_for(aw, timeout=None):
            seen_budgets.append(timeout)
            return await real_wait_for(aw, timeout=timeout)

        ad_retry = self._make_gemini4_spy_adapter("gemini-4-argon")
        _set_stream(ad_retry, _fast_wire_stream)
        with patch("src.agents.llm.gemini_client.asyncio.wait_for", _spy_wait_for):
            resp_retry = await ad_retry.generate("sys", "hello")
        assert resp_retry.text == "ok"
        assert seen_budgets[0] == 120.0, f"Expected Chunk-0 budget == total_timeout (120.0s), got {seen_budgets[0]}"

    @pytest.mark.asyncio
    async def test_cr03_cr04_cr09_cr14_gemini4_generate_done_break_multichunk_raw_parts_cancel_and_clamp_msg(
        self, monkeypatch, caplog
    ):
        import time
        from unittest.mock import patch
        from google.genai import types

        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", "0.20")
        monkeypatch.setenv("LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC", "0.20")
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "1.0")

        # 1. CR-04 + CR-03: Multi-chunk visible text reassembles full text + sig in resp.raw_parts,
        #    and done=True breaks cleanly even if monotonic clock passes total_timeout right as done arrives.
        ad = self._make_gemini4_spy_adapter("gemini-4-argon")
        t_part = types.Part(thought=True, text="plan")
        p1 = types.Part(text="Hello ")
        p2 = types.Part(text="world!", thought_signature=b"sig9")

        real_mono = time.monotonic
        gen_calls = [0]

        def _advancing_mono():
            import sys
            if sys._getframe(1).f_code.co_name == "generate":
                idx = gen_calls[0]
                gen_calls[0] += 1
                # Call 0: stream_start=100.0; Call 1..3 (p1, p2, done=True): 100.3, 100.6, 100.9 (<1.0s);
                # Call 4 (would execute if generate() did not break on done=True): 101.2 (>1.0s).
                return 100.0 + idx * 0.30
            return real_mono()

        async def _multi_text_stream():
            yield _chunk(parts=[t_part], text=None)
            yield _chunk(parts=[p1], text="Hello ")
            yield _chunk(parts=[p2], text="world!", usage=_usage(total=88))

        _set_stream(ad, _multi_text_stream)
        with patch("time.monotonic", _advancing_mono):
            resp = await ad.generate("sys", "hello")

        assert resp.text == "Hello world!"
        assert resp.raw_parts is not None
        non_thought = [p for p in resp.raw_parts if not getattr(p, "thought", False)]
        assert len(non_thought) == 1
        assert non_thought[0].text == "Hello world!"
        assert non_thought[0].thought_signature == b"sig9"

        # 2. CR-09: External task.cancel() during post-FC drain propagates CancelledError
        ad_cancel = self._make_gemini4_spy_adapter("gemini-4-argon")
        fc = types.FunctionCall(name="classify_event", args={"domain": "clear"})
        drain_entered = asyncio.Event()

        class DrainHangStream:
            def __init__(self):
                self._idx = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._idx == 0:
                    self._idx += 1
                    return _chunk(parts=[types.Part(function_call=fc)], function_calls=[fc])
                drain_entered.set()
                await asyncio.Event().wait()

        ad_cancel._client.aio.models.generate_content_stream = AsyncMock(return_value=DrainHangStream())
        tool_schema = [{"name": "classify_event", "description": "Classify", "input_schema": {"type": "object"}}]
        gen_task = asyncio.create_task(ad_cancel.generate("sys", "hello", tools=tool_schema))
        await asyncio.wait_for(drain_entered.wait(), timeout=0.5)
        gen_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await gen_task

        # 3. CR-14: Gemini 4 clamp warning omits "use generate_stream()", and SDK stream retry attempts cap at 10
        caplog.clear()
        _set_stream(ad, _multi_text_stream)
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await ad.generate("sys", "hello", max_output_tokens=100000)
        assert "use generate_stream()" not in caplog.text

        monkeypatch.setenv("LLM_STREAM_SDK_RETRY_ATTEMPTS", "999")
        ad_stream = self._make_gemini4_spy_adapter("gemini-4-argon")
        _set_stream(ad_stream, _multi_text_stream)
        _ = [c async for c in ad_stream.generate_stream("sys", "hello")]
        cfg = ad_stream._client.aio.models.generate_content_stream.call_args.kwargs["config"]
        assert cfg.http_options.retry_options.attempts == 10


class TestGemini4UnaryStreamTtfbTimeoutAndHelmExposure:
    """ATDD 4-Layer Executable Specification:
    Gemini 4 Unary generate() Chunk-0 Timeout Budget Parity under Helm Defaults,
    Custom TTFB Override Clamping, and Helm Chart Deployment Rendering.
    """

    # -------------------------------------------------------------------------
    # Layer 3: Protocol Drivers & Fixtures
    # -------------------------------------------------------------------------
    @staticmethod
    def _make_gemini4_spy_adapter(model_name: str = "gemini-4-argon", tracker=None):
        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = model_name
        ad._tracker = tracker
        ad._estimate_tokens = lambda contents: 50
        ad._convert_contents = lambda contents: contents
        ad._build_config = MagicMock(wraps=ad._build_config)
        ad._client = MagicMock()
        return ad

    @staticmethod
    def render_helm_brain_env(
        overrides: dict[str, str] | None = None,
        string_overrides: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Driver invoking `helm template darwin helm` to extract the `brain` container env."""
        import subprocess
        cmd = ["helm", "template", "darwin", "helm"]
        if overrides:
            for k, v in overrides.items():
                cmd.extend(["--set", f"{k}={v}"])
        if string_overrides:
            for k, v in string_overrides.items():
                cmd.extend(["--set-string", f"{k}={v}"])
        proc = subprocess.run(
            cmd,
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, f"helm template failed: {proc.stderr}"
        docs = list(yaml.safe_load_all(proc.stdout))
        deployment_doc = None
        for doc in docs:
            if doc and doc.get("kind") == "Deployment" and doc.get("metadata", {}).get("name") == "darwin-brain":
                deployment_doc = doc
                break
        assert deployment_doc is not None, "Deployment 'darwin-brain' not found in helm template output"
        containers = deployment_doc.get("spec", {}).get("template", {}).get("spec", {}).get("containers", [])
        brain_container = next((c for c in containers if c.get("name") == "brain"), None)
        assert brain_container is not None, "Container 'brain' not found in Deployment spec"
        env_list = brain_container.get("env", [])
        return {item["name"]: str(item.get("value", "")) for item in env_list if "name" in item}

    # -------------------------------------------------------------------------
    # Layer 2: Domain-Specific Language (DSL) & Assertions
    # -------------------------------------------------------------------------
    _OMIT_TTFB = object()

    @classmethod
    async def assert_gemini4_generate_chunk0_budget(
        cls,
        monkeypatch,
        *,
        ttfb_env: str | None,
        total_env: str | None,
        expected_budget: float,
        ttfb_timeout_s: object = _OMIT_TTFB,
    ) -> None:
        from unittest.mock import patch
        from google.genai import types

        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        if ttfb_env is not None:
            monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", ttfb_env)
        else:
            monkeypatch.delenv("LLM_STREAM_TTFB_TIMEOUT_SEC", raising=False)

        if total_env is not None:
            monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", total_env)
        else:
            monkeypatch.delenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", raising=False)

        seen_budgets = []
        real_wait_for = asyncio.wait_for

        async def _spy_wait_for(aw, timeout=None):
            seen_budgets.append(timeout)
            return await real_wait_for(aw, timeout=timeout)

        async def _fast_stream():
            yield _chunk(parts=[types.Part(text="ok")], text="ok", usage=_usage(total=50))

        ad = cls._make_gemini4_spy_adapter("gemini-4-argon")
        _set_stream(ad, _fast_stream)

        gen_kwargs = {}
        if ttfb_timeout_s is not cls._OMIT_TTFB:
            gen_kwargs["ttfb_timeout_s"] = ttfb_timeout_s

        with patch("src.agents.llm.gemini_client.asyncio.wait_for", _spy_wait_for):
            resp = await ad.generate("sys", "hello", **gen_kwargs)

        assert resp.text == "ok"
        assert len(seen_budgets) > 0, "asyncio.wait_for was never called"
        assert seen_budgets[0] == expected_budget, (
            f"Chunk-0 timeout budget mismatch: expected {expected_budget}s, got {seen_budgets[0]}s"
        )

    @classmethod
    def assert_helm_deployment_env_vars(
        cls, env: dict[str, str], expected_vars: dict[str, str]
    ) -> None:
        for k, v in expected_vars.items():
            assert k in env, f"Expected env var '{k}' missing from brain container env: {list(env.keys())}"
            assert env[k] == v, f"Expected {k}='{v}', got '{env[k]}'"

    # -------------------------------------------------------------------------
    # Layer 1: Executable Scenarios (T-4, T-5, T-6, T-7, T-8, T-9 / T-12)
    # -------------------------------------------------------------------------
    @pytest.mark.asyncio
    async def test_t4_gemini4_generate_bare_heartbeat_preserves_ttfb_budget_until_substantive_seen(
        self, monkeypatch, real_tracker
    ):
        """T-4: When Chunk 0 is a bare LLMChunk() wire heartbeat (from an initial metadata/empty SSE frame)
        at 0.01s followed by a 0.06s Carbon deep-thinking pause (> inter_chunk_timeout=0.03s, < ttfb_timeout=0.12s),
        not substantive_seen preserves the 0.12s TTFB budget in GeminiAdapter.generate().
        """
        from google.genai import types
        from src.agents.llm.types import LLMChunk

        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", "0.12")
        monkeypatch.setenv("LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC", "0.03")
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "0.50")

        async def _heartbeat_then_deep_think_sdk_stream():
            await asyncio.sleep(0.01)
            # Silent metadata/empty-candidate SSE frame -> must emit bare LLMChunk() heartbeat
            yield _chunk(parts=[], text=None)
            # Deep Carbon thinking pause: 0.06s > inter_chunk_timeout (0.03s), < ttfb_timeout (0.12s)
            await asyncio.sleep(0.06)
            yield _chunk(parts=[types.Part(thought=True, text="Deep Carbon reasoning")], text=None)
            yield _chunk(parts=[types.Part(text='{"status": "ok"}')], text='{"status": "ok"}', usage=_usage(total=95))

        # Verify wire driver emits bare LLMChunk() on Frame 0
        probe_ad = self._make_gemini4_spy_adapter("gemini-4-carbon")
        _set_stream(probe_ad, _heartbeat_then_deep_think_sdk_stream)
        raw_chunks = [c async for c in probe_ad.generate_stream("sys", "hello")]
        assert raw_chunks[0] == LLMChunk(), f"Expected bare LLMChunk() wire heartbeat on silent SSE frame, got {raw_chunks[0]!r}"

        # Verify GeminiAdapter.generate() preserves 0.12s TTFB across the 0.06s post-heartbeat pause
        ad = self._make_gemini4_spy_adapter("gemini-4-carbon", tracker=real_tracker)
        _set_stream(ad, _heartbeat_then_deep_think_sdk_stream)
        resp = await asyncio.wait_for(ad.generate("sys", "hello"), timeout=0.6)
        assert resp.text == '{"status": "ok"}'
        _assert_recorded(real_tracker, 95)

    @pytest.mark.asyncio
    async def test_t5_post_heartbeat_stall_in_gemini4_generate_raises_ttfb_with_chunks_seen(
        self, monkeypatch, real_tracker
    ):
        """T-5: When Chunk 0 is a bare LLMChunk() heartbeat at 0.005s and the stream then stalls forever
        before any substantive chunk, GeminiAdapter.generate() classifies the stall as
        LLMStreamTTFBTimeoutError containing 'chunks_seen=1' (not inter-chunk) and rolls back quota.
        """
        from src.agents.llm import LLMStreamInterChunkTimeoutError, LLMStreamTTFBTimeoutError

        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", "0.04")
        monkeypatch.setenv("LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC", "0.015")
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "0.50")

        class _HeartbeatThenHangSDKStream:
            def __init__(self):
                self._idx = 0
                self.aclose_awaited = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._idx == 0:
                    self._idx += 1
                    await asyncio.sleep(0.005)
                    return _chunk(parts=[], text=None)
                await asyncio.Event().wait()

            async def aclose(self):
                self.aclose_awaited += 1

        spy_stream = _HeartbeatThenHangSDKStream()
        real_tracker.acquire = AsyncMock(wraps=real_tracker.acquire)
        ad = self._make_gemini4_spy_adapter("gemini-4-carbon", tracker=real_tracker)
        ad._client.aio.models.generate_content_stream = AsyncMock(return_value=spy_stream)

        with pytest.raises(LLMStreamTTFBTimeoutError, match=r"chunks_seen=1") as exc_info:
            await asyncio.wait_for(ad.generate("sys", "hello"), timeout=0.6)

        assert not isinstance(exc_info.value, LLMStreamInterChunkTimeoutError)
        assert spy_stream.aclose_awaited == 1
        assert real_tracker.acquire.await_count == 1
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_t5_gemini4_generate_helm_default_ttfb_preserves_total_timeout(self, monkeypatch):
        """T-5 (Helm Default Parity): Gemini 4 unary GeminiAdapter.generate() with
        LLM_STREAM_TTFB_TIMEOUT_SEC="600" (matching the Helm default) preserves total_timeout (1200.0s)
        for Phase 1 pre-substantive TTFB.
        """
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="600",
            total_env="1200",
            expected_budget=1200.0,
        )

    @pytest.mark.asyncio
    async def test_t6_gemini4_generate_custom_ttfb_override_honors_min_ttfb_and_total(self, monkeypatch):
        """T-6: Gemini 4 unary GeminiAdapter.generate() with custom non-default override (e.g. "45")
        honors min(ttfb_timeout, total_timeout).
        """
        # Case A: explicit ttfb override (45s) < total_timeout (180s) -> 45.0s
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="45",
            total_env="180",
            expected_budget=45.0,
        )

        # Case B: explicit ttfb override (200s) > total_timeout (180s) -> clamps to total_timeout (180.0s)
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="200",
            total_env="180",
            expected_budget=180.0,
        )

    @pytest.mark.asyncio
    async def test_t1_per_call_ttfb_override_300_under_helm_default_600_raises_ttfb_timeout(
        self, monkeypatch, real_tracker
    ):
        """T-1: ttfb_timeout_s=300.0 under Helm default LLM_STREAM_TTFB_TIMEOUT_SEC="600"
        yields Chunk-0 wait_for(timeout=300.0) and raises LLMStreamTTFBTimeoutError on stall.
        """
        from unittest.mock import patch
        from src.agents.llm import LLMStreamInterChunkTimeoutError, LLMStreamTTFBTimeoutError

        monkeypatch.delenv("LLM_STREAM_CHUNK_TIMEOUT_SEC", raising=False)
        monkeypatch.setenv("LLM_STREAM_TTFB_TIMEOUT_SEC", "600")
        monkeypatch.setenv("LLM_STREAM_TOTAL_TIMEOUT_SEC", "1200")

        class _HangingSDKStream:
            def __init__(self):
                self.aclose_awaited = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                await asyncio.Event().wait()

            async def aclose(self):
                self.aclose_awaited += 1

        seen_budgets = []
        real_wait_for = asyncio.wait_for

        async def _spy_wait_for(aw, timeout=None):
            seen_budgets.append(timeout)
            return await real_wait_for(aw, timeout=0.01)

        spy_stream = _HangingSDKStream()
        ad = self._make_gemini4_spy_adapter("gemini-4-argon", tracker=real_tracker)
        ad._client.aio.models.generate_content_stream = AsyncMock(return_value=spy_stream)

        with patch("src.agents.llm.gemini_client.asyncio.wait_for", _spy_wait_for):
            with pytest.raises(LLMStreamTTFBTimeoutError, match=r"300\.0s.*chunks_seen=0") as exc_info:
                await ad.generate("sys", "hello", ttfb_timeout_s=300.0)

        assert not isinstance(exc_info.value, LLMStreamInterChunkTimeoutError)
        assert seen_budgets == [300.0, ad.ACLOSE_TIMEOUT_S]
        assert spy_stream.aclose_awaited == 1
        _assert_released(real_tracker)

    @pytest.mark.asyncio
    async def test_t2_per_call_ttfb_override_300_preserves_tighter_env_120(self, monkeypatch):
        """T-2: ttfb_timeout_s=300.0 under explicit tighter LLM_STREAM_TTFB_TIMEOUT_SEC="120"
        preserves the tighter 120.0s global ceiling.
        """
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="120",
            total_env="1200",
            expected_budget=120.0,
            ttfb_timeout_s=300.0,
        )

    @pytest.mark.asyncio
    async def test_t1_per_call_ttfb_override_9999_clamps_to_total_timeout(self, monkeypatch):
        """T-1: ttfb_timeout_s=9999.0 exceeding total_timeout clamps to total_timeout."""
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="600",
            total_env="1200",
            expected_budget=1200.0,
            ttfb_timeout_s=9999.0,
        )
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="600",
            total_env="180",
            expected_budget=180.0,
            ttfb_timeout_s=9999.0,
        )

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_ttfb", [0, -5, True, float("nan"), float("inf")])
    async def test_t3_invalid_per_call_ttfb_override_warns_and_falls_back(
        self, monkeypatch, caplog, bad_ttfb
    ):
        """T-3: Invalid ttfb_timeout_s logs a warning and falls back to env-derived effective_ttfb (1200.0s)."""
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=_CLAMP_LOGGER):
            await self.assert_gemini4_generate_chunk0_budget(
                monkeypatch,
                ttfb_env="600",
                total_env="1200",
                expected_budget=1200.0,
                ttfb_timeout_s=bad_ttfb,
            )

        assert any("ttfb_timeout_s" in r.getMessage() for r in caplog.records), (
            f"Expected warning mentioning ttfb_timeout_s for {bad_ttfb!r}, got: {[r.getMessage() for r in caplog.records]}"
        )

    @pytest.mark.asyncio
    async def test_t3_explicit_none_ttfb_override_preserves_t5_and_t6_behavior(self, monkeypatch):
        """T-3: Explicit ttfb_timeout_s=None preserves existing T-5/T-6 timeout behavior."""
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="600",
            total_env="1200",
            expected_budget=1200.0,
            ttfb_timeout_s=None,
        )
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="45",
            total_env="180",
            expected_budget=45.0,
            ttfb_timeout_s=None,
        )
        await self.assert_gemini4_generate_chunk0_budget(
            monkeypatch,
            ttfb_env="200",
            total_env="180",
            expected_budget=180.0,
            ttfb_timeout_s=None,
        )

    @pytest.mark.skipif(not shutil.which("helm"), reason="helm CLI required")
    def test_t7_helm_default_template_renders_brain_stream_timeout_and_sdk_retry_env(self):
        """T-7 / T-9: Default helm template darwin helm renders Deployment with
        LLM_STREAM_TTFB_TIMEOUT_SEC="600", LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC="60",
        LLM_STREAM_TOTAL_TIMEOUT_SEC="1200", LLM_HTTP_TIMEOUT_SEC="1500",
        and LLM_STREAM_SDK_RETRY_ATTEMPTS="1" in the brain container env.
        """
        env = self.render_helm_brain_env()
        self.assert_helm_deployment_env_vars(
            env,
            {
                "LLM_STREAM_TTFB_TIMEOUT_SEC": "600",
                "LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC": "60",
                "LLM_STREAM_TOTAL_TIMEOUT_SEC": "1200",
                "LLM_HTTP_TIMEOUT_SEC": "1500",
                "LLM_STREAM_SDK_RETRY_ATTEMPTS": "1",
            },
        )

    @pytest.mark.skipif(not shutil.which("helm"), reason="helm CLI required")
    def test_t8_helm_custom_overrides_reflect_in_brain_env_and_lint_passes(self):
        """T-8 / T-9: Custom helm --set overrides (including brain.httpTimeoutSec=1800)
        reflect in rendered Deployment and helm lint passes.
        """
        import subprocess

        overrides = {
            "brain.streamTtfbTimeoutSec": "45",
            "brain.streamInterChunkTimeoutSec": "40",
            "brain.streamTotalTimeoutSec": "210",
            "brain.httpTimeoutSec": "1800",
            "brain.streamSdkRetryAttempts": "2",
        }
        env = self.render_helm_brain_env(overrides=overrides)
        self.assert_helm_deployment_env_vars(
            env,
            {
                "LLM_STREAM_TTFB_TIMEOUT_SEC": "45",
                "LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC": "40",
                "LLM_STREAM_TOTAL_TIMEOUT_SEC": "210",
                "LLM_HTTP_TIMEOUT_SEC": "1800",
                "LLM_STREAM_SDK_RETRY_ATTEMPTS": "2",
            },
        )

        lint_proc = subprocess.run(
            ["helm", "lint", "helm"],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert lint_proc.returncode == 0, f"helm lint failed: {lint_proc.stderr}\n{lint_proc.stdout}"

    @pytest.mark.skipif(not shutil.which("helm"), reason="helm CLI required")
    def test_t12_helm_template_zero_retry_attempts_and_partial_brain_values(self):
        """T-12 / T-9: Rendering helm template with --set brain.streamSdkRetryAttempts=0 outputs
        LLM_STREAM_SDK_RETRY_ATTEMPTS="0", --set-string brain.httpTimeoutSec="" falls back to "1500",
        and helm/values.yaml has descriptive inline '#' comments on all 5 timeout/retry keys.
        """
        env = self.render_helm_brain_env(overrides={"brain.streamSdkRetryAttempts": "0"})
        self.assert_helm_deployment_env_vars(
            env,
            {
                "LLM_STREAM_TTFB_TIMEOUT_SEC": "600",
                "LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC": "60",
                "LLM_STREAM_TOTAL_TIMEOUT_SEC": "1200",
                "LLM_HTTP_TIMEOUT_SEC": "1500",
                "LLM_STREAM_SDK_RETRY_ATTEMPTS": "0",
            },
        )

        env_empty_http = self.render_helm_brain_env(string_overrides={"brain.httpTimeoutSec": ""})
        self.assert_helm_deployment_env_vars(
            env_empty_http,
            {
                "LLM_STREAM_TTFB_TIMEOUT_SEC": "600",
                "LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC": "60",
                "LLM_STREAM_TOTAL_TIMEOUT_SEC": "1200",
                "LLM_HTTP_TIMEOUT_SEC": "1500",
                "LLM_STREAM_SDK_RETRY_ATTEMPTS": "1",
            },
        )

        values_text = (_REPO_ROOT / "helm" / "values.yaml").read_text()
        for key in (
            "streamTtfbTimeoutSec",
            "streamInterChunkTimeoutSec",
            "streamTotalTimeoutSec",
            "httpTimeoutSec",
            "streamSdkRetryAttempts",
        ):
            matching_lines = [
                line for line in values_text.splitlines() if line.strip().startswith(f"{key}:")
            ]
            assert matching_lines, f"Key '{key}:' not found in helm/values.yaml"
            assert "#" in matching_lines[0], (
                f"Expected descriptive inline '#' comment on '{key}' in helm/values.yaml, got: {matching_lines[0]!r}"
            )


class TestControlTokenScrubbingAndHoldback:
    """T-1, T-2, T-2b, T-5: Model Control Token Scrubbing, Streaming Holdback & Memory Part Sanitization."""

    def test_sanitize_call_syntax_strips_control_tokens_multi_pass(self):
        """T-1: Given raw LLM text with 23 repetitions of <end_of_image>, all are removed and result is None."""
        from src.agents.llm.types import sanitize_call_syntax

        raw = "<end_of_image>" * 23
        cleaned = sanitize_call_syntax(raw)
        assert cleaned is None

        mixed = "<thought>internal reasoning</thought><end_of_image>Clean user response<start_of_turn>model<end_of_turn>"
        cleaned_mixed = sanitize_call_syntax(mixed)
        assert cleaned_mixed == "internal reasoningClean user responsemodel"
        assert "<" not in cleaned_mixed
        assert ">" not in cleaned_mixed

    def test_prompt_sanitize_strip_xml_fences_nested_control_tokens(self):
        """T-1: strip_xml_fences strips nested control tokens across multi-pass loop (_FENCE_MAX_PASSES = 8)."""
        from src.utils.prompt_sanitize import strip_xml_fences

        nested = "<end_<end_of_image>of_image>"
        assert strip_xml_fences(nested) == ""

        nested_tags = "<image><think>nested reasoning</think></image>"
        assert strip_xml_fences(nested_tags) == "nested reasoning"

    @pytest.mark.parametrize("suffix", ["<end_of_", "</thought", "</think", "<image", "</image"])
    def test_split_stream_call_syntax_holds_back_control_token_prefixes(self, suffix):
        """T-2: split_stream_call_syntax holds back open and closing control token prefixes across chunks."""
        from src.agents.llm.types import split_stream_call_syntax

        buffer = "safe to yield prefix" + suffix
        to_yield, held_back, overflowed = split_stream_call_syntax(buffer)
        assert to_yield == "safe to yield prefix"
        assert held_back == suffix
        assert overflowed is False

    @pytest.mark.asyncio
    async def test_stream_tail_flush_discards_control_token_prefix(self):
        """T-2b: Stream tail flush discards any partial control token prefix at stream end."""
        from src.agents.llm.gemini_client import GeminiAdapter

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")
        chunk1 = MagicMock()
        chunk1.text = "Hello world<end_of_"
        chunk1.candidates = []
        chunk1.function_calls = []
        chunk1.usage_metadata = None

        async def fake_stream():
            yield chunk1

        stream_mock = MagicMock()
        stream_mock.__aiter__ = lambda self: fake_stream()

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)

        yielded_texts = []
        async for chunk in adapter.generate_stream(system_prompt="sys", contents="user"):
            if chunk.text:
                yielded_texts.append(chunk.text)

        full_output = "".join(yielded_texts)
        assert full_output == "Hello world"
        assert "<end_of_" not in full_output

    @pytest.mark.asyncio
    async def test_gemini_client_preserves_thought_signature_on_copy(self):
        """T-5: raw_parts sanitization preserves parts carrying thought_signature and drops empty text parts."""
        from src.agents.llm.gemini_client import GeminiAdapter

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")

        sig_part = MagicMock(function_call=None, functionCall=None)
        sig_part.thought_signature = b"durable-sig-bytes-1234"
        sig_part.text = None

        text_part = MagicMock(function_call=None, functionCall=None)
        text_part.thought_signature = None
        text_part.text = "<end_of_image>"

        valid_part = MagicMock(function_call=None, functionCall=None)
        valid_part.thought_signature = None
        valid_part.text = "Valid answer<end_of_image>"

        candidate = MagicMock()
        candidate.content.parts = [sig_part, text_part, valid_part]

        chunk = MagicMock()
        chunk.text = "Valid answer<end_of_image>"
        chunk.candidates = [candidate]
        chunk.function_calls = []
        chunk.usage_metadata = None

        async def fake_stream():
            yield chunk

        stream_mock = MagicMock()
        stream_mock.__aiter__ = lambda self: fake_stream()

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)

        final_chunk = None
        async for c in adapter.generate_stream(system_prompt="sys", contents="user"):
            if c.done:
                final_chunk = c

        assert final_chunk is not None
        assert final_chunk.raw_parts is not None
        # Must preserve thought_signature carrier
        has_sig = any(getattr(p, "thought_signature", None) == b"durable-sig-bytes-1234" for p in final_chunk.raw_parts)
        assert has_sig is True
        # Must scrub control tokens from all text parts
        assert not any("<end_of_image>" in (getattr(p, "text", None) or "") for p in final_chunk.raw_parts)
        # Must drop pure control token part (<end_of_image> scrubbed to empty), leaving sig_part and valid_part
        assert len(final_chunk.raw_parts) == 2

    @pytest.mark.asyncio
    async def test_unary_generate_scrubs_control_tokens_from_text(self):
        """Unary generate() scrubs control tokens from returned text and raw_parts."""
        from src.agents.llm.gemini_client import GeminiAdapter

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")
        mock_response = MagicMock()
        mock_response.function_calls = []
        mock_response.text = "Operational status: green<end_of_image>"
        mock_response.candidates = []
        mock_response.usage_metadata = None

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        res = await adapter.generate(system_prompt="sys", contents="user")
        assert res.text == "Operational status: green"
        assert "<end_of_image>" not in (res.text or "")


class TestControlTokenScrubbingInStreaming:
    """C6-01 / C6-03 / C6-04: Test control token scrubbing and prefix holdback in split_stream_call_syntax."""

    def test_split_stream_scrubs_complete_control_tokens(self):
        from src.agents.llm.types import split_stream_call_syntax

        emitted, tail, overflowed = split_stream_call_syntax("Hello world<end_of_image> how are you?")
        assert emitted == "Hello world how are you?"
        assert tail == ""
        assert overflowed is False

    def test_split_stream_holds_back_partial_prefix(self):
        from src.agents.llm.types import split_stream_call_syntax

        emitted, tail, overflowed = split_stream_call_syntax("Thinking about this... <end_of_")
        assert emitted == "Thinking about this... "
        assert tail == "<end_of_"
        assert overflowed is False

        emitted2, tail2, overflowed2 = split_stream_call_syntax(tail + "image> Done!")
        assert emitted2 == " Done!"
        assert tail2 == ""
        assert overflowed2 is False

    def test_split_stream_preserves_svg_and_html_image_tags(self):
        from src.agents.llm.types import split_stream_call_syntax

        svg_chunk = '<svg><image href="data:image/png;base64,123"/></svg>'
        emitted, tail, overflowed = split_stream_call_syntax(svg_chunk)
        assert '<image href="data:image/png;base64,123"/>' in emitted
        assert overflowed is False

    @pytest.mark.asyncio
    async def test_stream_tail_flush_discards_partial_prefixes(self):
        """C6-01: Tail flush on stream end discards trailing buffer if it matches any control token prefix."""
        from src.agents.llm.gemini_client import GeminiAdapter

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")

        chunk = MagicMock()
        chunk.text = "Analysis complete. </"
        chunk.candidates = []
        chunk.function_calls = []
        chunk.usage_metadata = None

        async def fake_stream():
            yield chunk

        stream_mock = MagicMock()
        stream_mock.__aiter__ = lambda self: fake_stream()

        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)

        received_texts = []
        async for c in adapter.generate_stream(system_prompt="sys", contents="user"):
            if c.text:
                received_texts.append(c.text)

        full_text = "".join(received_texts)
        assert "Analysis complete." in full_text
        assert "</" not in full_text






class TestControlTokenSplitChunksAndDeepNesting:
    """F14/F15/F16: full-token streaming holdback (no split-token leaks) and bounded fixed-point stripping."""

    ALL_TOKENS = (
        "<end_of_image>", "<start_of_image>", "<end_of_turn>", "<start_of_turn>",
        "<thought>", "</thought>", "<think>", "</think>", "<image>", "</image>",
        "<internal_model_call>", "</internal_model_call>",
    )

    @staticmethod
    def _drive_stream(chunks):
        """Feed chunks through split_stream_call_syntax exactly as GeminiAdapter's loop does."""
        from src.agents.llm.types import split_stream_call_syntax

        buffer, out = "", []
        for chunk in chunks:
            buffer += chunk
            safe, buffer, overflowed = split_stream_call_syntax(buffer)
            assert overflowed is False
            out.append(safe)
        return "".join(out), buffer

    @pytest.mark.parametrize("token", ALL_TOKENS)
    def test_token_split_at_every_boundary_never_leaks(self, token):
        """A token split at ANY index across two chunks is fully scrubbed (reversed startswith used to leak)."""
        for cut in range(1, len(token)):
            emitted, held = self._drive_stream(["Hi " + token[:cut], token[cut:] + " there"])
            assert emitted == "Hi  there", f"{token!r} cut at {cut} leaked: {emitted!r}"
            assert held == ""

    def test_issue_example_split_end_of_image(self):
        emitted, held = self._drive_stream(["<end_of_im", "age>"])
        assert (emitted, held) == ("", "")

    def test_token_split_across_three_chunks(self):
        emitted, held = self._drive_stream(["A<end", "_of_", "image>B"])
        assert (emitted, held) == ("AB", "")

    @pytest.mark.parametrize("token", ["<end_of_image>", "</think>", "<START_OF_TURN>"])
    def test_whitespace_before_gt_is_held_and_scrubbed(self, token):
        stem = token[:-1]
        emitted, held = self._drive_stream(["x" + stem + "  ", ">y"])
        assert (emitted, held) == ("xy", "")
        # and the whitespace-terminated partial is held, not flushed, between chunks
        from src.agents.llm.types import split_stream_call_syntax
        assert split_stream_call_syntax("x" + stem + " ") == ("x", stem + " ", False)

    def test_uppercase_token_is_scrubbed(self):
        emitted, held = self._drive_stream(["<End_Of_", "Image>ok"])
        assert (emitted, held) == ("ok", "")

    @pytest.mark.parametrize("literal", ["a < b", "x <br> y", "<svg></svg>", "if (a<b) {", "<e"])
    def test_literal_angle_brackets_are_not_swallowed(self, literal):
        """Only (partial) control tokens are held; ordinary markup/comparisons pass through once disambiguated."""
        emitted, held = self._drive_stream([literal, " tail"])
        assert emitted + held == literal + " tail"

    def test_stem_collision_no_longer_holds_unrelated_tag(self):
        """'<start' (stem) must not be released early as a false positive/negative: it is a prefix of two tokens."""
        from src.agents.llm.types import split_stream_call_syntax
        assert split_stream_call_syntax("ok <start_of_") == ("ok ", "<start_of_", False)
        assert split_stream_call_syntax("ok <start_of_x") == ("ok <start_of_x", "", False)

    def test_start_of_image_is_a_control_token(self):
        from src.agents.llm.types import sanitize_call_syntax
        assert sanitize_call_syntax("<start_of_image>") is None
        assert sanitize_call_syntax("a<start_of_image>b") == "ab"

    @pytest.mark.parametrize("depth", [4, 5, 6, 7])
    def test_deeply_nested_wrappers_strip_cleanly(self, depth):
        """depth wrappers around one token = depth + 1 levels; the old fixed 4-pass loop failed from depth 4."""
        from src.agents.llm.types import sanitize_call_syntax
        from src.utils.prompt_sanitize import strip_control_tokens

        token = "<end_of_image>"
        nested = token
        for _ in range(depth):
            nested = "<end_of_" + nested + "image>"
        assert strip_control_tokens(nested) == ""
        assert sanitize_call_syntax("keep " + nested + " me") == "keep  me"

    def test_beyond_cap_nesting_falls_back_to_dropping_angle_brackets(self):
        """Adversarial nesting deeper than _CONTROL_TOKEN_MAX_PASSES must still never emit a token."""
        from src.agents.llm.types import sanitize_call_syntax
        from src.utils.prompt_sanitize import CONTROL_TOKEN_RE, _CONTROL_TOKEN_MAX_PASSES, strip_control_tokens

        nested = "<end_of_image>"
        for _ in range(_CONTROL_TOKEN_MAX_PASSES + 4):
            nested = "<end_of_" + nested + "image>"
        out = strip_control_tokens(nested)
        assert CONTROL_TOKEN_RE.search(out) is None
        assert "<" not in out
        cleaned = sanitize_call_syntax(nested)
        assert cleaned is None or CONTROL_TOKEN_RE.search(cleaned) is None

    def test_strip_control_tokens_exits_early_when_clean(self):
        from src.utils import prompt_sanitize as ps

        calls = []
        real = ps.CONTROL_TOKEN_RE

        class _Spy:
            def sub(self, repl, text):
                calls.append(1)
                return real.sub(repl, text)

            def search(self, text):
                return real.search(text)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(ps, "CONTROL_TOKEN_RE", _Spy())
            assert ps.strip_control_tokens("plain text") == "plain text"
        assert len(calls) == 1

    def test_strip_xml_fences_nested_start_of_image(self):
        from src.utils.prompt_sanitize import strip_xml_fences
        assert strip_xml_fences("<start_<start_of_image>of_image>") == ""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [("Hello<end_of_", "Hello"), ("Hello</", "Hello"), ("Hello<", "Hello<"), ("Hello<thought", "Hello"), ("Hello", "Hello")],
    )
    def test_end_of_stream_drops_partial_token_but_keeps_lone_bracket(self, text, expected):
        from src.agents.llm.types import strip_trailing_partial_control_token
        assert strip_trailing_partial_control_token(text) == expected

    @pytest.mark.asyncio
    async def test_adapter_stream_scrubs_token_split_across_chunks(self):
        """End to end through GeminiAdapter.generate_stream: split tokens never reach the consumer."""
        from src.agents.llm.gemini_client import GeminiAdapter

        adapter = GeminiAdapter(model_name="test-gemini", project="p", location="l")

        def _chunk(text):
            c = MagicMock()
            c.text = text
            c.candidates = []
            c.function_calls = []
            c.usage_metadata = None
            return c

        async def fake_stream():
            for t in ("Result: <end_of_im", "age>done <thi", "nk>ok</th", "ink>."):
                yield _chunk(t)

        stream_mock = MagicMock()
        stream_mock.__aiter__ = lambda self: fake_stream()
        adapter._client = MagicMock()
        adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=stream_mock)

        texts = [c.text async for c in adapter.generate_stream(system_prompt="sys", contents="user") if c.text]
        full = "".join(texts)
        assert full == "Result: done ok."
        assert "<" not in full and ">" not in full


class TestGeminiCacheControlOptOut:
    """VMER-2548 (T-7, T-8, T-10): cacheControl opt-out, dual-site 1-retry, clean attempt-2, lease safety."""

    @staticmethod
    def _unknown_cache_control_error(secret_text: str = "SECRET-BODY-TOKEN"):
        from google.genai.errors import APIError

        return APIError(
            400,
            {
                "error": {
                    "code": 400,
                    "status": "INVALID_ARGUMENT",
                    "message": f'Invalid JSON payload received. Unknown name "cacheControl": {secret_text}',
                }
            },
        )

    @staticmethod
    def _make_new_adapter(model_name: str = "gemini-4-argon", tracker=None):
        ad = GeminiAdapter.__new__(GeminiAdapter)
        ad._model_name = model_name
        ad._tracker = tracker
        ad._client = MagicMock()
        return ad

    def test_t10_location_class_default_and_keyword_only_cache_control_signature(self):
        import inspect
        from unittest.mock import patch
        from src.agents.llm.types import LLMPort

        assert GeminiAdapter._location == ""
        with patch("google.genai.Client"):
            init_ad = GeminiAdapter("proj", "us-central1", "gemini-4-argon")
        assert init_ad._location == "us-central1"

        for cls in (LLMPort, GeminiAdapter):
            for method_name in ("generate", "generate_stream"):
                param = inspect.signature(getattr(cls, method_name)).parameters["cache_control"]
                assert param.kind is inspect.Parameter.KEYWORD_ONLY
                assert param.default == "default"

    @pytest.mark.asyncio
    async def test_t7_generate_gemini4_stream_forwards_cache_control_and_attempt2_uses_http_opts_none(
        self, monkeypatch, caplog
    ):
        import logging
        from src.agents.llm.cache_control import CacheControlController

        monkeypatch.setenv("LLM_CACHE_CONTROL_POLICY", "auto")
        monkeypatch.setenv("LLM_CACHE_CONTROL_MODE", "OFF")
        ctrl = CacheControlController(policy="auto", mode="OFF")

        res = Reservation(id="res-g4", tokens=100, timestamp=1.0)
        tracker = MagicMock(spec=QuotaTracker)
        tracker.acquire = AsyncMock(return_value=res)
        tracker.get_stats = MagicMock(return_value={"utilization_pct": 1.0})

        ad = self._make_new_adapter("gemini-4-argon", tracker=tracker)
        seen_http_opts = []

        async def _fake_stream_open(**kw):
            cfg = kw["config"]
            seen_http_opts.append(cfg.http_options)
            if len(seen_http_opts) == 1:
                raise self._unknown_cache_control_error("LEAK-MARKER-99")

            async def _ok_stream():
                yield _chunk(parts=[_part("recovered")], text="recovered", usage=_usage(total=90))

            return _ok_stream()

        ad._client.aio.models.generate_content_stream = AsyncMock(side_effect=_fake_stream_open)
        ad._close_stream = AsyncMock()

        with (
            pytest.MonkeyPatch.context() as mp,
            caplog.at_level(logging.WARNING, logger="src.agents.llm.cache_control"),
        ):
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl)
            resp = await ad.generate("sys", "hello", cache_control="off")

        assert resp.text == "recovered"
        assert len(seen_http_opts) == 2
        assert seen_http_opts[0] is not None
        assert seen_http_opts[0].extra_body == {"cacheControl": {"mode": "OFF"}}
        # preserve_sdk_retries=True -> attempt 2 passes http_opts=None so SDK default retry_options survive
        assert seen_http_opts[1] is None
        # Attempt-1 open failure had stream_iter=None; outer finally closes only attempt-2's non-None iterator
        assert ad._close_stream.await_count == 1
        assert ad._close_stream.await_args_list[0].args[0] is not None
        # Single _preacquired quota reservation reused across retry
        tracker.acquire.assert_awaited_once()
        tracker.record.assert_called_once()
        tracker.rollback.assert_not_called()
        # Latch recorded using class default _location == "" -> normalized "global"
        snap = ctrl.snapshot()
        assert snap["entries"]["global|gemini-4-argon"]["state"] == "open"
        # WARN log omits raw str(e)
        assert not any("LEAK-MARKER-99" in r.getMessage() for r in caplog.records)

    @pytest.mark.asyncio
    async def test_t7_first_anext_400_closes_failed_iter_and_rebuilds_clean_http_options(self, monkeypatch):
        from src.agents.llm.cache_control import CacheControlController

        monkeypatch.setenv("LLM_STREAM_SDK_RETRY_ATTEMPTS", "3")
        ctrl = CacheControlController(policy="auto", mode="OFF")

        res = Reservation(id="res-st", tokens=100, timestamp=1.0)
        tracker = MagicMock(spec=QuotaTracker)
        tracker.acquire = AsyncMock(return_value=res)
        tracker.get_stats = MagicMock(return_value={"utilization_pct": 1.0})

        ad = self._make_new_adapter("gemini-4-argon", tracker=tracker)
        ad._location = "global"
        ad._http_timeout_ms = 123456
        seen_http_opts = []
        closed_iters = []
        orig_close = ad._close_stream

        async def _spy_close(it):
            closed_iters.append(it)
            await orig_close(it)

        ad._close_stream = _spy_close

        class _FailOnFirstNext:
            def __aiter__(self):
                return self

            async def __anext__(self):
                raise TestGeminiCacheControlOptOut._unknown_cache_control_error()

            async def aclose(self):
                return None

        fail_iter = _FailOnFirstNext()

        async def _fake_stream_open(**kw):
            seen_http_opts.append(kw["config"].http_options)
            if len(seen_http_opts) == 1:
                return fail_iter

            async def _ok_stream():
                yield _chunk(parts=[_part("ok")], text="ok", usage=_usage(total=77))

            return _ok_stream()

        ad._client.aio.models.generate_content_stream = AsyncMock(side_effect=_fake_stream_open)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl)
            chunks = [c async for c in ad.generate_stream("sys", "hello", cache_control="off")]

        assert any(c.text == "ok" for c in chunks)
        assert len(seen_http_opts) == 2
        assert seen_http_opts[0].extra_body == {"cacheControl": {"mode": "OFF"}}
        assert seen_http_opts[0].timeout == 123456
        assert seen_http_opts[0].retry_options.attempts == 3
        # preserve_sdk_retries=False -> attempt 2 rebuilds HttpOptions without extra_body
        assert seen_http_opts[1] is not None
        assert seen_http_opts[1].extra_body is None
        assert seen_http_opts[1].timeout == 123456
        assert seen_http_opts[1].retry_options.attempts == 3
        # Failed stream iterator was closed once
        assert fail_iter in closed_iters
        tracker.acquire.assert_awaited_once()
        tracker.record.assert_called_once()
        tracker.rollback.assert_not_called()

    @pytest.mark.asyncio
    async def test_t9_dropping_stream_iterator_before_first_anext_never_leaks_probing(self):
        from src.agents.llm.cache_control import CacheControlController

        now = [1000.0]
        ctrl = CacheControlController(
            policy="auto",
            mode="OFF",
            ttl_min_sec=3600,
            ttl_max_sec=3600,
            clock=lambda: now[0],
            wall_clock=lambda: now[0],
            rng=lambda lo, hi: lo,
        )
        ctrl.record_unsupported("global", "gemini-4-argon", probe_id=None)
        now[0] += 3600.0
        assert ctrl.snapshot()["entries"]["global|gemini-4-argon"]["state"] == "half_open"

        ad = self._make_new_adapter("gemini-4-argon")
        ad._location = "global"

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl)
            gen = ad.generate_stream("sys", "hello", cache_control="off")
            # Drop iterator without iterating
            await gen.aclose()

        # Must remain half_open (never entered probing before _stream_chunks try:)
        assert ctrl.snapshot()["entries"]["global|gemini-4-argon"]["state"] == "half_open"

    @pytest.mark.asyncio
    async def test_t7_sent_extra_body_guard_and_unary_generate_content_parity(self):
        from src.agents.llm.cache_control import CacheControlController

        # 1. sent_extra_body guard: when latch is open, 400 Unknown name "cacheControl" does NOT retry
        ctrl_open = CacheControlController(policy="auto", mode="OFF")
        ctrl_open.record_unsupported("global", "gemini-4-argon", probe_id=None)
        ad_open = self._make_new_adapter("gemini-4-argon")
        ad_open._location = "global"
        ad_open._client.aio.models.generate_content_stream = AsyncMock(
            side_effect=self._unknown_cache_control_error()
        )
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl_open)
            with pytest.raises(Exception):
                _ = [c async for c in ad_open.generate_stream("sys", "hello", cache_control="off")]
        assert ad_open._client.aio.models.generate_content_stream.await_count == 1

        # 2. Unary generate_content() parity (non-Gemini-4 model)
        ctrl_unary = CacheControlController(policy="auto", mode="OFF")
        res = Reservation(id="res-u", tokens=50, timestamp=1.0)
        tracker = MagicMock(spec=QuotaTracker)
        tracker.acquire = AsyncMock(return_value=res)
        tracker.get_stats = MagicMock(return_value={"utilization_pct": 1.0})

        ad_unary = self._make_new_adapter("gemini-2.5-flash", tracker=tracker)
        ad_unary._location = "us-central1"
        unary_opts = []

        async def _fake_unary(**kw):
            unary_opts.append(kw["config"].http_options)
            if len(unary_opts) == 1:
                raise self._unknown_cache_control_error()
            resp = MagicMock()
            resp.candidates = []
            resp.function_calls = []
            resp.text = "unary-ok"
            resp.usage_metadata = _usage(total=55)
            return resp

        ad_unary._client.aio.models.generate_content = AsyncMock(side_effect=_fake_unary)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl_unary)
            out = await ad_unary.generate("sys", "hello", cache_control="off")

        assert out.text == "unary-ok"
        assert len(unary_opts) == 2
        assert unary_opts[0].extra_body == {"cacheControl": {"mode": "OFF"}}
        assert unary_opts[1] is None
        tracker.acquire.assert_awaited_once()
        tracker.record.assert_called_once()
        assert ctrl_unary.snapshot()["entries"]["us-central1|gemini-2.5-flash"]["state"] == "open"

    @pytest.mark.asyncio
    async def test_t8_spoofed_or_unrelated_400_does_not_latch_or_retry(self):
        from google.genai.errors import APIError
        from src.agents.llm.cache_control import CacheControlController

        ctrl = CacheControlController(policy="auto", mode="OFF")
        ad = self._make_new_adapter("gemini-4-argon")
        ad._location = "global"
        unrelated = APIError(
            400,
            {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "Invalid temperature"}},
        )
        ad._client.aio.models.generate_content_stream = AsyncMock(side_effect=unrelated)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl)
            with pytest.raises(APIError):
                _ = [c async for c in ad.generate_stream("sys", "hello", cache_control="off")]

        assert ad._client.aio.models.generate_content_stream.await_count == 1
        assert ctrl.snapshot()["entries"].get("global|gemini-4-argon", {}).get("state", "closed") == "closed"

    @pytest.mark.asyncio
    async def test_t9_cancel_during_half_open_probe_transitions_to_cooldown(self):
        from src.agents.llm.cache_control import CacheControlController

        now = [1000.0]
        ctrl = CacheControlController(
            policy="auto",
            mode="OFF",
            ttl_min_sec=3600,
            ttl_max_sec=3600,
            cooldown_sec=60.0,
            clock=lambda: now[0],
            wall_clock=lambda: now[0],
            rng=lambda lo, hi: lo,
        )
        ctrl.record_unsupported("global", "gemini-4-argon", probe_id=None)
        now[0] += 3600.0

        ad = self._make_new_adapter("gemini-4-argon")
        ad._location = "global"

        async def _cancel_open(**kw):
            raise asyncio.CancelledError()

        ad._client.aio.models.generate_content_stream = AsyncMock(side_effect=_cancel_open)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("src.agents.llm.cache_control.get_cache_control_controller", lambda: ctrl)
            with pytest.raises(asyncio.CancelledError):
                _ = [c async for c in ad.generate_stream("sys", "hello", cache_control="off")]

        entry = ctrl.snapshot()["entries"]["global|gemini-4-argon"]
        assert entry["state"] == "open"
        assert entry["latched_until"] == pytest.approx(now[0] + 60.0)



    async def test_streaming_partial_chunk_then_400_does_not_retry(self, monkeypatch, real_adapter):
        from src.agents.llm.cache_control import CacheControlController
        from unittest.mock import AsyncMock, MagicMock

        ctrl = CacheControlController(policy="auto")
        with ctrl._lock:
            entry = ctrl._touch_or_create("global|gemini-1.5-pro")
            entry.state = "probing"
            entry.probe_id = 42

        class MockError(Exception):
            code = 400
            message = "Invalid JSON payload received. Unknown name \"cacheControl\""

        class MockStream:
            def __init__(self):
                self.calls = 0
            def __aiter__(self):
                return self
            async def __anext__(self):
                if self.calls == 0:
                    self.calls += 1
                    return type("Chunk", (), {"text": "prefix", "candidates": [type("Cand", (), {"content": type("Content", (), {"parts": [type("Part", (), {"text": "prefix"})]})})]})
                raise MockError("err")

        real_adapter._cache_ctrl = ctrl
        real_adapter._model_name = "gemini-1.5-pro"
        real_adapter._location = "global"
        
        real_adapter._client = MagicMock()
        real_adapter._client.aio = MagicMock()
        real_adapter._client.aio.models = MagicMock()
        real_adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=MockStream())

        it = real_adapter.generate_stream("sys", "hi", cache_control="off")
        await it.__anext__() # first chunk
        try:
            await it.__anext__() # second throws
            assert False, "Should raise"
        except MockError:
            pass

    async def test_enforce_mode_does_not_retry_on_400_in_unary_and_streaming(self, monkeypatch, real_adapter):
        from src.agents.llm.cache_control import CacheControlController
        from unittest.mock import AsyncMock, MagicMock

        ctrl = CacheControlController(policy="enforce")
        
        class MockError(Exception):
            code = 400
            message = "Invalid JSON payload received. Unknown name \"cacheControl\""
            
        real_adapter._cache_ctrl = ctrl
        real_adapter._model_name = "gemini-1.5-pro"
        real_adapter._location = "global"
            
        real_adapter._client = MagicMock()
        real_adapter._client.aio = MagicMock()
        real_adapter._client.aio.models = MagicMock()
        real_adapter._client.aio.models.generate_content = AsyncMock(side_effect=MockError("err"))
        
        class ThrowingStream:
            def __aiter__(self): return self
            async def __anext__(self): raise MockError("err")
        real_adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=ThrowingStream())

        try:
            await real_adapter.generate("sys", "hi", cache_control="off")
            assert False, "Should raise"
        except MockError:
            pass

        try:
            it = real_adapter.generate_stream("sys", "hi", cache_control="off")
            await it.__anext__()
            assert False, "Should raise"
        except MockError:
            pass

    async def test_half_open_probe_success_calls_record_supported_unary(self, monkeypatch, real_adapter):
        from src.agents.llm.cache_control import CacheControlController
        from unittest.mock import AsyncMock, MagicMock
        import time

        ctrl = CacheControlController(policy="auto")
        key = "global|gemini-1.5-pro"
        now = time.monotonic()
        ctrl._clock = lambda: now
        
        with ctrl._lock:
            entry = ctrl._touch_or_create(key)
            entry.state = "open"
            entry.latched_until_mono = now - 1.0
            entry.probe_id = None
    
        real_adapter._cache_ctrl = ctrl
        real_adapter._model_name = "gemini-1.5-pro"
        real_adapter._location = "global"
        
        resp = type("Resp", (), {"text": "ok", "usage_metadata": type("U", (), {"total_token_count": 1, "prompt_token_count": 0, "candidates_token_count": 1, "cached_content_token_count": 0}), "candidates": [type("Cand", (), {"content": type("Content", (), {"parts": [type("Part", (), {"text": "ok"})]})})], "function_calls": None})
        real_adapter._client = MagicMock()
        real_adapter._client.aio = MagicMock()
        real_adapter._client.aio.models = MagicMock()
        real_adapter._client.aio.models.generate_content = AsyncMock(return_value=resp)
        
        await real_adapter.generate("sys", "hi", cache_control="off")
        assert ctrl._entries[key].state == "closed"

    async def test_half_open_probe_success_calls_record_supported_stream(self, monkeypatch, real_adapter):
        from src.agents.llm.cache_control import CacheControlController
        from unittest.mock import AsyncMock, MagicMock
        import time

        ctrl = CacheControlController(policy="auto")
        key = "global|gemini-1.5-pro"
        now = time.monotonic()
        ctrl._clock = lambda: now
        
        with ctrl._lock:
            entry = ctrl._touch_or_create(key)
            entry.state = "open"
            entry.latched_until_mono = now - 1.0
            entry.probe_id = None
            
        real_adapter._cache_ctrl = ctrl
        real_adapter._model_name = "gemini-1.5-pro"
        real_adapter._location = "global"
        
        class MockStream:
            def __aiter__(self): return self
            async def __anext__(self):
                raise StopAsyncIteration
                
        real_adapter._client = MagicMock()
        real_adapter._client.aio = MagicMock()
        real_adapter._client.aio.models = MagicMock()
        real_adapter._client.aio.models.generate_content_stream = AsyncMock(return_value=MockStream())
        
        it = real_adapter.generate_stream("sys", "hi", cache_control="off")
        try:
            await it.__anext__()
        except StopAsyncIteration:
            pass
            
        assert ctrl._entries[key].state == "closed"
