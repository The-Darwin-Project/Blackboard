# BlackBoard/src/state/archive_pool.py
# @ai-rules:
# 1. [Constraint]: Isolated darwin_events pool, NEVER share IAMDatabasePool; C6-L1: native acquire(timeout=).
# 2. [Pattern]: Role profiles in archive_pool_config (RO Brain vs RW worker); breaker in archive_breaker.
# 3. [Gotcha]: Outage classification lives in archive_outage (re-exported here as is_archive_unavailable).
#    acquire() releases the half-open probe slot in an outer finally (CancelledError-safe, H5).
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

import asyncpg

from src.state import archive_pool_config as cfg
from src.state.archive_breaker import ArchiveBreaker
from src.state.archive_models import ArchiveUnavailableError
from src.state.archive_outage import is_archive_unavailable, is_saturated

__all__ = ["ArchiveDatabasePool", "is_archive_unavailable"]
logger = logging.getLogger("darwin.archive.pool")


class ArchiveDatabasePool:
    """Lazy-connect asyncpg pool guarded by an ArchiveBreaker."""

    def __init__(self, *, dsn: str | None = None, read_only: bool = True,
                 max_size: int | None = None, acquire_timeout: float | None = None,
                 command_timeout: float | None = None, connect_timeout: float = 3.0,
                 breaker_reset_s: float = 15.0) -> None:
        self._dsn, self.read_only = cfg.resolve_dsn(dsn), read_only
        self._conn_kw = cfg.conn_kwargs(self._dsn)
        mx, acq, cmd = cfg.PROFILES[bool(read_only)]
        self._max_size, self._acquire_timeout = max_size or mx, acquire_timeout or acq
        self._command_timeout, self._connect_timeout = command_timeout or cmd, connect_timeout
        app = "darwin-archive-ro" if read_only else "darwin-archive-rw"
        self._settings = {"application_name": app, "plan_cache_mode": cfg.PLAN_CACHE_MODE,
                          "statement_timeout": str(int(self._command_timeout * 1000))}
        if read_only:
            self._settings["default_transaction_read_only"] = "on"
        self._pool: asyncpg.Pool | None = None
        self._lock = asyncio.Lock()
        self._breaker = ArchiveBreaker(reset_s=breaker_reset_s)

    @property
    def breaker_state(self) -> str:
        return self._breaker.state

    @property
    def last_error(self) -> str | None:
        return self._breaker.last_error

    async def _ensure_pool(self) -> asyncpg.Pool:
        async with self._lock:
            if self._pool is None:
                self._pool = await asyncpg.create_pool(
                    self._dsn, min_size=0, max_size=self._max_size, timeout=self._connect_timeout,
                    command_timeout=self._command_timeout, server_settings=self._settings,
                    init=cfg.init_conn, **self._conn_kw)
            return self._pool

    async def _checkout(self) -> tuple[asyncpg.Pool, asyncpg.Connection]:
        pool = None
        try:
            pool = await self._ensure_pool()
            return pool, await pool.acquire(timeout=self._acquire_timeout)
        except Exception as exc:
            self._breaker.failure(exc, exhausted=pool is not None and is_saturated(pool))
            raise ArchiveUnavailableError(
                f"archive PG acquire failed: {type(exc).__name__}") from exc

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        """Yield a connection or raise ArchiveUnavailableError (breaker open / probe busy)."""
        is_probe = self._breaker.admit()
        try:
            pool, conn = await self._checkout()
            try:
                yield conn
                self._breaker.success()
            except Exception as exc:
                if is_archive_unavailable(exc):
                    self._breaker.failure(exc)
                raise
            finally:
                await pool.release(conn)
        finally:
            if is_probe:
                self._breaker.release_probe()

    async def close(self) -> None:
        pool, self._pool = self._pool, None
        if pool is None:
            return
        try:
            await asyncio.wait_for(pool.close(), timeout=5.0)
        except Exception as exc:  # noqa: BLE001 -- shutdown path must never raise
            logger.warning("archive PG pool close failed (%s); terminating", type(exc).__name__)
            pool.terminate()
