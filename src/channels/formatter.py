# BlackBoard/src/channels/formatter.py
# @ai-rules:
# 1. [Constraint]: Pure functions only -- no I/O, no Slack API calls (debug-level logging excepted). Returns Block Kit dicts or slack-sdk model objects.
# 2. [Pattern]: format_turn dispatches on actor.action key into 4 card families:
#    - System Card (brain.triage/thoughts/intermediate/think/defer/wait/close/tool_result, aligner.confirm) -- low visual weight
#    - Action Card (brain.route, brain.request_approval) -- bold, state-changing
#    - Response Card (brain.response, brain.respond_jarvis) -- full section, user-facing FRIDAY output
#    - Agent Card (agent.message/execute) -- color bar + emoji header via AGENT_SHORTCODE
#    - User Card (user.message/approve/reject) -- speech balloon
# 3. [Gotcha]: Slack Block Kit text limit is 3000 chars per section. Truncate long results.
# 4. [Pattern]: create_feedback_block uses slack-sdk model objects (ContextActionsBlock, FeedbackButtonsElement).
# 5. [Contract]: AI disclaimer only on _DISCLAIMER_ACTIONS (execute, request_approval, close). Not on operational status turns.
# 6. [Contract]: get_turn_attachment_color fires for action in ("message", "execute") on agent actors.
# 7. [Pattern]: brain.think/thoughts/intermediate render as compact _context_line (small grey text).
#    brain.response renders as full _section (user-facing). brain.thoughts is suppressed in slack.py
#    legacy handler (never posted to thread -- thinking animation persists until brain.response).
#    brain.notify renders as :bell: context block. brain.respond_jarvis as full section.
# 8. [Pattern]: agent.cancel uses :stop_button: (System Card style, not Agent Card identity). No color bar.
"""Convert ConversationTurn objects to Slack Block Kit payloads."""
from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

if TYPE_CHECKING:
    from ..models import ConversationTurn, EventDocument
from ..utils.jira_context import is_valid_jira_key
from .approval_blocks import build_approval_blocks

logger = logging.getLogger("darwin.formatter")

# Slack section text limit (Block Kit)
_MAX_TEXT = 2900
MAX_SECTION_TEXT = _MAX_TEXT

AGENT_COLORS: dict[str, str] = {
    "architect": "#3b82f6",
    "sysadmin": "#f59e0b",
    "developer": "#10b981",
    "qe": "#fb7185",
    "security_analyst": "#ef4444",
    "code_reviewer": "#f97316",
    "explorer": "#0ea5e9",
}

AGENT_EMOJI: dict[str, str] = {
    "architect": "\U0001f4d0",
    "sysadmin": "\U0001f527",
    "developer": "\U0001f4bb",
    "qe": "\U0001f9ea",
    "security_analyst": "\U0001f6e1",
    "code_reviewer": "\U0001f50d",
    "explorer": "\U0001f50e",
}

# Slack shortcodes for Block Kit output (distinct from AGENT_EMOJI Unicode for push text)
AGENT_SHORTCODE: dict[str, str] = {
    "architect": ":triangular_ruler:",
    "sysadmin": ":wrench:",
    "developer": ":computer:",
    "qe": ":test_tube:",
    "security_analyst": ":shield:",
    "code_reviewer": ":mag:",
    "explorer": ":mag_right:",
}

_DISCLAIMER_ACTIONS = frozenset({"execute", "request_approval", "close"})


def _context_line(text: str) -> dict[str, Any]:
    """Return a context block (small grey font) for low-weight system messages."""
    return {
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": _truncate(text)}],
    }


def _parse_md_table(text: str) -> list[list[str]]:
    """Parse markdown pipe table into list of rows (list of cell strings).
    Skips separator rows (---|---). Returns empty list if not a valid table.
    """
    rows: list[list[str]] = []
    for line in text.strip().splitlines():
        if not line.strip():
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and all(re.match(r"^[-:]+$", c) for c in cells):
            continue
        rows.append(cells)
    return rows


def _md_table_to_text(match: re.Match) -> str:
    """Convert a markdown pipe table to padded plain-text columns (code block)."""
    rows = _parse_md_table(match.group(0))
    if not rows:
        return match.group(0)
    col_count = max(len(r) for r in rows)
    widths = [0] * col_count
    for row in rows:
        for i, cell in enumerate(row):
            if i < col_count:
                widths[i] = max(widths[i], len(cell))
    out: list[str] = []
    for idx, row in enumerate(rows):
        padded = [row[i].ljust(widths[i]) if i < len(row) else " " * widths[i] for i in range(col_count)]
        out.append("  ".join(padded))
        if idx == 0:
            out.append("  ".join("-" * w for w in widths))
    return "```\n" + "\n".join(out) + "\n```"


_MAX_TABLE_ROWS = 100
_MAX_TABLE_COLS = 10


def _md_table_to_block_kit(table_text: str | list[list[str]]) -> dict | None:
    """Convert markdown pipe table to a Block Kit table block dict.

    Enforces Slack limits: 100 rows, 10 columns. Truncates with a footer on overflow.
    Pads ragged rows with "-" and replaces empty cells with "-".
    """
    if isinstance(table_text, str):
        rows = _parse_md_table(table_text)
    else:
        rows = table_text
    if len(rows) < 2:
        return None
    overflow = len(rows) > _MAX_TABLE_ROWS
    col_count = max(1, min(max((len(r) for r in rows), default=1), _MAX_TABLE_COLS))
    processed_rows: list[list[str]] = []
    for row in rows[:_MAX_TABLE_ROWS]:
        sanitized = [(cell or "").strip() or "-" for cell in row[:col_count]]
        if len(sanitized) < col_count:
            sanitized.extend(["-"] * (col_count - len(sanitized)))
        processed_rows.append(sanitized)

    if overflow:
        footer = [f"... ({len(rows) - _MAX_TABLE_ROWS} more rows)"]
        if col_count > 1:
            footer.extend(["-"] * (col_count - 1))
        processed_rows.append(footer[:col_count])

    return {
        "type": "table",
        "rows": [[{"type": "raw_text", "text": cell} for cell in row] for row in processed_rows],
    }


def table_block_to_code_block(table_block: dict, max_rows: int = 25) -> str:
    """Convert a Block Kit table block dict to a monospaced ASCII code block string.

    Capped at max_rows (default 25) to prevent exceeding Slack's 3000-char section limit.
    """
    raw_rows = table_block.get("rows", [])
    if not raw_rows:
        return ""

    rows: list[list[str]] = []
    for r in raw_rows:
        row_cells = []
        for cell in r:
            if isinstance(cell, dict):
                row_cells.append(str(cell.get("text") or ""))
            else:
                row_cells.append(str(cell if cell is not None else ""))
        rows.append(row_cells)

    total_rows = len(rows)
    overflow = total_rows > max_rows
    display_rows = rows[:max_rows]

    col_count = max((len(r) for r in display_rows), default=0)
    if col_count == 0:
        return ""

    widths = [0] * col_count
    for row in display_rows:
        for i, cell in enumerate(row):
            if i < col_count:
                widths[i] = max(widths[i], len(cell))

    out: list[str] = []
    for idx, row in enumerate(display_rows):
        padded = [row[i].ljust(widths[i]) if i < len(row) else " " * widths[i] for i in range(col_count)]
        out.append("  ".join(padded))
        if idx == 0 and len(display_rows) > 1:
            out.append("  ".join("-" * w for w in widths))

    if overflow:
        out.append(f"... [{total_rows - max_rows} more rows truncated]")

    return "```\n" + "\n".join(out) + "\n```"


_TABLE_RE = re.compile(r"(?:^\|.+\|$\n?)+", re.MULTILINE)


def extract_tables(text: str, max_tables: int = 1) -> tuple[str, list[dict]]:
    """Extract markdown tables from text, returning cleaned text + Block Kit table blocks.
    Only the first max_tables tables are extracted into Block Kit blocks; subsequent tables
    are left in the markdown text so they render as code blocks in _md_to_mrkdwn.
    """
    tables: list[dict] = []

    def _replace(match: re.Match) -> str:
        if len(tables) >= max_tables:
            return match.group(0)
        block = _md_table_to_block_kit(match.group(0))
        if block:
            tables.append(block)
            return ""
        return match.group(0)

    cleaned = _TABLE_RE.sub(_replace, text).strip()
    return cleaned, tables


def _md_to_mrkdwn(text: str) -> str:
    """Convert standard Markdown to Slack mrkdwn format.

    Slack uses *bold*, _italic_, ~strike~, and ```code``` but NOT **bold** or ### headings.
    Markdown tables are converted to monospaced code blocks with aligned columns.
    """
    text = re.sub(r"(?:^\|.+\|$\n?)+", _md_table_to_text, text, flags=re.MULTILINE)
    # Headers: ### Heading -> *Heading*
    text = re.sub(r"^#{1,6}\s+(.+)$", r"*\1*", text, flags=re.MULTILINE)
    # Bold: **text** -> *text*
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    # Inline code with backticks stays the same (Slack supports `code`)
    # Fenced code blocks stay the same (Slack supports ```)
    # Links: [text](url) -> <url|text>
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<\2|\1>", text)
    return text


def _truncate(text: str, limit: int = _MAX_TEXT) -> str:
    """Truncate text for Slack Block Kit section limits."""
    if len(text) <= limit:
        return text
    return text[: limit - 20] + "\n...(truncated)"


truncate_text = _truncate


def _section(text: str) -> dict[str, Any]:
    """Shorthand for a mrkdwn section block."""
    return {"type": "section", "text": {"type": "mrkdwn", "text": _truncate(text)}}


def _format_attachments_summary(turn: "ConversationTurn") -> str:
    """Format sanitized attachment filenames and metadata for Slack cards/reports."""
    raw_atts = getattr(turn, "attachments", None)
    if not isinstance(raw_atts, (list, tuple)) or not raw_atts:
        return ""
    items: list[str] = []
    from ..utils.attachment_limits import strip_bidi_and_control
    import html
    for att in raw_atts:
        raw_name = getattr(att, "name", "") or "attachment"
        safe_name = re.sub(r"[\r\n\t]+", " ", str(raw_name)).replace("`", "'").strip()
        safe_name = html.escape(strip_bidi_and_control(safe_name), quote=False)
        raw_mime = getattr(att, "mime_type", "") or ""
        safe_mime = html.escape(strip_bidi_and_control(re.sub(r"[\r\n\t]+", " ", str(raw_mime)).strip()), quote=False)
        size_bytes = int(getattr(att, "size_bytes", 0) or 0)
        items.append(f"`{safe_name}` ({safe_mime}, {size_bytes} bytes)")
    return "Attached: " + ", ".join(items)


def format_tool_result_blocks(turn: "ConversationTurn", event_id: str = "") -> list[dict]:
    """Format a user-visible tool result turn into Block Kit blocks."""
    tool_name = turn.waitingFor or "tool"
    text = turn.evidence or turn.thoughts or ""
    if len(text) > 2500:
        text = text[:2500] + "..."
    return [_section(f":mag: *{tool_name}*\n{text}")]


def format_turn(turn: "ConversationTurn", event_id: str = "") -> list[dict]:
    """Convert a ConversationTurn to Slack Block Kit blocks.

    Returns a list of block dicts ready for chat_postMessage(blocks=...).
    """
    key = f"{turn.actor}.{turn.action}"
    display_name = {"brain": "FRIDAY", "jarvis": "JARVIS"}.get(turn.actor, turn.actor)
    logger.debug("format_turn: %s", key)
    blocks: list[dict] = []

    if key == "brain.triage":
        thoughts = turn.thoughts or "Analyzing event..."
        blocks.append(_section(f"_:female-technologist: {thoughts}_"))

    elif key == "brain.route":
        agents = ", ".join(turn.selectedAgents or [])
        header = f"*:arrow_right: Routing to {agents}*"
        if turn.thoughts:
            task = turn.thoughts
            for agent in (turn.selectedAgents or []):
                task = task.removeprefix(f"Routing to {agent}: ").removeprefix(f"Routing to {agent}. ").removeprefix(f"Routing to {agent}")
            task = task.strip()
            if task:
                header += f"\n{task}"
        blocks.append(_section(header))

    elif key == "brain.request_approval":
        blocks.extend(build_approval_blocks(turn, event_id, _md_to_mrkdwn, _truncate))

    elif key == "brain.wait":
        waiting = turn.waitingFor or "user input"
        reason = _md_to_mrkdwn(turn.thoughts) if turn.thoughts else ""
        separator = f" -- {reason}" if reason else ""
        blocks.append(_section(f":hourglass_flowing_sand: *Waiting for {waiting}*{separator}"))

    elif key == "brain.defer":
        reason = _md_to_mrkdwn(turn.thoughts) if turn.thoughts else "Deferred"
        blocks.append(_section(f":double_vertical_bar: *Event paused* -- {reason}"))

    elif key == "brain.thoughts":
        raw = turn.thoughts or ""
        if raw:
            blocks.append(_context_line(f":female-technologist: {raw}"))

    elif key == "brain.intermediate":
        raw = turn.thoughts or ""
        if raw:
            blocks.append(_context_line(f":female-technologist: {raw}"))

    elif key == "brain.think":
        raw = turn.thoughts or turn.evidence or ""
        if raw:
            blocks.append(_context_line(f":female-technologist: {raw}"))

    elif key == "brain.response":
        raw = _md_to_mrkdwn(turn.thoughts) if turn.thoughts else ""
        if raw:
            blocks.append(_section(f":female-technologist: {raw}"))

    elif key == "brain.tool_result":
        blocks.extend(format_tool_result_blocks(turn, event_id))

    elif key == "brain.close":
        blocks.append(_section(f":white_check_mark: *Event closed:* {turn.thoughts or ''}"))

    elif key == "brain.notify":
        blocks.append(_context_line(f":bell: {turn.thoughts or 'Notification sent.'}"))

    elif key == "brain.phase":
        reason = _md_to_mrkdwn(turn.thoughts) if turn.thoughts else "Phase transition"
        blocks.append(_section(f":female-technologist: {reason}"))

    elif key == "brain.respond_jarvis":
        text = _md_to_mrkdwn(turn.thoughts) if turn.thoughts else ""
        if text:
            blocks.append(_section(f":female-technologist: {text}"))

    elif turn.action == "message" and turn.actor in AGENT_COLORS:
        emoji = AGENT_SHORTCODE.get(turn.actor, ":robot_face:")
        text = turn.thoughts or ""
        blocks.append(_section(f"{emoji} *{turn.actor}*\n{text}"))

    elif turn.action == "cancel" and turn.actor in ("architect", "sysadmin", "developer", "qe", "security_analyst", "code_reviewer", "explorer"):
        blocks.append(_section(f":stop_button: *{turn.actor}* task cancelled"))

    elif turn.actor in ("architect", "sysadmin", "developer", "qe", "security_analyst", "code_reviewer", "explorer") and turn.result:
        emoji = AGENT_SHORTCODE.get(turn.actor, ":gear:")
        result = _md_to_mrkdwn(_truncate(turn.result))
        blocks.append(_section(f"{emoji} *{turn.actor}* ({turn.action}):\n{result}"))

    elif key == "aligner.confirm":
        blocks.append(_section(f":chart_with_upwards_trend: {turn.thoughts or turn.result or 'Metrics confirmed.'}"))

    elif key in ("user.message", "user.approve", "user.reject", "user.select_option", "user.write_in"):
        att_summary = _format_attachments_summary(turn)
        base_text = turn.thoughts or turn.result or ("" if att_summary else turn.action)
        text = f"{base_text}\n{att_summary}".strip() if att_summary else base_text
        if turn.user_name:
            prefix = f"*{turn.user_name}:* "
        elif turn.source == "slack":
            prefix = "*(via Slack)* "
        else:
            prefix = "*(via Dashboard)* "
        blocks.append(_section(f":speech_balloon: {prefix}{text}"))

    else:
        emoji = AGENT_SHORTCODE.get(turn.actor, ":gear:")
        text = _md_to_mrkdwn(turn.thoughts or turn.result or f"{display_name}.{turn.action}")
        blocks.append(_section(f"{emoji} *{display_name}* ({turn.action}):\n{text}"))

    if turn.actor != "user" and turn.action in _DISCLAIMER_ACTIONS:
        blocks.append({
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": "_This response was AI-generated by Darwin Brain. Review for accuracy before acting._"}],
        })

    return blocks


def get_agent_notification_text(turn: "ConversationTurn") -> str:
    """Short text for attachment messages (mobile push notifications, search).

    Keep this minimal -- Slack renders top-level text ABOVE attachments,
    so anything here appears as a separate visible line before the color bar.
    """
    emoji = AGENT_EMOJI.get(turn.actor, "\U0001f916")
    display_name = {"brain": "FRIDAY", "jarvis": "JARVIS"}.get(turn.actor, turn.actor)
    return f"{emoji} {display_name}"


def get_turn_attachment_color(turn: "ConversationTurn") -> str | None:
    """Return a color hex for turns that should use the Slack attachment color bar.

    Agent progress messages get a per-agent color strip for visual distinction.
    Returns None for turns that use standard block formatting.
    """
    if turn.actor in AGENT_COLORS and turn.action in ("message", "execute"):
        return AGENT_COLORS[turn.actor]
    return None


def _escape_slack_mrkdwn(text: str) -> str:
    """Escape Slack mrkdwn special characters (&, <, >) without double-encoding."""
    if not text:
        return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _is_safe_http_url(url: object) -> bool:
    """Return True iff url is a strict http(s) URL with netloc and no mrkdwn/control chars."""
    if not isinstance(url, str) or not url:
        return False
    if any(ch in "<>|" or ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _format_jira_ref(issue_key: object, issue_url: object) -> str:
    """Format a validated Jira key/URL pair for Slack mrkdwn; never emit unsafe links."""
    if not is_valid_jira_key(issue_key):
        return ""
    if _is_safe_http_url(issue_url):
        return f"<{issue_url}|{issue_key}>"
    return str(issue_key)


def _extract_event_jira_fields(event_doc: "EventDocument") -> tuple[object, object]:
    """Extract (issue_key, issue_url) from an EventDocument's jira_context when present."""
    ev = getattr(event_doc.event, "evidence", None)
    if isinstance(ev, dict):
        jc = ev.get("jira_context")
    elif ev is not None and not isinstance(ev, str):
        jc = getattr(ev, "jira_context", None)
    else:
        jc = None
    if not isinstance(jc, dict):
        return None, None
    return jc.get("issue_key"), jc.get("issue_url")


def build_event_report_md(event_doc: "EventDocument") -> str:
    """Build a Markdown report of the event conversation for Slack file attachment."""
    subj_type = getattr(event_doc, "subject_type", "service")
    subj_label = SUBJECT_LABEL.get(subj_type, "Service")
    subj_value = _escape_slack_mrkdwn(str(event_doc.service or ""))
    if subj_type == "jira":
        issue_key, issue_url = _extract_event_jira_fields(event_doc)
        jira_ref = _format_jira_ref(issue_key, issue_url)
        if jira_ref:
            subj_value = jira_ref
    lines = [
        f"# Event: {event_doc.id}",
        f"- **Source:** {event_doc.source}",
        f"- **{subj_label}:** {subj_value}",
        f"- **Status:** {event_doc.status}",
        f"- **Reason:** {_escape_slack_mrkdwn(event_doc.event.reason)}",
    ]
    title = getattr(event_doc, "title", None)
    if title:
        lines.append(f"- **Title:** {_escape_slack_mrkdwn(title)}")
    lines.extend([
        "",
        "## Conversation",
    ])
    for t in event_doc.conversation:
        name = t.user_name or {"brain": "FRIDAY", "jarvis": "JARVIS"}.get(t.actor, t.actor)
        if t.actor == "user" and t.source == "automated":
            name = "System"
        lines.append(f"### Turn {t.turn} - {name} ({t.action})")
        if t.actor == "user" and t.source == "automated":
            text = (t.thoughts or "")[:300]
            if text:
                lines.append(f"**System Nudge:** {text}")
        elif t.actor == "user":
            att_summary = _format_attachments_summary(t)
            text = (t.thoughts or t.result or ("" if att_summary else t.action) or "")[:300]
            if text:
                lines.append(f"**Message:** {text}")
            if att_summary:
                lines.append(att_summary)
        elif t.action in ("think", "thoughts"):
            text = (t.thoughts or "")[:300]
            if text:
                lines.append(f"**Internal:** {text}")
        elif t.action == "response":
            text = (t.thoughts or "")[:300]
            if text:
                lines.append(f"**FRIDAY:** {text}")
        elif t.action == "respond_jarvis":
            text = (t.thoughts or "")[:300]
            if text:
                lines.append(f"**Message to JARVIS:** {text}")
        elif t.action == "tool_result":
            text = (t.result or t.evidence or t.thoughts or t.action or "")[:300]
            lines.append(f"**Evidence:** {text}")
        else:
            text = (t.thoughts or t.result or t.action or "")[:300]
            lines.append(text)
        lines.append("")
    return "\n".join(lines)


def format_event_summary(event_doc: "EventDocument") -> list[dict]:
    """Format the initial thread-parent message for an event."""
    reason = _escape_slack_mrkdwn(event_doc.event.reason)
    evidence = ""
    if hasattr(event_doc.event.evidence, "display_text"):
        evidence = event_doc.event.evidence.display_text
    elif isinstance(event_doc.event.evidence, str):
        evidence = event_doc.event.evidence

    subj_type = getattr(event_doc, "subject_type", "service")
    subj_label = SUBJECT_LABEL.get(subj_type, "Service")
    subj_icon = SUBJECT_EMOJI.get(subj_type, "")
    subj_value = _escape_slack_mrkdwn(str(event_doc.service or ""))
    if subj_type == "jira":
        issue_key, issue_url = _extract_event_jira_fields(event_doc)
        jira_ref = _format_jira_ref(issue_key, issue_url)
        if jira_ref:
            subj_value = jira_ref
    title = getattr(event_doc, "title", None)
    title_line = f">*Title:* {_escape_slack_mrkdwn(title)}\n" if title else ""
    prefix = f"{subj_icon} " if subj_icon else ""
    blocks = [
        _section(
            f"{prefix}*Event `{event_doc.id}` created*\n"
            f">*{subj_label}:* {subj_value}\n"
            f"{title_line}"
            f">*Reason:* {reason}\n"
            + (f">*Evidence:* {_escape_slack_mrkdwn(_truncate(evidence, 500))}" if evidence else "")
        ),
    ]
    return blocks


# =========================================================================
# Streaming / Assistant formatting helpers
# =========================================================================

_TASK_STATUS_ICON = {
    "in_progress": ":arrows_counterclockwise:",
    "complete": ":white_check_mark:",
    "error": ":warning:",
}


def format_task_card(turn: "ConversationTurn", status: str = "in_progress") -> str:
    """Return mrkdwn string for a task card (used in streaming append).

    Maps agent dispatch/completion to a compact status line.
    """
    icon = _TASK_STATUS_ICON.get(status, ":gear:")
    agents = ", ".join(turn.selectedAgents or [turn.actor])
    emoji = AGENT_EMOJI.get(agents.split(",")[0].strip(), "\U0001f916")
    reason = _truncate(turn.thoughts or "", 200)
    return f"{icon} {emoji} *{agents}* {reason}"


def format_plan_block(event_id: str, tasks: list[dict[str, str]]) -> list[dict]:
    """Return Block Kit blocks for a task plan (non-streaming fallback).

    Each task dict has 'agent', 'status', and optional 'text'.
    """
    lines = [f"*Plan for `{event_id}`*"]
    for t in tasks:
        icon = _TASK_STATUS_ICON.get(t.get("status", "in_progress"), ":gear:")
        lines.append(f"{icon} *{t['agent']}*: {t.get('text', '')}")
    return [_section("\n".join(lines))]


SOURCE_EMOJI: dict[str, str] = {
    "chat": ":speech_balloon:",
    "slack": ":slack:",
    "aligner": ":chart_with_upwards_trend:",
    "headhunter": ":gitlab:",
}


def resolve_source_emoji(event_dict: dict) -> str:
    """Resolve source emoji with context-awareness for headhunter events.

    GitHub-sourced headhunter events use :github: instead of :gitlab:.
    """
    source = event_dict.get("source", "")
    if source == "headhunter":
        evidence = event_dict.get("evidence", {})
        if isinstance(evidence, dict) and evidence.get("github_context"):
            return ":github:"
    return SOURCE_EMOJI.get(source, ":gear:")

STATUS_EMOJI: dict[str, str] = {
    "new": ":new:",
    "active": ":zap:",
    "deferred": ":double_vertical_bar:",
    "closed": ":white_check_mark:",
}

SUBJECT_EMOJI: dict[str, str] = {
    "service": "",
    "kargo_stage": ":kargo:",
    "system": ":female-technologist:",
    "jira": ":jira:",
    "github_issue": ":github:",
    "ci_gating": ":gear:",
}

SUBJECT_LABEL: dict[str, str] = {
    "service": "Service",
    "kargo_stage": "Stage",
    "system": "System",
    "jira": "Jira Issue",
    "github_issue": "GitHub Issue",
    "ci_gating": "CI Gating",
}


def build_access_denied_home_view() -> dict:
    """Build a limited Home tab view for users not authorized by the access gate.

    Pure function -- no I/O, no Slack API calls.
    Returns a complete views.publish payload with the same shape as build_home_tab_view.
    """
    return {
        "type": "home",
        "blocks": [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "Darwin - AI Operations Agent"},
            },
            {"type": "divider"},
            _section(
                ":lock: *Access Required*\n\n"
                "You don't have access to Darwin yet. "
                "Contact the app maintainer to be added to the Darwin users group."
            ),
            {"type": "divider"},
        ],
    }


def build_onboarding_home_tab_view(nonce: str = "") -> dict:
    """Build a banner-only Home tab view prompting un-onboarded users to complete onboarding."""
    from .onboarding_blocks import build_onboarding_cta_blocks

    return {
        "type": "home",
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": "Darwin - AI Operations Agent"}},
            {"type": "divider"},
            *build_onboarding_cta_blocks(
                nonce=nonce,
                text="Welcome to Darwin! Complete one-time onboarding to create and manage events.",
            ),
        ],
    }


def build_home_tab_view(
    active_events: list[dict],
    recent_closed: list[dict],
    agents: list[dict],
    dashboard_url: str = "",
) -> dict:
    """Build a Slack Home tab view with active events, closures, agent status, and actions.

    All arguments are plain dicts -- no model imports at call time.
    Returns a complete views.publish view payload.
    """
    blocks: list[dict] = []

    blocks.append({
        "type": "header",
        "text": {"type": "plain_text", "text": "Darwin Operations Center"},
    })
    blocks.append({"type": "divider"})

    # --- Active Events ---
    blocks.append(_section(":zap: *Active Events*"))
    if active_events:
        for evt in active_events[:10]:
            subj_type = evt.get("subject_type", "service")
            if subj_type == "service" and "@kargo-" in evt.get("service", ""):
                subj_type = "kargo_stage"
            src_icon = SUBJECT_EMOJI.get(subj_type) or resolve_source_emoji(evt)
            status_icon = STATUS_EMOJI.get(evt.get("status", ""), ":gear:")
            reason = _escape_slack_mrkdwn(_truncate(evt.get("reason", ""), 120))
            evt_id = evt.get("id", "?")
            svc = _escape_slack_mrkdwn(str(evt.get("service", "general")))
            label = SUBJECT_LABEL.get(subj_type, "Service")
            turns = evt.get("turns", 0)
            display_subject = svc
            if subj_type == "jira":
                jira_ref = _format_jira_ref(evt.get("jira_key"), evt.get("issue_url"))
                if jira_ref:
                    display_subject = jira_ref
            raw_title = evt.get("title")
            detail = _escape_slack_mrkdwn(_truncate(raw_title, 120)) if raw_title else reason
            line = f"{status_icon} `{evt_id}` {src_icon} *{label}: {display_subject}* -- {detail} _({turns} turns)_"
            blocks.append(_section(line))
    else:
        blocks.append(_section("_No active events. All systems nominal._"))

    blocks.append({"type": "divider"})

    # --- Recent Closures ---
    blocks.append(_section(":white_check_mark: *Recently Closed* (last 24h)"))
    if recent_closed:
        lines = []
        for evt in recent_closed[:8]:
            evt_id = evt.get("id", "?")
            svc = _escape_slack_mrkdwn(str(evt.get("service", "general")))
            summary = _escape_slack_mrkdwn(_truncate(evt.get("summary", ""), 100))
            lines.append(f"- `{evt_id}` *{svc}* -- {summary}")
        blocks.append(_section("\n".join(lines)))
    else:
        blocks.append(_section("_No events closed in the last 24 hours._"))

    blocks.append({"type": "divider"})

    # --- Agent Status ---
    blocks.append(_section(":robot_face: *Connected Agents*"))
    if agents:
        lines = []
        for a in agents:
            role = a.get("role", "unknown")
            emoji = AGENT_EMOJI.get(role, ":gear:")
            busy = ":red_circle:" if a.get("busy") else ":large_green_circle:"
            evt_id = a.get("current_event_id", "")
            status = f"working on `{evt_id}`" if evt_id else "idle"
            lines.append(f"{busy} {emoji} *{role}* -- {status}")
        blocks.append(_section("\n".join(lines)))
    else:
        blocks.append(_section("_No agents connected._"))

    blocks.append({"type": "divider"})

    # --- Quick Actions ---
    action_elements: list[dict] = [
        {
            "type": "button",
            "text": {"type": "plain_text", "text": "Create Event"},
            "style": "primary",
            "action_id": "darwin_home_create_event",
        },
    ]
    if dashboard_url:
        action_elements.append({
            "type": "button",
            "text": {"type": "plain_text", "text": "Open Dashboard"},
            "url": dashboard_url,
            "action_id": "darwin_home_open_dashboard",
        })
    blocks.append({"type": "actions", "elements": action_elements})

    return {"type": "home", "blocks": blocks}


def create_feedback_block() -> list:
    """Return ContextActionsBlock with feedback thumbs up/down buttons."""
    from slack_sdk.models.blocks import (
        ContextActionsBlock, FeedbackButtonsElement, FeedbackButtonObject,
    )
    return [ContextActionsBlock(elements=[
        FeedbackButtonsElement(
            action_id="darwin_feedback",
            positive_button=FeedbackButtonObject(
                text="Helpful", value="positive",
                accessibility_label="Submit positive feedback",
            ),
            negative_button=FeedbackButtonObject(
                text="Not helpful", value="negative",
                accessibility_label="Submit negative feedback",
            ),
        ),
    ])]
