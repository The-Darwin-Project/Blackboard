# BlackBoard/src/iam/lifespan.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: Bounded 3s PG connect + background reconnect calling on_iam_healthy() on boot-outage recovery.
"""IAM lifespan startup, background Postgres recovery loop, and shutdown cleanup."""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Awaitable, Callable

from src import auth
from src.iam.binding_resolver import invalidate_binding_cache
from src.iam.bootstrap import collect_extra_lookup_groups, on_iam_healthy
from src.iam.cache import RedisAuthzCache
from src.iam.pool import IAMDatabasePool
from src.iam.reconciler import JITIdentityReconciler
from src.iam.repository import PostgresIAMRepository
from src.iam.runtime import (
    get_iam_cache, get_iam_pool, get_iam_reconnect_task, get_ocp_group_gate,
    is_iam_enabled, is_ocp_group_sync_enabled, reset_iam_runtime, set_iam_runtime,
)
logger = logging.getLogger("darwin.iam.lifespan")
_RECONNECT_INTERVAL_S = 10.0
_on_iam_healthy_callbacks: list[Callable[[], Awaitable[None]]] = []

def register_on_iam_healthy_callback(cb: Callable[[], Awaitable[None]]) -> None:
    """Register an async observer callback invoked after IAM DB recovery."""
    if cb not in _on_iam_healthy_callbacks:
        _on_iam_healthy_callbacks.append(cb)

async def _health_supervisor_loop(pool: IAMDatabasePool, repo: Any, cache: Any, gate: Any) -> None:
    while True:
        await pool.unhealthy_event.wait()
        while True:
            await asyncio.sleep(2)
            if await pool.ping(): break
            await asyncio.sleep(8)
        try:
            await on_iam_healthy(pool, repo, cache=cache, ocp_group_gate=gate)
            for cb in list(_on_iam_healthy_callbacks):
                try: await cb()
                except Exception as cb_exc: logger.warning("IAM healthy callback failed: %s", cb_exc)
            invalidate_binding_cache()
        except Exception as e:
            logger.error(f"IAM recovery failed: {e}")
            await asyncio.sleep(5)

async def init_iam_lifespan(redis: Any, access_gate: Any = None) -> asyncio.Task | None:
    if not (is_iam_enabled() and auth.is_auth_enabled()): return None
    ocp_gate = access_gate if is_ocp_group_sync_enabled() else None
    if ocp_gate is None and is_ocp_group_sync_enabled():
        from src.slack_gate import SlackAccessGate
        email_domain = os.getenv("SLACK_ACCESS_EMAIL_DOMAIN", "").strip().lstrip("@").lower()
        ocp_gate = SlackAccessGate([], set(), email_domain, 300, slack_access_enabled=False)
        ocp_gate.set_extra_lookup_groups(collect_extra_lookup_groups([]))
        await ocp_gate.start()
    pool = IAMDatabasePool()
    repo = PostgresIAMRepository(pool)
    cache = RedisAuthzCache(redis, JITIdentityReconciler(repo, group_provider=ocp_gate), pool=pool)
    await cache.start()
    if ocp_gate is not None and hasattr(ocp_gate, "set_on_groups_changed"): ocp_gate.set_on_groups_changed(cache.invalidate_global)
    try: await pool.connect()
    except Exception as exc: logger.warning("Initial IAM Postgres connect failed (background recovery active): %s", exc)
    if pool.connected:
        try: await on_iam_healthy(pool, repo, cache=cache, ocp_group_gate=ocp_gate)
        except Exception as exc:
            logger.error("IAM initial bootstrap failed: %s", exc)
            pool.mark_unhealthy(type(exc).__name__)
    task = asyncio.create_task(_health_supervisor_loop(pool, repo, cache, ocp_gate))
    set_iam_runtime(pool=pool, repo=repo, cache=cache, ocp_group_gate=ocp_gate, reconnect_task=task)
    return task

async def _stop_step(label: str, fn: Any) -> None:
    try: await fn()
    except Exception as exc: logger.warning("IAM shutdown %s failed: %s", label, exc)

async def shutdown_iam_lifespan(slack_access_gate: Any = None) -> None:
    """Stop IAM background tasks, Pub/Sub subscriber, pool, and IAM-only group gate."""
    try:
        task = get_iam_reconnect_task()
        if task is not None and not task.done():
            task.cancel(); await asyncio.gather(task, return_exceptions=True)
        if (cache := get_iam_cache()) is not None: await _stop_step("cache", cache.stop)
        if (pool := get_iam_pool()) is not None: await _stop_step("pool", pool.close)
        gate = get_ocp_group_gate()
        if gate is not None and hasattr(gate, "set_on_groups_changed"): gate.set_on_groups_changed(None)
        if gate is not None and gate is not slack_access_gate: await _stop_step("gate", gate.stop)
    finally:
        _on_iam_healthy_callbacks.clear()
        invalidate_binding_cache()
        reset_iam_runtime()
