# BlackBoard/src/channels/slack_stash.py
# @ai-rules:
# 1. [Constraint]: <= 100L; 1-per-user Redis prompt stash & atomic inflight->done claim tombstones.
# 2. [Pattern]: Decodes Redis bytes|str safely; caps text at Slack's 40000-char limit without truncation.
"""Redis-backed 1-per-user Slack prompt stash for replay after onboarding."""
from __future__ import annotations

import json, secrets
from typing import Any, Literal

StashKind = Literal["slash", "mention", "dm", "modal"]
MAX_STASH_TEXT_LEN = 40000
_VALID_KINDS = frozenset({"slash", "mention", "dm", "modal"})
_STASH_PREFIX = "darwin:iam:stash:"
_USER_PTR_PREFIX = "darwin:iam:stash_user:"
_CLAIM_PREFIX = "darwin:iam:stash_claim:"


def _decode(val: Any) -> str | None:
    if val is None:
        return None
    return val.decode("utf-8") if isinstance(val, (bytes, bytearray)) else str(val)


async def stash_pending_prompt(redis: Any, *, user_id: str, payload: dict[str, Any], ttl_sec: int = 900) -> str:
    """Persist a 1-per-user Slack prompt payload in Redis for post-onboarding replay."""
    if not user_id:
        raise ValueError("user_id is required")
    kind = str(payload.get("kind") or "")
    if kind not in _VALID_KINDS:
        raise ValueError(f"Unsupported stash kind: {kind!r}")
    channel_id = str(payload.get("channel_id") or "")
    if not channel_id:
        raise ValueError("channel_id is required")
    text = str(payload.get("text") or "")
    if len(text) > MAX_STASH_TEXT_LEN:
        raise ValueError(f"Prompt exceeds {MAX_STASH_TEXT_LEN} character Slack limit")
    clean = {
        "kind": kind, "text": text, "channel_id": channel_id,
        "channel_type": str(payload.get("channel_type") or ""),
        "thread_ts": str(payload.get("thread_ts") or ""), "event_ts": str(payload.get("event_ts") or ""),
        "user_id": user_id, "team_id": str(payload.get("team_id") or ""),
    }
    prev_nonce = _decode(await redis.get(f"{_USER_PTR_PREFIX}{user_id}"))
    if prev_nonce:
        await redis.delete(f"{_STASH_PREFIX}{prev_nonce}")
    nonce = secrets.token_urlsafe(18)
    await redis.set(f"{_STASH_PREFIX}{nonce}", json.dumps(clean), ex=ttl_sec)
    await redis.set(f"{_USER_PTR_PREFIX}{user_id}", nonce, ex=ttl_sec)
    return nonce


async def get_user_stash_nonce(redis: Any, user_id: str) -> str:
    """Return the active stash nonce for user_id if still present in Redis."""
    if redis is None or not user_id:
        return ""
    nonce = _decode(await redis.get(f"{_USER_PTR_PREFIX}{user_id}"))
    return nonce if (nonce and await redis.exists(f"{_STASH_PREFIX}{nonce}")) else ""


async def claim_stash(redis: Any, nonce: str, *, user_id: str) -> tuple[str, dict[str, Any] | None]:
    """Atomically claim a stashed prompt with an inflight NX lock; returns (status, payload)."""
    if not nonce:
        return "empty", None
    ckey = f"{_CLAIM_PREFIX}{nonce}"
    if not await redis.set(ckey, "inflight", nx=True, ex=120):
        return "already_claimed", None
    raw = _decode(await redis.get(f"{_STASH_PREFIX}{nonce}"))
    if raw is None:
        await redis.set(ckey, "done", ex=86400)
        return "missing", None
    data = json.loads(raw)
    if data.get("user_id") != user_id:
        await redis.delete(ckey)
        return "forbidden", None
    return "claimed", data


async def mark_stash_done(redis: Any, nonce: str, *, user_id: str) -> None:
    """Seal stash claim tombstone for 86400s and remove consumed stash/pointer keys."""
    if not nonce:
        return
    await redis.set(f"{_CLAIM_PREFIX}{nonce}", "done", ex=86400)
    await redis.delete(f"{_STASH_PREFIX}{nonce}")
    if _decode(await redis.get(f"{_USER_PTR_PREFIX}{user_id}")) == nonce:
        await redis.delete(f"{_USER_PTR_PREFIX}{user_id}")
