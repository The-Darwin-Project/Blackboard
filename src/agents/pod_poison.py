# src/agents/pod_poison.py
# @ai-rules: 
# 1. [Constraint]: Pure-stdlib poison constants and DispatchMeta DTO (zero src.agents or relative imports).
from dataclasses import dataclass

MAX_POISON_RECYCLES = 2
POISON_RECYCLE_DELAY_S = 30
POISON_PRUNE_FALLBACK_DELAY_S = 135
MAX_TRACKED_EVENTS = 1024
MAX_KNOWN_EVENTS = 4096

@dataclass
class DispatchMeta:
    poisoned: bool = False
    salvaged_callback: str | None = None
    pod_name: str = ""
    agent_id: str = ""
