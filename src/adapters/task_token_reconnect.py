# BlackBoard/src/adapters/task_token_reconnect.py
# @ai-rules:
# 1. [Constraint]: <= 100L; ws_reconnect mixin for TaskTokenRedisAdapter -- NEVER import src.agents or fastapi, NEVER log raw secrets.
# 2. [Pattern]: sha256-keyed ws_reconnect credentials (3015s TTL) + role-tagged _REC_AGENT/_REC_EVT sets for scan-free revoke/renew.
"""Reconnect Redis operations and shared helpers for TaskTokenRedisAdapter."""
from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any

TASK_TOKEN_TTL_S, REG_NONCE_TTL_S = 3015, 600
_NONCE = "darwin:task_reg_nonce:"
_REC = "darwin:ws_reconnect:"
_REC_AGENT = "darwin:ws_reconnect_by_agent:"
_REC_EVT = "darwin:ws_reconnect_by_event:"
_MISSING = "darwin:iam:task_token_missing"

def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def _decode(raw: Any) -> str: return raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)

def loads_dict(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, (str, bytes)) or not raw: return None
    try: data = json.loads(_decode(raw))
    except (TypeError, ValueError): return None
    return data if isinstance(data, dict) else None

def sadd_ttl(pipe: Any, key: str, member: str, ttl_s: int = TASK_TOKEN_TTL_S) -> None:
    pipe.sadd(key, member)
    pipe.expire(key, ttl_s)

def parse_rec_member(raw_m: str) -> tuple[str, str, str | None]:
    parts = raw_m.split(":", 2)
    return parts[0], (parts[1] if len(parts) > 1 else ""), (parts[2] if len(parts) > 2 else None)

class TaskTokenReconnectMixin:
    """Mixin supplying ws_reconnect operations for TaskTokenRedisAdapter."""
    _redis: Any

    async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str:
        token = secrets.token_urlsafe(32)
        dig = sha256_hex(token)
        pipe = self._redis.pipeline()
        pipe.set(f"{_REC}{dig}", json.dumps({"agent_id": agent_id, "event_id": event_id, "role": role}), ex=TASK_TOKEN_TTL_S)
        sadd_ttl(pipe, f"{_REC_AGENT}{agent_id}", f"{dig}:{event_id}:{role}")
        if event_id: sadd_ttl(pipe, f"{_REC_EVT}{event_id}", f"{dig}:{agent_id}:{role}")
        await pipe.execute()
        return token

    async def verify_reconnect(self, token: str) -> tuple[str, str, str] | None:
        found = await self._get_hashed(_REC, token)  # type: ignore[attr-defined]
        if found is None: return None
        aid, eid, role = found[1].get("agent_id"), found[1].get("event_id"), found[1].get("role")
        return (aid, eid, role) if isinstance(aid, str) and aid and isinstance(eid, str) and isinstance(role, str) else None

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
        src_key = f"{_REC_AGENT}{agent_id}" if agent_id else f"{_REC_EVT}{event_id}"
        members = await self._redis.smembers(src_key) or set()
        hits = [
            (dm, d, o, mr) for m in members for dm in (_decode(m),) for d, o, mr in (parse_rec_member(dm),)
            if (not agent_id or not event_id or o == event_id) and (role is None or mr == role) and d != exclude_dig
        ]
        if not hits: return
        pipe = self._redis.pipeline()
        for raw_m, dig, other, m_role in hits:
            if grace_ttl_s > 0: pipe.expire(f"{_REC}{dig}", grace_ttl_s); continue
            pipe.delete(f"{_REC}{dig}")
            pipe.srem(src_key, raw_m)
            peer_key = f"{_REC_EVT}{other}" if (agent_id and other) else (f"{_REC_AGENT}{other}" if (not agent_id and other) else "")
            if peer_key: pipe.srem(peer_key, (f"{dig}:{agent_id}:{m_role}" if agent_id else f"{dig}:{event_id}:{m_role}") if m_role is not None else f"{dig}:{agent_id or event_id}")
        await pipe.execute()

    async def restore_reg_nonce(self, nonce: str, event_id: str, role: str) -> None:
        if not isinstance(nonce, str) or not nonce: return
        await self._redis.set(f"{_NONCE}{sha256_hex(nonce)}", json.dumps({"event_id": event_id, "role": role}), ex=REG_NONCE_TTL_S, nx=True)

    async def record_missing_token(self, route: str) -> None:
        if route:
            await self._redis.hincrby(_MISSING, route, 1)

    async def get_missing_token_counts(self) -> dict[str, int]:
        raw = await self._redis.hgetall(_MISSING) or {}
        return {_decode(k): int(v) for k, v in raw.items()}
