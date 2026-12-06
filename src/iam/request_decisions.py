# BlackBoard/src/iam/request_decisions.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure use-cases -- NEVER import fastapi, asyncpg, redis, or adapter layers.
# 2. [Pattern]: Enforces R-2 team-scope, [SEC-01] platform_admin, JOIN_ROLES ceiling before already_decided, and race winner re-fetch.
"""Pure join-request and assistance-request creation/decision use-cases."""
from __future__ import annotations
import logging
from typing import Any
from src.iam.models import AdminGuardrailError, IAMForbiddenError, IAMNotFoundError, PrincipalContext, TeamRole
from src.iam.onboarding_models import JOIN_ROLES, DecisionOutcome
from src.iam.ports import IAMRepositoryPort
from src.iam.ports_onboarding import IamNotifierPort
from src.iam.records import AssistanceRequestRecord, JoinRequestRecord
logger = logging.getLogger("darwin.iam.decisions")

async def create_join_with_notify(
    *, repo: IAMRepositoryPort, notifier: IamNotifierPort | None, principal: PrincipalContext,
    team_slug: str, requested_role: TeamRole = "member", message: str = "",
) -> JoinRequestRecord:
    """Create a pending join request and fan out team_admin (or platform_admin fallback) cards."""
    rec = await repo.create_join_request(team_slug=team_slug, requester_email=principal.email or "", requested_role=requested_role, message=message)
    if notifier is not None:
        try:
            recipients = await repo.list_team_admin_emails(team_slug) or await repo.list_platform_admin_emails()
            if recipients: await notifier.notify_join_request_created(rec, recipients, requester_display_name=principal.display_name or "")
        except Exception: logger.warning("Failed to notify join request %s", rec.id, exc_info=True)
    return rec

async def create_assistance_with_notify(
    *, repo: IAMRepositoryPort, notifier: IamNotifierPort | None, principal: PrincipalContext, message: str = "",
) -> AssistanceRequestRecord:
    """Create a pending assistance request and fan out cards strictly to platform admins."""
    rec = await repo.create_assistance_request(requester_email=principal.email or "", message=message)
    if notifier is not None:
        try:
            recipients = await repo.list_platform_admin_emails()
            if recipients: await notifier.notify_assistance_created(rec, recipients, requester_display_name=principal.display_name or "")
        except Exception: logger.warning("Failed to notify assistance request %s", rec.id, exc_info=True)
    return rec

async def decide_join_request_use_case(
    *, repo: IAMRepositoryPort, cache: Any, notifier: IamNotifierPort | None,
    actor: PrincipalContext, request_id: str, approve: bool, role: TeamRole | None = None,
) -> DecisionOutcome:
    """Enforce R-2 team-scope and JOIN_ROLES, decide join request, bust cache, and freeze cards."""
    existing = await repo.get_join_request(request_id)
    if existing is None: raise IAMNotFoundError(f"Join request not found: {request_id}")
    if actor.is_platform_admin is not True and existing.team_slug not in actor.managed_team_slugs():
        raise IAMForbiddenError("Not a team_admin for target team")
    if role is not None and role not in JOIN_ROLES:
        raise AdminGuardrailError("Join request decision cannot grant team_admin")
    try:
        rec = await repo.decide_join_request(request_id=request_id, approve=approve, actor_email=actor.email or "", role=role)
    except AdminGuardrailError:
        latest = await repo.get_join_request(request_id)
        if latest is not None and latest.status != "pending": return DecisionOutcome(record=latest, already_decided=True)
        raise
    if approve and cache is not None: await cache.invalidate_user(rec.requester_email)
    if notifier is not None:
        try: await notifier.notify_join_request_decided(rec)
        except Exception: logger.warning("Failed to freeze join request cards %s", rec.id, exc_info=True)
    return DecisionOutcome(record=rec, already_decided=False)

async def resolve_assistance_use_case(
    *, repo: IAMRepositoryPort, cache: Any, notifier: IamNotifierPort | None,
    actor: PrincipalContext, request_id: str, assigned_team_slug: str | None = None, role: TeamRole = "member",
) -> DecisionOutcome:
    """Enforce [SEC-01] platform_admin & JOIN_ROLES, resolve assistance, bust cache, and freeze cards."""
    if actor.is_platform_admin is not True:
        raise IAMForbiddenError("Platform admin privileges required")
    if role not in JOIN_ROLES:
        raise AdminGuardrailError("Assistance resolution cannot grant team_admin")
    try:
        rec = await repo.resolve_assistance_request(request_id=request_id, actor_email=actor.email or "", assigned_team_slug=assigned_team_slug, role=role)
    except AdminGuardrailError:
        latest = await repo.get_assistance_request(request_id)
        if latest is not None and latest.status != "pending": return DecisionOutcome(record=latest, already_decided=True)
        raise
    if assigned_team_slug and cache is not None: await cache.invalidate_user(rec.requester_email)
    if notifier is not None:
        try: await notifier.notify_assistance_resolved(rec)
        except Exception: logger.warning("Failed to freeze assistance cards %s", rec.id, exc_info=True)
    return DecisionOutcome(record=rec, already_decided=False)
