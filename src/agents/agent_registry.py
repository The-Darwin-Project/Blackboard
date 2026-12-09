# BlackBoard/src/agents/agent_registry.py
# @ai-rules:
# 1. [Pattern]: All mutations guarded by asyncio.Lock.
# 2. [Pattern]: Evict-on-reconnect by role + agent_id prefix match (non-ephemeral)
#    or by bound_event_id match (ephemeral) -- see register().
# 3. [Pattern]: _on_task_orphaned callback wired by TaskBridge for error sentinel injection on disconnect.
# 4. [Constraint]: Pure infrastructure. No LLM logic, no routing decisions.
"""Agent Registry -- manages a dynamic pool of connected agent sidecars."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Callable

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
    provider: str = ""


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
    ) -> None:
        async with self._lock:
            if not ephemeral:
                prefix = agent_id.rsplit("-", 1)[0]
                stale = [
                    aid for aid, conn in self._agents.items()
                    if conn.role == role
                    and not conn.ephemeral
                    and aid.rsplit("-", 1)[0] == prefix
                    and aid != agent_id
                ]
            elif event_id is not None:
                # Ephemeral dedup-by-(event_id, primary role): at most one ephemeral
                # agent per primary role may be bound to a given event_id. A cross-CLI
                # terminate racing a fresh respawn (or a pod reconnect) must not leave
                # two connections coexisting, or get_ephemeral()'s first-match scan could
                # return the stale one. Squad sidecars have distinct primary roles, so
                # they never evict each other; single-agent (shapeshifter, role "")
                # pods still dedup by event as before. A busy agent is never evicted.
                stale = [
                    aid for aid, conn in self._agents.items()
                    if conn.ephemeral
                    and conn.bound_event_id == event_id
                    and not conn.busy
                    and (conn.role or "") == (role or "")
                    and aid != agent_id
                ]
            else:
                stale = []

            for aid in stale:
                old = self._agents.pop(aid)
                if old.current_task_id:
                    self._notify_task_orphaned(old.current_task_id, retryable=old.poisoned)
                try:
                    await old.ws.close()
                except Exception:
                    pass
                logger.info("Evicted stale agent %s (replaced by %s)", aid, agent_id)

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
                provider=provider,
                pod_name=pod_name,
            )
            logger.info(
                "Registered agent %s (role=%s, cli=%s, model=%s, provider=%s, ephemeral=%s, event=%s)",
                agent_id, role, cli, model, provider, ephemeral, event_id,
            )

            if ephemeral and event_id and pod_name:
                s = self._known_pods.pop(event_id, set())
                s.add(pod_name)
                self._known_pods[event_id] = s
                while len(self._known_pods) > MAX_KNOWN_EVENTS:
                    self._known_pods.pop(next(iter(self._known_pods.keys())), None)


        if ephemeral and event_id and self._on_ephemeral_registered:
            try:
                self._on_ephemeral_registered(event_id, role)
            except TypeError:
                self._on_ephemeral_registered(event_id)

    async def unregister(self, agent_id: str, *, retryable: bool = False) -> None:
        async with self._lock:
            conn = self._agents.pop(agent_id, None)
            if not conn:
                return
            if conn.current_task_id:
                self._notify_task_orphaned(conn.current_task_id, retryable=bool(retryable or conn.poisoned))
            if conn.ephemeral:
                logger.info("Unregistered ephemeral agent %s (event=%s)", agent_id, conn.bound_event_id)
            else:
                logger.info("Unregistered agent %s (role=%s)", agent_id, conn.role)

    async def get_available(self, role: str) -> AgentConnection | None:
        async with self._lock:
            for conn in self._agents.values():
                if conn.role == role and not conn.busy and not self._is_conn_poisoned(conn):
                    logger.debug("Found idle agent %s for role=%s", conn.agent_id, role)
                    return conn
            logger.debug("No idle agent for role=%s", role)
            return None

    async def get_by_role(self, role: str) -> AgentConnection | None:
        """Find any agent matching a role, regardless of busy state."""
        async with self._lock:
            for conn in self._agents.values():
                if conn.role == role and not self._is_conn_poisoned(conn):
                    return conn
            return None

    async def get_by_id(self, agent_id: str, include_poisoned: bool = False) -> AgentConnection | None:
        """Look up an agent by exact agent_id. For session affinity (follow-up rounds)."""
        async with self._lock:
            conn = self._agents.get(agent_id)
            if conn and not include_poisoned and self._is_conn_poisoned(conn):
                return None
            return conn

    async def get_by_event(self, event_id: str) -> AgentConnection | None:
        async with self._lock:
            for conn in self._agents.values():
                if conn.current_event_id == event_id and not self._is_conn_poisoned(conn):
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
                if conn.ephemeral and conn.bound_event_id == event_id and not self._is_conn_poisoned(conn):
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
                if conn.ephemeral and conn.bound_event_id == event_id and not self._is_conn_poisoned(conn)
            ]

    async def mark_busy(self, agent_id: str, event_id: str, task_id: str, role: str | None = None) -> None:
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn:
                return
            conn.busy = True
            conn.current_event_id = event_id
            conn.current_task_id = task_id
            if role:
                conn.current_role = role
            logger.debug("Marked agent %s busy (event=%s, task=%s, role=%s)", agent_id, event_id, task_id, role)

    async def mark_idle(self, agent_id: str) -> None:
        async with self._lock:
            conn = self._agents.get(agent_id)
            if not conn:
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
        async with self._lock:
            return pod_name in self._poisoned_pods.get(event_id, set())

    async def clear_poisoned_pods(self, event_id: str) -> None:
        async with self._lock:
            self._poisoned_pods.pop(event_id, None)

    async def get_known_pods(self, event_id: str) -> set[str]:
        async with self._lock:
            return set(self._known_pods.get(event_id, set()))

    async def clear_known_pods(self, event_id: str) -> None:
        async with self._lock:
            self._known_pods.pop(event_id, None)
