# tests/test_ephemeral_provisioner.py
# @ai-rules:
# 1. [Pattern]: Local probe — validates EphemeralProvisioner health-aware spawn mechanics.
# 2. [Constraint]: No cluster, no Redis, no Tekton — pure asyncio + mocks.
# 3. [Pattern]: AsyncMock for SpawnHealthPort, httpx calls, and AgentRegistry.
"""
Probe tests for health-aware EphemeralProvisioner.
Validates: fast-fail, stall detection, deadline, degradation, race safety,
circuit breaker, MISSING grace, UNKNOWN flapping, multi-pod, adapter errors.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.observers.k8s_constants import SpawnStatus, SpawnPollResult
from src.agents.ephemeral_provisioner import (
    EphemeralProvisioner,
    SpawnFailed,
    INFRA_SENTINEL,
)
from src.agents.agent_registry import AgentRegistry


@dataclass
class FakeAgent:
    ephemeral: bool = True
    event_id: str = "evt-test001"
    ws: MagicMock = None

    def __post_init__(self):
        if self.ws is None:
            self.ws = MagicMock()


class _FakeWS:
    """Minimal WebSocket stand-in for AgentRegistry/EphemeralProvisioner tests
    that exercise real registration/termination flows instead of mocking the
    registry wholesale."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.closed = False

    async def send_json(self, msg: dict) -> None:
        self.sent.append(msg)

    async def close(self, *args, **kwargs) -> None:
        self.closed = True

    @property
    def terminated(self) -> bool:
        return any(m.get("type") == "terminate" for m in self.sent)


async def _register_ephemeral(
    registry: AgentRegistry, agent_id: str, event_id: str, cli: str,
) -> _FakeWS:
    ws = _FakeWS()
    await registry.register(
        agent_id, "explorer", ws, [], cli, "gemini-flash",
        ephemeral=True, event_id=event_id,
    )
    return ws


def _make_provisioner(
    health_port=None,
    deadline_sec: float = 5,
    poll_interval_sec: float = 0.1,
    stall_timeout_sec: float = 1,
) -> tuple[EphemeralProvisioner, AsyncMock]:
    """Create provisioner with mocked registry and httpx."""
    registry = AsyncMock()
    registry.get_ephemeral = AsyncMock(return_value=None)
    registry.get_all_by_event = AsyncMock(return_value=[])
    registry.get_known_pods = AsyncMock(return_value=set())
    registry.clear_known_pods = AsyncMock()
    registry.clear_poisoned_pods = AsyncMock()
    prov = EphemeralProvisioner(
        registry=registry,
        event_listener_url="http://fake:8080",
        health_port=health_port,
        deadline_sec=deadline_sec,
        poll_interval_sec=poll_interval_sec,
        stall_timeout_sec=stall_timeout_sec,
    )
    return prov, registry


class TestHealthAwareFastFail:
    @pytest.mark.asyncio
    async def test_fast_fail_on_pod_terminal(self):
        """FAILED status after 2 polls → SpawnFailed, elapsed << deadline."""
        call_count = 0

        async def poll_status(event_id: str) -> SpawnPollResult:
            nonlocal call_count
            call_count += 1
            if call_count >= 2:
                return SpawnPollResult(
                    SpawnStatus.FAILED, "ImagePullBackOff: bad-image", "pod-x",
                )
            return SpawnPollResult(SpawnStatus.PENDING, pod_name="pod-x")

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, _ = _make_provisioner(health_port=hp, deadline_sec=60)

        start = time.monotonic()
        with pytest.raises(SpawnFailed, match="ImagePullBackOff"):
            await prov._wait_for_registration("evt-test001", 60, 0.05, 10)
        elapsed = time.monotonic() - start
        assert elapsed < 5, f"Fast-fail took {elapsed:.1f}s — should be << 60s"


class TestHealthAwareSuccess:
    @pytest.mark.asyncio
    async def test_registration_after_pending(self):
        """PENDING → RUNNING, then registration fires → agent returned."""
        call_count = 0

        async def poll_status(event_id: str) -> SpawnPollResult:
            nonlocal call_count
            call_count += 1
            return SpawnPollResult(
                SpawnStatus.RUNNING if call_count > 1 else SpawnStatus.PENDING,
                pod_name="pod-x",
            )

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, registry = _make_provisioner(health_port=hp)

        agent = FakeAgent()

        async def simulate_registration():
            await asyncio.sleep(0.25)
            prov.on_ephemeral_registered("evt-test001")
            registry.get_ephemeral.return_value = agent

        task = asyncio.create_task(simulate_registration())
        result = await prov._wait_for_registration("evt-test001", 5, 0.1, 10)
        await task
        assert result is agent


class TestStallDetection:
    @pytest.mark.asyncio
    async def test_stall_after_pending_then_missing(self):
        """PENDING once → MISSING after → stall timer fires."""
        call_count = 0

        async def poll_status(event_id: str) -> SpawnPollResult:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return SpawnPollResult(SpawnStatus.PENDING, pod_name="pod-x")
            return SpawnPollResult(SpawnStatus.MISSING)

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, _ = _make_provisioner(health_port=hp, stall_timeout_sec=0.3)

        with pytest.raises(asyncio.TimeoutError, match="No spawn progress"):
            await prov._wait_for_registration("evt-test001", 30, 0.05, 0.3)


class TestDeadlineExceeded:
    @pytest.mark.asyncio
    async def test_pending_forever_hits_deadline(self):
        """PENDING continuously → deadline fires."""
        async def poll_status(event_id: str) -> SpawnPollResult:
            return SpawnPollResult(SpawnStatus.PENDING, pod_name="pod-x")

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, _ = _make_provisioner(health_port=hp, deadline_sec=0.5, stall_timeout_sec=60)

        with pytest.raises(asyncio.TimeoutError, match="deadline exceeded"):
            await prov._wait_for_registration("evt-test001", 0.5, 0.05, 60)


class TestGracefulDegradation:
    @pytest.mark.asyncio
    async def test_no_health_port_blind_wait(self):
        """No health_port → falls back to blind wait, times out at deadline."""
        prov, _ = _make_provisioner(health_port=None, deadline_sec=0.3)

        with pytest.raises(asyncio.TimeoutError, match="deadline exceeded"):
            await prov._wait_for_registration("evt-test001", 0.3, 0.05, 60)


class TestRegistrationDuringPoll:
    @pytest.mark.asyncio
    async def test_race_safe_registration(self):
        """Registration fires during health poll → agent returned."""
        async def slow_poll(event_id: str) -> SpawnPollResult:
            await asyncio.sleep(0.1)
            return SpawnPollResult(SpawnStatus.PENDING, pod_name="pod-x")

        hp = AsyncMock()
        hp.poll_spawn_status = slow_poll
        prov, registry = _make_provisioner(health_port=hp)
        agent = FakeAgent()

        async def fire_registration():
            await asyncio.sleep(0.15)
            prov.on_ephemeral_registered("evt-test001")
            registry.get_ephemeral.return_value = agent

        task = asyncio.create_task(fire_registration())
        result = await prov._wait_for_registration("evt-test001", 5, 0.05, 10)
        await task
        assert result is agent


class TestCircuitBreaker:
    @pytest.mark.asyncio
    async def test_spawn_failed_increments_once(self):
        """SpawnFailed on both attempts → _infra_failures incremented once."""
        async def poll_fail(event_id: str) -> SpawnPollResult:
            return SpawnPollResult(SpawnStatus.FAILED, "CrashLoopBackOff", "pod-x")

        hp = AsyncMock()
        hp.poll_spawn_status = poll_fail
        hp.clear_event = MagicMock()
        prov, registry = _make_provisioner(
            health_port=hp, deadline_sec=2, poll_interval_sec=0.05,
        )

        with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock):
            with patch.object(prov, "_cancel_taskrun", new_callable=AsyncMock):
                with patch("asyncio.sleep", new_callable=AsyncMock):
                    result = await prov.ensure_agent("evt-test001")

        assert result == INFRA_SENTINEL
        assert prov._infra_failures.get("evt-test001") == 1
        assert hp.clear_event.call_count == 2

    @pytest.mark.asyncio
    async def test_circuit_breaker_trips_on_third_call(self):
        """After 2 failed cycles, third call returns None (circuit breaker)."""
        async def poll_fail(event_id: str) -> SpawnPollResult:
            return SpawnPollResult(SpawnStatus.FAILED, "ImagePullBackOff", "pod-x")

        hp = AsyncMock()
        hp.poll_spawn_status = poll_fail
        hp.clear_event = MagicMock()
        prov, _ = _make_provisioner(
            health_port=hp, deadline_sec=1, poll_interval_sec=0.05,
        )

        with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock):
            with patch.object(prov, "_cancel_taskrun", new_callable=AsyncMock):
                with patch("asyncio.sleep", new_callable=AsyncMock):
                    r1 = await prov.ensure_agent("evt-trip")
                    assert r1 == INFRA_SENTINEL
                    assert prov._infra_failures.get("evt-trip") == 1

                    r2 = await prov.ensure_agent("evt-trip")
                    assert r2 == INFRA_SENTINEL
                    assert prov._infra_failures.get("evt-trip") == 2

                    r3 = await prov.ensure_agent("evt-trip")
                    assert r3 is None
                    assert "evt-trip" not in prov._infra_failures


class TestMissingNoStall:
    @pytest.mark.asyncio
    async def test_missing_only_hits_deadline(self):
        """MISSING continuously → stall timer never starts, only deadline fires."""
        async def poll_status(event_id: str) -> SpawnPollResult:
            return SpawnPollResult(SpawnStatus.MISSING)

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, _ = _make_provisioner(
            health_port=hp, deadline_sec=0.4, stall_timeout_sec=0.1,
        )

        with pytest.raises(asyncio.TimeoutError, match="deadline exceeded"):
            await prov._wait_for_registration("evt-test001", 0.4, 0.05, 0.1)


class TestUnknownFlapping:
    @pytest.mark.asyncio
    async def test_unknown_pending_alternation(self):
        """UNKNOWN/PENDING alternating → stall resets on PENDING, not on UNKNOWN."""
        call_count = 0

        async def poll_status(event_id: str) -> SpawnPollResult:
            nonlocal call_count
            call_count += 1
            if call_count % 2 == 0:
                return SpawnPollResult(SpawnStatus.PENDING, pod_name="pod-x")
            return SpawnPollResult(SpawnStatus.UNKNOWN, reason="transient")

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, _ = _make_provisioner(
            health_port=hp, deadline_sec=0.6, stall_timeout_sec=60,
        )

        with pytest.raises(asyncio.TimeoutError, match="deadline exceeded"):
            await prov._wait_for_registration("evt-test001", 0.6, 0.05, 60)


class TestMultiplePods:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_newest_pod_selected(self, mock_httpx_get):
        """Adapter selects newest pod when N>1 share the same event-id label."""
        from datetime import datetime, timezone
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        mock_httpx_get.return_value = MagicMock(status_code=200)
        adapter = KubernetesSpawnHealthAdapter(namespace="test")

        old_pod = MagicMock()
        old_pod.metadata.name = "pod-old"
        old_pod.metadata.creation_timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

        new_pod = MagicMock()
        new_pod.metadata.name = "pod-new"
        new_pod.metadata.uid = "uid-new"
        new_pod.metadata.creation_timestamp = datetime(2026, 7, 1, tzinfo=timezone.utc)
        new_pod.status.phase = "Running"
        new_pod.status.pod_ip = "10.0.0.1"
        new_pod.status.container_statuses = []
        new_pod.status.init_container_statuses = []

        pods_response = MagicMock()
        pods_response.items = [old_pod, new_pod]

        adapter._initialized = True
        adapter._core_api = MagicMock()
        adapter._core_api.list_namespaced_pod.return_value = pods_response

        result = adapter._poll_sync("evt-test001")
        assert result.pod_name == "pod-new"


class TestTaskRunFallback:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_label_miss_taskrun_hit(self, mock_httpx_get):
        """Label returns 0 pods → fallback to TaskRun → podName → read pod → classify."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        mock_httpx_get.return_value = MagicMock(status_code=200)
        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()
        adapter._custom_api = MagicMock()

        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[])

        pod_mock = MagicMock()
        pod_mock.metadata.name = "darwin-oncall-abc"
        pod_mock.metadata.uid = "uid-abc"
        pod_mock.status.phase = "Running"
        pod_mock.status.pod_ip = "10.0.0.2"
        pod_mock.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod_mock.status.init_container_statuses = []
        adapter._core_api.read_namespaced_pod.return_value = pod_mock

        adapter._custom_api.list_namespaced_custom_object.return_value = {
            "items": [{"metadata": {"creationTimestamp": "2026-07-03T00:00:00Z"}, "status": {"podName": "darwin-oncall-abc"}}],
        }

        result = adapter._poll_sync("evt-test001")
        assert result.status == SpawnStatus.RUNNING
        assert result.pod_name == "darwin-oncall-abc"
        adapter._core_api.read_namespaced_pod.assert_called_once()


class TestUnknownOnlyDeadline:
    @pytest.mark.asyncio
    async def test_unknown_only_hits_deadline(self):
        """UNKNOWN every poll → stall never starts, absolute deadline fires."""
        async def poll_status(event_id: str) -> SpawnPollResult:
            return SpawnPollResult(SpawnStatus.UNKNOWN, reason="API flap")

        hp = AsyncMock()
        hp.poll_spawn_status = poll_status
        prov, _ = _make_provisioner(
            health_port=hp, deadline_sec=0.4, stall_timeout_sec=0.1,
        )

        with pytest.raises(asyncio.TimeoutError, match="deadline exceeded"):
            await prov._wait_for_registration("evt-test001", 0.4, 0.05, 0.1)


class TestAdapterExceptionMapping:
    def test_api_exception_returns_unknown(self):
        """K8s ApiException → SpawnPollResult(UNKNOWN, reason=...)."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()
        adapter._core_api.list_namespaced_pod.side_effect = Exception("403 Forbidden")
        adapter._custom_api = MagicMock()
        adapter._custom_api.list_namespaced_custom_object.side_effect = Exception("403 Forbidden")

        result = adapter._poll_sync("evt-test001")
        assert result.status == SpawnStatus.UNKNOWN
        assert "403" in result.reason

    @pytest.mark.asyncio
    async def test_poll_spawn_status_catches_thread_exception(self):
        """Generic exception in thread → UNKNOWN with reason string."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()
        adapter._core_api.list_namespaced_pod.side_effect = RuntimeError("network down")
        adapter._custom_api = MagicMock()
        adapter._custom_api.list_namespaced_custom_object.side_effect = RuntimeError("network down")

        result = await adapter.poll_spawn_status("evt-test001")
        assert result.status == SpawnStatus.UNKNOWN
        assert "network down" in result.reason


class TestRegisteredButMissing:
    @pytest.mark.asyncio
    async def test_registered_but_not_in_registry(self):
        """evt.set() fires but get_ephemeral returns None → TimeoutError."""
        prov, registry = _make_provisioner(health_port=None, deadline_sec=1)
        registry.get_ephemeral = AsyncMock(return_value=None)

        async def fire_registration():
            await asyncio.sleep(0.05)
            prov.on_ephemeral_registered("evt-ghost")

        task = asyncio.create_task(fire_registration())
        with pytest.raises(asyncio.TimeoutError, match="not in registry"):
            await prov._wait_for_registration("evt-ghost", 1, 0.05, 60)
        await task


class TestImportFailDegradation:
    @pytest.mark.asyncio
    async def test_none_health_port_no_polls(self):
        """health_port=None → no health polls, TimeoutError on deadline."""
        prov, _ = _make_provisioner(health_port=None, deadline_sec=0.3)

        with pytest.raises(asyncio.TimeoutError, match="deadline exceeded"):
            await prov._wait_for_registration("evt-test001", 0.3, 0.05, 60)

        assert "evt-test001" not in prov._pending


# ===== Phase 2: Sidecar /health Probe Tests =====


class TestHealthProbeSuccess:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_health_probe_success(self, mock_httpx_get):
        """200 from /health → reason=sidecar_healthy, status=RUNNING."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        mock_httpx_get.return_value = MagicMock(status_code=200)
        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "pod-health"
        pod.metadata.uid = "uid-001"
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.5"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        result = adapter._poll_sync("evt-health")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_healthy"
        mock_httpx_get.assert_called_once_with("http://10.0.0.5:9090/health", timeout=2.0)


class TestHealthProbeNotReady:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_health_probe_not_ready(self, mock_httpx_get):
        """Health timeout, not previously healthy → reason=sidecar_not_ready, RUNNING."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        mock_httpx_get.side_effect = httpx.TimeoutException("timeout")
        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "pod-boot"
        pod.metadata.uid = "uid-002"
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.6"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        result = adapter._poll_sync("evt-boot")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_not_ready"


class TestHealthProbeCrashDetection:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_health_probe_crash_detection(self, mock_httpx_get):
        """Healthy → 2 consecutive failures → FAILED sidecar_crashed."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "pod-crash"
        pod.metadata.uid = "uid-003"
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.7"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        # First poll: healthy
        mock_httpx_get.return_value = MagicMock(status_code=200)
        r1 = adapter._poll_sync("evt-crash")
        assert r1.reason == "sidecar_healthy"

        # Second poll: failure #1
        mock_httpx_get.side_effect = ConnectionError("refused")
        r2 = adapter._poll_sync("evt-crash")
        assert r2.status == SpawnStatus.RUNNING
        assert r2.reason == "sidecar_suspect"

        # Third poll: failure #2 → FAILED
        r3 = adapter._poll_sync("evt-crash")
        assert r3.status == SpawnStatus.FAILED
        assert "sidecar_crashed" in r3.reason


class TestSingleMissNotFatal:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_single_miss_after_healthy_not_fatal(self, mock_httpx_get):
        """Healthy then ONE failure → RUNNING sidecar_suspect (not FAILED)."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "pod-flap"
        pod.metadata.uid = "uid-004"
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.8"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        # Healthy first
        mock_httpx_get.return_value = MagicMock(status_code=200)
        adapter._poll_sync("evt-flap")

        # Single failure
        mock_httpx_get.side_effect = ConnectionError("blip")
        result = adapter._poll_sync("evt-flap")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_suspect"


class TestRetryResetsHealthState:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_retry_resets_health_state(self, mock_httpx_get):
        """New pod UID on retry → state resets, first failure on new pod = RUNNING."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        # Old pod was healthy
        old_pod = MagicMock()
        old_pod.metadata.name = "pod-old"
        old_pod.metadata.uid = "uid-old"
        old_pod.status.phase = "Running"
        old_pod.status.pod_ip = "10.0.0.9"
        old_pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        old_pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[old_pod])

        mock_httpx_get.return_value = MagicMock(status_code=200)
        adapter._poll_sync("evt-retry")

        # New pod (different UID) — first probe fails
        new_pod = MagicMock()
        new_pod.metadata.name = "pod-new"
        new_pod.metadata.uid = "uid-new"
        new_pod.status.phase = "Running"
        new_pod.status.pod_ip = "10.0.0.10"
        new_pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        new_pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[new_pod])

        mock_httpx_get.side_effect = ConnectionError("refused")
        result = adapter._poll_sync("evt-retry")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_not_ready"


class TestNoPodIpSkipsProbe:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_no_pod_ip_skips_probe(self, mock_httpx_get):
        """pod_ip=None → RUNNING, no HTTP call attempted."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "pod-noip"
        pod.metadata.uid = "uid-noip"
        pod.status.phase = "Running"
        pod.status.pod_ip = None
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        result = adapter._poll_sync("evt-noip")
        assert result.status == SpawnStatus.RUNNING
        mock_httpx_get.assert_not_called()


class TestClearEventRemovesState:
    def test_clear_event_removes_state(self):
        """clear_event removes health state for given event."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter, _PodHealthState

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._health_state["evt-clear"] = _PodHealthState(
            pod_uid="uid-x", was_healthy=True,
            consecutive_misses=0, boot_first_seen=0.0,
        )

        adapter.clear_event("evt-clear")
        assert "evt-clear" not in adapter._health_state

    def test_clear_event_noop_on_missing(self):
        """clear_event on unknown event_id is a no-op."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter.clear_event("evt-nonexistent")


class TestBootTimeout:
    @patch("src.adapters.spawn_health.time.monotonic")
    @patch("src.adapters.spawn_health.httpx.get")
    def test_boot_timeout_never_healthy(self, mock_httpx_get, mock_monotonic):
        """Never healthy + 120s+ elapsed → FAILED sidecar_boot_timeout."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        mock_httpx_get.side_effect = ConnectionError("refused")
        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "pod-stuck"
        pod.metadata.uid = "uid-stuck"
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.11"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        # First poll at t=100 — establishes boot_first_seen
        mock_monotonic.return_value = 100.0
        r1 = adapter._poll_sync("evt-stuck")
        assert r1.status == SpawnStatus.RUNNING
        assert r1.reason == "sidecar_not_ready"

        # Second poll at t=221 — exceeds 120s boot timeout
        mock_monotonic.return_value = 221.0
        r2 = adapter._poll_sync("evt-stuck")
        assert r2.status == SpawnStatus.FAILED
        assert "sidecar_boot_timeout" in r2.reason


class TestEvaluateHealthWiring:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_evaluate_health_called_only_for_running(self, mock_httpx_get):
        """_poll_sync calls _evaluate_health ONLY when _classify_pod returns RUNNING."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        # FAILED pod — _evaluate_health should NOT be called
        pod_failed = MagicMock()
        pod_failed.metadata.name = "pod-fail"
        pod_failed.metadata.uid = "uid-fail"
        pod_failed.status.phase = "Failed"
        pod_failed.status.pod_ip = "10.0.0.12"
        pod_failed.status.container_statuses = []
        pod_failed.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod_failed])

        result = adapter._poll_sync("evt-wire-fail")
        assert result.status == SpawnStatus.FAILED
        mock_httpx_get.assert_not_called()

        # RUNNING pod — _evaluate_health IS called
        pod_running = MagicMock()
        pod_running.metadata.name = "pod-run"
        pod_running.metadata.uid = "uid-run"
        pod_running.status.phase = "Running"
        pod_running.status.pod_ip = "10.0.0.13"
        pod_running.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod_running.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod_running])
        mock_httpx_get.return_value = MagicMock(status_code=200)

        result = adapter._poll_sync("evt-wire-run")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_healthy"
        mock_httpx_get.assert_called_once()


class TestInstallationIdPropagation:
    """(p)/(q): ensure_agent forwards installation_id to the TaskRun POST body."""

    @pytest.mark.asyncio
    async def test_ensure_agent_with_installation_id_includes_it_in_post_body(self):
        """(p) ensure_agent(event_id, "123") -> POST body includes installation_id."""
        prov, registry = _make_provisioner()
        registry.get_ephemeral = AsyncMock(return_value=None)

        captured = {}

        class _FakeResponse:
            status_code = 202
            def raise_for_status(self):
                pass

        class _FakeAsyncClient:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *exc):
                return False
            async def post(self, url, json):
                captured["json"] = json
                return _FakeResponse()

        with patch("httpx.AsyncClient", return_value=_FakeAsyncClient()):
            with patch.object(prov, "_wait_for_registration", new_callable=AsyncMock) as mock_wait:
                mock_wait.return_value = MagicMock()
                await prov.ensure_agent("evt-install001", "123")

        assert captured["json"]["installation_id"] == "123"
        assert captured["json"]["event_id"] == "evt-install001"

    @pytest.mark.asyncio
    async def test_ensure_agent_without_installation_id_sends_empty_string(self):
        """(q) ensure_agent(event_id) -> sends installation_id="" (default, backward compat)."""
        prov, registry = _make_provisioner()
        registry.get_ephemeral = AsyncMock(return_value=None)

        captured = {}

        class _FakeResponse:
            status_code = 202
            def raise_for_status(self):
                pass

        class _FakeAsyncClient:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *exc):
                return False
            async def post(self, url, json):
                captured["json"] = json
                return _FakeResponse()

        with patch("httpx.AsyncClient", return_value=_FakeAsyncClient()):
            with patch.object(prov, "_wait_for_registration", new_callable=AsyncMock) as mock_wait:
                mock_wait.return_value = MagicMock()
                await prov.ensure_agent("evt-install002")

        assert captured["json"]["installation_id"] == ""


class TestModelPropagation:
    """ensure_agent forwards `model` to the TaskRun POST body -- conditionally.

    An empty string must NOT be sent: it would override the TriggerTemplate's
    Helm-configured default (see ephemeral-model-routing plan, Step 6).
    """

    @staticmethod
    def _fake_client(captured: dict):
        class _FakeResponse:
            status_code = 202
            def raise_for_status(self):
                pass

        class _FakeAsyncClient:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *exc):
                return False
            async def post(self, url, json):
                captured["json"] = json
                return _FakeResponse()

        return _FakeAsyncClient()

    @pytest.mark.asyncio
    async def test_model_included_when_non_empty(self):
        """(a) ensure_agent(event_id, model="claude-opus-4-6[1m]") -> POST body includes model."""
        prov, registry = _make_provisioner()
        registry.get_ephemeral = AsyncMock(return_value=None)
        captured = {}

        with patch("httpx.AsyncClient", return_value=self._fake_client(captured)):
            with patch.object(prov, "_wait_for_registration", new_callable=AsyncMock) as mock_wait:
                mock_wait.return_value = MagicMock()
                await prov.ensure_agent("evt-model001", model="claude-opus-4-6[1m]")

        assert captured["json"]["model"] == "claude-opus-4-6[1m]"

    @pytest.mark.asyncio
    async def test_model_omitted_when_empty(self):
        """(b) ensure_agent(event_id) with no model -> "model" key absent from POST body
        (so the TriggerTemplate's Helm default takes effect instead of an empty override)."""
        prov, registry = _make_provisioner()
        registry.get_ephemeral = AsyncMock(return_value=None)
        captured = {}

        with patch("httpx.AsyncClient", return_value=self._fake_client(captured)):
            with patch.object(prov, "_wait_for_registration", new_callable=AsyncMock) as mock_wait:
                mock_wait.return_value = MagicMock()
                await prov.ensure_agent("evt-model002")

        assert "model" not in captured["json"]

    @pytest.mark.asyncio
    async def test_retry_path_passes_model(self):
        """(c) retry after a transient failure still forwards model to the second POST."""
        prov, registry = _make_provisioner()
        registry.get_ephemeral = AsyncMock(return_value=None)

        call_count = 0
        captured_calls = []

        async def flaky_trigger(event_id, installation_id="", model="", cli=""):
            nonlocal call_count
            call_count += 1
            captured_calls.append(model)
            if call_count == 1:
                raise httpx.HTTPError("transient")

        with patch.object(prov, "_trigger_taskrun", side_effect=flaky_trigger):
            with patch.object(prov, "_cancel_taskrun", new_callable=AsyncMock):
                with patch("asyncio.sleep", new_callable=AsyncMock):
                    with patch.object(prov, "_wait_for_registration", new_callable=AsyncMock) as mock_wait:
                        mock_wait.return_value = MagicMock()
                        await prov.ensure_agent("evt-model003", model="claude-sonnet-5")

        assert captured_calls == ["claude-sonnet-5", "claude-sonnet-5"]


class TestCrossCLIMismatchRealPath:
    """Exercises the ACTUAL ensure_agent() cross-CLI-mismatch branch against a
    real AgentRegistry (not a wholesale AsyncMock) -- covers the busy-check
    guard and the synchronous deregistration that closes the cross-CLI race
    window (AgentRegistry.register()'s ephemeral dedup-by-event_id eviction
    and EphemeralProvisioner.terminate_agent()'s synchronous unregister()).

    Only `_trigger_taskrun` (the real Tekton HTTP boundary) is faked; the
    registry, `terminate_agent`, and `_wait_for_registration` all run for
    real, exactly as they would in production.
    """

    @pytest.mark.asyncio
    async def test_idle_mismatch_terminates_and_deregisters_before_respawn(self):
        registry = AgentRegistry()
        prov = EphemeralProvisioner(
            registry=registry, event_listener_url="http://fake:8080",
            deadline_sec=2, poll_interval_sec=0.05, stall_timeout_sec=1,
        )
        registry.set_ephemeral_registered_callback(prov.on_ephemeral_registered)

        old_ws = await _register_ephemeral(registry, "old-agent", "evt-x", cli="claude")

        async def fake_trigger(event_id, installation_id="", model="", cli=""):
            # Models reality: the Tekton POST returns immediately (202), and
            # the new pod registers over its own WS connection some time
            # later -- after _wait_for_registration has already started
            # waiting, not synchronously within _trigger_taskrun itself.
            async def _delayed_register():
                await asyncio.sleep(0.02)
                await _register_ephemeral(registry, "new-agent", event_id, cli=cli)
            asyncio.create_task(_delayed_register())

        with patch.object(prov, "_trigger_taskrun", side_effect=fake_trigger):
            result = await prov.ensure_agent("evt-x", cli="gemini")

        # The stale agent was actually removed from the registry -- not just
        # sent a fire-and-forget WS message -- closing the race window where
        # get_ephemeral() could return it instead of the freshly spawned one.
        assert await registry.get_by_id("old-agent") is None
        assert old_ws.terminated
        assert old_ws.closed

        assert result is not None
        assert result.agent_id == "new-agent"
        assert result.cli == "gemini"

    @pytest.mark.asyncio
    async def test_busy_mismatch_is_not_terminated(self):
        registry = AgentRegistry()
        prov = EphemeralProvisioner(registry=registry, event_listener_url="http://fake:8080")

        await _register_ephemeral(registry, "busy-agent", "evt-y", cli="claude")
        await registry.mark_busy("busy-agent", "evt-y", "task-9", role="explorer")

        with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock) as mock_trigger:
            result = await prov.ensure_agent("evt-y", cli="gemini")

        mock_trigger.assert_not_called()
        assert result is not None
        assert result.agent_id == "busy-agent"
        assert result.cli == "claude"

        # Still registered and still busy -- a mid-task agent must not be
        # killed outright just because a different CLI was requested.
        still = await registry.get_by_id("busy-agent")
        assert still is not None
        assert still.busy is True

    @pytest.mark.asyncio
    async def test_matching_cli_returns_existing_without_touching_registry(self):
        registry = AgentRegistry()
        prov = EphemeralProvisioner(registry=registry, event_listener_url="http://fake:8080")
        await _register_ephemeral(registry, "same-agent", "evt-w", cli="gemini")

        with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock) as mock_trigger:
            result = await prov.ensure_agent("evt-w", cli="gemini")

        mock_trigger.assert_not_called()
        assert result is not None
        assert result.agent_id == "same-agent"
        assert await registry.get_by_id("same-agent") is not None

    @pytest.mark.asyncio
    async def test_registry_dedup_by_event_id_evicts_stale_ephemeral(self):
        """Defense-in-depth at the registry layer: even if a stale ephemeral
        connection for an event_id somehow outlives terminate_agent's own
        deregistration, AgentRegistry.register() itself evicts any other
        ephemeral connection already bound to that event_id."""
        registry = AgentRegistry()
        old_ws = await _register_ephemeral(registry, "old-agent", "evt-z", cli="claude")

        new_ws = await _register_ephemeral(registry, "new-agent", "evt-z", cli="gemini")

        assert await registry.get_by_id("old-agent") is None
        assert old_ws.closed
        assert not new_ws.closed
        found = await registry.get_ephemeral("evt-z")
        assert found is not None
        assert found.agent_id == "new-agent"


class TestSquadHealthProbing:
    @patch("src.adapters.spawn_health.httpx.get")
    def test_squad_pod_probes_all_squad_ports(self, mock_httpx_get):
        """Squad pod probes ports 9091, 9092, 9093, 9094; healthy when all respond."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter, SpawnStatus

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "darwin-squad-evt-s1-abcde"
        pod.metadata.uid = "uid-squad-1"
        pod.metadata.labels = {"darwin.io/roster": "squad", "darwin.io/service-name": "squad-agent"}
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.8"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        mock_httpx_get.return_value = MagicMock(status_code=200)

        result = adapter._poll_sync("evt-s1")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_healthy"
        assert mock_httpx_get.call_count == 4
        probed_urls = [call.args[0] for call in mock_httpx_get.call_args_list]
        for port in (9091, 9092, 9093, 9094):
            assert f"http://10.0.0.8:{port}/health" in probed_urls

    @patch("src.adapters.spawn_health.httpx.get")
    def test_squad_pod_not_ready_if_any_port_unresponsive(self, mock_httpx_get):
        """Squad pod is sidecar_not_ready if one of the 4 sidecars has not booted yet."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter, SpawnStatus

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "darwin-squad-evt-s2-abcde"
        pod.metadata.uid = "uid-squad-2"
        pod.metadata.labels = {"darwin.io/roster": "squad"}
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.9"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        def fake_get(url, timeout=2.0):
            if "9094" in url:
                raise ConnectionError("refused")
            return MagicMock(status_code=200)

        mock_httpx_get.side_effect = fake_get

        result = adapter._poll_sync("evt-s2")
        assert result.status == SpawnStatus.RUNNING
        assert result.reason == "sidecar_not_ready"

    @patch("src.adapters.spawn_health.httpx.get")
    def test_squad_pod_crash_detection(self, mock_httpx_get):
        """Squad pod: all healthy -> 1 sidecar crashes (2 consecutive misses) -> FAILED."""
        from src.adapters.spawn_health import KubernetesSpawnHealthAdapter, SpawnStatus

        adapter = KubernetesSpawnHealthAdapter(namespace="test")
        adapter._initialized = True
        adapter._core_api = MagicMock()

        pod = MagicMock()
        pod.metadata.name = "darwin-squad-evt-s3-abcde"
        pod.metadata.uid = "uid-squad-3"
        pod.metadata.labels = {"darwin.io/roster": "squad"}
        pod.status.phase = "Running"
        pod.status.pod_ip = "10.0.0.10"
        pod.status.container_statuses = [
            MagicMock(state=MagicMock(waiting=None, terminated=None, running=MagicMock()), started=True),
        ]
        pod.status.init_container_statuses = []
        adapter._core_api.list_namespaced_pod.return_value = MagicMock(items=[pod])

        # Poll 1: all healthy
        mock_httpx_get.return_value = MagicMock(status_code=200)
        r1 = adapter._poll_sync("evt-s3")
        assert r1.reason == "sidecar_healthy"

        # Poll 2: developer (9093) crashes
        def crash_dev(url, timeout=2.0):
            if "9093" in url:
                raise ConnectionError("refused")
            return MagicMock(status_code=200)

        mock_httpx_get.side_effect = crash_dev
        r2 = adapter._poll_sync("evt-s3")
        assert r2.status == SpawnStatus.RUNNING
        assert r2.reason == "sidecar_suspect"

        # Poll 3: still crashed -> FAILED
        r3 = adapter._poll_sync("evt-s3")
        assert r3.status == SpawnStatus.FAILED
        assert "sidecar_crashed" in r3.reason


class TestPoisonInvariants:
    def test_t17_helm_timeout_invariant(self):
        import re
        from pathlib import Path
        helm_path = Path(__file__).resolve().parents[1] / "helm" / "templates" / "tekton-eventlistener.yaml"
        content = helm_path.read_text()
        assert re.search(r'timeout:\s*"120s"', content), "Helm timeout invariant not found"
        from src.agents.pod_poison import POISON_PRUNE_FALLBACK_DELAY_S
        assert 120 < POISON_PRUNE_FALLBACK_DELAY_S

    @pytest.mark.asyncio
    async def test_t17_retired_pods_and_squad_spawn(self):
        prov, registry = _make_provisioner()
        prov._retired_pods = {"evt-1": {"pod-retired"}}
        prov._squad_spawn_started = {"evt-1": 1.0}
        prov._cancel_taskrun = AsyncMock()
        await prov.terminate_agent("evt-1")
        assert "evt-1" not in prov._squad_spawn_started
        
        prov._retired_pods = {"evt-1": {"pod-retired"}}
        prov._health_port = AsyncMock()
        prov._health_port.poll_spawn_status = AsyncMock(side_effect=[
            SpawnPollResult(SpawnStatus.FAILED, "Succeeded", "pod-retired"),
            SpawnPollResult(SpawnStatus.PENDING, "", "pod-new")
        ])
        new_conn = MagicMock()
        registry.get_ephemeral = AsyncMock(side_effect=[None, None, new_conn])
        
        c = await prov._wait_for_registration("evt-1", deadline_sec=5, poll_interval_sec=0.01, stall_timeout_sec=5, role="test-role")
        assert c is new_conn
        assert prov._health_port.poll_spawn_status.await_count >= 1

    @pytest.mark.asyncio
    async def test_t17c_ensure_agent_scans_poisoned(self):
        prov, registry = _make_provisioner()
        mock_conn = MagicMock(ws=AsyncMock(), ephemeral=True, bound_event_id="evt-1", poisoned=True, pod_name="pod-poison", agent_id="agent-1")
        registry.get_all_by_event.return_value = [mock_conn]
        prov._trigger_taskrun = AsyncMock()
        prov._wait_for_registration = AsyncMock()
        
        await prov.ensure_agent("evt-1")
        
        mock_conn.ws.send_json.assert_awaited_with({"type": "terminate", "event_id": "evt-1"})
        mock_conn.ws.close.assert_awaited_once()
        registry.unregister.assert_awaited_with("agent-1", retryable=True)
        assert "pod-poison" in prov._retired_pods["evt-1"]

    @pytest.mark.asyncio
    async def test_ensure_agent_scans_poisoned_continues_cleanup_on_broken_pipe(self):
        prov, registry = _make_provisioner()
        ws_mock = AsyncMock()
        ws_mock.send_json.side_effect = RuntimeError("broken pipe")
        mock_conn = MagicMock(ws=ws_mock, ephemeral=True, bound_event_id="evt-2", poisoned=True, pod_name="pod-poison2", agent_id="agent-2")
        registry.get_all_by_event.return_value = [mock_conn]
        prov._trigger_taskrun = AsyncMock()
        prov._wait_for_registration = AsyncMock()
        
        await prov.ensure_agent("evt-2")
        
        ws_mock.send_json.assert_awaited_with({"type": "terminate", "event_id": "evt-2"})
        ws_mock.close.assert_awaited_once()
        registry.unregister.assert_awaited_with("agent-2", retryable=True)
        assert "pod-poison2" in prov._retired_pods["evt-2"]

    @pytest.mark.asyncio
    async def test_t17d_all_siblings_poisoned_recycle(self):
        prov, registry = _make_provisioner()
        mock_conn = MagicMock(agent_id="agent-1", pod_name="pod-x", bound_event_id="evt-1", ephemeral=True, poisoned=True, ws=AsyncMock())
        registry.get_all_by_event.return_value = [mock_conn]
        
        prov._cancel_taskrun = AsyncMock()
        await prov.terminate_agent("evt-1", for_recycle=True)
        mock_conn.ws.send_json.assert_awaited()
        prov._cancel_taskrun.assert_not_awaited()
        
        mock_conn.ws.send_json.side_effect = RuntimeError("closed")
        await prov.terminate_agent("evt-1", for_recycle=True)
        prov._cancel_taskrun.assert_awaited()
        
        prov._cancel_taskrun.reset_mock()
        mock_conn.ws.send_json.side_effect = None
        registry.get_all_by_event.return_value = []
        registry.get_known_pods = AsyncMock(return_value={"pod-x"})
        registry.clear_poisoned_pods = AsyncMock()
        registry.clear_known_pods = AsyncMock()
        
        await prov.terminate_agent("evt-1", for_recycle=False, clear_tracking=True)
        prov._cancel_taskrun.assert_awaited_once()
        registry.clear_poisoned_pods.assert_awaited_once_with("evt-1")
        registry.clear_known_pods.assert_awaited_once_with("evt-1")


class TestCancelSafeSpawnTrackingAndDeadlineBudget:
    """Step 3a (T-11/T-13): cancel-safe _spawned_events tracking, fail-closed cap, and deadline_sec budget."""

    @pytest.mark.asyncio
    async def test_cancelled_ensure_agent_attempt1_still_cancels_taskrun(self):
        """T-13: externally cancelling ensure_agent() mid-spawn on attempt 1 still prunes TaskRun."""
        prov, registry = _make_provisioner(deadline_sec=60, poll_interval_sec=5.0)
        registry.get_ephemerals = AsyncMock(return_value=[])
        trigger_done = asyncio.Event()

        async def fake_trigger(event_id, installation_id="", model="", cli="", roster="", role=""):
            trigger_done.set()

        cancel_spy = AsyncMock()
        with patch.object(prov, "_trigger_taskrun", side_effect=fake_trigger):
            with patch.object(prov, "_cancel_taskrun", cancel_spy):
                task = asyncio.create_task(prov.ensure_agent("evt-cancel-a1"))
                await asyncio.wait_for(trigger_done.wait(), timeout=1.0)
                await asyncio.sleep(0)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task

                # _pending was cleared by _wait_for_registration's finally block
                assert "evt-cancel-a1" not in prov._pending
                await prov.terminate_agent("evt-cancel-a1")

        cancel_spy.assert_awaited_once_with("evt-cancel-a1")

    @pytest.mark.asyncio
    async def test_cancelled_ensure_agent_attempt2_still_cancels_taskrun(self):
        """T-13: externally cancelling ensure_agent() mid-spawn on attempt 2 still prunes TaskRun."""
        prov, registry = _make_provisioner(deadline_sec=60, poll_interval_sec=5.0)
        registry.get_ephemerals = AsyncMock(return_value=[])
        attempt = 0
        attempt2_waiting = asyncio.Event()

        async def fake_trigger(event_id, installation_id="", model="", cli="", roster="", role=""):
            nonlocal attempt
            attempt += 1

        real_wait = prov._wait_for_registration

        async def fake_wait(event_id, *args, **kwargs):
            if attempt == 1:
                raise asyncio.TimeoutError("attempt 1 timeout")
            attempt2_waiting.set()
            return await real_wait(event_id, *args, **kwargs)

        cancel_spy = AsyncMock()
        with patch.object(prov, "_trigger_taskrun", side_effect=fake_trigger):
            with patch.object(prov, "_wait_for_registration", side_effect=fake_wait):
                with patch.object(prov, "_cancel_taskrun", cancel_spy):
                    with patch("asyncio.sleep", new_callable=AsyncMock):
                        task = asyncio.create_task(prov.ensure_agent("evt-cancel-a2"))
                        await asyncio.wait_for(attempt2_waiting.wait(), timeout=1.0)
                        await asyncio.sleep(0)
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task

                        # Attempt 1 cleanup already ran once; reset to verify terminate_agent prunes attempt 2.
                        cancel_spy.reset_mock()
                        assert "evt-cancel-a2" not in prov._pending
                        await prov.terminate_agent("evt-cancel-a2")

        cancel_spy.assert_awaited_once_with("evt-cancel-a2")

    @pytest.mark.asyncio
    async def test_clear_event_tracking_clears_spawned_events(self):
        """T-13: clear_event_tracking() removes event_id from _spawned_events."""
        prov, _ = _make_provisioner(deadline_sec=60, poll_interval_sec=5.0)
        trigger_done = asyncio.Event()

        async def fake_trigger(event_id, installation_id="", model="", cli="", roster="", role=""):
            trigger_done.set()

        with patch.object(prov, "_trigger_taskrun", side_effect=fake_trigger):
            task = asyncio.create_task(prov.ensure_agent("evt-clear-tracked"))
            await asyncio.wait_for(trigger_done.wait(), timeout=1.0)
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        assert "evt-clear-tracked" in prov._spawned_events
        await prov.clear_event_tracking("evt-clear-tracked")
        assert "evt-clear-tracked" not in prov._spawned_events

    @pytest.mark.asyncio
    async def test_spawned_events_overflow_fails_closed_and_pops_squad_spawn_started(self):
        """T-13: exceeding 1024 tracked spawns raises RuntimeError without evicting existing keys or leaking _squad_spawn_started."""
        prov, _ = _make_provisioner(deadline_sec=60)
        existing = {f"evt-live-{i:04d}": None for i in range(1024)}
        prov._spawned_events = dict(existing)

        trigger_spy = AsyncMock()
        with patch.object(prov, "_trigger_taskrun", trigger_spy):
            with patch.object(
                prov,
                "_wait_for_registration",
                new_callable=AsyncMock,
                return_value=FakeAgent(event_id="evt-overflow-squad"),
            ):
                with pytest.raises(RuntimeError, match="1024"):
                    await prov.ensure_agent("evt-overflow-squad", roster="squad", role="sysadmin")

        trigger_spy.assert_not_awaited()
        assert len(prov._spawned_events) == 1024
        assert set(existing.keys()) == set(prov._spawned_events.keys())
        assert "evt-overflow-squad" not in prov._squad_spawn_started

    @pytest.mark.asyncio
    async def test_spawned_events_retrack_existing_key_at_cap_succeeds(self):
        """An already-tracked event_id may re-spawn while len(_spawned_events) == 1024."""
        prov, _ = _make_provisioner(deadline_sec=60)
        prov._spawned_events = {f"evt-live-{i:04d}": None for i in range(1023)}
        prov._spawned_events["evt-reuse"] = None
        agent = FakeAgent(event_id="evt-reuse")

        with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock):
            with patch.object(prov, "_wait_for_registration", new_callable=AsyncMock, return_value=agent):
                result = await prov.ensure_agent("evt-reuse")

        assert result is agent
        assert len(prov._spawned_events) == 1024
        assert "evt-reuse" in prov._spawned_events

    @pytest.mark.asyncio
    async def test_ensure_agent_deadline_subtracts_spawn_elapsed_from_attempt1_wait(self, monkeypatch):
        """T-11: ensure_agent(deadline_sec=...) subtracts _spawn() elapsed (via loop.time()) from attempt1_wait."""
        prov, _ = _make_provisioner(deadline_sec=300.0)
        loop = asyncio.get_running_loop()
        now = [100.0]
        monkeypatch.setattr(loop, "time", lambda: now[0])
        monkeypatch.setattr("src.agents.ephemeral_provisioner.time.monotonic", lambda: now[0])

        async def slow_trigger(event_id, installation_id="", model="", cli="", roster="", role=""):
            now[0] += 15.0

        seen_deadlines: list[float] = []
        agent = FakeAgent(event_id="evt-dl-sub")

        async def fake_wait(event_id, deadline_sec, *args, **kwargs):
            seen_deadlines.append(deadline_sec)
            return agent

        with patch.object(prov, "_trigger_taskrun", side_effect=slow_trigger):
            with patch.object(prov, "_wait_for_registration", side_effect=fake_wait):
                result = await prov.ensure_agent("evt-dl-sub", deadline_sec=60.0)

        assert result is agent
        assert len(seen_deadlines) == 1
        assert seen_deadlines[0] == pytest.approx(45.0)

    @pytest.mark.asyncio
    async def test_ensure_agent_deadline_skips_retry_before_sleep_when_budget_low(self, monkeypatch):
        """T-12: remaining budget < 20.0s after attempt 1 skips asyncio.sleep(5) and increments _infra_failures."""
        prov, _ = _make_provisioner(deadline_sec=300.0)
        loop = asyncio.get_running_loop()
        now = [100.0]
        monkeypatch.setattr(loop, "time", lambda: now[0])
        monkeypatch.setattr("src.agents.ephemeral_provisioner.time.monotonic", lambda: now[0])

        async def fake_trigger(event_id, installation_id="", model="", cli="", roster="", role=""):
            now[0] += 5.0

        async def failing_wait(event_id, deadline_sec, *args, **kwargs):
            now[0] += 20.0  # total elapsed = 25s -> remaining = 15s (< 20.0s)
            raise asyncio.TimeoutError("attempt 1 timeout")

        sleep_spy = AsyncMock()
        cancel_spy = AsyncMock()
        trigger_spy = AsyncMock(side_effect=fake_trigger)
        with patch.object(prov, "_trigger_taskrun", trigger_spy):
            with patch.object(prov, "_wait_for_registration", side_effect=failing_wait):
                with patch.object(prov, "_cancel_taskrun", cancel_spy):
                    with patch("asyncio.sleep", sleep_spy):
                        result = await prov.ensure_agent("evt-dl-skip", deadline_sec=40.0)

        assert result == INFRA_SENTINEL
        assert prov._infra_failures.get("evt-dl-skip") == 1
        sleep_spy.assert_not_awaited()
        assert trigger_spy.await_count == 1
        cancel_spy.assert_awaited_once_with("evt-dl-skip")

    @pytest.mark.asyncio
    async def test_ensure_agent_deadline_caps_attempt2_retry_wait(self, monkeypatch):
        """T-11: when remaining budget >= 20.0s, attempt 2 runs after sleep(5) with capped retry_deadline."""
        prov, _ = _make_provisioner(deadline_sec=300.0)
        loop = asyncio.get_running_loop()
        now = [100.0]
        monkeypatch.setattr(loop, "time", lambda: now[0])
        monkeypatch.setattr("src.agents.ephemeral_provisioner.time.monotonic", lambda: now[0])

        attempt = 0

        async def fake_trigger(event_id, installation_id="", model="", cli="", roster="", role=""):
            nonlocal attempt
            attempt += 1
            now[0] += 2.0

        async def fake_sleep(delay):
            now[0] += delay

        seen_deadlines: list[float] = []
        agent = FakeAgent(event_id="evt-dl-retry")

        async def fake_wait(event_id, deadline_sec, *args, **kwargs):
            seen_deadlines.append(deadline_sec)
            if len(seen_deadlines) == 1:
                now[0] += 8.0  # total elapsed after attempt 1 = 10s -> remaining = 30s (>= 20s)
                raise asyncio.TimeoutError("attempt 1 timeout")
            return agent

        sleep_spy = AsyncMock(side_effect=fake_sleep)
        with patch.object(prov, "_trigger_taskrun", side_effect=fake_trigger):
            with patch.object(prov, "_wait_for_registration", side_effect=fake_wait):
                with patch.object(prov, "_cancel_taskrun", new_callable=AsyncMock):
                    with patch("asyncio.sleep", sleep_spy):
                        result = await prov.ensure_agent("evt-dl-retry", deadline_sec=40.0)

        assert result is agent
        sleep_spy.assert_awaited_once_with(5)
        # Attempt 1 wait: 40 - 2 = 38. Attempt 2 wait: 40 - (2 + 8 + 5 + 2) = 23.
        assert seen_deadlines == [pytest.approx(38.0), pytest.approx(23.0)]

    @pytest.mark.asyncio
    async def test_ensure_agent_deadline_clamps_to_default_when_larger(self, monkeypatch):
        """deadline_sec larger than self._deadline_sec clamps down to self._deadline_sec."""
        prov, _ = _make_provisioner(deadline_sec=120.0)
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "time", lambda: 100.0)
        monkeypatch.setattr("src.agents.ephemeral_provisioner.time.monotonic", lambda: 100.0)

        seen_deadlines: list[float] = []
        agent = FakeAgent(event_id="evt-dl-cap")

        async def fake_wait(event_id, deadline_sec, *args, **kwargs):
            seen_deadlines.append(deadline_sec)
            return agent

        with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock):
            with patch.object(prov, "_wait_for_registration", side_effect=fake_wait):
                result = await prov.ensure_agent("evt-dl-cap", deadline_sec=999.0)

        assert result is agent
        assert seen_deadlines == [pytest.approx(120.0)]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("bad_deadline", [0, -1, True, float("nan"), float("inf")])
    async def test_ensure_agent_invalid_deadline_warns_and_falls_back(
        self, monkeypatch, caplog, bad_deadline
    ):
        """Invalid deadline_sec logs a warning and falls back to self._deadline_sec."""
        import logging

        prov, _ = _make_provisioner(deadline_sec=120.0)
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "time", lambda: 100.0)
        monkeypatch.setattr("src.agents.ephemeral_provisioner.time.monotonic", lambda: 100.0)

        seen_deadlines: list[float] = []
        agent = FakeAgent(event_id="evt-dl-bad")

        async def fake_wait(event_id, deadline_sec, *args, **kwargs):
            seen_deadlines.append(deadline_sec)
            return agent

        with caplog.at_level(logging.WARNING):
            with patch.object(prov, "_trigger_taskrun", new_callable=AsyncMock):
                with patch.object(prov, "_wait_for_registration", side_effect=fake_wait):
                    result = await prov.ensure_agent("evt-dl-bad", deadline_sec=bad_deadline)

        assert result is agent
        assert seen_deadlines == [pytest.approx(120.0)]
        assert any("deadline_sec" in rec.getMessage() for rec in caplog.records if rec.levelno >= logging.WARNING)

@pytest.mark.asyncio
async def test_spawn_non_retryable_error_pops_spawned_events() -> None:
    registry = AsyncMock()
    registry.get_ephemeral.return_value = None
    prov = EphemeralProvisioner(registry, "http://fake")
    
    async def bad_trigger(*args, **kwargs):
        raise ValueError("bad config")
        
    with patch.object(prov, "_trigger_taskrun", side_effect=bad_trigger):
        with pytest.raises(ValueError, match="bad config"):
            await prov.ensure_agent("evt-non-retry")
            
    assert "evt-non-retry" not in prov._spawned_events

@pytest.mark.asyncio
async def test_ensure_agent_spawn_timeout_attempt_1(caplog) -> None:
    import logging
    registry = AsyncMock()
    registry.get_ephemeral.return_value = None
    prov = EphemeralProvisioner(registry, "http://fake", deadline_sec=30.0)
    
    async def mock_spawn(*args, **kwargs):
        # advance time past deadline
        pass
        
    loop = asyncio.get_running_loop()
    
    def fake_time():
        # First call is spawn_start, second is after spawn
        if not hasattr(fake_time, "calls"):
            fake_time.calls = 0
        fake_time.calls += 1
        if fake_time.calls == 1:
            return 100.0
        return 131.0 # 31s elapsed
        
    with patch.object(loop, "time", side_effect=fake_time):
        with patch.object(prov, "_spawn", side_effect=mock_spawn):
            with patch.object(prov, "_wait_for_registration") as mock_wait:
                with patch.object(prov, "_cancel_taskrun") as mock_cancel:
                    with patch("asyncio.sleep", new_callable=AsyncMock): # skip the 5s retry sleep
                        # We need it to NOT hit the retry budget cutoff (which is < 20.0s)
                        # Wait, the budget check in attempt 1: if attempt1_wait <= 0.0: raise asyncio.TimeoutError
                        # then the except block catches it, checks bounded_deadline remaining:
                        # bounded_deadline - (loop.time() - spawn_start) < 20.0
                        # 30.0 - (131.0 - 100.0) = -1.0 < 20.0 => returns INFRA_SENTINEL.
                        with caplog.at_level(logging.WARNING):
                            res = await prov.ensure_agent("evt-t1", deadline_sec=30.0)
                        
    assert res == INFRA_SENTINEL
    mock_wait.assert_not_called()
    mock_cancel.assert_called_once()
    assert any("Spawn deadline exhausted before registration wait" in rec.getMessage() for rec in caplog.records)


@pytest.mark.asyncio
async def test_ensure_agent_spawn_timeout_retry(caplog) -> None:
    import httpx
    import logging
    registry = AsyncMock()
    registry.get_ephemeral.return_value = None
    prov = EphemeralProvisioner(registry, "http://fake", deadline_sec=60.0)
    
    loop = asyncio.get_running_loop()
    
    def fake_time():
        if not hasattr(fake_time, "calls"):
            fake_time.calls = 0
        fake_time.calls += 1
        if fake_time.calls == 1:
            return 100.0
        elif fake_time.calls == 2:
            return 105.0 # After attempt 1 fail, budget remaining = 60 - 5 = 55s (> 20s, so it retries)
        elif fake_time.calls == 3:
            return 165.0 # After retry spawn, total elapsed 65s > 60s deadline
        return 165.0
        
    async def mock_spawn(*args, **kwargs):
        if not hasattr(mock_spawn, "calls"):
            mock_spawn.calls = 0
        mock_spawn.calls += 1
        if mock_spawn.calls == 1:
            raise httpx.ConnectError("transient")
        # Attempt 2 just returns, fake_time will make it seem slow
            
    with patch.object(loop, "time", side_effect=fake_time):
        with patch.object(prov, "_spawn", side_effect=mock_spawn):
            with patch.object(prov, "_wait_for_registration") as mock_wait:
                with patch.object(prov, "_cancel_taskrun") as mock_cancel:
                    with patch("asyncio.sleep", new_callable=AsyncMock):
                        with caplog.at_level(logging.WARNING):
                            res = await prov.ensure_agent("evt-t2", deadline_sec=60.0)
                        
    assert res == INFRA_SENTINEL
    mock_wait.assert_not_called()
    assert prov._infra_failures["evt-t2"] == 1
    assert any("Spawn deadline exhausted before retry wait" in rec.getMessage() for rec in caplog.records)

@pytest.mark.asyncio
async def test_ensure_agent_failure_pops_spawned_events():
    import httpx
    registry = AsyncMock()
    registry.get_ephemeral = AsyncMock(return_value=None)
    prov = EphemeralProvisioner(registry, "http://fake", deadline_sec=60.0)
    
    async def mock_spawn(*args, **kwargs):
        raise httpx.ConnectError("fail")
        
    with patch.object(prov, "_spawn", side_effect=mock_spawn):
        with patch.object(prov, "_cancel_taskrun"):
            with patch("asyncio.sleep", new_callable=AsyncMock):
                res = await prov.ensure_agent("evt-pop", deadline_sec=60.0)
                
    assert res == INFRA_SENTINEL
    assert "evt-pop" not in prov._spawned_events


@pytest.mark.asyncio
@pytest.mark.parametrize("ws_send_fails", [False, True])
async def test_terminate_agent_for_recycle_clears_spawned_events(ws_send_fails):
    registry = AsyncMock()
    prov = EphemeralProvisioner(registry, "http://fake")
    prov._spawned_events["evt-term"] = None
    
    agent = AsyncMock()
    agent.ws = AsyncMock()
    agent.ephemeral = True
    if ws_send_fails:
        agent.ws.send_json.side_effect = RuntimeError("closed")
    registry.get_all_by_event = AsyncMock(return_value=[agent])
    registry.get_ephemerals = AsyncMock(return_value=[agent])
    registry.get_ephemeral = AsyncMock(return_value=agent)
    
    with patch.object(prov, "_cancel_taskrun") as mock_cancel:
        await prov.terminate_agent("evt-term", for_recycle=True)
        
    assert "evt-term" not in prov._spawned_events
    if ws_send_fails:
        mock_cancel.assert_called_once_with("evt-term")
    else:
        mock_cancel.assert_not_called()
