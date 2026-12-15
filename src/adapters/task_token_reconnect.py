# BlackBoard/src/adapters/task_token_reconnect.py
# @ai-rules:
# 1. [Constraint]: <= 100L; ws_reconnect mixin for TaskTokenRedisAdapter -- NEVER import src.agents or fastapi, NEVER log raw secrets.
# 2. [Pattern]: sha256-keyed ws_reconnect credentials (3015s TTL) + primary (_REC_AGENT/_REC_EVT) & grace (_REC_GA/_REC_GE) sets.
"""Reconnect Redis operations and shared helpers for TaskTokenRedisAdapter."""
from __future__ import annotations
import hashlib, json, secrets
from typing import Any
TASK_TOKEN_TTL_S, REG_NONCE_TTL_S = 3015, 600
_NONCE, _REC, _MISSING = "darwin:task_reg_nonce:", "darwin:ws_reconnect:", "darwin:iam:task_token_missing"
_REC_AGENT, _REC_EVT = "darwin:ws_reconnect_by_agent:", "darwin:ws_reconnect_by_event:"
_REC_GA, _REC_GE = "darwin:ws_reconnect_grace_by_agent:", "darwin:ws_reconnect_grace_by_event:"

def sha256_hex(raw: str) -> str: return hashlib.sha256(raw.encode("utf-8")).hexdigest()
def _decode(raw: Any) -> str: return raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
def loads_dict(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, (str, bytes)) or not raw: return None
    try: data = json.loads(_decode(raw))
    except (TypeError, ValueError): return None
    return data if isinstance(data, dict) else None
def sadd_ttl(pipe: Any, key: str, member: str, ttl_s: int = TASK_TOKEN_TTL_S) -> None:
    pipe.sadd(key, member); pipe.expire(key, ttl_s)
def parse_rec_member(raw_m: str) -> tuple[str, str, str | None]:
    parts = raw_m.split(":", 2)
    return parts[0], (parts[1] if len(parts) > 1 else ""), (parts[2] if len(parts) > 2 else None)
def _rec_mem(dig: str, ident: str, role: str | None) -> str:
    return f"{dig}:{ident}:{role}" if role is not None else f"{dig}:{ident}"

class TaskTokenReconnectMixin:
    """Mixin supplying ws_reconnect operations for TaskTokenRedisAdapter."""
    _redis: Any
    async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str:
        token = secrets.token_urlsafe(32); dig = sha256_hex(token)
        pipe = self._redis.pipeline()
        pipe.set(f"{_REC}{dig}", json.dumps({"agent_id": agent_id, "event_id": event_id, "role": role}), ex=TASK_TOKEN_TTL_S)
        sadd_ttl(pipe, f"{_REC_AGENT}{agent_id}", f"{dig}:{event_id}:{role}")
        if event_id: sadd_ttl(pipe, f"{_REC_EVT}{event_id}", f"{dig}:{agent_id}:{role}")
        await pipe.execute(); return token
    async def verify_reconnect(self, token: str, *, consume_grace: bool = False) -> tuple[str, str, str] | None:
        if (found := await self._get_hashed(_REC, token)) is None: return None  # type: ignore[attr-defined]
        dig, d = found; aid, eid, role = d.get("agent_id"), d.get("event_id"), d.get("role")
        if not (isinstance(aid, str) and aid and isinstance(eid, str) and isinstance(role, str)): return None
        if consume_grace:
            hits = [dm for m in await self._redis.smembers(f"{_REC_GA}{aid}") or set() for dm in (_decode(m),) if parse_rec_member(dm)[0] == dig]
            if hits:
                if await self._get_hashed(_REC, token, delete=True) is None: return None  # type: ignore[attr-defined]
                pipe = self._redis.pipeline()
                for dm in hits:
                    pipe.srem(f"{_REC_GA}{aid}", dm)
                    if eid: pipe.srem(f"{_REC_GE}{eid}", _rec_mem(dig, aid, parse_rec_member(dm)[2]))
                try: await pipe.execute()
                except Exception: pass
        return (aid, eid, role)
    async def renew_reconnect(self, agent_id: str, event_id: str) -> None:
        if not agent_id: return
        members = await self._redis.smembers(f"{_REC_AGENT}{agent_id}") or set()
        matched = [d for m in members for d, eid, _ in (parse_rec_member(_decode(m)),) if d and (not event_id or eid == event_id)]
        if not matched: return
        pipe = self._redis.pipeline()
        for dig in matched: pipe.expire(f"{_REC}{dig}", TASK_TOKEN_TTL_S)
        pipe.expire(f"{_REC_AGENT}{agent_id}", TASK_TOKEN_TTL_S)
        if event_id: pipe.expire(f"{_REC_EVT}{event_id}", TASK_TOKEN_TTL_S)
        await pipe.execute()
    async def revoke_reconnect(self, agent_id: str, event_id: str, role: str | None = None, exclude_token: str | None = None, grace_ttl_s: int = 0) -> None:
        if not agent_id and not event_id: return
        exclude_dig = sha256_hex(exclude_token) if exclude_token else None
        pairs = ((_REC_AGENT, _REC_EVT),) if grace_ttl_s > 0 else ((_REC_AGENT, _REC_EVT), (_REC_GA, _REC_GE))
        pipe, dirty = self._redis.pipeline(), False
        for a_pfx, e_pfx in pairs:
            src_key = f"{a_pfx}{agent_id}" if agent_id else f"{e_pfx}{event_id}"
            for m in await self._redis.smembers(src_key) or set():
                dm = _decode(m); dig, other, mr = parse_rec_member(dm)
                if (agent_id and event_id and other != event_id) or (role is not None and mr != role) or dig == exclude_dig: continue
                dirty = True
                pipe.expire(f"{_REC}{dig}", grace_ttl_s) if grace_ttl_s > 0 else pipe.delete(f"{_REC}{dig}")
                pipe.srem(src_key, dm)
                peer_key = f"{e_pfx}{other}" if (agent_id and other) else (f"{a_pfx}{other}" if (not agent_id and other) else "")
                if peer_key: pipe.srem(peer_key, _rec_mem(dig, agent_id or event_id, mr))
                if grace_ttl_s > 0:
                    aid, eid = (agent_id, other) if agent_id else (other, event_id)
                    if aid: sadd_ttl(pipe, f"{_REC_GA}{aid}", _rec_mem(dig, eid, mr), grace_ttl_s)
                    if eid: sadd_ttl(pipe, f"{_REC_GE}{eid}", _rec_mem(dig, aid, mr), grace_ttl_s)
        if dirty: await pipe.execute()
    async def _revoke_rec_for_event(self, event_id: str) -> None:
        pri_m, grc_m = await self._redis.smembers(f"{_REC_EVT}{event_id}") or set(), await self._redis.smembers(f"{_REC_GE}{event_id}") or set()
        pipe = self._redis.pipeline()
        for a_pfx, ms in ((_REC_AGENT, pri_m), (_REC_GA, grc_m)):
            for m in ms:
                dig, aid, mr = parse_rec_member(_decode(m))
                pipe.delete(f"{_REC}{dig}")
                if aid: pipe.srem(f"{a_pfx}{aid}", _rec_mem(dig, event_id, mr))
        pipe.delete(f"{_REC_EVT}{event_id}", f"{_REC_GE}{event_id}"); await pipe.execute()
    async def restore_reg_nonce(self, nonce: str, event_id: str, role: str) -> None:
        if not isinstance(nonce, str) or not nonce: return
        await self._redis.set(f"{_NONCE}{sha256_hex(nonce)}", json.dumps({"event_id": event_id, "role": role}), ex=REG_NONCE_TTL_S, nx=True)
    async def record_missing_token(self, route: str) -> None:
        if route: await self._redis.hincrby(_MISSING, route, 1)
    async def get_missing_token_counts(self) -> dict[str, int]:
        return {_decode(k): int(v) for k, v in (await self._redis.hgetall(_MISSING) or {}).items()}
