# BlackBoard/src/agents/headhunter_utils.py
# @ai-rules:
# 1. [Constraint]: Zero-import module (stdlib __future__/os/re only). No headhunter/adapter/blackboard
#    imports allowed.
# 2. [Pattern]: Shared constants for all Headhunter adapters and llm/prompt.py.
# 3. [Gotcha]: Imported by headhunter.py, headhunter_gitlab.py, headhunter_github.py, and
#    llm/prompt.py — circular imports are fatal if this file imports any of those.
# 4. [Security]: Inbound XML fence stripping and untrusted-text sanitization live exclusively in
#    src/utils/prompt_sanitize.py (consolidated in Batch 2 Slice 2A); outbound VCS receipt
#    quick-action/secret sanitization lives in _sanitize_vcs_text() in this module.
"""Shared constants for Headhunter adapters. Import-cycle-safe (stdlib-only)."""
from __future__ import annotations

import os
import re


def _safe_int(env_key: str, default: int) -> int:
    """Parse int env var with fallback on invalid values."""
    raw = os.getenv(env_key)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


_COMMENT_LIMIT = _safe_int("HEADHUNTER_COMMENT_LIMIT", 2000)
_DESC_SAFETY_CAP = _safe_int("HEADHUNTER_DESCRIPTION_CAP", 100_000)

_SINGLE_LINE_SEP_RE = re.compile(r"[\r\n\u2028\u2029\u0085\x0b\x0c]+")
_MULTI_LINE_SEP_RE = re.compile(r"\r\n|[\r\u2028\u2029\u0085\x0b\x0c]")
_INVISIBLE_RE = re.compile(
    r"[\x00-\x08\x0e-\x1f\x7f-\x9f\u00ad\u034f\u061c\u180b-\u180e"
    r"\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff"
    r"\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_SECRET_RE = re.compile(
    r"(?:(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9_]+"
    r"|github_pat_[A-Za-z0-9_]+"
    r"|gl(?:pat|dt|rt|oas|cbt|ft|imt|soat|agent|ffct|ptt|rtr)-[A-Za-z0-9_-]+"
    r"|glpat\.[0-9A-Za-z._-]+"
    r"|GR1348941[A-Za-z0-9_-]+)"
    r"|-----BEGIN [A-Z0-9 -]{0,40}PRIVATE KEY(?: BLOCK)?-----[\s\S]*?(?:-----END [A-Z0-9 -]{0,40}PRIVATE KEY(?: BLOCK)?-----|$))"
)
_BEARER_CANDIDATE_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_-])(Bearer\s+)([A-Za-z0-9._~+/=\[\]-]{16,})"
)
_HAS_TOKEN_CHAR_RE = re.compile(r"[0-9.+/=]")
_SLASH_CMD_RE = re.compile(r"(?m)^([^\S\r\n]*)(/[A-Za-z])")
_CLOSE_SUMMARY_MAX = 60_000


def _redact_bearer(match: re.Match[str]) -> str:
    token = match.group(2)
    if not _HAS_TOKEN_CHAR_RE.search(token):
        return match.group(0)
    return f"{match.group(1)}[REDACTED]"


def _sanitize_vcs_text(text: str, single_line: bool = False) -> str:
    """Normalize line separators, strip invisibles, redact secrets, and escape line-leading /commands."""
    s = str(text)
    if single_line:
        s = _SINGLE_LINE_SEP_RE.sub(" ", s)
    else:
        s = _MULTI_LINE_SEP_RE.sub("\n", s)
    s = _INVISIBLE_RE.sub("", s)
    s = _BEARER_CANDIDATE_RE.sub(_redact_bearer, s)
    s = _SECRET_RE.sub("[REDACTED]", s)
    return _SLASH_CMD_RE.sub(r"\1\\\2", s)


def build_feedback_comment(event, close_reason: str = "") -> str:
    """Build structured VCS closing receipt comment from event outcome."""
    actions = []
    for t in event.conversation:
        if t.actor in ("user", "brain"):
            continue
        if t.action == "execute" and t.result:
            raw_ts = t.timestamp
            if (
                isinstance(raw_ts, (int, float))
                and not isinstance(raw_ts, bool)
                and raw_ts > 0
                and raw_ts == raw_ts
                and raw_ts != float("inf")
            ):
                h, m = divmod((int(raw_ts) % 86400) // 60, 60)
                ts = f"{h:02d}:{m:02d}"
            else:
                ts = ""
            raw_result = _INVISIBLE_RE.sub("", _MULTI_LINE_SEP_RE.sub("\n", str(t.result)))
            first_raw = next((ln for ln in raw_result.split("\n") if ln.strip()), "")
            first_line = _sanitize_vcs_text(first_raw.replace("#", ""), single_line=True).strip()[:150]
            actions.append(f"- `{ts}` {first_line}")

    close_turn = event.conversation[-1] if event.conversation else None
    raw_summary = "" if (not close_turn or close_turn.thoughts is None) else str(close_turn.thoughts)
    close_summary = _sanitize_vcs_text(raw_summary, single_line=False) if raw_summary else ""
    if len(close_summary) > _CLOSE_SUMMARY_MAX:
        close_summary = close_summary[:_CLOSE_SUMMARY_MAX] + "\n... [truncated]"

    turns = len(event.conversation)
    lines = [f"**Darwin** ({turns} turns)"]
    if close_summary:
        lines.append(f"\n{close_summary}")
    if actions:
        lines.append("\n**Trace (UTC):**")
        lines.extend(actions[:5])

    return "\n".join(lines)


class BoolOutcome:
    """Boolean-compatible result distinguishing permanent rejection from transient failure."""

    __slots__ = ("ok", "permanent")

    def __init__(self, ok: bool, *, permanent: bool = False):
        self.ok = ok
        self.permanent = permanent

    def __bool__(self) -> bool:
        return self.ok

    def __eq__(self, other: object) -> bool:
        if isinstance(other, bool):
            return self.ok == other
        if isinstance(other, BoolOutcome):
            return self.ok == other.ok and self.permanent == other.permanent
        return NotImplemented
