# BlackBoard/src/utils/followup_context.py
# @ai-rules:
# 1. [Constraint]: Pure, sync -- imports only stdlib, src.models, and src.utils.prompt_sanitize. No asyncpg/
#    redis/fastapi/src.agents (enforced by test_modularity_and_boundaries cold-import probe).
# 2. [Security]: Parent evidence/turns are UNTRUSTED (user text, agent output, MR bodies). The assembled
#    context passes sanitize_untrusted_block (strip_xml_fences -> redact_pii -> defang "[!call:" -> cap).
# 3. [Pattern]: SINGLE follow-up seeding builder for REST chat, WS chat, and Slack (D-5). The context turn is
#    actor=brain/action=context/source=system, seeded BEFORE the user turn (create_event renumbers 1..N).
from __future__ import annotations

import time
from typing import Any

from src.models import ConversationTurn
from src.utils.prompt_sanitize import sanitize_untrusted_block

_FIELD_CAP = 500
_CONTEXT_CAP = 4000


def _age_str(closed_at: Any) -> str:
    if not isinstance(closed_at, (int, float)) or closed_at <= 0:
        return "unknown time ago"
    secs = max(0.0, time.time() - float(closed_at))
    return f"{int(secs // 3600)}h {int((secs % 3600) // 60)}m ago"


def build_followup_context(event_doc: Any) -> str:
    """Extract evidence + last agent action + close reason from a closed event (sanitized)."""
    conversation = list(getattr(event_doc, "conversation", None) or [])
    parts = [
        f"This is a follow-up to event [{getattr(event_doc, 'id', '')}] which closed "
        f"{_age_str(getattr(event_doc, 'closed_at', None))} ({len(conversation)} turns, service: "
        f"{getattr(event_doc, 'service', '')}). The closed event's context is attached below. "
        "Use it as your starting point -- review what was done and continue from there || What is the next step?",
        "",
    ]
    evidence = getattr(getattr(event_doc, "event", None), "evidence", None)
    if evidence:
        display = getattr(evidence, "display_text", None) or str(evidence)
        parts.append(f"Original evidence: {display[:_FIELD_CAP]}")
    close_reason: str | None = None
    last_action: str | None = None
    for t in reversed(conversation):
        if t.action == "close" and not close_reason:
            close_reason = t.thoughts or t.result or ""
        elif t.actor != "user" and t.action in ("execute", "plan", "investigate") and not last_action:
            last_action = f"{t.actor}.{t.action}: {(t.result or t.thoughts or '')[:_FIELD_CAP]}"
        if close_reason and last_action:
            break
    if close_reason:
        parts.append(f"Close reason: {close_reason[:_FIELD_CAP]}")
    if last_action:
        parts.append(f"Last agent action: {last_action}")
    return sanitize_untrusted_block("\n".join(parts), max_len=_CONTEXT_CAP)


def build_followup_turns(event_doc: Any, user_turn: ConversationTurn) -> list[ConversationTurn]:
    """Return [system context turn, user turn] for create_event(initial_turns=...)."""
    ctx_turn = ConversationTurn(
        turn=1, actor="brain", action="context",
        thoughts=build_followup_context(event_doc), source="system",
    )
    return [ctx_turn, user_turn]
