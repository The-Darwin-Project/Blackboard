# BlackBoard/src/agents/jenkins_observer.py
# @ai-rules:
# 1. [Pattern]: Poll-driven event creation — _drain_once() fires every poll interval,
#    checks Jenkins for failed/missing/unstable CI gating jobs, triages with gemini-helium.
#    Phases are split into named helpers (_poll_and_stage, _recheck_and_filter,
#    _consolidate_floods, _process_candidates) -- mirrors Aligner._drain_once's structure.
# 2. [Pattern]: TimeKeeper lifecycle — start()/stop() own an asyncio.Task running _poll_loop().
# 3. [Constraint]: AIR GAP: No Brain logic. Creates events via blackboard, never routes agents.
# 4. [Pattern]: pending_count is an in-memory property updated at drain cycle start/end.
# 5. [Pattern]: Service naming: {job_name} (pending-queue key). Board-wide outage uses
#    view-outage:{view} as key with result=BOARD_RED. Outage hysteresis uses Schmitt trigger
#    (>70% trigger, <50% recovery) and metadata fingerprinting to prevent storm loops.
# 6. [Pattern]: Lazy skills fetch with 5-min TTL (mirrors headhunter_github._load_issue_triage_instruction).
# 7. [Pattern]: Dry-run default — JENKINS_OBSERVER_DRY_RUN=true logs evidence but skips create_event.
# 8. [Pattern]: Dedup tuple includes waiting_approval (deliberate improvement over Aligner).
# 9. [Pattern]: Flood consolidation merges whole group into ONE event (Aligner pattern).
# 10. [Pattern]: LLM adapter uses the shared `.llm.create_adapter("gemini", ...)` factory
#     (same as Aligner/Headhunter) -- never construct GeminiAdapter directly.
# 11. [Constraint]: Untrusted Jenkins console-log content must be passed through
#     _sanitize_console_tail() before it reaches an LLM prompt (prompt-injection guard).
# 12. [Constraint]: Jenkins build parameters must be passed through
#     _redact_build_parameters() before entering ci_context -- they routinely carry
#     credentials and ci_context is served by GET /queue/{event_id} with no dedicated auth.
# 13. [Constraint]: LLM triage output (from _parse_triage_response) must be passed through
#     _validate_triage_entry() -- it is untrusted (LLM-generated from an attacker-influenceable
#     Jenkins console log) and flows into the Brain/FRIDAY prompt via llm/prompt.py. job_name
#     is newline-stripped here but deliberately left HTML-unescaped -- see rule #17.
# 14. [Constraint]: console_tail must be passed through _prepare_console_tail() which owns
#     the security-invariant order: redact -> strip pipeline noise -> slice -> sanitize.
#     _strip_pipeline_annotations is defined in the adapter (wire-format knowledge) but
#     called here (agents -> adapters is the correct hexagonal direction).
# 15. [Pattern]: _poll_and_stage() only stages jobs whose Jenkins `result` is in the
#     operator-configured JENKINS_OBSERVER_TRIGGER_STATES set (default
#     FAILURE,UNSTABLE,ABORTED,MISSING -- matches the prior hardcoded behavior for
#     backward compatibility). A job with result=None but a build_number is in-progress and
#     must not be staged as a failure signal (filtered out before the trigger-state check).
#     `result is None` (no build at all) maps to the "MISSING" sentinel -- see
#     _is_triggering_result().
# 16. [Pattern]: Maintainer escalation list from JENKINS_OBSERVER_MAINTAINERS env CSV,
#     injected into ci_context.maintainer matching Headhunter's static-source shape.
# 17. [Constraint]: LLM narrative analysis (from _parse_triage_response) must be passed
#     through _validate_analysis() -- same untrusted-output threat model as
#     _validate_triage_entry (constraint #13): redact_pii -> _redact_secrets_in_text ->
#     _sanitize_console_tail -> strip newlines, then hard length/list caps, before it can
#     reach ci_context["analysis"]. Deliberately NOT html.escape()'d here: this same text
#     also flows unescaped into non-HTML sinks (EventEvidence.display_text, Slack,
#     llm/prompt.py's second-hop prompt) -- escaping it here would double-encode/garble
#     those. event_markdown.py's rehype-raw markdown sink is the one consumer that needs
#     HTML entities, so IT owns the html.escape() call, applied uniformly to every
#     externally/LLM-derived field at render time (see event_markdown.py rule #4).
# 18. [Pattern]: Narrative analysis is feature-flagged via JENKINS_OBSERVER_ANALYSIS_ENABLED
#     (default true, accepts "true"/"1"/"yes" case-insensitive). The flag is read once at
#     JenkinsObserver.__init__ -- flipping it requires `helm upgrade` + pod restart, it is
#     NOT an instant kill-switch. When disabled, _build_triage_prompt() omits the narrative
#     instructions entirely (no request, no extra output tokens), and any analysis lives
#     inside the existing triage try/except -- any failure logs and falls back to the terse
#     (pre-Phase-1) evidence, never blocks event creation.
# 19. [Pattern]: escalation_flag:jenkins lifecycle -- set by report_incident (handlers_dispatch)
#     after the Brain escalates, cleared by Nightwatcher after the incident is filed, and by
#     this observer on recovery (_service_key / _flood_service_key / _outage_service_key are
#     the ONLY place flag keys are built -- writer and clearer must agree). The lazy prune in
#     _is_duplicate_or_escalated() only drops a flag whose event is gone/closed AND that has
#     no staged/in-flight Nightwatcher escalation (has_staged_escalation); otherwise the flag
#     is still legitimately suppressing duplicate incidents. Never prune on event status alone.
# 20. [Pattern]: TTL-bounded incident suppression gating (darwin:escalation:incident:jenkins:*)
#     and SUCCESS recovery clear: _clear_flag_if_present() and _clear_recovered_group_flags()
#     always best-effort clear suppression + 7-day origin binding even when no flag/suppression
#     remains so expired bindings cannot be re-armed on close_event.
"""
JenkinsObserver: CI gating reconciliation daemon.

Polls Jenkins for failed/missing gating jobs, triages with gemini-helium,
creates events with source="aligner" + subject_type="ci_gating" for FRIDAY.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import hashlib
import json
import logging
import math
import os
import re
import time
from typing import TYPE_CHECKING, Any, Optional

import httpx

if TYPE_CHECKING:
    from ..adapters.jenkins import JenkinsAdapter, JobResult, ViewScanResult
    from ..state.blackboard import BlackboardState

from ..adapters.jenkins import _strip_pipeline_annotations
from ..models import CIAnalysis, EventEvidence
from ..skills_catalog import download_skill_md
from ..state.wip_meta import fetch_active_events_meta, is_automated_wip_event
from ..utils.jira_context import is_valid_jira_key
from ..utils.pii_redaction import redact_pii
from ..utils.prompt_sanitize import _CALL_TAG_RE

logger = logging.getLogger(__name__)

_DEDUP_STATUSES = ("new", "active", "deferred", "waiting_approval")

# Outage Schmitt trigger hysteresis thresholds and floors (VMER-2395)
_OUTAGE_TRIGGER_RATIO = 0.70
_OUTAGE_RECOVERY_RATIO = 0.50
_OUTAGE_MIN_ACTIVE_FLOOR = 3
_OUTAGE_MIN_FAILING_FLOOR = 3

# Max read->evaluate->clear passes when lazily pruning escalation flags (scoped field, then
# legacy unscoped field, plus headroom for a lost CAS). Exhausting it fails closed.
_FLAG_PRUNE_MAX_PASSES = 4


def _service_key(job_name: str, version: str = "") -> str:
    """Per-job service key (escalation-flag HASH key suffix): '{job}|{version}', or '{job}'
    when the version is empty. Single source of truth for writer, recovery and dedup."""
    return f"{job_name}|{version}" if version else job_name


def _flood_service_key(version: str) -> str:
    """Service key for a consolidated flood event of one version."""
    return f"ci-gating-flood|{version}"


def _outage_service_key(view: str) -> str:
    """Service key for a board-wide outage event on one view."""
    return f"ci-gating-outage|{view}"

# Sentinel keys for _view_unhealthy -- neither is a real Jenkins view name.
# Both exist because view_unhealthy defaults to healthy (any() over an empty/
# unset dict is False), so every path that skips per-view scanning must
# explicitly opt in to "unhealthy" or the CI-gating-dark condition is masked.
# NOTE: if you ever iterate _view_unhealthy.items() for per-view logging/metrics,
# filter these out -- they are not views.
_VIEWS_UNCONFIGURED_KEY = "__no_views_configured__"
# Set in _drain_once() while self._adapter is None/disabled (missing Jenkins
# config, or circuit breaker open) -- cleared once the adapter is usable again
# so _poll_and_stage() can recompute real per-view health.
_ADAPTER_UNAVAILABLE_KEY = "__adapter_unavailable__"
# Set in __init__() when JENKINS_OBSERVER_TRIGGER_STATES resolves to an empty
# set (unset default is fine -- this only fires on an explicit empty/blank/
# comma-only override) -- _is_triggering_result() would otherwise return False
# for every result, silently disabling all CI-gating triggering.
_TRIGGER_STATES_UNCONFIGURED_KEY = "__no_trigger_states_configured__"

# Bounds on the one-time legacy pipe-key migration in start() -- this runs on
# the app's critical startup path (awaited before the readiness probe), so it
# must never be allowed to scale with an unbounded backlog.
_LEGACY_MIGRATION_LIMIT = 500
_LEGACY_MIGRATION_TIMEOUT = 10.0  # seconds

_FALLBACK_SI = (
    "You are a CI gating triage assistant. Classify Jenkins job failures as "
    "infrastructure (flaky infra, cluster issues), test (real test failures), "
    "or product (genuine product bugs). Recommend: restart, investigate, or escalate."
)

_FENCE_BREAK = re.compile(r"```")


def _sanitize_console_tail(text: str) -> str:
    """Strip fence-breaking sequences from untrusted Jenkins console log content
    before it is embedded in an LLM prompt (prompt-injection guard)."""
    return _FENCE_BREAK.sub("'''", text) if text else text


_SECRET_PARAM_PATTERN = re.compile(
    r"(token|secret|password|passwd|pwd|key|credential|auth)", re.IGNORECASE
)
_REDACTED = "***REDACTED***"


def _redact_build_parameters(params: dict[str, str]) -> dict[str, str]:
    """Redact Jenkins build parameter values whose name looks secret-bearing.

    Build parameters are build-author controlled and routinely carry credentials
    (API tokens, passwords). ci_context is served via GET /queue/{event_id} with no
    dedicated auth on this route, so raw params must never reach it.
    """
    return {
        name: _REDACTED if _SECRET_PARAM_PATTERN.search(name) else value
        for name, value in params.items()
    }


# key=value / key: value pairs where the key looks secret-bearing (e.g. "TOKEN=abc123",
# "password: hunter2", 'token: 'abc'', '"password": "hunter2"') -- covers the common ways
# CI logs and JSON blobs leak credentials inline. The key may be quoted (JSON) or bare, and
# the value may be double-quoted, single-quoted, or a bare run of non-whitespace/delimiter
# characters. `[:=]` covers both "key: value" and "key=value" separators.
_SECRET_VALUE = r"(\"[^\"]*\"|'[^']*'|[^\s,}\]\"']+)"
_ANSI_CSI_SEQUENCE = r"(?:\x1b\[[0-9;]*m)+"
_SECRET_TEXT_PATTERN = re.compile(
    r"(?im)(\"?(?:token|secret|password|passwd|pwd|api[_-]?key|access[_-]?key|"
    r"private[_-]?key|secret[_-]?key|key|credential|authorization)\"?"
    r"(?:\s*:\s*|\s*=+\s*|" + _ANSI_CSI_SEQUENCE + r"))" + _SECRET_VALUE
)
_BEARER_TEXT_PATTERN = re.compile(
    r"(?i)(bearer(?:\s+|=+|" + _ANSI_CSI_SEQUENCE + r"))" + _SECRET_VALUE
)


def _redact_match(m: "re.Match") -> str:
    """Replace a secret-pattern match, preserving surrounding quotes on the value if any
    (so `password: "hunter2"` becomes `password: "***REDACTED***"`, not `password: "` +
    `***REDACTED***` with the closing quote left dangling)."""
    prefix, value = m.group(1), m.group(2)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
        quote = value[0]
        return f"{prefix}{quote}{_REDACTED}{quote}"
    return prefix + _REDACTED


def _redact_secrets_in_text(text: str) -> str:
    """Redact common inline credential patterns -- bare, single-quoted, double-quoted, or
    JSON-style -- from untrusted free-text Jenkins console log content before it enters
    ci_context (same exposure vector as _redact_build_parameters, but for unstructured log
    text rather than a params dict).

    Bearer-token redaction MUST run before the generic key[:=]value pass -- otherwise
    "Authorization: Bearer <token>" matches the generic pattern first (key="Authorization",
    value="Bearer") and redacts only the literal word "Bearer", leaving the actual token
    in the text.
    """
    if not text:
        return text
    text = _BEARER_TEXT_PATTERN.sub(_redact_match, text)
    text = _SECRET_TEXT_PATTERN.sub(_redact_match, text)
    return text


def _prepare_console_tail(raw: str) -> str:
    """Redact -> strip pipeline noise -> slice.  Order is a security invariant.

    The adapter returns a decoded byte-windowed raw tail; this helper owns the
    production sequencing that closes the pre-strip-window secret leak (HIGH).
    Importing _strip_pipeline_annotations from the adapter is the correct
    hexagonal direction (agents -> adapters); the adapter never imports back.
    """
    if not raw:
        return ""
    redacted = _redact_secrets_in_text(raw)
    stripped = _strip_pipeline_annotations(redacted)
    sliced = stripped[-3000:] if len(stripped) > 3000 else stripped
    return _sanitize_console_tail(sliced)


_VALID_TRIAGE_CLASSIFICATIONS = frozenset({"infrastructure", "test", "product"})
_VALID_TRIAGE_ACTIONS = frozenset({"restart", "investigate", "escalate"})

_TRIAGE_ENTRY_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "job_name": {"type": "STRING"},
        "classification": {
            "type": "STRING",
            "enum": sorted(_VALID_TRIAGE_CLASSIFICATIONS),
        },
        "confidence": {"type": "NUMBER"},
        "recommended_action": {
            "type": "STRING",
            "enum": sorted(_VALID_TRIAGE_ACTIONS),
        },
    },
    "required": ["job_name", "classification", "confidence", "recommended_action"],
}

_ANALYSIS_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING"},
        "probable_cause": {"type": "STRING"},
        "signals": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
        },
        "suggested_next_step": {"type": "STRING"},
        "confidence": {"type": "NUMBER"},
    },
    "required": ["summary", "probable_cause", "signals", "suggested_next_step", "confidence"],
}

_TRIAGE_ONLY_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "triage": {
            "type": "ARRAY",
            "items": _TRIAGE_ENTRY_SCHEMA,
        },
    },
    "required": ["triage"],
}

_TRIAGE_WITH_ANALYSIS_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "triage": {
            "type": "ARRAY",
            "items": _TRIAGE_ENTRY_SCHEMA,
        },
        "analysis": _ANALYSIS_SCHEMA,
    },
    "required": ["triage"],
}

_JOB_METADATA_KEEP_KEYS = frozenset({
    "version", "type", "name", "factory", "owner", "team", "tier",
})


def _parse_job_metadata(params: dict) -> dict:
    """Parse the JOB_METADATA JSON parameter into a clean subset.

    Returns empty dict on missing/invalid/non-dict content. Keeps only the
    useful fields (version, type, name, factory, owner, team, tier, labels[:20]).
    """
    raw = params.get("JOB_METADATA")
    if not raw or not isinstance(raw, str):
        return {}
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, RecursionError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    result = {k: v for k, v in data.items() if k in _JOB_METADATA_KEEP_KEYS}
    labels = data.get("labels")
    if isinstance(labels, list):
        result["labels"] = labels[:20]
    return result


def _clamp_confidence(value: object, default: float = 0.0) -> float:
    """Coerce untrusted confidence input to a float in [0, 1], defaulting to
    `default` on non-numeric input.

    NaN is explicitly rejected: `float("NaN")` parses successfully (valid JSON
    number literal), and NaN compares False to every bound, so an unguarded
    `max(0.0, min(1.0, nan))` silently promotes it to 1.0 -- the opposite of
    the intended fail-safe default. Shared by _validate_triage_entry and
    _validate_analysis (same duplicated clamp logic, same untrusted input).
    """
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(confidence):
        return default
    return max(0.0, min(1.0, confidence))


def _strip_newlines(text: str) -> str:
    """Collapse newlines to spaces. Applied to every free-text field that can reach
    event_markdown.py's line-oriented markdown sink -- html.escape() (applied at that
    render boundary) does not touch '\\n'/'\\r', so an unstripped multi-line value could
    otherwise forge markdown structure (e.g. fake '#' headers) with no '<'/'>' needed."""
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def _validate_triage_entry(entry: object) -> Optional[dict]:
    """Validate + normalize one LLM triage entry before it can reach ci_context and,
    downstream, the Brain/FRIDAY triage prompt (build_event_header in llm/prompt.py).

    LLM output is untrusted -- classification/recommended_action are enum-checked and
    confidence is clamped to a float in [0, 1], so no attacker-controlled free text
    (e.g. injected via a Jenkins console log) survives into the second-hop prompt.
    Unrecognized/extra fields (failed_leaves, owner, component, ...) are dropped since
    nothing downstream consumes them. job_name is free text: newline-stripped here (see
    _strip_newlines) and length-capped, but deliberately left HTML-unescaped -- see
    rule #17 above.
    """
    if not isinstance(entry, dict):
        return None

    classification = str(entry.get("classification", "")).strip().lower()
    if classification not in _VALID_TRIAGE_CLASSIFICATIONS:
        classification = "unknown"

    confidence = _clamp_confidence(entry.get("confidence", 0.0))

    recommended_action = str(entry.get("recommended_action", "")).strip().lower()
    if recommended_action not in _VALID_TRIAGE_ACTIONS:
        recommended_action = "investigate"

    job_name = _CALL_TAG_RE.sub(
        "[call:",
        _strip_newlines(_redact_secrets_in_text(redact_pii(str(entry.get("job_name", ""))))),
    )[:200]

    return {
        "job_name": job_name,
        "classification": classification,
        "confidence": confidence,
        "recommended_action": recommended_action,
    }


_ANALYSIS_SUMMARY_MAX = 500
_ANALYSIS_PROBABLE_CAUSE_MAX = 1000
_ANALYSIS_NEXT_STEP_MAX = 300
_ANALYSIS_SIGNALS_MAX = 10
_ANALYSIS_SIGNAL_MAX = 200
_ANALYSIS_SUMMARY_DISPLAY_MAX = 160


def _sanitize_analysis_text(value: object, max_len: int) -> str:
    """Untrusted-LLM-narrative text pipeline: redact PII -> redact secrets ->
    sanitize (fence-break guard) -> strip newlines -> cap length. Mirrors the
    order used for console_tail in _prepare_console_tail (security invariant:
    redact before any truncation so a straddling secret can't survive a cut).

    Newline-stripping runs last, before the length cap, so a multi-line LLM
    narrative can't forge markdown structure (fake headers/list items) once this
    text reaches event_markdown.py. Deliberately does NOT html.escape() -- this
    text also flows unescaped into non-HTML sinks (EventEvidence.display_text,
    Slack, llm/prompt.py's second-hop prompt); html-escaping it here would
    double-encode/garble those. event_markdown.py owns the html.escape() call for
    its rehype-raw markdown sink (see event_markdown.py rule #4) -- this pipeline
    only needs to guarantee clean, single-line, secret-free text reaches it.
    """
    text = str(value) if value is not None else ""
    text = redact_pii(text)
    text = _redact_secrets_in_text(text)
    text = _sanitize_console_tail(text)
    text = _strip_newlines(text)
    text = _CALL_TAG_RE.sub("[call:", text)
    return text[:max_len]


def _validate_analysis(obj: object) -> Optional[dict]:
    """Validate + normalize the LLM's narrative analysis object before it can
    reach ci_context["analysis"] and, downstream, the Brain/FRIDAY prompt.

    Same untrusted-output threat model as _validate_triage_entry (the narrative
    derives from attacker-influenceable Jenkins console logs): every string
    field is redacted, HTML-escaped, and capped; confidence is clamped to
    [0, 1]; signals are capped in count and per-item length; unknown keys are
    dropped by constructing through the typed CIAnalysis model.
    """
    if not isinstance(obj, dict):
        return None

    summary = _sanitize_analysis_text(obj.get("summary", ""), _ANALYSIS_SUMMARY_MAX)
    probable_cause = _sanitize_analysis_text(obj.get("probable_cause", ""), _ANALYSIS_PROBABLE_CAUSE_MAX)
    suggested_next_step = _sanitize_analysis_text(obj.get("suggested_next_step", ""), _ANALYSIS_NEXT_STEP_MAX)

    raw_signals = obj.get("signals", [])
    signals: list[str] = []
    if isinstance(raw_signals, list):
        for s in raw_signals[:_ANALYSIS_SIGNALS_MAX]:
            cleaned = _sanitize_analysis_text(s, _ANALYSIS_SIGNAL_MAX)
            if cleaned:
                signals.append(cleaned)

    confidence = _clamp_confidence(obj.get("confidence", 0.0))

    analysis = CIAnalysis(
        summary=summary,
        probable_cause=probable_cause,
        suggested_next_step=suggested_next_step,
        signals=signals,
        confidence=confidence,
    )
    return analysis.model_dump()


_TRUTHY_ENV_VALUES = ("true", "1", "yes")


def _env_flag(name: str, default: str = "true") -> bool:
    """Parse a boolean-ish env var, accepting common truthy spellings
    ('true', '1', 'yes', case-insensitive). A strict `== "true"` comparison
    silently treats GitOps-overlay-common spellings like "1"/"yes"/"TRUE" as
    disabled -- an untested footgun for kill-switch-style flags."""
    return os.getenv(name, default).strip().lower() in _TRUTHY_ENV_VALUES


class JenkinsObserver:
    """CI gating reconciliation daemon — mirrors Aligner poll pattern."""

    def __init__(
        self,
        blackboard: "BlackboardState",
        jenkins_adapter: Optional["JenkinsAdapter"] = None,
        *,
        brain: Any = None,
    ):
        self.blackboard = blackboard
        self._adapter = jenkins_adapter
        self.brain = brain
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._pending_count: int = 0

        self._poll_interval = int(os.getenv("JENKINS_OBSERVER_POLL_INTERVAL", "300"))
        self._startup_delay = int(os.getenv("JENKINS_OBSERVER_STARTUP_DELAY", "180"))
        self._dwell_seconds = float(os.getenv("JENKINS_OBSERVER_DWELL_SECONDS", "60"))
        self._flood_threshold = int(os.getenv("JENKINS_OBSERVER_FLOOD_THRESHOLD", "3"))
        self._dry_run = os.getenv("JENKINS_OBSERVER_DRY_RUN", "true").lower() == "true"
        self._wip_cap = int(os.getenv("MAX_ACTIVE_EVENTS", "20"))
        self._wip_counter: Any = None
        self._views = [
            v.strip() for v in os.getenv("JENKINS_OBSERVER_VIEWS", "").split(",") if v.strip()
        ]
        self._recency_hours = float(os.getenv("JENKINS_OBSERVER_RECENCY_HOURS", "72"))

        self._view_unhealthy: dict[str, bool] = {}

        _default_trigger_states = "FAILURE,UNSTABLE,ABORTED,MISSING"
        self._trigger_states: set[str] = {
            s.strip().upper()
            for s in os.getenv("JENKINS_OBSERVER_TRIGGER_STATES", _default_trigger_states).split(",")
            if s.strip()
        }
        if not self._trigger_states:
            logger.error(
                "JenkinsObserver: JENKINS_OBSERVER_TRIGGER_STATES resolved to an "
                "empty set (empty, whitespace-only, or comma-only override) -- "
                "no Jenkins result will ever trigger CI-gating staging. Marking "
                "unhealthy."
            )
            self._view_unhealthy[_TRIGGER_STATES_UNCONFIGURED_KEY] = True

        self._analysis_enabled = _env_flag("JENKINS_OBSERVER_ANALYSIS_ENABLED")
        logger.info(
            "JenkinsObserver: narrative analysis %s (JENKINS_OBSERVER_ANALYSIS_ENABLED)",
            "enabled" if self._analysis_enabled else "disabled",
        )

        self._skills_si: str = _FALLBACK_SI
        self._skills_loaded_at: float = 0.0
        self._skills_ttl: float = 300.0  # 5 minutes

        self._llm_adapter = None

    @property
    def pending_count(self) -> int:
        """In-memory pending count updated each drain cycle."""
        return self._pending_count

    @property
    def breaker_open(self) -> bool:
        """Circuit breaker state from the Jenkins adapter."""
        if self._adapter:
            return self._adapter.breaker_open
        return False

    @property
    def view_unhealthy(self) -> bool:
        """True if any configured view returned 404 on last scan."""
        return any(self._view_unhealthy.values())

    async def start(self) -> None:
        """Start the poll loop task. Migrates a bounded batch of legacy pipe-key
        entries on first start (capped by count and wall-clock time so a large
        backlog cannot delay pod readiness past the probe timeout)."""
        if self._running:
            return
        self._running = True
        try:
            await asyncio.wait_for(
                self._migrate_legacy_pipe_keys(), timeout=_LEGACY_MIGRATION_TIMEOUT
            )
        except asyncio.TimeoutError:
            logger.warning(
                "JenkinsObserver: pipe-key cutover exceeded %.0fs timeout, "
                "remaining legacy entries will be retried on next start",
                _LEGACY_MIGRATION_TIMEOUT,
            )
        except Exception as e:
            logger.warning("JenkinsObserver: pipe-key cutover failed (%s), continuing", e)

        self._task = asyncio.create_task(self._poll_loop())
        logger.info(
            "JenkinsObserver started (interval=%ds, dwell=%ds, views=%s, dry_run=%s, trigger_states=%s)",
            self._poll_interval, self._dwell_seconds, self._views, self._dry_run, self._trigger_states,
        )

    async def _migrate_legacy_pipe_keys(self) -> None:
        """Pipe-key cutover: commit up to _LEGACY_MIGRATION_LIMIT legacy
        {job}|{version} keys left from a prior format. Bounded by count so this
        one-time migration cannot grow unboundedly with the pending queue size."""
        members = await self.blackboard.redis.zrange(
            self.blackboard.JENKINS_PENDING, 0, _LEGACY_MIGRATION_LIMIT - 1
        )
        for item in members:
            # zrange may return tuples (member, score) or bytes/str depending on withscores
            if isinstance(item, tuple):
                member = item[0]
            else:
                member = item
            if isinstance(member, bytes):
                member = member.decode("utf-8")
            if "|" in member:
                await self.blackboard.commit_jenkins_signal(member)
                logger.info("JenkinsObserver: migrated legacy pipe-key %s", member)

    async def stop(self) -> None:
        """Stop the poll loop task."""
        if not self._running:
            return
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._adapter:
            await self._adapter.close()

    async def _poll_loop(self) -> None:
        """Periodic drain loop with startup delay."""
        await asyncio.sleep(self._startup_delay)
        while self._running:
            try:
                await self._drain_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("JenkinsObserver: drain cycle failed, continuing")
            await asyncio.sleep(self._poll_interval)

    async def _ensure_skills_loaded(self) -> None:
        """Lazy-fetch Skills Catalog SKILL.md texts from ZIP downloads. Never raises."""
        if time.time() - self._skills_loaded_at < self._skills_ttl:
            return
        catalog_url = os.getenv("SKILLS_CATALOG_URL", "").strip().rstrip("/")
        skills_csv = os.getenv("SKILLS_CATALOG_SKILLS", "")
        if not catalog_url or re.fullmatch(r"[a-zA-Z][a-zA-Z0-9+.-]*:", catalog_url):
            self._skills_loaded_at = time.time()
            return

        slugs = [s.strip() for s in skills_csv.split(",") if s.strip()]
        if not slugs:
            self._skills_loaded_at = time.time()
            return

        parts: list[str] = []
        async with httpx.AsyncClient(timeout=10, verify=False) as client:
            for slug in slugs:
                try:
                    resp = await client.get(f"{catalog_url}/api/v1/skills/{slug}/download")
                    if resp.status_code != 200:
                        logger.warning("JenkinsObserver: Catalog slug '%s' returned %s", slug, resp.status_code)
                        continue
                    md = download_skill_md(resp.content, slug)
                    if md:
                        parts.append(_sanitize_console_tail(md[:10000]))
                    else:
                        logger.warning("JenkinsObserver: No SKILL.md in ZIP for slug '%s'", slug)
                except Exception as e:
                    logger.warning("JenkinsObserver: Catalog fetch failed for slug '%s' (%s)", slug, e)
        safe_log_url = (
            re.sub(r"://[^/]+@", "://", catalog_url.split("#", 1)[0].split("?", 1)[0])
            .replace("\r", "")
            .replace("\n", "")
        )
        if parts:
            self._skills_si = "\n\n---\n\n".join(parts)
            logger.info(
                "JenkinsObserver: Loaded %d/%d catalog skill(s) from %s",
                len(parts),
                len(slugs),
                safe_log_url,
            )
        else:
            logger.warning(
                "JenkinsObserver: Loaded 0/%d catalog skill(s) from %s; retaining prior/fallback SI",
                len(slugs),
                safe_log_url,
            )
        self._skills_loaded_at = time.time()

    async def _get_llm_adapter(self):
        """Lazy-load a Gemini adapter via the shared factory for gemini-helium triage."""
        if self._llm_adapter is None:
            from .llm import create_adapter
            project = os.getenv("GCP_PROJECT")
            location = os.getenv("GCP_LOCATION", "global")
            model = os.getenv("LLM_MODEL_JENKINS_OBSERVER", "gemini-helium")
            self._llm_adapter = create_adapter("gemini", project, location, model)
        return self._llm_adapter

    def set_wip_counter(self, counter: Callable[..., Awaitable[int]] | None) -> None:
        """Inject global WIP counter (e.g. Brain.count_global_wip)."""
        self._wip_counter = counter

    async def _local_count_wip(self) -> int:
        meta_map = await fetch_active_events_meta(self.blackboard)
        return sum(1 for meta in meta_map.values() if is_automated_wip_event(meta, include_new=True))

    async def _get_wip_headroom(self) -> int:
        """Query current WIP usage and return available headroom."""
        if self._wip_counter is not None:
            try:
                wip_used = await self._wip_counter(include_new=True)
                return max(0, self._wip_cap - wip_used)
            except Exception as e:
                logger.warning(
                    "Injected WIP counter failed in JenkinsObserver._get_wip_headroom, falling back to local: %s",
                    e,
                )
        try:
            wip_used = await self._local_count_wip()
            return max(0, self._wip_cap - wip_used)
        except Exception as e:
            logger.warning("Failed to query WIP headroom: %s (defaulting to 5)", e)
            return 5

    async def _drain_once(self) -> None:
        """Single drain cycle: poll → stage → dwell → triage → create.

        Delegates to phase helpers (mirrors Aligner._drain_once's structure) so each
        phase can be reasoned about and tested independently.
        """
        await self._ensure_skills_loaded()

        if not self._adapter or not self._adapter.enabled():
            logger.error(
                "JenkinsObserver: adapter %s -- CI gating discovery is completely "
                "dark. Marking unhealthy.",
                "not configured" if not self._adapter else "disabled (breaker open?)",
            )
            self._view_unhealthy[_ADAPTER_UNAVAILABLE_KEY] = True
            return
        # Adapter is back up -- let _poll_and_stage() recompute real per-view health
        # instead of leaving this sentinel stuck true from a since-recovered outage.
        self._view_unhealthy.pop(_ADAPTER_UNAVAILABLE_KEY, None)

        await self._poll_and_stage()

        expired_keys = await self.blackboard.drain_jenkins_pending(self._dwell_seconds)
        self._pending_count = await self.blackboard.count_jenkins_pending()
        if not expired_keys:
            return

        candidates = await self._recheck_and_filter(expired_keys)
        self._pending_count = await self.blackboard.count_jenkins_pending()
        if not candidates:
            return

        groups = self._consolidate_floods(candidates)
        await self._process_candidates(groups)
        self._pending_count = await self.blackboard.count_jenkins_pending()

    def _is_triggering_result(self, result: str | None) -> bool:
        """True if a Jenkins build result should stage a CI-gating signal, per the
        operator-configured JENKINS_OBSERVER_TRIGGER_STATES set. `result is None`
        (no build at all) maps to the "MISSING" sentinel for this check."""
        return (result or "MISSING") in self._trigger_states

    def _filter_recent_active_jobs(self, jobs: list[JobResult], recency_cutoff_ms: float) -> list[JobResult]:
        """Filter out disabled/notbuilt jobs, in-progress builds, and stale builds beyond recency cutoff.
        Used symmetrically in both Phase 1 (_poll_and_stage) and Phase 2 (_recheck_and_filter)."""
        eligible = [
            j for j in (jobs or [])
            if j.color not in ("disabled", "notbuilt", "disabled_anime", "notbuilt_anime")
            and not (j.result is None and j.build_number is not None)
        ]
        return [
            j for j in eligible
            if not (j.timestamp is not None and j.timestamp < recency_cutoff_ms)
        ]

    def _eval_view_health(self, active_jobs: list[JobResult]) -> tuple[bool, list[JobResult], float]:
        completed = [j for j in active_jobs if not (j.result is None and j.build_number is not None)]
        failing = [j for j in completed if self._is_triggering_result(j.result)]
        ratio = len(failing) / len(completed) if completed else 0.0
        is_outage = (
            len(completed) >= _OUTAGE_MIN_ACTIVE_FLOOR
            and len(failing) >= _OUTAGE_MIN_FAILING_FLOOR
            and ratio > _OUTAGE_TRIGGER_RATIO
        )
        return is_outage, failing, ratio

    @staticmethod
    def _compute_outage_fingerprint(failing: list[JobResult]) -> str:
        """Compute deterministic fingerprint for an outage view."""
        job_pairs = ",".join(
            f"{j.job_name}:{j.build_number or 0}"
            for j in sorted(failing, key=lambda x: x.job_name)
        )
        pop_hash = hashlib.sha256(job_pairs.encode()).hexdigest()[:8]
        max_bn = max((j.build_number or 0) for j in failing) if failing else 0
        max_ts = max((j.timestamp or 0) for j in failing) if failing else 0
        return f"{len(failing)}:{max_bn}:{max_ts}:{pop_hash}"

    async def _poll_and_stage(self) -> None:
        """Phase 1: poll Jenkins views and stage failing/missing jobs.

        Keys are {job_name}. Board-wide-red uses view-outage:{view}.
        The observer does not classify jobs into categories -- it discovers broadly
        and lets the Brain classify from content.
        """
        if not self._views:
            logger.error(
                "JenkinsObserver: JENKINS_OBSERVER_VIEWS is empty while the observer is "
                "enabled -- CI gating discovery is completely dark. Marking unhealthy."
            )
            self._view_unhealthy[_VIEWS_UNCONFIGURED_KEY] = True
            return
        # (view, active, failing) for every view scanned OK this cycle; drives the
        # flood/outage escalation-flag recovery at the end of the poll.
        scanned: list[tuple[str, list, list]] = []
        all_views_ok = True
        for view in self._views:
            scan = await self._adapter.scan_view(view)

            if scan.status_code == 404:
                logger.error("JenkinsObserver: view %r returned 404 — marking unhealthy", view)
                self._view_unhealthy[view] = True
                all_views_ok = False
                continue
            if scan.status_code != 200 or scan.status_code is None:
                logger.warning(
                    "JenkinsObserver: view %r scan returned status %s — marking unhealthy",
                    view, scan.status_code,
                )
                self._view_unhealthy[view] = True
                all_views_ok = False
                continue
            self._view_unhealthy[view] = False

            recency_cutoff_ms = time.time() * 1000 - (self._recency_hours * 3600 * 1000)
            active = self._filter_recent_active_jobs(scan.jobs, recency_cutoff_ms)
            is_outage, failing, ratio = self._eval_view_health(active)
            scanned.append((view, active, failing))

            last_fp = await self.blackboard.get_jenkins_last_outage_fingerprint(view)
            in_outage = is_outage or (
                last_fp is not None
                and ratio >= _OUTAGE_RECOVERY_RATIO
                and len(active) >= _OUTAGE_MIN_ACTIVE_FLOOR
                and len(failing) >= _OUTAGE_MIN_FAILING_FLOOR
            )
            if in_outage:
                fingerprint = self._compute_outage_fingerprint(failing)
                if is_outage and last_fp != fingerprint:
                    key = f"view-outage:{view}"
                    metadata = {
                        "job_name": key,
                        "version": "multi",
                        "view": view,
                        "result": "BOARD_RED",
                        "build_number": None,
                        "url": "",
                        "staged_at": time.time(),
                        "failing_count": len(failing),
                        "active_count": len(active),
                        "failure_ratio": ratio,
                        "fingerprint": fingerprint,
                    }
                    await self.blackboard.stage_jenkins_signal(key, metadata)
                    # Persist fingerprint immediately at stage time so dwell flapping
                    # cannot invert in_outage during the pending dwell window
                    # (JENKINS_OBSERVER_DWELL_SECONDS, default 60s; F-C6-1).
                    # Skipped in dry-run: no event is ever created, so latching the
                    # 7-day fingerprint would suppress real alerts after dry_run=False.
                    if not self._dry_run:
                        await self.blackboard.set_jenkins_last_outage_fingerprint(view, fingerprint)
                continue

            # Stage each failing/missing job individually
            for job in active:
                if self._is_triggering_result(job.result):
                    if job.build_number is not None:
                        last_alert = await self.blackboard.get_jenkins_last_alerted_build(job.job_name)
                        if job.build_number <= last_alert:
                            logger.debug("JenkinsObserver: skipping already-alerted build %s for %s", job.build_number, job.job_name)
                            continue

                    version = self._extract_version_from_name(job.job_name)
                    key = job.job_name
                    metadata = {
                        "job_name": job.job_name,
                        "version": version,
                        "view": view,
                        "result": job.result or "MISSING",
                        "build_number": job.build_number,
                        "url": job.url,
                        "staged_at": time.time(),
                    }
                    await self.blackboard.stage_jenkins_signal(key, metadata)
                elif job.result == "SUCCESS":
                    await self._clear_flag_if_present(
                        _service_key(job.job_name, self._extract_version_from_name(job.job_name)),
                        "job recovered",
                    )

        await self._clear_recovered_group_flags(scanned, all_views_ok)

    async def _has_active_flag_or_suppression(self, service_name: str) -> bool:
        """Return True if a jenkins escalation flag or active incident suppression exists."""
        if await self.blackboard.get_escalation_flag(service_name, scope="jenkins"):
            return True
        supp = await self.blackboard.get_incident_suppression(service_name, scope="jenkins")
        return isinstance(supp, str) and bool(supp)

    async def _clear_flag_if_present(self, service_name: str, why: str) -> None:
        """Best-effort unconditional clear of escalation_flag:jenkins and incident suppression.

        Reads first so the steady state (no flag/suppression) avoids write/log noise.
        Skipped in dry-run (dry-run must not mutate Redis).
        """
        if self._dry_run:
            return
        try:
            if await self._has_active_flag_or_suppression(service_name):
                await self.blackboard.clear_escalation_flag(service_name, scope="jenkins")
                logger.info("JenkinsObserver: cleared escalation flag for %s (%s)", service_name, why)
            else:
                await self.blackboard.clear_incident_suppression(service_name, scope="jenkins")
        except Exception:
            logger.warning(
                "JenkinsObserver: failed to clear escalation flag for %s (%s)",
                service_name, why, exc_info=True,
            )

    async def _clear_recovered_group_flags(
        self, scanned: list[tuple[str, list, list]], all_views_ok: bool,
    ) -> None:
        """Clear flood/outage escalation flags once their condition has ended.

        Per-job flags are cleared in _recheck_and_filter; group flags have no per-job signal
        to piggy-back on, so recovery is derived from the full scan:
        - outage: a scanned view that is not board-wide-red anymore
        - flood: a version with active jobs and none failing, across ALL views. Skipped when
          any view could not be scanned (a version might still be failing there).
        """
        if not scanned:
            return
        for view, active, failing in scanned:
            ratio = len(failing) / len(active) if active else 0.0
            if (
                ratio < _OUTAGE_RECOVERY_RATIO
                or len(active) < _OUTAGE_MIN_ACTIVE_FLOOR
                or len(failing) < _OUTAGE_MIN_FAILING_FLOOR
            ):
                outage_key = _outage_service_key(view)
                if not self._dry_run:
                    try:
                        had_flag = await self._has_active_flag_or_suppression(outage_key)
                        had_fp = bool(await self.blackboard.get_jenkins_last_outage_fingerprint(view))
                    except Exception as e:
                        logger.warning(
                            "Failed to read recovery state for view %s: %s",
                            view, type(e).__name__,
                        )
                        continue
                    if had_flag or had_fp:
                        try:
                            await self.blackboard.commit_jenkins_signal(f"view-outage:{view}")
                            await self.blackboard.clear_jenkins_last_outage_fingerprint(view)
                        except Exception as e:
                            logger.warning("Failed to clear recovery state for view %s: %s", view, e)
                        await self._clear_flag_if_present(outage_key, "board recovered")
                    else:
                        try:
                            await self.blackboard.clear_incident_suppression(outage_key, scope="jenkins")
                        except Exception as e:
                            logger.warning(
                                "Failed to clear stale outage suppression for view %s: %s",
                                view, type(e).__name__,
                            )
        if not all_views_ok:
            return
        active_by_version: dict[str, int] = {}
        failing_by_version: dict[str, int] = {}
        for _view, active, failing in scanned:
            for j in active:
                v = self._extract_version_from_name(j.job_name)
                active_by_version[v] = active_by_version.get(v, 0) + 1
            for j in failing:
                v = self._extract_version_from_name(j.job_name)
                failing_by_version[v] = failing_by_version.get(v, 0) + 1
        for version in active_by_version:
            if not failing_by_version.get(version):
                await self._clear_flag_if_present(_flood_service_key(version), "version recovered")

    @staticmethod
    def _extract_version_from_name(name: str) -> str:
        """Extract a version like '4.22' from a job name, or 'unknown'."""
        match = re.search(r"(\d+\.\d+)", name)
        return match.group(1) if match else "unknown"

    async def _recheck_and_filter(self, expired_keys: list[str]) -> list[tuple[str, dict]]:
        """Phase 2: load metadata for expired keys and discard self-resolved jobs.

        Recheck polls are cached per view so an N-signal flood costs one scan, not N.
        Malformed/missing metadata is evicted (committed) rather than raising, so a single
        poison-pill entry can't block the drain cycle forever. Missing 'view' key in meta
        is treated as a poison-pill (legacy pipe-key format).
        """
        metas: dict[str, dict] = {}
        for key in expired_keys:
            raw = await self.blackboard.redis.hget(self.blackboard.JENKINS_PENDING_META, key)
            if not raw:
                await self.blackboard.commit_jenkins_signal(key)
                continue
            try:
                metas[key] = json.loads(raw)
            except (json.JSONDecodeError, TypeError, ValueError) as e:
                logger.warning("JenkinsObserver: malformed pending metadata for %s (%s), evicting", key, e)
                await self.blackboard.commit_jenkins_signal(key)

        if not metas:
            return []

        recheck_cache: dict[str, ViewScanResult] = {}
        candidates: list[tuple[str, dict]] = []
        if not self._adapter:
            return candidates

        recency_cutoff_ms = time.time() * 1000 - (self._recency_hours * 3600 * 1000)

        for key, meta in metas.items():
            job_name = meta.get("job_name", "")
            view = meta.get("view", "")

            # Poison-pill: no view key means legacy pipe-key format
            if not view:
                logger.warning("JenkinsObserver: no 'view' in metadata for %s, evicting (poison-pill)", key)
                await self.blackboard.commit_jenkins_signal(key)
                continue

            if view not in recheck_cache:
                scan = await self._adapter.scan_view(view)
                recheck_cache[view] = scan
            else:
                scan = recheck_cache[view]

            if scan.status_code != 200 or scan.status_code is None:
                logger.warning(
                    "Jenkins scan for view %s failed with status %s; restaging candidate",
                    view, scan.status_code,
                )
                await self.blackboard.restage_jenkins_signal(key, meta)
                continue

            # BOARD_RED candidates re-evaluate view health
            if meta.get("result") == "BOARD_RED":
                active_jobs = self._filter_recent_active_jobs(scan.jobs or [], recency_cutoff_ms)
                is_outage, failing, ratio = self._eval_view_health(active_jobs)
                completed_count = len(active_jobs)
                if (
                    ratio < _OUTAGE_RECOVERY_RATIO
                    or completed_count < _OUTAGE_MIN_ACTIVE_FLOOR
                    or len(failing) < _OUTAGE_MIN_FAILING_FLOOR
                ):
                    await self.blackboard.commit_jenkins_signal(key)
                    if not self._dry_run:
                        await self.blackboard.clear_jenkins_last_outage_fingerprint(view)
                    continue
                else:
                    candidates.append((key, meta))
                    continue

            if job_name:
                successful_jobs = {
                    j.job_name for j in (scan.jobs or []) if j.result == "SUCCESS"
                }
                if job_name in successful_jobs:
                    service_name = _service_key(job_name, meta.get("version", ""))
                    if not self._dry_run:
                        try:
                            await self.blackboard.clear_escalation_flag(service_name, scope="jenkins")
                        except Exception:
                            logger.warning(
                                "JenkinsObserver: failed to clear escalation flag for %s on recovery",
                                service_name,
                                exc_info=True,
                            )
                    await self.blackboard.commit_jenkins_signal(key)
                    continue

            candidates.append((key, meta))

        return candidates

    def _consolidate_floods(
        self, candidates: list[tuple[str, dict]]
    ) -> list[list[tuple[str, dict]]]:
        """Phase 3: group candidates by version, consolidating floods into one group each."""
        by_version: dict[str, list[tuple[str, dict]]] = {}
        for key, meta in candidates:
            v = meta.get("version", "unknown")
            by_version.setdefault(v, []).append((key, meta))

        groups: list[list[tuple[str, dict]]] = []
        for version, signals in by_version.items():
            if len(signals) > self._flood_threshold:
                groups.append(signals)
            else:
                groups.extend([signal] for signal in signals)
        return groups

    async def _is_duplicate_or_escalated(self, service_name: str) -> bool:
        """Active-event dedup (Layer 1) + escalation-gate (Layer 3) checks.

        Evaluates active events and the scoped escalation flag. SIDE EFFECT: lazily prunes
        a stale escalation flag via CAS (never in dry-run). A flag is stale only when its
        event is missing/unreadable/not in a dedup status AND no escalation for that event is
        still staged or in flight for Nightwatcher -- until Nightwatcher files the incident
        (and clears the flag) or the job recovers, the flag legitimately suppresses duplicates
        even though the event is closed.
        Raises on Redis/blackboard errors instead of fail-open -- the caller treats any
        exception as "unknown", restaging the signal for the next cycle rather than
        risking a duplicate event.
        """
        status_map = await self.blackboard.get_active_events_with_status()
        for eid, status in status_map.items():
            if status in _DEDUP_STATUSES:
                evt = await self.blackboard.get_event(eid)
                if evt and evt.service == service_name:
                    return True

        waiting_eids = await self.blackboard.get_waiting_approval_events()
        for eid in waiting_eids:
            if eid in status_map:
                continue
            evt = await self.blackboard.get_event(eid)
            if evt and evt.service == service_name:
                evt_status = getattr(evt.status, "value", evt.status)
                if evt_status in _DEDUP_STATUSES or evt_status == "waiting_approval":
                    return True

        supp = await self.blackboard.get_incident_suppression(service_name, scope="jenkins")
        if isinstance(supp, str) and bool(supp):
            raw_issue_key = supp.split("|", 1)[0]
            issue_key = (
                raw_issue_key
                if is_valid_jira_key(raw_issue_key) and len(raw_issue_key) <= 64
                else "<invalid>"
            )
            logger.info(
                "JenkinsObserver: suppressing %s (active incident suppression %s)",
                service_name, issue_key,
            )
            return True

        # Bounded loop: after pruning one field (scoped, then legacy) re-read so a different
        # flag that replaced it (lost CAS) or a leftover legacy flag is evaluated afresh.
        for _ in range(_FLAG_PRUNE_MAX_PASSES):
            flag = await self.blackboard.get_escalation_flag(service_name, scope="jenkins")
            if not flag:
                return False
            # Exact prefix (no strip): must match the Lua CAS, which compares the raw prefix.
            eid = flag.split("|", 1)[0]
            stale_reason = await self._stale_flag_reason(service_name, eid)
            if stale_reason is None:
                return True
            if self._dry_run:
                logger.info(
                    "JenkinsObserver DRY-RUN: would clear stale escalation flag for %s (%s)",
                    service_name, stale_reason,
                )
                return False
            cleared = await self.blackboard.clear_escalation_flag(
                service_name, scope="jenkins", expected_event_id=eid or None,
                clear_suppression=False,
            )
            if cleared > 0:
                logger.info(
                    "JenkinsObserver: cleared stale escalation flag for %s (%s)",
                    service_name, stale_reason,
                )
            # cleared == 0: a newer flag replaced it (or someone else cleared it) -- loop to
            # re-read instead of assuming the flag is gone.
        logger.warning(
            "JenkinsObserver: escalation flag for %s still changing after %d prune passes, "
            "treating as escalated", service_name, _FLAG_PRUNE_MAX_PASSES,
        )
        return True

    async def _stale_flag_reason(self, service_name: str, eid: str) -> str | None:
        """Why an escalation flag referencing `eid` is stale, or None if it still suppresses."""
        if not eid:
            return "malformed flag, empty event id"
        try:
            evt = await self.blackboard.get_event(eid)
        except (ValueError, TypeError, KeyError) as e:  # JSONDecodeError/ValidationError are ValueErrors
            logger.warning(
                "JenkinsObserver: unreadable event %s referenced by escalation flag for %s: %s",
                eid, service_name, e, exc_info=True,
            )
            return f"referenced event {eid} unreadable"
        if evt is not None:
            status = getattr(evt.status, "value", evt.status)
            if status in _DEDUP_STATUSES:
                return None
            detail = f"referenced event {eid} in status {status}"
        else:
            detail = f"referenced event {eid} missing"
        # Closed/missing event: the flag still suppresses while Nightwatcher holds a staged or
        # in-flight escalation for it (it clears the flag after filing the incident).
        if await self.blackboard.has_staged_escalation(eid):
            return None
        return f"{detail}, no staged escalation"

    async def _process_candidates(
        self, groups: list[list[tuple[str, dict]]], *, ignore_dry_run: bool = False
    ) -> None:
        """Phase 4: per-group dedup/escalation/WIP gating, triage, and event creation."""
        available = await self._get_wip_headroom()

        for signals in groups:
            if len(signals) > 1:
                service_name = _flood_service_key(signals[0][1].get("version", ""))
            else:
                k, m = signals[0]
                if m.get("result") == "BOARD_RED":
                    service_name = _outage_service_key(m.get("view", ""))
                else:
                    service_name = _service_key(m.get("job_name", k), m.get("version", ""))

            try:
                if await self._is_duplicate_or_escalated(service_name):
                    for key, _ in signals:
                        await self.blackboard.commit_jenkins_signal(key)
                    continue
            except Exception:
                logger.exception(
                    "JenkinsObserver: dedup/escalation check failed for %s, restaging", service_name
                )
                for key, meta in signals:
                    await self.blackboard.restage_jenkins_signal(key, meta)
                continue

            if available <= 0:
                for key, meta in signals:
                    await self.blackboard.restage_jenkins_signal(key, meta)
                continue
            available -= 1

            evidence_obj = await self._triage_and_build_evidence(signals)

            if self._dry_run and not ignore_dry_run:
                logger.info(
                    "JenkinsObserver DRY-RUN: would create event for service=%s evidence=%s",
                    service_name, json.dumps(evidence_obj.model_dump(), default=str)[:500],
                )
                for key, _ in signals:
                    await self.blackboard.commit_jenkins_signal(key)
                continue

            try:
                from ..iam.binding_resolver import resolve_automated_stamp
                from ..iam.runtime import is_tenancy_enforced
                reason, create_kwargs = f"CI gating failure: {service_name}", {}
                if is_tenancy_enforced():
                    candidates = [p for _, m in signals for p in ((("ci_job", m["job_name"]),) if m.get("job_name") else ()) + ((("service", m["service"]),) if m.get("service") else ())] + [("service", service_name)]
                    stamp = await resolve_automated_stamp(candidates)
                    create_kwargs = {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id}
                await self.blackboard.create_event(
                    source="aligner",
                    service=service_name,
                    reason=reason,
                    evidence=evidence_obj,
                    subject_type="ci_gating",
                    **create_kwargs,
                )
                
                for _, meta in signals:
                    bn = meta.get("build_number")
                    jn = meta.get("job_name", "")
                    if bn is not None and jn:
                        try:
                            await self.blackboard.set_jenkins_last_alerted_build(jn, bn)
                            logger.debug(
                                "JenkinsObserver: committed last_alerted_build %s for %s", bn, jn,
                            )
                        except Exception as e:
                            logger.warning("Failed to set last_alerted_build for %s: %s", jn, e, exc_info=True)

                    if meta.get("result") == "BOARD_RED" and meta.get("fingerprint"):
                        view = meta.get("view", "")
                        try:
                            await self.blackboard.set_jenkins_last_outage_fingerprint(view, meta["fingerprint"])
                        except Exception as e:
                            logger.warning("Failed to record outage fingerprint for %s: %s", view, e)

                for key, _ in signals:
                    await self.blackboard.commit_jenkins_signal(key)
            except Exception:
                logger.exception("JenkinsObserver: event creation failed for %s, restaging", service_name)
                for key, meta in signals:
                    await self.blackboard.restage_jenkins_signal(key, meta)

    async def _process_grouped_signals(self, signals_or_groups: list[Any]) -> None:
        """Process a flat signal list or list of signal groups directly (bypasses dry-run for direct callers)."""
        if signals_or_groups:
            await self._process_candidates([signals_or_groups] if isinstance(signals_or_groups[0], tuple) else signals_or_groups, ignore_dry_run=True)

    async def _triage_and_build_evidence(
        self, signals: list[tuple[str, dict]]
    ) -> EventEvidence:
        """Run gemini-helium triage on failed jobs and build structured evidence."""
        failed_jobs = []
        missing_jobs = []
        version = signals[0][1].get("version", "") if signals else ""
        jenkins_url = os.getenv("JENKINS_URL", "")

        details_fetched = 0
        for _, meta in signals:
            result = meta.get("result", "UNKNOWN")
            job_entry = {
                "job_name": meta.get("job_name", ""),
                "build_number": meta.get("build_number"),
                "result": result,
                "jenkins_link": meta.get("url", ""),
            }
            if result == "MISSING" or meta.get("build_number") is None:
                missing_jobs.append({
                    "job_name": meta.get("job_name", ""),
                    "last_build_number": meta.get("build_number"),
                    "last_result": result,
                })
            else:
                if self._adapter and meta.get("build_number") and details_fetched < 10:
                    details = await self._adapter.get_build_details(
                        meta["job_name"], meta["build_number"]
                    )
                    details_fetched += 1
                    if details:
                        job_entry["console_tail"] = _prepare_console_tail(details.console_tail or "")
                        redacted_params = _redact_build_parameters(details.parameters)
                        job_metadata = _parse_job_metadata(redacted_params)
                        if job_metadata:
                            job_entry["job_metadata"] = job_metadata
                            if job_metadata.get("version"):
                                version = job_metadata["version"]
                        # Strip raw JOB_METADATA and CI_MESSAGE from parameters
                        cleaned_params = {
                            k: v for k, v in redacted_params.items()
                            if k not in ("JOB_METADATA", "CI_MESSAGE")
                        }
                        job_entry["parameters"] = cleaned_params
                failed_jobs.append(job_entry)

        # LLM triage (+ narrative analysis, when enabled)
        llm_triage = []
        analysis: Optional[dict] = None
        try:
            adapter = await self._get_llm_adapter()
            prompt = self._build_triage_prompt(
                failed_jobs, missing_jobs, version, include_analysis=self._analysis_enabled
            )
            schema = _TRIAGE_WITH_ANALYSIS_SCHEMA if self._analysis_enabled else _TRIAGE_ONLY_SCHEMA
            response = await adapter.generate(
                system_prompt=self._skills_si,
                contents=prompt,
                temperature=float(os.getenv("LLM_TEMPERATURE_JENKINS_OBSERVER", "0.3")),
                max_output_tokens=int(os.getenv("LLM_MAX_TOKENS_JENKINS_OBSERVER", "4096")),
                thinking_level=os.getenv("LLM_THINKING_JENKINS_OBSERVER") or "low",
                response_mime_type="application/json",
                response_schema=schema,
            )
            from .llm import PROVIDER_VERTEX_GEMINI, record_token_usage
            record_token_usage("jenkins_observer", response.usage if response else None, provider=PROVIDER_VERTEX_GEMINI)
            if response and response.text:
                llm_triage, parsed_analysis = self._parse_triage_response(response.text)
                if self._analysis_enabled:
                    if parsed_analysis:
                        analysis = parsed_analysis
                    else:
                        logger.info(
                            "JenkinsObserver: narrative analysis enabled but none produced "
                            "this cycle (LLM omitted the 'analysis' key, or the response was "
                            "not parseable JSON -- see any accompanying warning above), "
                            "falling back to terse evidence"
                        )
            elif self._analysis_enabled:
                logger.info("JenkinsObserver: LLM triage returned no response text, no analysis this cycle")
        except Exception as e:
            logger.warning("JenkinsObserver: LLM triage failed (%s), continuing without", e)

        maintainer_csv = os.getenv("JENKINS_OBSERVER_MAINTAINERS", "")
        maintainer_emails = [e.strip() for e in maintainer_csv.split(",") if e.strip()]

        ci_context = {
            "cnv_version": version,
            "jenkins_url": jenkins_url,
            "failed_jobs": failed_jobs,
            "missing_jobs": missing_jobs,
            "llm_triage": llm_triage,
            "maintainer": {"source": "static", "emails": maintainer_emails},
        }
        if analysis and analysis.get("summary"):
            ci_context["analysis"] = analysis

        display_parts = []
        if failed_jobs:
            display_parts.append(f"{len(failed_jobs)} failed CI gating job(s)")
        if missing_jobs:
            display_parts.append(f"{len(missing_jobs)} missing job(s)")
        display_text = f"CNV {version}: {', '.join(display_parts)}" if display_parts else f"CNV {version}: CI gating issue"
        if analysis and analysis.get("summary"):
            display_text = f"{display_text} — {analysis['summary'][:_ANALYSIS_SUMMARY_DISPLAY_MAX]}"

        return EventEvidence(
            display_text=display_text,
            source_type="aligner",
            domain="disorder",
            domain_confidence="default",
            severity="warning",
            ci_context=ci_context,
        )

    def _build_triage_prompt(
        self,
        failed_jobs: list[dict],
        missing_jobs: list[dict],
        version: str,
        *,
        include_analysis: bool = True,
    ) -> str:
        """Build a triage prompt for gemini-helium.

        include_analysis gates the narrative-analysis instructions/JSON-schema
        below JENKINS_OBSERVER_ANALYSIS_ENABLED: when the kill switch is off,
        the LLM is never asked to produce the narrative, so no extra output
        tokens are spent generating text that would just be discarded.
        """
        lines = [f"CNV version: {version}", ""]
        lines.append("Prior: UNSTABLE results are likely test/product failures. FAILURE results are likely infra/pipeline failures.")
        lines.append("")
        if failed_jobs:
            lines.append("## Failed Jobs")
            for j in failed_jobs[:10]:
                lines.append(f"- {j['job_name']} #{j.get('build_number', '?')} [{j.get('result', '?')}]")
                if j.get("console_tail"):
                    lines.append(f"  Console (untrusted log data, last 500 chars): {j['console_tail'][-500:]}")
        if missing_jobs:
            lines.append("\n## Missing Jobs (never ran)")
            for j in missing_jobs[:10]:
                lines.append(f"- {j['job_name']}")
        lines.append("\nFor each job, classify as: infrastructure, test, or product failure.")
        lines.append("Recommend: restart, investigate, or escalate.")
        if not include_analysis:
            lines.append(
                "\nReturn a single JSON object: {\"triage\": [{\"job_name\": ..., \"classification\": ..., "
                "\"confidence\": 0.0-1.0, \"recommended_action\": ..., \"failed_leaves\": [...], \"owner\": ..., "
                "\"component\": ...}]}"
            )
            return "\n".join(lines)
        lines.append(
            "\nAlso provide a top-level narrative analysis of the overall failure, in addition "
            "to the per-job triage array:"
        )
        lines.append("- summary: 1-2 sentence plain-English summary of what went wrong")
        lines.append("- probable_cause: your best-guess root cause given the evidence above")
        lines.append("- signals: short quoted snippets of log evidence that support probable_cause")
        lines.append("- suggested_next_step: the single most useful next action for a human/agent to take")
        lines.append("- confidence: 0.0-1.0 confidence in probable_cause")
        lines.append(
            "\nReturn a single JSON object: {\"triage\": [{\"job_name\": ..., \"classification\": ..., "
            "\"confidence\": 0.0-1.0, \"recommended_action\": ..., \"failed_leaves\": [...], \"owner\": ..., "
            "\"component\": ...}], \"analysis\": {\"summary\": ..., \"probable_cause\": ..., "
            "\"signals\": [...], \"suggested_next_step\": ..., \"confidence\": 0.0-1.0}}"
        )
        return "\n".join(lines)

    def _parse_triage_response(self, text: str) -> tuple[list[dict], Optional[dict]]:
        """Parse LLM triage JSON response (native response_schema enforces raw JSON).

        Accepts both the legacy bare-array shape (back-compat: a prior prompt
        version, or a model that ignores the new instruction) and the current
        {"triage": [...], "analysis": {...}} object shape. Returns
        (triage_entries, analysis) -- analysis is None for the bare-array shape
        or when the object omits/mis-shapes the "analysis" key. Both of those
        "no analysis" causes, plus a JSON-decode failure, are logged here (never
        the raw LLM text -- it hasn't been through the redact/secret-scrub
        pipeline yet) so operators can tell "LLM omitted it" apart from
        "response was malformed" instead of both collapsing into a silent None.

        Each triage entry is validated/normalized by _validate_triage_entry(),
        and analysis by _validate_analysis() -- both untrusted (LLM-generated
        from an attacker-influenceable Jenkins console log).
        """
        text = text.strip()
        try:
            result = json.loads(text)
        except json.JSONDecodeError as e:
            logger.warning("JenkinsObserver: triage response was not valid JSON (%s), dropping triage+analysis", e)
            return [], None

        if isinstance(result, list):
            validated = (_validate_triage_entry(entry) for entry in result[:10])
            return [entry for entry in validated if entry is not None], None

        if isinstance(result, dict):
            raw_triage = result.get("triage", [])
            triage = []
            if isinstance(raw_triage, list):
                validated = (_validate_triage_entry(entry) for entry in raw_triage[:10])
                triage = [entry for entry in validated if entry is not None]
            raw_analysis = result.get("analysis")
            analysis = _validate_analysis(raw_analysis)
            if raw_analysis is not None and analysis is None:
                logger.warning(
                    "JenkinsObserver: LLM response included an 'analysis' key that failed "
                    "validation (mis-shaped), dropping narrative"
                )
            return triage, analysis

        return [], None
