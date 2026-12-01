# BlackBoard/src/adapters/oidc_adapter.py
# @ai-rules:
# 1. [Constraint]: ALL SSL/self-signed cert handling lives here exclusively. No other module touches ssl.
# 2. [Pattern]: get_signing_key() is a pure dict lookup on the hot path -- zero network calls.
# 3. [Pattern]: Background refresh via asyncio.Task. Configurable interval, default 60 min.
# 4. [Pattern]: Async key rotation pre-warm via ensure_signing_key(kid) with global Lock, 5s min interval & neg cache.
# 5. [Constraint]: This adapter is the single point of contact with Dex's internal HTTPS endpoint.
"""OIDC JWKS key adapter -- fetches and caches signing keys from Dex internal service."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
import json
import logging
import os
import time
from typing import Any

import httpx
from jwt.algorithms import ECAlgorithm, RSAAlgorithm

logger = logging.getLogger(__name__)

_REFRESH_INTERVAL = int(os.getenv("OIDC_KEY_REFRESH_INTERVAL", "3600"))
_MIN_REFETCH_INTERVAL_S = 5.0
_NEG_KID_CACHE_MAX = 256


class OIDCKeyAdapter:
    """Fetches JWKS from Dex and caches signing keys in memory."""

    def __init__(self, jwks_url: str) -> None:
        self._jwks_url = jwks_url
        self._keys: dict[str, Any] = {}
        self._refresh_task: asyncio.Task | None = None
        self._fetch_lock = asyncio.Lock()
        self._last_fetch_ts: float | None = None
        self._neg_kids: OrderedDict[str, float] = OrderedDict()

    async def start(self) -> None:
        await self._fetch_keys()
        self._last_fetch_ts = time.monotonic()
        self._refresh_task = asyncio.create_task(self._refresh_loop())
        logger.info("OIDCKeyAdapter started: %d keys cached from %s", len(self._keys), self._jwks_url)

    async def stop(self) -> None:
        if self._refresh_task and not self._refresh_task.done():
            self._refresh_task.cancel()
            try:
                await self._refresh_task
            except asyncio.CancelledError:
                pass
        logger.info("OIDCKeyAdapter stopped")

    def get_signing_key(self, kid: str) -> Any:
        """Pure in-memory lookup. Raises KeyError if kid not cached."""
        key = self._keys.get(kid)
        if not key:
            raise KeyError(f"Signing key '{kid}' not found in JWKS (have: {list(self._keys.keys())})")
        return key

    def _is_neg_cached(self, kid: str, now: float) -> bool:
        exp = self._neg_kids.get(kid)
        if exp is None:
            return False
        if now < exp:
            self._neg_kids.move_to_end(kid)
            return True
        self._neg_kids.pop(kid, None)
        return False

    async def ensure_signing_key(self, kid: str) -> None:
        """Non-blocking single-flight JWKS refresh for rotated kids with 5s cooldown & neg cache."""
        if not kid or kid in self._keys:
            return
        if self._is_neg_cached(kid, time.monotonic()):
            return
        async with self._fetch_lock:
            now = time.monotonic()
            if kid in self._keys or self._is_neg_cached(kid, now):
                return
            if self._last_fetch_ts is not None and (now - self._last_fetch_ts) < _MIN_REFETCH_INTERVAL_S:
                return
            self._last_fetch_ts = now
            await self._fetch_keys()
            if kid not in self._keys:
                if len(self._neg_kids) >= _NEG_KID_CACHE_MAX:
                    self._neg_kids.popitem(last=False)
                self._neg_kids[kid] = time.monotonic() + _MIN_REFETCH_INTERVAL_S

    @property
    def loaded(self) -> bool:
        return len(self._keys) > 0

    async def _fetch_keys(self) -> None:
        try:
            async with httpx.AsyncClient(verify=False, timeout=10.0) as client:
                resp = await client.get(self._jwks_url)
                resp.raise_for_status()
            self._keys = self._parse_jwks(resp.json())
            logger.debug("JWKS refreshed: %d keys from %s", len(self._keys), self._jwks_url)
        except Exception as e:
            logger.warning("Failed to fetch JWKS from %s: %s", self._jwks_url, e)

    async def _refresh_loop(self) -> None:
        while True:
            await asyncio.sleep(_REFRESH_INTERVAL)
            async with self._fetch_lock:
                self._last_fetch_ts = time.monotonic()
                await self._fetch_keys()

    @staticmethod
    def _parse_jwks(jwks: dict) -> dict[str, Any]:
        """Parse JWKS JSON into {kid: cryptographic_key} dict."""
        keys: dict[str, Any] = {}
        for jwk in jwks.get("keys", []):
            kid = jwk.get("kid")
            if not kid:
                continue
            kty = jwk.get("kty", "")
            try:
                if kty == "RSA":
                    keys[kid] = RSAAlgorithm.from_jwk(json.dumps(jwk))
                elif kty == "EC":
                    keys[kid] = ECAlgorithm.from_jwk(json.dumps(jwk))
            except Exception as e:
                logger.warning("Failed to parse key %s (kty=%s): %s", kid, kty, e)
        return keys
