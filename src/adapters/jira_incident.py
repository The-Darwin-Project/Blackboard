# src/adapters/jira_incident.py
# @ai-rules:
# 1. [Pattern]: Hexagonal adapter -- httpx-based Jira REST API client. No domain logic.
# 2. [Constraint]: Auth via Basic (email:token). All org-specific values from env vars with empty defaults.
# 3. [Pattern]: list_incidents() uses 120s in-memory TTL cache to collapse concurrent reads.
# 4. [Pattern]: _adf_to_text delegates to shared src.utils.adf.adf_to_markdown
#    (shared utils layer is allowed; still do NOT import from routes -- hexagonal boundary).
# 5. [Constraint]: create_incident uses marklassian for Markdown→ADF conversion.
# 6. [Pattern]: Platform stored as Jira label; extracted on read via VALID_PLATFORMS intersection.
# 7. [Constraint]: All JQL string interpolation goes through the module-level _escape_jql_string -- never
#    define a local copy (they drift).
# 8. [Gotcha]: search_open_incidents RAISES RuntimeError on HTTP/transport failure (callers such as
#    nightwatcher are fail-closed); list_incidents still returns [] on error. An empty/","-only
#    JIRA_INCIDENT_CLOSED_STATUSES falls back to the legacy single-status clause.
"""
Jira incident adapter -- create, list, search, and extend incidents.

Used by Nightwatcher (create/extend), Brain (direct escalation fallback),
and the /incidents/list API route.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
import logging
import os
import re
import time

import httpx
import marklassian

from ..utils.adf import adf_to_markdown
from ..utils.jira_context import is_valid_jira_key, normalize_jira_key

logger = logging.getLogger(__name__)

_CACHE_TTL = 120
_OPEN_CACHE_TTL = 60.0
_OPEN_CACHE_MAX = 256
_NOT_FOUND_CACHE_TTL = 10.0
_NOT_FOUND_CACHE_MAX = 128
_PROJECT_KEY_RE = re.compile(r"[A-Z][A-Z0-9_]+")
_OPEN_STATUS_CATEGORIES = frozenset({"new", "indeterminate"})


def _closed_statuses_with_flag() -> tuple[tuple[str, ...], bool]:
    """Return (closed_statuses, is_explicit) preserving original casing.

    Falls back to the last non-empty entry of JIRA_INCIDENT_STATUSES (default "Closed")
    when JIRA_INCIDENT_CLOSED_STATUSES is unset, empty, or comma-only.
    """
    env_val = os.getenv("JIRA_INCIDENT_CLOSED_STATUSES", "")
    parsed = tuple(s.strip() for s in env_val.split(",") if s.strip())
    if parsed:
        return parsed, True
    statuses = [s.strip() for s in os.getenv("JIRA_INCIDENT_STATUSES", "New,Closed").split(",") if s.strip()]
    return ((statuses[-1],) if statuses else ("Closed",)), False


def _closed_statuses() -> tuple[str, ...]:
    """Return configured closed Jira statuses preserving original casing."""
    return _closed_statuses_with_flag()[0]


def _lru_get(cache: OrderedDict, key: tuple, now: float, ttl: float) -> bool | None:
    entry = cache.get(key)
    if entry is None:
        return None
    val, ts = entry
    if (now - ts) >= ttl:
        cache.pop(key, None)
        return None
    cache.move_to_end(key)
    return val


def _lru_set(cache: OrderedDict, key: tuple, val: bool, now: float, max_size: int) -> None:
    cache[key] = (val, now)
    cache.move_to_end(key)
    while len(cache) > max_size:
        cache.popitem(last=False)


def _adf_to_text(adf: dict) -> str:
    """Recursively extract text from Atlassian Document Format via shared converter."""
    return adf_to_markdown(adf)


def _escape_jql_string(val: str) -> str:
    """Escape backslashes and double quotes for safe JQL interpolation."""
    if not val:
        return ""
    return val.replace("\\", "\\\\").replace('"', '\\"')


class JiraIncidentAdapter:
    """Bidirectional Jira adapter: create/extend incidents + read them back."""

    def __init__(
        self,
        base_url: str,
        email: str,
        api_token: str,
        project_key: str,
        platforms: list[str] | None = None,
    ):
        self._base_url = base_url.rstrip("/")
        creds = base64.b64encode(f"{email}:{api_token}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {creds}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        self._project_key = project_key
        self._valid_platforms: list[str] = platforms or []
        self._rows_cache: list[dict] = []
        self._rows_cache_ts: float = 0.0
        self._open_cache: OrderedDict[tuple[str, str, str, tuple[str, ...]], tuple[bool, float]] = OrderedDict()
        self._not_found_cache: OrderedDict[tuple[str, str, str, tuple[str, ...]], tuple[bool, float]] = OrderedDict()

    def _issue_url(self, key: str) -> str:
        return f"{self._base_url}/browse/{key}"

    def _normalize_issue(self, issue: dict) -> dict:
        """Normalize a Jira issue into a flat dict for consumers."""
        fields = issue.get("fields", {})
        key = issue.get("key", "")
        raw_labels = fields.get("labels", [])
        platform = ""
        if self._valid_platforms:
            matches = set(raw_labels) & set(self._valid_platforms)
            platform = sorted(matches)[0] if matches else ""

        desc_raw = fields.get("description")
        description = _adf_to_text(desc_raw) if isinstance(desc_raw, dict) else (desc_raw or "")

        severity_field_id = os.getenv("JIRA_INCIDENT_SEVERITY_FIELD", "")
        severity = ""
        if severity_field_id:
            sev_obj = fields.get(severity_field_id)
            if isinstance(sev_obj, dict):
                severity = sev_obj.get("value", "")
            elif isinstance(sev_obj, str):
                severity = sev_obj

        return {
            "issue_key": key,
            "key": key,
            "issue_url": self._issue_url(key),
            "summary": fields.get("summary", ""),
            "description": description,
            "status": fields.get("status", {}).get("name", ""),
            "priority": fields.get("priority", {}).get("name", ""),
            "severity": severity,
            "platform": platform,
            "labels": raw_labels,
            "components": [c.get("name", "") for c in fields.get("components", [])],
            "date": fields.get("created", ""),
        }

    async def create_incident(self, fields: dict) -> dict:
        """Create a Jira issue. Returns {"issue_key": ..., "issue_url": ...}."""
        project_key = fields.get("project_key") or self._project_key
        if not project_key:
            raise ValueError("project_key is required to create a Jira incident")

        labels = list(fields.get("labels", []))
        platform = fields.get("platform", "")
        if platform and platform not in labels:
            labels.append(platform)

        description_md = fields.get("description", "")
        description_adf = marklassian.markdown_to_adf(description_md) if description_md else None

        jira_fields: dict = {
            "project": {"key": project_key},
            "issuetype": {"name": fields.get("issue_type", "")},
            "summary": fields.get("summary", ""),
            "priority": {"name": fields.get("priority", "Normal")},
            "labels": labels,
        }
        if description_adf:
            jira_fields["description"] = description_adf
        if fields.get("components"):
            jira_fields["components"] = [{"name": c} for c in fields["components"]]

        severity_field_id = fields.get("severity_field_id", "")
        severity_value = fields.get("severity", "")
        if severity_field_id and severity_value:
            jira_fields[severity_field_id] = {"value": severity_value}

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{self._base_url}/rest/api/3/issue",
                headers=self._headers,
                json={"fields": jira_fields},
            )
            if resp.status_code >= 400:
                safe = resp.text[:500].replace("\n", " ").replace("\r", "")
                logger.error("Jira create_incident error %d: %s", resp.status_code, safe)
            resp.raise_for_status()

        result = resp.json()
        issue_key = result.get("key", "")
        self._rows_cache_ts = 0.0
        return {"issue_key": issue_key, "issue_url": self._issue_url(issue_key)}

    async def list_incidents(self, label_filter: str = "") -> list[dict]:
        """Read incidents via JQL. Uses 120s TTL in-memory cache."""
        now = time.time()
        if self._rows_cache and (now - self._rows_cache_ts) < _CACHE_TTL:
            return self._rows_cache

        jql_parts = [f'project = "{_escape_jql_string(self._project_key)}"']
        if label_filter:
            jql_parts.append(f'labels = "{_escape_jql_string(label_filter)}"')
        jql = " AND ".join(jql_parts) + " ORDER BY created DESC"

        fields_param = "summary,status,priority,labels,components,description,created"
        severity_field_id = os.getenv("JIRA_INCIDENT_SEVERITY_FIELD", "")
        if severity_field_id:
            fields_param += f",{severity_field_id}"

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{self._base_url}/rest/api/3/search/jql",
                    headers=self._headers,
                    params={"jql": jql, "fields": fields_param, "maxResults": 100},
                )
                if not resp.is_success:
                    logger.warning("Jira list_incidents JQL failed: %d", resp.status_code)
                    return []
                data = resp.json()
        except Exception:
            logger.exception("Jira list_incidents error")
            return []

        incidents = [self._normalize_issue(iss) for iss in data.get("issues", [])]
        self._rows_cache = incidents
        self._rows_cache_ts = now
        logger.info("Jira incidents refreshed: %d issues (label=%s)", len(incidents), label_filter)
        return incidents

    async def search_open_incidents(self) -> list[dict]:
        """Search for open (non-closed) incidents. No cache -- always live."""
        label_filter = os.getenv("JIRA_INCIDENT_LABEL_FILTER", "").strip()
        closed_statuses, has_explicit_closed = _closed_statuses_with_flag()
        if has_explicit_closed:
            status_clause = "status NOT IN (" + ", ".join(f'"{_escape_jql_string(s)}"' for s in closed_statuses) + ")"
        else:
            status_clause = f'status != "{_escape_jql_string(closed_statuses[0])}"'

        jql_parts = [f'project = "{_escape_jql_string(self._project_key)}"']
        if label_filter:
            jql_parts.append(f'labels = "{_escape_jql_string(label_filter)}"')
        jql_parts.append(status_clause)
        jql = " AND ".join(jql_parts) + " ORDER BY created DESC"

        fields_param = "summary,status,priority,labels,components,description,created"
        severity_field_id = os.getenv("JIRA_INCIDENT_SEVERITY_FIELD", "")
        if severity_field_id:
            fields_param += f",{severity_field_id}"

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{self._base_url}/rest/api/3/search/jql",
                    headers=self._headers,
                    params={"jql": jql, "fields": fields_param, "maxResults": 50},
                )
                if not resp.is_success:
                    logger.warning("Jira search_open_incidents JQL failed: %d", resp.status_code)
                    raise RuntimeError(f"Jira search_open_incidents JQL failed: {resp.status_code}")
                data = resp.json()
        except RuntimeError:
            raise
        except Exception as e:
            logger.exception("Jira search_open_incidents error")
            raise RuntimeError(f"Jira search_open_incidents error: {e}") from e

        return [self._normalize_issue(iss) for iss in data.get("issues", [])]

    @staticmethod
    def _evaluate_incident_open(
        data: dict, proj: str, label_filter: str, closed_lower: frozenset[str],
    ) -> bool:
        fields = data.get("fields")
        if not isinstance(fields, dict):
            return False
        proj_obj = fields.get("project")
        if not isinstance(proj_obj, dict) or str(proj_obj.get("key", "")).upper() != proj:
            return False
        if label_filter:
            labels = fields.get("labels")
            if not isinstance(labels, list) or label_filter not in labels:
                return False
        status = fields.get("status")
        if not isinstance(status, dict):
            return False
        status_name = status.get("name")
        if not isinstance(status_name, str) or not status_name.strip():
            return False
        if status_name.strip().lower() in closed_lower:
            return False
        cat = status.get("statusCategory")
        cat_key = cat.get("key") if isinstance(cat, dict) else None
        return isinstance(cat_key, str) and cat_key.lower() in _OPEN_STATUS_CATEGORIES

    async def is_incident_open(self, issue_key: str) -> bool:
        """Return True iff issue_key is verified open in this adapter's project.

        Fails closed to False without raising on invalid keys, cross-project/moved
        issues, missing labels, closed statuses, missing statusCategory, HTTP errors,
        429s, or timeouts. Uses separate LRU caches for HTTP 200 (60s/256) and HTTP 404
        (10s/128); never caches 429, 5xx, network errors, or timeouts.
        """
        proj = (self._project_key or "").strip().upper()
        if not proj or not _PROJECT_KEY_RE.fullmatch(proj):
            return False
        key = normalize_jira_key(issue_key)
        if not is_valid_jira_key(key) or len(key) > 64 or not key.startswith(f"{proj}-"):
            return False
        label_filter = os.getenv("JIRA_INCIDENT_LABEL_FILTER", "").strip()
        closed_lower = frozenset(s.lower() for s in _closed_statuses())
        cache_key = (key, proj, label_filter, tuple(sorted(closed_lower)))

        now = time.monotonic()
        cached_open = _lru_get(self._open_cache, cache_key, now, _OPEN_CACHE_TTL)
        if cached_open is not None:
            return cached_open
        cached_404 = _lru_get(self._not_found_cache, cache_key, now, _NOT_FOUND_CACHE_TTL)
        if cached_404 is not None:
            return False

        if not self._base_url:
            return False
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(5.0, connect=2.0),
                follow_redirects=False,
            ) as client:
                resp = await client.get(
                    f"{self._base_url}/rest/api/3/issue/{key}",
                    headers=self._headers,
                    params={"fields": "status,project,labels"},
                )
        except Exception as exc:
            logger.warning("Jira is_incident_open failed for %s (%s)", key, type(exc).__name__)
            return False

        if resp.status_code == 404:
            self._open_cache.pop(cache_key, None)
            _lru_set(self._not_found_cache, cache_key, False, now, _NOT_FOUND_CACHE_MAX)
            return False
        if resp.status_code == 429:
            logger.warning("Jira is_incident_open rate-limited (429) for %s", key)
            return False
        if resp.status_code != 200:
            logger.warning("Jira is_incident_open HTTP %d for %s", resp.status_code, key)
            return False

        try:
            data = resp.json()
        except Exception:
            logger.warning("Jira is_incident_open invalid JSON for %s", key)
            return False
        if not isinstance(data, dict):
            return False

        is_open = self._evaluate_incident_open(data, proj, label_filter, closed_lower)
        self._not_found_cache.pop(cache_key, None)
        _lru_set(self._open_cache, cache_key, is_open, now, _OPEN_CACHE_MAX)
        return is_open

    async def add_comment(self, issue_key: str, body_markdown: str) -> dict:
        """Post a comment to an existing Jira issue. Returns {"comment_id": ..., "issue_url": ...}."""
        body_adf = marklassian.markdown_to_adf(body_markdown) if body_markdown else {
            "type": "doc", "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "(no details)"}]}],
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{self._base_url}/rest/api/3/issue/{issue_key}/comment",
                headers=self._headers,
                json={"body": body_adf},
            )
            if resp.status_code >= 400:
                safe = resp.text[:500].replace("\n", " ").replace("\r", "")
                logger.error("Jira add_comment error %d on %s: %s", resp.status_code, issue_key, safe)
            resp.raise_for_status()

        result = resp.json()
        return {"comment_id": result.get("id", ""), "issue_url": self._issue_url(issue_key)}
