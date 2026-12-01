# BlackBoard/src/iam/pool.py
# @ai-rules:
# 1. [Constraint]: C6-L1 -- NEVER wrap pool.acquire() in asyncio.wait_for(); pass timeout= natively to asyncpg.
# 2. [Constraint]: Bounded 3s connect/command timeout; supports discrete IAM_PG_* vars so passwords never break DSN URLs.
"""Bounded asyncpg connection pool for the authoritative darwin_iam database."""
import json; import logging; import os; import time; import asyncio; import asyncpg
from collections import deque; from typing import Any, AsyncIterator; from contextlib import asynccontextmanager
from src.iam.models import IAMDatabaseUnavailableError
logger = logging.getLogger("darwin.iam.pool")
async def _init_conn(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
class IAMDatabasePool:
    """Asyncpg pool wrapper with health tracking and bounded timeouts."""
    def __init__(
        self, *, dsn: str | None = None, host: str | None = None, port: int | None = None,
        database: str | None = None, user: str | None = None, password: str | None = None,
        min_size: int = 1, max_size: int = 10, connect_timeout: float = 3.0,
        command_timeout: float = 3.0, acquire_timeout: float = 2.0,
    ) -> None:
        self._dsn, self._host, self._port = dsn, host or os.getenv("IAM_PG_HOST", "localhost"), port or int(os.getenv("IAM_PG_PORT", "5432"))
        self._database, self._user = database or os.getenv("IAM_PG_DB", "darwin_iam"), user or os.getenv("IAM_PG_USER", "darwin")
        self._password = password if password is not None else os.getenv("IAM_PG_PASSWORD", "")
        self._min_size, self._max_size = min_size, max_size
        self._connect_timeout, self._command_timeout = connect_timeout, command_timeout
        self._acquire_timeout = acquire_timeout
        self._pool: asyncpg.Pool | None = None
        self.is_healthy: bool = False
        self.unhealthy_event: asyncio.Event = asyncio.Event()
        self.unhealthy_event.set()
        self.last_error: str | None = None
        self._consecutive_timeouts: int = 0
        self._timeout_ts: deque[float] = deque()
    @property
    def connected(self) -> bool: return self._pool is not None
    def mark_healthy(self) -> None:
        self.is_healthy, self.last_error, self._consecutive_timeouts = True, None, 0
        self._timeout_ts.clear(); self.unhealthy_event.clear()
    def mark_unhealthy(self, reason: str = "unavailable") -> None:
        self.is_healthy, self.last_error = False, reason
        self.unhealthy_event.set()
    def record_timeout(self, *, threshold: int = 2, window_s: float = 10.0, window_threshold: int = 3) -> None:
        now = time.monotonic()
        while self._timeout_ts and (now - self._timeout_ts[0]) > window_s: self._timeout_ts.popleft()
        self._timeout_ts.append(now); self._consecutive_timeouts += 1
        if self._consecutive_timeouts >= threshold or len(self._timeout_ts) >= window_threshold:
            logger.error("IAM PG pool tripped unhealthy (%d consecutive, %d in %.0fs)", self._consecutive_timeouts, len(self._timeout_ts), window_s)
            self.mark_unhealthy("TimeoutError")
    def record_success(self) -> None: self._consecutive_timeouts = 0
    async def connect(self, *, mark_healthy: bool = False) -> None:
        if self._pool is not None: return
        kw: dict[str, Any] = {"min_size": self._min_size, "max_size": self._max_size, "timeout": self._connect_timeout, "command_timeout": self._command_timeout, "init": _init_conn}
        try:
            self._pool = await (asyncpg.create_pool(self._dsn, **kw) if self._dsn else asyncpg.create_pool(
                host=self._host, port=self._port, database=self._database, user=self._user, password=self._password, **kw,
            ))
            if mark_healthy: self.mark_healthy()
        except (asyncpg.PostgresError, OSError, TimeoutError) as exc:
            self.mark_unhealthy(type(exc).__name__)
            raise IAMDatabaseUnavailableError(f"IAM PG connect failed: {exc}") from exc
    async def ping(self) -> bool:
        try:
            if not self._pool: await self.connect()
            async with self._pool.acquire(timeout=self._acquire_timeout) as c:
                ok = await c.fetchval("SELECT 1") == 1
                if ok: self.record_success()
                return ok
        except Exception as exc:
            logger.warning("IAM PG ping failed (%s): %s", type(exc).__name__, exc)
            return False
    async def close(self) -> None:
        pool = self._pool; self._pool, self.is_healthy = None, False
        if pool is not None:
            try: await asyncio.wait_for(pool.close(), timeout=5.0)
            except (TimeoutError, asyncio.TimeoutError) as exc:
                logger.warning("IAM PG pool close timed out (%s); terminating", type(exc).__name__); pool.terminate()
            except Exception as exc: logger.warning("IAM PG pool close failed (%s): %s", type(exc).__name__, exc)
    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        pool = self._pool
        if pool is None:
            raise IAMDatabaseUnavailableError("IAM database pool is not connected")
        try:
            conn = await pool.acquire(timeout=self._acquire_timeout)
        except TimeoutError as exc:
            self.record_timeout()
            raise IAMDatabaseUnavailableError("IAM PG acquire timed out") from exc
        except (asyncpg.PostgresConnectionError, asyncpg.CannotConnectNowError, asyncpg.OperatorInterventionError, asyncpg.InterfaceError, OSError) as exc:
            self.mark_unhealthy(type(exc).__name__)
            raise IAMDatabaseUnavailableError("IAM PG acquire connection failed") from exc
        try:
            yield conn
            self.record_success()
        finally:
            await pool.release(conn)
    def health_snapshot(self) -> dict[str, Any]:
        return {"healthy": self.is_healthy, "connected": self.connected, "size": self._pool.get_size() if self._pool else 0, "last_error": self.last_error}
