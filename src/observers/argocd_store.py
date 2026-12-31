# BlackBoard/src/observers/argocd_store.py
# @ai-rules:
# 1. [Constraint]: AIR GAP -- lives in src/observers/, never imports src.agents.*.
# 2. [Pattern]: PostgresArgoCDInstanceStore fast-fails on pool.is_healthy BEFORE 0-arg pool.acquire() (never pass timeout=).
# 3. [Pattern]: One-shot atomic seed sentinel (argocd_instance_seed_meta id=1) prevents resurrecting deleted openshift-gitops.
"""ArgoCD instance registry store port, Postgres/Memory implementations, and idempotent Helm seed."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional, Protocol

import asyncpg

from src.iam.models import (
    IAMDatabaseUnavailableError,
    IAMError,
    IAMNotFoundError,
    PRIMARY_ARGOCD_SLUG,
)
from src.observers.argocd_models import (
    MAX_ARGOCD_INSTANCES,
    ArgoCDInstanceConfig,
    ArgoCDInstancePatch,
)

logger = logging.getLogger(__name__)

_UNHEALTHY_SQLSTATE_PREFIXES = ("08", "53", "57", "58", "XX")
_PATCHABLE_FIELDS = frozenset({
    "display_name",
    "server_url",
    "secret_name",
    "insecure_tls",
    "access_mode",
    "enabled",
    "alerting_enabled",
    "app_namespace_filter",
})


class ArgoCDInstanceStorePort(Protocol):
    """Port contract for managing registered ArgoCD instances."""

    async def list_instances(self) -> list[ArgoCDInstanceConfig]: ...
    async def get_instance(self, slug: str) -> Optional[ArgoCDInstanceConfig]: ...
    async def create_instance(
        self, config: ArgoCDInstanceConfig, *, actor_email: str = "system"
    ) -> ArgoCDInstanceConfig: ...
    async def update_instance(
        self, slug: str, patch: ArgoCDInstancePatch, *, actor_email: str = "system"
    ) -> ArgoCDInstanceConfig: ...
    async def delete_instance(self, slug: str, *, actor_email: str = "system") -> None: ...
    async def record_test_audit(self, slug: str, actor_email: str, outcome_class: str) -> None: ...
    async def seed_default_once(self, config: ArgoCDInstanceConfig) -> bool: ...


def _is_unhealthy_db_error(exc: BaseException) -> bool:
    if isinstance(
        exc,
        (
            asyncpg.UndefinedTableError,
            asyncpg.PostgresConnectionError,
            asyncpg.CannotConnectNowError,
            asyncpg.OperatorInterventionError,
            asyncpg.InterfaceError,
            OSError,
            TimeoutError,
        ),
    ):
        return True
    sqlstate = getattr(exc, "sqlstate", None)
    if isinstance(sqlstate, str) and len(sqlstate) >= 2:
        return sqlstate == "42P01" or sqlstate[:2] in _UNHEALTHY_SQLSTATE_PREFIXES
    return False


def _row_to_config(row: Any) -> ArgoCDInstanceConfig:
    return ArgoCDInstanceConfig(
        slug=row["slug"],
        display_name=row["display_name"],
        server_url=row["server_url"],
        secret_name=row["secret_name"],
        insecure_tls=bool(row["insecure_tls"]),
        access_mode=row["access_mode"],
        enabled=bool(row["enabled"]),
        alerting_enabled=bool(row["alerting_enabled"]),
        app_namespace_filter=row["app_namespace_filter"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PostgresArgoCDInstanceStore:
    """PostgreSQL 16 implementation sharing IAMDatabasePool and iam_audit_log."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool

    def _ensure_healthy(self) -> None:
        if not self._pool.is_healthy:
            raise IAMDatabaseUnavailableError("IAM database pool is unhealthy")

    def _handle_db_error(self, exc: BaseException) -> None:
        if isinstance(exc, IAMError):
            raise
        if _is_unhealthy_db_error(exc):
            self._pool.mark_unhealthy(type(exc).__name__)
            raise IAMDatabaseUnavailableError(f"ArgoCD store DB unavailable: {type(exc).__name__}") from exc
        raise

    async def list_instances(self) -> list[ArgoCDInstanceConfig]:
        self._ensure_healthy()
        try:
            async with self._pool.acquire() as conn:
                rows = await conn.fetch("SELECT * FROM argocd_instances ORDER BY slug ASC")
            return [_row_to_config(r) for r in rows]
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")

    async def get_instance(self, slug: str) -> Optional[ArgoCDInstanceConfig]:
        self._ensure_healthy()
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow("SELECT * FROM argocd_instances WHERE slug = $1", slug)
            return _row_to_config(row) if row is not None else None
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")

    async def create_instance(
        self, config: ArgoCDInstanceConfig, *, actor_email: str = "system"
    ) -> ArgoCDInstanceConfig:
        from src.iam import repo_admin

        self._ensure_healthy()
        actor = actor_email or "system"
        try:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute("SELECT pg_advisory_xact_lock(hashtext('darwin_argocd_instances'))")
                    count = int(await conn.fetchval("SELECT COUNT(*) FROM argocd_instances") or 0)
                    if count >= MAX_ARGOCD_INSTANCES:
                        raise IAMError(f"Maximum of {MAX_ARGOCD_INSTANCES} ArgoCD instances reached")
                    row = await conn.fetchrow(
                        "INSERT INTO argocd_instances ("
                        "slug, display_name, server_url, secret_name, insecure_tls, "
                        "access_mode, enabled, alerting_enabled, app_namespace_filter"
                        ") VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) RETURNING *",
                        config.slug,
                        config.display_name,
                        config.server_url,
                        config.secret_name,
                        config.insecure_tls,
                        config.access_mode,
                        config.enabled,
                        config.alerting_enabled,
                        config.app_namespace_filter,
                    )
                    await repo_admin.append_audit_log(
                        conn,
                        actor_email=actor,
                        action="argocd_instance.create",
                        target_type="argocd_instance",
                        target_id=config.slug,
                        detail={
                            "access_mode": config.access_mode,
                            "enabled": config.enabled,
                            "alerting_enabled": config.alerting_enabled,
                        },
                    )
            return _row_to_config(row)
        except asyncpg.UniqueViolationError as exc:
            raise IAMError(f"ArgoCD instance already exists: {config.slug}") from exc
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")

    async def update_instance(
        self, slug: str, patch: ArgoCDInstancePatch, *, actor_email: str = "system"
    ) -> ArgoCDInstanceConfig:
        from src.iam import repo_admin

        self._ensure_healthy()
        actor = actor_email or "system"
        updates = {
            k: v for k, v in patch.model_dump(exclude_none=True).items() if k in _PATCHABLE_FIELDS
        }
        try:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    if updates:
                        cols = list(updates.keys())
                        set_clauses = [f"{col} = ${idx + 2}" for idx, col in enumerate(cols)]
                        set_clauses.append("updated_at = NOW()")
                        args = [slug, *(updates[c] for c in cols)]
                        sql = f"UPDATE argocd_instances SET {', '.join(set_clauses)} WHERE slug = $1 RETURNING *"
                        row = await conn.fetchrow(sql, *args)
                    else:
                        row = await conn.fetchrow("SELECT * FROM argocd_instances WHERE slug = $1", slug)
                    if row is None:
                        raise IAMNotFoundError(f"ArgoCD instance not found: {slug}")
                    if updates:
                        await repo_admin.append_audit_log(
                            conn,
                            actor_email=actor,
                            action="argocd_instance.update",
                            target_type="argocd_instance",
                            target_id=slug,
                            detail={"fields": sorted(updates.keys())},
                        )
            return _row_to_config(row)
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")

    async def delete_instance(self, slug: str, *, actor_email: str = "system") -> None:
        from src.iam import repo_admin

        self._ensure_healthy()
        actor = actor_email or "system"
        try:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute(
                        "DELETE FROM team_resource_bindings "
                        "WHERE (resource_type = 'argocd_instance' AND LOWER(resource_key) = $1) "
                        "OR (resource_type = 'argocd_app' AND LOWER(resource_key) LIKE $2) "
                        "OR (resource_type = 'service' AND LOWER(resource_key) LIKE $3)",
                        slug.lower(),
                        f"{slug.lower()}/%",
                        f"{slug.lower()}/%/%",
                    )
                    res = await conn.execute("DELETE FROM argocd_instances WHERE slug = $1", slug)
                    if res == "DELETE 0":
                        raise IAMNotFoundError(f"ArgoCD instance not found: {slug}")
                    await repo_admin.append_audit_log(
                        conn,
                        actor_email=actor,
                        action="argocd_instance.delete",
                        target_type="argocd_instance",
                        target_id=slug,
                        detail={},
                    )
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")

    async def record_test_audit(self, slug: str, actor_email: str, outcome_class: str) -> None:
        from src.iam import repo_admin

        self._ensure_healthy()
        actor = actor_email or "system"
        try:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    await repo_admin.append_audit_log(
                        conn,
                        actor_email=actor,
                        action="argocd_instance.test",
                        target_type="argocd_instance",
                        target_id=slug,
                        detail={"outcome": outcome_class},
                    )
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")

    async def seed_default_once(self, config: ArgoCDInstanceConfig) -> bool:
        self._ensure_healthy()
        try:
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    inserted = await conn.fetchval(
                        "INSERT INTO argocd_instance_seed_meta (id) VALUES (1) "
                        "ON CONFLICT DO NOTHING RETURNING id"
                    )
                    if inserted != 1:
                        return False
                    await conn.execute(
                        "INSERT INTO argocd_instances ("
                        "slug, display_name, server_url, secret_name, insecure_tls, "
                        "access_mode, enabled, alerting_enabled, app_namespace_filter"
                        ") VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) "
                        "ON CONFLICT (slug) DO NOTHING",
                        config.slug,
                        config.display_name,
                        config.server_url,
                        config.secret_name,
                        config.insecure_tls,
                        config.access_mode,
                        config.enabled,
                        config.alerting_enabled,
                        config.app_namespace_filter,
                    )
            return True
        except Exception as exc:
            self._handle_db_error(exc)
            raise AssertionError("unreachable")


class MemoryArgoCDInstanceStore:
    """In-memory fallback store used when IAM/PostgreSQL is disabled."""

    def __init__(self, *, read_only: bool = False) -> None:
        self._instances: dict[str, ArgoCDInstanceConfig] = {}
        self._seeded: bool = False
        self._read_only: bool = read_only

    def _ensure_writable(self) -> None:
        if self._read_only:
            raise IAMDatabaseUnavailableError(
                "ArgoCD instance mutations require PostgreSQL persistence (enable IAM + Auth with DATABASE_URL)"
            )

    async def list_instances(self) -> list[ArgoCDInstanceConfig]:
        return [self._instances[k].model_copy() for k in sorted(self._instances)]

    async def get_instance(self, slug: str) -> Optional[ArgoCDInstanceConfig]:
        cfg = self._instances.get(slug)
        return cfg.model_copy() if cfg is not None else None

    async def create_instance(
        self, config: ArgoCDInstanceConfig, *, actor_email: str = "system"
    ) -> ArgoCDInstanceConfig:
        del actor_email
        self._ensure_writable()
        if config.slug in self._instances:
            raise IAMError(f"ArgoCD instance already exists: {config.slug}")
        if len(self._instances) >= MAX_ARGOCD_INSTANCES:
            raise IAMError(f"Maximum of {MAX_ARGOCD_INSTANCES} ArgoCD instances reached")
        now = datetime.now(timezone.utc)
        stored = config.model_copy(update={"created_at": now, "updated_at": now})
        self._instances[stored.slug] = stored
        return stored.model_copy()

    async def update_instance(
        self, slug: str, patch: ArgoCDInstancePatch, *, actor_email: str = "system"
    ) -> ArgoCDInstanceConfig:
        del actor_email
        self._ensure_writable()
        existing = self._instances.get(slug)
        if existing is None:
            raise IAMNotFoundError(f"ArgoCD instance not found: {slug}")
        updates = {
            k: v for k, v in patch.model_dump(exclude_none=True).items() if k in _PATCHABLE_FIELDS
        }
        if updates:
            updates["updated_at"] = datetime.now(timezone.utc)
            updated = existing.model_copy(update=updates)
            self._instances[slug] = updated
            return updated.model_copy()
        return existing.model_copy()

    async def delete_instance(self, slug: str, *, actor_email: str = "system") -> None:
        del actor_email
        self._ensure_writable()
        if slug not in self._instances:
            raise IAMNotFoundError(f"ArgoCD instance not found: {slug}")
        del self._instances[slug]

    async def record_test_audit(self, slug: str, actor_email: str, outcome_class: str) -> None:
        del slug, actor_email, outcome_class

    async def seed_default_once(self, config: ArgoCDInstanceConfig) -> bool:
        if self._seeded:
            return False
        self._seeded = True
        if config.slug not in self._instances:
            now = datetime.now(timezone.utc)
            self._instances[config.slug] = config.model_copy(update={"created_at": now, "updated_at": now})
        return True


def _build_default_seed_config() -> Optional[ArgoCDInstanceConfig]:
    secret_name = os.getenv("ARGOCD_DEFAULT_SECRET_NAME", "").strip()
    if not secret_name:
        return None
    server_url = os.getenv("ARGOCD_SERVER", "").strip()
    insecure = os.getenv("ARGOCD_INSECURE", "true").strip().lower() in ("true", "1", "yes")
    return ArgoCDInstanceConfig(
        slug=PRIMARY_ARGOCD_SLUG,
        display_name="Primary ArgoCD",
        server_url=server_url,
        secret_name=secret_name,
        insecure_tls=insecure,
        access_mode="readwrite",
        enabled=True,
        alerting_enabled=True,
        app_namespace_filter="",
    )


async def seed_default_argocd_instance(store: ArgoCDInstanceStorePort) -> bool:
    """Idempotently seed primary openshift-gitops once when ARGOCD_DEFAULT_SECRET_NAME is set."""
    cfg = _build_default_seed_config()
    if cfg is None:
        return False
    seeded = await store.seed_default_once(cfg)
    if seeded:
        logger.info("Seeded primary ArgoCD instance %s (access_mode=%s)", cfg.slug, cfg.access_mode)
    return seeded
