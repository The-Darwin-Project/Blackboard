# BlackBoard/src/state/archive_tenant_filter.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure (no asyncpg/redis/fastapi/src.iam/src.agents); duck principal.
# 2. [Pattern]: The SQL/memory prefilter is a SUPERSET of D5/D6 visibility + active scope (legacy
#    NULL/'' scope rows pass) so it only trims rows Python would drop; filter_items_for_request
#    stays the authoritative defense-in-depth filter (M2: no short pages for private/team).
# 3. [Constraint]: SQL text lives in archive_tenant_sql (shared events + reports predicate);
#    matches_tenant_filter is its in-memory parity -- change both together.
"""Tenant prefilter for cold closed-event / closed-report list queries (fix pass A, M2)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class ArchiveTenantFilter:
    """Visible-row superset for a non-admin (or scope-narrowed) caller."""
    allow_global: bool = False
    team_ids: tuple[str, ...] = ()
    private_workspace_id: str | None = None
    owner_email: str | None = None


def _norm_email(raw: Any) -> str | None:
    return (raw.strip().lower() or None) if isinstance(raw, str) else None


def _is_break_glass(principal: Any) -> bool:
    # Mirrors routes.tenant_http_helpers._is_break_glass (break-glass callers are never filtered).
    degraded = getattr(principal, "iam_degraded", False) is True
    return degraded and getattr(principal, "break_glass_eligible", False) is True


def build_tenant_filter(principal: Any, *, enforced: bool, scope: str | None = None,
                        team_id: str | None = None) -> ArchiveTenantFilter | None:
    """None = unrestricted (tenancy off, break-glass, or admin without a narrowing scope)."""
    if not enforced or principal is None or _is_break_glass(principal):
        return None
    is_admin = getattr(principal, "is_platform_admin", False) is True
    if is_admin and scope in (None, "global"):
        return None
    email = _norm_email(getattr(principal, "email", None))
    private_ws = f"private:{email}" if email else None
    if scope is None:
        members = getattr(principal, "team_memberships", ()) or ()
        teams = {getattr(m, "team_slug", None) for m in members}
        return ArchiveTenantFilter(True, tuple(sorted(t for t in teams if t)), private_ws, email)
    if scope == "private":
        return ArchiveTenantFilter(False, (), private_ws, email)
    if scope == "team":
        return ArchiveTenantFilter(False, (team_id,) if team_id else ())
    if scope == "global":
        return ArchiveTenantFilter(allow_global=True)
    return ArchiveTenantFilter()  # unknown scope: only legacy rows reach the Python filter


def tenant_sql_args(tenant: ArchiveTenantFilter | None) -> tuple[Any, ...]:
    """Positional args for archive_tenant_sql.tenant_predicate_sql (flag..email)."""
    if tenant is None:
        return (False, False, [], None, None)
    return (True, tenant.allow_global, list(tenant.team_ids), tenant.private_workspace_id,
            tenant.owner_email)


def matches_tenant_filter(tenant: ArchiveTenantFilter | None, doc: dict) -> bool:
    """In-memory parity of archive_tenant_sql.tenant_predicate_sql."""
    if tenant is None:
        return True
    scope = doc.get("workspace_scope")
    if scope is None or scope == "":
        return True
    if scope == "global":
        return tenant.allow_global
    if scope == "team":
        return doc.get("team_id") in tenant.team_ids
    if scope == "private":
        ws = tenant.private_workspace_id
        ws_ok = ws is not None and doc.get("workspace_id") == ws
        owner = _norm_email(doc.get("created_by_email"))
        # owner None -> infer_tenant_stamp may fall back to created_by/triggered_by: keep row
        return ws_ok or owner is None or owner == tenant.owner_email
    return False
