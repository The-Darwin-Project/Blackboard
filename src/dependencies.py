# BlackBoard/src/dependencies.py
# @ai-rules:
# 1. [Pattern]: Module-level globals set in main.py lifespan (or brain.py for flow_collector), read via async Depends()
#    getters and sync accessors (get_flow_collector, get_infra_notify, get_archive_pool).
# 2. [Constraint]: get_kargo_observer/get_argocd_observer are the canonical accessors for REST routes.
#    Also set on dashboard_adapter and brain.agents.
# 3. [Constraint]: No UI imports. This module is a FastAPI dependency injection boundary.
# 4. [Pattern]: get_report_client() is a plain (non-async) Depends() factory -- routes swap it
#    via app.dependency_overrides in tests instead of patching genai.Client construction.
"""FastAPI dependency injection for Darwin Blackboard."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Optional

from .state.blackboard import BlackboardState
from .state.redis_client import get_redis

if TYPE_CHECKING:
    from .agents.aligner import Aligner
    from .agents.archivist import Archivist
    from .agents.architect import Architect
    from .agents.brain import Brain
    from .agents.developer import Developer
    from .agents.sysadmin import SysAdmin
    from .memory.knowledge_graph import KnowledgeGraphStore
    from .observers.kargo import KargoObserver
    from .observers.argocd import ArgoCDObserver
    from .observers.argocd_manager import ArgoCDObserverManager
    from .observers.argocd_store import ArgoCDInstanceStorePort

# Global instances (initialized in main.py lifespan)
_blackboard: Optional[BlackboardState] = None
_aligner: Optional["Aligner"] = None
_archivist: Optional["Archivist"] = None
_architect: Optional["Architect"] = None
_sysadmin: Optional["SysAdmin"] = None
_developer: Optional["Developer"] = None
_brain: Optional["Brain"] = None


def set_blackboard(blackboard: BlackboardState) -> None:
    """Set the global Blackboard instance."""
    global _blackboard
    _blackboard = blackboard


def set_archivist(archivist: "Archivist") -> None:
    """Set the global Archivist instance."""
    global _archivist
    _archivist = archivist


def set_agents(
    aligner: "Aligner",
    architect: "Architect",
    sysadmin: "SysAdmin",
    developer: "Developer",
) -> None:
    """Set the global agent instances."""
    global _aligner, _architect, _sysadmin, _developer
    _aligner = aligner
    _architect = architect
    _sysadmin = sysadmin
    _developer = developer


def set_brain(brain: "Brain") -> None:
    """Set the global Brain instance."""
    global _brain
    _brain = brain


async def get_blackboard() -> BlackboardState:
    """
    Get the Blackboard state instance.
    
    FastAPI dependency.
    """
    if _blackboard is None:
        raise RuntimeError("Blackboard not initialized. Check startup sequence.")
    return _blackboard


async def get_archivist() -> "Archivist":
    """Get the Archivist instance."""
    if _archivist is None:
        raise RuntimeError("Archivist not initialized. Check startup sequence.")
    return _archivist


async def get_aligner() -> "Aligner":
    """Get the Aligner agent instance."""
    if _aligner is None:
        raise RuntimeError("Aligner not initialized. Check startup sequence.")
    return _aligner


async def get_architect() -> "Architect":
    """Get the Architect agent instance."""
    if _architect is None:
        raise RuntimeError("Architect not initialized. Check startup sequence.")
    return _architect


async def get_sysadmin() -> "SysAdmin":
    """Get the SysAdmin agent instance."""
    if _sysadmin is None:
        raise RuntimeError("SysAdmin not initialized. Check startup sequence.")
    return _sysadmin


async def get_developer() -> "Developer":
    """Get the Developer agent instance."""
    if _developer is None:
        raise RuntimeError("Developer not initialized. Check startup sequence.")
    return _developer


async def get_brain() -> "Brain":
    """Get the Brain orchestrator instance."""
    if _brain is None:
        raise RuntimeError("Brain not initialized. Check startup sequence.")
    return _brain


# KargoObserver (canonical accessor for REST route -- also on dashboard_adapter and brain.agents)
_kargo_observer: Optional["KargoObserver"] = None


def set_kargo_observer(observer: "KargoObserver") -> None:
    """Set the global KargoObserver instance."""
    global _kargo_observer
    _kargo_observer = observer


async def get_kargo_observer() -> Optional["KargoObserver"]:
    """Get the KargoObserver instance. Returns None when KARGO_OBSERVER_ENABLED=false."""
    return _kargo_observer


# ArgoCDObserver / ArgoCDObserverManager / ArgoCDInstanceStore
_argocd_observer: Optional["ArgoCDObserver | ArgoCDObserverManager"] = None
_argocd_manager: Optional["ArgoCDObserverManager"] = None
_argocd_store: Optional["ArgoCDInstanceStorePort"] = None


def set_argocd_observer(observer: Optional["ArgoCDObserver | ArgoCDObserverManager"]) -> None:
    """Set the global ArgoCDObserver (or ArgoCDObserverManager) instance."""
    global _argocd_observer
    _argocd_observer = observer


async def get_argocd_observer() -> Optional["ArgoCDObserver | ArgoCDObserverManager"]:
    """Get the ArgoCDObserver/Manager instance. Returns None when ARGOCD_OBSERVER_ENABLED=false."""
    return _argocd_observer


def set_argocd_manager(manager: Optional["ArgoCDObserverManager"]) -> None:
    """Set the global ArgoCDObserverManager instance."""
    global _argocd_manager
    _argocd_manager = manager


async def get_argocd_manager() -> Optional["ArgoCDObserverManager"]:
    """Get the ArgoCDObserverManager instance. Returns None when ARGOCD_OBSERVER_ENABLED=false."""
    return _argocd_manager


def set_argocd_store(store: Optional["ArgoCDInstanceStorePort"]) -> None:
    """Set the global ArgoCDInstanceStorePort instance."""
    global _argocd_store
    _argocd_store = store


async def get_argocd_store() -> Optional["ArgoCDInstanceStorePort"]:
    """Get the ArgoCDInstanceStorePort instance."""
    return _argocd_store


# KnowledgeGraphStore (set by main.py lifespan when KG_POSTGRES_URL is configured)
_kg_store: Optional["KnowledgeGraphStore"] = None


def set_kg_store(store: "KnowledgeGraphStore") -> None:
    global _kg_store
    _kg_store = store


async def get_kg_store() -> Optional["KnowledgeGraphStore"]:
    return _kg_store


# Closed-event archive tiering (VMER-2983). Flags are read per call (pods restart on env change anyway,
# but per-call reads keep tests/monkeypatching honest).
def _env_flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() == "true"


def archivist_worker_external() -> bool:
    """True when darwin-archivist owns persist_report + archive_event + backfill (Brain/routes skip them)."""
    return _env_flag("ARCHIVIST_WORKER_EXTERNAL")


def archive_read_enabled() -> bool:
    """True when Brain may fall back to the read-only PG archive for closed-event reads."""
    return _env_flag("ARCHIVE_READ_ENABLED")


# Read-only ArchiveDatabasePool (set by main.py lifespan when ARCHIVE_READ_ENABLED=true).
_archive_pool = None


def set_archive_pool(pool) -> None:
    global _archive_pool
    _archive_pool = pool


def get_archive_pool():
    """Return the RO archive pool or None. Callers must only read cached attrs (breaker_state, last_error)."""
    return _archive_pool


_flow_collector = None
_infra_notify = None


def set_flow_collector(collector) -> None:
    """Set the active FlowCollector instance."""
    global _flow_collector
    _flow_collector = collector


def get_flow_collector():
    """Return the active FlowCollector instance or None."""
    return _flow_collector


def set_infra_notify(notify) -> None:
    """Set the #darwin-infra alert callback coroutine."""
    global _infra_notify
    _infra_notify = notify


def get_infra_notify():
    """Return the #darwin-infra alert callback coroutine or None."""
    return _infra_notify


# Registry + Bridge (set by main.py lifespan, read by brain.py dispatch)
from .agents.agent_registry import AgentRegistry
from .agents.task_bridge import TaskBridge

_registry: AgentRegistry | None = None
_bridge: TaskBridge | None = None


def set_registry_and_bridge(registry: AgentRegistry, bridge: TaskBridge) -> None:
    """Store AgentRegistry and TaskBridge for brain.py dispatch (avoids circular imports)."""
    global _registry, _bridge
    _registry = registry
    _bridge = bridge


def get_registry_and_bridge() -> tuple[AgentRegistry | None, TaskBridge | None]:
    """Get AgentRegistry and TaskBridge from module-level state (set by main.py lifespan)."""
    return _registry, _bridge


# PulseTracker (set by main.py lifespan when PULSE_TRACKING_ENABLED=true)
_pulse_tracker = None


def set_pulse_tracker(tracker) -> None:
    global _pulse_tracker
    _pulse_tracker = tracker


async def get_pulse_tracker():
    return _pulse_tracker


# genai report client (observations management LLM report generation)

def get_report_client():
    """Create a genai Client for observation-report generation.

    Plain Depends() factory (not async, no cached global instance -- client construction is
    cheap/stateless) so routes can override it via app.dependency_overrides in tests instead
    of patching module-level construction.
    """
    from google import genai

    return genai.Client(
        vertexai=True,
        project=os.getenv("GCP_PROJECT", ""),
        location=os.getenv("GCP_LOCATION", "global"),
    )
