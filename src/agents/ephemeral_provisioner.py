# BlackBoard/src/agents/ephemeral_provisioner.py
# @ai-rules:
# 1. [Pattern]: Pure plumbing -- spawns/terminates ephemeral agents via Tekton EventListener webhook.
# 2. [Pattern]: Hybrid wait_for loop with injected SpawnHealthPort for pod-aware spawn tracking.
# 3. [Constraint]: NO capacity logic here. Per-source WIP gating lives in Brain (event-based, not agent-based).
# 4. [Constraint]: One agent per event. Role switching handled by WS msg.role, not new containers.
# 5. [Pattern]: Circuit breaker: MAX_INFRA_FAILURES consecutive Tekton failures -> fall back to sidecar (returns None).
#    SpawnFailed (terminal pod) follows the same retry-once-then-sentinel path as timeout.
# 6. [Gotcha]: `model` is only added to the POST body when non-empty (`if model: payload["model"] = model`).
#    An empty string in the body would override the TriggerTemplate's Helm-configured default.
"""Ephemeral agent provisioner -- spawns on-call agents via Tekton TaskRun."""
from __future__ import annotations

import asyncio
import logging
import inspect
import time
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import httpx
from redis.exceptions import RedisError

from ..iam.ports_task_token import TaskTokenPort
from ..iam.runtime import get_task_token_mode, get_task_token_port
from .llm.types import is_positive_finite_timeout
from src.observers.k8s_constants import SpawnStatus, SpawnPollResult

if TYPE_CHECKING:
    from ..adapters.k8s_nonce_secret import RegNonceSecretPort
    from .agent_registry import AgentConnection, AgentRegistry


@runtime_checkable
class SpawnHealthPort(Protocol):
    """Port for polling ephemeral agent pod health during spawn."""
    async def poll_spawn_status(self, event_id: str) -> SpawnPollResult: ...
    def clear_event(self, event_id: str) -> None: ...


class SpawnFailed(Exception):
    """Terminal pod failure — distinct from TimeoutError to separate fast-fail from deadline."""
    pass

logger = logging.getLogger(__name__)

INFRA_SENTINEL = "__EPHEMERAL_INFRA_FAIL__"

MAX_INFRA_FAILURES = 2
SQUAD_ROLES = ("architect", "developer", "sysadmin", "qe")


from dataclasses import dataclass, replace as _dc_replace


@dataclass
class DispatchMetrics:
    """Counters for dispatch outcomes — exposed as immutable snapshot via property.

    Safe: no await points between counter increments (asyncio single-threaded guarantee).
    """
    total: int = 0
    success: int = 0
    infra_fail: int = 0
    circuit_break: int = 0
    sidecar_fallback: int = 0
    spawn_latency_sum: float = 0.0
    spawn_latency_count: int = 0

    @property
    def avg_spawn_latency_sec(self) -> float:
        return (self.spawn_latency_sum / self.spawn_latency_count) if self.spawn_latency_count else 0.0

    @property
    def success_rate_pct(self) -> float:
        return (self.success / self.total * 100) if self.total else 100.0


class EphemeralProvisioner:
    """Provisions ephemeral agents via Tekton EventListener webhook.

    Pure plumbing: spawn an agent for an event, terminate on close.
    Capacity control (per-source WIP limits) lives in the Brain --
    it gates at the event level (NEW -> ACTIVE transition), not
    at the agent level.  By the time ``ensure_agent`` is called the
    Brain has already admitted the event.
    """

    MAX_TRACKED_SPAWNS = 1024

    def __init__(
        self,
        registry: AgentRegistry,
        event_listener_url: str,
        health_port: SpawnHealthPort | None = None,
        deadline_sec: float = 300,
        poll_interval_sec: float = 10,
        stall_timeout_sec: float = 60,
        token_port: TaskTokenPort | None = None,
        nonce_secret_port: RegNonceSecretPort | None = None,
    ) -> None:
        self._registry = registry
        self._url = event_listener_url
        self._health_port = health_port
        self._deadline_sec = deadline_sec
        self._poll_interval_sec = poll_interval_sec
        self._stall_timeout_sec = stall_timeout_sec
        self._token_port = token_port
        self._nonce_secret_port = nonce_secret_port
        self._pending: dict[str, asyncio.Event] = {}
        self._pending_registrations: dict[tuple[str, str | None], list[asyncio.Event]] = {}
        # event_id -> monotonic time of the last darwin-squad-agent spawn POST. One squad
        # pod serves every role for an event, so concurrent ensure_agent() calls for other
        # roles must wait for it to register instead of POSTing duplicate spawns.
        self._squad_spawn_started: dict[str, float] = {}
        self._infra_failures: dict[str, int] = {}
        self._spawned_events: dict[str, None] = {}
        self._dispatch_metrics = DispatchMetrics()
        self._retired_pods: dict[str, set[str]] = {}

    def _track_spawned_event(self, event_id: str) -> None:
        if event_id not in self._spawned_events and len(self._spawned_events) >= self.MAX_TRACKED_SPAWNS:
            logger.error(
                "Max tracked spawns exceeded (%d) for %s; refusing to evict active cleanup state",
                self.MAX_TRACKED_SPAWNS, event_id,
            )
            raise RuntimeError(f"Max tracked spawns exceeded ({self.MAX_TRACKED_SPAWNS}) for {event_id}")
        self._spawned_events[event_id] = None

    def _retire_pod(self, event_id: str, pod_name: str) -> None:
        if event_id not in self._retired_pods:
            while len(self._retired_pods) >= 1024:
                self._retired_pods.pop(next(iter(self._retired_pods.keys())), None)
        self._retired_pods.setdefault(event_id, set()).add(pod_name)

    def _get_token_port(self) -> TaskTokenPort | None:
        return self._token_port if self._token_port is not None else get_task_token_port()

    async def clear_event_tracking(self, event_id: str) -> None:
        self._retired_pods.pop(event_id, None)
        self._spawned_events.pop(event_id, None)
        if (token_port := self._get_token_port()) is not None:
            try:
                await token_port.revoke_event(event_id)
            except Exception as exc:
                logger.warning("Failed to revoke event tokens for %s (%s)", event_id, type(exc).__name__)
        if hasattr(self._registry, "clear_poisoned_pods"):
            res = self._registry.clear_poisoned_pods(event_id)
            if inspect.isawaitable(res): await res
        if hasattr(self._registry, "clear_known_pods"):
            res = self._registry.clear_known_pods(event_id)
            if inspect.isawaitable(res): await res


    def record_dispatch_success(self, latency_sec: float) -> None:
        self._dispatch_metrics.total += 1
        self._dispatch_metrics.success += 1
        self._dispatch_metrics.spawn_latency_sum += latency_sec
        self._dispatch_metrics.spawn_latency_count += 1

    def record_dispatch_infra_fail(self) -> None:
        self._dispatch_metrics.total += 1
        self._dispatch_metrics.infra_fail += 1

    def record_dispatch_circuit_break(self) -> None:
        self._dispatch_metrics.total += 1
        self._dispatch_metrics.circuit_break += 1

    def record_dispatch_sidecar_fallback(self) -> None:
        self._dispatch_metrics.total += 1
        self._dispatch_metrics.sidecar_fallback += 1

    @property
    def dispatch_metrics(self) -> DispatchMetrics:
        return _dc_replace(self._dispatch_metrics)

    def _squad_spawn_inflight(self, event_id: str) -> bool:
        """True while a squad pod spawned for this event may still be starting up."""
        started = self._squad_spawn_started.get(event_id)
        if started is None:
            return False
        if time.monotonic() - started >= self._deadline_sec:
            self._squad_spawn_started.pop(event_id, None)
            return False
        return True

    async def _spawn(
        self, event_id: str, installation_id: str, model: str, cli: str,
        roster: str, role: str | None,
    ) -> None:
        """POST a spawn unless a squad pod for this event is already starting."""
        if roster == "squad":
            if self._squad_spawn_inflight(event_id):
                logger.info(
                    "Squad spawn already in flight for %s -- waiting for role %s instead of re-spawning",
                    event_id, role,
                )
                return
            self._squad_spawn_started[event_id] = time.monotonic()
        try:
            self._track_spawned_event(event_id)
            if roster or role:
                await self._trigger_taskrun(
                    event_id, installation_id, model, cli, roster, role or "",
                )
            else:
                await self._trigger_taskrun(event_id, installation_id, model, cli)
        except Exception as exc:
            self._squad_spawn_started.pop(event_id, None)
            if not isinstance(exc, (httpx.HTTPError, asyncio.TimeoutError, SpawnFailed, RedisError)):
                self._spawned_events.pop(event_id, None)
            raise

    async def ensure_agent(
        self, event_id: str, installation_id: str = "", model: str = "",
        cli: str = "", role: str | None = None, roster: str = "",
        deadline_sec: float | None = None,
    ) -> "AgentConnection | str | None":
        """Ensure an ephemeral agent exists for this event. Spawn if needed.

        `installation_id` (GitHub App installation) is forwarded to the TaskRun as
        GITHUB_INSTALLATION_ID -- the provisioner stays pure and never resolves it itself.

        `model` (per-role model override) is forwarded to the TaskRun as AGENT_MODEL --
        only included in the POST body when non-empty, so an empty value never overrides
        the TriggerTemplate's Helm-configured default.

        `cli` (per-role CLI override) selects the CLI binary (claude/gemini) on the
        TaskRun pod. Only included in the POST body when non-empty, falling back to the
        TriggerTemplate's Helm default ("claude").

        `role` (optional) specifies the requested agent role to wait for and verify.

        `roster` (optional) specifies "squad" or "single" dispatch tier for Tekton routing.

        Returns ``AgentConnection`` on success, or:
        - ``INFRA_SENTINEL``: Tekton unreachable, caller should defer
        - ``None``: circuit breaker tripped, caller should fall back to sidecar

        Side effect: if a cross-CLI mismatch is detected against an *idle*
        existing ephemeral agent for this event, that agent is terminated
        (synchronously deregistered -- see ``terminate_agent``) before a
        replacement is spawned. A *busy* mismatched agent is never killed
        outright; its current task is left to finish and the existing
        (wrong-CLI) connection is returned instead.
        """
        existing = await self._registry.get_ephemeral(event_id, role=role)
        if existing:
            if cli and (not existing.cli or existing.cli != cli):
                if existing.busy:
                    logger.warning(
                        "Cross-CLI mismatch for %s: existing=%s, requested=%s -- "
                        "agent is busy (task=%s), deferring termination until idle",
                        event_id, existing.cli, cli, existing.current_task_id,
                    )
                    return existing
                logger.info(
                    "Cross-CLI mismatch for %s: existing=%s, requested=%s -- terminating for re-spawn",
                    event_id, existing.cli, cli,
                )
                await self.terminate_agent(event_id, clear_tracking=False)
            else:
                return existing

        if hasattr(self._registry, "get_all_by_event"):
            all_conns = await self._registry.get_all_by_event(event_id, include_poisoned=True)
            for conn in all_conns:
                if getattr(conn, "ephemeral", False) and getattr(conn, "poisoned", False):
                    self._retire_pod(event_id, getattr(conn, "pod_name", ""))
                    if (token_port := self._get_token_port()) is not None:
                        try:
                            await token_port.revoke_reconnect(conn.agent_id, event_id)
                        except Exception as exc:
                            logger.warning(
                                "Failed to revoke reconnect for poisoned %s (%s)",
                                getattr(conn, "agent_id", "unknown"), type(exc).__name__,
                            )
                    try:
                        await conn.ws.send_json({"type": "terminate", "event_id": event_id})
                    except Exception:
                        pass
                    try:
                        await conn.ws.close()
                    except Exception:
                        pass
                    await self._registry.unregister(conn.agent_id, retryable=True)

        failures = self._infra_failures.get(event_id, 0)
        if failures >= MAX_INFRA_FAILURES:
            logger.warning(
                "Ephemeral circuit breaker for %s: %d consecutive failures. Falling back to sidecar.",
                event_id, failures,
            )
            self._infra_failures.pop(event_id, None)
            return None

        bounded_deadline: float | None = None
        if deadline_sec is not None:
            if is_positive_finite_timeout(deadline_sec):
                bounded_deadline = min(float(self._deadline_sec), float(deadline_sec))
            else:
                logger.warning(
                    "Invalid deadline_sec=%r for %s; falling back to default %.1fs",
                    deadline_sec, event_id, float(self._deadline_sec),
                )

        loop = asyncio.get_running_loop()
        spawn_start = loop.time()

        try:
            await self._spawn(event_id, installation_id, model, cli, roster, role)
            if bounded_deadline is not None:
                attempt1_wait = bounded_deadline - (loop.time() - spawn_start)
                if attempt1_wait <= 0.0:
                    raise asyncio.TimeoutError(
                        f"Spawn deadline exhausted before registration wait ({bounded_deadline:.1f}s)"
                    )
            else:
                attempt1_wait = self._deadline_sec
            agent = await self._wait_for_registration(
                event_id, attempt1_wait,
                self._poll_interval_sec, self._stall_timeout_sec,
                role=role,
            )
            self._infra_failures.pop(event_id, None)
            return agent
        except (httpx.HTTPError, asyncio.TimeoutError, SpawnFailed, RedisError) as exc:
            logger.warning(
                "Ephemeral dispatch failed for %s (%d/%d): %s. Cleaning up and retrying.",
                event_id, failures + 1, MAX_INFRA_FAILURES, exc or "handshake timeout",
            )
            self._squad_spawn_started.pop(event_id, None)
            await self._cancel_taskrun(event_id)
            self._spawned_events.pop(event_id, None)
            if self._health_port:
                self._health_port.clear_event(event_id)
            await self._delete_event_nonce_secrets(event_id)
            if bounded_deadline is not None and bounded_deadline - (loop.time() - spawn_start) < 20.0:
                self._infra_failures[event_id] = failures + 1
                logger.warning(
                    "Ephemeral retry skipped for %s (%d/%d): remaining budget %.1fs < 20.0s.",
                    event_id, failures + 1, MAX_INFRA_FAILURES,
                    max(0.0, bounded_deadline - (loop.time() - spawn_start)),
                )
                return INFRA_SENTINEL
            await asyncio.sleep(5)

            try:
                await self._spawn(event_id, installation_id, model, cli, roster, role)
                base_retry_deadline = max(60.0, self._deadline_sec / 2)
                if bounded_deadline is not None:
                    retry_remaining = bounded_deadline - (loop.time() - spawn_start)
                    if retry_remaining <= 0.0:
                        raise asyncio.TimeoutError(
                            f"Spawn deadline exhausted before retry wait ({bounded_deadline:.1f}s)"
                        )
                    retry_deadline = min(base_retry_deadline, retry_remaining)
                else:
                    retry_deadline = base_retry_deadline
                agent = await self._wait_for_registration(
                    event_id, retry_deadline,
                    self._poll_interval_sec, self._stall_timeout_sec,
                    role=role,
                )
                self._infra_failures.pop(event_id, None)
                logger.info("Ephemeral retry succeeded for %s after cleanup", event_id)
                return agent
            except (httpx.HTTPError, asyncio.TimeoutError, SpawnFailed, RedisError) as retry_exc:
                self._infra_failures[event_id] = failures + 1
                logger.warning(
                    "Ephemeral retry also failed for %s (%d/%d): %s.",
                    event_id, failures + 1, MAX_INFRA_FAILURES, retry_exc or "handshake timeout",
                )
                self._squad_spawn_started.pop(event_id, None)
                await self._cancel_taskrun(event_id)
                self._spawned_events.pop(event_id, None)
                if self._health_port:
                    self._health_port.clear_event(event_id)
                await self._delete_event_nonce_secrets(event_id)
                return INFRA_SENTINEL

    def on_ephemeral_registered(self, event_id: str, role: str | None = None) -> None:
        """Called by registry.register() when an ephemeral agent registers."""
        for (eid, r), waiters in list(self._pending_registrations.items()):
            if eid == event_id and (r is None or not role or r == role):
                for w in list(waiters):
                    w.set()

    async def terminate_agent(self, event_id: str, *, for_recycle: bool = False, retryable_orphan: bool = False, clear_tracking: bool | None = None) -> bool:
        """Send terminate signal to ephemeral agent(s) on event close and cancel TaskRun."""
        if clear_tracking is None:
            clear_tracking = not for_recycle
        
        all_conns = await self._registry.get_all_by_event(event_id, include_poisoned=True) if hasattr(self._registry, "get_all_by_event") else []
        agents = [c for c in all_conns if getattr(c, "ephemeral", False)]
        if not agents:
            agents = await self._registry.get_ephemerals(event_id)
            if not agents:
                single = await self._registry.get_ephemeral(event_id)
                if single:
                    agents = [single]
        
        known_raw = set()
        if hasattr(self._registry, "get_known_pods"):
            res = self._registry.get_known_pods(event_id)
            if inspect.isawaitable(res):
                res = await res
            if isinstance(res, (set, list, tuple)):
                known_raw = set(res)

        for pod_name in known_raw:
            self._retire_pod(event_id, pod_name)

        sent_ok = []
        for agent in agents:
            if agent and getattr(agent, "ephemeral", False):
                self._retire_pod(event_id, getattr(agent, "pod_name", ""))
                if (token_port := self._get_token_port()) is not None:
                    try:
                        await token_port.revoke_reconnect(agent.agent_id, event_id)
                    except Exception as exc:
                        logger.warning("Failed to revoke reconnect for %s (%s)", getattr(agent, "agent_id", "unknown"), type(exc).__name__)
                try:
                    retry = True if (retryable_orphan or getattr(agent, "poisoned", False)) else False
                    if "retryable" in inspect.signature(self._registry.unregister).parameters:
                        await self._registry.unregister(agent.agent_id, retryable=retry)
                    else:
                        await self._registry.unregister(agent.agent_id)
                except Exception as exc:
                    logger.warning("Failed to unregister ephemeral agent %s for %s: %s", getattr(agent, "agent_id", "unknown"), event_id, exc)
                ok = False
                try:
                    await agent.ws.send_json({"type": "terminate", "event_id": event_id})
                    logger.info("Sent terminate to ephemeral agent %s for %s", getattr(agent, "agent_id", "unknown"), event_id)
                    ok = True
                except Exception:
                    logger.debug("Failed to send terminate for %s (already disconnected?)", event_id)
                sent_ok.append(ok)
                try:
                    await agent.ws.close()
                except Exception:
                    pass

        ws_sent_all = bool(agents) and all(sent_ok)
        was_squad_started = self._squad_spawn_started.pop(event_id, None) is not None
        was_tracked_spawn = event_id in self._spawned_events
        self._spawned_events.pop(event_id, None)
        had_spawn = bool(agents) or bool(known_raw) or event_id in self._pending or was_squad_started or was_tracked_spawn
        used_prune = False
        if had_spawn and (not for_recycle or not ws_sent_all):
            try:
                await self._cancel_taskrun(event_id)
                used_prune = True
            except Exception as exc:
                logger.warning("Cancel TaskRun fallback failed for %s: %s", event_id, exc)

        self._infra_failures.pop(event_id, None)
        if self._health_port:
            self._health_port.clear_event(event_id)
        await self._delete_event_nonce_secrets(event_id)
        if clear_tracking:
            await self.clear_event_tracking(event_id)
        
        return used_prune

    async def _trigger_taskrun(
        self, event_id: str, installation_id: str = "", model: str = "",
        cli: str = "", roster: str = "", role: str = "",
    ) -> None:
        payload = {
            "event_id": event_id,
            "action": "spawn",
            "installation_id": installation_id,
            "nonce_secret_name": "darwin-reg-nonce-none",
        }
        if model:
            payload["model"] = model
        if cli:
            payload["cli"] = cli
        if roster:
            payload["roster"] = roster
        if role:
            payload["role"] = role
        created_secret: str | None = None
        if (token_port := self._get_token_port()) is not None:
            if self._nonce_secret_port is None:
                if get_task_token_mode() == "enforce":
                    raise RuntimeError(f"nonce_secret_port is required in enforce mode for {event_id}")
                logger.warning("nonce_secret_port is not configured for %s; spawning without reg_nonce secret", event_id)
            else:
                try:
                    nonces: dict[str, str] = {}
                    if roster == "squad":
                        for sq_role in SQUAD_ROLES:
                            nonces[f"reg_nonce_{sq_role}"] = await token_port.mint_reg_nonce(event_id, sq_role)
                    else:
                        nonces["reg_nonce"] = await token_port.mint_reg_nonce(event_id, "")
                    created_secret = await self._nonce_secret_port.create_nonce_secret(event_id, nonces)
                    payload["nonce_secret_name"] = created_secret
                except Exception as exc:
                    if get_task_token_mode() == "enforce":
                        raise
                    logger.warning("Failed to mint/store reg_nonce secret for %s (%s)", event_id, type(exc).__name__)
                    payload["nonce_secret_name"] = "darwin-reg-nonce-none"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self._url, json=payload)
                resp.raise_for_status()
                logger.info("Triggered TaskRun for %s (roster=%s, status=%d)", event_id, roster or "single", resp.status_code)
        except Exception:
            if created_secret and self._nonce_secret_port is not None:
                try:
                    await self._nonce_secret_port.delete_nonce_secret(created_secret)
                except Exception as del_exc:
                    logger.warning("Failed to clean up nonce secret %s (%s)", created_secret, type(del_exc).__name__)
            raise

    async def _delete_event_nonce_secrets(self, event_id: str) -> None:
        if self._nonce_secret_port is None:
            return
        try:
            await self._nonce_secret_port.delete_event_secrets(event_id)
        except Exception as exc:
            logger.warning("Failed to delete nonce secrets for %s (%s)", event_id, type(exc).__name__)

    async def _cancel_taskrun(self, event_id: str) -> None:
        """Trigger prune TaskRun to delete stuck TaskRuns for this event."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self._url, json={"event_id": event_id, "action": "cancel"})
                resp.raise_for_status()
                logger.info("Triggered prune TaskRun for %s (status=%d)", event_id, resp.status_code)
        except Exception as exc:
            logger.warning("Failed to trigger prune for %s: %s", event_id, exc)

    async def _wait_for_registration(
        self,
        event_id: str,
        deadline_sec: float = 300,
        poll_interval_sec: float = 10,
        stall_timeout_sec: float = 60,
        role: str | None = None,
    ) -> "AgentConnection":
        """Wait for ephemeral agent WS registration with pod health polling.

        Hybrid loop: asyncio.Event for instant registration detection +
        SpawnHealthPort polls for early termination on pod failures.
        Degrades to blind wait when health_port is None.
        """
        evt = asyncio.Event()
        self._pending[event_id] = evt
        key = (event_id, role)
        self._pending_registrations.setdefault(key, []).append(evt)
        start = time.monotonic()
        last_progress: float | None = None

        try:
            while True:
                # Registration check FIRST: check registry directly
                agent = await self._registry.get_ephemeral(event_id, role=role)
                if agent:
                    return agent

                elapsed = time.monotonic() - start
                remaining = deadline_sec - elapsed
                if remaining <= 0:
                    raise asyncio.TimeoutError(
                        f"Spawn deadline exceeded ({deadline_sec:.0f}s)"
                    )

                wait_time = min(poll_interval_sec, remaining)
                try:
                    await asyncio.wait_for(evt.wait(), timeout=wait_time)
                    evt.clear()
                    agent = await self._registry.get_ephemeral(event_id, role=role)
                    if agent:
                        return agent
                    if role is None:
                        raise asyncio.TimeoutError("Registered but not in registry")
                    any_agent = await self._registry.get_ephemeral(event_id)
                    if not any_agent:
                        raise asyncio.TimeoutError("Registered but not in registry")
                except asyncio.TimeoutError as err:
                    if "not in registry" in str(err):
                        raise

                # Check registry again before pod polling
                agent = await self._registry.get_ephemeral(event_id, role=role)
                if agent:
                    return agent

                if self._health_port:
                    result = await self._health_port.poll_spawn_status(event_id)
                    logger.info(
                        "Spawn health [%s]: status=%s reason=%s elapsed=%.0fs",
                        event_id, result.status.value, result.reason, elapsed,
                    )
                    if result.status == SpawnStatus.FAILED:
                        if result.pod_name and result.pod_name in self._retired_pods.get(event_id, ()):
                            continue
                        raise SpawnFailed(
                            f"Pod terminal: {result.reason} ({result.pod_name})"
                        )
                    if result.status in (SpawnStatus.PENDING, SpawnStatus.RUNNING):
                        last_progress = time.monotonic()

                if last_progress is not None:
                    stall = time.monotonic() - last_progress
                    if stall > stall_timeout_sec:
                        raise asyncio.TimeoutError(
                            f"No spawn progress for {stall:.0f}s"
                        )
        finally:
            self._pending.pop(event_id, None)
            waiters = self._pending_registrations.get(key, [])
            if evt in waiters:
                waiters.remove(evt)
            if not waiters:
                self._pending_registrations.pop(key, None)
