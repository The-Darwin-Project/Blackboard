# src/archivist_worker.py
# @ai-rules:
# 1. [Constraint]: Standalone entrypoint (`python src/archivist_worker.py`); NEVER import src.agents.brain.
# 2. [Pattern]: Wiring lives in src/archivist_wiring.build(), imported lazily in main(); module import is
#    side-effect free apart from sys.path bootstrap.
# 3. [Gotcha]: Redis >= 7.0 mandatory (`#!lua flags=allow-oom`); archive_selftest runs a real EVAL at boot.
# 4. [Pattern]: Dual liveness: HEALTH_FILE (consumer) + SWEEP_HEALTH_FILE (sweeper) + BOOT_FILE; rebuild
#    loop runs independently with touch_liveness=False so long rebuilds never trip liveness probes.
import asyncio
import logging
import math
import os
import signal
import sys
import time
from pathlib import Path

_APP_ROOT = str(Path(__file__).resolve().parent.parent)
if _APP_ROOT not in sys.path:
    sys.path.insert(0, _APP_ROOT)

from src.archivist_loops import run_loop, touch_health as _touch_health  # noqa: E402

logger = logging.getLogger("darwin.archivist_worker")
HEALTH_FILE = os.getenv("ARCHIVIST_HEALTH_FILE", "/tmp/.archivist_healthy")
SWEEP_HEALTH_FILE = os.getenv("ARCHIVIST_SWEEP_HEALTH_FILE", "/tmp/.archivist_sweeper_healthy")
BOOT_FILE = os.getenv("ARCHIVIST_BOOT_FILE", "/tmp/.archivist_boot")
def _parse_interval(env_name: str, default: float, minimum: float = 1.0) -> float:
    try:
        val = float(os.getenv(env_name, str(default)))
        if not math.isfinite(val) or val < minimum:
            logger.warning("invalid %s %s, using default %s", env_name, val, default)
            return default
        return val
    except ValueError:
        logger.warning("invalid %s, using default %s", env_name, default)
        return default

SWEEP_INTERVAL_S = _parse_interval("ARCHIVE_SWEEP_INTERVAL_S", 300.0)
REBUILD_INTERVAL_S = _parse_interval("ARCHIVE_REBUILD_INTERVAL_S", 30.0)
TOKEN_FLUSH_INTERVAL_S = _parse_interval("TOKEN_ROLLUP_FLUSH_INTERVAL_S", 60.0)
def touch_health(path: str | None = None) -> None:
    _touch_health(path or HEALTH_FILE)
async def _loop(stop: asyncio.Event, step, name: str, *, interval_s: float,
                delay_s=None, healthy=None, health_file: str | None = None,
                on_tick=None, on_error=None, touch_liveness: bool = True) -> None:
    """Thin wrapper resolving HEALTH_FILE at call time before delegating to run_loop."""
    target = (health_file or HEALTH_FILE) if touch_liveness else None
    await run_loop(
        stop, step, name, interval_s=interval_s, delay_s=delay_s, healthy=healthy,
        health_file=target, on_tick=on_tick, on_error=on_error, touch_liveness=touch_liveness,
    )


async def main() -> None:
    logging.basicConfig(level=logging.DEBUG if os.getenv("DEBUG") else logging.INFO)
    from src.agents.llm import get_token_meter
    from src.archivist_wiring import build
    from src.state.archive_selftest import redis_selftest
    from src.state.blackboard import HourlyTokenRetryBuffer
    from src.state.redis_client import RedisClient
    stop, client, closers = asyncio.Event(), RedisClient(max_connections=16), []
    redis = None
    token_retry_buf = HourlyTokenRetryBuffer()

    async def _flush_tokens() -> None:
        if redis is None:
            return
        drained = get_token_meter().drain_model_breakdown()
        if drained:
            token_retry_buf.add(int(time.time() // 3600), drained)
        if len(token_retry_buf) > 0:
            await token_retry_buf.flush(redis)

    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    try:
        redis = await client.connect()
        await redis_selftest(redis)
        consumer, sweeper = await build(redis, closers)
        await consumer.boot_recover()
        reporter = getattr(consumer, "status_reporter", None)
        touch_health(BOOT_FILE)
        if reporter is not None:
            await reporter.report("consumer", force=True)
        on_tick_c = (
            (lambda: reporter.report("consumer", advance_ts=consumer.healthy)) if reporter else None
        )
        on_err_c = (lambda: reporter.report("consumer", advance_ts=False)) if reporter else None
        tasks = [
            _loop(stop, consumer.drain_once, "consumer", interval_s=0.1,
                  delay_s=lambda: consumer.next_delay_s, healthy=lambda: consumer.healthy,
                  on_tick=on_tick_c, on_error=on_err_c),
            _loop(stop, sweeper.sweep_once, "sweeper", interval_s=SWEEP_INTERVAL_S,
                  healthy=lambda: consumer.healthy, health_file=SWEEP_HEALTH_FILE,
                  on_tick=(lambda: reporter.report("sweeper")) if reporter else None),
            _loop(stop, _flush_tokens, "token-rollup-flush",
                  interval_s=TOKEN_FLUSH_INTERVAL_S, touch_liveness=False),
        ]
        rebuilder = getattr(sweeper, "rebuilder", None)
        if rebuilder is not None:
            tasks.append(_loop(
                stop, lambda: rebuilder.rebuild_if_requested(stop=stop), "rebuild",
                interval_s=REBUILD_INTERVAL_S, delay_s=lambda: rebuilder.next_delay_s,
                touch_liveness=False,
            ))
        await asyncio.gather(*tasks)
    finally:
        if redis is not None:
            try:
                await asyncio.wait_for(_flush_tokens(), timeout=5.0)
            except (asyncio.TimeoutError, Exception) as exc:
                logger.warning("final token rollup flush failed (%s): %s", type(exc).__name__, exc)
        for close in reversed(closers):
            try:
                await close()
            except Exception as exc:
                logger.warning("cleanup failed (%s): %s", type(exc).__name__, exc)
        await client.close()
if __name__ == "__main__":
    asyncio.run(main())
