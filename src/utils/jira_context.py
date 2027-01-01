# BlackBoard/src/utils/jira_context.py
# @ai-rules:
# 1. [Constraint]: Zero imports from src.agents/state/routes/auth (stdlib-only) -- hexagonal-clean shared helper for Brain, HeadhunterJira, and routes.
# 2. [Pattern]: Single source of truth for Jira context extraction, issue_key handling, HTTPS base URL validation, and JQL literal escaping: extract_jira_context() strips ASCII control chars from legacy untrusted evidence dicts, while normalize_jira_key()/normalize_and_validate_jira_key() and validate_jira_base_url() fail closed.
"""Shared Jira context extraction, issue-key, base-URL, and JQL escaping helpers."""
from __future__ import annotations

import ipaddress
import os
import re
import socket
from typing import Any
from urllib.parse import unquote, urlparse

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
JIRA_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]+-[0-9]+\Z", re.ASCII)
_RFC1123_FQDN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z]{2,63}$"
)
_INTERNAL_DNS_SUFFIXES = (".internal", ".local", ".svc", ".cluster.local", ".lan", ".home", ".arpa")
_SAFE_BASE_PATH_RE = re.compile(r"(?:/[A-Za-z0-9._-]+)*")


def is_jira_polling_enabled() -> bool:
    """Return False when HEADHUNTER_JIRA_ENABLED is set to a falsy token."""
    return os.getenv("HEADHUNTER_JIRA_ENABLED", "true").strip().lower() not in (
        "false", "0", "no", "off"
    )


def validate_jira_base_url(jira_url: object, *, allowed_hosts: set[str] | None = None) -> str:
    """Validate Jira base URL (HTTPS alpha-TLD FQDN, safe path, strict allowlist; no IP/internal)."""
    if not isinstance(jira_url, str):
        raise ValueError("Invalid JIRA_URL: expected a string.")
    raw = jira_url.strip()
    if not raw or not raw.isascii() or "\\" in raw or "?" in raw or "#" in raw or _CTRL_RE.search(raw):
        raise ValueError("Invalid JIRA_URL: contains disallowed characters.")
    parsed = urlparse(raw)
    if parsed.scheme != "https":
        raise ValueError("Invalid JIRA_URL: scheme must be https.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Invalid JIRA_URL: userinfo is not allowed.")
    if parsed.params:
        raise ValueError("Invalid JIRA_URL: path parameters are not allowed.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid JIRA_URL: malformed port.") from exc
    if port not in (None, 443):
        raise ValueError(f"Invalid JIRA_URL: disallowed port {port}.")
    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname == "localhost" or hostname.endswith(".localhost"):
        raise ValueError(f"Invalid JIRA_URL: disallowed host '{hostname}'.")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise ValueError(f"Invalid JIRA_URL: IP literal '{hostname}' is not allowed.")
    try:
        socket.inet_aton(hostname)
    except OSError:
        pass
    else:
        raise ValueError(f"Invalid JIRA_URL: IPv4 literal '{hostname}' is not allowed.")
    if not _RFC1123_FQDN_RE.fullmatch(hostname):
        raise ValueError(f"Invalid JIRA_URL: host '{hostname}' is not a valid FQDN.")
    if allowed_hosts is None:
        env_allow = os.getenv("JIRA_ALLOWED_HOSTS", "")
        effective_allow = {h.strip().lower() for h in env_allow.split(",") if h.strip()}
    else:
        effective_allow = {h.strip().lower() for h in allowed_hosts if h.strip()}
    if effective_allow:
        if hostname not in effective_allow:
            raise ValueError(f"Invalid JIRA_URL: host '{hostname}' is not allowlisted.")
    elif any(hostname.endswith(sfx) for sfx in _INTERNAL_DNS_SUFFIXES):
        raise ValueError(f"Invalid JIRA_URL: internal host '{hostname}' is not allowed.")
    clean_path = parsed.path.rstrip("/")
    if clean_path:
        if "%" in clean_path:
            raise ValueError("Invalid JIRA_URL: percent-encoding is not allowed in base path.")
        decoded = unquote(clean_path)
        if "//" in decoded or any(seg in (".", "..") for seg in decoded.split("/")):
            raise ValueError("Invalid JIRA_URL: unsafe base path.")
        if not _SAFE_BASE_PATH_RE.fullmatch(clean_path):
            raise ValueError("Invalid JIRA_URL: disallowed characters in base path.")
    return f"https://{hostname}{clean_path}"


def escape_jql_string(value: str) -> str:
    """Strip ASCII control chars and escape backslash and double-quote for JQL string literals."""
    if not isinstance(value, str):
        return ""
    return _CTRL_RE.sub("", value).replace("\\", "\\\\").replace('"', '\\"')


def is_valid_jira_key(key: Any) -> bool:
    """Return True iff key is a canonical Jira issue key (e.g. PROJ-123, TEAM_1-99)."""
    return isinstance(key, str) and bool(JIRA_KEY_RE.fullmatch(key))


def normalize_jira_key(key: Any) -> str:
    """Trim ASCII whitespace and uppercase without stripping embedded control chars."""
    if not isinstance(key, str):
        return ""
    return key.strip(" \t\r\n\f\v").upper()


def normalize_and_validate_jira_key(key: Any) -> str:
    """Normalize and strictly validate a Jira issue key; raises ValueError if invalid."""
    if not isinstance(key, str):
        raise ValueError("Invalid Jira issue key: expected a string.")
    cleaned = normalize_jira_key(key)
    if not is_valid_jira_key(cleaned):
        raise ValueError(f"Invalid Jira issue key: {key!r}")
    return cleaned


def extract_jira_context(doc: Any) -> tuple[bool, str | None]:
    """Return (is_jira_event, normalized_issue_key) from subject_type and nested jira_context."""
    is_jira = getattr(doc, "subject_type", "service") == "jira"
    ev_obj = getattr(doc, "event", None)
    ev = ev_obj.evidence if (ev_obj and getattr(ev_obj, "evidence", None)) else None
    if isinstance(ev, dict):
        jc = ev.get("jira_context")
    elif ev is not None and not isinstance(ev, str):
        jc = getattr(ev, "jira_context", None)
    else:
        jc = None
    raw_key = jc.get("issue_key") if isinstance(jc, dict) else None
    key: str | None = None
    if isinstance(raw_key, str):
        cleaned = normalize_jira_key(_CTRL_RE.sub("", raw_key))
        if cleaned:
            key = cleaned
    return (is_jira or key is not None), key
