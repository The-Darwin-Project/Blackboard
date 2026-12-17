# BlackBoard/src/archivist_worker.py
# @ai-rules:
# 1. [Constraint]: Standalone darwin-archivist entrypoint (`python src/archivist_worker.py`); NEVER import src.agents.brain.
# 2. [Pattern]: Wiring lives in src/archivist_wiring.build(), imported lazily in main(); module import is side-effect
#    free apart from the sys.path bootstrap.
# 3. [Gotcha]: Redis >= 7.0 is mandatory (`#!lua flags=allow-oom`); archive_selftest runs a real EVAL at boot (fail-fast).
# 4. [Pattern]: Dual liveness: ARCHIVIST_HEALTH_FILE (consumer) + ARCHIVIST_SWEEP_HEALTH_FILE (sweeper) +
#    ARCHIVIST_BOOT_FILE (initial sweep grace); WorkerStatusReporter publishes cross-pod status via on_tick/on_error.
import asyncio
import contextlib
import logging
import os
import signal
import sys
from pathlib import Path

_APP_ROOT = str(Path(__file__).resolve().parent.parent)
if _APP_ROOT not in sys.path:
    sys.path.insert(0, _APP_ROOT)

logger = logging.getLogger("darwin.archivist_worker")
HEALTH_FILE = os.getenv("ARCHIVIST_HEALTH_FILE", "/tmp/.archivist_healthy")
SWEEP_HEALTH_FILE = os.getenv("ARCHIVIST_SWEEP_HEALTH_FILE", "/tmp/.archivist_sweeper_healthy")
BOOT_FILE = os.getenv("ARCHIVIST_BOOT_FILE", "/tmp/.archivist_boot")
SWEEP_INTERVAL_S = float(os.getenv("ARCHIVE_SWEEP_INTERVAL_S", "300"))


def touch_health(path: str | None = None) -> None:
    target = path or HEALTH_FILE
    try:
        Path(target).touch()
    except OSError as exc:  # liveness probe flags a stuck worker; never crash the loop for it
        logger.warning("health file touch failed (%s): %s", target, exc)


async def _loop(stop: asyncio.Event, step, name: str, *, interval_s: float,
                delay_s=None, healthy=None, health_file: str | None = None,
                on_tick=None, on_error=None) -> None:
    """Run `step` until SIGTERM; wait max(interval_s, delay_s()) between iterations.

    5s after an error; liveness is touched only after a clean iteration while healthy().
    """
    while not stop.is_set():
        try:
            await step()
            if healthy is None or healthy():
                touch_health(health_file)
            if on_tick is not None:
                with contextlib.suppress(Exception):
                    await on_tick()
            delay = max(interval_s, delay_s() if delay_s else 0.0)
        except Exception as exc:  # liveness goes stale if every iteration keeps failing
            logger.error("%s iteration failed (%s): %s", name, type(exc).__name__, exc)
            if on_error is not None:
                with contextlib.suppress(Exception):
                    await on_error()
            delay = max(interval_s, 5.0)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=delay)


async def main() -> None:
    logging.basicConfig(level=logging.DEBUG if os.getenv("DEBUG") else logging.INFO)
    from src.archivist_wiring import build
    from src.state.archive_selftest import redis_selftest
    from src.state.redis_client import RedisClient
    stop, client, closers = asyncio.Event(), RedisClient(max_connections=16), []
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    try:
        redis = await client.connect()
        await redis_selftest(redis)
        consumer, sweeper = await build(redis, closers)
        await consumer.boot_recover()  # never raises: errors defer recovery to drain_once (H4)
        reporter = getattr(consumer, "status_reporter", None)
        touch_health(BOOT_FILE)
        if reporter is not None:
            await reporter.report("consumer", force=True)
        on_tick_c = (lambda: reporter.report("consumer", advance_ts=consumer.healthy)) if reporter else None
        on_err_c = (lambda: reporter.report("consumer", advance_ts=False)) if reporter else None
        await asyncio.gather(  # BLMOVE blocks block_s when idle; backoff only grows on outage
            _loop(stop, consumer.drain_once, "consumer", interval_s=0.1,
                  delay_s=lambda: consumer.next_delay_s, healthy=lambda: consumer.healthy,
                  on_tick=on_tick_c, on_error=on_err_c),
            _loop(stop, sweeper.sweep_once, "sweeper", interval_s=SWEEP_INTERVAL_S,
                  healthy=lambda: consumer.healthy, health_file=SWEEP_HEALTH_FILE,
                  on_tick=(lambda: reporter.report("sweeper")) if reporter else None))
    finally:
        for close in reversed(closers):
            try:
                await close()
            except Exception as exc:
                logger.warning("cleanup failed (%s): %s", type(exc).__name__, exc)
        await client.close()

if __name__ == "__main__":
    asyncio.run(main())
