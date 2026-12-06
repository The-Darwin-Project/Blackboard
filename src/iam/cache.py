# BlackBoard/src/iam/cache.py
# @ai-rules:
# 1. [Constraint]: <= 100L; Security Invariant #1: NEVER cache resolution='degraded' or errors in micro-cache or Redis L1.
# 2. [Pattern]: MGET gen-versioned L1 + Lua CAS SETEX + asyncio.shield single-flight + rebind_principal on _micro/followers.
# 3. [Constraint]: NEVER import src.dependencies, src.agents, or src.adapters.
"""Generation-versioned Redis L1 authz cache with 5s micro-cache and single-flight coalescing."""
from __future__ import annotations
import asyncio, logging, os, time
from collections import OrderedDict
from typing import Any
from redis.exceptions import RedisError
from src.iam.cache_pubsub import AuthzCacheSubscriber, CAS_SETEX_LUA, GLOBAL_GEN_KEY, deserialize_principal, is_break_glass, publish_invalidation, rebind_principal, serialize_principal
from src.iam.models import IAMDatabaseUnavailableError, PrincipalContext, normalize_email
logger = logging.getLogger("darwin.iam.cache")
IAM_L1_TIMEOUT_S = float(os.getenv("IAM_L1_TIMEOUT_S", "0.5"))
def _needs_idp_upgrade(p: PrincipalContext, user: Any) -> bool:
    return not p.is_platform_admin and p.is_platform_admin_source is None and is_break_glass(user)
class RedisAuthzCache:
    """Two-tier (5s local LRU + 60s gen-versioned Redis L1) single-flight authz cache."""
    def __init__(self, redis: Any, reconciler: Any, pool: Any = None, *, ttl_s: int = 60, micro_ttl_s: float = 5.0, l1_timeout_s: float | None = None) -> None:
        self._redis, self._reconciler, self._pool = redis, reconciler, pool
        self._ttl_s, self._micro_ttl_s, self._l1_timeout_s = ttl_s, micro_ttl_s, IAM_L1_TIMEOUT_S if l1_timeout_s is None else float(l1_timeout_s)
        self._micro, self._inflight, self._user_local_gen = OrderedDict(), {}, {}
        self._local_gen, self._known_g = 0, 0
        self._cas_script = redis.register_script(CAS_SETEX_LUA) if hasattr(redis, "register_script") else None
        self._sub = AuthzCacheSubscriber(redis, self._evict_user, self._evict_global)
    async def start(self) -> None: await self._sub.start()
    async def stop(self) -> None: await self._sub.stop()
    def _evict_user(self, email: str) -> None:
        if norm := normalize_email(email):
            self._micro.pop(norm, None); self._inflight.pop(norm, None)
            self._user_local_gen[norm] = self._user_local_gen.get(norm, 0) + 1
    def _evict_global(self) -> None:
        self._micro.clear(); self._inflight.clear(); self._local_gen += 1
    def _put_micro(self, norm: str, p: PrincipalContext) -> None:
        if len(self._micro) >= 256: self._micro.popitem(last=False)
        self._micro[norm] = (time.monotonic() + self._micro_ttl_s, p); self._micro.move_to_end(norm)
    async def resolve(self, user: Any) -> PrincipalContext:
        norm = normalize_email(getattr(user, "email", None))
        if not norm or "@" not in norm: return PrincipalContext.from_user(user, email=None, resolution="stateless", is_platform_admin=False)
        if self._pool is not None and not self._pool.is_healthy:
            return PrincipalContext.from_user(user, resolution="degraded", iam_degraded=True, break_glass_eligible=is_break_glass(user))
        if (hit := self._micro.get(norm)) is not None:
            if time.monotonic() < hit[0] and not _needs_idp_upgrade(hit[1], user):
                self._micro.move_to_end(norm)
                return rebind_principal(hit[1], user, norm, res="l1")
            self._micro.pop(norm, None)
        lg, ug = self._local_gen, self._user_local_gen.get(norm, 0)
        g, u, l1_ok, cached = await self._read_l1(user, norm)
        if cached is not None and not _needs_idp_upgrade(cached, user):
            if self._local_gen == lg and self._user_local_gen.get(norm, 0) == ug: self._put_micro(norm, cached)
            return cached
        leader = (task := self._inflight.get(norm)) is None
        if leader:
            task = asyncio.create_task(self._resolve_miss(user, norm, lg, ug, g, u, l1_ok))
            self._inflight[norm] = task
            task.add_done_callback(lambda t, k=norm: (None if t.cancelled() else t.exception(), self._inflight.pop(k, None) if self._inflight.get(k) is t else None))
        out = await asyncio.shield(task)
        if not leader and _needs_idp_upgrade(out, user):
            return await self._resolve_miss(user, norm, self._local_gen, self._user_local_gen.get(norm, 0), g, u, l1_ok)
        return out if leader else rebind_principal(out, user, norm)
    async def _read_l1(self, user: Any, norm: str) -> tuple[int, int, bool, PrincipalContext | None]:
        try:
            vals = await asyncio.wait_for(self._redis.mget(GLOBAL_GEN_KEY, f"darwin:iam:v1:user_gen:{norm}", f"darwin:iam:v1:g{self._known_g}:authz:{norm}"), timeout=self._l1_timeout_s)
            g, u, raw = int(vals[0] or 0), int(vals[1] or 0), vals[2]
            if g != self._known_g:
                self._known_g = g; raw = await asyncio.wait_for(self._redis.get(f"darwin:iam:v1:g{g}:authz:{norm}"), timeout=self._l1_timeout_s)
            if raw:
                p = deserialize_principal(user, raw, g=g, u=u)
                return g, u, True, p
            return g, u, True, None
        except (RedisError, OSError, asyncio.TimeoutError) as exc:
            logger.warning("IAM L1 read degraded to miss: %s", exc); return 0, 0, False, None
    async def _resolve_miss(self, user: Any, norm: str, lg: int, ug: int, g: int, u: int, l1_ok: bool) -> PrincipalContext:
        try: p = await self._reconciler.reconcile_user(user)
        except IAMDatabaseUnavailableError:
            return PrincipalContext.from_user(user, resolution="degraded", iam_degraded=True, break_glass_eligible=is_break_glass(user))
        if p.resolution == "degraded" or p.iam_degraded: return p
        if self._local_gen == lg and self._user_local_gen.get(norm, 0) == ug: self._put_micro(norm, p)
        if l1_ok and self._cas_script is not None:
            try: await asyncio.wait_for(self._cas_script(keys=[GLOBAL_GEN_KEY, f"darwin:iam:v1:user_gen:{norm}", f"darwin:iam:v1:g{g}:authz:{norm}"], args=[g, u, self._ttl_s, serialize_principal(p, g=g, u=u)]), timeout=self._l1_timeout_s)
            except (RedisError, OSError, asyncio.TimeoutError, TypeError) as exc: logger.warning("IAM L1 write skipped: %s", exc)
        return p
    async def _inv(self, norm: str | None) -> None:
        self._evict_global() if norm is None else self._evict_user(norm)
        try:
            if (g := await asyncio.wait_for(publish_invalidation(self._redis, norm), timeout=self._l1_timeout_s)) is not None: self._known_g = g
        except (RedisError, OSError, asyncio.TimeoutError) as exc: logger.warning("IAM L1 invalidate failed: %s", exc)
    async def ping(self) -> bool:
        try: return bool(await asyncio.wait_for(self._redis.ping(), timeout=self._l1_timeout_s))
        except Exception: return False
    async def invalidate_user(self, email: str) -> None:
        if norm := normalize_email(email): await self._inv(norm)
    async def invalidate_global(self) -> None: await self._inv(None)
