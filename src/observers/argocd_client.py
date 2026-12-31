# BlackBoard/src/observers/argocd_client.py
# @ai-rules:
# 1. [Constraint]: AIR GAP -- lives in src/observers/, never imports src.agents.*.
# 2. [Security]: Never pass verify= alongside transport= on httpx.AsyncClient; trust_env=False on client & transport so ambient proxy env cannot bypass PinnedDnsNetworkBackend; follow_redirects=False; pin canonical (scheme, host, port) against Secret server; zero secret/token/body logging.
# 3. [Gotcha]: Bounded 32 MiB list JSON and 4 MiB stream line reader (never unbounded aiter_lines()); clear cached session JWT immediately on HTTP 401 before Secret re-read & single retry.
"""Pure httpx ArgoCD REST/Stream client with DNS IP pinning and dual JWT/session auth."""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
import re
import socket
import time
from enum import Enum
from typing import Any, AsyncIterator, Awaitable, Callable, Optional
from urllib.parse import urlsplit

import httpcore
import httpx

from src.observers.argocd_models import (
    ArgoCDCredentials,
    ArgoCDInstanceConfig,
    is_blocked_ip,
    normalize_server_url,
)
from src.observers.argocd_secrets import ArgoCDSecretError

logger = logging.getLogger(__name__)

LIST_APPLICATIONS_FIELDS = ",".join(
    (
        "metadata.resourceVersion",
        "items.metadata.name",
        "items.metadata.namespace",
        "items.metadata.resourceVersion",
        "items.spec.destination.namespace",
        "items.spec.syncPolicy",
        "items.spec.source",
        "items.spec.sources",
        "items.status.controllerNamespace",
        "items.status.health",
        "items.status.sync",
        "items.status.summary.images",
        "items.status.resources",
        "items.status.operationState",
        "items.status.history",
    )
)

MAX_LIST_RESPONSE_BYTES = 32 * 1024 * 1024
MAX_STREAM_LINE_BYTES = 4 * 1024 * 1024
TEST_CONNECTION_DEADLINE_S = 15.0

_DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=10.0, pool=10.0)
_TEST_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal"})


class ArgoCDErrorReason(str, Enum):
    """Closed enum of redacted ArgoCD client error reasons."""

    AUTH_FAILED = "auth_failed"
    FORBIDDEN = "forbidden"
    RESOURCE_VERSION_EXPIRED = "resource_version_expired"
    REDIRECT_BLOCKED = "redirect_blocked"
    SSRF_BLOCKED = "ssrf_blocked"
    SERVER_URL_MISMATCH = "server_url_mismatch"
    INVALID_SERVER_URL = "invalid_server_url"
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    HTTP_ERROR = "http_error"
    INVALID_RESPONSE = "invalid_response"
    STREAM_LIMIT_EXCEEDED = "stream_limit_exceeded"
    SECRET_ERROR = "secret_error"


class ArgoCDClientError(Exception):
    """Base redacted exception for ArgoCD REST/Stream client failures."""

    def __init__(self, reason: ArgoCDErrorReason = ArgoCDErrorReason.NETWORK_ERROR) -> None:
        self.reason = reason
        super().__init__(f"ArgoCD client error: {reason.value}")


class ArgoCDAuthError(ArgoCDClientError):
    """Raised when ArgoCD authentication or authorization fails (HTTP 401/403)."""

    def __init__(self, reason: ArgoCDErrorReason = ArgoCDErrorReason.AUTH_FAILED) -> None:
        super().__init__(reason)


class ArgoCDResourceVersionExpiredError(ArgoCDClientError):
    """Raised when ArgoCD watch stream resourceVersion expires (HTTP 410 / too old)."""

    def __init__(self) -> None:
        super().__init__(ArgoCDErrorReason.RESOURCE_VERSION_EXPIRED)


class ArgoCDStreamLimitError(ArgoCDClientError):
    """Raised when a response or stream line exceeds configured byte limits."""

    def __init__(self) -> None:
        super().__init__(ArgoCDErrorReason.STREAM_LIMIT_EXCEEDED)


def _decode_b64url_json_dict(segment: str) -> Optional[dict[str, Any]]:
    padded = segment + "=" * (-len(segment) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        obj = json.loads(decoded.decode("utf-8"))
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def is_jwt_token(token: str) -> bool:
    """Return True iff token is a 3-segment base64url JWT with JSON header and payload."""
    if not isinstance(token, str):
        return False
    parts = token.split(".")
    if len(parts) != 3 or not all(_B64URL_RE.match(p) for p in parts):
        return False
    return (
        _decode_b64url_json_dict(parts[0]) is not None
        and _decode_b64url_json_dict(parts[1]) is not None
    )


def _canonical_endpoint(url: str) -> tuple[str, str, int, str]:
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower().rstrip(".")
    port = parsed.port if parsed.port is not None else (443 if scheme == "https" else 80)
    return (scheme, host, port, parsed.path.rstrip("/"))


def _resolve_and_pin_url(config_url: str, secret_url: str) -> str:
    try:
        norm_cfg = normalize_server_url(config_url) if config_url else ""
        norm_sec = normalize_server_url(secret_url) if secret_url else ""
    except ValueError:
        raise ArgoCDClientError(ArgoCDErrorReason.INVALID_SERVER_URL) from None

    if not norm_sec:
        raise ArgoCDClientError(ArgoCDErrorReason.SERVER_URL_MISMATCH)

    if norm_cfg:
        if _canonical_endpoint(norm_cfg) != _canonical_endpoint(norm_sec):
            raise ArgoCDClientError(ArgoCDErrorReason.SERVER_URL_MISMATCH)

    return norm_sec


DnsResolverFn = Callable[[str, int], Awaitable[list[tuple[Any, ...]]]]


class PinnedDnsNetworkBackend(httpcore.AsyncNetworkBackend):
    """httpcore AsyncNetworkBackend that validates all DNS IPs against G4 SSRF policy and pins TCP."""

    def __init__(
        self,
        inner: Optional[httpcore.AsyncNetworkBackend] = None,
        dns_resolver: Optional[DnsResolverFn] = None,
    ) -> None:
        self._inner = inner if inner is not None else httpcore.AnyIOBackend()
        self._dns_resolver = dns_resolver

    async def _default_resolve(self, host: str, port: int) -> list[tuple[Any, ...]]:
        loop = asyncio.get_running_loop()
        return await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: Optional[float] = None,
        local_address: Optional[str] = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        clean_host = host.strip("[]")
        try:
            ip_obj = ipaddress.ip_address(clean_host)
        except ValueError:
            ip_obj = None

        if ip_obj is not None:
            if is_blocked_ip(ip_obj):
                raise ArgoCDClientError(ArgoCDErrorReason.SSRF_BLOCKED)
            validated_ips: list[str] = [str(ip_obj)]
        else:
            host_l = clean_host.lower().rstrip(".")
            if host_l in _BLOCKED_HOSTNAMES or host_l.endswith(".localhost"):
                raise ArgoCDClientError(ArgoCDErrorReason.SSRF_BLOCKED)
            resolver = self._dns_resolver if self._dns_resolver is not None else self._default_resolve
            try:
                infos = await resolver(clean_host, port)
            except OSError:
                raise ArgoCDClientError(ArgoCDErrorReason.NETWORK_ERROR) from None
            if not infos:
                raise ArgoCDClientError(ArgoCDErrorReason.SSRF_BLOCKED)
            validated_ips: list[str] = []
            for entry in infos:
                try:
                    addr_str = str(entry[4][0])
                    resolved_ip = ipaddress.ip_address(addr_str)
                except (IndexError, TypeError, ValueError):
                    raise ArgoCDClientError(ArgoCDErrorReason.SSRF_BLOCKED) from None
                if is_blocked_ip(resolved_ip):
                    raise ArgoCDClientError(ArgoCDErrorReason.SSRF_BLOCKED)
                validated_ips.append(str(resolved_ip))

        last_err = None
        for pinned_ip in validated_ips:
            try:
                return await self._inner.connect_tcp(
                    pinned_ip,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except (OSError, httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last_err = exc
        raise ArgoCDClientError(ArgoCDErrorReason.NETWORK_ERROR) from last_err

    async def connect_unix_socket(
        self,
        path: str,
        timeout: Optional[float] = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        raise ArgoCDClientError(ArgoCDErrorReason.SSRF_BLOCKED)

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


class _PinnedAsyncHTTPTransport(httpx.AsyncHTTPTransport):
    """AsyncHTTPTransport with trust_env=False, custom SSL context (trust_env=True), and DNS IP pinning."""

    def __init__(
        self,
        *,
        insecure_tls: bool = False,
        network_backend: Optional[httpcore.AsyncNetworkBackend] = None,
        limits: httpx.Limits = httpx._config.DEFAULT_LIMITS,
        http1: bool = True,
        http2: bool = False,
        retries: int = 0,
    ) -> None:
        ssl_ctx = httpx.create_ssl_context(verify=not insecure_tls, trust_env=True)
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=ssl_ctx,
            network_backend=network_backend if network_backend is not None else PinnedDnsNetworkBackend(),
            max_connections=limits.max_connections,
            max_keepalive_connections=limits.max_keepalive_connections,
            keepalive_expiry=limits.keepalive_expiry,
            http1=http1,
            http2=http2,
            retries=retries,
        )


def _check_status_guards(status_code: int) -> None:
    if 300 <= status_code < 400:
        raise ArgoCDClientError(ArgoCDErrorReason.REDIRECT_BLOCKED)
    if status_code == 401:
        raise ArgoCDAuthError(ArgoCDErrorReason.AUTH_FAILED)
    if status_code == 403:
        raise ArgoCDAuthError(ArgoCDErrorReason.FORBIDDEN)


def _parse_stream_line(raw_line: bytes) -> Optional[dict[str, Any]]:
    line_bytes = raw_line.rstrip(b"\r").strip()
    if not line_bytes:
        return None
    try:
        line = line_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise ArgoCDClientError(ArgoCDErrorReason.INVALID_RESPONSE) from None

    if line.startswith("data:"):
        line = line[5:].lstrip()
        if not line:
            return None
    elif line.startswith((":", "event:", "id:", "retry:")):
        return None

    try:
        obj = json.loads(line)
    except ValueError:
        raise ArgoCDClientError(ArgoCDErrorReason.INVALID_RESPONSE) from None

    if not isinstance(obj, dict):
        raise ArgoCDClientError(ArgoCDErrorReason.INVALID_RESPONSE)

    err = obj.get("error")
    if err:
        http_code = err.get("http_code") if isinstance(err, dict) else None
        msg = str(err.get("message") if isinstance(err, dict) else err).lower()
        if http_code == 401:
            raise ArgoCDAuthError(ArgoCDErrorReason.AUTH_FAILED)
        if http_code == 403:
            raise ArgoCDAuthError(ArgoCDErrorReason.FORBIDDEN)
        if http_code == 410 or "too old" in msg or "expired" in msg:
            raise ArgoCDResourceVersionExpiredError()
        raise ArgoCDClientError(ArgoCDErrorReason.HTTP_ERROR)

    result = obj.get("result")
    if isinstance(result, dict):
        return result
    return None


class ArgoCDRestClient:
    """Async ArgoCD REST & Watch Stream client with zero secret leakage and SSRF IP pinning."""

    def __init__(
        self,
        config: ArgoCDInstanceConfig,
        credentials_fn: Callable[[], Awaitable[ArgoCDCredentials]],
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: Optional[httpx.Timeout] = None,
    ) -> None:
        self._config = config
        self._credentials_fn = credentials_fn
        self._transport = (
            transport
            if transport is not None
            else _PinnedAsyncHTTPTransport(insecure_tls=config.insecure_tls)
        )
        self._timeout = timeout if timeout is not None else _DEFAULT_TIMEOUT
        self._client = httpx.AsyncClient(
            transport=self._transport,
            trust_env=False,
            follow_redirects=False,
            timeout=self._timeout,
        )
        self._cached_jwt: Optional[str] = None
        self._cached_auth_mode: str = "unknown"
        self._auth_lock = asyncio.Lock()
        self.on_stream_connected: Optional[Callable[[], None]] = None

    async def aclose(self) -> None:
        """Close the underlying httpx AsyncClient and connection pool."""
        await self._client.aclose()

    async def _read_bounded_json(self, resp: httpx.Response, max_bytes: int) -> Any:
        buf = bytearray()
        async for chunk in resp.aiter_bytes():
            buf.extend(chunk)
            if len(buf) > max_bytes:
                raise ArgoCDStreamLimitError()
        try:
            return json.loads(bytes(buf))
        except (ValueError, UnicodeDecodeError):
            raise ArgoCDClientError(ArgoCDErrorReason.INVALID_RESPONSE) from None

    async def _exchange_session_jwt(
        self,
        base_url: str,
        username: str,
        password: str,
        *,
        timeout: Optional[httpx.Timeout] = None,
    ) -> str:
        req_timeout = timeout if timeout is not None else self._timeout
        try:
            async with self._client.stream(
                "POST",
                f"{base_url}/api/v1/session",
                json={"username": username or "admin", "password": password},
                timeout=req_timeout,
            ) as resp:
                _check_status_guards(resp.status_code)
                if resp.status_code != 200:
                    raise ArgoCDClientError(ArgoCDErrorReason.HTTP_ERROR)
                data = await self._read_bounded_json(resp, 1024 * 1024)
        except ArgoCDClientError:
            raise
        except httpx.TimeoutException:
            raise ArgoCDClientError(ArgoCDErrorReason.TIMEOUT) from None
        except httpx.HTTPError:
            raise ArgoCDClientError(ArgoCDErrorReason.NETWORK_ERROR) from None

        token = data.get("token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise ArgoCDClientError(ArgoCDErrorReason.INVALID_RESPONSE)
        return token

    async def _resolve_auth(
        self,
        *,
        force_refresh: bool = False,
        timeout: Optional[httpx.Timeout] = None,
    ) -> tuple[str, str, str]:
        async with self._auth_lock:
            if force_refresh:
                self._cached_jwt = None
            creds = await self._credentials_fn()
            base_url = _resolve_and_pin_url(self._config.server_url, creds.server_url)
            if not creds.auth_token:
                raise ArgoCDAuthError(ArgoCDErrorReason.AUTH_FAILED)

            if creds.token_type == "bearer" or (
                creds.token_type == "auto" and is_jwt_token(creds.auth_token)
            ):
                self._cached_auth_mode = "bearer"
                return base_url, creds.auth_token, "bearer"

            self._cached_auth_mode = "password"
            if self._cached_jwt and not force_refresh:
                return base_url, self._cached_jwt, "password"

            jwt = await self._exchange_session_jwt(
                base_url, creds.username, creds.auth_token, timeout=timeout
            )
            self._cached_jwt = jwt
            return base_url, jwt, "password"

    async def _fetch_applications_page(
        self,
        fields: str,
        *,
        timeout: Optional[httpx.Timeout] = None,
    ) -> tuple[list[dict[str, Any]], str, str, str]:
        req_timeout = timeout if timeout is not None else self._timeout
        for attempt in range(2):
            base_url, jwt, auth_mode = await self._resolve_auth(
                force_refresh=(attempt > 0), timeout=req_timeout
            )
            try:
                async with self._client.stream(
                    "GET",
                    f"{base_url}/api/v1/applications",
                    params={"fields": fields} if fields else None,
                    headers={"Authorization": f"Bearer {jwt}"},
                    timeout=req_timeout,
                ) as resp:
                    if resp.status_code == 401:
                        self._cached_jwt = None
                        if attempt == 0:
                            continue
                        raise ArgoCDAuthError(ArgoCDErrorReason.AUTH_FAILED)
                    _check_status_guards(resp.status_code)
                    if resp.status_code != 200:
                        raise ArgoCDClientError(ArgoCDErrorReason.HTTP_ERROR)
                    payload = await self._read_bounded_json(resp, MAX_LIST_RESPONSE_BYTES)
            except ArgoCDClientError:
                raise
            except httpx.TimeoutException:
                raise ArgoCDClientError(ArgoCDErrorReason.TIMEOUT) from None
            except httpx.HTTPError:
                raise ArgoCDClientError(ArgoCDErrorReason.NETWORK_ERROR) from None

            if not isinstance(payload, dict):
                raise ArgoCDClientError(ArgoCDErrorReason.INVALID_RESPONSE)
            raw_items = payload.get("items")
            items = list(raw_items) if isinstance(raw_items, list) else []
            metadata = payload.get("metadata")
            rv = str(metadata.get("resourceVersion") or "") if isinstance(metadata, dict) else ""
            return items, rv, base_url, auth_mode

        raise ArgoCDAuthError(ArgoCDErrorReason.AUTH_FAILED)

    async def list_applications(
        self,
        *,
        fields: str = "",
    ) -> tuple[list[dict[str, Any]], str]:
        """List ArgoCD applications with bounded 32 MiB JSON read.

        Defaults to no ``fields`` query parameter because ArgoCD's ``fields=``
        parser (``RemoveMapFields``) silently drops ``status.sync``,
        ``status.controllerNamespace``, ``status.operationState``,
        ``status.history``, ``spec.destination``, and ``metadata.resourceVersion``
        on live OpenShift GitOps / ArgoCD clusters (~8.6 MiB full payload for
        524 apps stays well within ``MAX_LIST_RESPONSE_BYTES`` = 32 MiB).
        """
        items, rv, _, _ = await self._fetch_applications_page(fields)
        return items, rv

    async def stream_applications(self, resource_version: str) -> AsyncIterator[dict[str, Any]]:
        """Stream ArgoCD application events (NDJSON / SSE) with bounded 4 MiB line reader."""
        for attempt in range(2):
            base_url, jwt, _ = await self._resolve_auth(force_refresh=(attempt > 0))
            try:
                async with self._client.stream(
                    "GET",
                    f"{base_url}/api/v1/stream/applications",
                    params={"resourceVersion": resource_version},
                    headers={"Authorization": f"Bearer {jwt}"},
                    timeout=self._timeout,
                ) as resp:
                    if resp.status_code == 401:
                        self._cached_jwt = None
                        if attempt == 0:
                            continue
                        raise ArgoCDAuthError(ArgoCDErrorReason.AUTH_FAILED)
                    if resp.status_code == 410:
                        raise ArgoCDResourceVersionExpiredError()
                    _check_status_guards(resp.status_code)
                    if resp.status_code != 200:
                        raise ArgoCDClientError(ArgoCDErrorReason.HTTP_ERROR)
                    if self.on_stream_connected is not None:
                        self.on_stream_connected()

                    buf = bytearray()
                    try:
                        async for chunk in resp.aiter_bytes():
                            buf.extend(chunk)
                            while True:
                                nl = buf.find(b"\n")
                                if nl == -1:
                                    break
                                if nl > MAX_STREAM_LINE_BYTES:
                                    raise ArgoCDStreamLimitError()
                                raw_line = bytes(buf[:nl])
                                del buf[: nl + 1]
                                event = _parse_stream_line(raw_line)
                                if event is not None:
                                    yield event
                            if len(buf) > MAX_STREAM_LINE_BYTES:
                                raise ArgoCDStreamLimitError()

                        if buf:
                            event = _parse_stream_line(bytes(buf))
                            if event is not None:
                                yield event
                    except httpx.ReadTimeout:
                        return
                    return
            except ArgoCDAuthError as exc:
                self._cached_jwt = None
                if exc.reason == ArgoCDErrorReason.AUTH_FAILED and attempt == 0:
                    continue
                raise
            except ArgoCDClientError:
                raise
            except httpx.TimeoutException:
                raise ArgoCDClientError(ArgoCDErrorReason.TIMEOUT) from None
            except httpx.HTTPError:
                raise ArgoCDClientError(ArgoCDErrorReason.NETWORK_ERROR) from None

    async def test_connection(self) -> dict[str, Any]:
        """Probe ArgoCD connectivity: authoritative /applications list + best-effort /version."""
        start = time.monotonic()

        async def _run() -> dict[str, Any]:
            items, _, base_url, auth_mode = await self._fetch_applications_page(
                "items.metadata.name", timeout=_TEST_TIMEOUT
            )
            server_version: Optional[str] = None
            try:
                async with self._client.stream(
                    "GET",
                    f"{base_url}/api/version",
                    timeout=_TEST_TIMEOUT,
                ) as ver_resp:
                    if ver_resp.status_code == 200:
                        ver_data = await self._read_bounded_json(ver_resp, 256 * 1024)
                        if isinstance(ver_data, dict):
                            raw_ver = ver_data.get("Version") or ver_data.get("version")
                            if isinstance(raw_ver, str) and raw_ver:
                                server_version = raw_ver
            except Exception:
                server_version = None

            return {
                "ok": True,
                "latency_ms": round((time.monotonic() - start) * 1000, 1),
                "server_version": server_version,
                "app_count": len(items),
                "auth_mode": auth_mode,
                "error": None,
            }

        try:
            return await asyncio.wait_for(_run(), timeout=TEST_CONNECTION_DEADLINE_S)
        except asyncio.TimeoutError:
            error = ArgoCDErrorReason.TIMEOUT.value
        except ArgoCDClientError as exc:
            error = exc.reason.value
        except ArgoCDSecretError:
            error = ArgoCDErrorReason.SECRET_ERROR.value
        except Exception:
            error = ArgoCDErrorReason.NETWORK_ERROR.value

        return {
            "ok": False,
            "latency_ms": round((time.monotonic() - start) * 1000, 1),
            "server_version": None,
            "app_count": 0,
            "auth_mode": self._cached_auth_mode,
            "error": error,
        }
