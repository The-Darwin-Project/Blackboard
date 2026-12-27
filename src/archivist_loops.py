# src/archivist_loops.py
# @ai-rules:
# 1. [Pattern]: Reusable cooperative worker loop with optional liveness-file touching and backoff.
# 2. [Constraint]: <= 55 lines; NEVER import src.agents.* or touch health files when disabled.
"""Cooperative asyncio loop helper for darwin-archivist worker tasks."""
from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger("darwin.archivist_worker")


def touch_health(path: str) -> None:
    try:
        Path(path).touch()
    except OSError as exc:
        logger.warning("health file touch failed (%s): %s", path, exc)


def make_token_flusher(redis: Any, token_retry_buf: Any) -> Any:
    """Create a flusher function for token rollups."""
    import time
    from src.agents.llm import get_token_meter

    async def _flush_tokens() -> None:
        if not redis:
            return
        breakdown = get_token_meter().drain_model_breakdown()
        if breakdown:
            token_retry_buf.add(int(time.time() // 3600), breakdown)
        if len(token_retry_buf):
            await token_retry_buf.flush(redis)

    return _flush_tokens


async def run_loop(
    stop: asyncio.Event,
    step: Any,
    name: str,
    *,
    interval_s: float,
    delay_s: Any = None,
    healthy: Any = None,
    health_file: str | None = None,
    on_tick: Any = None,
    on_error: Any = None,
    touch_liveness: bool = True,
) -> None:
    """Run step until stop is set; wait max(interval_s, delay_s()) between iterations."""
    while not stop.is_set():
        try:
            await step()
            if touch_liveness and health_file and (healthy is None or healthy()):
                touch_health(health_file)
            if on_tick is not None:
                with contextlib.suppress(Exception):
                    await on_tick()
            delay = max(interval_s, delay_s() if delay_s else 0.0)
        except Exception as exc:
            logger.error("%s iteration failed (%s): %s", name, type(exc).__name__, exc)
            if on_error is not None:
                with contextlib.suppress(Exception):
                    await on_error()
            delay = max(interval_s, 5.0)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=delay)
