# BlackBoard/src/channels/slack_iam_notifier.py
# @ai-rules:
# 1. [Constraint]: <= 100L; async Slack DM fan-out & sibling card freeze implementing IamNotifierPort.
# 2. [Pattern]: Pre-loop 60s NX cooldown, Semaphore(5), 5.0s API timeout, requester_display_name in 14d card hash.
"""Async Slack DM notifier for IAM join and assistance requests."""
from __future__ import annotations
import asyncio, inspect, json, logging, time
from typing import Any, Sequence
from .slack_iam_blocks import build_assistance_card_blocks, build_join_request_card_blocks, format_frozen_assistance_card_blocks, format_frozen_join_card_blocks
from .slack_signing import sign_card_token
logger = logging.getLogger("darwin.slack.iam_notifier")
_CARD_TTL, _SLACK_TIMEOUT = 14 * 86400, 5.0
_dec = lambda v: v.decode("utf-8") if isinstance(v, (bytes, bytearray)) else str(v)
_sget = lambda obj, k: obj.get(k) if (isinstance(obj, dict) or (hasattr(obj, "get") and not inspect.iscoroutinefunction(obj.get))) else None

class SlackIamNotifier:
    """Non-blocking Slack DM notifier implementing IamNotifierPort."""
    def __init__(self, slack_channel: Any, redis: Any) -> None:
        self._slack, self._redis = slack_channel, redis
        self._sem, self._tasks, self._uid_cache = asyncio.Semaphore(5), set(), {}

    def _spawn(self, coro: Any) -> None:
        t = asyncio.create_task(coro); self._tasks.add(t); t.add_done_callback(self._tasks.discard)

    async def _cooldown_ok(self, kind: str, req_email: str, target: str) -> bool:
        if self._redis is None: return True
        try: return bool(await asyncio.wait_for(self._redis.set(f"darwin:iam:notify_cd:{kind}:{req_email.strip().lower()}:{target}", "1", nx=True, ex=60), timeout=1.0))
        except Exception: return True

    async def _lookup_uid(self, client: Any, email: str) -> str | None:
        norm, cached = email.strip().lower(), self._uid_cache.get(email.strip().lower())
        if cached and (time.time() - cached[1]) < 3600: return cached[0]
        res = await asyncio.wait_for(client.users_lookupByEmail(email=email), timeout=_SLACK_TIMEOUT)
        uid = _sget(_sget(res, "user"), "id")
        if isinstance(uid, str) and uid: self._uid_cache[norm] = (uid, time.time()); return uid
        return None

    async def _send_one(self, client: Any, kind: str, record: Any, email: str, dn: str) -> dict[str, str] | None:
        async with self._sem:
            try:
                if not (uid := await self._lookup_uid(client, email)): return None
                dm = await asyncio.wait_for(client.conversations_open(users=uid), timeout=_SLACK_TIMEOUT)
                if not (dm_ch := _sget(_sget(dm, "channel"), "id")): return None
                tok_fn = lambda act, u=uid: sign_card_token({"k": kind, "id": record.id, "act": act, "u": u})
                blocks = build_join_request_card_blocks(record, requester_display_name=dn, token_fn=tok_fn) if kind == "join" else build_assistance_card_blocks(record, requester_display_name=dn, token_fn=tok_fn)
                posted = await asyncio.wait_for(client.chat_postMessage(channel=dm_ch, text="IAM request", blocks=blocks), timeout=_SLACK_TIMEOUT)
                return {"c": str(_sget(posted, "channel") or dm_ch), "ts": str(_sget(posted, "ts") or "")}
            except Exception as exc:
                logger.warning("IAM card DM failed for %s (%s): %s", email, kind, exc); return None

    async def _fanout(self, kind: str, record: Any, emails: Sequence[str], dn: str) -> None:
        if (client := getattr(getattr(self._slack, "_app", None), "client", None)) is None: return
        dedup = list({e.strip().lower(): e for e in emails if e and e.strip()}.values())
        cards = [c for c in await asyncio.gather(*(self._send_one(client, kind, record, e, dn) for e in dedup)) if c and c["ts"]]
        if cards and self._redis is not None:
            try:
                key = f"darwin:iam:cards:{kind}:{record.id}"
                await self._redis.hset(key, mapping={"cards": json.dumps(cards), "requester_display_name": dn})
                await self._redis.expire(key, _CARD_TTL)
            except Exception as exc: logger.warning("Failed to save card hash %s:%s: %s", kind, record.id, exc)

    async def _freeze(self, kind: str, record: Any) -> None:
        if (client := getattr(getattr(self._slack, "_app", None), "client", None)) is None or self._redis is None: return
        try: raw = await self._redis.hgetall(f"darwin:iam:cards:{kind}:{record.id}")
        except Exception: return
        if not raw: return
        decoded = {_dec(k): _dec(v) for k, v in raw.items()}
        cards, dn = json.loads(decoded.get("cards") or "[]"), decoded.get("requester_display_name", "")
        blocks = format_frozen_join_card_blocks(record, requester_display_name=dn) if kind == "join" else format_frozen_assistance_card_blocks(record, requester_display_name=dn)
        async def _upd(c: dict[str, str]) -> None:
            async with self._sem:
                try: await asyncio.wait_for(client.chat_update(channel=c["c"], ts=c["ts"], text="Request resolved", blocks=blocks), timeout=_SLACK_TIMEOUT)
                except Exception as exc: logger.warning("IAM card freeze failed (%s): %s", c.get("ts"), exc)
        await asyncio.gather(*(_upd(c) for c in cards if c.get("c") and c.get("ts")))

    async def notify_join_request_created(self, record: Any, recipient_emails: Sequence[str], *, requester_display_name: str = "") -> None:
        if recipient_emails and await self._cooldown_ok("join", record.requester_email, record.team_slug):
            self._spawn(self._fanout("join", record, recipient_emails, requester_display_name))

    async def notify_join_request_decided(self, record: Any) -> None:
        self._spawn(self._freeze("join", record))

    async def notify_assistance_created(self, record: Any, recipient_emails: Sequence[str], *, requester_display_name: str = "") -> None:
        if recipient_emails and await self._cooldown_ok("assist", record.requester_email, "platform"):
            self._spawn(self._fanout("assist", record, recipient_emails, requester_display_name))

    async def notify_assistance_resolved(self, record: Any) -> None:
        self._spawn(self._freeze("assist", record))

    async def close(self) -> None:
        if (tasks := list(self._tasks)):
            _, pending = await asyncio.wait(tasks, timeout=5.0)
            for t in pending: t.cancel()
            if pending: await asyncio.gather(*pending, return_exceptions=True)
