# BlackBoard/src/channels/slack_signing.py
# @ai-rules:
# 1. [Constraint]: <= 100L; deterministic Slack HMAC signing/verification for onboarding, IAM cards & write-ins.
# 2. [Security]: Never silently use os.urandom in prod for 24h/30d onboarding/IAM card tokens; cached test seed only.
"""Consolidated domain-separated HMAC signing and verification for Slack modals and cards."""
from __future__ import annotations

import base64, hashlib, hmac, json, os, time
from typing import Any, Sequence

_EPHEMERAL_SECRET: bytes = os.urandom(32)
_ONBOARDING_ENVS = ("DARWIN_ONBOARDING_HMAC_SECRET", "SLACK_SIGNING_SECRET", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN")
_ONBOARDING_TAG = b"darwin-slack-onboarding-v1"
_CARD_TAG = b"darwin-slack-iam-card-v1"


def derive_slack_hmac_key(domain_tag: bytes, env_vars: Sequence[str], *, allow_ephemeral_fallback: bool = False) -> bytes:
    """Derive a domain-separated HMAC key preserving hmac.new(secret, domain_tag, sha256) order."""
    for var in env_vars:
        val = os.environ.get(var, "").strip()
        if val:
            return hmac.new(val.encode("utf-8"), domain_tag, hashlib.sha256).digest()
    if allow_ephemeral_fallback or os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("DARWIN_ALLOW_EPHEMERAL_SLACK_HMAC", "").lower() == "true":
        return hmac.new(_EPHEMERAL_SECRET, domain_tag, hashlib.sha256).digest()
    raise RuntimeError(f"Missing Slack HMAC secret in environment: {', '.join(env_vars)}")


def _sign_token(payload: dict[str, Any], *, key: bytes, ttl_sec: int) -> str:
    data = json.dumps({"p": payload, "t": int(time.time()), "ttl": ttl_sec}, separators=(",", ":"))
    b64 = base64.b64encode(data.encode("utf-8")).decode("ascii")
    return f"{b64}.{hmac.new(key, b64.encode('ascii'), hashlib.sha256).hexdigest()}"


def _verify_token(
    token: str, *, key: bytes, required_keys: frozenset[str], expected_user_id: str | None = None,
    now: float | None = None, max_ttl: int = 30 * 86400,
) -> dict[str, Any]:
    if not isinstance(token, str) or "." not in token:
        raise ValueError("Invalid token format")
    b64, sig = token.split(".", 1)
    if not (b64.isascii() and sig.isascii()):
        raise ValueError("Invalid token format")
    if not hmac.compare_digest(sig, hmac.new(key, b64.encode("ascii"), hashlib.sha256).hexdigest()):
        raise ValueError("Signature mismatch")
    data = json.loads(base64.b64decode(b64).decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("t"), (int, float)) or not isinstance(data.get("ttl"), (int, float)):
        raise ValueError("Invalid token payload")
    cur_now = time.time() if now is None else float(now)
    if data["ttl"] > max_ttl or data["t"] > cur_now + 300:
        raise ValueError("Invalid token timestamp")
    if data["ttl"] <= 0 or cur_now > data["t"] + data["ttl"]:
        raise ValueError("Token expired")
    payload = data.get("p")
    if not isinstance(payload, dict) or not required_keys.issubset(payload.keys()):
        raise ValueError("Invalid token payload")
    if expected_user_id is not None and payload.get("u") != expected_user_id:
        raise ValueError("Token user mismatch")
    return payload


def sign_onboarding_token(payload: dict[str, Any], ttl_sec: int = 86400) -> str:
    """Sign a 24h user-bound onboarding modal/CTA token."""
    return _sign_token(payload, key=derive_slack_hmac_key(_ONBOARDING_TAG, _ONBOARDING_ENVS), ttl_sec=ttl_sec)


def verify_onboarding_token(token: str, *, expected_user_id: str | None = None, now: float | None = None) -> dict[str, Any]:
    """Verify a 24h onboarding token and optional user binding."""
    key = derive_slack_hmac_key(_ONBOARDING_TAG, _ONBOARDING_ENVS)
    return _verify_token(token, key=key, required_keys=frozenset({"u", "n"}), expected_user_id=expected_user_id, now=now, max_ttl=86400)


def sign_card_token(payload: dict[str, Any], ttl_sec: int = 30 * 86400) -> str:
    """Sign a 30d recipient-bound IAM admin card action token."""
    return _sign_token(payload, key=derive_slack_hmac_key(_CARD_TAG, _ONBOARDING_ENVS), ttl_sec=ttl_sec)


def verify_card_token(token: str, *, expected_user_id: str | None = None, now: float | None = None) -> dict[str, Any]:
    """Verify a 30d IAM admin card action token and optional user binding."""
    key = derive_slack_hmac_key(_CARD_TAG, _ONBOARDING_ENVS)
    return _verify_token(token, key=key, required_keys=frozenset({"k", "id", "act", "u"}), expected_user_id=expected_user_id, now=now, max_ttl=30 * 86400)
