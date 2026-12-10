# BlackBoard/src/channels/slack_tenancy.py
# @ai-rules:
# 1. [Constraint]: <= 100L; G-1 team Slack channel routing, G-4 channel-first intake, Home/prompt/thread/approval RBAC.
# 2. [Pattern]: Resolves PrincipalContext when is_tenancy_enforced() (IAM && auth); 0 I/O when off.
"""Slack multi-tenant principal resolution, channel routing (G-1/G-4), and RBAC helpers."""
from __future__ import annotations
from dataclasses import replace
import logging
from typing import Any, Sequence
from .. import auth
from ..iam.authz_tenancy import LEGACY_UNOWNED_OWNER, TenantStamp, can_mutate_tenant_item, can_view_tenant_item, canonical_workspace_id, infer_tenant_stamp, resolve_interactive_scope
from ..iam.binding_resolver import resolve_team_by_slack_channel, resolve_team_slack_channel
from ..iam.models import IAMForbiddenError, PrincipalContext, TeamRole, normalize_email
from ..iam.runtime import get_iam_cache, is_tenancy_enforced
logger = logging.getLogger("darwin.slack.tenancy")
async def resolve_slack_principal(slack_channel: Any, user_id: str, client: Any = None) -> PrincipalContext:
    """Resolve a Slack user into PrincipalContext (stateless if tenancy off; degraded + SlackAccessGate roles on outage)."""
    cached_email = slack_channel._get_cached_email(user_id)
    cl = client or getattr(getattr(slack_channel, "_app", None), "client", None)
    if cached_email is None and cl is not None and (is_tenancy_enforced() or auth.is_auth_enabled()):
        display_name = await slack_channel._resolve_display_name(cl, user_id)
        email = slack_channel._get_cached_email(user_id) or ""
    else:
        dn = (getattr(slack_channel, "_user_name_cache", None) or {}).get(user_id, ("", 0))
        display_name = dn[0] if isinstance(dn, tuple) and dn[0] else user_id
        email = cached_email or ""
    m_roles = slack_channel._maintainer_roles(email) if hasattr(slack_channel, "_maintainer_roles") else []
    cache = get_iam_cache() if is_tenancy_enforced() else None
    if not is_tenancy_enforced() or (not auth.is_auth_enabled() and cache is None):
        u_ctx = auth.get_user_from_slack(user_id, display_name, email, roles=m_roles)
        return PrincipalContext.from_user(u_ctx, resolution="stateless", is_platform_admin=not auth.is_auth_enabled(), break_glass_eligible=bool(m_roles))
    u_ctx = auth.get_user_from_slack(user_id, display_name, email, roles=[])
    if not email: return PrincipalContext.from_user(u_ctx, email=None, resolution="stateless", is_platform_admin=False)
    def _degraded() -> PrincipalContext: return PrincipalContext.from_user(auth.get_user_from_slack(user_id, display_name, email, roles=m_roles), resolution="degraded", iam_degraded=True, break_glass_eligible=bool(m_roles))
    if cache is None: return _degraded()
    try: principal = await cache.resolve(u_ctx)
    except Exception as exc: logger.warning("Slack IAM principal resolution degraded (%s): %s", type(exc).__name__, exc); return _degraded()
    if getattr(principal, "iam_degraded", False) and m_roles: return replace(principal, roles=list(dict.fromkeys([*(getattr(principal, "roles", ()) or ()), *m_roles])), break_glass_eligible=True)
    return principal

async def filter_slack_events_for_user(principal: PrincipalContext | None, events: Sequence[Any]) -> list[Any]:
    """Filter Slack event docs/dicts using D5/D6 tenancy rules (fail-closed on degraded non-break-glass)."""
    if not is_tenancy_enforced(): return list(events)
    if principal is None: return []
    if getattr(principal, "iam_degraded", False) and getattr(principal, "is_platform_admin", False) is not True and not getattr(principal, "break_glass_eligible", False): return []
    return [ev for ev in events if can_view_tenant_item(principal, ev)]
async def resolve_slack_intake_stamp(principal: PrincipalContext, *, channel_id: str | None = None, channel_type: str | None = None, parent_event: Any = None, infra_channel: str | None = None) -> TenantStamp:
    """Resolve G-4 channel-first TenantStamp for Slack event creation."""
    owner = normalize_email(getattr(principal, "email", None))
    if parent_event is not None:
        ps = infer_tenant_stamp(parent_event)
        allowed = can_view_tenant_item(principal, parent_event) if getattr(principal, "iam_degraded", False) and ps.workspace_scope == "private" else (bool(getattr(principal, "is_platform_admin", False) is True or getattr(principal, "break_glass_eligible", False)) if getattr(principal, "iam_degraded", False) else can_mutate_tenant_item(principal, parent_event, min_team_role="member"))
        if not allowed: raise IAMForbiddenError("Not authorized to follow up on this event")
        return TenantStamp(ps.workspace_scope, ps.team_id, ps.workspace_id, owner or ps.created_by_email)
    if channel_type in ("im", "modal") or (channel_id or "").startswith("D"):
        return TenantStamp("private", None, canonical_workspace_id("private", owner_email=owner or LEGACY_UNOWNED_OWNER), owner)
    if bound_team := await resolve_team_by_slack_channel(channel_id):
        if not (getattr(principal, "is_platform_admin", False) is True or principal.has_team_role(bound_team, "member")):
            raise IAMForbiddenError(f"Insufficient team role for channel bound to {bound_team}")
        return TenantStamp("team", bound_team, canonical_workspace_id("team", team_id=bound_team), owner)
    def_scope = getattr(principal, "default_scope", "private") or "private"
    if def_scope == "global" and getattr(principal, "is_platform_admin", False) is True and infra_channel and channel_id == infra_channel:
        return resolve_interactive_scope(principal, requested_scope="global")
    if def_scope == "team": return resolve_interactive_scope(principal, requested_scope=None)
    return resolve_interactive_scope(principal, requested_scope="private")

async def resolve_slack_target_channel(event_doc: Any, default_infra_channel: str | None) -> str | None:
    """Resolve G-1 automated Slack thread channel: private -> None, team -> configured or default, global -> default."""
    if not is_tenancy_enforced(): return default_infra_channel or None
    stamp = infer_tenant_stamp(event_doc)
    if stamp.workspace_scope == "private": return None
    if stamp.workspace_scope == "team" and stamp.team_id: return (await resolve_team_slack_channel(stamp.team_id)) or default_infra_channel or None
    return default_infra_channel or None
async def can_slack_user_mutate_event(slack_channel: Any, user_id: str, event_doc: Any, *, min_team_role: TeamRole = "member", client: Any = None, principal: PrincipalContext | None = None) -> bool:
    """Enforce Slack thread reply (member+) and plan approval (maintainer+) RBAC with degraded break-glass."""
    if not is_tenancy_enforced(): return True
    p = principal or await resolve_slack_principal(slack_channel, user_id, client=client)
    if min_team_role == "member" and not getattr(p, "email", None) and infer_tenant_stamp(event_doc).workspace_scope == "private" and user_id and getattr(event_doc, "slack_user_id", None) == user_id and (getattr(event_doc, "slack_channel_id", None) or "").startswith("D"):
        return True
    if getattr(p, "iam_degraded", False):
        if infer_tenant_stamp(event_doc).workspace_scope == "private": return can_view_tenant_item(p, event_doc)
        email = getattr(p, "email", "") or ""
        m_roles = slack_channel._maintainer_roles(email) if hasattr(slack_channel, "_maintainer_roles") else []
        allowed = bool(getattr(p, "is_platform_admin", False) is True or getattr(p, "break_glass_eligible", False) or m_roles)
        if allowed: logger.info("[Audit] Slack degraded break-glass: user=%s min_role=%s", email, min_team_role)
        return allowed
    return can_mutate_tenant_item(p, event_doc, min_team_role=min_team_role)
