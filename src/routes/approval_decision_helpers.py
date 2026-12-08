# BlackBoard/src/routes/approval_decision_helpers.py
# @ai-rules:
# 1. [Constraint]: Pure dataclasses and validation functions for approval routing.
# 2. [Constraint]: <= 100 lines.
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel, Field

from ..models import ConversationTurn, WRITE_IN_OPTION_ID
from ..utils.attachments import validate_image_attachment  # re-exported for callers


class DecisionRequest(BaseModel):
    """Payload for POST /queue/{event_id}/decision."""
    approval_id: Optional[str] = None
    option_id: str = ""
    message: Optional[str] = Field(None, description="Required if option_id is __write_in__")
    write_in_text: Optional[str] = Field(None, description="Legacy write in text")
    image: Optional[str] = Field(None, description="Base64 data URI of an attached image")
    reject_reason: Optional[str] = Field(None, description="Legacy reject reason")
    expected_sha: Optional[str] = Field(None, description="Override for SHA drift confirmation")


@dataclass
class ApprovalDecisionOutcome:
    """The result of an execute_approval_decision attempt."""
    kind: str  # "ok", "auth_rejected", "not_waiting", "invalid_option", "invalid_image", "sha_drift"
    message: str
    turn: Optional[ConversationTurn] = None
    request_turn: Optional[ConversationTurn] = None
    expected_sha: Optional[str] = None
    actual_sha: Optional[str] = None


def resolve_selected_option(
    options: list, option_id: str | None, legacy_mode: str | None, msg: str | None, has_image: bool = False,
) -> tuple[dict | None, ApprovalDecisionOutcome | None]:
    """Resolve and validate the selected option or write-in payload."""
    if option_id == WRITE_IN_OPTION_ID:
        if not ((msg and msg.strip()) or has_image):
            return None, ApprovalDecisionOutcome(kind="invalid_option", message="Write-in requires a message")
        return {"id": WRITE_IN_OPTION_ID, "label": "Write-in", "effect": "steer"}, None
    if legacy_mode:
        matches = [o for o in options if (o.get("effect") if isinstance(o, dict) else o.effect) == legacy_mode]
        if len(matches) > 1:
            return None, ApprovalDecisionOutcome(kind="ambiguous_options", message="Multiple options match this effect")
    else:
        matches = [o for o in options if (o.get("id") if isinstance(o, dict) else o.id) == option_id]
    if not matches:
        return None, ApprovalDecisionOutcome(kind="invalid_option", message="Invalid option selected")
    o = matches[0]
    sel = {"id": o.get("id"), "label": o.get("label", ""), "effect": o.get("effect")} if isinstance(o, dict) else {"id": o.id, "label": o.label, "effect": o.effect}
    return sel, None


