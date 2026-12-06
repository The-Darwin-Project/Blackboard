# BlackBoard/src/iam/repo_bindings.py
# @ai-rules:
# 1. [Constraint]: <= 100L; maps UNIQUE(resource_type, resource_key) violations to ResourceAlreadyBoundError (409).
"""PostgreSQL IAM repository helpers for unique team_resource_bindings."""
from __future__ import annotations

from typing import Any

import asyncpg

from src.iam.models import VALID_RESOURCE_TYPES, IAMNotFoundError, ResourceAlreadyBoundError, ResourceType
from src.iam.pool import IAMDatabasePool
from src.iam.records import ResourceBindingRecord
from src.iam.repo_admin import append_audit_log
from src.iam.repo_users import require_email


def _to_binding(r: Any) -> ResourceBindingRecord:
    return ResourceBindingRecord(
        id=r["id"], team_slug=r["team_slug"], resource_type=r["resource_type"],
        resource_key=r["resource_key"], created_by=r["created_by"], created_at=r["created_at"],
    )


async def create_binding(
    pool: IAMDatabasePool, *, team_slug: str, resource_type: ResourceType, resource_key: str, actor_email: str,
) -> ResourceBindingRecord:
    """Bind (resource_type, resource_key) uniquely to team_slug."""
    if resource_type not in VALID_RESOURCE_TYPES:
        raise ValueError(f"Invalid resource_type: {resource_type}")
    actor = require_email(actor_email)
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "INSERT INTO team_resource_bindings (team_slug, resource_type, resource_key, created_by) "
                    "VALUES ($1, $2, $3, $4) RETURNING *",
                    team_slug, resource_type, resource_key, actor,
                )
                await append_audit_log(
                    conn, actor_email=actor, action="create_binding", target_type="resource_binding",
                    target_id=f"{resource_type}:{resource_key}", detail={"team_slug": team_slug},
                )
    except asyncpg.UniqueViolationError as exc:
        raise ResourceAlreadyBoundError(f"Resource already bound: {resource_type}:{resource_key}") from exc
    except asyncpg.ForeignKeyViolationError as exc:
        raise IAMNotFoundError("Referenced IAM record not found") from exc
    return _to_binding(row)


async def list_bindings(pool: IAMDatabasePool, *, team_slug: str | None = None) -> list[ResourceBindingRecord]:
    """List resource bindings optionally filtered by team_slug."""
    async with pool.acquire() as conn:
        if team_slug:
            rows = await conn.fetch("SELECT * FROM team_resource_bindings WHERE team_slug = $1 ORDER BY resource_type, resource_key", team_slug)
        else:
            rows = await conn.fetch("SELECT * FROM team_resource_bindings ORDER BY resource_type, resource_key")
    return [_to_binding(r) for r in rows]


async def update_binding(pool: IAMDatabasePool, *, binding_id: str, team_slug: str, actor_email: str) -> ResourceBindingRecord:
    """Reassign an existing binding to another team."""
    actor = require_email(actor_email)
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow("UPDATE team_resource_bindings SET team_slug = $2 WHERE id = $1 RETURNING *", binding_id, team_slug)
                if row is None:
                    raise IAMNotFoundError(f"Binding not found: {binding_id}")
                await append_audit_log(conn, actor_email=actor, action="update_binding", target_type="resource_binding", target_id=binding_id, detail={"team_slug": team_slug})
    except asyncpg.ForeignKeyViolationError as exc:
        raise IAMNotFoundError("Referenced IAM record not found") from exc
    return _to_binding(row)


async def delete_binding(pool: IAMDatabasePool, *, binding_id: str, actor_email: str) -> None:
    """Delete a resource binding by id."""
    actor = require_email(actor_email)
    async with pool.acquire() as conn:
        async with conn.transaction():
            res = await conn.execute("DELETE FROM team_resource_bindings WHERE id = $1", binding_id)
            if res.endswith("0"):
                raise IAMNotFoundError(f"Binding not found: {binding_id}")
            await append_audit_log(conn, actor_email=actor, action="delete_binding", target_type="resource_binding", target_id=binding_id)
