# src/agents/llm/token_meter.py
# @ai-rules:
# 1. [Constraint]: No Redis, no Brain, no LLM SDK imports. Pure in-memory counters.
# 2. [Pattern]: threading.Lock guards all compound read-modify-write (record, snapshot, snapshot_with_callers, get_caller_totals, drain_event).
# 3. [Pattern]: snapshot() and snapshot_with_callers() atomically reset interval + per-caller interval counters. get_platform_totals() / get_caller_totals() are cumulative.
# 4. [Pattern]: drain_event() returns per-event totals with frozen key names, then deletes. Idempotent (None on second call).
# 5. [Gotcha]: event_id=None records land in platform totals only (system bucket), never in per-event.
# 6. [Pattern]: caller tracked in _interval_by_caller / _cumulative_by_caller (surfaced via snapshot_with_callers / get_caller_totals); bounded 64-model per-(caller, provider) cap + _other overflow, record_and_log_token_usage helper.
"""
In-memory token usage counter with per-event and platform-level accumulation.

Singleton via get_token_meter() in __init__.py. threading.Lock guards
compound operations for safety when called from thread-pool executors
(e.g. FlowCollector snapshot) alongside the async event loop.
"""
from __future__ import annotations

from collections import OrderedDict
import logging
import threading
from typing import TYPE_CHECKING, TypedDict

from .token_attribution import BoundedTeamCounter, normalize_model_id

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .types import TokenUsage

_MAX_EVENTS = 10_000
_MAX_MODELS_PER_CALLER_PROVIDER = 64


def _sanitize_log_field(val: object) -> str:
    """Strip CR/LF control characters to prevent single-line log injection."""
    return str(val).replace("\r", "_").replace("\n", "_")


def record_and_log_token_usage(
    meter: "TokenMeter",
    logger: logging.Logger,
    caller: str,
    usage: "TokenUsage | None",
    event_id: str | None = None,
    *,
    provider: str = "",
    team_id: str | None = None,
) -> None:
    """Best-effort token recording and structured INFO cache telemetry logging. Non-fatal on any failure."""
    if not usage:
        return
    try:
        from .token_attribution import normalize_model_id

        if provider or team_id is not None:
            meter.record(caller, usage.model_version, usage, event_id, provider=provider, team_id=team_id)
        else:
            meter.record(caller, usage.model_version, usage, event_id)
        in_tok = getattr(usage, "input_tokens", 0) or 0
        cached_tok = getattr(usage, "cached_tokens", 0) or 0
        fields = {
            "caller": _sanitize_log_field(caller),
            "model": normalize_model_id(getattr(usage, "model_version", None)),
            "event_id": _sanitize_log_field(event_id) if event_id is not None else None,
            "provider": _sanitize_log_field(provider),
            "input_tokens": in_tok,
            "cached_tokens": cached_tok,
            "cache_hit_pct": round(cached_tok / in_tok * 100.0, 1) if in_tok > 0 else 0.0,
            "thinking_tokens": getattr(usage, "thinking_tokens", 0) or 0,
            "output_tokens": getattr(usage, "output_tokens", 0) or 0,
        }
        logger.info(
            "LLM tokens caller=%(caller)s model=%(model)s provider=%(provider)s event_id=%(event_id)s "
            "input_tokens=%(input_tokens)d cached_tokens=%(cached_tokens)d cache_hit_pct=%(cache_hit_pct).1f%% "
            "thinking_tokens=%(thinking_tokens)d output_tokens=%(output_tokens)d",
            fields, extra=fields,
        )
    except Exception:
        logger.debug("Token recording failed for %s", caller, exc_info=True)


class TokenUsageDict(TypedDict, total=False):
    """Frozen schema for drain_event() and snapshot() return values."""
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    cached_tokens: int
    tool_use_tokens: int
    total_tokens: int
    calls: int


_ZERO_USAGE: TokenUsageDict = {
    "input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0,
    "cached_tokens": 0, "tool_use_tokens": 0, "total_tokens": 0, "calls": 0,
}

_TOKEN_FIELDS = ("input_tokens", "output_tokens", "thinking_tokens",
                 "cached_tokens", "tool_use_tokens", "total_tokens")


class BoundedModelCounter:
    """Process-lifetime LRU model admission counter capped at max_models per (caller, provider).

    Once a (caller, provider) reaches max_models admitted normalized model IDs, unseen IDs fold
    directly into (caller, '_other', provider) so interval drains preserve exact per-interval
    deltas and cumulative totals without rewriting prior intervals.
    """

    def __init__(self, max_models: int = _MAX_MODELS_PER_CALLER_PROVIDER) -> None:
        self._max_models = max(1, max_models)
        self._known: dict[tuple[str, str], OrderedDict[str, None]] = {}

    def resolve_key(self, caller: str, model: str | None, provider: str) -> tuple[str, str, str]:
        norm_model = normalize_model_id(model)
        cp_key = (caller, provider)
        known = self._known.setdefault(cp_key, OrderedDict())
        if norm_model in known:
            known.move_to_end(norm_model)
            return (caller, norm_model, provider)
        if len(known) < self._max_models:
            known[norm_model] = None
            return (caller, norm_model, provider)
        return (caller, "_other", provider)


class TokenMeter:
    """Accumulates token usage from all LLM callers. No external dependencies."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._interval: dict[str, int] = dict(_ZERO_USAGE)
        self._cumulative: dict[str, int] = dict(_ZERO_USAGE)
        self._interval_by_caller: dict[str, TokenUsageDict] = {}
        self._cumulative_by_caller: dict[str, TokenUsageDict] = {}
        self._interval_by_provider: dict[str, TokenUsageDict] = {}
        self._cumulative_by_provider: dict[str, TokenUsageDict] = {}
        self._last_interval_by_provider: dict[str, TokenUsageDict] = {}
        self._model_counter = BoundedModelCounter()
        self._interval_by_model_key: dict[tuple[str, str, str], TokenUsageDict] = {}
        self._last_interval_by_model: dict[tuple[str, str, str], TokenUsageDict] = {}
        self._team_counter = BoundedTeamCounter()
        self._per_event: dict[str, dict[str, int]] = {}

    def record(
        self,
        caller: str,
        model: str,
        usage: "TokenUsage",
        event_id: str | None = None,
        *,
        provider: str = "",
        team_id: str | None = None,
    ) -> None:
        """Accumulate a single LLM call's token usage (aggregate, per-caller, per-provider, per-team, per-event, and per-(caller, provider) bounded to 64 models with _other overflow).

        model: reserved for future per-model breakdown.
        """
        evicted_event_id: str | None = None
        total_raw = getattr(usage, "total_tokens", 0)
        if not isinstance(total_raw, int) or isinstance(total_raw, bool) or total_raw < 0:
            return
        usage_delta: dict[str, int] = {}
        for field in _TOKEN_FIELDS:
            raw_val = getattr(usage, field, 0)
            usage_delta[field] = max(0, raw_val) if isinstance(raw_val, int) and not isinstance(raw_val, bool) else 0
        usage_delta["calls"] = 1
        with self._lock:
            c_int = self._interval_by_caller.setdefault(caller, dict(_ZERO_USAGE))
            c_cum = self._cumulative_by_caller.setdefault(caller, dict(_ZERO_USAGE))
            for field in _TOKEN_FIELDS:
                val = usage_delta[field]
                self._interval[field] += val
                self._cumulative[field] += val
                c_int[field] += val
                c_cum[field] += val
            self._interval["calls"] += 1
            self._cumulative["calls"] += 1
            c_int["calls"] += 1
            c_cum["calls"] += 1

            if provider:
                p_int = self._interval_by_provider.setdefault(provider, dict(_ZERO_USAGE))
                p_cum = self._cumulative_by_provider.setdefault(provider, dict(_ZERO_USAGE))
                for field in _TOKEN_FIELDS:
                    p_int[field] += usage_delta[field]
                    p_cum[field] += usage_delta[field]
                p_int["calls"] += 1
                p_cum["calls"] += 1

            m_key = self._model_counter.resolve_key(caller, model, provider)
            m_int = self._interval_by_model_key.setdefault(m_key, dict(_ZERO_USAGE))
            for field in _TOKEN_FIELDS:
                m_int[field] += usage_delta[field]
            m_int["calls"] += 1

            self._team_counter.add(team_id, usage_delta)

            if event_id:
                if event_id not in self._per_event and len(self._per_event) >= _MAX_EVENTS:
                    evicted_event_id = next(iter(self._per_event))
                    del self._per_event[evicted_event_id]
                ev = self._per_event.setdefault(event_id, dict(_ZERO_USAGE))
                for field in _TOKEN_FIELDS:
                    ev[field] += usage_delta[field]
                ev["calls"] += 1

        if event_id and evicted_event_id is not None:
            logger.warning("TokenMeter: evicting %s (cap %d reached)", evicted_event_id, _MAX_EVENTS)

    def snapshot(self) -> dict[str, int]:
        """Return interval deltas since last snapshot, then reset aggregate, per-caller, per-provider, and per-model intervals."""
        with self._lock:
            result = dict(self._interval)
            self._last_interval_by_provider = {k: dict(v) for k, v in self._interval_by_provider.items()}
            self._last_interval_by_model = {k: dict(v) for k, v in self._interval_by_model_key.items()}
            self._interval = dict(_ZERO_USAGE)
            self._interval_by_caller = {}
            self._interval_by_provider = {}
            self._interval_by_model_key = {}
            return result

    def snapshot_with_callers(self) -> tuple[TokenUsageDict, dict[str, TokenUsageDict]]:
        """Atomically drain aggregate and per-caller interval deltas under a single lock."""
        with self._lock:
            agg = dict(self._interval)
            by_caller = {k: dict(v) for k, v in self._interval_by_caller.items()}
            self._last_interval_by_provider = {k: dict(v) for k, v in self._interval_by_provider.items()}
            self._last_interval_by_model = {k: dict(v) for k, v in self._interval_by_model_key.items()}
            self._interval = dict(_ZERO_USAGE)
            self._interval_by_caller = {}
            self._interval_by_provider = {}
            self._interval_by_model_key = {}
            return agg, by_caller

    def last_interval_by_provider(self) -> dict[str, TokenUsageDict]:
        """Return the per-provider deltas captured during the most recent snapshot drain."""
        with self._lock:
            return {k: dict(v) for k, v in self._last_interval_by_provider.items()}

    def last_interval_by_model(self) -> dict[tuple[str, str, str], TokenUsageDict]:
        """Return the per-(caller, model, provider) deltas captured during the most recent drain."""
        with self._lock:
            return {k: dict(v) for k, v in self._last_interval_by_model.items()}

    def drain_model_breakdown(self) -> dict[tuple[str, str, str], TokenUsageDict]:
        """Single-owner drain for archivist_worker.py only; never mix with snapshot_with_callers()."""
        with self._lock:
            self._last_interval_by_model = {k: dict(v) for k, v in self._interval_by_model_key.items()}
            self._interval_by_model_key = {}
            return {k: dict(v) for k, v in self._last_interval_by_model.items()}

    def get_platform_totals(self) -> dict[str, int]:
        """Return cumulative totals since boot (never resets)."""
        with self._lock:
            return dict(self._cumulative)

    def get_caller_totals(self) -> dict[str, TokenUsageDict]:
        """Return non-destructive cumulative per-caller totals since boot (never resets)."""
        with self._lock:
            return {k: dict(v) for k, v in self._cumulative_by_caller.items()}

    def get_provider_totals(self) -> dict[str, TokenUsageDict]:
        """Return non-destructive cumulative per-provider totals since boot."""
        with self._lock:
            return {k: dict(v) for k, v in self._cumulative_by_provider.items()}

    def get_team_totals(self) -> dict[str, dict[str, int]]:
        """Return bounded cumulative per-team totals since boot."""
        with self._lock:
            return self._team_counter.totals()

    def peek_event(self, event_id: str) -> dict[str, int] | None:
        """Non-destructive read of per-event totals. None if event not tracked."""
        with self._lock:
            ev = self._per_event.get(event_id)
            return dict(ev) if ev else None

    def drain_event(self, event_id: str) -> dict[str, int] | None:
        """Return per-event totals and delete the entry. None on second call (idempotent)."""
        with self._lock:
            return self._per_event.pop(event_id, None)
