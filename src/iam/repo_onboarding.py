# BlackBoard/src/iam/repo_onboarding.py
# @ai-rules:
# 1. [Constraint]: <= 100L; single-tx lock-first COALESCE onboarding, preferences & admin email queries.
# 2. [Pattern]: PostgresOnboardingMixin delegates via self._exec(...) on PostgresIAMRepository.
"""PostgreSQL IAM repository helpers and mixin for onboarding and preferences."""
from __future__ import annotations
from typing import Any, Callable, Coroutine
from src.iam.models import ROLE_RANK, DuplicatePendingRequestError, IAMNotFoundError, IAMValidationError, TeamMembershipClaim
from src.iam.onboarding_models import MAX_PENDING_JOIN_REQUESTS_PER_USER, OnboardingInput, OnboardingResult, PreferencesInput, normalize_vcs_username, validate_display_name
from src.iam.pool import IAMDatabasePool
from src.iam.records import AssistanceRequestRecord, JoinRequestRecord, UserRecord
from src.iam.repo_admin import append_audit_log
from src.iam.repo_requests import _to_assist, _to_join
from src.iam.repo_users import _row_to_user, require_email
async def complete_onboarding(pool: IAMDatabasePool, *, email: str, data: OnboardingInput) -> OnboardingResult:
    norm, dn = require_email(email), validate_display_name(data.display_name)
    gh, gl = normalize_vcs_username(data.github_username, "github"), normalize_vcs_username(data.gitlab_username, "gitlab")
    if not data.ai_governance_ack: raise IAMValidationError("AI governance acknowledgment is required", field="ai_governance_ack")
    if data.default_view not in ("workspace", "ops"): raise IAMValidationError("Invalid default_view", field="default_view")
    if data.default_scope not in ("private", "team", "global"): raise IAMValidationError("Invalid default_scope", field="default_scope")
    slugs = list(dict.fromkeys(s.strip() for s in data.join_team_slugs if s and s.strip()))
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('user:' || $1))", norm)
            init_scope = "private" if data.default_scope == "global" else data.default_scope
            u_row = await conn.fetchrow(
                "INSERT INTO users (email, display_name, full_name, onboarding_completed_at, ai_governance_ack_at, github_username, gitlab_username, default_view, default_scope, last_seen_at) "
                "VALUES ($1, $2, $2, NOW(), NOW(), $3, $4, $5, $6, NOW()) ON CONFLICT (email) DO UPDATE SET display_name = EXCLUDED.display_name, "
                "onboarding_completed_at = COALESCE(users.onboarding_completed_at, NOW()), ai_governance_ack_at = COALESCE(users.ai_governance_ack_at, NOW()), "
                "github_username = CASE WHEN users.onboarding_completed_at IS NOT NULL THEN COALESCE(EXCLUDED.github_username, users.github_username) ELSE EXCLUDED.github_username END, "
                "gitlab_username = CASE WHEN users.onboarding_completed_at IS NOT NULL THEN COALESCE(EXCLUDED.gitlab_username, users.gitlab_username) ELSE EXCLUDED.gitlab_username END, "
                "default_view = EXCLUDED.default_view, "
                "default_scope = CASE WHEN $7::text = 'global' AND NOT users.is_platform_admin THEN 'private' ELSE $7::text END, last_seen_at = NOW() RETURNING *",
                norm, dn, gh, gl, data.default_view, init_scope, data.default_scope,
            )
            await conn.execute("INSERT INTO workspaces (id, scope, owner_email, name) VALUES ($1, 'private', $2, $2) ON CONFLICT (id) DO NOTHING", f"private:{norm}", norm)
            joins: list[JoinRequestRecord] = []
            if slugs:
                found = {r["slug"] for r in await conn.fetch("SELECT slug FROM teams WHERE slug = ANY($1::text[])", slugs)}
                for s in slugs:
                    if s not in found: raise IAMNotFoundError(f"Team not found: {s}")
                ranks = {r["team_slug"]: ROLE_RANK.get(r["role"], 0) for r in await conn.fetch("SELECT team_slug, role FROM team_memberships WHERE user_email = $1", norm)}
                cand = [s for s in slugs if ranks.get(s, 0) < ROLE_RANK["member"]]
                pend = {r["team_slug"] for r in await conn.fetch("SELECT team_slug FROM team_join_requests WHERE requester_email = $1 AND status = 'pending'", norm)}
                if len(pend | set(cand)) > MAX_PENDING_JOIN_REQUESTS_PER_USER: raise DuplicatePendingRequestError("Maximum 10 pending join requests per user")
                for s in cand:
                    jr = await conn.fetchrow("INSERT INTO team_join_requests (team_slug, requester_email, requested_role, message) VALUES ($1, $2, 'member', '') ON CONFLICT (team_slug, requester_email) WHERE status = 'pending' DO NOTHING RETURNING *", s, norm)
                    if jr is not None: joins.append(_to_join(jr))
            assist = None
            if data.request_assistance:
                ar = await conn.fetchrow("INSERT INTO assistance_requests (requester_email, message) VALUES ($1, $2) ON CONFLICT (requester_email) WHERE status = 'pending' DO NOTHING RETURNING *", norm, (data.assistance_message or "").strip()[:1000])
                if ar is not None: assist = _to_assist(ar)
            await append_audit_log(conn, actor_email=norm, action="complete_onboarding", target_type="user", target_id=norm, detail={"surface": data.surface, "join_count": len(joins), "assistance": assist is not None})
            m_rows = await conn.fetch("SELECT team_slug, role, source FROM team_memberships WHERE user_email = $1 ORDER BY team_slug", norm)
    return OnboardingResult(user=_row_to_user(u_row, tuple(TeamMembershipClaim(r["team_slug"], r["role"], r["source"]) for r in m_rows)), created_join_requests=tuple(joins), created_assistance_request=assist)
async def update_preferences(pool: IAMDatabasePool, *, email: str, data: PreferencesInput) -> UserRecord:
    norm = require_email(email)
    dn = validate_display_name(data.display_name) if data.display_name is not None else None
    gh = None if data.clear_github else (normalize_vcs_username(data.github_username, "github") if data.github_username is not None else None)
    gl = None if data.clear_gitlab else (normalize_vcs_username(data.gitlab_username, "gitlab") if data.gitlab_username is not None else None)
    if data.default_view is not None and data.default_view not in ("workspace", "ops"): raise IAMValidationError("Invalid default_view", field="default_view")
    if data.default_scope is not None and data.default_scope not in ("private", "team", "global"): raise IAMValidationError("Invalid default_scope", field="default_scope")
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('user:' || $1))", norm)
            cur = await conn.fetchrow("SELECT * FROM users WHERE email = $1 FOR UPDATE", norm)
            if cur is None: raise IAMNotFoundError(f"User not found: {norm}")
            eff_gh = None if data.clear_github else (gh if data.github_username is not None else cur["github_username"])
            eff_gl = None if data.clear_gitlab else (gl if data.gitlab_username is not None else cur["gitlab_username"])
            req_scope = data.default_scope if data.default_scope is not None else cur["default_scope"]
            eff_scope = "private" if (req_scope == "global" and not bool(cur["is_platform_admin"])) else req_scope
            row = await conn.fetchrow("UPDATE users SET display_name = $2, github_username = $3, gitlab_username = $4, default_view = $5, default_scope = $6 WHERE email = $1 RETURNING *", norm, dn if dn is not None else cur["display_name"], eff_gh, eff_gl, data.default_view if data.default_view is not None else cur["default_view"], eff_scope)
            await append_audit_log(conn, actor_email=norm, action="update_preferences", target_type="user", target_id=norm)
            m_rows = await conn.fetch("SELECT team_slug, role, source FROM team_memberships WHERE user_email = $1 ORDER BY team_slug", norm)
    return _row_to_user(row, tuple(TeamMembershipClaim(r["team_slug"], r["role"], r["source"]) for r in m_rows))
async def get_join_request(pool: IAMDatabasePool, request_id: str) -> JoinRequestRecord | None:
    async with pool.acquire() as c: r = await c.fetchrow("SELECT * FROM team_join_requests WHERE id = $1", request_id)
    return _to_join(r) if r is not None else None
async def get_assistance_request(pool: IAMDatabasePool, request_id: str) -> AssistanceRequestRecord | None:
    async with pool.acquire() as c: r = await c.fetchrow("SELECT * FROM assistance_requests WHERE id = $1", request_id)
    return _to_assist(r) if r is not None else None
async def list_user_requests(pool: IAMDatabasePool, email: str) -> tuple[list[JoinRequestRecord], list[AssistanceRequestRecord]]:
    norm = require_email(email)
    async with pool.acquire() as c:
        jr = await c.fetch("SELECT * FROM team_join_requests WHERE requester_email = $1 AND status = 'pending' ORDER BY created_at ASC", norm)
        ar = await c.fetch("SELECT * FROM assistance_requests WHERE requester_email = $1 AND status = 'pending' ORDER BY created_at ASC", norm)
    return [_to_join(r) for r in jr], [_to_assist(r) for r in ar]
async def list_team_admin_emails(pool: IAMDatabasePool, team_slug: str) -> list[str]:
    async with pool.acquire() as c: return [r["user_email"] for r in await c.fetch("SELECT user_email FROM team_memberships WHERE team_slug = $1 AND role = 'team_admin' ORDER BY user_email ASC", team_slug)]
async def list_platform_admin_emails(pool: IAMDatabasePool) -> list[str]:
    async with pool.acquire() as c: return [r["email"] for r in await c.fetch("SELECT email FROM users WHERE is_platform_admin = TRUE ORDER BY email ASC")]
class PostgresOnboardingMixin:
    _exec: Callable[..., Coroutine[Any, Any, Any]]
    async def complete_onboarding(self, *, email: str, data: OnboardingInput) -> OnboardingResult: return await self._exec(complete_onboarding, email=email, data=data)
    async def update_preferences(self, *, email: str, data: PreferencesInput) -> UserRecord: return await self._exec(update_preferences, email=email, data=data)
    async def get_join_request(self, request_id: str) -> JoinRequestRecord | None: return await self._exec(get_join_request, request_id)
    async def get_assistance_request(self, request_id: str) -> AssistanceRequestRecord | None: return await self._exec(get_assistance_request, request_id)
    async def list_user_requests(self, email: str) -> tuple[list[JoinRequestRecord], list[AssistanceRequestRecord]]: return await self._exec(list_user_requests, email)
    async def list_team_admin_emails(self, team_slug: str) -> list[str]: return await self._exec(list_team_admin_emails, team_slug)
    async def list_platform_admin_emails(self) -> list[str]: return await self._exec(list_platform_admin_emails)
