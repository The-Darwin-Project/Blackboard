# src/agents/llm/cache_control.py
# @ai-rules:
# 1. [Constraint]: Stdlib-only; zero google.*, Redis, or token_meter imports.
# 2. [Pattern]: Option B single-flight TTL half-open latch (LRU 64, 60s lease + probe_id CAS on ALL outcome writes).
# 3. [Security]: Enum-only WARN logs (no raw error/URL); snapshot() is scope="process" without project/URL/error text.
"""Process-scoped Option B capability latch for Vertex AI cacheControl opt-out."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
import logging
import random
import threading
import time

from .cache_control_predicate import (
    normalize_location,
    normalize_model_id,
    resolve_mode,
    resolve_policy,
    resolve_ttl_bounds,
)

logger = logging.getLogger(__name__)
_MODES = frozenset({"OFF", "off"})
_POLICIES = frozenset({"disabled", "auto", "enforce"})

@dataclass
class _LatchEntry:
    state: str = "closed"
    latched_until_mono: float | None = None
    latched_until: float | None = None
    last_error_ts: float | None = None
    retry_count: int = 0
    probe_id: int | None = None
    probe_started_mono: float | None = None

class CacheControlController:
    """Thread-safe per-(location, normalized_model) Option B cacheControl latch."""
    def __init__(
        self, *, policy: str | None = None, mode: str | None = None,
        ttl_min_sec: int | None = None, ttl_max_sec: int | None = None,
        max_entries: int = 64, probe_lease_sec: float = 60.0, cooldown_sec: float = 60.0,
        clock: Callable[[], float] = time.monotonic, wall_clock: Callable[[], float] = time.time,
        rng: Callable[[float, float], float] = random.uniform,
    ) -> None:
        env_lo, env_hi = resolve_ttl_bounds()
        self.policy = policy if policy in _POLICIES else resolve_policy()
        self.mode = mode if mode in _MODES else resolve_mode()
        self._ttl_min = env_lo if ttl_min_sec is None else max(60, min(86400, int(ttl_min_sec)))
        self._ttl_max = max(self._ttl_min, env_hi if ttl_max_sec is None else max(60, min(86400, int(ttl_max_sec))))
        self._max_entries = max(1, int(max_entries))
        self._probe_lease_sec = max(0.0, float(probe_lease_sec))
        self._cooldown_sec = max(0.0, float(cooldown_sec))
        self._clock = clock
        self._wall_clock = wall_clock
        self._rng = rng
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, _LatchEntry] = OrderedDict()
        self._next_probe_id = 0

    @staticmethod
    def _key(location: str | None, model: str | None) -> str:
        return f"{normalize_location(location)}|{normalize_model_id(model)}"

    def _effective_state(self, entry: _LatchEntry, now: float) -> str:
        if entry.state == "open" and entry.latched_until_mono is not None and now >= entry.latched_until_mono:
            return "half_open"
        return entry.state

    def _touch_or_create(self, key: str) -> _LatchEntry:
        if key in self._entries:
            self._entries.move_to_end(key)
            return self._entries[key]
        while len(self._entries) >= self._max_entries:
            self._entries.popitem(last=False)
        entry = _LatchEntry()
        self._entries[key] = entry
        return entry

    def _match_probe(self, key: str, probe_id: int | None) -> _LatchEntry | None:
        entry = self._entries.get(key)
        if entry is not None and probe_id is not None and entry.state == "probing" and entry.probe_id == probe_id:
            return entry
        return None

    def _open(self, key: str, entry: _LatchEntry, duration: float, now: float, wall: float, *, is_error: bool) -> None:
        prev = entry.state
        entry.state = "open"
        entry.probe_id = None
        entry.probe_started_mono = None
        entry.latched_until_mono = now + duration
        entry.latched_until = wall + duration
        if is_error:
            entry.last_error_ts = wall
            entry.retry_count += 1
        logger.warning(
            "cache_control key=%s from=%s to=open reason=%s",
            key, prev, "unsupported_400" if is_error else "non_verdict"
        )

    def decide(self, location: str | None, model: str | None, *, requested: str = "default") -> tuple[bool, int | None]:
        if requested != "off" or self.policy == "disabled":
            return (False, None)
        if self.policy == "enforce":
            return (True, None)
        with self._lock:
            now = self._clock()
            entry = self._touch_or_create(self._key(location, model))
            eff = self._effective_state(entry, now)
            if eff in ("closed", "open"):
                return (eff == "closed", None)
            if eff == "probing" and (entry.probe_started_mono is None or (now - entry.probe_started_mono) < self._probe_lease_sec):
                return (False, None)
            self._next_probe_id += 1
            entry.state = "probing"
            entry.probe_id = self._next_probe_id
            entry.probe_started_mono = now
            return (True, entry.probe_id)

    def record_supported(self, location: str | None, model: str | None, *, probe_id: int | None = None) -> bool:
        if self.policy != "auto":
            return False
        with self._lock:
            key = self._key(location, model)
            entry = self._match_probe(key, probe_id)
            if entry is None:
                return False
            entry.state = "closed"
            entry.probe_id = None
            entry.probe_started_mono = None
            entry.latched_until = None
            entry.latched_until_mono = None
            logger.warning("cache_control key=%s from=probing to=closed reason=supported", key)
            return True

    def record_unsupported(self, location: str | None, model: str | None, *, probe_id: int | None = None) -> bool:
        if self.policy != "auto":
            return False
        with self._lock:
            key = self._key(location, model)
            now = self._clock()
            wall = self._wall_clock()
            if probe_id is None:
                entry = self._entries.get(key)
                if entry is not None and entry.state != "closed":
                    return False
                if entry is None:
                    entry = self._touch_or_create(key)
            else:
                entry = self._match_probe(key, probe_id)
                if entry is None:
                    return False
            duration = max(float(self._ttl_min), min(float(self._ttl_max), float(self._rng(self._ttl_min, self._ttl_max))))
            self._open(key, entry, duration, now, wall, is_error=True)
            return True

    def record_non_verdict(self, location: str | None, model: str | None, *, probe_id: int | None = None) -> bool:
        if self.policy != "auto":
            return False
        with self._lock:
            key = self._key(location, model)
            entry = self._match_probe(key, probe_id)
            if entry is None:
                return False
            self._open(key, entry, self._cooldown_sec, self._clock(), self._wall_clock(), is_error=False)
            return True

    clear_probe = record_non_verdict

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            now = self._clock()
            entries = {
                k: {
                    "state": self._effective_state(e, now),
                    "latched_until": e.latched_until,
                    "last_error_ts": e.last_error_ts,
                    "retry_count": e.retry_count,
                }
                for k, e in self._entries.items()
            }
            return {
                "scope": "process",
                "policy": self.policy,
                "mode": self.mode,
                "entries": entries,
            }

_controller_lock = threading.Lock()
_controller = None

def get_cache_control_controller() -> CacheControlController:
    global _controller
    if _controller is None:
        with _controller_lock:
            if _controller is None:
                _controller = CacheControlController()
    return _controller

