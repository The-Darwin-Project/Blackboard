# tests/test_cache_control.py
# @ai-rules:
# 1. [Constraint]: Pure stdlib/pytest unit + T-11 caller-policy spy tests; zero live Vertex AI, Redis, or GCP calls.
# 2. [Pattern]: Pins Option B latch (disabled|auto|enforce), LRU 64, 60s probe lease + probe_id CAS on ALL outcome writes
#    and finally clear, non-verdict cooldown, anchored protobuf 400 predicate, enum-only WARN, and sanitized snapshot().
"""Tests for Vertex AI cacheControl predicate, Option B latch, and T-11 caller policy."""
from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.agents.llm.types import FunctionCall, LLMResponse, TokenUsage


_PREFIX = 'Invalid JSON payload received. Unknown name "cacheControl"'


def _make_api_error(code: int, status: str, message: str, *, extra: dict | None = None):
    from google.genai.errors import APIError

    error_obj: dict = {"code": code, "status": status, "message": message}
    if extra:
        error_obj.update(extra)
    return APIError(code, {"error": error_obj})


class _FakeClock:
    def __init__(self, start: float = 1000.0, wall_start: float = 1_700_000_000.0) -> None:
        self.now = start
        self.wall = wall_start

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return self.wall

    def advance(self, seconds: float) -> None:
        self.now += seconds
        self.wall += seconds


class TestCacheControlPredicate:
    """step-5: Env allowlists, clamped TTLs, structured 400 protobuf prefix matcher, and build_extra_body()."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, "auto"),
            ("", "auto"),
            ("   ", "auto"),
            ("disabled", "disabled"),
            ("DISABLED", "disabled"),
            (" auto ", "auto"),
            ("enforce", "enforce"),
            ("ENFORCE", "enforce"),
            ("off", "auto"),
            ("true", "auto"),
            ("bogus", "auto"),
        ],
    )
    def test_policy_allowlist_and_default(self, raw, expected):
        from src.agents.llm.cache_control_predicate import resolve_policy

        env = {} if raw is None else {"LLM_CACHE_CONTROL_POLICY": raw}
        assert resolve_policy(env) == expected

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, "OFF"),
            ("", "OFF"),
            ("OFF", "OFF"),
            ("off", "off"),
            (" OFF ", "OFF"),
            (" off ", "off"),
            ("Off", "OFF"),
            ("false", "OFF"),
            ("ON", "OFF"),
            ("on", "OFF"),
            ("malicious", "OFF"),
        ],
    )
    def test_mode_allowlist_never_injects_raw_env(self, raw, expected):
        from src.agents.llm.cache_control_predicate import resolve_mode

        env = {} if raw is None else {"LLM_CACHE_CONTROL_MODE": raw}
        assert resolve_mode(env) == expected

    @pytest.mark.parametrize(
        ("raw_min", "raw_max", "expected"),
        [
            (None, None, (3600, 21600)),
            ("10", "999999", (60, 86400)),
            ("-5", "0", (60, 60)),
            ("10000", "5000", (10000, 10000)),
            ("nan", "inf", (3600, 21600)),
            ("not-a-num", "true", (3600, 21600)),
            ("120", "7200", (120, 7200)),
            ("120.5", "7200.9", (3600, 21600)),
        ],
    )
    def test_ttl_bounds_finite_clamped_and_ordered(self, raw_min, raw_max, expected):
        from src.agents.llm.cache_control_predicate import resolve_ttl_bounds

        env: dict[str, str] = {}
        if raw_min is not None:
            env["LLM_CACHE_CONTROL_LATCH_TTL_MIN_SEC"] = raw_min
        if raw_max is not None:
            env["LLM_CACHE_CONTROL_LATCH_TTL_MAX_SEC"] = raw_max
        lo, hi = resolve_ttl_bounds(env)
        assert (lo, hi) == expected
        assert 60 <= lo <= hi <= 86400

    def test_predicate_accepts_structured_400_or_invalid_argument_with_anchored_prefix(self):
        from src.agents.llm.cache_control_predicate import is_unsupported_cache_control_error

        msg = f'{_PREFIX}: Cannot find field.'
        assert is_unsupported_cache_control_error(_make_api_error(400, "INVALID_ARGUMENT", msg)) is True
        assert is_unsupported_cache_control_error(_make_api_error(400, "FAILED_PRECONDITION", msg)) is True
        assert is_unsupported_cache_control_error(_make_api_error(0, "INVALID_ARGUMENT", msg)) is True

        # Structured duck-typed error dict/object without APIError subclass
        duck = SimpleNamespace(
            status_code=400,
            message=msg,
        )
        assert is_unsupported_cache_control_error(duck) is True

        nested = SimpleNamespace(
            code=None,
            status=None,
            details={"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": msg}},
        )
        assert is_unsupported_cache_control_error(nested) is True

    def test_predicate_rejects_spoofed_prefixed_unrelated_and_500_errors(self):
        from src.agents.llm.cache_control_predicate import is_unsupported_cache_control_error

        msg = f'{_PREFIX}: Cannot find field.'
        # Bare body substring on exception with no structured status/message field
        assert is_unsupported_cache_control_error(RuntimeError(f"400 INVALID_ARGUMENT {msg}")) is False
        # Matching text spoofed in non-message field only
        spoofed = _make_api_error(400, "INVALID_ARGUMENT", "Bad request", extra={"body": msg})
        assert is_unsupported_cache_control_error(spoofed) is False
        # Prefixed message (not anchored at start)
        prefixed = _make_api_error(400, "INVALID_ARGUMENT", f"Wrapped: {msg}")
        assert is_unsupported_cache_control_error(prefixed) is False
        # Unrelated 400 unknown field
        unrelated = _make_api_error(400, "INVALID_ARGUMENT", 'Invalid JSON payload received. Unknown name "otherField".')
        assert is_unsupported_cache_control_error(unrelated) is False
        # 500 and 429 with matching message
        assert is_unsupported_cache_control_error(_make_api_error(500, "INTERNAL", msg)) is False
        assert is_unsupported_cache_control_error(_make_api_error(429, "RESOURCE_EXHAUSTED", msg)) is False

    def test_build_extra_body_enforces_mode_allowlist(self):
        from src.agents.llm.cache_control_predicate import build_extra_body

        assert build_extra_body("OFF") == {"cacheControl": {"mode": "OFF"}}
        assert build_extra_body("off") == {"cacheControl": {"mode": "off"}}
        assert build_extra_body("invalid-mode") == {"cacheControl": {"mode": "OFF"}}
        assert build_extra_body("false") == {"cacheControl": {"mode": "OFF"}}


class TestCacheControlLatchOptionB:
    """step-5 / T-9: Option B single-flight TTL half-open latch, LRU 64, lease + probe_id CAS, cooldown, snapshot."""

    def _make_controller(self, clock: _FakeClock, **overrides):
        from src.agents.llm.cache_control import CacheControlController

        kwargs = {
            "policy": "auto",
            "mode": "OFF",
            "ttl_min_sec": 3600,
            "ttl_max_sec": 21600,
            "max_entries": 64,
            "probe_lease_sec": 60.0,
            "cooldown_sec": 60.0,
            "clock": clock.monotonic,
            "wall_clock": clock.time,
            "rng": lambda lo, hi: lo,
        }
        kwargs.update(overrides)
        return CacheControlController(**kwargs)

    def test_closed_open_half_open_probing_closed_lifecycle_and_enum_only_warn(self, caplog):
        clock = _FakeClock()
        ctrl = self._make_controller(clock, rng=lambda lo, hi: (lo + hi) / 2.0)

        # Fresh entry is closed -> sends extra_body without probe_id
        send, probe_id = ctrl.decide(" Global ", "gemini-4-argon\n", requested="off")
        assert (send, probe_id) == (True, None)

        # Initial 400 latches closed -> open with jittered TTL
        with caplog.at_level(logging.WARNING, logger="src.agents.llm.cache_control"):
            assert ctrl.record_unsupported("global", "gemini-4-argon", probe_id=None) is True

        snap = ctrl.snapshot()
        assert snap["scope"] == "process"
        assert snap["policy"] == "auto"
        assert snap["mode"] == "OFF"
        entry = snap["entries"]["global|gemini-4-argon"]
        assert entry["state"] == "open"
        assert entry["retry_count"] == 1
        assert entry["latched_until"] == pytest.approx(clock.wall + 12600.0)
        assert entry["last_error_ts"] == pytest.approx(clock.wall)

        # Enum-only WARN without raw error body
        warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert warnings, "Expected WARN log on latch transition"
        for msg in warnings:
            assert "Invalid JSON payload" not in msg
            assert "http://" not in msg and "https://" not in msg

        # While open (< TTL) -> skip extra_body
        assert ctrl.decide("global", "gemini-4-argon", requested="off") == (False, None)

        # After TTL expires -> snapshot lazily reports half_open without acquiring probe
        clock.advance(12600.0)
        assert ctrl.snapshot()["entries"]["global|gemini-4-argon"]["state"] == "half_open"

        # Single-flight probe acquisition: caller 1 wins, caller 2 skips
        send1, p1 = ctrl.decide("global", "gemini-4-argon", requested="off")
        send2, p2 = ctrl.decide("global", "gemini-4-argon", requested="off")
        assert send1 is True and p1 is not None
        assert (send2, p2) == (False, None)
        assert ctrl.snapshot()["entries"]["global|gemini-4-argon"]["state"] == "probing"

        # Supported probe clears latch back to closed
        assert ctrl.record_supported("global", "gemini-4-argon", probe_id=p1) is True
        after = ctrl.snapshot()["entries"]["global|gemini-4-argon"]
        assert after["state"] == "closed"
        assert after["latched_until"] is None

    def test_probe_lease_expiry_and_cas_enforced_on_all_outcome_writes_and_finally_clear(self):
        clock = _FakeClock()
        ctrl = self._make_controller(clock, probe_lease_sec=60.0)

        ctrl.record_unsupported("global", "gemini-4-argon", probe_id=None)
        clock.advance(3600.0)

        # Caller 1 acquires probe p1
        send1, p1 = ctrl.decide("global", "gemini-4-argon", requested="off")
        assert send1 is True and p1 is not None

        # probe_id=None on record_unsupported MUST NOT overwrite probing
        assert ctrl.record_unsupported("global", "gemini-4-argon", probe_id=None) is False
        assert ctrl.snapshot()["entries"]["global|gemini-4-argon"]["state"] == "probing"

        # Before 60s lease expires, caller 2 cannot take over
        clock.advance(59.0)
        assert ctrl.decide("global", "gemini-4-argon", requested="off") == (False, None)

        # At 60s lease expiry, caller 2 takes over with a NEW probe_id p2 != p1
        clock.advance(1.0)
        send2, p2 = ctrl.decide("global", "gemini-4-argon", requested="off")
        assert send2 is True and p2 is not None and p2 != p1

        # Stale probe p1 is rejected by CAS on ALL outcome writes AND finally clear_probe
        assert ctrl.record_supported("global", "gemini-4-argon", probe_id=p1) is False
        assert ctrl.record_unsupported("global", "gemini-4-argon", probe_id=p1) is False
        assert ctrl.record_non_verdict("global", "gemini-4-argon", probe_id=p1) is False
        assert ctrl.clear_probe("global", "gemini-4-argon", probe_id=p1) is False
        assert ctrl.snapshot()["entries"]["global|gemini-4-argon"]["state"] == "probing"

        # Active probe p2 succeeds in re-latching open
        assert ctrl.record_unsupported("global", "gemini-4-argon", probe_id=p2) is True
        entry = ctrl.snapshot()["entries"]["global|gemini-4-argon"]
        assert entry["state"] == "open"
        assert entry["retry_count"] == 2

    def test_non_verdict_and_clear_probe_transition_to_open_with_60s_cooldown(self):
        clock = _FakeClock()
        ctrl = self._make_controller(clock, ttl_min_sec=3600, cooldown_sec=60.0)

        ctrl.record_unsupported("global", "gemini-4-argon", probe_id=None)
        clock.advance(3600.0)
        send1, p1 = ctrl.decide("global", "gemini-4-argon", requested="off")
        assert send1 is True and p1 is not None

        assert ctrl.record_non_verdict("global", "gemini-4-argon", probe_id=p1) is True
        e1 = ctrl.snapshot()["entries"]["global|gemini-4-argon"]
        assert e1["state"] == "open"
        assert e1["latched_until"] == pytest.approx(clock.wall + 60.0)

        # Within 60s cooldown -> skipped; after 60s -> half_open again
        clock.advance(59.0)
        assert ctrl.decide("global", "gemini-4-argon", requested="off") == (False, None)
        clock.advance(1.0)
        send2, p2 = ctrl.decide("global", "gemini-4-argon", requested="off")
        assert send2 is True and p2 is not None and p2 != p1

        # finally safety-net clear_probe transitions to open + 60s cooldown
        assert ctrl.clear_probe("global", "gemini-4-argon", probe_id=p2) is True
        e2 = ctrl.snapshot()["entries"]["global|gemini-4-argon"]
        assert e2["state"] == "open"
        assert e2["latched_until"] == pytest.approx(clock.wall + 60.0)

    def test_lru_cap_64_evicts_oldest_and_evicted_key_writes_are_noops(self):
        clock = _FakeClock()
        ctrl = self._make_controller(clock, max_entries=64)

        for i in range(64):
            send, pid = ctrl.decide("global", f"model-{i}", requested="off")
            assert (send, pid) == (True, None)

        # Promote model-0 so model-1 becomes oldest
        ctrl.decide("global", "model-0", requested="off")
        # Latch model-1 and acquire a probe token before eviction
        ctrl.record_unsupported("global", "model-1", probe_id=None)
        clock.advance(3600.0)
        send_ev, p_ev = ctrl.decide("global", "model-1", requested="off")
        assert send_ev is True and p_ev is not None
        # model-1 was just touched by decide(); trigger eviction on the actual LRU (model-2)
        ctrl.record_unsupported("global", "model-2", probe_id=None)
        clock.advance(3600.0)
        _, p_lru = ctrl.decide("global", "model-2", requested="off")
        # Re-insert 63 newer entries so model-2 is strictly oldest and gets evicted
        for j in range(100, 165):
            ctrl.decide("global", f"model-{j}", requested="off")

        entries = ctrl.snapshot()["entries"]
        assert len(entries) == 64
        assert "global|model-2" not in entries

        # Writes targeting the evicted key with a stale probe_id must be no-ops (no resurrection)
        assert ctrl.record_supported("global", "model-2", probe_id=p_lru) is False
        assert ctrl.record_non_verdict("global", "model-2", probe_id=p_lru) is False
        assert ctrl.clear_probe("global", "model-2", probe_id=p_lru) is False
        assert ctrl.record_unsupported("global", "model-2", probe_id=p_lru) is False
        assert "global|model-2" not in ctrl.snapshot()["entries"]
        assert len(ctrl.snapshot()["entries"]) == 64

    def test_enforce_and_disabled_policy_semantics(self):
        clock = _FakeClock()

        # disabled suppresses even explicit cache_control="off"
        disabled = self._make_controller(clock, policy="disabled")
        assert disabled.decide("global", "gemini-4-argon", requested="off") == (False, None)
        assert disabled.decide("global", "gemini-4-argon", requested="default") == (False, None)

        # enforce governs "off"-eligible calls only; never acquires probe or latches
        enforced = self._make_controller(clock, policy="enforce")
        assert enforced.decide("global", "gemini-4-argon", requested="default") == (False, None)
        assert enforced.decide("global", "gemini-4-argon", requested="off") == (True, None)
        assert enforced.record_unsupported("global", "gemini-4-argon", probe_id=None) is False
        assert enforced.decide("global", "gemini-4-argon", requested="off") == (True, None)

    def test_snapshot_contains_no_project_url_or_error_text(self):
        clock = _FakeClock()
        ctrl = self._make_controller(clock)
        ctrl.record_unsupported("us-central1", "gemini-4-argon", probe_id=None)
        snap = ctrl.snapshot()
        assert snap["scope"] == "process"
        assert set(snap.keys()) == {"scope", "policy", "mode", "entries"}
        entry = snap["entries"]["us-central1|gemini-4-argon"]
        assert set(entry.keys()) == {"state", "latched_until", "last_error_ts", "retry_count"}
        serialized = str(snap)
        assert "http" not in serialized.lower()
        assert "project" not in serialized.lower()
        assert "unknown name" not in serialized.lower()

    def test_controller_singleton_exported_from_llm_package(self):
        from src.agents.llm import get_cache_control_controller

        ctrl = get_cache_control_controller()
        snap = ctrl.snapshot()
        assert snap["scope"] == "process"
        assert snap["policy"] in {"disabled", "auto", "enforce"}
        assert snap["mode"] in {"OFF", "off"}


class _SpyLLMPort:
    """Minimal LLMPort spy capturing kwargs passed to generate()."""

    def __init__(self, responses: list[LLMResponse] | None = None) -> None:
        self.calls: list[dict] = []
        self._responses = list(responses or [])

    async def generate(self, *args, **kwargs) -> LLMResponse:
        self.calls.append({"args": args, "kwargs": dict(kwargs)})
        if self._responses:
            return self._responses.pop(0)
        return LLMResponse(text="{}", usage=TokenUsage())


class TestCallerCacheControlPolicyT11:
    """T-11 / step-7: Verify per-caller cache_control policy across Archivist, Aligner, Nightwatcher, and Headhunter."""

    @pytest.mark.asyncio
    async def test_archivist_gemini_fallback_requests_cache_control_off(self):
        from src.agents.archivist import Archivist

        arch = Archivist.__new__(Archivist)
        spy = _SpyLLMPort([
            LLMResponse(
                text='{"symptom":"s","root_cause":"r","fix_action":"f","keywords":["k"],"service":"svc","outcome":"ok"}',
                usage=TokenUsage(),
            )
        ])
        arch._get_adapter = AsyncMock(return_value=spy)
        arch._embed = AsyncMock(return_value=[0.0])
        arch._vector_store = MagicMock()
        arch._vector_store.upsert = AsyncMock()
        arch._kg_store = None

        event = SimpleNamespace(
            id="evt-1",
            service="svc",
            team_id=None,
            conversation=[],
            closed_at=100.0,
            event=SimpleNamespace(reason="r", evidence=None),
        )
        ok = await arch._archive_event_fallback(event, "conv text", 10)
        assert ok is True
        assert spy.calls[0]["kwargs"].get("cache_control") == "off"

    @pytest.mark.asyncio
    async def test_archivist_digest_field_notes_requests_cache_control_off(self):
        from src.agents.archivist import Archivist

        arch = Archivist.__new__(Archivist)
        spy = _SpyLLMPort([LLMResponse(text='{"facts": []}', usage=TokenUsage())])
        arch._ensure_initialized = AsyncMock()
        arch._knowledge_ready = True
        arch._get_adapter = AsyncMock(return_value=spy)

        bb = MagicMock()
        bb.has_drained_notes = AsyncMock(return_value=False)
        bb.drain_notes = AsyncMock(return_value=[{"category": "tip", "content": "c", "event_id": "evt-1", "timestamp": "t"}])
        bb.get_event = AsyncMock(return_value=None)
        bb.clear_drained_notes = AsyncMock()

        await arch.digest_field_notes(bb)
        assert spy.calls[0]["kwargs"].get("cache_control") == "off"

    @pytest.mark.asyncio
    async def test_aligner_configure_filter_requests_cache_control_off(self):
        from src.agents.aligner import Aligner

        aligner = Aligner.__new__(Aligner)
        aligner.temperature = 0.2
        aligner.filter_rules = []
        spy = _SpyLLMPort([
            LLMResponse(
                text='{"name":"maint","ignore_errors":true,"ignore_metrics":false,"duration_minutes":10,"service":null}',
                usage=TokenUsage(),
            )
        ])
        aligner._get_adapter = AsyncMock(return_value=spy)

        rule = await aligner.configure_filter("ignore errors for 10m")
        assert rule is not None
        assert spy.calls[0]["kwargs"].get("cache_control") == "off"

    @pytest.mark.asyncio
    async def test_nightwatcher_loops_keep_default_and_report_summary_opt_out(self):
        from unittest.mock import patch
        from src.observers.nightwatcher import NightwatcherObserver
        from src.observers.nightwatcher_tools import NightwatcherContext

        nw = NightwatcherObserver.__new__(NightwatcherObserver)
        nw.blackboard = MagicMock()
        nw.blackboard.refresh_inflight_ttl = AsyncMock()
        nw.blackboard.persist_shift_report = AsyncMock()
        nw._archivist = None
        nw._provisioner = None
        nw._registry = None
        nw._bridge = None
        nw._incident_adapter = None
        nw._broadcast = None
        nw._slack_notify = None
        nw._batch_deadline = None
        nw._commit_processed = AsyncMock()
        nw._notify_ops = AsyncMock()
        nw._merge_reports = lambda prior, new: new

        # 1. Analysis loop (:735) keeps default (NOT "off")
        esc = SimpleNamespace(
            event_id="evt-1",
            service="svc",
            platform="ocp",
            summary="boom",
            reason="boom",
            links=[],
            metadata={},
        )
        loop_spy = _SpyLLMPort([
            LLMResponse(function_call=FunctionCall(name="set_phase", args={"phase": "investigate", "reasoning": "go"}), usage=TokenUsage()),
            LLMResponse(function_call=FunctionCall(name="set_phase", args={"phase": "report", "reasoning": "done"}), usage=TokenUsage()),
        ])
        nw._get_adapter = AsyncMock(return_value=loop_spy)
        await nw._run_analysis_loop([esc], ["m1"], "sys", "s", "e", "2026-12-27", "day", 0.0, 1)
        assert len(loop_spy.calls) == 2
        for call in loop_spy.calls:
            assert call["kwargs"].get("cache_control", "default") != "off"

        # 2. Clustering loop (:800) keeps default (NOT "off")
        cluster_spy = _SpyLLMPort([
            LLMResponse(
                function_call=FunctionCall(
                    name="declare_clusters",
                    args={"clusters": [{"platform": "ocp", "service": "svc", "events": ["evt-1"], "summary": "boom"}]},
                ),
                usage=TokenUsage(),
            )
        ])
        ctx = NightwatcherContext(
            blackboard=nw.blackboard,
            archivist=None,
            provisioner=None,
            registry=None,
            bridge=None,
            incident_adapter=None,
            slack_notify=None,
            manifest_services={"svc"},
            manifest_ids={"evt-1"},
            escalations_by_id={"evt-1": esc},
        )
        await nw._run_clustering_agent(cluster_spy, ctx, "sys", [], 0.3, 4096, "medium")
        assert len(cluster_spy.calls) == 1
        for call in cluster_spy.calls:
            assert call["kwargs"].get("cache_control", "default") != "off"

        # 3. Report (:938) and summary (:1053) opt out with cache_control="off"
        cart_spy = _SpyLLMPort([
            LLMResponse(
                function_call=FunctionCall(
                    name="declare_clusters",
                    args={"clusters": [{"platform": "ocp", "service": "svc", "events": ["evt-1"], "summary": "boom"}]},
                ),
                usage=TokenUsage(),
            ),
            LLMResponse(
                function_call=FunctionCall(
                    name="write_incident",
                    args={"summary": "boom", "description": "desc", "priority": "Normal", "status": "New"},
                ),
                usage=TokenUsage(),
            ),
            LLMResponse(
                function_call=FunctionCall(name="post_shift_summary", args={"summary": "shift done"}),
                usage=TokenUsage(),
            ),
        ])
        nw._get_adapter = AsyncMock(return_value=cart_spy)
        ctx_cart = NightwatcherContext(
            blackboard=nw.blackboard,
            archivist=None,
            provisioner=None,
            registry=None,
            bridge=None,
            incident_adapter=None,
            slack_notify=None,
            manifest_services={"svc"},
            manifest_ids={"evt-1"},
            escalations_by_id={"evt-1": esc},
        )

        with (
            patch("src.observers.nightwatcher._handle_write_incident", AsyncMock(return_value="Incident created")),
            patch("src.observers.nightwatcher_tools._handle_post_shift_summary", AsyncMock(return_value="ok")),
            patch("src.observers.nightwatcher.extract_full_links", return_value=""),
            patch("src.observers.nightwatcher.build_report_iteration_prompt", return_value="rep"),
            patch("src.observers.nightwatcher.build_report_tool", return_value=[]),
            patch("src.observers.nightwatcher.build_summary_prompt", return_value="sum"),
            patch("src.observers.nightwatcher.build_summary_tool", return_value=[]),
            patch("src.models.ShiftReport", side_effect=lambda **kw: SimpleNamespace(**kw)),
        ):
            await nw._run_report_cart(ctx_cart, [], ["m1"], [esc], "sys", "2026-12-27", "day", "s", "e", 0.0, 1)

        assert len(cart_spy.calls) == 3
        assert cart_spy.calls[0]["kwargs"].get("cache_control", "default") != "off"
        assert cart_spy.calls[1]["kwargs"].get("cache_control") == "off"
        assert cart_spy.calls[2]["kwargs"].get("cache_control") == "off"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("env_val", "expected_off"),
        [
            (None, False),
            ("", False),
            ("false", False),
            ("1", False),
            ("yes", False),
            ("true", True),
            ("TRUE", True),
            (" true ", True),
        ],
    )
    async def test_headhunter_strict_bool_env_gate(self, monkeypatch, env_val, expected_off):
        from src.agents.headhunter import Headhunter

        if env_val is None:
            monkeypatch.delenv("LLM_CACHE_CONTROL_HEADHUNTER_OFF", raising=False)
        else:
            monkeypatch.setenv("LLM_CACHE_CONTROL_HEADHUNTER_OFF", env_val)

        hh = Headhunter.__new__(Headhunter)
        hh._temperature = 0.2
        hh._max_output_tokens = 4096
        hh._thinking_level = "low"
        spy = _SpyLLMPort([LLMResponse(text="plan: ok\n", usage=TokenUsage())])
        hh._get_adapter = AsyncMock(return_value=spy)
        hh._build_analysis_prompt = lambda ctx: "prompt"
        hh._is_issue_context = lambda ctx: False
        hh._context_title = lambda ctx, default="?": "MR 1"

        await hh.analyze_and_plan({"mr_title": "MR 1"}, system_instruction="sys", raise_on_error=True)
        got = spy.calls[0]["kwargs"].get("cache_control", "default")
        if expected_off:
            assert got == "off"
        else:
            assert got != "off"

    def test_cache_control_env_zero_kwargs_end_to_end(self, monkeypatch):
        from src.agents.llm.cache_control import CacheControlController
        monkeypatch.setenv("LLM_CACHE_CONTROL_POLICY", "disabled")
        monkeypatch.setenv("LLM_CACHE_CONTROL_MODE", "off")
        monkeypatch.setenv("LLM_CACHE_CONTROL_LATCH_TTL_MIN_SEC", "120")
        monkeypatch.setenv("LLM_CACHE_CONTROL_LATCH_TTL_MAX_SEC", "300")
        ctrl = CacheControlController()
        assert ctrl.policy == "disabled"
        assert ctrl.mode == "off"
        assert ctrl._ttl_min == 120
        assert ctrl._ttl_max == 300
        # Verify disabled kill switch
        assert ctrl.decide("loc", "model", requested="off") == (False, None)
        assert ctrl.decide("loc", "model", requested="default") == (False, None)

        monkeypatch.setenv("LLM_CACHE_CONTROL_POLICY", "enforce")
        monkeypatch.setenv("LLM_CACHE_CONTROL_MODE", "OFF")
        ctrl2 = CacheControlController()
        assert ctrl2.policy == "enforce"
        assert ctrl2.mode == "OFF"
        assert ctrl2.decide("loc", "model", requested="off") == (True, None)

        monkeypatch.setenv("LLM_CACHE_CONTROL_POLICY", "auto")
        ctrl3 = CacheControlController()
        assert ctrl3.policy == "auto"

    def test_lru_recency_eviction_promotes_oldest_key(self):
        from src.agents.llm.cache_control import CacheControlController
        ctrl = CacheControlController(max_entries=3, policy="auto")
        ctrl.decide("loc", "model1", requested="off")
        ctrl.decide("loc", "model2", requested="off")
        ctrl.decide("loc", "model3", requested="off")
        # Touch oldest key
        ctrl.decide("loc", "model1", requested="off")
        # Add 4th key, should evict model2 (which was second-oldest, now oldest)
        ctrl.decide("loc", "model4", requested="off")
        assert "loc|model2" not in ctrl._entries
        assert "loc|model1" in ctrl._entries
        assert "loc|model3" in ctrl._entries
        assert "loc|model4" in ctrl._entries
