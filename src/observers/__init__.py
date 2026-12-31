# BlackBoard/src/observers/__init__.py
# @ai-rules:
# 1. [Constraint]: AIR GAP -- lives in src/observers/, never imports src.agents.*.
"""
Darwin Brain Observer modules.

Observers monitor external systems and feed data to the Blackboard.
They run independently of the request/response cycle.
"""
from .kargo import KargoObserver
from .argocd import ArgoCDObserver
from .argocd_manager import ArgoCDObserverManager
from .flow_collector import FlowCollector

__all__ = ["KargoObserver", "ArgoCDObserver", "ArgoCDObserverManager", "FlowCollector"]
