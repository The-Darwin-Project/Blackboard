# BlackBoard/src/iam/cache_pubsub.py
# @ai-rules:
# 1. [Constraint]: <= 97L; Pub/Sub get_message(timeout=5.0) inside background task on socket_timeout=None.
# 2. [Pattern]: Holds Lua CAS SETEX script, PrincipalContext JSON codec, rebind_principal, and Pub/Sub listener.
# 3. [Constraint]: NEVER import src.dependencies, src.agents, or src.adapters.
"""Redis L1 authz cache Lua script, PrincipalContext codec, and Pub/Sub invalidation listener."""
from __future__ import annotations
import asyncio, json, logging
from dataclasses import replace
from datetime import datetime
from typing import Any, Callable
from redis.exceptions import RedisError
from src import auth
from src.iam.models import PrincipalContext, TeamMembershipClaim
logger, GLOBAL_GEN_KEY, IAM_INVALIDATE_CHANNEL = logging.getLogger("darwin.iam.cache"), "darwin:iam:v1:global_gen", "darwin:iam:v1:invalidate"
CAS_SETEX_LUA = (
    "local cur_g = tonumber(redis.call('GET', KEYS[1]) or '0')\nlocal cur_u = tonumber(redis.call('GET', KEYS[2]) or '0')\n"
    "if cur_g ~= tonumber(ARGV[1]) or cur_u ~= tonumber(ARGV[2]) then return 0 end\nredis.call('SETEX', KEYS[3], tonumber(ARGV[3]), ARGV[4])\nreturn 1\n"
)
def is_break_glass(user: Any) -> bool:
    if getattr(user, "source", "dashboard") != "dashboard": return False
    return bool(auth.OBS_ADMIN_GROUPS & {str(r).strip().lower() for r in (getattr(user, "roles", None) or ()) if str(r).strip()})
def rebind_principal(p: PrincipalContext, user: Any, norm: str, *, res: str | None = None) -> PrincipalContext:
    dn = getattr(user, "display_name", None) if p.iam_degraded else (p.display_name or getattr(user, "display_name", None))
    kw: dict[str, Any] = {"resolution": res} if res is not None else {}
    return replace(
        p, **kw, display_name=dn, source=getattr(user, "source", "dashboard"),
        user_id=getattr(user, "user_id", "anonymous"), full_name=getattr(user, "full_name", None),
        break_glass_eligible=is_break_glass(user), email=getattr(user, "email", None) or norm,
        roles=list(getattr(user, "roles", ()) or ()), jwt_exp=getattr(user, "jwt_exp", None),
        groups_claim_present=bool(getattr(user, "groups_claim_present", False)),
    )
def serialize_principal(p: PrincipalContext, *, g: int = 0, u: int = 0) -> str:
    return json.dumps({
        "g": g, "u": u, "display_name": p.display_name,
        "is_platform_admin": p.is_platform_admin, "is_platform_admin_source": p.is_platform_admin_source,
        "onboarding_completed_at": p.onboarding_completed_at.isoformat() if p.onboarding_completed_at else None,
        "ai_governance_ack_at": p.ai_governance_ack_at.isoformat() if p.ai_governance_ack_at else None,
        "github_username": p.github_username, "gitlab_username": p.gitlab_username, "default_view": p.default_view, "default_scope": p.default_scope,
        "team_memberships": [{"team_slug": m.team_slug, "role": m.role, "source": m.source} for m in p.team_memberships],
    })
def deserialize_principal(user: Any, raw: str, *, g: int | None = None, u: int | None = None) -> PrincipalContext | None:
    try:
        d = json.loads(raw)
        if (g is not None and d.get("g") != g) or (u is not None and d.get("u") != u): return None
        claims = tuple(TeamMembershipClaim(m["team_slug"], m["role"], m.get("source", "manual")) for m in d.get("team_memberships", ()))
        onb, ack = d.get("onboarding_completed_at"), d.get("ai_governance_ack_at")
        return PrincipalContext.from_user(
            user, resolution="l1", iam_degraded=False, break_glass_eligible=is_break_glass(user),
            display_name=d.get("display_name") or getattr(user, "display_name", ""),
            is_platform_admin=bool(d.get("is_platform_admin", False)), is_platform_admin_source=d.get("is_platform_admin_source"),
            onboarding_completed_at=datetime.fromisoformat(onb) if onb else None, ai_governance_ack_at=datetime.fromisoformat(ack) if ack else None,
            github_username=d.get("github_username"), gitlab_username=d.get("gitlab_username"),
            default_view=d.get("default_view", "workspace"), default_scope="private" if (d.get("default_scope") == "global" and not bool(d.get("is_platform_admin", False))) else d.get("default_scope", "private"), team_memberships=claims,
        )
    except (json.JSONDecodeError, ValueError, KeyError, TypeError): return None
async def publish_invalidation(redis_client: Any, norm: str | None = None) -> int | None:
    if norm is None:
        g = int(await redis_client.incr(GLOBAL_GEN_KEY)); await redis_client.publish(IAM_INVALIDATE_CHANNEL, json.dumps({"type": "global"})); return g
    await redis_client.incr(f"darwin:iam:v1:user_gen:{norm}"); g = int((await redis_client.get(GLOBAL_GEN_KEY)) or 0)
    await redis_client.delete(f"darwin:iam:v1:g{g}:authz:{norm}"); await redis_client.publish(IAM_INVALIDATE_CHANNEL, json.dumps({"type": "user", "email": norm})); return None
class AuthzCacheSubscriber:
    """Background Pub/Sub subscriber with dedicated socket_timeout=None connection (Auditor A)."""
    def __init__(self, redis_client: Any, on_user: Callable[[str], None], on_global: Callable[[], None]) -> None:
        self._redis, self._on_user, self._on_global, self._task, self._stopped = redis_client, on_user, on_global, None, False
    async def start(self) -> None:
        if self._task is None or self._task.done(): self._stopped, self._task = False, asyncio.create_task(self._listen_loop())
    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try: await self._task
            except asyncio.CancelledError: pass
        self._task = None
    async def _listen_loop(self) -> None:
        backoff = 1.0
        while not self._stopped:
            client, owned, pubsub, failed = self._redis, False, None, False
            try:
                pool = getattr(self._redis, "connection_pool", None); kwargs = getattr(pool, "connection_kwargs", None)
                if isinstance(kwargs, dict) and "Fake" not in type(self._redis).__name__:
                    import redis.asyncio as aioredis
                    client, owned = aioredis.Redis(connection_pool=aioredis.ConnectionPool(connection_class=pool.connection_class, **{"decode_responses": False, **kwargs, "socket_timeout": None, "socket_keepalive": True}), auto_close_connection_pool=True), True
                pubsub = client.pubsub(); await pubsub.subscribe(IAM_INVALIDATE_CHANNEL); backoff = 1.0
                while not self._stopped:
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=5.0)
                    if msg and msg.get("data"):
                        backoff = 1.0; d = json.loads(msg["data"] if isinstance(msg["data"], str) else msg["data"].decode("utf-8"))
                        self._on_global() if d.get("type") == "global" else (self._on_user(str(d["email"])) if d.get("email") else None)
            except asyncio.CancelledError: raise
            except (RedisError, OSError, TimeoutError, Exception) as exc:
                logger.warning("IAM cache pubsub error (%s, retry in %.1fs): %s", type(exc).__name__, backoff, exc); failed = True
            finally:
                for res in [r for r in (pubsub, client if owned else None) if r is not None]:
                    try: await res.aclose()
                    except Exception: pass
            if failed and not self._stopped: await asyncio.sleep(backoff); backoff = min(backoff * 2.0, 30.0)
