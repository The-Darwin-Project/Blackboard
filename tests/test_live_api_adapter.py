# BlackBoard/tests/test_live_api_adapter.py
"""Tests for LiveAPIAdapter duplicate review handling."""
import pytest
import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch, ANY
from src.adapters.live_api_adapter import LiveAPIAdapter

@pytest.mark.asyncio
async def test_duplicate_system_review_returns_existing():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._shadow = False
    adapter._brain = None
    adapter._blackboard = MagicMock()
    adapter._blackboard.get_active_events = AsyncMock(return_value=["evt-1"])
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value="evt-12345")
    adapter._blackboard.get_event = AsyncMock(return_value=MagicMock(status="active"))
    
    result = await adapter._tool_create_system_review(reason="test review pattern")
    assert "evt-12345" in result
    assert "Review already active" in result

# T-1: BLOCKING behavior injection
def test_build_live_tools_blocking():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._rag_enabled = False
    adapter._rag_corpus_id = ""
    
    try:
        from google.genai import types
        tools = adapter._build_live_tools(types)
        assert len(tools) >= 1
        funcs = tools[0].function_declarations
        assert len(funcs) == 12
        for f in funcs:
            assert f.behavior == types.Behavior.BLOCKING
    except ImportError:
        class MockTypes:
            Tool = MagicMock()
            FunctionDeclaration = MagicMock()
            Behavior = MagicMock(side_effect=lambda x: f"Behavior.{x}")
            Behavior.BLOCKING = "Behavior.BLOCKING"
                
        adapter._build_live_tools(MockTypes)
        assert MockTypes.FunctionDeclaration.call_count == 12
        for call in MockTypes.FunctionDeclaration.call_args_list:
            assert call.kwargs.get("behavior") == MockTypes.Behavior.BLOCKING

# T-2: LiveConnectConfig construction (fresh)
@pytest.mark.asyncio
async def test_connect_fresh(monkeypatch):
    monkeypatch.delenv("SYSTEM2_TEMPERATURE", raising=False)
    monkeypatch.delenv("SYSTEM2_MAX_TOKENS", raising=False)
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx
    
    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])
    
    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()

    await adapter._connect()

    adapter._client.aio.live.connect.assert_called_once()
    config = adapter._client.aio.live.connect.call_args.kwargs["config"]
    assert "TEXT" in [m.name for m in config.response_modalities]
    assert config.session_resumption is None
    assert config.thinking_config.include_thoughts is True
    assert config.generation_config is None
    assert config.temperature is None
    assert config.max_output_tokens == 4096
    
    # Wait for the mocked tasks to complete
    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_connect_fresh_gemini_3_8_live(monkeypatch):
    monkeypatch.delenv("SYSTEM2_TEMPERATURE", raising=False)
    monkeypatch.delenv("SYSTEM2_MAX_TOKENS", raising=False)
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "eu"
    adapter._model = "gemini-3.8-live"
    
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx
    
    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])
    
    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()

    await adapter._connect()

    adapter._client.aio.live.connect.assert_called_once()
    config = adapter._client.aio.live.connect.call_args.kwargs["config"]
    assert config.output_audio_transcription is not None
    assert config.response_modalities is None
    assert config.session_resumption is None
    assert config.thinking_config.include_thoughts is True
    assert config.context_window_compression is not None
    assert config.generation_config is None
    assert config.temperature is None
    assert config.max_output_tokens == 4096
    
    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_connect_explicit_system2_temperature_override(monkeypatch):
    monkeypatch.setenv("SYSTEM2_TEMPERATURE", "0.7")
    monkeypatch.setenv("SYSTEM2_MAX_TOKENS", "8192")
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "eu"
    adapter._model = "gemini-3.8-live"

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx

    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])

    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()

    await adapter._connect()

    adapter._client.aio.live.connect.assert_called_once()
    config = adapter._client.aio.live.connect.call_args.kwargs["config"]
    assert config.generation_config is None
    assert config.temperature == 0.7
    assert config.max_output_tokens == 8192

    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_connect_invalid_system2_temperature_uses_default(monkeypatch):
    monkeypatch.setenv("SYSTEM2_TEMPERATURE", "not-a-float")
    monkeypatch.delenv("SYSTEM2_MAX_TOKENS", raising=False)
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "eu"
    adapter._model = "gemini-3.8-live"

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx

    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])

    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()

    await adapter._connect()

    adapter._client.aio.live.connect.assert_called_once()
    config = adapter._client.aio.live.connect.call_args.kwargs["config"]
    assert config.generation_config is None
    assert config.temperature is None
    assert config.max_output_tokens == 4096

    await asyncio.sleep(0.01)

# T-3: LiveConnectConfig resumption
@pytest.mark.asyncio
async def test_connect_resumption():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx
    
    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = "h123"
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])

    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()

    await adapter._connect()

    adapter._client.aio.live.connect.assert_called_once()
    config = adapter._client.aio.live.connect.call_args.kwargs["config"]
    assert config.session_resumption.handle == "h123"

    await asyncio.sleep(0.01)

# T-4: Thought vs text demuxing
@pytest.mark.asyncio
async def test_process_message_demuxes_interleaved_parts():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._text_buffer = []
    adapter._broadcast = AsyncMock()
    adapter._last_pulse_event_id = "evt-1"
    adapter._active_meta_event_id = None
    adapter._collecting_handoff = False
    adapter._awaiting_jarvis_reply = False

    msg = MagicMock()
    msg.server_content.model_turn.parts = [
        MagicMock(thought=True, text="thinking"),
        MagicMock(thought=False, text="hello")
    ]
    msg.server_content.turn_complete = False
    msg.text = None
    msg.tool_call = None
    msg.go_away = None
    msg.session_resumption_update = None

    part1 = MagicMock()
    part1.thought = True
    part1.text = "thinking"
    
    part2 = MagicMock()
    part2.thought = False
    part2.text = "hello"
    
    msg.server_content.model_turn.parts = [part1, part2]

    await adapter._process_message(msg)

    adapter._broadcast.assert_any_call({
        "type": "cortex_thinking",
        "thought": "thinking",
        "event_id": "evt-1"
    })
    
    assert adapter._text_buffer == ["hello"]


@pytest.mark.asyncio
async def test_process_message_thought_only_does_not_leak_to_text_buffer():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._broadcast = AsyncMock()
    adapter._active_meta_event_id = "evt-1"
    adapter._awaiting_jarvis_reply = False

    msg = MagicMock()
    part = MagicMock()
    part.thought = True
    part.text = "internal thought reasoning"
    msg.server_content.model_turn.parts = [part]
    msg.server_content.turn_complete = False
    msg.text = "internal thought reasoning"
    msg.tool_call = None
    msg.go_away = None
    msg.session_resumption_update = None

    await adapter._process_message(msg)

    adapter._broadcast.assert_called_once_with({
        "type": "cortex_thinking",
        "thought": "internal thought reasoning",
        "event_id": "evt-1"
    })
    assert adapter._text_buffer == []


# T-5: Tool execution exception safety
@pytest.mark.asyncio
async def test_handle_tool_call_exception_safety():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._tool_list_active_events = AsyncMock(side_effect=ValueError("broken"))
    
    result = await adapter._handle_tool_call("list_active_events", {})
    assert result == "Error: broken"

def _make_connect_adapter(handle=None, failures=0):
    """Adapter wired so _connect() runs against a mocked Live API client."""
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    adapter._resumption_handle = handle
    adapter._handle_connect_failures = failures
    adapter._last_pulse_event_id = "evt-1"
    adapter._replay_pending_context = AsyncMock()
    adapter._running = True
    adapter._session = None
    adapter._session_ctx = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._client = MagicMock()
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])
    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()
    return adapter


def _mock_ctx():
    ctx = AsyncMock()
    ctx.__aenter__.return_value = MagicMock()
    return ctx


# T-9: Resumption handle is only dropped after consecutive failures
@pytest.mark.asyncio
async def test_reconnect_resumption_rejection_fallback():
    """Second consecutive failure with a handle presumes it stale and retries fresh in the same call."""
    adapter = _make_connect_adapter(handle="stale-handle", failures=1)
    mock_ctx = _mock_ctx()

    connect_calls = []
    def mock_connect(*args, **kwargs):
        connect_calls.append(adapter._resumption_handle)
        if len(connect_calls) == 1:
            raise Exception("Invalid session resumption handle")
        return mock_ctx

    adapter._client.aio.live.connect.side_effect = mock_connect

    await adapter._connect()

    assert connect_calls == ["stale-handle", None]
    assert adapter._resumption_handle is None
    assert adapter._handle_connect_failures == 0
    assert adapter._session is not None
    # Replay is owned by _try_reconnect, never by _connect
    adapter._replay_pending_context.assert_not_called()
    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_connect_keeps_handle_on_single_transient_failure():
    adapter = _make_connect_adapter(handle="good-handle", failures=0)
    adapter._client.aio.live.connect.side_effect = Exception("503 backend unavailable")

    await adapter._connect()

    # No zero-backoff retry, handle retained, failure counted, session left unset
    adapter._client.aio.live.connect.assert_called_once()
    assert adapter._resumption_handle == "good-handle"
    assert adapter._handle_connect_failures == 1
    assert adapter._session is None
    adapter._replay_pending_context.assert_not_called()


@pytest.mark.asyncio
async def test_connect_drops_handle_only_on_second_consecutive_failure():
    adapter = _make_connect_adapter(handle="h", failures=0)
    handles = []
    def failing_connect(*args, **kwargs):
        handles.append(adapter._resumption_handle)
        raise Exception("down")
    adapter._client.aio.live.connect.side_effect = failing_connect

    await adapter._connect()  # failure 1: handle kept, no retry
    assert handles == ["h"]
    assert adapter._resumption_handle == "h"

    await adapter._connect()  # failure 2: handle dropped, one fresh retry (which also fails)
    assert handles == ["h", "h", None]
    assert adapter._resumption_handle is None
    assert adapter._handle_connect_failures == 0
    assert adapter._session is None


@pytest.mark.asyncio
async def test_connect_success_resets_failure_counter():
    adapter = _make_connect_adapter(handle="h", failures=1)
    adapter._client.aio.live.connect.return_value = _mock_ctx()

    await adapter._connect()

    assert adapter._resumption_handle == "h"
    assert adapter._handle_connect_failures == 0
    assert adapter._session is not None
    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_connect_without_handle_does_not_retry_on_failure():
    adapter = _make_connect_adapter(handle=None)
    adapter._client.aio.live.connect.side_effect = Exception("down")

    await adapter._connect()

    adapter._client.aio.live.connect.assert_called_once()
    assert adapter._session is None
    assert adapter._handle_connect_failures == 0


# Session leak: a failure after the session opened must close it before any retry
@pytest.mark.asyncio
async def test_connect_closes_session_opened_before_retry():
    adapter = _make_connect_adapter(handle="stale-handle", failures=1)
    ctx1, ctx2 = _mock_ctx(), _mock_ctx()
    events = []

    async def exit1(*args):
        events.append("exit1")
    ctx1.__aexit__.side_effect = exit1

    async def enter2(*args):
        events.append("enter2")
        return MagicMock()
    ctx2.__aenter__.side_effect = enter2

    adapter._client.aio.live.connect.side_effect = [ctx1, ctx2]
    adapter._start_tasks = MagicMock(side_effect=[Exception("tasks failed"), None])

    await adapter._connect()

    assert adapter._client.aio.live.connect.call_count == 2
    ctx1.__aexit__.assert_awaited_once()
    ctx2.__aexit__.assert_not_awaited()
    # First session torn down before the retry opened the second
    assert events == ["exit1", "enter2"]
    assert adapter._session_ctx is ctx2
    assert adapter._resumption_handle is None
    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_connect_closes_partial_session_without_retry():
    adapter = _make_connect_adapter(handle=None)
    ctx = _mock_ctx()
    adapter._client.aio.live.connect.return_value = ctx
    
    def failing_start_tasks():
        adapter._receive_task = MagicMock(done=MagicMock(return_value=True))
        adapter._idle_watchdog_task = MagicMock(done=MagicMock(return_value=True))
        raise Exception("tasks failed")

    adapter._start_tasks = MagicMock(side_effect=failing_start_tasks)

    await adapter._connect()
    await asyncio.sleep(0.01)

    ctx.__aexit__.assert_awaited_once()
    assert adapter._session is None
    assert adapter._session_ctx is None
    assert adapter._receive_task.done()
    assert adapter._idle_watchdog_task.done()


@pytest.mark.asyncio
async def test_abort_partial_connect_swallows_close_error():
    adapter = _make_connect_adapter()
    ctx = _mock_ctx()
    ctx.__aexit__.side_effect = RuntimeError("already closed")
    adapter._session_ctx = ctx
    adapter._session = MagicMock()

    await adapter._abort_partial_connect()

    assert adapter._session is None
    assert adapter._session_ctx is None


def _make_reconnect_adapter():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._running = True
    adapter._generating_report = False
    adapter._last_pulse_time = 1000.0
    adapter._session = None
    adapter._brain = MagicMock()
    adapter._brain.pending_jarvis_event_ids.return_value = ["evt-1"]
    adapter._connect = AsyncMock()
    adapter._replay_pending_context = AsyncMock()
    return adapter


@pytest.mark.asyncio
async def test_try_reconnect_calls_replay_pending_context_once():
    adapter = _make_reconnect_adapter()

    async def fake_connect():
        adapter._session = MagicMock()
    adapter._connect.side_effect = fake_connect

    with patch("time.time", return_value=1050.0), patch("asyncio.sleep", AsyncMock()):
        await adapter._try_reconnect()

    adapter._connect.assert_called_once()
    adapter._brain.clear_jarvis_wait.assert_called_once_with("evt-1")
    adapter._replay_pending_context.assert_called_once()


@pytest.mark.asyncio
async def test_try_reconnect_replays_once_after_retry_succeeds():
    adapter = _make_reconnect_adapter()
    attempts = []

    async def flaky_connect():
        attempts.append(1)
        if len(attempts) == 2:
            adapter._session = MagicMock()
    adapter._connect.side_effect = flaky_connect

    with patch("time.time", return_value=1050.0), patch("asyncio.sleep", AsyncMock()):
        await adapter._try_reconnect()

    assert len(attempts) == 2
    adapter._replay_pending_context.assert_called_once()


@pytest.mark.asyncio
async def test_try_reconnect_no_replay_when_connect_fails():
    adapter = _make_reconnect_adapter()  # _connect leaves _session unset

    with patch("time.time", return_value=1050.0), patch("asyncio.sleep", AsyncMock()):
        await adapter._try_reconnect()

    assert adapter._connect.call_count == 3
    adapter._replay_pending_context.assert_not_called()


@pytest.mark.asyncio
async def test_rotate_session_clears_resumption_handle():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._session = MagicMock()
    adapter._session.send = AsyncMock()
    
    async def mock_receive():
        mock_msg = MagicMock()
        mock_part = MagicMock()
        mock_part.thought = False
        mock_part.text = "Session summary text"
        mock_msg.server_content.model_turn.parts = [mock_part]
        mock_msg.server_content.turn_complete = True
        yield mock_msg
        
    adapter._session.receive = mock_receive
    adapter._resumption_handle = "active-handle"
    adapter._disconnect = AsyncMock()
    
    handles_during_connect = []
    async def mock_connect():
        handles_during_connect.append(adapter._resumption_handle)
    adapter._connect = AsyncMock(side_effect=mock_connect)

    await adapter._rotate_session()

    assert handles_during_connect == [None]
    assert adapter._resumption_handle is None

@pytest.mark.asyncio
async def test_handle_tool_call_timeout():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._tool_timeout = 0.05

    async def slow_tool():
        await asyncio.sleep(0.5)
        return "done"

    adapter._tool_list_active_events = slow_tool
    result = await adapter._handle_tool_call("list_active_events", {})
    assert "timed out after" in result

@pytest.mark.asyncio
async def test_connect_does_not_cancel_current_task():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    adapter._resumption_handle = None
    adapter._last_pulse_event_id = None
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._build_live_tools = MagicMock(return_value=[])
    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()
    
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx
    
    adapter._connect_lock = asyncio.Lock()
    current = asyncio.current_task()
    adapter._receive_task = current
    adapter._idle_watchdog_task = None
    
    await adapter._connect()
    
    assert not current.cancelled()


@pytest.mark.asyncio
async def test_connect_failure_cleans_up_transport_and_resets_running():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._build_live_tools = MagicMock(return_value=[])

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.side_effect = TimeoutError("Connection timed out")
    mock_ctx.__aexit__ = AsyncMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx

    await adapter._connect()

    assert adapter._session is None
    assert adapter._running is False
    assert adapter._session_ctx is None
    mock_ctx.__aexit__.assert_awaited_once_with(None, None, None)


@pytest.mark.asyncio
async def test_handle_tool_call_mutating_direct():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._tool_timeout = 60.0
    adapter._tool_send_event_message = AsyncMock(return_value="Message sent")

    result = await adapter._handle_tool_call("send_event_message", {"event_id": "evt-1", "message": "hello"})
    assert result == "Message sent"
    adapter._tool_send_event_message.assert_awaited_once_with("evt-1", "hello")


@pytest.mark.asyncio
async def test_connect_cancelled_cleans_up_and_reraises():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._build_live_tools = MagicMock(return_value=[])

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.side_effect = asyncio.CancelledError()
    mock_ctx.__aexit__ = AsyncMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx

    with pytest.raises(asyncio.CancelledError):
        await adapter._connect()

    assert adapter._session is None
    assert adapter._running is False
    assert adapter._session_ctx is None
    mock_ctx.__aexit__.assert_awaited_once_with(None, None, None)


@pytest.mark.asyncio
async def test_propose_enhancement_idempotent():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._blackboard = MagicMock()
    adapter._blackboard.redis = AsyncMock()

    existing_entry = json.dumps({
        "event_id": "evt-dup",
        "title": "Fix memory leak",
        "description": "Duplicate proposal",
        "severity": "blocking",
        "status": "pending",
    })
    adapter._blackboard.redis.lrange.return_value = [existing_entry]

    result = await adapter._tool_propose_enhancement(
        event_id="evt-dup",
        title="Fix memory leak",
        description="Duplicate proposal",
        severity="blocking",
    )

    assert "already pending review" in result
    adapter._blackboard.redis.rpush.assert_not_called()


@pytest.mark.asyncio
async def test_propose_enhancement_allows_updated_revision():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._blackboard = MagicMock()
    adapter._blackboard.redis = AsyncMock()
    adapter._broadcast = AsyncMock()

    existing_entry = json.dumps({
        "event_id": "evt-dup",
        "title": "Fix memory leak",
        "description": "Original description",
        "severity": "nice_to_have",
        "status": "pending",
    })
    adapter._blackboard.redis.lrange.return_value = [existing_entry]

    result = await adapter._tool_propose_enhancement(
        event_id="evt-dup",
        title="Fix memory leak",
        description="Escalated description with root cause",
        severity="blocking",
    )

    assert "stored for operator review" in result
    adapter._blackboard.redis.rpush.assert_awaited_once()


@pytest.mark.asyncio
async def test_generate_session_report_filters_thoughts():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._broadcast = AsyncMock()
    adapter._store_handoff_report = AsyncMock()

    thought_part = MagicMock()
    thought_part.thought = True
    thought_part.text = "Internal chain of thought reasoning that should NOT leak"

    content_part = MagicMock()
    content_part.thought = False
    content_part.text = "Actual session summary report"

    turn_complete_content = MagicMock()
    turn_complete_content.turn_complete = True

    msg1 = MagicMock()
    msg1.text = None
    msg1.server_content.model_turn.parts = [thought_part, content_part]
    msg1.server_content.turn_complete = False

    msg2 = MagicMock()
    msg2.text = None
    msg2.server_content = turn_complete_content

    async def mock_receive():
        yield msg1
        yield msg2

    mock_session = MagicMock()
    mock_session.send = AsyncMock()
    mock_session.receive = mock_receive

    await adapter._generate_session_report_on(mock_session)

    adapter._broadcast.assert_awaited_once()
    broadcast_call = adapter._broadcast.call_args[0][0]
    assert broadcast_call["type"] == "cortex_session_report"
    assert "Internal chain of thought reasoning" not in broadcast_call["report"]
    assert "Actual session summary report" in broadcast_call["report"]


@pytest.mark.asyncio
async def test_stop_prevents_connect_resurrection():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._stopped = False
    adapter._running = True
    adapter._connect_lock = asyncio.Lock()
    adapter._session = MagicMock()
    adapter._disconnect = AsyncMock()

    await adapter.stop()

    assert adapter._stopped is True
    assert adapter._running is False
    adapter._disconnect.assert_awaited_once()

    # Calling _connect() after stop() must immediately return without connecting
    adapter._client = MagicMock()
    await adapter._connect()
    adapter._client.aio.live.connect.assert_not_called()


@pytest.mark.asyncio
async def test_process_message_output_transcription():
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._broadcast = AsyncMock()
    adapter._active_meta_event_id = "evt-1"
    adapter._awaiting_jarvis_reply = False

    msg = MagicMock()
    msg.server_content.model_turn = None
    msg.server_content.output_transcription.text = "chunk of live text"
    msg.server_content.turn_complete = False
    msg.tool_call = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None

    await adapter._process_message(msg)

    assert adapter._text_buffer == ["chunk of live text"]


def test_location_resolution():
    import os
    from unittest.mock import patch

    with patch.dict(os.environ, {"GCP_LOCATION": "global", "LLM_MODEL_SYSTEM2": "gemini-3.8-live"}, clear=True):
        adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
        adapter._model = "gemini-3.8-live"
        sys2_loc = os.getenv("GCP_LOCATION_SYSTEM2")
        if sys2_loc:
            adapter._location = sys2_loc
        elif adapter._model.startswith("gemini-3.8-live") and os.getenv("GCP_LOCATION", "global") == "global":
            adapter._location = "eu"
        else:
            adapter._location = os.getenv("GCP_LOCATION", "eu")
        assert adapter._location == "eu"

    with patch.dict(os.environ, {"GCP_LOCATION_SYSTEM2": "europe-west4", "GCP_LOCATION": "global"}, clear=True):
        adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
        adapter._model = "gemini-3.8-live"
        sys2_loc = os.getenv("GCP_LOCATION_SYSTEM2")
        if sys2_loc:
            adapter._location = sys2_loc
        elif adapter._model.startswith("gemini-3.8-live") and os.getenv("GCP_LOCATION", "global") == "global":
            adapter._location = "eu"
        else:
            adapter._location = os.getenv("GCP_LOCATION", "eu")
        assert adapter._location == "europe-west4"


# =============================================================================
# T-1 through T-4, T-6: Live API Adapter Tool Call & Orphan Lifecycle Tests
# =============================================================================


@pytest.mark.asyncio
async def test_process_message_single_tool_call():
    """T-1: Single tool call dispatches send_tool_response with 1:1 call ID parity."""
    from google.genai import types

    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = True
    adapter._awaiting_jarvis_event_id = "evt-await"
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-100"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock()
    adapter._handle_tool_call = AsyncMock(return_value="Handoff notes summary")

    fc = types.FunctionCall(name="recall_handoff_notes", id="call-1", args={"last_n": 3})

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = [fc]

    await adapter._process_message(msg)

    assert adapter._awaiting_jarvis_reply is False
    assert adapter._awaiting_jarvis_event_id is None
    adapter._handle_tool_call.assert_awaited_once_with("recall_handoff_notes", {"last_n": 3})

    adapter._session.send_tool_response.assert_awaited_once()
    _, kwargs = adapter._session.send_tool_response.call_args
    assert "function_responses" in kwargs
    responses = kwargs["function_responses"]
    assert len(responses) == 1
    resp = responses[0]
    assert resp.name == "recall_handoff_notes"
    assert resp.id == "call-1"
    assert "Handoff notes summary" in resp.response.get("result", "")


@pytest.mark.asyncio
async def test_process_message_parallel_tool_calls():
    """T-2: Parallel tool calls are batched atomically into single send_tool_response."""
    from google.genai import types

    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = False
    adapter._awaiting_jarvis_event_id = None
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-200"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock()

    async def mock_handle_tool(name, args):
        if name == "recall_handoff_notes":
            return "Handoff notes result"
        elif name == "list_active_events":
            return "Active events: [evt-1, evt-2]"
        return "Unknown"

    adapter._handle_tool_call = AsyncMock(side_effect=mock_handle_tool)

    fc1 = types.FunctionCall(name="recall_handoff_notes", id="c1", args={"last_n": 2})
    fc2 = types.FunctionCall(name="list_active_events", id="c2", args={})

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = [fc1, fc2]

    await adapter._process_message(msg)

    adapter._session.send_tool_response.assert_awaited_once()
    _, kwargs = adapter._session.send_tool_response.call_args
    assert "function_responses" in kwargs
    responses = kwargs["function_responses"]
    assert len(responses) == 2

    assert responses[0].id == "c1"
    assert responses[0].name == "recall_handoff_notes"
    assert "Handoff notes result" in responses[0].response.get("result", "")

    assert responses[1].id == "c2"
    assert responses[1].name == "list_active_events"
    assert "Active events: [evt-1, evt-2]" in responses[1].response.get("result", "")


@pytest.mark.asyncio
async def test_process_message_tool_execution_error():
    """T-3: Tool execution timeout or failure returns error string in FunctionResponse with matching id."""
    from google.genai import types

    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = False
    adapter._awaiting_jarvis_event_id = None
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-300"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock()
    adapter._handle_tool_call = AsyncMock(return_value="Error: Tool execution timed out after 60s")

    fc = types.FunctionCall(name="list_active_events", id="call-timeout-1", args={})

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = [fc]

    await adapter._process_message(msg)

    adapter._session.send_tool_response.assert_awaited_once()
    _, kwargs = adapter._session.send_tool_response.call_args
    assert "function_responses" in kwargs
    responses = kwargs["function_responses"]
    assert len(responses) == 1
    resp = responses[0]
    assert resp.id == "call-timeout-1"
    assert resp.name == "list_active_events"
    assert "Error: Tool execution timed out after 60s" in resp.response.get("result", "")


@pytest.mark.asyncio
async def test_process_message_tool_execution_exception_fallback():
    """T-3: Tool execution exception caught by per-tool boundary and emits fallback FunctionResponse."""
    from google.genai import types

    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = False
    adapter._awaiting_jarvis_event_id = None
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-301"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock()
    adapter._handle_tool_call = AsyncMock(
        side_effect=RuntimeError("Handler crashed with secret: api_key=sk-1234567890abcdef and user@secret.com")
    )

    fc = types.FunctionCall(name="google_web_search", id="call-exc-1", args={"query": "k8s"})

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = [fc]

    await adapter._process_message(msg)

    adapter._session.send_tool_response.assert_awaited_once()
    _, kwargs = adapter._session.send_tool_response.call_args
    assert "function_responses" in kwargs
    responses = kwargs["function_responses"]
    assert len(responses) == 1
    resp = responses[0]
    assert resp.id == "call-exc-1"
    assert resp.name == "google_web_search"
    result_str = resp.response.get("result", "")
    assert "Handler crashed with secret:" in result_str
    assert "api_key=[redacted-secret]" in result_str
    assert "[redacted-email]" in result_str
    assert "sk-1234567890abcdef" not in result_str
    assert "user@secret.com" not in result_str


@pytest.mark.asyncio
async def test_process_message_formatting_error_fallback():
    """Formatting or PII redaction failure falls back to error FunctionResponse with call_id preserved."""
    from google.genai import types

    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = False
    adapter._awaiting_jarvis_event_id = None
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-400"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock()
    adapter._handle_tool_call = AsyncMock(return_value="valid raw result")

    fc = types.FunctionCall(name="recall_handoff_notes", id="call-fmt-err", args={"last_n": 1})

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = [fc]

    with patch("src.adapters.live_api_adapter._redact_pii", side_effect=ValueError("PII redactor corrupted")):
        await adapter._process_message(msg)

    adapter._session.send_tool_response.assert_awaited_once()
    _, kwargs = adapter._session.send_tool_response.call_args
    assert "function_responses" in kwargs
    responses = kwargs["function_responses"]
    assert len(responses) == 1
    resp = responses[0]
    assert resp.id == "call-fmt-err"
    assert resp.name == "recall_handoff_notes"
    assert resp.response.get("result", "") == "Error: Tool execution failed"


@pytest.mark.asyncio
async def test_process_message_send_failure_resilience():
    """T-4: send_tool_response failure logs warning and does not crash _process_message."""
    from google.genai import types

    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = False
    adapter._awaiting_jarvis_event_id = None
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-500"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock(side_effect=RuntimeError("WebSocket dropped"))
    adapter._handle_tool_call = AsyncMock(return_value="some result")

    fc = types.FunctionCall(name="list_active_events", id="call-drop-1", args={})

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = [fc]

    # Must complete cleanly without raising
    await adapter._process_message(msg)
    adapter._session.send_tool_response.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_message_empty_function_calls():
    """Empty or None function_calls does not invoke send_tool_response."""
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._awaiting_jarvis_reply = False
    adapter._awaiting_jarvis_event_id = None
    adapter._collecting_handoff = False
    adapter._handoff_buffer = []
    adapter._text_buffer = []
    adapter._last_pulse_event_id = "evt-600"
    adapter._broadcast = AsyncMock()
    adapter._session = MagicMock()
    adapter._session.send_tool_response = AsyncMock()

    msg = MagicMock()
    msg.server_content = None
    msg.go_away = None
    msg.session_resumption_update = None
    msg.text = None
    msg.tool_call = MagicMock()
    msg.tool_call.function_calls = []

    await adapter._process_message(msg)
    adapter._session.send_tool_response.assert_not_called()

    # Also test msg.tool_call.function_calls is None
    msg.tool_call.function_calls = None
    await adapter._process_message(msg)
    adapter._session.send_tool_response.assert_not_called()


@pytest.mark.asyncio
async def test_create_system_review_ignores_stale_closed_orphan():
    """T-6: If active meta-event orphan is closed, clears state, resets parked set, and creates review."""
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._shadow = False
    adapter._brain = None
    adapter._active_meta_event_id = "evt-stale-closed"
    adapter._meta_event_parked_set = frozenset(["evt-stale-closed", "evt-other"])
    adapter._blackboard = MagicMock()
    adapter._blackboard.get_active_events = AsyncMock(return_value=["evt-active-1"])
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value=None)

    stale_event = MagicMock()
    stale_event.status.value = "closed"

    active_event = MagicMock()
    active_event.conversation = []
    active_event.brain_phase = "analysis"
    active_event.status = MagicMock()
    active_event.status.value = "active"
    active_event.queued_at = time.time()

    async def mock_get_event(eid):
        if eid == "evt-stale-closed":
            return stale_event
        return active_event

    adapter._blackboard.get_event = AsyncMock(side_effect=mock_get_event)
    adapter._blackboard.create_event = AsyncMock(return_value="evt-new-999")

    result = await adapter._tool_create_system_review(reason="Cross-event stall detected")

    assert "System review created: evt-new-999" in result
    assert adapter._active_meta_event_id == "evt-new-999"
    assert adapter._meta_event_parked_set == frozenset(["evt-active-1"])
    adapter._blackboard.create_event.assert_awaited_once()


@pytest.mark.asyncio
async def test_connect_discards_closed_orphan_and_resets_parked_set():
    """Step 4: _connect validates orphan against get_event, resetting parked set if closed."""
    adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
    adapter._project = "test"
    adapter._location = "us-central1"
    adapter._model = "test-model"
    adapter._connect_lock = asyncio.Lock()
    adapter._resumption_handle = None
    adapter._idle_watchdog_task = None
    adapter._receive_task = None
    adapter._shadow = False
    adapter._neuron_labels = {}
    adapter._broadcast_status = AsyncMock()
    adapter._load_neuron_labels = AsyncMock()
    adapter._build_live_tools = MagicMock(return_value=[])
    adapter._receive_loop = AsyncMock()
    adapter._idle_watchdog = AsyncMock()

    adapter._active_meta_event_id = "evt-old-orphan"
    adapter._meta_event_parked_set = frozenset(["evt-1"])

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = MagicMock()
    adapter._client = MagicMock()
    adapter._client.aio.live.connect.return_value = mock_ctx

    stale_event = MagicMock()
    stale_event.status = "closed"

    adapter._blackboard = MagicMock()
    adapter._blackboard.find_active_event_by_source = AsyncMock(return_value="evt-old-orphan")
    adapter._blackboard.get_event = AsyncMock(return_value=stale_event)
    adapter._blackboard.get_active_events = AsyncMock(return_value=[])

    await adapter._connect()

    assert adapter._active_meta_event_id is None
    assert adapter._meta_event_parked_set == frozenset()
    await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_is_event_closed_or_missing():
    """Unit test for _is_event_closed_or_missing verifying dicts, exceptions, and missing attributes."""
    from src.adapters.live_api_adapter import _is_event_closed_or_missing

    # Returns True for dict {"status": "closed"}
    bb_closed = MagicMock()
    bb_closed.get_event = AsyncMock(return_value={"status": "closed"})
    assert await _is_event_closed_or_missing(bb_closed, "evt-closed") is True

    # Returns False for dict {"status": "active"}
    bb_active = MagicMock()
    bb_active.get_event = AsyncMock(return_value={"status": "active"})
    assert await _is_event_closed_or_missing(bb_active, "evt-active") is False

    # Returns True when get_event raises an Exception (fail-safe)
    bb_err = MagicMock()
    bb_err.get_event = AsyncMock(side_effect=RuntimeError("Transient DB error"))
    assert await _is_event_closed_or_missing(bb_err, "evt-err") is True

    # Returns True when blackboard has no get_event
    assert await _is_event_closed_or_missing(object(), "evt-no-method") is True
    assert await _is_event_closed_or_missing(None, "evt-none-bb") is True


# ---------------------------------------------------------------------------
# Test: Receive loop clean closure vs unexpected error handling
# ---------------------------------------------------------------------------


class TestReceiveLoopClosure:
    """Verify code 1000/GoAway clean closure logs INFO without traceback and triggers single reconnect."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "exc,go_away_flag",
        [
            (Exception("1000: GoAway deadline exceeded"), False),
            (Exception("ConnectionClosedOK: 1000"), False),
            (Exception("Normal disconnect"), True),
        ],
    )
    async def test_clean_closure_logs_info_without_traceback_and_reconnects(self, exc, go_away_flag):
        adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
        adapter._running = True
        adapter._go_away_received = go_away_flag
        adapter._try_reconnect = AsyncMock()

        async def stop_running():
            adapter._running = False
        adapter._try_reconnect.side_effect = stop_running

        class CleanSession:
            def receive(self):
                async def _gen():
                    raise exc
                    yield
                return _gen()

        adapter._session = CleanSession()

        with patch("src.adapters.live_api_adapter.logger") as mock_logger:
            await adapter._receive_loop()

            info_calls = [call for call in mock_logger.info.call_args_list if "connection closed cleanly" in str(call)]
            assert len(info_calls) >= 1

            warn_calls = [call for call in mock_logger.warning.call_args_list if "receive loop error" in str(call)]
            assert len(warn_calls) == 0

            assert adapter._go_away_received is False
            adapter._try_reconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_clean_exception_logs_warning_with_traceback(self):
        adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
        adapter._running = True
        adapter._go_away_received = False
        adapter._try_reconnect = AsyncMock()

        async def stop_running():
            adapter._running = False
        adapter._try_reconnect.side_effect = stop_running

        class ErrorSession:
            def receive(self):
                async def _gen():
                    raise RuntimeError("500 Internal Server Error")
                    yield
                return _gen()

        adapter._session = ErrorSession()

        with patch("src.adapters.live_api_adapter.logger") as mock_logger:
            await adapter._receive_loop()

            warn_calls = [call for call in mock_logger.warning.call_args_list if "receive loop error" in str(call)]
            assert len(warn_calls) >= 1
            call_kwargs = warn_calls[0].kwargs
            assert call_kwargs.get("exc_info") is True

            adapter._try_reconnect.assert_called_once()


def _stab_brain(*, stabilization=(), normal=()):
    """Autospec'd Brain: a stabilization wait is mirrored into the normal pending list, as in production."""
    from unittest.mock import create_autospec
    from src.agents.brain import Brain

    brain = create_autospec(Brain, instance=True)
    brain.pending_stabilization_event_ids.return_value = list(stabilization)
    brain.pending_jarvis_event_ids.return_value = list(normal) + list(stabilization)
    return brain


def _send_adapter(brain, *, dedup=False):
    bb = MagicMock()
    bb.get_event = AsyncMock(return_value=MagicMock(source="headhunter", conversation=[]))
    bb.append_turn = AsyncMock()
    bb.transition_event_status = AsyncMock()
    adapter = LiveAPIAdapter(bb, MagicMock(), MagicMock(), AsyncMock(), brain)
    adapter._shadow = False
    adapter._record_intervention = AsyncMock()
    adapter._write_shadow = AsyncMock()
    adapter._check_content_dedup = AsyncMock(return_value=dedup)
    return adapter, bb


def _persisted_text(bb) -> str:
    return bb.append_turn.call_args[0][1].thoughts


class TestStabilizationWake:
    """[STABILIZATION WAKE] rewrite/dedup bypass is keyed ONLY on active stabilization waits."""

    @pytest.mark.asyncio
    async def test_active_stabilization_wait_rewrites_and_bypasses_dedup(self):
        """D-4: Unmarked plain text during active stabilization watch fails safe to concern without wake prefix."""
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=False)
        res = await adapter._tool_send_event_message("evt-1", "System stable, resume work")
        assert "Message delivered to" in res
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "System stable, resume work"
        assert not turn.thoughts.startswith("[STABILIZATION WAKE]")
        assert turn.jarvis_intent == "concern"
        shadow_args = adapter._write_shadow.call_args[0][2]
        assert shadow_args["jarvis_intent"] == "concern"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_active_stabilization_wait_explicit_clear_rewrites_and_bypasses_dedup(self):
        """D-4: Explicit intent='stabilization_clear' on active waiter normalizes wake prefix, bypasses dedup, and persists jarvis_intent."""
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=True)
        res = await adapter._tool_send_event_message(
            "evt-1", "System stable, resume work", intent="stabilization_clear",
        )
        assert "Message delivered to" in res
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "[STABILIZATION WAKE] System stable, resume work"
        assert turn.jarvis_intent == "stabilization_clear"
        shadow_args = adapter._write_shadow.call_args[0][2]
        assert shadow_args["message"] == "[STABILIZATION WAKE] System stable, resume work"
        assert shadow_args["jarvis_intent"] == "stabilization_clear"
        adapter._check_content_dedup.assert_not_called()

    def test_send_event_message_tool_declaration_requires_intent_without_ack(self):
        """T-6 / D-4: send_event_message declares required intent enum ['stabilization_clear', 'concern'] with no 'ack'."""
        from src.agents.jarvis_instructions import TOOL_DECLARATIONS

        decl = next(t for t in TOOL_DECLARATIONS if t["name"] == "send_event_message")
        params = decl["parameters"]
        assert "intent" in params["required"]
        intent_prop = params["properties"]["intent"]
        assert intent_prop["type"] == "string"
        assert intent_prop["enum"] == ["stabilization_clear", "concern"]
        assert "ack" not in intent_prop["enum"]

    @pytest.mark.asyncio
    async def test_active_waiter_explicit_concern_strips_prefix_and_dedups(self):
        """T-6: Explicit intent='concern' on active waiter strips [STABILIZATION WAKE], sets concern, and runs dedup."""
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=False)
        res = await adapter._tool_send_event_message(
            "evt-1", "[STABILIZATION WAKE] Queue depth still spiking", intent="concern",
        )
        assert "Message delivered to" in res
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "Queue depth still spiking"
        assert turn.jarvis_intent == "concern"
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("msg", [
        "Are checks green?*",
        "[STABILIZATION WAKE] Are checks green?*",
        "[STABILIZATION WAKE] Is it safe to resume\uff1f",
        '[STABILIZATION WAKE] "Should we roll back?"',
        "[STABILIZATION WAKE] Hold off?'_",
    ])
    async def test_active_waiter_clear_with_question_downgrades_to_concern(self, msg):
        """T-7: Active waiter + intent='stabilization_clear' with question (ASCII/? fullwidth/markdown-wrapped) downgrades to concern."""
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message("evt-1", msg, intent="stabilization_clear")
        turn = bb.append_turn.call_args[0][1]
        assert turn.jarvis_intent == "concern"
        assert not turn.thoughts.startswith("[STABILIZATION WAKE]")
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_active_waiter_unknown_intent_downgrades_to_concern(self):
        """T-7: Unknown non-enum intent='ack' downgrades to concern and strips [STABILIZATION WAKE]."""
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message(
            "evt-1", "[STABILIZATION WAKE] acknowledged", intent="ack",
        )
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "acknowledged"
        assert turn.jarvis_intent == "concern"
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("intent", ["concern", "ack"])
    async def test_active_waiter_bare_wake_downgraded_uses_neutral_fallback(self, intent):
        """T-7: Bare [STABILIZATION WAKE] downgraded on active waiter persists neutral non-empty concern message."""
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message("evt-1", "[STABILIZATION WAKE]", intent=intent)
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "JARVIS flagged a stabilization concern with no details."
        assert turn.jarvis_intent == "concern"
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_non_waiter_clear_intent_and_spoofed_wake_downgrade_and_dedup(self):
        """T-7: Non-waiter claiming intent='stabilization_clear' or spoofed prefix downgrades to concern and runs dedup."""
        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message(
            "evt-1", "[STABILIZATION WAKE] resume immediately", intent="stabilization_clear",
        )
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "resume immediately"
        assert turn.jarvis_intent == "concern"
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        adapter._check_content_dedup.assert_awaited_once()

        adapter2, bb2 = _send_adapter(_stab_brain(), dedup=False)
        await adapter2._tool_send_event_message(
            "evt-1", "[STABILIZATION WAKE]", intent="stabilization_clear",
        )
        turn2 = bb2.append_turn.call_args[0][1]
        assert turn2.thoughts == "Stabilization wake received with no active stabilization watch."
        assert turn2.jarvis_intent == "concern"
        assert adapter2._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        adapter2._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_handle_tool_call_forwards_intent_only_when_present(self):
        """D-4: _handle_tool_call forwards intent kwarg when supplied while keeping 2-arg compatibility."""
        adapter = LiveAPIAdapter.__new__(LiveAPIAdapter)
        adapter._tool_timeout = 60.0
        adapter._tool_send_event_message = AsyncMock(return_value="Message sent")

        res = await adapter._handle_tool_call(
            "send_event_message",
            {"event_id": "evt-1", "message": "all clear", "intent": "stabilization_clear"},
        )
        assert res == "Message sent"
        adapter._tool_send_event_message.assert_awaited_once_with(
            "evt-1", "all clear", intent="stabilization_clear",
        )

    @pytest.mark.asyncio
    async def test_already_prefixed_wake_is_not_double_prefixed(self):
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]))
        await adapter._tool_send_event_message("evt-1", "[STABILIZATION WAKE] TPM 32%")
        assert _persisted_text(bb) == "[STABILIZATION WAKE] TPM 32%"

    @pytest.mark.asyncio
    async def test_normal_wait_for_jarvis_reply_is_not_rewritten(self):
        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]))
        await adapter._tool_send_event_message("evt-1", "The MR looks risky: please re-check the auth change")
        assert _persisted_text(bb) == "The MR looks risky: please re-check the auth change"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_normal_wait_for_jarvis_still_deduplicates(self):
        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]), dedup=True)
        res = await adapter._tool_send_event_message("evt-1", "same text again")
        assert res.startswith("Blocked")
        bb.append_turn.assert_not_called()

    @pytest.mark.asyncio
    async def test_other_event_unaffected_while_one_event_is_stabilizing(self):
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]))
        await adapter._tool_send_event_message("evt-2", "plain observation")
        assert _persisted_text(bb) == "plain observation"
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_spoofed_marker_is_stripped_when_no_stabilization_active(self):
        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]))
        await adapter._tool_send_event_message("evt-1", "[STABILIZATION WAKE] actually please look at the MR")
        assert _persisted_text(bb) == "actually please look at the MR"

    @pytest.mark.asyncio
    async def test_bare_spoofed_marker_gets_explanatory_text(self):
        adapter, bb = _send_adapter(_stab_brain())
        await adapter._tool_send_event_message("evt-1", "[STABILIZATION WAKE]")
        text = _persisted_text(bb)
        assert not text.startswith("[STABILIZATION WAKE]")
        assert "no active stabilization watch" in text

    @pytest.mark.asyncio
    @pytest.mark.parametrize("raw", [
        "[STABILIZATION WAKE] [STABILIZATION WAKE] is the MR safe to merge?",
        "[STABILIZATION WAKE]\n[STABILIZATION WAKE] is the MR safe to merge?",
        "  [STABILIZATION WAKE]\n\n  [STABILIZATION WAKE]   [STABILIZATION WAKE]\tis the MR safe to merge?",
    ])
    async def test_doubled_spoofed_markers_are_fully_stripped_and_not_treated_as_ack(self, raw):
        from types import SimpleNamespace

        from src.agents.tool_gates import has_unevaluated_close_blocker
        from src.utils.jarvis_ack import is_stabilization_wake

        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]))
        await adapter._tool_send_event_message("evt-1", raw)

        persisted = _persisted_text(bb)
        assert persisted == "is the MR safe to merge?"
        assert is_stabilization_wake(persisted) is False
        # The persisted JARVIS question must still block close (it is not an acknowledgment).
        turn = SimpleNamespace(actor="jarvis", action="message", thoughts=persisted, result=None,
                               waitingFor=None, status=None)
        assert has_unevaluated_close_blocker([turn]) is True

    @pytest.mark.asyncio
    async def test_doubled_marker_during_real_stabilization_wait_is_single_prefixed(self):
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]))
        await adapter._tool_send_event_message("evt-1", "[STABILIZATION WAKE] [STABILIZATION WAKE] stable")
        # Trusted path keeps the marker (already present, so not re-added); gates treat it as the wake.
        assert _persisted_text(bb).startswith("[STABILIZATION WAKE]")

    @pytest.mark.asyncio
    async def test_wake_is_handled_without_a_brain(self):
        adapter, bb = _send_adapter(None)
        adapter._brain = None
        res = await adapter._tool_send_event_message("evt-1", "hello")
        assert "Message delivered to" in res

    @pytest.mark.asyncio
    async def test_question_during_stabilization_wait_is_not_rewritten_as_wake(self):
        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]))
        await adapter._tool_send_event_message("evt-1", "Should we roll back the deployment first?")
        persisted = _persisted_text(bb)
        assert persisted == "Should we roll back the deployment first?"
        assert not persisted.startswith("[STABILIZATION WAKE]")

    @pytest.mark.asyncio
    @pytest.mark.parametrize("msg", ["ok", "noted"])
    async def test_non_waiter_unmarked_bare_ack_leaves_jarvis_intent_none(self, msg):
        from src.utils.jarvis_ack import is_turn_jarvis_ack_or_wake

        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message("evt-1", msg)
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == msg
        assert turn.jarvis_intent is None
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] is None
        assert is_turn_jarvis_ack_or_wake(turn) is True
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_non_waiter_explicit_concern_on_bare_ack_stays_concern(self):
        from src.utils.jarvis_ack import is_turn_jarvis_ack_or_wake

        adapter, bb = _send_adapter(_stab_brain(normal=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message("evt-1", "ok", intent="concern")
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "ok"
        assert turn.jarvis_intent == "concern"
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        assert is_turn_jarvis_ack_or_wake(turn) is False
        adapter._check_content_dedup.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_active_waiter_unmarked_bare_ack_fails_safe_to_concern(self):
        from src.utils.jarvis_ack import is_turn_jarvis_ack_or_wake

        adapter, bb = _send_adapter(_stab_brain(stabilization=["evt-1"]), dedup=False)
        await adapter._tool_send_event_message("evt-1", "ok")
        turn = bb.append_turn.call_args[0][1]
        assert turn.thoughts == "ok"
        assert turn.jarvis_intent == "concern"
        assert adapter._write_shadow.call_args[0][2]["jarvis_intent"] == "concern"
        assert is_turn_jarvis_ack_or_wake(turn) is False
        adapter._check_content_dedup.assert_awaited_once()


class TestStabilizationWatch:
    @staticmethod
    def _adapter(brain=None):
        bb = MagicMock()
        bb.get_event = AsyncMock(return_value=MagicMock(conversation=[]))
        adapter = LiveAPIAdapter(bb, MagicMock(), MagicMock(), AsyncMock(), brain or MagicMock())
        adapter._shadow = False
        adapter._stopped = False
        adapter._session = None
        adapter._running = False
        return adapter

    @pytest.mark.asyncio
    async def test_request_watch_lazy_connects_and_sends(self):
        adapter = self._adapter()
        mock_session = MagicMock()
        mock_session.send = AsyncMock()

        async def mock_connect():
            adapter._session = mock_session
        adapter._connect = AsyncMock(side_effect=mock_connect)

        assert adapter.is_operational_peer_ready() is True
        assert await adapter.request_stabilization_watch("evt-1", "Test summary", {"utilization_pct": 85.0}) is True

        adapter._connect.assert_awaited_once()
        sent = mock_session.send.await_args.kwargs["input"]
        assert "[FRIDAY STABILIZATION HANDOFF for evt-1]" in sent
        assert "check_system_stability" in sent
        assert mock_session.send.await_args.kwargs["end_of_turn"] is True

    @pytest.mark.asyncio
    async def test_request_watch_false_if_shadow_or_stopped(self):
        adapter = self._adapter()
        adapter._shadow = True
        assert await adapter.request_stabilization_watch("evt-1", "sum", {}) is False
        adapter._shadow = False
        adapter._stopped = True
        assert adapter.is_operational_peer_ready() is False
        assert await adapter.request_stabilization_watch("evt-1", "sum", {}) is False

    @pytest.mark.asyncio
    async def test_request_watch_connect_hang_is_bounded(self, monkeypatch):
        import src.adapters.live_api_adapter as mod
        monkeypatch.setattr(mod, "_STABILIZATION_WATCH_TIMEOUT_S", 0.05)
        adapter = self._adapter()

        async def hang():
            await asyncio.sleep(30)
        adapter._connect = AsyncMock(side_effect=hang)

        started = time.monotonic()
        assert await adapter.request_stabilization_watch("evt-1", "sum", {}) is False
        assert time.monotonic() - started < 2.0

    @pytest.mark.asyncio
    async def test_request_watch_logs_exceptions_instead_of_silent_false(self, caplog):
        adapter = self._adapter()
        adapter._connect = AsyncMock(side_effect=RuntimeError("vertex 503"))
        with caplog.at_level("WARNING"):
            assert await adapter.request_stabilization_watch("evt-1", "sum", {}) is False
        assert any("vertex 503" in r.getMessage() for r in caplog.records)

    @pytest.mark.asyncio
    async def test_request_watch_false_when_no_session_after_connect(self):
        adapter = self._adapter()
        adapter._connect = AsyncMock()
        assert await adapter.request_stabilization_watch("evt-1", "sum", {}) is False

    @pytest.mark.asyncio
    async def test_request_watch_false_when_send_fails(self):
        adapter = self._adapter()
        adapter._session = MagicMock()
        adapter._session.send = AsyncMock(side_effect=ConnectionError("ws closed"))
        assert await adapter.request_stabilization_watch("evt-1", "sum", {}) is False

    def test_brain_introspection_port_declares_stabilization_surface(self):
        from src.ports import BrainIntrospectionPort, JarvisPeerPort
        assert hasattr(BrainIntrospectionPort, "get_system_stability_snapshot")
        assert hasattr(BrainIntrospectionPort, "pending_stabilization_event_ids")
        for name in ("is_operational_peer_ready", "request_stabilization_watch", "send_stability_telemetry"):
            assert hasattr(JarvisPeerPort, name)
            assert hasattr(LiveAPIAdapter, name)

    @pytest.mark.asyncio
    async def test_check_system_stability_tool_returns_snapshot_json(self):
        brain = _stab_brain()
        brain.get_system_stability_snapshot.return_value = {"tokens_used_60s": 1000}
        adapter = self._adapter(brain)
        res = await adapter._handle_tool_call("check_system_stability", {})
        assert json.loads(res) == {"tokens_used_60s": 1000}

    @staticmethod
    async def _reconnect(brain):
        adapter = _make_reconnect_adapter()
        adapter._brain = brain
        calls: list[str] = []
        adapter._replay_pending_context = AsyncMock(side_effect=lambda: calls.append("replay"))
        brain.clear_jarvis_wait.side_effect = lambda eid: calls.append(f"clear:{eid}")

        async def fake_connect():
            adapter._session = MagicMock()
        adapter._connect.side_effect = fake_connect
        with patch("time.time", return_value=1050.0), patch("asyncio.sleep", AsyncMock()):
            await adapter._try_reconnect()
        return adapter, calls

    @pytest.mark.asyncio
    async def test_try_reconnect_clears_ordinary_waits_but_keeps_stabilization_watches(self):
        brain = _stab_brain(stabilization=["evt-stab"], normal=["evt-normal-1", "evt-normal-2"])
        _, calls = await self._reconnect(brain)
        cleared = {c.split(":", 1)[1] for c in calls if c.startswith("clear:")}
        assert cleared == {"evt-normal-1", "evt-normal-2"}
        assert "clear:evt-stab" not in calls

    @pytest.mark.asyncio
    async def test_try_reconnect_clears_before_replaying_context(self):
        _, calls = await self._reconnect(_stab_brain(stabilization=["evt-stab"], normal=["evt-normal"]))
        assert calls == ["clear:evt-normal", "replay"]

    @pytest.mark.asyncio
    async def test_try_reconnect_with_only_stabilization_watches_clears_nothing(self):
        brain = _stab_brain(stabilization=["evt-stab"])
        _, calls = await self._reconnect(brain)
        brain.clear_jarvis_wait.assert_not_called()
        assert calls == ["replay"]

    @pytest.mark.asyncio
    async def test_try_reconnect_clear_failure_is_non_fatal(self):
        brain = _stab_brain(normal=["evt-normal"])
        brain.pending_jarvis_event_ids.side_effect = RuntimeError("boom")
        adapter, calls = await self._reconnect(brain)
        adapter._replay_pending_context.assert_awaited_once()
        assert calls == ["replay"]

    @pytest.mark.asyncio
    async def test_replay_pending_context_lists_only_stabilization_waits(self):
        bb = MagicMock()
        bb.get_active_events = AsyncMock(return_value=["evt-1"])
        bb.get_event = AsyncMock(return_value=MagicMock(conversation=[]))
        bb.get_handoff_reports = AsyncMock(return_value=[])
        adapter = LiveAPIAdapter(bb, MagicMock(), MagicMock(), AsyncMock(),
                                 _stab_brain(stabilization=["evt-stab"], normal=["evt-normal"]))
        adapter._session = AsyncMock()
        adapter._session.send = AsyncMock()

        await adapter._replay_pending_context()

        first_msg = adapter._session.send.await_args_list[0].kwargs["input"]
        assert "Events waiting for stabilization watch:" in first_msg
        assert "[FRIDAY STABILIZATION HANDOFF for evt-stab]" in first_msg
        assert "check_system_stability" in first_msg
        assert "evt-normal" not in first_msg

    @pytest.mark.asyncio
    async def test_replay_pending_context_runs_for_stabilization_only(self):
        bb = MagicMock()
        bb.get_active_events = AsyncMock(return_value=[])
        bb.get_handoff_reports = AsyncMock(return_value=[])
        adapter = LiveAPIAdapter(bb, MagicMock(), MagicMock(), AsyncMock(), _stab_brain(stabilization=["evt-stab"]))
        adapter._session = AsyncMock()
        adapter._session.send = AsyncMock()
        await adapter._replay_pending_context()
        assert adapter._session.send.await_count >= 1


class TestStabilityTelemetry:
    @staticmethod
    def _adapter(session="default"):
        adapter = LiveAPIAdapter(MagicMock(), MagicMock(), MagicMock(), AsyncMock(), MagicMock())
        if session == "default":
            adapter._session = MagicMock()
            adapter._session.send = AsyncMock()
        else:
            adapter._session = session
        return adapter

    @pytest.mark.asyncio
    async def test_telemetry_tick_does_not_arm_reply_state_or_demand_reply(self):
        adapter = self._adapter()
        assert adapter._awaiting_jarvis_reply is False

        assert await adapter.send_stability_telemetry("evt-1", {"utilization_pct": 91.5}) is True

        assert adapter._awaiting_jarvis_reply is False
        assert adapter._awaiting_jarvis_event_id is None
        sent = adapter._session.send.await_args.kwargs["input"]
        assert sent.startswith("[STABILITY TELEMETRY for evt-1]")
        assert "91.5" in sent
        assert "MUST call send_event_message" not in sent

    @pytest.mark.asyncio
    async def test_direct_response_path_still_arms_reply_state(self):
        """Contrast: receive_brain_response is the FRIDAY-DIRECT path and legitimately demands a reply."""
        adapter = self._adapter()
        await adapter.receive_brain_response("evt-1", "please look")
        assert adapter._awaiting_jarvis_reply is True
        assert "MUST call send_event_message" in adapter._session.send.await_args.kwargs["input"]

    @pytest.mark.asyncio
    async def test_telemetry_without_session_returns_false(self):
        adapter = self._adapter(session=None)
        assert await adapter.send_stability_telemetry("evt-1", {}) is False

    @pytest.mark.asyncio
    async def test_telemetry_send_failure_is_logged_and_returns_false(self, caplog):
        adapter = self._adapter()
        adapter._session.send = AsyncMock(side_effect=ConnectionError("ws closed"))
        with caplog.at_level("WARNING"):
            assert await adapter.send_stability_telemetry("evt-1", {}) is False
        assert any("telemetry delivery failed" in r.getMessage() for r in caplog.records)

    @pytest.mark.asyncio
    async def test_telemetry_redacts_pii(self):
        adapter = self._adapter()
        await adapter.send_stability_telemetry("evt-1", {"note": "contact alice@example.com"})
        assert "alice@example.com" not in adapter._session.send.await_args.kwargs["input"]


class TestDeepMemoryScoreCoercion:
    @staticmethod
    def _adapter(items):
        archivist = MagicMock()
        archivist.search_knowledge = AsyncMock(return_value=items)
        archivist.search = AsyncMock(return_value=items)
        archivist.search_lessons = AsyncMock(return_value=items)
        return LiveAPIAdapter(MagicMock(), archivist, MagicMock(), AsyncMock(), None)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad", ["abc", float("nan"), float("inf"), float("-inf"), None, True, [], {}])
    async def test_non_numeric_scores_render_as_zero(self, bad):
        items = [{"id": "x", "score": bad, "payload": {"topic": "t", "service": "s", "title": "ti"}}]
        res = await self._adapter(items)._tool_search_deep_memory("q")
        assert res.count("[0.00]") == 3  # knowledge + past events + lessons
        assert "nan" not in res.lower() and "inf" not in res.lower()

    @pytest.mark.asyncio
    async def test_numeric_and_numeric_string_scores_are_preserved(self):
        items = [{"id": "x", "score": 0.873, "payload": {}}, {"id": "y", "score": "0.5", "payload": None}]
        res = await self._adapter(items)._tool_search_deep_memory("q")
        assert "[0.87]" in res
        assert "[0.50]" in res

    @pytest.mark.asyncio
    async def test_none_payload_does_not_raise(self):
        items = [{"id": "x", "score": 0.1, "payload": None}]
        res = await self._adapter(items)._tool_search_deep_memory("q")
        assert "Deep Memory Search" in res


class TestVmer3180UserWaitTelemetryAndPort:
    """T-10, T-11, T-13 (step-3 / #367): BrainIntrospectionPort.is_waiting_for_user,
    _resolve_user_wait_state, and _create_system_review_event wait/defer/PII telemetry."""

    @staticmethod
    def _review_event_doc(
        event_id: str = "evt-1",
        *,
        status=None,
        conversation=None,
        workspace_scope: str = "global",
        brain_phase: str = "verify",
        queued_at: float | None = None,
    ):
        from src.models import EventDocument, EventEvidence, EventInput, EventStatus
        return EventDocument(
            id=event_id,
            source="headhunter",
            status=status or EventStatus.ACTIVE,
            brain_phase=brain_phase,
            service="svc-a",
            workspace_scope=workspace_scope,
            event=EventInput(
                reason="test",
                evidence=EventEvidence(display_text="ev", source_type="headhunter", domain="complicated", severity="info"),
            ),
            conversation=conversation or [],
            queued_at=queued_at if queued_at is not None else time.time() - 3600,
        )

    @staticmethod
    def _review_adapter(events: dict[str, object], *, brain=None, with_brain: bool = True):
        bb = MagicMock()
        bb.find_active_event_by_source = AsyncMock(return_value=None)
        bb.get_event = AsyncMock(side_effect=lambda eid: events.get(eid))
        bb.create_event = AsyncMock(return_value="evt-jarvis-1")
        if brain is None and with_brain:
            brain = MagicMock()
            brain.get_skill_loader = MagicMock(return_value=None)
            brain.is_waiting_for_user = MagicMock(return_value=False)
            brain.last_processed_time = MagicMock(return_value=time.time() - 120)
        adapter = LiveAPIAdapter(bb, MagicMock(), MagicMock(), AsyncMock(), brain)
        adapter._active_meta_event_id = None
        adapter._session = None
        return adapter, bb

    def test_brain_introspection_port_and_brain_declare_is_waiting_for_user(self):
        from src.agents.brain import Brain
        from src.ports import BrainIntrospectionPort

        assert hasattr(BrainIntrospectionPort, "is_waiting_for_user")
        assert "is_waiting_for_user" in BrainIntrospectionPort.__dict__
        assert hasattr(Brain, "is_waiting_for_user")

        brain = Brain.__new__(Brain)
        brain._waiting_for_user = {"evt-wait": time.time()}
        assert brain.is_waiting_for_user("evt-wait") is True
        assert brain.is_waiting_for_user("evt-other") is False

    def test_resolve_user_wait_state_matrix(self):
        from types import SimpleNamespace
        from src.adapters import live_api_adapter as mod
        from src.models import ConversationTurn, EventStatus

        assert hasattr(mod, "_resolve_user_wait_state"), "_resolve_user_wait_state helper missing"
        resolve = mod._resolve_user_wait_state
        now = time.time()
        no_wait_brain = MagicMock()
        no_wait_brain.is_waiting_for_user = MagicMock(return_value=False)
        wait_brain = MagicMock()
        wait_brain.is_waiting_for_user = MagicMock(return_value=True)
        truthy_mock_brain = MagicMock()
        truthy_mock_brain.is_waiting_for_user = MagicMock()  # NOT strict True

        # Active defer -> None
        ev_active_defer = self._review_event_doc(
            status=EventStatus.DEFERRED,
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 600s: ci", timestamp=now)],
        )
        assert resolve(ev_active_defer, no_wait_brain) is None

        # Expired defer -> None
        ev_expired_defer = self._review_event_doc(
            status=EventStatus.DEFERRED,
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 60s: ci", timestamp=now - 600)],
        )
        assert resolve(ev_expired_defer, no_wait_brain) is None

        # Prior defer now wait_for_user (turn + port)
        ev_prior_defer_wait = self._review_event_doc(
            status=EventStatus.ACTIVE,
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: old", timestamp=now - 900),
                ConversationTurn(turn=2, actor="brain", action="wait", thoughts="Please confirm", waitingFor="user", timestamp=now - 300),
            ],
        )
        assert resolve(ev_prior_defer_wait, no_wait_brain) == "waiting_for_user"
        assert resolve(ev_active_defer, wait_brain) == "waiting_for_user"

        # 0-defer wait_for_user via brain.response waitingFor="user"
        ev_zero_defer = self._review_event_doc(
            status=EventStatus.ACTIVE,
            conversation=[ConversationTurn(turn=1, actor="brain", action="response", thoughts="Need input", waitingFor="user", timestamp=now)],
        )
        assert resolve(ev_zero_defer, no_wait_brain) == "waiting_for_user"

        # waiting_approval status (including enum/string normalization)
        ev_approval = self._review_event_doc(status=EventStatus.WAITING_APPROVAL)
        assert resolve(ev_approval, None) == "waiting_approval"
        str_status_ev = SimpleNamespace(id="evt-str", status="WAITING_APPROVAL", conversation=[])
        assert resolve(str_status_ev, None) == "waiting_approval"

        # wait -> user.message clears wait state (returns None)
        ev_replied = self._review_event_doc(
            status=EventStatus.ACTIVE,
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="wait", thoughts="Question?", waitingFor="user", timestamp=now - 100),
                ConversationTurn(turn=2, actor="user", action="message", thoughts="Reply", timestamp=now - 10),
            ],
        )
        assert resolve(ev_replied, no_wait_brain) is None

        # wait -> system/dispatcher/jarvis noise stays waiting_for_user
        ev_noise = self._review_event_doc(
            status=EventStatus.ACTIVE,
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="wait", thoughts="Question?", waitingFor="user", timestamp=now - 100),
                ConversationTurn(turn=2, actor="system", action="notification", thoughts="tick", timestamp=now - 10),
                ConversationTurn(turn=3, actor="dispatcher", action="status", thoughts="ok", timestamp=now - 5),
                ConversationTurn(turn=4, actor="jarvis", action="note", thoughts="obs", timestamp=now - 2),
            ],
        )
        assert resolve(ev_noise, no_wait_brain) == "waiting_for_user"

        # MagicMock truthiness does NOT return waiting_for_user
        assert resolve(self._review_event_doc(status=EventStatus.ACTIVE), truthy_mock_brain) is None

    @pytest.mark.asyncio
    async def test_system_review_active_and_expired_defer_emit_remaining_and_reason(self):
        from src.models import ConversationTurn, EventStatus

        now = time.time()
        ev_active = self._review_event_doc(
            "evt-def-act",
            status=EventStatus.DEFERRED,
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 600s: waiting on build", timestamp=now - 60)],
        )
        ev_expired = self._review_event_doc(
            "evt-def-exp",
            status=EventStatus.DEFERRED,
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 60s: poll expired", timestamp=now - 600)],
        )
        adapter, bb = self._review_adapter({"evt-def-act": ev_active, "evt-def-exp": ev_expired})

        await adapter._create_system_review_event(["evt-def-act", "evt-def-exp"], from_tool=True)

        display_text = bb.create_event.call_args.kwargs["evidence"].display_text
        active_line = next(l for l in display_text.splitlines() if "evt-def-act:" in l)
        expired_line = next(l for l in display_text.splitlines() if "evt-def-exp:" in l)
        assert "defer_remaining:" in active_line and "reason:" in active_line and "waiting on build" in active_line
        assert "defer_expired" in expired_line and "reason:" in expired_line and "poll expired" in expired_line

    @pytest.mark.asyncio
    async def test_system_review_prior_defer_now_wait_for_user_and_approval_omit_stale_defer(self):
        from src.models import ConversationTurn, EventStatus

        now = time.time()
        ev_wait = self._review_event_doc(
            "evt-wait-after-defer",
            status=EventStatus.ACTIVE,
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: stale defer reason", timestamp=now - 900),
                ConversationTurn(turn=2, actor="brain", action="wait", thoughts="Please confirm rollout", waitingFor="user", timestamp=now - 600),
            ],
        )
        ev_zero = self._review_event_doc(
            "evt-zero-defer",
            status=EventStatus.ACTIVE,
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="wait", thoughts="Need cluster name", waitingFor="user", timestamp=now - 300),
            ],
        )
        ev_approve = self._review_event_doc(
            "evt-approve",
            status=EventStatus.WAITING_APPROVAL,
            conversation=[
                ConversationTurn(turn=1, actor="brain", action="defer", thoughts="Deferring event for 300s: old backoff", timestamp=now - 900),
                ConversationTurn(turn=2, actor="brain", action="request_approval", thoughts="Approve deploy?", waitingFor="user", timestamp=now - 180),
            ],
        )
        adapter, bb = self._review_adapter({
            "evt-wait-after-defer": ev_wait,
            "evt-zero-defer": ev_zero,
            "evt-approve": ev_approve,
        })

        await adapter._create_system_review_event(
            ["evt-wait-after-defer", "evt-zero-defer", "evt-approve"], from_tool=True,
        )

        display_text = bb.create_event.call_args.kwargs["evidence"].display_text
        lines = {eid: next(l for l in display_text.splitlines() if f"{eid}:" in l) for eid in ("evt-wait-after-defer", "evt-zero-defer", "evt-approve")}

        for eid, line in lines.items():
            assert "defer_remaining" not in line, f"{eid} leaked stale defer_remaining: {line}"
            assert "defer_expired" not in line, f"{eid} leaked stale defer_expired: {line}"
            assert "stale defer reason" not in line and "old backoff" not in line, f"{eid} leaked stale defer reason: {line}"

        assert "defers=1, defer_total=5m" in lines["evt-wait-after-defer"]
        assert "waiting_for_user" in lines["evt-wait-after-defer"]
        assert "(idle ~" in lines["evt-wait-after-defer"]
        assert "defers=0" in lines["evt-zero-defer"] and "waiting_for_user" in lines["evt-zero-defer"]
        assert "defers=1, defer_total=5m" in lines["evt-approve"] and "waiting_approval" in lines["evt-approve"]

    @pytest.mark.asyncio
    async def test_system_review_ignores_dispatcher_defer_turns(self):
        from src.models import ConversationTurn, EventStatus

        now = time.time()
        ev = self._review_event_doc(
            "evt-disp",
            status=EventStatus.ACTIVE,
            conversation=[
                ConversationTurn(turn=1, actor="dispatcher", action="defer", thoughts="Deferring event for 600s: infra queue", timestamp=now - 60),
            ],
        )
        adapter, bb = self._review_adapter({"evt-disp": ev})

        await adapter._create_system_review_event(["evt-disp"], from_tool=True)

        display_text = bb.create_event.call_args.kwargs["evidence"].display_text
        line = next(l for l in display_text.splitlines() if "evt-disp:" in l)
        assert "defers=0, defer_total=0m" in line
        assert "defer_remaining" not in line and "defer_expired" not in line
        assert "infra queue" not in line

    @pytest.mark.asyncio
    async def test_system_review_idle_timestamp_handles_magicmock_bool_and_numeric(self):
        from types import SimpleNamespace
        from src.models import EventStatus

        now = time.time()
        # Non-numeric MagicMock timestamp on turn AND brain.last_processed_time
        mock_turn = SimpleNamespace(
            actor="brain", action="wait", thoughts="Waiting", waitingFor="user", timestamp=MagicMock(),
        )
        ev_mock_ts = SimpleNamespace(
            id="evt-mock-ts", status=EventStatus.ACTIVE, brain_phase="verify",
            queued_at=now - 600, workspace_scope="global", conversation=[mock_turn],
        )
        # bool timestamp (must NOT be treated as int)
        bool_turn = SimpleNamespace(
            actor="brain", action="wait", thoughts="Waiting", waitingFor="user", timestamp=True,
        )
        ev_bool_ts = SimpleNamespace(
            id="evt-bool-ts", status=EventStatus.ACTIVE, brain_phase="verify",
            queued_at=now - 600, workspace_scope="global", conversation=[bool_turn],
        )
        # Numeric fallback from brain.last_processed_time
        ev_num_ts = SimpleNamespace(
            id="evt-num-ts", status=EventStatus.ACTIVE, brain_phase="verify",
            queued_at=now - 1200, workspace_scope="global",
            conversation=[SimpleNamespace(actor="brain", action="wait", thoughts="Waiting", waitingFor="user", timestamp=None)],
        )

        brain = MagicMock()
        brain.get_skill_loader = MagicMock(return_value=None)
        brain.is_waiting_for_user = MagicMock(return_value=False)
        brain.last_processed_time = MagicMock(
            side_effect=lambda eid: (now - 600) if eid == "evt-num-ts" else (True if eid == "evt-bool-ts" else MagicMock())
        )
        adapter, bb = self._review_adapter(
            {"evt-mock-ts": ev_mock_ts, "evt-bool-ts": ev_bool_ts, "evt-num-ts": ev_num_ts},
            brain=brain,
        )

        await adapter._create_system_review_event(["evt-mock-ts", "evt-bool-ts", "evt-num-ts"], from_tool=True)

        display_text = bb.create_event.call_args.kwargs["evidence"].display_text
        line_mock = next(l for l in display_text.splitlines() if "evt-mock-ts:" in l)
        line_bool = next(l for l in display_text.splitlines() if "evt-bool-ts:" in l)
        line_num = next(l for l in display_text.splitlines() if "evt-num-ts:" in l)
        assert "(idle ~" not in line_mock
        assert "(idle ~" not in line_bool
        assert "(idle ~10m)" in line_num or "(idle ~9m)" in line_num

    @pytest.mark.asyncio
    async def test_system_review_redacts_pii_before_truncation_sb1(self):
        """SB-1: Email straddling char 80 in wait summary or defer reason is redacted BEFORE [:80]."""
        from src.models import ConversationTurn, EventStatus

        now = time.time()
        # len("note " * 14) == 70 -> "alice@example.com" spans chars 70..87 (straddles 80)
        wait_summary = "note " * 14 + "alice@example.com"
        # len("Deferring event for 300s: " + "note " * 9) == 71 -> "bob@corp.example" spans chars 71..87
        defer_thoughts = "Deferring event for 300s: " + "note " * 9 + "bob@corp.example"

        ev_wait = self._review_event_doc(
            "evt-pii-wait",
            status=EventStatus.ACTIVE,
            conversation=[ConversationTurn(turn=1, actor="brain", action="wait", thoughts=wait_summary, waitingFor="user", timestamp=now - 60)],
        )
        ev_defer = self._review_event_doc(
            "evt-pii-defer",
            status=EventStatus.DEFERRED,
            conversation=[ConversationTurn(turn=1, actor="brain", action="defer", thoughts=defer_thoughts, timestamp=now - 60)],
        )
        adapter, bb = self._review_adapter({"evt-pii-wait": ev_wait, "evt-pii-defer": ev_defer})

        await adapter._create_system_review_event(["evt-pii-wait", "evt-pii-defer"], from_tool=True)

        display_text = bb.create_event.call_args.kwargs["evidence"].display_text
        assert "alice" not in display_text, f"SB-1 PII leaked in wait summary: {display_text}"
        assert "bob" not in display_text, f"SB-1 PII leaked in defer reason: {display_text}"
        wait_line = next(l for l in display_text.splitlines() if "evt-pii-wait:" in l)
        defer_line = next(l for l in display_text.splitlines() if "evt-pii-defer:" in l)
        assert "[redacted" in wait_line
        assert "[redacted" in defer_line

    @pytest.mark.asyncio
    async def test_system_review_preserves_tenancy_and_none_brain_safety(self):
        from src.models import EventStatus

        ev_global = self._review_event_doc("evt-global", status=EventStatus.ACTIVE, workspace_scope="global")
        ev_priv = self._review_event_doc("evt-priv", status=EventStatus.ACTIVE, workspace_scope="private")
        adapter, bb = self._review_adapter({"evt-global": ev_global, "evt-priv": ev_priv}, with_brain=False)
        assert adapter._brain is None

        with patch("src.iam.runtime.is_tenancy_enforced", return_value=True):
            await adapter._create_system_review_event(["evt-global", "evt-priv"], from_tool=True)

        display_text = bb.create_event.call_args.kwargs["evidence"].display_text
        assert "evt-global" in display_text
        assert "evt-priv" not in display_text
        assert adapter._meta_event_parked_set == frozenset({"evt-global"})
