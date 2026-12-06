# BlackBoard/src/channels/slack_iam_blocks.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure Slack Block Kit builders for join & assistance admin DM cards.
# 2. [Security]: Escape & < > via _escape_mrkdwn on unredacted identity lines; redact_pii + escape notes.
"""Pure Block Kit builders for interactive IAM join & assistance Slack admin cards."""
from __future__ import annotations

from typing import Any, Callable
from ..iam.records import AssistanceRequestRecord, JoinRequestRecord
from ..utils.prompt_sanitize import sanitize_untrusted_line


_NAME_TRANS = str.maketrans({"(": "[", ")": "]", "*": "", "_": "", "~": "", "`": ""})


def _escape_mrkdwn(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _identity_line(email: str, display_name: str = "") -> str:
    clean_email = _escape_mrkdwn(sanitize_untrusted_line(email, max_len=160, redact=False))
    raw_name = sanitize_untrusted_line(display_name, max_len=120, redact=False).translate(_NAME_TRANS).strip() if display_name else ""
    clean_name = _escape_mrkdwn(raw_name) if raw_name else ""
    return f"*{clean_name}* ({clean_email})" if clean_name and clean_name != clean_email else f"*{clean_email}*"


def _safe_note(message: str) -> str:
    return _escape_mrkdwn(sanitize_untrusted_line(message, max_len=400, redact=True)) if message and message.strip() else ""


def _btn(text: str, action_id: str, value: str, *, style: str | None = None) -> dict[str, Any]:
    el: dict[str, Any] = {"type": "button", "text": {"type": "plain_text", "text": text}, "action_id": action_id, "value": value}
    if style:
        el["style"] = style
    return el


def build_join_request_card_blocks(
    record: JoinRequestRecord, *, requester_display_name: str = "", token_fn: Callable[[str], str],
) -> list[dict[str, Any]]:
    """Build interactive DM card blocks for a pending team join request."""
    who, team, role = _identity_line(record.requester_email, requester_display_name), _escape_mrkdwn(record.team_slug), _escape_mrkdwn(record.requested_role)
    note = _safe_note(record.message)
    body = f":busts_in_silhouette: *Team Join Request*\n{who} requested `{role}` access to `{team}`." + (f"\n> {note}" if note else "")
    btns = (
        ([_btn("Approve as Maintainer", "darwin_iam_join_maintainer", token_fn("maintainer"))] if record.requested_role == "maintainer" else [])
        + [
            _btn("Approve as Member", "darwin_iam_join_member", token_fn("member"), style="primary"),
            _btn("Approve as Viewer", "darwin_iam_join_viewer", token_fn("viewer")),
            _btn("Reject", "darwin_iam_join_reject", token_fn("reject"), style="danger"),
        ]
    )
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": body}},
        {"type": "actions", "elements": btns},
    ]


def format_frozen_join_card_blocks(
    record: JoinRequestRecord, *, actor_email: str = "", requester_display_name: str = "",
) -> list[dict[str, Any]]:
    """Render frozen summary blocks replacing action buttons after a join decision."""
    who, team = _identity_line(record.requester_email, requester_display_name), _escape_mrkdwn(record.team_slug)
    actor = _escape_mrkdwn(sanitize_untrusted_line(record.decided_by or actor_email or "admin", max_len=160, redact=False))
    icon = ":white_check_mark:" if record.status == "approved" else ":x:"
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": f":busts_in_silhouette: *Team Join Request* (`{team}`)\n{who}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"{icon} *{_escape_mrkdwn(record.status)}* (by {actor})"}},
    ]


def build_assistance_card_blocks(
    record: AssistanceRequestRecord, *, requester_display_name: str = "", token_fn: Callable[[str], str],
) -> list[dict[str, Any]]:
    """Build interactive DM card blocks for a pending platform-admin assistance request."""
    who, note = _identity_line(record.requester_email, requester_display_name), _safe_note(record.message)
    body = f":sos: *Onboarding Assistance Request*\n{who} requested help getting team access (assign team in `/admin` Inbox first if needed)." + (f"\n> {note}" if note else "")
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": body}},
        {"type": "actions", "elements": [_btn("Resolve Assistance", "darwin_iam_assist_resolve", token_fn("resolve"), style="primary")]},
    ]


def format_frozen_assistance_card_blocks(
    record: AssistanceRequestRecord, *, actor_email: str = "", requester_display_name: str = "",
) -> list[dict[str, Any]]:
    """Render frozen summary blocks replacing action buttons after resolving assistance."""
    who = _identity_line(record.requester_email, requester_display_name)
    actor = _escape_mrkdwn(sanitize_untrusted_line(record.resolved_by or actor_email or "admin", max_len=160, redact=False))
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": f":sos: *Onboarding Assistance Request*\n{who}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f":white_check_mark: *resolved* (by {actor})"}},
    ]
