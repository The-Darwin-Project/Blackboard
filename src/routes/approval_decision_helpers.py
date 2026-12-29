# BlackBoard/src/routes/approval_decision_helpers.py
# @ai-rules:
# 1. [Constraint]: Pure dataclasses and validation functions for approval routing.
# 2. [Constraint]: <= 100 lines.
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Optional
from pydantic import BaseModel, Field
from ..models import ApprovalResolution, ConversationTurn, WRITE_IN_OPTION_ID
from ..utils.attachments import validate_image_attachment  # re-exported for callers
from ..utils.vcs_target import build_approval_binding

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
        if not ((msg and msg.strip()) or has_image): return None, ApprovalDecisionOutcome(kind="invalid_option", message="Write-in requires a message")
        return {"id": WRITE_IN_OPTION_ID, "label": "Write-in", "effect": "steer"}, None
    if legacy_mode:
        matches = [o for o in options if (o.get("effect") if isinstance(o, dict) else o.effect) == legacy_mode]
        if len(matches) > 1: return None, ApprovalDecisionOutcome(kind="ambiguous_options", message="Multiple options match this effect")
    else:
        matches = [o for o in options if (o.get("id") if isinstance(o, dict) else o.id) == option_id]
    if not matches: return None, ApprovalDecisionOutcome(kind="invalid_option", message="Invalid option selected")
    o = matches[0]
    return ({"id": o.get("id"), "label": o.get("label", ""), "effect": o.get("effect")} if isinstance(o, dict) else {"id": o.id, "label": o.label, "effect": o.effect}), None

def should_check_vcs_drift(event: Any, expected_sha: str | None = None) -> bool:
    """True unless the approval is an operational/general decision with no target URL or SHA."""
    pending = getattr(event, "pending_approval", None)
    cat = getattr(pending, "category", None) if pending else None
    p_url = getattr(pending, "target_url", None) if pending else None
    req_sha = getattr(event, "approval_requested_sha", None) or (getattr(pending, "requested_sha", None) if pending else None)
    has_target_or_sha = any(isinstance(v, str) and v.strip() for v in (p_url, req_sha, expected_sha))
    return not (cat in ("operational", "general") and not has_target_or_sha)

def build_approval_resolution_and_turn(
    *, event: Any, current_apv: str | None, selected: dict[str, Any], is_writein: bool, clean_msg: str | None,
    img: str | None, source: str, ident: str | None, label: str | None, live_mr_id: str | None, live_sha_str: str | None,
) -> tuple[ApprovalResolution, ConversationTurn]:
    """Build category/target-bound ApprovalResolution and user ConversationTurn."""
    is_approve = selected["effect"] == "approve"
    binding = build_approval_binding(
        event,
        live_sha=live_sha_str if is_approve else None,
        live_mr_id=live_mr_id if is_approve else None,
    )
    vcs = binding.get("vcs")
    pending = getattr(event, "pending_approval", None)
    mr_id = (live_mr_id or (vcs.get("mr_id") if isinstance(vcs, dict) else None)) if is_approve else None
    mr_sha = live_sha_str if is_approve else None
    target_url = vcs.get("target_url") if isinstance(vcs, dict) else getattr(pending, "target_url", None)
    target_repo = vcs.get("repo") if isinstance(vcs, dict) else getattr(pending, "target_repo", None)
    action = "write_in" if is_writein else ("approve" if is_approve else ("reject" if selected["effect"] == "reject" else "select_option"))
    res = ApprovalResolution(
        approval_id=current_apv, outcome="write_in" if is_writein else "option", option_id=selected["id"],
        option_label=selected["label"], effect=selected["effect"], write_in_text=clean_msg if is_writein else None,
        resolved_by=label or ident or "system", resolved_at=time.time(), approved_mr_id=mr_id,
        approved_mr_sha=mr_sha, target_url=target_url, target_repo=target_repo,
        category=(getattr(pending, "category", None) if pending is not None else None),
    )
    user_turn = ConversationTurn(
        turn=len(event.conversation) + 1, actor="user", action=action, thoughts=clean_msg, image=img, source=source,
        user_name=label, selected_option_id=selected["id"], selected_option_label=selected["label"],
        approved_mr_id=mr_id, approved_mr_sha=mr_sha, approval_binding=binding,
    )
    return res, user_turn


