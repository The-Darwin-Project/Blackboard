# BlackBoard/src/agents/__init__.py
# @ai-rules:
# 1. [Pattern]: PEP 562 lazy exports -- importing a submodule (e.g. src.agents.archivist from the
#    darwin-archivist worker) must NOT pull in src.agents.brain and its dependency graph (VMER-2983 D-7).
# 2. [Constraint]: Keep _LAZY_EXPORTS in sync with __all__; names resolve on first attribute access.
"""Trinity Agents + Registry infrastructure for Darwin Blackboard."""
from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

_LAZY_EXPORTS: dict[str, str] = {
    "Aligner": ".aligner",
    "AgentRegistry": ".agent_registry",
    "Architect": ".architect",
    "Archivist": ".archivist",
    "Brain": ".brain",
    "Developer": ".developer",
    "dispatch_to_agent": ".dispatch",
    "send_cancel": ".dispatch",
    "RETRYABLE_SENTINEL": ".dispatch",
    "SecurityError": ".security",
    "SysAdmin": ".sysadmin",
    "TaskBridge": ".task_bridge",
}

__all__ = [
    "AgentRegistry", "Aligner", "Archivist", "Architect", "Brain",
    "Developer", "RETRYABLE_SENTINEL", "SecurityError",
    "SysAdmin", "TaskBridge", "dispatch_to_agent", "send_cancel",
]

if TYPE_CHECKING:
    from .agent_registry import AgentRegistry
    from .aligner import Aligner
    from .architect import Architect
    from .archivist import Archivist
    from .brain import Brain
    from .developer import Developer
    from .dispatch import RETRYABLE_SENTINEL, dispatch_to_agent, send_cancel
    from .security import SecurityError
    from .sysadmin import SysAdmin
    from .task_bridge import TaskBridge


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(target, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *__all__})
