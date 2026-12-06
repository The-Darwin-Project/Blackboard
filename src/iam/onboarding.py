# BlackBoard/src/iam/onboarding.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure use-cases -- NEVER import fastapi, asyncpg, redis, or adapter layers.
# 2. [Pattern]: Typed against narrow IAMOnboardingPort + separate IamNotifierPort; best-effort notification fan-out.
"""Pure onboarding and profile-preference use-cases."""
from __future__ import annotations

import logging
from dataclasses import replace
from typing import Any

from src.iam.models import IAMForbiddenError, IAMValidationError, PrincipalContext
from src.iam.onboarding_models import (
    OnboardingInput, OnboardingResult, PreferencesInput,
    normalize_vcs_username, validate_display_name,
)
from src.iam.ports_onboarding import IAMOnboardingPort, IamNotifierPort
from src.iam.records import UserRecord

logger = logging.getLogger("darwin.iam.onboarding")


async def submit_user_onboarding(
    *,
    repo: IAMOnboardingPort,
    cache: Any,
    notifier: IamNotifierPort | None,
    principal: PrincipalContext,
    data: OnboardingInput,
) -> OnboardingResult:
    """Validate, commit onboarding state, bust user cache, and fan out Slack admin cards."""
    dn = validate_display_name(data.display_name)
    gh = normalize_vcs_username(data.github_username, "github")
    gl = normalize_vcs_username(data.gitlab_username, "gitlab")
    if not data.ai_governance_ack:
        raise IAMValidationError("AI governance acknowledgment is required", field="ai_governance_ack")
    if data.default_scope == "global" and principal.is_platform_admin is not True:
        raise IAMForbiddenError("Only platform admins can set default_scope='global'")
    email = principal.email or ""
    clean = replace(data, display_name=dn, github_username=gh, gitlab_username=gl)
    res = await repo.complete_onboarding(email=email, data=clean)
    if cache is not None:
        await cache.invalidate_user(email)
    if notifier is not None:
        for jr in res.created_join_requests:
            try:
                recipients = await repo.list_team_admin_emails(jr.team_slug)
                if not recipients:
                    recipients = await repo.list_platform_admin_emails()
                if recipients:
                    await notifier.notify_join_request_created(jr, recipients, requester_display_name=res.user.display_name)
            except Exception:
                logger.warning("Failed to notify join request %s", jr.id, exc_info=True)
        if res.created_assistance_request is not None:
            try:
                recipients = await repo.list_platform_admin_emails()
                if recipients:
                    await notifier.notify_assistance_created(res.created_assistance_request, recipients, requester_display_name=res.user.display_name)
            except Exception:
                logger.warning("Failed to notify assistance request %s", res.created_assistance_request.id, exc_info=True)
    return res


async def update_user_preferences(
    *,
    repo: IAMOnboardingPort,
    cache: Any,
    principal: PrincipalContext,
    data: PreferencesInput,
) -> UserRecord:
    """Validate and update user profile preferences, clamping ex-admin 'global' scope."""
    dn = validate_display_name(data.display_name) if data.display_name is not None else None
    gh = None if data.clear_github else (normalize_vcs_username(data.github_username, "github") if data.github_username is not None else None)
    gl = None if data.clear_gitlab else (normalize_vcs_username(data.gitlab_username, "gitlab") if data.gitlab_username is not None else None)
    if data.default_scope == "global" and principal.is_platform_admin is not True:
        raise IAMForbiddenError("Only platform admins can set default_scope='global'")
    eff_scope = (
        "private"
        if (data.default_scope is None and principal.default_scope == "global" and principal.is_platform_admin is not True)
        else data.default_scope
    )
    email = principal.email or ""
    clean = replace(data, display_name=dn, github_username=gh, gitlab_username=gl, default_scope=eff_scope)
    updated = await repo.update_preferences(email=email, data=clean)
    if cache is not None:
        await cache.invalidate_user(email)
    return updated
