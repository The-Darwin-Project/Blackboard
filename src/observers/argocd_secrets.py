# BlackBoard/src/observers/argocd_secrets.py
# @ai-rules:
# 1. [Constraint]: AIR GAP -- lives in src/observers/, never imports src.agents.*.
# 2. [Security]: Strictly read_namespaced_secret (never list), label darwin.io/secret-type=argocd (primary default exempt strictly for PRIMARY_ARGOCD_SLUG), mandatory server key for fail-closed URL binding, uniform redacted ArgoCDSecretError (zero existence oracle, zero secret/name logging).
# 3. [Gotcha]: BearerToken copy required for kubernetes client v36+ (mirrors src/adapters/k8s_nonce_secret.py).
"""Kubernetes Secret credential resolver for multi-instance ArgoCD observers."""
from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import os
import re
from enum import Enum
from typing import Any, Literal, Optional, Protocol, runtime_checkable

from src.observers.argocd_models import (
    PRIMARY_ARGOCD_SLUG,
    RFC1123_SECRET_NAME_RE,
    ArgoCDCredentials,
    normalize_server_url,
)

logger = logging.getLogger(__name__)

_SECRET_LABEL_KEY = "darwin.io/secret-type"
_SECRET_LABEL_VALUE = "argocd"
_DEFAULT_NAMESPACE = "darwin"
_REQUEST_TIMEOUT = (5, 10)
_VALID_TOKEN_TYPES = frozenset({"bearer", "password", "auto"})
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


class ArgoCDSecretErrorReason(str, Enum):
    """Closed enum of redacted ArgoCD Secret resolution failure reasons."""

    SECRET_UNAVAILABLE = "secret_unavailable"
    INVALID_SECRET_NAME = "invalid_secret_name"
    INVALID_SECRET_PAYLOAD = "invalid_secret_payload"


class ArgoCDSecretError(Exception):
    """Uniform redacted exception raised when resolving an ArgoCD K8s Secret fails."""

    def __init__(self, reason: ArgoCDSecretErrorReason) -> None:
        self.reason = reason
        super().__init__(f"ArgoCD secret error: {reason.value}")


@runtime_checkable
class ArgoCDSecretResolverPort(Protocol):
    """Outbound port for resolving ArgoCD credentials from a secret reference."""

    async def resolve(self, secret_name: str, slug: str = "") -> ArgoCDCredentials: ...


def _decode_b64_utf8(raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD)
    try:
        return base64.b64decode(raw_value.encode("ascii"), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeEncodeError, UnicodeDecodeError) as exc:
        raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD) from exc


def _reject_control_chars(value: str) -> str:
    if _CONTROL_CHAR_RE.search(value):
        raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD)
    return value


class K8sArgoCDSecretResolver:
    """Resolves ArgoCD credentials via single-object K8s CoreV1Api Secret reads."""

    def __init__(
        self,
        namespace: Optional[str] = None,
        default_secret_name: Optional[str] = None,
    ) -> None:
        self._namespace = (
            namespace if namespace is not None else (os.environ.get("POD_NAMESPACE") or _DEFAULT_NAMESPACE)
        )
        env_default = os.environ.get("ARGOCD_DEFAULT_SECRET_NAME", "").strip()
        self._default_secret_name = (
            default_secret_name.strip() if default_secret_name is not None else env_default
        )
        self._core_api: Any = None

    def _ensure_core_api(self) -> Any:
        if self._core_api is not None:
            return self._core_api
        from kubernetes import client, config

        try:
            config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()
        cfg = client.Configuration._default
        if cfg and "authorization" in cfg.api_key and "BearerToken" not in cfg.api_key:
            tok = cfg.api_key["authorization"]
            cfg.api_key["BearerToken"] = (
                tok[7:] if isinstance(tok, str) and tok.lower().startswith("bearer ") else tok
            )
            if "authorization" in cfg.api_key_prefix and "BearerToken" not in cfg.api_key_prefix:
                cfg.api_key_prefix["BearerToken"] = cfg.api_key_prefix["authorization"]
        self._core_api = client.CoreV1Api()
        return self._core_api

    def _read_secret_sync(self, secret_name: str) -> Any:
        core = self._ensure_core_api()
        return core.read_namespaced_secret(
            secret_name,
            self._namespace,
            _request_timeout=_REQUEST_TIMEOUT,
        )

    def _is_authorized_secret(self, secret: Any, secret_name: str, slug: str) -> bool:
        labels = getattr(getattr(secret, "metadata", None), "labels", None)
        if isinstance(labels, dict) and labels.get(_SECRET_LABEL_KEY) == _SECRET_LABEL_VALUE:
            return True
        return (
            bool(self._default_secret_name)
            and secret_name == self._default_secret_name
            and slug == PRIMARY_ARGOCD_SLUG
        )

    def _parse_credentials(self, data: Any) -> ArgoCDCredentials:
        if not isinstance(data, dict) or "auth-token" not in data or "server" not in data:
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.SECRET_UNAVAILABLE)

        auth_token = _reject_control_chars(_decode_b64_utf8(data["auth-token"]))
        if not auth_token:
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD)

        username = "admin"
        if data.get("username") is not None:
            decoded_user = _reject_control_chars(_decode_b64_utf8(data["username"]))
            if decoded_user:
                username = decoded_user

        token_type: Literal["bearer", "password", "auto"] = "auto"
        if data.get("token-type") is not None:
            raw_type = _reject_control_chars(_decode_b64_utf8(data["token-type"])).strip().lower()
            if raw_type not in _VALID_TOKEN_TYPES:
                raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD)
            token_type = raw_type  # type: ignore[assignment]

        raw_server = _reject_control_chars(_decode_b64_utf8(data["server"]))
        if not raw_server.strip():
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD)
        try:
            server_url = normalize_server_url(raw_server)
        except ValueError as exc:
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD) from exc
        if not server_url:
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD)

        return ArgoCDCredentials(
            server_url=server_url,
            auth_token=auth_token,
            username=username,
            token_type=token_type,
        )

    async def resolve(self, secret_name: str, slug: str = "") -> ArgoCDCredentials:
        """Read and validate one ArgoCD Secret in POD_NAMESPACE with uniform redacted errors."""
        if not isinstance(secret_name, str) or not RFC1123_SECRET_NAME_RE.fullmatch(secret_name):
            logger.warning("Rejected invalid ArgoCD secret reference")
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.INVALID_SECRET_NAME)

        try:
            secret = await asyncio.to_thread(self._read_secret_sync, secret_name)
        except Exception:
            logger.warning("Failed to read ArgoCD secret (%s)", ArgoCDSecretErrorReason.SECRET_UNAVAILABLE.value)
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.SECRET_UNAVAILABLE) from None

        if not self._is_authorized_secret(secret, secret_name, slug):
            logger.warning("Rejected ArgoCD secret (%s)", ArgoCDSecretErrorReason.SECRET_UNAVAILABLE.value)
            raise ArgoCDSecretError(ArgoCDSecretErrorReason.SECRET_UNAVAILABLE)

        return self._parse_credentials(getattr(secret, "data", None))
