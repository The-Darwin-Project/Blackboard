# BlackBoard/src/agents/headhunter_jira.py
# @ai-rules:
# 1. [Pattern]: Headhunter Jira daemon head; lazy Claude adapter; AIR GAP (httpx only, no k8s).
# 2. [Pattern]: Three-status WIP-decoupled poll in In Progress -> To Do -> Planning order
#    (In Progress -> reconcile/orphan-stall, never auto-spawn; To Do -> reconcile/spawn Brain
#    event; Planning -> analyze+comment) with Cloud v3 nextPageToken/isLast pagination,
#    comment-tail hydration, and per-issue try/except isolation across all three loops.
# 3. [Pattern]: Re-eval gate: watchers @mentioning bot trigger re-analysis (ADF recursive walk).
# 4. [Constraint]: All config from env vars; shared is_jira_configured() helper and _request() httpx wrapper (HTTPS + validate_jira_base_url + resolve_ca_bundle() + follow_redirects=False). Label-driven skills (HEADHUNTER_JIRA_SKILL_<LABEL>, 5m cache, 1h stale fallback, 60s fail cooldown, 20480-char cap -> return None without caching BA fallback; GITLAB_HOST pinning). Pre- and post-ADF Planning sentinel defanging runs in post_comment().
# 5. [Pattern]: Global WIP flow gate (MAX_ACTIVE_EVENTS) gates only To Do event creation; reconcile, TTL refresh (darwin:headhunter:jira:{key}, 7d TTL), and snapshot assembly always run. Tri-state lookup marks stalled; all reconciler/TTL writes route through CAS _commit_issue_state() checking dismissed tombstones and op_nonce. Bounded 1-shot duplicate-close recovery preserves plan_failures budget up to _MAX_RECOVERY_PLAN_FAILURES.
# 6. [Pattern]: Cold-start recovery anchors to latest bot comment (0 Jira calls, unlimited in-memory anchoring) and runs reeval check same cycle; fresh analyses share _MAX_ANALYSES_PER_CYCLE=5 via _can_claim_analysis_slot/_claim_analysis_slot (To Do runs first, Planning uses remaining slots) with capped-exponent per-issue backoff bypassed on explicit reanalyze_requested/watcher @mention. Attempt tracking counts external dependency calls only; neutral backed-off cycles (0 attempted, >=1 backoff skip) leave the breaker untouched. SYSTEMIC_FAILURE_MIN_BATCH and ABNORMAL_CLOSE_REASONS shared from headhunter_models.
# 7. [Pattern]: Plan generation uses produce_execution_plan tool with tool_choice={"type": "auto"} (Claude 5.x rejects "tool"/"any"); both tool and YAML-fallback paths fail closed via _validate_plan_yaml().
# 8. [Pattern]: ADF bodies render via utils.adf.adf_to_markdown().
"""Headhunter Jira: polls Jira issues assigned to bot with a label filter."""
from __future__ import annotations

import base64
import contextvars
import inspect
import ipaddress
import json
import logging
import os
import re
import socket
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import httpx

from ..state.archive_cold_tier import lookup_event
from ..state.archive_models import ColdLookupStatus
from ..state.wip_meta import fetch_active_events_meta, is_automated_wip_event
from ..utils.adf import adf_to_markdown
from ..utils.jira_context import (
    _INTERNAL_DNS_SUFFIXES,
    _RFC1123_FQDN_RE,
    escape_jql_string,
    extract_jira_context,
    is_jira_polling_enabled,
    is_valid_jira_key,
    normalize_and_validate_jira_key,
    validate_jira_base_url,
)
from .headhunter_models import (
    ABNORMAL_CLOSE_REASONS,
    HeadhunterCircuitBreaker,
    SYSTEMIC_FAILURE_MIN_BATCH,
    redact_error_text,
)
from ..utils.pii_redaction import redact_pii, redact_secrets_only
from ..utils.prompt_sanitize import (
    sanitize_title,
    sanitize_untrusted_block,
    sanitize_untrusted_line,
    strip_all_xml_tags,
)
from ..utils.tls import normalize_gitlab_host, resolve_ca_bundle

if TYPE_CHECKING:
    from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

BUSINESS_ANALYST_SYSTEM_PROMPT = """You are a software engineering and QA analyst.

Your job: analyze a Jira issue and produce a structured validation plan that an engineering or QA agent can execute.

## Your Task

Given a Jira issue, produce:

1. **Issue Summary**: One-line description of what needs implementation or verification
2. **Validation Points**: Specific behaviors, API contracts, or acceptance criteria to verify
3. **Test Strategy**: How to verify (components, endpoints, workflows, and assertions)
4. **Preconditions**: Required environment, data, or configuration setup
5. **Suggested Scope / Priority**: Recommended test tier or execution scope with justification
6. **Risk Assessment**: Edge cases, regressions, or flakiness risks
7. **Environment Constraints**: External dependencies, permissions, or deployment assumptions

## Output Format

Use structured markdown. Reference specific components, files, endpoints, or linked PRs/MRs when present in the issue.

Do NOT invent implementation code. Your output is a plan for the executing agent to follow."""


BRAIN_PLAN_SYSTEM_PROMPT = """You are a workflow planner for the Darwin autonomous operations system.

Given an analysis of a Jira issue, produce a structured execution plan using the produce_execution_plan tool.

## Agent Roles

- architect: code review, analysis, design assessment, plan creation (READ-ONLY)
- developer: implementation, code changes, bug fixes, creating branches/MRs (WRITE access)
- qe: testing, verification, running test suites, validating fixes (READ + EXECUTE tests)
- sysadmin: infrastructure, deployment, cluster operations, pipeline investigation
- security_analyst: vulnerability scanning, CVE remediation, dependency audit, supply chain security
- code_reviewer: dedicated multi-lens review gate for formal pre-merge quality checks -- six parallel specialized subagents (architecture, correctness, maintainability, security, reliability, testing) merged into one severity-graded report (READ-ONLY, ephemeral)

## Rules

- Steps must be independently executable and verifiable
- First step should always be environment verification
- Include the repo URL if the agent needs to clone code
- Use mode=investigate for read-only, mode=test for assertion-based verification
- Use architect (not developer) for code review and analysis steps
- Use developer only when the step requires writing/modifying code
- Keep steps atomic -- one concern per step
- Reference the Jira issue key in relevant step summaries"""


# ---------------------------------------------------------------------------
# Plan tool schema (function calling replaces text-based YAML parsing)
# ---------------------------------------------------------------------------

PLAN_TOOL_SCHEMA = {
    "name": "produce_execution_plan",
    "description": "Submit the structured execution plan for this Jira issue.",
    "input_schema": {
        "type": "object",
        "properties": {
            "plan": {"type": "string", "description": "One-line plan description"},
            "service": {"type": "string", "description": "Service or component name"},
            "repository": {"type": "string", "description": "Git repository URL"},
            "risk": {"type": "string", "enum": ["low", "medium", "high"]},
            "steps": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "Short kebab-case step ID"},
                        "agent": {"type": "string", "enum": ["qe", "developer", "architect", "sysadmin", "security_analyst", "code_reviewer"]},
                        "mode": {"type": "string", "enum": ["investigate", "test", "implement", "execute", "review"]},
                        "summary": {"type": "string", "description": "What this step does"},
                    },
                    "required": ["id", "agent", "mode", "summary"],
                },
            },
        },
        "required": ["plan", "service", "repository", "risk", "steps"],
    },
}


# ---------------------------------------------------------------------------
# Jira issue formatter & sanitization helpers
# ---------------------------------------------------------------------------

_SAFE_TARGET_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+$")
_CTRL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_PRE_COMMENT_CHECK: contextvars.ContextVar[Callable[[], Awaitable[bool]] | None] = (
    contextvars.ContextVar("_headhunter_jira_pre_comment_check", default=None)
)


def _sanitize_jira_line(value: object, *, max_len: int = 256) -> str:
    """Strip all XML tags and run full single-line untrusted sanitization."""
    raw = "" if value is None else str(value)
    return sanitize_untrusted_line(strip_all_xml_tags(raw[: max(max_len * 4, 1024)]), max_len=max_len)


def _sanitize_jira_block(value: object, *, max_len: int = 8000) -> str:
    """Strip all XML tags and run full multiline untrusted sanitization."""
    raw = "" if value is None else str(value)
    return sanitize_untrusted_block(strip_all_xml_tags(raw[: max(max_len * 4, 32768)]), max_len=max_len)


def is_jira_configured(
    jira_url: str | None = None,
    jira_email: str | None = None,
    jira_token: str | None = None,
    bot_account_id: str | None = None,
) -> bool:
    """Return True if Jira mission polling is enabled, all 4 required vars are set, and URL is valid."""
    if not is_jira_polling_enabled():
        return False
    url = os.getenv("JIRA_URL", "") if jira_url is None else jira_url
    email = os.getenv("JIRA_EMAIL", "") if jira_email is None else jira_email
    token = os.getenv("JIRA_API_TOKEN", "") if jira_token is None else jira_token
    bot_id = (
        os.getenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "")
        if bot_account_id is None
        else bot_account_id
    )
    if not (url and email and token and bot_id):
        return False
    try:
        validate_jira_base_url(url)
    except ValueError as e:
        logger.warning("HeadhunterJira disabled due to invalid JIRA_URL: %s", e)
        return False
    return True


def _validate_target_repo(raw_repo: object) -> str | None:
    """Allow only validated https:// FQDN URLs (no userinfo/query/fragment/IP/internal) or safe org/repo slugs."""
    if not isinstance(raw_repo, str):
        return None
    if _CTRL_CHAR_RE.search(raw_repo):
        return None
    cleaned = raw_repo.strip()
    if (
        not cleaned
        or len(cleaned) > 256
        or not cleaned.isascii()
        or "\\" in cleaned
        or any(ch.isspace() for ch in cleaned)
    ):
        return None
    if cleaned.startswith("https://"):
        if "?" in cleaned or "#" in cleaned:
            return None
        parsed = urlparse(cleaned)
        if (
            parsed.scheme != "https"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.params
            or parsed.query
            or parsed.fragment
            or not parsed.path
            or parsed.path == "/"
        ):
            return None
        try:
            port = parsed.port
        except ValueError:
            return None
        if port not in (None, 443):
            return None
        hostname = (parsed.hostname or "").lower()
        if not hostname or hostname == "localhost" or hostname.endswith(".localhost"):
            return None
        try:
            ipaddress.ip_address(hostname)
        except ValueError:
            pass
        else:
            return None
        try:
            socket.inet_aton(hostname)
        except OSError:
            pass
        else:
            return None
        if not _RFC1123_FQDN_RE.fullmatch(hostname):
            return None
        if any(hostname.endswith(sfx) for sfx in _INTERNAL_DNS_SUFFIXES):
            return None
        if "%" in parsed.path or "//" in parsed.path:
            return None
        if any(seg in (".", "..") for seg in parsed.path.split("/")):
            return None
        return cleaned
    if _SAFE_TARGET_REPO_SLUG_RE.fullmatch(cleaned):
        if any(seg in (".", "..") for seg in cleaned.split("/")):
            return None
        return cleaned
    return None


def _parse_plan_targets(plan_yaml: str) -> tuple[str | None, str | None]:
    """Best-effort extract validated target_service and target_repo from plan YAML."""
    if not isinstance(plan_yaml, str) or not plan_yaml.strip():
        return None, None
    try:
        import yaml

        doc = yaml.safe_load(plan_yaml)
    except Exception:
        return None, None
    if not isinstance(doc, dict):
        return None, None
    raw_service = doc.get("target_service") or doc.get("service")
    target_service: str | None = None
    if isinstance(raw_service, str):
        cleaned_svc = sanitize_untrusted_line(raw_service, max_len=120).strip()
        if cleaned_svc:
            target_service = cleaned_svc
    target_repo = _validate_target_repo(doc.get("target_repo") or doc.get("repository"))
    return target_service, target_repo


def _as_dict(value: Any) -> dict[str, Any]:
    """Return value if it is a dict, else an empty dict."""
    return value if isinstance(value, dict) else {}


def format_jira_for_llm(issue: dict) -> str:
    """Format Jira issue into a structured, null-safe, sanitized prompt for the LLM."""
    issue_dict = _as_dict(issue)
    fields = _as_dict(issue_dict.get("fields"))
    key = _sanitize_jira_line(issue_dict.get("key") or "?", max_len=256)
    summary = _sanitize_jira_line(fields.get("summary") or "N/A", max_len=256)
    issuetype = _sanitize_jira_line(_as_dict(fields.get("issuetype")).get("name") or "N/A", max_len=256)
    status = _sanitize_jira_line(_as_dict(fields.get("status")).get("name") or "N/A", max_len=256)
    priority = _sanitize_jira_line(_as_dict(fields.get("priority")).get("name") or "N/A", max_len=256)

    parts = [
        f"# Jira Issue: {key}",
        f"**Summary:** {summary}",
        f"**Type:** {issuetype}",
        f"**Status:** {status}",
        f"**Priority:** {priority}",
    ]

    components = [
        _sanitize_jira_line(c.get("name") or "", max_len=256)
        for c in (fields.get("components") if isinstance(fields.get("components"), list) else [])
        if isinstance(c, dict)
    ]
    components = [c for c in components if c]
    if components:
        parts.append(f"**Components:** {', '.join(components)}")

    fix_versions = [
        _sanitize_jira_line(v.get("name") or "", max_len=256)
        for v in (fields.get("fixVersions") if isinstance(fields.get("fixVersions"), list) else [])
        if isinstance(v, dict)
    ]
    fix_versions = [v for v in fix_versions if v]
    if fix_versions:
        parts.append(f"**Fix Versions:** {', '.join(fix_versions)}")

    labels = [
        _sanitize_jira_line(lbl, max_len=256)
        for lbl in (fields.get("labels") if isinstance(fields.get("labels"), list) else [])
        if lbl is not None
    ]
    labels = [lbl for lbl in labels if lbl]
    if labels:
        parts.append(f"**Labels:** {', '.join(labels)}")

    parent = _as_dict(fields.get("parent"))
    if parent:
        parent_key = _sanitize_jira_line(parent.get("key") or "", max_len=256)
        parent_summary = _sanitize_jira_line(_as_dict(parent.get("fields")).get("summary") or "", max_len=256)
        parts.append(f"**Parent:** {parent_key} - {parent_summary}")

    if isinstance(fields.get("subtasks"), list):
        subtasks = [st for st in fields["subtasks"] if isinstance(st, dict)]
        if not subtasks:
            parts.append("**Subtasks:** None")
        else:
            parts.append("\n## Subtasks")
            for st in subtasks:
                st_fields = _as_dict(st.get("fields"))
                st_status = _sanitize_jira_line(
                    _as_dict(st_fields.get("status")).get("name") or "Unknown",
                    max_len=256,
                )
                st_summary = _sanitize_jira_line(st_fields.get("summary") or "", max_len=256)
                st_key = _sanitize_jira_line(st.get("key") or "?", max_len=256)
                parts.append(f"- {st_key} [{st_status}] - {st_summary}")

    desc = fields.get("description") or ""
    if desc:
        if isinstance(desc, dict):
            desc = adf_to_markdown(desc)
        safe_desc = _sanitize_jira_block(desc, max_len=8000)
        if safe_desc:
            parts.append(f"\n## Description\n\n{safe_desc}")

    raw_comments = _as_dict(fields.get("comment")).get("comments")
    comments = raw_comments if isinstance(raw_comments, list) else []
    if comments:
        parts.append("\n## Comments")
        for raw_c in comments[-5:]:
            c = _as_dict(raw_c)
            author = _sanitize_jira_line(_as_dict(c.get("author")).get("displayName") or "Unknown", max_len=256)
            body = c.get("body") or ""
            if isinstance(body, dict):
                body = adf_to_markdown(body)
            safe_body = _sanitize_jira_block(body, max_len=2000)
            parts.append(f"\n**{author}:**\n{safe_body}")

    links = fields.get("issuelinks") if isinstance(fields.get("issuelinks"), list) else []
    if links:
        parts.append("\n## Linked Issues")
        for raw_link in links:
            link = _as_dict(raw_link)
            link_type = _sanitize_jira_line(_as_dict(link.get("type")).get("name") or "", max_len=256)
            target = _as_dict(link.get("inwardIssue")) or _as_dict(link.get("outwardIssue"))
            if target:
                t_key = _sanitize_jira_line(target.get("key") or "", max_len=256)
                t_summary = _sanitize_jira_line(_as_dict(target.get("fields")).get("summary") or "", max_len=256)
                parts.append(f"- {link_type}: {t_key} - {t_summary}")

    return "\n".join(parts)


# ---------------------------------------------------------------------------
# ADF (Atlassian Document Format) helpers
# ---------------------------------------------------------------------------

def _walk_adf_mentions(body: dict | list) -> set[str]:
    """Extract all mentioned accountIds from an ADF document body."""
    mentions: set[str] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "mention":
                account_id = node.get("attrs", {}).get("id", "")
                if account_id:
                    mentions.add(account_id)
            for child in node.get("content", []):
                _walk(child)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(body)
    return mentions


_DEFANG_SENTINEL_RE = re.compile(
    r"DARWIN-(AUTO-CLOSE|CLOSE-PARENT|STORY-POINTS):([ \t]*([^\r\n\]}*`]*))",
    re.IGNORECASE,
)
_SAFE_SENTINEL_PLACEHOLDERS = {
    "AUTO-CLOSE": frozenset({"...", "<RESOLUTION_NAME>", "<Resolution>"}),
    "CLOSE-PARENT": frozenset({"...", "<ISSUE_KEY> | <RESOLUTION_NAME>", "<ISSUE_KEY> | <Resolution>"}),
    "STORY-POINTS": frozenset({"...", "<SP_NUM>", "<N>"}),
}


def _defang_planning_sentinels(body_text: str) -> str:
    """Defang Rule 5/6 sentinels case-insensitively with or without brackets, keeping safe placeholders."""
    if not body_text or "darwin-" not in body_text.lower():
        return body_text

    def _repl(m: re.Match[str]) -> str:
        kind = m.group(1).upper()
        val = m.group(3).strip()
        if val in _SAFE_SENTINEL_PLACEHOLDERS[kind]:
            return m.group(0)
        return f"DARWIN_DEFANGED_{m.group(1)}:{m.group(2)}"

    return _DEFANG_SENTINEL_RE.sub(_repl, body_text)


def _defang_adf_sentinels(node: Any) -> Any:
    """Recursively defang sentinel text in rendered ADF text nodes (catches post-markdown unescaping)."""
    if isinstance(node, dict):
        if node.get("type") == "text" and isinstance(node.get("text"), str):
            return {**node, "text": _defang_planning_sentinels(node["text"])}
        return {k: _defang_adf_sentinels(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_defang_adf_sentinels(item) for item in node]
    return node


# ---------------------------------------------------------------------------
# HeadhunterJira
# ---------------------------------------------------------------------------

class HeadhunterJira:
    """Jira polling head -- two-phase flow for mission analysis and event creation."""

    REDIS_PREFIX = "darwin:headhunter:jira:"
    REDIS_DISMISSED_PREFIX = "darwin:headhunter:jira:dismissed:"
    REDIS_TTL = 604800  # 7 days
    _MAX_ANALYSIS_BYTES = 32_768
    _MAX_RECOVERY_PLAN_FAILURES = 2
    _MAX_JQL_PAGES = 10
    _MAX_COMMENT_HYDRATIONS_PER_CYCLE = 25
    _MAX_ANALYSES_PER_CYCLE = 5
    _SYSTEMIC_FAILURE_MIN_BATCH = SYSTEMIC_FAILURE_MIN_BATCH
    _ANALYSIS_BACKOFF_BASE_S = 360.0
    _ANALYSIS_BACKOFF_MAX_S = 3600.0
    _ANALYSIS_BACKOFF_MAX_ENTRIES = 200
    _OPEN_EVENT_STATUSES = frozenset({"new", "active", "deferred", "waiting_approval"})
    ABNORMAL_CLOSE_REASONS = ABNORMAL_CLOSE_REASONS

    def __init__(self, blackboard: BlackboardState):
        self.blackboard = blackboard
        self._jira_url = os.getenv("JIRA_URL", "")
        self._jira_email = os.getenv("JIRA_EMAIL", "")
        self._jira_token = os.getenv("JIRA_API_TOKEN", "")
        self._bot_account_id = os.getenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", "")
        self._jira_label = os.getenv("HEADHUNTER_JIRA_LABEL", "darwin")
        self._model = os.getenv("LLM_MODEL_HEADHUNTER_JIRA", "claude-sonnet-5-6")
        self._wip_cap = int(os.getenv("MAX_ACTIVE_EVENTS", "20"))
        self._wip_counter: Any = None
        self._claude_adapter = None
        # Label-driven skill selection: env HEADHUNTER_JIRA_SKILL_<LABEL>=<git raw url>
        self._skill_urls: dict[str, str] = {}
        for key, value in os.environ.items():
            if key.startswith("HEADHUNTER_JIRA_SKILL_"):
                label = key[len("HEADHUNTER_JIRA_SKILL_"):].lower()
                self._skill_urls[label] = value
        self._skill_cache: dict[str, dict] = {}
        self._skill_fail_ts: dict[str, float] = {}
        self._last_snapshot_items: list[dict[str, Any]] = []
        self._last_snapshot_pending_count: int = 0
        self._last_cycle_errors: list[str] = []
        self._last_cycle_attempted_keys: set[str] = set()
        self._last_cycle_non_auth_failed_keys: set[str] = set()
        self._last_cycle_auth_failed_keys: set[str] = set()
        self._last_cycle_had_backoff_skip: bool = False
        self._analysis_fail_backoff: dict[str, tuple[int, float]] = {}
        self._cycle_analyses_run: int = 0
        if self._skill_urls:
            logger.info(f"Jira skill labels configured: {list(self._skill_urls.keys())}")
        # Redis-backed state -- survives pod restarts

    def enabled(self) -> bool:
        """Returns True if all required env vars are configured and JIRA_URL is valid."""
        return is_jira_configured(
            self._jira_url, self._jira_email, self._jira_token, self._bot_account_id
        )

    # =========================================================================
    # Redis State (durable issue tracking -- survives pod restarts)
    # =========================================================================

    @staticmethod
    def _utc_now_iso() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    @staticmethod
    def _cap_utf8_bytes(text: str, max_bytes: int = 32_768) -> str:
        encoded = text.encode("utf-8")
        if len(encoded) <= max_bytes:
            return text
        return encoded[:max_bytes].decode("utf-8", errors="ignore")

    def _has_bb_coro(self, method_name: str) -> bool:
        return inspect.iscoroutinefunction(getattr(type(self.blackboard), method_name, None))

    async def _get_issue_state(self, key: str) -> dict | None:
        """Get Redis-backed state for an issue. Returns None if expired or never set."""
        if self._has_bb_coro("get_jira_mission_state"):
            parsed = await self.blackboard.get_jira_mission_state(key)
            if parsed is not None and not isinstance(parsed, dict):
                raise ValueError(f"Expected dict Redis state for {key}, got {type(parsed).__name__}")
            return parsed
        raw = await self.blackboard.redis.get(f"{self.REDIS_PREFIX}{key}")
        if not raw:
            return None
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError(f"Expected dict Redis state for {key}, got {type(parsed).__name__}")
        return parsed

    async def _set_issue_state(self, key: str, state: dict) -> None:
        """Persist issue state to Redis with 7-day TTL and 32KB analysis cap."""
        payload = dict(state)
        if isinstance(payload.get("analysis"), str):
            payload["analysis"] = self._cap_utf8_bytes(payload["analysis"], self._MAX_ANALYSIS_BYTES)
        payload["updated_at"] = self._utc_now_iso()
        if self._has_bb_coro("set_jira_mission_state"):
            await self.blackboard.set_jira_mission_state(key, payload, ttl_seconds=self.REDIS_TTL)
            return
        await self.blackboard.redis.set(
            f"{self.REDIS_PREFIX}{key}", json.dumps(payload), ex=self.REDIS_TTL
        )

    async def _is_issue_dismissed(self, key: str) -> bool:
        """Return True iff the issue currently has a dismissed tombstone."""
        if self._has_bb_coro("is_jira_mission_dismissed"):
            return bool(await self.blackboard.is_jira_mission_dismissed(key))
        redis_client = getattr(self.blackboard, "redis", None)
        if redis_client is None:
            return False
        raw = await redis_client.get(f"{self.REDIS_DISMISSED_PREFIX}{key}")
        return bool(raw)

    async def _can_proceed_with_op(
        self,
        key: str,
        expected_nonce: str | None,
        *,
        forbid_phases: tuple[str, ...] = (),
    ) -> bool:
        """Verify mission is not dismissed, not in a forbidden phase, and op_nonce matches."""
        if await self._is_issue_dismissed(key):
            logger.info("Jira %s: aborting in-flight operation (mission dismissed)", key)
            return False
        current = await self._get_issue_state(key)
        if current is None:
            if expected_nonce is not None:
                logger.info(
                    "Jira %s: aborting in-flight operation (state cleared while expecting nonce)",
                    key,
                )
                return False
            return True
        if forbid_phases and current.get("phase") in forbid_phases:
            logger.info(
                "Jira %s: aborting in-flight operation (current phase=%s forbids overwrite)",
                key,
                current.get("phase"),
            )
            return False
        if current.get("op_nonce") != expected_nonce:
            logger.info(
                "Jira %s: aborting superseded operation (expected nonce=%r, current=%r)",
                key,
                expected_nonce,
                current.get("op_nonce"),
            )
            return False
        return True

    @property
    def last_cycle_partial_error(self) -> str | None:
        """Bounded summary of per-issue errors from the most recent poll cycle, or None."""
        errors = getattr(self, "_last_cycle_errors", None)
        if not errors:
            return None
        summary = "; ".join(errors[:2])
        if len(errors) > 2:
            summary = f"{summary} (+{len(errors) - 2} more)"
        return redact_error_text(summary, max_len=400)

    @property
    def last_cycle_all_failed(self) -> bool:
        """True iff >= _SYSTEMIC_FAILURE_MIN_BATCH issues were attempted and all failed with non-auth errors."""
        attempted = getattr(self, "_last_cycle_attempted_keys", None)
        non_auth = getattr(self, "_last_cycle_non_auth_failed_keys", None)
        return (
            isinstance(attempted, set)
            and isinstance(non_auth, set)
            and len(attempted) >= self._SYSTEMIC_FAILURE_MIN_BATCH
            and len(non_auth) >= len(attempted)
        )

    @property
    def last_cycle_all_auth_failed(self) -> bool:
        """True iff >= 1 issue was attempted and all failed with auth-exempt errors (zero non-auth)."""
        attempted = getattr(self, "_last_cycle_attempted_keys", None)
        auth = getattr(self, "_last_cycle_auth_failed_keys", None)
        non_auth = getattr(self, "_last_cycle_non_auth_failed_keys", None)
        return (
            isinstance(attempted, set)
            and isinstance(auth, set)
            and isinstance(non_auth, set)
            and len(attempted) >= 1
            and len(auth) >= len(attempted)
            and len(non_auth) == 0
        )

    @property
    def last_cycle_is_neutral(self) -> bool:
        """True iff no dependency work ran and at least one issue was skipped for backoff."""
        attempted = getattr(self, "_last_cycle_attempted_keys", None)
        if not isinstance(attempted, set) or len(attempted) > 0:
            return False
        return bool(getattr(self, "_last_cycle_had_backoff_skip", False))

    def _mark_issue_attempted(self, issue_key: str) -> None:
        attempted = getattr(self, "_last_cycle_attempted_keys", None)
        if not isinstance(attempted, set):
            attempted = set()
            self._last_cycle_attempted_keys = attempted
        norm_key = str(issue_key).strip().upper()
        if norm_key:
            attempted.add(norm_key)

    def _record_cycle_error(self, issue_key: str, exc: Exception) -> None:
        errors = getattr(self, "_last_cycle_errors", None)
        if not isinstance(errors, list):
            errors = []
            self._last_cycle_errors = errors
        errors.append(redact_error_text(f"{issue_key}: {exc}", max_len=160))
        attempted = getattr(self, "_last_cycle_attempted_keys", None)
        if not isinstance(attempted, set):
            attempted = set()
            self._last_cycle_attempted_keys = attempted
        auth_failed = getattr(self, "_last_cycle_auth_failed_keys", None)
        if not isinstance(auth_failed, set):
            auth_failed = set()
            self._last_cycle_auth_failed_keys = auth_failed
        non_auth_failed = getattr(self, "_last_cycle_non_auth_failed_keys", None)
        if not isinstance(non_auth_failed, set):
            non_auth_failed = set()
            self._last_cycle_non_auth_failed_keys = non_auth_failed
        norm_key = str(issue_key).strip().upper() or "?"
        attempted.add(norm_key)
        if HeadhunterCircuitBreaker.is_auth_exempt(exc):
            auth_failed.add(norm_key)
        else:
            non_auth_failed.add(norm_key)

    def _is_analysis_backed_off(self, key: str) -> bool:
        backoff = getattr(self, "_analysis_fail_backoff", None)
        if not isinstance(backoff, dict) or not backoff:
            return False
        entry = backoff.get(str(key).strip().upper())
        if not entry:
            return False
        _, retry_after = entry
        return time.monotonic() < retry_after

    def _record_analysis_failure(self, key: str) -> None:
        backoff = getattr(self, "_analysis_fail_backoff", None)
        if not isinstance(backoff, dict):
            backoff = {}
            self._analysis_fail_backoff = backoff
        norm_key = str(key).strip().upper()
        if not norm_key:
            return
        prev_count = backoff[norm_key][0] if norm_key in backoff else 0
        count = prev_count + 1
        exp = min(count - 1, 10)
        delay = min(
            self._ANALYSIS_BACKOFF_MAX_S,
            self._ANALYSIS_BACKOFF_BASE_S * (2 ** exp),
        )
        backoff[norm_key] = (count, time.monotonic() + delay)
        while len(backoff) > self._ANALYSIS_BACKOFF_MAX_ENTRIES:
            evict_key = min(backoff, key=lambda k: backoff[k][1])
            backoff.pop(evict_key, None)

    def _clear_analysis_backoff(self, key: str) -> None:
        backoff = getattr(self, "_analysis_fail_backoff", None)
        if isinstance(backoff, dict):
            backoff.pop(str(key).strip().upper(), None)

    def _can_claim_analysis_slot(self, key: str, *, bypass_backoff: bool = False) -> bool:
        """Check backoff (clearing if bypassed) and per-cycle budget without incrementing."""
        if bypass_backoff:
            self._clear_analysis_backoff(key)
        elif self._is_analysis_backed_off(key):
            self._last_cycle_had_backoff_skip = True
            logger.debug("Jira %s: skipping fresh analysis (backoff active)", key)
            return False
        used = getattr(self, "_cycle_analyses_run", 0)
        if used >= self._MAX_ANALYSES_PER_CYCLE:
            logger.info(
                "Jira %s: skipping fresh analysis (per-cycle cap %d reached)",
                key,
                self._MAX_ANALYSES_PER_CYCLE,
            )
            return False
        return True

    def _claim_analysis_slot(self, key: str, *, bypass_backoff: bool = False) -> bool:
        """Atomically check and consume one fresh analysis slot for this cycle."""
        if not self._can_claim_analysis_slot(key, bypass_backoff=bypass_backoff):
            return False
        self._cycle_analyses_run = getattr(self, "_cycle_analyses_run", 0) + 1
        return True

    async def _commit_issue_state(
        self,
        key: str,
        expected_nonce: str | None,
        new_state: dict[str, Any],
        *,
        forbid_downgrade_from: tuple[str, ...] = (),
    ) -> bool:
        """CAS-guarded state write checking dismissed tombstone, forbidden phases, and op_nonce."""
        cas_fn = getattr(self.blackboard, "cas_set_jira_mission_state", None)
        if inspect.iscoroutinefunction(cas_fn):
            payload = dict(new_state)
            if isinstance(payload.get("analysis"), str):
                payload["analysis"] = self._cap_utf8_bytes(
                    payload["analysis"], self._MAX_ANALYSIS_BYTES
                )
            payload["updated_at"] = self._utc_now_iso()
            committed = bool(
                await cas_fn(
                    key,
                    expected_nonce,
                    payload,
                    forbid_phases=forbid_downgrade_from,
                    ttl_seconds=self.REDIS_TTL,
                )
            )
            if not committed:
                logger.info(
                    "Jira %s: aborting CAS state write (dismissed, forbidden phase, or nonce mismatch)",
                    key,
                )
            return committed
        if not await self._can_proceed_with_op(
            key, expected_nonce, forbid_phases=forbid_downgrade_from
        ):
            return False
        await self._set_issue_state(key, new_state)
        return True

    # =========================================================================
    # Claude Adapter (lazy-loaded, same pattern as Archivist)
    # =========================================================================

    def _get_claude_adapter(self):
        """Lazy-load Claude adapter via create_adapter factory."""
        if self._claude_adapter is None:
            try:
                from .llm import create_adapter
                project = os.getenv("GCP_PROJECT", "")
                location = os.getenv("GCP_LOCATION", "global")
                self._claude_adapter = create_adapter("claude", project, location, self._model)
                logger.info(f"Jira Claude adapter initialized: {self._model}")
            except Exception as e:
                logger.warning(f"Claude adapter not available for Jira head: {e}")
                return None
        return self._claude_adapter

    # =========================================================================
    # Label-Driven Skill Resolution
    # =========================================================================

    @staticmethod
    def _is_trusted_gitlab_url(url: str) -> bool:
        """True iff url is HTTPS without userinfo and matches configured GITLAB_HOST and port."""
        raw_gitlab = normalize_gitlab_host(os.getenv("GITLAB_HOST", "")).lower()
        if not raw_gitlab:
            return False
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.username is not None or parsed.password is not None:
            return False
        gl_parsed = urlparse(f"https://{raw_gitlab}")
        gl_host = (gl_parsed.hostname or "").lower()
        if not gl_host:
            return False
        try:
            gl_port = gl_parsed.port
            url_port = parsed.port
        except ValueError:
            return False
        if (parsed.hostname or "").lower() != gl_host:
            return False
        return (url_port in (None, 443)) if gl_port in (None, 443) else (url_port == gl_port)

    async def _fetch_skill(self, label: str) -> str | None:
        """Fetch skill content from HTTPS git raw URL. 5m cache, 60s fail cooldown, 1h stale fallback."""
        url = self._skill_urls.get(label)
        if not url:
            return None
        if urlparse(url).scheme != "https":
            logger.warning("Skill URL for '%s' rejected (scheme must be https): %s", label, redact_pii(url))
            return None
        now = time.time()
        cached = self._skill_cache.get(label)
        if cached and (now - cached["ts"]) < 300:
            return cached["content"]
        last_fail = self._skill_fail_ts.get(label, 0.0)
        if last_fail and (now - last_fail) < 60:
            if cached and (now - cached["ts"]) < 3600:
                return cached["content"]
            return None
        ca_bundle = resolve_ca_bundle()
        try:
            headers = {}
            trusted_gitlab = self._is_trusted_gitlab_url(url)
            gitlab_token_path = os.getenv("GITLAB_TOKEN_PATH", "")
            if gitlab_token_path and trusted_gitlab:
                try:
                    with open(gitlab_token_path) as f:
                        headers["PRIVATE-TOKEN"] = f.read().strip()
                except OSError:
                    pass
            fetch_url = self._to_gitlab_api_url(url) if trusted_gitlab else url
            async with httpx.AsyncClient(timeout=10, verify=ca_bundle, follow_redirects=False) as client:
                resp = await client.get(fetch_url, headers=headers)
                if resp.status_code == 200:
                    content = resp.text
                    if content.strip().startswith("<!DOCTYPE") or "<html" in content[:200]:
                        logger.warning("Skill fetch for '%s' returned HTML (login page?) -- token may be expired", label)
                        self._skill_fail_ts[label] = time.time()
                    elif len(content) > 20480:
                        logger.warning(
                            "Skill URL %s exceeds 20480 chars (%d chars), returning None without caching fallback",
                            redact_pii(url),
                            len(content),
                        )
                        return None
                    else:
                        self._skill_cache[label] = {"content": content, "ts": time.time()}
                        self._skill_fail_ts.pop(label, None)
                        logger.debug("Skill fetched for label '%s' (%d chars)", label, len(content))
                        return content
                else:
                    logger.warning("Skill fetch returned %d for '%s'", resp.status_code, label)
                    self._skill_fail_ts[label] = time.time()
        except Exception as e:
            logger.warning("Skill fetch failed for '%s': %s", label, redact_pii(str(e))[:200])
            self._skill_fail_ts[label] = time.time()
        if cached and (time.time() - cached["ts"]) < 3600:
            logger.warning("Returning stale cached skill for '%s' after fetch failure", label)
            return cached["content"]
        return None

    @staticmethod
    def _to_gitlab_api_url(raw_url: str) -> str:
        """Convert GitLab raw file URL to API endpoint format.

        /-/raw/main/path/file.md -> /api/v4/projects/{encoded}/repository/files/{encoded_path}/raw?ref=main
        Already API format -> return as-is.
        """
        if "/api/v4/" in raw_url:
            return raw_url
        import re
        from urllib.parse import quote
        match = re.match(
            r"(https?://[^/]+)/([^/]+/[^/]+)/-/raw/([^/]+)/(.+?)(?:\?.*)?$",
            raw_url,
        )
        if not match:
            return raw_url
        host, project_path, ref, file_path = match.groups()
        encoded_project = quote(project_path, safe="")
        encoded_file = quote(file_path, safe="")
        return f"{host}/api/v4/projects/{encoded_project}/repository/files/{encoded_file}/raw?ref={ref}"

    async def _resolve_system_prompt(self, issue: dict) -> str:
        """Pick system prompt based on issue labels. Falls back to built-in BA prompt."""
        raw_labels = _as_dict(_as_dict(issue).get("fields")).get("labels")
        labels = [
            l.lower()
            for l in (raw_labels if isinstance(raw_labels, list) else [])
            if isinstance(l, str) and l.lower() != self._jira_label
        ]
        for label in labels:
            if label in self._skill_urls:
                skill_content = await self._fetch_skill(label)
                if skill_content:
                    logger.info(f"Using skill '{label}' for {issue.get('key', '?')}")
                    return skill_content
        return BUSINESS_ANALYST_SYSTEM_PROMPT

    # =========================================================================
    # Jira REST Client
    # =========================================================================

    def _auth_header(self) -> str:
        return base64.b64encode(f"{self._jira_email}:{self._jira_token}".encode()).decode()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
    ) -> httpx.Response:
        """Validated HTTPS Jira REST request with CA bundle verification and no redirects."""
        base_url = validate_jira_base_url(self._jira_url)
        url = f"{base_url}{path}"
        headers = {"Authorization": f"Basic {self._auth_header()}"}
        req_kwargs: dict[str, Any] = {"headers": headers}
        if json_body is not None:
            headers["Content-Type"] = "application/json"
            req_kwargs["json"] = json_body
        if params is not None:
            req_kwargs["params"] = params
        async with httpx.AsyncClient(
            timeout=15, verify=resolve_ca_bundle(), follow_redirects=False
        ) as client:
            resp = await getattr(client, method.lower())(url, **req_kwargs)
            if not resp.is_success:
                resp.raise_for_status()
            return resp

    async def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        """GET request to Jira REST API."""
        return await self._request("GET", path, params=params)

    async def _post(self, path: str, json_body: dict) -> httpx.Response:
        """POST request to Jira REST API."""
        return await self._request("POST", path, json_body=json_body)

    async def _put(self, path: str, json_body: dict) -> httpx.Response:
        """PUT request to Jira REST API (handles 204 No Content without calling .json())."""
        return await self._request("PUT", path, json_body=json_body)

    async def _jql_search(self, jql: str) -> list[dict]:
        """Execute Cloud v3 JQL search with nextPageToken/isLast cursor pagination."""
        issues: list[dict] = []
        seen_tokens: set[str] = set()
        next_token: str | None = None
        fields = (
            "summary,description,status,priority,issuetype,project,assignee,"
            "comment,issuelinks,subtasks,parent,labels,components,fixVersions"
        )
        for page in range(1, self._MAX_JQL_PAGES + 1):
            params: dict[str, str] = {
                "jql": jql,
                "maxResults": "50",
                "fields": fields,
            }
            if next_token:
                params["nextPageToken"] = next_token
            resp = await self._get("/rest/api/3/search/jql", params=params)
            data = resp.json()
            if not isinstance(data, dict):
                logger.warning("JQL search returned non-dict JSON (%s); stopping pagination", type(data).__name__)
                break
            page_issues = data.get("issues")
            if not isinstance(page_issues, list) or not page_issues:
                break
            for issue in page_issues:
                if isinstance(issue, dict) and is_valid_jira_key(issue.get("key")):
                    issues.append(issue)
                else:
                    logger.warning("Skipping Jira issue with invalid key: %r", issue.get("key") if isinstance(issue, dict) else type(issue).__name__)
            if data.get("isLast") is True:
                break
            raw_token = data.get("nextPageToken")
            if not isinstance(raw_token, str) or not raw_token:
                break
            if raw_token in seen_tokens:
                logger.warning("JQL search detected repeated nextPageToken; stopping pagination")
                break
            if page == self._MAX_JQL_PAGES:
                logger.warning("JQL search reached _MAX_JQL_PAGES=%d; truncating results", self._MAX_JQL_PAGES)
                break
            seen_tokens.add(raw_token)
            next_token = raw_token
        return issues

    async def _hydrate_comment_tail(self, issue: dict) -> bool:
        """Replace truncated embedded comments with newest 50 comments in ascending order.

        Returns True if a hydration attempt was performed (counts against per-cycle cap).
        Raises ValueError on invalid issue key before issuing any HTTP request.
        """
        safe_key = normalize_and_validate_jira_key(issue.get("key"))
        fields = _as_dict(issue.get("fields"))
        comment_block = _as_dict(fields.get("comment"))
        raw_comments = comment_block.get("comments")
        comments = raw_comments if isinstance(raw_comments, list) else []
        total = comment_block.get("total", 0)
        if not (isinstance(total, int) and not isinstance(total, bool) and total > len(comments)):
            return False
        try:
            resp = await self._get(
                f"/rest/api/3/issue/{safe_key}/comment",
                params={"orderBy": "-created", "maxResults": "50"},
            )
            data = resp.json()
            tail = data.get("comments")
            if isinstance(tail, list):
                comment_block["comments"] = list(reversed(tail))
                if isinstance(fields, dict):
                    fields["comment"] = comment_block
        except Exception as e:
            logger.warning("Failed to hydrate comment tail for %s: %s -- degrading to embedded comments", safe_key, e)
        return True

    async def get_watchers(self, issue_key: str) -> set[str]:
        """GET /issue/{key}/watchers -> set of accountIds."""
        safe_key = normalize_and_validate_jira_key(issue_key)
        resp = await self._get(f"/rest/api/3/issue/{safe_key}/watchers")
        data = resp.json()
        return {
            w.get("accountId", "")
            for w in (data.get("watchers") or [])
            if isinstance(w, dict) and w.get("accountId")
        }

    # =========================================================================
    # Poll Methods
    # =========================================================================

    def _build_status_jql(self, status: str) -> str:
        bot = escape_jql_string(self._bot_account_id)
        label = escape_jql_string(self._jira_label)
        safe_status = escape_jql_string(status)
        return f'assignee="{bot}" AND labels="{label}" AND status="{safe_status}"'

    async def poll_planning(self) -> list[dict]:
        """Fetch issues in Planning status assigned to bot with label."""
        return await self._jql_search(self._build_status_jql("Planning"))

    async def poll_todo(self) -> list[dict]:
        """Fetch issues in To Do status assigned to bot with label."""
        return await self._jql_search(self._build_status_jql("To Do"))

    async def poll_in_progress(self) -> list[dict]:
        """Fetch issues in In Progress status assigned to bot with label."""
        return await self._jql_search(self._build_status_jql("In Progress"))

    # =========================================================================
    # Re-Evaluation Gate
    # =========================================================================

    def _mentions_bot(self, body: dict) -> bool:
        """Check if an ADF comment body mentions the bot account."""
        return self._bot_account_id in _walk_adf_mentions(body)

    async def has_reeval_signal(self, issue: dict, last_comment_id: str) -> bool:
        """Check if a watcher tagged the bot in a comment after our last analysis."""
        issue_key = issue.get("key", "?")
        watchers = await self.get_watchers(issue_key)
        comments = _as_dict(_as_dict(issue).get("fields")).get("comment")
        comment_block = _as_dict(comments)
        raw_comment_list = comment_block.get("comments")
        comment_list = raw_comment_list if isinstance(raw_comment_list, list) else []

        anchor_idx = -1
        for idx, comment in enumerate(comment_list):
            if isinstance(comment, dict) and comment.get("id") == last_comment_id:
                anchor_idx = idx
                break

        candidates: list[dict]
        if anchor_idx >= 0:
            candidates = [c for c in comment_list[anchor_idx + 1:] if isinstance(c, dict)]
        elif isinstance(last_comment_id, str) and last_comment_id.isdigit():
            try:
                anchor_num = int(last_comment_id)
                candidates = []
                for comment in comment_list:
                    if not isinstance(comment, dict):
                        continue
                    cid = str(comment.get("id", ""))
                    if cid.isdigit() and int(cid) > anchor_num:
                        candidates.append(comment)
            except ValueError:
                candidates = []
        else:
            candidates = []

        scanned = 0
        for comment in candidates:
            scanned += 1
            author_id = _as_dict(comment.get("author")).get("accountId", "")
            if author_id == self._bot_account_id:
                continue
            if author_id not in watchers:
                continue
            if self._mentions_bot(comment.get("body") or {}):
                logger.info(
                    f"Jira reeval signal for {issue_key}: True "
                    f"(last_comment_id={last_comment_id}, scanned={scanned}, reason=watcher mention found)"
                )
                return True
        reason = "no comments after anchor" if scanned == 0 else "no watcher mentions"
        logger.info(
            f"Jira reeval signal for {issue_key}: False "
            f"(last_comment_id={last_comment_id}, scanned={scanned}, reason={reason})"
        )
        return False

    # =========================================================================
    # Claude Analysis + Comment
    # =========================================================================

    async def _run_claude_analysis(self, jira_content: str, system_prompt: str | None = None) -> str:
        """Run Claude analysis with given system prompt via streaming. Returns analysis text."""
        adapter = self._get_claude_adapter()
        if not adapter:
            raise RuntimeError("Claude adapter not available")
        chunks: list[str] = []
        async for chunk in adapter.generate_stream(
            system_prompt=system_prompt or BUSINESS_ANALYST_SYSTEM_PROMPT,
            contents=f"Analyze this Jira issue and produce a validation plan:\n\n{jira_content}",
        ):
            if chunk.text:
                chunks.append(chunk.text)
            if chunk.usage:
                from .llm import PROVIDER_VERTEX_CLAUDE, record_token_usage
                record_token_usage("headhunter_jira", chunk.usage, provider=PROVIDER_VERTEX_CLAUDE)
        return "".join(chunks)

    async def _run_brain_plan(self, jira_content: str, analysis: str) -> str:
        """Run Claude plan generation via function calling. Returns clean YAML."""
        adapter = self._get_claude_adapter()
        if not adapter:
            raise RuntimeError("Claude adapter not available")

        text_chunks: list[str] = []
        function_call = None
        async for chunk in adapter.generate_stream(
            system_prompt=BRAIN_PLAN_SYSTEM_PROMPT,
            contents=(
                f"Produce a Brain execution plan for this approved analysis by calling "
                f"produce_execution_plan.\n\n"
                f"Jira issue context:\n{jira_content}\n\n"
                f"Approved validation plan:\n{analysis}"
            ),
            tools=[PLAN_TOOL_SCHEMA],
            tool_choice={"type": "auto"},
        ):
            if chunk.text and not getattr(chunk, "is_thought", False):
                text_chunks.append(chunk.text)
            if chunk.function_call:
                function_call = chunk.function_call
            if chunk.usage:
                from .llm import PROVIDER_VERTEX_CLAUDE, record_token_usage
                record_token_usage("headhunter_jira", chunk.usage, provider=PROVIDER_VERTEX_CLAUDE)

        if function_call and function_call.name == "produce_execution_plan":
            return self._validate_plan_yaml(self._plan_args_to_yaml(function_call.args or {}))

        logger.warning("Claude did not call produce_execution_plan -- falling back to YAML extraction")
        return self._validate_plan_yaml(self._extract_yaml("".join(text_chunks)))

    @staticmethod
    def _validate_plan_yaml(raw_yaml: str) -> str:
        """Fail closed unless raw_yaml parses to a mapping with non-empty plan and valid steps."""
        import yaml

        candidate = (raw_yaml or "").strip()
        if not candidate:
            raise RuntimeError("Brain plan generation returned empty output")
        try:
            doc = yaml.safe_load(candidate)
        except yaml.YAMLError as e:
            raise RuntimeError(f"Brain plan YAML parse error: {e}") from e
        if not isinstance(doc, dict):
            raise RuntimeError("Brain plan output is not a YAML mapping")
        plan = doc.get("plan")
        steps = doc.get("steps")
        if not isinstance(plan, str) or not plan.strip():
            raise RuntimeError("Brain plan missing non-empty 'plan' field")
        if not isinstance(steps, list) or not steps:
            raise RuntimeError("Brain plan missing non-empty 'steps' list")
        for step in steps:
            if (
                not isinstance(step, dict)
                or not isinstance(step.get("agent"), str)
                or not step["agent"].strip()
                or not isinstance(step.get("summary"), str)
                or not step["summary"].strip()
            ):
                raise RuntimeError("Brain plan step missing non-empty 'agent' or 'summary'")
        return candidate

    @staticmethod
    def _plan_args_to_yaml(args: dict) -> str:
        """Convert structured tool args to YAML plan format."""
        import yaml
        plan_doc = {
            "plan": args.get("plan", ""),
            "service": args.get("service", ""),
            "repository": args.get("repository", ""),
            "risk": args.get("risk", "medium"),
            "steps": [
                {
                    "id": s.get("id", ""),
                    "agent": s.get("agent", ""),
                    "mode": s.get("mode", ""),
                    "summary": s.get("summary", ""),
                    "status": "pending",
                }
                for s in args.get("steps", [])
                if isinstance(s, dict)
            ],
        }
        return yaml.dump(plan_doc, default_flow_style=False, sort_keys=False).strip()

    @staticmethod
    def _extract_yaml(raw: str) -> str:
        """Strip markdown code fences and prose preamble from LLM YAML output."""
        lines = raw.strip().splitlines()
        in_fence = False
        yaml_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("```") and not in_fence:
                in_fence = True
                continue
            if stripped.startswith("```") and in_fence:
                in_fence = False
                continue
            if in_fence:
                yaml_lines.append(line)
        if yaml_lines:
            while yaml_lines and yaml_lines[0].strip() in ("---", "..."):
                yaml_lines.pop(0)
            while yaml_lines and yaml_lines[-1].strip() in ("---", "..."):
                yaml_lines.pop()
            return "\n".join(yaml_lines).strip()
        # No fences found -- try to find YAML by looking for '---' delimiters
        start = None
        for i, line in enumerate(lines):
            if line.strip() == "---" and start is None:
                start = i
                continue
            if line.strip() in ("---", "...") and start is not None:
                return "\n".join(lines[start + 1:i]).strip()
        # Last resort: return everything after stripping common LLM preambles
        for i, line in enumerate(lines):
            if line.strip().startswith("plan:"):
                return "\n".join(lines[i:]).strip()
            if line.strip() == "---":
                tail = lines[i + 1:]
                while tail and tail[-1].strip() in ("---", "..."):
                    tail.pop()
                return "\n".join(tail).strip()
        return raw.strip()

    async def analyze_and_comment(self, issue: dict) -> tuple[str, str] | None:
        """Run Claude analysis with label-resolved skill, post as Jira comment.

        Returns (comment_id, analysis_text) on success, None on failure or CAS abort.
        """
        try:
            jira_content = format_jira_for_llm(issue)
            system_prompt = await self._resolve_system_prompt(issue)
            analysis = await self._run_claude_analysis(jira_content, system_prompt)
            pre_comment_check = _PRE_COMMENT_CHECK.get()
            if pre_comment_check is not None and not await pre_comment_check():
                return None
            comment_id = await self.post_comment(issue["key"], analysis)
            self._clear_analysis_backoff(issue["key"])
            logger.info(f"Jira analysis posted for {issue['key']}, comment_id={comment_id}")
            return comment_id, analysis
        except Exception as e:
            issue_key = issue.get("key", "?") if isinstance(issue, dict) else "?"
            self._record_cycle_error(str(issue_key), e)
            self._record_analysis_failure(str(issue_key))
            logger.warning(f"Jira analysis failed for {issue_key}: {e}")
            return None

    async def _analyze_and_comment_guarded(
        self,
        issue: dict,
        *,
        expected_nonce: str | None,
        bypass_backoff: bool = False,
    ) -> tuple[str, str] | None:
        """Invoke analyze_and_comment(issue) with backoff, per-cycle cap, and ContextVar pre-comment CAS check."""
        key = issue["key"]
        if not self._claim_analysis_slot(key, bypass_backoff=bypass_backoff):
            return None
        self._mark_issue_attempted(key)
        token = _PRE_COMMENT_CHECK.set(
            lambda: self._can_proceed_with_op(
                key, expected_nonce, forbid_phases=("event_created", "stalled")
            )
        )
        try:
            return await self.analyze_and_comment(issue)
        except Exception:
            self._record_analysis_failure(key)
            raise
        finally:
            _PRE_COMMENT_CHECK.reset(token)

    async def post_comment(self, issue_key: str, body_text: str) -> str:
        """Post a structured comment to a Jira issue. Redacts secrets, defangs sentinels, converts to ADF."""
        safe_key = normalize_and_validate_jira_key(issue_key)
        from marklassian import markdown_to_adf
        redacted_body = redact_secrets_only(body_text)
        safe_body = _defang_planning_sentinels(redacted_body)
        adf_doc = _defang_adf_sentinels(markdown_to_adf(safe_body))
        adf_body = {"body": adf_doc}
        resp = await self._post(f"/rest/api/3/issue/{safe_key}/comment", adf_body)
        return resp.json().get("id", "")

    async def post_interruption_feedback(self, event: Any, close_reason: str | None) -> str:
        """Post a single Tier-1 AI-attributed templated interruption note without changing Jira status."""
        is_jira, issue_key = extract_jira_context(event)
        if not is_jira or not issue_key:
            return ""
        safe_reason = (
            close_reason
            if (isinstance(close_reason, str) and close_reason in self.ABNORMAL_CLOSE_REASONS)
            else "interrupted"
        )
        event_id = str(getattr(event, "id", "") or "").strip() or "unknown"
        body = (
            "> 🤖 **Generated by AI** *(via user credentials)*\n\n"
            f"Darwin execution `{event_id}` ended without closing this Jira issue "
            f"(reason: `{safe_reason}`).\n\n"
            "The Jira ticket status was not changed. Review the mission in Operations Center "
            "to retry or dismiss it."
        )
        return await self.post_comment(issue_key, body)

    # =========================================================================
    # Event Creation
    # =========================================================================

    def _resolve_mission_label(self, issue: dict) -> str:
        """Extract the primary non-base label (skill-URL match preferred, else first non-base)."""
        base_label = getattr(self, "_jira_label", "darwin")
        skill_urls = getattr(self, "_skill_urls", {})
        raw_labels = _as_dict(_as_dict(issue).get("fields")).get("labels")
        labels = [
            l.lower()
            for l in (raw_labels if isinstance(raw_labels, list) else [])
            if isinstance(l, str) and l.lower() != base_label
        ]
        return next((l for l in labels if l in skill_urls), labels[0] if labels else "")

    async def create_jira_event(self, issue: dict, plan_yaml: str, mission_label: str = "") -> str:
        """Create Brain event for an approved Jira mission."""
        from ..models import EventEvidence

        fields = issue.get("fields") or {}
        key = normalize_and_validate_jira_key(issue.get("key") or "")
        base_url = validate_jira_base_url(getattr(self, "_jira_url", ""))
        summary = str(fields.get("summary") or "")
        display_text = (
            f"Jira mission ({mission_label}): {key} - {summary}"
            if mission_label
            else f"Jira mission: {key} - {summary}"
        )
        proj_key = ((fields.get("project") or {}).get("key") or (key.split("-")[0] if "-" in key else "")).upper()
        service_name = proj_key.lower() if proj_key else "unknown"
        title = sanitize_title(sanitize_untrusted_line(f"{key}: {summary}", max_len=120), max_len=100)
        target_service, target_repo = _parse_plan_targets(plan_yaml)
        jira_context: dict[str, Any] = {
            "issue_key": key,
            "project_key": proj_key or None,
            "issue_url": f"{base_url}/browse/{key}",
            "summary": summary,
            "status": (fields.get("status") or {}).get("name") or "",
            "priority": (fields.get("priority") or {}).get("name") or "",
            "components": [
                c.get("name", "") for c in (fields.get("components") or []) if isinstance(c, dict)
            ],
            "labels": list(fields.get("labels") or []),
            "mission_label": mission_label,
        }
        if target_service is not None:
            jira_context["target_service"] = target_service
        if target_repo is not None:
            jira_context["target_repo"] = target_repo
        evidence = EventEvidence(
            display_text=display_text,
            source_type="headhunter",
            triggered_by="jira-bot",
            domain="disorder",
            domain_confidence="default",
            severity="info",
            jira_context=jira_context,
        )
        from ..iam.binding_resolver import resolve_automated_stamp
        from ..iam.runtime import is_tenancy_enforced
        create_kwargs: dict[str, Any] = {}
        if is_tenancy_enforced():
            stamp = await resolve_automated_stamp(([("jira_project", proj_key)] if proj_key else []) + [("service", service_name)])
            create_kwargs = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
        event_id = await self.blackboard.create_event(
            source="headhunter",
            service=service_name,
            subject_type="jira",
            reason=plan_yaml,
            evidence=evidence,
            title=title,
            title_source="fallback",
            **create_kwargs,
        )
        logger.info(f"Jira event created: {event_id} for {key} (label={mission_label or 'default'})")
        return event_id

    async def _create_jira_event(self, issue: dict, plan_yaml: str, mission_label: str = "") -> str:
        """Alias for create_jira_event."""
        return await self.create_jira_event(issue, plan_yaml, mission_label)

    # =========================================================================
    # Active Event Dedup + Flow Gate + Snapshot
    # =========================================================================

    @staticmethod
    def _extract_close_evidence(evt: Any) -> str | None:
        """Return evidence of the latest action='close' turn on an EventDocument, or None."""
        for turn in reversed(getattr(evt, "conversation", None) or []):
            action = turn.get("action") if isinstance(turn, dict) else getattr(turn, "action", None)
            if action == "close":
                return turn.get("evidence") if isinstance(turn, dict) else getattr(turn, "evidence", None)
        return None

    async def _get_active_jira_events(self) -> dict[str, str]:
        """Return {NORMALIZED_KEY: event_id} for all open Jira headhunter events."""
        active_ids = await self.blackboard.get_active_events()
        waiting_ids = await self.blackboard.get_waiting_approval_events()
        all_ids = list(dict.fromkeys(list(active_ids) + list(waiting_ids)))
        mapping: dict[str, str] = {}
        for eid in all_ids:
            try:
                event = await self.blackboard.get_event(eid)
            except (json.JSONDecodeError, ValueError, TypeError) as e:
                logger.warning(f"Skipping unreadable event {eid} in active Jira key scan: {e}")
                continue
            if (
                event
                and event.source == "headhunter"
                and getattr(event.status, "value", event.status) in self._OPEN_EVENT_STATUSES
            ):
                is_jira, jira_key = extract_jira_context(event)
                if is_jira and jira_key:
                    mapping.setdefault(jira_key.strip().upper(), eid)
        return mapping

    async def _get_active_jira_keys(self) -> set[str]:
        """Get issue keys for all active, deferred, or waiting_approval Jira headhunter events."""
        return set((await self._get_active_jira_events()).keys())

    async def _should_retry_duplicate_event(self, key: str, state: dict[str, Any]) -> bool:
        """Allow a single bounded retry if the prior Brain event was closed as a false duplicate."""
        if state.get("duplicate_retried"):
            logger.debug(f"Jira {key}: duplicate recovery already retried once -- staying parked")
            return False
        event_id = state.get("event_id")
        if not isinstance(event_id, str) or not event_id.strip():
            return False
        event_id = event_id.strip()
        try:
            evt = await self.blackboard.get_event(event_id)
        except Exception as e:
            logger.warning(f"Jira {key}: failed to inspect prior event {event_id} for duplicate recovery: {e}")
            return False
        if evt is None or getattr(evt.status, "value", evt.status) != "closed":
            return False
        return self._extract_close_evidence(evt) == "duplicate"

    def get_platform_snapshot(self) -> dict[str, Any]:
        """Return metadata-only snapshot dict with items and pending_count."""
        return {
            "items": [dict(item) for item in self._last_snapshot_items],
            "pending_count": self._last_snapshot_pending_count,
        }

    def patch_snapshot_item(self, key: str, **fields: Any) -> bool:
        """Patch fields on a cached snapshot item by issue key."""
        norm = key.strip().upper()
        for item in self._last_snapshot_items:
            if str(item.get("key", "")).strip().upper() == norm:
                item.update(fields)
                return True
        return False

    def remove_snapshot_item(self, key: str) -> bool:
        """Remove a cached snapshot item by issue key."""
        norm = key.strip().upper()
        before = len(self._last_snapshot_items)
        self._last_snapshot_items = [
            item
            for item in self._last_snapshot_items
            if str(item.get("key", "")).strip().upper() != norm
        ]
        return len(self._last_snapshot_items) < before

    def set_wip_counter(self, counter: Callable[..., Awaitable[int]] | None) -> None:
        """Inject global WIP counter (e.g. Brain.count_global_wip)."""
        self._wip_counter = counter

    async def _local_count_wip(self) -> int:
        meta_map = await fetch_active_events_meta(self.blackboard)
        return sum(1 for meta in meta_map.values() if is_automated_wip_event(meta, include_new=True))

    async def check_flow_gate(self) -> bool:
        """Back off when system is at global WIP capacity."""
        if self._wip_counter is not None:
            try:
                wip_used = await self._wip_counter(include_new=True)
            except Exception as e:
                logger.warning(
                    "Injected WIP counter failed in check_flow_gate, falling back to local: %s",
                    e,
                )
                try:
                    wip_used = await self._local_count_wip()
                except Exception as local_err:
                    logger.error(
                        "Local WIP count failed in check_flow_gate, assuming gate closed: %s",
                        local_err,
                    )
                    return False
        else:
            try:
                wip_used = await self._local_count_wip()
            except Exception as local_err:
                logger.error(
                    "Local WIP count failed in check_flow_gate, assuming gate closed: %s",
                    local_err,
                )
                return False
        return wip_used < self._wip_cap

    # =========================================================================
    # Cold-Start Recovery
    # =========================================================================

    def _latest_bot_comment(self, issue: dict, *, skip_non_analysis: bool = False) -> dict | None:
        """Find latest bot-authored comment (optionally skipping re-analyze/self-mention comments)."""
        issue_dict = _as_dict(issue)
        comment_block = _as_dict(_as_dict(issue_dict.get("fields")).get("comment"))
        raw_comments = comment_block.get("comments")
        comments = raw_comments if isinstance(raw_comments, list) else []
        total = comment_block.get("total", 0)
        if isinstance(total, int) and not isinstance(total, bool) and total > len(comments):
            logger.warning(
                "Embedded Jira comments truncated for %s (%d/%d)",
                issue_dict.get("key", "?"),
                len(comments),
                total,
            )
        for comment in reversed(comments):
            if not isinstance(comment, dict):
                continue
            if _as_dict(comment.get("author")).get("accountId") != self._bot_account_id:
                continue
            if skip_non_analysis:
                body = comment.get("body")
                if body is None:
                    body = ""
                if isinstance(body, dict) and self._mentions_bot(body):
                    continue
                text = adf_to_markdown(body).strip() if isinstance(body, dict) else str(body).strip()
                lower_text = text.lower()
                if (
                    not text
                    or "please re-analyze this issue" in lower_text
                    or (
                        "ended without closing this jira issue" in lower_text
                        and "review the mission in operations center" in lower_text
                    )
                ):
                    continue
            return comment
        return None

    def _find_bot_comment(self, issue: dict) -> str | None:
        """Find latest bot comment ID or None."""
        comment = self._latest_bot_comment(issue)
        return comment.get("id", "") if comment else None

    def _find_bot_comment_text(self, issue: dict) -> str:
        """Return markdown text of latest bot analysis comment, or empty string."""
        comment = self._latest_bot_comment(issue, skip_non_analysis=True)
        if not comment:
            return ""
        body = comment.get("body", "")
        return adf_to_markdown(body).strip() if isinstance(body, dict) else str(body).strip()

    async def _record_analysis(
        self,
        key: str,
        comment_id: str,
        analysis: str,
        *,
        duplicate_retried: bool = False,
        expected_nonce: str | None = None,
        forbid_downgrade_from: tuple[str, ...] = (),
        use_cas: bool = False,
    ) -> bool:
        """Persist analyzed phase, comment anchor, and capped analysis text to Redis."""
        state: dict[str, Any] = {"phase": "analyzed", "last_comment_id": comment_id}
        if analysis:
            state["analysis"] = self._cap_utf8_bytes(
                redact_secrets_only(analysis), self._MAX_ANALYSIS_BYTES
            )
        if duplicate_retried:
            state["duplicate_retried"] = True
        if expected_nonce is not None:
            state["op_nonce"] = expected_nonce
        if use_cas:
            return await self._commit_issue_state(
                key, expected_nonce, state, forbid_downgrade_from=forbid_downgrade_from
            )
        await self._set_issue_state(key, state)
        return True

    def _build_stalled_state(
        self,
        prior_state: dict[str, Any] | None,
        *,
        event_id: str | None,
        close_reason: str,
        event_status: str | None = None,
    ) -> dict[str, Any]:
        """Build durable stalled state preserving analysis, anchor, and retry flag."""
        stalled: dict[str, Any] = {
            "phase": "stalled",
            "event_id": event_id,
            "close_reason": close_reason,
            "stalled_at": (prior_state or {}).get("stalled_at") or self._utc_now_iso(),
        }
        if isinstance(event_status, str) and event_status:
            stalled["event_status"] = event_status
        if prior_state:
            if prior_state.get("analysis"):
                stalled["analysis"] = prior_state["analysis"]
            if prior_state.get("last_comment_id"):
                stalled["last_comment_id"] = prior_state["last_comment_id"]
            if prior_state.get("duplicate_retried"):
                stalled["duplicate_retried"] = True
            if prior_state.get("op_nonce") is not None:
                stalled["op_nonce"] = prior_state["op_nonce"]
        return stalled

    async def _reconcile_event_created(
        self,
        key: str,
        state: dict[str, Any],
        *,
        allow_duplicate_retry: bool,
    ) -> tuple[bool, str | None]:
        """Reconcile phase='event_created' via tri-state lookup.

        Returns (eligible_for_dup_retry, recovering_event_id).
        """
        expected_nonce = (state or {}).get("op_nonce")
        event_id = state.get("event_id")
        if not isinstance(event_id, str) or not event_id.strip():
            stalled = self._build_stalled_state(
                state, event_id=None, close_reason="missing_event_id"
            )
            await self._commit_issue_state(key, expected_nonce, stalled)
            return False, None
        event_id = event_id.strip()
        try:
            result = await lookup_event(self.blackboard, event_id)
        except Exception as e:
            logger.warning(
                "Jira %s: lookup failed for event %s (%s) -- holding event_created and refreshing TTL",
                key,
                event_id,
                e,
            )
            await self._commit_issue_state(key, expected_nonce, state)
            return False, None
        if result.status == ColdLookupStatus.UNAVAILABLE:
            logger.warning(
                "Jira %s: event archive unavailable for %s -- holding event_created and refreshing TTL",
                key,
                event_id,
            )
            await self._commit_issue_state(key, expected_nonce, state)
            return False, None
        if result.status == ColdLookupStatus.ABSENT:
            stalled = self._build_stalled_state(
                state, event_id=event_id, close_reason="event_missing"
            )
            await self._commit_issue_state(key, expected_nonce, stalled)
            return False, None
        evt = result.event
        ev_status = getattr(getattr(evt, "status", None), "value", getattr(evt, "status", None))
        if ev_status in self._OPEN_EVENT_STATUSES:
            await self._commit_issue_state(key, expected_nonce, state)
            return False, None
        if ev_status == "closed":
            close_evidence = self._extract_close_evidence(evt)
            if (
                allow_duplicate_retry
                and close_evidence == "duplicate"
                and not state.get("duplicate_retried")
            ):
                return True, event_id
            stalled = self._build_stalled_state(
                state,
                event_id=event_id,
                close_reason=close_evidence or "closed",
                event_status=ev_status,
            )
            await self._commit_issue_state(key, expected_nonce, stalled)
            return False, None
        await self._commit_issue_state(key, expected_nonce, state)
        return False, None

    def _build_snapshot_item(self, issue: dict, *, wip_blocked: bool = False) -> dict[str, Any]:
        """Build a metadata-only snapshot item dict from a raw Jira issue payload."""
        issue_dict = _as_dict(issue)
        fields = _as_dict(issue_dict.get("fields"))
        key = str(issue_dict.get("key") or "")
        proj_key = str(
            _as_dict(fields.get("project")).get("key")
            or (key.split("-")[0] if "-" in key else "")
        ).upper()
        try:
            base_url = validate_jira_base_url(getattr(self, "_jira_url", ""))
            safe_key = normalize_and_validate_jira_key(key)
            issue_url = f"{base_url}/browse/{safe_key}"
        except ValueError:
            issue_url = ""
        raw_labels = fields.get("labels")
        return {
            "key": key,
            "project_key": proj_key,
            "summary": str(fields.get("summary") or ""),
            "status": str(_as_dict(fields.get("status")).get("name") or ""),
            "priority": str(_as_dict(fields.get("priority")).get("name") or ""),
            "labels": list(raw_labels) if isinstance(raw_labels, list) else [],
            "mission_label": self._resolve_mission_label(issue_dict),
            "issue_url": issue_url,
            "wip_blocked": wip_blocked,
        }

    async def _assemble_snapshot(
        self,
        planning_issues: list[dict],
        todo_issues: list[dict],
        in_progress_issues: list[dict],
        *,
        active_jira_events: dict[str, str],
        wip_blocked_keys: set[str],
    ) -> None:
        """Assemble deduped metadata-only snapshot excluding dismissed keys."""
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        pending_count = 0
        for bucket_status, bucket in (
            ("planning", planning_issues),
            ("to do", todo_issues),
            ("in progress", in_progress_issues),
        ):
            for issue in bucket:
                try:
                    issue_dict = _as_dict(issue)
                    key = str(issue_dict.get("key") or "")
                    norm_key = key.strip().upper()
                    if not norm_key or norm_key in seen:
                        continue
                    seen.add(norm_key)
                    if await self._is_issue_dismissed(key):
                        continue
                    items.append(
                        self._build_snapshot_item(
                            issue_dict, wip_blocked=norm_key in wip_blocked_keys
                        )
                    )
                    if bucket_status == "planning":
                        pending_count += 1
                    elif bucket_status == "to do" and norm_key not in active_jira_events:
                        try:
                            st = await self._get_issue_state(key)
                        except Exception:
                            st = None
                        if not st or st.get("phase") not in ("event_created", "stalled"):
                            pending_count += 1
                except Exception as e:
                    logger.warning(
                        "Jira %s: skipping malformed issue in snapshot assembly: %s",
                        issue.get("key", "?") if isinstance(issue, dict) else "?",
                        e,
                    )
        self._last_snapshot_items = items
        self._last_snapshot_pending_count = pending_count

    async def _process_planning_issue(
        self,
        issue: dict,
        *,
        comment_hydrations: int,
    ) -> int:
        """Process a single Planning issue with auto-reset, reanalyze_requested, and CAS guards."""
        if not isinstance(issue, dict) or not isinstance(issue.get("fields"), dict):
            logger.warning(
                "Jira %s: skipping malformed Planning issue (fields=%s)",
                issue.get("key", "?") if isinstance(issue, dict) else "?",
                type(issue.get("fields")).__name__ if isinstance(issue, dict) else type(issue).__name__,
            )
            return comment_hydrations
        key = issue["key"]
        if await self._is_issue_dismissed(key):
            return comment_hydrations
        state = await self._get_issue_state(key)
        needs_comments = state is None or state.get("phase") is None or (
            state.get("phase") in ("analyzed", "event_created", "stalled", "reanalyze_requested")
        )
        if needs_comments and comment_hydrations < self._MAX_COMMENT_HYDRATIONS_PER_CYCLE:
            c_block = _as_dict(_as_dict(issue.get("fields")).get("comment"))
            c_total = c_block.get("total", 0)
            c_list = c_block.get("comments") if isinstance(c_block.get("comments"), list) else []
            if isinstance(c_total, int) and not isinstance(c_total, bool) and c_total > len(c_list):
                try:
                    if await self._hydrate_comment_tail(issue):
                        comment_hydrations += 1
                except ValueError as e:
                    logger.warning("Skipping comment tail hydration for invalid key %r: %s", key, e)

        if state is not None and state.get("phase") in ("event_created", "stalled"):
            latest_analysis = self._latest_bot_comment(issue, skip_non_analysis=True)
            analysis_body = latest_analysis.get("body", "") if latest_analysis else ""
            analysis_text = (
                (
                    adf_to_markdown(analysis_body).strip()
                    if isinstance(analysis_body, dict)
                    else str(analysis_body).strip()
                )
                if latest_analysis
                else ""
            )
            bot_cid = (latest_analysis.get("id", "") if latest_analysis else "") or state.get("last_comment_id", "")
            bot_text = state.get("analysis") or analysis_text
            if bot_text:
                reset_state: dict[str, Any] = {
                    "phase": "analyzed",
                    "last_comment_id": bot_cid,
                    "analysis": redact_secrets_only(bot_text),
                }
                reset_msg = "Jira %s: moved back to Planning -- auto-reset to analyzed"
            else:
                reset_state = {"op_nonce": uuid.uuid4().hex}
                reset_msg = "Jira %s: moved back to Planning with no analysis -- resetting for fresh analysis"
            if await self._commit_issue_state(key, state.get("op_nonce"), reset_state):
                logger.info(reset_msg, key)
                state = await self._get_issue_state(key)
            else:
                return comment_hydrations

        if state is None or state.get("phase") is None:
            expected_nonce = (state or {}).get("op_nonce")
            bot_comment = self._latest_bot_comment(issue, skip_non_analysis=True)
            bot_comment_id = bot_comment.get("id", "") if bot_comment else None
            if bot_comment_id:
                bot_body = bot_comment.get("body", "")
                bot_text = (
                    adf_to_markdown(bot_body).strip()
                    if isinstance(bot_body, dict)
                    else str(bot_body).strip()
                )
                committed = await self._record_analysis(
                    key,
                    bot_comment_id,
                    bot_text,
                    expected_nonce=expected_nonce,
                    forbid_downgrade_from=("event_created", "stalled"),
                    use_cas=True,
                )
                if not committed:
                    return comment_hydrations
                state = await self._get_issue_state(key)
                logger.info(f"Jira cold-start: anchoring {key} to comment {bot_comment_id}")
            else:
                logger.info(f"Jira cold-start: no bot comment found for {key}, running fresh analysis")
            if state is None or state.get("phase") is None:
                result = await self._analyze_and_comment_guarded(
                    issue, expected_nonce=expected_nonce, bypass_backoff=False
                )
                if result:
                    await self._record_analysis(
                        key,
                        result[0],
                        result[1],
                        expected_nonce=expected_nonce,
                        forbid_downgrade_from=("event_created", "stalled"),
                        use_cas=True,
                    )
                return comment_hydrations

        if state.get("phase") == "reanalyze_requested":
            started_nonce = state.get("op_nonce")
            result = await self._analyze_and_comment_guarded(
                issue, expected_nonce=started_nonce, bypass_backoff=True
            )
            if result:
                await self._record_analysis(
                    key,
                    result[0],
                    result[1],
                    expected_nonce=started_nonce,
                    forbid_downgrade_from=("event_created", "stalled"),
                    use_cas=True,
                )
            return comment_hydrations

        if state.get("phase") == "analyzed":
            expected_nonce = state.get("op_nonce")
            last_cid = state.get("last_comment_id", "")
            if last_cid:
                try:
                    reeval_signal = await self.has_reeval_signal(issue, last_cid)
                except Exception as e:
                    logger.warning(f"Jira reeval check failed for {key}: {e}")
                    return comment_hydrations
                if reeval_signal:
                    logger.info(f"Jira reeval signal detected for {key} after comment {last_cid}")
                    result = await self._analyze_and_comment_guarded(
                        issue, expected_nonce=expected_nonce, bypass_backoff=True
                    )
                    if result:
                        await self._record_analysis(
                            key,
                            result[0],
                            result[1],
                            expected_nonce=expected_nonce,
                            forbid_downgrade_from=("event_created", "stalled"),
                            use_cas=True,
                        )
                    return comment_hydrations
                logger.debug(f"Jira reeval check for {key}: no signal (anchor={last_cid})")
            await self._commit_issue_state(
                key, expected_nonce, state, forbid_downgrade_from=("event_created", "stalled")
            )
        return comment_hydrations

    async def _reconcile_in_progress_issue(
        self,
        issue: dict,
        active_jira_events: dict[str, str],
    ) -> None:
        """Reconcile a single In Progress issue (self-heal or mark stalled; never auto-spawn)."""
        key = issue["key"]
        norm_key = key.strip().upper()
        if await self._is_issue_dismissed(key):
            return
        state = await self._get_issue_state(key)
        expected_nonce = (state or {}).get("op_nonce")
        live_eid = active_jira_events.get(norm_key)
        if state is None:
            if live_eid:
                await self._commit_issue_state(key, None, {"phase": "event_created", "event_id": live_eid})
            else:
                stalled = self._build_stalled_state(
                    None, event_id=None, close_reason="orphaned_in_progress"
                )
                await self._commit_issue_state(key, None, stalled)
            return
        phase = state.get("phase")
        if phase == "stalled":
            await self._commit_issue_state(key, expected_nonce, state)
            return
        if phase == "event_created":
            await self._reconcile_event_created(key, state, allow_duplicate_retry=False)
            return
        if live_eid:
            updated = dict(state)
            updated["phase"] = "event_created"
            updated["event_id"] = live_eid
            await self._commit_issue_state(key, expected_nonce, updated)
        else:
            stalled = self._build_stalled_state(
                state, event_id=None, close_reason="orphaned_in_progress"
            )
            await self._commit_issue_state(key, expected_nonce, stalled)

    async def poll_and_process(self) -> None:
        """Single cycle: poll In Progress -> To Do -> Planning, reconcile, spawn if WIP open, build snapshot."""
        self._last_cycle_errors = []
        self._last_cycle_attempted_keys = set()
        self._last_cycle_non_auth_failed_keys = set()
        self._last_cycle_auth_failed_keys = set()
        self._last_cycle_had_backoff_skip = False
        self._cycle_analyses_run = 0

        in_progress_issues = await self.poll_in_progress()
        todo_issues = await self.poll_todo()
        active_jira_events: dict[str, str] = {}
        if todo_issues or in_progress_issues:
            active_jira_events = await self._get_active_jira_events()

        wip_open = await self.check_flow_gate()
        wip_blocked_keys: set[str] = set()

        for issue in in_progress_issues:
            try:
                await self._reconcile_in_progress_issue(issue, active_jira_events)
            except Exception as e:
                issue_key = issue.get("key", "?") if isinstance(issue, dict) else "?"
                self._record_cycle_error(str(issue_key), e)
                logger.warning(f"Jira {issue_key}: failed to reconcile In Progress state: {e}")

        for issue in todo_issues:
            key = issue["key"]
            norm_key = key.strip().upper()
            try:
                if await self._is_issue_dismissed(key):
                    continue
                state = await self._get_issue_state(key)
                expected_nonce = (state or {}).get("op_nonce")
                live_eid = active_jira_events.get(norm_key)
                if live_eid:
                    if state is None or state.get("phase") != "event_created" or state.get("event_id") != live_eid:
                        healed = dict(state or {})
                        healed["phase"] = "event_created"
                        healed["event_id"] = live_eid
                        await self._commit_issue_state(key, expected_nonce, healed)
                    else:
                        await self._commit_issue_state(key, expected_nonce, state)
                    continue
                if state and state.get("phase") == "stalled":
                    await self._commit_issue_state(key, expected_nonce, state)
                    continue
                retrying_dup = bool(state and state.get("duplicate_retried"))
                recovering_event_id: str | None = None
                if state and state.get("phase") == "event_created":
                    allow_retry, recovering_event_id = await self._reconcile_event_created(
                        key, state, allow_duplicate_retry=True
                    )
                    if not allow_retry:
                        continue
                    retrying_dup = True
                if (
                    retrying_dup
                    and state
                    and state.get("phase") == "analyzed"
                    and int(state.get("plan_failures", 0)) >= self._MAX_RECOVERY_PLAN_FAILURES
                ):
                    logger.debug(f"Jira {key}: duplicate recovery plan retries exhausted -- staying parked")
                    continue
            except Exception as e:
                self._record_cycle_error(str(key), e)
                logger.warning(f"Jira {key}: failed to inspect Redis state: {e}")
                continue

            if not wip_open:
                wip_blocked_keys.add(norm_key)
                continue
            if not await self.check_flow_gate():
                logger.info("Jira flow gate closed mid-cycle -- deferring remaining event creation")
                wip_open = False
                wip_blocked_keys.add(norm_key)
                continue

            expected_nonce = (state or {}).get("op_nonce")
            analyzed_state_written = bool(state and state.get("phase") == "analyzed")
            current_analysis = state.get("analysis", "") if state else ""
            event_created_ok = False
            try:
                jira_content = format_jira_for_llm(issue)
                analysis_text = current_analysis
                if not analysis_text:
                    analysis_text = self._find_bot_comment_text(issue)
                if not analysis_text and not self._can_claim_analysis_slot(key):
                    continue
                if recovering_event_id:
                    logger.info(
                        f"Jira {key}: recovering from prior duplicate-closed event "
                        f"{recovering_event_id} (1-shot retry)"
                    )
                    if current_analysis:
                        claim_state = {
                            **(state or {}),
                            "phase": "analyzed",
                            "duplicate_retried": True,
                        }
                        if not await self._commit_issue_state(key, expected_nonce, claim_state):
                            continue
                        analyzed_state_written = True
                    else:
                        claim_state = {**(state or {}), "duplicate_retried": True}
                        if not await self._commit_issue_state(key, expected_nonce, claim_state):
                            continue
                if not analysis_text:
                    if not self._claim_analysis_slot(key):
                        continue
                    self._mark_issue_attempted(key)
                    system_prompt = await self._resolve_system_prompt(issue)
                    try:
                        analysis_text = redact_secrets_only(
                            await self._run_claude_analysis(jira_content, system_prompt)
                        )
                    except Exception:
                        self._record_analysis_failure(key)
                        raise
                    self._clear_analysis_backoff(key)
                    committed = await self._record_analysis(
                        key,
                        state.get("last_comment_id", "") if state else "",
                        analysis_text,
                        duplicate_retried=retrying_dup,
                        expected_nonce=expected_nonce,
                        forbid_downgrade_from=() if recovering_event_id else ("event_created", "stalled"),
                        use_cas=True,
                    )
                    if not committed:
                        continue
                    analyzed_state_written = True
                    current_analysis = analysis_text
                else:
                    self._mark_issue_attempted(key)
                safe_analysis = sanitize_untrusted_block(
                    strip_all_xml_tags(str(analysis_text or "")[:64000]), max_len=16000
                )
                plan_yaml = await self._run_brain_plan(jira_content, safe_analysis)
                if not await self._can_proceed_with_op(
                    key,
                    expected_nonce,
                    forbid_phases=() if recovering_event_id else ("event_created", "stalled"),
                ):
                    continue
                mission_label = self._resolve_mission_label(issue)
                last_comment_id = (state or {}).get("last_comment_id", "")
                capped_analysis = (
                    self._cap_utf8_bytes(
                        redact_secrets_only(analysis_text), self._MAX_ANALYSIS_BYTES
                    )
                    if analysis_text
                    else ""
                )
                if retrying_dup and analyzed_state_written:
                    preclaim: dict[str, Any] = {
                        "phase": "event_created",
                        "event_id": "",
                        "duplicate_retried": True,
                    }
                    if capped_analysis:
                        preclaim["analysis"] = capped_analysis
                    if last_comment_id:
                        preclaim["last_comment_id"] = last_comment_id
                    if expected_nonce is not None:
                        preclaim["op_nonce"] = expected_nonce
                    if not await self._commit_issue_state(key, expected_nonce, preclaim):
                        continue
                event_id = await self.create_jira_event(issue, plan_yaml, mission_label=mission_label)
                event_created_ok = True
                new_state: dict[str, Any] = {"phase": "event_created", "event_id": event_id}
                if capped_analysis:
                    new_state["analysis"] = capped_analysis
                if last_comment_id:
                    new_state["last_comment_id"] = last_comment_id
                if retrying_dup:
                    new_state["duplicate_retried"] = True
                if expected_nonce is not None:
                    new_state["op_nonce"] = expected_nonce
                if await self._commit_issue_state(key, expected_nonce, new_state):
                    active_jira_events[norm_key] = event_id
                else:
                    logger.warning(
                        "Jira %s: post-create state commit aborted (superseded/dismissed); orphaned event_id=%s",
                        key,
                        event_id,
                    )
            except Exception as e:
                self._record_cycle_error(str(key), e)
                logger.warning(f"Jira event creation failed for {key}: {e}")
                if retrying_dup and analyzed_state_written and not event_created_ok:
                    try:
                        failures = int((state or {}).get("plan_failures", 0)) + 1
                        failed_state: dict[str, Any] = {
                            "phase": "analyzed",
                            "last_comment_id": (state or {}).get("last_comment_id", ""),
                            "duplicate_retried": True,
                            "plan_failures": failures,
                        }
                        if expected_nonce is not None:
                            failed_state["op_nonce"] = expected_nonce
                        if current_analysis:
                            failed_state["analysis"] = self._cap_utf8_bytes(
                                redact_secrets_only(current_analysis), self._MAX_ANALYSIS_BYTES
                            )
                        await self._commit_issue_state(key, expected_nonce, failed_state)
                    except Exception as state_err:
                        logger.warning(f"Jira {key}: failed to record recovery plan failure count: {state_err}")

        planning_issues = await self.poll_planning()
        logger.debug(
            f"Jira In Progress issues: {len(in_progress_issues)}, "
            f"To Do issues: {len(todo_issues)}, Planning issues: {len(planning_issues)}"
        )
        comment_hydrations = 0
        for issue in planning_issues:
            try:
                comment_hydrations = await self._process_planning_issue(
                    issue,
                    comment_hydrations=comment_hydrations,
                )
            except Exception as e:
                issue_key = issue.get("key", "?") if isinstance(issue, dict) else "?"
                self._record_cycle_error(str(issue_key), e)
                logger.warning(
                    "Jira %s: failed to process Planning issue: %s",
                    issue_key,
                    e,
                )

        await self._assemble_snapshot(
            planning_issues,
            todo_issues,
            in_progress_issues,
            active_jira_events=active_jira_events,
            wip_blocked_keys=wip_blocked_keys,
        )
