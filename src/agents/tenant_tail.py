# BlackBoard/src/agents/tenant_tail.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure helper -- ZERO redis, src.state, src.agents.brain, src.agents.llm, google, or anthropic imports.
# 2. [Security]: format_tenant_overlay validates structural identifiers AND sanitizes every component via
#    sanitize_untrusted_line(..., max_len=128, redact=False) to neutralize </event_state>, [!call:, and bidi/control chars.
# 3. [Pattern]: Enforces cross-event visibility/mutation boundaries across private, team, global, and jarvis events.
"""Tenant overlay formatter and cross-event workspace isolation helpers (VMER-2506)."""
from __future__ import annotations
import re
from typing import Any
from ..iam.authz_tenancy import LEGACY_UNOWNED_OWNER, LEGACY_UNOWNED_WORKSPACE_ID, TEAM_SLUG_RE, TenantStamp, infer_tenant_stamp, is_private_casual_general
from ..iam.runtime import is_tenancy_enforced
from ..utils.prompt_sanitize import sanitize_untrusted_line
__all__ = ["can_cross_event_mutate", "event_session_tenant_kwargs", "format_tenant_overlay", "is_cross_event_visible", "is_private_casual_general"]
_VALID_SCOPES = frozenset({"private", "team", "global"})
_WS_ID_RE = re.compile(r"^(?:global|team:[a-z0-9][a-z0-9_-]{0,62}|private:[A-Za-z0-9_.+@:-]{1,120})$")

def _clean_part(raw: str | None, fallback: str) -> str:
    val = sanitize_untrusted_line(raw, max_len=128, redact=False).replace("|", "").strip() if raw else ""
    return val or fallback

def format_tenant_overlay(workspace_scope: str | None = None, team_id: str | None = None, workspace_id: str | None = None, created_by_email: str | None = None) -> str:
    """Validate and sanitize tenant ownership fields into one single-line <event_state> overlay."""
    scope = workspace_scope if workspace_scope in _VALID_SCOPES else "global"
    team = team_id if (isinstance(team_id, str) and TEAM_SLUG_RE.fullmatch(team_id)) else "none"
    if scope == "team" and team == "none": scope = "global"
    if isinstance(workspace_id, str) and _WS_ID_RE.match(workspace_id): ws = workspace_id
    elif scope == "team" and team != "none": ws = f"team:{team}"
    elif scope == "private": ws = f"private:{LEGACY_UNOWNED_OWNER}"
    else: ws = "global"
    owner = created_by_email if isinstance(created_by_email, str) and created_by_email.strip() else "none"
    return f"Tenant Workspace: scope={_clean_part(scope, 'global')} | team={_clean_part(team, 'none')} | workspace={_clean_part(ws, 'global')} | owner={_clean_part(owner, 'none')}"

def _event_source(item: Any) -> str | None:
    return item.get("source") if isinstance(item, dict) else getattr(item, "source", None)
def _same_private_owner(c_stamp: TenantStamp, t_stamp: TenantStamp) -> bool:
    if c_stamp.created_by_email and t_stamp.created_by_email: return c_stamp.created_by_email == t_stamp.created_by_email
    return c_stamp.workspace_id != LEGACY_UNOWNED_WORKSPACE_ID and c_stamp.workspace_id == t_stamp.workspace_id
def _check_cross_event(caller_event: Any, target_event: Any, *, iam_enabled: bool | None, allow_global_read: bool) -> bool:
    if not (is_tenancy_enforced() if iam_enabled is None else iam_enabled): return True
    if caller_event is None or target_event is None: return False
    c_stamp, t_stamp = infer_tenant_stamp(caller_event), infer_tenant_stamp(target_event)
    is_jarvis = _event_source(caller_event) == "jarvis"
    if t_stamp.workspace_scope == "private": return c_stamp.workspace_scope == "private" and not is_jarvis and _same_private_owner(c_stamp, t_stamp)
    if t_stamp.workspace_scope == "global": return allow_global_read or c_stamp.workspace_scope == "global" or is_jarvis
    return c_stamp.workspace_scope == "team" and bool(c_stamp.team_id) and c_stamp.team_id == t_stamp.team_id
def is_cross_event_visible(caller_event: Any, target_event: Any, *, iam_enabled: bool | None = None) -> bool:
    """Return True if caller_event may read target_event across cross-event tools/context."""
    return _check_cross_event(caller_event, target_event, iam_enabled=iam_enabled, allow_global_read=True)
def can_cross_event_mutate(caller_event: Any, target_event: Any, *, iam_enabled: bool | None = None) -> bool:
    """Return True if caller_event may mutate target_event (e.g., sticky notes)."""
    return _check_cross_event(caller_event, target_event, iam_enabled=iam_enabled, allow_global_read=False)


def event_session_tenant_kwargs(event: Any) -> dict[str, Any]:
    """Build tenant keyword arguments for AgentSessionStore lookups/writes from an event."""
    if event is None:
        return {"team_id": None, "workspace_scope": "global"}
    raw_scope = event.get("workspace_scope") if isinstance(event, dict) else getattr(event, "workspace_scope", None)
    if raw_scope is not None and not isinstance(raw_scope, str):
        return {"team_id": None, "workspace_scope": "global"}
    stamp = infer_tenant_stamp(event)
    kw: dict[str, Any] = {"team_id": stamp.team_id, "workspace_scope": stamp.workspace_scope}
    if stamp.workspace_scope == "private":
        kw["workspace_id"] = stamp.workspace_id
        kw["created_by_email"] = stamp.created_by_email
    return kw
