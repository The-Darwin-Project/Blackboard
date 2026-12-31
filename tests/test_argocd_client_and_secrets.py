# BlackBoard/tests/test_argocd_client_and_secrets.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs + 9-case inline probe for Step 3 (T-3 transport/SSRF, T-6, T-7): K8sArgoCDSecretResolver and pure httpx ArgoCDRestClient.
# 2. [Pattern]: Layer 3 drivers fake CoreV1Api, httpcore AsyncNetworkBackend, and chunked httpx.MockTransport; SUT imported lazily inside tests for clean RED discovery.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files; assert zero secret/token/password leakage across exceptions and caplog.
"""ATDD specs & 9-case probe for Step 3: K8sArgoCDSecretResolver & ArgoCDRestClient."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import socket
import ssl
from enum import Enum
from types import SimpleNamespace
from typing import Any, AsyncIterator, Awaitable, Callable
from unittest.mock import patch

import httpcore
import httpx
import pytest
from kubernetes.client.exceptions import ApiException

from src.observers.argocd_models import ArgoCDCredentials, ArgoCDInstanceConfig

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

_EXPECTED_15_FIELDS = frozenset(
    {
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
    }
)

_SECRET_LABEL_KEY = "darwin.io/secret-type"
_SECRET_LABEL_VAL = "argocd"
_LEGACY_SECRET_NAME = "darwin-argocd-creds"
_PRIMARY_SLUG = "openshift-gitops"
_SECRET_PASSWORD = "super-secret-argocd-password-9f8e7d"
_SESSION_JWT_1 = "header1.payload1.sig1-session-alpha"
_SESSION_JWT_2 = "header2.payload2.sig2-session-beta"
_PUBLIC_IP = "93.184.216.34"


# ---------------------------------------------------------------------------
# Layer 2 — Domain DSL Helpers
# ---------------------------------------------------------------------------


def _b64(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def _make_jwt(sub: str = "readonly-bot", marker: str = "sigtoken") -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode("ascii").rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode("utf-8")).decode("ascii").rstrip("=")
    sig = base64.urlsafe_b64encode(marker.encode("utf-8")).decode("ascii").rstrip("=")
    return f"{header}.{payload}.{sig}"


def _make_k8s_secret(
    data: dict[str, str] | None,
    *,
    labels: dict[str, str] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        metadata=SimpleNamespace(labels=labels),
        data=data,
    )


def _make_config(
    slug: str = "p02",
    server_url: str = "https://argocd.example.com",
    secret_name: str = "argocd-p02-creds",
    *,
    insecure_tls: bool = True,
) -> ArgoCDInstanceConfig:
    return ArgoCDInstanceConfig(
        slug=slug,
        server_url=server_url,
        secret_name=secret_name,
        insecure_tls=insecure_tls,
    )


def _assert_no_secret_in_logs(caplog: pytest.LogCaptureFixture, *secrets: str) -> None:
    joined = "\n".join(rec.getMessage() for rec in caplog.records)
    for sec in secrets:
        assert sec not in joined, f"Secret leaked into logs: {sec[:6]}..."


def _make_getaddrinfo_tuples(ips: list[str], port: int = 443) -> list[tuple[Any, ...]]:
    tuples: list[tuple[Any, ...]] = []
    for ip in ips:
        if ":" in ip:
            tuples.append((socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port, 0, 0)))
        else:
            tuples.append((socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port)))
    return tuples


# ---------------------------------------------------------------------------
# Layer 3 — Protocol Drivers
# ---------------------------------------------------------------------------


class _FakeCoreV1Api:
    """Fake Kubernetes CoreV1Api recording read vs list calls and request timeouts."""

    def __init__(
        self,
        secrets: dict[str, Any] | None = None,
        *,
        exc: BaseException | None = None,
    ) -> None:
        self._secrets = dict(secrets or {})
        self._exc = exc
        self.read_calls: list[tuple[str, str, Any]] = []
        self.list_calls: int = 0

    def read_namespaced_secret(self, name: str, namespace: str, _request_timeout: Any = None) -> Any:
        self.read_calls.append((name, namespace, _request_timeout))
        if self._exc is not None:
            raise self._exc
        if name not in self._secrets:
            raise ApiException(status=404, reason="Not Found")
        return self._secrets[name]

    def list_namespaced_secret(self, *args: Any, **kwargs: Any) -> Any:
        self.list_calls += 1
        raise AssertionError("Resolver must use read_namespaced_secret, never list_namespaced_secret")


class _FakeStream(httpcore.AsyncNetworkStream):
    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return b""

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        return None

    async def aclose(self) -> None:
        return None

    def get_extra_info(self, info: str) -> Any:
        return None


class _FakeInnerNetworkBackend(httpcore.AsyncNetworkBackend):
    """Records connect_tcp / connect_unix_socket / sleep without touching real sockets."""

    def __init__(self) -> None:
        self.tcp_calls: list[tuple[str, int, float | None, str | None, Any]] = []
        self.unix_calls: list[str] = []
        self.sleep_calls: list[float] = []

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        self.tcp_calls.append((host, port, timeout, local_address, socket_options))
        return _FakeStream()

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        self.unix_calls.append(path)
        return _FakeStream()

    async def sleep(self, seconds: float) -> None:
        self.sleep_calls.append(seconds)


class _ChunkedByteStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for chunk in self._chunks:
            yield chunk

    async def aclose(self) -> None:
        self.closed = True


class _BlockingByteStream(httpx.AsyncByteStream):
    def __init__(self, started: asyncio.Event) -> None:
        self._started = started
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        self._started.set()
        yield b"\n"
        await asyncio.sleep(60)

    async def aclose(self) -> None:
        self.closed = True


def _make_resolver(
    core_api: _FakeCoreV1Api,
    *,
    monkeypatch: pytest.MonkeyPatch,
    pod_namespace: str | None = None,
    default_secret_name: str | None = None,
) -> Any:
    from src.observers.argocd_secrets import K8sArgoCDSecretResolver

    if pod_namespace is None:
        monkeypatch.delenv("POD_NAMESPACE", raising=False)
    else:
        monkeypatch.setenv("POD_NAMESPACE", pod_namespace)
    if default_secret_name is None:
        monkeypatch.delenv("ARGOCD_DEFAULT_SECRET_NAME", raising=False)
    else:
        monkeypatch.setenv("ARGOCD_DEFAULT_SECRET_NAME", default_secret_name)
    resolver = K8sArgoCDSecretResolver()
    resolver._core_api = core_api
    return resolver


def _make_client(
    config: ArgoCDInstanceConfig,
    creds_fn: Callable[[], Awaitable[ArgoCDCredentials]],
    handler: Callable[[httpx.Request], Any],
) -> Any:
    from src.observers.argocd_client import ArgoCDRestClient

    transport = httpx.MockTransport(handler)
    return ArgoCDRestClient(config, creds_fn, transport=transport)


def _static_creds_fn(creds: ArgoCDCredentials) -> Callable[[], Awaitable[ArgoCDCredentials]]:
    async def _resolve() -> ArgoCDCredentials:
        return creds

    return _resolve


# ===========================================================================
# Part A: K8sArgoCDSecretResolver (G1, F-1, F-5)
# ===========================================================================


class TestK8sArgoCDSecretResolver:
    async def test_reads_labeled_secret_with_timeout_and_defaults_username_and_namespace(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Given a labeled Secret in default POD_NAMESPACE without username, When resolved, Then it uses read_namespaced_secret with _request_timeout=(5, 10) and defaults username='admin'."""
        caplog.set_level(logging.DEBUG)
        secret = _make_k8s_secret(
            {"auth-token": _b64(_SECRET_PASSWORD), "server": _b64("argocd.example.com:443")},
            labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
        )
        core = _FakeCoreV1Api({"argocd-p02-creds": secret})
        resolver = _make_resolver(core, monkeypatch=monkeypatch)

        creds = await resolver.resolve("argocd-p02-creds", slug="p02")

        assert core.list_calls == 0
        assert core.read_calls == [("argocd-p02-creds", "darwin", (5, 10))]
        assert creds.auth_token == _SECRET_PASSWORD
        assert creds.username == "admin"
        assert creds.server_url == "https://argocd.example.com:443"
        _assert_no_secret_in_logs(caplog, _SECRET_PASSWORD)

    async def test_honors_pod_namespace_and_optional_username_and_token_type(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given POD_NAMESPACE and optional username/token-type keys, When resolved, Then those fields decode accurately."""
        jwt = _make_jwt("ci-ro", "tok123")
        secret = _make_k8s_secret(
            {
                "auth-token": _b64(jwt),
                "username": _b64("readonly-svc"),
                "token-type": _b64("bearer"),
                "server": _b64("https://argocd-ro.example.com"),
            },
            labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
        )
        core = _FakeCoreV1Api({"ro-secret": secret})
        resolver = _make_resolver(core, monkeypatch=monkeypatch, pod_namespace="custom-ns")

        creds = await resolver.resolve("ro-secret", slug="ro-cluster")

        assert core.read_calls == [("ro-secret", "custom-ns", (5, 10))]
        assert creds.auth_token == jwt
        assert creds.username == "readonly-svc"
        assert creds.token_type == "bearer"
        assert creds.server_url == "https://argocd-ro.example.com"

    async def test_exempts_default_secret_strictly_for_primary_slug(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given unlabeled ARGOCD_DEFAULT_SECRET_NAME, When resolved for openshift-gitops it succeeds, When resolved for any non-primary slug it fails closed (F-1)."""
        from src.observers.argocd_secrets import ArgoCDSecretError, ArgoCDSecretErrorReason

        unlabeled = _make_k8s_secret(
            {"auth-token": _b64(_SECRET_PASSWORD), "server": _b64("https://argocd.example.com")},
            labels=None,
        )
        core = _FakeCoreV1Api({_LEGACY_SECRET_NAME: unlabeled})
        resolver = _make_resolver(
            core, monkeypatch=monkeypatch, default_secret_name=_LEGACY_SECRET_NAME
        )

        primary_creds = await resolver.resolve(_LEGACY_SECRET_NAME, slug=_PRIMARY_SLUG)
        assert primary_creds.auth_token == _SECRET_PASSWORD

        for bad_slug in ("cnv-eng-gitops", "p02", ""):
            with pytest.raises(ArgoCDSecretError) as exc_info:
                await resolver.resolve(_LEGACY_SECRET_NAME, slug=bad_slug)
            assert isinstance(exc_info.value.reason, ArgoCDSecretErrorReason)
            assert _LEGACY_SECRET_NAME not in str(exc_info.value)
            assert _SECRET_PASSWORD not in str(exc_info.value)

    async def test_missing_secret_missing_label_and_missing_key_share_uniform_redacted_error(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Given missing Secret (404), unlabeled Secret, wrong label, or missing auth-token, When resolved, Then errors are uniform and redact secret names and values (F-5)."""
        from src.observers.argocd_secrets import ArgoCDSecretError, ArgoCDSecretErrorReason

        caplog.set_level(logging.DEBUG)
        secrets = {
            "unlabeled-sec": _make_k8s_secret(
                {"auth-token": _b64(_SECRET_PASSWORD), "server": _b64("https://argocd.example.com")},
                labels={},
            ),
            "wrong-label-sec": _make_k8s_secret(
                {"auth-token": _b64(_SECRET_PASSWORD), "server": _b64("https://argocd.example.com")},
                labels={_SECRET_LABEL_KEY: "jenkins"},
            ),
            "no-token-sec": _make_k8s_secret(
                {"server": _b64("https://argocd.example.com")},
                labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
            ),
            "no-server-sec": _make_k8s_secret(
                {"auth-token": _b64(_SECRET_PASSWORD)},
                labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
            ),
            "null-data-sec": _make_k8s_secret(
                None,
                labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
            ),
        }
        core = _FakeCoreV1Api(secrets)
        resolver = _make_resolver(core, monkeypatch=monkeypatch)

        messages: set[str] = set()
        for name in (
            "missing-sec",
            "unlabeled-sec",
            "wrong-label-sec",
            "no-token-sec",
            "no-server-sec",
            "null-data-sec",
        ):
            with pytest.raises(ArgoCDSecretError) as exc_info:
                await resolver.resolve(name, slug="p02")
            err = exc_info.value
            assert isinstance(err.reason, ArgoCDSecretErrorReason)
            assert isinstance(err.reason, Enum)
            assert name not in str(err)
            assert _SECRET_PASSWORD not in str(err)
            messages.add(str(err))

        # Must NOT leak existence oracle distinguishing missing Secret vs missing label vs missing key
        assert len(messages) == 1
        _assert_no_secret_in_logs(caplog, _SECRET_PASSWORD)

    @pytest.mark.parametrize(
        "bad_name",
        ["", "INVALID_CAPS", "../other", "has space", "a" * 254, "-leading-dash"],
    )
    async def test_rejects_invalid_rfc1123_secret_name_without_calling_k8s(
        self, bad_name: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given a non-RFC-1123 secret name, When resolved, Then it raises ArgoCDSecretError before hitting CoreV1Api."""
        from src.observers.argocd_secrets import ArgoCDSecretError

        core = _FakeCoreV1Api({})
        resolver = _make_resolver(core, monkeypatch=monkeypatch)

        with pytest.raises(ArgoCDSecretError) as exc_info:
            await resolver.resolve(bad_name, slug="p02")

        assert core.read_calls == []
        if bad_name:
            assert bad_name not in str(exc_info.value)

    @pytest.mark.parametrize(
        "data",
        [
            {"auth-token": "!!!not-valid-base64!!!"},
            {"auth-token": _b64("tok\r\ninjected")},
            {"auth-token": _b64("tok\x00null")},
            {"auth-token": _b64("valid-tok"), "username": _b64("admin\nfake")},
            {"auth-token": _b64("valid-tok"), "username": _b64("admin\x7f")},
            {"auth-token": _b64("")},
            {"auth-token": _b64("valid-tok"), "token-type": _b64("oauth"), "server": _b64("https://argocd.example.com")},
            {"auth-token": _b64("valid-tok"), "server": _b64("http://169.254.169.254")},
            {"auth-token": _b64("valid-tok"), "server": _b64("")},
            {"auth-token": _b64("valid-tok"), "server": _b64("   ")},
            {"auth-token": _b64("valid-tok"), "server": _b64("https://argocd.example.com\r\nX: 1")},
        ],
    )
    async def test_rejects_corrupt_base64_control_chars_invalid_type_and_ssrf_server(
        self,
        data: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Given invalid base64, CR/LF/control chars, empty token, invalid token-type, or blocked server URL, When resolved, Then it fails redacted (F-5)."""
        from src.observers.argocd_secrets import ArgoCDSecretError

        caplog.set_level(logging.DEBUG)
        secret = _make_k8s_secret(data, labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL})
        core = _FakeCoreV1Api({"bad-payload": secret})
        resolver = _make_resolver(core, monkeypatch=monkeypatch)

        with pytest.raises(ArgoCDSecretError) as exc_info:
            await resolver.resolve("bad-payload", slug="p02")

        assert "bad-payload" not in str(exc_info.value)
        assert "injected" not in str(exc_info.value)
        assert "valid-tok" not in str(exc_info.value)
        _assert_no_secret_in_logs(caplog, "injected", "valid-tok", "169.254.169.254")

    async def test_missing_server_unavailable_and_empty_server_invalid_payload(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Fail-closed Secret server binding: missing -> SECRET_UNAVAILABLE; empty/whitespace -> INVALID_SECRET_PAYLOAD."""
        from src.observers.argocd_secrets import ArgoCDSecretError, ArgoCDSecretErrorReason

        secrets = {
            "missing-server": _make_k8s_secret(
                {"auth-token": _b64(_SECRET_PASSWORD)},
                labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
            ),
            "empty-server": _make_k8s_secret(
                {"auth-token": _b64(_SECRET_PASSWORD), "server": _b64("")},
                labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
            ),
            "ws-server": _make_k8s_secret(
                {"auth-token": _b64(_SECRET_PASSWORD), "server": _b64("   ")},
                labels={_SECRET_LABEL_KEY: _SECRET_LABEL_VAL},
            ),
        }
        core = _FakeCoreV1Api(secrets)
        resolver = _make_resolver(core, monkeypatch=monkeypatch)

        with pytest.raises(ArgoCDSecretError) as missing_exc:
            await resolver.resolve("missing-server", slug="p02")
        assert missing_exc.value.reason == ArgoCDSecretErrorReason.SECRET_UNAVAILABLE

        for name in ("empty-server", "ws-server"):
            with pytest.raises(ArgoCDSecretError) as empty_exc:
                await resolver.resolve(name, slug="p02")
            assert empty_exc.value.reason == ArgoCDSecretErrorReason.INVALID_SECRET_PAYLOAD


# ===========================================================================
# Part B: ArgoCDRestClient — All 9 Probe Scenarios + test_connection()
# ===========================================================================


class TestArgoCDRestClientProbeScenarios:
    # Probe 1: bare host:port normalization + password /api/v1/session + 401 JWT clear & re-login
    async def test_probe1_password_session_login_and_401_jwt_clear_and_relogin(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Probe 1: Normalizes bare host:port, logs in via POST /api/v1/session, clears JWT on 401, re-reads Secret, re-logins once, and succeeds (F-8)."""
        from src.observers.argocd_client import normalize_server_url

        caplog.set_level(logging.DEBUG)
        assert normalize_server_url("argocd.example:443") == "https://argocd.example:443"

        config = _make_config(server_url="argocd.example:443")
        resolve_count = 0
        session_calls = 0
        list_auth_headers: list[str] = []

        async def _creds_fn() -> ArgoCDCredentials:
            nonlocal resolve_count
            resolve_count += 1
            pw = _SECRET_PASSWORD if resolve_count == 1 else f"{_SECRET_PASSWORD}-rotated"
            return ArgoCDCredentials(
                server_url="argocd.example:443",
                auth_token=pw,
                username="admin",
                token_type="password",
            )

        async def _handler(req: httpx.Request) -> httpx.Response:
            nonlocal session_calls
            if req.url.path == "/api/v1/session" and req.method == "POST":
                session_calls += 1
                body = json.loads(req.content.decode("utf-8"))
                assert body["username"] == "admin"
                token = _SESSION_JWT_1 if session_calls == 1 else _SESSION_JWT_2
                return httpx.Response(200, json={"token": token})
            if req.url.path == "/api/v1/applications" and req.method == "GET":
                auth = req.headers.get("Authorization", "")
                list_auth_headers.append(auth)
                if auth == f"Bearer {_SESSION_JWT_1}":
                    return httpx.Response(401, json={"message": "token expired"})
                assert auth == f"Bearer {_SESSION_JWT_2}"
                return httpx.Response(
                    200,
                    json={"metadata": {"resourceVersion": "101"}, "items": [{"metadata": {"name": "app-a"}}]},
                )
            return httpx.Response(404)

        client = _make_client(config, _creds_fn, _handler)
        try:
            items, rv = await client.list_applications()
        finally:
            await client.aclose()

        assert rv == "101"
        assert len(items) == 1 and items[0]["metadata"]["name"] == "app-a"
        assert session_calls == 2
        assert resolve_count == 2
        assert list_auth_headers == [f"Bearer {_SESSION_JWT_1}", f"Bearer {_SESSION_JWT_2}"]
        _assert_no_secret_in_logs(caplog, _SECRET_PASSWORD, _SESSION_JWT_1, _SESSION_JWT_2)

    async def test_probe1b_persistent_401_bounds_retry_and_raises_auth_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Probe 1b: Persistent 401 clears cached JWT, retries exactly once, then raises ArgoCDAuthError without leaking secrets."""
        from src.observers.argocd_client import ArgoCDAuthError, ArgoCDErrorReason

        caplog.set_level(logging.DEBUG)
        session_calls = 0
        app_calls = 0

        async def _handler(req: httpx.Request) -> httpx.Response:
            nonlocal session_calls, app_calls
            if req.url.path == "/api/v1/session":
                session_calls += 1
                return httpx.Response(200, json={"token": _SESSION_JWT_1})
            app_calls += 1
            return httpx.Response(401, json={"message": "unauthorized"})

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_SECRET_PASSWORD,
            username="admin",
            token_type="password",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            with pytest.raises(ArgoCDAuthError) as exc_info:
                await client.list_applications()
        finally:
            await client.aclose()

        assert isinstance(exc_info.value.reason, ArgoCDErrorReason)
        assert app_calls == 2
        assert session_calls == 2
        assert _SECRET_PASSWORD not in str(exc_info.value)
        assert _SESSION_JWT_1 not in str(exc_info.value)
        _assert_no_secret_in_logs(caplog, _SECRET_PASSWORD, _SESSION_JWT_1)

    # Probe 2: Static JWT Bearer direct header without /api/v1/session
    async def test_probe2_static_jwt_bearer_skips_session_endpoint(self) -> None:
        """Probe 2: 3-segment base64url JWT (auto or explicit bearer) sends Authorization: Bearer directly without calling /api/v1/session."""
        from src.observers.argocd_client import is_jwt_token

        jwt = _make_jwt("darwin-ro", "static-jwt-marker")
        assert is_jwt_token(jwt) is True
        assert is_jwt_token(_SECRET_PASSWORD) is False
        assert is_jwt_token("a.b") is False

        seen_paths: list[str] = []
        seen_auth: list[str] = []

        async def _handler(req: httpx.Request) -> httpx.Response:
            seen_paths.append(req.url.path)
            seen_auth.append(req.headers.get("Authorization", ""))
            return httpx.Response(200, json={"metadata": {"resourceVersion": "7"}, "items": []})

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=jwt,
            token_type="auto",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            items, rv = await client.list_applications()
        finally:
            await client.aclose()

        assert (items, rv) == ([], "7")
        assert "/api/v1/session" not in seen_paths
        assert seen_auth == [f"Bearer {jwt}"]

    # Probe 3: Chunked NDJSON + SSE data: framing + blank keepalives + split multi-chunk JSON lines
    async def test_probe3_stream_parses_chunked_ndjson_sse_keepalives_and_split_chunks(self) -> None:
        """Probe 3: stream_applications() yields ADDED/MODIFIED/DELETED events in order across NDJSON, SSE data:, keepalives, and split chunks."""
        ev1 = json.dumps({"result": {"type": "ADDED", "application": {"metadata": {"name": "a1"}}}})
        ev2 = json.dumps({"result": {"type": "MODIFIED", "application": {"metadata": {"name": "a2"}}}})
        ev3 = json.dumps({"result": {"type": "DELETED", "application": {"metadata": {"name": "a3"}}}})

        split_idx = len(ev2) // 2
        chunks = [
            f"{ev1}\n\n".encode("utf-8"),
            b"   \n",
            f"data: {ev2[:split_idx]}".encode("utf-8"),
            f"{ev2[split_idx:]}\r\n\r\n".encode("utf-8"),
            f"data:{ev3}\n".encode("utf-8"),
        ]
        stream = _ChunkedByteStream(chunks)

        async def _handler(req: httpx.Request) -> httpx.Response:
            assert req.url.path == "/api/v1/stream/applications"
            assert req.url.params.get("resourceVersion") == "42"
            assert "fields" not in req.url.params
            return httpx.Response(200, stream=stream)

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        events: list[dict[str, Any]] = []
        try:
            async for ev in client.stream_applications("42"):
                events.append(ev)
        finally:
            await client.aclose()

        assert [(e["type"], e["application"]["metadata"]["name"]) for e in events] == [
            ("ADDED", "a1"),
            ("MODIFIED", "a2"),
            ("DELETED", "a3"),
        ]
        assert stream.closed is True

    # Probe 4: HTTP 410 and in-stream "too old resource version"
    @pytest.mark.parametrize("mode", ["http_410", "in_stream_410"])
    async def test_probe4_rv_expiry_raises_typed_error(
        self, mode: str, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Probe 4: HTTP 410 and in-stream grpc error 410/'too old resource version' raise ArgoCDResourceVersionExpiredError."""
        from src.observers.argocd_client import ArgoCDResourceVersionExpiredError

        caplog.set_level(logging.DEBUG)
        jwt = _make_jwt("ro", "rv-exp-secret")

        async def _handler(req: httpx.Request) -> httpx.Response:
            if mode == "http_410":
                return httpx.Response(410, json={"message": "too old resource version"})
            payload = json.dumps(
                {"error": {"grpc_code": 2, "http_code": 410, "message": "too old resource version"}}
            )
            return httpx.Response(200, stream=_ChunkedByteStream([f"{payload}\n".encode("utf-8")]))

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=jwt,
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            with pytest.raises(ArgoCDResourceVersionExpiredError):
                async for _ in client.stream_applications("1"):
                    pass
        finally:
            await client.aclose()

        _assert_no_secret_in_logs(caplog, jwt)

    # Probe 5: items: null full list response
    async def test_probe5_list_applications_coalesces_null_items(self) -> None:
        """Probe 5: {"metadata": {"resourceVersion": "42"}, "items": null} coalesces cleanly to ([], "42")."""

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"metadata": {"resourceVersion": "42"}, "items": None})

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            items, rv = await client.list_applications()
        finally:
            await client.aclose()

        assert items == []
        assert rv == "42"

    # Probe 6: Zero RuntimeWarning + zero secret leakage + clean aclose() on task cancellation
    async def test_probe6_cancellation_cleans_up_stream_without_warnings_or_secret_leaks(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Probe 6: Cancelling stream_applications() and calling aclose() closes the response cleanly with zero RuntimeWarnings or secret leakage."""
        caplog.set_level(logging.DEBUG)
        jwt = _make_jwt("ro", "cancel-secret-marker")
        started = asyncio.Event()
        blocking_stream = _BlockingByteStream(started)

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, stream=blocking_stream)

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=jwt,
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)

        async def _consume() -> None:
            async for _ in client.stream_applications("9"):
                pass

        task = asyncio.create_task(_consume())
        await asyncio.wait_for(started.wait(), timeout=2.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await client.aclose()

        assert blocking_stream.closed is True
        _assert_no_secret_in_logs(caplog, jwt)

    # Probe 7a: HTTP 302 redirect rejected (follow_redirects=False)
    async def test_probe7a_http_302_redirect_to_metadata_is_not_followed(self) -> None:
        """Probe 7a: HTTP 302 redirect to http://169.254.169.254/ is rejected and never followed (F-2)."""
        from src.observers.argocd_client import ArgoCDClientError

        requested_hosts: list[str] = []

        async def _handler(req: httpx.Request) -> httpx.Response:
            requested_hosts.append(req.url.host)
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            with pytest.raises(ArgoCDClientError):
                await client.list_applications()
        finally:
            await client.aclose()

        assert requested_hosts == ["argocd.example.com"]

    # Probe 7b: Ambient HTTPS_PROXY ignored (trust_env=False on client & transport)
    async def test_probe7b_ignores_ambient_https_proxy_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Probe 7b: Ambient HTTPS_PROXY=http://127.0.0.1:9 is ignored via trust_env=False on both AsyncClient and transport (D-3)."""
        from src.observers.argocd_client import ArgoCDRestClient

        monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )

        async_client_kwargs: dict[str, Any] = {}
        real_async_client = httpx.AsyncClient

        def _spy_async_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
            async_client_kwargs.update(kwargs)
            return real_async_client(*args, **kwargs)

        with patch("src.observers.argocd_client.httpx.AsyncClient", side_effect=_spy_async_client):
            client = ArgoCDRestClient(_make_config(), _static_creds_fn(creds))

        try:
            assert async_client_kwargs.get("trust_env") is False
            assert async_client_kwargs.get("follow_redirects") is False
            assert "verify" not in async_client_kwargs
            raw_client = client._client
            assert raw_client._trust_env is False
            assert raw_client._mounts == {}
            assert isinstance(raw_client._transport._pool, httpcore.AsyncConnectionPool)
        finally:
            await client.aclose()

    # Probe 7c: Direct unit tests on PinnedDnsNetworkBackend.connect_tcp / connect_unix_socket / sleep
    @pytest.mark.parametrize(
        "blocked_ips",
        [
            ["169.254.169.254"],
            ["127.0.0.1"],
            ["0.1.2.3"],
            ["::1"],
            ["::ffff:169.254.169.254"],
            ["fd00:ec2::254"],
            [_PUBLIC_IP, "169.254.169.254"],  # dual DNS rebinding record -> fail closed
            [],  # empty DNS answer -> fail closed
        ],
    )
    async def test_probe7c_pinned_dns_backend_blocks_ssrf_and_rebinding_records(
        self, blocked_ips: list[str]
    ) -> None:
        """Probe 7c: PinnedDnsNetworkBackend.connect_tcp fails closed if ANY resolved IP is blocked or empty (C-2, R2-L2)."""
        from src.observers.argocd_client import ArgoCDClientError, PinnedDnsNetworkBackend

        inner = _FakeInnerNetworkBackend()

        async def _resolver(host: str, port: int) -> list[tuple[Any, ...]]:
            return _make_getaddrinfo_tuples(blocked_ips, port)

        backend = PinnedDnsNetworkBackend(inner=inner, dns_resolver=_resolver)
        with pytest.raises(ArgoCDClientError):
            await backend.connect_tcp("argocd.example.com", 443, timeout=5.0)

        assert inner.tcp_calls == []

    async def test_probe7d_pinned_dns_backend_forwards_valid_ip_rejects_unix_and_delegates_sleep(
        self,
    ) -> None:
        """Probe 7d: Valid IP forwards pinned IP to inner.connect_tcp; connect_unix_socket fails closed; sleep delegates (D-3)."""
        from src.observers.argocd_client import ArgoCDClientError, PinnedDnsNetworkBackend

        inner = _FakeInnerNetworkBackend()

        async def _resolver(host: str, port: int) -> list[tuple[Any, ...]]:
            assert host == "argocd.example.com"
            assert port == 443
            return _make_getaddrinfo_tuples([_PUBLIC_IP], port)

        backend = PinnedDnsNetworkBackend(inner=inner, dns_resolver=_resolver)
        stream = await backend.connect_tcp("argocd.example.com", 443, timeout=7.5)
        assert isinstance(stream, _FakeStream)
        assert len(inner.tcp_calls) == 1
        assert inner.tcp_calls[0][0] == _PUBLIC_IP
        assert inner.tcp_calls[0][1] == 443
        assert inner.tcp_calls[0][2] == 7.5

        with pytest.raises(ArgoCDClientError):
            await backend.connect_unix_socket("/var/run/docker.sock")
        assert inner.unix_calls == []

        await backend.sleep(0.25)
        assert inner.sleep_calls == [0.25]

    # Probe 7e: Secret server canonical (scheme, host, port) pinning & scheme downgrade rejection
    @pytest.mark.parametrize(
        "cfg_url,sec_url",
        [
            ("https://argocd.example.com", "https://evil.example.com"),
            ("https://argocd.example.com:443", "https://argocd.example.com:8443"),
            ("https://argocd-server.argocd.svc.cluster.local", "http://argocd-server.argocd.svc.cluster.local"),
        ],
    )
    async def test_probe7e_secret_server_pinning_rejects_mismatch_and_downgrade(
        self, cfg_url: str, sec_url: str
    ) -> None:
        """Probe 7e: Secret server mismatch or https->http downgrade on *.svc fails with uniform redacted error (F-1, R2-L1)."""
        from src.observers.argocd_client import ArgoCDClientError, ArgoCDErrorReason

        async def _handler(req: httpx.Request) -> httpx.Response:
            raise AssertionError("HTTP request must not execute on Secret server pin mismatch")

        creds = ArgoCDCredentials(server_url=sec_url, auth_token=_make_jwt(), token_type="bearer")
        client = _make_client(_make_config(server_url=cfg_url), _static_creds_fn(creds), _handler)
        try:
            with pytest.raises(ArgoCDClientError) as exc_info:
                await client.list_applications()
            assert isinstance(exc_info.value.reason, ArgoCDErrorReason)
            assert "evil.example.com" not in str(exc_info.value)
        finally:
            await client.aclose()

    @pytest.mark.parametrize("sec_url", ["", "   "])
    async def test_client_rejects_empty_secret_server_fail_closed(self, sec_url: str) -> None:
        """Fail-closed: empty/whitespace Secret server_url raises SERVER_URL_MISMATCH even when config_url is set."""
        from src.observers.argocd_client import ArgoCDClientError, ArgoCDErrorReason

        async def _handler(req: httpx.Request) -> httpx.Response:
            raise AssertionError("HTTP request must not execute when Secret server_url is empty")

        creds = ArgoCDCredentials(server_url=sec_url, auth_token=_make_jwt(), token_type="bearer")
        client = _make_client(
            _make_config(server_url="https://argocd.example.com"),
            _static_creds_fn(creds),
            _handler,
        )
        try:
            with pytest.raises(ArgoCDClientError) as exc_info:
                await client.list_applications()
            assert exc_info.value.reason == ArgoCDErrorReason.SERVER_URL_MISMATCH
        finally:
            await client.aclose()

    async def test_probe7f_secret_server_canonical_default_port_matches(self) -> None:
        """Probe 7f: https://host:443 and https://host match canonically after default-port normalization (R2-L1)."""

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"metadata": {"resourceVersion": "3"}, "items": []})

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com:443",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(
            _make_config(server_url="https://argocd.example.com"),
            _static_creds_fn(creds),
            _handler,
        )
        try:
            items, rv = await client.list_applications()
        finally:
            await client.aclose()

        assert (items, rv) == ([], "3")

    # Probe 8: gRPC-gateway envelope + 15-field fields= mask + SSL_CERT_FILE
    async def test_c6_4_pinned_dns_backend_succeeds_with_bare_ip_and_blocks_blocked_ip(self) -> None:
        """C6-4: PinnedDnsNetworkBackend.connect_tcp succeeds with bare IP literal, and blocked literal IP raises SSRF_BLOCKED."""
        from src.observers.argocd_client import ArgoCDClientError, ArgoCDErrorReason, PinnedDnsNetworkBackend
        inner = _FakeInnerNetworkBackend()
        async def _resolver(host: str, port: int) -> list[tuple[Any, ...]]:
            return _make_getaddrinfo_tuples([host], port)
            
        backend = PinnedDnsNetworkBackend(inner=inner, dns_resolver=_resolver)
        stream = await backend.connect_tcp(_PUBLIC_IP, 443, timeout=5.0)
        assert isinstance(stream, _FakeStream)
        assert inner.tcp_calls[0][0] == _PUBLIC_IP
        
        with pytest.raises(ArgoCDClientError) as exc_info:
            await backend.connect_tcp("169.254.169.254", 443, timeout=5.0)
        assert exc_info.value.reason == ArgoCDErrorReason.SSRF_BLOCKED

    async def test_r4_1_in_stream_http_code_401_clears_jwt_and_retries_once(self, caplog: pytest.LogCaptureFixture) -> None:
        """R4-1 / R2-1: In-stream {"error": {"http_code": 401}} clears _cached_jwt and retries once cleanly on attempt == 0."""
        caplog.set_level(logging.DEBUG)
        session_calls = 0
        stream_calls = 0

        async def _handler(req: httpx.Request) -> httpx.Response:
            nonlocal session_calls, stream_calls
            if req.url.path == "/api/v1/session":
                session_calls += 1
                return httpx.Response(200, json={"token": f"token-{session_calls}"})
            if req.url.path == "/api/v1/stream/applications":
                stream_calls += 1
                if stream_calls == 1:
                    payload = json.dumps({"error": {"http_code": 401, "message": "unauthorized"}})
                    return httpx.Response(200, stream=_ChunkedByteStream([f"{payload}\n".encode("utf-8")]))
                return httpx.Response(200, stream=_ChunkedByteStream([b"\n"]))
            return httpx.Response(404)

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token="password",
            username="admin",
            token_type="password",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            async for _ in client.stream_applications("1"):
                pass
        finally:
            await client.aclose()

        assert session_calls == 2
        assert stream_calls == 2

    async def test_r2_4_subpath_mismatch_rejected_but_trailing_slash_accepted(self) -> None:
        """R2-4: _resolve_and_pin_url / client rejects subpath mismatch while matching trailing slash."""
        from src.observers.argocd_client import ArgoCDClientError

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"metadata": {"resourceVersion": "3"}, "items": []})

        # Trailing slash mismatch is allowed
        creds1 = ArgoCDCredentials(server_url="https://argocd.example.com", auth_token="tok", token_type="bearer")
        client1 = _make_client(_make_config(server_url="https://argocd.example.com/"), _static_creds_fn(creds1), _handler)
        try:
            await client1.list_applications()
        finally:
            await client1.aclose()
            
        # Subpath mismatch is blocked
        creds2 = ArgoCDCredentials(server_url="https://argocd.example.com/argocd", auth_token="tok", token_type="bearer")
        client2 = _make_client(_make_config(server_url="https://argocd.example.com"), _static_creds_fn(creds2), _handler)
        try:
            with pytest.raises(ArgoCDClientError):
                await client2.list_applications()
        finally:
            await client2.aclose()

    # Probe 8: gRPC-gateway envelope + 15-field fields= mask + SSL_CERT_FILE
    async def test_probe8_15_field_mask_and_grpc_gateway_envelope_and_ssl_context(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Probe 8: list_applications omits fields= by default, forwards explicit fields= when opted in, parses gRPC envelope, and creates SSL context with trust_env=True (G8, D-3)."""
        from src.observers.argocd_client import ArgoCDRestClient, LIST_APPLICATIONS_FIELDS

        fields_set = (
            set(LIST_APPLICATIONS_FIELDS.split(","))
            if isinstance(LIST_APPLICATIONS_FIELDS, str)
            else set(LIST_APPLICATIONS_FIELDS)
        )
        assert fields_set == _EXPECTED_15_FIELDS

        captured_params: list[httpx.QueryParams] = []

        async def _handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/v1/applications":
                captured_params.append(req.url.params)
                return httpx.Response(
                    200,
                    json={"metadata": {"resourceVersion": "11"}, "items": [{"metadata": {"name": "web"}}]},
                )
            envelope = json.dumps(
                {"result": {"type": "MODIFIED", "application": {"metadata": {"name": "web", "namespace": "prod"}}}}
            )
            return httpx.Response(200, stream=_ChunkedByteStream([f"{envelope}\n".encode("utf-8")]))

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            # Default: no fields= query parameter (avoids ArgoCD RemoveMapFields silent drops)
            items, rv = await client.list_applications()
            assert (len(items), rv) == (1, "11")
            assert "fields" not in captured_params[0]

            # Explicit opt-in: forwards fields= query parameter unchanged
            items_proj, rv_proj = await client.list_applications(fields=LIST_APPLICATIONS_FIELDS)
            assert (len(items_proj), rv_proj) == (1, "11")
            explicit_fields = captured_params[1].get("fields", "")
            assert set(explicit_fields.split(",")) == _EXPECTED_15_FIELDS
            assert "items.spec.destination.namespace" in explicit_fields

            # test_connection() still sends fields="items.metadata.name"
            conn = await client.test_connection()
            assert conn["ok"] is True
            assert captured_params[2].get("fields") == "items.metadata.name"

            events = [e async for e in client.stream_applications("11")]
            assert events == [{"type": "MODIFIED", "application": {"metadata": {"name": "web", "namespace": "prod"}}}]
        finally:
            await client.aclose()

        # Verify ssl_context uses httpx.create_ssl_context(verify=not insecure_tls, trust_env=True)
        monkeypatch.setenv("SSL_CERT_FILE", "/etc/pki/tls/certs/ca-bundle.crt")
        real_create_ssl = httpx.create_ssl_context
        ssl_calls: list[dict[str, Any]] = []

        def _spy_ssl_ctx(*args: Any, **kwargs: Any) -> ssl.SSLContext:
            ssl_calls.append({"args": args, "kwargs": kwargs})
            return real_create_ssl(verify=False)

        with patch("src.observers.argocd_client.httpx.create_ssl_context", side_effect=_spy_ssl_ctx):
            c_strict = ArgoCDRestClient(_make_config(insecure_tls=False), _static_creds_fn(creds))
            c_insecure = ArgoCDRestClient(_make_config(insecure_tls=True), _static_creds_fn(creds))
        try:
            assert ssl_calls[0]["kwargs"].get("verify") is True
            assert ssl_calls[0]["kwargs"].get("trust_env") is True
            assert ssl_calls[1]["kwargs"].get("verify") is False
            assert ssl_calls[1]["kwargs"].get("trust_env") is True
        finally:
            await c_strict.aclose()
            await c_insecure.aclose()

    # Probe 9: Oversized stream line > 4 MiB rejected cleanly without OOM (F-3)
    async def test_probe9_oversized_stream_line_rejected_without_oom(self) -> None:
        """Probe 9: Stream line exceeding 4 MiB raises ArgoCDStreamLimitError cleanly (F-3)."""
        from src.observers.argocd_client import ArgoCDClientError, ArgoCDStreamLimitError

        oversized = b"x" * (4 * 1024 * 1024 + 1024) + b"\n"

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, stream=_ChunkedByteStream([oversized]))

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            with pytest.raises(ArgoCDStreamLimitError) as exc_info:
                async for _ in client.stream_applications("5"):
                    pass
            assert isinstance(exc_info.value, ArgoCDClientError)
        finally:
            await client.aclose()


# ===========================================================================
# Part C: test_connection() Contract
# ===========================================================================


class TestArgoCDRestClientTestConnection:
    async def test_connection_succeeds_even_when_version_endpoint_fails(self) -> None:
        """Given authenticated /api/v1/applications succeeds and /api/version fails, When test_connection() runs, Then ok=True with app_count and server_version=None."""
        seen_paths: list[str] = []

        async def _handler(req: httpx.Request) -> httpx.Response:
            seen_paths.append(req.url.path)
            if req.url.path == "/api/v1/applications":
                assert req.url.params.get("fields") == "items.metadata.name"
                return httpx.Response(
                    200,
                    json={"items": [{"metadata": {"name": "a"}}, {"metadata": {"name": "b"}}]},
                )
            if req.url.path == "/api/version":
                return httpx.Response(500, json={"error": "version disabled"})
            return httpx.Response(404)

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            result = await client.test_connection()
        finally:
            await client.aclose()

        assert result["ok"] is True
        assert isinstance(result["latency_ms"], (int, float))
        assert result["app_count"] == 2
        assert result["server_version"] is None
        assert result["auth_mode"] == "bearer"
        assert result["error"] is None
        assert "/api/v1/applications" in seen_paths

    async def test_connection_coalesces_null_items_and_reports_version(self) -> None:
        """Given items: null and valid /api/version, When test_connection() runs, Then ok=True, app_count=0, server_version populated."""

        async def _handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/v1/applications":
                return httpx.Response(200, json={"items": None})
            if req.url.path == "/api/version":
                return httpx.Response(200, json={"Version": "v2.12.3"})
            return httpx.Response(404)

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            result = await client.test_connection()
        finally:
            await client.aclose()

        assert result["ok"] is True
        assert result["app_count"] == 0
        assert result["server_version"] == "v2.12.3"
        assert result["auth_mode"] == "bearer"
        assert result["error"] is None

    async def test_connection_reports_redacted_error_when_apps_auth_fails(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Given /api/v1/applications returns 401/403, When test_connection() runs, Then ok=False with closed redacted error reason and zero secret leakage."""
        from src.observers.argocd_client import ArgoCDErrorReason

        caplog.set_level(logging.DEBUG)
        jwt = _make_jwt("ro", "test-conn-secret")

        async def _handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/version":
                return httpx.Response(200, json={"Version": "v2.12.3"})
            return httpx.Response(403, json={"message": f"denied for {jwt}"})

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=jwt,
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            result = await client.test_connection()
        finally:
            await client.aclose()

        assert result["ok"] is False
        assert result["error"] in {r.value for r in ArgoCDErrorReason}
        assert jwt not in json.dumps(result)
        _assert_no_secret_in_logs(caplog, jwt)

    async def test_connection_enforces_15s_wait_for_deadline(self) -> None:
        """Given a hanging request, When test_connection() runs, Then it is wrapped in asyncio.wait_for(..., timeout=15.0)."""
        from src.observers.argocd_client import ArgoCDErrorReason

        wait_timeouts: list[Any] = []
        real_wait_for = asyncio.wait_for

        async def _spy_wait_for(aw: Any, timeout: float | None = None) -> Any:
            wait_timeouts.append(timeout)
            # Trigger timeout fast without sleeping 15s in unit test
            try:
                aw.close()
            except AttributeError:
                pass
            raise asyncio.TimeoutError

        async def _handler(req: httpx.Request) -> httpx.Response:
            await asyncio.sleep(30)
            return httpx.Response(200)

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            with patch("src.observers.argocd_client.asyncio.wait_for", side_effect=_spy_wait_for):
                result = await client.test_connection()
        finally:
            await client.aclose()

        assert 15.0 in wait_timeouts
        assert result["ok"] is False
        assert result["error"] in {r.value for r in ArgoCDErrorReason}
        # Confirm real_wait_for unused warning avoided
        assert callable(real_wait_for)


# ===========================================================================
# Part D: Round-3 ai-review regressions
# ===========================================================================


class TestRound3ClientRegressions:
    async def test_stream_applications_fires_on_stream_connected_after_200_before_chunks(
        self,
    ) -> None:
        """stream_applications invokes on_stream_connected immediately after HTTP 200 before reading chunks."""
        order: list[str] = []

        class _TrackingStream(httpx.AsyncByteStream):
            async def __aiter__(self) -> AsyncIterator[bytes]:
                order.append("chunk")
                yield (json.dumps({"result": {"type": "MODIFIED", "application": {"metadata": {"name": "a1"}}}}) + "\n").encode("utf-8")

            async def aclose(self) -> None:
                return None

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, stream=_TrackingStream())

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        client.on_stream_connected = lambda: order.append("connected")
        try:
            events = [ev async for ev in client.stream_applications("1")]
        finally:
            await client.aclose()

        assert len(events) == 1
        assert order == ["connected", "chunk"]

    @pytest.mark.parametrize(
        "first_exc",
        [httpcore.ConnectError("v6 unreachable"), httpcore.ConnectTimeout("v6 timeout")],
    )
    async def test_pinned_dns_backend_falls_back_on_httpcore_connect_errors(
        self, first_exc: Exception
    ) -> None:
        """Dual-stack fallback retries the next pinned IP on httpcore.ConnectError and ConnectTimeout."""
        from src.observers.argocd_client import PinnedDnsNetworkBackend

        attempts: list[str] = []

        class _FlakyInner(httpcore.AsyncNetworkBackend):
            async def connect_tcp(
                self,
                host: str,
                port: int,
                timeout: float | None = None,
                local_address: str | None = None,
                socket_options: Any = None,
            ) -> httpcore.AsyncNetworkStream:
                attempts.append(host)
                if len(attempts) == 1:
                    raise first_exc
                return _FakeStream()

            async def connect_unix_socket(self, path: str, timeout: float | None = None, socket_options: Any = None) -> httpcore.AsyncNetworkStream:
                raise AssertionError("unexpected unix socket call")

            async def sleep(self, seconds: float) -> None:
                return None

        async def _resolver(host: str, port: int) -> list[tuple[Any, ...]]:
            return _make_getaddrinfo_tuples(["2001:db8::1", _PUBLIC_IP], port)

        backend = PinnedDnsNetworkBackend(inner=_FlakyInner(), dns_resolver=_resolver)
        stream = await backend.connect_tcp("argocd.example.com", 443, timeout=5.0)
        assert isinstance(stream, _FakeStream)
        assert attempts == ["2001:db8::1", _PUBLIC_IP]

    def test_pinned_transport_defaults_insecure_tls_false(self) -> None:
        """_PinnedAsyncHTTPTransport defaults insecure_tls to False (TLS verification enabled)."""
        import inspect
        from src.observers.argocd_client import _PinnedAsyncHTTPTransport

        sig = inspect.signature(_PinnedAsyncHTTPTransport.__init__)
        assert sig.parameters["insecure_tls"].default is False

    async def test_stream_applications_idle_read_timeout_returns_cleanly(self) -> None:
        """Expected idle ReadTimeout mid-stream after HTTP 200 returns cleanly without raising TIMEOUT."""
        connected = False

        class _TimeoutMidStream(httpx.AsyncByteStream):
            async def __aiter__(self) -> AsyncIterator[bytes]:
                yield (
                    json.dumps(
                        {"result": {"type": "MODIFIED", "application": {"metadata": {"name": "a1"}}}}
                    )
                    + "\n"
                ).encode("utf-8")
                raise httpx.ReadTimeout("idle 300s read timeout")

            async def aclose(self) -> None:
                return None

        async def _handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(200, stream=_TimeoutMidStream())

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)

        def _on_connected() -> None:
            nonlocal connected
            connected = True

        client.on_stream_connected = _on_connected
        try:
            events = [ev async for ev in client.stream_applications("1")]
        finally:
            await client.aclose()

        assert connected is True
        assert len(events) == 1

    async def test_stream_applications_connect_timeout_before_200_raises_timeout(self) -> None:
        """TimeoutException before HTTP 200 still raises ArgoCDClientError(TIMEOUT)."""
        from src.observers.argocd_client import ArgoCDClientError, ArgoCDErrorReason

        async def _handler(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("header timeout")

        creds = ArgoCDCredentials(
            server_url="https://argocd.example.com",
            auth_token=_make_jwt(),
            token_type="bearer",
        )
        client = _make_client(_make_config(), _static_creds_fn(creds), _handler)
        try:
            with pytest.raises(ArgoCDClientError) as exc_info:
                async for _ in client.stream_applications("1"):
                    pass
            assert exc_info.value.reason == ArgoCDErrorReason.TIMEOUT
        finally:
            await client.aclose()

    async def test_in_stream_401_token_expired_raises_auth_error_not_410(self) -> None:
        """In-stream http_code 401 with 'token expired' raises ArgoCDAuthError(AUTH_FAILED), not 410."""
        from src.observers.argocd_client import (
            ArgoCDAuthError,
            ArgoCDErrorReason,
            _parse_stream_line,
        )

        raw = json.dumps({"error": {"http_code": 401, "message": "token expired"}}).encode("utf-8")
        with pytest.raises(ArgoCDAuthError) as exc_info:
            _parse_stream_line(raw)
        assert exc_info.value.reason == ArgoCDErrorReason.AUTH_FAILED
