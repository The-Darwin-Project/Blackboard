# BlackBoard/tests/test_vmer_3027_observability.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD specification for VMER-3027 T-5, T-6, and Probe 3
#    (cross-pod worker_status, 3-signal ArchiveAlertEvaluator + RESOLVED, lazy FlowCollector->#darwin-infra
#    wiring across brain.py/dependencies.py/main.py/slack.py, and sanitized zero-I/O GET /health/archive).
# 2. [Constraint]: Import planned SUT modules lazily via `tests.archive_dsl.sut()` so unimplemented
#    modules fail per-test (RED), never at pytest collection time.
# 3. [Gotcha]: All timestamps use an injected fake epoch clock (`Clock`) so `sweeper_ts` age and
#    `ArchiveAlertEvaluator` hysteresis windows stay in the same deterministic time base.
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from slack_sdk.errors import SlackApiError

from tests.archive_dsl import make_lua_redis, sut

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKER_STATUS_KEY = "darwin:archive:worker_status"
GAUGE_KEYS = frozenset({
    "archive_queue",
    "archive_inflight",
    "archive_pending",
    "archive_dead",
    "archive_deep_retry",
})


# --------------------------------------------------------------------------- Layer 4: Fakes & Helpers
class Clock:
    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


class FakePoolStatus:
    def __init__(self, breaker_state: str = "closed", last_error: str | None = None) -> None:
        self.breaker_state = breaker_state
        self.last_error = last_error

    async def acquire(self, *args: Any, **kwargs: Any) -> Any:  # pragma: no cover - must never be called
        raise AssertionError("GET /health/archive must be zero-I/O and never call pool.acquire()")


class FakeSchemaGuardStatus:
    def __init__(self, *, wedged: bool = False, attempts: int = 0) -> None:
        self.wedged = wedged
        self.attempts = attempts


def _worker_status_dict(
    clock: Clock,
    *,
    breaker_state: str = "closed",
    last_error: str | None = None,
    schema_wedged: bool = False,
    schema_attempts: int = 0,
    consumer_age_s: float = 0.0,
    sweeper_age_s: float = 0.0,
) -> dict[str, Any]:
    return {
        "updated_at": clock(),
        "consumer_ts": clock() - consumer_age_s,
        "sweeper_ts": clock() - sweeper_age_s,
        "breaker_state": breaker_state,
        "last_error": last_error,
        "schema_wedged": schema_wedged,
        "schema_attempts": schema_attempts,
    }


def _health_snapshot(
    clock: Clock,
    *,
    worker_status: dict[str, Any] | None = None,
    include_worker: bool = True,
    breaker_state: str = "closed",
    last_error: str | None = None,
    schema_wedged: bool = False,
    consumer_age_s: float = 0.0,
    sweeper_age_s: float = 0.0,
    archive_queue: int = 0,
    archive_inflight: int = 0,
    archive_pending: int = 0,
    archive_dead: int = 0,
    archive_deep_retry: int = 0,
    collected_at: float | None = None,
) -> dict[str, Any]:
    ws = (
        worker_status
        if worker_status is not None
        else (
            _worker_status_dict(
                clock,
                breaker_state=breaker_state,
                last_error=last_error,
                schema_wedged=schema_wedged,
                consumer_age_s=consumer_age_s,
                sweeper_age_s=sweeper_age_s,
            )
            if include_worker
            else None
        )
    )
    snap: dict[str, Any] = {
        "used_memory": 1000,
        "maxmemory": 0,
        "memory_ratio": -1.0,
        "memory_pressure": False,
        "mem_fragmentation_ratio": 1.0,
        "blocked_clients": 0,
        "rejected_connections": 0,
        "rdb_last_bgsave_status": "ok",
        "archive_queue": archive_queue,
        "archive_inflight": archive_inflight,
        "archive_pending": archive_pending,
        "archive_dead": archive_dead,
        "archive_deep_retry": archive_deep_retry,
        "worker_status": ws,
    }
    if collected_at is not None:
        snap["collected_at"] = collected_at
    return snap


# --------------------------------------------------------------------------- Layer 3: Protocol Drivers
class AlertProbeDriver:
    """Layer 3 driver stepping ArchiveAlertEvaluator with a deterministic fake clock."""

    def __init__(self, *, worker_external: bool = True, start_t: float = 1_700_000_000.0) -> None:
        self.clock = Clock(start_t)
        mod = sut("src.state.archive_alert_evaluator")
        self.evaluator = mod.ArchiveAlertEvaluator(clock=self.clock, worker_external=worker_external)
        self.alerts: list[str] = []

    def tick(self, dt_s: float = 0.0, **health_kw: Any) -> list[str]:
        self.clock.t += dt_s
        msgs = list(self.evaluator.evaluate(_health_snapshot(self.clock, **health_kw)))
        self.alerts.extend(msgs)
        return msgs


class SlackSpyDriver:
    """Layer 3 spy capturing SlackChannel.post_infra_alert calls without network I/O."""

    def __init__(self, *, infra_channel: str = "C_INFRA", with_app: bool = True) -> None:
        slack_mod = sut("src.channels.slack")
        self.slack_mod = slack_mod
        self.channel = slack_mod.SlackChannel(bot_token="", app_token="", infra_channel=infra_channel)
        self.posted: list[dict[str, Any]] = []
        if with_app:
            async def _post(**kwargs: Any) -> dict[str, Any]:
                self.posted.append(kwargs)
                return {"ok": True, "ts": "1.0"}

            self.channel._app = SimpleNamespace(client=SimpleNamespace(chat_postMessage=AsyncMock(side_effect=_post)))
        else:
            self.channel._app = None


# --------------------------------------------------------------------------- Layer 2: Domain DSL
class ObservabilityDSL:
    """Layer 2 DSL expressing outage/blip/backfill/dead-letter scenarios in domain terms."""

    def __init__(self, driver: AlertProbeDriver) -> None:
        self.driver = driver

    def step(self, dt_s: float = 60.0, **health_kw: Any) -> list[str]:
        return self.driver.tick(dt_s, **health_kw)

    def assert_alerts_count(self, expected: int) -> None:
        assert len(self.driver.alerts) == expected, f"Expected {expected} alerts, got {self.driver.alerts}"


# --------------------------------------------------------------------------- Layer 1: Tests
class TestWorkerStatusCodecAndReporter:
    """T-5/T-6: cross-pod darwin:archive:worker_status codec, sanitization, and WorkerStatusReporter."""

    @pytest.mark.parametrize(("raw", "expected"), [
        (None, None),
        ("", None),
        ("QueryCanceledError", "QueryCanceledError"),
        ("OSError", "OSError"),
        ("SchemaError", "SchemaError"),
        ("asyncpg.exceptions.UndefinedTableError", "asyncpg.exceptions.UndefinedTableError"),
        ("postgresql://user:pass@host/db", "Error"),
        ("postgres://u:secret@10.0.0.1:5432/darwin_events", "Error"),
        ("error with spaces", "Error"),
        ("line1\nline2", "Error"),
        ("x" * 65, "Error"),
    ])
    def test_sanitize_error_name_enforces_class_allowlist(self, raw: str | None, expected: str | None) -> None:
        mod = sut("src.state.archive_worker_status")
        assert mod.sanitize_error_name(raw) == expected

    async def test_publish_and_parse_worker_status_roundtrip_and_ttl(self) -> None:
        mod = sut("src.state.archive_worker_status")
        redis = await make_lua_redis()
        clock = Clock()
        published = await mod.publish_worker_status(
            redis,
            consumer_ts=clock(),
            sweeper_ts=clock() - 30.0,
            breaker_state="open",
            last_error="postgresql://user:pass@host/db",
            schema_wedged=False,
            schema_attempts=0,
            updated_at=clock(),
        )
        assert published["last_error"] == "Error"
        ttl = await redis.ttl(WORKER_STATUS_KEY)
        assert 0 < ttl <= 180

        raw = await redis.get(WORKER_STATUS_KEY)
        parsed = mod.parse_worker_status(raw)
        assert parsed is not None
        assert parsed["breaker_state"] == "open"
        assert parsed["last_error"] == "Error"
        assert parsed["sweeper_ts"] == pytest.approx(clock() - 30.0)

    @pytest.mark.parametrize("bad_raw", [
        None,
        "",
        b"{bad",
        "{bad",
        "[1, 2, 3]",
        json.dumps({"breaker_state": "tripped", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0}),
        json.dumps({"breaker_state": "closed", "updated_at": "nope", "consumer_ts": 1.0, "sweeper_ts": 1.0}),
        json.dumps({"breaker_state": "closed", "updated_at": True, "consumer_ts": 1.0, "sweeper_ts": 1.0}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": False, "sweeper_ts": 1.0}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": True}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0, "schema_attempts": True}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0, "schema_attempts": -1}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0, "schema_attempts": 1.5}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0, "schema_wedged": 1}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0, "schema_wedged": "true"}),
        json.dumps({"breaker_state": "closed", "updated_at": 1.0, "consumer_ts": 1.0, "sweeper_ts": 1.0, "last_error": 123}),
        '{"breaker_state":"closed","updated_at":' + ("9" * 400) + ',"consumer_ts":1.0,"sweeper_ts":1.0}',
        ('{"a":' * 1100) + "1" + ("}" * 1100),
    ])
    def test_parse_worker_status_rejects_invalid_payloads(self, bad_raw: str | bytes | None) -> None:
        mod = sut("src.state.archive_worker_status")
        assert mod.parse_worker_status(bad_raw) is None

    async def test_parse_worker_status_accepts_bytes_and_publish_clamps_invalid_inputs(self) -> None:
        mod = sut("src.state.archive_worker_status")
        raw_bytes = json.dumps({
            "updated_at": 10.0,
            "consumer_ts": 10.0,
            "sweeper_ts": 10.0,
            "breaker_state": "closed",
        }).encode("utf-8")
        parsed = mod.parse_worker_status(raw_bytes)
        assert parsed is not None and parsed["breaker_state"] == "closed"

        redis = await make_lua_redis()
        published = await mod.publish_worker_status(
            redis,
            consumer_ts=10.0,
            sweeper_ts=10.0,
            breaker_state="bogus_state",
            schema_attempts=-5,
            updated_at=10.0,
        )
        assert published["breaker_state"] == "unknown"
        assert published["schema_attempts"] == 0

    def test_parse_worker_status_rejects_non_finite_floats_and_strips_extra_keys(self) -> None:
        mod = sut("src.state.archive_worker_status")
        nan_raw = '{"breaker_state":"closed","updated_at":NaN,"consumer_ts":1.0,"sweeper_ts":1.0}'
        assert mod.parse_worker_status(nan_raw) is None
        inf_raw = '{"breaker_state":"closed","updated_at":1.0,"consumer_ts":Infinity,"sweeper_ts":1.0}'
        assert mod.parse_worker_status(inf_raw) is None
        assert math.isfinite(1.0)

        with_extra = json.dumps({
            "updated_at": 100.0,
            "consumer_ts": 100.0,
            "sweeper_ts": 90.0,
            "breaker_state": "half_open",
            "last_error": "postgresql://user:pass@host/db",
            "schema_wedged": True,
            "schema_attempts": 2,
            "unexpected_secret": "do-not-keep",
        })
        parsed = mod.parse_worker_status(with_extra)
        assert parsed is not None
        assert "unexpected_secret" not in parsed
        assert parsed["last_error"] == "Error"
        assert parsed["breaker_state"] == "half_open"
        assert parsed["schema_wedged"] is True
        assert parsed["schema_attempts"] == 2

    async def test_worker_status_reporter_boot_init_schema_error_and_nonfatal_redis(self) -> None:
        mod = sut("src.state.archive_worker_status")
        redis = await make_lua_redis()
        clock = Clock()
        pool = FakePoolStatus(breaker_state="closed", last_error=None)
        guard = FakeSchemaGuardStatus(wedged=True, attempts=3)
        reporter = mod.WorkerStatusReporter(redis, pool=pool, schema_guard=guard, clock=clock)
        assert reporter.sweeper_ts == pytest.approx(clock())

        await reporter.report("consumer", force=True)
        parsed = mod.parse_worker_status(await redis.get(WORKER_STATUS_KEY))
        assert parsed is not None
        assert parsed["last_error"] == "SchemaError"
        assert parsed["schema_wedged"] is True and parsed["schema_attempts"] == 3
        assert 0 < await redis.ttl(WORKER_STATUS_KEY) <= 180

        clock.t += 45.0
        guard.wedged = False
        pool.last_error = "postgresql://user:pass@host/db"
        await reporter.report("sweeper")
        parsed2 = mod.parse_worker_status(await redis.get(WORKER_STATUS_KEY))
        assert parsed2 is not None
        assert parsed2["sweeper_ts"] == pytest.approx(clock())
        assert parsed2["last_error"] == "Error"

        redis.set = AsyncMock(side_effect=ConnectionError("redis down"))
        ok = await reporter.report("consumer", force=True)
        assert ok is False

    async def test_worker_status_reporter_throttles_unforced_consumer_under_30s(self) -> None:
        mod = sut("src.state.archive_worker_status")
        redis = await make_lua_redis()
        orig_set = redis.set
        set_calls = 0

        async def _set_spy(*args: Any, **kwargs: Any) -> Any:
            nonlocal set_calls
            set_calls += 1
            return await orig_set(*args, **kwargs)

        redis.set = _set_spy
        clock = Clock()
        reporter = mod.WorkerStatusReporter(redis, pool=FakePoolStatus(), schema_guard=FakeSchemaGuardStatus(), clock=clock)

        assert await reporter.report("consumer") is True
        assert set_calls == 1

        clock.t += 29.0
        assert await reporter.report("consumer") is True
        assert set_calls == 1
        assert reporter.consumer_ts == pytest.approx(clock())

        clock.t += 1.0
        assert await reporter.report("consumer") is True
        assert set_calls == 2
        parsed = mod.parse_worker_status(await redis.get(WORKER_STATUS_KEY))
        assert parsed is not None and parsed["consumer_ts"] == pytest.approx(clock())

    async def test_worker_status_reporter_advance_ts_false_publishes_status_without_refreshing_consumer_ts(self) -> None:
        mod = sut("src.state.archive_worker_status")
        redis = await make_lua_redis()
        clock = Clock()
        boot_ts = clock()
        pool = FakePoolStatus(breaker_state="closed", last_error=None)
        guard = FakeSchemaGuardStatus(wedged=False, attempts=0)
        reporter = mod.WorkerStatusReporter(redis, pool=pool, schema_guard=guard, clock=clock)

        assert await reporter.report("consumer", force=True) is True
        clock.t += 120.0
        pool.breaker_state = "open"
        pool.last_error = "OSError"
        guard.wedged = True
        guard.attempts = 2

        assert await reporter.report("consumer", advance_ts=False, force=True) is True
        assert reporter.consumer_ts == pytest.approx(boot_ts)
        parsed = mod.parse_worker_status(await redis.get(WORKER_STATUS_KEY))
        assert parsed is not None
        assert parsed["consumer_ts"] == pytest.approx(boot_ts)
        assert parsed["updated_at"] == pytest.approx(clock())
        assert parsed["breaker_state"] == "open"
        assert parsed["last_error"] == "OSError"
        assert parsed["schema_wedged"] is True
        assert parsed["schema_attempts"] == 2


class TestArchiveAlertEvaluatorHysteresis:
    """T-5 / T-6 / Probe 3: 3-signal hysteresis, cooldown, worker_external gate, and [RESOLVED]."""

    def test_transient_60s_pg_blip_emits_zero_alerts(self) -> None:
        dsl = ObservabilityDSL(AlertProbeDriver())
        assert dsl.step(0, breaker_state="open", last_error="OSError") == []
        assert dsl.step(60, breaker_state="open", last_error="OSError") == []
        assert dsl.step(60, breaker_state="closed", last_error=None) == []
        dsl.assert_alerts_count(0)

    def test_240s_flapping_open_half_open_outage_alerts_once_cools_down_and_resolves(self) -> None:
        drv = AlertProbeDriver()
        # Oscillate open <-> half_open every 15s from t=0..240s
        for step_idx in range(17):
            state = "open" if step_idx % 2 == 0 else "half_open"
            msgs = drv.tick(0 if step_idx == 0 else 15, breaker_state=state, last_error="OSError")
            elapsed = step_idx * 15
            if elapsed < 180:
                assert msgs == [], f"Unexpected premature alert at t={elapsed}s: {msgs}"
            elif elapsed == 180:
                assert len(msgs) == 1 and "RESOLVED" not in msgs[0]
            else:
                assert msgs == [], f"Cooldown failed to suppress at t={elapsed}s: {msgs}"

        # Continue outage within 1800s cooldown (up to t=1920s)
        for _ in range(28):
            assert drv.tick(60, breaker_state="open", last_error="OSError") == []

        # Recovery emits exactly one [RESOLVED] notice, then stays silent
        resolved = drv.tick(60, breaker_state="closed", last_error=None)
        assert len(resolved) == 1 and "[RESOLVED]" in resolved[0]
        assert drv.tick(60, breaker_state="closed", last_error=None) == []
        assert len(drv.alerts) == 2

    def test_missing_worker_status_grace_outage_and_recovery(self) -> None:
        drv = AlertProbeDriver()
        # Before 120s grace -> 0 alerts
        assert drv.tick(0, include_worker=False) == []
        assert drv.tick(60, include_worker=False) == []
        assert drv.tick(59, include_worker=False) == []
        assert drv.alerts == []

        # Past grace (t=120s starts outage_since), still < 180s continuous missing -> 0 alerts
        assert drv.tick(1, include_worker=False) == []
        assert drv.tick(120, include_worker=False) == []
        assert drv.alerts == []

        # At t=300s (180s continuous missing past grace) -> 1 outage alert
        msgs = drv.tick(60, include_worker=False)
        assert len(msgs) == 1 and "RESOLVED" not in msgs[0]

        # Worker returns -> 1 [RESOLVED] post
        resolved = drv.tick(60, include_worker=True, breaker_state="closed")
        assert len(resolved) == 1 and "[RESOLVED]" in resolved[0]

    def test_sweeper_stale_ge_720s_alerts_while_normal_300s_sweeps_do_not(self) -> None:
        drv = AlertProbeDriver()
        # Normal 300s sweep cycle: age grows 0..660s (< 720s) -> 0 alerts
        for age in (0, 60, 180, 300, 660):
            assert drv.tick(60, sweeper_age_s=float(age)) == []
        assert drv.alerts == []

        # Sweeper stalls >= 720s for >= 180s -> 1 alert, then [RESOLVED] on fresh sweep
        assert drv.tick(60, sweeper_age_s=720.0) == []
        assert drv.tick(120, sweeper_age_s=840.0) == []
        msgs = drv.tick(60, sweeper_age_s=900.0)
        assert len(msgs) == 1 and "RESOLVED" not in msgs[0]
        resolved = drv.tick(60, sweeper_age_s=5.0)
        assert len(resolved) == 1 and "[RESOLVED]" in resolved[0]

    def test_worker_external_false_suppresses_all_three_signals(self) -> None:
        drv = AlertProbeDriver(worker_external=False)
        for t_step in range(10):
            msgs = drv.tick(
                60 if t_step else 0,
                include_worker=False,
                archive_dead=10,
                archive_queue=2000,
            )
            assert msgs == []
        assert drv.alerts == []

    def test_monotonic_archive_dead_alerts_once_re_alerts_on_growth_and_resets_at_zero(self) -> None:
        drv = AlertProbeDriver()
        first = drv.tick(0, archive_dead=3)
        assert len(first) == 1
        assert drv.tick(60, archive_dead=3) == []
        assert drv.tick(60, archive_dead=2) == []
        grew = drv.tick(60, archive_dead=4)
        assert len(grew) == 1
        # Resets at 0 so a new dead item later alerts immediately
        assert drv.tick(60, archive_dead=0) == []
        restarted = drv.tick(60, archive_dead=1)
        assert len(restarted) == 1

    def test_backlog_draining_silent_while_stuck_or_high_backlog_alerts_and_resolves(self) -> None:
        # Draining backfill 500 -> 300 -> 100 -> 0
        drv_drain = AlertProbeDriver()
        for q in (500, 300, 100, 0):
            assert drv_drain.tick(60, breaker_state="closed", archive_queue=q) == []
        assert drv_drain.alerts == []

        # Non-draining 500 -> 500 -> 500 while breaker closed -> 1 alert + [RESOLVED] on drain
        drv_stuck = AlertProbeDriver()
        assert drv_stuck.tick(0, breaker_state="closed", archive_queue=500) == []
        assert drv_stuck.tick(60, breaker_state="closed", archive_queue=500) == []
        stuck = drv_stuck.tick(60, breaker_state="closed", archive_queue=500)
        assert len(stuck) == 1 and "RESOLVED" not in stuck[0]
        resolved = drv_stuck.tick(60, breaker_state="closed", archive_queue=0)
        assert len(resolved) == 1 and "[RESOLVED]" in resolved[0]

        # Immediate >= 1000 backlog while closed -> 1 alert + [RESOLVED] on drain
        drv_high = AlertProbeDriver()
        high = drv_high.tick(0, breaker_state="closed", archive_queue=1000)
        assert len(high) == 1 and "RESOLVED" not in high[0]
        resolved_high = drv_high.tick(60, breaker_state="closed", archive_queue=0)
        assert len(resolved_high) == 1 and "[RESOLVED]" in resolved_high[0]

        # Backlog while breaker open does NOT fire backlog alert (only outage tracking applies)
        drv_open = AlertProbeDriver()
        assert drv_open.tick(0, breaker_state="open", archive_queue=1500) == []
        assert drv_open.tick(60, breaker_state="open", archive_queue=1500) == []
        assert drv_open.tick(60, breaker_state="open", archive_queue=1500) == []
        assert drv_open.alerts == []

    def test_schema_wedged_with_closed_breaker_sustained_outage_and_recovery(self) -> None:
        drv = AlertProbeDriver()
        assert drv.tick(0, breaker_state="closed", schema_wedged=True) == []
        assert drv.tick(120, breaker_state="closed", schema_wedged=True) == []
        msgs = drv.tick(60, breaker_state="closed", schema_wedged=True)
        assert len(msgs) == 1 and "schema_wedged" in msgs[0]
        resolved = drv.tick(60, breaker_state="closed", schema_wedged=False)
        assert len(resolved) == 1 and "[RESOLVED]" in resolved[0]

    def test_consumer_stale_ge_300s_while_sweeper_fresh_alerts_and_resolves(self) -> None:
        drv = AlertProbeDriver()
        assert drv.tick(0, breaker_state="closed", consumer_age_s=299.0, sweeper_age_s=0.0) == []
        assert drv.tick(180, breaker_state="closed", consumer_age_s=299.0, sweeper_age_s=0.0) == []
        assert drv.alerts == []

        assert drv.tick(60, breaker_state="closed", consumer_age_s=300.0, sweeper_age_s=0.0) == []
        msgs = drv.tick(180, breaker_state="closed", consumer_age_s=480.0, sweeper_age_s=0.0)
        assert len(msgs) == 1 and "consumer_stale" in msgs[0]
        resolved = drv.tick(60, breaker_state="closed", consumer_age_s=0.0, sweeper_age_s=0.0)
        assert len(resolved) == 1 and "[RESOLVED]" in resolved[0]

    def test_constant_archive_dead_realerts_after_1800s_cooldown(self) -> None:
        drv = AlertProbeDriver()
        assert len(drv.tick(0, archive_dead=3)) == 1
        assert drv.tick(600, archive_dead=3) == []
        assert drv.tick(1199, archive_dead=3) == []
        realert = drv.tick(1, archive_dead=3)
        assert len(realert) == 1 and "archive_dead=3" in realert[0]

    def test_mid_stall_backlog_reset_when_breaker_opens(self) -> None:
        drv = AlertProbeDriver()
        assert drv.tick(0, breaker_state="closed", archive_queue=500) == []
        assert drv.tick(60, breaker_state="closed", archive_queue=500) == []
        assert drv.tick(60, breaker_state="open", archive_queue=500) == []
        assert drv.tick(60, breaker_state="closed", archive_queue=500) == []
        assert drv.tick(60, breaker_state="closed", archive_queue=500) == []
        msgs = drv.tick(60, breaker_state="closed", archive_queue=500)
        assert len(msgs) == 1 and "ticks=3" in msgs[0]

    def test_invalid_bool_sweeper_ts_is_ignored_safely_and_interval_gate_mark(self) -> None:
        drv = AlertProbeDriver()
        ws_bool = _worker_status_dict(drv.clock, breaker_state="closed")
        ws_bool["sweeper_ts"] = True
        assert drv.evaluator.evaluate(_health_snapshot(drv.clock, worker_status=ws_bool)) == []

        gate_mod = sut("src.state.archive_relief_gate")
        clock = Clock()
        gate = gate_mod.IntervalGate(1800.0, clock)
        gate.mark(clock())
        assert gate.allow() is False
        clock.t += 1800.0
        assert gate.allow() is True
        clock.t += 10.0
        gate.mark()
        assert gate.allow() is False


class TestObservabilityWiringAndEndpoint:
    """Probe 3: DI getters, FlowCollector lazy dispatch, Slack escaping/timeout, Brain/Main, /health/archive."""

    def test_dependencies_getters_and_setters_are_sync(self) -> None:
        deps = sut("src.dependencies")
        for fn_name in ("set_flow_collector", "get_flow_collector", "set_infra_notify", "get_infra_notify"):
            fn = getattr(deps, fn_name)
            assert not inspect.iscoroutinefunction(fn), f"{fn_name} must be a plain sync function"

        orig_fc = deps.get_flow_collector()
        orig_cb = deps.get_infra_notify()
        sentinel_fc = object()
        sentinel_cb = object()
        try:
            deps.set_flow_collector(sentinel_fc)
            deps.set_infra_notify(sentinel_cb)
            assert deps.get_flow_collector() is sentinel_fc
            assert deps.get_infra_notify() is sentinel_cb
            deps.set_flow_collector(None)
            deps.set_infra_notify(None)
            assert deps.get_flow_collector() is None
            assert deps.get_infra_notify() is None
        finally:
            deps.set_flow_collector(orig_fc)
            deps.set_infra_notify(orig_cb)

    async def test_collect_redis_health_and_flow_collector_lazy_infra_notify(self) -> None:
        fc_mod = sut("src.observers.flow_collector")
        ws_mod = sut("src.state.archive_worker_status")
        deps = sut("src.dependencies")
        redis = await make_lua_redis()
        clock = Clock()

        await ws_mod.publish_worker_status(
            redis,
            consumer_ts=clock(),
            sweeper_ts=clock(),
            breaker_state="closed",
            last_error=None,
            updated_at=clock(),
        )
        await redis.lpush("darwin:archive:queue", "evt-1")
        await redis.zadd("darwin:archive:dead", {"evt-dead": 1.0})

        health = await fc_mod.collect_redis_health(redis)
        assert health["archive_queue"] == 1
        assert health["archive_dead"] == 1
        assert isinstance(health["collected_at"], float)
        assert health["worker_status"] is not None
        assert health["worker_status"]["breaker_state"] == "closed"

        sent: list[str] = []

        async def _notify(msg: str) -> None:
            sent.append(msg)

        orig_fc = deps.get_flow_collector()
        orig_cb = deps.get_infra_notify()
        try:
            bb = SimpleNamespace(redis=redis)
            sched = SimpleNamespace(metrics={"reconcile_count": 0, "error_count": 0})
            collector = fc_mod.FlowCollector(
                scheduler=sched,
                blackboard=bb,
                infra_notify=deps.get_infra_notify,
                worker_external=True,
            )
            # Tick-0 with get_infra_notify() == None must preserve unread alert state for tick-1
            deps.set_infra_notify(None)
            await collector._collect_redis_health()
            assert sent == []
            assert collector._alert_evaluator._dead_watermark == 0

            deps.set_infra_notify(_notify)
            await collector._collect_redis_health()
            assert collector.redis_health["archive_dead"] == 1
            assert len(sent) == 1

            # Notifier failure must remain non-fatal
            deps.set_infra_notify(AsyncMock(side_effect=RuntimeError("slack down")))
            await redis.zadd("darwin:archive:dead", {"evt-dead-2": 2.0})
            await collector._collect_redis_health()
        finally:
            deps.set_flow_collector(orig_fc)
            deps.set_infra_notify(orig_cb)

    async def test_flow_collector_evaluate_archive_alerts_branches(self) -> None:
        fc_mod = sut("src.observers.flow_collector")
        clock = Clock()
        bb = SimpleNamespace(redis=None)
        sched = SimpleNamespace(metrics={"reconcile_count": 0, "error_count": 0})

        # infra_notify=None is a pure no-op and leaves evaluator state untouched
        c_none = fc_mod.FlowCollector(scheduler=sched, blackboard=bb, infra_notify=None, worker_external=True)
        c_none.redis_health = _health_snapshot(clock, archive_dead=2, archive_queue=1200)
        await c_none._evaluate_archive_alerts()
        assert c_none._alert_evaluator._dead_watermark == 0

        # Direct async callable receives alert
        direct_sent: list[str] = []

        async def _direct(msg: str) -> None:
            direct_sent.append(msg)

        c_direct = fc_mod.FlowCollector(scheduler=sched, blackboard=bb, infra_notify=_direct, worker_external=True)
        c_direct.redis_health = _health_snapshot(clock, archive_dead=2)
        await c_direct._evaluate_archive_alerts()
        assert len(direct_sent) == 1

        # asyncio.CancelledError must re-raise rather than being swallowed
        async def _cancel(_msg: str) -> None:
            raise asyncio.CancelledError()

        c_cancel = fc_mod.FlowCollector(scheduler=sched, blackboard=bb, infra_notify=_cancel, worker_external=True)
        c_cancel.redis_health = _health_snapshot(clock, archive_dead=1)
        with pytest.raises(asyncio.CancelledError):
            await c_cancel._evaluate_archive_alerts()

    async def test_flow_collector_evaluate_archive_alerts_catches_unexpected_evaluate_error(self) -> None:
        fc_mod = sut("src.observers.flow_collector")
        clock = Clock()
        bb = SimpleNamespace(redis=None)
        sched = SimpleNamespace(metrics={"reconcile_count": 0, "error_count": 0})
        sent: list[str] = []

        async def _notify(msg: str) -> None:
            sent.append(msg)

        def _boom(_health: Any) -> list[str]:
            raise RuntimeError("eval boom")

        collector = fc_mod.FlowCollector(
            scheduler=sched,
            blackboard=bb,
            infra_notify=_notify,
            alert_evaluator=SimpleNamespace(evaluate=_boom),
        )
        collector.redis_health = _health_snapshot(clock, archive_dead=2)
        await collector._evaluate_archive_alerts()
        assert sent == []

    async def test_slack_post_infra_alert_guards_escapes_truncates_and_times_out(self, monkeypatch) -> None:
        # Empty channel / None app guards
        empty_chan = SlackSpyDriver(infra_channel="", with_app=True)
        await empty_chan.channel.post_infra_alert("alert")
        assert empty_chan.posted == []

        no_app = SlackSpyDriver(infra_channel="C_INFRA", with_app=False)
        await no_app.channel.post_infra_alert("alert")
        assert no_app.posted == []

        empty_text = SlackSpyDriver(infra_channel="C_INFRA", with_app=True)
        await empty_text.channel.post_infra_alert("")
        assert empty_text.posted == []

        # Escapes & < > once BEFORE truncating <= 3900
        spy = SlackSpyDriver(infra_channel="C_INFRA", with_app=True)
        long_msg = "PG outage: A & B <tag> > ok " + ("z" * 4000)
        await spy.channel.post_infra_alert(long_msg)
        assert len(spy.posted) == 1
        body = spy.posted[0]["text"]
        assert spy.posted[0]["channel"] == "C_INFRA"
        assert len(body) <= 3900
        assert "&amp;" in body and "&lt;tag&gt;" in body and "&gt;" in body
        assert "&amp;amp;" not in body

        # Boundary & at offset 3898 truncates cleanly without splitting &amp;
        boundary_spy = SlackSpyDriver(infra_channel="C_INFRA", with_app=True)
        await boundary_spy.channel.post_infra_alert(("a" * 3898) + "&" + ("b" * 20))
        assert len(boundary_spy.posted) == 1
        assert boundary_spy.posted[0]["text"] == "a" * 3898

        # Timeout via _SLACK_API_TIMEOUT + SlackApiError are non-fatal
        monkeypatch.setattr(spy.slack_mod, "_SLACK_API_TIMEOUT", 0.02)

        async def _hang(**_kw: Any) -> dict[str, Any]:
            await asyncio.sleep(1.0)
            return {"ok": True}

        spy.channel._app.client.chat_postMessage = AsyncMock(side_effect=_hang)
        await spy.channel.post_infra_alert("timeout test")

        spy.channel._app.client.chat_postMessage = AsyncMock(
            side_effect=SlackApiError("err", response={"error": "channel_not_found"})
        )
        await spy.channel.post_infra_alert("api error test")

    async def test_brain_and_main_wire_flow_collector_and_infra_notify(self) -> None:
        deps = sut("src.dependencies")
        brain_mod = sut("src.agents.brain")
        brain_src = (REPO_ROOT / "src" / "agents" / "brain.py").read_text(encoding="utf-8")
        main_src = (REPO_ROOT / "src" / "main.py").read_text(encoding="utf-8")

        # AST / source wiring contracts in brain.py and main.py
        brain_tree = ast.parse(brain_src, filename="src/agents/brain.py")
        fc_calls = [
            node for node in ast.walk(brain_tree)
            if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("FlowCollector")
        ]
        assert fc_calls, "Brain.start_event_loop must construct FlowCollector"
        fc_kw = {kw.arg: ast.unparse(kw.value) for kw in fc_calls[0].keywords if kw.arg}
        assert "infra_notify" in fc_kw and "get_infra_notify" in fc_kw["infra_notify"]
        assert "worker_external" in fc_kw and "archivist_worker_external" in fc_kw["worker_external"]
        assert "set_flow_collector" in brain_src

        assert "set_infra_notify(slack.post_infra_alert)" in main_src
        assert "set_infra_notify(None)" in main_src

        # Behavioral: Brain.stop_event_loop clears FlowCollector global and restores prior global
        orig_fc = deps.get_flow_collector()
        orig_cb = deps.get_infra_notify()
        dummy = SimpleNamespace(stop=AsyncMock())
        try:
            deps.set_flow_collector(dummy)
            b = brain_mod.Brain.__new__(brain_mod.Brain)
            b._running = True
            b._flow_collector = dummy
            b._state_watcher = None
            b._scheduler = None
            await b.stop_event_loop()
            assert deps.get_flow_collector() is None
            dummy.stop.assert_awaited_once()

            # Behavioral: Brain.start_event_loop aborts cleanly if _running flips False mid-startup
            b2 = brain_mod.Brain.__new__(brain_mod.Brain)
            b2._running = False
            b2._flow_collector = None
            b2._state_watcher = None
            b2._scheduler = None
            b2._cleanup_stale_events = AsyncMock()
            b2._sweep_waiting_approval_zombies = AsyncMock()

            async def _flip_stopped() -> None:
                b2._running = False

            b2._recover_hold_watch_orphans = _flip_stopped
            await b2.start_event_loop()
            assert b2._flow_collector is None
            assert deps.get_flow_collector() is None
        finally:
            deps.set_flow_collector(orig_fc)
            deps.set_infra_notify(orig_cb)

    def test_health_archive_endpoint_is_zero_io_sanitized_and_exposes_5_gauges(self) -> None:
        deps = sut("src.dependencies")
        main_mod = sut("src.main")
        clock = Clock()
        pool = FakePoolStatus(breaker_state="open", last_error="postgresql://user:secret@pg/darwin_events")
        ws = _worker_status_dict(
            clock,
            breaker_state="open",
            last_error="postgresql://worker:secret@pg/darwin_events",
            schema_wedged=True,
        )
        ws["unexpected_secret"] = "do-not-leak"
        collector = SimpleNamespace(
            redis_health=_health_snapshot(
                clock,
                worker_status=ws,
                archive_queue=12,
                archive_inflight=2,
                archive_pending=15,
                archive_dead=3,
                archive_deep_retry=1,
                collected_at=clock(),
            )
        )
        orig_pool = deps.get_archive_pool()
        orig_fc = deps.get_flow_collector()
        try:
            deps.set_archive_pool(pool)
            deps.set_flow_collector(collector)
            resp = TestClient(main_mod.app).get("/health/archive")
            assert resp.status_code == 200
            data = resp.json()
            assert data["breaker_state"] == "open"
            assert data["last_error"] == "Error"
            assert data["collected_at"] == pytest.approx(clock())
            assert "secret" not in json.dumps(data)
            assert set(data["gauges"].keys()) == GAUGE_KEYS
            assert data["gauges"] == {
                "archive_queue": 12,
                "archive_inflight": 2,
                "archive_pending": 15,
                "archive_dead": 3,
                "archive_deep_retry": 1,
            }
            assert data["worker"] is not None
            assert "unexpected_secret" not in data["worker"]
            assert data["worker"]["last_error"] == "Error"
            assert data["worker"]["schema_wedged"] is True

            # None fallbacks: pool=None, collector=None -> collected_at=None, worker=None
            deps.set_archive_pool(None)
            deps.set_flow_collector(None)
            resp_none = TestClient(main_mod.app).get("/health/archive")
            assert resp_none.status_code == 200
            data_none = resp_none.json()
            assert data_none["breaker_state"] == "disabled"
            assert data_none["last_error"] is None
            assert data_none["collected_at"] is None
            assert data_none["worker"] is None
            assert data_none["gauges"] == {k: 0 for k in GAUGE_KEYS}

            # worker_status=None fallback with collector present
            deps.set_flow_collector(SimpleNamespace(redis_health=_health_snapshot(clock, include_worker=False)))
            resp_no_ws = TestClient(main_mod.app).get("/health/archive")
            assert resp_no_ws.status_code == 200
            assert resp_no_ws.json()["worker"] is None
        finally:
            deps.set_archive_pool(orig_pool)
            deps.set_flow_collector(orig_fc)
