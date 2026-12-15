# BlackBoard/src/agents/agent_session_store.py
# @ai-rules:
# 1. [Constraint]: <= 100L; durable Redis session store (zero Brain/LLM/route imports).
# 2. [Pattern]: Keyed by event_id+agent with 24h TTL & index set; get() propagates RedisError (callers choose fail-open vs fail-closed).
# 3. [Security]: Tenant binding check (team_id, workspace_scope, workspace_id, created_by_email) prevents cross-tenant/owner reuse.
from __future__ import annotations
import inspect, time
from dataclasses import dataclass
from typing import Any
SESSION_TTL_SECONDS = 86400
_KEY_PREFIX, _IDX_PREFIX = "darwin:agent_session:", "darwin:agent_session_idx:"

def _norm_opt(val: str | None, *, lower: bool = False) -> str | None:
    s = val.strip() if isinstance(val, str) else ""
    return (s.lower() if lower else s) or None
def _norm_scope(workspace_scope: str | None) -> str:
    return (workspace_scope.strip() or "global") if isinstance(workspace_scope, str) else "global"
async def _maybe_await(res: Any) -> Any:
    return await res if inspect.isawaitable(res) else res

@dataclass(frozen=True)
class AgentSession:
    """Persisted agent session affinity record bound to an event's tenant stamp."""
    session_id: str
    mode: str = ""
    team_id: str | None = None
    workspace_scope: str = "global"
    updated_at: float = 0.0
    workspace_id: str = ""
    created_by_email: str | None = None

class AgentSessionStore:
    """Async Redis-backed durable store for event-scoped agent sessions."""
    def __init__(self, redis: Any) -> None: self._redis = redis

    async def _exec(self, *steps: tuple[str, tuple[Any, ...], dict[str, Any]]) -> None:
        pipe_fn = getattr(self._redis, "pipeline", None)
        if callable(pipe_fn):
            pipe = await _maybe_await(pipe_fn())
            for method, args, kwargs in steps:
                await _maybe_await(getattr(pipe, method)(*args, **kwargs))
            await _maybe_await(pipe.execute())
            return
        for method, args, kwargs in steps:
            await _maybe_await(getattr(self._redis, method)(*args, **kwargs))

    async def get(
        self, event_id: str, agent: str, *, team_id: str | None = None,
        workspace_scope: str = "global", workspace_id: str | None = None, created_by_email: str | None = None,
    ) -> AgentSession | None:
        if self._redis is None: return None
        raw = await _maybe_await(self._redis.hgetall(f"{_KEY_PREFIX}{event_id}:{agent}"))
        if not isinstance(raw, dict) or not isinstance(raw.get("session_id"), str) or not raw["session_id"]:
            return None
        s_team, s_scope = _norm_opt(raw.get("team_id")), _norm_scope(raw.get("workspace_scope"))
        s_ws_id, s_email = _norm_opt(raw.get("workspace_id")) or "", _norm_opt(raw.get("created_by_email"), lower=True)
        if (s_team != _norm_opt(team_id) or s_scope != _norm_scope(workspace_scope)
                or s_ws_id != (_norm_opt(workspace_id) or "") or s_email != _norm_opt(created_by_email, lower=True)):
            return None
        try: updated_at = float(raw.get("updated_at") or 0.0)
        except (TypeError, ValueError): updated_at = 0.0
        mode = raw.get("mode") if isinstance(raw.get("mode"), str) else ""
        return AgentSession(raw["session_id"], mode, s_team, s_scope, updated_at, s_ws_id, s_email)

    async def put(
        self, event_id: str, agent: str, session_id: str,
        *, mode: str = "", team_id: str | None = None, workspace_scope: str = "global",
        workspace_id: str | None = None, created_by_email: str | None = None,
    ) -> None:
        if self._redis is None or not session_id:
            return
        key, idx_key = f"{_KEY_PREFIX}{event_id}:{agent}", f"{_IDX_PREFIX}{event_id}"
        mapping = {
            "session_id": session_id, "mode": mode or "", "team_id": _norm_opt(team_id) or "",
            "workspace_scope": _norm_scope(workspace_scope), "workspace_id": _norm_opt(workspace_id) or "",
            "created_by_email": _norm_opt(created_by_email, lower=True) or "", "updated_at": str(time.time()),
        }
        await self._exec(
            ("hset", (key,), {"mapping": mapping}), ("expire", (key, SESSION_TTL_SECONDS), {}),
            ("sadd", (idx_key, key), {}), ("expire", (idx_key, SESSION_TTL_SECONDS), {}),
        )

    async def clear(self, event_id: str, agent: str) -> None:
        if self._redis is None:
            return
        key, idx_key = f"{_KEY_PREFIX}{event_id}:{agent}", f"{_IDX_PREFIX}{event_id}"
        await self._exec(("delete", (key,), {}), ("srem", (idx_key, key), {}))

    async def clear_event(self, event_id: str) -> None:
        if self._redis is None:
            return
        idx_key = f"{_IDX_PREFIX}{event_id}"
        members = await _maybe_await(self._redis.smembers(idx_key))
        keys = [m for m in members if isinstance(m, str) and m] if isinstance(members, (set, list, tuple, frozenset)) else []
        keys.append(idx_key)
        await _maybe_await(self._redis.delete(*keys))
