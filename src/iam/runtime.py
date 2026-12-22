# BlackBoard/src/iam/runtime.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Constraint]: IAM_ENABLED defaults to 'false' in code (Helm enables true); read dynamically for tests/rollback.
"""Runtime state holder and feature flags for the IAM subsystem."""
from __future__ import annotations

import asyncio, logging, os
from typing import Any


def is_iam_enabled() -> bool:
    """Return True when IAM_ENABLED=true (evaluated dynamically)."""
    return os.getenv("IAM_ENABLED", "false").lower() == "true"


def is_tenancy_enforced() -> bool:
    """Return True when IAM_ENABLED=true AND HTTP auth (Dex or TrustedProxy) is active."""
    if not is_iam_enabled():
        return False
    from src import auth
    return auth.is_auth_enabled()


def is_enforce_onboarding() -> bool:
    """Return True when IAM_ENFORCE_ONBOARDING=true (PR 2 onboarding gate)."""
    return os.getenv("IAM_ENFORCE_ONBOARDING", "false").lower() == "true"


def is_ocp_group_sync_enabled() -> bool:
    """Return True when IAM_OCP_GROUP_SYNC_ENABLED=true (default true)."""
    return os.getenv("IAM_OCP_GROUP_SYNC_ENABLED", "true").lower() == "true"


class _IamRuntime:
    def __init__(self) -> None:
        self.pool: Any = None
        self.repo: Any = None
        self.cache: Any = None
        self.ocp_group_gate: Any = None
        self.reconnect_task: asyncio.Task | None = None
        self.notifier: Any = None
        self.task_token_port: Any = None


_RUNTIME = _IamRuntime()
_UNSET = object()

def set_iam_runtime(
    *,
    pool: Any = None,
    repo: Any = None,
    cache: Any = None,
    ocp_group_gate: Any = None,
    reconnect_task: asyncio.Task | None = None,
    notifier: Any = _UNSET,
    task_token_port: Any = _UNSET,
) -> None:
    """Install IAM runtime singletons during application lifespan or tests."""
    _RUNTIME.pool = pool
    _RUNTIME.repo = repo
    _RUNTIME.cache = cache
    _RUNTIME.ocp_group_gate = ocp_group_gate
    _RUNTIME.reconnect_task = reconnect_task
    if notifier is not _UNSET:
        _RUNTIME.notifier = notifier
    if task_token_port is not _UNSET:
        _RUNTIME.task_token_port = task_token_port


def reset_iam_runtime() -> None:
    """Reset IAM runtime singletons cleanly on shutdown or test teardown."""
    _RUNTIME.pool = None
    _RUNTIME.repo = None
    _RUNTIME.cache = None
    _RUNTIME.ocp_group_gate = None
    _RUNTIME.reconnect_task = None
    _RUNTIME.notifier = None
    _RUNTIME.task_token_port = None


def get_task_token_mode() -> str:
    """Return active DARWIN_TASK_TOKEN_MODE ('off' | 'audit' | 'enforce', default 'audit')."""
    mode = os.getenv("DARWIN_TASK_TOKEN_MODE", "").strip().lower()
    if not mode: return "audit"
    if mode in ("off", "audit", "enforce"): return mode
    logging.getLogger("darwin.iam.runtime").error("Unrecognized DARWIN_TASK_TOKEN_MODE=%r; failing closed to 'enforce'", mode)
    return "enforce"

def get_iam_pool() -> Any: return _RUNTIME.pool
def get_iam_repo() -> Any: return _RUNTIME.repo
def get_iam_cache() -> Any: return _RUNTIME.cache
def get_ocp_group_gate() -> Any: return _RUNTIME.ocp_group_gate
def get_iam_reconnect_task() -> asyncio.Task | None: return _RUNTIME.reconnect_task
def get_iam_notifier() -> Any: return _RUNTIME.notifier
def set_iam_notifier(notifier: Any) -> None: _RUNTIME.notifier = notifier
def get_task_token_port() -> Any: return _RUNTIME.task_token_port
def set_task_token_port(port: Any) -> None: _RUNTIME.task_token_port = port
