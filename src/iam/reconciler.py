# BlackBoard/src/iam/reconciler.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Pattern]: SQL D2 JIT reconciler -- additive 'member' floor, multi-group revocability iff all idp_groups fetched.
"""JIT user + IdP/OCP group reconciler implementing SQL D2 and partial-fetch safety."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src import auth
from src.iam.models import AdminSource, PrincipalContext, normalize_email

_LAST_SEEN_THROTTLE_S = 300.0


def _lower_set(values: Any) -> frozenset[str]:
    return frozenset(str(v).strip().lower() for v in (values or ()) if str(v).strip())


class JITIdentityReconciler:
    """Reconcile UserContext + group snapshot against IAM repository into PrincipalContext."""

    def __init__(self, repo: Any, group_provider: Any = None) -> None:
        self._repo = repo
        self._group_provider = group_provider

    async def reconcile_user(self, user: Any) -> PrincipalContext:
        norm = normalize_email(getattr(user, "email", None))
        if not norm or "@" not in norm:
            return PrincipalContext.from_user(user, email=None, resolution="stateless", is_platform_admin=False)

        jwt_roles = _lower_set(getattr(user, "roles", None)) if getattr(user, "source", "dashboard") == "dashboard" else frozenset()
        obs_admins = _lower_set(auth.OBS_ADMIN_GROUPS)
        jwt_auth = (
            self._group_provider is None
            and getattr(user, "jwt_exp", None) is not None
            and getattr(user, "groups_claim_present", False) is True
            and getattr(user, "source", "dashboard") == "dashboard"
        )
        p_groups, fetched_raw, provider_healthy = (
            self._group_provider.get_user_group_snapshot(norm) if self._group_provider is not None else (frozenset(), frozenset(), False)
        )

        user_groups = jwt_roles | _lower_set(p_groups)
        fetched_lower = _lower_set(fetched_raw)
        existing = await self._repo.fetch_principal(norm)

        is_idp_admin = False
        admin_src: AdminSource | None = None
        if obs_admins and not obs_admins.isdisjoint(user_groups):
            is_idp_admin, admin_src = True, "idp"
        elif (provider_healthy and obs_admins <= fetched_lower) or jwt_auth:
            is_idp_admin, admin_src = False, None
        elif existing is not None and existing.is_platform_admin and existing.is_platform_admin_source == "idp":
            is_idp_admin, admin_src = True, "idp"

        touch_last_seen = True
        if existing is not None and existing.last_seen_at is not None:
            last_seen = existing.last_seen_at if existing.last_seen_at.tzinfo else existing.last_seen_at.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - last_seen).total_seconds() < _LAST_SEEN_THROTTLE_S:
                touch_last_seen = False

        display = str(getattr(user, "display_name", None) or norm.split("@", 1)[0])
        full = str(getattr(user, "full_name", None) or display)
        user_rec = await self._repo.upsert_jit_user(
            email=norm, display_name=display, full_name=full,
            is_platform_admin=is_idp_admin, is_platform_admin_source=admin_src,
            touch_last_seen=touch_last_seen,
        )
        if existing is None:
            await self._repo.ensure_private_workspace(norm)

        matched: list[str] = []
        revocable: list[str] = []
        for team in await self._repo.list_teams():
            t_groups = _lower_set(team.idp_groups)
            if not t_groups: continue
            if not t_groups.isdisjoint(user_groups): matched.append(team.slug)
            elif (provider_healthy and t_groups <= fetched_lower) or jwt_auth: revocable.append(team.slug)

        if matched or revocable:
            await self._repo.reconcile_idp_memberships(norm, matched, revocable)
            refreshed = await self._repo.fetch_principal(norm)
            if refreshed is not None:
                user_rec = refreshed

        return PrincipalContext.from_user(
            user, resolution="db", iam_degraded=False, break_glass_eligible=bool(obs_admins & jwt_roles),
            display_name=user_rec.display_name or getattr(user, "display_name", None),
            is_platform_admin=user_rec.is_platform_admin, is_platform_admin_source=user_rec.is_platform_admin_source,
            onboarding_completed_at=user_rec.onboarding_completed_at, ai_governance_ack_at=user_rec.ai_governance_ack_at,
            github_username=user_rec.github_username, gitlab_username=user_rec.gitlab_username,
            default_view=user_rec.default_view,
            default_scope="private" if (user_rec.default_scope == "global" and not user_rec.is_platform_admin) else user_rec.default_scope,
            team_memberships=user_rec.team_memberships,
        )
