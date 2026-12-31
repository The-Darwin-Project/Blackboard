# BlackBoard/src/agents/handlers_integration.py
# @ai-rules:
# 1. [Pattern]: Group D "external integration" handlers. I/O-heavy, Brain-state-light.
# 2. [Constraint]: No Brain import. All state access via ToolContext protocol.
# 3. [Pattern]: Every handler returns bool (True = re-invoke LLM, False = stop).
# 4. [Constraint]: Called within per-event asyncio.Lock — MUST NOT re-acquire.
# 5. [Gotcha]: notify_user_slack uses _resolve_slack_user (extracted as standalone helper).
# 6. [Constraint]: handle_ask_release_ai enforces ancestry loop guard and dynamic caller identity ({event_id}@{domain}) with PII redaction on all error streams.
# 7. [Security]: Jira handlers validate URLs (strict alpha-TLD RFC 1123 HTTPS, socket.inet_aton + internal-suffix reject, strict JIRA_ALLOWED_HOSTS, safe path, follow_redirects=False), keys (normalize_and_validate_jira_key), filenames (ASCII basename .md/.txt/.json), mutating event binding (_check_jira_event_binding; fetch stays open for sibling/parent reads), and redact secrets via redact_secrets_only before outbound comment/attachment calls; attachments use multipart POST without Content-Type and validate JSON id.
"""Group D: 12 external integration tool handlers."""
from __future__ import annotations

import asyncio
import base64
import inspect
import ipaddress
import json
import logging
import os
import re
import socket
import time
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlparse

import httpx

from ..models import ConversationTurn
from ..slack_gate import SlackAccessGate
from ..utils import redact_pii, redact_secrets_only
from ..utils.jira_context import extract_jira_context, normalize_and_validate_jira_key
from ..utils.maintainers import is_slack_recipient_allowed, resolve_maintainer_emails
from ..utils.prompt_sanitize import sanitize_kargo_id, sanitize_untrusted_line
from ..utils.vcs_target import parse_vcs_target_url
from .tool_gates import NON_AGENT_ACTORS

if TYPE_CHECKING:
    from .tool_router import ToolContext

logger = logging.getLogger("darwin.brain")

# Mirrors brain.py's _THOUGHT_SIG_V2 (duplicated, not imported -- this module's
# @ai-rules forbid importing Brain). With V2 off, notify turns must not persist
# response_parts: FC-bearing parts would replay as an unanswered model functionCall.
_THOUGHT_SIG_V2 = os.environ.get("BRAIN_THOUGHT_SIG_V2", "false").lower() in ("true", "1", "yes")


# ---------------------------------------------------------------------------
# Helpers (extracted from Brain static/private methods)
# ---------------------------------------------------------------------------
def _resolve_maintainer_enum(event) -> list[str]:
    """Extract valid maintainer emails from event evidence + static config.

    Thin wrapper around the shared resolver in src/utils/maintainers.py -- kept as a
    standalone function (not imported from Brain) per this module's no-Brain-import
    constraint. See that module for source precedence and env-fallback selection.
    """
    return resolve_maintainer_emails(event)


async def _resolve_slack_user(slack_channel, user_email: str, event_doc) -> str | None:
    """Resolve an allowed user_email or Slack user ID to a Slack user ID (no cross-user fallback)."""
    if not isinstance(user_email, str):
        return None
    target = user_email.strip()
    if not target:
        return None
    if target.startswith("U") and target.isalnum():
        return target

    if "@" in target:
        try:
            info = await slack_channel._app.client.users_lookupByEmail(email=target)
            return info["user"]["id"]
        except Exception as exc:
            logger.debug("Slack user lookup failed for '%s': %s", target, exc)
            return None

    return None


# ---------------------------------------------------------------------------
# notify_user_slack
# ---------------------------------------------------------------------------
async def handle_notify_user_slack(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    user_email = args.get("user_email", "")
    message = args.get("message", "")
    slack_channel = ctx.get_slack_channel()
    bb = ctx.get_blackboard()
    if not slack_channel:
        result_text = "Slack integration not available. Cannot send notification."
        await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.3)])
    elif not isinstance(user_email, str) or not isinstance(message, str):
        turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="tool_result",
            thoughts="Invalid parameter type: user_email and message must be strings.",
            waitingFor="notify_user_slack",
            response_parts=response_parts if _THOUGHT_SIG_V2 else None,
        )
        await ctx.append_and_broadcast(event_id, turn)
        await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.0)])
        return True
    elif not user_email.strip() or not message.strip():
        result_text = "Missing user_email or message parameter."
        await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.3)])
    else:
        try:
            user_email = user_email.strip()
            event_doc = await bb.get_event(event_id)
            allowed, allowed_list = is_slack_recipient_allowed(user_email, event_doc)
            if not allowed:
                if event_doc is None:
                    deny_text = (
                        f"Cannot notify '{user_email}': event '{event_id}' not found "
                        "(fail-closed allowlist check)."
                    )
                elif allowed_list:
                    deny_text = (
                        f"Recipient '{user_email}' is not allowed for this event. "
                        f"Allowed recipients: {', '.join(allowed_list)}."
                    )
                else:
                    deny_text = (
                        f"Recipient '{user_email}' denied: allowlist is empty for this event."
                    )
                logger.warning(
                    "notify_user_slack denied for event=%s recipient=%r allowed=%s",
                    event_id, user_email, allowed_list,
                )
                turn = ConversationTurn(
                    turn=0,
                    actor="brain",
                    action="tool_result",
                    thoughts=deny_text,
                    waitingFor="notify_user_slack",
                    response_parts=response_parts if _THOUGHT_SIG_V2 else None,
                )
                await ctx.append_and_broadcast(event_id, turn)
                await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.0)])
                return True

            gate = getattr(slack_channel, "_access_gate", None)
            if isinstance(gate, SlackAccessGate):
                deny_text = None
                if "@" in user_email:
                    if not gate.check(user_email):
                        deny_text = (
                            f"Recipient '{user_email}' denied by Slack access gate "
                            "(not an authorized group member or maintainer)."
                        )
                else:
                    if event_doc is not None and user_email == getattr(event_doc, "slack_user_id", None):
                        pass
                    else:
                        try:
                            resp = await slack_channel._app.client.users_info(user=user_email)
                            user_obj = resp.get("user")
                            profile_obj = user_obj.get("profile") if user_obj else None
                            resolved_email = profile_obj.get("email") if profile_obj else None
                            if not resolved_email or not gate.check(resolved_email):
                                deny_text = (
                                    f"Recipient '{user_email}' denied by Slack access gate "
                                    "(not an authorized group member or maintainer)."
                                )
                        except Exception:
                            deny_text = (
                                f"Recipient '{user_email}' denied by Slack access gate "
                                "(could not resolve email)."
                            )
                if deny_text:
                    logger.warning(
                        "notify_user_slack denied by SlackAccessGate for event=%s",
                        event_id,
                    )
                    turn = ConversationTurn(
                        turn=0,
                        actor="brain",
                        action="tool_result",
                        thoughts=deny_text,
                        waitingFor="notify_user_slack",
                        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
                    )
                    await ctx.append_and_broadcast(event_id, turn)
                    await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.0)])
                    return True

            slack_user_id = await _resolve_slack_user(slack_channel, user_email, event_doc)
            if not slack_user_id:
                result_text = f"Could not resolve Slack user for '{user_email}'. No valid maintainer found."
                turn = ConversationTurn(
                    turn=(await ctx.next_turn_number(event_id)),
                    actor="brain", action="notify",
                    thoughts=result_text, waitingFor="notify_user_slack",
                    response_parts=response_parts if _THOUGHT_SIG_V2 else None,
                )
                await ctx.append_and_broadcast(event_id, turn)
                await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.0)])
                return True
            dm = await slack_channel._app.client.conversations_open(users=slack_user_id)
            dm_channel = dm["channel"]["id"]
            is_bidirectional = (
                event_doc
                and not event_doc.slack_thread_ts
                and event_doc.source != "chat"
            )
            dashboard_url = os.environ.get("DARWIN_DASHBOARD_URL", "")
            event_link = f"\n<{dashboard_url}/events/{event_id}|View in Darwin Dashboard>" if dashboard_url else ""
            full_dm_text = (
                f":bell: *Darwin Notification*\n\n"
                f"{message}{event_link}\n\n"
                f"_Reply in this thread to follow up on this event._\n\n"
                f"_AI-generated by Darwin Brain. Review for accuracy before acting._"
            )

            logger.info(f"notify_user_slack: user={slack_user_id} dm_channel={dm_channel} event={event_id} bidirectional={is_bidirectional}")

            if is_bidirectional:
                event_context = f"*Event:* {event_doc.event.reason[:200]}\n\n"
                bidir_text = f":bell: *Darwin Notification*\n\n{event_context}{message}{event_link}\n\n_Reply in this thread to follow up on this event._\n\n_AI-generated by Darwin Brain. Review for accuracy before acting._"
                result = await slack_channel._app.client.chat_postMessage(channel=dm_channel, text=bidir_text)
                msg_ts = result["ts"]
                await bb.set_slack_mapping(dm_channel, msg_ts, event_id)
                await bb.update_event_slack_context(event_id, dm_channel, msg_ts, slack_user_id)
                if event_doc.conversation:
                    from ..channels.formatter import build_event_report_md
                    report_md = build_event_report_md(event_doc)
                    try:
                        await slack_channel._app.client.files_upload_v2(
                            channel=dm_channel,
                            thread_ts=msg_ts,
                            content=report_md,
                            filename=f"{event_id}-report.md",
                            title=f"Event {event_id} -- Conversation Report",
                            initial_comment="Conversation history up to this point:",
                        )
                    except Exception as e:
                        logger.warning(f"Failed to upload conversation report for {event_id}: {e}")
                logger.info(f"Slack notification sent to {user_email} for event {event_id} (thread={msg_ts}, bidirectional)")
                result_text = f"Slack DM sent to {user_email}. They can reply in the thread to interact with this event."

            elif slack_channel._infra_channel:
                if not event_doc.slack_thread_ts:
                    await slack_channel.open_infra_thread(event_doc, event_doc.event.reason)
                    event_doc = await bb.get_event(event_id)

                dm_text = full_dm_text
                if event_doc and event_doc.slack_thread_ts:
                    try:
                        await slack_channel._app.client.chat_postMessage(
                            channel=event_doc.slack_channel_id,
                            thread_ts=event_doc.slack_thread_ts,
                            text=f":bell: *Notification for <@{slack_user_id}>*\n\n{message}",
                        )
                        workspace = os.environ.get("SLACK_WORKSPACE_DOMAIN", "app.slack.com/client")
                        ts_nodot = event_doc.slack_thread_ts.replace(".", "")
                        thread_link = f"https://{workspace}/archives/{event_doc.slack_channel_id}/p{ts_nodot}"
                        dm_text = (
                            f":bell: *Darwin Notification*\n\n"
                            f"{message[:500]}\n\n"
                            f":point_right: <{thread_link}|Continue in #darwin-infra>\n\n"
                            f"_Reply here or in the thread above to interact with this event._\n\n"
                            f"_AI-generated by Darwin Brain. Review for accuracy before acting._"
                        )
                        logger.info(f"notify_user_slack: posted to infra thread {event_doc.slack_channel_id}/{event_doc.slack_thread_ts}")
                    except Exception as e:
                        logger.warning(f"Infra thread notification failed for {event_id}, DM-only fallback: {e}")

                dm_result = await slack_channel._app.client.chat_postMessage(channel=dm_channel, text=dm_text)
                await bb.set_slack_mapping(dm_channel, dm_result["ts"], event_id)
                result_text = f"Notification sent to {user_email} (infra thread + DM pointer)." if dm_text != full_dm_text else f"Slack DM sent to {user_email}. They can reply in the thread to follow up."
                logger.info(f"notify_user_slack: DM sent to {user_email} for {event_id}")

            else:
                dm_result = await slack_channel._app.client.chat_postMessage(channel=dm_channel, text=full_dm_text)
                await bb.set_slack_mapping(dm_channel, dm_result["ts"], event_id)
                logger.info(f"Slack notification sent to {user_email} for event {event_id} (DM-only, no infra channel)")
                result_text = f"Slack DM sent to {user_email}. They can reply in the thread to follow up."
        except Exception as e:
            result_text = f"Failed to send Slack DM to {user_email}: {e}"
            logger.warning(f"Slack notification failed for {user_email}: {e}")
            await ctx.emit_pulse(event_id, [("tool:notify_user_slack", "tool", 0.0)])

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="notify",
        thoughts=result_text,
        waitingFor="notify_user_slack",
        response_parts=response_parts if _THOUGHT_SIG_V2 else None,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# Jira validation, redaction, and attachment helpers
# ---------------------------------------------------------------------------
_MAX_ATTACHMENT_BYTES = 512 * 1024
_ATTACHMENT_MIME_TYPES: dict[str, str] = {
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}
_RFC1123_FQDN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z]{2,63}$"
)
_INTERNAL_DNS_SUFFIXES = (".internal", ".local", ".svc", ".cluster.local", ".lan", ".home", ".arpa")
_SAFE_BASE_PATH_RE = re.compile(r"(?:/[A-Za-z0-9._-]+)*")
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,250}$")
_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def _validate_jira_base_url(jira_url: object, *, allowed_hosts: set[str] | None = None) -> str:
    """Validate Jira base URL (HTTPS alpha-TLD FQDN, safe path, strict allowlist; no IP/internal)."""
    if not isinstance(jira_url, str):
        raise ValueError("Invalid JIRA_URL: expected a string.")
    raw = jira_url.strip()
    if not raw or not raw.isascii() or "\\" in raw or "?" in raw or "#" in raw or _CTRL_CHARS_RE.search(raw):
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


def _prepare_jira_request(issue_key: object) -> tuple[str, str, str] | None:
    """Return (safe_jira_url, safe_key, auth_header), or None when Jira is not configured."""
    jira_url = os.getenv("JIRA_URL", "")
    jira_email = os.getenv("JIRA_EMAIL", "")
    jira_token = os.getenv("JIRA_API_TOKEN", "")
    if not jira_url or not jira_token:
        return None
    safe_key = normalize_and_validate_jira_key(issue_key)
    safe_jira_url = _validate_jira_base_url(jira_url)
    auth = base64.b64encode(f"{jira_email}:{jira_token}".encode()).decode()
    return safe_jira_url, safe_key, f"Basic {auth}"


async def _check_jira_event_binding(
    ctx: ToolContext,
    event_id: str,
    safe_key: str,
    *,
    require_jira_event: bool,
) -> object | None:
    """Verify the target Jira issue key matches the event's bound jira_context."""
    event = await ctx.get_blackboard().get_event(event_id)
    if require_jira_event and event is None:
        raise ValueError(f"Event '{event_id}' not found for Jira event binding check.")
    if event is not None:
        is_jira, bound_key = extract_jira_context(event)
        if is_jira and not bound_key:
            raise ValueError(f"Jira event '{event_id}' is missing a bound issue key.")
        if bound_key and safe_key != bound_key:
            raise ValueError(f"Issue key '{safe_key}' does not match bound event issue '{bound_key}'.")
        if require_jira_event and not (is_jira and bound_key):
            raise ValueError(f"Event '{event_id}' is not bound to a Jira issue.")
    return event


async def _emit_tool_result(
    ctx: ToolContext,
    event_id: str,
    tool_name: str,
    result_text: str,
    response_parts: list[dict] | None,
) -> bool:
    """Append and broadcast a Brain tool_result ConversationTurn and return True."""
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor=tool_name,
        thoughts=result_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


def _sanitize_attachment_filename(filename: object) -> tuple[str, str]:
    """Validate strict ASCII basename-only filename and return (safe_name, mime_type)."""
    if not isinstance(filename, str):
        raise ValueError("Invalid filename: expected a string.")
    name = filename.strip()
    if not name or not name.isascii() or ".." in name or not _SAFE_FILENAME_RE.fullmatch(name):
        raise ValueError(f"Invalid filename: {filename!r}")
    if len(name.encode("utf-8")) > 255 or os.path.basename(name) != name:
        raise ValueError(f"Invalid filename: {filename!r}")
    stem, ext = os.path.splitext(name)
    mime_type = _ATTACHMENT_MIME_TYPES.get(ext.lower())
    if not stem or not mime_type:
        raise ValueError(f"Invalid filename extension: {filename!r} (allowed: .md, .txt, .json)")
    return name, mime_type


def _extract_raw_attachment_markdown_with_meta(
    event: object,
    source: str,
    *,
    redact: bool = False,
) -> tuple[str, str]:
    """Extract raw unescaped, untruncated markdown from deliverable ConversationTurn objects."""
    if event is None or source != "latest_agent_report":
        return "", ""
    conversation = getattr(event, "conversation", None) or []
    deliverables: list[tuple[int, str, str]] = []
    last_raw: tuple[str, str] | None = None
    for idx, turn in enumerate(conversation, start=1):
        actor = getattr(turn, "actor", None)
        action = getattr(turn, "action", None)
        if not actor or actor in NON_AGENT_ACTORS or actor == "cortex" or action not in ("execute", "plan"):
            continue
        for field_name in ("plan", "result", "evidence", "thoughts"):
            val = getattr(turn, field_name, None)
            if isinstance(val, str) and val.strip():
                if last_raw == (actor, val):
                    break
                last_raw = (actor, val)
                if redact:
                    raw_bytes = len(val.encode("utf-8"))
                    if raw_bytes > 2 * _MAX_ATTACHMENT_BYTES:
                        raise ValueError(
                            f"Attachment pre-redaction size ({raw_bytes} bytes) exceeds limit ({2 * _MAX_ATTACHMENT_BYTES} bytes)."
                        )
                    body = redact_secrets_only(val)
                    if not body.strip():
                        break
                else:
                    body = val
                turn_num = getattr(turn, "turn", 0) or idx
                deliverables.append((turn_num, actor, body))
                break
    if not deliverables:
        return "", ""
    if len(deliverables) == 1:
        return deliverables[0][2], ""
    sep = "\n\n---\n\n"
    sep_bytes = len(sep.encode("utf-8"))
    sections = [f"<!-- {actor} (turn {turn_num}) -->\n{body}" for turn_num, actor, body in deliverables]
    joined = sep.join(sections)
    if len(joined.encode("utf-8")) <= _MAX_ATTACHMENT_BYTES:
        return joined, ""
    kept_sections: list[str] = []
    total_bytes = 0
    cut_idx = len(sections)
    for idx in range(len(sections) - 1, -1, -1):
        sec = sections[idx]
        sec_bytes = len(sec.encode("utf-8"))
        added = sec_bytes if not kept_sections else sep_bytes + sec_bytes
        if total_bytes + added <= _MAX_ATTACHMENT_BYTES:
            kept_sections.append(sec)
            total_bytes += added
            cut_idx = idx
        else:
            break
    if not kept_sections:
        omitted = deliverables[:-1]
        result_text = deliverables[-1][2]
    else:
        kept_sections.reverse()
        omitted = deliverables[:cut_idx]
        result_text = sep.join(kept_sections)
    omitted_actors = list(dict.fromkeys(a for _, a, _ in omitted))
    trimming_notice = (
        f"Note: omitted {len(omitted)} earlier deliverable turn(s) "
        f"({', '.join(omitted_actors)}) to stay within the 512 KiB attachment limit."
    )
    return result_text, trimming_notice


def _extract_raw_attachment_markdown(event: object, source: str) -> str:
    """Extract raw unescaped, untruncated markdown from event ConversationTurn objects."""
    return _extract_raw_attachment_markdown_with_meta(event, source)[0]


# ---------------------------------------------------------------------------
# fetch_jira_issue
# ---------------------------------------------------------------------------
async def handle_fetch_jira_issue(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    issue_key = args.get("issue_key", "")
    try:
        prepared = _prepare_jira_request(issue_key)
    except ValueError as exc:
        result_text = f"Invalid Jira fetch request: {exc}. No outbound call made."
    else:
        if prepared is None:
            result_text = "Jira not configured (JIRA_URL or JIRA_API_TOKEN missing). Proceeding without Jira context."
        else:
            safe_jira_url, safe_key, auth_header = prepared
            try:
                async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                    resp = await client.get(
                        f"{safe_jira_url}/rest/api/3/issue/{safe_key}",
                        headers={"Authorization": auth_header},
                        params={"fields": "summary,description,issuetype,priority,status,comment,issuelinks,subtasks,parent,labels,components,fixVersions"},
                    )
                if resp.status_code == 404:
                    result_text = f"Jira issue {safe_key} not found."
                elif resp.status_code == 429:
                    result_text = "Jira rate limited. Proceeding without additional context."
                elif resp.status_code >= 400:
                    result_text = f"Jira fetch failed ({resp.status_code}). Proceeding without context."
                else:
                    from .headhunter_jira import format_jira_for_llm
                    result_text = format_jira_for_llm(resp.json())
            except Exception as e:
                result_text = f"Jira fetch error ({type(e).__name__}): {redact_pii(str(e))[:200]}. Proceeding without context."
    return await _emit_tool_result(ctx, event_id, "fetch_jira_issue", result_text, response_parts)


# ---------------------------------------------------------------------------
# comment_jira_issue
# ---------------------------------------------------------------------------
async def handle_comment_jira_issue(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    issue_key = args.get("issue_key", "")
    comment_text = args.get("comment", "")
    mention_reporter = args.get("mention_reporter", False)
    try:
        prepared = _prepare_jira_request(issue_key)
    except ValueError as exc:
        result_text = f"Invalid Jira comment request: {exc}. No outbound call made."
    else:
        if prepared is None:
            result_text = "Cannot comment on Jira: not configured."
        elif not isinstance(comment_text, str) or not comment_text.strip():
            result_text = "Invalid Jira comment request: comment must be a non-empty string. No outbound call made."
        else:
            safe_jira_url, safe_key, auth_header = prepared
            try:
                await _check_jira_event_binding(ctx, event_id, safe_key, require_jira_event=False)
            except ValueError as exc:
                result_text = f"Invalid Jira comment request: {exc}. No outbound call made."
            except Exception as exc:
                result_text = f"Jira comment binding error ({type(exc).__name__}): {redact_pii(str(exc))[:200]}. No outbound call made."
            else:
                try:
                    from marklassian import markdown_to_adf
                    safe_comment = redact_secrets_only(comment_text)
                    adf_doc = markdown_to_adf(safe_comment)
                    if mention_reporter:
                        reporter_id = await _get_jira_reporter(safe_key, safe_jira_url, auth_header)
                        if reporter_id:
                            mention_node = {"type": "paragraph", "content": [
                                {"type": "mention", "attrs": {"id": reporter_id, "text": "@reporter", "accessLevel": ""}},
                                {"type": "text", "text": " "},
                            ]}
                            adf_doc["content"].insert(0, mention_node)
                    adf_body = {"body": adf_doc}
                    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                        resp = await client.post(
                            f"{safe_jira_url}/rest/api/3/issue/{safe_key}/comment",
                            headers={"Authorization": auth_header, "Content-Type": "application/json"},
                            json=adf_body,
                        )
                    if resp.status_code < 300:
                        result_text = f"Comment posted to {safe_key}. Jira communication complete -- proceed with next action."
                        if os.getenv("HEADHUNTER_JIRA_BOT_ACCOUNT_ID", ""):
                            result_text += (
                                " Note: this comment was posted as the bot's own Jira account."
                                " The Headhunter Jira daemon ignores bot-authored comments for"
                                " re-analysis triggering. If you intended to request re-analysis,"
                                " a human watcher must @mention the bot from their own Jira account."
                            )
                            logger.info(
                                "comment_jira_issue: comment posted to %s as bot account (bot-authored comments do not trigger reeval)",
                                safe_key,
                            )
                    else:
                        result_text = f"Failed to comment on {safe_key}: {resp.status_code}"
                except Exception as e:
                    result_text = f"Jira comment error ({type(e).__name__}): {redact_pii(str(e))[:200]}"
    logger.info(
        "comment_jira_issue: event=%s issue=%r result=%s",
        event_id,
        sanitize_untrusted_line(issue_key, max_len=64),
        sanitize_untrusted_line(result_text, max_len=100),
    )
    return await _emit_tool_result(ctx, event_id, "comment_jira_issue", result_text, response_parts)


async def _get_jira_reporter(issue_key: str, jira_url: str, auth_header: str) -> str:
    """Fetch the reporter accountId for a Jira issue."""
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            resp = await client.get(
                f"{jira_url}/rest/api/3/issue/{issue_key}",
                headers={"Authorization": auth_header},
                params={"fields": "reporter"},
            )
        if resp.status_code < 300:
            return resp.json().get("fields", {}).get("reporter", {}).get("accountId", "")
    except Exception as e:
        logger.debug("Failed to fetch reporter for %r: %s", sanitize_untrusted_line(issue_key, max_len=64), redact_pii(str(e))[:120])
    return ""


# ---------------------------------------------------------------------------
# transition_jira_issue
# ---------------------------------------------------------------------------
async def handle_transition_jira_issue(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    issue_key = args.get("issue_key", "")
    target_status = args.get("target_status", "")
    try:
        prepared = _prepare_jira_request(issue_key)
    except ValueError as exc:
        result_text = f"Invalid Jira transition request: {exc}. No outbound call made."
    else:
        if prepared is None:
            result_text = "Cannot transition Jira issue: not configured."
        elif not isinstance(target_status, str) or not target_status.strip():
            result_text = "Invalid Jira transition request: target_status must be a non-empty string. No outbound call made."
        else:
            safe_jira_url, safe_key, auth_header = prepared
            try:
                await _check_jira_event_binding(ctx, event_id, safe_key, require_jira_event=True)
            except ValueError as exc:
                result_text = f"Invalid Jira transition request: {exc}. No outbound call made."
            except Exception as exc:
                result_text = f"Jira transition binding error ({type(exc).__name__}): {redact_pii(str(exc))[:200]}. No outbound call made."
            else:
                try:
                    headers = {"Authorization": auth_header, "Content-Type": "application/json"}
                    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                        tr_resp = await client.get(
                            f"{safe_jira_url}/rest/api/3/issue/{safe_key}/transitions",
                            headers=headers,
                        )
                    if tr_resp.status_code >= 400:
                        result_text = f"Failed to get transitions for {safe_key}: {tr_resp.status_code}"
                    else:
                        transitions = tr_resp.json().get("transitions", [])
                        match = next(
                            (t for t in transitions if t["name"].lower() == target_status.lower()),
                            None,
                        )
                        if not match:
                            available = [t["name"] for t in transitions]
                            result_text = f"Transition '{target_status}' not available for {safe_key}. Available: {available}"
                        else:
                            async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                                post_resp = await client.post(
                                    f"{safe_jira_url}/rest/api/3/issue/{safe_key}/transitions",
                                    headers=headers,
                                    json={"transition": {"id": match["id"]}},
                                )
                            if post_resp.status_code < 300:
                                result_text = f"{safe_key} transitioned to '{target_status}'. Jira status updated -- proceed with next action."
                            else:
                                result_text = f"Transition failed for {safe_key}: {post_resp.status_code}"
                except Exception as e:
                    result_text = f"Jira transition error ({type(e).__name__}): {redact_pii(str(e))[:200]}"
    logger.info(
        "transition_jira_issue: event=%s issue=%r target=%r result=%s",
        event_id,
        sanitize_untrusted_line(issue_key, max_len=64),
        sanitize_untrusted_line(target_status, max_len=64),
        sanitize_untrusted_line(result_text, max_len=100),
    )
    return await _emit_tool_result(ctx, event_id, "transition_jira_issue", result_text, response_parts)


# ---------------------------------------------------------------------------
# attach_jira_file
# ---------------------------------------------------------------------------
async def _prepare_jira_attachment(
    ctx: ToolContext,
    event_id: str,
    args: dict,
) -> tuple[str, str, str, str, bytes, str, str] | str:
    """Validate, bind, extract, and redact a Jira attachment. Returns tuple or diagnostic string."""
    issue_key = args.get("issue_key", "")
    filename = args.get("filename", "")
    content = args.get("content")
    source = args.get("source")
    try:
        prepared = _prepare_jira_request(issue_key)
        if prepared is None:
            return "Cannot attach file to Jira: not configured."
        safe_jira_url, safe_key, auth_header = prepared
        safe_name, mime_type = _sanitize_attachment_filename(filename)
        if source is None or source == "":
            resolved_source = "content" if (isinstance(content, str) and content.strip()) else "latest_agent_report"
        elif source in ("content", "latest_agent_report"):
            resolved_source = source
        else:
            raise ValueError(f"Invalid attachment source: {source!r}")
        event = await _check_jira_event_binding(ctx, event_id, safe_key, require_jira_event=True)
        if resolved_source == "content":
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Attachment content is empty for source='content'.")
            pre_bytes = len(content.encode("utf-8"))
            if pre_bytes > 2 * _MAX_ATTACHMENT_BYTES:
                raise ValueError(
                    f"Attachment pre-redaction size ({pre_bytes} bytes) exceeds limit ({2 * _MAX_ATTACHMENT_BYTES} bytes)."
                )
            redacted_text = redact_secrets_only(content)
            if not redacted_text.strip():
                raise ValueError("Attachment content is empty after redaction.")
            trimming_notice = ""
        else:
            redacted_text, trimming_notice = _extract_raw_attachment_markdown_with_meta(
                event, resolved_source, redact=True,
            )
            if not redacted_text.strip():
                raise ValueError(
                    f"No content found for source='{resolved_source}'. "
                    "Proceed with closing comment and note the missing attachment."
                )
        raw_bytes = redacted_text.encode("utf-8")
        if len(raw_bytes) > _MAX_ATTACHMENT_BYTES:
            raise ValueError(
                f"Attachment size ({len(raw_bytes)} bytes) exceeds maximum ({_MAX_ATTACHMENT_BYTES} bytes). "
                "Proceed with closing comment and note the missing attachment."
            )
        return safe_jira_url, safe_key, auth_header, safe_name, raw_bytes, mime_type, trimming_notice
    except ValueError as exc:
        return f"Invalid Jira attachment request: {exc}. No outbound call made."
    except Exception as exc:
        return (
            f"Jira attachment preparation error ({type(exc).__name__}): {redact_pii(str(exc))[:200]}. "
            "Proceed with closing comment and note the missing attachment."
        )


async def _post_jira_attachment(
    safe_jira_url: str,
    safe_key: str,
    auth_header: str,
    safe_name: str,
    raw_bytes: bytes,
    mime_type: str,
    trimming_notice: str = "",
) -> str:
    """Execute multipart attachment POST and validate Jira response body."""
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
            resp = await client.post(
                f"{safe_jira_url}/rest/api/3/issue/{safe_key}/attachments",
                headers={
                    "Authorization": auth_header,
                    "X-Atlassian-Token": "no-check",
                },
                files={"file": (safe_name, raw_bytes, mime_type)},
            )
        if resp.status_code in (200, 201):
            try:
                data = resp.json()
            except Exception:
                data = None
            if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("id"):
                msg = f"Attached '{safe_name}' ({len(raw_bytes)} bytes) to {safe_key}."
                if trimming_notice:
                    msg = f"{msg} {trimming_notice}"
                return msg
            return (
                f"Jira attachment upload returned unexpected body for '{safe_name}' on {safe_key}. "
                "Proceed with closing comment and note the missing attachment."
            )
        return (
            f"Failed to attach '{safe_name}' to {safe_key}: HTTP {resp.status_code}. "
            "Proceed with closing comment and note the missing attachment."
        )
    except httpx.TimeoutException:
        return (
            f"Jira attachment upload timeout for '{safe_name}' on {safe_key}. "
            "Proceed with closing comment and note the missing attachment."
        )
    except Exception as e:
        return (
            f"Jira attachment upload error ({type(e).__name__}): {redact_pii(str(e))[:200]}. "
            "Proceed with closing comment and note the missing attachment."
        )


async def handle_attach_jira_file(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    prep = await _prepare_jira_attachment(ctx, event_id, args)
    if isinstance(prep, str):
        result_text = prep
    else:
        result_text = await _post_jira_attachment(*prep)
    logger.info(
        "attach_jira_file: event=%s issue=%r file=%r result=%s",
        event_id,
        sanitize_untrusted_line(args.get("issue_key", ""), max_len=64),
        sanitize_untrusted_line(args.get("filename", ""), max_len=256),
        sanitize_untrusted_line(result_text, max_len=100),
    )
    return await _emit_tool_result(ctx, event_id, "attach_jira_file", result_text, response_parts)


async def _reject_context_conflict(
    ctx: ToolContext,
    event_id: str,
    tool_name: str,
    evidence: str,
    response_parts: list[dict] | None,
) -> bool:
    """Append a tool_result turn rejecting a cross-VCS context refresh."""
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain", action="tool_result",
        waitingFor=tool_name,
        evidence=evidence,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# refresh_gitlab_context
# ---------------------------------------------------------------------------
async def handle_refresh_gitlab_context(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    bb = ctx.get_blackboard()
    event_check = await bb.get_event(event_id)
    if event_check and event_check.event and event_check.event.evidence:
        if getattr(event_check.event.evidence, "github_issue_context", None):
            return await _reject_context_conflict(
                ctx, event_id, "refresh_gitlab_context",
                "This event has GitHub Issue context, not GitLab. Cannot attach gitlab_context.",
                response_parts,
            )
        if getattr(event_check.event.evidence, "github_context", None):
            return await _reject_context_conflict(
                ctx, event_id, "refresh_gitlab_context",
                "This event has GitHub context, not GitLab. Use refresh_github_context instead.",
                response_parts,
            )

    condition = args.get("check_condition", "")
    headhunter = ctx.get_agent_instance("_headhunter")
    bb = ctx.get_blackboard()
    if not headhunter:
        result_text = "Headhunter not available (GITLAB_HOST not configured). Use select_agent to check MR state manually."
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="tool_result",
            waitingFor="refresh_gitlab_context",
            evidence=result_text,
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True

    override_project_id = None
    override_mr_iid = None
    project_path = None
    canonical_url = None
    mr_url = (args.get("mr_url") or "").strip()
    if mr_url:
        parsed_mr = parse_vcs_target_url(mr_url)
        if parsed_mr is None or parsed_mr.get("platform") != "gitlab":
            result_text = f"Could not parse MR URL: {mr_url}"
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        project_path = parsed_mr["project_path"]
        override_mr_iid = int(parsed_mr["mr_id"])
        canonical_url = parsed_mr["target_url"]
        override_project_id = await headhunter.resolve_project_id(project_path)
        if not override_project_id:
            result_text = f"Could not resolve project from URL: {mr_url}"
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True

    # Pipeline-by-ID path (no MR required) vs. existing MR path -- mutually exclusive.
    state_watcher = ctx.get_state_watcher()
    subscription_active = False
    pipeline_id_arg = args.get("pipeline_id")
    if pipeline_id_arg is not None and not mr_url:
        try:
            pipeline_id_int = int(pipeline_id_arg)
        except (TypeError, ValueError):
            pipeline_id_int = None
        if pipeline_id_int is None or pipeline_id_int <= 0:
            result_text = "pipeline_id must be a positive integer."
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        event = await bb.get_event(event_id)
        gl_ctx = (getattr(event.event.evidence, "gitlab_context", None) or {}) if event and event.event and event.event.evidence else {}
        project_id = gl_ctx.get("project_id")
        if not project_id:
            result_text = "No project_id available. Supply mr_url or ensure gitlab_context has project_id."
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        # Mirror the MR path's graceful-degradation contract (codereview finding,
        # R1/C4): poll_gitlab_pipeline_status is designed to raise (StateWatcher's
        # subscription loop has its own try/except+backoff), but THIS call site is
        # a direct, synchronous handler invocation with no such wrapper -- an
        # unhandled raise here falls through to _execute_function_call's generic
        # catch-all, losing waitingFor="refresh_gitlab_context" (making the failure
        # invisible to BUDGET_EXHAUSTED's refresh-count tracking) and collapsing a
        # specific GitLab error into a truncated "Internal error executing ..." turn.
        try:
            state = await headhunter.poll_gitlab_pipeline_status(project_id, pipeline_id_int)
        except httpx.HTTPStatusError as e:
            result_text = f"Pipeline ID: {pipeline_id_int}\nError: GitLab returned {e.response.status_code} for this pipeline."
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        except httpx.HTTPError as e:
            result_text = f"Pipeline ID: {pipeline_id_int}\nError: GitLab request failed ({type(e).__name__})."
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        except ValueError as e:
            # resp.json() raises json.JSONDecodeError (a ValueError subclass) on a
            # 200 with a non-JSON body -- catch it explicitly so it doesn't fall
            # through to _execute_function_call's generic catch-all and lose
            # waitingFor="refresh_gitlab_context".
            result_text = f"Pipeline ID: {pipeline_id_int}\nError: GitLab returned an invalid response ({type(e).__name__})."
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="refresh_gitlab_context",
                evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return True
        result_text = f"Pipeline Status: {state['pipeline_status']}\nPipeline ID: {pipeline_id_int}"
        if args.get("subscribe") and state_watcher:
            from ..scheduling import SubscriptionSpec, GitLabPipelineRef
            interval = max(15, min(int(args.get("poll_interval", 30)), 300))
            spec = SubscriptionSpec(
                event_id=event_id,
                resource_type="gitlab_pipeline",
                resource_ref=GitLabPipelineRef(project_id=project_id, pipeline_id=pipeline_id_int),
                poll_fn=headhunter.poll_gitlab_pipeline_status,
                interval=interval,
                state_key=headhunter.extract_pipeline_state_key(state),
                registered_at=time.time(),
                cycle_id=ctx.get_cycle_id(event_id),
            )
            subscription_active = state_watcher.register(spec)
            if subscription_active:
                await ctx.broadcast({"type": "subscription_changed", "event_id": event_id, "active": True})
    else:
        state = await headhunter.refresh_mr_state(
            event_id,
            override_project_id=override_project_id,
            override_mr_iid=override_mr_iid,
        )
        mr_state = state.get("mr_state", "unknown")

        if mr_url and override_project_id and override_mr_iid and "error" not in state:
            await bb.update_event_gitlab_context(event_id, {
                "project_id": override_project_id,
                "mr_iid": override_mr_iid,
                "project_path": project_path,
                "target_url": canonical_url,
                "mirrored_from_kargo": False,
            })
        if "error" in state:
            from datetime import datetime as _dt
            result_text = (
                f"MR State: {mr_state}\n"
                f"Pipeline: {state.get('pipeline_status', '?')}\n"
                f"Severity: {state.get('severity', '?')}\n"
                f"Error: {state['error']}"
            )
        elif mr_state in ("merged", "closed"):
            from datetime import datetime as _dt
            lines = [
                f"MR State: {mr_state}",
                f"Pipeline: {state['pipeline_status']}",
                f"Pipeline ID: {state.get('pipeline_id') or 'unknown'}",
                f"Severity: {state['severity']}",
            ]
            changed_at = state.get("state_changed_at", "")
            if changed_at:
                try:
                    dt = _dt.fromisoformat(changed_at.replace("Z", "+00:00"))
                    age = int(time.time() - dt.timestamp())
                    m, s = divmod(age, 60)
                    lines.append(f"{mr_state.title()} {m}m {s}s ago")
                except (ValueError, TypeError):
                    pass
            result_text = "\n".join(lines)
        else:
            merge_status = state['merge_status']
            merge_line = f"Merge Readiness: {merge_status}"
            if merge_status == "need_rebase":
                merge_line = "Merge Blocked: needs rebase (new commits on target branch)"
            elif merge_status == "conflict":
                merge_line = "Merge Blocked: merge conflicts (requires human resolution)"
            elif merge_status in ("ci_must_pass", "ci_still_running"):
                merge_line = f"Merge Blocked: {merge_status} (wait for pipeline)"
            elif merge_status == "not_approved":
                merge_line = "Merge Blocked: not approved (requires human approval)"
            result_text = (
                f"MR State: {mr_state}\n"
                f"Pipeline: {state['pipeline_status']}\n"
                f"Pipeline ID: {state.get('pipeline_id') or 'unknown'}\n"
                f"{merge_line}\n"
                f"Severity: {state['severity']}"
            )

        if args.get("subscribe") and state_watcher and "error" not in state:
            event = await bb.get_event(event_id)
            gl_ctx = getattr(event.event.evidence, "gitlab_context", None) if event and event.event and event.event.evidence else None
            if gl_ctx:
                from ..scheduling import SubscriptionSpec, GitLabMrRef
                interval = max(15, min(int(args.get("poll_interval", 30)), 300))
                spec = SubscriptionSpec(
                    event_id=event_id,
                    resource_type="gitlab_mr",
                    resource_ref=GitLabMrRef(
                        project_id=gl_ctx.get("project_id", 0),
                        mr_iid=gl_ctx.get("mr_iid", 0),
                    ),
                    poll_fn=headhunter.poll_gitlab_mr_status,
                    interval=interval,
                    state_key=headhunter.extract_gitlab_state_key(state),
                    registered_at=time.time(),
                    cycle_id=ctx.get_cycle_id(event_id),
                )
                subscription_active = state_watcher.register(spec)
                if subscription_active:
                    await ctx.broadcast({"type": "subscription_changed", "event_id": event_id, "active": True})

    evidence = f"Checking: {condition}\n{result_text}" if condition else result_text
    if args.get("subscribe"):
        evidence += f"\nsubscription_active: {str(subscription_active).lower()}"
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain", action="tool_result",
        waitingFor="refresh_gitlab_context",
        evidence=evidence,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# refresh_kargo_context
# ---------------------------------------------------------------------------
async def handle_refresh_kargo_context(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    condition = args.get("check_condition", "")
    kargo_observer = ctx.get_agent_instance("_kargo_observer")
    bb = ctx.get_blackboard()
    if not kargo_observer:
        result_text = (
            "Promotion pipeline status is not available in this environment. "
            "Consider checking the ops journal for this service, "
            "or dispatching an agent who has pipeline access."
        )
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="tool_result",
            waitingFor="refresh_kargo_context",
            evidence=result_text,
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True

    event = await bb.get_event(event_id)
    kc = {}
    if event and event.event and event.event.evidence:
        kc = getattr(event.event.evidence, "kargo_context", None) or {}
    project = (args.get("kargo_project") or "").strip() or kc.get("project", "")
    stage = (args.get("kargo_stage") or "").strip() or kc.get("stage", "")
    if not project or not stage:
        result_text = "Kargo Stage: unknown\nError: No Kargo reference available. Supply kargo_project and kargo_stage, or ensure the event has kargo_context."
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain", action="tool_result",
            waitingFor="refresh_kargo_context",
            evidence=result_text,
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True

    if (args.get("kargo_project") or args.get("kargo_stage")) and not kc.get("project"):
        await bb.update_event_kargo_context(event_id, {
            "project": project,
            "stage": stage,
        })

    promotion_id = (args.get("promotion_id") or "").strip()
    state = await kargo_observer.get_stage_status(project, stage, promotion_id=promotion_id)
    if "error" in state:
        result_text = (
            f"Kargo Stage: {stage}@{project}\n"
            f"Error: {state['error']}"
        )
    else:
        new_mr_url = state.get("mr_url", "")
        old_mr_url = kc.get("mr_url", "")
        is_verif_state = state.get("failure_type") == "verification"
        switched_to_promotion = (
            not is_verif_state
            and kc.get("failure_type") == "verification"
            and state.get("_promotion_phase") in {"Errored", "Failed"}
        )
        kc_updates: dict = {}
        if new_mr_url and new_mr_url != old_mr_url:
            kc_updates["mr_url"] = new_mr_url
        if is_verif_state and (kc_updates or kc.get("failure_type") != "verification"):
            kc_updates["failure_type"] = "verification"
        elif switched_to_promotion:
            kc_updates["failure_type"] = "promotion"
        effective_failure_type = kc_updates.get("failure_type", kc.get("failure_type"))
        if effective_failure_type == "verification" and old_mr_url and new_mr_url != old_mr_url:
            gl_ctx = getattr(getattr(getattr(event, "event", None), "evidence", None), "gitlab_context", None)
            if isinstance(gl_ctx, dict) and gl_ctx and gl_ctx.get("mirrored_from_kargo") is None:
                try:
                    from ..utils.vcs_approval import _gitlab_ctx_matches_mr_url
                    if _gitlab_ctx_matches_mr_url(gl_ctx, old_mr_url):
                        await bb.update_event_gitlab_context(event_id, {"mirrored_from_kargo": True})
                except Exception as e:
                    logger.warning(f"Failed to tag legacy gitlab_context mirror for {event_id} (non-fatal): {e}")
        if kc_updates:
            await bb.update_event_kargo_context(event_id, kc_updates)
            if "mr_url" in kc_updates:
                logger.info(f"Updated kargo_context.mr_url for {event_id}: {new_mr_url}")
        if (
            new_mr_url
            and (new_mr_url != old_mr_url or switched_to_promotion)
            and effective_failure_type != "verification"
            and state.get("_promotion_phase") != "Succeeded"
        ):
            # Secondary, best-effort mirror into gitlab_context (VCS approval SHA resolution reads it).
            # kargo_context.mr_url is already persisted above; a failure here must not discard the
            # refreshed promotion state the Brain is waiting on.
            try:
                from ..utils.vcs_approval import parse_mr_url
                parsed = parse_mr_url(new_mr_url)
                if parsed:
                    project_id, mr_iid = parsed
                    updated = await bb.update_event_gitlab_context(event_id, {
                        "target_url": new_mr_url,
                        "project_id": str(project_id),
                        "mr_iid": int(mr_iid),
                        "mirrored_from_kargo": True,
                    })
                    if updated:
                        logger.info(f"Updated gitlab_context for {event_id}: project_id={project_id}, mr_iid={mr_iid}")
            except Exception as e:
                logger.warning(f"Failed to update gitlab_context for {event_id} (non-fatal): {e}")
        lines = [
            f"Kargo Stage: {sanitize_untrusted_line(stage, max_len=120, redact=False)}@{sanitize_untrusted_line(project, max_len=120, redact=False)}",
            f"Promotion: {sanitize_untrusted_line(state.get('promotion', '?'), max_len=120, redact=False)}",
            f"Phase: {sanitize_untrusted_line(state.get('phase', '?'), max_len=120, redact=False)}",
            f"Failed Step: {sanitize_untrusted_line(state.get('failed_step') or 'N/A', max_len=120, redact=False)}",
            f"Message: {sanitize_untrusted_line(state.get('message', ''), max_len=200, redact=True)}",
            f"MR URL: {sanitize_untrusted_line(new_mr_url or 'N/A', max_len=512, redact=True)}",
        ]
        verif = state.get("_verification") if isinstance(state.get("_verification"), dict) else {}
        if is_verif_state:
            lines.append("Failure Type: verification")
            lines.append(f"Promotion Phase: {sanitize_untrusted_line(state.get('_promotion_phase') or 'N/A', max_len=120, redact=False)}")
            verif_id = verif.get("id") or state.get("verification_id") or ""
            analysis_run = verif.get("analysis_run") or state.get("analysis_run") or ""
            if verif_id:
                lines.append(f"Verification ID: {sanitize_kargo_id(verif_id, max_len=120)}")
            if analysis_run:
                lines.append(f"AnalysisRun: {sanitize_kargo_id(analysis_run, max_len=120)}")
        elif verif.get("phase"):
            lines.append(f"Verification Phase: {sanitize_untrusted_line(verif['phase'], max_len=120, redact=False)}")
            if verif.get("id"):
                lines.append(f"Verification ID: {sanitize_kargo_id(verif['id'], max_len=120)}")
            if verif.get("analysis_run"):
                lines.append(f"AnalysisRun: {sanitize_kargo_id(verif['analysis_run'], max_len=120)}")
            if verif.get("message"):
                lines.append(f"Verification Message: {sanitize_untrusted_line(verif['message'], max_len=200, redact=True)}")
        result_text = "\n".join(lines)

    subscription_active = False
    state_watcher = ctx.get_state_watcher()
    if args.get("subscribe") and state_watcher and "error" not in state:
        from ..scheduling import SubscriptionSpec, KargoStageRef
        from ..observers.kargo import KargoObserver as _KO
        interval = max(15, min(int(args.get("poll_interval", 30)), 300))
        promo_status = state.get("_promo_status") if isinstance(state.get("_promo_status"), dict) else {}
        verif = state.get("_verification") if isinstance(state.get("_verification"), dict) else {}
        state_key = None
        if promotion_id:
            try:
                state_key = await kargo_observer.poll_kargo_stage_status(project, stage)
            except Exception as e:
                logger.warning(f"Failed to poll stage state_key for {project}/{stage} (falling back): {e}")
        if state_key is None:
            if promo_status or verif:
                state_key = _KO.extract_kargo_state_key(promo_status, verification=verif or None)
            else:
                state_key = {
                    "phase": state.get("phase") or "unknown",
                    "failed_step": state.get("failed_step") or "",
                }
        spec = SubscriptionSpec(
            event_id=event_id,
            resource_type="kargo_stage",
            resource_ref=KargoStageRef(project=project, stage=stage),
            poll_fn=kargo_observer.poll_kargo_stage_status,
            interval=interval,
            state_key=state_key,
            registered_at=time.time(),
            cycle_id=ctx.get_cycle_id(event_id),
        )
        subscription_active = state_watcher.register(spec)
        if subscription_active:
            await ctx.broadcast({"type": "subscription_changed", "event_id": event_id, "active": True})

    evidence = f"Checking: {condition}\n{result_text}" if condition else result_text
    if args.get("subscribe"):
        evidence += f"\nsubscription_active: {str(subscription_active).lower()}"
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain", action="tool_result",
        waitingFor="refresh_kargo_context",
        evidence=evidence,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# search_open_incidents
# ---------------------------------------------------------------------------
async def handle_search_open_incidents(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    adapter = ctx.get_incident_adapter()
    success = False
    if not adapter:
        result_text = "Incident tracking not configured."
    else:
        try:
            open_incidents = await adapter.search_open_incidents()
            success = True
            if not open_incidents:
                result_text = "No open incidents found."
            else:
                lines = [f"Found {len(open_incidents)} open incident(s):\n"]
                for inc in open_incidents[:20]:
                    key = inc.get("issue_key", "?")
                    summary = inc.get("summary", "")
                    status = inc.get("status", "")
                    priority = inc.get("priority", "")
                    lines.append(f"- **{key}** [{status}] (P:{priority}) {summary}")
                result_text = "\n".join(lines)
        except Exception as e:
            result_text = f"Failed to search incidents: {e}"
            logger.warning(f"search_open_incidents failed for {event_id}: {e}")

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        thoughts=result_text,
        waitingFor="search_open_incidents",
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    await ctx.emit_pulse(event_id, [("tool:search_open_incidents", "tool", 1.0 if success else 0.0)])
    return True


# ---------------------------------------------------------------------------
# refresh_github_context
# ---------------------------------------------------------------------------
_GH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def _valid_gh_segment(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or cleaned in (".", "..") or not _GH_SEGMENT_RE.match(cleaned):
        return None
    return cleaned


def _parse_poll_interval(raw: object, default: int = 30) -> int:
    """Safely parse poll_interval, rejecting None/bool/non-int and clamping to [10, 300]."""
    if raw is None or isinstance(raw, bool):
        val = default
    else:
        try:
            val = int(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            val = default
    return max(10, min(val, 300))


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


async def handle_refresh_github_context(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    bb = ctx.get_blackboard()
    event_check = await bb.get_event(event_id)
    ev_evidence = (
        event_check.event.evidence
        if event_check and event_check.event and event_check.event.evidence
        else None
    )
    if ev_evidence and getattr(ev_evidence, "gitlab_context", None):
        return await _reject_context_conflict(
            ctx, event_id, "refresh_github_context",
            "This event has GitLab context, not GitHub. Use refresh_gitlab_context instead.",
            response_parts,
        )

    async def _emit(evidence_text: str) -> bool:
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            waitingFor="refresh_github_context",
            evidence=evidence_text,
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True

    condition = args.get("check_condition", "")
    headhunter = ctx.get_agent_instance("_headhunter")
    gh_platform = getattr(headhunter, "_github", None) if headhunter else None
    if not gh_platform:
        return await _emit("GitHub integration not available. Use select_agent to check PR state manually.")

    state_watcher = ctx.get_state_watcher()

    # Mode 1: GitHub Actions workflow run_id refresh & subscription
    if "run_id" in args and args["run_id"] is not None:
        raw_run_id = args["run_id"]
        if not _is_positive_int(raw_run_id):
            return await _emit(f"Error: invalid run_id {raw_run_id!r} (must be a positive integer).")

        arg_owner = args.get("owner")
        arg_repo = args.get("repo")
        if arg_owner is not None or arg_repo is not None:
            owner = _valid_gh_segment(arg_owner)
            repo = _valid_gh_segment(arg_repo)
            if not owner or not repo:
                return await _emit(
                    f"Error: invalid owner/repo ({arg_owner!r}/{arg_repo!r}); "
                    "must match ^[A-Za-z0-9_.-]+$ and not be '.' or '..'."
                )
        else:
            gh_ctx = getattr(ev_evidence, "github_context", None) if ev_evidence else None
            raw_owner = gh_ctx.get("owner") if isinstance(gh_ctx, dict) else getattr(gh_ctx, "owner", None)
            raw_repo = gh_ctx.get("repo") if isinstance(gh_ctx, dict) else getattr(gh_ctx, "repo", None)
            owner = _valid_gh_segment(raw_owner)
            repo = _valid_gh_segment(raw_repo)
            if not owner or not repo:
                return await _emit("Error: owner and repo are required for run_id mode when event has no github_context.")

        try:
            run_state = await gh_platform.poll_github_run_status(owner, repo, raw_run_id)
        except httpx.HTTPStatusError as e:
            return await _emit(f"Run ID: {raw_run_id}\nError: GitHub returned HTTP {e.response.status_code}.")
        except Exception as e:
            return await _emit(f"Run ID: {raw_run_id}\nError: GitHub run status check failed ({type(e).__name__}).")

        run_status = run_state.get("run_status", "unknown")
        run_conclusion = run_state.get("run_conclusion", "none")
        result_text = (
            f"Workflow Run ID: {raw_run_id}\n"
            f"Repo: {owner}/{repo}\n"
            f"Run Status: {run_status}\n"
            f"Conclusion: {run_conclusion}"
        )
        subscription_active = False
        if args.get("subscribe") and state_watcher:
            from ..scheduling import SubscriptionSpec, GitHubRunRef
            interval = _parse_poll_interval(args.get("poll_interval"))
            poll_fn = getattr(headhunter, "poll_github_run_status", gh_platform.poll_github_run_status)
            spec = SubscriptionSpec(
                event_id=event_id,
                resource_type="github_run",
                resource_ref=GitHubRunRef(owner=owner, repo=repo, run_id=raw_run_id),
                poll_fn=poll_fn,
                interval=interval,
                state_key=gh_platform.extract_github_run_state_key(run_state),
                registered_at=time.time(),
                cycle_id=ctx.get_cycle_id(event_id),
            )
            subscription_active = state_watcher.register(spec)
            if subscription_active:
                await ctx.broadcast({"type": "subscription_changed", "event_id": event_id, "active": True})

        evidence = f"Checking: {condition}\n{result_text}" if condition else result_text
        if args.get("subscribe"):
            evidence += f"\nsubscription_active: {str(subscription_active).lower()}"
        return await _emit(evidence)

    # Mode 2: GitHub Issue refresh when event has github_issue_context
    if ev_evidence and getattr(ev_evidence, "github_issue_context", None):
        if (args.get("pr_url") or "").strip():
            return await _reject_context_conflict(
                ctx, event_id, "refresh_github_context",
                "This event has GitHub Issue context, not PR context. Cannot attach a pr_url.",
                response_parts,
            )
        issue_state = await gh_platform.refresh_issue_state(event_id)
        if "error" in issue_state:
            result_text = f"Issue Refresh Error: {sanitize_untrusted_line(issue_state['error'], max_len=200)}"
        else:
            safe_labels = [sanitize_untrusted_line(lbl, max_len=120) for lbl in (issue_state.get("labels") or []) if lbl]
            safe_assignees = [sanitize_untrusted_line(a, max_len=120) for a in (issue_state.get("assignees") or []) if a]
            result_text = (
                f"Issue State: {sanitize_untrusted_line(issue_state.get('state') or 'unknown', max_len=40)}\n"
                f"Labels: {', '.join(safe_labels) or 'none'}\n"
                f"Assignees: {', '.join(safe_assignees) or 'none'}\n"
                f"Updated At: {sanitize_untrusted_line(issue_state.get('updated_at') or 'unknown', max_len=64)}"
            )
        result_text += "\nsubscription_active: false"
        return await _emit(f"Checking: {condition}\n{result_text}" if condition else result_text)

    # Mode 3: GitHub PR refresh & subscription
    override_owner = None
    override_repo = None
    override_pr_number = None
    pr_url = (args.get("pr_url") or "").strip()
    if pr_url:
        parsed = gh_platform.parse_pr_url(pr_url)
        if parsed:
            override_owner, override_repo, override_pr_number = parsed
        else:
            return await _emit(f"Could not parse PR URL: {pr_url}")

    state = await gh_platform.refresh_pr_state(
        event_id,
        override_owner=override_owner,
        override_repo=override_repo,
        override_pr_number=override_pr_number,
    )

    if pr_url and override_owner and override_pr_number and "error" not in state:
        await bb.update_event_github_context(event_id, {
            "owner": override_owner,
            "repo": override_repo,
            "pr_number": override_pr_number,
            "pr_url": pr_url,
        })

    pr_state = state.get("pr_state", "unknown")
    if "error" in state:
        result_text = (
            f"PR State: {pr_state}\n"
            f"Checks: {state.get('check_status', '?')}\n"
            f"Severity: {state.get('severity', '?')}\n"
            f"Error: {state['error']}"
        )
    elif pr_state in ("merged", "closed"):
        from datetime import datetime as _dt
        lines = [
            f"PR State: {pr_state}",
            f"Checks: {state.get('check_status', '?')}",
            f"Severity: {state.get('severity', '?')}",
        ]
        changed_at = state.get("merged_at") or state.get("closed_at") or ""
        if changed_at:
            try:
                dt = _dt.fromisoformat(changed_at.replace("Z", "+00:00"))
                age = max(0, int(time.time() - dt.timestamp()))
                m, s = divmod(age, 60)
                lines.append(f"{pr_state.title()} {m}m {s}s ago")
            except (ValueError, TypeError):
                pass
        result_text = "\n".join(lines)
    else:
        lines = [
            f"PR State: {pr_state}",
            f"Checks: {state['check_status']}",
        ]
        mergeable_state = str(state.get("mergeable_state") or "").lower()
        is_draft = bool(state.get("draft", False))
        if is_draft or mergeable_state == "draft":
            lines.append("Merge Blocked: PR is a draft (not ready for review)")
        elif mergeable_state == "dirty":
            lines.append("Merge Blocked: merge conflicts (dirty — requires conflict resolution)")
        elif mergeable_state == "behind":
            lines.append("Merge Blocked: branch is behind base (needs rebase/update)")
        elif mergeable_state == "blocked":
            lines.append("Merge Blocked: blocked by branch protection (required checks or reviews)")
        elif mergeable_state == "unstable":
            lines.append("Merge Warning: unstable (non-required checks failing)")
        elif mergeable_state:
            lines.append(f"Merge Readiness: {sanitize_untrusted_line(mergeable_state, max_len=40)}")
        failed_checks = state.get("failed_checks")
        if isinstance(failed_checks, list) and failed_checks:
            safe_failed = [sanitize_untrusted_line(c, max_len=120) for c in failed_checks[:10] if c]
            if safe_failed:
                lines.append(f"Failed Checks: {', '.join(safe_failed)}")
        lines.append(f"Severity: {state['severity']}")
        result_text = "\n".join(lines)

    subscription_active = False
    if args.get("subscribe") and state_watcher and "error" not in state:
        event = await bb.get_event(event_id)
        gh_ctx = getattr(event.event.evidence, "github_context", None) if event and event.event and event.event.evidence else None
        if gh_ctx:
            from ..scheduling import SubscriptionSpec, GitHubPrRef
            interval = _parse_poll_interval(args.get("poll_interval"))
            owner = gh_ctx.get("owner", "") if isinstance(gh_ctx, dict) else getattr(gh_ctx, "owner", "")
            repo = gh_ctx.get("repo", "") if isinstance(gh_ctx, dict) else getattr(gh_ctx, "repo", "")
            pr_num = gh_ctx.get("pr_number", 0) if isinstance(gh_ctx, dict) else getattr(gh_ctx, "pr_number", 0)
            if owner and repo and _is_positive_int(pr_num):
                spec = SubscriptionSpec(
                    event_id=event_id,
                    resource_type="github_pr",
                    resource_ref=GitHubPrRef(owner=owner, repo=repo, pr_number=pr_num),
                    poll_fn=gh_platform.poll_github_pr_status,
                    interval=interval,
                    state_key=gh_platform.extract_github_state_key(state),
                    registered_at=time.time(),
                    cycle_id=ctx.get_cycle_id(event_id),
                )
                subscription_active = state_watcher.register(spec)
                if subscription_active:
                    await ctx.broadcast({"type": "subscription_changed", "event_id": event_id, "active": True})

    evidence = f"Checking: {condition}\n{result_text}" if condition else result_text
    if args.get("subscribe"):
        evidence += f"\nsubscription_active: {str(subscription_active).lower()}"
    return await _emit(evidence)


# ---------------------------------------------------------------------------
# greenwave (pre-closure CI gating validation)
# ---------------------------------------------------------------------------
async def handle_greenwave(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    decision_context = args.get("decision_context", "")
    product_version = args.get("product_version", "")
    subject_identifier = args.get("subject_identifier", "")
    greenwave_url = os.getenv("GREENWAVE_URL", "")
    if not greenwave_url:
        result_text = "GreenWave not configured (GREENWAVE_URL missing). Cannot validate gating decision."
    elif not decision_context or not product_version or not subject_identifier:
        result_text = "Missing required parameters: decision_context, product_version, and subject_identifier are all required."
    else:
        try:
            payload = {
                "decision_context": decision_context,
                "product_version": product_version,
                "subject_type": "koji_build",
                "subject_identifier": subject_identifier,
            }
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{greenwave_url}/api/v1.0/decision",
                    json=payload,
                )
            if resp.status_code >= 400:
                result_text = (
                    f"GreenWave returned HTTP {resp.status_code}. "
                    f"Verification could not be completed — retry later or check GreenWave service health."
                )
            else:
                data = resp.json()
                satisfied = data.get("policies_satisfied", False)
                unsatisfied = data.get("unsatisfied_requirements", [])
                if satisfied:
                    result_text = (
                        f"GreenWave: SATISFIED\n"
                        f"Decision context: {decision_context}\n"
                        f"Product version: {product_version}\n"
                        f"Subject: {subject_identifier}\n"
                        f"All gating policies passed."
                    )
                else:
                    req_lines = []
                    for req in unsatisfied[:10]:
                        if isinstance(req, dict):
                            req_lines.append(
                                f"  - {req.get('type', '?')}: {req.get('testcase', req.get('subject_identifier', '?'))}"
                            )
                        else:
                            req_lines.append(f"  - {req}")
                    unsatisfied_text = "\n".join(req_lines) if req_lines else "  (details unavailable)"
                    result_text = (
                        f"GreenWave: NOT SATISFIED\n"
                        f"Decision context: {decision_context}\n"
                        f"Product version: {product_version}\n"
                        f"Subject: {subject_identifier}\n"
                        f"Unsatisfied requirements ({len(unsatisfied)}):\n{unsatisfied_text}"
                    )
        except Exception as e:
            result_text = (
                f"GreenWave request failed: {e}. "
                f"Verification could not be completed — retry later."
            )
            logger.warning("greenwave failed for %s: %s", event_id, e)

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor="greenwave",
        thoughts=result_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# ask_release_ai (release-console AI RCA query via SSE)
# ---------------------------------------------------------------------------
_RELEASE_AI_TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=10.0, pool=10.0)


def _is_darwin_reentrant_caller(created_by_email: str | None, base_email_lower: str) -> tuple[bool, str]:
    """Check whether an event's creator is a known Darwin/Release-AI identity, not a human.

    Exact-match / prefix-only against actual Darwin-owned identities -- deliberately
    avoids bare substring matching on "darwin" or the darwin-project.io domain suffix,
    since real human chat users can legitimately have either in their email address.
    """
    import unicodedata

    created_by = created_by_email if isinstance(created_by_email, str) else ""
    created_by_lower = unicodedata.normalize("NFKC", created_by).strip().lower()
    if not created_by_lower:
        return False, created_by
    is_reentrant = (
        created_by_lower.startswith(("evt-", "darwin-evt-"))
        or (bool(base_email_lower) and created_by_lower == base_email_lower)
        or created_by_lower.startswith("darwin-agent@")
    )
    return is_reentrant, created_by


async def handle_ask_release_ai(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    question = args.get("question", "")
    release_ai_url = os.getenv("RELEASE_AI_URL", "")
    release_ai_token = os.getenv("RELEASE_AI_BFF_TOKEN", "")

    raw_email = (os.getenv("RELEASE_AI_EMAIL") or "").strip()
    _raw_email_parts = raw_email.split("@")
    base_email = (
        raw_email
        if (len(_raw_email_parts) == 2 and _raw_email_parts[0] and _raw_email_parts[1])
        else "darwin-agent@darwin-project.io"
    )
    domain = base_email.split("@")[1]
    caller_email = f"{event_id}@{domain}"

    # Ancestry loop guard: break distributed recursion if event originated from Darwin / Release AI
    is_reentrant = False
    reentrant_reason = ""
    try:
        bb = ctx.get_blackboard()
        if inspect.iscoroutine(bb):
            bb = await bb
        event_doc = await bb.get_event(event_id) if hasattr(bb, "get_event") else None
    except Exception as e:
        logger.warning("Failed to fetch event_doc for ancestry check on %s: %s", event_id, e)
        # Fail closed if event_id is a Darwin event format
        if str(event_id).lower().startswith(("evt-", "darwin-evt-")):
            is_reentrant = True
            reentrant_reason = f"event {event_id} (database unavailable during ancestry check)"
        event_doc = None

    if event_doc and not is_reentrant:
        is_reentrant, created_by = _is_darwin_reentrant_caller(
            getattr(event_doc, "created_by_email", None), base_email.strip().lower()
        )
        if is_reentrant:
            reentrant_reason = f"parent {redact_pii(created_by)}"

    if is_reentrant:
        result_text = redact_pii(
            f"Cannot invoke ask_release_ai: this investigation event was initiated from "
            f"{reentrant_reason} (re-entrant call prevented). "
            f"Analyze using direct cluster/test tools instead."
        )
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            waitingFor="ask_release_ai",
            thoughts=result_text,
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True

    result_text = ""
    if not release_ai_url:
        result_text = "Release AI not configured (RELEASE_AI_URL missing). Proceed without RCA context."
    elif not release_ai_token:
        result_text = "Release AI not configured (RELEASE_AI_BFF_TOKEN missing). Proceed without RCA context."
    elif not question:
        result_text = "Missing required parameter: question."
    else:
        try:
            headers = {
                "X-Forwarded-Email": caller_email,
                "X-BFF-Token": release_ai_token,
                "X-Darwin-Caller": "brain",
                "X-Calling-Agent": "darwin-blackboard",
                "X-Darwin-Event-Id": event_id,
            }
            async with httpx.AsyncClient(timeout=_RELEASE_AI_TIMEOUT) as client:
                init_resp = await client.post(
                    f"{release_ai_url}/api/chat/init",
                    json={"persona": "technical", "dataPayload": {}},
                    headers=headers,
                )
            if init_resp.status_code >= 400:
                result_text = (
                    f"Release AI init failed (HTTP {init_resp.status_code}). "
                    f"Proceed without RCA context."
                )
            else:
                session_id = init_resp.json().get("data", {}).get("sessionId", "")
                if not session_id:
                    result_text = "Release AI returned no sessionId. Proceed without RCA context."
                else:
                    accumulated: list[str] = []
                    error_msg = ""
                    async with asyncio.timeout(330):
                        async with httpx.AsyncClient(timeout=_RELEASE_AI_TIMEOUT) as client:
                            async with client.stream(
                                "POST",
                                f"{release_ai_url}/api/chat/stream",
                                json={"sessionId": session_id, "text": question},
                                headers=headers,
                            ) as stream:
                                stream_status = getattr(stream, "status_code", 200)
                                if isinstance(stream_status, int) and stream_status >= 400:
                                    raw_err = (await stream.aread()).decode(errors="replace")[:500]
                                    error_body = redact_pii(raw_err)
                                    result_text = f"Release AI stream failed (HTTP {stream_status}): {error_body}. Proceed without RCA context."
                                else:
                                    async for line in stream.aiter_lines():
                                        if not line.startswith("data: "):
                                            continue
                                        raw = line[6:]
                                        try:
                                            chunk = json.loads(raw)
                                        except (ValueError, TypeError):
                                            continue
                                        chunk_type = chunk.get("type", "")
                                        if chunk_type == "text" and not chunk.get("deferred"):
                                            accumulated.append(chunk.get("text") or "")
                                        elif chunk_type == "error":
                                            error_msg = redact_pii(str(chunk.get("error", "Unknown error")))
                                            break
                                        elif chunk_type == "done":
                                            break
                    if not result_text:
                        if error_msg:
                            result_text = f"Release AI error: {error_msg}. Proceed without RCA context."
                        elif accumulated:
                            answer = redact_pii("".join(accumulated)[:8000])
                            result_text = f"Release AI response:\n\n{answer}"
                        else:
                            result_text = "Release AI returned an empty response. Proceed without RCA context."
        except Exception as e:
            result_text = (
                f"Release AI unavailable: {redact_pii(str(e))}. Proceed without RCA context."
            )
            logger.warning("ask_release_ai failed for %s: %s", event_id, e)

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor="ask_release_ai",
        thoughts=result_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# retrigger_jenkins_build
# ---------------------------------------------------------------------------
_JENKINS_RETRIGGER_COOLDOWN = int(os.getenv("JENKINS_RETRIGGER_COOLDOWN_SECONDS", "21600"))
# Hard wall-clock ceiling for the sequential Jenkins calls in _do_retrigger
# (get_job_run_state + get_build_details + restart_job -- 3 calls now that
# get_build_details skips its console-tail sub-request for this call site),
# distinct from the adapter's per-request timeout (JenkinsAdapter default 15s,
# see JENKINS_TIMEOUT in main.py). Worst case is 3 * 15s = 45s; set comfortably
# above that so a run of legitimately-slow-but-successful calls isn't mistaken
# for a hang.
_JENKINS_RETRIGGER_HANDLER_TIMEOUT = 60

# Wrapper jobs re-run every lane in the CI view, so a wrapper retrigger is far
# costlier than a leaf retrigger. This is a SEPARATE, system-wide (not per-job)
# rate limit on top of the per-job cooldown above -- it caps how often ANY
# wrapper job can be retriggered, regardless of which one, since two different
# wrappers retriggered back-to-back are just as costly as the same one twice.
_JENKINS_WRAPPER_RETRIGGER_COOLDOWN = int(
    os.getenv("JENKINS_WRAPPER_RETRIGGER_COOLDOWN_SECONDS", str(_JENKINS_RETRIGGER_COOLDOWN))
)
_JENKINS_WRAPPER_RETRIGGER_LOCK_KEY = "darwin:jenkins:retrigger:wrapper:global"

# Marker appended to a cooldown key's stored value when the cooldown was kept
# because the job was OBSERVED already building/queued, not because Darwin
# actually POSTed a retrigger. Lets a later blocked caller get an accurate
# message instead of being told the job "was already retriggered" when no
# retrigger ever happened.
_NOOP_COOLDOWN_MARKER = ":observed-running"


def jenkins_retrigger_cooldown_key(job_name: str) -> str:
    """Canonical Redis key for a per-job Jenkins retrigger cooldown."""
    return f"darwin:jenkins:retrigger:{job_name}"


async def handle_retrigger_jenkins_build(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    """Retrigger a Jenkins job scoped to this event's failed_jobs, with per-job rate cap."""
    job_name = (args.get("job_name") or "").strip()
    bb = ctx.get_blackboard()

    if not job_name:
        result_text = "Missing required parameter: job_name."
    else:
        event_doc = await bb.get_event(event_id)
        ci_context = None
        if event_doc and event_doc.event and event_doc.event.evidence:
            ci_context = getattr(event_doc.event.evidence, "ci_context", None)

        if not ci_context:
            result_text = f"No CI context on event {event_id}. Cannot scope retrigger."
        else:
            failed_jobs = ci_context.get("failed_jobs", [])
            matched = next(
                (j for j in failed_jobs if j.get("job_name") == job_name), None
            )
            if not matched:
                available = [j.get("job_name", "?") for j in failed_jobs[:10]]
                result_text = (
                    f"Job '{job_name}' is not in this event's failed_jobs. "
                    f"Available: {available}. Retrigger rejected (scope check)."
                )
            else:
                cooldown_key = jenkins_retrigger_cooldown_key(job_name)
                acquired = await bb.redis.set(
                    cooldown_key, event_id, nx=True, ex=_JENKINS_RETRIGGER_COOLDOWN
                )
                if not acquired:
                    holder_event = await bb.redis.get(cooldown_key)
                    if holder_event and holder_event.endswith(_NOOP_COOLDOWN_MARKER):
                        origin_event = holder_event[: -len(_NOOP_COOLDOWN_MARKER)]
                        result_text = (
                            f"Job '{job_name}' is already running or queued (observed "
                            f"by event {origin_event}; Darwin did not retrigger it). "
                            f"Cooldown stays active until it finishes or the window "
                            f"({_JENKINS_RETRIGGER_COOLDOWN}s) expires."
                        )
                    elif holder_event and holder_event != event_id:
                        result_text = (
                            f"Job '{job_name}' was already retriggered within the "
                            f"cooldown window ({_JENKINS_RETRIGGER_COOLDOWN}s) by a "
                            f"different event ({holder_event}). This may be an "
                            f"unrelated new failure being suppressed by the rate "
                            f"cap, not abuse -- investigate directly in Jenkins if "
                            f"this failure looks distinct from the earlier one."
                        )
                    else:
                        result_text = (
                            f"Job '{job_name}' was already retriggered within the "
                            f"cooldown window ({_JENKINS_RETRIGGER_COOLDOWN}s). "
                            f"Wait for cooldown to expire before retrying."
                        )
                else:
                    result_text = await _do_retrigger(
                        ctx, bb, event_id, job_name, matched, cooldown_key
                    )

    logger.info("retrigger_jenkins_build: event=%s job=%s result=%s", event_id, job_name, result_text[:120])
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor="retrigger_jenkins_build",
        thoughts=result_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def _alert_wrapper_retrigger(ctx: ToolContext, event_id: str, job_name: str, build_number: int) -> None:
    """Best-effort structured alert for an actual wrapper-job retrigger (all lanes re-run).

    Always emits a structured log line -- observable via log-based monitoring even
    with no Slack configured. The Slack post is best-effort on top of that: a
    Slack outage must never affect the retrigger's own result, so failures here
    are swallowed after logging.
    """
    logger.warning(
        "JENKINS_WRAPPER_RETRIGGER: event=%s job=%s build=%s -- all lanes will re-run",
        event_id, job_name, build_number,
    )
    slack_channel = ctx.get_slack_channel()
    infra_channel = getattr(slack_channel, "_infra_channel", None)
    if not slack_channel or not infra_channel:
        return
    try:
        await slack_channel._app.client.chat_postMessage(
            channel=infra_channel,
            text=(
                f":rotating_light: *Wrapper job retriggered*: `{job_name}` #{build_number} "
                f"(event `{event_id}`) — all lanes will re-run."
            ),
        )
    except Exception as exc:
        logger.warning("Wrapper-retrigger Slack alert failed for %s: %s", job_name, exc)


async def _do_retrigger(
    ctx: ToolContext, bb, event_id: str, job_name: str, matched: dict, cooldown_key: str,
) -> str:
    """Execute the retrigger after scope + rate checks pass. Releases cooldown key on failure."""
    observer = ctx.get_agent_instance("_jenkins_observer")
    adapter = getattr(observer, "_adapter", None) if observer else None

    success = False
    wrapper_gate_owned = False
    # True only once an actual wrapper retrigger POST has succeeded -- distinct
    # from `success`, which is also set True on the no-op "observed already
    # running/queued" path to keep the per-job cooldown tagged. The wrapper
    # global lock must NOT be held for the no-op path; only `success` would
    # falsely keep it locked for the full cooldown with nothing to show for it.
    wrapper_retrigger_posted = False
    try:
        if not adapter or not adapter.enabled():
            reason = "circuit breaker open" if (adapter and adapter.breaker_open) else "not configured"
            return f"Jenkins adapter {reason}. Retrigger skipped. Escalate to maintainer."

        build_number = matched.get("build_number")
        if not build_number:
            return f"No build_number for '{job_name}' — cannot fetch fresh parameters. Escalate to maintainer."

        job_metadata = matched.get("job_metadata") or {}
        is_wrapper = job_metadata.get("type") == "wrapper"

        if is_wrapper:
            # Wrapper-specific hard gate (HIGH fix): distinct from, and in addition
            # to, the per-job cooldown above. Re-running a wrapper is costly
            # regardless of which wrapper job it is, so this is a single
            # system-wide lock rather than scoped to job_name.
            wrapper_gate_owned = await bb.redis.set(
                _JENKINS_WRAPPER_RETRIGGER_LOCK_KEY,
                job_name,
                nx=True,
                ex=_JENKINS_WRAPPER_RETRIGGER_COOLDOWN,
            )
            if not wrapper_gate_owned:
                holder = await bb.redis.get(_JENKINS_WRAPPER_RETRIGGER_LOCK_KEY)
                return (
                    f"Wrapper job '{job_name}' retrigger blocked: wrapper retriggers "
                    f"re-run every lane and are rate-limited system-wide "
                    f"({_JENKINS_WRAPPER_RETRIGGER_COOLDOWN}s), independent of the "
                    f"per-job cooldown. '{holder}' was retriggered within that "
                    f"window. Escalate to maintainer if this is urgent."
                )

        async with asyncio.timeout(_JENKINS_RETRIGGER_HANDLER_TIMEOUT):
            run_state = await adapter.get_job_run_state(job_name)
            if run_state is None:
                return (
                    f"Could not fetch job run state for '{job_name}'. "
                    f"Jenkins may be unreachable. Escalate to maintainer."
                )
            if run_state.building or run_state.in_queue:
                success = True
                try:
                    # Tag the cooldown value so a later blocked caller can tell
                    # "job was observed already running" apart from "Darwin
                    # actually retriggered it" (MEDIUM fix -- see
                    # _NOOP_COOLDOWN_MARKER).
                    await bb.redis.set(
                        cooldown_key, f"{event_id}{_NOOP_COOLDOWN_MARKER}",
                        xx=True, keepttl=True,
                    )
                except Exception as redis_exc:
                    logger.error("Failed to tag cooldown key %s as observed-running: %s", cooldown_key, redis_exc)
                state_bits: list[str] = []
                if run_state.building:
                    state_bits.append("already running")
                if run_state.in_queue:
                    state_bits.append("already queued")
                state_text = " and ".join(state_bits)
                last_build_suffix = ""
                if run_state.last_build_number is not None:
                    last_build_suffix = f" Last build: #{run_state.last_build_number}."
                return (
                    f"Job '{job_name}' is {state_text}; retrigger skipped. "
                    f"Defer until the current run finishes. Cooldown remains in place."
                    f"{last_build_suffix}"
                )

            # get_build_details requires a separate network call to fetch fresh
            # parameters (avoiding a repost of redacted ci_context values).
            # include_console_tail=False skips its second (console-log) HTTP call
            # since only `.parameters` is used here -- keeps this handler to 3
            # sequential Jenkins calls instead of 4 (see _JENKINS_RETRIGGER_HANDLER_TIMEOUT).
            fresh_details = await adapter.get_build_details(
                job_name, build_number, include_console_tail=False,
            )
            if not fresh_details:
                return (
                    f"Could not fetch build details for {job_name} #{build_number}. "
                    f"Jenkins may be unreachable. Escalate to maintainer."
                )

            success = await adapter.restart_job(job_name, fresh_details.parameters)
            if is_wrapper:
                wrapper_retrigger_posted = success
        if not success:
            return f"Retrigger failed for '{job_name}'. Jenkins rejected the request — check credentials/permissions."

        if is_wrapper:
            await _alert_wrapper_retrigger(ctx, event_id, job_name, build_number)
        suffix = " (wrapper job — all lanes will re-run)" if is_wrapper else ""
        return (
            f"Successfully retriggered '{job_name}' #{build_number}. "
            f"Monitor for new build result.{suffix}"
        )
    except TimeoutError:
        logger.error("Timed out retriggering %s after %ds", job_name, _JENKINS_RETRIGGER_HANDLER_TIMEOUT)
        return f"Retrigger for '{job_name}' timed out after {_JENKINS_RETRIGGER_HANDLER_TIMEOUT}s. Escalate to maintainer."
    except Exception as e:
        logger.error("Error in _do_retrigger for %s: %s", job_name, e)
        return f"Internal error during retrigger for '{job_name}'. Escalate to maintainer."
    finally:
        if not success:
            try:
                await bb.redis.delete(cooldown_key)
            except Exception as redis_exc:
                logger.error("Failed to release cooldown key %s: %s", cooldown_key, redis_exc)
        # Release the wrapper lock whenever we own it and no wrapper retrigger
        # was actually posted -- covers the no-op "observed already running"
        # path (where `success` is True but nothing was retriggered) as well
        # as every failure/exception path, not just `not success`.
        if wrapper_gate_owned and not wrapper_retrigger_posted:
            try:
                await bb.redis.delete(_JENKINS_WRAPPER_RETRIGGER_LOCK_KEY)
            except Exception as redis_exc:
                logger.error("Failed to release wrapper cooldown key: %s", redis_exc)


# ---------------------------------------------------------------------------
# Registry registration
# ---------------------------------------------------------------------------
from .tool_router import HANDLER_REGISTRY

HANDLER_REGISTRY["notify_user_slack"] = handle_notify_user_slack
HANDLER_REGISTRY["fetch_jira_issue"] = handle_fetch_jira_issue
HANDLER_REGISTRY["comment_jira_issue"] = handle_comment_jira_issue
HANDLER_REGISTRY["transition_jira_issue"] = handle_transition_jira_issue
HANDLER_REGISTRY["attach_jira_file"] = handle_attach_jira_file
HANDLER_REGISTRY["refresh_gitlab_context"] = handle_refresh_gitlab_context
HANDLER_REGISTRY["refresh_kargo_context"] = handle_refresh_kargo_context
HANDLER_REGISTRY["refresh_github_context"] = handle_refresh_github_context
HANDLER_REGISTRY["search_open_incidents"] = handle_search_open_incidents
HANDLER_REGISTRY["greenwave"] = handle_greenwave
HANDLER_REGISTRY["ask_release_ai"] = handle_ask_release_ai
HANDLER_REGISTRY["retrigger_jenkins_build"] = handle_retrigger_jenkins_build
