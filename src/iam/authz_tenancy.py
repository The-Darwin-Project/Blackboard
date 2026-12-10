# BlackBoard/src/iam/authz_tenancy.py
# @ai-rules:
# 1. [Constraint]: <= 100L; PURE domain leaf -- NEVER import fastapi, asyncpg, redis, src.dependencies, src.agents, src.adapters, src.channels, or src.routes.
# 2. [Pattern]: Implements G-2 strict scope + non-admin read-only Global Fleet, G-3 4-case legacy inference, and D5/D6 role floors.
"""Pure tenant stamp model, G-3 legacy inference, and D5/D6/G-2 RBAC predicates."""
from __future__ import annotations
import logging, re
from dataclasses import dataclass
from typing import Any
from src.iam.models import ROLE_RANK, IAMForbiddenError, PrincipalContext, TeamRole, WorkspaceScope, normalize_email
logger = logging.getLogger("darwin.iam.authz_tenancy")
TEAM_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
LEGACY_UNOWNED_OWNER = "__legacy_unowned__"; LEGACY_UNOWNED_WORKSPACE_ID = f"private:{LEGACY_UNOWNED_OWNER}"
_INTERACTIVE_SOURCES = frozenset({"chat", "slack"})
def _f(item: Any, key: str) -> Any: return item.get(key) if isinstance(item, dict) else getattr(item, key, None)
def _valid_email(raw: Any) -> str | None: return n if (n := normalize_email(raw)) and "@" in n and len(n) <= 254 and not any(c.isspace() for c in n) else None
def canonical_workspace_id(scope: WorkspaceScope, *, team_id: str | None = None, owner_email: str | None = None) -> str:
    """Build canonical zero-whitespace workspace_id for a scope."""
    if scope == "global": return "global"
    if scope == "team":
        if not team_id or not TEAM_SLUG_RE.fullmatch(team_id): raise ValueError(f"Invalid team_id: {team_id!r}")
        return f"team:{team_id}"
    if scope == "private":
        if owner_email == LEGACY_UNOWNED_OWNER: return LEGACY_UNOWNED_WORKSPACE_ID
        if not (norm := normalize_email(owner_email)) or any(c.isspace() for c in norm): raise ValueError(f"Invalid private owner_email: {owner_email!r}")
        return f"private:{norm}"
    raise ValueError(f"Invalid workspace_scope: {scope!r}")
@dataclass(frozen=True)
class TenantStamp:
    """Validated canonical tenant ownership tuple."""
    workspace_scope: WorkspaceScope = "global"; team_id: str | None = None; workspace_id: str = "global"; created_by_email: str | None = None
    def __post_init__(self) -> None:
        if self.workspace_scope not in ("private", "team", "global"): raise ValueError(f"Invalid workspace_scope: {self.workspace_scope!r}")
        if self.created_by_email is not None:
            if not (norm := normalize_email(self.created_by_email)): raise ValueError("Invalid created_by_email")
            object.__setattr__(self, "created_by_email", norm)
        if self.workspace_scope == "team" and (not self.team_id or not TEAM_SLUG_RE.fullmatch(self.team_id) or self.workspace_id != f"team:{self.team_id}"): raise ValueError("Invalid team TenantStamp")
        elif self.workspace_scope == "private" and (self.team_id is not None or not self.workspace_id.startswith("private:") or len(self.workspace_id) <= 8 or any(c.isspace() for c in self.workspace_id)): raise ValueError("Invalid private TenantStamp")
        elif self.workspace_scope == "global" and (self.team_id is not None or self.workspace_id != "global"): raise ValueError("Invalid global TenantStamp")
def _priv(owner: str | None, ws_id: str | None = None) -> TenantStamp: return TenantStamp("private", None, ws_id if isinstance(ws_id, str) and ws_id.startswith("private:") and len(ws_id) > 8 and not any(c.isspace() for c in ws_id) else canonical_workspace_id("private", owner_email=owner or LEGACY_UNOWNED_OWNER), owner)
def infer_tenant_stamp(item: Any) -> TenantStamp:
    """Resolve TenantStamp using explicit fields or G-3 4-case legacy inference."""
    owner: str | None = None
    try:
        scope, team_id, ws_id = _f(item, "workspace_scope"), _f(item, "team_id"), _f(item, "workspace_id")
        owner = _valid_email(_f(item, "created_by_email") or _f(item, "created_by") or _f(item, "triggered_by"))
        if scope == "team": return TenantStamp("team", team_id, f"team:{team_id}", owner) if isinstance(team_id, str) and TEAM_SLUG_RE.fullmatch(team_id) else (logger.warning("infer_tenant_stamp: invalid team_id=%r; failing closed", team_id) or TenantStamp("private", None, LEGACY_UNOWNED_WORKSPACE_ID, owner))
        if scope == "private": return _priv(owner, ws_id)
        if scope == "global": return TenantStamp("global", None, "global", owner)
        if scope is not None and scope != "": return logger.warning("infer_tenant_stamp: unrecognized scope=%r; failing closed", scope) or TenantStamp("private", None, LEGACY_UNOWNED_WORKSPACE_ID, owner)
        if isinstance(team_id, str) and TEAM_SLUG_RE.fullmatch(team_id): return TenantStamp("team", team_id, f"team:{team_id}", owner)
        return _priv(owner) if _f(item, "source") in _INTERACTIVE_SOURCES else TenantStamp("global", None, "global", owner)
    except Exception as exc:
        logger.warning("infer_tenant_stamp error (%s); failing closed", exc); return _priv(owner)
def is_private_casual_general(item: Any) -> bool:
    """Return True for private casual general chats that must never pollute shared ops state."""
    if infer_tenant_stamp(item).workspace_scope != "private" or _f(item, "service") != "general": return False
    ev = _f(item, "event"); evid = _f(ev, "evidence") if ev is not None else None
    return _f(evid, "domain") == "casual" or _f(evid, "brain_domain") == "casual"
def _is_priv_owner(principal: PrincipalContext, stamp: TenantStamp) -> bool:
    caller = normalize_email(getattr(principal, "email", None))
    return bool(caller and stamp.workspace_id != LEGACY_UNOWNED_WORKSPACE_ID and stamp.workspace_id == f"private:{caller}")
def _has_role(principal: Any, slug: str, min_role: TeamRole) -> bool:
    if hasattr(principal, "has_team_role"): return bool(principal.has_team_role(slug, min_role))
    return any(m.team_slug == slug and ROLE_RANK.get(m.role, 0) >= ROLE_RANK.get(min_role, 99) for m in getattr(principal, "team_memberships", ()))
def _can_access(principal: Any, item: Any, *, write: bool, min_team_role: TeamRole = "viewer") -> bool:
    if getattr(principal, "is_platform_admin", False) is True: return True
    stamp = infer_tenant_stamp(item)
    if stamp.workspace_scope == "global": return not write
    if stamp.workspace_scope == "team": return bool(stamp.team_id and _has_role(principal, stamp.team_id, min_team_role))
    return _is_priv_owner(principal, stamp)
def can_view_tenant_item(principal: Any, item: Any) -> bool:
    """Return True if principal is authorized to read item under D5/D6."""
    return _can_access(principal, item, write=False)
def can_mutate_tenant_item(principal: Any, item: Any, *, min_team_role: TeamRole = "member") -> bool:
    """Return True if principal can mutate item (non-admin Global Fleet is strictly read-only per G-2)."""
    return _can_access(principal, item, write=True, min_team_role=min_team_role)
def matches_active_scope_filter(principal: Any, item: Any, *, scope: str | None = None, team_id: str | None = None) -> bool:
    """Filter readable items by active ScopeSwitcher selection (G-2)."""
    if not can_view_tenant_item(principal, item): return False
    if scope is None: return True
    stamp = infer_tenant_stamp(item)
    if scope == "private": return stamp.workspace_scope == "private" and _is_priv_owner(principal, stamp)
    if scope == "team": return bool(team_id and stamp.workspace_scope == "team" and stamp.team_id == team_id)
    if scope == "global": return True if getattr(principal, "is_platform_admin", False) is True else stamp.workspace_scope == "global"
    return False
def resolve_interactive_scope(principal: Any, *, requested_scope: str | None = None, requested_team: str | None = None, min_team_role: TeamRole = "member") -> TenantStamp:
    """Resolve and validate interactive event TenantStamp, clamping non-admin global to private."""
    is_pa, owner = getattr(principal, "is_platform_admin", False) is True, normalize_email(getattr(principal, "email", None))
    raw_scope, raw_team = (requested_scope or "").strip().lower(), (requested_team or "").strip()
    eff = raw_scope or ("team" if raw_team else (getattr(principal, "default_scope", "private") or "private"))
    if eff == "global": return TenantStamp("global", None, "global", owner) if is_pa else _priv(owner)
    if eff == "team":
        slug = raw_team or next((m.team_slug for m in getattr(principal, "team_memberships", ()) if ROLE_RANK.get(m.role, 0) >= ROLE_RANK.get(min_team_role, 2)), "")
        if not slug and raw_scope == "team": raise IAMForbiddenError("No authorized team membership for team scope")
        if not slug: return _priv(owner)
        if not TEAM_SLUG_RE.fullmatch(slug) or not (is_pa or _has_role(principal, slug, min_team_role)): raise IAMForbiddenError(f"Insufficient role for team: {slug}")
        return TenantStamp("team", slug, f"team:{slug}", owner)
    return _priv(owner)
