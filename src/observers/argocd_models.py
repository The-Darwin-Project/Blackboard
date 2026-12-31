# BlackBoard/src/observers/argocd_models.py
# @ai-rules:
# 1. [Constraint]: AIR GAP -- lives in src/observers/, never imports src.agents.*.
# 2. [Pattern]: Re-exports PRIMARY_ARGOCD_SLUG from src.iam.models so IAM stays free of observer imports.
# 3. [Security]: G4 SSRF validator unwraps IPv4-mapped IPv6, blocks loopback/link-local/unspecified/multicast/0.0.0.0/8/CGNAT/metadata, and requires https:// outside *.svc / *.svc.cluster.local.
"""ArgoCD multi-instance domain models, G4 SSRF URL validation, and canonical key builders."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Optional
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, field_validator

from src.iam.models import PRIMARY_ARGOCD_SLUG

__all__ = [
    "PRIMARY_ARGOCD_SLUG",
    "MAX_ARGOCD_INSTANCES",
    "MAX_ARGOCD_KEY_LENGTH",
    "ARGOCD_SLUG_RE",
    "RFC1123_SECRET_NAME_RE",
    "ArgoCDInstanceConfig",
    "ArgoCDInstancePatch",
    "ArgoCDInstanceRuntimeStatus",
    "ArgoCDCredentials",
    "is_blocked_ip",
    "is_cluster_svc_host",
    "normalize_server_url",
    "validate_argocd_segment",
    "build_app_key",
    "build_service_key",
]

MAX_ARGOCD_INSTANCES = 50
MAX_ARGOCD_KEY_LENGTH = 256

ARGOCD_SLUG_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
RFC1123_SECRET_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_UNSAFE_SEGMENT_RE = re.compile(r"[/|:*?\[\]\s\x00-\x1f\x7f]")

_ZERO_NETWORK = ipaddress.ip_network("0.0.0.0/8")
_UNSPECIFIED_V6 = ipaddress.ip_address("::")
_AWS_IPV6_METADATA = ipaddress.ip_address("fd00:ec2::254")
_BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal"})
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


def is_cluster_svc_host(hostname: str) -> bool:
    """Return True iff hostname targets an in-cluster Kubernetes Service DNS name."""
    host = hostname.lower().rstrip(".")
    return host.endswith(".svc") or host.endswith(".svc.cluster.local")


def is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP address (after unwrapping IPv4-mapped IPv6) violates G4 SSRF policy."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    if ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_unspecified or ip_obj.is_multicast:
        return True
    if isinstance(ip_obj, ipaddress.IPv4Address):
        return ip_obj in _ZERO_NETWORK or ip_obj in _CGNAT_NETWORK
    return ip_obj == _UNSPECIFIED_V6 or ip_obj == _AWS_IPV6_METADATA


def normalize_server_url(raw: str) -> str:
    """Normalize and validate an ArgoCD server URL against G4 SSRF and TLS rules."""
    if not isinstance(raw, str):
        raise ValueError("server_url must be a string")
    if _CONTROL_CHAR_RE.search(raw):
        raise ValueError("server_url must not contain control characters")
    url = raw.strip()
    if not url:
        return ""

    if "://" not in url:
        authority = url.split("/", 1)[0]
        if authority.startswith("["):
            if "]" not in authority:
                raise ValueError("Invalid IPv6 host in server_url")
            rest = authority.split("]", 1)[1]
            if rest and (not rest.startswith(":") or not rest[1:].isdigit()):
                raise ValueError("Invalid port in server_url")
        elif ":" in authority:
            host_part, port_part = authority.split(":", 1)
            if not host_part or not port_part.isdigit():
                raise ValueError("server_url must use http:// or https:// or bare host:port")
        url = f"https://{url}"

    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("server_url scheme must be http or https")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ValueError("server_url must not contain credentials")
    if parsed.query or "?" in url:
        raise ValueError("server_url must not contain query parameters")
    if parsed.fragment or "#" in url:
        raise ValueError("server_url must not contain fragments")
    if ".." in parsed.path.split("/") or ".." in parsed.path:
        raise ValueError("server_url path must not contain '..'")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("server_url must include a hostname")

    port = parsed.port
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("server_url port out of range")

    host_l = hostname.lower()
    host_stripped = host_l.rstrip(".")
    if host_stripped in _BLOCKED_HOSTNAMES or host_stripped.endswith(".localhost"):
        raise ValueError("server_url host is blocked by SSRF policy")

    is_ip_literal = False
    try:
        ip_obj = ipaddress.ip_address(host_l)
        is_ip_literal = True
    except ValueError:
        ip_obj = None

    if ip_obj is not None and is_blocked_ip(ip_obj):
        raise ValueError("server_url IP is blocked by SSRF policy")

    if scheme == "http" and (is_ip_literal or not is_cluster_svc_host(host_l)):
        raise ValueError("http:// is only allowed for *.svc or *.svc.cluster.local hosts")

    netloc = parsed.netloc
    normalized = f"{scheme}://{netloc}{parsed.path}".rstrip("/")
    return normalized


def validate_argocd_segment(value: str) -> str:
    """Validate a single ArgoCD key segment against delimiters, whitespace, and control chars."""
    if not isinstance(value, str) or not value or _UNSAFE_SEGMENT_RE.search(value):
        raise ValueError(f"Invalid ArgoCD identifier segment: {value!r}")
    return value


def build_app_key(slug: str, app_ns: str, app_name: str, controller_ns: str = "") -> str:
    """Build canonical ArgoCD Application key: 3-segment iff app_ns differs from controller_ns."""
    s = validate_argocd_segment(slug)
    name = validate_argocd_segment(app_name)
    if controller_ns:
        c_ns = validate_argocd_segment(controller_ns)
        a_ns = validate_argocd_segment(app_ns)
        key = f"{s}/{a_ns}/{name}" if a_ns != c_ns else f"{s}/{name}"
    else:
        if app_ns:
            validate_argocd_segment(app_ns)
        key = f"{s}/{name}"
    if len(key) > MAX_ARGOCD_KEY_LENGTH:
        raise ValueError("ArgoCD app key exceeds maximum length")
    return key


def build_service_key(slug: str, svc_ns: str, mapped_name: str) -> str:
    """Build canonical ArgoCD Service key: {slug}/{svc_ns}/{mapped_name}."""
    s = validate_argocd_segment(slug)
    ns = validate_argocd_segment(svc_ns)
    name = validate_argocd_segment(mapped_name)
    key = f"{s}/{ns}/{name}"
    if len(key) > MAX_ARGOCD_KEY_LENGTH:
        raise ValueError("ArgoCD service key exceeds maximum length")
    return key


class ArgoCDInstanceConfig(BaseModel):
    """Registered ArgoCD instance configuration (DB row & API representation)."""

    model_config = ConfigDict(extra="forbid")

    slug: str
    display_name: str = ""
    server_url: str = ""
    secret_name: str
    insecure_tls: bool = False
    access_mode: Literal["readonly", "readwrite"] = "readonly"
    enabled: bool = True
    alerting_enabled: bool = True
    app_namespace_filter: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_validator("slug")
    @classmethod
    def _validate_slug(cls, v: str) -> str:
        if not ARGOCD_SLUG_RE.fullmatch(v):
            raise ValueError("Invalid ArgoCD instance slug")
        return v

    @field_validator("secret_name")
    @classmethod
    def _validate_secret_name(cls, v: str) -> str:
        if not RFC1123_SECRET_NAME_RE.fullmatch(v):
            raise ValueError("Invalid RFC-1123 Kubernetes Secret name")
        return v

    @field_validator("server_url")
    @classmethod
    def _validate_server_url(cls, v: str) -> str:
        return normalize_server_url(v)


class ArgoCDInstancePatch(BaseModel):
    """Partial update payload for an existing ArgoCD instance."""

    model_config = ConfigDict(extra="forbid")

    display_name: Optional[str] = None
    server_url: Optional[str] = None
    secret_name: Optional[str] = None
    insecure_tls: Optional[bool] = None
    access_mode: Optional[Literal["readonly", "readwrite"]] = None
    enabled: Optional[bool] = None
    alerting_enabled: Optional[bool] = None
    app_namespace_filter: Optional[str] = None

    @field_validator("secret_name")
    @classmethod
    def _validate_secret_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not RFC1123_SECRET_NAME_RE.fullmatch(v):
            raise ValueError("Invalid RFC-1123 Kubernetes Secret name")
        return v

    @field_validator("server_url")
    @classmethod
    def _validate_server_url(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return normalize_server_url(v)
        return v


class ArgoCDInstanceRuntimeStatus(BaseModel):
    """Live runtime telemetry snapshot for one supervised ArgoCD observer."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["starting", "connected", "degraded", "disabled", "error"] = "starting"
    last_sync_ts: Optional[float] = None
    app_count: int = 0
    service_count: int = 0
    last_error: Optional[str] = None


@dataclass(frozen=True)
class ArgoCDCredentials:
    """Resolved runtime credentials for connecting to one ArgoCD API server."""

    server_url: str
    auth_token: str = field(repr=False)
    username: str = "admin"
    token_type: Literal["bearer", "password", "auto"] = "auto"
