# BlackBoard/src/agents/agent_registry.py
# @ai-rules:
# 1. [Pattern]: All mutations guarded by asyncio.Lock.
# 2. [Pattern]: Evict-on-reconnect by role + agent_id prefix match (non-ephemeral)
#    or by (bound_event_id, primary role) match (ephemeral) -- see register() and activate().
# 3. [Pattern]: _on_task_orphaned callback wired by TaskBridge for error sentinel injection on disconnect.
# 4. [Constraint]: Pure infrastructure. No LLM logic, no routing decisions.
"""Agent Registry -- manages a dynamic pool of connected agent sidecars."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from fastapi import WebSocket

from .pod_poison import MAX_TRACKED_EVENTS, MAX_KNOWN_EVENTS

logger = logging.getLogger(__name__)


@dataclass
class AgentConnection:
    """A single live sidecar or ephemeral agent WebSocket connection."""

    agent_id: str
    role: str
    capabilities: list[str]
    cli: str
    model: str
    ws: WebSocket
    connected_at: float
    busy: bool = False
    current_event_id: str | None = None
    current_task_id: str | None = None
    ephemeral: bool = False
    bound_event_id: str | None = None
    current_role: str | None = None
    poisoned: bool = False
    pod_name: str = ""
    owned_tasks: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    ready: bool = True
    provider: str = ""

    @property
    def owned_task_ids(self) -> set[str]:
        return set(self.owned_tasks)


class AgentRegistry:
    """Thread-safe registry of live agent sidecar WebSocket connections."""

    def __init__(self) -> None:
        self._agents: dict[str, AgentConnection] = {}
        self._lock = asyncio.Lock()
        self._on_task_orphaned: Callable[[str], None] | None = None
        self._on_ephemeral_registered: Callable[[str], None] | None = None
        self._poisoned_pods: dict[str, set[str]] = {}
        self._known_pods: dict[str, set[str]] = {}
        self._orphan_cb_accepts_retryable: bool = False

    def set_task_orphaned_callback(self, cb: Callable[[str], None]) -> None:
        self._on_task_orphaned = cb
        import inspect
        sig = inspect.signature(cb)
        self._orphan_cb_accepts_retryable = "retryable" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())

    def _notify_task_orphaned(self, task_id: str, retryable: bool = False) -> None:
        if not self._on_task_orphaned:
            return
        if self._orphan_cb_accepts_retryable:
            self._on_task_orphaned(task_id, retryable=retryable)
        else:
            self._on_task_orphaned(task_id)

    def set_ephemeral_registered_callback(self, cb: Callable[[str], None]) -> None:
        self._on_ephemeral_registered = cb

    @staticmethod
    def _collect_owned_task_ids(conn: AgentConnection) -> list[str]:
        tids = list(conn.owned_tasks.keys())
        if conn.current_task_id and conn.current_task_id not in conn.owned_tasks:
            tids.append(conn.current_task_id)
        return tids

    def _evict_locked(
        self,
        aid: str,
        evicted: list[tuple[str, str]],
        to_close: list[WebSocket],
        log_msg: str,
        *log_args: object,
        retryable: bool | None = None,
    ) -> None:
        old = self._agents.pop(aid)
        evicted.append((aid, old.bound_event_id or ""))
        is_retryable = old.poisoned if retryable is None else retryable
        for tid in self._collect_owned_task_ids(old):
            self._notify_task_orphaned(tid, retryable=is_retryable)
        if old.ws is not None:
            to_close.append(old.ws)
        logger.info(log_msg, *log_args)

    @staticmethod
    async def _close_sockets(to_close: list[WebSocket]) -> None:
        for sock in to_close:
            try:
                await sock.close(code=4001, reason="evicted")
            except Exception:
                pass

    def _notify_ephemeral_registered(self, event_id: str, role: str) -> None:
        if not self._on_ephemeral_registered:
            return
        try:
            self._on_ephemeral_registered(event_id, role)
        except TypeError:
            self._on_ephemeral_registered(event_id)

    def _stale_agents_locked(
        self, agent_id: str, role: str, ephemeral: bool, event_id: str | None,
    ) -> list[str]:
        if not ephemeral:
            prefix = agent_id.rsplit("-", 1)[0]
            return [
                aid for aid, conn in self._agents.items()
                if conn.role == role
                and not conn.ephemeral
                and aid.rsplit("-", 1)[0] == prefix
                and aid != agent_id
            ]
        if event_id is not None:
            # Ephemeral dedup-by-(event_id, primary role): at most one ephemeral
            # agent per primary role may be bound to a given event_id. A cross-CLI
            # terminate racing a fresh respawn (or a pod reconnect) must not leave
            # two connections coexisting, or get_ephemeral()'s first-match scan could
            # return the stale one. Squad sidecars have distinct primary roles, so
            # they never evict each other; single-agent (shapeshifter, role "")
            # pods still dedup by event as before. A busy agent is never evicted.
            return [
                aid for aid, conn in self._agents.items()
                if conn.ephemeral
                and conn.bound_event_id == event_id
                and not conn.busy
                and (conn.role or "") == (role or "")
                and aid != agent_id
            ]
        return []

    async def register(
        self,
        agent_id: str,
        role: str,
        ws: WebSocket,
        capabilities: list[str],
        cli: str,
        model: str,
        ephemeral: bool = False,
        event_id: str | None = None,
        provider: str = "",
        pod_name: str = "",
        pending: bool = False,
    ) -> list[tuple[str, str]] | None:
        evicted: list[tuple[str, str]] = []
        to_close: list[WebSocket] = []
        async with self._lock:
            existing = self._agents.get(agent_id)
            if existing is not None:
                if self._is_conn_poisoned(existing):
                    logger.warning("Rejected register for poisoned agent %s", agent_id)
                    return None
                if existing.ws is not ws:
                    same_binding = (
                        existing.ephemeral == ephemeral
                        and (existing.bound_event_id or "") == (event_id or "")
                        and (existing.role or "") == (role or "")
                    )
                    if not same_binding:
                        logger.warning(
                            "Rejected agent_id collision for %s (existing event=%s role=%s eph=%s vs incoming event=%s role=%s eph=%s)",
                            agent_id, existing.bound_event_id, existing.role, existing.ephemeral,
                            event_id, role, ephemeral,
                        )
                        return None
                    self._evict_locked(
                        agent_id, evicted, to_close,
                        "Evicted replaced socket for agent %s (event=%s, role=%s)", agent_id, event_id, role,
                    )

            if not pending:
                for aid in self._stale_agents_locked(agent_id, role, ephemeral, event_id):
                    self._evict_locked(aid, evicted, to_close, "Evicted stale agent %s (replaced by %s)", aid, agent_id)

            self._agents[agent_id] = AgentConnection(
                agent_id=agent_id,
                role=role,
                capabilities=capabilities,
                cli=cli,
                model=model,
                ws=ws,
                connected_at=time.time(),
                ephemeral=ephemeral,
                bound_event_id=event_id,
                pod_name=pod_name,
                ready=not pending,
                provider=provider,
            )
            logger.info(
                "Registered agent %s (role=%s, cli=%s, model=%s, provider=%s, ephemeral=%s, event=%s, pending=%s)",
                agent_id, role, cli, model, provider, ephemeral, event_id, pending,
            )

            if not pending and ephemeral and event_id and pod_name:
                self._record_known_pod_locked(event_id, pod_name)

        await self._close_sockets(to_close)

        if not pending and ephemeral and event_id:
            self._notify_ephemeral_registered(event_id, role)
        return evicted

    def _record_known_pod_locked(self, event_id: str, pod_name: str) -> None:
        s = self._known_pods.pop(event_id, set())
        s.add(pod_name)
        self._known_pods[event_id] = s
        while len(self._known_pods) > MAX_KNOWN_EVENTS:
            self._known_pods.pop(next(iter(self._known_pods.keys())), None)

    async def activate(self, agent_id: str, *, ws: WebSocket | None = None) -> list[tuple[str, str]] | None:
        cb_args: tuple[str, str] | None = None
        evicted: list[tuple[str, str]] = []
        to_close: list[WebSocket] = []
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn or (ws is not None and conn.ws is not ws) or self._is_conn_poisoned(conn):
                return None
            conn.ready = True
            for aid in self._stale_agents_locked(agent_id, conn.role, conn.ephemeral, conn.bound_event_id):
                self._evict_locked(aid, evicted, to_close, "Evicted stale agent %s (replaced by %s)", aid, agent_id)
            if conn.ephemeral and conn.bound_event_id and conn.pod_name:
                self._record_known_pod_locked(conn.bound_event_id, conn.pod_name)
            if conn.ephemeral and conn.bound_event_id and self._on_ephemeral_registered:
                cb_args = (conn.bound_event_id, conn.role)
        await self._close_sockets(to_close)
        if cb_args is not None:
            self._notify_ephemeral_registered(*cb_args)
        return evicted

    async def unregister(
        self, agent_id: str, ws: WebSocket | None = None, *, retryable: bool = False,
    ) -> None:
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn:
                return
            if ws is not None and conn.ws is not ws:
                return
            self._agents.pop(agent_id, None)
            is_retryable = bool(retryable or conn.poisoned)
            for tid in self._collect_owned_task_ids(conn):
                self._notify_task_orphaned(tid, retryable=is_retryable)
            if conn.ephemeral:
                logger.info("Unregistered ephemeral agent %s (event=%s)", agent_id, conn.bound_event_id)
            else:
                logger.info("Unregistered agent %s (role=%s)", agent_id, conn.role)

    async def get_available(self, role: str) -> AgentConnection | None:
        async with self._lock:
            for conn in self._agents.values():
                if (
                    conn.role == role
                    and not conn.ephemeral
                    and not conn.bound_event_id
                    and getattr(conn, "ready", True)
                    and not conn.busy
                    and not self._is_conn_poisoned(conn)
                ):
                    logger.debug("Found idle agent %s for role=%s", conn.agent_id, role)
                    return conn
            logger.debug("No idle agent for role=%s", role)
            return None

    async def get_by_role(self, role: str) -> AgentConnection | None:
        """Find any local unbound agent matching a role, regardless of busy state."""
        async with self._lock:
            for conn in self._agents.values():
                if (
                    conn.role == role
                    and not conn.ephemeral
                    and not conn.bound_event_id
                    and getattr(conn, "ready", True)
                    and not self._is_conn_poisoned(conn)
                ):
                    return conn
            return None

    async def get_by_id(
        self,
        agent_id: str,
        include_poisoned: bool = False,
        include_pending: bool = False,
    ) -> AgentConnection | None:
        """Look up an agent by exact agent_id. For session affinity (follow-up rounds)."""
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn:
                return None
            if not include_poisoned and self._is_conn_poisoned(conn):
                return None
            if not include_pending and not getattr(conn, "ready", True):
                return None
            return conn

    async def get_by_event(self, event_id: str, role: str | None = None) -> AgentConnection | None:
        async with self._lock:
            for conn in self._agents.values():
                if (
                    conn.current_event_id == event_id
                    and getattr(conn, "ready", True)
                    and not self._is_conn_poisoned(conn)
                ):
                    if role is None:
                        return conn
                    if conn.role == role or conn.current_role == role or (not conn.role and not conn.current_role):
                        return conn
            return None

    async def get_ephemeral(self, event_id: str, role: str | None = None) -> AgentConnection | None:
        """Find the ephemeral agent bound to a specific event, optionally filtering by role.

        Prefers exact role matches (primary role or current dynamic role). If no exact
        match is found, falls back to an idle shapeshifter agent (conn.role == "") which
        can adopt any requested role.
        """
        async with self._lock:
            shapeshifter = None
            for conn in self._agents.values():
                if (
                    conn.ephemeral
                    and conn.bound_event_id == event_id
                    and getattr(conn, "ready", True)
                    and not self._is_conn_poisoned(conn)
                ):
                    if role is None:
                        return conn
                    if conn.role == role or conn.current_role == role:
                        return conn
                    if not conn.role and not conn.busy and shapeshifter is None:
                        shapeshifter = conn
            return shapeshifter

    async def get_ephemerals(self, event_id: str) -> list[AgentConnection]:
        """Find all ephemeral agents bound to a specific event."""
        async with self._lock:
            return [
                conn for conn in self._agents.values()
                if (
                    conn.ephemeral
                    and conn.bound_event_id == event_id
                    and getattr(conn, "ready", True)
                    and not self._is_conn_poisoned(conn)
                )
            ]

    async def claim_busy(
        self,
        agent_id: str,
        event_id: str,
        task_id: str,
        role: str | None = None,
        *,
        ws: WebSocket | None = None,
        allow_busy: bool = False,
        expected_event_id: str | None = None,
    ) -> bool:
        if not task_id:
            return False
        async with self._lock:
            conn = self._agents.get(agent_id)
            if (
                not conn
                or not conn.ws
                or (ws is not None and conn.ws is not ws)
                or not getattr(conn, "ready", True)
                or self._is_conn_poisoned(conn)
                or (conn.bound_event_id and expected_event_id is not None and conn.bound_event_id != expected_event_id)
                or (not allow_busy and conn.busy)
            ):
                return False
            conn.busy = True
            conn.current_event_id = event_id
            conn.current_task_id = task_id
            conn.current_role = role
            conn.owned_tasks.pop(task_id, None)
            conn.owned_tasks[task_id] = (event_id, role)
            logger.debug(
                "Claimed agent %s busy (event=%s, task=%s, role=%s, allow_busy=%s)",
                agent_id, event_id, task_id, role, allow_busy,
            )
            return True

    async def mark_busy(self, agent_id: str, event_id: str, task_id: str, role: str | None = None) -> None:
        await self.claim_busy(agent_id, event_id, task_id, role=role, allow_busy=True)

    async def mark_busy_if_idle(
        self, agent_id: str, event_id: str, task_id: str, role: str | None = None, *, ws: Any = None,
    ) -> bool:
        return await self.claim_busy(agent_id, event_id, task_id, role=role, ws=ws, allow_busy=False)

    async def mark_idle(self, agent_id: str, task_id: str | None = None) -> None:
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn:
                return
            if task_id is None:
                conn.owned_tasks.clear()
            else:
                conn.owned_tasks.pop(task_id, None)
                if conn.owned_tasks:
                    conn.busy = True
                    if conn.current_task_id == task_id:
                        last_tid, (last_eid, last_role) = next(reversed(conn.owned_tasks.items()))
                        conn.current_task_id = last_tid
                        conn.current_event_id = last_eid
                        conn.current_role = last_role
                    logger.debug(
                        "Released %s on %s while %d owned task(s) remain",
                        task_id, agent_id, len(conn.owned_tasks),
                    )
                    return
                if conn.current_task_id and conn.current_task_id != task_id:
                    logger.debug(
                        "Skipping stale mark_idle for %s (task_id=%s, current=%s)",
                        agent_id, task_id, conn.current_task_id,
                    )
                    return
            conn.busy = False
            conn.current_event_id = None
            conn.current_task_id = None
            conn.current_role = None
            logger.debug("Marked agent %s idle", agent_id)

    async def list_agents(self) -> list[dict]:
        async with self._lock:
            return [
                {
                    "agent_id": c.agent_id,
                    "role": c.role,
                    "busy": c.busy,
                    "current_event_id": c.current_event_id,
                    "current_task_id": c.current_task_id,
                    "connected_at": c.connected_at,
                    "cli": c.cli,
                    "model": c.model,
                    "ephemeral": c.ephemeral,
                    "bound_event_id": c.bound_event_id,
                    "current_role": c.current_role,
                    "provider": c.provider,
                }
                for c in self._agents.values()
            ]

    def _is_conn_poisoned(self, conn: AgentConnection) -> bool:
        return conn.poisoned or bool(conn.bound_event_id and conn.pod_name and conn.pod_name in self._poisoned_pods.get(conn.bound_event_id, ()))

    async def get_all_by_event(self, event_id: str, *, include_poisoned: bool = False) -> list[AgentConnection]:
        async with self._lock:
            return [conn for conn in self._agents.values() if conn.bound_event_id == event_id and (include_poisoned or not self._is_conn_poisoned(conn))]

    async def mark_agent_poisoned(self, agent_id: str) -> AgentConnection | None:
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn:
                return None
            conn.poisoned = True
            if conn.bound_event_id and conn.pod_name:
                if conn.bound_event_id not in self._poisoned_pods:
                    while len(self._poisoned_pods) >= MAX_TRACKED_EVENTS:
                        self._poisoned_pods.pop(next(iter(self._poisoned_pods.keys())), None)
                self._poisoned_pods.setdefault(conn.bound_event_id, set()).add(conn.pod_name)
                for sib in self._agents.values():
                    if sib.bound_event_id == conn.bound_event_id and sib.pod_name == conn.pod_name:
                        sib.poisoned = True
            logger.warning("Marked agent %s (pod=%s, event=%s) poisoned", agent_id, conn.pod_name, conn.bound_event_id)
            return conn

    async def is_pod_poisoned(self, event_id: str, pod_name: str) -> bool:
        """Fail closed (True) on empty/omitted pod_name whenever any pod on event_id is poisoned."""
        async with self._lock:
            poisoned = self._poisoned_pods.get(event_id, set())
            if not pod_name:
                return bool(poisoned)
            return pod_name in poisoned

    async def clear_poisoned_pods(self, event_id: str) -> None:
        async with self._lock:
            self._poisoned_pods.pop(event_id, None)

    async def get_known_pods(self, event_id: str) -> set[str]:
        async with self._lock:
            return set(self._known_pods.get(event_id, set()))

    async def clear_known_pods(self, event_id: str) -> None:
        async with self._lock:
            self._known_pods.pop(event_id, None)
