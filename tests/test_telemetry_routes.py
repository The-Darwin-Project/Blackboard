# BlackBoard/tests/test_telemetry_routes.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD tests for T-19 (live /flow multi-pool + Helm) and T-21 (/telemetry/llm 200 + sync JARVIS snapshot).
# 2. [Constraint]: Zero live Redis/GCP/K8s calls; FastAPI TestClient + patched dependencies + local Brain stubs.
"""4-Layer ATDD executable specifications for T-19 and T-21 (/flow, /telemetry/llm, JARVIS snapshot, Helm)."""
from __future__ import annotations

import asyncio
import inspect
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml
from httpx import ASGITransport, AsyncClient


REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------

class TelemetryRoutesDriver:
    """Protocol driver for GET /flow, GET /telemetry/llm, and Helm chart values/templates."""

    async def get_flow(self, mock_bb: AsyncMock, mock_brain: Any = None) -> tuple[int, dict[str, Any]]:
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
                    return resp.status_code, resp.json()
            finally:
                dependencies._blackboard = orig_bb
                dependencies._brain = orig_brain

    async def get_telemetry_llm(self) -> tuple[int, dict[str, Any]]:
        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src.main import app

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.get("/telemetry/llm")
                return resp.status_code, resp.json()

    async def get_telemetry_tokens(
        self,
        mock_bb: AsyncMock,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        with patch("src.main.lifespan") as mock_lifespan:
            mock_lifespan.return_value.__aenter__ = AsyncMock()
            mock_lifespan.return_value.__aexit__ = AsyncMock()
            from src import dependencies
            from src.main import app

            orig_bb = dependencies._blackboard
            dependencies._blackboard = mock_bb
            try:
                transport = ASGITransport(app=app)
                async with AsyncClient(transport=transport, base_url="http://test") as client:
                    resp = await client.get("/telemetry/tokens", params=params, headers=headers)
                    return resp.status_code, resp.json()
            finally:
                dependencies._blackboard = orig_bb


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (T-19 & T-21)
# ---------------------------------------------------------------------------

class TestFlowAndTelemetryRoutes:
    """T-19 & T-21: Live /flow multi-pool gauges, Helm wiring, /telemetry/llm HTTP 200, and sync JARVIS snapshot."""

    @pytest.mark.asyncio
    async def test_t19_get_flow_reads_live_in_memory_quota_registry_and_user_sessions(self, monkeypatch):
        """
        Scenario T-19a:
        Given enmaas disabled and QuotaPoolRegistry holding live vertex_gemini & vertex_claude usage
        When GET /flow runs with latest_snapshot=None (before 60s Redis flush)
        Then /flow returns active_user_sessions, peak_pool_utilization_pct, and live pool gauges immediately.
        """
        from src.agents.llm.quota_registry import reset_quota_registry, get_quota_registry
        from src.agents.llm.types import PROVIDER_VERTEX_CLAUDE, PROVIDER_VERTEX_GEMINI
        from src.state.wip_meta import ActiveEventMeta

        monkeypatch.setenv("ENMAAS_ENABLED", "false")
        monkeypatch.delenv("LLM_TPM_LIMIT", raising=False)
        monkeypatch.delenv("LLM_TPM_LIMIT_CLAUDE", raising=False)
        monkeypatch.delenv("LLM_TPM_LIMIT_ENMAAS", raising=False)
        reset_quota_registry()

        try:
            reg = get_quota_registry()
            reg.get(PROVIDER_VERTEX_GEMINI).record_post_hoc(350_000)   # 10.0%
            reg.get(PROVIDER_VERTEX_CLAUDE).record_post_hoc(1_720_000) # 86.0%

            mock_bb = AsyncMock()
            mock_bb.get_flow_metrics = AsyncMock(
                return_value={"queue_depth": 1, "active_events": 4, "waiting_approval_events": 0}
            )
            mock_bb.get_latest_flow_snapshot = AsyncMock(return_value=None)
            mock_bb.get_active_events_metadata = AsyncMock(return_value={
                "e1": ActiveEventMeta(status="active", source="aligner"),
                "e2": ActiveEventMeta(status="active", source="chat"),
                "e3": ActiveEventMeta(status="active", source="slack"),
                "e4": ActiveEventMeta(status="active", source="jarvis"),
            })

            driver = TelemetryRoutesDriver()
            with patch("src.dependencies.get_registry_and_bridge", return_value=(None, None)):
                code, body = await driver.get_flow(mock_bb, mock_brain=None)

            assert code == 200
            assert body["active_user_sessions"] == 3
            assert body["gemini_tpm_used"] == 350_000
            assert body["gemini_tpm_limit"] == 3_500_000
            assert body["claude_tpm_used"] == 1_720_000
            assert body["claude_tpm_limit"] == 2_000_000
            assert body["enmaas_tpm_limit"] == 0
            assert body["peak_pool_utilization_pct"] == pytest.approx(86.0, rel=1e-2)
        finally:
            reset_quota_registry()

    def test_t19_helm_values_configmap_deployment_wire_all_four_tpm_keys(self):
        """
        Scenario T-19b:
        Given Helm values.yaml, configmap.yaml, and deployment.yaml
        When `helm template darwin helm/` is rendered and parsed with yaml.safe_load_all
        Then all 9 TPM/sidecar quota governance keys are defaulted in values.yaml, rendered in ConfigMap data,
        and wired into the Brain Deployment main container env via configMapKeyRef.
        """
        values = yaml.safe_load((REPO_ROOT / "helm" / "values.yaml").read_text())
        gcp_vals = values["gcp"]
        assert str(gcp_vals["tpmLimit"]) == "3500000"
        assert str(gcp_vals["claudeTpmLimit"]) == "2000000"
        assert str(gcp_vals["enmaasTpmLimit"]) == "2000000"
        assert gcp_vals["enmaasEnabled"] is False
        assert str(gcp_vals["tpmNormalCeilingRatio"]) == "0.85"
        assert str(gcp_vals["tpmPriorityAgingSec"]) == "15.0"
        assert str(gcp_vals["sidecarMaxFrameTokens"]) == "500000"
        assert str(gcp_vals["sidecarMaxTaskTokens"]) == "1500000"
        assert str(gcp_vals["sidecarTpmMaxDefers"]) == "5"

        proc = subprocess.run(
            ["helm", "template", "darwin", "helm/"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        docs = [doc for doc in yaml.safe_load_all(proc.stdout) if isinstance(doc, dict)]

        configmap = next(
            (d for d in docs if d.get("kind") == "ConfigMap" and d.get("metadata", {}).get("name") == "darwin-config"),
            None,
        )
        assert configmap is not None, "Rendered manifests missing ConfigMap darwin-config"

        deployment = next(
            (d for d in docs if d.get("kind") == "Deployment" and d.get("metadata", {}).get("name") == "darwin-brain"),
            None,
        )
        assert deployment is not None, "Rendered manifests missing Deployment darwin-brain"

        brain_container = next(
            (c for c in deployment["spec"]["template"]["spec"]["containers"] if c.get("name") == "brain"),
            None,
        )
        assert brain_container is not None, "Brain Deployment missing main container 'brain'"
        env_by_name = {entry["name"]: entry for entry in brain_container["env"]}

        expected_keys = {
            "LLM_TPM_LIMIT": "3500000",
            "LLM_TPM_LIMIT_CLAUDE": "2000000",
            "LLM_TPM_LIMIT_ENMAAS": "2000000",
            "ENMAAS_ENABLED": "false",
            "LLM_TPM_NORMAL_CEILING_RATIO": "0.85",
            "LLM_TPM_PRIORITY_AGING_SEC": "15.0",
            "SIDECAR_MAX_FRAME_TOKENS": "500000",
            "SIDECAR_MAX_TASK_TOKENS": "1500000",
            "SIDECAR_TPM_MAX_DEFERS": "5",
        }
        for key, expected_val in expected_keys.items():
            assert configmap["data"].get(key) == expected_val, f"ConfigMap darwin-config data[{key}] mismatch"
            assert key in env_by_name, f"Brain Deployment env missing {key}"
            assert env_by_name[key].get("valueFrom", {}).get("configMapKeyRef") == {
                "name": "darwin-config",
                "key": key,
            }, f"Brain Deployment env[{key}] configMapKeyRef mismatch"

    @pytest.mark.asyncio
    async def test_t21_telemetry_llm_returns_200_cold_start_with_flat_and_nested_keys(self, monkeypatch):
        """
        Scenario T-21a:
        Given cold-start QuotaPoolRegistry with zero Gemini calls
        When GET /telemetry/llm is called
        Then HTTP 200 (never 503) returns both flat global keys AND global/pools/callers/teams.
        """
        from src.agents.llm.quota_registry import reset_quota_registry

        monkeypatch.setenv("ENMAAS_ENABLED", "false")
        monkeypatch.delenv("LLM_TPM_LIMIT", raising=False)
        monkeypatch.delenv("LLM_TPM_LIMIT_CLAUDE", raising=False)
        reset_quota_registry()

        try:
            driver = TelemetryRoutesDriver()
            code, body = await driver.get_telemetry_llm()
            assert code == 200

            for flat_key in (
                "tokens_used_60s",
                "tpm_limit",
                "sustained_limit",
                "reserve_tokens",
                "tokens_remaining",
                "utilization_pct",
                "peak_pool_utilization_pct",
                "active_reservations",
                "high_priority_waiters",
                "total_requests",
                "total_tokens",
                "throttle_events",
            ):
                assert flat_key in body, f"/telemetry/llm missing flat key {flat_key!r}"

            assert body["tpm_limit"] == 5_500_000
            assert "global" in body
            assert "pools" in body
            assert "callers" in body
            assert "teams" in body
            assert body["pools"]["vertex_gemini"]["tpm_limit"] == 3_500_000
            assert body["pools"]["vertex_claude"]["tpm_limit"] == 2_000_000
        finally:
            reset_quota_registry()

    @pytest.mark.asyncio
    async def test_t21_brain_sync_stability_snapshot_excludes_interactive_and_parallel_tasks(self, monkeypatch):
        """
        Scenario T-21b:
        Given Brain holds active tasks (automated + chat + waiting_for_user)
        When synchronous Brain.get_system_stability_snapshot() runs
        Then it stays strictly synchronous, computes automated-only active_wip, and exposes peak_pool_utilization_pct.
        """
        from src.agents.brain import Brain
        from src.agents.llm.quota_registry import get_quota_registry, reset_quota_registry
        from src.agents.llm.types import PROVIDER_VERTEX_CLAUDE

        assert not inspect.iscoroutinefunction(Brain.get_system_stability_snapshot)

        monkeypatch.setenv("ENMAAS_ENABLED", "false")
        reset_quota_registry()
        try:
            get_quota_registry().get(PROVIDER_VERTEX_CLAUDE).record_post_hoc(1_000_000)  # 50%

            with patch.object(Brain, "__init__", lambda self, *a, **kw: None):
                brain = Brain.__new__(Brain)
                t_auto = asyncio.create_task(asyncio.sleep(10))
                t_chat = asyncio.create_task(asyncio.sleep(10))
                t_parked = asyncio.create_task(asyncio.sleep(10))
                try:
                    brain._active_tasks = {
                        "evt-auto": t_auto,
                        "evt-chat": t_chat,
                        "evt-parked": t_parked,
                    }
                    brain._active_event_sources = {
                        "evt-auto": "aligner",
                        "evt-chat": "chat",
                        "evt-parked": "headhunter",
                    }
                    brain._waiting_for_user = {"evt-parked": 1000.0}
                    brain._waiting_for_jarvis = {}
                    brain._stabilization_waits = {}

                    snap = brain.get_system_stability_snapshot()
                    assert snap["active_wip"] == 1
                    assert snap["peak_pool_utilization_pct"] == pytest.approx(50.0, rel=1e-2)
                finally:
                    for t in (t_auto, t_chat, t_parked):
                        t.cancel()
                    await asyncio.gather(t_auto, t_chat, t_parked, return_exceptions=True)
        finally:
            reset_quota_registry()


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (VMER-2548 Phase 1 Step 3 — GET /telemetry/tokens)
# ---------------------------------------------------------------------------

def _rollup_bucket(
    inp: int = 0, cached: int = 0, out: int = 0, think: int = 0, total: int = 0, calls: int = 1
) -> dict[str, int]:
    return {
        "input_tokens": inp,
        "cached_tokens": cached,
        "output_tokens": out,
        "thinking_tokens": think,
        "tool_use_tokens": 0,
        "total_tokens": total or (inp + out + think),
        "calls": calls,
    }


class TestTelemetryTokensRoute:
    """VMER-2548 Step 3: GET /telemetry/tokens authz, Query bounds, and vertex_gemini breakeven allowlist."""

    @pytest.mark.asyncio
    async def test_telemetry_tokens_returns_isolated_archivist_and_breakeven_allowlist(self):
        """Returns isolated (caller, model, provider) rows with breakeven_applicable strictly for vertex_gemini."""
        mock_bb = AsyncMock()
        mock_bb.get_hourly_token_usage = AsyncMock(
            return_value={
                ("archivist", "gemini-4-argon", "vertex_gemini"): _rollup_bucket(inp=1000, cached=100, out=50, calls=2),
                ("brain", "gemini-4-neon", "vertex_gemini"): _rollup_bucket(inp=1000, cached=500, out=50, calls=3),
                ("archivist", "claude-sonnet-5", "vertex_claude"): _rollup_bucket(inp=1000, cached=50, out=40, calls=1),
                ("sidecar:agy", "glm-5-3", "enmaas"): _rollup_bucket(inp=1000, cached=50, out=40, calls=1),
                ("legacy", "unknown", ""): _rollup_bucket(inp=1000, cached=50, out=40, calls=1),
                ("aligner", "gemini-4-argon", "vertex_gemini"): _rollup_bucket(inp=0, cached=0, out=0, total=0, calls=1),
            }
        )

        driver = TelemetryRoutesDriver()
        code, body = await driver.get_telemetry_tokens(mock_bb)
        assert code == 200
        assert body["hours"] == 168
        assert body["breakeven_hit_pct"] == pytest.approx(20.83)
        mock_bb.get_hourly_token_usage.assert_awaited_once_with(hours=168)

        by_key = {(r["caller"], r["model"], r["provider"]): r for r in body["rows"]}
        assert len(by_key) == 6

        arch_gem = by_key[("archivist", "gemini-4-argon", "vertex_gemini")]
        assert arch_gem["input_tokens"] == 1000
        assert arch_gem["cached_tokens"] == 100
        assert arch_gem["calls"] == 2
        assert arch_gem["cache_hit_pct"] == pytest.approx(10.0)
        assert arch_gem["breakeven_applicable"] is True
        assert arch_gem["below_breakeven"] is True

        brain_gem = by_key[("brain", "gemini-4-neon", "vertex_gemini")]
        assert brain_gem["cache_hit_pct"] == pytest.approx(50.0)
        assert brain_gem["breakeven_applicable"] is True
        assert brain_gem["below_breakeven"] is False

        # Non-vertex_gemini providers MUST have breakeven_applicable=False and below_breakeven=None
        for non_gem_key in (
            ("archivist", "claude-sonnet-5", "vertex_claude"),
            ("sidecar:agy", "glm-5-3", "enmaas"),
            ("legacy", "unknown", ""),
        ):
            row = by_key[non_gem_key]
            assert row["breakeven_applicable"] is False, f"Unexpected breakeven_applicable for {non_gem_key}"
            assert row["below_breakeven"] is None, f"Unexpected below_breakeven for {non_gem_key}"

        # Zero-input guard: cache_hit_pct == 0.0 (no ZeroDivisionError / NaN)
        aligner = by_key[("aligner", "gemini-4-argon", "vertex_gemini")]
        assert aligner["cache_hit_pct"] == 0.0
        assert aligner["breakeven_applicable"] is True
        assert aligner["below_breakeven"] is True

    @pytest.mark.asyncio
    async def test_telemetry_tokens_breakeven_boundary_20_83_pct(self):
        """Exact 20.83% breakeven threshold: 20.82% is below, 20.83% is not below."""
        mock_bb = AsyncMock()
        mock_bb.get_hourly_token_usage = AsyncMock(
            return_value={
                ("below", "gemini-4-argon", "vertex_gemini"): _rollup_bucket(inp=10000, cached=2082, out=10),
                ("at", "gemini-4-argon", "vertex_gemini"): _rollup_bucket(inp=10000, cached=2083, out=10),
            }
        )
        driver = TelemetryRoutesDriver()
        code, body = await driver.get_telemetry_tokens(mock_bb)
        assert code == 200
        by_caller = {r["caller"]: r for r in body["rows"]}
        assert by_caller["below"]["below_breakeven"] is True
        assert by_caller["at"]["below_breakeven"] is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_hours", ["0", "-1", "169", "abc"])
    async def test_telemetry_tokens_query_bounds_return_422(self, bad_hours: str):
        """Query(168, ge=1, le=168) rejects out-of-range and non-integer hours with HTTP 422."""
        mock_bb = AsyncMock()
        mock_bb.get_hourly_token_usage = AsyncMock(return_value={})
        driver = TelemetryRoutesDriver()
        code, _ = await driver.get_telemetry_tokens(mock_bb, params={"hours": bad_hours})
        assert code == 422
        mock_bb.get_hourly_token_usage.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("valid_hours", [1, 24, 168])
    async def test_telemetry_tokens_valid_hours_forwarded(self, valid_hours: int):
        """Valid hours values within [1, 168] return HTTP 200 and forward hours to BlackboardState."""
        mock_bb = AsyncMock()
        mock_bb.get_hourly_token_usage = AsyncMock(return_value={})
        driver = TelemetryRoutesDriver()
        code, body = await driver.get_telemetry_tokens(mock_bb, params={"hours": valid_hours})
        assert code == 200
        assert body["hours"] == valid_hours
        mock_bb.get_hourly_token_usage.assert_awaited_once_with(hours=valid_hours)

    @pytest.mark.asyncio
    async def test_telemetry_tokens_enforces_require_tenant_read_401(self, monkeypatch):
        """Unauthenticated request with auth enabled is rejected with HTTP 401 by require_tenant_read."""
        from src import auth

        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        mock_bb = AsyncMock()
        mock_bb.get_hourly_token_usage = AsyncMock(return_value={})
        driver = TelemetryRoutesDriver()
        code, _ = await driver.get_telemetry_tokens(mock_bb)
        assert code == 401
        mock_bb.get_hourly_token_usage.assert_not_awaited()


class TestTelemetryCacheControlSnapshot:
    """VMER-2548 Step 9: GET /telemetry/llm and GET /telemetry/tokens expose process-scoped cache_control snapshot."""

    @staticmethod
    def _mock_controller():
        ctrl = MagicMock()
        ctrl.snapshot = MagicMock(
            return_value={
                "scope": "process",
                "policy": "auto",
                "mode": "OFF",
                "entries": {
                    "global|gemini-4-argon": {
                        "state": "open",
                        "latched_until": 1_700_003_600.0,
                        "last_error_ts": 1_700_000_000.0,
                        "retry_count": 1,
                    },
                    "us-central1|gemini-4-carbon": {
                        "state": "half_open",
                        "latched_until": 1_699_999_000.0,
                        "last_error_ts": 1_699_995_400.0,
                        "retry_count": 2,
                    },
                },
            }
        )
        return ctrl

    @pytest.mark.asyncio
    async def test_telemetry_llm_and_tokens_include_process_scoped_cache_control_snapshot(self, monkeypatch):
        from src.agents.llm.quota_registry import reset_quota_registry

        monkeypatch.setenv("ENMAAS_ENABLED", "false")
        reset_quota_registry()
        mock_ctrl = self._mock_controller()
        mock_bb = AsyncMock()
        mock_bb.get_hourly_token_usage = AsyncMock(return_value={})
        driver = TelemetryRoutesDriver()

        try:
            with patch("src.agents.llm.get_cache_control_controller", return_value=mock_ctrl):
                llm_code, llm_body = await driver.get_telemetry_llm()
                tok_code, tok_body = await driver.get_telemetry_tokens(mock_bb)

            for label, code, body in (("/telemetry/llm", llm_code, llm_body), ("/telemetry/tokens", tok_code, tok_body)):
                assert code == 200, f"{label} expected 200, got {code}"
                assert "cache_control" in body, f"{label} missing cache_control snapshot"
                cc = body["cache_control"]
                assert cc["scope"] == "process"
                assert cc["policy"] == "auto"
                assert cc["mode"] == "OFF"
                assert set(cc["entries"].keys()) == {"global|gemini-4-argon", "us-central1|gemini-4-carbon"}
                for key, entry in cc["entries"].items():
                    assert "|" in key
                    assert entry["state"] in {"closed", "open", "half_open", "probing"}
                    assert set(entry.keys()) == {"state", "latched_until", "last_error_ts", "retry_count"}
                serialized = str(cc).lower()
                assert "project" not in serialized
                assert "http" not in serialized
                assert "unknown name" not in serialized
        finally:
            reset_quota_registry()
