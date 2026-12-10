# BlackBoard/src/routes/iam_teams.py
# @ai-rules:
# 1. [Constraint]: <= 100L; team CRUD routes calling set_extra_lookup_groups() BEFORE request_refresh().
# 2. [Pattern]: PATCH allows team_admin of {slug} for description/slack_channel_id (name/idp_groups stay platform_admin-only) and busts global L1 + BindingResolver.
"""IAM team listing, creation, and update routes."""
from __future__ import annotations
import asyncio, inspect, logging, os
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from src.iam.authz_identity import resolve_principal
from src.iam.authz_privilege import require_iam_enabled, require_onboarded_any_admin, require_platform_admin
from src.iam.binding_resolver import invalidate_binding_cache
from src.iam.bootstrap import collect_extra_lookup_groups
from src.iam.models import IAMError, PrincipalContext
from src.iam.runtime import get_iam_cache, get_ocp_group_gate
from src.routes.iam_schemas import TeamCreateRequest, TeamUpdateRequest, active_repo_or_503, raise_iam_http, serialize_record
logger = logging.getLogger("darwin.routes.iam_teams")
teams_router = APIRouter(prefix="/api/iam/teams", tags=["iam"])
def _sget(o: Any, k: str) -> Any:
    return o.get(k) if callable(getattr(o, "get", None)) and not inspect.iscoroutinefunction(o.get) else None
async def _sync_group_lookup(repo: Any) -> None:
    invalidate_binding_cache()
    if (gate := get_ocp_group_gate()) is not None: gate.set_extra_lookup_groups(collect_extra_lookup_groups(await repo.list_teams())); gate.request_refresh()
    if (cache := get_iam_cache()) is not None: await cache.invalidate_global()
async def _validate_team_channel(request: Request, channel_id: str, *, is_pa: bool, caller_email: str | None = None) -> None:
    if channel_id in {c for c in (os.getenv("SLACK_INFRA_CHANNEL", "").strip(), os.getenv("SLACK_MR_CHANNEL", "").strip()) if c}:
        raise HTTPException(status_code=400, detail="Cannot bind default infra or MR channel")
    slack_app = getattr(request.app.state, "slack", None) or getattr(request.app.state, "slack_channel", None)
    client = getattr(getattr(slack_app, "_app", None), "client", None)
    if client is None:
        if not is_pa: raise HTTPException(status_code=503, detail="Slack client unavailable for channel verification")
        logger.warning("Skipping channel is_member check: Slack client unavailable"); return
    try: info = await asyncio.wait_for(client.conversations_info(channel=channel_id), timeout=2.0)
    except asyncio.TimeoutError as exc:
        if not is_pa: raise HTTPException(status_code=503, detail="Slack channel verification timed out") from exc
        return
    except Exception as exc:
        if not is_pa: raise HTTPException(status_code=400, detail="Slack channel verification failed") from exc
        return
    ch = _sget(info, "channel")
    if ch is None or _sget(ch, "is_archived") or _sget(ch, "is_private") or not _sget(ch, "is_member"):
        raise HTTPException(status_code=400, detail="Darwin bot must be a member of that active public Slack channel")
    if not is_pa and caller_email and callable(getattr(client, "users_lookupByEmail", None)) and callable(getattr(client, "conversations_members", None)):
        try:
            uid = _sget(_sget(await asyncio.wait_for(client.users_lookupByEmail(email=caller_email), timeout=2.0), "user"), "id")
            cur, is_mem = "", False
            for _ in range(5):
                if not uid: break
                m_resp = await asyncio.wait_for(client.conversations_members(channel=channel_id, limit=1000, **({"cursor": cur} if cur else {})), timeout=2.0)
                if uid in (_sget(m_resp, "members") or ()): is_mem = True; break
                if not (cur := str(_sget(_sget(m_resp, "response_metadata"), "next_cursor") or "").strip()): break
            if not is_mem: raise HTTPException(status_code=403, detail="Caller must be a member of that Slack channel")
        except HTTPException: raise
        except asyncio.TimeoutError as exc: raise HTTPException(status_code=503, detail="Slack membership verification timed out") from exc
        except Exception as exc: raise HTTPException(status_code=403, detail="Slack membership verification failed") from exc
@teams_router.get("")
async def list_teams(principal: PrincipalContext = Depends(resolve_principal), _: None = Depends(require_iam_enabled)) -> list[dict[str, Any]]:
    """List IAM teams (idp_groups redacted to [] unless platform_admin or team_admin of that team)."""
    if not principal.email: raise HTTPException(status_code=401, detail="Authentication required")
    if principal.iam_degraded: raise HTTPException(status_code=503, detail="iam_unavailable")
    repo, is_pa, managed = active_repo_or_503(), principal.is_platform_admin is True, set(principal.managed_team_slugs())
    try:
        return [(d if (is_pa or t.slug in managed) else {**d, "idp_groups": []}) for t in await repo.list_teams() for d in (serialize_record(t),)]
    except IAMError as exc: raise_iam_http(exc)
@teams_router.post("", status_code=201)
async def create_team(body: TeamCreateRequest, request: Request, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    """Create a team, sync OCP lookup groups before refresh, and invalidate global L1."""
    if body.slack_channel_id is not None: await _validate_team_channel(request, body.slack_channel_id, is_pa=True)
    repo = active_repo_or_503()
    try:
        rec = await repo.create_team(slug=body.slug, name=body.name, description=body.description, idp_groups=body.idp_groups, slack_channel_id=body.slack_channel_id, actor_email=principal.email or "")
        if body.slack_channel_id is not None: logger.info("[Audit] team=%s slack_channel_id=%s actor=%s", body.slug, body.slack_channel_id, principal.email)
        await _sync_group_lookup(repo); return serialize_record(rec)
    except IAMError as exc: raise_iam_http(exc)
@teams_router.patch("/{slug}")
async def update_team(slug: str, body: TeamUpdateRequest, request: Request, principal: PrincipalContext = Depends(require_onboarded_any_admin)) -> dict[str, Any]:
    """Update team metadata / Slack channel (team_admin of {slug}) or name/idp_groups (platform_admin)."""
    is_pa, ch_set, repo = principal.is_platform_admin is True, ("slack_channel_id" in body.model_fields_set), active_repo_or_503()
    if not is_pa and not principal.has_team_role(slug, "team_admin"): raise HTTPException(status_code=403, detail="Team or platform admin privileges required")
    if not is_pa and (body.name is not None or body.idp_groups is not None): raise HTTPException(status_code=403, detail="Platform admin privileges required for name or idp_groups")
    if ch_set and body.slack_channel_id is not None: await _validate_team_channel(request, body.slack_channel_id, is_pa=is_pa, caller_email=principal.email)
    try:
        rec = await repo.update_team(slug=slug, name=body.name, description=body.description, idp_groups=body.idp_groups, actor_email=principal.email or "", **({"slack_channel_id": body.slack_channel_id} if ch_set else {}))
        if ch_set: logger.info("[Audit] team=%s slack_channel_id=%s actor=%s", slug, body.slack_channel_id, principal.email)
        if body.idp_groups is not None: await _sync_group_lookup(repo)
        elif ch_set:
            invalidate_binding_cache()
            if (cache := get_iam_cache()) is not None: await cache.invalidate_global()
        return serialize_record(rec)
    except IAMError as exc: raise_iam_http(exc)
@teams_router.delete("/{slug}")
async def delete_team(slug: str, principal: PrincipalContext = Depends(require_platform_admin)) -> dict[str, Any]:
    repo = active_repo_or_503()
    try:
        await repo.delete_team(slug, principal.email or "system"); await _sync_group_lookup(repo)
        return {"status": "deleted", "deleted": slug}
    except IAMError as exc: raise_iam_http(exc)
