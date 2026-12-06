# BlackBoard/src/iam/repo_requests.py
# @ai-rules:
# 1. [Constraint]: <= 100L; maps partial unique index violations & pending cap to DuplicatePendingRequestError (409).
# 2. [Constraint]: Join/assistance roles capped at JOIN_ROLES; assistance validates team & membership before mutating row.
"""PostgreSQL IAM repository helpers for team join requests and onboarding assistance requests."""
from __future__ import annotations
from typing import Any, Sequence
import asyncpg
from src.iam.models import ROLE_RANK, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError, TeamRole
from src.iam.onboarding_models import JOIN_ROLES, MAX_PENDING_JOIN_REQUESTS_PER_USER
from src.iam.pool import IAMDatabasePool
from src.iam.records import AssistanceRequestRecord, JoinRequestRecord, validate_membership_change
from src.iam.repo_admin import append_audit_log
from src.iam.repo_users import require_email
def _to_join(r: Any) -> JoinRequestRecord: return JoinRequestRecord(r["id"], r["team_slug"], r["requester_email"], r["requested_role"], r["message"], r["status"], r["decided_by"], r["decided_at"], r["created_at"])
def _to_assist(r: Any) -> AssistanceRequestRecord: return AssistanceRequestRecord(r["id"], r["requester_email"], r["message"], r["status"], r["resolved_by"], r["assigned_team_slug"], r["resolved_at"], r["created_at"])
async def create_join_request(pool: IAMDatabasePool, *, team_slug: str, requester_email: str, requested_role: TeamRole = "member", message: str = "") -> JoinRequestRecord:
    if requested_role not in JOIN_ROLES: raise AdminGuardrailError("Join request role must be viewer, member, or maintainer")
    norm = require_email(requester_email)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('user:' || $1))", norm)
            if not await conn.fetchval("SELECT 1 FROM teams WHERE slug = $1", team_slug):
                raise IAMNotFoundError(f"Team not found: {team_slug}")
            cur_role = await conn.fetchval("SELECT role FROM team_memberships WHERE team_slug = $1 AND user_email = $2", team_slug, norm)
            if cur_role and ROLE_RANK.get(cur_role, 0) >= ROLE_RANK.get(requested_role, 0):
                raise DuplicatePendingRequestError("Already holds requested or higher role on this team")
            pending_cnt = int(await conn.fetchval("SELECT COUNT(*) FROM team_join_requests WHERE requester_email = $1 AND status = 'pending' AND team_slug <> $2", norm, team_slug))
            if pending_cnt >= MAX_PENDING_JOIN_REQUESTS_PER_USER:
                raise DuplicatePendingRequestError("Maximum 10 pending join requests per user")
            try:
                row = await conn.fetchrow("INSERT INTO team_join_requests (team_slug, requester_email, requested_role, message) VALUES ($1, $2, $3, $4) RETURNING *", team_slug, norm, requested_role, message)
            except asyncpg.UniqueViolationError as exc: raise DuplicatePendingRequestError("Pending join request already exists") from exc
            except asyncpg.ForeignKeyViolationError as exc: raise IAMNotFoundError(f"Team or user not found: {team_slug}/{norm}") from exc
    return _to_join(row)
async def list_join_requests(pool: IAMDatabasePool, *, status: str = "pending", team_slugs: Sequence[str] | None = None) -> list[JoinRequestRecord]:
    async with pool.acquire() as c:
        rs = await c.fetch("SELECT * FROM team_join_requests WHERE status = $1 ORDER BY created_at ASC", status) if team_slugs is None else await c.fetch("SELECT * FROM team_join_requests WHERE status = $1 AND team_slug = ANY($2::text[]) ORDER BY created_at ASC", status, list(team_slugs))
    return [_to_join(r) for r in rs]
async def decide_join_request(pool: IAMDatabasePool, *, request_id: str, approve: bool, actor_email: str, role: TeamRole | None = None) -> JoinRequestRecord:
    actor = require_email(actor_email)
    async with pool.acquire() as conn:
        async with conn.transaction():
            cur = await conn.fetchrow("SELECT * FROM team_join_requests WHERE id = $1 FOR UPDATE", request_id)
            if cur is None: raise IAMNotFoundError(f"Join request not found: {request_id}")
            if cur["status"] != "pending": raise AdminGuardrailError("Join request already decided")
            final_role = role or cur["requested_role"]
            if final_role not in JOIN_ROLES: raise AdminGuardrailError("Join request decision cannot grant team_admin")
            row = await conn.fetchrow("UPDATE team_join_requests SET status = $2, decided_by = $3, decided_at = NOW() WHERE id = $1 RETURNING *", request_id, "approved" if approve else "rejected", actor)
            if approve:
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || $1))", cur["team_slug"])
                mem = await conn.fetchrow("SELECT role, source FROM team_memberships WHERE team_slug = $1 AND user_email = $2 FOR UPDATE", cur["team_slug"], cur["requester_email"])
                eff_role = mem["role"] if mem and ROLE_RANK.get(mem["role"], 0) > ROLE_RANK.get(final_role, 0) else final_role
                cnt = int(await conn.fetchval("SELECT COUNT(*) FROM team_memberships WHERE team_slug = $1 AND role = 'team_admin'", cur["team_slug"]))
                validate_membership_change(action="upsert", role=eff_role, current_role=mem["role"] if mem else None, current_source=mem["source"] if mem else None, team_admin_count=cnt)
                eff_src = "idp" if (mem and mem["source"] == "idp") else "join_request"
                await conn.execute("INSERT INTO team_memberships (team_slug, user_email, role, source, granted_by) VALUES ($1, $2, $3, $4, $5) ON CONFLICT (team_slug, user_email) DO UPDATE SET role = EXCLUDED.role, source = EXCLUDED.source, granted_by = EXCLUDED.granted_by", cur["team_slug"], cur["requester_email"], eff_role, eff_src, actor)
            await append_audit_log(conn, actor_email=actor, action=f"join_request_{'approved' if approve else 'rejected'}", target_type="team_join_request", target_id=request_id)
    return _to_join(row)
async def create_assistance_request(pool: IAMDatabasePool, *, requester_email: str, message: str = "") -> AssistanceRequestRecord:
    norm = require_email(requester_email)
    try:
        async with pool.acquire() as c: row = await c.fetchrow("INSERT INTO assistance_requests (requester_email, message) VALUES ($1, $2) RETURNING *", norm, message)
    except asyncpg.UniqueViolationError as e: raise DuplicatePendingRequestError("Pending request exists") from e
    except asyncpg.ForeignKeyViolationError as e: raise IAMNotFoundError(f"User not found: {norm}") from e
    return _to_assist(row)
async def list_assistance_requests(pool: IAMDatabasePool, *, status: str = "pending") -> list[AssistanceRequestRecord]:
    async with pool.acquire() as c: return [_to_assist(r) for r in await c.fetch("SELECT * FROM assistance_requests WHERE status = $1 ORDER BY created_at ASC", status)]
async def resolve_assistance_request(pool: IAMDatabasePool, *, request_id: str, actor_email: str, assigned_team_slug: str | None = None, role: TeamRole = "member") -> AssistanceRequestRecord:
    if role not in JOIN_ROLES: raise AdminGuardrailError("Assistance resolution cannot grant team_admin")
    actor = require_email(actor_email)
    async with pool.acquire() as conn:
        async with conn.transaction():
            cur = await conn.fetchrow("SELECT * FROM assistance_requests WHERE id = $1 FOR UPDATE", request_id)
            if cur is None: raise IAMNotFoundError(f"Assistance request not found: {request_id}")
            if cur["status"] != "pending": raise AdminGuardrailError("Assistance request already resolved")
            if assigned_team_slug:
                if not await conn.fetchval("SELECT 1 FROM teams WHERE slug = $1", assigned_team_slug):
                    raise IAMNotFoundError(f"Team not found: {assigned_team_slug}")
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('team:' || $1))", assigned_team_slug)
                mem = await conn.fetchrow("SELECT role, source FROM team_memberships WHERE team_slug = $1 AND user_email = $2 FOR UPDATE", assigned_team_slug, cur["requester_email"])
                eff_role = mem["role"] if mem and ROLE_RANK.get(mem["role"], 0) > ROLE_RANK.get(role, 0) else role
                cnt = int(await conn.fetchval("SELECT COUNT(*) FROM team_memberships WHERE team_slug = $1 AND role = 'team_admin'", assigned_team_slug) or 0)
                validate_membership_change(action="upsert", role=eff_role, current_role=mem["role"] if mem else None, current_source=mem["source"] if mem else None, team_admin_count=cnt)
                eff_src = "idp" if (mem and mem["source"] == "idp") else "manual"
                await conn.execute("INSERT INTO team_memberships (team_slug, user_email, role, source, granted_by) VALUES ($1, $2, $3, $4, $5) ON CONFLICT (team_slug, user_email) DO UPDATE SET role = EXCLUDED.role, source = EXCLUDED.source, granted_by = EXCLUDED.granted_by", assigned_team_slug, cur["requester_email"], eff_role, eff_src, actor)
            row = await conn.fetchrow("UPDATE assistance_requests SET status = 'resolved', resolved_by = $2, assigned_team_slug = $3, resolved_at = NOW() WHERE id = $1 RETURNING *", request_id, actor, assigned_team_slug)
            await append_audit_log(conn, actor_email=actor, action="resolve_assistance_request", target_type="assistance_request", target_id=request_id)
    return _to_assist(row)
