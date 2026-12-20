# src/utils/followup_creation.py
# @ai-rules:
# 1. [Constraint]: Transport-agnostic -- zero fastapi and zero dependencies lookup imports, and
#    zero src.agents, src.state, src.routes, src.auth imports; raises IAMForbiddenError on unauthorized follow-ups.
# 2. [Pattern]: Accepts injected brain, display_name, plus optional spawn_namer/resolve_stamp
#    callbacks so caller modules preserve unit-test monkeypatch sites.
"""Shared follow-up event creation helper for REST chat and Dashboard WS."""
from __future__ import annotations

import logging
from typing import Any, Callable

from src.iam.authz_chat_scope import resolve_followup_stamp
from src.models import ConversationTurn, EventEvidence, TurnAttachment
from src.utils.attachments import synthesize_attachment_seed_text
from src.utils.followup_context import build_followup_turns
from src.utils.prompt_sanitize import fallback_title

logger = logging.getLogger(__name__)


async def create_followup_event(
    *, blackboard: Any, parent: Any, message: str, user: Any, iam_active: bool,
    display_name: str | None = None,
    atts: list[TurnAttachment] | None = None, image: str | None = None, brain: Any = None,
    spawn_namer: Callable[..., Any] | None = None,
    resolve_stamp: Callable[[Any, Any], Any] = resolve_followup_stamp,
) -> tuple[str, str]:
    """Create a linked follow-up event for a CLOSED parent; returns (event_id, reason)."""
    stamp = resolve_stamp(user, parent) if iam_active else None
    text = (
        message if message.strip()
        else (synthesize_attachment_seed_text(atts) or "Attached: image")
    )
    user_turn = ConversationTurn(
        turn=2, actor="user", action="message", thoughts=message,
        image=image, attachments=atts or None, user_name=display_name,
    )
    tenant_kw: dict[str, Any] = (
        {"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id,
         "workspace_id": stamp.workspace_id}
        if stamp is not None else {}
    )
    reason = f"Follow-up on {parent.id}: {text[:200]}"
    new_id = await blackboard.create_event(
        source="chat", service=parent.service, reason=reason,
        evidence=EventEvidence(
            display_text=f"Follow-up on [{parent.id}]: {text}", source_type="chat",
            triggered_by=display_name or "dashboard",
            domain="disorder", severity="info",
        ),
        created_by_email=(stamp.created_by_email if stamp is not None else None) or user.email,
        initial_turns=build_followup_turns(parent, user_turn), followup_from=parent.id,
        title=fallback_title(text), title_source="fallback", **tenant_kw,
    )
    if spawn_namer is not None:
        try:
            spawn_namer(blackboard, brain, new_id, text, "chat")
        except Exception as exc:
            logger.warning("Failed to spawn event namer task for %s: %s", new_id, exc)
    return new_id, reason
