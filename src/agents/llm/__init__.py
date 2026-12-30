# src/agents/llm/__init__.py
# @ai-rules:
# 1. [Pattern]: Lazy SDK imports -- unused SDK is never loaded (google.genai/anthropic stay inside adapter methods).
# 2. [Constraint]: This is the ONLY entry point. Consumers import from .llm, never from .llm.gemini_client.
# 3. [Pattern]: QuotaPoolRegistry governs Gemini (vertex_gemini), Claude (vertex_claude), and EnMaaS pools via 85%/15% reserve.
# 4. [Constraint]: get_quota_tracker() and _quota_tracker unify on get_quota_registry().get(PROVIDER_VERTEX_GEMINI) (I-1).
# 5. [Pattern]: TokenMeter is a lazy singleton via get_token_meter(). Unlike QuotaTracker, never returns None.
# 6. [Pattern]: Exports QuotaExhaustedError (transient) AND RequestExceedsBurstError (non-transient subclass).
"""LLM adapter factory and re-exports (entry point: `from .llm import create_adapter, ...`)."""
import logging

_logger = logging.getLogger(__name__)

from .quota_registry import (
    DEFAULT_TPM_LIMIT, QuotaPoolRegistry, get_quota_registry,
    is_enmaas_enabled, reset_quota_registry,
)
from .quota_tracker import QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError
from .types import (
    BRAIN_TOOL_SCHEMAS, NIGHTWATCHER_TOOL_SCHEMAS, PRIORITY_HIGH, PRIORITY_NORMAL,
    PROVIDER_ENMAAS, PROVIDER_VERTEX_CLAUDE, PROVIDER_VERTEX_GEMINI,
    FunctionCall, LLMChunk, LLMPort, LLMResponse, TokenUsage,
    LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError, LLMStreamTotalTimeoutError,
    LLMStreamTTFBTimeoutError, derive_llm_priority, get_default_role_cli_map, resolve_stream_timeouts, sanitize_call_syntax,
    uses_gemini4_wire_protocol,
)

__all__ = [
    "DEFAULT_TPM_LIMIT", "PRIORITY_HIGH", "PRIORITY_NORMAL",
    "PROVIDER_VERTEX_GEMINI", "PROVIDER_VERTEX_CLAUDE", "PROVIDER_ENMAAS",
    "QuotaPoolRegistry", "get_quota_registry", "is_enmaas_enabled", "reset_quota_registry",
    "create_adapter", "get_cache_control_controller", "get_quota_tracker", "get_token_meter", "record_token_usage",
    "resolve_stream_timeouts", "derive_llm_priority", "get_default_role_cli_map", "sanitize_call_syntax", "uses_gemini4_wire_protocol", "FunctionCall", "LLMResponse",
    "LLMChunk", "LLMPort", "TokenUsage", "LLMStreamTimeoutError", "LLMStreamTTFBTimeoutError",
    "LLMStreamInterChunkTimeoutError", "LLMStreamTotalTimeoutError", "BRAIN_TOOL_SCHEMAS",
    "NIGHTWATCHER_TOOL_SCHEMAS", "QuotaTracker", "QuotaExhaustedError", "RequestExceedsBurstError",
]

_quota_tracker: QuotaTracker | None = None
_token_meter: "TokenMeter | None" = None


def get_quota_tracker(provider: str = PROVIDER_VERTEX_GEMINI) -> QuotaTracker:
    """Return the shared QuotaTracker pool from QuotaPoolRegistry (syncs _quota_tracker for Gemini)."""
    global _quota_tracker
    tracker = get_quota_registry().get(provider)
    if provider == PROVIDER_VERTEX_GEMINI:
        _quota_tracker = tracker
    return tracker


def get_cache_control_controller():
    """Return the process-scoped Option B CacheControlController singleton."""
    from .cache_control import get_cache_control_controller as _get_controller
    return _get_controller()


def get_token_meter() -> "TokenMeter":
    """Lazy singleton — creates on first call, never returns None."""
    global _token_meter
    if _token_meter is None:
        from .token_meter import TokenMeter
        _token_meter = TokenMeter()
    return _token_meter


def record_token_usage(
    caller: str, usage: "TokenUsage | None", event_id: str | None = None,
    *, provider: str = "", team_id: str | None = None,
) -> None:
    """Best-effort token recording and structured INFO cache telemetry logging."""
    try:
        from .token_meter import record_and_log_token_usage
        record_and_log_token_usage(get_token_meter(), _logger, caller, usage, event_id, provider=provider, team_id=team_id)
    except Exception as e:
        _logger.warning("token meter failed: %s", e)

def create_adapter(provider: str, project: str, location: str, model_name: str) -> LLMPort:
    """Factory: create the appropriate LLM adapter (injects shared QuotaPoolRegistry pool)."""
    global _quota_tracker
    if provider == "claude":
        from .claude_client import ClaudeAdapter
        return ClaudeAdapter(project, location, model_name, quota_tracker=get_quota_tracker(PROVIDER_VERTEX_CLAUDE))
    _quota_tracker = get_quota_tracker(PROVIDER_VERTEX_GEMINI)
    from .gemini_client import GeminiAdapter
    return GeminiAdapter(project, location, model_name, quota_tracker=_quota_tracker)
