# BlackBoard/tests/test_flow_collector.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD specification for FlowCollector telemetry, TPM quota stats, and downsampling.
# 2. [Constraint]: Tests exercise protocol drivers and Domain DSL without direct Redis/network side effects.
"""
4-Layer Farley ATDD Executable Acceptance Specification
Scenario T-8: Tampering Strike Telemetry & ATDD Cycle Time Downsampling

Layer 1: Domain Scenarios (Given/When/Then)
Layer 2: Domain DSL operations
Layer 3: Protocol Drivers (FastAPI HTTP Client & Blackboard State Aggregator)
Layer 4: System Under Test (events.py route, blackboard.py downsampler, models.py)
"""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from src.models import FlowSnapshot


# Layer 3: Protocol Drivers
class FlowCollectorProtocolDriver:
    """Adapts HTTP calls to /events/{id}/tamper and downsampling state."""

    def __init__(self, app, mock_bb, mock_redis):
        self.app = app
        self.mock_bb = mock_bb
        self.mock_redis = mock_redis

    async def post_tamper(self, event_id: str) -> tuple[int, dict]:
        from src import dependencies
        self.app.dependency_overrides[dependencies.get_blackboard] = lambda: self.mock_bb
        self.app.dependency_overrides[dependencies.get_redis] = lambda: self.mock_redis
        try:
            transport = ASGITransport(app=self.app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.post(f"/events/{event_id}/tamper")
                return resp.status_code, resp.json() if resp.is_success else {}
        finally:
            self.app.dependency_overrides.clear()

    def downsample_snapshots(
        self, snapshots: list[FlowSnapshot], bucket_seconds: int = 300
    ) -> list[FlowSnapshot]:
        from src.state.blackboard import BlackboardState
        bb = BlackboardState.__new__(BlackboardState)
        return bb._downsample_snapshots(snapshots, bucket_seconds=bucket_seconds)


# Layer 2: Domain DSL
class FlowCollectorDSL:
    """Domain DSL for verifying tampering strikes and ATDD cycle telemetry."""

    def __init__(self, driver: FlowCollectorProtocolDriver):
        self.driver = driver
        self.last_status_code: int | None = None
        self.last_response: dict | None = None
        self.downsampled_results: list[FlowSnapshot] = []

    def given_active_event(self, event_id: str):
        mock_event = MagicMock()
        mock_event.id = event_id
        self.driver.mock_bb.get_event = AsyncMock(return_value=mock_event)

    def given_redis_strike_increment(self, new_count: int):
        self.driver.mock_redis.incr = AsyncMock(return_value=new_count)

    def given_snapshots(self, snapshots: list[FlowSnapshot]):
        self.snapshots_input = snapshots

    async def when_tamper_reported(self, event_id: str):
        code, body = await self.driver.post_tamper(event_id)
        self.last_status_code = code
        self.last_response = body

    def when_downsampler_invoked(self, bucket_seconds: int = 300):
        self.downsampled_results = self.driver.downsample_snapshots(
            self.snapshots_input, bucket_seconds=bucket_seconds
        )

    def then_tamper_response_recorded(self, expected_strikes: int):
        assert self.last_status_code == 200, f"Expected 200, got {self.last_status_code}"
        assert self.last_response.get("ok") is True
        assert self.last_response.get("strikes") == expected_strikes

    def then_redis_key_incremented(self, expected_key: str = "darwin:flow:tampering_strikes"):
        self.driver.mock_redis.incr.assert_any_await(expected_key)

    def then_redis_event_scoped_key_incremented_last(self, event_id: str):
        # The returned strike count comes from the event-scoped key, so it must be the last incr.
        self.driver.mock_redis.incr.assert_awaited_with(f"darwin:flow:tampering_strikes:{event_id}")

    def then_downsampled_strikes_is(self, expected_strikes: int):
        assert len(self.downsampled_results) == 1, f"Expected 1 bucket, got {len(self.downsampled_results)}"
        actual = getattr(self.downsampled_results[0], "tampering_strikes", None)
        assert actual == expected_strikes, f"Expected tampering_strikes={expected_strikes}, got {actual}"

    def then_downsampled_cycle_sec_is(self, expected_sec: float):
        assert len(self.downsampled_results) == 1, f"Expected 1 bucket, got {len(self.downsampled_results)}"
        actual = getattr(self.downsampled_results[0], "atdd_cycle_sec", None)
        assert actual == pytest.approx(expected_sec, rel=1e-3), (
            f"Expected atdd_cycle_sec={expected_sec}, got {actual}"
        )


# Layer 1: Domain Scenarios (Scenario T-8)
class TestFlowCollectorScenarioT8:
    """Scenario T-8: Farley ATDD closed-loop telemetry & downsampling invariants."""

    @pytest.mark.asyncio
    async def test_t8_tamper_endpoint_increments_strike_counter(self):
        """
        Scenario: Sidecar proxy reports tampering denial to FastAPI backend.
        Given an active event 'evt-strike-01'
        When POST /events/evt-strike-01/tamper is invoked
        Then status 200 returned with strike count, and Redis counter incremented.
        """
        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src.main import app

            mock_bb = AsyncMock()
            mock_redis = AsyncMock()
            driver = FlowCollectorProtocolDriver(app, mock_bb, mock_redis)
            dsl = FlowCollectorDSL(driver)

            dsl.given_active_event("evt-strike-01")
            dsl.given_redis_strike_increment(new_count=3)

            await dsl.when_tamper_reported("evt-strike-01")

            dsl.then_tamper_response_recorded(expected_strikes=3)
            dsl.then_redis_key_incremented("darwin:flow:tampering_strikes")
            dsl.then_redis_event_scoped_key_incremented_last("evt-strike-01")

    def test_t8_downsample_snapshots_preserves_monotonic_strikes_with_max(self):
        """
        Scenario: 5-minute bucket aggregation preserves cumulative strike counter.
        Given a bucket of snapshots with tampering_strikes = [1, 5, 2]
        When _downsample_snapshots aggregates the bucket
        Then tampering_strikes equals 5 (monotonic max invariant).
        """
        driver = FlowCollectorProtocolDriver(None, None, None)
        dsl = FlowCollectorDSL(driver)

        # Build 3 snapshots within the same 300s bucket (t=300 to t=599)
        s1 = FlowSnapshot(timestamp=310.0)
        s2 = FlowSnapshot(timestamp=320.0)
        s3 = FlowSnapshot(timestamp=330.0)

        # Set tampering_strikes on snapshots (testing attribute downsampling)
        object.__setattr__(s1, "tampering_strikes", 1)
        object.__setattr__(s2, "tampering_strikes", 5)
        object.__setattr__(s3, "tampering_strikes", 2)

        dsl.given_snapshots([s1, s2, s3])
        dsl.when_downsampler_invoked(bucket_seconds=300)

        dsl.then_downsampled_strikes_is(5)

    def test_t8_downsample_snapshots_averages_atdd_cycle_sec(self):
        """
        Scenario: 5-minute bucket aggregation computes arithmetic average of cycle time.
        Given snapshots with atdd_cycle_sec = [40.0, 80.0, None]
        When _downsample_snapshots aggregates the bucket
        Then atdd_cycle_sec equals 60.0.
        """
        driver = FlowCollectorProtocolDriver(None, None, None)
        dsl = FlowCollectorDSL(driver)

        s1 = FlowSnapshot(timestamp=610.0)
        s2 = FlowSnapshot(timestamp=620.0)
        s3 = FlowSnapshot(timestamp=630.0)

        object.__setattr__(s1, "atdd_cycle_sec", 40.0)
        object.__setattr__(s2, "atdd_cycle_sec", 80.0)
        object.__setattr__(s3, "atdd_cycle_sec", None)

        dsl.given_snapshots([s1, s2, s3])
        dsl.when_downsampler_invoked(bucket_seconds=300)

        dsl.then_downsampled_cycle_sec_is(60.0)

    def test_t8_flow_snapshot_schema_contains_tampering_and_cycle_fields(self):
        """
        Scenario: FlowSnapshot Pydantic schema contains required Farley telemetry fields.
        """
        fields = FlowSnapshot.model_fields
        assert "tampering_strikes" in fields, "FlowSnapshot missing tampering_strikes field"
        assert "atdd_cycle_sec" in fields, "FlowSnapshot missing atdd_cycle_sec field"
        assert "quota_shed_tier1_total" in fields, "FlowSnapshot missing quota_shed_tier1_total"
        assert "quota_shed_tier2_total" in fields, "FlowSnapshot missing quota_shed_tier2_total"

    @pytest.mark.asyncio
    async def test_flow_collector_build_snapshot_quota_shedding_telemetry(self):
        """Scenario: FlowCollector._build_snapshot reads quota shedding telemetry from Redis.
        Given Redis keys darwin:flow:quota_shed_tier1_total=7 and quota_shed_tier2_total=3,
        When _build_snapshot() is called,
        Then the snapshot populates quota_shed_tier1_total=7 and quota_shed_tier2_total=3.
        When Redis raises an error, values default to 0 without failing snapshot generation.
        """
        from src.observers.flow_collector import FlowCollector

        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_redis = AsyncMock()
        mock_bb.redis = mock_redis

        collector = FlowCollector(
            scheduler=mock_scheduler,
            blackboard=mock_bb,
        )

        async def mock_redis_get(key):
            if key == "darwin:flow:quota_shed_tier1_total":
                return "7"
            if key == "darwin:flow:quota_shed_tier2_total":
                return "3"
            return None

        mock_redis.get = AsyncMock(side_effect=mock_redis_get)
        mock_redis.mget = AsyncMock(return_value=["7", "3"])

        snapshot = await collector._build_snapshot()
        assert snapshot.quota_shed_tier1_total == 7
        assert snapshot.quota_shed_tier2_total == 3

        # Failure resiliency: Redis connection error falls back to 0
        mock_redis.get = AsyncMock(side_effect=ConnectionError("Redis down"))
        mock_redis.mget = AsyncMock(side_effect=ConnectionError("Redis down"))

        snapshot_err = await collector._build_snapshot()
        assert snapshot_err.quota_shed_tier1_total == 0
        assert snapshot_err.quota_shed_tier2_total == 0

    @pytest.mark.asyncio
    async def test_flow_collector_quota_tracker_metrics_and_reset_guard(self):
        """Scenario: FlowCollector populates TPM usage, limit, utilization, and interval throttle delta."""
        from src.observers.flow_collector import FlowCollector

        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.redis = None

        # Cold-start: callable returning None before first Gemini call -> all zeros
        cold_collector = FlowCollector(
            scheduler=mock_scheduler,
            blackboard=mock_bb,
            quota_tracker=lambda: None,
        )
        s0 = await cold_collector._build_snapshot()
        assert (s0.tpm_used, s0.tpm_limit, s0.tpm_utilization_pct, s0.quota_throttle_delta) == (0, 0, 0.0, 0)

        tracker = MagicMock()
        tracker.get_stats.side_effect = [
            {"tokens_used_60s": 1_200_000, "tpm_limit": 3_000_000, "utilization_pct": 40.0, "throttle_events": 2},
            {"tokens_used_60s": 1_800_000, "tpm_limit": 3_000_000, "utilization_pct": 60.0, "throttle_events": 5},
            {"tokens_used_60s": 300_000, "tpm_limit": 3_000_000, "utilization_pct": 10.0, "throttle_events": 1},
            RuntimeError("stats broken"),
            {"tokens_used_60s": 900_000, "tpm_limit": 3_000_000, "utilization_pct": 30.0, "throttle_events": 4},
        ]
        collector = FlowCollector(
            scheduler=mock_scheduler,
            blackboard=mock_bb,
            quota_tracker=lambda: tracker,
        )

        s1 = await collector._build_snapshot()
        assert (s1.tpm_used, s1.tpm_limit, s1.tpm_utilization_pct, s1.quota_throttle_delta) == (1_200_000, 3_000_000, 40.0, 2)

        s2 = await collector._build_snapshot()
        assert (s2.tpm_used, s2.tpm_limit, s2.tpm_utilization_pct, s2.quota_throttle_delta) == (1_800_000, 3_000_000, 60.0, 3)

        # Counter reset (new tracker / restart): must not emit negative throttle delta
        s3 = await collector._build_snapshot()
        assert s3.quota_throttle_delta == 1

        # Exception resilience
        s4 = await collector._build_snapshot()
        assert (s4.tpm_used, s4.tpm_limit, s4.tpm_utilization_pct, s4.quota_throttle_delta) == (0, 0, 0.0, 0)

        # Direct instance DI (non-callable QuotaTracker)
        direct_collector = FlowCollector(
            scheduler=mock_scheduler,
            blackboard=mock_bb,
            quota_tracker=tracker,
        )
        s5 = await direct_collector._build_snapshot()
        assert (s5.tpm_used, s5.tpm_limit, s5.tpm_utilization_pct, s5.quota_throttle_delta) == (900_000, 3_000_000, 30.0, 4)

    def test_default_tpm_limit_matches_helm_values(self, monkeypatch):
        """Scenario: Helm gcp.tpmLimit and llm.create_adapter default agree on 3,500,000 TPM."""
        from pathlib import Path
        import yaml
        import src.agents.llm as llm_pkg

        repo_root = Path(__file__).resolve().parent.parent
        values = yaml.safe_load((repo_root / "helm" / "values.yaml").read_text())
        assert str(values["gcp"]["tpmLimit"]) == str(llm_pkg.DEFAULT_TPM_LIMIT) == "3500000"

        try:
            for bad_env in (None, "", "-5", "bad"):
                if bad_env is None:
                    monkeypatch.delenv("LLM_TPM_LIMIT", raising=False)
                else:
                    monkeypatch.setenv("LLM_TPM_LIMIT", bad_env)
                monkeypatch.setattr(llm_pkg, "_quota_tracker", None)
                llm_pkg.reset_quota_registry()
                with patch("src.agents.llm.gemini_client.GeminiAdapter") as mock_adapter_cls:
                    llm_pkg.create_adapter("gemini", "proj", "global", "gemini-4-carbon")
                assert mock_adapter_cls.call_args.kwargs["quota_tracker"].get_stats()["tpm_limit"] == 3_500_000
        finally:
            llm_pkg.reset_quota_registry()


# 4-Layer ATDD Specification: VMER-2450 Step 2 (Scenario T-4)
# Per-Caller Cache Hit-Rate Telemetry (FlowCollector + GET /flow)


class SpyTokenMeter:
    """Layer 3 Spy wrapper over TokenMeter verifying single atomic snapshot_with_callers() drain."""

    def __init__(self) -> None:
        from src.agents.llm.token_meter import TokenMeter

        self._inner = TokenMeter()
        self.snapshot_calls = 0
        self.snapshot_with_callers_calls = 0

    def record(self, caller: str, model: str, usage: Any, event_id: str | None = None) -> None:
        self._inner.record(caller, model, usage, event_id)

    def snapshot(self) -> dict[str, int]:
        self.snapshot_calls += 1
        return self._inner.snapshot()

    def snapshot_with_callers(self) -> tuple[dict[str, int], dict[str, dict[str, int]]]:
        self.snapshot_with_callers_calls += 1
        return self._inner.snapshot_with_callers()

    def get_platform_totals(self) -> dict[str, int]:
        return self._inner.get_platform_totals()


class CacheTelemetryProtocolDriver:
    """Layer 3 Protocol Driver adapting FlowCollector._build_snapshot() and GET /flow."""

    def __init__(self) -> None:
        self.meter = SpyTokenMeter()

    def record_tokens(self, caller: str, *, input_tokens: int, cached_tokens: int) -> None:
        from src.agents.llm.types import TokenUsage

        self.meter.record(
            caller,
            "gemini-4-neon",
            TokenUsage(
                input_tokens=input_tokens,
                cached_tokens=cached_tokens,
                total_tokens=input_tokens,
            ),
        )

    async def build_flow_snapshot(self) -> FlowSnapshot:
        from src.observers.flow_collector import FlowCollector

        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(
            return_value={"queue_depth": 0, "active_events": 0, "waiting_approval_events": 0}
        )
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.redis = None

        collector = FlowCollector(
            scheduler=mock_scheduler,
            blackboard=mock_bb,
            token_meter=self.meter,  # type: ignore[arg-type]
        )
        return await collector._build_snapshot()

    async def get_flow_endpoint(self, latest_snapshot: FlowSnapshot | None) -> tuple[int, dict[str, Any]]:
        from src.main import app

        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(
            return_value={"queue_depth": 0, "active_events": 0, "waiting_approval_events": 0}
        )
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.get_active_events_metadata = AsyncMock(return_value={})
        mock_bb.get_latest_flow_snapshot = AsyncMock(return_value=latest_snapshot)

        with (
            patch("src.dependencies._blackboard", mock_bb),
            patch("src.dependencies.get_brain", AsyncMock(return_value=None)),
            patch("src.dependencies.get_registry_and_bridge", return_value=(None, None)),
        ):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.get("/flow")
                return resp.status_code, resp.json()


class CacheTelemetryDSL:
    """Layer 2 Domain DSL for FlowCollector atomic drain and /flow cache hit-rate assertions."""

    def __init__(self, driver: CacheTelemetryProtocolDriver) -> None:
        self.driver = driver
        self.snapshot: FlowSnapshot | None = None
        self.flow_status: int | None = None
        self.flow_body: dict[str, Any] = {}

    def given_caller_tokens(self, caller: str, *, input_tokens: int, cached_tokens: int) -> None:
        self.driver.record_tokens(caller, input_tokens=input_tokens, cached_tokens=cached_tokens)

    async def when_snapshot_collected(self) -> FlowSnapshot:
        self.snapshot = await self.driver.build_flow_snapshot()
        return self.snapshot

    async def when_flow_endpoint_queried(
        self, latest_snapshot: FlowSnapshot | None = None, *, use_collected: bool = True
    ) -> dict[str, Any]:
        target = self.snapshot if use_collected else latest_snapshot
        self.flow_status, self.flow_body = await self.driver.get_flow_endpoint(target)
        return self.flow_body

    def then_single_atomic_drain_was_used(self) -> None:
        assert self.driver.meter.snapshot_calls == 0, (
            f"FlowCollector must NOT co-call snapshot() (called {self.driver.meter.snapshot_calls}x)"
        )
        assert self.driver.meter.snapshot_with_callers_calls == 1, (
            f"FlowCollector must call snapshot_with_callers() exactly once "
            f"(called {self.driver.meter.snapshot_with_callers_calls}x)"
        )

    def then_snapshot_deltas_are(
        self,
        *,
        token_input_delta: int,
        token_cached_delta: int,
        brain_token_input_delta: int,
        brain_token_cached_delta: int,
    ) -> None:
        assert self.snapshot is not None
        assert "brain_token_input_delta" in FlowSnapshot.model_fields
        assert "brain_token_cached_delta" in FlowSnapshot.model_fields
        assert self.snapshot.token_input_delta == token_input_delta
        assert self.snapshot.token_cached_delta == token_cached_delta
        assert self.snapshot.brain_token_input_delta == brain_token_input_delta
        assert self.snapshot.brain_token_cached_delta == brain_token_cached_delta

    def then_flow_cache_metrics_are(
        self,
        *,
        token_input_60s: int,
        token_cached_60s: int,
        cache_hit_rate_pct: float,
        brain_cache_hit_rate_pct: float,
    ) -> None:
        assert self.flow_status == 200, f"Expected HTTP 200, got {self.flow_status}"
        for key in ("token_input_60s", "token_cached_60s", "cache_hit_rate_pct", "brain_cache_hit_rate_pct"):
            assert key in self.flow_body, f"GET /flow missing required field {key!r}"
        assert self.flow_body["token_input_60s"] == token_input_60s
        assert self.flow_body["token_cached_60s"] == token_cached_60s
        assert self.flow_body["cache_hit_rate_pct"] == pytest.approx(cache_hit_rate_pct)
        assert self.flow_body["brain_cache_hit_rate_pct"] == pytest.approx(brain_cache_hit_rate_pct)


class TestFlowCollectorCacheTelemetryT4:
    """Layer 1 Domain Scenarios: Scenario T-4 FlowCollector + GET /flow cache hit rates."""

    @pytest.mark.asyncio
    async def test_t4_single_atomic_drain_populates_brain_deltas_and_flow_hit_rates(self):
        """
        Scenario T-4a:
        Given "brain" recorded 900/1000 cached/input tokens and "aligner" recorded 0/500
        When FlowCollector._build_snapshot() runs and GET /flow serves that snapshot
        Then snapshot_with_callers() is called exactly once (never co-calling snapshot()),
        FlowSnapshot records brain_token_input_delta=1000 & brain_token_cached_delta=900,
        and GET /flow returns cache_hit_rate_pct=60.0 and brain_cache_hit_rate_pct=90.0.
        """
        dsl = CacheTelemetryDSL(CacheTelemetryProtocolDriver())
        dsl.given_caller_tokens("brain", input_tokens=1000, cached_tokens=900)
        dsl.given_caller_tokens("aligner", input_tokens=500, cached_tokens=0)

        await dsl.when_snapshot_collected()
        dsl.then_single_atomic_drain_was_used()
        dsl.then_snapshot_deltas_are(
            token_input_delta=1500,
            token_cached_delta=900,
            brain_token_input_delta=1000,
            brain_token_cached_delta=900,
        )

        await dsl.when_flow_endpoint_queried()
        dsl.then_flow_cache_metrics_are(
            token_input_60s=1500,
            token_cached_60s=900,
            cache_hit_rate_pct=60.0,
            brain_cache_hit_rate_pct=90.0,
        )

    @pytest.mark.asyncio
    async def test_t4_zero_input_deltas_return_zero_hit_rates_safely(self):
        """
        Scenario T-4b:
        Given zero token input delta or non-brain-only input delta
        When FlowCollector._build_snapshot() and GET /flow run
        Then cache_hit_rate_pct and brain_cache_hit_rate_pct return 0.0 safely without division errors.
        """
        # Case 1: Zero total input and zero brain input
        dsl_zero = CacheTelemetryDSL(CacheTelemetryProtocolDriver())
        await dsl_zero.when_snapshot_collected()
        dsl_zero.then_single_atomic_drain_was_used()
        await dsl_zero.when_flow_endpoint_queried()
        dsl_zero.then_flow_cache_metrics_are(
            token_input_60s=0,
            token_cached_60s=0,
            cache_hit_rate_pct=0.0,
            brain_cache_hit_rate_pct=0.0,
        )

        # Case 2: Aligner traffic only (brain_token_input_delta == 0 while token_input_delta > 0)
        dsl_aligner_only = CacheTelemetryDSL(CacheTelemetryProtocolDriver())
        dsl_aligner_only.given_caller_tokens("aligner", input_tokens=500, cached_tokens=0)
        await dsl_aligner_only.when_snapshot_collected()
        await dsl_aligner_only.when_flow_endpoint_queried()
        dsl_aligner_only.then_flow_cache_metrics_are(
            token_input_60s=500,
            token_cached_60s=0,
            cache_hit_rate_pct=0.0,
            brain_cache_hit_rate_pct=0.0,
        )

    @pytest.mark.asyncio
    async def test_t4_flow_endpoint_missing_snapshot_returns_zero_cache_rates(self):
        """
        Scenario T-4c:
        Given no FlowSnapshot has been persisted yet (latest_snapshot=None)
        When GET /flow is invoked directly
        Then HTTP 200 returns zeroed token_input_60s, token_cached_60s, and 0.0 hit rates.
        """
        dsl_none = CacheTelemetryDSL(CacheTelemetryProtocolDriver())
        await dsl_none.when_flow_endpoint_queried(latest_snapshot=None, use_collected=False)
        dsl_none.then_flow_cache_metrics_are(
            token_input_60s=0,
            token_cached_60s=0,
            cache_hit_rate_pct=0.0,
            brain_cache_hit_rate_pct=0.0,
        )
# Slice 2C ATDD (Step 9 / T-15): Headhunter Per-Platform & Breaker Telemetry


class HeadhunterTelemetryProtocolDriver:
    """Layer 3 Protocol Driver for Headhunter properties, FlowCollector, GET /flow, and downsampler."""

    async def get_flow_metrics(self, mock_bb: AsyncMock, mock_brain: MagicMock) -> tuple[int, dict]:
        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            orig_bb = dependencies._blackboard
            orig_brain = dependencies._brain
            dependencies._blackboard = mock_bb
            dependencies._brain = mock_brain
            try:
                transport = ASGITransport(app=app)
                async with AsyncClient(transport=transport, base_url="http://test") as client:
                    resp = await client.get("/flow")
                    return resp.status_code, resp.json() if resp.is_success else {}
            finally:
                dependencies._blackboard = orig_bb
                dependencies._brain = orig_brain


class TestFlowCollectorHeadhunterParityT15:
    """Layer 1-4 ATDD scenarios for T-15 (per-platform pending & breaker telemetry)."""

    def test_t15a_headhunter_public_telemetry_properties_and_sum_invariant(self):
        """Given Headhunter with GitLab/GitHub pending, queued, issue, and feedback sub-counters
        When public telemetry properties are read
        Then gitlab_pending_count, github_pending_count, gitlab_breaker_state, github_breaker_state
        are exposed and pending_count == gitlab_pending_count + github_pending_count."""
        from src.agents.headhunter import Headhunter

        mock_bb = MagicMock()
        hh = Headhunter(mock_bb, gitlab_enabled=False)
        hh._gitlab_pending = 2
        hh._gitlab_queued = 3
        hh._github_pending = 4
        hh._github_issue_pending = 1
        hh._github_queued = 5
        hh._github_issue_queued = 2
        hh._github_feedback_pending = 6
        hh._breakers["gitlab"].state = "open"
        hh._breakers["github"].state = "half_open"

        assert hh.gitlab_pending_count == 5
        assert hh.github_pending_count == 18
        assert hh.pending_count == hh.gitlab_pending_count + hh.github_pending_count
        assert hh.gitlab_breaker_state == "open"
        assert hh.github_breaker_state == "half_open"

    @pytest.mark.asyncio
    async def test_t15b_flow_collector_and_get_flow_populate_per_platform_and_breaker_fields(self):
        """Given Headhunter exposing per-platform pending counts and breaker states
        When FlowCollector._build_snapshot() and GET /flow execute
        Then FlowSnapshot and FlowMetricsResponse both populate all 4 Headhunter telemetry fields."""
        from src.agents.headhunter import Headhunter
        from src.observers.flow_collector import FlowCollector

        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(
            return_value={"queue_depth": 1, "active_events": 2, "waiting_approval_events": 0}
        )
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.get_latest_flow_snapshot = AsyncMock(return_value=None)
        mock_bb.redis = None

        hh = Headhunter(mock_bb, gitlab_enabled=False)
        hh._gitlab_pending = 3
        hh._gitlab_queued = 1
        hh._github_pending = 2
        hh._github_queued = 4
        hh._breakers["gitlab"].state = "half_open"
        hh._breakers["github"].state = "open"

        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        collector = FlowCollector(scheduler=mock_scheduler, blackboard=mock_bb, headhunter=hh)
        snap = await collector._build_snapshot()
        assert snap.headhunter_pending == 10
        assert snap.headhunter_gitlab_pending == 4
        assert snap.headhunter_github_pending == 6
        assert snap.headhunter_gitlab_breaker == "half_open"
        assert snap.headhunter_github_breaker == "open"

        mock_brain = MagicMock()
        mock_brain.agents = {"_headhunter": hh}
        mock_brain.get_staleness_guard_metrics = MagicMock(return_value=[])
        mock_brain.get_active_subscription_count = MagicMock(return_value=0)
        mock_brain.count_global_wip = AsyncMock(return_value=2)

        driver = HeadhunterTelemetryProtocolDriver()
        code, body = await driver.get_flow_metrics(mock_bb, mock_brain)
        assert code == 200
        assert body["headhunter_pending"] == 10
        assert body["headhunter_gitlab_pending"] == 4
        assert body["headhunter_github_pending"] == 6
        assert body["headhunter_gitlab_breaker"] == "half_open"
        assert body["headhunter_github_breaker"] == "open"

    def test_t15c_legacy_flow_snapshot_deserialization_and_downsampler_worst_case_breaker(self):
        """Given legacy pre-deploy Redis FlowSnapshot JSON missing new fields and snapshots with
        mixed breaker states across a 300s bucket
        When deserialized and aggregated via _downsample_snapshots()
        Then legacy payloads default safely, pending gauges average via round(sum/n),
        and breaker strings preserve worst-case open > half_open > closed."""
        from types import SimpleNamespace
        from src.state.blackboard import BlackboardState

        legacy = FlowSnapshot.model_validate({"timestamp": 310.0, "headhunter_pending": 5})
        assert legacy.headhunter_gitlab_pending == 0
        assert legacy.headhunter_github_pending == 0
        assert legacy.headhunter_gitlab_breaker == "closed"
        assert legacy.headhunter_github_breaker == "closed"

        # Legacy object missing attributes altogether (simulates getattr fallback requirement)
        legacy_obj = SimpleNamespace(
            timestamp=305.0,
            queue_depth=0,
            active_events=0,
            deferred_events=0,
            waiting_approval_events=0,
            headhunter_pending=2,
            aligner_pending=0,
            jenkins_pending=0,
            jenkins_breaker_open=False,
            jenkins_view_unhealthy=False,
            wip_used=0,
            wip_cap=20,
            wip_utilization_pct=0.0,
            wip_available=20,
            busy_agents=0,
            idle_agents=0,
            active_subscriptions=0,
            avg_event_age_sec=0.0,
            avg_reconcile_ms=0.0,
            avg_spawn_latency_sec=0.0,
            dispatch_success_rate_pct=100.0,
            tpm_used=0,
            tpm_limit=0,
            tpm_utilization_pct=0.0,
            reconcile_count_delta=0,
            error_count_delta=0,
            quota_throttle_delta=0,
            token_input_delta=0,
            token_output_delta=0,
            token_thinking_delta=0,
            token_cached_delta=0,
            token_tool_use_delta=0,
            token_total_delta=0,
            token_calls_delta=0,
            dispatch_total=0,
            dispatch_infra_fails=0,
            dispatch_circuit_breaks=0,
            token_total_cumulative=0,
        )
        s1 = FlowSnapshot(
            timestamp=310.0,
            headhunter_pending=3,
            headhunter_gitlab_pending=2,
            headhunter_github_pending=1,
            headhunter_gitlab_breaker="closed",
            headhunter_github_breaker="half_open",
        )
        s2 = FlowSnapshot(
            timestamp=320.0,
            headhunter_pending=7,
            headhunter_gitlab_pending=4,
            headhunter_github_pending=5,
            headhunter_gitlab_breaker="half_open",
            headhunter_github_breaker="open",
        )

        bb = BlackboardState.__new__(BlackboardState)
        buckets = bb._downsample_snapshots([legacy_obj, s1, s2], bucket_seconds=300)
        assert len(buckets) == 1
        agg = buckets[0]
        assert agg.headhunter_gitlab_pending == round((0 + 2 + 4) / 3)
        assert agg.headhunter_github_pending == round((0 + 1 + 5) / 3)
        assert agg.headhunter_gitlab_breaker == "half_open"
        assert agg.headhunter_github_breaker == "open"


class TestFlowCollectorVmer2505T18T22:
    """VMER-2505 T-18, T-19 & T-22: 2-RTT metadata WIP/session separation, multi-pool DI, and downsampling."""

    @pytest.mark.asyncio
    async def test_t18_build_snapshot_uses_metadata_pipeline_zero_get_event(self):
        """
        Scenario T-18:
        Given 2 active automated events, 3 active chat/slack/jarvis events, and 1 parked wait_for_user automated event
        When FlowCollector._build_snapshot() runs
        Then zero get_event() calls occur, wip_used == 2, and active_user_sessions == 3.
        """
        from src.observers.flow_collector import FlowCollector
        from src.state.wip_meta import ActiveEventMeta

        meta = {
            "evt-auto-1": ActiveEventMeta(status="active", source="aligner", is_waiting_user=False, queued_at=100.0),
            "evt-auto-2": ActiveEventMeta(status="deferred", source="headhunter", is_waiting_user=False, queued_at=110.0),
            "evt-parked": ActiveEventMeta(status="active", source="aligner", is_waiting_user=True, queued_at=90.0),
            "evt-chat": ActiveEventMeta(status="active", source="chat", is_waiting_user=False, queued_at=120.0),
            "evt-slack": ActiveEventMeta(status="active", source="slack", is_waiting_user=False, queued_at=130.0),
            "evt-jarvis": ActiveEventMeta(status="active", source="jarvis", is_waiting_user=False, queued_at=140.0),
        }
        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        mock_bb.get_active_events_metadata = AsyncMock(return_value=meta)
        mock_bb.get_event = AsyncMock(side_effect=AssertionError("get_event() fan-out forbidden when metadata is available"))
        mock_bb.redis = None

        collector = FlowCollector(scheduler=mock_scheduler, blackboard=mock_bb)
        snap = await collector._build_snapshot()

        assert mock_bb.get_event.await_count == 0
        assert snap.wip_used == 2
        assert snap.active_user_sessions == 3

    @pytest.mark.asyncio
    async def test_t18b_build_snapshot_with_real_blackboard_fakeredis_metadata_and_corruption_resilience(self):
        """
        Scenario T-18b:
        Given a real BlackboardState(FakeRedis) with valid automated, parked, and interactive events
        plus corrupt JSON, invalid UTF-8 bytes, and malformed field types in EVENT_ACTIVE
        When FlowCollector._build_snapshot() runs
        Then 2-RTT get_active_events_metadata() succeeds with zero get_event() calls,
        corrupt entries are skipped safely, and wip_used & active_user_sessions are exact.
        """
        import json
        import fakeredis.aioredis
        from src.observers.flow_collector import FlowCollector
        from src.state.blackboard import BlackboardState

        redis = fakeredis.aioredis.FakeRedis(decode_responses=False)
        bb = BlackboardState(redis)
        bb.get_event = AsyncMock(side_effect=AssertionError("get_event() must not be called"))

        # Valid automated active + deferred events
        await redis.sadd(bb.EVENT_ACTIVE, b"evt-a1", b"evt-a2", b"evt-park", b"evt-chat", b"evt-slack", b"evt-bad-json", b"evt-bad-utf8", b"evt-bad-fields")
        await redis.set(f"{bb.EVENT_PREFIX}evt-a1", json.dumps({"status": "active", "source": "aligner", "queued_at": 100.0}).encode())
        await redis.set(f"{bb.EVENT_PREFIX}evt-a2", json.dumps({"status": "deferred", "source": "headhunter", "queued_at": 110.0}).encode())
        await redis.set(
            f"{bb.EVENT_PREFIX}evt-park",
            json.dumps({
                "status": "active",
                "source": "aligner",
                "queued_at": 90.0,
                "conversation": [{"waitingFor": "user", "action": "wait"}],
            }).encode(),
        )
        await redis.set(f"{bb.EVENT_PREFIX}evt-chat", json.dumps({"status": "active", "source": "chat", "queued_at": 120.0}).encode())
        await redis.set(f"{bb.EVENT_PREFIX}evt-slack", json.dumps({"status": "active", "source": "slack", "queued_at": 130.0}).encode())
        # Corrupt JSON, invalid UTF-8, and invalid field types
        await redis.set(f"{bb.EVENT_PREFIX}evt-bad-json", b"{not-valid-json")
        await redis.set(f"{bb.EVENT_PREFIX}evt-bad-utf8", b"\xff\xfe\xfd")
        await redis.set(
            f"{bb.EVENT_PREFIX}evt-bad-fields",
            json.dumps({
                "status": 123,
                "source": None,
                "queued_at": True,
                "atdd_cycle_sec": "nan",
                "conversation": "not-a-list",
            }).encode(),
        )

        # Verify 2-RTT get_active_events_metadata() directly first
        meta = await bb.get_active_events_metadata()
        assert "evt-a1" in meta and "evt-a2" in meta and "evt-park" in meta
        assert "evt-bad-json" not in meta and "evt-bad-utf8" not in meta
        assert meta["evt-bad-fields"].status == "active"
        assert meta["evt-bad-fields"].queued_at is None

        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        collector = FlowCollector(scheduler=mock_scheduler, blackboard=bb)
        snap = await collector._build_snapshot()

        assert bb.get_event.await_count == 0
        # evt-a1, evt-a2, plus evt-bad-fields (defaults status="active", source="") count as automated non-parked
        assert snap.wip_used == 3
        assert snap.active_user_sessions == 2

    @pytest.mark.asyncio
    async def test_t19_multi_pool_quota_registry_di_and_runtime_deltas(self, monkeypatch):
        """
        Scenario T-19:
        Given QuotaPoolRegistry (enmaas disabled) and TokenMeter recording vertex_gemini, vertex_claude, and sidecars
        When FlowCollector._build_snapshot() runs
        Then tpm_limit == 5_500_000, peak_pool_utilization_pct reflects bottleneck pool, and runtime deltas separate cleanly.
        """
        from src.agents.llm.quota_registry import QuotaPoolRegistry
        from src.agents.llm.token_meter import TokenMeter
        from src.agents.llm.types import PROVIDER_VERTEX_CLAUDE, PROVIDER_VERTEX_GEMINI, TokenUsage
        from src.observers.flow_collector import FlowCollector

        monkeypatch.setenv("ENMAAS_ENABLED", "false")
        monkeypatch.delenv("LLM_TPM_LIMIT", raising=False)
        monkeypatch.delenv("LLM_TPM_LIMIT_CLAUDE", raising=False)
        monkeypatch.delenv("LLM_TPM_LIMIT_ENMAAS", raising=False)

        registry = QuotaPoolRegistry()
        registry.get(PROVIDER_VERTEX_GEMINI).record_post_hoc(350_000)   # 10%
        registry.get(PROVIDER_VERTEX_CLAUDE).record_post_hoc(1_000_000) # 50% (bottleneck)

        meter = TokenMeter()
        meter.record("brain", "gemini-4-neon", TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150), provider=PROVIDER_VERTEX_GEMINI)
        meter.record("archivist", "claude-sonnet-5", TokenUsage(input_tokens=200, output_tokens=100, total_tokens=300), provider=PROVIDER_VERTEX_CLAUDE)
        meter.record("sidecar:agy", "gemini-4-neon", TokenUsage(input_tokens=400, output_tokens=100, total_tokens=500), provider=PROVIDER_VERTEX_GEMINI)
        meter.record("sidecar:claude", "claude-sonnet-5", TokenUsage(input_tokens=600, output_tokens=200, total_tokens=800), provider=PROVIDER_VERTEX_CLAUDE)

        mock_scheduler = MagicMock()
        mock_scheduler.metrics = {"reconcile_count": 0, "error_count": 0}
        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        mock_bb.get_active_events_metadata = AsyncMock(return_value={})
        mock_bb.redis = None

        collector = FlowCollector(
            scheduler=mock_scheduler,
            blackboard=mock_bb,
            token_meter=meter,
            quota_registry=lambda: registry,
        )
        snap = await collector._build_snapshot()

        assert snap.tpm_limit == 5_500_000
        assert snap.tpm_used == 1_350_000
        assert snap.gemini_tpm_limit == 3_500_000
        assert snap.gemini_tpm_used == 350_000
        assert snap.claude_tpm_limit == 2_000_000
        assert snap.claude_tpm_used == 1_000_000
        assert snap.enmaas_tpm_limit == 0
        assert snap.peak_pool_utilization_pct == pytest.approx(50.0, rel=1e-2)
        assert snap.claude_token_total_delta == 1100  # 300 archivist + 800 sidecar:claude
        assert snap.sidecar_token_total_delta == 1300  # 500 sidecar:agy + 800 sidecar:claude

    def test_t22_downsample_snapshots_new_fields_and_legacy_simplenamespace(self):
        """
        Scenario T-22:
        Given legacy SimpleNamespace missing new VMER-2505 fields + 2 populated FlowSnapshots
        When _downsample_snapshots() runs
        Then active_user_sessions & *_tpm_used average, limits & peak_pool_utilization_pct take max(),
        and claude_token_total_delta & sidecar_token_total_delta sum cleanly.
        """
        from types import SimpleNamespace
        from src.state.blackboard import BlackboardState

        legacy_obj = SimpleNamespace(
            timestamp=305.0, queue_depth=0, active_events=0, deferred_events=0,
            waiting_approval_events=0, headhunter_pending=0, aligner_pending=0, jenkins_pending=0,
            jenkins_breaker_open=False, jenkins_view_unhealthy=False, wip_used=0, wip_cap=20,
            wip_utilization_pct=0.0, wip_available=20, busy_agents=0, idle_agents=0,
            active_subscriptions=0, avg_event_age_sec=0.0, avg_reconcile_ms=0.0,
            avg_spawn_latency_sec=0.0, dispatch_success_rate_pct=100.0,
            tpm_used=0, tpm_limit=0, tpm_utilization_pct=0.0,
            reconcile_count_delta=0, error_count_delta=0, quota_throttle_delta=0,
            token_input_delta=0, token_output_delta=0, token_thinking_delta=0,
            token_cached_delta=0, token_tool_use_delta=0, token_total_delta=0,
            token_calls_delta=0, dispatch_total=0, dispatch_infra_fails=0,
            dispatch_circuit_breaks=0, token_total_cumulative=0,
        )
        s1 = FlowSnapshot(
            timestamp=310.0, active_user_sessions=3, peak_pool_utilization_pct=42.0,
            gemini_tpm_used=300_000, gemini_tpm_limit=3_500_000,
            claude_tpm_used=600_000, claude_tpm_limit=2_000_000,
            enmaas_tpm_used=0, enmaas_tpm_limit=0,
            claude_token_total_delta=500, sidecar_token_total_delta=700,
        )
        s2 = FlowSnapshot(
            timestamp=320.0, active_user_sessions=6, peak_pool_utilization_pct=88.5,
            gemini_tpm_used=900_000, gemini_tpm_limit=3_500_000,
            claude_tpm_used=1_200_000, claude_tpm_limit=2_000_000,
            enmaas_tpm_used=300_000, enmaas_tpm_limit=2_000_000,
            claude_token_total_delta=1000, sidecar_token_total_delta=800,
        )
        bb = BlackboardState.__new__(BlackboardState)
        buckets = bb._downsample_snapshots([legacy_obj, s1, s2], bucket_seconds=300)
        assert len(buckets) == 1
        agg = buckets[0]
        assert agg.active_user_sessions == round((0 + 3 + 6) / 3)
        assert agg.peak_pool_utilization_pct == pytest.approx(88.5)
        assert agg.gemini_tpm_used == round((0 + 300_000 + 900_000) / 3)
        assert agg.gemini_tpm_limit == 3_500_000
        assert agg.claude_tpm_used == round((0 + 600_000 + 1_200_000) / 3)
        assert agg.claude_tpm_limit == 2_000_000
        assert agg.enmaas_tpm_used == round((0 + 0 + 300_000) / 3)
        assert agg.enmaas_tpm_limit == 2_000_000
        assert agg.claude_token_total_delta == 1500
        assert agg.sidecar_token_total_delta == 1500


# =============================================================================
# 4-Layer ATDD Specification: VMER-2548 Phase 1 Step 2 (T-1, T-2, T-3, T-16, T-17)
# Hourly Redis token rollup, bounded retry buffer, standalone archivist_worker flush
# =============================================================================

_EXISTING_FLOW_SNAPSHOT_FIELDS: frozenset[str] = frozenset({
    "active_events", "active_subscriptions", "active_user_sessions", "aligner_pending",
    "atdd_cycle_sec", "avg_event_age_sec", "avg_reconcile_ms", "avg_spawn_latency_sec",
    "brain_token_cached_delta", "brain_token_input_delta", "busy_agents",
    "claude_token_total_delta", "claude_tpm_limit", "claude_tpm_used", "deferred_events",
    "dispatch_circuit_breaks", "dispatch_infra_fails", "dispatch_success_rate_pct",
    "dispatch_total", "enmaas_tpm_limit", "enmaas_tpm_used", "error_count_delta",
    "gemini_tpm_limit", "gemini_tpm_used", "headhunter_github_breaker",
    "headhunter_github_pending", "headhunter_gitlab_breaker", "headhunter_gitlab_pending",
    "headhunter_pending", "idle_agents", "jenkins_breaker_open", "jenkins_pending",
    "jenkins_view_unhealthy", "peak_pool_utilization_pct", "queue_depth",
    "quota_shed_tier1_total", "quota_shed_tier2_total", "quota_throttle_delta",
    "reconcile_count_delta", "sidecar_token_total_delta", "tampering_strikes", "timestamp",
    "token_cached_delta", "token_calls_delta", "token_input_delta", "token_output_delta",
    "token_thinking_delta", "token_tool_use_delta", "token_total_cumulative",
    "token_total_delta", "tpm_limit", "tpm_used", "tpm_utilization_pct",
    "waiting_approval_events", "wip_available", "wip_by_team", "wip_cap", "wip_used",
    "wip_utilization_pct",
})


class FakeRedisPipeline:
    """Async pipeline supporting transaction=True, hincrby, expire(nx=True), and hgetall."""

    def __init__(self, driver: "FakeRedisHashDriver", transaction: bool) -> None:
        self._driver = driver
        self._transaction = transaction
        self._ops: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    async def __aenter__(self) -> "FakeRedisPipeline":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    def hincrby(self, key: str, field: str, amount: int) -> "FakeRedisPipeline":
        self._ops.append(("hincrby", (key, field, amount), {}))
        return self

    def expire(self, key: str, time_s: int, nx: bool = False) -> "FakeRedisPipeline":
        self._ops.append(("expire", (key, time_s), {"nx": nx}))
        return self

    def hgetall(self, key: str) -> "FakeRedisPipeline":
        self._ops.append(("hgetall", (key,), {}))
        return self

    async def execute(self, *args: Any, **kwargs: Any) -> list[Any]:
        self._driver.execute_calls += 1
        if self._driver.fail_predicate is not None and self._driver.fail_predicate(self._ops):
            raise ConnectionError("simulated Redis outage")
        results: list[Any] = []
        for op, op_args, op_kwargs in self._ops:
            if op == "hincrby":
                key, field, amount = op_args
                self._driver.hincrby_calls.append((key, field, amount))
                bucket = self._driver.hashes.setdefault(key, {})
                bucket[field] = int(bucket.get(field, 0)) + int(amount)
                results.append(bucket[field])
            elif op == "expire":
                key, time_s = op_args
                nx = bool(op_kwargs.get("nx", False))
                self._driver.expire_calls.append((key, time_s, nx))
                if not nx or key not in self._driver.ttls:
                    self._driver.ttls[key] = time_s
                results.append(True)
            elif op == "hgetall":
                (key,) = op_args
                results.append(dict(self._driver.hashes.get(key, {})))
        return results


class FakeRedisHashDriver:
    """Layer 3 Redis hash driver accepting pipeline(transaction=True) and expire(..., nx=True)."""

    def __init__(self, *, fail_predicate: Any = None) -> None:
        self.hashes: dict[str, dict[str, Any]] = {}
        self.ttls: dict[str, int] = {}
        self.pipeline_calls: list[bool] = []
        self.expire_calls: list[tuple[str, int, bool]] = []
        self.hincrby_calls: list[tuple[str, str, int]] = []
        self.execute_calls = 0
        self.forbidden_ops: list[str] = []
        self.fail_predicate = fail_predicate

    def pipeline(self, transaction: bool = True) -> FakeRedisPipeline:
        self.pipeline_calls.append(transaction)
        return FakeRedisPipeline(self, transaction=transaction)

    def register_script(self, _script: str) -> Any:
        return AsyncMock(return_value=None)

    async def hgetall(self, key: str) -> dict[str, Any]:
        return dict(self.hashes.get(key, {}))

    async def zrangebyscore(self, *args: Any, **kwargs: Any) -> list[Any]:
        self.forbidden_ops.append("zrangebyscore")
        raise AssertionError("get_hourly_token_usage must not use zrangebyscore")

    async def scan(self, *args: Any, **kwargs: Any) -> Any:
        self.forbidden_ops.append("scan")
        raise AssertionError("get_hourly_token_usage must not use scan")

    async def keys(self, *args: Any, **kwargs: Any) -> list[Any]:
        self.forbidden_ops.append("keys")
        raise AssertionError("get_hourly_token_usage must not use keys")


class TestHourlyTokenRollupAndWorkerATDD:
    """VMER-2548 Step 2: persist_hourly_token_usage_to_redis, retry buffer, T-16, T-17."""

    @pytest.mark.asyncio
    async def test_persist_hourly_token_usage_per_hour_tx_and_expire_nx(self):
        """Each epoch_hour flushes in its own pipeline(transaction=True) with expire(key, 604800, nx=True)."""
        import time
        from src.state.blackboard import BlackboardState, persist_hourly_token_usage_to_redis

        redis = FakeRedisHashDriver()
        now_hour = int(time.time() // 3600)
        prev_hour = now_hour - 1

        await persist_hourly_token_usage_to_redis(
            redis,
            {
                ("archivist", "gemini-4-argon", "vertex_gemini"): {
                    "input_tokens": 1000, "cached_tokens": 100, "output_tokens": 50,
                    "thinking_tokens": 0, "tool_use_tokens": 0, "total_tokens": 1050, "calls": 1,
                },
            },
            epoch_hour=prev_hour,
        )
        await persist_hourly_token_usage_to_redis(
            redis,
            {
                ("archivist", "gemini-4-argon", "vertex_gemini"): {
                    "input_tokens": 500, "cached_tokens": 50, "output_tokens": 25,
                    "thinking_tokens": 0, "tool_use_tokens": 0, "total_tokens": 525, "calls": 1,
                },
                ("archivist", "claude-sonnet-5", "vertex_claude"): {
                    "input_tokens": 2000, "cached_tokens": 400, "output_tokens": 100,
                    "thinking_tokens": 0, "tool_use_tokens": 0, "total_tokens": 2100, "calls": 2,
                },
            },
            epoch_hour=now_hour,
        )

        assert redis.pipeline_calls == [True, True]
        assert (f"darwin:tokens:hourly:{prev_hour}", 604800, True) in redis.expire_calls
        assert (f"darwin:tokens:hourly:{now_hour}", 604800, True) in redis.expire_calls

        bb = BlackboardState(redis)
        rollup = await bb.get_hourly_token_usage(hours=168)
        gem = rollup[("archivist", "gemini-4-argon", "vertex_gemini")]
        cld = rollup[("archivist", "claude-sonnet-5", "vertex_claude")]
        assert gem["input_tokens"] == 1500
        assert gem["cached_tokens"] == 150
        assert gem["calls"] == 2
        assert cld["input_tokens"] == 2000
        assert cld["calls"] == 2

    @pytest.mark.asyncio
    async def test_persist_sanitizes_delimiters_crlf_truncates_and_guards_read_parts(self):
        """Sanitizes |, \\r, \\n to '_', caps lengths, and skips corrupt len(parts)!=3 fields on read."""
        import time
        from src.state.blackboard import BlackboardState, persist_hourly_token_usage_to_redis

        redis = FakeRedisHashDriver()
        now_hour = int(time.time() // 3600)
        long_caller = "bad|caller\r\n" + ("c" * 160)
        dirty_model = "gemini-4\r\n|x" + ("m" * 100)

        await persist_hourly_token_usage_to_redis(
            redis,
            {
                (long_caller, dirty_model, "vertex|gemini\r\n"): {
                    "input_tokens": 300, "cached_tokens": 30, "output_tokens": 10,
                    "thinking_tokens": 0, "tool_use_tokens": 0, "total_tokens": 310, "calls": 1,
                },
            },
            epoch_hour=now_hour,
        )

        bucket = redis.hashes[f"darwin:tokens:hourly:{now_hour}"]
        assert bucket, "Expected sanitized fields written to hourly bucket"
        for field in bucket:
            assert "\r" not in field and "\n" not in field
            # Must not contain injected caller/model pipes beyond schema delimiter
            assert "bad|caller" not in field
            assert "vertex|gemini" not in field
            # Component lengths stay bounded (128-char caller cap, 64-char model cap)
            triple = field.rsplit("|", 1)[0]
            if triple.count("|") == 2:
                c_part, m_part, _p_part = triple.split("|")
                assert len(c_part) <= 128
                assert len(m_part) <= 64

        # Inject corrupt fields directly into Redis to verify len(parts)==3 read guard
        bucket["only_one_part"] = 999
        bucket["two|parts"] = 888
        bucket["a|b|c|extra|metric"] = 777
        bucket["valid|gemini-4-argon|vertex_gemini|not_a_metric"] = 666
        bucket["corrupt|gemini-4-argon|vertex_gemini|input_tokens"] = "not-an-int"
        bucket["neg|gemini-4-argon|vertex_gemini|input_tokens"] = -5

        bb = BlackboardState(redis)
        rollup = await bb.get_hourly_token_usage(hours=168)
        assert len(rollup) == 1
        only_row = next(iter(rollup.values()))
        assert only_row["input_tokens"] == 300
        assert only_row["calls"] == 1

    @pytest.mark.asyncio
    async def test_persist_rejects_bool_negative_nan_and_non_int_values(self):
        """Rejects bool (before int), negative, NaN/Inf, float, and string values safely."""
        import time
        from src.state.blackboard import persist_hourly_token_usage_to_redis

        redis = FakeRedisHashDriver()
        now_hour = int(time.time() // 3600)
        await persist_hourly_token_usage_to_redis(
            redis,
            {
                ("brain", "gemini-4-neon", "vertex_gemini"): {
                    "input_tokens": True,        # type: ignore[dict-item]
                    "cached_tokens": False,      # type: ignore[dict-item]
                    "output_tokens": -42,
                    "thinking_tokens": float("nan"),  # type: ignore[dict-item]
                    "tool_use_tokens": float("inf"),  # type: ignore[dict-item]
                    "total_tokens": "123",       # type: ignore[dict-item]
                    "calls": 1.5,                # type: ignore[dict-item]
                },
            },
            epoch_hour=now_hour,
        )
        assert redis.hincrby_calls == []

    @pytest.mark.asyncio
    async def test_flow_collector_retry_buffer_pop_on_ack_no_double_count(self, monkeypatch):
        """Multi-hour partial flush failure pops acked epoch_hour buckets without double-counting."""
        from src.agents.llm.token_meter import TokenMeter
        from src.agents.llm.types import TokenUsage
        from src.observers.flow_collector import FlowCollector
        from src.state.blackboard import BlackboardState

        base_hour = 500_000
        failing_hours: set[int] = {base_hour}

        def fail_on_hours(ops: list[tuple[str, tuple[Any, ...], dict[str, Any]]]) -> bool:
            for _op, op_args, _kw in ops:
                key = op_args[0]
                if any(key == f"darwin:tokens:hourly:{h}" for h in failing_hours):
                    return True
            return False

        redis = FakeRedisHashDriver(fail_predicate=fail_on_hours)
        bb = BlackboardState(redis)
        bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        bb.get_active_events_metadata = AsyncMock(return_value={})
        bb.persist_flow_snapshot = AsyncMock()
        meter = TokenMeter()
        sched = MagicMock()
        sched.metrics = {"reconcile_count": 0, "error_count": 0}
        collector = FlowCollector(scheduler=sched, blackboard=bb, token_meter=meter)

        # Tick 1 (base_hour): fails -> buffered under base_hour
        monkeypatch.setattr("src.observers.flow_collector.time.time", lambda: float(base_hour * 3600 + 10))
        meter.record("brain", "gemini-4-neon", TokenUsage(input_tokens=100, cached_tokens=50, total_tokens=100), provider="vertex_gemini")
        await collector._build_snapshot()
        assert redis.hashes == {}

        # Tick 2 (base_hour + 1): base_hour succeeds (popped!), base_hour + 1 fails (buffered!)
        failing_hours.clear()
        failing_hours.add(base_hour + 1)
        monkeypatch.setattr("src.observers.flow_collector.time.time", lambda: float((base_hour + 1) * 3600 + 10))
        meter.record("brain", "gemini-4-neon", TokenUsage(input_tokens=200, cached_tokens=100, total_tokens=200), provider="vertex_gemini")
        await collector._build_snapshot()
        assert f"darwin:tokens:hourly:{base_hour}" in redis.hashes
        assert f"darwin:tokens:hourly:{base_hour + 1}" not in redis.hashes

        # Tick 3 (base_hour + 2): all succeed; base_hour must NOT be double-counted
        failing_hours.clear()
        monkeypatch.setattr("src.observers.flow_collector.time.time", lambda: float((base_hour + 2) * 3600 + 10))
        meter.record("brain", "gemini-4-neon", TokenUsage(input_tokens=300, cached_tokens=150, total_tokens=300), provider="vertex_gemini")
        await collector._build_snapshot()

        h0_inp = sum(v for f, v in redis.hashes[f"darwin:tokens:hourly:{base_hour}"].items() if f.endswith("input_tokens"))
        h1_inp = sum(v for f, v in redis.hashes[f"darwin:tokens:hourly:{base_hour + 1}"].items() if f.endswith("input_tokens"))
        h2_inp = sum(v for f, v in redis.hashes[f"darwin:tokens:hourly:{base_hour + 2}"].items() if f.endswith("input_tokens"))
        assert (h0_inp, h1_inp, h2_inp) == (100, 200, 300)

    @pytest.mark.asyncio
    async def test_flow_collector_retry_buffer_caps_at_168_drops_oldest_with_warn(self, monkeypatch, caplog):
        """Retry buffer caps at 168 distinct epoch_hour buckets and drops oldest with WARNING."""
        import logging
        from src.agents.llm.token_meter import TokenMeter
        from src.agents.llm.types import TokenUsage
        from src.observers.flow_collector import FlowCollector

        redis = FakeRedisHashDriver(fail_predicate=lambda _ops: True)
        mock_bb = AsyncMock()
        mock_bb.redis = redis
        mock_bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        mock_bb.get_active_events_metadata = AsyncMock(return_value={})
        meter = TokenMeter()
        sched = MagicMock()
        sched.metrics = {"reconcile_count": 0, "error_count": 0}
        collector = FlowCollector(scheduler=sched, blackboard=mock_bb, token_meter=meter)

        base_hour = 600_000
        with caplog.at_level(logging.WARNING):
            for offset in range(170):
                monkeypatch.setattr(
                    "src.observers.flow_collector.time.time",
                    lambda o=offset: float((base_hour + o) * 3600 + 1),
                )
                meter.record("aligner", "gemini-4-argon", TokenUsage(input_tokens=10, total_tokens=10), provider="vertex_gemini")
                await collector._build_snapshot()

        assert any(r.levelno >= logging.WARNING for r in caplog.records)

        # Now let Redis recover and flush remaining buffer: exactly 168 buckets (oldest 2 dropped)
        redis.fail_predicate = None
        monkeypatch.setattr("src.observers.flow_collector.time.time", lambda: float((base_hour + 170) * 3600 + 1))
        await collector._build_snapshot()
        assert len(redis.hashes) == 168
        assert f"darwin:tokens:hourly:{base_hour}" not in redis.hashes
        assert f"darwin:tokens:hourly:{base_hour + 1}" not in redis.hashes
        assert f"darwin:tokens:hourly:{base_hour + 2}" in redis.hashes

    @pytest.mark.asyncio
    async def test_flow_collector_spy_token_meter_hasattr_and_redis_none_safe(self):
        """SpyTokenMeter without last_interval_by_model and mock_bb.redis=None both run safely."""
        from src.agents.llm.types import TokenUsage
        from src.observers.flow_collector import FlowCollector

        spy = SpyTokenMeter()
        assert not hasattr(spy, "last_interval_by_model")
        spy.record("brain", "gemini-4-neon", TokenUsage(input_tokens=100, cached_tokens=50, total_tokens=100))

        mock_bb = AsyncMock()
        mock_bb.redis = None
        mock_bb.get_flow_metrics = AsyncMock(return_value={"queue_depth": 0, "waiting_approval_events": 0})
        mock_bb.get_active_events_metadata = AsyncMock(return_value={})
        sched = MagicMock()
        sched.metrics = {"reconcile_count": 0, "error_count": 0}
        collector = FlowCollector(scheduler=sched, blackboard=mock_bb, token_meter=spy)  # type: ignore[arg-type]
        snap = await collector._build_snapshot()
        assert snap.token_input_delta == 100
        assert spy.snapshot_with_callers_calls == 1

    @pytest.mark.asyncio
    async def test_t16_get_hourly_token_usage_168_buckets_single_pipeline_and_flow_snapshot_unchanged(self):
        """T-16: 168 hourly buckets read in 1 pipelined round-trip; FlowSnapshot schema unchanged."""
        import time
        from src.state.blackboard import BlackboardState, persist_hourly_token_usage_to_redis

        assert frozenset(FlowSnapshot.model_fields.keys()) == _EXISTING_FLOW_SNAPSHOT_FIELDS

        redis = FakeRedisHashDriver()
        now_hour = int(time.time() // 3600)
        rows = {
            (f"caller-{i}", "gemini-4-argon", "vertex_gemini"): {
                "input_tokens": 100, "cached_tokens": 20, "output_tokens": 10,
                "thinking_tokens": 0, "tool_use_tokens": 0, "total_tokens": 110, "calls": 1,
            }
            for i in range(10)
        }
        for offset in range(168):
            await persist_hourly_token_usage_to_redis(redis, rows, epoch_hour=now_hour - offset)

        redis.execute_calls = 0
        redis.pipeline_calls.clear()
        bb = BlackboardState(redis)
        rollup = await bb.get_hourly_token_usage(hours=168)

        assert redis.execute_calls == 1, f"Expected 1 pipelined round-trip, got {redis.execute_calls}"
        assert redis.forbidden_ops == []
        assert len(rollup) == 10
        assert rollup[("caller-0", "gemini-4-argon", "vertex_gemini")]["input_tokens"] == 16800
        assert rollup[("caller-0", "gemini-4-argon", "vertex_gemini")]["calls"] == 168

        # Internal clamp: hours=999 clamps to 168, hours=0 clamps to 1
        clamped_hi = await bb.get_hourly_token_usage(hours=999)
        assert clamped_hi[("caller-0", "gemini-4-argon", "vertex_gemini")]["calls"] == 168
        clamped_lo = await bb.get_hourly_token_usage(hours=0)
        assert clamped_lo[("caller-0", "gemini-4-argon", "vertex_gemini")]["calls"] == 1

    @pytest.mark.asyncio
    async def test_t17_archivist_worker_standalone_flush_and_finally_timeout_guard(self, monkeypatch, caplog):
        """T-17: archivist_worker registers 60s flush (touch_liveness=False), flushes in finally
        with asyncio.wait_for(..., timeout=5.0) catching TimeoutError/Exception before client.close(),
        without importing src.agents.brain or instantiating BlackBoard."""
        import asyncio
        import logging
        import sys
        from src.agents.llm.token_meter import TokenMeter
        from src.agents.llm.types import TokenUsage
        from src.state.blackboard import BlackboardState

        was_brain_loaded = "src.agents.brain" in sys.modules
        import src.archivist_worker as worker
        if not was_brain_loaded:
            assert "src.agents.brain" not in sys.modules

        redis = FakeRedisHashDriver()
        meter = TokenMeter()
        meter.record(
            "archivist", "gemini-4-argon",
            TokenUsage(input_tokens=800, cached_tokens=80, output_tokens=40, total_tokens=840),
            provider="vertex_gemini",
        )

        call_order: list[str] = []
        registered_loops: list[dict[str, Any]] = []

        class _FakeClient:
            def __init__(self, **_kw: Any) -> None:
                pass

            async def connect(self) -> FakeRedisHashDriver:
                return redis

            async def close(self) -> None:
                call_order.append("client.close")

        consumer = MagicMock(healthy=True, next_delay_s=0.1, status_reporter=None)
        consumer.boot_recover = AsyncMock()
        consumer.drain_once = AsyncMock()
        sweeper = MagicMock(rebuilder=None)
        sweeper.sweep_once = AsyncMock()

        async def _fake_run_loop(stop, step, name, *, interval_s, touch_liveness=True, **_kw):
            registered_loops.append({"name": name, "interval_s": interval_s, "touch_liveness": touch_liveness})
            if "token" in name or "rollup" in name or "flush" in name:
                if name != "token-rollup-flush":
                    await step()

        monkeypatch.setattr("src.state.redis_client.RedisClient", _FakeClient)
        monkeypatch.setattr("src.state.archive_selftest.redis_selftest", AsyncMock())
        monkeypatch.setattr("src.archivist_wiring.build", AsyncMock(return_value=(consumer, sweeper)))
        monkeypatch.setattr("src.agents.llm.get_token_meter", lambda: meter)
        monkeypatch.setattr(worker, "run_loop", _fake_run_loop)
        monkeypatch.setattr(worker, "touch_health", lambda *_a, **_kw: None)

        wait_for_timeouts: list[float | None] = []
        orig_wait_for = asyncio.wait_for

        async def _spy_wait_for(aw, timeout=None):
            wait_for_timeouts.append(timeout)
            call_order.append("finally.wait_for")
            return await orig_wait_for(aw, timeout=timeout)

        monkeypatch.setattr(asyncio, "wait_for", _spy_wait_for)
        await worker.main()

        flush_loops = [
            lp for lp in registered_loops
            if lp["interval_s"] == 60.0 and lp["touch_liveness"] is False
        ]
        assert flush_loops, f"Expected 60s touch_liveness=False flush loop; got {registered_loops}"
        assert 5.0 in wait_for_timeouts, f"Expected finally flush wait_for timeout=5.0; got {wait_for_timeouts}"
        assert "finally.wait_for" in call_order and "client.close" in call_order
        assert call_order.index("finally.wait_for") < call_order.index("client.close")

        bb = BlackboardState(redis)
        rollup = await bb.get_hourly_token_usage(hours=168)
        assert rollup[("archivist", "gemini-4-argon", "vertex_gemini")]["input_tokens"] == 800

        # Verify TimeoutError and Exception in finally flush never prevent client.close()
        for err in (asyncio.TimeoutError("flush stalled"), RuntimeError("redis boom")):
            call_order.clear()
            caplog.clear()

            async def _failing_wait_for(aw, timeout=None, _err=err):
                if hasattr(aw, "close"):
                    aw.close()
                call_order.append("finally.wait_for")
                raise _err

            monkeypatch.setattr(asyncio, "wait_for", _failing_wait_for)
            with caplog.at_level(logging.WARNING):
                await worker.main()
            assert call_order == ["finally.wait_for", "client.close"]
            assert any(r.levelno >= logging.WARNING for r in caplog.records)


    @pytest.mark.asyncio
    async def test_hourly_token_retry_buffer_accumulates_double_adds(self):
        """H5: HourlyTokenRetryBuffer.add() called twice for the same epoch_hour and key sums the metrics."""
        from src.state.blackboard import HourlyTokenRetryBuffer
        
        buf = HourlyTokenRetryBuffer()
        epoch_hour = 12345
        data1 = {
            ("callerA", "modelB", "provC"): {"input_tokens": 100, "calls": 1},
            ("callerA", "modelX", "provC"): {"input_tokens": 50, "calls": 1},
        }
        data2 = {
            ("callerA", "modelB", "provC"): {"input_tokens": 200, "calls": 2},
        }
        
        buf.add(epoch_hour, data1)
        buf.add(epoch_hour, data2)
        
        bucket = buf._buckets[epoch_hour]
        assert bucket[("callerA", "modelB", "provC")]["input_tokens"] == 300
        assert bucket[("callerA", "modelB", "provC")]["calls"] == 3
        assert bucket[("callerA", "modelX", "provC")]["input_tokens"] == 50
        assert bucket[("callerA", "modelX", "provC")]["calls"] == 1

    @pytest.mark.asyncio
    async def test_persist_hourly_token_usage_distinguishes_other_and_underscore_other(self):
        """MEDIUM: persist_hourly_token_usage_to_redis persists '_other' distinctly from 'other'."""
        from src.state.blackboard import persist_hourly_token_usage_to_redis

        redis = FakeRedisHashDriver()
        
        await persist_hourly_token_usage_to_redis(
            redis,
            {
                ("archivist", "_other", "vertex_gemini"): {
                    "input_tokens": 100, "calls": 1,
                },
                ("archivist", "other", "vertex_gemini"): {
                    "input_tokens": 50, "calls": 1,
                },
            },
            epoch_hour=10000,
        )
        
        # Redis key format: darwin:token_usage:10000
        # Field format: archivist|_other|vertex_gemini|input_tokens
        val1 = redis.hashes["darwin:tokens:hourly:10000"]["archivist|_other|vertex_gemini|input_tokens"]
        val2 = redis.hashes["darwin:tokens:hourly:10000"]["archivist|other|vertex_gemini|input_tokens"]
        assert val1 == 100
        assert val2 == 50

    @pytest.mark.asyncio
    async def test_hourly_token_retry_buffer_flush_fails_old_succeeds_new(self, monkeypatch):
        """MEDIUM: flush() failing on older bucket retains it, succeeding on newer pops it."""
        from src.state.blackboard import HourlyTokenRetryBuffer
        import src.state.blackboard as blackboard_mod

        buf = HourlyTokenRetryBuffer()
        buf.add(100, {("caller", "model", "prov"): {"calls": 1}})
        buf.add(101, {("caller", "model", "prov"): {"calls": 2}})
        
        async def _mock_persist(redis, metrics, epoch_hour):
            if epoch_hour == 100:
                raise RuntimeError("Old bucket failed")
        
        monkeypatch.setattr(blackboard_mod, "persist_hourly_token_usage_to_redis", _mock_persist)
        
        flushed = await buf.flush(FakeRedisHashDriver())
        assert flushed == 1
        assert list(buf._buckets.keys()) == [100]


class TestStep4FlowJiraParity:
    """T-11: GET /flow returns headhunter_jira_pending and headhunter_jira_breaker."""

    @pytest.mark.asyncio
    async def test_step4_get_flow_populates_jira_telemetry_and_handles_stubbed_hh(self):
        """Given Headhunter exposing Jira pending count and breaker state (and a stub lacking them)
        When GET /flow executes
        Then FlowMetricsResponse includes headhunter_jira_pending and headhunter_jira_breaker
        with safe defaults 0/'closed' on stubbed hh, and FlowSnapshot fields stay unchanged."""
        assert frozenset(FlowSnapshot.model_fields.keys()) == _EXISTING_FLOW_SNAPSHOT_FIELDS

        mock_bb = AsyncMock()
        mock_bb.get_flow_metrics = AsyncMock(
            return_value={"queue_depth": 0, "active_events": 1, "waiting_approval_events": 0}
        )
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})
        mock_bb.get_latest_flow_snapshot = AsyncMock(return_value=None)
        mock_bb.redis = None

        class _JiraHeadhunterStub:
            pending_count = 7
            gitlab_pending_count = 2
            github_pending_count = 1
            gitlab_breaker_state = "closed"
            github_breaker_state = "closed"
            jira_pending_count = 4
            jira_breaker_state = "open"

        mock_brain = MagicMock()
        mock_brain.agents = {"_headhunter": _JiraHeadhunterStub()}
        mock_brain.get_staleness_guard_metrics = MagicMock(return_value=[])
        mock_brain.get_active_subscription_count = MagicMock(return_value=0)
        mock_brain.count_global_wip = AsyncMock(return_value=1)

        driver = HeadhunterTelemetryProtocolDriver()
        code, body = await driver.get_flow_metrics(mock_bb, mock_brain)
        assert code == 200
        assert body["headhunter_pending"] == 7
        assert body["headhunter_jira_pending"] == 4
        assert body["headhunter_jira_breaker"] == "open"

        class _LegacyHeadhunterStub:
            pending_count = 3
            gitlab_pending_count = 2
            github_pending_count = 1
            gitlab_breaker_state = "closed"
            github_breaker_state = "closed"

        mock_brain.agents = {"_headhunter": _LegacyHeadhunterStub()}
        code2, body2 = await driver.get_flow_metrics(mock_bb, mock_brain)
        assert code2 == 200
        assert body2["headhunter_jira_pending"] == 0
        assert body2["headhunter_jira_breaker"] == "closed"

