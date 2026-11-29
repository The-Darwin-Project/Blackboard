# BlackBoard/src/oidc_prewarm.py
# @ai-rules:
# 1. [Constraint]: <= 100L; root ASGI middleware -- NEVER import src.adapters directly (read src.auth._oidc_adapter lazily).
# 2. [Pattern]: Pre-warms rotated JWKS kids asynchronously before sync _validate_jwt() runs on REST/WS requests.
"""ASGI middleware that pre-warms unknown OIDC JWT signing kids before sync validation."""
from __future__ import annotations

import logging
from typing import Any
from urllib.parse import parse_qs

import jwt

logger = logging.getLogger("darwin.oidc_prewarm")


def _extract_bearer_or_ws_token(scope: dict[str, Any]) -> str:
    stype = scope.get("type")
    if stype == "http":
        for name, value in scope.get("headers") or ():
            if name.lower() == b"authorization":
                raw = value.decode("latin-1")
                if raw.lower().startswith("bearer "):
                    return raw[7:].strip()
                return ""
    elif stype == "websocket":
        qs = (scope.get("query_string") or b"").decode("latin-1")
        tokens = parse_qs(qs).get("token")
        return tokens[0].strip() if tokens else ""
    return ""


class OIDCKeyPrewarmMiddleware:
    """Pure ASGI middleware pre-fetching unknown JWT kid via auth._oidc_adapter."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") in ("http", "websocket"):
            from . import auth

            adapter = getattr(auth, "_oidc_adapter", None)
            if getattr(auth, "DEX_ENABLED", False) and adapter is not None:
                token = _extract_bearer_or_ws_token(scope)
                if token:
                    try:
                        kid = jwt.get_unverified_header(token).get("kid")
                        if isinstance(kid, str) and 0 < len(kid) <= 256:
                            await adapter.ensure_signing_key(kid)
                    except (jwt.PyJWTError, Exception) as exc:
                        logger.debug("OIDC prewarm skipped: %s", exc)
        await self.app(scope, receive, send)
