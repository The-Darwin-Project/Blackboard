# BlackBoard/src/state/redis_client.py
# @ai-rules:
# 1. [Constraint]: socket_timeout MUST exceed the longest BRPOP/BLPOP timeout
#    used anywhere in the codebase (currently 5s in blackboard.dequeue_event).
# 2. [Gotcha]: redis-py 8.x defaults socket_timeout=5s; omitting it breaks
#    blocking commands. Always set explicitly.
# 3. [Pattern]: Singleton pattern via module-global _redis_client; get_redis()
#    is a FastAPI dependency.
"""
Redis async client for Darwin Blackboard.

Uses validated redis.asyncio pattern with from_url().
Includes retry logic for sidecar startup race conditions.
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import TYPE_CHECKING, Optional, Union

import redis.asyncio as redis

if TYPE_CHECKING:
    from redis.asyncio import Redis

logger = logging.getLogger(__name__)

# Global client instance (singleton)
from src.skill_reconciler.constants import sanitize_redis_port

_redis_client: Optional["Redis"] = None

# Retry configuration -- 30 attempts x 2s = 60s window for standalone Redis deployment startup
REDIS_RETRY_ATTEMPTS = int(os.getenv("REDIS_RETRY_ATTEMPTS", "30"))
REDIS_RETRY_DELAY = float(os.getenv("REDIS_RETRY_DELAY", "2.0"))


class RedisClient:
    """
    Async Redis client wrapper with health check and retry logic.
    
    Usage:
        client = RedisClient()
        await client.connect()  # Includes retry for sidecar startup
        await client.ping()
        await client.close()
    """
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[Union[int, str]] = None,
        password: Optional[str] = None,
        db: int = 0,
        max_connections: Optional[int] = None,
    ):
        self.host = host or os.getenv("REDIS_HOST", "localhost")
        raw_port = port if port is not None else os.getenv("REDIS_PORT", "6379")
        self.port = sanitize_redis_port(raw_port)
        self.password = password or os.getenv("REDIS_PASSWORD", "")
        self.db = db
        # When set, a bounded BlockingConnectionPool is used: exhaustion waits up to
        # POOL_TIMEOUT_S then raises redis.exceptions.ConnectionError("No connection available.").
        self.max_connections = max_connections
        self._client: Optional["Redis"] = None
    
    @property
    def url(self) -> str:
        """Build Redis connection URL."""
        if self.password:
            return f"redis://:{self.password}@{self.host}:{self.port}/{self.db}"
        return f"redis://{self.host}:{self.port}/{self.db}"
    
    async def connect(self) -> "Redis":
        """
        Connect to Redis with retry logic for sidecar startup.
        
        Retries connection up to REDIS_RETRY_ATTEMPTS times with
        REDIS_RETRY_DELAY seconds between attempts. This handles
        the race condition where the brain starts before Redis sidecar.
        
        Returns the Redis client instance.
        """
        if self._client is not None:
            return self._client
        
        logger.info(f"Connecting to Redis at {self.host}:{self.port}")
        
        last_error: Optional[Exception] = None
        
        for attempt in range(1, REDIS_RETRY_ATTEMPTS + 1):
            try:
                self._client = self._build_client()
                # Verify connection
                await self.ping()
                logger.info(f"Redis connection established (attempt {attempt})")
                return self._client
            
            except (redis.ConnectionError, redis.TimeoutError, ConnectionError, TimeoutError, OSError) as e:
                last_error = e
                if attempt < REDIS_RETRY_ATTEMPTS:
                    logger.warning(
                        f"Redis connection attempt {attempt}/{REDIS_RETRY_ATTEMPTS} failed: {type(e).__name__}: {e}. "
                        f"Retrying in {REDIS_RETRY_DELAY}s..."
                    )
                    await asyncio.sleep(REDIS_RETRY_DELAY)
                    self._client = None  # Reset for retry
                else:
                    logger.error(
                        f"Redis connection failed after {REDIS_RETRY_ATTEMPTS} attempts: {type(e).__name__}: {e}"
                    )
        
        # All retries exhausted
        raise ConnectionError(
            f"Failed to connect to Redis after {REDIS_RETRY_ATTEMPTS} attempts: {last_error}"
        )
    
    POOL_TIMEOUT_S = 30.0

    def _build_client(self) -> "Redis":
        opts = {"decode_responses": True, "socket_timeout": 30, "socket_connect_timeout": 10}
        if self.max_connections:
            pool = redis.BlockingConnectionPool.from_url(
                self.url, max_connections=int(self.max_connections), timeout=self.POOL_TIMEOUT_S, **opts,
            )
            return redis.Redis.from_pool(pool)  # client owns the pool -> aclose() disconnects it
        return redis.Redis.from_url(self.url, **opts)

    async def ping(self) -> bool:
        """
        Health check - test Redis connectivity.
        
        Returns True if Redis responds to PING.
        Raises ConnectionError if Redis is unavailable.
        """
        if self._client is None:
            raise ConnectionError("Redis client not connected")
        
        try:
            result = await self._client.ping()
            return result
        except redis.ConnectionError as e:
            logger.error(f"Redis health check failed: {e}")
            raise ConnectionError(f"Redis unavailable: {e}") from e
    
    async def close(self) -> None:
        """Close Redis connection and cleanup."""
        if self._client is not None:
            logger.info("Closing Redis connection")
            await self._client.aclose()
            self._client = None
    
    @property
    def client(self) -> Redis:
        """Get the Redis client instance (must be connected first)."""
        if self._client is None:
            raise ConnectionError("Redis client not connected. Call connect() first.")
        return self._client


async def get_redis() -> Redis:
    """
    Get the global Redis client instance.
    
    Creates a new connection if one doesn't exist.
    Used as FastAPI dependency.
    """
    global _redis_client
    
    if _redis_client is None:
        client = RedisClient()
        _redis_client = await client.connect()
    
    return _redis_client


async def close_redis() -> None:
    """Close the global Redis connection."""
    global _redis_client
    
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
