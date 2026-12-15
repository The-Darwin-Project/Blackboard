# BlackBoard/src/adapters/task_token_redis.py
# @ai-rules:
# 1. [Constraint]: <= 100L; Redis adapter implementing TaskTokenPort -- NEVER import src.agents or fastapi, NEVER log raw secrets.
# 2. [Pattern]: sha256-keyed Redis opaque credentials (tokens/reconnect 3015s, GETDEL reg nonces 600s) + index sets for scan-free revoke.
"""Redis adapter for TaskTokenPort (task tokens, GETDEL nonces, and ws_reconnect credentials)."""
from __future__ import annotations
import json, secrets, time
from dataclasses import asdict
from typing import Any
from src.adapters.task_token_reconnect import _NONCE, _REC, _REC_AGENT, _REC_EVT, REG_NONCE_TTL_S, TASK_TOKEN_TTL_S, TaskTokenReconnectMixin, _decode, loads_dict, parse_rec_member, sadd_ttl, sha256_hex
from src.iam.ports_task_token import TaskTokenClaims

_MAX_RENEW_SPAN_S = 86400
_TOK, _BY_TASK, _BY_EVT = "darwin:task_token:", "darwin:task_token_by_task:", "darwin:task_token_by_event:"


class TaskTokenRedisAdapter(TaskTokenReconnectMixin):
    """Async Redis implementation of TaskTokenPort using sha256-hashed opaque tokens."""
    def __init__(self, redis: Any) -> None: self._redis = redis

    async def _get_hashed(self, prefix: str, secret: str, *, delete: bool = False) -> tuple[str, dict[str, Any]] | None:
        if not isinstance(secret, str) or not secret: return None
        dig = sha256_hex(secret)
        raw = await (self._redis.getdel(f"{prefix}{dig}") if delete else self._redis.get(f"{prefix}{dig}"))
        data = loads_dict(raw)
        return (dig, data) if data is not None else None
    def _parse_by_task(raw: Any) -> tuple[str, str]:
        raw_s = _decode(raw)
        try:
            p = json.loads(raw_s)
            return (p[0], p[1]) if isinstance(p, list) and len(p) == 2 else (raw_s, "")
        except ValueError: return raw_s, ""
    async def mint(self, claims: TaskTokenClaims) -> str:
        token = secrets.token_urlsafe(32)
        dig, ttl_s = sha256_hex(token), max(TASK_TOKEN_TTL_S, int(claims.expires_at - time.time()))
        if not await self._redis.set(f"{_BY_TASK}{claims.task_id}", json.dumps([dig, claims.event_id]), ex=ttl_s, nx=True):
            raise FileExistsError(f"Task token already minted for task_id={claims.task_id}")
        try:
            pipe = self._redis.pipeline()
            pipe.set(f"{_TOK}{dig}", json.dumps(asdict(claims)), ex=ttl_s)
            sadd_ttl(pipe, f"{_BY_EVT}{claims.event_id}", f"{dig}:{claims.task_id}", ttl_s)
            await pipe.execute()
        except BaseException: await self._redis.delete(f"{_BY_TASK}{claims.task_id}"); raise
        return token
    async def verify(self, token: str) -> TaskTokenClaims | None:
        if not (found := await self._get_hashed(_TOK, token)): return None
        d = found[1]
        try:
            tid, eid, role, scope, team, email, exp = d["task_id"], d["event_id"], d["role"], d["workspace_scope"], d.get("team_id"), d.get("created_by_email"), float(d["expires_at"])
            if exp < time.time() or not all(isinstance(v, str) for v in (tid, eid, role, scope)): return None
            if (team is not None and not isinstance(team, str)) or (email is not None and not isinstance(email, str)): return None
            return TaskTokenClaims(tid, eid, role, scope, team, email, exp)
        except (KeyError, TypeError, ValueError): return None
    async def renew(self, token: str) -> None:
        if (found := await self._get_hashed(_TOK, token)) is None: return
        dig, data = found
        tid, eid, now = data.get("task_id"), data.get("event_id"), time.time()
        try: cur_exp = float(data["expires_at"])
        except (KeyError, TypeError, ValueError): return
        if not isinstance(tid, str) or not isinstance(eid, str) or cur_exp < now: return
        if not (raw_bt := await self._redis.get(f"{_BY_TASK}{tid}")) or TaskTokenRedisAdapter._parse_by_task(raw_bt)[0] != dig: return
        cap_exp = float(data.get("_max_exp", cur_exp + _MAX_RENEW_SPAN_S))
        new_exp = min(max(cur_exp, now + TASK_TOKEN_TTL_S), cap_exp)
        data["expires_at"], data["_max_exp"], ttl_s = new_exp, cap_exp, max(TASK_TOKEN_TTL_S, int(new_exp - now))
        pipe = self._redis.pipeline()
        pipe.set(f"{_TOK}{dig}", json.dumps(data), ex=ttl_s, xx=True)
        pipe.expire(f"{_BY_TASK}{tid}", ttl_s); pipe.expire(f"{_BY_EVT}{eid}", ttl_s)
        await pipe.execute()
    async def revoke(self, task_id: str) -> None:
        if not task_id or not isinstance((raw := await self._redis.get(f"{_BY_TASK}{task_id}")), (str, bytes)) or not raw: return
        dig, eid = TaskTokenRedisAdapter._parse_by_task(raw)
        pipe = self._redis.pipeline()
        pipe.delete(f"{_TOK}{dig}", f"{_BY_TASK}{task_id}")
        if eid: pipe.srem(f"{_BY_EVT}{eid}", f"{dig}:{task_id}")
        await pipe.execute()
    async def revoke_event(self, event_id: str) -> None:
        if not event_id: return
        tok_m = await self._redis.smembers(f"{_BY_EVT}{event_id}") or set()
        rec_m = await self._redis.smembers(f"{_REC_EVT}{event_id}") or set()
        pipe = self._redis.pipeline()
        for m in tok_m:
            dig, _, tid = _decode(m).partition(":")
            pipe.delete(f"{_TOK}{dig}")
            if tid: pipe.delete(f"{_BY_TASK}{tid}")
        for m in rec_m:
            dig, aid, m_role = parse_rec_member(_decode(m))
            pipe.delete(f"{_REC}{dig}")
            if aid: pipe.srem(f"{_REC_AGENT}{aid}", f"{dig}:{event_id}:{m_role}" if m_role is not None else f"{dig}:{event_id}")
        pipe.delete(f"{_BY_EVT}{event_id}", f"{_REC_EVT}{event_id}")
        await pipe.execute()
    async def mint_reg_nonce(self, event_id: str, role: str) -> str:
        nonce = secrets.token_urlsafe(32)
        await self._redis.set(f"{_NONCE}{sha256_hex(nonce)}", json.dumps({"event_id": event_id, "role": role}), ex=REG_NONCE_TTL_S)
        return nonce
    async def verify_reg_nonce(self, nonce: str) -> tuple[str, str] | None: return await self._read_nonce(nonce, delete=False)
    async def consume_reg_nonce(self, nonce: str) -> tuple[str, str] | None: return await self._read_nonce(nonce, delete=True)
    async def _read_nonce(self, nonce: str, *, delete: bool) -> tuple[str, str] | None:
        if (found := await self._get_hashed(_NONCE, nonce, delete=delete)) is None: return None
        eid, role = found[1].get("event_id"), found[1].get("role")
        return (eid, role) if isinstance(eid, str) and eid and isinstance(role, str) else None
