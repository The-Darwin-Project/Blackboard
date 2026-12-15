# BlackBoard/src/adapters/k8s_nonce_secret.py
# @ai-rules:
# 1. [Constraint]: <= 100L; K8s Secret adapter for registration nonces -- NEVER log nonce values or import Brain.
# 2. [Pattern]: Hexagonal driven adapter implementing RegNonceSecretPort via asyncio.to_thread + CoreV1Api.
# 3. [Gotcha]: BearerToken workaround required for kubernetes client v36+ (mirrors spawn_health.py).
"""Kubernetes Secret adapter for short-lived ephemeral agent registration nonces."""
from __future__ import annotations

import asyncio
import logging
import re
import secrets
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)
_EVENT_LABEL = "darwin.io/reg-nonce-event"


@runtime_checkable
class RegNonceSecretPort(Protocol):
    """Outbound port for storing/cleaning single-use registration nonces in K8s Secrets."""

    async def create_nonce_secret(self, event_id: str, nonces: dict[str, str]) -> str: ...
    async def delete_nonce_secret(self, secret_name: str) -> None: ...
    async def delete_event_secrets(self, event_id: str) -> None: ...


def _event_label_value(event_id: str) -> str:
    val = re.sub(r"[^A-Za-z0-9_.-]+", "-", event_id).strip("._-")[:63]
    return val.strip("._-") or "evt"


def _secret_name(event_id: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", event_id.lower()).strip("-")[:37].strip("-") or "evt"
    return f"darwin-reg-nonce-{slug}-{secrets.token_hex(4)}"


class K8sNonceSecretAdapter:
    """Stores ephemeral registration nonces in per-spawn K8s Secrets (zero secret logging)."""

    def __init__(self, namespace: str = "darwin") -> None:
        self._namespace = namespace
        self._core_api = None

    def _ensure_core_api(self):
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
            cfg.api_key["BearerToken"] = tok[7:] if isinstance(tok, str) and tok.lower().startswith("bearer ") else tok
            if "authorization" in cfg.api_key_prefix and "BearerToken" not in cfg.api_key_prefix:
                cfg.api_key_prefix["BearerToken"] = cfg.api_key_prefix["authorization"]
        self._core_api = client.CoreV1Api()
        return self._core_api

    def _create_sync(self, event_id: str, nonces: dict[str, str]) -> str:
        from kubernetes import client

        core = self._ensure_core_api()
        name = _secret_name(event_id)
        labels = {_EVENT_LABEL: _event_label_value(event_id), "app.kubernetes.io/component": "ephemeral-agent-nonce"}
        body = client.V1Secret(metadata=client.V1ObjectMeta(name=name, labels=labels), string_data=dict(nonces))
        core.create_namespaced_secret(self._namespace, body, _request_timeout=(5, 10))
        return name

    def _delete_sync(self, secret_name: str) -> None:
        from kubernetes.client.exceptions import ApiException

        core = self._ensure_core_api()
        try:
            core.delete_namespaced_secret(secret_name, self._namespace, _request_timeout=(5, 10))
        except ApiException as exc:
            if exc.status != 404:
                raise

    def _delete_event_sync(self, event_id: str) -> None:
        core = self._ensure_core_api()
        selector = f"{_EVENT_LABEL}={_event_label_value(event_id)}"
        resp = core.list_namespaced_secret(self._namespace, label_selector=selector, _request_timeout=(5, 10))
        for item in getattr(resp, "items", None) or ():
            name = getattr(getattr(item, "metadata", None), "name", None)
            if name:
                self._delete_sync(name)

    async def create_nonce_secret(self, event_id: str, nonces: dict[str, str]) -> str:
        return await asyncio.to_thread(self._create_sync, event_id, nonces)

    async def delete_nonce_secret(self, secret_name: str) -> None:
        await asyncio.to_thread(self._delete_sync, secret_name)

    async def delete_event_secrets(self, event_id: str) -> None:
        await asyncio.to_thread(self._delete_event_sync, event_id)
